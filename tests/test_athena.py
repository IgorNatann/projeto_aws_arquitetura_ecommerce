# ruff: noqa: E402
"""Testes da Gold antiga (desenho com Terraform), suspensos ate o porte da Gold para o SAM (#10).

Eles dependiam da Silver antiga (Parquet no Bronze, quarentena), substituida pela Silver
dirigida por configuracao (ADR 0011). Ficam como referencia para o porte.
"""

import pytest

pytest.skip("Gold antiga: depende da Silver antiga; porte em #10", allow_module_level=True)

"""Views e consultas do Athena.

O teste de integracao roda o pipeline inteiro e executa as views e as consultas de
exemplo no DuckDB sobre o Parquet da Gold: e um "Athena local" que pega erro de
coluna, de join e de sintaxe sem custo e sem conta AWS.
"""

from pathlib import Path

import boto3
import pytest
from moto import mock_aws

import athena_views
from pipeline import bronze, contracts, db, extractor, gold, silver
from test_silver import BRONZE, RAW, SILVER, T1

GOLD = "gold-test"
REPO_ROOT = Path(__file__).resolve().parent.parent
QUERIES = sorted((REPO_ROOT / "docs" / "queries").glob("*.sql"))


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
    assert names == sorted(names)
    assert names[0].startswith("01_vw_")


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
    assert "vw_vendas_mensais" in capsys.readouterr().out


@pytest.mark.integration
def test_views_and_example_queries_run_on_the_gold(seeded_database, tmp_path):
    duckdb = pytest.importorskip("duckdb")
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-2")
        for bucket in (RAW, BRONZE, SILVER, GOLD):
            s3.create_bucket(
                Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": "us-east-2"}
            )
        conn = db.connect(db.settings_from_env(seeded_database))
        try:
            landed = extractor.run(conn, s3, RAW, "run-1", T1)
        finally:
            conn.close()
        manifest = bronze.run(s3, RAW, BRONZE, landed)
        silver.run(s3, BRONZE, SILVER, manifest)
        gold.run(s3, SILVER, GOLD, "run-1")
        for table in contracts.load("gold")["tables"]:
            path = tmp_path / f"{table}.parquet"
            path.write_bytes(s3.get_object(Bucket=GOLD, Key=gold.gold_key(table))["Body"].read())

    duck = duckdb.connect()
    for table in contracts.load("gold")["tables"]:
        parquet = (tmp_path / f"{table}.parquet").as_posix()
        # DDL nao aceita parametros; nome e caminho vem do contrato e do tmp_path do pytest.
        duck.execute(f"CREATE VIEW {table} AS SELECT * FROM read_parquet('{parquet}')")  # noqa: S608
    for view in athena_views.discover_views():
        duck.execute(view.read_text(encoding="utf-8"))
        name = view.stem[3:]
        assert duck.execute(f"SELECT count(*) FROM {name}").fetchone()[0] > 0, name  # noqa: S608
    for query in QUERIES:
        rows = duck.execute(query.read_text(encoding="utf-8")).fetchall()
        assert rows, query.name

    receita_view = duck.execute("SELECT sum(receita) FROM vw_vendas_mensais").fetchone()[0]
    receita_fato = duck.execute(
        "SELECT sum(valor_total) FROM fato_pedidos WHERE status = 'PAGO'"
    ).fetchone()[0]
    assert receita_view == receita_fato
