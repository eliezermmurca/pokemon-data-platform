"""Páginas HTML (Jinja2) do site.

As páginas usam o mesmo Repository da API. Dois padrões:
- Páginas de detalhe (Pokémon, golpe, habilidade, item): o servidor monta o HTML.
- Páginas de exploração (Pokédex, Golpes, Habilidades, Itens): o servidor embute a
  base inteira como JSON e o static/app.js filtra/ordena no navegador. Assim os
  filtros são instantâneos (a cada tecla), combináveis e sem botão "Buscar".
  O estado dos filtros vai para a URL, então qualquer busca pode ser compartilhada.
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.templating import Jinja2Templates

from pokemon_platform.web.api import csv_ints
from pokemon_platform.web.repository import Repository

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
STATIC_DIR = Path(__file__).parent / "static"


def asset(path: str) -> str:
    """URL de um arquivo estático com a data de modificação como versão (?v=...).

    Quando o arquivo muda, a URL muda e o navegador baixa a versão nova em vez de
    usar a cópia antiga do cache (ex.: CSS do modo escuro, damage.js).
    """
    return f"/static/{path}?v={int((STATIC_DIR / path).stat().st_mtime)}"


templates.env.globals["asset"] = asset
# Valores padrão para o servidor; o gerador da versão estática (static_site.py) troca.
templates.env.globals.update(static_mode=False, base_path="", repo_url="", built_at="")

TYPE_PT = {
    "normal": "Normal", "fire": "Fogo", "water": "Água", "grass": "Planta",
    "electric": "Elétrico", "ice": "Gelo", "fighting": "Lutador", "poison": "Venenoso",
    "ground": "Terrestre", "flying": "Voador", "psychic": "Psíquico", "bug": "Inseto",
    "rock": "Pedra", "ghost": "Fantasma", "dragon": "Dragão", "dark": "Sombrio",
    "steel": "Aço", "fairy": "Fada",
}
CATEGORIES = ["Comum", "Lendário", "Mítico", "Bebê"]
MOVE_CLASSES = ["Físico", "Especial", "Status"]
DEFAULT_COMPARE = [6, 9, 3]  # os três iniciais de Kanto totalmente evoluídos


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


def found(data, what: str):
    if data is None:
        raise HTTPException(404, f"{what} não encontrado")
    return data


@router.get("/")
def home(request: Request, formas: str | None = None):
    inc = flag(formas)
    return render(request, "home.html", data=repo(request).overview(inc), formas=inc)


@router.get("/pokedex")
def pokedex(request: Request):
    r = repo(request)
    return render(
        request, "pokedex.html", dex=r.pokedex_dataset(), geracoes=r.generations(),
        categorias=CATEGORIES,
    )


@router.get("/pokemon/{pokemon_id}")
def pokemon(request: Request, pokemon_id: int):
    return render(request, "pokemon.html", d=found(repo(request).pokemon_detail(pokemon_id), "Pokémon"))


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
def golpes(request: Request):
    r = repo(request)
    return render(
        request, "golpes.html", golpes=r.moves(), classes=MOVE_CLASSES, geracoes=r.generations()
    )


@router.get("/golpe/{move_id}")
def golpe(request: Request, move_id: int):
    return render(request, "golpe.html", d=found(repo(request).move_detail(move_id), "Golpe"))


@router.get("/habilidades")
def habilidades(request: Request):
    r = repo(request)
    return render(request, "habilidades.html", habilidades=r.abilities(), geracoes=r.generations())


@router.get("/habilidade/{ability_id}")
def habilidade(request: Request, ability_id: int):
    d = found(repo(request).ability_detail(ability_id), "Habilidade")
    return render(request, "habilidade.html", d=d)


@router.get("/itens")
def itens(request: Request):
    return render(request, "itens.html", itens=repo(request).items())


@router.get("/item/{item_id}")
def item(request: Request, item_id: int):
    return render(request, "item.html", d=found(repo(request).item_detail(item_id), "Item"))


@router.get("/tipos")
def tipos(request: Request):
    return render(request, "tipos.html", data=repo(request).type_matrix())


@router.get("/comparar")
def comparar(request: Request, ids: str | None = None):
    r = repo(request)
    escolhidos = csv_ints(ids)[:9] or DEFAULT_COMPARE
    return render(
        request, "comparar.html", data=r.compare(escolhidos), opcoes=r.pokemon_options()
    )


@router.get("/naturezas")
def naturezas(request: Request):
    return render(request, "naturezas.html", naturezas=repo(request).natures())


@router.get("/evolucoes")
def evolucoes(request: Request):
    r = repo(request)
    return render(request, "evolucoes.html", nos=r.evolution_nodes(), cadeias=r.evolution_chains())


@router.get("/evolucao/{chain_id}")
def evolucao(request: Request, chain_id: int):
    nodes = repo(request).evolution_nodes(chain_id)
    if not nodes:
        raise HTTPException(404, "Cadeia de evolução não encontrada")
    return render(request, "evolucao.html", nos=nodes, cadeia=chain_id)


@router.get("/times")
def times(request: Request):
    return render(request, "times.html", catalogo=repo(request).team_catalog())
