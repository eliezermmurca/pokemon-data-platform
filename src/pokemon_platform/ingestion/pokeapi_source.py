"""Source dlt da PokéAPI.

No dlt, um *source* é um conjunto de *resources*, e cada resource vira
uma tabela no destino. O dlt cuida de inferir o schema, criar as tabelas,
converter tipos e transformar listas em tabelas filhas.

Fluxo de cada resource:
  1. list_resource_urls -> URLs de todos os itens do endpoint
  2. fetch_many        -> baixa os detalhes em paralelo
  3. parser            -> seleciona/achata os campos
  4. yield             -> o dlt recebe o registro e grava no DuckDB
"""

from collections.abc import Callable, Iterator
from typing import Any

import dlt

from pokemon_platform.config import DEFAULT_MAX_WORKERS
from pokemon_platform.ingestion.parsers import (
    flatten_evolution_chain,
    parse_ability,
    parse_encounters,
    parse_generation,
    parse_item,
    parse_item_category,
    parse_move,
    parse_nature,
    parse_pokemon,
    parse_pokemon_form,
    parse_species,
    parse_type,
    parse_version,
    parse_version_group,
)
from pokemon_platform.ingestion.pokeapi_client import fetch_many, list_resource_urls

Parser = Callable[[dict[str, Any]], dict[str, Any] | list[dict[str, Any]]]

# endpoint da API -> (nome da tabela, parser, chave primária)
RESOURCES: dict[str, tuple[str, Parser, str | None]] = {
    "pokemon": ("pokemon", parse_pokemon, "id"),
    "pokemon-species": ("pokemon_species", parse_species, "id"),
    "type": ("type", parse_type, "id"),
    "ability": ("ability", parse_ability, "id"),
    "generation": ("generation", parse_generation, "id"),
    "evolution-chain": ("evolution", flatten_evolution_chain, None),
    "move": ("move", parse_move, "id"),
    "pokemon-form": ("pokemon_form", parse_pokemon_form, "id"),
    "version-group": ("version_group", parse_version_group, "id"),
    "item": ("item", parse_item, "id"),
    "item-category": ("item_category", parse_item_category, "id"),
    "nature": ("nature", parse_nature, "id"),
    "version": ("version", parse_version, "id"),
    # Não é uma listagem da API: é /pokemon/{id}/encounters para cada Pokémon (ver _extract).
    "pokemon-encounters": ("encounter", parse_encounters, None),
}

# Endpoints "filhos": listamos as URLs do endpoint pai e acrescentamos um sufixo.
DETAIL_ENDPOINTS = {"pokemon-encounters": ("pokemon", "encounters")}


def _extract(
    endpoint: str, parser: Parser, limit: int | None, max_workers: int
) -> Iterator[dict[str, Any]]:
    """Gerador genérico usado por todos os resources."""
    if endpoint in DETAIL_ENDPOINTS:
        parent, suffix = DETAIL_ENDPOINTS[endpoint]
        urls = [url + suffix for url in list_resource_urls(parent, limit)]
        # A resposta não diz de qual Pokémon é; o parser recebe a URL junto.
        payloads = ({"url": u, "data": d} for u, d in zip(urls, fetch_many(urls, max_workers)))
    else:
        urls = list_resource_urls(endpoint, limit)
        payloads = fetch_many(urls, max_workers)
    for payload in payloads:
        parsed = parser(payload)
        # flatten_evolution_chain e parse_encounters devolvem várias linhas; os outros, uma.
        if isinstance(parsed, list):
            yield from parsed
        else:
            yield parsed


@dlt.source(name="pokeapi")
def pokeapi_source(
    limit: int | None = None,
    max_workers: int = DEFAULT_MAX_WORKERS,
    endpoints: list[str] | None = None,
):
    """Cria um resource por endpoint.

    limit: máximo de itens por endpoint (útil para testes rápidos).
    endpoints: subconjunto de endpoints; None = todos.

    write_disposition="replace": a cada execução a tabela é recriada.
    Os dados da PokéAPI mudam raramente e são pequenos, então recarregar tudo
    é simples, idempotente (rodar 2x dá o mesmo resultado) e evita duplicados.
    """
    selected = endpoints or list(RESOURCES)
    for endpoint in selected:
        table_name, parser, primary_key = RESOURCES[endpoint]
        yield dlt.resource(
            _extract(endpoint, parser, limit, max_workers),
            name=table_name,
            write_disposition="replace",
            primary_key=primary_key,
        )
