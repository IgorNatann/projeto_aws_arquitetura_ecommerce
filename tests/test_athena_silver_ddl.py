"""As DDLs do Athena da Silver (sql/athena/silver) seguem o contrato silver.json."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from pipeline import contracts

DDL_DIR = Path(__file__).resolve().parent.parent / "sql" / "athena" / "silver"
TABLES = contracts.load("silver")["tables"]
COLUMN = re.compile(r"^\s+`?([a-z0-9_]+)`?\s+([A-Z]+(?:\(\d+,\s*\d+\))?),?$")


def ddl_for(name: str) -> str:
    (path,) = DDL_DIR.glob(f"*_{name}.sql")
    return path.read_text(encoding="utf-8")


def ddl_columns(sql: str) -> list[tuple[str, str]]:
    body = sql.split("(", 1)[1].split("\n)", 1)[0]
    return [m.groups() for line in body.splitlines() if (m := COLUMN.match(line))]


@pytest.mark.parametrize("name", list(TABLES))
def test_ddl_matches_contract(name):
    sql = ddl_for(name)
    expected = [(c["name"], c["type"].upper()) for c in TABLES[name]["columns"]]
    assert ddl_columns(sql) == expected
    assert f"silver.{name}" in sql
    assert f"/silver/{name}/" in sql
    partitioned = TABLES[name]["partition_date"] is not None or name == "data_quality_log"
    assert ("PARTITIONED BY" in sql) is partitioned
    if partitioned:
        assert "'projection.enabled' = 'true'" in sql


def test_database_ddl_exists():
    assert "CREATE DATABASE IF NOT EXISTS silver" in (DDL_DIR / "00_database.sql").read_text()
