"""Portao antes do deploy (scripts/sam_deploy.py): testes das Lambdas, template e build.

Uso (na raiz do repositorio):
    uv run python scripts/pre_deploy.py            # roda tudo e para no primeiro erro
    uv run python scripts/pre_deploy.py --dry-run  # so lista os passos

Os mesmos passos rodam no CI (jobs ``testes das Lambdas`` e ``sam``). O deploy so deve
seguir com todos verdes (ADR 0013). O ``sam build`` precisa de um Python 3.12 com pip no PATH
(por exemplo, ``uv venv --seed --python 3.12`` fora do repositorio).
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from collections.abc import Callable, Sequence

TEMPLATE = "infra/sam/template.yaml"
STEPS: tuple[tuple[str, list[str]], ...] = (
    ("testes das Lambdas", ["uv", "run", "pytest", "-q", "-m", "not integration"]),
    ("validar o template", ["sam", "validate", "--lint", "--template", TEMPLATE]),
    ("build", ["sam", "build", "--template", TEMPLATE]),
)


def run_command(cmd: list[str]) -> int:
    """Roda o comando; no Windows o ``sam`` e um ``.cmd``, por isso o caminho vem do PATH."""
    exe = shutil.which(cmd[0])
    if exe is None:
        print(f"{cmd[0]} nao esta no PATH")
        return 127
    return subprocess.run([exe, *cmd[1:]], check=False).returncode  # noqa: S603


def run_steps(
    steps: Sequence[tuple[str, list[str]]],
    runner: Callable[[list[str]], int] = run_command,
) -> int:
    """Roda os passos em ordem; devolve o codigo do primeiro que falhar (0 se todos passarem)."""
    for name, cmd in steps:
        print(f"==> {name}: {' '.join(cmd)}", flush=True)
        code = runner(cmd)
        if code != 0:
            print(f"FALHOU: {name} (codigo {code}). Nao faca o deploy.")
            return code
    print("OK: pode seguir com o scripts/sam_deploy.py --skip-build.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="so lista os passos")
    args = parser.parse_args(argv)
    if args.dry_run:
        for name, cmd in STEPS:
            print(f"{name}: {' '.join(cmd)}")
        return 0
    return run_steps(STEPS)


if __name__ == "__main__":
    raise SystemExit(main())
