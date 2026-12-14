"""Aplica os alarmes de infra/cloudwatch/alarmes.json no CloudWatch, ou aponta divergência.

Uso:
    uv run python scripts/cloudwatch_alarmes.py           # cria ou atualiza os alarmes
    uv run python scripts/cloudwatch_alarmes.py --check   # sai 1 se a AWS divergir do arquivo

Todo alarme avisa o tópico ``topic_arn`` quando entra em ALARM. Não há aviso de volta ao
normal: o pipeline roda uma vez por dia, e o alarme volta sozinho minutos depois.
Alarme ``ecom-dp-*`` que exista na AWS e não no arquivo é apontado, nunca apagado.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import boto3

REGION = "us-east-2"
PREFIX = "ecom-dp-"
ALARMS_FILE = Path(__file__).resolve().parent.parent / "infra" / "cloudwatch" / "alarmes.json"


def load(path: Path = ALARMS_FILE) -> tuple[str, list[dict]]:
    body = json.loads(path.read_text(encoding="utf-8"))
    return body["topic_arn"], body["alarms"]


def desired(alarm: dict, topic_arn: str) -> dict:
    """O alarme como vai para ``put_metric_alarm``: com a ação no tópico e sem OK."""
    return {**alarm, "ActionsEnabled": True, "AlarmActions": [topic_arn], "OKActions": []}


def matches(expected, actual) -> bool:
    """``expected`` está contido em ``actual``. Dimensões são comparadas sem ordem."""
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return False
        return all(k in actual and matches(v, actual[k]) for k, v in expected.items())
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(expected) != len(actual):
            return False
        if expected and all(isinstance(x, dict) and "Name" in x for x in expected):
            expected = sorted(expected, key=lambda x: x["Name"])
            actual = sorted(actual, key=lambda x: x.get("Name", ""))
        return all(matches(e, a) for e, a in zip(expected, actual, strict=True))
    if isinstance(expected, int | float) and isinstance(actual, int | float):
        return float(expected) == float(actual)
    return expected == actual


def drift(cloudwatch, topic_arn: str, alarms: list[dict]) -> list[str]:
    pages = cloudwatch.get_paginator("describe_alarms").paginate(AlarmNamePrefix=PREFIX)
    live = {a["AlarmName"]: a for page in pages for a in page["MetricAlarms"]}
    problems = []
    for alarm in alarms:
        name = alarm["AlarmName"]
        if name not in live:
            problems.append(f"{name}: não existe na AWS")
        elif not matches(desired(alarm, topic_arn), live[name]):
            problems.append(f"{name}: difere do arquivo")
    extra = sorted(live.keys() - {a["AlarmName"] for a in alarms})
    problems += [f"{name}: existe na AWS e não no arquivo" for name in extra]
    return problems


def apply(cloudwatch, topic_arn: str, alarms: list[dict]) -> None:
    for alarm in alarms:
        cloudwatch.put_metric_alarm(**desired(alarm, topic_arn))
        print(f"aplicado: {alarm['AlarmName']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="só aponta divergência")
    args = parser.parse_args(argv)
    topic_arn, alarms = load()
    cloudwatch = boto3.client("cloudwatch", region_name=REGION)
    if not args.check:
        apply(cloudwatch, topic_arn, alarms)
    problems = drift(cloudwatch, topic_arn, alarms)
    for problem in problems:
        print(problem)
    if not problems:
        print("sem divergencia")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
