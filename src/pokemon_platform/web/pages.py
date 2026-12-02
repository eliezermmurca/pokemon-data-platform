"""Páginas HTML (Jinja2) do site.

As páginas usam o mesmo Repository da API: o servidor monta o HTML com os dados
já prontos e os gráficos (Chart.js, no navegador) recebem os números embutidos
como JSON. Assim cada página abre com uma única requisição.
"""

from pathlib import Path
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request
from fastapi.templating import Jinja2Templates

from pokemon_platform.web.repository import Repository

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


def urlencode_page(query_params, page: int) -> str:
    """Mantém os filtros atuais da URL e troca só a página (paginação)."""
    params = {k: v for k, v in query_params.items() if k != "pagina"}
    params["pagina"] = page
    return urlencode(params)


templates.env.filters["urlencode_page"] = urlencode_page

TYPE_PT = {
    "normal": "Normal", "fire": "Fogo", "water": "Água", "grass": "Planta",
    "electric": "Elétrico", "ice": "Gelo", "fighting": "Lutador", "poison": "Venenoso",
    "ground": "Terrestre", "flying": "Voador", "psychic": "Psíquico", "bug": "Inseto",
    "rock": "Pedra", "ghost": "Fantasma", "dragon": "Dragão", "dark": "Sombrio",
    "steel": "Aço", "fairy": "Fada",
}
CATEGORIES = ["Comum", "Lendário", "Mítico", "Bebê"]
MOVE_CLASSES = ["Físico", "Especial", "Status"]


def repo(request: Request) -> Repository:
    return request.app.state.repo


def flag(value: str | None) -> bool:
    """Checkbox HTML: chega "1"/"on" quando marcado e nada quando desmarcado."""
    return value in {"1", "on", "true"}


def render(request: Request, template: str, **context):
    r = repo(request)
    base = {
        "type_pt": TYPE_PT,
        "type_colors": {t["type_name"]: t["type_color"] for t in r.types()},
        "page": template.removesuffix(".html"),
    }
    return templates.TemplateResponse(request, template, {**base, **context})


@router.get("/")
def home(request: Request, formas: str | None = None):
    inc = flag(formas)
    return render(request, "home.html", data=repo(request).overview(inc), formas=inc)


@router.get("/pokedex")
def pokedex(
    request: Request,
    busca: str | None = None,
    tipo: str | None = None,
    geracao: str | None = None,
    categoria: str | None = None,
    formas: str | None = None,
    pagina: int = 1,
):
    inc = flag(formas)
    ger = int(geracao) if geracao and geracao.isdigit() else None
    result = repo(request).search_pokemon(
        busca or None, tipo or None, ger, categoria or None, inc, 48, pagina
    )
    pages = max(1, -(-result["total"] // 48))  # divisão arredondando para cima
    return render(
        request, "pokedex.html", result=result, pages=pages, formas=inc,
        filtros={"busca": busca or "", "tipo": tipo or "", "geracao": ger,
                 "categoria": categoria or ""},
        geracoes=repo(request).generations(), categorias=CATEGORIES,
    )


@router.get("/pokemon/{pokemon_id}")
def pokemon(request: Request, pokemon_id: int):
    data = repo(request).pokemon_detail(pokemon_id)
    if data is None:
        raise HTTPException(404, "Pokémon não encontrado")
    return render(request, "pokemon.html", d=data)


@router.get("/rankings")
def rankings(
    request: Request, formas: str | None = None, geracao: str | None = None,
    tipo: str | None = None,
):
    inc = flag(formas)
    ger = int(geracao) if geracao and geracao.isdigit() else None
    r = repo(request)
    listas = {
        m: r.ranking(m, inc, ger, tipo or None, 10) for m in ("total", "ofensivo", "defensivo")
    }
    return render(
        request, "rankings.html", listas=listas, formas=inc, geracoes=r.generations(),
        filtros={"geracao": ger, "tipo": tipo or ""},
    )


@router.get("/golpes")
def golpes(
    request: Request, busca: str | None = None, tipo: str | None = None,
    classe: str | None = None, formas: str | None = None,
):
    inc = flag(formas)
    data = repo(request).moves(busca or None, tipo or None, classe or None, inc, 300)
    return render(
        request, "golpes.html", data=data, formas=inc, classes=MOVE_CLASSES,
        filtros={"busca": busca or "", "tipo": tipo or "", "classe": classe or ""},
    )


@router.get("/comparar")
def comparar(request: Request, a: int = 6, b: int = 9):
    r = repo(request)
    data = r.compare(a, b)
    if data is None:
        raise HTTPException(404, "Pokémon não encontrado")
    return render(request, "comparar.html", data=data, opcoes=r.pokemon_options(), a=a, b=b)
