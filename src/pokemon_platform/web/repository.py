"""Acesso aos dados da camada gold para a aplicação web (somente leitura).

Conexão: um DuckDB **em memória** com uma VIEW para cada Parquet de data/gold/.
Por que não abrir data/pokemon.duckdb?
- O DuckDB permite um único processo escrevendo no arquivo. Se o site abrisse o
  .duckdb, o pipeline (Prefect) não conseguiria gravar enquanto o site estivesse no ar.
- Os Parquet da gold são o "contrato" de saída da plataforma (o Power BI também
  lê deles). Ler os mesmos arquivos mantém web e BI mostrando os mesmos números.
- Como são VIEWs (e não cópias), uma nova execução do pipeline aparece no site
  sem reiniciar nada.

Concorrência: o FastAPI atende rotas síncronas em várias threads. Cada consulta
usa `con.cursor()`, que é a forma indicada pelo DuckDB de compartilhar uma
conexão entre threads.
"""

from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

GOLD_TABLES = [
    "dim_pokemon",
    "dim_type",
    "dim_ability",
    "dim_move",
    "fct_pokemon_stats",
    "fct_stat_long",
    "fct_type_defense",
    "bridge_pokemon_type",
    "bridge_pokemon_ability",
    "bridge_pokemon_move",
]

# Métricas aceitas no ranking -> coluna em fct_pokemon_stats.
RANK_METRICS = {"total": "total", "ofensivo": "offensive_score", "defensivo": "defensive_score"}

# Filtro reaproveitado em quase toda consulta: com ? = false, só formas padrão.
FORMS_FILTER = "(? or p.is_default)"


class Repository:
    def __init__(self, gold_dir: Path):
        missing = [t for t in GOLD_TABLES if not (gold_dir / f"{t}.parquet").exists()]
        if missing:
            raise FileNotFoundError(
                f"Parquet da gold não encontrados em {gold_dir}: {missing}. "
                "Rode a transformação primeiro (python -m pokemon_platform.transformation.run)."
            )
        self.con = duckdb.connect()  # em memória
        for table in GOLD_TABLES:
            path = (gold_dir / f"{table}.parquet").as_posix()
            self.con.execute(f"create view {table} as select * from read_parquet('{path}')")

    # ------------------------------------------------------------ utilitários

    def _rows(self, sql: str, params: list | tuple = ()) -> list[dict[str, Any]]:
        cur = self.con.cursor()
        try:
            result = cur.execute(sql, list(params))
            cols = [d[0] for d in result.description]
            # DECIMAL vira float: o JSON (API e gráficos) não serializa Decimal.
            return [
                {c: float(v) if isinstance(v, Decimal) else v for c, v in zip(cols, row)}
                for row in result.fetchall()
            ]
        finally:
            cur.close()

    def _one(self, sql: str, params: list | tuple = ()) -> dict[str, Any] | None:
        rows = self._rows(sql, params)
        return rows[0] if rows else None

    # ------------------------------------------------------------ catálogos

    def types(self) -> list[dict[str, Any]]:
        return self._rows("select type_name, type_color from dim_type order by type_id")

    def generations(self) -> list[int]:
        rows = self._rows(
            "select distinct generation_number as g from dim_pokemon "
            "where generation_number is not null order by g"
        )
        return [r["g"] for r in rows]

    def pokemon_options(self) -> list[dict[str, Any]]:
        """Lista curta (id e nome) para os seletores do Comparador."""
        return self._rows(
            "select pokemon_id, display_name from dim_pokemon "
            "order by is_default desc, species_id, pokemon_id"
        )

    # ------------------------------------------------------------ visão geral

    def overview(self, include_forms: bool = False) -> dict[str, Any]:
        f = [include_forms]
        kpis = self._one(
            f"""
            select count(*) as pokemon,
                   avg(case when p.category in ('Lendário', 'Mítico') then 1 else 0 end)
                       as pct_lendarios,
                   avg(s.total) as media_total,
                   max(s.total) as maior_total,
                   avg(case when p.is_single_type then 0 else 1 end) as pct_tipo_duplo
            from dim_pokemon p join fct_pokemon_stats s using (pokemon_id)
            where {FORMS_FILTER}
            """,
            f,
        )
        by_generation = self._rows(
            f"""select p.generation_number as geracao, count(*) as qtd
                from dim_pokemon p where {FORMS_FILTER} group by 1 order by 1""",
            f,
        )
        by_type = self._rows(
            f"""select t.type_name, t.type_color, count(*) as qtd
                from bridge_pokemon_type b
                join dim_pokemon p using (pokemon_id)
                join dim_type t using (type_id)
                where {FORMS_FILTER} group by 1, 2 order by qtd desc""",
            f,
        )
        by_category = self._rows(
            f"""select p.category as categoria, count(*) as qtd
                from dim_pokemon p where {FORMS_FILTER} group by 1 order by qtd desc""",
            f,
        )
        stats_by_type = self._rows(
            f"""select t.type_name, t.type_color,
                       round(avg(s.hp), 1) as hp, round(avg(s.attack), 1) as ataque,
                       round(avg(s.defense), 1) as defesa, round(avg(s.sp_attack), 1) as atq_esp,
                       round(avg(s.sp_defense), 1) as def_esp, round(avg(s.speed), 1) as velocidade,
                       round(avg(s.total), 1) as total
                from bridge_pokemon_type b
                join dim_pokemon p using (pokemon_id)
                join fct_pokemon_stats s using (pokemon_id)
                join dim_type t using (type_id)
                where {FORMS_FILTER} group by 1, 2 order by total desc""",
            f,
        )
        return {
            "kpis": kpis,
            "por_geracao": by_generation,
            "por_tipo": by_type,
            "por_categoria": by_category,
            "atributos_por_tipo": stats_by_type,
        }

    # ------------------------------------------------------------ Pokédex

    def search_pokemon(
        self,
        busca: str | None = None,
        tipo: str | None = None,
        geracao: int | None = None,
        categoria: str | None = None,
        include_forms: bool = False,
        limite: int = 60,
        pagina: int = 1,
    ) -> dict[str, Any]:
        where = [FORMS_FILTER]
        params: list[Any] = [include_forms]
        if busca:
            where.append("(lower(p.display_name) like ? or cast(p.species_id as varchar) = ?)")
            params += [f"%{busca.lower()}%", busca.strip()]
        if tipo:
            where.append("(p.primary_type = ? or p.secondary_type = ?)")
            params += [tipo, tipo]
        if geracao:
            where.append("p.generation_number = ?")
            params.append(geracao)
        if categoria:
            where.append("p.category = ?")
            params.append(categoria)
        cond = " and ".join(where)
        total = self._one(f"select count(*) as n from dim_pokemon p where {cond}", params)["n"]
        rows = self._rows(
            f"""select p.pokemon_id, p.species_id, p.display_name, p.form_label, p.sprite_url,
                       p.primary_type, p.secondary_type, p.generation_number, p.category, s.total
                from dim_pokemon p join fct_pokemon_stats s using (pokemon_id)
                where {cond}
                order by p.species_id, p.is_default desc, p.pokemon_id
                limit ? offset ?""",
            [*params, limite, (max(pagina, 1) - 1) * limite],
        )
        return {"total": total, "pagina": pagina, "limite": limite, "itens": rows}

    def pokemon_detail(self, pokemon_id: int) -> dict[str, Any] | None:
        info = self._one(
            """select p.*, s.hp, s.attack, s.defense, s.sp_attack, s.sp_defense, s.speed,
                      s.total, s.offensive_score, s.defensive_score,
                      s.weaknesses, s.resistances, s.immunities
               from dim_pokemon p join fct_pokemon_stats s using (pokemon_id)
               where p.pokemon_id = ?""",
            [pokemon_id],
        )
        if info is None:
            return None
        pid = [pokemon_id]
        return {
            "info": info,
            "atributos": self._rows(
                "select stat_label, base_stat from fct_stat_long where pokemon_id = ? "
                "order by stat_order",
                pid,
            ),
            "habilidades": self._rows(
                """select a.ability_display, b.hidden_label, a.short_effect
                   from bridge_pokemon_ability b left join dim_ability a using (ability_id)
                   where b.pokemon_id = ? order by b.slot""",
                pid,
            ),
            "defesa": self._rows(
                """select d.attacking_type as type_name, t.type_color, d.multiplier
                   from fct_type_defense d join dim_type t on t.type_name = d.attacking_type
                   where d.pokemon_id = ? order by d.multiplier desc, t.type_id""",
                pid,
            ),
            "formas": self._rows(
                """select pokemon_id, display_name, form_label, sprite_url, primary_type,
                          secondary_type
                   from dim_pokemon where species_id = ?
                   order by is_default desc, pokemon_id""",
                [info["species_id"]],
            ),
            "golpes": self._rows(
                """select m.move_display, m.type_name, m.damage_class_pt, m.power, m.accuracy,
                          m.pp, b.learn_method_pt, b.level_learned_at, m.short_effect
                   from bridge_pokemon_move b join dim_move m using (move_id)
                   where b.pokemon_id = ?
                   order by b.learn_method_pt, b.level_learned_at nulls last, m.move_display""",
                pid,
            ),
        }

    # ------------------------------------------------------------ rankings

    def ranking(
        self,
        metrica: str = "total",
        include_forms: bool = False,
        geracao: int | None = None,
        tipo: str | None = None,
        n: int = 10,
    ) -> list[dict[str, Any]]:
        if metrica not in RANK_METRICS:
            raise ValueError(f"Métrica inválida: {metrica}. Use {sorted(RANK_METRICS)}")
        col = RANK_METRICS[metrica]  # vem do dicionário acima, nunca do usuário
        where = [FORMS_FILTER]
        params: list[Any] = [include_forms]
        if geracao:
            where.append("p.generation_number = ?")
            params.append(geracao)
        if tipo:
            where.append("(p.primary_type = ? or p.secondary_type = ?)")
            params += [tipo, tipo]
        return self._rows(
            f"""select * from (
                    select rank() over (order by s.{col} desc) as posicao,
                           p.pokemon_id, p.display_name, p.sprite_url, p.primary_type,
                           p.secondary_type, s.{col} as pontos
                    from dim_pokemon p join fct_pokemon_stats s using (pokemon_id)
                    where {" and ".join(where)}
                ) where posicao <= ? order by posicao, display_name""",
            [*params, n],
        )

    # ------------------------------------------------------------ golpes

    def moves(
        self,
        busca: str | None = None,
        tipo: str | None = None,
        classe: str | None = None,
        include_forms: bool = False,
        limite: int = 100,
    ) -> dict[str, Any]:
        where = ["true"]
        params: list[Any] = []
        if busca:
            where.append("lower(m.move_display) like ?")
            params.append(f"%{busca.lower()}%")
        if tipo:
            where.append("m.type_name = ?")
            params.append(tipo)
        if classe:
            where.append("m.damage_class_pt = ?")
            params.append(classe)
        cond = " and ".join(where)
        resumo = self._one(
            f"""select count(*) as golpes, round(avg(power), 1) as poder_medio,
                       round(avg(accuracy), 1) as precisao_media
                from dim_move m where {cond}""",
            params,
        )
        itens = self._rows(
            f"""select m.move_id, m.move_display, m.type_name, m.damage_class_pt, m.power,
                       m.accuracy, m.pp, m.generation_number, m.short_effect,
                       (select count(distinct b.pokemon_id)
                          from bridge_pokemon_move b join dim_pokemon p using (pokemon_id)
                         where b.move_id = m.move_id and {FORMS_FILTER}) as aprendem
                from dim_move m where {cond}
                order by m.power desc nulls last, m.move_display limit ?""",
            [include_forms, *params, limite],
        )
        por_tipo = self._rows(
            f"""select m.type_name, t.type_color, count(*) as qtd
                from dim_move m join dim_type t using (type_name)
                where {cond} group by 1, 2 order by qtd desc""",
            params,
        )
        return {"resumo": resumo, "por_tipo": por_tipo, "itens": itens}

    # ------------------------------------------------------------ comparador

    def compare(self, a: int, b: int) -> dict[str, Any] | None:
        da, db = self.pokemon_detail(a), self.pokemon_detail(b)
        if da is None or db is None:
            return None
        keep = ("info", "atributos", "defesa")
        return {"a": {k: da[k] for k in keep}, "b": {k: db[k] for k in keep}}
