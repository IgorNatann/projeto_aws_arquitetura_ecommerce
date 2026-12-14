"""Dashboard do CloudWatch versionado em infra/cloudwatch/.

Pega, sem AWS, o widget que ficaria vazio sem aviso: Lambda renomeada, maquina que nao
existe, tabela nova sem grafico ou painel acima do limite gratuito de metricas.
"""

from __future__ import annotations

import json
from pathlib import Path

from pipeline.lambda_extract_silver.silver_config import TABLE_CONFIG
from pipeline.lambda_transform_gold.catalog import TABLES

REPO_ROOT = Path(__file__).resolve().parent.parent
DASHBOARD = json.loads(
    (REPO_ROOT / "infra" / "cloudwatch" / "dashboard-pipeline.json").read_text(encoding="utf-8")
)
TEMPLATE = (REPO_ROOT / "infra" / "sam" / "template.yaml").read_text(encoding="utf-8")
SFN_DIR = REPO_ROOT / "infra" / "stepfunctions"
FREE_TIER_METRICS_PER_DASHBOARD = 50


def metrics() -> list[list]:
    return [
        m for w in DASHBOARD["widgets"] if w["type"] == "metric" for m in w["properties"]["metrics"]
    ]


def dimension(metric: list, name: str) -> str | None:
    values = [x for x in metric if not isinstance(x, dict)]
    pairs = dict(zip(values[2::2], values[3::2], strict=True))
    return pairs.get(name)


def by_namespace(namespace: str, name: str) -> set[str]:
    return {dimension(m, name) for m in metrics() if m[0] == namespace}


def test_stays_within_the_free_tier_metric_limit():
    assert len(metrics()) <= FREE_TIER_METRICS_PER_DASHBOARD


def test_every_lambda_exists_in_the_sam_template():
    functions = by_namespace("AWS/Lambda", "FunctionName")
    assert functions == {"lambda_extract_bronze", "lambda_silver", "lambda_gold"}
    for name in functions:
        assert f"FunctionName: {name}" in TEMPLATE


def test_every_state_machine_is_versioned():
    for arn in by_namespace("AWS/States", "StateMachineArn"):
        name = arn.split(":stateMachine:")[1]
        assert (SFN_DIR / f"{name}.asl.json").exists()


def test_every_silver_and_gold_table_has_its_metrics():
    custom = [m for m in metrics() if m[0] == "EcomDataPlatform"]
    silver = {dimension(m, "Entity") for m in custom if dimension(m, "Layer") == "silver"}
    gold = {dimension(m, "Entity") for m in custom if dimension(m, "Layer") == "gold"}
    assert silver == {config["output_name"] for config in TABLE_CONFIG.values()}
    assert gold == set(TABLES)
    names = {m[1] for m in custom}
    assert names == {"RowsBronze", "RowsSilver", "RowsRemoved", "FieldsNullified", "RowsGold"}


def test_widgets_stay_inside_the_24_column_grid():
    for widget in DASHBOARD["widgets"]:
        assert widget["x"] + widget["width"] <= 24
