import pytest

import rds_admin


def test_generated_password_is_long_and_shell_safe():
    passwords = {rds_admin.generate_password() for _ in range(20)}
    assert len(passwords) == 20
    for password in passwords:
        assert len(password) == 32
        assert set(password) <= set(rds_admin.PASSWORD_ALPHABET)


@pytest.mark.parametrize("role", ["Engenheiro", "x;drop", "", "a" * 64, "1abc", "-x", "a b"])
def test_set_password_rejects_unsafe_role_names(role):
    with pytest.raises(ValueError, match="invalido"):
        rds_admin.set_password({}, role, "x")


def test_role_name_accepts_the_iam_style_name():
    assert rds_admin.ROLE_NAME.match("engenheiro-dados-igor")


def test_cli_reports_missing_env_file(tmp_path, capsys):
    assert rds_admin.main(["--env-file", str(tmp_path / "nao.env"), "bancos"]) == 2
    assert "nao encontrado" in capsys.readouterr().err
