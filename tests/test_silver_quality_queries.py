"""As consultas de qualidade da Silver (docs/queries/silver) rodam no DuckDB sobre a Silver
gerada pelos fixtures de test_silver. Pega coluna renomeada e erro de sintaxe sem custo;
diferencas de dialeto com o Athena (Trino) ainda podem existir."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from pipeline import contracts, s3io
from pipeline.lambda_extract_silver import silver
from test_silver import BUCKET, T1, keys, load_all, s3, silver_table  # noqa: F401

duckdb = pytest.importorskip("duckdb")

QUERY_DIR = Path(__file__).resolve().parent.parent / "docs" / "queries" / "silver"
QUERIES = sorted(QUERY_DIR.glob("*.sql"))


def quality_log(s3) -> pd.DataFrame:  # noqa: F811
    """O log com a particao table_name, que no Athena vem do caminho no S3."""
    frames = []
    for key in keys(s3, "silver/data_quality_log/"):
        frame = s3io.read_parquet(s3, BUCKET, key).to_pandas()
        frame["table_name"] = key.split("table_name=")[1].split("/")[0]
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


@pytest.fixture
def con(s3):  # noqa: F811
    load_all(s3)
    silver.run_silver(s3, BUCKET, now=T1)
    connection = duckdb.connect()
    connection.execute("CREATE SCHEMA silver")
    # regexp_like e do Trino; no DuckDB o equivalente e regexp_matches
    connection.execute("CREATE MACRO regexp_like(s, p) AS regexp_matches(s, p)")
    for name in contracts.load("silver")["tables"]:
        frame = quality_log(s3) if name == "data_quality_log" else silver_table(s3, name)
        connection.from_df(frame).create(f"silver.{name}")
    yield connection
    connection.close()


def run(con, name: str) -> list[tuple]:
    return con.execute((QUERY_DIR / f"{name}.sql").read_text(encoding="utf-8")).fetchall()


def test_every_query_runs(con):
    assert len(QUERIES) == 7
    for path in QUERIES:
        con.execute(path.read_text(encoding="utf-8")).fetchall()


def test_quality_log_shows_the_removed_items(con):
    rows = run(con, "01_log_qualidade")
    removed = {(r[0], r[1]) for r in rows if r[3] == "row_removed"}
    assert removed == {("itens_pedido", "drop_null_fk"), ("itens_pedido", "validity_filter")}


def test_paid_orders_without_payment(con):
    assert run(con, "02_pedidos_pagos_sem_pagamento") == [(103, "PAGO", True, 0)]


def test_keys_are_unique(con):
    rows = run(con, "03_unicidade_chaves")
    assert len(rows) == 6
    assert all(r[4] == 0 for r in rows)


def test_invalid_emails_were_nullified(con):
    # 4 clientes: 2 e-mails validos, 1 texto 'NULL' e 1 invalido anulado
    assert run(con, "04_emails_invalidos") == [(4, 2, 2, 0)]


def test_no_zero_or_negative_quantity(con):
    assert run(con, "05_quantidade_itens") == [(0, 0)]


def test_status_and_channel_are_in_domain(con):
    assert dict(run(con, "06_pedidos_por_status")) == {"PAGO": 4, "CANCELADO": 1}
    assert dict(run(con, "07_pedidos_por_canal")) == {"WEBSITE": 3, "APP_MOBILE": 2}
