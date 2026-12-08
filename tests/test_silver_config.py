"""O TABLE_CONFIG e coerente com o contrato silver.json (nomes, tipos, ordem)."""

from __future__ import annotations

import pytest

from pipeline import contracts
from pipeline.lambda_extract_silver import silver
from pipeline.lambda_extract_silver.silver_config import TABLE_CONFIG, TABLE_ORDER

CONTRACT = contracts.load("silver")["tables"]


def columns(output_name: str) -> dict[str, str]:
    return {c["name"]: c["type"] for c in CONTRACT[output_name]["columns"]}


def conditions(cond: dict):
    if "all" in cond:
        for sub in cond["all"]:
            yield from conditions(sub)
    else:
        yield cond


@pytest.mark.parametrize("table", TABLE_ORDER)
def test_config_matches_contract(table):
    cfg = TABLE_CONFIG[table]
    name = cfg["output_name"]
    cols = columns(name)
    assert CONTRACT[name]["source"] == table
    assert cfg["pk_cols"] == [CONTRACT[name]["primary_key"]]
    assert cfg.get("partition_date") == CONTRACT[name]["partition_date"]
    assert cfg["mode"] in {"snapshot", "upsert"}
    assert set(cfg["rename_cols"].values()) <= set(cols)

    referenced = set(cfg["pk_cols"]) | set(cfg.get("date_cols", {})) | set(cfg.get("types", {}))
    referenced |= set(cfg.get("value_mappings", {})) | set(cfg.get("canonical_values", {}))
    referenced |= {v["col"] for v in cfg.get("format_validations", [])}
    referenced |= set(cfg.get("drop_null_fk", []))
    for spec in cfg.get("validity_filters", []):
        referenced |= {c["col"] for c in conditions(spec)}
    for spec in cfg.get("row_flags", []):
        referenced |= {c["col"] for c in conditions(spec["condition"])} | {spec["flag_col"]}
    assert referenced <= set(cols), referenced - set(cols)

    for col, type_name in cfg.get("types", {}).items():
        assert cols[col] == type_name, col
    for opts in cfg.get("date_cols", {}).values():
        assert opts["slash_order"] in {"MDY", "DMY"}
        if flag := opts.get("ambiguous_flag"):
            assert cols[flag] == "boolean"


@pytest.mark.parametrize("table", TABLE_ORDER)
def test_cross_table_flags_reference_earlier_tables(table):
    cfg = TABLE_CONFIG[table]
    earlier = {TABLE_CONFIG[t]["output_name"] for t in TABLE_ORDER[: TABLE_ORDER.index(table)]}
    for spec in cfg.get("cross_table_flags", []):
        assert spec["ref_table"] in earlier, spec["flag_col"]
        assert spec["when"] in {"missing", "compare"}
        assert columns(cfg["output_name"])[spec["flag_col"]] == "boolean"
        assert spec["ref_key"] in columns(spec["ref_table"])


def test_operators_used_in_config_exist():
    for cfg in TABLE_CONFIG.values():
        specs = [s["condition"] for s in cfg.get("row_flags", [])]
        specs += [s["condition"] for s in cfg.get("cross_table_flags", []) if "condition" in s]
        specs += cfg.get("validity_filters", [])
        for spec in specs:
            for cond in conditions(spec):
                assert cond["op"] in silver.OPERATORS
