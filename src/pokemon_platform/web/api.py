"""API REST (JSON) sobre a camada gold.

Cada rota só valida os parâmetros (FastAPI faz isso pelos tipos) e chama o
Repository. A documentação interativa fica em /docs (Swagger) e /redoc,
gerada automaticamente pelo FastAPI a partir destas assinaturas.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request

from pokemon_platform.web.repository import Repository

router = APIRouter(prefix="/api", tags=["API"])

Formas = Annotated[bool, Query(description="Incluir formas alternativas (megas, regionais...)")]


def repo(request: Request) -> Repository:
    return request.app.state.repo


@router.get("/tipos", summary="Tipos e suas cores oficiais")
def tipos(request: Request):
    return repo(request).types()


@router.get("/resumo", summary="Indicadores gerais e distribuições")
def resumo(request: Request, formas: Formas = False):
    return repo(request).overview(formas)


@router.get("/pokemon", summary="Busca na Pokédex (paginada)")
def listar_pokemon(
    request: Request,
    busca: str | None = None,
    tipo: str | None = None,
    geracao: Annotated[int | None, Query(ge=1, le=9)] = None,
    categoria: str | None = None,
    formas: Formas = False,
    limite: Annotated[int, Query(ge=1, le=200)] = 60,
    pagina: Annotated[int, Query(ge=1)] = 1,
):
    return repo(request).search_pokemon(busca, tipo, geracao, categoria, formas, limite, pagina)


@router.get("/pokemon/{pokemon_id}", summary="Ficha completa de um Pokémon")
def detalhe_pokemon(request: Request, pokemon_id: int):
    data = repo(request).pokemon_detail(pokemon_id)
    if data is None:
        raise HTTPException(404, f"Pokémon {pokemon_id} não encontrado")
    return data


@router.get("/rankings", summary="Top N por total, índice ofensivo ou defensivo")
def rankings(
    request: Request,
    metrica: Literal["total", "ofensivo", "defensivo"] = "total",
    formas: Formas = False,
    geracao: Annotated[int | None, Query(ge=1, le=9)] = None,
    tipo: str | None = None,
    n: Annotated[int, Query(ge=1, le=100)] = 10,
):
    return repo(request).ranking(metrica, formas, geracao, tipo, n)


@router.get("/golpes", summary="Golpes com filtros e resumo")
def golpes(
    request: Request,
    busca: str | None = None,
    tipo: str | None = None,
    classe: Literal["Físico", "Especial", "Status"] | None = None,
    formas: Formas = False,
    limite: Annotated[int, Query(ge=1, le=1000)] = 100,
):
    return repo(request).moves(busca, tipo, classe, formas, limite)


@router.get("/comparar", summary="Compara atributos e defesa de dois Pokémon")
def comparar(request: Request, a: int, b: int):
    data = repo(request).compare(a, b)
    if data is None:
        raise HTTPException(404, "Pokémon não encontrado")
    return data
