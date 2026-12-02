"""Testes dos golpes (moves): parser da API e builders da silver, sem rede."""

import polars as pl

from pokemon_platform.ingestion.parsers import _latest_learn_detail, parse_move
from pokemon_platform.transformation.silver import build_moves, build_pokemon_moves


def _detail(method: str, version_id: int, level: int = 0) -> dict:
    return {
        "move_learn_method": {"name": method},
        "version_group": {"name": f"vg-{version_id}", "url": f"https://x/version-group/{version_id}/"},
        "level_learned_at": level,
    }


def test_latest_learn_detail_prefers_main_methods_and_latest_version():
    details = [
        _detail("level-up", 20, 16),
        _detail("level-up", 25, 18),
        _detail("train", 30),  # jogo derivado, mais recente, mas não é método principal
    ]
    chosen = _latest_learn_detail(details)
    assert chosen["level_learned_at"] == 18


def test_latest_learn_detail_falls_back_when_no_main_method():
    chosen = _latest_learn_detail([_detail("train", 30), _detail("stadium-surfing-pikachu", 10)])
    assert chosen["move_learn_method"]["name"] == "train"


def test_parse_move_replaces_effect_chance():
    data = {
        "id": 52,
        "name": "ember",
        "type": {"name": "fire"},
        "damage_class": {"name": "special"},
        "power": 40,
        "accuracy": 100,
        "pp": 25,
        "priority": 0,
        "generation": {"name": "generation-i"},
        "effect_chance": 10,
        "effect_entries": [
            {"language": {"name": "en"}, "short_effect": "Has a $effect_chance% chance to burn."}
        ],
    }
    move = parse_move(data)
    assert move["type_name"] == "fire"
    assert move["damage_class"] == "special"
    assert move["short_effect"] == "Has a 10% chance to burn."


def test_build_moves_filters_unknown_types_and_translates():
    move = pl.DataFrame(
        {
            "id": [52, 999],
            "name": ["ember", "shadow-rush"],
            "type_name": ["fire", "shadow"],
            "damage_class": ["special", "physical"],
            "power": [40, 55],
            "accuracy": [100, 100],
            "pp": [25, 10],
            "priority": [0, 0],
            "generation": ["generation-i", "generation-iii"],
            "short_effect": ["burn", None],
        }
    )
    types = pl.DataFrame({"type_name": ["fire", "water"]})
    out = build_moves(move, types)
    assert out.get_column("move_id").to_list() == [52]
    row = out.row(0, named=True)
    assert row["move_display"] == "Ember"
    assert row["damage_class_pt"] == "Especial"
    assert row["generation_number"] == 1


def test_build_pokemon_moves_keeps_known_moves_and_translates_method():
    pokemon_moves = pl.DataFrame(
        {
            "pokemon_id": [4, 4, 4],
            "move_id": [52, 999, 53],
            "move_name": ["ember", "shadow-rush", "flamethrower"],
            "learn_method": ["level-up", "level-up", "train"],
            "level_learned_at": [4, 1, 0],
            "version_group": ["sv", "xd", "champions"],
        }
    )
    moves = pl.DataFrame({"move_id": [52, 53]})
    out = build_pokemon_moves(pokemon_moves, moves)
    assert out.get_column("move_id").to_list() == [52, 53]
    assert out.get_column("learn_method_pt").to_list() == ["Por nível", "Outro"]
