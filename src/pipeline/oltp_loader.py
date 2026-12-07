"""Carga do OLTP com pg8000 (o driver das Lambdas).

1. aplica os scripts de ``sql/oltp/`` (os mesmos do Docker) numa unica transacao,
   somente se o banco ainda nao tiver sido carregado (as cargas nao sao idempotentes);
2. aplica sempre os scripts de ``sql/aws/`` (idempotentes: usuario do Extractor e grants).

Hoje e usado pelos testes de integracao para carregar bancos descartaveis. O
``handler`` (Lambda na VPC lendo a senha no Secrets Manager) nao e implantado: o
RDS real aceita conexoes da maquina de desenvolvimento por IP liberado, e a carga
e feita com ``scripts/apply_oltp.py`` (ADR 0007). Fica para o caso de o RDS voltar
a ser privado.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pipeline import db

SQL_ROOT = Path(__file__).resolve().parent / "sql"
SCRIPT_PATTERN = re.compile(r"^\d{2}_[a-z0-9_]+\.sql$")
SCHEMA = "rds_erp_ecommerce"
TABLES = ("erp_hp_clie", "erp_it_prod", "erp_ov_cabe", "erp_ov_item", "erp_fn_pgto")


def discover_scripts(sql_dir: Path) -> list[Path]:
    """Scripts NN_nome.sql em ordem de execucao (lista vazia se o diretorio nao existir)."""
    if not sql_dir.is_dir():
        return []
    return sorted(p for p in sql_dir.glob("*.sql") if SCRIPT_PATTERN.match(p.name))


def already_seeded(conn) -> bool:
    """True se a tabela de clientes existir e tiver registros."""
    exists = conn.run("SELECT to_regclass(:name) IS NOT NULL", name=f"{SCHEMA}.erp_hp_clie")[0][0]
    if not exists:
        return False
    # Schema e tabela sao constantes do modulo, nao entrada externa.
    return conn.run(f"SELECT count(*) FROM {SCHEMA}.erp_hp_clie")[0][0] > 0  # noqa: S608


def table_counts(conn) -> dict[str, int]:
    return {
        table: conn.run(f"SELECT count(*) FROM {SCHEMA}.{table}")[0][0]  # noqa: S608
        for table in TABLES
    }


def load(conn, oltp_scripts: list[Path], aws_scripts: list[Path]) -> dict[str, Any]:
    """Aplica a carga (se necessario) e os scripts da AWS numa unica transacao."""
    seeded = already_seeded(conn)
    to_apply = ([] if seeded else oltp_scripts) + aws_scripts
    conn.run("BEGIN")
    try:
        for path in to_apply:
            # Sem parametros o pg8000 usa o protocolo simples: varios comandos por script.
            conn.run(path.read_text(encoding="utf-8"))
        conn.run("COMMIT")
    except Exception:
        conn.run("ROLLBACK")
        raise
    return {
        "oltp_loaded_now": not seeded,
        "applied": [f"{p.parent.name}/{p.name}" for p in to_apply],
        "counts": table_counts(conn),
    }


def handler(event: dict | None = None, context: Any = None) -> dict[str, Any]:
    conn = db.connect(db.settings_from_env())
    try:
        result = load(
            conn,
            discover_scripts(SQL_ROOT / "oltp"),
            discover_scripts(SQL_ROOT / "aws"),
        )
    finally:
        conn.close()
    print(result)
    return result
