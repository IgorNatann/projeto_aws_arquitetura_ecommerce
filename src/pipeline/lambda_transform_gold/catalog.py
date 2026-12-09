"""Catalogo das tabelas Gold: de que a tabela precisa, como e construida e gravada.

Uma entrada por tabela reune o que a aula espalha em quatro dicionarios (``SOURCES``,
``BUILDERS``, ``PARTITIONED`` e ``APPEND``). O registro no Glue nao e feito aqui: as
tabelas vem das DDLs versionadas em ``sql/athena/gold/`` (ADR 0011 e ADR 0012), e o
particionamento sai do contrato ``gold.json``, o mesmo que as DDLs seguem.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

import pandas as pd

from pipeline import contracts
from pipeline.lambda_transform_gold import transform

LAYER = "gold"
Builder = Callable[[Mapping[str, pd.DataFrame], datetime, Mapping[str, Any]], pd.DataFrame]


@dataclass(frozen=True)
class GoldTable:
    """Uma tabela Gold.

    - ``sources``: tabelas da Silver que a construcao le (so elas sao carregadas);
    - ``build``: recebe as fontes, o instante da execucao e o evento;
    - ``mode``: ``replace`` grava a tabela inteira e apaga a versao anterior;
      ``append`` acrescenta um arquivo por snapshot e nunca apaga o historico.
    """

    name: str
    sources: tuple[str, ...]
    build: Builder
    mode: Literal["replace", "append"] = "replace"

    @property
    def partitioned(self) -> bool:
        return bool(contracts.table_contract(LAYER, self.name)["partitioned"])


def _dim_date(silver: Mapping[str, pd.DataFrame], run_dt: datetime, event: Mapping[str, Any]):
    return transform.build_dim_date(
        int(event.get("start_year", 2020)), int(event.get("end_year", 2030))
    )


TABLES: dict[str, GoldTable] = {
    t.name: t
    for t in (
        GoldTable("dim_date", (), _dim_date),
        GoldTable(
            "dim_customer",
            ("clientes",),
            lambda s, dt, ev: transform.build_dim_customer(s["clientes"]),
        ),
        GoldTable(
            "dim_product",
            ("produtos",),
            lambda s, dt, ev: transform.build_dim_product(s["produtos"]),
        ),
        GoldTable(
            "dim_canal", ("pedidos",), lambda s, dt, ev: transform.build_dim_canal(s["pedidos"])
        ),
        GoldTable(
            "dim_pagamento",
            ("pedidos",),
            lambda s, dt, ev: transform.build_dim_pagamento(s["pedidos"]),
        ),
        GoldTable(
            "fact_sales",
            ("itens_pedido", "pedidos"),
            lambda s, dt, ev: transform.build_fact_sales(s["itens_pedido"], s["pedidos"]),
        ),
        GoldTable(
            "fact_inventory",
            ("produtos",),
            lambda s, dt, ev: transform.build_fact_inventory(s["produtos"], dt),
            mode="append",
        ),
    )
}


def get(name: Any) -> GoldTable:
    """A tabela pedida no evento; nome ausente ou desconhecido falha com as opcoes."""
    if not isinstance(name, str) or name not in TABLES:
        raise ValueError(f"Tabela {name!r} ausente ou invalida. Opcoes: {sorted(TABLES)}")
    return TABLES[name]
