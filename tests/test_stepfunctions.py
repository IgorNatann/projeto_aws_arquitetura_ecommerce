"""Maquinas de estado versionadas em infra/stepfunctions/ (exportadas do console).

Pegam, sem AWS, as quebras que so apareceriam na execucao: estado inexistente no
``Next``, Lambda que nao existe no template, tabela da Gold fora do Map e role sem
permissao para o que a maquina chama.
"""

from __future__ import annotations

import json
import re
from fnmatch import fnmatch
from pathlib import Path

import pytest

import stepfunctions_export as export_script
from pipeline.lambda_transform_gold.catalog import TABLES

REPO_ROOT = Path(__file__).resolve().parent.parent
SFN_DIR = REPO_ROOT / "infra" / "stepfunctions"
TEMPLATE = (REPO_ROOT / "infra" / "sam" / "template.yaml").read_text(encoding="utf-8")
MACHINES = sorted(p.name.removesuffix(".asl.json") for p in SFN_DIR.glob("*.asl.json"))


def asl(name: str) -> dict:
    return json.loads((SFN_DIR / f"{name}.asl.json").read_text(encoding="utf-8"))


def config(name: str) -> dict:
    return json.loads((SFN_DIR / f"{name}.config.json").read_text(encoding="utf-8"))


def all_states(states: dict) -> dict:
    """Estados de todos os niveis, incluindo os de dentro de Map e Parallel."""
    found = dict(states)
    for state in states.values():
        if "ItemProcessor" in state:
            found |= all_states(state["ItemProcessor"]["States"])
        for branch in state.get("Branches", []):
            found |= all_states(branch["States"])
    return found


def tasks(name: str, resource_prefix: str) -> list[dict]:
    return [
        s
        for s in all_states(asl(name)["States"]).values()
        if s.get("Resource", "").startswith(resource_prefix)
    ]


def allowed(name: str, action: str, resource: str) -> bool:
    for document in config(name)["role"]["managed_policies"].values():
        for statement in document["Statement"]:
            actions = statement["Action"]
            resources = statement["Resource"]
            actions = [actions] if isinstance(actions, str) else actions
            resources = [resources] if isinstance(resources, str) else resources
            if (
                statement["Effect"] == "Allow"
                and any(fnmatch(action, a) for a in actions)
                and any(fnmatch(resource, r) for r in resources)
            ):
                return True
    return False


def test_both_machines_are_versioned():
    assert MACHINES == ["step-datalake-ingestion", "step-datalake-sales-gold"]
    for name in MACHINES:
        assert (SFN_DIR / f"{name}.config.json").exists()


@pytest.mark.parametrize("name", MACHINES)
def test_every_transition_points_to_an_existing_state(name):
    def check(block: dict) -> None:
        assert block["StartAt"] in block["States"]
        for state_name, state in block["States"].items():
            if "Next" in state:
                assert state["Next"] in block["States"], f"{state_name} -> {state['Next']}"
            else:
                assert state.get("End") or state["Type"] in {"Succeed", "Fail", "Choice"}
            if "ItemProcessor" in state:
                check(state["ItemProcessor"])

    check(asl(name))


@pytest.mark.parametrize("name", MACHINES)
def test_invoked_lambdas_exist_in_the_template_and_the_role_allows_them(name):
    template_functions = set(re.findall(r"FunctionName:\s*(\S+)", TEMPLATE))
    for task in tasks(name, "arn:aws:states:::lambda:invoke"):
        arn = task["Arguments"]["FunctionName"]
        function = arn.split(":function:")[1].split(":")[0]
        assert function in template_functions
        assert allowed(name, "lambda:InvokeFunction", arn), arn


def test_ingestion_runs_bronze_silver_then_gold():
    states = asl("step-datalake-ingestion")["States"]
    order, current = [], asl("step-datalake-ingestion")["StartAt"]
    while current:
        state = states[current]
        target = state["Arguments"].get("FunctionName") or state["Arguments"]["StateMachineArn"]
        order.append(target.split(":")[6])
        current = state.get("Next")
    assert order == ["lambda_extract_bronze", "lambda_silver", "step-datalake-sales-gold"]


def test_child_state_machine_is_versioned_and_allowed():
    (start,) = tasks("step-datalake-ingestion", "arn:aws:states:::states:startExecution")
    assert start["Resource"].endswith(".sync:2")  # espera a Gold terminar
    child_arn = start["Arguments"]["StateMachineArn"]
    assert child_arn.rsplit(":", 1)[-1] in MACHINES
    assert allowed("step-datalake-ingestion", "states:StartExecution", child_arn)
    rule = (
        "arn:aws:events:us-east-2:208340744876:rule/"
        "StepFunctionsGetEventsForStepFunctionsExecutionRule"
    )
    for action in ("events:PutRule", "events:PutTargets", "events:DescribeRule"):
        assert allowed("step-datalake-ingestion", action, rule)


def test_gold_map_builds_every_table_of_the_catalog():
    (gold_map,) = [
        s for s in asl("step-datalake-sales-gold")["States"].values() if s["Type"] == "Map"
    ]
    assert [item["table"] for item in gold_map["Items"]] == list(TABLES)


# --- Script de exportacao -----------------------------------------------------------


class StubSfn:
    def describe_state_machine(self, stateMachineArn):  # noqa: N803 - nome da API da AWS
        assert stateMachineArn.endswith(":stateMachine:maquina")
        return {
            "type": "STANDARD",
            "roleArn": "arn:aws:iam::1:role/service-role/papel",
            "definition": '{"StartAt": "a", "States": {"a": {"Type": "Pass", "End": true}}}',
            "loggingConfiguration": {"level": "ERROR", "includeExecutionData": False},
        }


class StubIam:
    def get_role(self, RoleName):  # noqa: N803
        assert RoleName == "papel"
        return {"Role": {"AssumeRolePolicyDocument": {"Statement": []}}}

    def list_attached_role_policies(self, RoleName):  # noqa: N803
        return {"AttachedPolicies": [{"PolicyName": "p", "PolicyArn": "arn:p"}]}

    def get_policy(self, PolicyArn):  # noqa: N803
        return {"Policy": {"DefaultVersionId": "v2"}}

    def get_policy_version(self, PolicyArn, VersionId):  # noqa: N803
        assert VersionId == "v2"
        return {"PolicyVersion": {"Document": {"Statement": ["doc"]}}}

    def list_role_policies(self, RoleName):  # noqa: N803
        return {"PolicyNames": []}


def test_export_renders_definition_and_config_and_detects_drift(tmp_path):
    files = export_script.export(StubSfn(), StubIam(), names=("maquina",))
    assert set(files) == {"maquina.asl.json", "maquina.config.json"}
    assert json.loads(files["maquina.asl.json"])["StartAt"] == "a"
    cfg = json.loads(files["maquina.config.json"])
    assert cfg["logging_level"] == "ERROR"
    assert cfg["tracing_enabled"] is False
    assert cfg["role"]["managed_policies"] == {"p": {"Statement": ["doc"]}}

    assert export_script.drift(files, tmp_path) == sorted(files)
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    assert export_script.drift(files, tmp_path) == []
