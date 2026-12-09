"""Coleta o custo da conta AWS e gera o relatorio diario de custos (FinOps) em Markdown.

Uso (credenciais do `aws login` no shell):
    uv run python scripts/relatorio_custos.py                    # relatorio de hoje
    uv run python scripts/relatorio_custos.py --date 2026-12-09
    uv run python scripts/relatorio_custos.py --dry-run          # so lista as chamadas e o custo
    uv run python scripts/relatorio_custos.py --sem-ce           # so fontes gratuitas (US$ 0)
    uv run python scripts/relatorio_custos.py --de-snapshot docs/custos/dados/2026-12-09.json

Somente leitura: nenhuma chamada cria, altera ou apaga recurso. Cada requisicao do Cost
Explorer custa US$ 0,01 (paga com os creditos) e o script faz 3 por execucao (US$ 0,03).
As outras fontes (freetier, budgets, rds, ec2, logs) sao gratuitas.

Alem do Markdown, grava um snapshot JSON em docs/custos/dados/ (sem ID de conta nem IP),
usado para comparar com o relatorio anterior e para re-renderizar sem chamar a AWS.
"""

from __future__ import annotations

import argparse
import calendar
import json
import sys
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
CUSTOS_DIR = REPO_ROOT / "docs" / "custos"
DADOS_DIR = CUSTOS_DIR / "dados"

# Primeiro mes com custo. A conta e de 03/12/2026; o primeiro commit e o RDS, de 04/12/2026.
INICIO_PADRAO = date(2026, 12, 1)
REGIAO = "us-east-2"
REGIAO_BILLING = "us-east-1"  # Cost Explorer, Free plan, Budgets
RDS_ID = "database-erp-postgres-rds-pipeline"

CUSTO_REQUISICAO_CE = 0.01
CHAMADAS_CE_POR_EXECUCAO = 3
HORAS_MES = 730

# Precos de lista (on-demand, us-east-2), estimativas: conferir na pagina de precos da AWS.
PRECO_RDS_HORA = {"db.t4g.micro": 0.016}
PRECO_GP2_GB_MES = 0.115
PRECO_IPV4_HORA = 0.005
PRECO_ENDPOINT_AZ_HORA = 0.01
PRECO_NAT_HORA = 0.045
HORAS_RDS_PARADO_DIA = 14  # pausa da ADR 0010: ligado ~10 h por dia

# Limiares de anomalia.
JANELA_DIAS = 7
FATOR_ANOMALIA = 1.5
MINIMO_ANOMALIA = 0.10
ALERTA_ORCAMENTO = 0.85
ALERTA_FREE_TIER = 0.80

SEM_CREDITOS = {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}}
MARCA_DESTAQUES = "<!-- destaques: escritos depois da geracao (skill relatorio-custos) -->"

Cliente = Callable[[str, str], Any]


# --------------------------------------------------------------------------------------
# Datas e formatacao
# --------------------------------------------------------------------------------------


def fim_do_mes(dia: date) -> date:
    """Primeiro dia do mes seguinte (fim exclusivo do mes de ``dia``)."""
    ultimo = calendar.monthrange(dia.year, dia.month)[1]
    return date(dia.year, dia.month, ultimo) + timedelta(days=1)


def dias_entre(inicio: date, fim_exclusivo: date) -> list[date]:
    return [inicio + timedelta(days=i) for i in range((fim_exclusivo - inicio).days)]


def _br(numero: float, casas: int) -> str:
    texto = f"{numero:,.{casas}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def usd(valor: float | None, casas: int = 2) -> str:
    """Dolar no padrao brasileiro: US$ 1.234,56. Abaixo de 1 centavo usa 4 casas."""
    if valor is None:
        return "indisponível"
    if round(valor, 4) == 0:
        return "US$ 0,00"
    if abs(valor) < 0.01:
        casas = 4
    return f"{'-' if valor < 0 else ''}US$ {_br(abs(valor), casas)}"


def num(valor: float) -> str:
    """Quantidade de uso no padrao brasileiro, sem notacao cientifica."""
    if valor == 0:
        return "0"
    if abs(valor) >= 100:
        return _br(valor, 0)
    if abs(valor) >= 1:
        return _br(valor, 2)
    return _br(valor, 4)


def pct(valor: float | None) -> str:
    if valor is None:
        return "indisponível"
    return f"{_br(valor * 100, 1)}%"


def dia_br(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


# --------------------------------------------------------------------------------------
# Plano de chamadas e coleta
# --------------------------------------------------------------------------------------


def plano_ce(data: date, inicio: date, hoje: date) -> list[dict[str, Any]]:
    """Chamadas do Cost Explorer desta execucao (cada pagina custa US$ 0,01)."""
    chamadas: list[dict[str, Any]] = []
    if inicio < data:
        chamadas.append(
            {
                "operacao": "get_cost_and_usage",
                "nome": "diario_servico_tipo_uso",
                "params": {
                    "TimePeriod": {"Start": inicio.isoformat(), "End": data.isoformat()},
                    "Granularity": "DAILY",
                    "Metrics": ["UnblendedCost"],
                    "GroupBy": [
                        {"Type": "DIMENSION", "Key": "SERVICE"},
                        {"Type": "DIMENSION", "Key": "USAGE_TYPE"},
                    ],
                    "Filter": SEM_CREDITOS,
                },
            }
        )
        chamadas.append(
            {
                "operacao": "get_cost_and_usage",
                "nome": "mensal_tipo_registro",
                "params": {
                    "TimePeriod": {
                        "Start": inicio.replace(day=1).isoformat(),
                        "End": data.isoformat(),
                    },
                    "Granularity": "MONTHLY",
                    "Metrics": ["UnblendedCost"],
                    "GroupBy": [{"Type": "DIMENSION", "Key": "RECORD_TYPE"}],
                },
            }
        )
    # A previsao so aceita inicio a partir de hoje (UTC).
    if data >= hoje:
        chamadas.append(
            {
                "operacao": "get_cost_forecast",
                "nome": "previsao_mes",
                "params": {
                    "TimePeriod": {"Start": data.isoformat(), "End": fim_do_mes(data).isoformat()},
                    "Metric": "UNBLENDED_COST",
                    "Granularity": "MONTHLY",
                    "Filter": SEM_CREDITOS,
                },
            }
        )
    return chamadas


def _tentar(erros: dict[str, str], fonte: str, funcao: Callable[[], Any]) -> Any:
    """Roda uma coleta; se a AWS negar ou falhar, registra o erro e segue."""
    from botocore.exceptions import BotoCoreError, ClientError

    try:
        return funcao()
    except ClientError as exc:
        erro = exc.response.get("Error", {})
        erros[fonte] = f"{erro.get('Code', 'ClientError')}: {erro.get('Message', '')}".strip()
    except BotoCoreError as exc:
        erros[fonte] = f"{exc.__class__.__name__}: {exc}"
    return None


def coletar_plano(cliente: Cliente) -> dict[str, Any]:
    resp = cliente("freetier", REGIAO_BILLING).get_account_plan_state()
    creditos = resp.get("accountPlanRemainingCredits") or {}
    expira = resp.get("accountPlanExpirationDate")
    return {
        "tipo": resp.get("accountPlanType"),
        "status": resp.get("accountPlanStatus"),
        "creditos_restantes": float(creditos["amount"]) if "amount" in creditos else None,
        "expira_em": expira.isoformat() if hasattr(expira, "isoformat") else expira,
    }


def _fracao(valor: float, limite: float) -> float:
    return valor / limite if limite else 0.0


def coletar_free_tier(cliente: Cliente) -> list[dict[str, Any]]:
    paginador = cliente("freetier", REGIAO_BILLING).get_paginator("get_free_tier_usage")
    itens = []
    for pagina in paginador.paginate():
        for u in pagina.get("freeTierUsages", []):
            itens.append(
                {
                    "servico": u.get("service"),
                    "tipo_uso": u.get("usageType"),
                    "uso": float(u.get("actualUsageAmount", 0)),
                    "previsto": float(u.get("forecastedUsageAmount", 0)),
                    "limite": float(u.get("limit", 0)),
                    "unidade": u.get("unit"),
                    "tipo": u.get("freeTierType"),
                }
            )
    return sorted(itens, key=lambda i: (-_fracao(i["previsto"], i["limite"]), i["servico"]))


def coletar_orcamentos(cliente: Cliente) -> list[dict[str, Any]]:
    # O ID da conta e usado so na chamada e nao vai para o snapshot.
    conta = cliente("sts", REGIAO_BILLING).get_caller_identity()["Account"]
    resp = cliente("budgets", REGIAO_BILLING).describe_budgets(AccountId=conta)
    orcamentos = []
    for b in resp.get("Budgets", []):
        gasto = b.get("CalculatedSpend", {})
        orcamentos.append(
            {
                "nome": b.get("BudgetName"),
                "limite": float(b.get("BudgetLimit", {}).get("Amount", 0)),
                "periodo": b.get("TimeUnit"),
                "gasto_real": float(gasto.get("ActualSpend", {}).get("Amount", 0)),
                "gasto_previsto": (
                    float(gasto["ForecastedSpend"]["Amount"])
                    if "ForecastedSpend" in gasto
                    else None
                ),
            }
        )
    return orcamentos


def coletar_inventario(cliente: Cliente, erros: dict[str, str], data: date) -> dict[str, Any]:
    """O que cobra por hora: RDS, IPv4 publico, Interface Endpoint, NAT e retencao de logs."""
    rds = cliente("rds", REGIAO)
    ec2 = cliente("ec2", REGIAO)

    def _rds() -> list[dict[str, Any]]:
        return [
            {
                "id": i["DBInstanceIdentifier"],
                "status": i.get("DBInstanceStatus"),
                "classe": i.get("DBInstanceClass"),
                "disco_gb": i.get("AllocatedStorage"),
                "disco_max_gb": i.get("MaxAllocatedStorage"),
                "tipo_disco": i.get("StorageType"),
                "publico": i.get("PubliclyAccessible"),
                "multi_az": i.get("MultiAZ"),
                "protecao_exclusao": i.get("DeletionProtection"),
            }
            for i in rds.describe_db_instances().get("DBInstances", [])
        ]

    def _eventos() -> list[dict[str, str]]:
        resp = rds.describe_events(
            SourceType="db-instance",
            SourceIdentifier=RDS_ID,
            StartTime=datetime.combine(data - timedelta(days=7), datetime.min.time(), UTC),
            EndTime=datetime.combine(data, datetime.min.time(), UTC),
        )
        return [
            {"data": e["Date"].isoformat(), "mensagem": e.get("Message", "")}
            for e in resp.get("Events", [])
            if any(p in e.get("Message", "") for p in ("stopped", "started", "created"))
        ]

    def _ipv4() -> list[dict[str, Any]]:
        # Sem o IP: o relatorio so precisa saber quantos sao e de quem.
        return [
            {
                "gerenciado_por": a.get("ServiceManaged", "conta"),
                "associado": "AssociationId" in a,
            }
            for a in ec2.describe_addresses().get("Addresses", [])
        ]

    def _endpoints() -> list[dict[str, Any]]:
        return [
            {
                "id": e["VpcEndpointId"],
                "servico": e.get("ServiceName"),
                "tipo": e.get("VpcEndpointType"),
                "azs": len(e.get("SubnetIds", [])),
                "estado": e.get("State"),
            }
            for e in ec2.describe_vpc_endpoints().get("VpcEndpoints", [])
        ]

    def _nat() -> list[dict[str, Any]]:
        return [
            {"id": n["NatGatewayId"], "estado": n.get("State")}
            for n in ec2.describe_nat_gateways().get("NatGateways", [])
            if n.get("State") not in ("deleted", "deleting")
        ]

    def _logs() -> list[dict[str, Any]]:
        resp = cliente("logs", REGIAO).describe_log_groups(logGroupNamePrefix="/aws/lambda/")
        return [
            {
                "nome": g["logGroupName"],
                "retencao_dias": g.get("retentionInDays"),
                "bytes": g.get("storedBytes", 0),
            }
            for g in resp.get("logGroups", [])
        ]

    fontes = {
        "rds": _rds,
        "eventos_rds": _eventos,
        "ipv4_publicos": _ipv4,
        "endpoints": _endpoints,
        "nat": _nat,
        "log_groups": _logs,
    }
    return {chave: _tentar(erros, f"inventario.{chave}", f) for chave, f in fontes.items()}


def chamar_ce(ce: Any, chamada: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """Executa uma chamada do Cost Explorer seguindo as paginas. Retorna (paginas, requisicoes)."""
    operacao = getattr(ce, chamada["operacao"])
    params = dict(chamada["params"])
    paginas, requisicoes = [], 0
    while True:
        resp = operacao(**params)
        requisicoes += 1
        paginas.append(resp)
        token = resp.get("NextPageToken")
        if not token:
            return paginas, requisicoes
        params["NextPageToken"] = token


def _linhas_por_grupo(paginas: list[dict[str, Any]], chaves: tuple[str, ...]) -> list[dict]:
    linhas = []
    for pagina in paginas:
        for periodo in pagina.get("ResultsByTime", []):
            inicio = periodo["TimePeriod"]["Start"]
            for grupo in periodo.get("Groups", []):
                valor = float(grupo["Metrics"]["UnblendedCost"]["Amount"])
                if valor == 0:
                    continue
                linha = {"periodo": inicio, **dict(zip(chaves, grupo["Keys"], strict=True))}
                linha["custo"] = round(valor, 8)
                linhas.append(linha)
    return linhas


def coletar(
    cliente: Cliente, data: date, inicio: date, hoje: date, usar_ce: bool = True
) -> dict[str, Any]:
    erros: dict[str, str] = {}
    snap: dict[str, Any] = {
        "data_relatorio": data.isoformat(),
        "periodo": {"inicio": inicio.isoformat(), "fim_exclusivo": data.isoformat()},
        "gerado_em": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "usou_ce": usar_ce,
        "requisicoes_ce": 0,
        "chamadas_ce": [],
        "plano": _tentar(erros, "freetier.get_account_plan_state", lambda: coletar_plano(cliente)),
        "free_tier": _tentar(
            erros, "freetier.get_free_tier_usage", lambda: coletar_free_tier(cliente)
        ),
        "orcamentos": _tentar(
            erros, "budgets.describe_budgets", lambda: coletar_orcamentos(cliente)
        ),
        "inventario": None,
        "custos_diarios": None,
        "registros_mensais": None,
        "previsao_ce": None,
        "erros": erros,
    }
    snap["inventario"] = coletar_inventario(cliente, erros, data)

    if not usar_ce:
        return snap
    ce = cliente("ce", REGIAO_BILLING)
    for chamada in plano_ce(data, inicio, hoje):
        resultado = _tentar(erros, f"ce.{chamada['nome']}", lambda c=chamada: chamar_ce(ce, c))
        snap["chamadas_ce"].append(chamada)
        if resultado is None:
            snap["requisicoes_ce"] += 1  # a requisicao com erro tambem e cobrada
            continue
        paginas, requisicoes = resultado
        snap["requisicoes_ce"] += requisicoes
        if chamada["nome"] == "diario_servico_tipo_uso":
            snap["custos_diarios"] = _linhas_por_grupo(paginas, ("servico", "tipo_uso"))
        elif chamada["nome"] == "mensal_tipo_registro":
            snap["registros_mensais"] = _linhas_por_grupo(paginas, ("tipo",))
        else:
            total = paginas[0].get("Total", {})
            snap["previsao_ce"] = {
                **{k.lower(): v for k, v in chamada["params"]["TimePeriod"].items()},
                "valor": float(total["Amount"]) if "Amount" in total else None,
            }
    return snap


# --------------------------------------------------------------------------------------
# Calculos
# --------------------------------------------------------------------------------------


def categoria(servico: str, tipo_uso: str) -> tuple[str, bool]:
    """Agrupa o tipo de uso em um direcionador de custo. Retorna (nome, cobra_por_hora)."""
    if "PublicIPv4" in tipo_uso:
        return "IPv4 público", True
    if "VpcEndpoint-Hours" in tipo_uso:
        return "Interface Endpoint (hora)", True
    if "VpcEndpoint-Bytes" in tipo_uso:
        return "Interface Endpoint (dados)", False
    if "NatGateway-Hours" in tipo_uso:
        return "NAT Gateway (hora)", True
    if "NatGateway-Bytes" in tipo_uso:
        return "NAT Gateway (dados)", False
    if "Relational Database" in servico:
        if "InstanceUsage" in tipo_uso:
            return "RDS instância (hora)", True
        if "Storage" in tipo_uso:
            return "RDS disco", True
        return "RDS outros (backup, I/O)", False
    if "Simple Storage Service" in servico:
        if "Requests-Tier1" in tipo_uso:
            return "S3 requisições Tier 1 (PUT, LIST)", False
        if "Requests-Tier2" in tipo_uso:
            return "S3 requisições Tier 2 (GET)", False
        return "S3 armazenamento e outros", False
    return servico, False


def _media(valores: list[float]) -> float | None:
    return sum(valores) / len(valores) if valores else None


def _pico(valor: float, base: list[float]) -> float | None:
    """Media da base se ``valor`` passar dos limiares de anomalia; senao None."""
    media = _media(base)
    if media is None:
        return None
    if valor > media * FATOR_ANOMALIA and valor - media > MINIMO_ANOMALIA:
        return media
    return None


def calcular(snap: dict[str, Any]) -> dict[str, Any]:
    data = date.fromisoformat(snap["data_relatorio"])
    inicio = date.fromisoformat(snap["periodo"]["inicio"])
    linhas = snap.get("custos_diarios")
    m: dict[str, Any] = {
        "tem_ce": linhas is not None,
        "dias": [d.isoformat() for d in dias_entre(inicio, data)],
    }

    plano = snap.get("plano") or {}
    creditos = plano.get("creditos_restantes")
    expira = date.fromisoformat(plano["expira_em"][:10]) if plano.get("expira_em") else None
    m["creditos_restantes"] = creditos
    m["expira_em"] = expira.isoformat() if expira else None

    m.update(por_dia=None, por_servico=None, por_mes=None, por_categoria=None, total_bruto=None)
    m.update(burn=None, burn_anterior=None, mtd=None, projecao_mes=None, ultimo_fechado=None)
    m.update(janela=[], ativos=[], por_servico_dia={}, dias_restantes_mes=None)
    if linhas is not None:
        por_dia = dict.fromkeys(m["dias"], 0.0)
        por_servico: dict[str, float] = defaultdict(float)
        por_mes: dict[str, float] = defaultdict(float)
        por_cat: dict[str, dict[str, Any]] = {}
        por_servico_dia: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for ln in linhas:
            dia, custo = ln["periodo"], ln["custo"]
            por_dia[dia] = por_dia.get(dia, 0.0) + custo
            por_servico[ln["servico"]] += custo
            por_mes[dia[:7]] += custo
            por_servico_dia[ln["servico"]][dia] += custo
            nome, por_hora = categoria(ln["servico"], ln["tipo_uso"])
            cat = por_cat.setdefault(nome, {"total": 0.0, "por_hora": por_hora, "dias": {}})
            cat["total"] += custo
            cat["dias"][dia] = cat["dias"].get(dia, 0.0) + custo
        m["por_dia"] = por_dia
        m["por_servico"] = dict(sorted(por_servico.items(), key=lambda kv: -kv[1]))
        m["por_mes"] = dict(sorted(por_mes.items()))
        m["por_categoria"] = dict(sorted(por_cat.items(), key=lambda kv: -kv[1]["total"]))
        m["por_servico_dia"] = por_servico_dia
        m["total_bruto"] = sum(por_dia.values())

        # Dias ativos: a partir do primeiro dia com custo (antes disso a conta nao existia).
        com_custo = [d for d in m["dias"] if por_dia[d] > 0]
        ativos = m["dias"][m["dias"].index(com_custo[0]) :] if com_custo else []
        # O ultimo dia (D-1) pode estar incompleto: o Cost Explorer atrasa ate 24 h.
        fechados = ativos[:-1] if len(ativos) > 1 else ativos
        janela = fechados[-JANELA_DIAS:]
        anterior = fechados[-2 * JANELA_DIAS : -JANELA_DIAS]
        m["ativos"], m["janela"] = ativos, janela
        m["burn"] = _media([por_dia[d] for d in janela])
        m["burn_anterior"] = _media([por_dia[d] for d in anterior])
        m["ultimo_fechado"] = fechados[-1] if fechados else None
        ultimo = data - timedelta(days=1)
        m["mtd"] = sum(v for d, v in por_dia.items() if d[:7] == ultimo.isoformat()[:7])
        m["dias_restantes_mes"] = (fim_do_mes(ultimo) - data).days
        m["projecao_mes"] = m["mtd"] + (m["burn"] or 0) * m["dias_restantes_mes"]

    registros = snap.get("registros_mensais")
    m["creditos_aplicados"] = m["liquido"] = None
    m["registros_por_mes"] = {}
    if registros is not None:
        m["creditos_aplicados"] = sum(r["custo"] for r in registros if r["tipo"] == "Credit")
        m["liquido"] = sum(r["custo"] for r in registros)
        por_mes_reg: dict[str, dict[str, float]] = defaultdict(dict)
        for r in registros:
            por_mes_reg[r["periodo"][:7]][r["tipo"]] = r["custo"]
        m["registros_por_mes"] = dict(por_mes_reg)

    previsao = snap.get("previsao_ce")
    m["previsao_ce"] = previsao.get("valor") if previsao else None
    m["projecao_mes_ce"] = (
        m["mtd"] + m["previsao_ce"]
        if m["mtd"] is not None and m["previsao_ce"] is not None
        else None
    )

    m["fixo"] = custo_fixo(snap.get("inventario") or {})
    m["cenarios"] = cenarios_creditos(m, data, creditos, expira)
    # O cenario mais pessimista (maior custo diario) e o que vai para o resumo.
    m["cenario_resumo"] = max(m["cenarios"], key=lambda c: c["diario"]) if m["cenarios"] else None
    m["zera_antes_de_expirar"] = bool(m["cenario_resumo"] and m["cenario_resumo"]["antes"])
    return m


def cenarios_creditos(
    m: dict[str, Any], data: date, creditos: float | None, expira: date | None
) -> list[dict[str, Any]]:
    """Quando os creditos acabam em cada ritmo de gasto."""
    if creditos is None:
        return []
    ritmos = []
    if m["burn"]:
        ritmos.append((f"Média dos {len(m['janela'])} últimos dias fechados [CE]", m["burn"]))
    if m["ultimo_fechado"] and m["por_dia"][m["ultimo_fechado"]] > 0:
        ritmos.append(
            (
                f"Último dia fechado ({dia_br(m['ultimo_fechado'])[:5]}) [CE]",
                m["por_dia"][m["ultimo_fechado"]],
            )
        )
    if m["fixo"]["total_mes"]:
        ritmos.append(("Tudo ligado 24 h, preço de lista [INV + PL]", m["fixo"]["total_mes"] / 30))
    cenarios = []
    for rotulo, diario in ritmos:
        dias = creditos / diario
        zera = data + timedelta(days=int(dias))
        cenarios.append(
            {
                "rotulo": rotulo,
                "diario": diario,
                "dias": dias,
                "data_zerar": zera.isoformat(),
                "antes": bool(expira and zera < expira),
            }
        )
    return cenarios


def custo_fixo(inv: dict[str, Any]) -> dict[str, Any]:
    """Custo por hora estimado do que esta ligado agora, a preco de lista, em US$ por mes."""
    itens = []
    for r in inv.get("rds") or []:
        preco = PRECO_RDS_HORA.get(r.get("classe") or "")
        if preco is not None:
            itens.append(
                {
                    "item": f"RDS `{r['id']}` ({r['classe']}, {r['status']})",
                    "mes": preco * HORAS_MES,
                    "regra": f"US$ {_br(preco, 3)}/h enquanto ligado; parado não cobra",
                }
            )
        if r.get("disco_gb"):
            itens.append(
                {
                    "item": f"RDS disco {r['disco_gb']} GB {r.get('tipo_disco')}",
                    "mes": r["disco_gb"] * PRECO_GP2_GB_MES,
                    "regra": f"US$ {_br(PRECO_GP2_GB_MES, 3)}/GB-mês, cobra mesmo parado",
                }
            )
    ips = inv.get("ipv4_publicos") or []
    if ips:
        donos = ", ".join(sorted({i["gerenciado_por"] for i in ips}))
        itens.append(
            {
                "item": f"IPv4 público ({len(ips)}, gerenciado por {donos})",
                "mes": len(ips) * PRECO_IPV4_HORA * HORAS_MES,
                "regra": f"US$ {_br(PRECO_IPV4_HORA, 3)}/h por IP, em uso ou ocioso",
            }
        )
    for e in inv.get("endpoints") or []:
        if e.get("tipo") == "Interface":
            itens.append(
                {
                    "item": f"Interface Endpoint `{e['servico']}` ({e['azs']} AZ)",
                    "mes": e["azs"] * PRECO_ENDPOINT_AZ_HORA * HORAS_MES,
                    "regra": f"US$ {_br(PRECO_ENDPOINT_AZ_HORA, 2)}/h por AZ, não pausa",
                }
            )
    for n in inv.get("nat") or []:
        itens.append(
            {
                "item": f"NAT Gateway `{n['id']}`",
                "mes": PRECO_NAT_HORA * HORAS_MES,
                "regra": f"US$ {_br(PRECO_NAT_HORA, 3)}/h + dados",
            }
        )
    return {"itens": itens, "total_mes": sum(i["mes"] for i in itens)}


def anomalias(snap: dict[str, Any], m: dict[str, Any]) -> list[str]:
    """Regras deterministicas de alerta. Cada linha diz o limiar usado."""
    alertas = []
    por_dia = m.get("por_dia")
    ativos = m.get("ativos") or []
    if por_dia and len(ativos) >= 2:
        # Ultimo dia fechado (D-2) e o dia parcial (D-1): parcial so pode crescer,
        # entao se ja passou do limiar o pico e real.
        for dia in ativos[-2:]:
            base = [por_dia[d] for d in m["janela"] if d < dia]
            parcial = " (dia parcial, o valor ainda pode subir)" if dia == ativos[-1] else ""
            media = _pico(por_dia[dia], base)
            if media is not None:
                alertas.append(
                    f"Custo total de {dia_br(dia)}: {usd(por_dia[dia])}, acima de "
                    f"{_br(FATOR_ANOMALIA, 1)}x a média dos {len(base)} dias anteriores "
                    f"({usd(media)}){parcial}."
                )
            for nome, cat in (m.get("por_categoria") or {}).items():
                serie = [cat["dias"].get(d, 0.0) for d in m["janela"] if d < dia]
                media = _pico(cat["dias"].get(dia, 0.0), serie)
                if media is not None:
                    alertas.append(
                        f"Direcionador '{nome}' em {dia_br(dia)}: "
                        f"{usd(cat['dias'].get(dia, 0.0))} contra média de {usd(media)}{parcial}."
                    )
        recentes, antes = set(ativos[-3:]), set(ativos[:-3])
        for servico, dias_valor in sorted(m["por_servico_dia"].items()):
            usados = {d for d, v in dias_valor.items() if v > 0}
            if antes and not usados & antes:
                novo = sum(dias_valor[d] for d in usados & recentes)
                if novo >= 0.01:
                    alertas.append(f"Serviço novo nos últimos 3 dias: {servico} ({usd(novo)}).")
    for nome, cat in (m.get("por_categoria") or {}).items():
        if nome.startswith("NAT") and cat["total"] > 0:
            alertas.append(f"{nome} apareceu na fatura ({usd(cat['total'])}).")
    for b in snap.get("orcamentos") or []:
        if b["limite"] and b["gasto_real"] >= b["limite"] * ALERTA_ORCAMENTO:
            alertas.append(
                f"Orçamento '{b['nome']}': gasto real {usd(b['gasto_real'])}, "
                f"{pct(_fracao(b['gasto_real'], b['limite']))} do limite {usd(b['limite'])}."
            )
        projecao = m.get("projecao_mes")
        if b["limite"] and projecao and projecao > b["limite"]:
            alertas.append(
                f"A projeção linear do mês ({usd(projecao)}) passa o orçamento '{b['nome']}' "
                f"({usd(b['limite'])})."
            )
    for u in snap.get("free_tier") or []:
        if u["limite"] and u["previsto"] >= u["limite"] * ALERTA_FREE_TIER:
            alertas.append(
                f"Nível gratuito {u['servico']} / {u['tipo_uso']}: previsto {num(u['previsto'])} "
                f"de {num(u['limite'])} {u['unidade']} (>= {pct(ALERTA_FREE_TIER)})."
            )
    for c in m.get("cenarios") or []:
        if c["antes"]:
            alertas.append(
                f"Créditos acabam em {dia_br(c['data_zerar'])} no ritmo '{c['rotulo']}' "
                f"({usd(c['diario'])}/dia), antes da expiração do plano "
                f"({dia_br(m['expira_em'])})."
            )
    for r in (snap.get("inventario") or {}).get("rds") or []:
        if not r.get("protecao_exclusao"):
            alertas.append(f"RDS `{r['id']}` sem proteção contra exclusão (ADR 0010).")
        if r.get("disco_max_gb") and r["disco_max_gb"] > (r.get("disco_gb") or 0):
            alertas.append(f"RDS `{r['id']}` com autoescala de disco ligada (ADR 0010).")
    return alertas


def recomendacoes(snap: dict[str, Any], m: dict[str, Any]) -> list[dict[str, Any]]:
    """Acoes com economia estimada por mes, da maior para a menor."""
    inv = snap.get("inventario") or {}
    recs = []
    for e in inv.get("endpoints") or []:
        if e.get("tipo") != "Interface":
            continue
        if e["azs"] > 1:
            recs.append(
                {
                    "acao": f"Deixar o Interface Endpoint `{e['servico']}` em 1 AZ (issue #46)",
                    "economia": (e["azs"] - 1) * PRECO_ENDPOINT_AZ_HORA * HORAS_MES,
                    "como": "O endpoint fica fora da stack SAM (ADR 0009): decidir no #46 e "
                    "tirar as subnets extras com `aws ec2 modify-vpc-endpoint`. As Lambdas das "
                    "outras AZs continuam alcançando o endpoint.",
                }
            )
        recs.append(
            {
                "acao": f"Alternativa maior: dispensar o Interface Endpoint `{e['servico']}`",
                "economia": e["azs"] * PRECO_ENDPOINT_AZ_HORA * HORAS_MES,
                "como": "Decisão de arquitetura, exige ADR: a Lambda de extração precisa ler "
                "o segredo por outro caminho.",
            }
        )
    for r in inv.get("rds") or []:
        preco = PRECO_RDS_HORA.get(r.get("classe") or "")
        if preco:
            recs.append(
                {
                    "acao": f"Pausar o RDS `{r['id']}` todo fim de dia (ADR 0010)",
                    "economia": preco * HORAS_RDS_PARADO_DIA * 30,
                    "como": f"Parado {HORAS_RDS_PARADO_DIA} h por dia: `aws rds "
                    "stop-db-instance` à noite e `start-db-instance` antes de usar. Só a "
                    "instância deixa de cobrar.",
                }
            )
    for n in inv.get("nat") or []:
        recs.append(
            {
                "acao": f"Remover o NAT Gateway `{n['id']}`",
                "economia": PRECO_NAT_HORA * HORAS_MES,
                "como": "O projeto não usa NAT: a Silver roda fora da VPC e o S3 usa Gateway "
                "Endpoint.",
            }
        )
    for g in inv.get("log_groups") or []:
        if g.get("retencao_dias") is None:
            recs.append(
                {
                    "acao": f"Retenção de 14 dias no log group `{g['nome']}`",
                    "economia": None,
                    "como": "Declarar o log group no `template.yaml` (hoje a retenção é infinita).",
                }
            )
    if not snap.get("orcamentos") and "budgets.describe_budgets" not in snap.get("erros", {}):
        recs.append(
            {
                "acao": "Criar um AWS Budget mensal com alerta por e-mail",
                "economia": None,
                "como": "Os 2 primeiros budgets são gratuitos. Criar só com autorização do "
                "usuário.",
            }
        )
    return sorted(recs, key=lambda r: -(r["economia"] or 0))


def tendencia(m: dict[str, Any]) -> str:
    atual, anterior = m.get("burn"), m.get("burn_anterior")
    if atual is None:
        return "indisponível (sem Cost Explorer)"
    if not anterior:
        return f"sem histórico suficiente (menos de {2 * JANELA_DIAS} dias fechados)"
    variacao = (atual - anterior) / anterior
    rotulo = "alta" if variacao > 0.10 else "queda" if variacao < -0.10 else "estável"
    return f"{rotulo} ({pct(variacao)} contra os {JANELA_DIAS} dias anteriores)"


# --------------------------------------------------------------------------------------
# Snapshot anterior e renderizacao
# --------------------------------------------------------------------------------------


def carregar_anterior(dados_dir: Path, data: date) -> dict[str, Any] | None:
    """Ultimo snapshot com data menor que a do relatorio."""
    if not dados_dir.exists():
        return None
    anteriores = sorted(p for p in dados_dir.glob("*.json") if p.stem < data.isoformat())
    if not anteriores:
        return None
    return json.loads(anteriores[-1].read_text(encoding="utf-8"))


def comparar(m: dict[str, Any], anterior: dict[str, Any] | None) -> list[tuple[str, Any, Any]]:
    if anterior is None:
        return []
    ma = calcular(anterior)
    campos = [
        ("Créditos restantes [FP]", "creditos_restantes"),
        ("Gasto bruto desde o início [CE]", "total_bruto"),
        ("Gasto bruto no mês [CE]", "mtd"),
        ("Média diária, dias fechados [CE]", "burn"),
        ("Projeção linear do mês [CALC]", "projecao_mes"),
    ]
    return [(rotulo, ma.get(chave), m.get(chave)) for rotulo, chave in campos]


def _delta(antes: float | None, depois: float | None) -> str:
    if antes is None or depois is None:
        return "indisponível"
    diff = depois - antes
    return f"{'+' if diff >= 0 else ''}{usd(diff)}"


def _tabela(cabecalho: list[str], linhas: list[list[str]], alinhar: str = "") -> list[str]:
    """Tabela Markdown. ``alinhar`` tem uma letra por coluna (l ou r); padrao: l, r, r, ..."""
    alinhar = alinhar or "l" + "r" * (len(cabecalho) - 1)
    marcas = ["---:" if a == "r" else "---" for a in alinhar]
    saida = ["| " + " | ".join(cabecalho) + " |", "|" + "|".join(marcas) + "|"]
    saida += ["| " + " | ".join(linha) + " |" for linha in linhas]
    return saida


def render(snap: dict[str, Any], anterior: dict[str, Any] | None = None) -> str:
    """Gera o Markdown. Depende so do snapshot: mesma entrada, mesma saida."""
    m = calcular(snap)
    data = snap["data_relatorio"]
    erros = snap.get("erros") or {}
    plano = snap.get("plano") or {}
    inv = snap.get("inventario") or {}
    alertas = anomalias(snap, m)
    recs = recomendacoes(snap, m)
    sem_ce = "indisponível (execução sem Cost Explorer)"
    ce = m["tem_ce"]
    cenario = m["cenario_resumo"]
    out: list[str] = []
    add = out.append

    add(f"# Relatório de custos AWS: {dia_br(data)}")
    add("")
    add(
        f"Conta `aws_free_tier` (Free plan), região `{REGIAO}`. Gerado por "
        f"`scripts/relatorio_custos.py` em {snap['gerado_em']} (UTC). Valores em USD, custo "
        "**bruto** (antes dos créditos) salvo indicação."
    )
    add("")
    add(
        "Fontes: **[CE]** Cost Explorer, **[FP]** Free plan (`freetier`), **[BG]** AWS Budgets, "
        "**[INV]** inventário (`rds`, `ec2`, `logs`), **[CALC]** cálculo do script sobre as "
        "outras fontes, **[PL]** preço de lista (estimativa)."
    )
    add("")

    # 1. Resumo executivo
    add("## 1. Resumo executivo")
    add("")
    linhas = [
        ["Gasto bruto desde o início", usd(m["total_bruto"]) if ce else sem_ce, "CE"],
        ["Créditos aplicados", usd(m["creditos_aplicados"]) if ce else sem_ce, "CE"],
        ["Valor líquido (fatura)", usd(m["liquido"]) if ce else sem_ce, "CE"],
        ["Créditos restantes", usd(m["creditos_restantes"]), "FP"],
        [
            "Expiração do Free plan",
            dia_br(m["expira_em"]) if m["expira_em"] else "indisponível",
            "FP",
        ],
        [
            f"Média diária ({len(m['janela'])} dias fechados)",
            usd(m["burn"]) if ce else sem_ce,
            "CE + CALC",
        ],
        ["Tendência", tendencia(m), "CALC"],
        ["Gasto bruto no mês até ontem", usd(m["mtd"]) if ce else sem_ce, "CE"],
        ["Projeção do mês (linear)", usd(m["projecao_mes"]) if ce else sem_ce, "CALC"],
        ["Projeção do mês (previsão do CE)", usd(m["projecao_mes_ce"]), "CE"],
        ["Custo fixo com tudo ligado 24 h", f"{usd(m['fixo']['total_mes'])}/mês", "INV + PL"],
        [
            "Créditos acabam em (cenário pessimista)",
            f"{dia_br(cenario['data_zerar'])} (~{cenario['dias']:.0f} dias a "
            f"{usd(cenario['diario'])}/dia)"
            if cenario
            else "indisponível",
            "FP + CALC",
        ],
        ["Alertas", str(len(alertas)), "CALC"],
    ]
    out += _tabela(["Indicador", "Valor", "Fonte"], linhas, "lrl")
    add("")
    add("### Destaques")
    add("")
    add(MARCA_DESTAQUES)
    add("_Sem destaques escritos para este dia._")
    add("")

    # 2. Periodo e metodo
    ontem = (date.fromisoformat(data) - timedelta(days=1)).isoformat()
    add("## 2. Período e método")
    add("")
    add(
        f"- **Período:** {dia_br(snap['periodo']['inicio'])} a {dia_br(ontem)} (fim exclusivo "
        f"{dia_br(data)}). O Cost Explorer atrasa até 24 h: o último dia pode estar incompleto "
        "e fica fora da média diária."
    )
    add(
        "- **Métrica:** `UnblendedCost` sem os registros `Credit` e `Refund` (custo bruto). Os "
        "créditos vêm de outra chamada, agrupada por `RECORD_TYPE`."
    )
    add(
        "- **Média diária:** dias fechados a partir do primeiro dia com custo, até "
        f"{JANELA_DIAS}. **Projeção linear:** gasto do mês + média x "
        f"{m['dias_restantes_mes']} dias restantes. **Créditos:** restantes / custo diário, em "
        "três ritmos (seção 8)."
    )
    add(
        f"- **Anomalia:** dia (ou direcionador) acima de {_br(FATOR_ANOMALIA, 1)}x a média dos "
        f"dias fechados anteriores e mais de {usd(MINIMO_ANOMALIA)} acima dela; serviço novo; "
        f"orçamento acima de {pct(ALERTA_ORCAMENTO)}; nível gratuito previsto acima de "
        f"{pct(ALERTA_FREE_TIER)}; créditos acabando antes da expiração."
    )
    add(
        f"- **Custo desta coleta:** {snap['requisicoes_ce']} requisições ao Cost Explorer = "
        f"{usd(snap['requisicoes_ce'] * CUSTO_REQUISICAO_CE)}. As demais fontes são gratuitas."
    )
    add("")

    # 3. Por servico
    add("## 3. Custo por serviço")
    add("")
    if m["por_servico"]:
        total = m["total_bruto"] or 1
        out += _tabela(
            ["Serviço", "Custo bruto [CE]", "% do total"],
            [[s, usd(v), pct(v / total)] for s, v in m["por_servico"].items()]
            + [["**Total**", f"**{usd(m['total_bruto'])}**", "100,0%"]],
        )
    else:
        add(sem_ce + ".")
    add("")

    # 4. Por mes
    add("## 4. Custo por mês")
    add("")
    meses = sorted(set(m["por_mes"] or {}) | set(m["registros_por_mes"]))
    if meses:
        linhas = []
        for mes in meses:
            reg = m["registros_por_mes"].get(mes, {})
            linhas.append(
                [
                    mes,
                    usd((m["por_mes"] or {}).get(mes)),
                    usd(reg.get("Credit", 0.0)) if reg else "indisponível",
                    usd(sum(reg.values())) if reg else "indisponível",
                ]
            )
        out += _tabela(["Mês", "Bruto [CE]", "Créditos [CE]", "Líquido [CE]"], linhas)
    else:
        add(sem_ce + ".")
    add("")

    # 5. Por dia
    add("## 5. Custo por dia")
    add("")
    if m["por_dia"]:
        cats_hora = [n for n, c in m["por_categoria"].items() if c["por_hora"]]
        cab = ["Dia", "Total [CE]"] + cats_hora + ["Outros"]
        linhas = []
        for dia, total in m["por_dia"].items():
            valores = [m["por_categoria"][n]["dias"].get(dia, 0.0) for n in cats_hora]
            marca = " (parcial)" if dia == m["dias"][-1] else ""
            linhas.append(
                [dia_br(dia) + marca, usd(total)]
                + [usd(v) for v in valores]
                + [usd(total - sum(valores))]
            )
        out += _tabela(cab, linhas)
        add("")
        add("Colunas do meio: direcionadores que cobram por hora (seção 6). Fonte: [CE].")
        add("")
        rotulos = ", ".join(f'"{dia_br(d)[:5]}"' for d in m["por_dia"])
        valores = ", ".join(f"{v:.4f}" for v in m["por_dia"].values())
        add("```mermaid")
        add("xychart-beta")
        add('    title "Custo bruto diário (US$) [CE]"')
        add(f"    x-axis [{rotulos}]")
        add('    y-axis "US$"')
        add(f"    bar [{valores}]")
        add("```")
    else:
        add(sem_ce + ".")
    add("")

    # 6. Direcionadores
    add("## 6. Direcionadores de custo")
    add("")
    if m["por_categoria"]:
        total = m["total_bruto"] or 1
        out += _tabela(
            ["Direcionador", "Cobra por hora", "Acumulado [CE]", "% do total"],
            [
                [n, "sim" if c["por_hora"] else "não", usd(c["total"]), pct(c["total"] / total)]
                for n, c in m["por_categoria"].items()
            ],
            "llrr",
        )
        add("")
    add("**Inventário agora e custo fixo estimado** [INV + PL]:")
    add("")
    if m["fixo"]["itens"]:
        out += _tabela(
            ["Recurso", "US$/mês com 24 h ligado", "Regra de preço"],
            [[i["item"], usd(i["mes"]), i["regra"]] for i in m["fixo"]["itens"]]
            + [["**Total**", f"**{usd(m['fixo']['total_mes'])}**", ""]],
            "lrl",
        )
    else:
        add("Nenhum recurso com cobrança por hora encontrado (ou inventário indisponível).")
    add("")
    eventos = inv.get("eventos_rds") or []
    if eventos:
        lista = "; ".join(
            f"{e['data'][:16].replace('T', ' ')} UTC {e['mensagem']}" for e in eventos
        )
        add(f"Liga e desliga do RDS nos 7 dias anteriores [INV]: {lista}.")
        add("")

    # 7. Free plan
    add("## 7. Free plan e nível gratuito")
    add("")
    if plano:
        add(
            f"- **Plano [FP]:** {plano.get('tipo')} / {plano.get('status')}; créditos restantes "
            f"{usd(plano.get('creditos_restantes'))}; expira em "
            f"{dia_br(plano['expira_em']) if plano.get('expira_em') else 'indisponível'}."
        )
    else:
        add("- **Plano [FP]:** indisponível.")
    for b in snap.get("orcamentos") or []:
        previsto = f", previsto {usd(b['gasto_previsto'])}" if b["gasto_previsto"] else ""
        add(
            f"- **Orçamento [BG]** '{b['nome']}' ({b['periodo']}, sem créditos): gasto real "
            f"{usd(b['gasto_real'])} de {usd(b['limite'])} "
            f"({pct(_fracao(b['gasto_real'], b['limite']))}){previsto}."
        )
    add("")
    if snap.get("free_tier"):
        out += _tabela(
            ["Serviço", "Tipo de uso", "Uso no mês", "Previsto", "Limite", "% previsto", "Tipo"],
            [
                [
                    u["servico"],
                    u["tipo_uso"],
                    num(u["uso"]),
                    num(u["previsto"]),
                    f"{num(u['limite'])} {u['unidade']}",
                    pct(_fracao(u["previsto"], u["limite"])),
                    u["tipo"],
                ]
                for u in snap["free_tier"]
            ],
            "llrrrrl",
        )
        add("")
        add("Fonte: [FP] `freetier get-free-tier-usage`, mês corrente.")
    else:
        add("Uso do nível gratuito indisponível.")
    add("")

    # 8. Previsao
    add("## 8. Previsão")
    add("")
    add(f"- **Gasto bruto no mês até ontem [CE]:** {usd(m['mtd']) if ce else sem_ce}.")
    add(
        f"- **Projeção linear para o fim do mês [CALC]:** "
        f"{usd(m['projecao_mes']) if ce else sem_ce}."
    )
    previsao = snap.get("previsao_ce")
    if previsao and previsao.get("valor") is not None:
        add(
            f"- **Previsão do Cost Explorer [CE]** de {dia_br(previsao['start'])} ao fim do mês: "
            f"{usd(previsao['valor'])}; mês inteiro: {usd(m['projecao_mes_ce'])}."
        )
    else:
        motivo = erros.get("ce.previsao_mes", "não consultada")
        add(f"- **Previsão do Cost Explorer [CE]:** indisponível ({motivo}).")
    add("")
    if m["cenarios"]:
        add(
            f"**Quando os créditos ({usd(m['creditos_restantes'])} [FP]) acabam** "
            f"(o plano expira em {dia_br(m['expira_em'])}):"
        )
        add("")
        out += _tabela(
            ["Ritmo de gasto", "US$/dia", "Dias", "Créditos acabam em", "Antes da expiração?"],
            [
                [
                    c["rotulo"],
                    usd(c["diario"]),
                    f"{c['dias']:.0f}",
                    dia_br(c["data_zerar"]),
                    "**sim**" if c["antes"] else "não",
                ]
                for c in m["cenarios"]
            ],
            "lrrrl",
        )
    else:
        add("Cenários de créditos indisponíveis.")
    add("")

    # 9. Anomalias
    add("## 9. Anomalias e alertas")
    add("")
    out += [f"- {a}" for a in alertas] or ["- Nenhum alerta pelas regras da seção 2."]
    add("")

    # 10. Comparacao
    add("## 10. Comparação com o relatório anterior")
    add("")
    comparacao = comparar(m, anterior)
    if comparacao:
        add(f"Relatório anterior: {dia_br(anterior['data_relatorio'])}.")
        add("")
        out += _tabela(
            ["Indicador", "Anterior", "Atual", "Variação"],
            [[r, usd(a), usd(d), _delta(a, d)] for r, a, d in comparacao],
        )
    else:
        add("Sem snapshot anterior em `docs/custos/dados/`.")
    add("")

    # 11. Recomendacoes
    add("## 11. Recomendações")
    add("")
    if recs:
        out += _tabela(
            ["#", "Ação", "Economia estimada [PL]", "Como"],
            [
                [
                    str(i),
                    r["acao"],
                    f"{usd(r['economia'])}/mês" if r["economia"] else "-",
                    r["como"],
                ]
                for i, r in enumerate(recs, 1)
            ],
            "rlrl",
        )
    else:
        add("Nenhuma recomendação automática.")
    add("")

    # Apendices
    add("## Apêndice A: chamadas desta coleta")
    add("")
    add(
        f"Cost Explorer (`us-east-1`, US$ 0,01 por requisição): {snap['requisicoes_ce']} "
        f"requisições = {usd(snap['requisicoes_ce'] * CUSTO_REQUISICAO_CE)}."
    )
    add("")
    for c in snap.get("chamadas_ce") or []:
        comando = c["operacao"].replace("_", "-")
        add(f"- `{c['nome']}`: `aws ce {comando} --region us-east-1 --cli-input-json` com:")
        add("")
        add("  ```json")
        add("  " + json.dumps(c.get("params", {}), ensure_ascii=False, sort_keys=True))
        add("  ```")
        add("")
    add("Chamadas gratuitas (somente leitura), equivalentes na CLI:")
    add("")
    add("```powershell")
    add("aws freetier get-account-plan-state --region us-east-1")
    add("aws freetier get-free-tier-usage --region us-east-1")
    add("aws budgets describe-budgets --account-id <conta> --region us-east-1")
    add(f"aws rds describe-db-instances --region {REGIAO}")
    add(
        f"aws rds describe-events --source-type db-instance --source-identifier {RDS_ID} "
        f"--duration 10080 --region {REGIAO}"
    )
    add(f"aws ec2 describe-addresses --region {REGIAO}")
    add(f"aws ec2 describe-vpc-endpoints --region {REGIAO}")
    add(f"aws ec2 describe-nat-gateways --region {REGIAO}")
    add(f"aws logs describe-log-groups --log-group-name-prefix /aws/lambda/ --region {REGIAO}")
    add("```")
    add("")
    add("## Apêndice B: fontes indisponíveis")
    add("")
    out += [f"- `{f}`: {e}" for f, e in sorted(erros.items())] or ["- Nenhuma."]
    add("")
    return "\n".join(out)


def _bloco_destaques(texto: str) -> tuple[int, int] | None:
    """Posicao (inicio, fim) do texto dos destaques: da marca ate o proximo titulo ``## ``."""
    inicio = texto.find(MARCA_DESTAQUES)
    if inicio < 0:
        return None
    inicio += len(MARCA_DESTAQUES)
    fim = texto.find("\n## ", inicio)
    return inicio, fim if fim >= 0 else len(texto)


def preservar_destaques(novo: str, antigo: str) -> str:
    """Mantem os destaques escritos a mao quando o relatorio do mesmo dia e re-gerado."""
    pos_novo, pos_antigo = _bloco_destaques(novo), _bloco_destaques(antigo)
    if not pos_novo or not pos_antigo:
        return novo
    escrito = antigo[pos_antigo[0] : pos_antigo[1]]
    if "_Sem destaques escritos" in escrito:
        return novo
    return novo[: pos_novo[0]] + escrito + novo[pos_novo[1] :]


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--date", type=date.fromisoformat, default=None, help="AAAA-MM-DD")
    parser.add_argument("--inicio", type=date.fromisoformat, default=INICIO_PADRAO)
    parser.add_argument("--output", type=Path, default=None, help="arquivo .md de saida")
    parser.add_argument("--dados-dir", type=Path, default=DADOS_DIR)
    parser.add_argument("--profile", default=None)
    parser.add_argument("--sem-ce", action="store_true", help="nao chama o Cost Explorer (US$ 0)")
    parser.add_argument("--dry-run", action="store_true", help="so lista as chamadas e o custo")
    parser.add_argument("--de-snapshot", type=Path, default=None, help="re-renderiza um JSON")
    args = parser.parse_args(argv)

    hoje = datetime.now(UTC).date()
    if args.de_snapshot:
        snap = json.loads(args.de_snapshot.read_text(encoding="utf-8"))
        data = date.fromisoformat(snap["data_relatorio"])
    else:
        data = args.date or hoje
        chamadas = [] if args.sem_ce else plano_ce(data, args.inicio, hoje)
        if args.dry_run:
            print(f"Relatorio de {data} (periodo {args.inicio} a {data - timedelta(days=1)})")
            for c in chamadas:
                print(f"  ce {c['operacao']:<20} {c['nome']}  US$ 0,01 por pagina")
            custo = _br(len(chamadas) * CUSTO_REQUISICAO_CE, 2)
            print(f"Custo previsto: US$ {custo}")
            print("Gratuitas: freetier, sts, budgets, rds, ec2, logs (somente leitura)")
            return 0

        import boto3

        sessao = boto3.Session(profile_name=args.profile)
        snap = coletar(
            lambda servico, regiao: sessao.client(servico, region_name=regiao),
            data,
            args.inicio,
            hoje,
            usar_ce=not args.sem_ce,
        )
        args.dados_dir.mkdir(parents=True, exist_ok=True)
        destino = args.dados_dir / f"{data.isoformat()}.json"
        destino.write_text(
            json.dumps(snap, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",  # LF, como pede o pre-commit (mixed-line-ending)
        )
        print(f"snapshot: {destino}", file=sys.stderr)

    texto = render(snap, carregar_anterior(args.dados_dir, data))
    saida = args.output or CUSTOS_DIR / f"relatorio-custos-{data.isoformat()}.md"
    if saida.exists():
        texto = preservar_destaques(texto, saida.read_text(encoding="utf-8"))
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(texto, encoding="utf-8", newline="\n")
    print(f"relatorio: {saida}", file=sys.stderr)
    for fonte, erro in sorted((snap.get("erros") or {}).items()):
        print(f"aviso: {fonte} indisponivel ({erro})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
