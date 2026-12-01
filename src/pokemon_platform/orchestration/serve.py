"""Agendamento do pipeline com Prefect.

Uso:
    python -m pokemon_platform.orchestration.serve

O comando cria um *deployment* (o flow + agendamento) e fica rodando,
escutando o servidor do Prefect. No horário do cron, ou quando você clicar
em "Run" na interface, ele executa o flow neste computador.
Para parar: Ctrl+C.
"""

from pokemon_platform.orchestration.flows import pokemon_pipeline

# Toda segunda-feira às 06:00 (horário de Brasília).
# Os dados da PokéAPI mudam pouco, então uma carga semanal é suficiente.
CRON = "0 6 * * 1"
TIMEZONE = "America/Sao_Paulo"

if __name__ == "__main__":
    from prefect.schedules import Cron

    pokemon_pipeline.serve(
        name="pokemon-semanal",
        schedule=Cron(CRON, timezone=TIMEZONE),
        tags=["pokemon", "etl"],
        description="Carga semanal: PokéAPI -> bronze -> silver -> gold -> Parquet",
    )
