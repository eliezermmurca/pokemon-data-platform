"""Configurações centrais do projeto.

Todos os caminhos e endereços ficam aqui para que nenhum outro módulo
precise "adivinhar" onde estão os dados ou qual URL usar.
"""

from pathlib import Path

# Raiz do repositório: src/pokemon_platform/config.py -> sobe 3 níveis.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Pasta de dados (fora do Git, pois é gerada pelo pipeline).
DATA_DIR = PROJECT_ROOT / "data"

# Banco analítico único do projeto. Cada camada é um schema dentro dele:
# bronze (dados brutos), silver (limpos) e gold (modelo para o BI).
DUCKDB_PATH = DATA_DIR / "pokemon.duckdb"

# Schema onde o dlt grava os dados brutos.
BRONZE_DATASET = "bronze"

# API pública e gratuita, sem autenticação.
POKEAPI_BASE_URL = "https://pokeapi.co/api/v2"

# Tamanho de página usado nas listagens da API.
POKEAPI_PAGE_SIZE = 200

# Requisições simultâneas. Valor baixo para respeitar a política de uso justo da PokéAPI.
DEFAULT_MAX_WORKERS = 8

# Consultas SQL versionadas (uma pasta por camada).
SQL_DIR = PROJECT_ROOT / "sql"

# Exportação da camada gold em Parquet, lida pelo Power BI.
GOLD_EXPORT_DIR = DATA_DIR / "gold"
