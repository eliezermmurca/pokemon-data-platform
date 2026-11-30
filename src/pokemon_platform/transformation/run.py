"""Ponto de entrada da transformação: bronze -> silver -> gold -> testes -> Parquet.

Uso:
    python -m pokemon_platform.transformation.run
"""

import time

from pokemon_platform.db import connect
from pokemon_platform.transformation.gold import export_parquet, run_gold
from pokemon_platform.transformation.quality import run_quality
from pokemon_platform.transformation.silver import run_silver


def run_transformation() -> dict:
    """Executa todas as etapas em uma única conexão com o DuckDB.

    Os testes de qualidade rodam ANTES da exportação: se falharem, os
    Parquet antigos (válidos) continuam lá e o Power BI não lê dados quebrados.
    """
    with connect() as con:
        silver_counts = run_silver(con)
        gold_files = run_gold(con)
        checks = run_quality(con)
        exported = export_parquet(con)
    return {"silver": silver_counts, "gold_sql": gold_files, "checks": checks, "parquet": exported}


def main() -> None:
    start = time.perf_counter()
    result = run_transformation()
    elapsed = time.perf_counter() - start

    print("Silver (linhas por tabela):")
    for table, count in result["silver"].items():
        print(f"  {table:<22} {count:>7}")
    print("\nGold (SQL executados):", ", ".join(result["gold_sql"]))
    print(f"\nTestes de qualidade: {len(result['checks'])} OK")
    print(f"Parquet exportados: {len(result['parquet'])} arquivos em data/gold/")
    print(f"\nTempo total: {elapsed:.1f}s")


if __name__ == "__main__":
    main()
