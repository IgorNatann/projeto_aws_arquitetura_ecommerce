"""Lambda Gold: Silver (Parquet) -> Gold (star schema em Parquet), uma tabela por evento.

Evento: ``{"table": "<tabela>"}``, com uma das tabelas de ``catalog.TABLES``. A
``dim_date`` aceita tambem ``start_year`` e ``end_year`` (padrao 2020 e 2030).

Uma invocacao processa exatamente uma tabela: cada uma carrega so as fontes da
Silver de que precisa e fica dentro do limite de tempo e de memoria da Lambda. Quem
encadeia as tabelas e o orquestrador (ADR 0012).

Modulos, um por responsabilidade:
- ``catalog``: o que cada tabela le, como e construida e como e gravada;
- ``transform``: as regras de negocio, so com pandas;
- ``storage``: leitura da Silver e gravacao da Gold no S3.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime
from typing import Any

from pipeline import metrics, s3io
from pipeline.lambda_transform_gold import catalog, storage

TS_FORMAT = "%Y%m%d_%H%M%S"

logger = logging.getLogger()
logger.setLevel(logging.INFO)


def run_gold(s3, bucket: str, event: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    spec = catalog.get(event.get("table"))
    run_dt = (now or datetime.now(UTC)).replace(tzinfo=None, microsecond=0)
    run_ts = run_dt.strftime(TS_FORMAT)
    logger.info("Lambda Gold iniciada - table=%s, run_ts=%s", spec.name, run_ts)

    silver = {name: storage.read_silver(s3, bucket, name) for name in spec.sources}
    empty = [name for name, frame in silver.items() if frame.empty]
    if empty:
        # Sem a Silver nao ha o que modelar; substituir a Gold por vazio apagaria a tabela.
        raise RuntimeError(f"Silver vazia para {spec.name}: {empty}. Rode a lambda_silver antes.")
    df = spec.build(silver, run_dt, event)

    if spec.mode == "append":
        # Um arquivo por snapshot: rodar de novo no mesmo dia so substitui aquele dia.
        suffix = str(df["date_key"].iloc[0]) if not df.empty else run_ts
    else:
        suffix = run_ts
    saved = storage.save_gold(
        s3,
        bucket,
        df,
        spec.name,
        suffix,
        partitioned=spec.partitioned,
        append=spec.mode == "append",
    )
    metrics.emit({"RowsGold": saved.rows_written}, {"Layer": "gold", "Entity": spec.name})
    result = {
        "table": spec.name,
        "mode": spec.mode,
        "rows_written": saved.rows_written,
        "sources": list(spec.sources),
        "s3_keys": saved.s3_keys,
        "deleted_keys": saved.deleted_keys,
        "partitions": saved.partitions,
        "run_ts": run_dt.isoformat(),
    }
    logger.info("Lambda Gold finalizada - table=%s, linhas=%s", spec.name, saved.rows_written)
    return result


def handler(event: dict | None = None, context: Any = None) -> dict[str, Any]:
    result = run_gold(s3io.client(), os.environ["S3_BUCKET"], event or {})
    logger.info(json.dumps(result, default=str))
    return result
