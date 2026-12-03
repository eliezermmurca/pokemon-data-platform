"""Testes da aplicação web com uma gold de exemplo (3 Pokémon), sem os dados reais."""

import duckdb
import pytest
from fastapi.testclient import TestClient

from pokemon_platform.web.app import create_app
from pokemon_platform.web.repository import move_tags

# Charizard (padrão, Ger. 1), Charizard Mega X (forma que estreou na Ger. 6) e Blastoise.
GOLD_SQL = {
    "dim_pokemon": """
        select * from (values
          (6, 6, 'Charizard', 'Padrão', 'https://x/6.png', 'fire', 'flying', 1, 1, 'kanto',
           false, 'Comum', true, false, 'Flame Pokémon', 'Spits fire.', 'kanto', 1.7, 90.5, 45,
           'mountain', 'Charmander → Charmeleon → Charizard', 'charizard', 2),
          (10034, 6, 'Charizard Mega X', 'Alternativa', 'https://x/10034.png', 'fire', 'dragon',
           1, 6, 'kalos', true, 'Comum', false, false, 'Flame Pokémon', 'Spits fire.', 'kanto',
           1.7, 110.5, 45, 'mountain', 'Charmander → Charmeleon → Charizard', 'charizard', 2),
          (9, 9, 'Blastoise', 'Padrão', 'https://x/9.png', 'water', null, 1, 1, 'kanto', false,
           'Comum', true, true, 'Shellfish Pokémon', 'Water cannons.', 'kanto', 1.6, 85.5, 45,
           'waters-edge', 'Squirtle → Wartortle → Blastoise', 'blastoise', 3)
        ) t(pokemon_id, species_id, display_name, form_label, sprite_url, primary_type,
            secondary_type, generation_number, form_generation, form_region, is_mega, category,
            is_default, is_single_type, genus, flavor_text, region, height_m, weight_kg,
            capture_rate, habitat, evolution_path, species_name, evolution_chain_id)""",
    "dim_type": """select * from (values (1, 'fire', '#EE8130'), (2, 'flying', '#A98FF3'),
                     (3, 'dragon', '#6F35FC'), (4, 'water', '#6390F0'))
                   t(type_id, type_name, type_color)""",
    "dim_type_effectiveness": """select * from (values ('water', 'fire', 2.0::double),
                                   ('fire', 'water', 0.5::double))
                                 t(attacking_type, defending_type, multiplier)""",
    "dim_ability": """select 66 as ability_id, 'blaze' as ability_name, 'Blaze' as ability_display,
                      3 as generation_number, true as is_main_series, 'Fire boost.' as short_effect""",
    "dim_move": """select * from (values
          (52, 'ember', 'Ember', 'fire', 'special', 'Especial', 40, 100, 25, 0, 1, 'Burns.',
           'damage+ailment', 'Queimadura', 10, 0, null, false, false, false, false, false, false, null, null),
          (55, 'water-gun', 'Water Gun', 'water', 'special', 'Especial', 40, 100, 25, 0, 1, null,
           'damage', null, 0, 0, null, false, false, false, false, false, false, null, null),
          (5, 'mega-punch', 'Mega Punch', 'normal', 'physical', 'Físico', 80, 85, 20, 0, 1, null,
           'damage', null, 0, 0, 'Soco', false, false, false, false, false, false, 2, 5))
        t(move_id, move_name, move_display, type_name, damage_class, damage_class_pt, power,
          accuracy, pp, priority, generation_number, short_effect, meta_category, ailment_pt,
          ailment_chance, flinch_chance, family, causes_flinch, drains, heals, recoil, high_crit,
          multi_hit, min_hits, max_hits)""",
    "dim_item": """select 1 as item_id, 'Charcoal' as item_display, 'Type enhancement' as
                   category_display, 'Diversos' as pocket_pt, 30 as fling_power,
                   'Boosts fire.' as short_effect, null as flavor_text, 'https://x/c.png' as
                   sprite_url, 'holdable' as attributes, 1 as held_by_count,
                   true as is_holdable""",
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
                                 false as is_hidden, 1 as slot""",
    "bridge_pokemon_move": """select * from (values
          (6, 52, 'level-up', 'Por nível', 1), (10034, 52, 'level-up', 'Por nível', 1),
          (6, 5, 'machine', 'TM/TR', null), (9, 55, 'level-up', 'Por nível', 1))
        t(pokemon_id, move_id, learn_method, learn_method_pt, level_learned_at)""",
    "bridge_pokemon_item": "select 6 as pokemon_id, 1 as item_id",
    # Cadeia 2 simplificada: Charizard (base) -> Blastoise (só para testar a árvore)
    "fct_evolution": """select * from (values
          (2, 1, null, 'charizard', null, null, null),
          (2, 2, 'charizard', 'blastoise', 'level-up', 36, 'Nível 36'))
        t(chain_id, stage, from_species, to_species, trigger, min_level, condition_pt)""",
    "dim_nature": """select * from (values
          (11, 'adamant', 'Adamant', 'attack', 'special-attack', 'Ataque', 'Atq. Esp.', false,
           'Picante', 'Seco'),
          (1, 'hardy', 'Hardy', null, null, null, null, true, null, null))
        t(nature_id, nature_name, nature_display, increased_stat, decreased_stat, aumenta, diminui,
          is_neutral, sabor_favorito, sabor_odiado)""",
    "dim_version": """select 'red' as version, 'Red' as version_display, 'red-blue' as version_group,
                      1 as version_group_order, 1 as generation_number""",
    "fct_encounter": """select 9 as pokemon_id, 'kanto-route-1-area' as location_area,
                        'Kanto Route 1' as location_display, 'red' as version,
                        'Red' as version_display, 'red-blue' as version_group,
                        1 as version_group_order, 1 as generation_number,
                        'Surfando' as method_pt, 5 as min_level, 10 as max_level, 30 as chance,
                        null as conditions""",
}


@pytest.fixture(scope="module")
def gold(tmp_path_factory):
    gold = tmp_path_factory.mktemp("gold")
    con = duckdb.connect()
    for table, sql in GOLD_SQL.items():
        con.execute(f"create table {table} as {sql}")
        con.execute(f"copy {table} to '{(gold / f'{table}.parquet').as_posix()}' (format parquet)")
    return gold


@pytest.fixture(scope="module")
def client(gold):
    return TestClient(create_app(gold))


def test_resumo_respeita_formas_alternativas(client):
    assert client.get("/api/resumo").json()["kpis"]["pokemon"] == 2
    com = client.get("/api/resumo?formas=true").json()["kpis"]
    assert com["pokemon"] == 3
    assert (com["qtd_tipo_duplo"], com["qtd_tipo_unico"]) == (2, 1)


def test_combinacoes_sao_pares_sem_ordem(client):
    combos = {(c["tipo1"], c["tipo2"]): c["qtd"] for c in client.get("/api/combinacoes").json()}
    # fire/flying vira (fire, flying) em ordem alfabética; tipo único tem tipo2 vazio
    assert combos == {("fire", "flying"): 1, ("water", None): 1}


def test_ranking_inclui_mega_so_com_formas(client):
    sem = client.get("/api/rankings?metrica=total").json()
    com = client.get("/api/rankings?metrica=total&formas=true").json()
    assert [p["display_name"] for p in sem] == ["Charizard", "Blastoise"]
    assert com[0]["display_name"] == "Charizard Mega X" and com[0]["posicao"] == 1


def test_busca_filtros_combinados(client):
    def total(qs):
        return client.get(f"/api/pokemon?formas=true&{qs}").json()["total"]

    assert total("busca=char") == 2
    assert total("tipos=fire,water") == 3                 # algum dos tipos
    assert total("tipos=fire,dragon&modo=todos") == 1     # combinação: só a Mega X
    assert total("geracoes=6") == 1                       # geração em que a forma estreou
    assert total("geracoes=1,6") == 3


def test_pokedex_dataset_traz_geracao_da_forma(client):
    dex = client.get("/api/pokedex").json()
    mega = next(p for p in dex["pokemon"] if p["id"] == 10034)
    assert (mega["g"], mega["fg"], mega["d"]) == (1, 6, False)
    assert len(mega["st"]) == 7 and len(mega["dm"]) == 1


def test_detalhe_pokemon(client):
    d = client.get("/api/pokemon/6").json()
    assert d["info"]["display_name"] == "Charizard"
    assert len(d["formas"]) == 2
    assert {g["move_display"] for g in d["golpes"]} == {"Ember", "Mega Punch"}
    assert d["itens"][0]["item_display"] == "Charcoal"


def test_golpes_efeitos_e_quem_aprende(client):
    golpes = {g["move_display"]: g for g in client.get("/api/golpes").json()}
    assert golpes["Ember"]["aprendem"] == 1 and golpes["Ember"]["aprendem_formas"] == 2
    assert golpes["Ember"]["efeitos"] == ["Queimadura"]
    assert golpes["Mega Punch"]["family"] == "Soco"
    det = client.get("/api/golpes/52").json()
    assert {p["display_name"] for p in det["aprendem"]} == {"Charizard", "Charizard Mega X"}


def test_move_tags():
    tags = move_tags({"ailment_pt": "Paralisia", "causes_flinch": True, "priority": 1,
                      "meta_category": "damage-lower"})
    assert tags == ["Paralisia", "Faz recuar", "Prioridade", "Reduz atributos do alvo"]


def test_habilidades_itens_tipos(client):
    assert client.get("/api/habilidades").json()[0]["pokemon"] == 1
    assert client.get("/api/habilidades/66").json()["pokemon"][0]["display_name"] == "Charizard"
    assert client.get("/api/itens/1").json()["seguram"][0]["pokemon_id"] == 6
    assert client.get("/api/tipos/efetividade").json()["matriz"]["water"]["fire"] == 2.0


def test_comparar_varios(client):
    data = client.get("/api/comparar?ids=6,10034,9,999").json()
    assert [d["info"]["pokemon_id"] for d in data] == [6, 10034, 9]   # 999 não existe


def test_evolucao_com_formas_e_condicao(client):
    nos = client.get("/api/evolucoes/2").json()
    base, evo = nos
    assert base["de"] is None and base["n"] == "Charizard"
    assert [f["n"] for f in base["formas"]] == ["Charizard Mega X"]   # forma aparece sob a espécie
    assert (evo["de"], evo["condicao"]) == ("charizard", "Nível 36")
    resumo = client.get("/api/evolucoes").json()[0]
    assert (resumo["especies"], resumo["estagios"], resumo["galhos"]) == (2, 2, 1)
    ficha = client.get("/api/pokemon/10034").json()
    assert len(ficha["evolucao"]) == 2                                # a forma recebe a árvore da espécie


def test_encontros_naturezas_e_catalogo(client):
    enc = client.get("/api/pokemon/9/encontros").json()
    assert enc[0]["location_display"] == "Kanto Route 1" and enc[0]["chance"] == 30
    assert client.get("/api/pokemon/6/encontros").json() == []
    nat = {n["nature_name"]: n for n in client.get("/api/naturezas").json()}
    assert nat["adamant"]["aumenta"] == "Ataque" and nat["hardy"]["is_neutral"]
    cat = client.get("/api/times/catalogo").json()
    assert len(cat["pokemon"]) == 3 and cat["itens"][0]["n"] == "Charcoal"


def test_erros(client):
    assert client.get("/api/pokemon/999").status_code == 404
    assert client.get("/api/golpes/999").status_code == 404
    assert client.get("/api/rankings?metrica=xyz").status_code == 422
    assert client.get("/api/comparar?ids=999").status_code == 404
    assert client.get("/api/evolucoes/999").status_code == 404


@pytest.mark.parametrize(
    "url",
    ["/", "/?formas=1", "/pokedex", "/pokemon/6", "/pokemon/10034", "/rankings?formas=1",
     "/golpes", "/golpe/52", "/habilidades", "/habilidade/66", "/itens", "/item/1", "/tipos",
     "/comparar", "/comparar?ids=6,9,10034", "/naturezas", "/evolucoes", "/evolucao/2", "/times"],
)
def test_paginas_abrem(client, url):
    r = client.get(url)
    assert r.status_code == 200
    assert "Pokémon Data Platform" in r.text


def test_tema_e_versao_dos_estaticos(client):
    # Botão de tema presente e CSS/JS com ?v= (evita cache antigo depois de atualizar)
    html = client.get("/times").text
    assert 'id="btnTheme"' in html and "pdp.tema" in html
    for nome in ("style.css", "app.js", "damage.js"):
        assert f"/static/{nome}?v=" in html
    assert client.get("/static/damage.js").status_code == 200


def test_site_estatico(gold, tmp_path):
    from pokemon_platform.web.static_site import build, prefix_links, variant_key

    out = tmp_path / "site"
    build(out, "/repo", "https://github.com/u/repo", gold_dir=gold)
    for rel in ("index.html", "pokedex.html", "times.html", "pokemon/6.html", "pokemon/10034.html",
                "golpe/52.html", "evolucao/2.html", "api/pokemon/6.json", "api/tipos/efetividade.json",
                "v/formas-1.html", "rankings-v/geracao-1_tipo-fire.html", "404.html", ".nojekyll"):
        assert (out / rel).exists(), rel
    html = (out / "pokemon/6.html").read_text(encoding="utf-8")
    assert "window.STATIC_SITE = true" in html and 'href="/repo/pokedex"' in html
    assert 'href="/pokedex"' not in html and "https://github.com/u/repo" in html
    # o modo estático não pode "vazar" para o servidor depois do build
    from pokemon_platform.web import pages
    assert pages.templates.env.globals["static_mode"] is False
    assert variant_key({"tipo": "fire", "formas": "", "geracao": "3"}) == "geracao-3_tipo-fire"
    assert prefix_links('<a href="/">x</a> "/pokemon/6" "/pokemon-data"', "/r") == \
        '<a href="/r/">x</a> "/r/pokemon/6" "/pokemon-data"'
