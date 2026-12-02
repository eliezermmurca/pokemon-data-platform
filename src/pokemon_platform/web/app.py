"""Aplicação web: API REST + páginas, sobre os Parquet da camada gold.

Uso:
    python -m pokemon_platform.web            # http://127.0.0.1:8000
    python -m pokemon_platform.web --port 8080
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles

from pokemon_platform.config import GOLD_EXPORT_DIR
from pokemon_platform.web import api, pages
from pokemon_platform.web.repository import Repository

STATIC_DIR = Path(__file__).parent / "static"


def create_app(gold_dir: Path = GOLD_EXPORT_DIR) -> FastAPI:
    """Fábrica da aplicação. Recebe a pasta da gold para os testes poderem
    apontar para Parquet de exemplo, sem depender dos dados reais."""
    app = FastAPI(
        title="Pokémon Data Platform",
        description="API e páginas sobre a camada gold (PokéAPI → dlt → DuckDB → Parquet).",
        version="1.0.0",
    )
    # O repositório é criado uma vez e compartilhado por todas as requisições.
    app.state.repo = Repository(gold_dir)
    # Páginas de exploração embutem a base inteira (~0,5 MB de JSON);
    # compactar com gzip reduz o tráfego em ~85%.
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.include_router(api.router)
    app.include_router(pages.router)
    return app
