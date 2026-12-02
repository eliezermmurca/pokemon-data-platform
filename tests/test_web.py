"""Testes da aplicação web com uma gold de exemplo (3 Pokémon), sem os dados reais."""

import duckdb
import pytest
from fastapi.testclient import TestClient

from pokemon_platform.web.app import create_app

# Charizard (padrão), Charizard Mega X (forma alternativa) e Blastoise.
GOLD_SQL = {
    "dim_pokemon": """
        select * from (values
          (6, 6, 'Charizard', 'Padrão', 'https://x/6.png', 'fire', 'flying', 1, 'Comum', true,
           false, 'Flame Pokémon', 'Spits fire.', 'kanto', 1.7, 90.5, 45, 'mountain',
           'Charmander → Charmeleon → Charizard'),
          (10034, 6, 'Charizard Mega X', 'Alternativa', 'https://x/10034.png', 'fire', 'dragon',
           1, 'Comum', false, false, 'Flame Pokémon', 'Spits fire.', 'kanto', 1.7, 110.5, 45,
           'mountain', 'Charmander → Charmeleon → Charizard'),
          (9, 9, 'Blastoise', 'Padrão', 'https://x/9.png', 'water', null, 1, 'Comum', true,
           true, 'Shellfish Pokémon', 'Water cannons.', 'kanto', 1.6, 85.5, 45, 'waters-edge',
           'Squirtle → Wartortle → Blastoise')
        ) t(pokemon_id, species_id, display_name, form_label, sprite_url, primary_type,
            secondary_type, generation_number, category, is_default, is_single_type, genus,
            flavor_text, region, height_m, weight_kg, capture_rate, habitat, evolution_path)""",
    "dim_type": """select * from (values (1, 'fire', '#EE8130'), (2, 'flying', '#A98FF3'),
                     (3, 'dragon', '#6F35FC'), (4, 'water', '#6390F0'))
                   t(type_id, type_name, type_color)""",
    "dim_ability": "select 66 as ability_id, 'Blaze' as ability_display, 'Fire boost.' as short_effect",
    "dim_move": """select * from (values (52, 'Ember', 'fire', 'Especial', 40, 100, 25, 1, 'Burns.'),
                     (55, 'Water Gun', 'water', 'Especial', 40, 100, 25, 1, null))
                   t(move_id, move_display, type_name, damage_class_pt, power, accuracy, pp,
                     generation_number, short_effect)""",
    "fct_pokemon_stats": """select * from (values
          (6, 78, 84, 78, 109, 85, 100, 534, 293, 241, 2, 6, 1),
          (10034, 78, 130, 111, 130, 85, 100, 634, 360, 274, 4, 7, 1),
          (9, 79, 83, 100, 85, 105, 78, 530, 246, 284, 2, 4, 0))
        t(pokemon_id, hp, attack, defense, sp_attack, sp_defense, speed, total, offensive_score,
          defensive_score, weaknesses, resistances, immunities)""",
    "fct_stat_long": """select pokemon_id, 1 as stat_order, 'HP' as stat_label, hp as base_stat
                        from fct_pokemon_stats""",
    "fct_type_defense": """select * from (values (6, 'water', 2.0::double),
                             (10034, 'water', 0.5::double), (9, 'water', 0.5::double))
                           t(pokemon_id, attacking_type, multiplier)""",
    "bridge_pokemon_type": """select * from (values (6, 1), (6, 2), (10034, 1), (10034, 3), (9, 4))
                              t(pokemon_id, type_id)""",
    "bridge_pokemon_ability": """select 6 as pokemon_id, 66 as ability_id, 'Normal' as hidden_label,
                                 1 as slot""",
    "bridge_pokemon_move": """select * from (values (6, 52, 'Por nível', 1), (10034, 52, 'Por nível', 1),
                              (9, 55, 'Por nível', 1))
                              t(pokemon_id, move_id, learn_method_pt, level_learned_at)""",
}


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    gold = tmp_path_factory.mktemp("gold")
    con = duckdb.connect()
    for table, sql in GOLD_SQL.items():
        con.execute(f"create table {table} as {sql}")
        con.execute(f"copy {table} to '{(gold / f'{table}.parquet').as_posix()}' (format parquet)")
    return TestClient(create_app(gold))


def test_resumo_respeita_formas_alternativas(client):
    assert client.get("/api/resumo").json()["kpis"]["pokemon"] == 2
    assert client.get("/api/resumo?formas=true").json()["kpis"]["pokemon"] == 3


def test_ranking_inclui_mega_so_com_formas(client):
    sem = client.get("/api/rankings?metrica=total").json()
    com = client.get("/api/rankings?metrica=total&formas=true").json()
    assert [p["display_name"] for p in sem] == ["Charizard", "Blastoise"]
    assert com[0]["display_name"] == "Charizard Mega X" and com[0]["posicao"] == 1


def test_busca_e_detalhe(client):
    busca = client.get("/api/pokemon?busca=char&formas=true").json()
    assert busca["total"] == 2
    detalhe = client.get("/api/pokemon/6").json()
    assert detalhe["info"]["display_name"] == "Charizard"
    assert len(detalhe["formas"]) == 2
    assert detalhe["golpes"][0]["move_display"] == "Ember"


def test_golpes_conta_quem_aprende(client):
    itens = {g["move_display"]: g for g in client.get("/api/golpes").json()["itens"]}
    assert itens["Ember"]["aprendem"] == 1
    assert client.get("/api/golpes?formas=true").json()["itens"][0]["aprendem"] == 2


def test_erros(client):
    assert client.get("/api/pokemon/999").status_code == 404
    assert client.get("/api/rankings?metrica=xyz").status_code == 422


@pytest.mark.parametrize(
    "url", ["/", "/pokedex", "/pokedex?busca=blast", "/pokemon/6", "/rankings?formas=1",
            "/golpes", "/comparar?a=6&b=9"],
)
def test_paginas_abrem(client, url):
    r = client.get(url)
    assert r.status_code == 200
    assert "Pokémon Data Platform" in r.text
