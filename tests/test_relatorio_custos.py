"""Testes do relatorio de custos com respostas da AWS simuladas (botocore Stubber).

Nenhum teste chama a AWS: as credenciais sao falsas (conftest) e todo cliente e stubado.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime

import boto3
import pytest
from botocore.stub import Stubber

import relatorio_custos as rc

DATA = date(2026, 12, 9)
INICIO = date(2026, 12, 1)


def _grupo(servico: str, tipo: str, valor: float) -> dict:
    return {
        "Keys": [servico, tipo],
        "Metrics": {"UnblendedCost": {"Amount": f"{valor}", "Unit": "USD"}},
    }


def _diario() -> dict:
    """RDS + IPv4 todo dia; endpoint a partir de 07/12; Cost Explorer novo em 08/12."""
    resultados = []
    for dia in rc.dias_entre(INICIO, DATA):
        grupos = []
        if dia.day >= 4:
            grupos += [
                _grupo(
                    "Amazon Relational Database Service", "USE2-InstanceUsage:db.t4g.micro", 0.384
                ),
                _grupo("Amazon Relational Database Service", "USE2-RDS:GP2-Storage", 0.07),
                _grupo("Amazon Virtual Private Cloud", "USE2-PublicIPv4:InUseAddress", 0.12),
            ]
        if dia.day >= 7:
            grupos.append(_grupo("Amazon Virtual Private Cloud", "USE2-VpcEndpoint-Hours", 0.72))
        if dia.day >= 8:
            grupos.append(_grupo("AWS Cost Explorer", "USE1-APIRequest", 0.05))
        grupos.append(_grupo("Amazon Simple Storage Service", "USE2-Requests-Tier1", 0.0))
        resultados.append(
            {
                "TimePeriod": {"Start": dia.isoformat(), "End": dia.isoformat()},
                "Total": {},
                "Groups": grupos,
                "Estimated": True,
            }
        )
    return {"ResultsByTime": resultados, "DimensionValueAttributes": []}


def _mensal() -> dict:
    grupos = [
        {"Keys": ["Usage"], "Metrics": {"UnblendedCost": {"Amount": "6.73", "Unit": "USD"}}},
        {"Keys": ["Credit"], "Metrics": {"UnblendedCost": {"Amount": "-6.73", "Unit": "USD"}}},
    ]
    return {
        "ResultsByTime": [
            {
                "TimePeriod": {"Start": "2026-12-01", "End": "2026-12-09"},
                "Total": {},
                "Groups": grupos,
                "Estimated": True,
            }
        ]
    }


class Stubs:
    """Um cliente stubado por (servico, regiao), criado sob demanda."""

    def __init__(self):
        self.clientes: dict[tuple[str, str], object] = {}
        self.stubbers: dict[tuple[str, str], Stubber] = {}

    def stub(self, servico: str, regiao: str) -> Stubber:
        chave = (servico, regiao)
        if chave not in self.stubbers:
            cliente = boto3.client(servico, region_name=regiao)
            self.clientes[chave] = cliente
            self.stubbers[chave] = Stubber(cliente)
            self.stubbers[chave].activate()
        return self.stubbers[chave]

    def __call__(self, servico: str, regiao: str):
        self.stub(servico, regiao)
        return self.clientes[(servico, regiao)]

    def verificar(self):
        for stubber in self.stubbers.values():
            stubber.assert_no_pending_responses()


def _stubs_completos(com_ce: bool = True, negar_budgets: bool = False) -> Stubs:
    s = Stubs()
    s.stub("freetier", "us-east-1").add_response(
        "get_account_plan_state",
        {
            "accountId": "000000000000",
            "accountPlanType": "FREE",
            "accountPlanStatus": "ACTIVE",
            "accountPlanRemainingCredits": {"amount": 153.27, "unit": "USD"},
            "accountPlanExpirationDate": datetime(2027, 6, 3, 11, 49, tzinfo=UTC),
        },
    )
    s.stub("freetier", "us-east-1").add_response(
        "get_free_tier_usage",
        {
            "freeTierUsages": [
                {
                    "service": "AWS Lambda",
                    "usageType": "Lambda-GB-Second",
                    "actualUsageAmount": 5.6,
                    "forecastedUsageAmount": 19.3,
                    "limit": 400000.0,
                    "unit": "Lambda-GB-Second",
                    "freeTierType": "Always Free",
                }
            ]
        },
    )
    s.stub("sts", "us-east-1").add_response(
        "get_caller_identity",
        {"UserId": "AIDATESTE", "Account": "000000000000", "Arn": "arn:aws:iam::0:user/x"},
    )
    if negar_budgets:
        s.stub("budgets", "us-east-1").add_client_error(
            "describe_budgets", "AccessDeniedException", "negado pelo guardrail"
        )
    else:
        s.stub("budgets", "us-east-1").add_response(
            "describe_budgets",
            {
                "Budgets": [
                    {
                        "BudgetName": "Cost Budget DataRetail",
                        "BudgetLimit": {"Amount": "10.0", "Unit": "USD"},
                        "TimeUnit": "MONTHLY",
                        "BudgetType": "COST",
                        "CalculatedSpend": {"ActualSpend": {"Amount": "6.73", "Unit": "USD"}},
                    }
                ]
            },
        )
    s.stub("rds", "us-east-2").add_response(
        "describe_db_instances",
        {
            "DBInstances": [
                {
                    "DBInstanceIdentifier": rc.RDS_ID,
                    "DBInstanceStatus": "available",
                    "DBInstanceClass": "db.t4g.micro",
                    "AllocatedStorage": 20,
                    "StorageType": "gp2",
                    "PubliclyAccessible": True,
                    "MultiAZ": False,
                    "DeletionProtection": True,
                }
            ]
        },
    )
    s.stub("rds", "us-east-2").add_response(
        "describe_events",
        {
            "Events": [
                {
                    "SourceIdentifier": rc.RDS_ID,
                    "Message": "DB instance stopped",
                    "Date": datetime(2026, 12, 8, 2, 3, tzinfo=UTC),
                },
                {
                    "SourceIdentifier": rc.RDS_ID,
                    "Message": "Backing up DB instance",
                    "Date": datetime(2026, 12, 8, 3, 0, tzinfo=UTC),
                },
            ]
        },
    )
    s.stub("ec2", "us-east-2").add_response(
        "describe_addresses",
        {
            "Addresses": [
                {
                    "PublicIp": "198.51.100.7",
                    "AllocationId": "eipalloc-1",
                    "AssociationId": "eipassoc-1",
                    "ServiceManaged": "rds",
                }
            ]
        },
    )
    s.stub("ec2", "us-east-2").add_response(
        "describe_vpc_endpoints",
        {
            "VpcEndpoints": [
                {
                    "VpcEndpointId": "vpce-gw",
                    "ServiceName": "com.amazonaws.us-east-2.s3",
                    "VpcEndpointType": "Gateway",
                    "State": "available",
                },
                {
                    "VpcEndpointId": "vpce-if",
                    "ServiceName": "com.amazonaws.us-east-2.secretsmanager",
                    "VpcEndpointType": "Interface",
                    "State": "available",
                    "SubnetIds": ["subnet-a", "subnet-b", "subnet-c"],
                },
            ]
        },
    )
    s.stub("ec2", "us-east-2").add_response("describe_nat_gateways", {"NatGateways": []})
    s.stub("logs", "us-east-2").add_response(
        "describe_log_groups",
        {
            "logGroups": [
                {"logGroupName": "/aws/lambda/lambda_extract_bronze", "storedBytes": 10},
                {
                    "logGroupName": "/aws/lambda/lambda_silver",
                    "retentionInDays": 14,
                    "storedBytes": 10,
                },
            ]
        },
    )
    if com_ce:
        ce = s.stub("ce", "us-east-1")
        ce.add_response(
            "get_cost_and_usage",
            _diario(),
            expected_params={
                "TimePeriod": {"Start": "2026-12-01", "End": "2026-12-09"},
                "Granularity": "DAILY",
                "Metrics": ["UnblendedCost"],
                "GroupBy": [
                    {"Type": "DIMENSION", "Key": "SERVICE"},
                    {"Type": "DIMENSION", "Key": "USAGE_TYPE"},
                ],
                "Filter": rc.SEM_CREDITOS,
            },
        )
        ce.add_response("get_cost_and_usage", _mensal())
        ce.add_response(
            "get_cost_forecast",
            {"Total": {"Amount": "30.5", "Unit": "USD"}, "ForecastResultsByTime": []},
        )
    return s


@pytest.fixture
def snapshot() -> dict:
    stubs = _stubs_completos()
    snap = rc.coletar(stubs, DATA, INICIO, hoje=DATA)
    stubs.verificar()
    return snap


def test_coleta_faz_tres_requisicoes_ao_cost_explorer(snapshot):
    assert snapshot["requisicoes_ce"] == rc.CHAMADAS_CE_POR_EXECUCAO
    assert snapshot["erros"] == {}
    assert snapshot["previsao_ce"]["valor"] == pytest.approx(30.5)


def test_snapshot_nao_guarda_id_da_conta_nem_ip(snapshot):
    texto = json.dumps(snapshot, default=str)
    assert "000000000000" not in texto
    assert "198.51.100.7" not in texto


def test_coleta_ignora_grupos_zerados(snapshot):
    assert all(ln["custo"] != 0 for ln in snapshot["custos_diarios"])


def test_calculo_totais_e_media(snapshot):
    m = rc.calcular(snapshot)
    # 04 a 08/12: 5 dias de RDS+disco+IPv4 (0,574) + endpoint 07 e 08 + CE em 08.
    assert m["total_bruto"] == pytest.approx(5 * 0.574 + 2 * 0.72 + 0.05)
    assert m["creditos_aplicados"] == pytest.approx(-6.73)
    assert m["liquido"] == pytest.approx(0.0)
    # Dias ativos a partir de 04 (primeiro custo); fechados 04 a 07 (08 pode estar incompleto).
    assert m["janela"] == ["2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07"]
    assert m["burn"] == pytest.approx((4 * 0.574 + 0.72) / 4)
    assert m["por_categoria"]["Interface Endpoint (hora)"]["por_hora"] is True
    assert m["projecao_mes_ce"] == pytest.approx(m["mtd"] + 30.5)


def test_cenarios_de_creditos_usam_o_mais_pessimista(snapshot):
    m = rc.calcular(snapshot)
    ritmos = {c["rotulo"]: c for c in m["cenarios"]}
    assert len(ritmos) == 3
    media = next(c for r, c in ritmos.items() if r.startswith("Média"))
    assert media["dias"] == pytest.approx(153.27 / m["burn"])
    assert media["antes"] is False
    # Tudo ligado 24 h (~US$ 39,5/mes) zera os creditos antes de 03/06/2027.
    assert m["cenario_resumo"]["rotulo"].startswith("Tudo ligado")
    assert m["zera_antes_de_expirar"] is True
    assert any("antes da expiração" in a for a in rc.anomalias(snapshot, m))


def test_custo_fixo_pelo_inventario(snapshot):
    fixo = rc.custo_fixo(snapshot["inventario"])
    esperado = 0.016 * 730 + 20 * 0.115 + 0.005 * 730 + 3 * 0.01 * 730
    assert fixo["total_mes"] == pytest.approx(esperado)


def test_recomendacoes_ordenadas_por_economia(snapshot):
    recs = rc.recomendacoes(snapshot, rc.calcular(snapshot))
    economias = [r["economia"] or 0 for r in recs]
    assert economias == sorted(economias, reverse=True)
    acoes = " ".join(r["acao"] for r in recs)
    assert "1 AZ" in acoes
    assert "Pausar o RDS" in acoes
    assert "lambda_extract_bronze" in acoes  # log group sem retencao
    assert "lambda_silver" not in acoes


def test_anomalias_detecta_orcamento_e_servico_novo(snapshot):
    alertas = rc.anomalias(snapshot, rc.calcular(snapshot))
    assert any("passa o orçamento" in a for a in alertas)
    assert any("Serviço novo" in a and "AWS Cost Explorer" in a for a in alertas)


def test_anomalia_de_pico_diario():
    snap = {
        "data_relatorio": "2026-12-10",
        "periodo": {"inicio": "2026-12-01", "fim_exclusivo": "2026-12-10"},
        "custos_diarios": [
            {"periodo": f"2026-12-0{d}", "servico": "S", "tipo_uso": "U", "custo": c}
            for d, c in [(1, 1), (2, 1), (3, 1), (4, 1), (5, 1), (6, 1), (7, 1), (8, 5), (9, 9)]
        ],
    }
    alertas = rc.anomalias(snap, rc.calcular(snap))
    assert any("Custo total de 08/12/2026" in a and "parcial" not in a for a in alertas)
    # D-1 pode estar incompleto, mas se ja passou do limiar o pico e real.
    assert any("Custo total de 09/12/2026" in a and "parcial" in a for a in alertas)


def test_render_e_deterministico_e_cobre_as_secoes(snapshot):
    texto = rc.render(snapshot)
    assert texto == rc.render(snapshot)
    for secao in (
        "## 1. Resumo executivo",
        "## 3. Custo por serviço",
        "## 5. Custo por dia",
        "## 6. Direcionadores de custo",
        "## 7. Free plan e nível gratuito",
        "## 8. Previsão",
        "## 11. Recomendações",
        "## Apêndice A",
    ):
        assert secao in texto
    assert "xychart-beta" in texto
    assert "08/12/2026 (parcial)" in texto
    assert "3 requisições" in texto
    assert rc.MARCA_DESTAQUES in texto


def test_render_compara_com_snapshot_anterior(snapshot):
    anterior = json.loads(json.dumps(snapshot))
    anterior["data_relatorio"] = "2026-12-08"
    anterior["plano"]["creditos_restantes"] = 155.0
    texto = rc.render(snapshot, anterior)
    assert "Relatório anterior: 08/12/2026" in texto
    assert "-US$ 1,73" in texto  # 153,27 - 155,00


def test_api_negada_vira_aviso_e_nao_interrompe():
    stubs = _stubs_completos(com_ce=False, negar_budgets=True)
    snap = rc.coletar(stubs, DATA, INICIO, hoje=DATA, usar_ce=False)
    assert "budgets.describe_budgets" in snap["erros"]
    assert snap["requisicoes_ce"] == 0
    texto = rc.render(snap)
    assert "indisponível (execução sem Cost Explorer)" in texto
    assert "AccessDeniedException" in texto


def test_cost_explorer_com_erro_conta_a_requisicao():
    stubs = _stubs_completos(com_ce=False)
    ce = stubs.stub("ce", "us-east-1")
    ce.add_client_error("get_cost_and_usage", "LimitExceededException", "x")
    ce.add_response("get_cost_and_usage", _mensal())
    ce.add_client_error("get_cost_forecast", "DataUnavailableException", "pouco historico")
    snap = rc.coletar(stubs, DATA, INICIO, hoje=DATA)
    assert snap["requisicoes_ce"] == 3
    assert snap["custos_diarios"] is None
    assert "ce.previsao_mes" in snap["erros"]


def test_paginacao_do_cost_explorer_conta_cada_pagina():
    pagina1 = _diario()
    pagina1["NextPageToken"] = "tok"
    stubs = Stubs()
    ce = stubs.stub("ce", "us-east-1")
    ce.add_response("get_cost_and_usage", pagina1)
    ce.add_response("get_cost_and_usage", _diario())
    chamada = rc.plano_ce(DATA, INICIO, DATA)[0]
    paginas, requisicoes = rc.chamar_ce(stubs("ce", "us-east-1"), chamada)
    assert requisicoes == 2 and len(paginas) == 2


def test_plano_sem_previsao_para_data_passada():
    nomes = [c["nome"] for c in rc.plano_ce(date(2026, 12, 5), INICIO, hoje=DATA)]
    assert nomes == ["diario_servico_tipo_uso", "mensal_tipo_registro"]


def test_dry_run_nao_chama_a_aws(capsys, monkeypatch):
    monkeypatch.setattr(rc, "coletar", lambda *a, **k: pytest.fail("nao deveria coletar"))
    assert rc.main(["--dry-run", "--date", "2026-12-09"]) == 0
    assert "Custo previsto" in capsys.readouterr().out


def test_de_snapshot_rerenderiza_sem_aws(snapshot, tmp_path, monkeypatch):
    monkeypatch.setattr(rc, "coletar", lambda *a, **k: pytest.fail("nao deveria coletar"))
    arquivo = tmp_path / "2026-12-09.json"
    arquivo.write_text(json.dumps(snapshot), encoding="utf-8")
    saida = tmp_path / "rel.md"
    rc.main(["--de-snapshot", str(arquivo), "--output", str(saida), "--dados-dir", str(tmp_path)])
    assert saida.read_text(encoding="utf-8") == rc.render(snapshot)


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        (1234.5, "US$ 1.234,50"),
        (0.004, "US$ 0,0040"),
        (-6.73, "-US$ 6,73"),
        (-0.00000004, "US$ 0,00"),
        (None, "indisponível"),
    ],
)
def test_formato_usd(valor, esperado):
    assert rc.usd(valor) == esperado


def test_numero_sem_notacao_cientifica():
    assert rc.num(1000000.0) == "1.000.000"
    assert rc.num(19.3078) == "19,31"
    assert rc.num(0.00040346) == "0,0004"


def test_categoria_separa_requisicoes_do_s3():
    nome, por_hora = rc.categoria("Amazon Simple Storage Service", "USE2-Requests-Tier1")
    assert nome.startswith("S3 requisições Tier 1") and por_hora is False
    assert rc.categoria("Amazon Virtual Private Cloud", "USE2-PublicIPv4:IdleAddress") == (
        "IPv4 público",
        True,
    )


def test_destaques_escritos_a_mao_sobrevivem_a_nova_geracao(snapshot):
    gerado = rc.render(snapshot)
    escrito = gerado.replace("_Sem destaques escritos para este dia._", "- Pico de LIST no S3.")
    novo = rc.preservar_destaques(rc.render(snapshot), escrito)
    assert "- Pico de LIST no S3." in novo
    assert novo.count("## 2. Período e método") == 1
    assert rc.preservar_destaques(gerado, gerado) == gerado


def test_apendice_traz_o_pedido_exato_do_cost_explorer(snapshot):
    texto = rc.render(snapshot)
    assert "aws ce get-cost-and-usage --region us-east-1 --cli-input-json" in texto
    assert '"Granularity": "DAILY"' in texto
