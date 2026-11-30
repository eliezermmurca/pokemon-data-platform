"""Ponto de entrada da ingestão.

Uso:
    python -m pokemon_platform.ingestion.run              # carga completa
    python -m pokemon_platform.ingestion.run --limit 20   # teste rápido
"""

import argparse
import time

import dlt
import duckdb

from pokemon_platform.config import BRONZE_DATASET, DATA_DIR, DEFAULT_MAX_WORKERS, DUCKDB_PATH
from pokemon_platform.ingestion.pokeapi_source import pokeapi_source


def build_pipeline() -> dlt.Pipeline:
    """Cria o pipeline dlt que liga o source ao DuckDB.

    Conexão: o destino `duckdb` recebe o caminho do arquivo .duckdb.
    O dlt abre a conexão, cria o schema `bronze` e as tabelas, grava os dados
    e fecha a conexão ao final. Não há servidor: o DuckDB é um arquivo local.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return dlt.pipeline(
        pipeline_name="pokeapi_bronze",
        destination=dlt.destinations.duckdb(str(DUCKDB_PATH)),
        dataset_name=BRONZE_DATASET,
    )


def run_ingestion(
    limit: int | None = None,
    max_workers: int = DEFAULT_MAX_WORKERS,
    endpoints: list[str] | None = None,
):
    """Executa extração + normalização + carga e devolve o LoadInfo do dlt."""
    pipeline = build_pipeline()
    return pipeline.run(pokeapi_source(limit=limit, max_workers=max_workers, endpoints=endpoints))


def bronze_row_counts() -> dict[str, int]:
    """Conta as linhas de cada tabela da camada bronze (ignora tabelas internas do dlt)."""
    with duckdb.connect(str(DUCKDB_PATH), read_only=True) as con:
        tables = con.execute(
            """
            select table_name from information_schema.tables
            where table_schema = ? and table_name not like '\\_dlt%' escape '\\'
            order by table_name
            """,
            [BRONZE_DATASET],
        ).fetchall()
        return {
            t: con.execute(f'select count(*) from {BRONZE_DATASET}."{t}"').fetchone()[0]
            for (t,) in tables
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingestão PokéAPI -> DuckDB (bronze)")
    parser.add_argument("--limit", type=int, default=None, help="máximo de itens por endpoint")
    parser.add_argument("--workers", type=int, default=DEFAULT_MAX_WORKERS)
    parser.add_argument("--endpoints", nargs="*", default=None)
    args = parser.parse_args()

    start = time.perf_counter()
    load_info = run_ingestion(args.limit, args.workers, args.endpoints)
    elapsed = time.perf_counter() - start

    print(load_info)
    print(f"\nTempo total: {elapsed:.1f}s\nLinhas por tabela (bronze):")
    for table, count in bronze_row_counts().items():
        print(f"  {table:<35} {count:>7}")


if __name__ == "__main__":
    main()
