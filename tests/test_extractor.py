from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import boto3
import pyarrow as pa
import pytest
from moto import mock_aws

from pipeline import db, extractor, s3io

BUCKET = "bronze-test"
NOW = datetime(2026, 12, 5, 10, 30, tzinfo=UTC)
OLTP_SQL = Path(__file__).resolve().parent.parent / "sql" / "oltp"


def col(name, oid, mod=-1):
    return {"name": name, "type_oid": oid, "type_modifier": mod}


NUMERIC_12_2 = (12 << 16) + 2 + 4


class FakeConn:
    """Simula o pg8000: devolve linhas por tabela e respeita o watermark."""

    def __init__(self, data):
        self.data = data
        self.columns = []
        self.queries = []

    def run(self, sql, **params):
        self.queries.append((sql, params))
        table = sql.split("FROM rds_erp_ecommerce.")[1].split()[0]
        columns, rows = self.data[table]
        self.columns = columns
        if "wm" in params:
            rows = [r for r in rows if r[0] > params["wm"]]
        return rows


def fake_source():
    price = col("vl_preco", 1700, NUMERIC_12_2)
    return {
        "erp_hp_clie": ([col("cod_clie", 23), col("nm_clie", 1043, 204)], [[1, "Ana"]]),
        "erp_it_prod": ([col("cod_prod", 23), price], [[1, Decimal("9.90")]]),
        "erp_ov_cabe": (
            [col("nr_ov", 23), col("dt_ov", 1043, 24)],
            [[1, "2024-01-02"], [2, "01/03/2024"]],
        ),
        "erp_ov_item": ([col("id_item", 23)], [[1], [2]]),
        "erp_fn_pgto": ([col("id_pgto", 23)], [[1], [2]]),
    }


@pytest.fixture
def s3():
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-2")
        client.create_bucket(
            Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "us-east-2"}
        )
        yield client


@pytest.mark.parametrize(
    ("oid", "mod", "expected"),
    [
        (23, -1, pa.int32()),
        (20, -1, pa.int64()),
        (1700, NUMERIC_12_2, pa.decimal128(12, 2)),
        (1700, -1, pa.decimal128(38, 10)),
        (1043, 24, pa.string()),
        (1042, 5, pa.string()),
    ],
)
def test_arrow_type_maps_postgres_types(oid, mod, expected):
    assert extractor.arrow_type(oid, mod) == expected


def test_rows_to_arrow_keeps_source_types_and_adds_lineage():
    table = extractor.rows_to_arrow(
        [col("id", 23), col("valor", 1700, NUMERIC_12_2), col("dt", 1043)],
        [[1, Decimal("10.50"), "2024-01-01"], [2, None, None]],
        "run-1",
        NOW,
    )
    assert table.schema.field("valor").type == pa.decimal128(12, 2)
    assert table.column_names[-2:] == ["_run_id", "_ingested_at"]
    assert table.column("_run_id").to_pylist() == ["run-1", "run-1"]


def test_first_run_extracts_everything_and_saves_watermarks(s3):
    manifest = extractor.run(FakeConn(fake_source()), s3, BUCKET, "run-1", NOW)

    cabe = manifest["tables"]["erp_ov_cabe"]
    assert cabe["rows"] == 2
    assert cabe["key"] == "rds_erp_ecommerce/erp_ov_cabe/ingestion_date=2026-12-05/run-1.parquet"
    assert cabe["watermark"] == {"column": "nr_ov", "previous": 0, "current": 2}
    assert manifest["tables"]["erp_hp_clie"]["mode"] == "full"
    assert s3io.get_json(s3, BUCKET, "_control/watermarks/erp_ov_cabe.json")["value"] == 2

    bronze = s3io.read_parquet(s3, BUCKET, cabe["key"])
    assert bronze.column("dt_ov").to_pylist() == ["2024-01-02", "01/03/2024"]


def test_second_run_only_reextracts_full_tables(s3):
    source = fake_source()
    extractor.run(FakeConn(source), s3, BUCKET, "run-1", NOW)

    manifest = extractor.run(FakeConn(source), s3, BUCKET, "run-2", NOW)

    assert manifest["tables"]["erp_ov_cabe"]["rows"] == 0
    assert manifest["tables"]["erp_ov_cabe"]["key"] is None
    assert manifest["tables"]["erp_ov_cabe"]["watermark"]["current"] == 2
    assert manifest["tables"]["erp_hp_clie"]["rows"] == 1  # snapshot a cada execucao


def test_new_rows_advance_the_watermark(s3):
    source = fake_source()
    extractor.run(FakeConn(source), s3, BUCKET, "run-1", NOW)
    source["erp_ov_cabe"][1].append([3, "2024-02-02"])

    manifest = extractor.run(FakeConn(source), s3, BUCKET, "run-2", NOW)

    cabe = manifest["tables"]["erp_ov_cabe"]
    assert cabe["rows"] == 1
    assert cabe["watermark"] == {"column": "nr_ov", "previous": 2, "current": 3}


def test_watermark_is_not_saved_when_the_write_fails(s3, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("S3 indisponivel")

    monkeypatch.setattr(s3io, "put_parquet", boom)
    with pytest.raises(RuntimeError):
        extractor.run(FakeConn(fake_source()), s3, BUCKET, "run-1", NOW)
    assert s3io.get_json(s3, BUCKET, "_control/watermarks/erp_ov_cabe.json") is None


@pytest.mark.integration
def test_extracts_the_real_oltp_incrementally(seeded_database, s3):
    conn = db.connect(db.settings_from_env(seeded_database))
    try:
        first = extractor.run(conn, s3, BUCKET, "run-1", NOW)
        rows = {t: r["rows"] for t, r in first["tables"].items()}
        assert rows["erp_hp_clie"] == 49
        assert rows["erp_it_prod"] == 30
        assert rows["erp_ov_cabe"] == 500
        assert rows["erp_ov_item"] > 500

        # A funcao usa nomes sem schema (como no README do OLTP): precisa do search_path.
        conn.run("SET search_path TO rds_erp_ecommerce")
        conn.run("SELECT rds_erp_ecommerce.gerar_dados_pedidos()")  # +500 pedidos
        second = extractor.run(conn, s3, BUCKET, "run-2", NOW)
        assert second["tables"]["erp_ov_cabe"]["rows"] == 500
        assert second["tables"]["erp_ov_cabe"]["watermark"]["previous"] == 500

        bronze = s3io.read_parquet(s3, BUCKET, first["tables"]["erp_ov_cabe"]["key"])
        assert bronze.schema.field("vl_tot").type == pa.decimal128(12, 2)
        assert bronze.num_rows == 500
    finally:
        conn.close()
