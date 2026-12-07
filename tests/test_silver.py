# Tabelas de dados de teste alinhadas por legibilidade.
# ruff: noqa: C408, E501
import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import boto3
import pandas as pd
import pyarrow as pa
import pytest
from moto import mock_aws

from pipeline import bronze, contracts, db, extractor, oltp_loader, s3io, silver

RAW, BRONZE, SILVER = "raw-test", "bronze-test", "silver-test"
T1 = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)
T2 = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
OLTP_SQL = Path(__file__).resolve().parent.parent / "sql" / "oltp"


def D(value):
    return Decimal(value)


def bronze_rows():
    """Uma amostra pequena com cada tipo de sujeira do OLTP."""
    return {
        "erp_hp_clie": [
            dict(cod_clie=1, nm_clie=" Ana ", ds_email="Ana@Email.com", nr_cpfcnpj="123.456.789-00",
                 tp_pessoa="F", dt_cad="15/04/2023", cd_uf="sp", nm_cidade="São Paulo", st_ativo=1),
            dict(cod_clie=2, nm_clie="Loja X", ds_email="NULL", nr_cpfcnpj="NULL",
                 tp_pessoa="J", dt_cad="2023-01-10", cd_uf="RJ", nm_cidade="Rio", st_ativo=0),
        ],
        "erp_it_prod": [
            dict(cod_prod=1, ds_prod="TV", cd_categ="ELET", ds_categ="Eletrônicos", vl_preco=D("10.00"),
                 vl_custo=D("6.00"), qt_estq=5, cd_sku="S1", dt_cad="2023-01-01", st_ativo=1),
            dict(cod_prod=2, ds_prod="Radio", cd_categ="ELET", ds_categ="eletronicos", vl_preco=D("5.00"),
                 vl_custo=D("2.00"), qt_estq=1, cd_sku="S2", dt_cad="2023-01-01", st_ativo=1),
            dict(cod_prod=3, ds_prod="Fone", cd_categ="ELET", ds_categ="Eletrônicos", vl_preco=D("1.00"),
                 vl_custo=D("0.50"), qt_estq=1, cd_sku="S3", dt_cad="2023-01-01", st_ativo=1),
        ],
        "erp_ov_cabe": [
            dict(nr_ov=10, cod_clie=1, dt_ov="03/04/2024", vl_tot=D("25.00"), vl_desc=D("0.00"),
                 vl_frete=D("0.00"), cd_status="PAGO", cd_canal="App Mobile", cd_pgto="Cartao Credito",
                 dt_pgto="03/04/2024", nr_parcelas=2),
            dict(nr_ov=11, cod_clie=2, dt_ov="2024-05-20", vl_tot=D("10.00"), vl_desc=D("0.00"),
                 vl_frete=D("0.00"), cd_status="PENDENTE", cd_canal="website", cd_pgto="pix",
                 dt_pgto=None, nr_parcelas=1),
        ],
        "erp_ov_item": [
            dict(id_item=100, nr_ov=10, cod_prod=1, qt_item=2, vl_unit=D("10.00"), vl_tot_item=D("20.00"),
                 vl_desc_item=D("0.00"), nr_seq=1),
            dict(id_item=101, nr_ov=10, cod_prod=2, qt_item=1, vl_unit=D("5.00"), vl_tot_item=D("5.00"),
                 vl_desc_item=D("0.00"), nr_seq=2),
            dict(id_item=102, nr_ov=10, cod_prod=None, qt_item=0, vl_unit=D("0.00"), vl_tot_item=D("0.00"),
                 vl_desc_item=D("0.00"), nr_seq=99),
        ],
        "erp_fn_pgto": [
            dict(id_pgto=1000, nr_ov=10, cd_pgto="CARTAO_CREDITO", vl_pgto=D("12.50"), dt_pgto="03/04/2024",
                 cd_status_pgto="APROVADO", cd_nsu="N1", nr_parcela=1),
            dict(id_pgto=1001, nr_ov=10, cd_pgto="CARTAO_CREDITO", vl_pgto=D("12.50"), dt_pgto="03/04/2024",
                 cd_status_pgto="APROVADO", cd_nsu="N1", nr_parcela=2),
        ],
    }  # fmt: skip


def write_bronze(s3, rows, run_id, when):
    manifest = {"run_id": run_id, "bronze_bucket": BRONZE, "tables": {}}
    for table, records in rows.items():
        frame = pd.DataFrame(records)
        frame["_run_id"] = run_id
        frame["_ingested_at"] = pd.Timestamp(when)
        key = extractor.bronze_key(table, f"{when:%Y-%m-%d}", run_id)
        s3io.put_parquet(s3, BRONZE, key, pa.Table.from_pandas(frame, preserve_index=False))
        manifest["tables"][table] = {"key": key, "rows": len(records)}
    return manifest


def read_silver(s3, entity):
    return s3io.read_parquet(s3, SILVER, silver.silver_key(entity)).to_pandas()


@pytest.fixture
def s3():
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-2")
        for bucket in (RAW, BRONZE, SILVER):
            client.create_bucket(
                Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": "us-east-2"}
            )
        yield client


def test_cleans_types_and_quarantines(s3):
    manifest = write_bronze(s3, bronze_rows(), "run-1", T1)

    result = silver.run(s3, BRONZE, SILVER, manifest, max_quarantine_ratio=0.5)

    clientes = read_silver(s3, "clientes").set_index("id_cliente")
    assert clientes.loc[1, "email"] == "ana@email.com"
    assert clientes.loc[1, "data_cadastro"] == date(2023, 4, 15)
    assert clientes.loc[1, "uf"] == "SP"
    assert pd.isna(clientes.loc[2, "email"])
    assert pd.isna(clientes.loc[2, "documento"])
    assert clientes.loc[2, "tipo_pessoa"] == "PJ"

    produtos = read_silver(s3, "produtos")
    assert set(produtos["categoria"]) == {"Eletrônicos"}

    pedidos = read_silver(s3, "pedidos").set_index("id_pedido")
    assert pedidos.loc[10, "canal"] == "APP_MOBILE"
    assert pedidos.loc[10, "forma_pagamento"] == "CARTAO_CREDITO"
    assert pedidos.loc[10, "data_pedido"] == date(2024, 3, 4)
    assert bool(pedidos.loc[10, "data_ambigua"]) is True
    assert pedidos.loc[10, "valor_total"] == D("25.00")

    itens = read_silver(s3, "itens_pedido")
    assert sorted(itens["id_item"]) == [100, 101]
    quarantine = s3io.read_parquet(
        s3, SILVER, "_quarantine/itens_pedido/run_id=run-1/data.parquet"
    ).to_pandas()
    assert quarantine["_dq_motivo"].tolist() == ["produto_nulo;quantidade_invalida"]

    assert result["entities"]["itens_pedido"]["rows_quarantined"] == 1
    assert result["entities"]["clientes"]["checks"]["email_nulo_ou_invalido"] == 1
    assert result["entities"]["produtos"]["checks"]["categoria_padronizada"] == 1
    assert result["cross_checks"] == {
        "pedidos_sem_pagamento": 1,
        "pagamento_divergente_do_total": 0,
    }
    assert result["dq_status"] == "PASS"


def test_silver_files_follow_the_contract(s3):
    silver.run(s3, BRONZE, SILVER, write_bronze(s3, bronze_rows(), "run-1", T1))
    for entity in silver.ENTITIES:
        table = s3io.read_parquet(s3, SILVER, silver.silver_key(entity.name))
        assert table.schema.equals(contracts.arrow_schema("silver", entity.name))


def test_dq_fails_above_the_quarantine_threshold(s3):
    result = silver.run(
        s3, BRONZE, SILVER, write_bronze(s3, bronze_rows(), "run-1", T1), max_quarantine_ratio=0.1
    )
    assert result["dq_status"] == "FAIL"  # 1 de 3 itens em quarentena
    report = json.loads(s3.get_object(Bucket=SILVER, Key=result["report_key"])["Body"].read())
    assert report["dq_status"] == "FAIL"


def test_incremental_runs_upsert_facts_and_replace_snapshots(s3):
    silver.run(s3, BRONZE, SILVER, write_bronze(s3, bronze_rows(), "run-1", T1))

    second = {
        "erp_hp_clie": bronze_rows()["erp_hp_clie"][:1],  # snapshot sem o cliente 2
        "erp_it_prod": bronze_rows()["erp_it_prod"],
        "erp_ov_cabe": [
            {**bronze_rows()["erp_ov_cabe"][0], "nr_ov": 12, "dt_ov": "2024-06-01"},
        ],
        "erp_ov_item": [],
        "erp_fn_pgto": [],
    }
    manifest = write_bronze(s3, {k: v for k, v in second.items() if v}, "run-2", T2)
    silver.run(s3, BRONZE, SILVER, manifest)

    assert sorted(read_silver(s3, "clientes")["id_cliente"]) == [1]
    pedidos = read_silver(s3, "pedidos")
    assert sorted(pedidos["id_pedido"]) == [10, 11, 12]  # 11 e de um cliente que saiu do snapshot,
    assert sorted(read_silver(s3, "itens_pedido")["id_item"]) == [
        100,
        101,
    ]  # mas ja estava na Silver


def test_reprocessing_the_same_bronze_is_idempotent(s3):
    manifest = write_bronze(s3, bronze_rows(), "run-1", T1)
    silver.run(s3, BRONZE, SILVER, manifest)
    silver.run(s3, BRONZE, SILVER, manifest)
    assert len(read_silver(s3, "pedidos")) == 2
    assert len(read_silver(s3, "pagamentos")) == 2


def test_full_refresh_rebuilds_from_all_bronze(s3):
    write_bronze(s3, bronze_rows(), "run-1", T1)
    result = silver.run(s3, BRONZE, SILVER, {"run_id": "rebuild"}, full_refresh=True)
    assert result["entities"]["pedidos"]["rows_total"] == 2


@pytest.mark.integration
def test_end_to_end_from_the_real_oltp(scratch_database, s3):
    conn = db.connect(db.settings_from_env(scratch_database))
    try:
        oltp_loader.load(conn, oltp_loader.discover_scripts(OLTP_SQL), [])
        landed = extractor.run(conn, s3, RAW, "run-1", T1)
    finally:
        conn.close()

    manifest = bronze.run(s3, RAW, BRONZE, landed)
    result = silver.run(s3, BRONZE, SILVER, manifest)

    entities = result["entities"]
    assert result["dq_status"] == "PASS"
    assert entities["clientes"]["rows_total"] == 49
    assert entities["produtos"]["rows_total"] == 30
    assert entities["pedidos"]["rows_total"] == 500
    assert entities["itens_pedido"]["rows_quarantined"] == 5  # os 5 itens sem produto
    assert entities["clientes"]["checks"]["email_nulo_ou_invalido"] >= 1
    assert read_silver(s3, "produtos")["categoria"].nunique() == 7
    assert set(read_silver(s3, "pedidos")["canal"]) == {"WEBSITE", "APP_MOBILE"}
    assert set(read_silver(s3, "pagamentos")["forma_pagamento"]) <= set(
        silver.cleaning.FORMAS_PAGAMENTO.values()
    )
    assert result["cross_checks"]["pedidos_sem_pagamento"] > 0
