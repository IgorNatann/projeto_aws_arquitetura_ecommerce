"""Aplica os scripts de sql/oltp/ (ou sql/aws/) no PostgreSQL configurado no .env.

Uso:
    uv run python scripts/apply_oltp.py --dry-run                   # so lista os scripts
    uv run python scripts/apply_oltp.py                             # AWS (.env)
    uv run python scripts/apply_oltp.py --env-file .env.local       # Docker local
    uv run python scripts/apply_oltp.py --aws                       # sql/aws/ no RDS (.env)

Seguranca: as cargas (03 a 06) nao sao idempotentes. Se o banco ja tiver clientes,
o runner aborta antes de executar qualquer script. Os scripts de sql/aws/ (usuario
etl_reader do Extractor) sao idempotentes e so rodam no RDS. No RDS, o IP desta
maquina precisa estar liberado: scripts/rds_acesso_ip.py.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Mapping
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = REPO_ROOT / "sql" / "oltp"
SQL_AWS_DIR = REPO_ROOT / "sql" / "aws"
SCRIPT_PATTERN = re.compile(r"^(\d{2})_[a-z0-9_]+\.sql$")
SEED_PREFIXES = {"03", "04", "05", "06"}
REQUIRED_ENV = ("PGHOST", "PGDATABASE", "PGUSER", "PGPASSWORD")
SCHEMA = "rds_erp_ecommerce"


def discover_scripts(sql_dir: Path) -> list[Path]:
    """Retorna os scripts numerados (NN_nome.sql) em ordem de execucao."""
    scripts = sorted(p for p in sql_dir.glob("*.sql") if SCRIPT_PATTERN.match(p.name))
    ignored = [p.name for p in sql_dir.glob("*.sql") if not SCRIPT_PATTERN.match(p.name)]
    if ignored:
        raise ValueError(f"Scripts fora do padrao NN_nome.sql: {ignored}")
    return scripts


def is_seed_script(path: Path) -> bool:
    """Indica se o script e uma carga de dados (nao idempotente)."""
    return path.name[:2] in SEED_PREFIXES


def build_conninfo(env: Mapping[str, str]) -> dict[str, str | int]:
    """Monta os parametros de conexao a partir das variaveis PG*."""
    missing = [name for name in REQUIRED_ENV if not env.get(name)]
    if missing:
        raise ValueError(f"Variaveis ausentes no .env: {', '.join(missing)}")
    return {
        "host": env["PGHOST"],
        "port": int(env.get("PGPORT") or 5432),
        "dbname": env["PGDATABASE"],
        "user": env["PGUSER"],
        "password": env["PGPASSWORD"],
        "sslmode": env.get("PGSSLMODE") or "require",
    }


def load_conninfo(env_file: Path) -> dict[str, str | int]:
    """Le o arquivo de ambiente escolhido e monta a conexao.

    O arquivo e a unica fonte de verdade: variaveis PG* ja definidas no shell sao
    ignoradas, para nao desviar a execucao para outro banco sem que voce perceba.
    """
    from dotenv import dotenv_values

    if not env_file.is_file():
        raise ValueError(f"Arquivo de ambiente nao encontrado: {env_file}")
    values = {k: v for k, v in dotenv_values(env_file).items() if v is not None}
    return build_conninfo(values)


def database_already_seeded(conn) -> bool:
    """True se a tabela de clientes existir e tiver registros."""
    exists = conn.execute("SELECT to_regclass(%s)", (f"{SCHEMA}.erp_hp_clie",)).fetchone()[0]
    if exists is None:
        return False
    # Nome do schema e constante do modulo, nao entrada do usuario.
    count = conn.execute(f"SELECT count(*) FROM {SCHEMA}.erp_hp_clie").fetchone()[0]  # noqa: S608
    return count > 0


def run(scripts: list[Path], conninfo: dict[str, str | int], check_seed: bool = True) -> None:
    """Executa todos os scripts numa unica transacao: ou aplica tudo, ou nada."""
    import psycopg

    with psycopg.connect(**conninfo) as conn:  # commit ao sair; rollback se houver excecao
        seeds = check_seed and any(is_seed_script(p) for p in scripts)
        if seeds and database_already_seeded(conn):
            raise SystemExit(
                "Abortado: o banco ja possui clientes. As cargas nao sao idempotentes.\n"
                f"Para recarregar, rode antes: DROP SCHEMA {SCHEMA} CASCADE;"
            )
        for path in scripts:
            print(f"-> {path.name}")
            cur = conn.execute(path.read_text(encoding="utf-8"))
            while True:  # um script pode ter varios comandos (ex.: SET + SELECT)
                if cur.description:  # consulta (ex.: verificacao)
                    for row in cur.fetchall():
                        print("   ", *row)
                if not cur.nextset():
                    break


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="lista os scripts sem conectar")
    parser.add_argument(
        "--env-file",
        type=Path,
        default=REPO_ROOT / ".env",
        help="ambiente de destino: .env (AWS, padrao) ou .env.local (Docker)",
    )
    parser.add_argument(
        "--aws",
        action="store_true",
        help="aplica sql/aws/ (idempotente, so no RDS) em vez de sql/oltp/",
    )
    args = parser.parse_args(argv)

    scripts = discover_scripts(SQL_AWS_DIR if args.aws else SQL_DIR)
    if args.dry_run:
        for path in scripts:
            if args.aws:
                kind = "aws (idempotente)"
            else:
                kind = "carga" if is_seed_script(path) else "estrutura/consulta"
            print(f"{path.name}  [{kind}]")
        return 0

    try:
        conninfo = load_conninfo(args.env_file)
    except ValueError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2
    print(
        f"Destino: {conninfo['host']}:{conninfo['port']}/{conninfo['dbname']} "
        f"(env-file: {args.env_file.name})"
    )
    run(scripts, conninfo, check_seed=not args.aws)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
