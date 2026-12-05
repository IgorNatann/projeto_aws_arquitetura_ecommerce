"""Fixtures compartilhadas.

Testes marcados com ``integration`` usam o OLTP local do Docker
(``docker compose up -d --build --wait``) e sao pulados se ele nao estiver no ar.
Conexao configuravel por OLTP_TEST_HOST/PORT/USER/PASSWORD/DB.
"""

from __future__ import annotations

import os
import uuid

import pytest


def _local_settings(database: str | None = None) -> dict[str, str]:
    return {
        "DB_HOST": os.environ.get("OLTP_TEST_HOST", "localhost"),
        "DB_PORT": os.environ.get("OLTP_TEST_PORT", "5433"),
        "DB_USER": os.environ.get("OLTP_TEST_USER", "postgres"),
        "DB_PASSWORD": os.environ.get("OLTP_TEST_PASSWORD", "postgres"),
        "DB_NAME": database or os.environ.get("OLTP_TEST_DB", "ecommerce"),
        "DB_AUTH": "password",
        "DB_SSL": "false",
    }


@pytest.fixture(autouse=True)
def _aws_test_env(monkeypatch):
    """Credenciais falsas: nenhum teste pode alcancar uma conta AWS real."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-2")
    monkeypatch.setenv("AWS_REGION", "us-east-2")


@pytest.fixture(scope="session")
def oltp_env() -> dict[str, str]:
    """Variaveis DB_* do OLTP local; pula o teste se o Docker nao estiver no ar."""
    from pipeline import db

    env = _local_settings()
    try:
        db.connect(db.settings_from_env(env)).close()
    except Exception as exc:  # noqa: BLE001 - qualquer falha de conexao = ambiente ausente
        pytest.skip(f"OLTP local indisponivel ({exc.__class__.__name__}); suba o docker compose")
    return env


@pytest.fixture
def scratch_database(oltp_env):
    """Banco vazio e descartavel no mesmo servidor do OLTP local."""
    from pipeline import db

    name = f"it_{uuid.uuid4().hex[:10]}"
    admin = db.connect(db.settings_from_env(oltp_env))
    admin.run(f"CREATE DATABASE {name}")
    try:
        yield _local_settings(name)
    finally:
        admin.run(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        admin.close()
