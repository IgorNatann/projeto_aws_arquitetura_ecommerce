"""Construcao das tabelas Gold a partir da Silver: so pandas, nenhum import da AWS.

Cada ``build_*`` recebe DataFrames da Silver (nomes do contrato ``silver.json``) e
devolve um DataFrame com as colunas do contrato ``gold.json``. As tabelas
particionadas trazem tambem ``year`` e ``month``, que viram o caminho no S3.

Regras de negocio (detalhe em ``docs/gold_model.md``):
- toda dimensao tem o membro desconhecido ``-1``, que recebe o fato com referencia
  ausente; assim o fato nao perde linha e a receita fecha com a Silver;
- ``fact_sales`` so tem itens de pedidos ``PAGO``; o desconto e o frete do pedido
  sao rateados pela soma dos itens, com a sobra de arredondamento no ultimo item;
- a Gold nao corrige a Silver: so le, cruza e calcula.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import pandas as pd

UNKNOWN_KEY = -1
CENT = Decimal("0.01")
TOLERANCE = Decimal("0.01")

# Dominios da Silver (silver_config): a chave e a posicao, comecando em 1. Valor novo
# entra no FIM, para as chaves existentes nao mudarem (o teste confere com a Silver).
CANAIS: dict[str, str] = {"WEBSITE": "Site", "APP_MOBILE": "Aplicativo"}
FORMAS_PAGAMENTO: dict[str, str] = {
    "BOLETO": "Boleto",
    "CARTAO_CREDITO": "Cartão de crédito",
    "CARTAO_DEBITO": "Cartão de débito",
    "PIX": "Pix",
}
PARCELAVEIS = {"CARTAO_CREDITO"}

MONTH_NAMES = (
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
)  # fmt: skip
DAY_NAMES = (
    "Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira",
    "Sexta-feira", "Sábado", "Domingo",
)  # fmt: skip
FIXED_HOLIDAYS = {
    (1, 1): "Confraternização Universal",
    (4, 21): "Tiradentes",
    (5, 1): "Dia do Trabalho",
    (9, 7): "Independência do Brasil",
    (10, 12): "Nossa Senhora Aparecida",
    (11, 2): "Finados",
    (11, 15): "Proclamação da República",
    (11, 20): "Dia da Consciência Negra",  # nacional a partir de 2024 (Lei 14.759/2023)
    (12, 25): "Natal",
}
CONSCIENCIA_NEGRA_DESDE = 2024


# --- Auxiliares ----------------------------------------------------------------------


def _missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _money(value: Any) -> Decimal:
    """Valor monetario exato; nulo conta como zero nas contas de rateio."""
    return Decimal(0) if _missing(value) else Decimal(str(value))


def _as_date(value: Any) -> date | None:
    if _missing(value):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return pd.Timestamp(value).date()


def date_key(value: Any) -> int:
    """``AAAAMMDD``; data ausente vira o membro desconhecido."""
    day = _as_date(value)
    return UNKNOWN_KEY if day is None else day.year * 10000 + day.month * 100 + day.day


def _domain_key(value: Any, domain: dict[str, str], column: str) -> int:
    if _missing(value):
        return UNKNOWN_KEY
    if value not in domain:
        # A Silver anula o que esta fora do dominio: chegar aqui e quebra de contrato.
        raise ValueError(f"{column}={value!r} fora do dominio {list(domain)}")
    return list(domain).index(value) + 1


def _key_or_unknown(value: Any, orphan: Any) -> int:
    return UNKNOWN_KEY if _missing(value) or bool(orphan) else int(value)


# --- dim_date ------------------------------------------------------------------------


def easter(year: int) -> date:
    """Domingo de Pascoa (algoritmo de Meeus/Jones/Butcher)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (b - (b + 8) // 25 + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    n = h + l_ - 7 * m + 114
    return date(year, n // 31, n % 31 + 1)


def holidays(year: int) -> dict[date, str]:
    """Feriados nacionais: os fixos e a Sexta-feira Santa (Carnaval e ponto facultativo)."""
    days = {
        date(year, month, day): name
        for (month, day), name in FIXED_HOLIDAYS.items()
        if not ((month, day) == (11, 20) and year < CONSCIENCIA_NEGRA_DESDE)
    }
    days[easter(year) - timedelta(days=2)] = "Sexta-feira Santa"
    return days


def build_dim_date(start_year: int = 2020, end_year: int = 2030) -> pd.DataFrame:
    if start_year > end_year:
        raise ValueError(f"start_year {start_year} maior que end_year {end_year}")
    feriados: dict[date, str] = {}
    for year in range(start_year, end_year + 1):
        feriados.update(holidays(year))
    rows = []
    for ts in pd.date_range(f"{start_year}-01-01", f"{end_year}-12-31", freq="D"):
        day = ts.date()
        holiday = feriados.get(day)
        weekend = day.weekday() >= 5
        rows.append(
            {
                "date_key": date_key(day),
                "full_date": day,
                "year": day.year,
                "quarter": (day.month - 1) // 3 + 1,
                "month": day.month,
                "month_name": MONTH_NAMES[day.month - 1],
                "day": day.day,
                "day_name": DAY_NAMES[day.weekday()],
                "is_weekend": weekend,
                "week_of_year": day.isocalendar().week,
                "is_holiday": holiday is not None,
                "holiday_name": holiday,
                "is_business_day": not weekend and holiday is None,
            }
        )
    unknown = {"date_key": UNKNOWN_KEY, "month_name": "Desconhecido", "day_name": "Desconhecido"}
    return pd.DataFrame([unknown, *rows])


# --- Dimensoes da Silver ---------------------------------------------------------------


def build_dim_customer(clientes: pd.DataFrame) -> pd.DataFrame:
    df = pd.DataFrame(
        {
            "customer_key": clientes["id_cliente"].astype(int),
            "id_cliente": clientes["id_cliente"].astype(int),
            "nome": clientes["nome"],
            "tipo_pessoa": clientes["tipo_pessoa"],
            "uf": clientes["uf"],
            "cidade": clientes["cidade"],
            "data_cadastro": clientes["data_cadastro"],
            "ativo": clientes["ativo"],
            "possui_email": clientes["email"].notna(),
            "possui_documento": clientes["documento"].notna(),
            "documento_dv_invalido": clientes["documento_dv_invalido"],
        }
    )
    unknown = {"customer_key": UNKNOWN_KEY, "nome": "Desconhecido"}
    return pd.concat([pd.DataFrame([unknown]), df.sort_values("customer_key")], ignore_index=True)


def build_dim_product(produtos: pd.DataFrame) -> pd.DataFrame:
    df = pd.DataFrame(
        {
            "product_key": produtos["id_produto"].astype(int),
            "id_produto": produtos["id_produto"].astype(int),
            "descricao": produtos["descricao"],
            "codigo_categoria": produtos["codigo_categoria"],
            "categoria": produtos["categoria"],
            "sku": produtos["sku"],
            "preco_atual": produtos["preco"],
            "custo_atual": produtos["custo"],
            "data_cadastro": produtos["data_cadastro"],
            "ativo": produtos["ativo"],
        }
    )
    unknown = {"product_key": UNKNOWN_KEY, "descricao": "Desconhecido"}
    return pd.concat([pd.DataFrame([unknown]), df.sort_values("product_key")], ignore_index=True)


def build_dim_canal(pedidos: pd.DataFrame) -> pd.DataFrame:
    canais = sorted(set(pedidos["canal"].dropna()), key=lambda c: _domain_key(c, CANAIS, "canal"))
    rows = [{"canal_key": UNKNOWN_KEY, "canal": "DESCONHECIDO", "nome_canal": "Desconhecido"}]
    rows += [
        {"canal_key": _domain_key(c, CANAIS, "canal"), "canal": c, "nome_canal": CANAIS[c]}
        for c in canais
    ]
    return pd.DataFrame(rows)


def build_dim_pagamento(pedidos: pd.DataFrame) -> pd.DataFrame:
    formas = sorted(
        set(pedidos["forma_pagamento"].dropna()),
        key=lambda f: _domain_key(f, FORMAS_PAGAMENTO, "forma_pagamento"),
    )
    rows = [
        {
            "pagamento_key": UNKNOWN_KEY,
            "forma_pagamento": "DESCONHECIDO",
            "nome_forma_pagamento": "Desconhecido",
            "parcelavel": None,
        }
    ]
    rows += [
        {
            "pagamento_key": _domain_key(f, FORMAS_PAGAMENTO, "forma_pagamento"),
            "forma_pagamento": f,
            "nome_forma_pagamento": FORMAS_PAGAMENTO[f],
            "parcelavel": f in PARCELAVEIS,
        }
        for f in formas
    ]
    return pd.DataFrame(rows)


# --- fact_sales ------------------------------------------------------------------------


def allocate(total: Any, weights: list[Decimal]) -> list[Decimal]:
    """Rateia ``total`` pelos pesos, em centavos, com a sobra no ultimo item.

    Sem peso (soma zero), o valor inteiro vai para o ultimo item: a soma sempre fecha.
    """
    amount = _money(total)
    if not weights:
        return []
    base = sum(weights)
    if base == 0:
        return [Decimal("0.00")] * (len(weights) - 1) + [amount.quantize(CENT)]
    shares = [(amount * w / base).quantize(CENT, rounding=ROUND_HALF_UP) for w in weights[:-1]]
    return [*shares, (amount - sum(shares)).quantize(CENT)]


def _item_inconsistent(row: pd.Series) -> bool:
    values = (row["valor_total"], row["quantidade"], row["valor_unitario"])
    if any(_missing(v) for v in values):
        return True
    expected = Decimal(int(row["quantidade"])) * _money(row["valor_unitario"]) - _money(
        row["valor_desconto"]
    )
    return abs(_money(row["valor_total"]) - expected) > TOLERANCE


def build_fact_sales(itens: pd.DataFrame, pedidos: pd.DataFrame) -> pd.DataFrame:
    pagos = pedidos.loc[pedidos["status"] == "PAGO"].rename(
        columns={
            "valor_total": "pedido_valor_total",
            "valor_desconto": "pedido_valor_desconto",
        }
    )[
        [
            "id_pedido",
            "id_cliente",
            "data_pedido",
            "data_pagamento",
            "pedido_valor_total",
            "pedido_valor_desconto",
            "valor_frete",
            "canal",
            "forma_pagamento",
            "parcelas",
            "cliente_inexistente",
            "sem_pagamento",
            "data_ambigua",
        ]
    ]
    df = itens.merge(pagos, on="id_pedido", how="inner")
    df = df.sort_values(["id_pedido", "sequencia", "id_item"], kind="stable").reset_index(drop=True)
    if df.empty:
        return pd.DataFrame(columns=[*_FACT_SALES_COLUMNS, "year", "month"])

    desconto_rateado: list[Decimal] = []
    frete_rateado: list[Decimal] = []
    pedido_inconsistente: list[bool] = []
    for _, grupo in df.groupby("id_pedido", sort=False):
        pesos = [_money(v) for v in grupo["valor_total"]]
        cabecalho = grupo.iloc[0]
        desconto_rateado += allocate(cabecalho["pedido_valor_desconto"], pesos)
        frete_rateado += allocate(cabecalho["valor_frete"], pesos)
        esperado = (
            sum(pesos)
            - _money(cabecalho["pedido_valor_desconto"])
            + _money(cabecalho["valor_frete"])
        )
        divergente = _missing(cabecalho["pedido_valor_total"]) or (
            abs(_money(cabecalho["pedido_valor_total"]) - esperado) > TOLERANCE
        )
        pedido_inconsistente += [divergente] * len(grupo)

    data_venda = [
        _as_date(pg) or _as_date(pd_)
        for pg, pd_ in zip(df["data_pagamento"], df["data_pedido"], strict=True)
    ]
    out = pd.DataFrame(
        {
            "sale_key": df["id_item"].astype("int64"),
            "date_key": [date_key(d) for d in data_venda],
            "product_key": [
                _key_or_unknown(v, o)
                for v, o in zip(df["id_produto"], df["produto_inexistente"], strict=True)
            ],
            "customer_key": [
                _key_or_unknown(v, o)
                for v, o in zip(df["id_cliente"], df["cliente_inexistente"], strict=True)
            ],
            "canal_key": [_domain_key(v, CANAIS, "canal") for v in df["canal"]],
            "pagamento_key": [
                _domain_key(v, FORMAS_PAGAMENTO, "forma_pagamento") for v in df["forma_pagamento"]
            ],
            "id_pedido": df["id_pedido"],
            "sequencia": df["sequencia"],
            "quantidade": df["quantidade"],
            "valor_unitario": df["valor_unitario"],
            "valor_total": df["valor_total"],
            "valor_desconto": df["valor_desconto"],
            "desconto_rateado": desconto_rateado,
            "frete_rateado": frete_rateado,
            "parcelas": df["parcelas"],
            "calculo_inconsistente": [
                item or pedido
                for item, pedido in zip(
                    df.apply(_item_inconsistent, axis=1), pedido_inconsistente, strict=True
                )
            ],
            "sem_pagamento": df["sem_pagamento"],
            "data_ambigua": df["data_ambigua"],
            "year": [d.year if d else 0 for d in data_venda],
            "month": [d.month if d else 0 for d in data_venda],
        }
    )
    out["receita_liquida"] = [
        (_money(total) - _money(desc) - rateado).quantize(CENT)
        for total, desc, rateado in zip(
            out["valor_total"], out["valor_desconto"], out["desconto_rateado"], strict=True
        )
    ]
    return out[[*_FACT_SALES_COLUMNS, "year", "month"]]


_FACT_SALES_COLUMNS = (
    "sale_key", "date_key", "product_key", "customer_key", "canal_key", "pagamento_key",
    "id_pedido", "sequencia", "quantidade", "valor_unitario", "valor_total", "valor_desconto",
    "desconto_rateado", "frete_rateado", "receita_liquida", "parcelas",
    "calculo_inconsistente", "sem_pagamento", "data_ambigua",
)  # fmt: skip


# --- fact_inventory --------------------------------------------------------------------


def snapshot_date(produtos: pd.DataFrame, run_dt: datetime) -> date:
    """Dia em que o estoque foi observado: a extracao do Bronze (ou o dia da execucao)."""
    if "_bronze_ts" in produtos and produtos["_bronze_ts"].notna().any():
        return _as_date(produtos["_bronze_ts"].max()) or run_dt.date()
    return run_dt.date()


def build_fact_inventory(produtos: pd.DataFrame, run_dt: datetime) -> pd.DataFrame:
    day = snapshot_date(produtos, run_dt)
    ativos = produtos.loc[produtos["ativo"].fillna(False).astype(bool)]
    key = date_key(day)
    return pd.DataFrame(
        {
            "inventory_key": [key * 1_000_000 + int(p) for p in ativos["id_produto"]],
            "date_key": key,
            "product_key": ativos["id_produto"].astype(int).to_numpy(),
            "estoque": ativos["estoque"].to_numpy(),
            "custo_unitario": ativos["custo"].to_numpy(),
            "preco_unitario": ativos["preco"].to_numpy(),
            "valor_estoque": [
                None if _missing(q) or _missing(c) else (Decimal(int(q)) * _money(c)).quantize(CENT)
                for q, c in zip(ativos["estoque"], ativos["custo"], strict=True)
            ],
            "year": day.year,
            "month": day.month,
        }
    )
