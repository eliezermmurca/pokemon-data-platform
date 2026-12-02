"""Testes de qualidade de dados.

Cada regra é uma consulta que conta violações; o esperado é 0.
Se alguma falhar, o pipeline para (QualityError) antes de exportar dados
errados para o Power BI. Isso é o "contrato" da camada gold.
"""

from dataclasses import dataclass

import duckdb


class QualityError(Exception):
    pass


@dataclass
class Check:
    description: str
    sql: str  # deve retornar um único número: quantidade de violações


def _unique(table: str, key: str) -> Check:
    return Check(
        f"{table}: {key} é único",
        f"select count(*) - count(distinct {key}) from {table}",
    )


def _not_null(table: str, column: str) -> Check:
    return Check(
        f"{table}: {column} sem nulos",
        f"select count(*) from {table} where {column} is null",
    )


CHECKS: list[Check] = [
    _unique("gold.dim_pokemon", "pokemon_id"),
    _unique("gold.dim_type", "type_id"),
    _unique("gold.dim_ability", "ability_id"),
    _unique("gold.fct_pokemon_stats", "pokemon_id"),
    _unique("gold.dim_move", "move_id"),
    _unique("gold.bridge_pokemon_move", "pokemon_id::varchar || '-' || move_id::varchar"),
    _not_null("gold.dim_pokemon", "display_name"),
    _not_null("gold.dim_pokemon", "form_generation"),
    _unique("gold.dim_item", "item_id"),
    Check(
        "naturezas: 25, sendo 5 neutras",
        "select abs(count(*) - 25) + abs(count(*) filter (where is_neutral) - 5) from gold.dim_nature",
    ),
    Check(
        "encontros: chance entre 0 e 100 e nível mínimo <= máximo",
        "select count(*) from gold.fct_encounter "
        "where chance not between 0 and 100 or min_level > max_level",
    ),
    _not_null("gold.fct_encounter", "generation_number"),
    Check(
        "forma alternativa não estreia antes da espécie",
        "select count(*) from gold.dim_pokemon where form_generation < generation_number",
    ),
    _not_null("gold.dim_pokemon", "primary_type"),
    Check(
        "6 atributos por Pokémon em fct_stat_long",
        "select abs((select count(*) * 6 from gold.dim_pokemon) - count(*)) from gold.fct_stat_long",
    ),
    Check(
        "todo golpe aprendido existe em dim_move",
        """select count(*) from gold.bridge_pokemon_move b
           left join gold.dim_move m using (move_id) where m.move_id is null""",
    ),
    _not_null("gold.dim_pokemon", "generation_number"),
    _not_null("gold.fct_pokemon_stats", "total"),
    Check(
        "toda forma da silver chegou na dim_pokemon",
        "select (select count(*) from silver.pokemon) - (select count(*) from gold.dim_pokemon)",
    ),
    Check(
        "matriz de tipos completa (18 x 18)",
        "select abs(324 - count(*)) from gold.dim_type_effectiveness",
    ),
    Check(
        "18 multiplicadores por Pokémon em fct_type_defense",
        """select count(*) from (
               select pokemon_id from gold.fct_type_defense
               group by pokemon_id having count(*) <> 18)""",
    ),
    Check(
        "total = soma dos 6 atributos",
        """select count(*) from gold.fct_pokemon_stats
           where total <> hp + attack + defense + sp_attack + sp_defense + speed""",
    ),
    Check(
        "atributos entre 1 e 255",
        """select count(*) from gold.fct_pokemon_stats
           where least(hp, attack, defense, sp_attack, sp_defense, speed) < 1
              or greatest(hp, attack, defense, sp_attack, sp_defense, speed) > 255""",
    ),
]


def run_quality(con: duckdb.DuckDBPyConnection, checks: list[Check] = CHECKS) -> list[tuple[str, int]]:
    """Executa todas as regras e lança QualityError listando as que falharam."""
    results = [(c.description, con.execute(c.sql).fetchone()[0]) for c in checks]
    failures = [(d, n) for d, n in results if n]
    if failures:
        detail = "\n".join(f"  - {d}: {n} violações" for d, n in failures)
        raise QualityError(f"{len(failures)} teste(s) de qualidade falharam:\n{detail}")
    return results
