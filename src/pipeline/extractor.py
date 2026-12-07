"""Lambda Extractor: RDS PostgreSQL -> zona de pouso raw/ (Parquet), com extracao incremental.

O Extractor e a unica peca com acesso ao banco e so escreve no raw/ (ADR 0008).
O Bronze recebe os arquivos depois de validados pela Lambda Bronze.

Estrategia por tabela (ADR 0005):

- Dimensoes pequenas e mutaveis (clientes, produtos): snapshot completo a cada execucao.
- Fatos append-only (pedidos, itens, pagamentos): incremental pela chave primaria
  (``SERIAL``), com watermark salvo em ``s3://<raw>/_control/watermarks/<tabela>.json``.
  O ERP legado nao tem ``updated_at`` e as datas sao texto em formatos mistos, entao a
  chave monotonica e o unico watermark confiavel.

Layout: ``rds_erp_ecommerce/<tabela>/ingestion_date=AAAA-MM-DD/<run_id>.parquet`` (a mesma
chave relativa no raw/ e no Bronze).
Os dados ficam como vieram da origem (tipos do Postgres), mais ``_run_id`` e
``_ingested_at``. O watermark so avanca depois que o arquivo foi gravado: uma falha
entre as duas escritas gera duplicatas, nunca perda, e a Silver deduplica por chave.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import pyarrow as pa

from pipeline import db, s3io

SOURCE_SCHEMA = "rds_erp_ecommerce"
WATERMARK_PREFIX = "_control/watermarks"


@dataclass(frozen=True)
class SourceTable:
    name: str
    key: str
    incremental: bool


TABLES: tuple[SourceTable, ...] = (
    SourceTable("erp_hp_clie", "cod_clie", incremental=False),
    SourceTable("erp_it_prod", "cod_prod", incremental=False),
    SourceTable("erp_ov_cabe", "nr_ov", incremental=True),
    SourceTable("erp_ov_item", "id_item", incremental=True),
    SourceTable("erp_fn_pgto", "id_pgto", incremental=True),
)

# OIDs de tipo do PostgreSQL -> Arrow. Qualquer outro tipo vira texto.
_INT_TYPES = {21: pa.int16(), 23: pa.int32(), 20: pa.int64()}
_NUMERIC_OID = 1700


def new_run_id(now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    return f"{now:%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}"


def arrow_type(type_oid: int, type_modifier: int) -> pa.DataType:
    if type_oid in _INT_TYPES:
        return _INT_TYPES[type_oid]
    if type_oid == _NUMERIC_OID and type_modifier >= 4:
        precision = ((type_modifier - 4) >> 16) & 0xFFFF
        scale = (type_modifier - 4) & 0xFFFF
        return pa.decimal128(precision, scale)
    if type_oid == _NUMERIC_OID:
        return pa.decimal128(38, 10)
    return pa.string()


def rows_to_arrow(
    columns: list[dict[str, Any]], rows: list[list[Any]], run_id: str, ingested_at: datetime
) -> pa.Table:
    """Converte o resultado do pg8000 em Arrow, preservando os tipos da origem."""
    arrays, fields = [], []
    for index, column in enumerate(columns):
        dtype = arrow_type(column["type_oid"], column["type_modifier"])
        values = [row[index] for row in rows]
        if pa.types.is_string(dtype):
            values = [None if v is None else str(v) for v in values]
        arrays.append(pa.array(values, type=dtype))
        fields.append(pa.field(column["name"], dtype))
    arrays.append(pa.array([run_id] * len(rows), type=pa.string()))
    fields.append(pa.field("_run_id", pa.string()))
    arrays.append(pa.array([ingested_at] * len(rows), type=pa.timestamp("us", tz="UTC")))
    fields.append(pa.field("_ingested_at", pa.timestamp("us", tz="UTC")))
    return pa.Table.from_arrays(arrays, schema=pa.schema(fields))


def watermark_key(table: str) -> str:
    return f"{WATERMARK_PREFIX}/{table}.json"


def object_key(table: str, ingestion_date: str, run_id: str) -> str:
    """Chave relativa do arquivo: a mesma no raw/ e, depois de promovido, no bronze/."""
    return f"{SOURCE_SCHEMA}/{table}/ingestion_date={ingestion_date}/{run_id}.parquet"


def extract_table(
    conn, s3, bucket: str, source: SourceTable, run_id: str, ingested_at: datetime
) -> dict[str, Any]:
    """Extrai uma tabela para o raw/ e avanca o watermark (se incremental)."""
    qualified = f"{SOURCE_SCHEMA}.{source.name}"
    previous = None
    if source.incremental:
        state = s3io.get_json(s3, bucket, watermark_key(source.name), default={})
        previous = state.get("value", 0)
        # Identificadores vem de TABLES (constantes); o valor do watermark e parametro.
        rows = conn.run(
            f"SELECT * FROM {qualified} WHERE {source.key} > :wm ORDER BY {source.key}",  # noqa: S608
            wm=previous,
        )
    else:
        rows = conn.run(f"SELECT * FROM {qualified} ORDER BY {source.key}")  # noqa: S608
    columns = conn.columns

    result: dict[str, Any] = {
        "mode": "incremental" if source.incremental else "full",
        "rows": len(rows),
        "key": None,
    }
    if rows:
        table = rows_to_arrow(columns, rows, run_id, ingested_at)
        key = object_key(source.name, f"{ingested_at:%Y-%m-%d}", run_id)
        result["bytes"] = s3io.put_parquet(s3, bucket, key, table)
        result["key"] = key
    if source.incremental:
        key_index = _column_index(columns, source.key)
        current = max((row[key_index] for row in rows), default=previous)
        result["watermark"] = {"column": source.key, "previous": previous, "current": current}
        if rows:
            s3io.put_json(
                s3,
                bucket,
                watermark_key(source.name),
                {"column": source.key, "value": current, "run_id": run_id},
            )
    return result


def _column_index(columns: list[dict[str, Any]], name: str) -> int:
    return next(i for i, column in enumerate(columns) if column["name"] == name)


def run(conn, s3, bucket: str, run_id: str, now: datetime | None = None) -> dict[str, Any]:
    ingested_at = now or datetime.now(UTC)
    tables = {
        source.name: extract_table(conn, s3, bucket, source, run_id, ingested_at)
        for source in TABLES
    }
    return {
        "run_id": run_id,
        "ingestion_date": f"{ingested_at:%Y-%m-%d}",
        "raw_bucket": bucket,
        "tables": tables,
    }


def handler(event: dict | None = None, context: Any = None) -> dict[str, Any]:
    """Evento opcional: ``{"run_id": "..."}`` (o Step Functions envia o nome da execucao)."""
    event = event or {}
    run_id = event.get("run_id") or new_run_id()
    conn = db.connect(db.settings_from_env())
    try:
        manifest = run(conn, s3io.client(), os.environ["RAW_BUCKET"], run_id)
    finally:
        conn.close()
    print({"run_id": run_id, "rows": {t: r["rows"] for t, r in manifest["tables"].items()}})
    return manifest
