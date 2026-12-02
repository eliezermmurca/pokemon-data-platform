"""Testes dos parsers com JSONs mínimos (sem acesso à rede)."""

from pokemon_platform.ingestion.parsers import (
    flatten_evolution_chain,
    parse_pokemon,
    parse_species,
    parse_type,
)


def _ref(name: str, url: str = "") -> dict:
    return {"name": name, "url": url}


def test_parse_pokemon_flattens_lists_with_parent_id():
    data = {
        "id": 1,
        "name": "bulbasaur",
        "species": _ref("bulbasaur", "https://pokeapi.co/api/v2/pokemon-species/1/"),
        "is_default": True,
        "height": 7,
        "weight": 69,
        "base_experience": 64,
        "sprites": {"front_default": "http://img/1.png"},
        "types": [{"slot": 1, "type": _ref("grass")}, {"slot": 2, "type": _ref("poison")}],
        "stats": [{"stat": _ref("hp"), "base_stat": 45, "effort": 0}],
        "abilities": [{"ability": _ref("overgrow"), "is_hidden": False, "slot": 1}],
        "moves": [
            {
                "move": _ref("tackle", "https://pokeapi.co/api/v2/move/33/"),
                "version_group_details": [
                    {
                        "move_learn_method": _ref("level-up"),
                        "level_learned_at": 1,
                        "version_group": _ref("sv", "https://pokeapi.co/api/v2/version-group/25/"),
                    }
                ],
            }
        ],
    }
    row = parse_pokemon(data)

    assert row["species_id"] == 1
    assert row["moves"] == [
        {
            "pokemon_id": 1,
            "move_id": 33,
            "move_name": "tackle",
            "learn_method": "level-up",
            "level_learned_at": 1,
            "version_group": "sv",
        }
    ]
    assert row["types"] == [
        {"pokemon_id": 1, "slot": 1, "type_name": "grass"},
        {"pokemon_id": 1, "slot": 2, "type_name": "poison"},
    ]
    assert row["stats"][0] == {"pokemon_id": 1, "stat_name": "hp", "base_stat": 45, "effort": 0}


def test_parse_species_handles_missing_optional_refs():
    data = {
        "id": 151,
        "name": "mew",
        "generation": _ref("generation-i"),
        "is_legendary": False,
        "is_mythical": True,
        "is_baby": False,
        "capture_rate": 45,
        "base_happiness": 100,
        "growth_rate": _ref("medium-slow"),
        "color": _ref("pink"),
        "habitat": None,
        "evolves_from_species": None,
        "evolution_chain": {"url": "https://pokeapi.co/api/v2/evolution-chain/78/"},
    }
    row = parse_species(data)

    assert row["habitat"] is None
    assert row["evolves_from_species"] is None
    assert row["evolution_chain_id"] == 78
    assert row["is_mythical"] is True


def test_parse_type_flattens_damage_relations():
    data = {
        "id": 10,
        "name": "fire",
        "generation": _ref("generation-i"),
        "move_damage_class": _ref("special"),
        "damage_relations": {
            "double_damage_to": [_ref("grass"), _ref("ice")],
            "half_damage_from": [_ref("water")],
        },
    }
    relations = parse_type(data)["damage_relations"]

    assert {"type_id": 10, "relation": "double_damage_to", "target_type": "ice"} in relations
    assert len(relations) == 3


def test_flatten_evolution_chain_branches():
    node = lambda name, children, level=None: {
        "species": _ref(name),
        "evolution_details": [{"trigger": _ref("level-up"), "min_level": level, "item": None}]
        if level
        else [],
        "evolves_to": children,
    }
    data = {"id": 67, "chain": node("eevee", [node("vaporeon", [], 1), node("jolteon", [], 1)])}

    rows = flatten_evolution_chain(data)

    assert [(r["from_species"], r["to_species"], r["stage"]) for r in rows] == [
        (None, "eevee", 1),
        ("eevee", "vaporeon", 2),
        ("eevee", "jolteon", 2),
    ]
    assert rows[0]["trigger"] is None
