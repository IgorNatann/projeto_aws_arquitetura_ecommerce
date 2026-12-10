"""Deploy da stack SAM com a credencial do ``aws login`` (ADR 0013).

Com a sessao do ``aws login``, o CloudFormation falha em tudo o que faz em nome de quem
chamou: ler o template no S3, rodar a transformacao ``AWS::Serverless`` e validar
parametros (``ec2:DescribeSubnets``). Este script contorna as tres:

1. ``sam package`` envia o codigo ao bucket do SAM (chamada direta ao S3, que funciona);
2. a transformacao do SAM roda aqui, com a mesma biblioteca da AWS (``samtranslator``);
3. o template ja traduzido vai inline no ``CreateChangeSet``, com a role de servico
   ``ecom-dp-cfn-deploy``, que o CloudFormation assume para validar e criar os recursos.

Uso (na raiz, depois de ``uv run python scripts/pre_deploy.py``):
    uv run python scripts/sam_deploy.py              # cria o change set e mostra as mudancas
    uv run python scripts/sam_deploy.py --execute    # cria, mostra e executa

Os parametros que a stack ja tem mantem o valor atual (``UsePreviousValue``); um parametro novo
do template usa o ``Default`` dele, e um que saiu do template deixa de ser enviado. Para mudar um,
use ``--parameter Chave=Valor``.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = REPO_ROOT / "infra" / "sam" / "template.yaml"
BUILD_DIR = REPO_ROOT / ".aws-sam"
STACK = "ecom-dp-extract"
REGION = "us-east-2"
ROLE_NAME = "ecom-dp-cfn-deploy"
INLINE_LIMIT = 51_200  # bytes aceitos no TemplateBody do CloudFormation
PENDING = {"CREATE_PENDING", "CREATE_IN_PROGRESS"}


def parameters(
    names: list[str], overrides: dict[str, str], previous: list[str] | None = None
) -> list[dict[str, Any]]:
    """Parametros do change set para os ``names`` do template novo.

    Os passados em ``--parameter`` usam o valor dado. Os que a stack ja tem (``previous``)
    mantem o valor atual. Os novos ficam de fora e usam o ``Default`` do template; mandar
    ``UsePreviousValue`` para eles, ou mandar um parametro que saiu do template, faz o
    CloudFormation recusar o change set. Sem ``previous``, todos mantem o valor atual.
    """
    out = []
    for n in names:
        if n in overrides:
            out.append({"ParameterKey": n, "ParameterValue": overrides[n]})
        elif previous is None or n in previous:
            out.append({"ParameterKey": n, "UsePreviousValue": True})
    return out


def parse_overrides(items: list[str]) -> dict[str, str]:
    out = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep or not key:
            raise SystemExit(f"--parameter invalido: {item!r} (use Chave=Valor)")
        out[key] = value
    return out


def summarize(changes: list[dict[str, Any]]) -> list[str]:
    lines = []
    for change in changes:
        rc = change["ResourceChange"]
        replacement = rc.get("Replacement")
        suffix = f" (substituicao: {replacement})" if replacement in {"True", "Conditional"} else ""
        lines.append(f"{rc['Action']:<7} {rc['LogicalResourceId']} [{rc['ResourceType']}]{suffix}")
    return lines


def translate(packaged: Path, iam_client) -> dict[str, Any]:
    """Aplica a transformacao do SAM localmente: devolve CloudFormation sem ``Transform``."""
    from samtranslator.public.translator import ManagedPolicyLoader
    from samtranslator.translator.transform import transform
    from samtranslator.yaml_helper import yaml_parse

    template = yaml_parse(packaged.read_text(encoding="utf-8"))
    translated = transform(template, {}, ManagedPolicyLoader(iam_client))
    if "Transform" in translated:
        raise RuntimeError("A traducao local deixou um Transform no template")
    return translated


def wait_change_set(cfn, stack: str, name: str, poll: float = 3.0) -> dict[str, Any]:
    while True:
        cs = cfn.describe_change_set(StackName=stack, ChangeSetName=name)
        if cs["Status"] not in PENDING:
            return cs
        time.sleep(poll)


def wait_stack(cfn, stack: str, poll: float = 5.0) -> str:
    while True:
        status = cfn.describe_stacks(StackName=stack)["Stacks"][0]["StackStatus"]
        if not status.endswith("_IN_PROGRESS"):
            return status
        time.sleep(poll)


def run(cmd: list[str]) -> None:
    """Roda o comando; no Windows o ``sam`` e um ``.cmd``, por isso o caminho vem do PATH."""
    print("==>", " ".join(cmd), flush=True)
    exe = shutil.which(cmd[0])
    if exe is None:
        raise SystemExit(f"{cmd[0]} nao esta no PATH")
    subprocess.run([exe, *cmd[1:]], check=True, cwd=REPO_ROOT)  # noqa: S603


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--stack-name", default=STACK)
    parser.add_argument("--region", default=REGION)
    parser.add_argument("--execute", action="store_true", help="executa o change set")
    parser.add_argument("--skip-build", action="store_true", help="reusa o .aws-sam/build")
    parser.add_argument("--parameter", action="append", default=[], help="Chave=Valor")
    args = parser.parse_args(argv)
    overrides = parse_overrides(args.parameter)

    import boto3

    session = boto3.Session(region_name=args.region)
    cfn = session.client("cloudformation")
    account = session.client("sts").get_caller_identity()["Account"]
    role_arn = f"arn:aws:iam::{account}:role/{ROLE_NAME}"

    if not args.skip_build:
        run(["sam", "build", "--template", str(TEMPLATE)])
    packaged = BUILD_DIR / "packaged.yaml"
    run(
        [
            "sam", "package", "--template-file", str(BUILD_DIR / "build" / "template.yaml"),
            "--resolve-s3", "--region", args.region, "--output-template-file", str(packaged),
        ]
    )  # fmt: skip

    translated = translate(packaged, session.client("iam"))
    body = json.dumps(translated)
    if len(body.encode("utf-8")) > INLINE_LIMIT:
        raise SystemExit(f"Template traduzido passa de {INLINE_LIMIT} bytes: nao cabe inline")

    stack = cfn.describe_stacks(StackName=args.stack_name)["Stacks"][0]
    previous = [p["ParameterKey"] for p in stack.get("Parameters", [])]
    names = list(translated.get("Parameters", {}))
    name = f"deploy-{datetime.now(UTC):%Y%m%d-%H%M%S}"
    cfn.create_change_set(
        StackName=args.stack_name,
        ChangeSetName=name,
        ChangeSetType="UPDATE",
        TemplateBody=body,
        Parameters=parameters(names, overrides, previous),
        Capabilities=["CAPABILITY_IAM"],
        RoleARN=role_arn,
    )
    cs = wait_change_set(cfn, args.stack_name, name)
    if cs["Status"] == "FAILED":
        cfn.delete_change_set(StackName=args.stack_name, ChangeSetName=name)
        print(f"Change set sem efeito ou com erro: {cs.get('StatusReason')}")
        return 0 if "didn't contain changes" in cs.get("StatusReason", "") else 1

    print(f"Change set {name}:", *summarize(cs["Changes"]), sep="\n  ")
    if not args.execute:
        print("Nada foi aplicado. Revise e rode de novo com --execute, ou execute este change set.")
        return 0
    cfn.execute_change_set(StackName=args.stack_name, ChangeSetName=name)
    status = wait_stack(cfn, args.stack_name)
    print(f"Stack {args.stack_name}: {status}")
    return 0 if status in {"UPDATE_COMPLETE", "CREATE_COMPLETE"} else 1


if __name__ == "__main__":
    sys.exit(main())
