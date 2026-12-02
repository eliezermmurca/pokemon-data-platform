"""Funções que convertem o JSON da PokéAPI em registros para a camada bronze.

Por que não gravar o JSON inteiro?
- O JSON de um Pokémon tem milhares de linhas (a lista `moves` sozinha é enorme)
  e quase nada disso é usado nos indicadores.
- Selecionar campos aqui deixa o banco pequeno e as tabelas fáceis de entender.

Por que listas "achatadas" com o id do pai?
- O dlt transforma listas em tabelas filhas (ex.: `pokemon__types`).
- Colocando `pokemon_id` em cada item, a tabela filha já vem pronta para JOIN,
  sem depender das chaves técnicas do dlt (`_dlt_parent_id`).

São funções puras (entrada -> saída, sem rede), por isso são fáceis de testar.
"""

from typing import Any


def _name(ref: dict[str, Any] | None) -> str | None:
    """Extrai o `name` de uma referência {name, url}, aceitando None."""
    return ref["name"] if ref else None


def _id_from_url(url: str | None) -> int | None:
    """'https://pokeapi.co/api/v2/evolution-chain/1/' -> 1."""
    return int(url.rstrip("/").split("/")[-1]) if url else None


def _english(entries: list[dict[str, Any]], field: str) -> str | None:
    """Retorna o texto em inglês de uma lista multilíngue da API."""
    for entry in entries:
        if entry["language"]["name"] == "en":
            return " ".join(entry[field].split())  # remove quebras de linha
    return None


def _english_latest(entries: list[dict[str, Any]], field: str) -> str | None:
    """Como `_english`, mas pega a ÚLTIMA entrada em inglês (texto do jogo mais recente)."""
    for entry in reversed(entries):
        if entry["language"]["name"] == "en":
            return " ".join(entry[field].split())
    return None


MAIN_LEARN_METHODS = {"level-up", "machine", "egg", "tutor"}


def _latest_learn_detail(details: list[dict[str, Any]]) -> dict[str, Any]:
    """Um golpe tem um registro por versão do jogo; usamos o da versão mais recente.

    A versão é identificada pelo id na URL do `version_group` (maior = mais recente).
    Damos preferência aos métodos dos jogos principais (nível, TM, ovo, tutor):
    jogos derivados (ex.: "champions", método "train") ensinam quase tudo e
    esconderiam a informação útil.
    """
    main = [d for d in details if d["move_learn_method"]["name"] in MAIN_LEARN_METHODS]
    return max(main or details, key=lambda d: _id_from_url(d["version_group"]["url"]) or 0)


def parse_pokemon(data: dict[str, Any]) -> dict[str, Any]:
    pokemon_id = data["id"]
    return {
        "id": pokemon_id,
        "name": data["name"],
        "species_id": _id_from_url(data["species"]["url"]),
        "is_default": data["is_default"],
        "height_dm": data["height"],  # decímetros
        "weight_hg": data["weight"],  # hectogramas
        "base_experience": data.get("base_experience"),
        "sprite_url": data["sprites"].get("front_default"),
        "types": [
            {"pokemon_id": pokemon_id, "slot": t["slot"], "type_name": t["type"]["name"]}
            for t in data["types"]
        ],
        "stats": [
            {
                "pokemon_id": pokemon_id,
                "stat_name": s["stat"]["name"],
                "base_stat": s["base_stat"],
                "effort": s["effort"],
            }
            for s in data["stats"]
        ],
        "abilities": [
            {
                "pokemon_id": pokemon_id,
                "ability_name": a["ability"]["name"],
                "is_hidden": a["is_hidden"],
                "slot": a["slot"],
            }
            for a in data["abilities"]
        ],
        # Golpes que o Pokémon aprende (uma linha por golpe, versão mais recente).
        "moves": [
            {
                "pokemon_id": pokemon_id,
                "move_id": _id_from_url(m["move"]["url"]),
                "move_name": m["move"]["name"],
                "learn_method": _name(detail["move_learn_method"]),
                "level_learned_at": detail["level_learned_at"],
                "version_group": _name(detail["version_group"]),
            }
            for m in data.get("moves", [])
            if m.get("version_group_details")
            for detail in [_latest_learn_detail(m["version_group_details"])]
        ],
    }


def parse_move(data: dict[str, Any]) -> dict[str, Any]:
    """Detalhes de um golpe: tipo, classe (físico/especial/status), poder, precisão, PP."""
    effect = _english(data.get("effect_entries", []), "short_effect")
    if effect and data.get("effect_chance") is not None:
        effect = effect.replace("$effect_chance", str(data["effect_chance"]))
    return {
        "id": data["id"],
        "name": data["name"],
        "type_name": _name(data.get("type")),
        "damage_class": _name(data.get("damage_class")),
        "power": data.get("power"),
        "accuracy": data.get("accuracy"),
        "pp": data.get("pp"),
        "priority": data.get("priority"),
        "generation": _name(data.get("generation")),
        "short_effect": effect,
    }


def parse_species(data: dict[str, Any]) -> dict[str, Any]:
    chain = data.get("evolution_chain")
    return {
        "id": data["id"],
        "name": data["name"],
        "generation": _name(data["generation"]),
        "is_legendary": data["is_legendary"],
        "is_mythical": data["is_mythical"],
        "is_baby": data["is_baby"],
        "capture_rate": data["capture_rate"],
        "base_happiness": data.get("base_happiness"),
        "growth_rate": _name(data.get("growth_rate")),
        "color": _name(data.get("color")),
        "habitat": _name(data.get("habitat")),
        "evolves_from_species": _name(data.get("evolves_from_species")),
        "evolution_chain_id": _id_from_url(chain["url"]) if chain else None,
        # Textos da Pokédex: categoria ("Seed Pokémon") e descrição do jogo mais recente.
        "genus": _english(data.get("genera", []), "genus"),
        "flavor_text": _english_latest(data.get("flavor_text_entries", []), "flavor_text"),
    }


def parse_type(data: dict[str, Any]) -> dict[str, Any]:
    type_id = data["id"]
    relations = [
        {"type_id": type_id, "relation": relation, "target_type": target["name"]}
        for relation, targets in data["damage_relations"].items()
        for target in targets
    ]
    return {
        "id": type_id,
        "name": data["name"],
        "generation": _name(data.get("generation")),
        "damage_class": _name(data.get("move_damage_class")),
        "damage_relations": relations,
    }


def parse_ability(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": data["id"],
        "name": data["name"],
        "generation": _name(data.get("generation")),
        "is_main_series": data["is_main_series"],
        "short_effect": _english(data.get("effect_entries", []), "short_effect"),
    }


def parse_generation(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": data["id"],
        "name": data["name"],
        "main_region": _name(data.get("main_region")),
        "species_count": len(data.get("pokemon_species", [])),
    }


def flatten_evolution_chain(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Transforma a árvore de evolução em linhas "de -> para".

    A API devolve uma árvore recursiva (chain -> evolves_to -> evolves_to...).
    Árvores são ruins para SQL/BI, então percorremos a árvore e geramos uma
    linha por evolução. Ex.: bulbasaur->ivysaur (nível 16), ivysaur->venusaur (32).
    A espécie base aparece com from_species = None e stage = 1.
    """
    chain_id = data["id"]
    rows: list[dict[str, Any]] = []

    def walk(node: dict[str, Any], parent: str | None, stage: int) -> None:
        details = node.get("evolution_details") or [{}]
        first = details[0]  # algumas evoluções têm várias formas; usamos a principal
        rows.append(
            {
                "chain_id": chain_id,
                "from_species": parent,
                "to_species": node["species"]["name"],
                "stage": stage,
                "trigger": _name(first.get("trigger")),
                "min_level": first.get("min_level"),
                "item": _name(first.get("item")),
            }
        )
        for child in node.get("evolves_to", []):
            walk(child, node["species"]["name"], stage + 1)

    walk(data["chain"], None, 1)
    return rows
