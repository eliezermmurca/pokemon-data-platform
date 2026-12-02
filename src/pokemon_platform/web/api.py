"""API REST (JSON) sobre a camada gold.

Cada rota só valida os parâmetros (FastAPI faz isso pelos tipos) e chama o
Repository. A documentação interativa fica em /docs (Swagger) e /redoc,
gerada automaticamente pelo FastAPI a partir destas assinaturas.

Listas na URL (vários tipos, gerações, ids) chegam separadas por vírgula:
/api/pokemon?tipos=fire,flying&modo=todos  ·  /api/comparar?ids=6,9,25
"""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request

from pokemon_platform.web.repository import Repository

router = APIRouter(prefix="/api", tags=["API"])

Formas = Annotated[bool, Query(description="Incluir formas alternativas (megas, regionais...)")]


def repo(request: Request) -> Repository:
    return request.app.state.repo


def csv_list(value: str | None) -> list[str]:
    """"fire, flying" -> ["fire", "flying"] (ignora itens vazios)."""
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def csv_ints(value: str | None) -> list[int]:
    return [int(v) for v in csv_list(value) if v.isdigit()]


def found(data, what: str):
    if data is None:
        raise HTTPException(404, f"{what} não encontrado")
    return data


@router.get("/tipos", summary="Tipos e suas cores oficiais")
def tipos(request: Request):
    return repo(request).types()


@router.get("/tipos/efetividade", summary="Tabela de efetividade (ataque x defesa)")
def efetividade(request: Request):
    return repo(request).type_matrix()


@router.get("/resumo", summary="Indicadores gerais, distribuições e combinações de tipos")
def resumo(request: Request, formas: Formas = False):
    return repo(request).overview(formas)


@router.get("/combinacoes", summary="Quantos Pokémon existem em cada combinação de tipos")
def combinacoes(request: Request, formas: Formas = False):
    return repo(request).type_combos(formas)


@router.get("/pokedex", summary="Base compacta da Pokédex (todos os Pokémon e formas)")
def pokedex(request: Request):
    return repo(request).pokedex_dataset()


@router.get("/pokemon", summary="Busca na Pokédex (paginada, filtros combinados)")
def listar_pokemon(
    request: Request,
    busca: str | None = None,
    tipos: Annotated[str | None, Query(description="Separados por vírgula: fire,flying")] = None,
    modo: Literal["qualquer", "todos"] = "qualquer",
    geracoes: Annotated[str | None, Query(description="Geração da forma, ex.: 1,7")] = None,
    categoria: str | None = None,
    formas: Formas = False,
    limite: Annotated[int, Query(ge=1, le=200)] = 60,
    pagina: Annotated[int, Query(ge=1)] = 1,
):
    return repo(request).search_pokemon(
        busca, csv_list(tipos), modo, csv_ints(geracoes), categoria, formas, limite, pagina
    )


@router.get("/pokemon/{pokemon_id}", summary="Ficha completa de um Pokémon")
def detalhe_pokemon(request: Request, pokemon_id: int):
    return found(repo(request).pokemon_detail(pokemon_id), f"Pokémon {pokemon_id}")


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


@router.get("/golpes", summary="Golpes com efeitos, família e quantos aprendem")
def golpes(
    request: Request,
    busca: str | None = None,
    tipo: str | None = None,
    classe: Literal["Físico", "Especial", "Status"] | None = None,
    limite: Annotated[int, Query(ge=1, le=1000)] = 1000,
):
    return repo(request).moves(busca, tipo, classe, limite)


@router.get("/golpes/{move_id}", summary="Golpe e todos os Pokémon que o aprendem")
def detalhe_golpe(request: Request, move_id: int):
    return found(repo(request).move_detail(move_id), f"Golpe {move_id}")


@router.get("/habilidades", summary="Habilidades e quantos Pokémon as possuem")
def habilidades(request: Request):
    return repo(request).abilities()


@router.get("/habilidades/{ability_id}", summary="Habilidade e Pokémon que a possuem")
def detalhe_habilidade(request: Request, ability_id: int):
    return found(repo(request).ability_detail(ability_id), f"Habilidade {ability_id}")


@router.get("/itens", summary="Itens (categoria, bolso, efeito)")
def itens(request: Request):
    return repo(request).items()


@router.get("/itens/{item_id}", summary="Item e Pokémon selvagens que o seguram")
def detalhe_item(request: Request, item_id: int):
    return found(repo(request).item_detail(item_id), f"Item {item_id}")


@router.get("/comparar", summary="Compara até 9 Pokémon")
def comparar(
    request: Request,
    ids: Annotated[str, Query(description="Até 9 ids separados por vírgula: 6,9,3")],
):
    data = repo(request).compare(csv_ints(ids))
    if not data:
        raise HTTPException(404, "Nenhum Pokémon encontrado")
    return data


@router.get("/naturezas", summary="Naturezas e o atributo que cada uma aumenta/reduz")
def naturezas(request: Request):
    return repo(request).natures()


@router.get("/jogos", summary="Jogos (versões) com geração, na ordem de lançamento")
def jogos(request: Request):
    return repo(request).versions()


@router.get("/pokemon/{pokemon_id}/encontros", summary="Onde o Pokémon aparece em cada jogo")
def encontros(request: Request, pokemon_id: int):
    return repo(request).encounters(pokemon_id)


@router.get("/evolucoes", summary="Resumo das cadeias de evolução")
def evolucoes(request: Request):
    return repo(request).evolution_chains()


@router.get("/evolucoes/{chain_id}", summary="Nós de uma cadeia de evolução com condições")
def evolucao(request: Request, chain_id: int):
    nodes = repo(request).evolution_nodes(chain_id)
    if not nodes:
        raise HTTPException(404, f"Cadeia {chain_id} não encontrada")
    return nodes


@router.get("/times/catalogo", summary="Pokémon, naturezas e itens para o montador de times")
def catalogo_times(request: Request):
    return repo(request).team_catalog()
