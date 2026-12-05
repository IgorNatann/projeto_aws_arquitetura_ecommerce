import json

import boto3
import pytest
from moto import mock_aws

from pipeline import db

BASE = {"DB_HOST": "db.local", "DB_NAME": "ecommerce"}


def test_settings_default_to_iam_with_tls():
    settings = db.settings_from_env({**BASE, "DB_USER": "etl_reader"})
    assert settings.auth == "iam"
    assert settings.ssl is True
    assert settings.port == 5432


@pytest.mark.parametrize(
    ("env", "missing"),
    [
        ({"DB_AUTH": "iam"}, "DB_USER"),
        ({"DB_AUTH": "secret"}, "DB_SECRET_ARN"),
        ({"DB_AUTH": "password", "DB_USER": "u"}, "DB_PASSWORD"),
    ],
)
def test_settings_require_variables_of_the_auth_mode(env, missing):
    with pytest.raises(ValueError, match=missing):
        db.settings_from_env({**BASE, **env})


def test_settings_reject_unknown_auth():
    with pytest.raises(ValueError, match="DB_AUTH"):
        db.settings_from_env({**BASE, "DB_AUTH": "kerberos"})


def test_password_mode_does_not_touch_aws():
    settings = db.settings_from_env(
        {**BASE, "DB_AUTH": "password", "DB_USER": "u", "DB_PASSWORD": "p", "DB_SSL": "false"}
    )
    assert db.resolve_credentials(settings) == ("u", "p")
    assert db.ssl_context(settings) is None


@mock_aws
def test_secret_mode_reads_rds_managed_secret():
    arn = boto3.client("secretsmanager").create_secret(
        Name="rds!db-test", SecretString=json.dumps({"username": "admin", "password": "s3cr3t"})
    )["ARN"]
    settings = db.settings_from_env({**BASE, "DB_AUTH": "secret", "DB_SECRET_ARN": arn})
    assert db.resolve_credentials(settings) == ("admin", "s3cr3t")


def test_iam_mode_generates_a_signed_token_locally():
    settings = db.settings_from_env({**BASE, "DB_USER": "etl_reader", "AWS_REGION": "us-east-2"})
    user, token = db.resolve_credentials(settings)
    assert user == "etl_reader"
    assert token.startswith("db.local:5432/?Action=connect")
    assert "DBUser=etl_reader" in token
