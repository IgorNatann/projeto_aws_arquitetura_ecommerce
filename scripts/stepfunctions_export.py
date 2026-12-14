"""Exporta as maquinas de estado do Step Functions para infra/stepfunctions/.

As maquinas sao criadas e editadas no console (fora da stack SAM, ver
``infra/stepfunctions/README.md``). Este script traz o que esta publicado para o
repositorio, para versionar e revisar em PR:

- ``<maquina>.asl.json``: a definicao (Amazon States Language);
- ``<maquina>.config.json``: tipo, role, log, tracing e as policies da role.

Uso (credenciais da AWS no shell, via ``aws login``):
    uv run python scripts/stepfunctions_export.py           # grava os arquivos
    uv run python scripts/stepfunctions_export.py --check   # so compara; sai 1 se divergir
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "infra" / "stepfunctions"
REGION = "us-east-2"
ACCOUNT_ID = "208340744876"
STATE_MACHINES = ("step-datalake-ingestion", "step-datalake-sales-gold")


def _dump(data: object) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def state_machine_arn(name: str) -> str:
    return f"arn:aws:states:{REGION}:{ACCOUNT_ID}:stateMachine:{name}"


def role_info(iam, role_arn: str) -> dict:
    """Trust policy e policies (gerenciadas e inline) da role, com o documento de cada uma."""
    role_name = role_arn.rsplit("/", 1)[-1]
    role = iam.get_role(RoleName=role_name)["Role"]
    managed = {}
    for attached in iam.list_attached_role_policies(RoleName=role_name)["AttachedPolicies"]:
        policy = iam.get_policy(PolicyArn=attached["PolicyArn"])["Policy"]
        version = iam.get_policy_version(
            PolicyArn=attached["PolicyArn"], VersionId=policy["DefaultVersionId"]
        )
        managed[attached["PolicyName"]] = version["PolicyVersion"]["Document"]
    inline = {
        name: iam.get_role_policy(RoleName=role_name, PolicyName=name)["PolicyDocument"]
        for name in iam.list_role_policies(RoleName=role_name)["PolicyNames"]
    }
    return {
        "role_name": role_name,
        "trust_policy": role["AssumeRolePolicyDocument"],
        "managed_policies": dict(sorted(managed.items())),
        "inline_policies": dict(sorted(inline.items())),
    }


def render(name: str, description: dict, role: dict) -> dict[str, str]:
    """Arquivos de uma maquina a partir do ``describe_state_machine`` e da role."""
    logging = description.get("loggingConfiguration", {})
    config = {
        "name": name,
        "type": description["type"],
        "role_arn": description["roleArn"],
        "logging_level": logging.get("level", "OFF"),
        "include_execution_data": logging.get("includeExecutionData", False),
        "tracing_enabled": description.get("tracingConfiguration", {}).get("enabled", False),
        "role": role,
    }
    return {
        f"{name}.asl.json": _dump(json.loads(description["definition"])),
        f"{name}.config.json": _dump(config),
    }


def export(sfn, iam, names: tuple[str, ...] = STATE_MACHINES) -> dict[str, str]:
    files: dict[str, str] = {}
    for name in names:
        description = sfn.describe_state_machine(stateMachineArn=state_machine_arn(name))
        files |= render(name, description, role_info(iam, description["roleArn"]))
    return files


def drift(files: dict[str, str], out_dir: Path = OUT_DIR) -> list[str]:
    """Arquivos que faltam no repositorio ou diferem do que esta publicado."""
    return [
        name
        for name, text in sorted(files.items())
        if not (out_dir / name).exists() or (out_dir / name).read_text(encoding="utf-8") != text
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="so compara com o repositorio")
    args = parser.parse_args(argv)

    import boto3

    files = export(boto3.client("stepfunctions", region_name=REGION), boto3.client("iam"))
    changed = drift(files)
    if args.check:
        for name in changed:
            print(f"diverge  {name}")
        print("sem divergencia" if not changed else f"{len(changed)} arquivo(s) divergem")
        return 1 if changed else 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (OUT_DIR / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"{'grava' if name in changed else 'igual'}  {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
