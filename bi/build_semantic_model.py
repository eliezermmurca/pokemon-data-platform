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

# Tabelas da gold que entram no modelo (lidas dos Parquet). Os agregados
# (agg_*) ficam de fora: no Power BI as medidas DAX calculam o mesmo
# respeitando os filtros da página.
TABLES = [
    "dim_pokemon",
    "dim_type",
    "dim_ability",
    "dim_move",
    "dim_type_effectiveness",
    "fct_pokemon_stats",
    "fct_stat_long",
    "fct_type_defense",
    "fct_evolution",
    "bridge_pokemon_type",
    "bridge_pokemon_ability",
    "bridge_pokemon_move",
]

# Tabelas calculadas: existem só no Power BI (DAX), sem Parquet.
# nome -> (expressão DAX, [(coluna, tipo TMDL)])
CALCULATED_TABLES = {
    # Tabela de uma coluna que alimenta o botão "Incluir formas alternativas".
    # Ela não se relaciona com nada: a medida [Incluir Alternativas] lê o valor
    # escolhido e as demais medidas decidem se filtram só as formas padrão.
    "Opção Formas": (
        'DATATABLE("Incluir formas alternativas", STRING, {{"Não"}, {"Sim"}})',
        [("Incluir formas alternativas", "string")],
    ),
    # Cópia desconectada da lista de Pokémon para o Comparador: permite escolher
    # um segundo Pokémon (B) sem interferir no filtro do primeiro (A).
    "Comparar": (
        (
            "SELECTCOLUMNS(dim_pokemon,"
            ' "Pokémon B", dim_pokemon[display_name],'
            ' "pokemon_id_b", dim_pokemon[pokemon_id],'
            ' "Sprite B", dim_pokemon[sprite_url],'
            ' "Tipos B", dim_pokemon[type_combo])'
        ),
        [("Pokémon B", "string"), ("pokemon_id_b", "int64"), ("Sprite B", "string"), ("Tipos B", "string")],
    ),
}

# (tabela N, coluna) -> (tabela 1, coluna), filtro nos dois sentidos?
RELATIONSHIPS = [
    ("fct_pokemon_stats", "pokemon_id", "dim_pokemon", "pokemon_id", False),
    ("fct_stat_long", "pokemon_id", "dim_pokemon", "pokemon_id", False),
    ("fct_type_defense", "pokemon_id", "dim_pokemon", "pokemon_id", False),
    ("fct_evolution", "to_pokemon_id", "dim_pokemon", "pokemon_id", False),
    # Pontes: o filtro precisa "subir" da ponte para o Pokémon (bothDirections)
    # para que selecionar um tipo/habilidade filtre os Pokémon que o possuem.
    ("bridge_pokemon_type", "pokemon_id", "dim_pokemon", "pokemon_id", True),
    ("bridge_pokemon_type", "type_id", "dim_type", "type_id", False),
    ("bridge_pokemon_ability", "pokemon_id", "dim_pokemon", "pokemon_id", True),
    ("bridge_pokemon_ability", "ability_id", "dim_ability", "ability_id", False),
    # Golpes: sentido único (Pokémon -> golpes e golpe -> Pokémon que aprendem),
    # para não criar caminhos ambíguos com as pontes de tipo e habilidade.
    ("bridge_pokemon_move", "pokemon_id", "dim_pokemon", "pokemon_id", False),
    ("bridge_pokemon_move", "move_id", "dim_move", "move_id", False),
]

# Ordenação de colunas de texto por outra coluna (ex.: HP, Ataque... na ordem do jogo).
SORT_BY = {("fct_stat_long", "stat_label"): "stat_order"}

# Colunas carregadas mas escondidas (os rankings agora são medidas RANKX).
HIDDEN_PREFIXES = ("rank_",)

IMAGE_COLUMNS = {("dim_pokemon", "sprite_url"), ("Comparar", "Sprite B")}


def alt(expr: str) -> str:
    """Envolve uma expressão para respeitar o botão "Incluir formas alternativas".

    - Botão em "Não" (padrão): só entram Pokémon com is_default = TRUE.
    - Botão em "Sim": todas as formas (megas, regionais, Gigantamax...).
    KEEPFILTERS mantém qualquer outro filtro já aplicado em is_default.
    """
    return (
        "VAR _alt = [Incluir Alternativas] RETURN CALCULATE("
        f"{expr}, KEEPFILTERS(FILTER(ALL(dim_pokemon[is_default]), _alt || dim_pokemon[is_default])))"
    )


def rank(score_measure: str) -> str:
    """Posição dinâmica: RANKX recalcula com os filtros da página (geração,
    tipo, botão de formas). Pokémon sem valor (forma escondida) ficam em branco."""
    return (
        f"IF(NOT ISBLANK([{score_measure}]), "
        f"RANKX(ALLSELECTED(dim_pokemon), [{score_measure}], , DESC))"
    )


def from_default(col: str, agg: str = "SELECTEDVALUE") -> str:
    """Informação da espécie lida da forma padrão (Pokédex)."""
    return f"CALCULATE({agg}(dim_pokemon[{col}]), dim_pokemon[is_default] = TRUE())"


def stat_of_b(expr: str) -> str:
    """Mesma expressão, mas para o Pokémon B escolhido na tabela Comparar."""
    return (
        "VAR _b = SELECTEDVALUE(Comparar[pokemon_id_b]) RETURN IF(NOT ISBLANK(_b), "
        f"CALCULATE({expr}, REMOVEFILTERS(dim_pokemon), dim_pokemon[pokemon_id] = _b))"
    )


def only_one(expr: str) -> str:
    return f"IF(HASONEVALUE(dim_pokemon[pokemon_id]), {expr})"


# tabela -> [(nome, expressão DAX, formato, pasta)]
MEASURES = {
    "Opção Formas": [
        (
            "Incluir Alternativas",
            "SELECTEDVALUE('Opção Formas'[Incluir formas alternativas], \"Não\") = \"Sim\"",
            "",
            "Controle",
        ),
    ],
    "dim_pokemon": [
        ("Qtd Pokémon", alt("COUNTROWS(dim_pokemon)"), "#,0", "Contagens"),
        ("Qtd Lendários", 'CALCULATE([Qtd Pokémon], dim_pokemon[category] = "Lendário")', "#,0", "Contagens"),
        ("Qtd Míticos", 'CALCULATE([Qtd Pokémon], dim_pokemon[category] = "Mítico")', "#,0", "Contagens"),
        ("% Lendários e Míticos", "DIVIDE([Qtd Lendários] + [Qtd Míticos], [Qtd Pokémon])", "0.0%", "Contagens"),
        ("Qtd Tipos Duplos", "CALCULATE([Qtd Pokémon], dim_pokemon[is_single_type] = FALSE())", "#,0", "Contagens"),
        ("% Tipos Duplos", "DIVIDE([Qtd Tipos Duplos], [Qtd Pokémon])", "0.0%", "Contagens"),
        ("Qtd Formas", "COUNTROWS(dim_pokemon)", "#,0", "Pokédex"),
        ("Nº Pokédex", from_default("species_id", "MIN"), "0", "Pokédex"),
        ("Gênero", from_default("genus"), "", "Pokédex"),
        ("Descrição", from_default("flavor_text"), "", "Pokédex"),
        ("Linha Evolutiva", from_default("evolution_path"), "", "Pokédex"),
        ("Região", from_default("region"), "", "Pokédex"),
        ("Geração", from_default("generation_number", "MIN"), "0", "Pokédex"),
        ("Categoria", from_default("category"), "", "Pokédex"),
        ("Taxa de Captura", from_default("capture_rate", "MIN"), "0", "Pokédex"),
        # Medida não pode ter o mesmo nome de uma coluna (habitat), nem com outra caixa.
        ("Habitat da Espécie", from_default("habitat"), "", "Pokédex"),
    ],
    "fct_pokemon_stats": [
        ("Média Total", alt("AVERAGE(fct_pokemon_stats[total])"), "0.0", "Atributos"),
        ("Média HP", alt("AVERAGE(fct_pokemon_stats[hp])"), "0.0", "Atributos"),
        ("Média Ataque", alt("AVERAGE(fct_pokemon_stats[attack])"), "0.0", "Atributos"),
        ("Média Defesa", alt("AVERAGE(fct_pokemon_stats[defense])"), "0.0", "Atributos"),
        ("Média Ataque Especial", alt("AVERAGE(fct_pokemon_stats[sp_attack])"), "0.0", "Atributos"),
        ("Média Defesa Especial", alt("AVERAGE(fct_pokemon_stats[sp_defense])"), "0.0", "Atributos"),
        ("Média Velocidade", alt("AVERAGE(fct_pokemon_stats[speed])"), "0.0", "Atributos"),
        ("Maior Total", alt("MAX(fct_pokemon_stats[total])"), "#,0", "Atributos"),
        ("Média Índice Ofensivo", alt("AVERAGE(fct_pokemon_stats[offensive_score])"), "0.0", "Índices"),
        ("Média Índice Defensivo", alt("AVERAGE(fct_pokemon_stats[defensive_score])"), "0.0", "Índices"),
        ("Média Fraquezas", alt("AVERAGE(fct_pokemon_stats[weaknesses])"), "0.0", "Índices"),
        ("Média Resistências", alt("AVERAGE(fct_pokemon_stats[resistances])"), "0.0", "Índices"),
        # Valores por Pokémon (somados) usados nas tabelas e nos rankings.
        ("Total Atributos", alt("SUM(fct_pokemon_stats[total])"), "#,0", "Rankings"),
        ("Índice Ofensivo", alt("SUM(fct_pokemon_stats[offensive_score])"), "#,0", "Rankings"),
        ("Índice Defensivo", alt("SUM(fct_pokemon_stats[defensive_score])"), "#,0", "Rankings"),
        ("Posição Total", rank("Total Atributos"), "0", "Rankings"),
        ("Posição Ofensivo", rank("Índice Ofensivo"), "0", "Rankings"),
        ("Posição Defensivo", rank("Índice Defensivo"), "0", "Rankings"),
        ("Total A", only_one("SUM(fct_pokemon_stats[total])"), "#,0", "Comparador"),
        ("Total B", stat_of_b("SUM(fct_pokemon_stats[total])"), "#,0", "Comparador"),
    ],
    "fct_stat_long": [
        ("Valor Atributo", "SUM(fct_stat_long[base_stat])", "#,0", "Atributos"),
        ("Atributo A", only_one("SUM(fct_stat_long[base_stat])"), "#,0", "Comparador"),
        ("Atributo B", stat_of_b("SUM(fct_stat_long[base_stat])"), "#,0", "Comparador"),
    ],
    "dim_type": [
        # Usada na formatação condicional: cada barra de tipo recebe a cor oficial.
        ("Cor do Tipo", "SELECTEDVALUE(dim_type[type_color])", "", "Tipos"),
    ],
    "fct_type_defense": [
        ("Dano Médio Recebido", alt("AVERAGE(fct_type_defense[multiplier])"), "0.00x", "Tipos"),
        ("Dano Recebido", "AVERAGE(fct_type_defense[multiplier])", "0.##x", "Tipos"),
        ("Dano A", only_one("AVERAGE(fct_type_defense[multiplier])"), "0.##x", "Comparador"),
        ("Dano B", stat_of_b("AVERAGE(fct_type_defense[multiplier])"), "0.##x", "Comparador"),
    ],
    "dim_type_effectiveness": [
        ("Multiplicador", "AVERAGE(dim_type_effectiveness[multiplier])", "0.0x", "Tipos"),
    ],
    "fct_evolution": [
        ("Ganho Médio na Evolução", "AVERAGE(fct_evolution[total_gain])", "0.0", "Evolução"),
    ],
    "dim_move": [
        ("Qtd Golpes", "COUNTROWS(dim_move)", "#,0", "Golpes"),
        ("Poder Médio", "AVERAGE(dim_move[power])", "0.0", "Golpes"),
        ("Precisão Média", "AVERAGE(dim_move[accuracy])", "0.0", "Golpes"),
        (
            "Cor do Tipo Golpe",
            "LOOKUPVALUE(dim_type[type_color], dim_type[type_name], SELECTEDVALUE(dim_move[type_name]))",
            "",
            "Golpes",
        ),
    ],
    "bridge_pokemon_move": [
        ("Qtd Pokémon que Aprendem", alt("DISTINCTCOUNT(bridge_pokemon_move[pokemon_id])"), "#,0", "Golpes"),
        ("Qtd Golpes Aprendidos", alt("DISTINCTCOUNT(bridge_pokemon_move[move_id])"), "#,0", "Golpes"),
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


def tag(*parts: str) -> str:
    """lineageTag determinístico: o mesmo objeto sempre recebe o mesmo id."""
    return str(uuid.uuid5(NAMESPACE, "/".join(parts)))


def quote(name: str) -> str:
    """Nomes com espaço/acento precisam de aspas simples no TMDL."""
    return name if name.replace("_", "").isalnum() and name.isascii() else f"'{name}'"


def column_block(table: str, name: str, data_type: str, calculated: bool = False) -> str:
    # Identificadores e códigos não devem ser somados automaticamente pelo Power BI.
    is_key = (
        name.endswith(("_id", "_id_b"))
        or "generation" in name
        or name.startswith("rank_")
        or name in {"slot", "stage", "min_level", "multiplier", "capture_rate", "stat_order",
                    "level_learned_at", "priority", "accuracy", "power", "pp"}
    )
    numeric = data_type in {"int64", "double"}
    lines = [
        f"\tcolumn {quote(name)}",
        f"\t\tdataType: {data_type}",
    ]
    if numeric:
        lines.append(f"\t\tformatString: {'0' if data_type == 'int64' else '0.00'}")
    if name.startswith(HIDDEN_PREFIXES):
        lines.append("\t\tisHidden")
    lines += [
        f"\t\tlineageTag: {tag(table, name)}",
        f"\t\tsummarizeBy: {'sum' if numeric and not is_key else 'none'}",
    ]
    if calculated:
        # Coluna de tabela calculada: o nome vem da própria expressão DAX.
        lines += ["\t\tisNameInferred", f"\t\tsourceColumn: [{name}]"]
    else:
        lines.append(f"\t\tsourceColumn: {name}")
    if (table, name) in SORT_BY:
        lines.append(f"\t\tsortByColumn: {SORT_BY[(table, name)]}")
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


def table_header(table: str) -> list[str]:
    parts = [f"table {quote(table)}", f"\tlineageTag: {tag(table)}", ""]
    for m in MEASURES.get(table, []):
        parts.append(measure_block(table, *m))
    return parts


def table_tmdl(table: str, columns: list[tuple[str, str]]) -> str:
    parts = table_header(table)
    for name, duck_type in columns:
        parts.append(column_block(table, name, DUCKDB_TO_TMDL[duck_type]))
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


def calculated_table_tmdl(table: str, expr: str, columns: list[tuple[str, str]]) -> str:
    parts = table_header(table)
    for name, data_type in columns:
        parts.append(column_block(table, name, data_type, calculated=True))
    parts += [
        f"\tpartition {quote(table)} = calculated",
        "\t\tmode: import",
        f"\t\tsource = {expr}",
        "",
        "\tannotation PBI_Id = " + tag(table, "pbi").replace("-", ""),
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
    refs = "\n".join(f"ref table {quote(t)}" for t in [*TABLES, *CALCULATED_TABLES])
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


def check_names(table: str, columns: list[str]) -> None:
    """O Power BI recusa medida com o mesmo nome de uma coluna da tabela
    (sem diferenciar maiúsculas). Falhar aqui é melhor que um erro ao abrir."""
    cols = {c.lower() for c in columns}
    clash = [m[0] for m in MEASURES.get(table, []) if m[0].lower() in cols]
    if clash:
        raise ValueError(f"Medidas com nome de coluna em {table}: {clash}")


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
        check_names(table, [n for n, _ in cols])
        write(DEFINITION / "tables" / f"{table}.tmdl", table_tmdl(table, cols))
    for table, (expr, cols) in CALCULATED_TABLES.items():
        write(DEFINITION / "tables" / f"{table}.tmdl", calculated_table_tmdl(table, expr, cols))

    n_tables = len(TABLES) + len(CALCULATED_TABLES)
    n_measures = sum(len(v) for v in MEASURES.values())
    print(f"Modelo gerado em {DEFINITION}")
    print(f"  {n_tables} tabelas, {len(RELATIONSHIPS)} relacionamentos, {n_measures} medidas")


if __name__ == "__main__":
    main()
