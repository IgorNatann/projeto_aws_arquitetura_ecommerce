"""Cria ou atualiza as views do Athena a partir de sql/athena/views/.

Uso (credenciais da AWS no shell; valores padrao do ambiente dev):
    uv run python scripts/athena_views.py
    uv run python scripts/athena_views.py --workgroup ecom-dp-dev --database ecom_dp_dev_gold

As views sao ``CREATE OR REPLACE``: rodar de novo e seguro. As tabelas que elas
usam precisam existir no Glue Data Catalog (ainda nao declaradas no template.yaml).
"""

from __future__ import annotations

import argparse
import re
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
VIEWS_DIR = REPO_ROOT / "sql" / "athena" / "views"
VIEW_PATTERN = re.compile(r"^\d{2}_[a-z0-9_]+\.sql$")
TERMINAL_STATES = {"SUCCEEDED", "FAILED", "CANCELLED"}


def discover_views(views_dir: Path = VIEWS_DIR) -> list[Path]:
    return sorted(p for p in views_dir.glob("*.sql") if VIEW_PATTERN.match(p.name))


def run_query(
    athena, sql: str, workgroup: str, database: str, poll_seconds: float = 1.0, timeout: float = 120
) -> str:
    """Executa uma consulta e espera terminar. Retorna o id; falha se nao der SUCCEEDED."""
    query_id = athena.start_query_execution(
        QueryString=sql,
        QueryExecutionContext={"Database": database},
        WorkGroup=workgroup,
    )["QueryExecutionId"]
    deadline = time.monotonic() + timeout
    while True:
        status = athena.get_query_execution(QueryExecutionId=query_id)["QueryExecution"]["Status"]
        if status["State"] in TERMINAL_STATES:
            break
        if time.monotonic() > deadline:
            raise TimeoutError(f"Consulta {query_id} nao terminou em {timeout}s")
        time.sleep(poll_seconds)
    if status["State"] != "SUCCEEDED":
        reason = status.get("StateChangeReason", "sem detalhes")
        raise RuntimeError(f"Consulta {query_id} terminou em {status['State']}: {reason}")
    return query_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workgroup", default="ecom-dp-dev")
    parser.add_argument("--database", default="ecom_dp_dev_gold")
    parser.add_argument("--region", default="us-east-2")
    parser.add_argument("--dry-run", action="store_true", help="so lista as views")
    args = parser.parse_args(argv)

    views = discover_views()
    if args.dry_run:
        print(*(p.name for p in views), sep="\n")
        return 0

    import boto3

    athena = boto3.client("athena", region_name=args.region)
    for path in views:
        query_id = run_query(
            athena, path.read_text(encoding="utf-8"), args.workgroup, args.database
        )
        print(f"ok  {path.name}  ({query_id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
