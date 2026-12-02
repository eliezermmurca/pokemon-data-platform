"""Gera as páginas e visuais do relatório Power BI (formato PBIR, texto/JSON).

Por que gerar por código?
- O layout do dashboard fica versionado e revisável no Git.
- Recriar ou ajustar um visual é editar uma linha aqui, não arrastar no Power BI.

Uso (com o Power BI Desktop FECHADO, senão ele sobrescreve ao salvar):
    python bi/build_report.py
Depois abra bi/PokemonDataPlatform.pbip.
"""

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PAGES_DIR = ROOT / "PokemonDataPlatform.Report" / "definition" / "pages"

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
VISUAL_SCHEMA = f"{SCHEMA}/visualContainer/2.4.0/schema.json"
PAGE_SCHEMA = f"{SCHEMA}/page/2.1.0/schema.json"
PAGES_SCHEMA = f"{SCHEMA}/pagesMetadata/1.1.0/schema.json"


# ------------------------------------------------------------------ campos


def measure(table: str, name: str) -> dict:
    return {
        "field": {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}},
        "queryRef": f"{table}.{name}",
        "nativeQueryRef": name,
    }


def column(table: str, name: str, display: str | None = None) -> dict:
    proj = {
        "field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}},
        "queryRef": f"{table}.{name}",
        "nativeQueryRef": name,
    }
    if display:
        proj["displayName"] = display
    return proj


def literal(value: str) -> dict:
    return {"expr": {"Literal": {"Value": value}}}


# ------------------------------------------------------------------ visual


def visual(
    name: str,
    vtype: str,
    pos: tuple[int, int, int, int],
    roles: dict[str, list[dict]],
    title: str | None = None,
    sort: tuple[dict, str] | None = None,
    filters: list[dict] | None = None,
    objects: dict | None = None,
) -> dict:
    x, y, w, h = pos
    vis: dict = {
        "visualType": vtype,
        "query": {"queryState": {role: {"projections": projs} for role, projs in roles.items()}},
        "drillFilterOtherVisuals": True,
    }
    if sort:
        field, direction = sort
        vis["query"]["sortDefinition"] = {
            "sort": [{"field": field["field"], "direction": direction}],
            "isDefaultSort": True,
        }
    if objects:
        vis["objects"] = objects
    if title:
        vis["visualContainerObjects"] = {
            "title": [{"properties": {"show": literal("true"), "text": literal(f"'{title}'")}}]
        }
    container = {
        "$schema": VISUAL_SCHEMA,
        "name": name,
        "position": {"x": x, "y": y, "z": 0, "height": h, "width": w, "tabOrder": 0},
        "visual": vis,
    }
    if filters:
        container["filterConfig"] = {"filters": filters}
    return container


def top_n_filter(table: str, col: str, n: int) -> dict:
    """Filtro de visual: coluna <= n (usado nos rankings Top 10)."""
    return {
        "name": f"top_{col}",
        "field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": col}},
        "type": "Advanced",
        "filter": {
            "Version": 2,
            "From": [{"Name": "t", "Entity": table, "Type": 0}],
            "Where": [
                {
                    "Condition": {
                        "Comparison": {
                            "ComparisonKind": 4,  # menor ou igual
                            "Left": {"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": col}},
                            "Right": {"Literal": {"Value": f"{n}L"}},
                        }
                    }
                }
            ],
        },
    }


def default_only_filter() -> dict:
    """Filtro de visual: só formas padrão (is_default = true).

    Necessário em tabelas e dispersões que listam Pokémon linha a linha
    (as medidas já filtram sozinhas). Sem ele, megas e formas alternativas
    aparecem, e no ranking o rank vazio (BLANK) passaria no filtro "<= 10",
    porque o Power BI compara BLANK como 0.
    """
    return {
        "name": "only_default",
        "field": {"Column": {"Expression": {"SourceRef": {"Entity": "dim_pokemon"}}, "Property": "is_default"}},
        "type": "Categorical",
        "filter": {
            "Version": 2,
            "From": [{"Name": "d", "Entity": "dim_pokemon", "Type": 0}],
            "Where": [
                {
                    "Condition": {
                        "In": {
                            "Expressions": [
                                {"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": "is_default"}}
                            ],
                            "Values": [[{"Literal": {"Value": "true"}}]],
                        }
                    }
                }
            ],
        },
    }


# Eixo X como categoria (1, 2, 3...) em vez de escala contínua (0, 5, 10).
CATEGORICAL_AXIS = {"categoryAxis": [{"properties": {"axisType": literal("'Categorical'")}}]}

# Cor de cada barra = medida "Cor do Tipo" (cor oficial do tipo, vinda da gold).
TYPE_COLOR = {
    "dataPoint": [
        {
            "properties": {
                "fill": {
                    "solid": {
                        "color": {
                            "expr": {
                                "Measure": {
                                    "Expression": {"SourceRef": {"Entity": "dim_type"}},
                                    "Property": "Cor do Tipo",
                                }
                            }
                        }
                    }
                }
            },
            "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]},
        }
    ]
}

# ------------------------------------------------------------------ campos usados

QTD = measure("dim_pokemon", "Qtd Pokémon")
MEDIA_TOTAL = measure("fct_pokemon_stats", "Média Total")
GERACAO = column("dim_pokemon", "generation_number", "Geração")
CATEGORIA = column("dim_pokemon", "category", "Categoria")
TIPO = column("dim_type", "type_name", "Tipo")
NOME = column("dim_pokemon", "pokemon_name", "Pokémon")
SPRITE = column("dim_pokemon", "sprite_url", " ")


def card(name: str, x: int, m: dict, title: str) -> dict:
    return visual(name, "card", (x, 20, 236, 100), {"Values": [m]}, title=title)


def slicer(name: str, pos, field: dict, title: str) -> dict:
    return visual(name, "slicer", pos, {"Values": [field]}, title=title)


def ranking(name: str, x: int, score_col: str, rank_col: str, title: str) -> dict:
    rank = column("fct_pokemon_stats", rank_col, "#")
    return visual(
        name,
        "tableEx",
        (x, 20, 400, 680),
        {
            "Values": [
                rank,
                SPRITE,
                NOME,
                column("dim_pokemon", "type_combo", "Tipo"),
                column("fct_pokemon_stats", score_col, "Pontos"),
            ]
        },
        title=title,
        sort=(rank, "Ascending"),
        filters=[top_n_filter("fct_pokemon_stats", rank_col, 10), default_only_filter()],
    )


# ------------------------------------------------------------------ páginas

PAGES = {
    "visao_geral": (
        "Visão Geral",
        [
            card("card_qtd", 20, QTD, "Pokémon"),
            card("card_lend", 268, measure("dim_pokemon", "% Lendários e Míticos"), "Lendários e míticos"),
            card("card_media", 516, MEDIA_TOTAL, "Média de atributos (total)"),
            card("card_maior", 764, measure("fct_pokemon_stats", "Maior Total"), "Maior total"),
            card("card_duplo", 1012, measure("dim_pokemon", "% Tipos Duplos"), "Com dois tipos"),
            slicer("slc_geracao", (20, 132, 236, 270), GERACAO, "Geração"),
            slicer("slc_categoria", (20, 414, 236, 286), CATEGORIA, "Categoria"),
            visual(
                "col_geracao", "clusteredColumnChart", (268, 132, 488, 270),
                {"Category": [GERACAO], "Y": [QTD]},
                title="Pokémon por geração",
                objects=CATEGORICAL_AXIS,
            ),
            visual(
                "donut_categoria", "donutChart", (268, 414, 488, 286),
                {"Category": [CATEGORIA], "Y": [QTD]},
                title="Pokémon por categoria",
            ),
            visual(
                "bar_tipo", "clusteredBarChart", (768, 132, 492, 568),
                {"Category": [TIPO], "Y": [QTD]},
                title="Pokémon por tipo (primário ou secundário)",
                sort=(QTD, "Descending"),
                objects=TYPE_COLOR,
            ),
        ],
    ),
    "atributos_tipo": (
        "Atributos por Tipo",
        [
            slicer("slc_geracao2", (20, 20, 236, 330), GERACAO, "Geração"),
            slicer("slc_categoria2", (20, 362, 236, 338), CATEGORIA, "Categoria"),
            visual(
                "mtx_atributos", "pivotTable", (268, 20, 992, 420),
                {
                    "Rows": [TIPO],
                    "Values": [
                        measure("fct_pokemon_stats", "Média HP"),
                        measure("fct_pokemon_stats", "Média Ataque"),
                        measure("fct_pokemon_stats", "Média Defesa"),
                        measure("fct_pokemon_stats", "Média Ataque Especial"),
                        measure("fct_pokemon_stats", "Média Defesa Especial"),
                        measure("fct_pokemon_stats", "Média Velocidade"),
                        MEDIA_TOTAL,
                    ],
                },
                title="Média de atributos por tipo",
            ),
            visual(
                "bar_indices", "clusteredBarChart", (268, 452, 992, 248),
                {
                    "Category": [TIPO],
                    "Y": [
                        measure("fct_pokemon_stats", "Média Índice Ofensivo"),
                        measure("fct_pokemon_stats", "Média Índice Defensivo"),
                    ],
                },
                title="Índice ofensivo x defensivo por tipo",
            ),
        ],
    ),
    "lendarios": (
        "Lendários x Comuns",
        [
            visual(
                "col_categoria", "clusteredColumnChart", (20, 20, 620, 330),
                {
                    "Category": [CATEGORIA],
                    "Y": [
                        MEDIA_TOTAL,
                        measure("fct_pokemon_stats", "Média Índice Ofensivo"),
                        measure("fct_pokemon_stats", "Média Índice Defensivo"),
                    ],
                },
                title="Média de atributos por categoria",
            ),
            visual(
                "tbl_lendarios", "tableEx", (652, 20, 608, 330),
                {
                    "Values": [
                        SPRITE, NOME, CATEGORIA, GERACAO,
                        column("fct_pokemon_stats", "total", "Total"),
                    ]
                },
                title="Pokémon por total de atributos",
                sort=(column("fct_pokemon_stats", "total"), "Descending"),
                filters=[default_only_filter()],
            ),
            visual(
                "sct_of_def", "scatterChart", (20, 362, 1240, 338),
                {
                    "Category": [NOME],
                    "Series": [CATEGORIA],
                    "X": [measure("fct_pokemon_stats", "Média Índice Ofensivo")],
                    "Y": [measure("fct_pokemon_stats", "Média Índice Defensivo")],
                },
                title="Ofensivo x defensivo (cada ponto é um Pokémon)",
                filters=[default_only_filter()],
            ),
        ],
    ),
    "tipos_combinacoes": (
        "Tipos, Habilidades e Evoluções",
        [
            visual(
                "mtx_efetividade", "pivotTable", (20, 20, 620, 680),
                {
                    "Rows": [column("dim_type_effectiveness", "attacking_type", "Ataque")],
                    "Columns": [column("dim_type_effectiveness", "defending_type", "Defesa")],
                    "Values": [measure("dim_type_effectiveness", "Multiplicador")],
                },
                title="Efetividade de tipos (ataque x defesa)",
            ),
            visual(
                "tbl_combos", "tableEx", (652, 20, 608, 240),
                {
                    "Values": [
                        column("dim_pokemon", "type_combo", "Combinação"),
                        QTD,
                        MEDIA_TOTAL,
                        measure("fct_pokemon_stats", "Média Fraquezas"),
                    ]
                },
                title="Combinações de tipos",
                sort=(QTD, "Descending"),
            ),
            visual(
                "bar_habilidades", "clusteredBarChart", (652, 272, 296, 428),
                {"Category": [column("dim_ability", "ability_name", "Habilidade")], "Y": [QTD]},
                title="Habilidades mais comuns",
                sort=(QTD, "Descending"),
            ),
            visual(
                "col_evolucao", "clusteredColumnChart", (960, 272, 300, 428),
                {
                    "Category": [column("fct_evolution", "trigger", "Gatilho")],
                    "Y": [measure("fct_evolution", "Ganho Médio na Evolução")],
                },
                title="Ganho médio de atributos ao evoluir",
            ),
        ],
    ),
    "rankings": (
        "Rankings",
        [
            ranking("rk_total", 20, "total", "rank_total", "Top 10 total de atributos"),
            ranking("rk_ofensivo", 440, "offensive_score", "rank_offensive", "Top 10 ofensivos"),
            ranking("rk_defensivo", 860, "defensive_score", "rank_defensive", "Top 10 defensivos"),
        ],
    ),
}


def write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    if PAGES_DIR.exists():
        shutil.rmtree(PAGES_DIR)
    for page_name, (display, visuals) in PAGES.items():
        page_dir = PAGES_DIR / page_name
        write_json(
            page_dir / "page.json",
            {
                "$schema": PAGE_SCHEMA,
                "name": page_name,
                "displayName": display,
                "displayOption": "FitToPage",
                "height": 720,
                "width": 1280,
            },
        )
        for v in visuals:
            write_json(page_dir / "visuals" / v["name"] / "visual.json", v)
    write_json(
        PAGES_DIR / "pages.json",
        {"$schema": PAGES_SCHEMA, "pageOrder": list(PAGES), "activePageName": next(iter(PAGES))},
    )
    total = sum(len(v) for _, v in PAGES.values())
    print(f"Relatório gerado: {len(PAGES)} páginas, {total} visuais")


if __name__ == "__main__":
    main()
