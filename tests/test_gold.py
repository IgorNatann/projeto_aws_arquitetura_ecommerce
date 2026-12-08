# ruff: noqa: E402
"""Testes da Gold antiga (desenho com Terraform), suspensos ate o porte da Gold para o SAM (#10).

Eles dependiam da Silver antiga (Parquet no Bronze, quarentena), substituida pela Silver
dirigida por configuracao (ADR 0011). Ficam como referencia para o porte.
"""

import pytest

pytest.skip("Gold antiga: depende da Silver antiga; porte em #10", allow_module_level=True)

from datetime import date
from decimal import Decimal
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from pipeline import bronze, contracts, db, extractor, gold, s3io, silver
from test_silver import BRONZE, RAW, SILVER, T1, bronze_rows, write_bronze

GOLD = "gold-test"
OLTP_SQL = Path(__file__).resolve().parent.parent / "sql" / "oltp"


@pytest.fixture
def s3():
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-2")
        for bucket in (RAW, BRONZE, SILVER, GOLD):
            client.create_bucket(
                Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": "us-east-2"}
            )
        yield client


def read_gold(s3, table):
    return s3io.read_parquet(s3, GOLD, gold.gold_key(table)).to_pandas()


def test_date_key():
    assert gold.date_key(date(2024, 3, 4)) == 20240304
    assert gold.date_key(None) is None


def test_dim_tempo_covers_whole_years():
    dim = gold.build_dim_tempo([date(2023, 6, 1), date(2024, 2, 29), None])
    assert len(dim) == 365 + 366
    leap = dim.set_index("data_key").loc[20240229]
    assert leap["trimestre"] == 1
    assert leap["nome_dia_semana"] == "quinta-feira"
    assert bool(leap["fim_de_semana"]) is False


def test_builds_the_star_schema(s3):
    silver.run(
        s3, BRONZE, SILVER, write_bronze(s3, bronze_rows(), "run-1", T1), max_quarantine_ratio=1
    )

    result = gold.run(s3, SILVER, GOLD, "run-1")

    assert result["tables"]["fato_pedidos"] == 2
    pedidos = read_gold(s3, "fato_pedidos").set_index("id_pedido")
    assert pedidos.loc[10, "qtd_itens"] == 2  # o item sem produto ficou na quarentena
    assert pedidos.loc[10, "qtd_unidades"] == 3
    assert pedidos.loc[10, "valor_itens"] == Decimal("25.00")
    assert pedidos.loc[10, "valor_pago"] == Decimal("25.00")
    assert pedidos.loc[10, "data_key"] == 20240304
    assert bool(pedidos.loc[11, "possui_pagamento"]) is False

    itens = read_gold(s3, "fato_itens_pedido").set_index("id_item")
    assert itens.loc[100, "custo_total"] == Decimal("12.00")  # 2 x custo 6.00
    assert itens.loc[100, "margem_bruta"] == Decimal("8.00")
    assert itens.loc[100, "id_cliente"] == 1

    pagamentos = read_gold(s3, "fato_pagamentos")
    assert set(pagamentos["id_cliente"]) == {1}

    for table in result["tables"]:
        stored = s3io.read_parquet(s3, GOLD, gold.gold_key(table))
        assert stored.schema.equals(contracts.arrow_schema("gold", table))


@pytest.mark.integration
def test_end_to_end_star_schema_is_consistent(seeded_database, s3):
    conn = db.connect(db.settings_from_env(seeded_database))
    try:
        landed = extractor.run(conn, s3, RAW, "run-1", T1)
    finally:
        conn.close()
    manifest = bronze.run(s3, RAW, BRONZE, landed)
    silver.run(s3, BRONZE, SILVER, manifest)
    gold.run(s3, SILVER, GOLD, "run-1")

    pedidos = read_gold(s3, "fato_pedidos")
    itens = read_gold(s3, "fato_itens_pedido")
    tempo = read_gold(s3, "dim_tempo")
    clientes = read_gold(s3, "dim_cliente")
    produtos = read_gold(s3, "dim_produto")

    assert len(pedidos) == 500
    assert len(tempo) == 731  # 2023 e 2024 completos
    assert set(pedidos["data_key"]) <= set(tempo["data_key"])
    assert set(pedidos["id_cliente"]) <= set(clientes["id_cliente"])
    assert set(itens["id_produto"]) <= set(produtos["id_produto"])
    # A soma dos itens por pedido bate com o fato de pedidos.
    assert sum(itens["valor_total"]) == sum(pedidos["valor_itens"])
    # No gerador, total = itens - desconto + frete (sem os itens de quarentena, que valem 0).
    for row in pedidos.itertuples():
        assert row.valor_total == row.valor_itens - row.valor_desconto + row.valor_frete
