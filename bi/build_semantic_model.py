"""Gera o modelo semântico do Power BI (formato TMDL) a partir da camada gold.

Por que gerar por código?
- As colunas e tipos vêm direto do DuckDB: se a gold mudar, basta rodar de novo.
- Relacionamentos e medidas DAX ficam declarados aqui, revisáveis no Git.
- Os identificadores (lineageTag) são determinísticos: regerar não muda nada
  que não tenha mudado de verdade (diffs limpos no Git).

Uso:
    python bi/build_semantic_model.py
Saída:
    bi/PokemonDataPlatform.SemanticModel/definition/*.tmdl
"""

import shutil
import uuid
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DUCKDB_PATH = ROOT / "data" / "pokemon.duckdb"
GOLD_DIR = ROOT / "data" / "gold"
MODEL_DIR = ROOT / "bi" / "PokemonDataPlatform.SemanticModel"
DEFINITION = MODEL_DIR / "definition"

NAMESPACE = uuid.UUID("6f1c2b1e-5a3d-4f7e-9c11-0b5e7d3a2f10")

# Tabelas da gold que entram no modelo. Os agregados (agg_*) ficam de fora:
# no Power BI as medidas DAX calculam o mesmo respeitando os filtros.
TABLES = [
    "dim_pokemon",
    "dim_type",
    "dim_ability",
    "dim_type_effectiveness",
    "fct_pokemon_stats",
    "fct_type_defense",
    "fct_evolution",
    "bridge_pokemon_type",
    "bridge_pokemon_ability",
]

# (tabela N, coluna) -> (tabela 1, coluna), filtro nos dois sentidos?
RELATIONSHIPS = [
    ("fct_pokemon_stats", "pokemon_id", "dim_pokemon", "pokemon_id", False),
    ("fct_type_defense", "pokemon_id", "dim_pokemon", "pokemon_id", False),
    ("fct_evolution", "to_pokemon_id", "dim_pokemon", "pokemon_id", False),
    # Pontes: o filtro precisa "subir" da ponte para o Pokémon (bothDirections)
    # para que selecionar um tipo/habilidade filtre os Pokémon que o possuem.
    ("bridge_pokemon_type", "pokemon_id", "dim_pokemon", "pokemon_id", True),
    ("bridge_pokemon_type", "type_id", "dim_type", "type_id", False),
    ("bridge_pokemon_ability", "pokemon_id", "dim_pokemon", "pokemon_id", True),
    ("bridge_pokemon_ability", "ability_id", "dim_ability", "ability_id", False),
]

DEFAULT_ONLY = "dim_pokemon[is_default] = TRUE()"

# tabela -> [(nome, expressão DAX, formato, pasta)]
MEASURES = {
    "dim_pokemon": [
        ("Qtd Pokémon", f"CALCULATE(COUNTROWS(dim_pokemon), {DEFAULT_ONLY})", "#,0", "Contagens"),
        ("Qtd Lendários", 'CALCULATE([Qtd Pokémon], dim_pokemon[category] = "Lendário")', "#,0", "Contagens"),
        ("Qtd Míticos", 'CALCULATE([Qtd Pokémon], dim_pokemon[category] = "Mítico")', "#,0", "Contagens"),
        ("% Lendários e Míticos", "DIVIDE([Qtd Lendários] + [Qtd Míticos], [Qtd Pokémon])", "0.0%", "Contagens"),
        ("Qtd Tipos Duplos", "CALCULATE([Qtd Pokémon], dim_pokemon[is_single_type] = FALSE())", "#,0", "Contagens"),
        ("% Tipos Duplos", "DIVIDE([Qtd Tipos Duplos], [Qtd Pokémon])", "0.0%", "Contagens"),
    ],
    "fct_pokemon_stats": [
        ("Média Total", f"CALCULATE(AVERAGE(fct_pokemon_stats[total]), {DEFAULT_ONLY})", "0.0", "Atributos"),
        ("Média HP", f"CALCULATE(AVERAGE(fct_pokemon_stats[hp]), {DEFAULT_ONLY})", "0.0", "Atributos"),
        ("Média Ataque", f"CALCULATE(AVERAGE(fct_pokemon_stats[attack]), {DEFAULT_ONLY})", "0.0", "Atributos"),
        ("Média Defesa", f"CALCULATE(AVERAGE(fct_pokemon_stats[defense]), {DEFAULT_ONLY})", "0.0", "Atributos"),
        ("Média Ataque Especial", f"CALCULATE(AVERAGE(fct_pokemon_stats[sp_attack]), {DEFAULT_ONLY})", "0.0", "Atributos"),
        ("Média Defesa Especial", f"CALCULATE(AVERAGE(fct_pokemon_stats[sp_defense]), {DEFAULT_ONLY})", "0.0", "Atributos"),
        ("Média Velocidade", f"CALCULATE(AVERAGE(fct_pokemon_stats[speed]), {DEFAULT_ONLY})", "0.0", "Atributos"),
        ("Maior Total", f"CALCULATE(MAX(fct_pokemon_stats[total]), {DEFAULT_ONLY})", "#,0", "Atributos"),
        ("Média Índice Ofensivo", f"CALCULATE(AVERAGE(fct_pokemon_stats[offensive_score]), {DEFAULT_ONLY})", "0.0", "Índices"),
        ("Média Índice Defensivo", f"CALCULATE(AVERAGE(fct_pokemon_stats[defensive_score]), {DEFAULT_ONLY})", "0.0", "Índices"),
        ("Média Fraquezas", f"CALCULATE(AVERAGE(fct_pokemon_stats[weaknesses]), {DEFAULT_ONLY})", "0.0", "Índices"),
        ("Média Resistências", f"CALCULATE(AVERAGE(fct_pokemon_stats[resistances]), {DEFAULT_ONLY})", "0.0", "Índices"),
    ],
    "dim_type": [
        # Usada na formatação condicional: cada barra de tipo recebe a cor oficial.
        ("Cor do Tipo", "SELECTEDVALUE(dim_type[type_color])", "", "Tipos"),
    ],
    "fct_type_defense": [
        ("Dano Médio Recebido", f"CALCULATE(AVERAGE(fct_type_defense[multiplier]), {DEFAULT_ONLY})", "0.00x", "Tipos"),
    ],
    "dim_type_effectiveness": [
        ("Multiplicador", "AVERAGE(dim_type_effectiveness[multiplier])", "0.0x", "Tipos"),
    ],
    "fct_evolution": [
        ("Ganho Médio na Evolução", "AVERAGE(fct_evolution[total_gain])", "0.0", "Evolução"),
    ],
}

DUCKDB_TO_TMDL = {
    "BOOLEAN": "boolean",
    "TINYINT": "int64",
    "SMALLINT": "int64",
    "INTEGER": "int64",
    "BIGINT": "int64",
    "DOUBLE": "double",
    "FLOAT": "double",
    "VARCHAR": "string",
}

IMAGE_COLUMNS = {("dim_pokemon", "sprite_url")}


def tag(*parts: str) -> str:
    """lineageTag determinístico: o mesmo objeto sempre recebe o mesmo id."""
    return str(uuid.uuid5(NAMESPACE, "/".join(parts)))


def quote(name: str) -> str:
    """Nomes com espaço/acento precisam de aspas simples no TMDL."""
    return name if name.replace("_", "").isalnum() and name.isascii() else f"'{name}'"


def column_block(table: str, name: str, duck_type: str) -> str:
    data_type = DUCKDB_TO_TMDL[duck_type]
    # Identificadores e códigos não devem ser somados automaticamente pelo Power BI.
    is_key = (
        name.endswith("_id")
        or "generation" in name
        or name.startswith("rank_")
        or name in {"slot", "stage", "min_level", "multiplier", "capture_rate"}
    )
    numeric = data_type in {"int64", "double"}
    lines = [
        f"\tcolumn {quote(name)}",
        f"\t\tdataType: {data_type}",
    ]
    if numeric:
        lines.append(f"\t\tformatString: {'0' if data_type == 'int64' else '0.00'}")
    lines += [
        f"\t\tlineageTag: {tag(table, name)}",
        f"\t\tsummarizeBy: {'sum' if numeric and not is_key else 'none'}",
        f"\t\tsourceColumn: {name}",
    ]
    if (table, name) in IMAGE_COLUMNS:
        lines.append("\t\tdataCategory: ImageUrl")
    lines += ["", "\t\tannotation SummarizationSetBy = Automatic", ""]
    return "\n".join(lines)


def measure_block(table: str, name: str, expr: str, fmt: str, folder: str) -> str:
    fmt_line = [f"\t\tformatString: {fmt}"] if fmt else []
    return "\n".join(
        [
            f"\tmeasure {quote(name)} = {expr}",
            *fmt_line,
            f"\t\tdisplayFolder: {folder}",
            f"\t\tlineageTag: {tag(table, 'measure', name)}",
            "",
        ]
    )


def table_tmdl(table: str, columns: list[tuple[str, str]]) -> str:
    parts = [f"table {table}", f"\tlineageTag: {tag(table)}", ""]
    for m in MEASURES.get(table, []):
        parts.append(measure_block(table, *m))
    for name, duck_type in columns:
        parts.append(column_block(table, name, duck_type))
    parts += [
        f"\tpartition {table} = m",
        "\t\tmode: import",
        "\t\tsource =",
        "\t\t\t\tlet",
        f'\t\t\t\t    Fonte = Parquet.Document(File.Contents(PastaGold & "\\{table}.parquet"))',
        "\t\t\t\tin",
        "\t\t\t\t    Fonte",
        "",
        "\tannotation PBI_ResultType = Table",
        "",
    ]
    return "\n".join(parts)


def relationships_tmdl() -> str:
    blocks = []
    for from_t, from_c, to_t, to_c, both in RELATIONSHIPS:
        lines = [f"relationship {tag('rel', from_t, from_c, to_t, to_c)}"]
        if both:
            lines.append("\tcrossFilteringBehavior: bothDirections")
        lines += [f"\tfromColumn: {from_t}.{from_c}", f"\ttoColumn: {to_t}.{to_c}", ""]
        blocks.append("\n".join(lines))
    return "\n".join(blocks)


def model_tmdl() -> str:
    refs = "\n".join(f"ref table {t}" for t in TABLES)
    return (
        "model Model\n"
        "\tculture: pt-BR\n"
        "\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
        "\tsourceQueryCulture: pt-BR\n"
        "\tdataAccessOptions\n"
        "\t\tlegacyRedirects\n"
        "\t\treturnErrorValuesAsNull\n"
        "\n"
        f"{refs}\n"
    )


def expressions_tmdl() -> str:
    # Parâmetro com a pasta dos Parquet. Em outro PC, altere em
    # Power BI > Transformar dados > Editar parâmetros.
    path = str(GOLD_DIR)
    return (
        f'expression PastaGold = "{path}" '
        'meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
        f"\tlineageTag: {tag('PastaGold')}\n"
        "\n"
        "\tannotation PBI_ResultType = Text\n"
    )


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\r\n")


def main() -> None:
    con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    if DEFINITION.exists():
        shutil.rmtree(DEFINITION)

    write(DEFINITION / "database.tmdl", "database\n\tcompatibilityLevel: 1600\n")
    write(DEFINITION / "model.tmdl", model_tmdl())
    write(DEFINITION / "expressions.tmdl", expressions_tmdl())
    write(DEFINITION / "relationships.tmdl", relationships_tmdl())
    for table in TABLES:
        cols = [(n, t) for n, t, *_ in con.sql(f"describe gold.{table}").fetchall()]
        write(DEFINITION / "tables" / f"{table}.tmdl", table_tmdl(table, cols))

    n_measures = sum(len(v) for v in MEASURES.values())
    print(f"Modelo gerado em {DEFINITION}")
    print(f"  {len(TABLES)} tabelas, {len(RELATIONSHIPS)} relacionamentos, {n_measures} medidas")


if __name__ == "__main__":
    main()
