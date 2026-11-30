"""Conexão com o banco DuckDB do projeto.

O DuckDB é embutido: não existe servidor nem usuário/senha. "Conectar" é
abrir o arquivo `data/pokemon.duckdb`. Só um processo pode abrir o arquivo
para escrita por vez; vários podem abrir em modo somente leitura.
"""

import duckdb

from pokemon_platform.config import DATA_DIR, DUCKDB_PATH


def connect(read_only: bool = False) -> duckdb.DuckDBPyConnection:
    """Abre o banco. Use dentro de `with connect() as con:` para fechar ao final."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(DUCKDB_PATH), read_only=read_only)
