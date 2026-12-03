"""Gera a versão estática do site para o GitHub Pages.

O GitHub Pages só serve arquivos (HTML, CSS, JS, JSON): não roda Python. Este script
usa a própria aplicação FastAPI para "congelar" o site:

1. Liga o modo estático dos templates (static_mode, base_path, repo_url).
2. Pede cada página ao app com o TestClient (sem abrir porta) e grava o HTML:
   /pokemon/6 -> pokemon/6.html. O Pages serve /pokemon/6 a partir de pokemon/6.html.
3. Páginas com filtros aplicados no servidor (visão geral e rankings) têm uma página
   por combinação: /rankings?geracao=3&tipo=fire -> rankings-v/geracao-3_tipo-fire.html.
   O script do base.html redireciona para a combinação pedida.
4. Grava os dados que as páginas buscam na API como .json: /api/pokemon/6 ->
   api/pokemon/6.json (a função api() do app.js escolhe o endereço certo).
5. Como o site fica numa subpasta (https://<usuario>.github.io/<repositorio>/),
   prefixa os links absolutos ("/pokemon/6" -> "/<repositorio>/pokemon/6").

Uso:
    python -m pokemon_platform.web.static_site                       # gera em site/
    python -m pokemon_platform.web.static_site --base /pokemon-data-platform
    python -m pokemon_platform.web.static_site --serve               # gera e abre em http://127.0.0.1:8001
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import re
import shutil
import time
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode

from fastapi.testclient import TestClient

from pokemon_platform.config import GOLD_EXPORT_DIR
from pokemon_platform.web import pages
from pokemon_platform.web.app import STATIC_DIR, create_app

# Primeiro segmento dos endereços internos do site (para prefixar com a subpasta)
SECTIONS = ("pokemon|pokedex|golpe|golpes|habilidade|habilidades|item|itens|tipos|naturezas|"
            "evolucao|evolucoes|comparar|times|rankings|static|api")
# "/pokemon/6" entre aspas, crase ou parêntese -> "<base>/pokemon/6"
LINK_RE = re.compile(r"(?<=[\"'`(])/(?=(?:" + SECTIONS + r")(?:[/?#\"'`]|$))")
# href="/" (link da visão geral) e action="/" -> href="<base>/"
HOME_RE = re.compile(r"((?:href|action)=)([\"'])/(?=[\"'?#])")

# Dados da API que as páginas buscam ou que valem como "API estática" de consulta
API_LISTS = ["tipos", "tipos/efetividade", "resumo", "combinacoes", "pokedex", "golpes",
             "habilidades", "itens", "naturezas", "jogos", "evolucoes", "times/catalogo"]


def variant_key(params: dict) -> str:
    """Mesmo cálculo do script do base.html: filtros não vazios, "k-v" em ordem."""
    return "_".join(sorted(f"{k}-{v}" for k, v in params.items() if v))


def prefix_links(text: str, base: str) -> str:
    if not base:
        return text
    return HOME_RE.sub(lambda m: f"{m[1]}{m[2]}{base}/", LINK_RE.sub(base + "/", text))


class Builder:
    def __init__(self, out: Path, base: str, gold_dir: Path):
        self.out, self.base = out, base
        self.client = TestClient(create_app(gold_dir))
        self.files = 0
        self.bytes = 0

    def write(self, rel: str, text: str) -> None:
        path = self.out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        data = text.encode("utf-8")
        path.write_bytes(data)
        self.files += 1
        self.bytes += len(data)

    def get(self, url: str):
        r = self.client.get(url)
        if r.status_code != 200:
            raise RuntimeError(f"{url} respondeu {r.status_code}")
        return r

    def page(self, url: str, rel: str) -> None:
        self.write(rel, prefix_links(self.get(url).text, self.base))

    def api(self, path: str) -> None:
        # JSON compacto: os dados não têm links internos do site
        data = self.get("/api/" + path).json()
        self.write(f"api/{path}.json", json.dumps(data, ensure_ascii=False, separators=(",", ":")))


def build(out: Path, base: str, repo_url: str, gold_dir: Path = GOLD_EXPORT_DIR) -> Builder:
    t0 = time.perf_counter()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    pages.templates.env.globals.update(
        static_mode=True, base_path=base, repo_url=repo_url,
        built_at=datetime.now().strftime("%d/%m/%Y"),
    )
    b = Builder(out, base, gold_dir)
    try:
        # --- páginas fixas
        b.page("/", "index.html")
        b.page("/?formas=1", f"v/{variant_key({'formas': '1'})}.html")
        for name in ("pokedex", "golpes", "habilidades", "itens", "tipos", "naturezas",
                     "evolucoes", "comparar", "times", "rankings"):
            b.page("/" + name, f"{name}.html")

        # --- rankings: uma página por combinação de filtros (formas x geração x tipo)
        dex = b.get("/api/pokedex").json()
        geracoes = sorted({p["fg"] for p in dex["pokemon"] if p.get("fg")})
        for formas, ger, tipo in itertools.product(["", "1"], ["", *map(str, geracoes)],
                                                   ["", *dex["tipos"]]):
            params = {"formas": formas, "geracao": ger, "tipo": tipo}
            if variant_key(params):
                b.page("/rankings?" + urlencode(params), f"rankings-v/{variant_key(params)}.html")

        # --- páginas de detalhe + ficha em JSON (usada por Times, Naturezas e Comparador)
        for p in dex["pokemon"]:
            b.page(f"/pokemon/{p['id']}", f"pokemon/{p['id']}.html")
            b.api(f"pokemon/{p['id']}")
        for m in b.get("/api/golpes").json():
            b.page(f"/golpe/{m['move_id']}", f"golpe/{m['move_id']}.html")
        for a in b.get("/api/habilidades").json():
            b.page(f"/habilidade/{a['ability_id']}", f"habilidade/{a['ability_id']}.html")
        for i in b.get("/api/itens").json():
            b.page(f"/item/{i['item_id']}", f"item/{i['item_id']}.html")
        for c in b.get("/api/evolucoes").json():
            b.page(f"/evolucao/{c['cadeia']}", f"evolucao/{c['cadeia']}.html")

        # --- API estática (listas)
        for path in API_LISTS:
            b.api(path)

        # --- 404, arquivos estáticos e .nojekyll (o Pages não processa com Jekyll)
        ctx = {"type_pt": pages.TYPE_PT, "page": "404",
               "type_colors": {t["type_name"]: t["type_color"] for t in b.get("/api/tipos").json()}}
        html = pages.templates.get_template("404.html").render(ctx)
        b.write("404.html", prefix_links(html, base))
        for f in STATIC_DIR.iterdir():
            text = f.read_text(encoding="utf-8")
            b.write(f"static/{f.name}", prefix_links(text, base) if f.suffix == ".js" else text)
        b.write(".nojekyll", "")
    finally:
        pages.templates.env.globals.update(static_mode=False, base_path="", repo_url="", built_at="")
    print(f"Site estático em {out}: {b.files} arquivos, {b.bytes / 1e6:.1f} MB, "
          f"{time.perf_counter() - t0:.0f} s")
    return b


class PrettyHandler(SimpleHTTPRequestHandler):
    """Servidor local que imita o GitHub Pages: /pokemon/6 -> pokemon/6.html,
    site dentro da subpasta BASE e 404.html para endereços inexistentes."""

    base = ""

    def translate_path(self, path):
        clean = path.split("?", 1)[0].split("#", 1)[0]
        if self.base and clean.startswith(self.base):
            clean = clean[len(self.base):] or "/"
        full = Path(super().translate_path(clean))
        if full.is_dir():
            full = full / "index.html"
        elif not full.exists() and full.with_suffix(".html").exists():
            full = full.with_suffix(".html")
        return str(full)

    def send_error(self, code, message=None, explain=None):
        page = Path(self.directory) / "404.html"
        if code == 404 and page.exists():
            body = page.read_bytes()
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            super().send_error(code, message, explain)


def serve(out: Path, base: str, port: int) -> None:
    handler = partial(type("H", (PrettyHandler,), {"base": base}), directory=str(out))
    print(f"Abrindo http://127.0.0.1:{port}{base}/ (Ctrl+C para parar)")
    ThreadingHTTPServer(("127.0.0.1", port), handler).serve_forever()


def main() -> None:
    repo = os.environ.get("GITHUB_REPOSITORY", "eliezermmurca/pokemon-data-platform")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("site"), help="pasta de saída (padrão: site)")
    ap.add_argument("--base", default="/" + repo.split("/")[-1],
                    help="subpasta do site no GitHub Pages (padrão: /<repositório>)")
    ap.add_argument("--repo-url", default=f"https://github.com/{repo}")
    ap.add_argument("--serve", action="store_true", help="depois de gerar, serve o site localmente")
    ap.add_argument("--port", type=int, default=8001)
    args = ap.parse_args()
    base = "/" + args.base.strip("/") if args.base.strip("/") else ""
    build(args.out, base, args.repo_url)
    if args.serve:
        serve(args.out, base, args.port)


if __name__ == "__main__":
    main()
