"""Formas (geração em que estrearam), famílias/efeitos de golpes e itens."""

import polars as pl

from pokemon_platform.ingestion.parsers import (
    flatten_evolution_chain,
    parse_encounters,
    parse_item,
    parse_nature,
    parse_pokemon_form,
)
from pokemon_platform.transformation.silver import (
    build_items,
    build_move_meta,
    build_natures,
    build_pokemon_forms,
    describe_evolution,
    move_family,
)

RATTATA_ALOLA_FORM = {
    "id": 10091, "name": "rattata-alola", "form_name": "alola", "is_default": True,
    "is_mega": False, "is_battle_only": False,
    "pokemon": {"name": "rattata-alola", "url": "https://pokeapi.co/api/v2/pokemon/10091/"},
    "version_group": {"name": "sun-moon", "url": "https://pokeapi.co/api/v2/version-group/17/"},
}


def test_parse_pokemon_form():
    row = parse_pokemon_form(RATTATA_ALOLA_FORM)
    assert row["pokemon_id"] == 10091
    assert row["version_group"] == "sun-moon"
    assert row["form_name"] == "alola"


def test_build_pokemon_forms_traz_geracao_da_forma():
    forms = pl.DataFrame([
        parse_pokemon_form(RATTATA_ALOLA_FORM),
        # forma cosmética extra do mesmo Pokémon: deve ficar a padrão
        {**parse_pokemon_form(RATTATA_ALOLA_FORM), "id": 99999, "is_default": False,
         "version_group": "red-blue"},
    ])
    vgs = pl.DataFrame({"name": ["sun-moon", "red-blue"], "generation": ["generation-vii", "generation-i"]})
    out = build_pokemon_forms(forms, vgs)
    assert out.height == 1
    assert out.row(0, named=True)["form_generation"] == 7


def test_move_family_pelo_nome():
    assert move_family("mega-punch") == "Soco"
    assert move_family("high-jump-kick") == "Chute"
    assert move_family("thunder-fang") == "Mordida"
    assert move_family("tackle") is None


def test_build_move_meta_marcacoes():
    moves = pl.DataFrame({
        "move_name": ["giga-drain", "double-edge"], "ailment": ["none", "none"],
        "flinch_chance": [0, 0], "drain": [50, -33], "healing": [0, 0],
        "crit_rate": [0, 0], "max_hits": [None, None],
    })
    out = build_move_meta(moves).to_dicts()
    assert out[0]["drains"] and not out[0]["recoil"]
    assert out[1]["recoil"] and not out[1]["drains"]
    assert out[0]["ailment_pt"] is None


def test_parse_item_e_bolso():
    item = parse_item({
        "id": 1, "name": "oran-berry", "category": {"name": "medicine"}, "fling_power": 10,
        "effect_entries": [{"language": {"name": "en"}, "short_effect": "Heals 10 HP."}],
        "flavor_text_entries": [], "sprites": {"default": "https://x/oran.png"},
        "attributes": [{"name": "holdable"}],
        "held_by_pokemon": [{"pokemon": {"url": "https://pokeapi.co/api/v2/pokemon/16/"}}],
    })
    assert item["held_by"] == [{"item_id": 1, "pokemon_id": 16}]
    assert item["attributes"] == [{"item_id": 1, "attribute": "holdable"}]
    items = pl.DataFrame([{k: v for k, v in item.items() if k not in ("attributes", "held_by")}])
    cats = pl.DataFrame({"id": [1], "name": ["medicine"], "pocket": ["medicine"]})
    row = build_items(items, cats).row(0, named=True)
    assert (row["item_display"], row["pocket_pt"]) == ("Oran Berry", "Remédios")


def test_parse_encounters_resume_por_area_jogo_e_metodo():
    ref = lambda n: {"name": n, "url": ""}
    payload = {"url": "https://pokeapi.co/api/v2/pokemon/19/encounters", "data": [{
        "location_area": ref("kanto-route-1-area"),
        "version_details": [{"version": ref("red"), "max_chance": 50, "encounter_details": [
            {"min_level": 2, "max_level": 3, "chance": 35, "method": ref("walk"), "condition_values": []},
            {"min_level": 4, "max_level": 4, "chance": 15, "method": ref("walk"),
             "condition_values": [ref("time-night")]},
        ]}],
    }]}
    (row,) = parse_encounters(payload)
    assert row["pokemon_id"] == 19
    assert (row["min_level"], row["max_level"], row["chance"]) == (2, 4, 50)
    assert row["conditions"] == "time-night"


def test_evolucao_guarda_todas_as_condicoes_e_traduz():
    chain = {"id": 67, "chain": {"species": {"name": "eevee"}, "evolution_details": [], "evolves_to": [
        {"species": {"name": "leafeon"}, "evolves_to": [], "evolution_details": [
            {"trigger": {"name": "level-up"}, "location": {"name": "eterna-forest"}, "min_level": None,
             "needs_overworld_rain": False, "time_of_day": ""},
            {"trigger": {"name": "use-item"}, "item": {"name": "leaf-stone"}},
        ]},
    ]}}
    rows = flatten_evolution_chain(chain)
    assert rows[1]["to_species"] == "leafeon"
    texto = describe_evolution(rows[1]["details_json"])
    assert texto == "Subir de nível, em Eterna Forest · ou · Usar Leaf Stone"
    assert describe_evolution(rows[0]["details_json"]) is None       # espécie base


def test_naturezas_neutras():
    ref = lambda n: {"name": n}
    natures = pl.DataFrame([
        parse_nature({"id": 11, "name": "adamant", "increased_stat": ref("attack"),
                      "decreased_stat": ref("special-attack"), "likes_flavor": ref("spicy"),
                      "hates_flavor": ref("dry")}),
        parse_nature({"id": 1, "name": "hardy", "increased_stat": ref("attack"),
                      "decreased_stat": ref("attack"), "likes_flavor": ref("spicy"),
                      "hates_flavor": ref("spicy")}),
    ])
    out = {r["nature_name"]: r for r in build_natures(natures).to_dicts()}
    assert (out["adamant"]["aumenta"], out["adamant"]["diminui"]) == ("Ataque", "Atq. Esp.")
    assert out["hardy"]["is_neutral"] and out["hardy"]["aumenta"] is None
