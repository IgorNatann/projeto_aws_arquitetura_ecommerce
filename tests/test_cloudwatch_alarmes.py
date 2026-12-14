"""Alarmes do CloudWatch versionados em infra/cloudwatch/alarmes.json.

Pega, sem AWS, o alarme que ficaria mudo ou caro: Lambda renomeada, limiar que não
acompanha o timeout do template, tabela que não existe na Silver, tópico que não aceita
o CloudWatch ou mais métricas do que as 10 gratuitas.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import cloudwatch_alarmes as script
from pipeline.lambda_extract_silver.silver_config import TABLE_CONFIG

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = (REPO_ROOT / "infra" / "sam" / "template.yaml").read_text(encoding="utf-8")
SCHEDULE = json.loads(
    (REPO_ROOT / "infra" / "scheduler" / "ingestao-diaria.json").read_text(encoding="utf-8")
)
POLICY = json.loads(
    (REPO_ROOT / "infra" / "alertas" / "topic-policy.json").read_text(encoding="utf-8")
)
TOPIC_ARN, ALARMS = script.load()
FREE_TIER_ALARM_METRICS = 10


def metrics_of(alarm: dict) -> list[dict]:
    """As métricas cobradas do alarme: a própria, ou cada MetricStat da expressão."""
    if "Metrics" in alarm:
        return [m["MetricStat"]["Metric"] for m in alarm["Metrics"] if "MetricStat" in m]
    return [alarm]


def dims(metric: dict) -> dict:
    return {d["Name"]: d["Value"] for d in metric.get("Dimensions", [])}


def template_timeout(function_name: str) -> int:
    """Timeout da função no template, ou o do Globals."""
    start = TEMPLATE.index(f"FunctionName: {function_name}")
    end = re.compile(r"\n  \w+:\n").search(TEMPLATE, start)
    block = TEMPLATE[start : end.start() if end else None]
    own = re.search(r"\n\s+Timeout: (\d+)", block)
    default = re.search(r"Globals:.*?Timeout: (\d+)", TEMPLATE, re.DOTALL)
    return int((own or default).group(1))


def test_stays_within_the_free_tier_alarm_metrics():
    assert sum(len(metrics_of(a)) for a in ALARMS) <= FREE_TIER_ALARM_METRICS


def test_names_are_unique_and_covered_by_the_topic_policy():
    names = [a["AlarmName"] for a in ALARMS]
    assert len(names) == len(set(names))
    assert all(name.startswith(script.PREFIX) for name in names)
    (statement,) = [s for s in POLICY["Statement"] if s["Sid"] == "PipelineAlarmsPublish"]
    assert statement["Principal"] == {"Service": "cloudwatch.amazonaws.com"}
    assert statement["Action"] == "sns:Publish"
    assert statement["Resource"] == TOPIC_ARN
    pattern = statement["Condition"]["ArnLike"]["aws:SourceArn"]
    assert pattern.endswith(f":alarm:{script.PREFIX}*")


def test_timeout_alarms_fire_at_80_percent_of_the_template_timeout():
    timeouts = [a for a in ALARMS if a.get("MetricName") == "Duration"]
    functions = {dims(a)["FunctionName"] for a in timeouts}
    assert functions == {"lambda_extract_bronze", "lambda_silver", "lambda_gold"}
    for alarm in timeouts:
        function = dims(alarm)["FunctionName"]
        assert alarm["Statistic"] == "Maximum"
        assert alarm["Threshold"] == template_timeout(function) * 1000 * 0.8


def test_scheduler_alarm_watches_the_group_of_the_schedule():
    (alarm,) = [a for a in ALARMS if a.get("Namespace") == "AWS/Scheduler"]
    assert alarm["MetricName"] == "InvocationDroppedCount"
    assert dims(alarm) == {"ScheduleGroup": SCHEDULE["GroupName"]}


def test_quality_alarm_reads_a_real_silver_table():
    (alarm,) = [a for a in ALARMS if a["AlarmName"] == "ecom-dp-silver-itens-removidos"]
    metrics = metrics_of(alarm)
    assert {m["MetricName"] for m in metrics} == {"RowsRemoved", "RowsBronze"}
    outputs = {config["output_name"] for config in TABLE_CONFIG.values()}
    for metric in metrics:
        assert metric["Namespace"] == "EcomDataPlatform"
        assert dims(metric)["Layer"] == "silver"
        assert dims(metric)["Entity"] in outputs
    (expression,) = [m for m in alarm["Metrics"] if "Expression" in m]
    assert expression["ReturnData"] is True


def test_every_alarm_ignores_missing_data():
    # O pipeline roda uma vez por dia: sem dado é o normal, não uma falha
    assert all(a["TreatMissingData"] == "notBreaching" for a in ALARMS)


class StubCloudWatch:
    def __init__(self, live: list[dict]):
        self.live = live
        self.put: list[dict] = []

    def get_paginator(self, name):
        assert name == "describe_alarms"
        live = self.live

        class Paginator:
            def paginate(self, AlarmNamePrefix):  # noqa: N803 (nome do boto3)
                return [
                    {
                        "MetricAlarms": [
                            a for a in live if a["AlarmName"].startswith(AlarmNamePrefix)
                        ]
                    }
                ]

        return Paginator()

    def put_metric_alarm(self, **kwargs):
        self.put.append(kwargs)


def test_apply_sends_the_topic_as_the_only_action():
    stub = StubCloudWatch([])
    script.apply(stub, TOPIC_ARN, ALARMS)
    assert len(stub.put) == len(ALARMS)
    for sent in stub.put:
        assert sent["AlarmActions"] == [TOPIC_ARN]
        assert sent["OKActions"] == []


def test_drift_finds_missing_changed_and_extra_alarms():
    live = [script.desired(a, TOPIC_ARN) for a in ALARMS]
    # A AWS devolve as dimensões em outra ordem e números como float: não é divergência
    for alarm in live:
        alarm["Dimensions"] = list(reversed(alarm.get("Dimensions", [])))
        alarm["Threshold"] = float(alarm["Threshold"])
    assert script.drift(StubCloudWatch(live), TOPIC_ARN, ALARMS) == []

    changed = [dict(a) for a in live[1:]]
    changed[0]["Threshold"] = 99.0
    changed.append({"AlarmName": "ecom-dp-sobrando"})
    problems = script.drift(StubCloudWatch(changed), TOPIC_ARN, ALARMS)
    assert f"{ALARMS[0]['AlarmName']}: não existe na AWS" in problems
    assert f"{ALARMS[1]['AlarmName']}: difere do arquivo" in problems
    assert "ecom-dp-sobrando: existe na AWS e não no arquivo" in problems
