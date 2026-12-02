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


def _ref(table: str, name: str, kind: str = "Column", source: str | None = None) -> dict:
    ref = {"Source": source} if source else {"Entity": table}
    return {kind: {"Expression": {"SourceRef": ref}, "Property": name}}


def measure(table: str, name: str, display: str | None = None) -> dict:
    proj = {"field": _ref(table, name, "Measure"), "queryRef": f"{table}.{name}", "nativeQueryRef": name}
    if display:
        proj["displayName"] = display
    return proj


def column(table: str, name: str, display: str | None = None) -> dict:
    proj = {"field": _ref(table, name), "queryRef": f"{table}.{name}", "nativeQueryRef": name}
    if display:
        proj["displayName"] = display
    return proj


def literal(value: str) -> dict:
    return {"expr": {"Literal": {"Value": value}}}


# ------------------------------------------------------------------ filtros


def in_condition(table: str, col: str, value: str) -> dict:
    """Filtro "coluna IN (valor)" no formato de consulta do Power BI.
    value já vem no formato literal: 'texto' (com aspas) ou true/false."""
    return {
        "Version": 2,
        "From": [{"Name": "s", "Entity": table, "Type": 0}],
        "Where": [
            {
                "Condition": {
                    "In": {
                        "Expressions": [_ref(table, col, source="s")],
                        "Values": [[{"Literal": {"Value": value}}]],
                    }
                }
            }
        ],
    }


def default_only_filter() -> dict:
    """Filtro de visual: só formas padrão (is_default = true).

    Usado onde o conteúdo é da espécie e não da forma (ex.: lista de golpes
    da Pokédex, já que as formas compartilham quase todo o moveset)."""
    return {
        "name": "only_default",
        "field": _ref("dim_pokemon", "is_default"),
        "type": "Categorical",
        "filter": in_condition("dim_pokemon", "is_default", "true"),
    }


def top_rank_filter(rank_measure: str, n: int = 10) -> dict:
    """Filtro de visual por MEDIDA: 0 < [Posição] <= n.

    A posição vem de RANKX (calculada na hora, respeitando geração, tipo e o
    botão de formas). O "> 0" evita que posições em branco passem, porque o
    Power BI compara BLANK como 0."""

    def cmp(kind: int, value: str) -> dict:
        return {
            "Comparison": {
                "ComparisonKind": kind,  # 1 = maior que, 4 = menor ou igual
                "Left": _ref("fct_pokemon_stats", rank_measure, "Measure", source="f"),
                "Right": {"Literal": {"Value": value}},
            }
        }

    return {
        "name": f"top_{rank_measure.split()[-1].lower()}",
        "field": _ref("fct_pokemon_stats", rank_measure, "Measure"),
        "type": "Advanced",
        "filter": {
            "Version": 2,
            "From": [{"Name": "f", "Entity": "fct_pokemon_stats", "Type": 0}],
            "Where": [{"Condition": {"And": {"Left": cmp(1, "0L"), "Right": cmp(4, f"{n}L")}}}],
        },
    }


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
    sync_group: str | None = None,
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
    objects = dict(objects or {})
    # Sem linha de total: em listas de Pokémon/golpes ela soma coisas sem sentido.
    if vtype == "tableEx":
        objects.setdefault("total", [{"properties": {"totals": literal("false")}}])
    if vtype == "pivotTable":
        objects.setdefault(
            "subTotals",
            [{"properties": {"rowSubtotals": literal("false"), "columnSubtotals": literal("false")}}],
        )
    if objects:
        vis["objects"] = objects
    if sync_group:
        # Segmentações do mesmo grupo ficam sincronizadas entre as páginas.
        vis["syncGroup"] = {"groupName": sync_group, "fieldChanges": True, "filterChanges": True}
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


# Eixo X como categoria (1, 2, 3...) em vez de escala contínua (0, 5, 10).
CATEGORICAL_AXIS = {"categoryAxis": [{"properties": {"axisType": literal("'Categorical'")}}]}


def color_by(table: str, measure_name: str) -> dict:
    """Cor de cada barra = valor (hex) de uma medida, ex.: cor oficial do tipo."""
    return {
        "dataPoint": [
            {
                "properties": {"fill": {"solid": {"color": {"expr": _ref(table, measure_name, "Measure")}}}},
                "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]},
            }
        ]
    }


TYPE_COLOR = color_by("dim_type", "Cor do Tipo")
MOVE_TYPE_COLOR = color_by("dim_move", "Cor do Tipo Golpe")

# ------------------------------------------------------------------ campos usados

QTD = measure("dim_pokemon", "Qtd Pokémon")
MEDIA_TOTAL = measure("fct_pokemon_stats", "Média Total")
TOTAL = measure("fct_pokemon_stats", "Total Atributos", "Total")
GERACAO = column("dim_pokemon", "generation_number", "Geração")
CATEGORIA = column("dim_pokemon", "category", "Categoria")
TIPO = column("dim_type", "type_name", "Tipo")
NOME = column("dim_pokemon", "display_name", "Pokémon")
TIPOS = column("dim_pokemon", "type_combo", "Tipos")
SPRITE = column("dim_pokemon", "sprite_url", " ")
STAT = column("fct_stat_long", "stat_label", "Atributo")
TIPO_GOLPE = column("dim_move", "type_name", "Tipo")


def card(name: str, pos, m: dict, title: str) -> dict:
    if isinstance(pos, int):
        pos = (pos, 20, 236, 100)
    return visual(name, "card", pos, {"Values": [m]}, title=title)


def slicer(name: str, pos, field: dict, title: str, dropdown: bool = False, default: str | None = None) -> dict:
    objects: dict = {}
    if dropdown:
        objects["data"] = [{"properties": {"mode": literal("'Dropdown'")}}]
        objects["selection"] = [{"properties": {"strictSingleSelect": literal("true")}}]
    if default:
        # Seleção inicial gravada na própria segmentação.
        table = field["field"]["Column"]["Expression"]["SourceRef"]["Entity"]
        col = field["field"]["Column"]["Property"]
        objects["general"] = [{"properties": {"filter": {"filter": in_condition(table, col, f"'{default}'")}}}]
    return visual(name, "slicer", pos, {"Values": [field]}, title=title, objects=objects or None)


def toggle(name: str, pos) -> dict:
    """Botão "Incluir formas alternativas" (Não/Sim), sincronizado entre páginas.

    Nada selecionado equivale a "Não": a medida [Incluir Alternativas] usa
    "Não" como padrão, então o relatório abre mostrando só as formas padrão."""
    return visual(
        name,
        "slicer",
        pos,
        {"Values": [column("Opção Formas", "Incluir formas alternativas")]},
        title="Incluir formas alternativas (megas, regionais...)",
        objects={"selection": [{"properties": {"strictSingleSelect": literal("true")}}]},
        sync_group="formas",
    )


def ranking(name: str, x: int, score: str, rank_measure: str, title: str) -> dict:
    rank = measure("fct_pokemon_stats", rank_measure, "#")
    return visual(
        name,
        "tableEx",
        (x, 20, 324, 680),
        {"Values": [rank, SPRITE, NOME, TIPOS, measure("fct_pokemon_stats", score, "Pontos")]},
        title=title,
        sort=(rank, "Ascending"),
        filters=[top_rank_filter(rank_measure)],
    )


# ------------------------------------------------------------------ páginas
# nome -> (título, visuais, altura da página)

PAGES = {
    "visao_geral": (
        "Visão Geral",
        [
            card("card_qtd", 20, QTD, "Pokémon"),
            card("card_lend", 268, measure("dim_pokemon", "% Lendários e Míticos"), "Lendários e míticos"),
            card("card_media", 516, MEDIA_TOTAL, "Média de atributos (total)"),
            card("card_maior", 764, measure("fct_pokemon_stats", "Maior Total"), "Maior total"),
            card("card_duplo", 1012, measure("dim_pokemon", "% Tipos Duplos"), "Com dois tipos"),
            toggle("tgl_formas", (20, 132, 236, 110)),
            slicer("slc_geracao", (20, 254, 236, 250), GERACAO, "Geração"),
            slicer("slc_categoria", (20, 516, 236, 184), CATEGORIA, "Categoria"),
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
        720,
    ),
    "atributos_tipo": (
        "Atributos por Tipo",
        [
            toggle("tgl_formas", (20, 20, 236, 110)),
            slicer("slc_geracao2", (20, 142, 236, 300), GERACAO, "Geração"),
            slicer("slc_categoria2", (20, 454, 236, 246), CATEGORIA, "Categoria"),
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
        720,
    ),
    "lendarios": (
        "Lendários x Comuns",
        [
            toggle("tgl_formas", (20, 20, 236, 110)),
            slicer("slc_geracao3", (20, 142, 236, 208), GERACAO, "Geração"),
            visual(
                "col_categoria", "clusteredColumnChart", (268, 20, 480, 330),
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
            # Linhas sem valor na medida (formas escondidas pelo botão) somem sozinhas.
            visual(
                "tbl_lendarios", "tableEx", (760, 20, 500, 330),
                {"Values": [SPRITE, NOME, CATEGORIA, GERACAO, TOTAL]},
                title="Pokémon por total de atributos",
                sort=(TOTAL, "Descending"),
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
            ),
        ],
        720,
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
            toggle("tgl_formas", (652, 20, 608, 100)),
            visual(
                "tbl_combos", "tableEx", (652, 132, 608, 200),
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
                "bar_habilidades", "clusteredBarChart", (652, 344, 296, 356),
                {"Category": [column("dim_ability", "ability_display", "Habilidade")], "Y": [QTD]},
                title="Habilidades mais comuns",
                sort=(QTD, "Descending"),
            ),
            visual(
                "col_evolucao", "clusteredColumnChart", (960, 344, 300, 356),
                {
                    "Category": [column("fct_evolution", "trigger", "Gatilho")],
                    "Y": [measure("fct_evolution", "Ganho Médio na Evolução")],
                },
                title="Ganho médio de atributos ao evoluir",
            ),
        ],
        720,
    ),
    "rankings": (
        "Rankings",
        [
            toggle("tgl_formas", (20, 20, 236, 110)),
            slicer("slc_geracao4", (20, 142, 236, 270), GERACAO, "Geração"),
            slicer("slc_tipo4", (20, 424, 236, 276), TIPO, "Tipo"),
            ranking("rk_total", 268, "Total Atributos", "Posição Total", "Top 10 total de atributos"),
            ranking("rk_ofensivo", 602, "Índice Ofensivo", "Posição Ofensivo", "Top 10 ofensivos"),
            ranking("rk_defensivo", 936, "Índice Defensivo", "Posição Defensivo", "Top 10 defensivos"),
        ],
        720,
    ),
    "pokedex": (
        "Pokédex",
        [
            slicer(
                "slc_especie", (20, 20, 260, 80), column("dim_pokemon", "species_display", "Pokémon"),
                "Escolha o Pokémon", dropdown=True, default="Charizard",
            ),
            card("card_numero", (292, 20, 110, 80), measure("dim_pokemon", "Nº Pokédex"), "Nº"),
            card("card_genero", (414, 20, 280, 80), measure("dim_pokemon", "Gênero"), "Espécie"),
            card("card_regiao", (706, 20, 130, 80), measure("dim_pokemon", "Região"), "Região"),
            card("card_categoria", (848, 20, 130, 80), measure("dim_pokemon", "Categoria"), "Categoria"),
            card("card_captura", (990, 20, 120, 80), measure("dim_pokemon", "Taxa de Captura"), "Captura"),
            card("card_habitat", (1122, 20, 138, 80), measure("dim_pokemon", "Habitat da Espécie"), "Habitat"),
            # Textos longos em cartões de largura total, um por linha, para não cortar.
            visual(
                "mrc_descricao", "multiRowCard", (20, 112, 1240, 64),
                {"Values": [measure("dim_pokemon", "Descrição", "Descrição da Pokédex")]},
            ),
            visual(
                "mrc_evolucao", "multiRowCard", (20, 184, 1240, 64),
                {"Values": [measure("dim_pokemon", "Linha Evolutiva")]},
            ),
            visual(
                "tbl_formas", "tableEx", (20, 254, 620, 330),
                {
                    "Values": [
                        SPRITE,
                        column("dim_pokemon", "display_name", "Forma"),
                        column("dim_pokemon", "form_label", "Tipo de forma"),
                        TIPOS,
                        column("dim_pokemon", "height_m", "Altura (m)"),
                        column("dim_pokemon", "weight_kg", "Peso (kg)"),
                    ]
                },
                title="Formas (padrão e alternativas)",
            ),
            visual(
                "bar_stats", "clusteredBarChart", (652, 254, 608, 330),
                {
                    "Category": [STAT],
                    "Series": [column("dim_pokemon", "display_name", "Forma")],
                    "Y": [measure("fct_stat_long", "Valor Atributo", "Valor")],
                },
                title="Atributos base por forma",
                sort=(STAT, "Ascending"),
            ),
            visual(
                "tbl_habilidades", "tableEx", (20, 596, 620, 290),
                {
                    "Values": [
                        column("dim_pokemon", "display_name", "Forma"),
                        column("dim_ability", "ability_display", "Habilidade"),
                        column("bridge_pokemon_ability", "hidden_label", "Tipo"),
                        column("dim_ability", "short_effect", "Efeito"),
                    ]
                },
                title="Habilidades",
            ),
            visual(
                "mtx_fraquezas", "pivotTable", (652, 596, 608, 600),
                {
                    "Rows": [column("fct_type_defense", "attacking_type", "Tipo do ataque")],
                    "Columns": [column("dim_pokemon", "display_name", "Forma")],
                    "Values": [measure("fct_type_defense", "Dano Recebido")],
                },
                title="Dano recebido por tipo de ataque (2x = fraqueza, 0.5x = resistência)",
            ),
            visual(
                "col_golpes_tipo", "clusteredColumnChart", (20, 898, 620, 298),
                {"Category": [TIPO_GOLPE], "Y": [measure("bridge_pokemon_move", "Qtd Golpes Aprendidos", "Golpes")]},
                title="Golpes que pode aprender, por tipo",
                sort=(measure("bridge_pokemon_move", "Qtd Golpes Aprendidos"), "Descending"),
                filters=[default_only_filter()],
                objects=MOVE_TYPE_COLOR,
            ),
            visual(
                "tbl_golpes", "tableEx", (20, 1208, 1240, 560),
                {
                    "Values": [
                        column("dim_move", "move_display", "Golpe"),
                        TIPO_GOLPE,
                        column("dim_move", "damage_class_pt", "Classe"),
                        column("dim_move", "power", "Poder"),
                        column("dim_move", "accuracy", "Precisão"),
                        column("dim_move", "pp", "PP"),
                        column("bridge_pokemon_move", "learn_method_pt", "Como aprende"),
                        column("bridge_pokemon_move", "level_learned_at", "Nível"),
                    ]
                },
                title="Golpes que pode aprender (forma padrão)",
                sort=(column("bridge_pokemon_move", "learn_method_pt"), "Ascending"),
                filters=[default_only_filter()],
            ),
        ],
        1790,
    ),
    "golpes": (
        "Golpes",
        [
            toggle("tgl_formas", (20, 20, 236, 110)),
            slicer("slc_tipo_golpe", (20, 142, 236, 300), TIPO_GOLPE, "Tipo do golpe"),
            slicer("slc_classe", (20, 454, 236, 120), column("dim_move", "damage_class_pt", "Classe"), "Classe"),
            slicer("slc_ger_golpe", (20, 586, 236, 114), column("dim_move", "generation_number", "Geração"), "Geração"),
            card("card_golpes", 268, measure("dim_move", "Qtd Golpes"), "Golpes"),
            card("card_poder", 516, measure("dim_move", "Poder Médio"), "Poder médio"),
            card("card_precisao", 764, measure("dim_move", "Precisão Média"), "Precisão média"),
            card("card_aprendem", 1012, measure("bridge_pokemon_move", "Qtd Pokémon que Aprendem"), "Pokémon que aprendem"),
            visual(
                "col_golpes_tipo", "clusteredColumnChart", (268, 132, 620, 260),
                {"Category": [TIPO_GOLPE], "Y": [measure("dim_move", "Qtd Golpes")]},
                title="Golpes por tipo",
                sort=(measure("dim_move", "Qtd Golpes"), "Descending"),
                objects=MOVE_TYPE_COLOR,
            ),
            visual(
                "donut_classe", "donutChart", (900, 132, 360, 260),
                {"Category": [column("dim_move", "damage_class_pt", "Classe")], "Y": [measure("dim_move", "Qtd Golpes")]},
                title="Golpes por classe",
            ),
            visual(
                "tbl_golpes_poder", "tableEx", (268, 404, 992, 296),
                {
                    "Values": [
                        column("dim_move", "move_display", "Golpe"),
                        TIPO_GOLPE,
                        column("dim_move", "damage_class_pt", "Classe"),
                        column("dim_move", "power", "Poder"),
                        column("dim_move", "accuracy", "Precisão"),
                        column("dim_move", "pp", "PP"),
                        measure("bridge_pokemon_move", "Qtd Pokémon que Aprendem", "Aprendem"),
                        column("dim_move", "short_effect", "Efeito"),
                    ]
                },
                title="Golpes (ordenados por poder)",
                sort=(column("dim_move", "power"), "Descending"),
            ),
        ],
        720,
    ),
    "comparador": (
        "Comparador",
        [
            slicer(
                "slc_a", (20, 20, 300, 80), NOME, "Pokémon A", dropdown=True, default="Charizard",
            ),
            slicer(
                "slc_b", (340, 20, 300, 80), column("Comparar", "Pokémon B", "Pokémon B"), "Pokémon B",
                dropdown=True, default="Blastoise",
            ),
            card("card_total_a", (660, 20, 290, 100), measure("fct_pokemon_stats", "Total A"), "Total A"),
            card("card_total_b", (970, 20, 290, 100), measure("fct_pokemon_stats", "Total B"), "Total B"),
            visual(
                "tbl_a", "tableEx", (20, 112, 300, 150), {"Values": [SPRITE, NOME, TIPOS]}, title="A",
            ),
            visual(
                "tbl_b", "tableEx", (340, 112, 300, 150),
                {
                    "Values": [
                        column("Comparar", "Sprite B", " "),
                        column("Comparar", "Pokémon B", "Pokémon"),
                        column("Comparar", "Tipos B", "Tipos"),
                    ]
                },
                title="B",
            ),
            visual(
                "bar_cmp", "clusteredBarChart", (20, 274, 620, 426),
                {
                    "Category": [STAT],
                    "Y": [measure("fct_stat_long", "Atributo A", "A"), measure("fct_stat_long", "Atributo B", "B")],
                },
                title="Atributos base: A x B",
                sort=(STAT, "Ascending"),
            ),
            visual(
                "bar_dano", "clusteredBarChart", (660, 132, 600, 568),
                {
                    "Category": [column("fct_type_defense", "attacking_type", "Tipo do ataque")],
                    "Y": [measure("fct_type_defense", "Dano A", "A"), measure("fct_type_defense", "Dano B", "B")],
                },
                title="Dano recebido por tipo de ataque: A x B",
            ),
        ],
        720,
    ),
}


def write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    if PAGES_DIR.exists():
        shutil.rmtree(PAGES_DIR)
    for page_name, (display, visuals, height) in PAGES.items():
        page_dir = PAGES_DIR / page_name
        write_json(
            page_dir / "page.json",
            {
                "$schema": PAGE_SCHEMA,
                "name": page_name,
                "displayName": display,
                # Páginas altas (Pokédex) rolam na vertical; as demais cabem na tela.
                "displayOption": "FitToPage" if height == 720 else "FitToWidth",
                "height": height,
                "width": 1280,
            },
        )
        for v in visuals:
            write_json(page_dir / "visuals" / v["name"] / "visual.json", v)
    write_json(
        PAGES_DIR / "pages.json",
        {"$schema": PAGES_SCHEMA, "pageOrder": list(PAGES), "activePageName": next(iter(PAGES))},
    )
    total = sum(len(v) for _, v, _ in PAGES.values())
    print(f"Relatório gerado: {len(PAGES)} páginas, {total} visuais")


if __name__ == "__main__":
    main()
