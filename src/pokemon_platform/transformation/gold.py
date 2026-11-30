"""Camada gold: modelo dimensional em SQL + exportação Parquet.

Por que SQL aqui (e não Polars)?
- A gold é feita de JOINs, agregações e rankings: é exatamente o que SQL
  faz melhor e o que qualquer analista entende ao ler o repositório.
- Cada arquivo em `sql/gold/` é uma etapa autocontida, versionada no Git
  e executável à mão no DuckDB para depuração.
"""

from pathlib import Path

import duckdb

from pokemon_platform.config import GOLD_EXPORT_DIR, SQL_DIR

GOLD_SCHEMA = "gold"


def run_sql_folder(con: duckdb.DuckDBPyConnection, folder: Path) -> list[str]:
    """Executa os .sql da pasta em ordem alfabética (01_, 02_...).

    A numeração garante as dependências: dim_pokemon (02) existe antes de
    fct_evolution (06), que depende dela.
    """
    executed = []
    for sql_file in sorted(folder.glob("*.sql")):
        con.execute(sql_file.read_text(encoding="utf-8"))
        executed.append(sql_file.name)
    return executed


def gold_tables(con: duckdb.DuckDBPyConnection) -> list[str]:
    rows = con.execute(
        "select table_name from information_schema.tables where table_schema = ? order by 1",
        [GOLD_SCHEMA],
    ).fetchall()
    return [name for (name,) in rows]


def export_parquet(con: duckdb.DuckDBPyConnection, out_dir: Path = GOLD_EXPORT_DIR) -> dict[str, Path]:
    """Copia cada tabela gold para um arquivo .parquet.

    Por que Parquet para o Power BI? O Power BI lê Parquet nativamente
    (Obter dados > Parquet), sem instalar driver ODBC do DuckDB. Parquet é
    colunar e comprimido: arquivos pequenos, tipos preservados.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    exported = {}
    for table in gold_tables(con):
        path = out_dir / f"{table}.parquet"
        con.execute(f"copy {GOLD_SCHEMA}.{table} to '{path.as_posix()}' (format parquet)")
        exported[table] = path
    return exported


def run_gold(con: duckdb.DuckDBPyConnection) -> list[str]:
    con.execute(f"create schema if not exists {GOLD_SCHEMA}")
    return run_sql_folder(con, SQL_DIR / "gold")
