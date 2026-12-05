from pathlib import Path

import pytest

from pipeline import db, oltp_loader

REPO_ROOT = Path(__file__).resolve().parent.parent
OLTP_SQL = REPO_ROOT / "sql" / "oltp"
AWS_SQL = REPO_ROOT / "sql" / "aws"


class FakeConn:
    """Registra os comandos; simula um banco vazio ou ja carregado."""

    def __init__(self, seeded: bool, fail_on: str | None = None):
        self.seeded = seeded
        self.fail_on = fail_on
        self.statements: list[str] = []

    def run(self, sql, **params):
        self.statements.append(sql)
        if self.fail_on and self.fail_on in sql:
            raise RuntimeError("falha simulada")
        if sql.startswith("SELECT to_regclass"):
            return [[self.seeded]]
        if sql.startswith("SELECT count(*)"):
            return [[49 if self.seeded else 0]]
        return []


def test_discover_scripts_orders_and_tolerates_missing_dir(tmp_path):
    names = [p.name for p in oltp_loader.discover_scripts(OLTP_SQL)]
    assert names == sorted(names)
    assert names[0] == "01_create_schema.sql"
    assert oltp_loader.discover_scripts(tmp_path / "nao-existe") == []


def test_load_applies_everything_in_one_transaction_when_empty(tmp_path):
    a, b = tmp_path / "01_a.sql", tmp_path / "01_grants.sql"
    a.write_text("SELECT 'a'")
    b.write_text("SELECT 'grants'")
    conn = FakeConn(seeded=False)
    result = oltp_loader.load(conn, [a], [b])
    begin = conn.statements.index("BEGIN")
    assert conn.statements[begin + 1 : begin + 4] == ["SELECT 'a'", "SELECT 'grants'", "COMMIT"]
    assert result["oltp_loaded_now"] is True


def test_load_skips_seed_but_reapplies_grants_when_seeded(tmp_path):
    a, b = tmp_path / "01_a.sql", tmp_path / "01_grants.sql"
    a.write_text("SELECT 'a'")
    b.write_text("SELECT 'grants'")
    conn = FakeConn(seeded=True)
    result = oltp_loader.load(conn, [a], [b])
    assert "SELECT 'a'" not in conn.statements
    assert result["applied"] == [f"{tmp_path.name}/01_grants.sql"]


def test_load_rolls_back_on_failure(tmp_path):
    a = tmp_path / "01_a.sql"
    a.write_text("SELECT 'boom'")
    conn = FakeConn(seeded=False, fail_on="boom")
    with pytest.raises(RuntimeError):
        oltp_loader.load(conn, [a], [])
    assert conn.statements[-1] == "ROLLBACK"


@pytest.mark.integration
def test_load_seeds_a_fresh_database_once(scratch_database):
    conn = db.connect(db.settings_from_env(scratch_database))
    try:
        # No RDS o papel rds_iam ja existe; no Docker o teste o cria.
        conn.run(
            "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rds_iam') "
            "THEN CREATE ROLE rds_iam NOLOGIN; END IF; END $$"
        )
        oltp = oltp_loader.discover_scripts(OLTP_SQL)
        aws = oltp_loader.discover_scripts(AWS_SQL)

        first = oltp_loader.load(conn, oltp, aws)
        assert first["oltp_loaded_now"] is True
        assert first["counts"]["erp_hp_clie"] == 49
        assert first["counts"]["erp_it_prod"] == 30
        assert first["counts"]["erp_ov_cabe"] == 500

        second = oltp_loader.load(conn, oltp, aws)
        assert second["oltp_loaded_now"] is False
        assert second["counts"] == first["counts"]

        can_read = conn.run(
            "SELECT has_table_privilege('etl_reader', 'rds_erp_ecommerce.erp_ov_cabe', 'SELECT')"
        )[0][0]
        assert can_read is True
    finally:
        conn.close()
