"""Contratos de dados das camadas Bronze, Silver e Gold.

Os JSON deste diretorio sao a fonte unica de verdade do schema: o codigo os usa
para tipar o Parquet gravado, e o Terraform os le (jsondecode) para declarar as
tabelas no Glue Data Catalog. Assim o Athena nunca diverge do que foi gravado.
O ``bronze.json`` e o portao de entrada: so e promovido do raw/ o arquivo com
exatamente esse schema (nao vira tabela no Glue).
"""

from __future__ import annotations

import datetime as dt
import json
import re
from decimal import ROUND_HALF_UP, Decimal
from functools import cache
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa

CONTRACTS_DIR = Path(__file__).resolve().parent
_DECIMAL = re.compile(r"^decimal\((\d+),\s*(\d+)\)$")
_SIMPLE_TYPES = {
    "int": pa.int32(),
    "bigint": pa.int64(),
    "double": pa.float64(),
    "string": pa.string(),
    "boolean": pa.bool_(),
    "date": pa.date32(),
    # Timestamps sem fuso (UTC por convencao), em ms: o formato que o Athena le sem ajustes.
    "timestamp": pa.timestamp("ms"),
    # Linhagem gravada pelo Extractor no raw/bronze (us, com fuso). Nao vai para o Glue.
    "timestamptz": pa.timestamp("us", tz="UTC"),
}


@cache
def load(layer: str) -> dict[str, Any]:
    return json.loads((CONTRACTS_DIR / f"{layer}.json").read_text(encoding="utf-8"))


def table_contract(layer: str, table: str) -> dict[str, Any]:
    return load(layer)["tables"][table]


def arrow_type(type_name: str) -> pa.DataType:
    if type_name in _SIMPLE_TYPES:
        return _SIMPLE_TYPES[type_name]
    match = _DECIMAL.match(type_name)
    if match:
        return pa.decimal128(int(match.group(1)), int(match.group(2)))
    raise ValueError(f"Tipo nao suportado no contrato: {type_name}")


def arrow_schema(layer: str, table: str) -> pa.Schema:
    return pa.schema(
        pa.field(c["name"], arrow_type(c["type"])) for c in table_contract(layer, table)["columns"]
    )


def _is_missing(value: Any) -> bool:
    """None, NaN, NaT e pd.NA (o que o pandas usa para nulo, conforme a versao)."""
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _coerce(value: Any, dtype: pa.DataType) -> Any:
    if _is_missing(value):
        return None
    if pa.types.is_decimal(dtype):
        quantum = Decimal(1).scaleb(-dtype.scale)
        return Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP)
    if pa.types.is_integer(dtype):
        return int(value)
    if pa.types.is_boolean(dtype):
        return bool(value)
    if pa.types.is_date(dtype):
        return value.date() if isinstance(value, dt.datetime) else value
    if pa.types.is_timestamp(dtype):
        if hasattr(value, "to_pydatetime"):
            value = value.to_pydatetime()
        if isinstance(value, dt.datetime) and value.tzinfo is not None:
            value = value.astimezone(dt.UTC).replace(tzinfo=None)
        return value
    if pa.types.is_string(dtype):
        return str(value)
    return value


def to_arrow(records: Any, layer: str, table: str) -> pa.Table:
    """Converte um DataFrame (ou lista de dicts) no schema exato do contrato.

    Colunas extras sao descartadas; colunas ausentes falham, para o contrato nunca
    ser violado em silencio.
    """
    schema = arrow_schema(layer, table)
    rows = records.to_dict("records") if hasattr(records, "to_dict") else list(records)
    if rows:
        missing = [f.name for f in schema if f.name not in rows[0]]
        if missing:
            raise ValueError(f"{layer}.{table}: colunas ausentes {missing}")
    arrays = [pa.array([_coerce(r[f.name], f.type) for r in rows], type=f.type) for f in schema]
    return pa.Table.from_arrays(arrays, schema=schema)
