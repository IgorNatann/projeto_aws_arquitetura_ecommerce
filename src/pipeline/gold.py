"""Lambda Gold: Silver -> Gold, modelo dimensional (star schema) para o Athena.

Dimensoes: ``dim_cliente``, ``dim_produto`` e ``dim_tempo``.
Fatos: ``fato_pedidos`` (um pedido), ``fato_itens_pedido`` (um item) e
``fato_pagamentos`` (uma parcela).

A Gold e reconstruida inteira a partir da Silver a cada execucao: com o volume
atual (milhares de linhas) isso e mais simples e mais seguro que merge, e o
resultado e sempre consistente com a Silver. Cada tabela vira um unico Parquet em
``<tabela>/data.parquet``, no schema do contrato ``contracts/gold.json``.
"""

from __future__ import annotations

import os
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pandas as pd

from pipeline import contracts, metrics, s3io
from pipeline.lambda_extract_silver import silver

LAYER = "gold"
MESES = (
    "janeiro", "fevereiro", "marco", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)  # fmt: skip
DIAS_SEMANA = (
    "segunda-feira", "terca-feira", "quarta-feira", "quinta-feira",
    "sexta-feira", "sabado", "domingo",
)  # fmt: skip


def date_key(value: Any) -> int | None:
    if value is None or pd.isna(value):
        return None
    return value.year * 10000 + value.month * 100 + value.day


def _money(value: Any) -> Decimal:
    return Decimal(0) if value is None or pd.isna(value) else Decimal(str(value))


def _sum_by(frame: pd.DataFrame, key: str, column: str) -> dict[int, Decimal]:
    totals: dict[int, Decimal] = {}
    for k, v in zip(frame[key], frame[column], strict=True):
        totals[int(k)] = totals.get(int(k), Decimal(0)) + _money(v)
    return totals


def build_dim_cliente(clientes: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "id_cliente": clientes["id_cliente"],
            "nome": clientes["nome"],
            "tipo_pessoa": clientes["tipo_pessoa"],
            "uf": clientes["uf"],
            "cidade": clientes["cidade"],
            "data_cadastro": clientes["data_cadastro"],
            "ativo": clientes["ativo"],
            "possui_email": clientes["email"].notna(),
            "possui_documento": clientes["documento"].notna(),
        }
    )


def build_dim_produto(produtos: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "id_produto": produtos["id_produto"],
            "descricao": produtos["descricao"],
            "codigo_categoria": produtos["codigo_categoria"],
            "categoria": produtos["categoria"],
            "sku": produtos["sku"],
            "preco_atual": produtos["preco"],
            "custo_atual": produtos["custo"],
            "ativo": produtos["ativo"],
        }
    )


def build_dim_tempo(dates: list[Any]) -> pd.DataFrame:
    """Calendario continuo do primeiro ao ultimo dia (do ano) com fatos."""
    valid = [d for d in dates if d is not None and not pd.isna(d)]
    if not valid:
        return pd.DataFrame(columns=[c["name"] for c in _columns("dim_tempo")])
    start, end = date(min(valid).year, 1, 1), date(max(valid).year, 12, 31)
    days = [start + timedelta(days=n) for n in range((end - start).days + 1)]
    return pd.DataFrame(
        {
            "data_key": [date_key(d) for d in days],
            "data": days,
            "ano": [d.year for d in days],
            "trimestre": [(d.month - 1) // 3 + 1 for d in days],
            "mes": [d.month for d in days],
            "nome_mes": [MESES[d.month - 1] for d in days],
            "ano_mes": [f"{d:%Y-%m}" for d in days],
            "dia": [d.day for d in days],
            "dia_semana": [d.isoweekday() for d in days],
            "nome_dia_semana": [DIAS_SEMANA[d.isoweekday() - 1] for d in days],
            "fim_de_semana": [d.isoweekday() >= 6 for d in days],
        }
    )


def build_fato_pedidos(
    pedidos: pd.DataFrame, itens: pd.DataFrame, pagamentos: pd.DataFrame
) -> pd.DataFrame:
    valor_itens = _sum_by(itens, "id_pedido", "valor_total")
    qtd_itens = itens.groupby("id_pedido").size().to_dict() if not itens.empty else {}
    unidades = itens.groupby("id_pedido")["quantidade"].sum().to_dict() if not itens.empty else {}
    aprovados = (
        pagamentos.loc[pagamentos["status"] == "APROVADO"] if not pagamentos.empty else pagamentos
    )
    valor_pago = _sum_by(aprovados, "id_pedido", "valor") if not aprovados.empty else {}
    com_pagamento = set(pagamentos["id_pedido"].astype(int)) if not pagamentos.empty else set()
    ids = [int(p) for p in pedidos["id_pedido"]]
    return pd.DataFrame(
        {
            "id_pedido": ids,
            "id_cliente": pedidos["id_cliente"],
            "data_key": [date_key(d) for d in pedidos["data_pedido"]],
            "data_pedido": pedidos["data_pedido"],
            "status": pedidos["status"],
            "canal": pedidos["canal"],
            "forma_pagamento": pedidos["forma_pagamento"],
            "parcelas": pedidos["parcelas"],
            "qtd_itens": [int(qtd_itens.get(p, 0)) for p in ids],
            "qtd_unidades": [int(unidades.get(p, 0)) for p in ids],
            "valor_itens": [valor_itens.get(p, Decimal(0)) for p in ids],
            "valor_desconto": pedidos["valor_desconto"],
            "valor_frete": pedidos["valor_frete"],
            "valor_total": pedidos["valor_total"],
            "valor_pago": [valor_pago.get(p, Decimal(0)) for p in ids],
            "possui_pagamento": [p in com_pagamento for p in ids],
            "data_ambigua": pedidos["data_ambigua"],
        }
    )


def build_fato_itens(
    itens: pd.DataFrame, pedidos: pd.DataFrame, produtos: pd.DataFrame
) -> pd.DataFrame:
    pedido = pedidos.set_index("id_pedido")
    custo = {
        int(k): _money(v) for k, v in zip(produtos["id_produto"], produtos["custo"], strict=True)
    }
    # Itens cujo pedido nao chegou a Silver ficam de fora (fato sem dimensao).
    itens = itens.loc[itens["id_pedido"].isin(pedido.index)].reset_index(drop=True)
    custo_total = [
        Decimal(int(q)) * custo.get(int(p), Decimal(0))
        for q, p in zip(itens["quantidade"], itens["id_produto"], strict=True)
    ]
    margem = [
        _money(v) - _money(d) - c
        for v, d, c in zip(itens["valor_total"], itens["valor_desconto"], custo_total, strict=True)
    ]
    ped = pedido.loc[itens["id_pedido"]]
    return pd.DataFrame(
        {
            "id_item": itens["id_item"],
            "id_pedido": itens["id_pedido"],
            "id_produto": itens["id_produto"],
            "id_cliente": ped["id_cliente"].to_numpy(),
            "data_key": [date_key(d) for d in ped["data_pedido"]],
            "status_pedido": ped["status"].to_numpy(),
            "canal": ped["canal"].to_numpy(),
            "quantidade": itens["quantidade"],
            "valor_unitario": itens["valor_unitario"],
            "valor_total": itens["valor_total"],
            "valor_desconto": itens["valor_desconto"],
            "custo_total": custo_total,
            "margem_bruta": margem,
        }
    )


def build_fato_pagamentos(pagamentos: pd.DataFrame, pedidos: pd.DataFrame) -> pd.DataFrame:
    cliente = dict(zip(pedidos["id_pedido"].astype(int), pedidos["id_cliente"], strict=True))
    pagamentos = pagamentos.loc[pagamentos["id_pedido"].astype(int).isin(cliente)]
    return pd.DataFrame(
        {
            "id_pagamento": pagamentos["id_pagamento"],
            "id_pedido": pagamentos["id_pedido"],
            "id_cliente": [cliente[int(p)] for p in pagamentos["id_pedido"]],
            "data_key": [date_key(d) for d in pagamentos["data_pagamento"]],
            "forma_pagamento": pagamentos["forma_pagamento"],
            "status": pagamentos["status"],
            "parcela": pagamentos["parcela"],
            "valor": pagamentos["valor"],
        }
    ).reset_index(drop=True)


def _columns(table: str) -> list[dict]:
    return contracts.table_contract(LAYER, table)["columns"]


def _empty(layer: str, table: str) -> pd.DataFrame:
    return pd.DataFrame(
        columns=[c["name"] for c in contracts.table_contract(layer, table)["columns"]]
    )


def build(silver_frames: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    def get(name: str) -> pd.DataFrame:
        frame = silver_frames.get(name)
        return frame if frame is not None and not frame.empty else _empty("silver", name)

    clientes, produtos, pedidos = get("clientes"), get("produtos"), get("pedidos")
    itens, pagamentos = get("itens_pedido"), get("pagamentos")
    return {
        "dim_cliente": build_dim_cliente(clientes),
        "dim_produto": build_dim_produto(produtos),
        "dim_tempo": build_dim_tempo(
            list(pedidos["data_pedido"]) + list(pagamentos["data_pagamento"])
        ),
        "fato_pedidos": build_fato_pedidos(pedidos, itens, pagamentos),
        "fato_itens_pedido": build_fato_itens(itens, pedidos, produtos),
        "fato_pagamentos": build_fato_pagamentos(pagamentos, pedidos),
    }


def gold_key(table: str) -> str:
    return f"{table}/data.parquet"


def run(s3, silver_bucket: str, gold_bucket: str, run_id: str | None = None) -> dict[str, Any]:
    frames = {}
    for entity in silver.ENTITIES:
        key = silver.silver_key(entity.name)
        if s3io.exists(s3, silver_bucket, key):
            frames[entity.name] = s3io.read_parquet(s3, silver_bucket, key).to_pandas()
    tables = build(frames)
    written = {}
    for name, frame in tables.items():
        table = contracts.to_arrow(frame, LAYER, name)
        s3io.put_parquet(s3, gold_bucket, gold_key(name), table)
        written[name] = table.num_rows
        metrics.emit({"RowsWritten": table.num_rows}, {"Layer": LAYER, "Table": name})
    return {"run_id": run_id, "gold_bucket": gold_bucket, "tables": written}


def handler(event: dict | None = None, context: Any = None) -> dict[str, Any]:
    """Evento: a saida da Silver (usa ``run_id`` e ``silver_bucket``)."""
    event = event or {}
    result = run(
        s3io.client(),
        event.get("silver_bucket") or os.environ["SILVER_BUCKET"],
        os.environ["GOLD_BUCKET"],
        event.get("run_id"),
    )
    print(result)
    return result
