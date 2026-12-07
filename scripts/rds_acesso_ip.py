"""Libera (ou revoga) o IP publico desta maquina na porta 5432 do RDS.

Uso:
    uv run python scripts/rds_acesso_ip.py --listar
    uv run python scripts/rds_acesso_ip.py --nome trabalho          # detecta o IP atual
    uv run python scripts/rds_acesso_ip.py --nome casa --ip 203.0.113.10
    uv run python scripts/rds_acesso_ip.py --nome trabalho --revogar

Cada maquina tem uma regra com a descricao ``admin:<nome>``. Rodar de novo com o
mesmo nome troca o IP antigo pelo novo (IP residencial muda). As regras de admin
ficam fora do Terraform de proposito (ADR 0006): sao acesso operacional, mudam com
frequencia e nao devem ser apagadas por um ``terraform apply`` rodado no CI.
Usa as credenciais do ``aws login`` / ``AWS_PROFILE``.
"""

from __future__ import annotations

import argparse
import ipaddress
import sys
import urllib.request
from dataclasses import dataclass

DEFAULT_DB_IDENTIFIER = "database-erp-postgres-rds-pipeline"
DEFAULT_REGION = "us-east-2"
PORT = 5432
DESCRIPTION_PREFIX = "admin:"
CHECKIP_URL = "https://checkip.amazonaws.com"


@dataclass(frozen=True)
class Rule:
    rule_id: str
    cidr: str | None
    description: str


@dataclass(frozen=True)
class Plan:
    authorize: str | None = None  # CIDR a liberar
    revoke: tuple[str, ...] = ()  # IDs de regra a remover
    rename: tuple[tuple[str, str], ...] = ()  # (ID, CIDR) que so ganham a descricao admin:<nome>


def description_for(name: str) -> str:
    if not name or not name.replace("-", "").replace("_", "").isalnum():
        raise ValueError("--nome aceita letras, numeros, - e _ (ex.: casa, trabalho)")
    return f"{DESCRIPTION_PREFIX}{name}"


def to_cidr(ip: str) -> str:
    addr = ipaddress.ip_address(ip.strip())
    if addr.version != 4 or not addr.is_global:
        raise ValueError(f"IP publico IPv4 invalido: {ip!r}")
    return f"{addr}/32"


def plan_changes(rules: list[Rule], name: str, cidr: str | None) -> Plan:
    """Decide o que fazer para que so ``cidr`` tenha a descricao ``admin:<name>``.

    ``cidr=None`` significa revogar a regra desse nome.
    """
    desc = description_for(name)
    mine = [r for r in rules if r.description == desc]
    if cidr is None:
        return Plan(revoke=tuple(r.rule_id for r in mine))
    stale = tuple(r.rule_id for r in mine if r.cidr != cidr)
    if any(r.cidr == cidr for r in mine):
        return Plan(revoke=stale)
    # O mesmo CIDR ja liberado com outra descricao: so renomeia (evita Duplicate).
    same_cidr = [r for r in rules if r.cidr == cidr]
    if same_cidr:
        return Plan(revoke=stale, rename=((same_cidr[0].rule_id, cidr),))
    return Plan(authorize=cidr, revoke=stale)


def current_public_ip() -> str:
    with urllib.request.urlopen(CHECKIP_URL, timeout=10) as resp:  # noqa: S310 (URL fixa https)
        return resp.read().decode().strip()


def find_security_group(rds, ec2, db_identifier: str) -> str:
    """Security group dedicado do RDS (ignora o ``default`` da VPC, se anexado)."""
    db = rds.describe_db_instances(DBInstanceIdentifier=db_identifier)["DBInstances"][0]
    ids = [g["VpcSecurityGroupId"] for g in db["VpcSecurityGroups"]]
    groups = ec2.describe_security_groups(GroupIds=ids)["SecurityGroups"]
    dedicated = [g["GroupId"] for g in groups if g["GroupName"] != "default"]
    if len(dedicated) != 1:
        raise SystemExit(f"Esperado 1 security group dedicado no RDS, encontrado: {dedicated}")
    return dedicated[0]


def postgres_rules(ec2, group_id: str) -> list[Rule]:
    resp = ec2.describe_security_group_rules(Filters=[{"Name": "group-id", "Values": [group_id]}])
    return [
        Rule(r["SecurityGroupRuleId"], r.get("CidrIpv4"), r.get("Description", ""))
        for r in resp["SecurityGroupRules"]
        if not r["IsEgress"] and r.get("FromPort") == PORT and r.get("ToPort") == PORT
    ]


def apply_plan(ec2, group_id: str, plan: Plan, desc: str) -> None:
    if plan.revoke:
        ec2.revoke_security_group_ingress(GroupId=group_id, SecurityGroupRuleIds=list(plan.revoke))
    if plan.rename:
        ec2.modify_security_group_rules(
            GroupId=group_id,
            SecurityGroupRules=[
                {
                    "SecurityGroupRuleId": rule_id,
                    "SecurityGroupRule": {
                        "IpProtocol": "tcp",
                        "FromPort": PORT,
                        "ToPort": PORT,
                        "CidrIpv4": cidr,
                        "Description": desc,
                    },
                }
                for rule_id, cidr in plan.rename
            ],
        )
    if plan.authorize:
        ec2.authorize_security_group_ingress(
            GroupId=group_id,
            IpPermissions=[
                {
                    "IpProtocol": "tcp",
                    "FromPort": PORT,
                    "ToPort": PORT,
                    "IpRanges": [{"CidrIp": plan.authorize, "Description": desc}],
                }
            ],
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--nome", help="identifica a maquina na regra (ex.: casa, trabalho)")
    parser.add_argument("--ip", help="IP a liberar (padrao: IP publico atual desta maquina)")
    parser.add_argument("--revogar", action="store_true", help="remove a regra deste --nome")
    parser.add_argument("--listar", action="store_true", help="so lista as regras da porta 5432")
    parser.add_argument("--db", default=DEFAULT_DB_IDENTIFIER, help="identificador do RDS")
    parser.add_argument("--region", default=DEFAULT_REGION)
    args = parser.parse_args(argv)

    import boto3

    rds = boto3.client("rds", region_name=args.region)
    ec2 = boto3.client("ec2", region_name=args.region)
    group_id = find_security_group(rds, ec2, args.db)
    rules = postgres_rules(ec2, group_id)

    if args.listar or not args.nome:
        print(f"Security group {group_id} (porta {PORT}):")
        for r in rules:
            print(f"  {r.rule_id}  {r.cidr or '(security group)':<20}  {r.description}")
        return 0

    try:
        desc = description_for(args.nome)
        cidr = None if args.revogar else to_cidr(args.ip or current_public_ip())
    except ValueError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2

    plan = plan_changes(rules, args.nome, cidr)
    if plan == Plan():
        print(f"Nada a fazer: {desc} ja aponta para {cidr}." if cidr else f"{desc} nao existe.")
        return 0
    apply_plan(ec2, group_id, plan, desc)
    if cidr:
        print(f"{desc} -> {cidr} liberado na porta {PORT} ({group_id}).")
    if plan.revoke:
        print(f"Regras removidas: {', '.join(plan.revoke)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
