"""Views e consultas do Athena sobre a Gold (sql/athena/views e docs/queries/gold).

O teste de ponta a ponta gera a Gold com a Lambda Gold sobre a Silver dos fixtures de
test_silver e roda as views e as consultas no DuckDB: um "Athena local" que pega erro de
coluna, de join e de sintaxe sem custo e sem conta AWS. Diferencas de dialeto com o
Athena (Trino) ainda podem existir.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

import athena_views
from pipeline import contracts
from pipeline.lambda_extract_silver import silver
from pipeline.lambda_transform_gold import lambda_function
from test_gold_lambda import gold_table
from test_silver import BUCKET, T1, load_all, s3  # noqa: F401

REPO_ROOT = Path(__file__).resolve().parent.parent
QUERIES = sorted((REPO_ROOT / "docs" / "queries" / "gold").glob("*.sql"))


class StubAthena:
    def __init__(self, states):
        self.states = list(states)
        self.started = []

    def start_query_execution(self, **kwargs):
        self.started.append(kwargs)
        return {"QueryExecutionId": "q-1"}

    def get_query_execution(self, QueryExecutionId):  # noqa: N803 - nome da API da AWS
        state = self.states.pop(0)
        return {"QueryExecution": {"Status": {"State": state, "StateChangeReason": "erro"}}}


def test_views_are_discovered_in_order():
    names = [p.name for p in athena_views.discover_views()]
    assert names == ["01_fact_channel_performance.sql", "02_fact_product_performance.sql"]


def test_run_query_waits_until_success():
    athena = StubAthena(["QUEUED", "RUNNING", "SUCCEEDED"])
    assert athena_views.run_query(athena, "SELECT 1", "wg", "db", poll_seconds=0) == "q-1"
    assert athena.started[0]["WorkGroup"] == "wg"
    assert athena.started[0]["QueryExecutionContext"] == {"Database": "db"}


def test_run_query_raises_on_failure():
    with pytest.raises(RuntimeError, match="FAILED"):
        athena_views.run_query(StubAthena(["FAILED"]), "SELECT 1", "wg", "db", poll_seconds=0)


def test_dry_run_lists_views(capsys):
    assert athena_views.main(["--dry-run"]) == 0
    assert "fact_channel_performance" in capsys.readouterr().out


@pytest.fixture
def duck(s3):  # noqa: F811
    duckdb = pytest.importorskip("duckdb")
    load_all(s3)
    silver.run_silver(s3, BUCKET, now=T1)
    connection = duckdb.connect()
    connection.execute("CREATE SCHEMA gold")
    for table in contracts.load("gold")["tables"]:
        event = {"table": table, "start_year": 2024, "end_year": 2024}
        lambda_function.run_gold(s3, BUCKET, event, now=T1)
        connection.from_df(gold_table(s3, table)).create(f"gold.{table}")
    for view in athena_views.discover_views():
        connection.execute(view.read_text(encoding="utf-8"))
    return connection


def run(duck, name: str) -> list[tuple]:
    (path,) = (q for q in QUERIES if q.stem.endswith(name))
    return duck.execute(path.read_text(encoding="utf-8")).fetchall()


def test_every_question_has_a_query():
    assert [q.name[:2] for q in QUERIES] == [f"{i:02d}" for i in range(1, 8)]


def test_queries_answer_the_business_questions(duck):
    # Gold dos fixtures: item 1 (pedido 100, 04/03/2024, segunda, receita 45,00) e
    # item 5 (pedido 101, 02/05/2024, quinta, produto inexistente, receita -10,00).
    assert run(duck, "tamanho_do_negocio") == [(2, 2, 2, Decimal("105.00"), Decimal("35.00"), 17.5)]
    assert [r[:2] + r[3:] for r in run(duck, "receita_mensal")] == [
        (2024, 3, 1, Decimal("45.00")),
        (2024, 5, 1, Decimal("-10.00")),
    ]
    assert [r[:3] for r in run(duck, "canal_mes_a_mes")] == [
        ("APP_MOBILE", 2024, 3),
        ("APP_MOBILE", 2024, 5),
    ]
    assert run(duck, "top_produtos")[0][:2] == ("Notebook", "Eletrônicos")
    assert run(duck, "top_clientes")[0][:2] == (1, "Ana")
    assert {r[1] for r in run(duck, "sazonalidade")} == {3, 5}
    assert {r[0] for r in run(duck, "fim_de_semana_vs_dia_util")} == {"dia util"}


def test_views_reconcile_with_the_fact(duck):
    receita = "SELECT sum(receita_liquida) FROM gold."
    fato = duck.execute(receita + "fact_sales").fetchone()[0]
    assert duck.execute(receita + "fact_channel_performance").fetchone()[0] == fato
    assert duck.execute(receita + "fact_product_performance").fetchone()[0] == fato
    margem = duck.execute(
        "SELECT margem_bruta FROM gold.fact_product_performance WHERE id_produto = 1"
    ).fetchone()[0]
    assert margem == Decimal("45.00") - Decimal("2000.00")  # custo atual do notebook
