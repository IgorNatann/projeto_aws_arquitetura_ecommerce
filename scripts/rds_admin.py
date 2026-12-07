"""Tarefas de administracao do PostgreSQL (RDS ou Docker) com o usuario do arquivo de ambiente.

Uso:
    uv run python scripts/rds_admin.py bancos                                  # onde estao os dados
    uv run python scripts/rds_admin.py senha --usuario engenheiro-dados-igor   # nova senha
    uv run python scripts/rds_admin.py bancos --env-file .env.local            # Docker

``bancos`` lista os bancos da instancia e diz em qual existe o schema
rds_erp_ecommerce (e quantos clientes ele tem). Serve para descobrir o
PGDATABASE certo: conecte primeiro com ``PGDATABASE=postgres``, que sempre existe.

``senha`` gera uma senha forte, aplica com ALTER ROLE e mostra uma unica vez. Rode
no seu terminal (nao num chat ou log) e guarde no gerenciador de senhas/DBeaver.
No RDS, o IP desta maquina precisa estar liberado: scripts/rds_acesso_ip.py.
"""

from __future__ import annotations

import argparse
import re
import secrets
import string
import sys
from pathlib import Path

from apply_oltp import REPO_ROOT, SCHEMA, load_conninfo

# Minusculas, digitos, _ e - (o usuario do banco tem o mesmo nome do usuario IAM).
ROLE_NAME = re.compile(r"^[a-z_][a-z0-9_-]{0,62}$")
PASSWORD_ALPHABET = string.ascii_letters + string.digits + "-_.~"


def generate_password(length: int = 32) -> str:
    """Senha aleatoria sem caracteres que quebram connection strings ou o shell."""
    return "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(length))


def list_databases(conninfo: dict) -> list[tuple[str, int | None]]:
    """[(banco, clientes)] com clientes=None quando o schema do projeto nao existe."""
    import psycopg

    with psycopg.connect(**conninfo) as conn:
        names = [
            r[0]
            for r in conn.execute(
                "SELECT datname FROM pg_database "
                "WHERE NOT datistemplate AND datname <> 'rdsadmin' ORDER BY datname"
            )
        ]
    result = []
    for name in names:
        try:
            with psycopg.connect(**{**conninfo, "dbname": name}) as conn:
                has_schema = conn.execute(
                    "SELECT to_regclass(%s) IS NOT NULL", (f"{SCHEMA}.erp_hp_clie",)
                ).fetchone()[0]
                count = None
                if has_schema:
                    # Nome do schema e constante do modulo, nao entrada do usuario.
                    count = conn.execute(f"SELECT count(*) FROM {SCHEMA}.erp_hp_clie").fetchone()[0]  # noqa: S608
        except psycopg.OperationalError:  # sem CONNECT nesse banco
            count = None
        result.append((name, count))
    return result


def set_password(conninfo: dict, role: str, password: str) -> None:
    import psycopg
    from psycopg import sql

    if not ROLE_NAME.match(role):
        raise ValueError(f"Nome de usuario invalido: {role!r}")
    with psycopg.connect(**conninfo) as conn:
        exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
        if not exists:
            raise ValueError(
                f"Usuario {role} nao existe. Rode antes: uv run python scripts/apply_oltp.py --aws"
            )
        conn.execute(
            sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
                sql.Identifier(role), sql.Literal(password)
            )
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--env-file", type=Path, default=REPO_ROOT / ".env")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("bancos", help="lista os bancos e onde esta o schema do projeto")
    senha = sub.add_parser("senha", help="gera e aplica uma nova senha para um usuario")
    senha.add_argument("--usuario", required=True)
    args = parser.parse_args(argv)

    try:
        conninfo = load_conninfo(args.env_file)
        if args.cmd == "bancos":
            print(f"Instancia: {conninfo['host']}:{conninfo['port']} (usuario {conninfo['user']})")
            for name, count in list_databases(conninfo):
                status = f"schema {SCHEMA}: {count} clientes" if count is not None else "-"
                print(f"  {name:<20} {status}")
        else:
            password = generate_password()
            set_password(conninfo, args.usuario, password)
            print(f"Senha de {args.usuario} definida. Ela nao sera mostrada de novo:")
            print(f"  {password}")
    except ValueError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
