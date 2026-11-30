"""Cliente HTTP da PokéAPI.

Responsável apenas por "conversar" com a API: listar URLs e baixar JSON.
Não sabe nada de dlt nem de banco de dados, o que facilita testar e reutilizar.
"""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

# O helper de requests do dlt tem a mesma interface do `requests`,
# mas já faz retry automático com backoff em erros de rede, 429 e 5xx.
from dlt.sources.helpers import requests

from pokemon_platform.config import (
    DEFAULT_MAX_WORKERS,
    POKEAPI_BASE_URL,
    POKEAPI_PAGE_SIZE,
)

REQUEST_TIMEOUT_SECONDS = 30


def get_json(url: str) -> dict[str, Any]:
    """Faz um GET e devolve o corpo da resposta como dicionário."""
    response = requests.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()


def list_resource_urls(endpoint: str, limit: int | None = None) -> list[str]:
    """Lista as URLs de detalhe de um endpoint (ex.: 'pokemon').

    As listagens da PokéAPI são paginadas: cada página traz `results`
    (nome + url) e `next` (URL da próxima página ou None). Seguimos o
    `next` até acabar ou até atingir `limit`.
    """
    page_size = min(POKEAPI_PAGE_SIZE, limit) if limit else POKEAPI_PAGE_SIZE
    next_url: str | None = f"{POKEAPI_BASE_URL}/{endpoint}?limit={page_size}&offset=0"
    urls: list[str] = []

    while next_url:
        page = get_json(next_url)
        urls.extend(item["url"] for item in page["results"])
        if limit and len(urls) >= limit:
            return urls[:limit]
        next_url = page.get("next")

    return urls


def fetch_many(
    urls: list[str], max_workers: int = DEFAULT_MAX_WORKERS
) -> Iterator[dict[str, Any]]:
    """Baixa várias URLs em paralelo e devolve os JSONs na mesma ordem.

    A API exige uma requisição por item (um Pokémon por vez). Em série,
    ~1.300 Pokémon levariam vários minutos; com threads o tempo cai bastante.
    """
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        yield from executor.map(get_json, urls)
