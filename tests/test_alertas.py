"""Alerta de falha do pipeline versionado em infra/alertas/.

Pega, sem AWS, o alerta que ficaria mudo: maquina fora da regra, alvo que nao e o
topico, ou policy do topico que nao deixa a regra publicar.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ALERTAS = REPO_ROOT / "infra" / "alertas"
SFN_DIR = REPO_ROOT / "infra" / "stepfunctions"
TOPIC_ARN = "arn:aws:sns:us-east-2:208340744876:ecom-dp-alertas"
RULE_ARN = "arn:aws:events:us-east-2:208340744876:rule/ecom-dp-pipeline-falha"


def load(name: str):
    return json.loads((ALERTAS / name).read_text(encoding="utf-8"))


PATTERN = load("rule-pattern.json")
(TARGET,) = load("rule-targets.json")
POLICY = load("topic-policy.json")


def test_rule_catches_every_terminal_failure_of_every_versioned_state_machine():
    assert PATTERN["source"] == ["aws.states"]
    assert PATTERN["detail-type"] == ["Step Functions Execution Status Change"]
    assert sorted(PATTERN["detail"]["status"]) == ["ABORTED", "FAILED", "TIMED_OUT"]
    machines = {arn.split(":stateMachine:")[1] for arn in PATTERN["detail"]["stateMachineArn"]}
    versioned = {p.name.removesuffix(".asl.json") for p in SFN_DIR.glob("*.asl.json")}
    assert machines == versioned


def test_target_is_the_topic_with_a_readable_message():
    assert TARGET["Arn"] == TOPIC_ARN
    transformer = TARGET["InputTransformer"]
    template = transformer["InputTemplate"]
    # O SNS manda o texto como veio: o template e uma string JSON, nao um objeto
    assert isinstance(json.loads(template), str)
    used = set(re.findall(r"<(\w+)>", template))
    assert used == set(transformer["InputPathsMap"])


def test_only_the_rule_and_the_alarms_can_publish_besides_the_owner():
    statements = {s["Sid"]: s for s in POLICY["Statement"]}
    rule = statements["PipelineFailureRulePublishes"]
    assert rule["Principal"] == {"Service": "events.amazonaws.com"}
    assert rule["Action"] == "sns:Publish"
    assert rule["Resource"] == TOPIC_ARN
    assert rule["Condition"] == {"ArnEquals": {"aws:SourceArn": RULE_ARN}}
    assert set(statements) == {
        "OwnerManagesTheTopic",
        "PipelineFailureRulePublishes",
        "PipelineAlarmsPublish",
    }
    for statement in POLICY["Statement"]:
        assert statement["Resource"] == TOPIC_ARN
        assert "*" not in json.dumps(statement["Principal"])


def test_no_email_address_is_versioned():
    email = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
    for path in ALERTAS.iterdir():
        assert not email.search(path.read_text(encoding="utf-8")), path.name
