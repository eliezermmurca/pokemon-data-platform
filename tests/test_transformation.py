"""Testes da camada silver (Polars) e dos testes de qualidade, sem rede e sem o banco real."""

import duckdb
import polars as pl
import pytest

from pokemon_platform.transformation.quality import Check, QualityError, run_quality
from pokemon_platform.transformation.silver import (
    build_pokemon,
    build_species,
    build_type_effectiveness,
)

STATS = ["hp", "attack", "defense", "special-attack", "special-defense", "speed"]


def test_build_pokemon_pivots_types_and_stats():
    pokemon = pl.DataFrame(
        {
            "id": [1, 4],
            "name": ["bulbasaur", "charmander"],
            "species_id": [1, 4],
            "is_default": [True, True],
            "height_dm": [7, 6],
            "weight_hg": [69, 85],
            "base_experience": [64, 62],
            "sprite_url": ["a", "b"],
        }
    )
    types = pl.DataFrame(
        {"pokemon_id": [1, 1, 4], "slot": [1, 2, 1], "type_name": ["grass", "poison", "fire"]}
    )
    stats = pl.DataFrame(
        {
            "pokemon_id": [1] * 6 + [4] * 6,
            "stat_name": STATS * 2,
            "base_stat": [45, 49, 49, 65, 65, 45, 39, 52, 43, 60, 50, 65],
        }
    )

    df = build_pokemon(pokemon, types, stats)
    bulba = df.filter(pl.col("pokemon_id") == 1).row(0, named=True)
    charm = df.filter(pl.col("pokemon_id") == 4).row(0, named=True)

    assert (bulba["primary_type"], bulba["secondary_type"]) == ("grass", "poison")
    assert charm["secondary_type"] is None
    assert bulba["total"] == 318
    assert bulba["sp_attack"] == 65
    assert bulba["height_m"] == pytest.approx(0.7)
    assert bulba["weight_kg"] == pytest.approx(6.9)


def test_build_species_generation_and_category():
    species = pl.DataFrame(
        {
            "id": [150, 151, 172, 1],
            "name": ["mewtwo", "mew", "pichu", "bulbasaur"],
            "generation": ["generation-i", "generation-i", "generation-ii", "generation-i"],
            "is_legendary": [True, False, False, False],
            "is_mythical": [False, True, False, False],
            "is_baby": [False, False, True, False],
        }
    )
    df = build_species(species)

    assert df.get_column("generation_number").to_list() == [1, 1, 1, 2]
    assert df.get_column("category").to_list() == ["Comum", "Lendário", "Mítico", "Bebê"]


def test_type_effectiveness_fills_neutral_with_one():
    types = pl.DataFrame({"type_id": [10, 11, 12], "type_name": ["fire", "water", "grass"]})
    relations = pl.DataFrame(
        {
            "type_id": [10, 10, 10],
            "relation": ["double_damage_to", "half_damage_to", "double_damage_from"],
            "target_type": ["grass", "water", "water"],
        }
    )
    df = build_type_effectiveness(types, relations)

    def mult(a, d):
        return df.filter(
            (pl.col("attacking_type") == a) & (pl.col("defending_type") == d)
        ).item(0, "multiplier")

    assert df.height == 9  # 3 x 3
    assert mult("fire", "grass") == 2.0
    assert mult("fire", "water") == 0.5
    assert mult("water", "fire") == 1.0  # "_from" é ignorado; sem dado = neutro


def test_run_quality_raises_on_violation():
    con = duckdb.connect()
    con.execute("create table t as select * from (values (1), (1)) v(id)")
    checks = [Check("id único", "select count(*) - count(distinct id) from t")]

    with pytest.raises(QualityError, match="id único: 1"):
        run_quality(con, checks)
