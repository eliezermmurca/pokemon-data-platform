"""Testes do flow Prefect com as etapas substituídas por funções falsas.

Não acessa a API nem o banco real: só verifica a ordem dos passos e que
uma falha de qualidade interrompe o pipeline antes da exportação.
"""

import contextlib

import pytest
from prefect.testing.utilities import prefect_test_harness

from pokemon_platform.orchestration import flows
from pokemon_platform.transformation.quality import QualityError


@pytest.fixture(scope="module", autouse=True)
def prefect_server():
    # Sobe um servidor Prefect temporário e isolado só para os testes.
    with prefect_test_harness():
        yield


@pytest.fixture
def calls(monkeypatch):
    called: list[str] = []

    def record(name, result):
        def fake(*args, **kwargs):
            called.append(name)
            return result

        return fake

    monkeypatch.setattr(flows, "connect", lambda: contextlib.nullcontext(None))
    monkeypatch.setattr(flows, "run_ingestion", record("ingest", "load-info"))
    monkeypatch.setattr(flows, "bronze_row_counts", lambda: {"pokemon": 1})
    monkeypatch.setattr(flows, "run_silver", record("silver", {"pokemon": 1}))
    monkeypatch.setattr(flows, "run_gold", record("gold", ["01.sql"]))
    monkeypatch.setattr(flows, "run_quality", record("quality", [("regra", 0)]))
    monkeypatch.setattr(flows, "export_parquet", record("export", {}))
    return called


def test_flow_runs_steps_in_order(calls):
    flows.pokemon_pipeline()
    assert calls == ["ingest", "silver", "gold", "quality", "export"]


def test_skip_ingestion(calls):
    flows.pokemon_pipeline(skip_ingestion=True)
    assert calls == ["silver", "gold", "quality", "export"]


def test_quality_failure_stops_before_export(calls, monkeypatch):
    def failing(con):
        raise QualityError("falhou")

    monkeypatch.setattr(flows, "run_quality", failing)

    with pytest.raises(QualityError):
        flows.pokemon_pipeline(skip_ingestion=True)
    assert "export" not in calls
