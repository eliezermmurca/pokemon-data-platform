"""Orquestração do pipeline com Prefect.

Conceitos:
- @task: um passo do pipeline. O Prefect registra início, fim, duração,
  logs e estado (Completed, Failed...) e pode repetir em caso de falha.
- @flow: o pipeline em si; chama as tasks na ordem e define as dependências.

As tasks apenas "embrulham" funções que já existem nas etapas 1 e 2.
Assim a lógica continua testável sem o Prefect, e o Prefect só adiciona
retry, logs, histórico e agendamento.
"""

from prefect import flow, get_run_logger, task
from prefect.artifacts import create_table_artifact

from pokemon_platform.db import connect
from pokemon_platform.ingestion.run import bronze_row_counts, run_ingestion
from pokemon_platform.transformation.gold import export_parquet, run_gold
from pokemon_platform.transformation.quality import run_quality
from pokemon_platform.transformation.silver import run_silver

# ------------------------------------------------------------------ tasks
# Cada task abre e fecha a própria conexão com o DuckDB. Motivo: tasks são
# unidades independentes (podem ser repetidas isoladamente), e o DuckDB só
# aceita um escritor por vez, então nenhuma conexão fica aberta entre passos.


@task(retries=2, retry_delay_seconds=60, log_prints=True)
def ingest(limit: int | None = None) -> dict[str, int]:
    """PokéAPI -> bronze. Única task que depende da rede, por isso tem retry."""
    load_info = run_ingestion(limit=limit)
    print(load_info)
    return bronze_row_counts()


@task
def build_silver() -> dict[str, int]:
    with connect() as con:
        return run_silver(con)


@task
def build_gold() -> list[str]:
    with connect() as con:
        return run_gold(con)


@task
def check_quality() -> list[tuple[str, int]]:
    """Se alguma regra falhar, lança QualityError: a task e o flow ficam 'Failed'
    e a exportação não acontece."""
    with connect() as con:
        return run_quality(con)


@task
def export_gold() -> list[str]:
    with connect() as con:
        return [str(p) for p in export_parquet(con).values()]


# ------------------------------------------------------------------ flow


@flow(name="pokemon-data-pipeline", log_prints=True)
def pokemon_pipeline(limit: int | None = None, skip_ingestion: bool = False) -> dict:
    """Pipeline completo: ingestão -> silver -> gold -> qualidade -> Parquet.

    limit: máximo de itens por endpoint na ingestão (teste rápido).
    skip_ingestion: reprocessa só a transformação usando a bronze existente
                    (útil ao mudar uma regra de negócio, sem chamar a API).
    """
    logger = get_run_logger()

    bronze = None if skip_ingestion else ingest(limit)
    if bronze:
        logger.info("Bronze: %s linhas em %s tabelas", sum(bronze.values()), len(bronze))

    silver = build_silver()
    gold = build_gold()
    checks = check_quality()
    files = export_gold()

    # Artefato: tabela visível na interface do Prefect, na página da execução.
    create_table_artifact(
        key="pokemon-quality-checks",
        table=[{"regra": d, "violacoes": n} for d, n in checks],
        description="Resultado dos testes de qualidade da camada gold",
    )
    logger.info("Pipeline concluído: %s arquivos Parquet exportados", len(files))
    return {"bronze": bronze, "silver": silver, "gold_sql": gold, "parquet": files}


if __name__ == "__main__":
    # Execução manual única: python -m pokemon_platform.orchestration.flows
    pokemon_pipeline()
