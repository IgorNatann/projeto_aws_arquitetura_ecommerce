import pytest

import apply_oltp


def test_discover_scripts_returns_real_scripts_in_order():
    names = [p.name for p in apply_oltp.discover_scripts(apply_oltp.SQL_DIR)]
    assert names == sorted(names)
    assert names[0].startswith("01_")
    assert names[-1].startswith("99_")


def test_discover_scripts_rejects_unnumbered_file(tmp_path):
    (tmp_path / "01_ok.sql").write_text("SELECT 1;")
    (tmp_path / "sem_numero.sql").write_text("SELECT 1;")
    with pytest.raises(ValueError, match="sem_numero.sql"):
        apply_oltp.discover_scripts(tmp_path)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("01_create_schema.sql", False),
        ("02_create_tables.sql", False),
        ("03_seed_clientes.sql", True),
        ("06_seed_pedidos.sql", True),
        ("99_verificacao.sql", False),
    ],
)
def test_is_seed_script(tmp_path, name, expected):
    assert apply_oltp.is_seed_script(tmp_path / name) is expected


def test_build_conninfo_applies_defaults():
    env = {"PGHOST": "h", "PGDATABASE": "d", "PGUSER": "u", "PGPASSWORD": "p"}
    info = apply_oltp.build_conninfo(env)
    assert info["port"] == 5432
    assert info["sslmode"] == "require"
    assert info["host"] == "h"


def test_build_conninfo_reports_missing_variables():
    with pytest.raises(ValueError, match="PGHOST.*PGPASSWORD"):
        apply_oltp.build_conninfo({"PGDATABASE": "d", "PGUSER": "u"})


def test_load_conninfo_reads_chosen_file_and_ignores_shell_env(tmp_path, monkeypatch):
    monkeypatch.setenv("PGHOST", "host-do-shell-nao-deve-valer")
    env_file = tmp_path / ".env.local"
    env_file.write_text(
        "PGHOST=localhost\nPGPORT=5433\nPGDATABASE=ecommerce\nPGUSER=postgres\nPGPASSWORD=x\n"
    )
    info = apply_oltp.load_conninfo(env_file)
    assert info["host"] == "localhost"
    assert info["port"] == 5433


def test_load_conninfo_missing_file(tmp_path):
    with pytest.raises(ValueError, match="nao encontrado"):
        apply_oltp.load_conninfo(tmp_path / "nao_existe.env")


def test_main_returns_error_code_for_missing_env_file(tmp_path, capsys):
    assert apply_oltp.main(["--env-file", str(tmp_path / "nao_existe.env")]) == 2
    assert "nao encontrado" in capsys.readouterr().err


def test_dry_run_does_not_connect(capsys):
    assert apply_oltp.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "03_seed_clientes.sql" in out
    assert "[carga]" in out


def test_dry_run_aws_lists_only_aws_scripts(capsys):
    assert apply_oltp.main(["--dry-run", "--aws"]) == 0
    out = capsys.readouterr().out
    assert "01_etl_reader.sql  [aws (idempotente)]" in out
    assert "seed" not in out


@pytest.mark.integration
def test_seeds_once_and_applies_aws_scripts_idempotently(scratch_database):
    import psycopg

    from conftest import conninfo

    info = conninfo(scratch_database)
    with psycopg.connect(**info) as conn:  # no RDS o papel rds_iam ja existe
        conn.execute(
            "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rds_iam') "
            "THEN CREATE ROLE rds_iam NOLOGIN; END IF; END $$"
        )
    oltp = apply_oltp.discover_scripts(apply_oltp.SQL_DIR)
    aws = apply_oltp.discover_scripts(apply_oltp.SQL_AWS_DIR)

    apply_oltp.run(oltp, info)
    with pytest.raises(SystemExit, match="ja possui clientes"):
        apply_oltp.run(oltp, info)  # a carga nao e idempotente: o runner aborta
    apply_oltp.run(aws, info, check_seed=False)
    apply_oltp.run(aws, info, check_seed=False)  # sql/aws/ e idempotente

    with psycopg.connect(**info) as conn:
        q = conn.execute
        assert q("SELECT count(*) FROM rds_erp_ecommerce.erp_ov_cabe").fetchone()[0] == 500
        assert q(
            "SELECT has_table_privilege('etl_reader', 'rds_erp_ecommerce.erp_ov_cabe', 'SELECT')"
        ).fetchone()[0]
        assert q(
            "SELECT pg_has_role('engenheiro_dados_igor', 'rds_erp_ecommerce_owner', 'MEMBER')"
        ).fetchone()[0]
        owner = q("SELECT tableowner FROM pg_tables WHERE tablename = 'erp_ov_cabe'").fetchone()[0]
        assert owner == "rds_erp_ecommerce_owner"
