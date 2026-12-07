from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import boto3
import pyarrow as pa
import pytest
from moto import mock_aws

from pipeline import bronze, contracts, db, extractor, oltp_loader, s3io

LAKE = "lake-test"
RAW, BRONZE = f"{LAKE}/raw", f"{LAKE}/bronze"
T1 = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)
OLTP_SQL = Path(__file__).resolve().parent.parent / "sql" / "oltp"


@pytest.fixture
def s3():
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-2")
        client.create_bucket(
            Bucket=LAKE, CreateBucketConfiguration={"LocationConstraint": "us-east-2"}
        )
        yield client


def raw_table(name: str, rows: list[dict]) -> pa.Table:
    schema = contracts.arrow_schema("bronze", name)
    lineage = {"_run_id": "run-1", "_ingested_at": T1}
    return pa.Table.from_pylist([{**r, **lineage} for r in rows], schema=schema)


def land(s3, name: str, table: pa.Table, rows: int | None = None) -> dict:
    key = extractor.bronze_key(name, "2026-12-05", "run-1")
    s3io.put_parquet(s3, RAW, key, table)
    return {"key": key, "rows": table.num_rows if rows is None else rows}


def manifest(**tables) -> dict:
    return {"run_id": "run-1", "raw_bucket": RAW, "tables": tables}


def pagamentos(*ids):
    return raw_table(
        "erp_fn_pgto",
        [{"id_pgto": i, "nr_ov": 1, "vl_pgto": Decimal("10.00"), "nr_parcela": 1} for i in ids],
    )


def keys(s3, prefix):
    return sorted(
        o["Key"] for o in s3.list_objects_v2(Bucket=LAKE, Prefix=prefix).get("Contents", [])
    )


def test_valid_files_are_promoted_with_the_same_key(s3):
    info = land(s3, "erp_fn_pgto", pagamentos(1, 2))
    result = bronze.run(
        s3, RAW, BRONZE, manifest(erp_fn_pgto=info, erp_ov_item={"key": None, "rows": 0})
    )

    assert keys(s3, "bronze/") == [f"bronze/{info['key']}"]
    assert keys(s3, "raw/") == [f"raw/{info['key']}"]  # o pouso fica intacto
    assert result["bronze_bucket"] == BRONZE
    assert result["tables"]["erp_fn_pgto"]["key"] == info["key"]
    assert result["tables"]["erp_ov_item"]["key"] is None
    promoted = s3io.read_parquet(s3, BRONZE, info["key"])
    assert promoted.equals(s3io.read_parquet(s3, RAW, info["key"]))


def test_schema_drift_blocks_the_whole_run(s3):
    ok = land(s3, "erp_fn_pgto", pagamentos(1))
    item = raw_table("erp_ov_item", [{"id_item": 1, "nr_ov": 1, "cod_prod": 1, "qt_item": 1}])
    bad = land(s3, "erp_ov_item", item.append_column("coluna_nova", pa.array(["x"])))

    with pytest.raises(bronze.ContractViolation, match="coluna_nova"):
        bronze.run(s3, RAW, BRONZE, manifest(erp_fn_pgto=ok, erp_ov_item=bad))
    assert keys(s3, "bronze/") == []  # tudo ou nada


def test_wrong_type_is_rejected():
    table = pagamentos(1).set_column(0, "id_pgto", pa.array([1], type=pa.int64()))
    problems = bronze.validate("erp_fn_pgto", table, 1)
    assert problems == ["id_pgto: tipo int64, esperado int32"]


def test_row_count_must_match_the_manifest():
    assert bronze.validate("erp_fn_pgto", pagamentos(1, 2), 3) == [
        "2 linhas no arquivo, 3 no manifesto"
    ]


def test_primary_key_must_be_unique_and_not_null():
    assert "chave id_pgto duplicada" in bronze.validate("erp_fn_pgto", pagamentos(1, 1), 2)
    nulls = pagamentos(1).set_column(0, "id_pgto", pa.array([None], type=pa.int32()))
    assert "1 chave(s) id_pgto nula(s)" in bronze.validate("erp_fn_pgto", nulls, 1)


def test_unknown_table_is_rejected(s3):
    info = land(s3, "erp_fn_pgto", pagamentos(1))
    with pytest.raises(bronze.ContractViolation, match="fora do contrato"):
        bronze.run(s3, RAW, BRONZE, manifest(tabela_nova=info))


@pytest.mark.integration
def test_real_extraction_passes_the_contract(scratch_database, s3):
    conn = db.connect(db.settings_from_env(scratch_database))
    try:
        oltp_loader.load(conn, oltp_loader.discover_scripts(OLTP_SQL), [])
        landed = extractor.run(conn, s3, RAW, "run-1", T1)
    finally:
        conn.close()

    promoted = bronze.run(s3, RAW, BRONZE, landed)

    assert set(promoted["tables"]) == set(contracts.load("bronze")["tables"])
    assert len(keys(s3, "bronze/rds_erp_ecommerce/")) == 5
    assert keys(s3, "bronze/_control/") == []  # watermarks ficam so no raw/
    assert keys(s3, "raw/_control/watermarks/")
