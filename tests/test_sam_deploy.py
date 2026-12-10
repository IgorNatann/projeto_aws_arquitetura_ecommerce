"""Partes puras do deploy com a role de servico e a traducao local do SAM (ADR 0013)."""

from __future__ import annotations

import pytest

import sam_deploy


def test_parameters_keep_the_current_value_unless_overridden():
    assert sam_deploy.parameters(["A", "B"], {"B": "novo"}) == [
        {"ParameterKey": "A", "UsePreviousValue": True},
        {"ParameterKey": "B", "ParameterValue": "novo"},
    ]


def test_parameters_new_ones_use_the_default_and_removed_ones_are_not_sent():
    # Template novo tem DbHost (novo) e nao tem mais SecretName (estava na stack).
    assert sam_deploy.parameters(["DbName", "DbHost"], {}, ["SecretName", "DbName"]) == [
        {"ParameterKey": "DbName", "UsePreviousValue": True},
    ]
    assert sam_deploy.parameters(["DbHost"], {"DbHost": "h"}, ["SecretName"]) == [
        {"ParameterKey": "DbHost", "ParameterValue": "h"},
    ]


def test_parse_overrides():
    assert sam_deploy.parse_overrides(["A=1", "B=x=y"]) == {"A": "1", "B": "x=y"}
    with pytest.raises(SystemExit, match="Chave=Valor"):
        sam_deploy.parse_overrides(["sem-igual"])


def test_summarize_flags_replacements():
    changes = [
        {"ResourceChange": {"Action": "Add", "LogicalResourceId": "LambdaGold",
                            "ResourceType": "AWS::Lambda::Function"}},
        {"ResourceChange": {"Action": "Modify", "LogicalResourceId": "LambdaSilver",
                            "ResourceType": "AWS::Lambda::Function", "Replacement": "True"}},
    ]  # fmt: skip
    lines = sam_deploy.summarize(changes)
    assert lines[0] == "Add     LambdaGold [AWS::Lambda::Function]"
    assert lines[1].endswith("(substituicao: True)")


def test_translate_removes_the_sam_transform(tmp_path):
    pytest.importorskip("samtranslator")
    packaged = tmp_path / "packaged.yaml"
    packaged.write_text(
        "Transform: AWS::Serverless-2016-10-31\n"
        "Resources:\n"
        "  Fn:\n"
        "    Type: AWS::Serverless::Function\n"
        "    Properties:\n"
        "      CodeUri: s3://bucket/key\n"
        "      Handler: app.handler\n"
        "      Runtime: python3.12\n",
        encoding="utf-8",
    )

    class NoManagedPolicies:  # a funcao nao usa policy gerenciada pelo nome
        def get_paginator(self, name):
            raise AssertionError("nao deveria consultar o IAM")

    out = sam_deploy.translate(packaged, NoManagedPolicies())
    assert "Transform" not in out
    assert out["Resources"]["Fn"]["Type"] == "AWS::Lambda::Function"
    assert out["Resources"]["FnRole"]["Type"] == "AWS::IAM::Role"
