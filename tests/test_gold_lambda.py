"""Lambda Gold (lambda_transform_gold): regras do transform e escrita ponta a ponta no S3.

A Silver de entrada e a mesma dos testes de test_silver (fixtures CLIENTES, PEDIDOS...),
gerada pela propria Lambda Silver: se a Silver mudar um nome, estes testes quebram.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from pipeline import contracts, s3io
from pipeline.lambda_extract_silver import silver
from pipeline.lambda_extract_silver.silver_config import TABLE_CONFIG
from pipeline.lambda_transform_gold import catalog, lambda_function, storage, transform
from test_silver import BUCKET, T1, T2, keys, load_all, s3  # noqa: F401

D = Decimal


def gold_table(s3, name: str) -> pd.DataFrame:  # noqa: F811
    frames = [
        s3io.read_parquet(s3, BUCKET, k).to_pandas()
        for k in keys(s3, f"gold/{name}/")
        if k.endswith(".parquet")
    ]
    return pd.concat(frames, ignore_index=True)


@pytest.fixture
def lake(s3):  # noqa: F811
    load_all(s3)
    silver.run_silver(s3, BUCKET, now=T1)
    return s3


# --- Regras puras ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("total", "weights", "expected"),
    [
        ("10.00", ["1", "1", "1"], ["3.33", "3.33", "3.34"]),  # sobra no ultimo
        ("5.00", ["45.00"], ["5.00"]),
        ("0.00", ["30", "70"], ["0.00", "0.00"]),
        (None, ["30", "70"], ["0.00", "0.00"]),  # nulo conta como zero
        ("7.00", ["0", "0"], ["0.00", "7.00"]),  # sem peso: tudo no ultimo
    ],
)
def test_allocate_always_sums_to_total(total, weights, expected):
    shares = transform.allocate(total, [D(w) for w in weights])
    assert shares == [D(e) for e in expected]
    assert sum(shares) == D(total or 0)


@pytest.mark.parametrize(
    ("year", "expected"),
    [(2024, date(2024, 3, 31)), (2025, date(2025, 4, 20)), (2026, date(2026, 4, 5))],
)
def test_easter(year, expected):
    assert transform.easter(year) == expected


def test_holidays_follow_the_law():
    assert transform.holidays(2024)[date(2024, 3, 29)] == "Sexta-feira Santa"
    assert date(2023, 11, 20) not in transform.holidays(2023)  # nacional so desde 2024
    assert date(2024, 11, 20) in transform.holidays(2024)
    assert len(transform.holidays(2025)) == 10


def test_dim_date():
    dim = transform.build_dim_date(2024, 2025).set_index("date_key")
    assert len(dim) == 366 + 365 + 1  # mais o membro desconhecido
    natal = dim.loc[20241225]
    assert natal["is_holiday"] and natal["holiday_name"] == "Natal"
    assert natal["day_name"] == "Quarta-feira" and not natal["is_business_day"]
    sabado = dim.loc[20240106]
    assert sabado["is_weekend"] and not sabado["is_business_day"] and not sabado["is_holiday"]
    assert dim.loc[20240304, ["quarter", "month_name", "week_of_year"]].tolist() == [1, "Março", 10]
    assert dim.loc[-1, "month_name"] == "Desconhecido"
    with pytest.raises(ValueError, match="maior"):
        transform.build_dim_date(2026, 2025)


def test_domain_keys_follow_the_silver_domains():
    """As chaves sao a posicao no dominio da Silver: valor novo la exige valor novo aqui."""
    dominios = TABLE_CONFIG["erp_ov_cabe"]["value_mappings"]
    assert list(transform.CANAIS) == dominios["canal"]["allowed"]
    assert list(transform.FORMAS_PAGAMENTO) == dominios["forma_pagamento"]["allowed"]


def test_value_outside_the_domain_breaks_the_contract():
    pedidos = pd.DataFrame({"canal": ["WEBSITE", "LOJA_FISICA"]})
    with pytest.raises(ValueError, match="LOJA_FISICA"):
        transform.build_dim_canal(pedidos)


def test_unknown_table_fails_with_the_options():
    with pytest.raises(ValueError, match="dim_customer"):
        catalog.get("dim_cliente")
    with pytest.raises(ValueError, match="ausente"):
        catalog.get(None)


def test_catalog_matches_the_contract():
    assert set(catalog.TABLES) == set(contracts.load("gold")["tables"])
    assert {n for n, t in catalog.TABLES.items() if t.partitioned} == {
        "fact_sales",
        "fact_inventory",
    }
    assert {n for n, t in catalog.TABLES.items() if t.mode == "append"} == {"fact_inventory"}
    silver_tables = set(contracts.load("silver")["tables"])
    for spec in catalog.TABLES.values():
        assert set(spec.sources) <= silver_tables


# --- Ponta a ponta no S3 ---------------------------------------------------------------


def test_dimensions_from_silver(lake):
    for table in ("dim_customer", "dim_product", "dim_canal", "dim_pagamento"):
        lambda_function.run_gold(lake, BUCKET, {"table": table}, now=T1)

    clientes = gold_table(lake, "dim_customer").set_index("customer_key")
    assert sorted(clientes.index) == [-1, 1, 2, 3, 4]
    assert clientes.loc[1, "possui_email"] and not clientes.loc[2, "possui_email"]
    assert clientes.loc[2, "documento_dv_invalido"]
    assert "email" not in clientes and "documento" not in clientes  # dado pessoal fica na Silver

    produtos = gold_table(lake, "dim_product").set_index("product_key")
    assert produtos.loc[1, "preco_atual"] == D("2500.00")
    assert "estoque" not in produtos  # estoque e historico: fact_inventory

    canais = gold_table(lake, "dim_canal")
    assert canais.values.tolist() == [
        [-1, "DESCONHECIDO", "Desconhecido"],
        [1, "WEBSITE", "Site"],
        [2, "APP_MOBILE", "Aplicativo"],
    ]
    pagamentos = gold_table(lake, "dim_pagamento").set_index("forma_pagamento")
    assert pagamentos.loc["BOLETO", "pagamento_key"] == 1
    assert pagamentos.loc["PIX", "pagamento_key"] == 4
    assert pagamentos["parcelavel"].isna().sum() == 1  # so o desconhecido


def test_fact_sales(lake):
    result = lambda_function.run_gold(lake, BUCKET, {"table": "fact_sales"}, now=T1)

    assert result["rows_written"] == 2
    assert result["partitions"] == ["year=2024/month=03", "year=2024/month=05"]
    assert result["sources"] == ["itens_pedido", "pedidos"]
    vendas = gold_table(lake, "fact_sales").set_index("sale_key")
    # item 3 (pedido inexistente) nao entra: sem pedido nao ha status PAGO
    assert sorted(vendas.index) == [1, 5]

    item = vendas.loc[1]  # pedido 100: 45,00 + frete 5,00 = total 50,00
    assert item["date_key"] == 20240304  # data de pagamento ambigua lida MM/DD
    assert (item["canal_key"], item["pagamento_key"], item["customer_key"]) == (2, 4, 1)
    assert item["frete_rateado"] == D("5.00") and item["receita_liquida"] == D("45.00")
    assert not item["calculo_inconsistente"] and item["data_ambigua"]

    orfao = vendas.loc[5]  # pedido 101: produto 77 inexistente, desconto 70 > total 60
    assert orfao["product_key"] == -1
    assert orfao["desconto_rateado"] == D("70.00")
    assert orfao["receita_liquida"] == D("-10.00")
    assert orfao["calculo_inconsistente"]


def test_fact_sales_allocates_freight_and_discount_by_items():
    itens = pd.DataFrame(
        {
            "id_item": [1, 2, 3],
            "id_pedido": [7, 7, 7],
            "id_produto": [1, 2, 3],
            "quantidade": [1, 1, 1],
            "valor_unitario": [D("10.00")] * 3,
            "valor_total": [D("10.00")] * 3,
            "valor_desconto": [D("0.00")] * 3,
            "sequencia": [1, 2, 3],
            "produto_inexistente": [False] * 3,
        }
    )
    pedidos = pd.DataFrame(
        {
            "id_pedido": [7],
            "id_cliente": [1],
            "data_pedido": [date(2024, 1, 1)],
            "data_pagamento": [None],  # sem pagamento: usa a data do pedido
            "valor_total": [D("29.00")],
            "valor_desconto": [D("1.00")],
            "valor_frete": [D("0.00")],
            "status": ["PAGO"],
            "canal": [None],
            "forma_pagamento": ["PIX"],
            "parcelas": [1],
            "cliente_inexistente": [False],
            "sem_pagamento": [True],
            "data_ambigua": [False],
        }
    )
    vendas = transform.build_fact_sales(itens, pedidos)
    assert vendas["desconto_rateado"].tolist() == [D("0.33"), D("0.33"), D("0.34")]
    assert sum(vendas["receita_liquida"]) == D("29.00")  # fecha com o pedido
    assert vendas["date_key"].unique().tolist() == [20240101]
    assert vendas["canal_key"].unique().tolist() == [-1]
    assert not vendas["calculo_inconsistente"].any()


def test_replace_writes_new_before_deleting_old(lake):
    first = lambda_function.run_gold(lake, BUCKET, {"table": "dim_customer"}, now=T1)
    second = lambda_function.run_gold(lake, BUCKET, {"table": "dim_customer"}, now=T2)
    assert second["deleted_keys"] == first["s3_keys"]
    assert keys(lake, "gold/dim_customer/") == second["s3_keys"]


def test_fact_inventory_appends_one_snapshot_per_day(lake):
    first = lambda_function.run_gold(lake, BUCKET, {"table": "fact_inventory"}, now=T1)
    again = lambda_function.run_gold(lake, BUCKET, {"table": "fact_inventory"}, now=T1)
    assert again["s3_keys"] == first["s3_keys"]  # mesmo dia: substitui, nao duplica
    assert first["deleted_keys"] == [] and first["mode"] == "append"
    assert first["s3_keys"] == [
        "gold/fact_inventory/year=2026/month=12/fact_inventory_20261208.parquet"
    ]

    # nova extracao no Bronze, novo snapshot: o anterior continua la
    load_all(lake, T2)
    silver.run_silver(lake, BUCKET, now=T2)
    lambda_function.run_gold(lake, BUCKET, {"table": "fact_inventory"}, now=T2)
    estoque = gold_table(lake, "fact_inventory")
    assert sorted(estoque["date_key"].unique()) == [20261208, 20261209]
    dia = estoque[estoque["date_key"] == 20261208].set_index("product_key")
    assert dia.loc[1, "valor_estoque"] == D("20000.00")  # 10 x 2.000,00
    assert dia.loc[1, "inventory_key"] == 20261208_000001
    assert pd.isna(dia.loc[3, "preco_unitario"])  # preco negativo anulado na Silver


def test_dim_date_from_event_and_handler(lake, monkeypatch):
    monkeypatch.setenv("S3_BUCKET", BUCKET)
    monkeypatch.setattr(s3io, "client", lambda: lake)
    result = lambda_function.handler({"table": "dim_date", "start_year": 2024, "end_year": 2024})
    assert result["rows_written"] == 367
    assert result["sources"] == [] and result["partitions"] == []
    (key,) = result["s3_keys"]
    assert key.startswith("gold/dim_date/dim_date_") and key.endswith(".parquet")


def test_written_parquet_follows_the_contract(lake):
    for table in catalog.TABLES:
        lambda_function.run_gold(lake, BUCKET, {"table": table, "end_year": 2021}, now=T1)
        key = keys(lake, f"gold/{table}/")[0]
        schema = s3io.read_parquet(lake, BUCKET, key).schema
        assert schema.equals(contracts.arrow_schema("gold", table)), table
        if catalog.TABLES[table].partitioned:  # year/month so no caminho
            assert "/year=" in key and not set(storage.PARTITION_COLS) & set(schema.names)


def test_empty_silver_fails_without_touching_the_gold(s3):  # noqa: F811
    with pytest.raises(RuntimeError, match="Silver vazia"):
        lambda_function.run_gold(s3, BUCKET, {"table": "fact_sales"}, now=T1)
    assert keys(s3, "gold/") == []
