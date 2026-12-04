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


def test_dry_run_does_not_connect(capsys):
    assert apply_oltp.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "03_seed_clientes.sql" in out
    assert "[carga]" in out
