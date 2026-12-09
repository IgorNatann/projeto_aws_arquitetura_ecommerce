"""As DDLs do Athena da Gold (sql/athena/gold) seguem o contrato gold.json."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from pipeline import contracts

DDL_DIR = Path(__file__).resolve().parent.parent / "sql" / "athena" / "gold"
TABLES = contracts.load("gold")["tables"]
COLUMN = re.compile(r"^\s+`?([a-z0-9_]+)`?\s+([A-Z]+(?:\(\d+,\s*\d+\))?),?$")


def ddl_for(name: str) -> str:
    (path,) = DDL_DIR.glob(f"[0-9][0-9]_{name}.sql")
    return path.read_text(encoding="utf-8")


def ddl_columns(sql: str) -> list[tuple[str, str]]:
    body = sql.split("(", 1)[1].split("\n)", 1)[0]
    return [m.groups() for line in body.splitlines() if (m := COLUMN.match(line))]


@pytest.mark.parametrize("name", list(TABLES))
def test_ddl_matches_contract(name):
    sql = ddl_for(name)
    expected = [(c["name"], c["type"].upper()) for c in TABLES[name]["columns"]]
    assert ddl_columns(sql) == expected
    assert f"gold.{name} (" in sql
    assert f"/gold/{name}/'" in sql
    partitioned = TABLES[name]["partitioned"]
    assert ("PARTITIONED BY (`year` INT, `month` INT)" in sql) is partitioned
    assert ("'projection.enabled' = 'true'" in sql) is partitioned


def test_database_ddl_exists():
    assert "CREATE DATABASE IF NOT EXISTS gold" in (DDL_DIR / "00_database.sql").read_text()
