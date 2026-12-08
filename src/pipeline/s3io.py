"""Leitura e escrita de Parquet e JSON no S3 (pyarrow + boto3, sem awswrangler).

Toda funcao recebe um *local* em vez de so o bucket: ``"bucket"`` ou
``"bucket/prefixo"``. Com prefixo, as chaves sao relativas a ele, entao o mesmo
codigo atende um bucket por camada ou um bucket unico com uma pasta por camada
(``amnz-s3-datalake-ecommerce/bronze``, ADR 0007).
"""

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


def split_location(location: str) -> tuple[str, str]:
    """``"bucket/a/b"`` -> ``("bucket", "a/b/")``; ``"bucket"`` -> ``("bucket", "")``."""
    bucket, _, prefix = location.strip("/").partition("/")
    if not bucket:
        raise ValueError(f"Local do S3 invalido: {location!r}")
    prefix = prefix.strip("/")
    return bucket, f"{prefix}/" if prefix else ""


def _resolve(location: str, key: str) -> tuple[str, str]:
    bucket, prefix = split_location(location)
    return bucket, prefix + key


def put_parquet(s3, location: str, key: str, table: pa.Table) -> int:
    """Grava a tabela como um unico objeto Parquet (snappy). Retorna o tamanho em bytes."""
    buffer = io.BytesIO()
    pq.write_table(table, buffer, compression="snappy")
    body = buffer.getvalue()
    bucket, full_key = _resolve(location, key)
    s3.put_object(
        Bucket=bucket, Key=full_key, Body=body, ContentType="application/vnd.apache.parquet"
    )
    return len(body)


def read_parquet(s3, location: str, key: str) -> pa.Table:
    bucket, full_key = _resolve(location, key)
    body = s3.get_object(Bucket=bucket, Key=full_key)["Body"].read()
    return pq.read_table(io.BytesIO(body))


def put_json(s3, location: str, key: str, payload: Any) -> None:
    body = json.dumps(payload, ensure_ascii=False, indent=2, default=str).encode("utf-8")
    bucket, full_key = _resolve(location, key)
    s3.put_object(Bucket=bucket, Key=full_key, Body=body, ContentType="application/json")


def get_json(s3, location: str, key: str, default: Any = None) -> Any:
    """Le um JSON; retorna ``default`` se o objeto nao existir."""
    bucket, full_key = _resolve(location, key)
    try:
        body = s3.get_object(Bucket=bucket, Key=full_key)["Body"].read()
    except s3.exceptions.NoSuchKey:
        return default
    return json.loads(body)


def list_keys(s3, location: str, prefix: str, suffix: str = "") -> list[str]:
    """Chaves sob o prefixo (com paginacao), relativas ao local, em ordem lexicografica."""
    bucket, base = split_location(location)
    keys: list[str] = []
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=base + prefix)
    for page in pages:
        keys.extend(
            obj["Key"][len(base) :]
            for obj in page.get("Contents", [])
            if obj["Key"].endswith(suffix)
        )
    return sorted(keys)


def exists(s3, location: str, key: str) -> bool:
    return bool(list_keys(s3, location, key))


def get_bytes(s3, location: str, key: str) -> bytes:
    bucket, full_key = _resolve(location, key)
    return s3.get_object(Bucket=bucket, Key=full_key)["Body"].read()


def delete_keys(s3, location: str, keys: list[str]) -> None:
    """Apaga as chaves (relativas ao local) em lotes de ate 1000."""
    bucket, prefix = split_location(location)
    for start in range(0, len(keys), 1000):
        batch = [{"Key": prefix + k} for k in keys[start : start + 1000]]
        if batch:
            s3.delete_objects(Bucket=bucket, Delete={"Objects": batch, "Quiet": True})
