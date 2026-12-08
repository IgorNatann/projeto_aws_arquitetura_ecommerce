"""Silver dirigida por configuracao (lambda_extract_silver.silver), com S3 simulado pelo moto."""

from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime
from decimal import Decimal

import boto3
import pandas as pd
import pytest
from moto import mock_aws

from pipeline import s3io
from pipeline.lambda_extract_silver import silver
from pipeline.lambda_extract_silver.silver_config import TABLE_CONFIG

BUCKET = "lake-test"
T1 = datetime(2026, 12, 8, 10, 0, 0)
T2 = datetime(2026, 12, 9, 10, 0, 0)

CLIENTES = [
    # id 1: CPF valido; id 2: 'NULL' e DV invalido; id 3: CNPJ valido; id 4: tudo invalido
    ["1", "Ana", "Ana@Mail.com", "529.982.247-25", "F", "2024-01-15", "SP", "Sao Paulo", "1"],
    ["2", "Beto", "NULL", "000.111.222-33", "F", "15/03/2023", "rj", "Rio", "1"],
    ["3", "Loja", "loja@x.com", "11.222.333/0001-81", "J", "05-06-2023", "MG", "BH", "1"],
    ["4", "Ruim", "invalido", "123", "F", "2024-13-45", "ZZ", "X", "1"],
]
PRODUTOS = [
    ["1", "Notebook", "ELET", "eletronicos", "2500.00", "2000.00", "10", "S1", "2023-01-01", "1"],
    ["2", "Fone", "ELET", "Eletrônicos", "100.00", "50.00", "5", "S2", "2023-01-01", "1"],
    ["3", "TV", "ELET", "Eletrônicos", "-5.00", "10.00", "1", "S3", "2023-01-01", "1"],
]
PAGAMENTOS = [
    ["10", "100", "pix", "50.00", "03/04/2024", "APROVADO", "N1", "1"],  # data ambigua
    ["11", "101", "BOLETO", "30.00", "2024-05-02", "APROVADO", "N2", "2"],  # boleto parcelado
    ["12", "101", "Cartao Credito", "30.00", "", "RECUSADO", "N3", "1"],  # sem data
    ["13", "102", "dinheiro", "10.00", "2024-05-02", "APROVADO", "", "1"],  # fora do dominio
]
PEDIDOS = [
    ["100", "1", "03/04/2024", "50.00", "0.00", "5.00", "PAGO", "App Mobile", "Pix", "03/04/2024", "1"],  # noqa: E501
    ["101", "2", "2024-05-01", "60.00", "70.00", "0.00", "PAGO", "APP_MOBIL", "BOLETO", "2024-05-02", "2"],  # noqa: E501
    ["102", "3", "2023-01-01", "10.00", "0.00", "0.00", "PAGO", "website", "PIX", "2023-01-01", "1"],  # noqa: E501
    ["103", "1", "2024-06-10", "20.00", "0.00", "0.00", "PAGO", "website", "PIX", "", "1"],
    ["104", "99", "2024-06-11", "20.00", "0.00", "0.00", "CANCELADO", "website", "PIX", "", "1"],
]  # fmt: skip
ITENS = [
    ["1", "100", "1", "1", "45.00", "45.00", "0.00", "1"],
    ["2", "100", "", "0", "0.00", "0.00", "0.00", "2"],  # sem produto: removido
    ["3", "999", "2", "1", "10.00", "10.00", "0.00", "1"],  # pedido inexistente
    ["4", "101", "3", "0", "0.00", "0.00", "0.00", "1"],  # quantidade 0: removido
    ["5", "101", "77", "1", "60.00", "60.00", "0.00", "2"],  # produto inexistente
]
HEADERS = {table: list(cfg["rename_cols"]) for table, cfg in TABLE_CONFIG.items()}
HEADERS["erp_ov_item"] = ["id_item", *HEADERS["erp_ov_item"]]
FIXTURES = {
    "erp_hp_clie": CLIENTES,
    "erp_it_prod": PRODUTOS,
    "erp_fn_pgto": PAGAMENTOS,
    "erp_ov_cabe": PEDIDOS,
    "erp_ov_item": ITENS,
}


@pytest.fixture
def s3():
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-2")
        client.create_bucket(
            Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "us-east-2"}
        )
        yield client


def put_bronze(s3, table: str, when: datetime, rows: list[list[str]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(HEADERS[table])
    writer.writerows(rows)
    key = f"bronze/{table}/{table}_{when:%Y%m%d_%H%M%S}.csv"
    s3.put_object(Bucket=BUCKET, Key=key, Body=buffer.getvalue().encode("utf-8"))
    return key


def load_all(s3, when: datetime = T1) -> None:
    for table, rows in FIXTURES.items():
        put_bronze(s3, table, when, rows)


def silver_table(s3, name: str) -> pd.DataFrame:
    frame, _ = silver.read_silver(s3, f"{BUCKET}/silver", name)
    return frame


def keys(s3, prefix: str) -> list[str]:
    return sorted(s3io.list_keys(s3, BUCKET, prefix))


def quality_log(s3) -> pd.DataFrame:
    frames = [
        s3io.read_parquet(s3, BUCKET, k).to_pandas() for k in keys(s3, "silver/data_quality_log/")
    ]
    return pd.concat(frames, ignore_index=True)


# --- Ponta a ponta -----------------------------------------------------------------


def test_end_to_end_cleans_flags_and_logs(s3):
    load_all(s3)
    result = silver.run_silver(s3, BUCKET, now=T1)

    clientes = silver_table(s3, "clientes").set_index("id_cliente")
    assert clientes.loc[1, "email"] == "ana@mail.com"
    assert clientes.loc[1, "documento"] == "52998224725"
    assert not clientes.loc[1, "documento_dv_invalido"]
    assert pd.isna(clientes.loc[2, "email"])  # texto 'NULL'
    assert clientes.loc[2, "documento_dv_invalido"]  # formato ok, DV nao (EDA-011)
    assert clientes.loc[2, "data_cadastro"] == date(2023, 3, 15)
    assert clientes.loc[2, "uf"] == "RJ"
    assert clientes.loc[3, "data_cadastro"] == date(2023, 6, 5)  # DD-MM-AAAA
    assert pd.isna(clientes.loc[4, "documento"]) and pd.isna(clientes.loc[4, "uf"])
    assert pd.isna(clientes.loc[4, "data_cadastro"])

    produtos = silver_table(s3, "produtos").set_index("id_produto")
    assert set(produtos["categoria"]) == {"Eletrônicos"}  # grafia mais frequente (EDA-009)
    assert pd.isna(produtos.loc[3, "preco"])  # negativo: anulado, a linha fica
    assert produtos.loc[1, "preco"] == Decimal("2500.00")

    pagamentos = silver_table(s3, "pagamentos").set_index("id_pagamento")
    assert pagamentos.loc[10, "data_pagamento"] == date(2024, 3, 4)  # ambigua lida MM/DD
    assert pagamentos.loc[10, "data_ambigua"]
    assert pagamentos.loc[10, "forma_pagamento"] == "PIX"
    assert pagamentos.loc[11, "parcela_em_boleto"]
    assert pd.isna(pagamentos.loc[13, "forma_pagamento"])  # fora do dominio: nulo + log

    pedidos = silver_table(s3, "pedidos").set_index("id_pedido")
    assert pedidos.loc[100, "canal"] == "APP_MOBILE"
    assert pedidos.loc[101, "canal"] == "APP_MOBILE"  # APP_MOBIL (EDA-003)
    assert pedidos.loc[101, "desconto_maior_que_total"]
    assert pedidos.loc[101, "parcelas_em_boleto"]
    assert pedidos.loc[102, "pedido_antes_do_cadastro"]  # 2023-01-01 < 2023-06-05
    assert list(pedidos.index[pedidos["sem_pagamento"]]) == [103, 104]
    assert list(pedidos.index[pedidos["cliente_inexistente"]]) == [104]

    itens = silver_table(s3, "itens_pedido").set_index("id_item")
    assert sorted(itens.index) == [1, 3, 5]  # 2 e 4 removidos (EDA-004)
    assert itens.loc[3, "pedido_inexistente"]
    assert itens.loc[5, "produto_inexistente"]

    stats = result["tables"]
    assert stats["itens_pedido"]["rows_removed_fk"] == 1
    assert stats["itens_pedido"]["rows_removed_filter"] == 1
    assert stats["clientes"]["null_texts"] == 1
    assert stats["pedidos"]["ambiguous_dates"]["data_pedido"] == 1
    assert stats["clientes"]["date_parse_failures"]["data_cadastro"] == 1
    assert stats["pagamentos"]["fields_nullified"] == {"forma_pagamento": {"value_mapping": 1}}
    assert stats["pedidos"]["flags"]["sem_pagamento"] == 2

    log = quality_log(s3)
    removed = log[log["action_taken"] == "row_removed"]
    assert sorted(removed["validation_step"]) == ["drop_null_fk", "validity_filter"]
    row = json.loads(removed.iloc[0]["row_original"])
    assert "id_produto" in row and "cod_prod" not in row  # nomes Silver
    nullified = log[log["action_taken"] == "field_nullified"]
    assert {"email", "documento", "uf", "data_cadastro", "preco", "forma_pagamento"} <= set(
        nullified["field_name"]
    )
    assert set(log["source_s3_key"]).issubset(
        {f"bronze/{t}/{t}_20261208_100000.csv" for t in FIXTURES}
    )


def test_partitioned_layout_and_null_partition(s3):
    load_all(s3)
    silver.run_silver(s3, BUCKET, now=T1)
    pagamentos = keys(s3, "silver/pagamentos/")
    assert "silver/pagamentos/year=0/month=00/pagamentos_20261208_100000.parquet" in pagamentos
    assert "silver/pagamentos/year=2024/month=05/pagamentos_20261208_100000.parquet" in pagamentos
    assert keys(s3, "silver/clientes/") == ["silver/clientes/clientes_20261208_100000.parquet"]
    assert keys(s3, "silver/data_quality_log/table_name=itens_pedido/year=2026/month=12/")


# --- Incremental e idempotencia ----------------------------------------------------


def test_second_run_without_new_files_changes_nothing(s3):
    load_all(s3)
    silver.run_silver(s3, BUCKET, now=T1)
    before = keys(s3, "silver/")
    result = silver.run_silver(s3, BUCKET, now=T2)
    assert all(not t["files_read"] for t in result["tables"].values())
    assert keys(s3, "silver/") == before


def test_new_file_upserts_and_moves_row_between_partitions(s3):
    load_all(s3)
    silver.run_silver(s3, BUCKET, now=T1)
    changed = [r[:] for r in PEDIDOS if r[0] == "100"]
    changed[0][2], changed[0][6] = "2024-07-01", "DEVOLVIDO"
    put_bronze(s3, "erp_ov_cabe", T2, changed)

    result = silver.run_silver(s3, BUCKET, now=T2)

    assert result["tables"]["pedidos"]["files_read"] == [
        "bronze/erp_ov_cabe/erp_ov_cabe_20261209_100000.csv"
    ]
    pedidos = silver_table(s3, "pedidos")
    assert not pedidos["id_pedido"].duplicated().any()
    row = pedidos.set_index("id_pedido").loc[100]
    assert row["status"] == "DEVOLVIDO" and row["data_pedido"] == date(2024, 7, 1)
    assert not keys(s3, "silver/pedidos/year=2024/month=03/")  # particao antiga esvaziada
    assert keys(s3, "silver/pedidos/year=2024/month=07/")
    assert len(pedidos) == len(PEDIDOS)


def test_snapshot_uses_only_the_latest_file(s3):
    put_bronze(s3, "erp_hp_clie", T1, CLIENTES)
    put_bronze(s3, "erp_hp_clie", T2, CLIENTES[:1])
    result = silver.run_silver(s3, BUCKET, tables=["erp_hp_clie"], now=T2)
    assert result["tables"]["clientes"]["files_read"] == [
        "bronze/erp_hp_clie/erp_hp_clie_20261209_100000.csv"
    ]
    assert list(silver_table(s3, "clientes")["id_cliente"]) == [1]


def test_full_refresh_rebuilds_from_all_bronze(s3):
    load_all(s3)
    silver.run_silver(s3, BUCKET, now=T1)
    result = silver.run_silver(s3, BUCKET, full_refresh=True, now=T2)
    assert result["tables"]["pedidos"]["rows_silver"] == len(PEDIDOS)
    assert len(silver_table(s3, "pedidos")) == len(PEDIDOS)
    assert all(k.endswith("_20261209_100000.parquet") for k in keys(s3, "silver/pedidos/"))


def test_quality_log_failure_does_not_block_silver(s3, monkeypatch):
    load_all(s3)
    real_put = s3io.put_parquet

    def failing_put(client, location, key, table):
        if key.startswith(silver.LOG_TABLE):
            raise RuntimeError("falha simulada")
        return real_put(client, location, key, table)

    monkeypatch.setattr(s3io, "put_parquet", failing_put)
    result = silver.run_silver(s3, BUCKET, now=T1)
    assert result["tables"]["itens_pedido"]["dq_log_key"] == "erro: RuntimeError"
    assert len(silver_table(s3, "itens_pedido")) == 3


# --- Unidades do motor -------------------------------------------------------------


def frame(**cols):
    return pd.DataFrame(cols)


def test_evaluate_null_never_matches_and_all_combines():
    df = frame(a=[1, None, 3], b=["X", "X", "Y"])
    assert list(silver.evaluate(df, {"col": "a", "op": ">", "val": 0})) == [True, False, True]
    both = {"all": [{"col": "a", "op": ">", "val": 0}, {"col": "b", "op": "==", "val": "X"}]}
    assert list(silver.evaluate(df, both)) == [True, False, False]
    df2 = frame(d=[5, 1], t=[3, 3])
    assert list(silver.evaluate(df2, {"col": "d", "op": ">", "other_col": "t"})) == [True, False]


def test_new_files_respects_watermark_and_snapshot():
    files = ["t/t_20261201_000000.csv", "t/t_20261203_000000.csv", "t/t_20261202_000000.csv"]
    assert silver.new_files(files, "20261201_000000", snapshot=False) == [
        "t/t_20261202_000000.csv",
        "t/t_20261203_000000.csv",
    ]
    assert silver.new_files(files, None, snapshot=True) == ["t/t_20261203_000000.csv"]
    assert silver.new_files(["t/sem_data.csv"], None, snapshot=False) == []


@pytest.mark.parametrize(
    ("value", "expected"),
    [(date(2024, 3, 4), (2024, 3)), (None, (0, 0)), (datetime(2024, 1, 2, 3), (2024, 1))],
)
def test_partition_of(value, expected):
    assert silver.partition_of(value) == expected


@pytest.mark.parametrize(
    ("value", "type_name", "expected"),
    [("10", "int", 10), ("10.0", "int", 10), ("1.234", "decimal(12,2)", Decimal("1.23"))],
)
def test_cast(value, type_name, expected):
    assert silver._cast(value, type_name) == expected


@pytest.mark.parametrize(
    ("value", "type_name"), [("1.5", "int"), ("abc", "int"), ("x", "decimal(12,2)")]
)
def test_cast_rejects(value, type_name):
    with pytest.raises((ValueError, ArithmeticError)):
        silver._cast(value, type_name)


# --- Integracao: OLTP do Docker -> CSV (como a Lambda de extracao) -> Silver -------


@pytest.mark.integration
def test_real_oltp_snapshot_goes_through_silver(seeded_database, s3):
    import psycopg

    from conftest import conninfo

    with psycopg.connect(**conninfo(seeded_database)) as conn:
        for table, header in HEADERS.items():
            cur = conn.execute(f"SELECT * FROM rds_erp_ecommerce.{table} ORDER BY 1")  # noqa: S608
            assert [c.name for c in cur.description] == header, table
            rows = [["" if v is None else str(v) for v in row] for row in cur.fetchall()]
            put_bronze(s3, table, T1, rows)

    result = silver.run_silver(s3, BUCKET, now=T1)["tables"]

    for name, stats in result.items():
        frame = silver_table(s3, name)
        pk = TABLE_CONFIG[stats["files_read"][0].split("/")[1]]["pk_cols"]
        assert not frame.duplicated(pk).any(), name
        assert stats["unexpected_columns"] == [], name
    itens = result["itens_pedido"]
    assert itens["rows_removed_fk"] == 5  # os 5 itens sem produto do gerador (EDA-004)
    assert itens["rows_silver"] == itens["rows_bronze"] - 5
    assert result["pedidos"]["rows_silver"] == 500
    assert result["pedidos"]["flags"]["sem_pagamento"] > 0
    assert result["pedidos"]["date_parse_failures"]["data_pedido"] == 0
    assert result["clientes"]["rows_silver"] == 49
