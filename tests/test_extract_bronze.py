"""Lambda de extracao com autenticacao IAM no RDS (ADR 0014), sem Secrets Manager."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import boto3
import pytest
import yaml
from moto import mock_aws

from pipeline.lambda_extract_bronze import lambda_function as extract

REPO = Path(__file__).resolve().parent.parent
TEMPLATE = REPO / "infra" / "sam" / "template.yaml"
HOST = "db.exemplo.us-east-2.rds.amazonaws.com"
ENV = {"DB_HOST": HOST, "S3_BUCKET": "bucket-teste", "AWS_REGION": "us-east-2"}


def cfg(**extra):
    return extract.settings_from_env({**ENV, **extra})


def fake_rds_client():
    session = boto3.session.Session(
        aws_access_key_id="AKIDEXEMPLO",
        aws_secret_access_key="segredo-falso",  # noqa: S106 - credencial falsa de teste
        region_name="us-east-2",
    )
    return session.client("rds")


def test_settings_defaults_to_etl_reader_on_postgres():
    s = cfg()
    assert (s.host, s.port, s.dbname, s.user, s.bucket) == (
        HOST, 5432, "postgres", "etl_reader", "bucket-teste",
    )  # fmt: skip


def test_settings_requires_host_and_bucket():
    with pytest.raises(ValueError, match="DB_HOST"):
        extract.settings_from_env({"S3_BUCKET": "b"})
    with pytest.raises(ValueError, match="S3_BUCKET"):
        extract.settings_from_env({"DB_HOST": HOST})


def test_auth_token_is_a_local_presigned_connect_url():
    token = extract.auth_token(cfg(), fake_rds_client())
    assert token.startswith(f"{HOST}:5432/?")
    query = parse_qs(urlsplit(f"https://{token}").query)
    assert query["Action"] == ["connect"]
    assert query["DBUser"] == ["etl_reader"]
    assert query["X-Amz-Expires"] == ["900"]  # 15 minutos
    assert "/us-east-2/rds-db/" in query["X-Amz-Credential"][0]


def test_connection_uses_the_token_over_verified_tls():
    params = extract.connection_params(cfg(), "token-x")
    assert params["user"] == "etl_reader"
    assert params["password"] == "token-x"  # noqa: S105
    assert params["sslmode"] == "verify-full"
    bundle = Path(params["sslrootcert"])
    assert bundle.name == "global-bundle.pem"
    assert bundle.parent == Path(extract.__file__).resolve().parent  # vai no pacote da Lambda
    assert bundle.read_text(encoding="ascii").count("BEGIN CERTIFICATE") > 1


class FakeCursor:
    def close(self):
        pass


class FakeConn:
    closed = False

    def cursor(self):
        return FakeCursor()

    def close(self):
        self.closed = True


@mock_aws
def test_handler_writes_one_csv_per_table_without_secrets_manager(monkeypatch):
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("SECRET_NAME", raising=False)
    s3 = boto3.client("s3", region_name="us-east-2")
    s3.create_bucket(
        Bucket="bucket-teste", CreateBucketConfiguration={"LocationConstraint": "us-east-2"}
    )
    conn = FakeConn()
    seen = {}

    def connect(c):
        seen["user"] = c.user
        return conn

    def fake_extract(cursor, table):
        return ["id", "nome"], [(1, "a"), (2, "b")]

    out = extract.handler({}, None, connect=connect, s3_client=s3, extract=fake_extract)

    assert seen["user"] == "etl_reader"
    assert conn.closed
    assert set(out["body"]["tables"]) == set(extract.TABLES)
    keys = [o["Key"] for o in s3.list_objects_v2(Bucket="bucket-teste")["Contents"]]
    assert len(keys) == 5 and all(k.startswith("bronze/") and k.endswith(".csv") for k in keys)
    body = s3.get_object(Bucket="bucket-teste", Key=keys[0])["Body"].read().decode()
    assert body.splitlines() == ["id,nome", "1,a", "2,b"]


def test_code_has_no_secrets_manager():
    source = Path(extract.__file__).read_text(encoding="utf-8")
    assert "secretsmanager" not in source
    assert "SECRET_NAME" not in source


def _load_template() -> dict:
    class Loader(yaml.SafeLoader):
        pass

    def any_tag(loader, suffix, node):
        if isinstance(node, yaml.ScalarNode):
            return {suffix: loader.construct_scalar(node)}
        if isinstance(node, yaml.SequenceNode):
            return {suffix: loader.construct_sequence(node)}
        return {suffix: loader.construct_mapping(node)}

    Loader.add_multi_constructor("!", any_tag)
    return yaml.load(TEMPLATE.read_text(encoding="utf-8"), Loader=Loader)  # noqa: S506


def test_template_grants_rds_connect_only_to_the_db_user():
    tpl = _load_template()
    assert "SecretName" not in tpl["Parameters"]
    assert tpl["Parameters"]["DbUser"]["Default"] == "etl_reader"
    assert re.fullmatch(r"db-[A-Z0-9]+", tpl["Parameters"]["DbiResourceId"]["Default"])

    fn = tpl["Resources"]["LambdaExtract"]["Properties"]
    assert "SECRET_NAME" not in fn["Environment"]["Variables"]
    assert {"DB_HOST", "DB_PORT", "DB_USER", "DB_NAME", "S3_BUCKET"} <= set(
        fn["Environment"]["Variables"]
    )
    statements = [
        st for pol in fn["Policies"] if isinstance(pol, dict) and "Statement" in pol
        for st in pol["Statement"]
    ]  # fmt: skip
    assert not any("AWSSecretsManagerGetSecretValuePolicy" in pol for pol in fn["Policies"])
    actions = {st["Action"] for st in statements}
    assert actions == {"s3:PutObject", "rds-db:connect"}
    rds = next(st for st in statements if st["Action"] == "rds-db:connect")
    assert rds["Resource"]["Sub"].endswith(":dbuser:${DbiResourceId}/${DbUser}")
