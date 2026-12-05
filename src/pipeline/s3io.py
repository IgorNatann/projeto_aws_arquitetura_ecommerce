"""Leitura e escrita de Parquet e JSON no S3 (pyarrow + boto3, sem awswrangler)."""

from __future__ import annotations

import io
import json
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq


def client(s3_client: Any = None):
    if s3_client is not None:
        return s3_client
    import boto3

    return boto3.client("s3")


def put_parquet(s3, bucket: str, key: str, table: pa.Table) -> int:
    """Grava a tabela como um unico objeto Parquet (snappy). Retorna o tamanho em bytes."""
    buffer = io.BytesIO()
    pq.write_table(table, buffer, compression="snappy")
    body = buffer.getvalue()
    s3.put_object(Bucket=bucket, Key=key, Body=body, ContentType="application/vnd.apache.parquet")
    return len(body)


def read_parquet(s3, bucket: str, key: str) -> pa.Table:
    body = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
    return pq.read_table(io.BytesIO(body))


def put_json(s3, bucket: str, key: str, payload: Any) -> None:
    body = json.dumps(payload, ensure_ascii=False, indent=2, default=str).encode("utf-8")
    s3.put_object(Bucket=bucket, Key=key, Body=body, ContentType="application/json")


def get_json(s3, bucket: str, key: str, default: Any = None) -> Any:
    """Le um JSON; retorna ``default`` se o objeto nao existir."""
    try:
        body = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
    except s3.exceptions.NoSuchKey:
        return default
    return json.loads(body)


def list_keys(s3, bucket: str, prefix: str, suffix: str = "") -> list[str]:
    """Todas as chaves sob o prefixo (com paginacao), em ordem lexicografica."""
    keys: list[str] = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        keys.extend(obj["Key"] for obj in page.get("Contents", []) if obj["Key"].endswith(suffix))
    return sorted(keys)


def exists(s3, bucket: str, key: str) -> bool:
    return bool(list_keys(s3, bucket, key))
