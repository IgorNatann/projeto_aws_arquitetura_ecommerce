"""Agendamento do EventBridge Scheduler versionado em infra/scheduler/.

Pega, sem AWS, o que so falharia de madrugada: alvo que nao e uma maquina versionada,
role sem permissao para iniciar a maquina e trust policy que o Scheduler nao aceita.
"""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEDULER_DIR = REPO_ROOT / "infra" / "scheduler"
SFN_DIR = REPO_ROOT / "infra" / "stepfunctions"
ACCOUNT_ID = "208340744876"


def load(name: str) -> dict:
    return json.loads((SCHEDULER_DIR / name).read_text(encoding="utf-8"))


SCHEDULE = load("ingestao-diaria.json")
TRUST = load("role-trust.json")
POLICY = load("role-policy.json")


def test_runs_every_day_at_midnight_in_brasilia():
    assert SCHEDULE["ScheduleExpression"] == "cron(0 0 * * ? *)"
    assert SCHEDULE["ScheduleExpressionTimezone"] == "America/Sao_Paulo"
    assert SCHEDULE["FlexibleTimeWindow"] == {"Mode": "OFF"}


def test_target_is_a_versioned_state_machine_with_an_empty_input():
    target = SCHEDULE["Target"]
    name = target["Arn"].split(":stateMachine:")[1]
    assert (SFN_DIR / f"{name}.asl.json").exists()
    assert json.loads(target["Input"]) == {}
    assert 0 < target["RetryPolicy"]["MaximumRetryAttempts"] <= 3


def test_role_can_only_start_the_target_state_machine():
    (statement,) = POLICY["Statement"]
    assert statement["Effect"] == "Allow"
    assert statement["Action"] == "states:StartExecution"
    assert statement["Resource"] == SCHEDULE["Target"]["Arn"]


def test_trust_policy_is_scoped_to_the_scheduler_of_this_account_and_group():
    (statement,) = TRUST["Statement"]
    assert statement["Principal"] == {"Service": "scheduler.amazonaws.com"}
    assert statement["Action"] == "sts:AssumeRole"
    condition = statement["Condition"]
    assert condition["StringEquals"] == {"aws:SourceAccount": ACCOUNT_ID}
    # O Scheduler assume a role em nome do grupo: o SourceArn e o do grupo, nao o do agendamento
    group = SCHEDULE["GroupName"]
    assert condition["ArnEquals"] == {
        "aws:SourceArn": f"arn:aws:scheduler:us-east-2:{ACCOUNT_ID}:schedule-group/{group}"
    }
    assert SCHEDULE["Target"]["RoleArn"].endswith(":role/ecom-dp-scheduler-ingestao")
