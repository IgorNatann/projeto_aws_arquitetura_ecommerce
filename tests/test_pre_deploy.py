"""O portao do deploy para no primeiro passo que falhar."""

from __future__ import annotations

import pre_deploy


def test_stops_at_the_first_failure(capsys):
    called = []

    def runner(cmd):
        called.append(cmd[0])
        return 1 if cmd[0] == "b" else 0

    steps = [("a", ["a"]), ("b", ["b"]), ("c", ["c"])]
    assert pre_deploy.run_steps(steps, runner) == 1
    assert called == ["a", "b"]
    assert "Nao faca o deploy" in capsys.readouterr().out


def test_all_green():
    assert pre_deploy.run_steps([("a", ["a"])], lambda cmd: 0) == 0


def test_tests_come_before_the_build():
    names = [name for name, _ in pre_deploy.STEPS]
    assert names == ["testes das Lambdas", "validar o template", "build"]
    assert pre_deploy.main(["--dry-run"]) == 0
