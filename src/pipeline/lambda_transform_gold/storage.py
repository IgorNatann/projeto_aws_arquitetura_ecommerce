"""Leitura da Silver e gravacao da Gold no S3 (Parquet com o schema do contrato).

Layout da Gold, igual ao da Silver:
- sem particao: ``gold/<tabela>/<tabela>_<sufixo>.parquet``;
- com particao: ``gold/<tabela>/year=AAAA/month=MM/<tabela>_<sufixo>.parquet``.

No modo ``replace`` o sufixo e o instante da execucao: grava o novo antes de apagar o
antigo, entao uma falha no meio nunca deixa a tabela vazia. No modo ``append`` o
sufixo e a data do snapshot: rodar de novo no mesmo dia substitui so aquele arquivo,
e nada mais e apagado.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from pipeline import contracts, s3io

PARTITION_COLS = ("year", "month")


@dataclass
class SaveResult:
    rows_written: int = 0
    s3_keys: list[str] = field(default_factory=list)
    deleted_keys: list[str] = field(default_factory=list)
    partitions: list[str] = field(default_factory=list)


def read_silver(s3, bucket: str, table: str) -> pd.DataFrame:
    """Todos os Parquet de ``silver/<tabela>/`` (de todas as particoes) num DataFrame."""
    location = f"{bucket}/silver"
    keys = s3io.list_keys(s3, location, f"{table}/", ".parquet")
    frames = [s3io.read_parquet(s3, location, k).to_pandas() for k in keys]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def partition_path(year: int, month: int) -> str:
    return f"year={int(year)}/month={int(month):02d}"


def save_gold(
    s3,
    bucket: str,
    df: pd.DataFrame,
    table: str,
    suffix: str,
    *,
    partitioned: bool,
    append: bool,
) -> SaveResult:
    location = f"{bucket}/gold"
    old_keys = [] if append else s3io.list_keys(s3, location, f"{table}/", ".parquet")
    result = SaveResult()

    if partitioned:
        groups = [] if df.empty else list(df.groupby(list(PARTITION_COLS), sort=True))
        for (year, month), rows in groups:
            part = partition_path(year, month)
            data = rows.drop(columns=list(PARTITION_COLS))  # vem do caminho no S3
            _write(s3, location, f"{table}/{part}/{table}_{suffix}.parquet", data, table, result)
            result.partitions.append(part)
    else:
        _write(s3, location, f"{table}/{table}_{suffix}.parquet", df, table, result)

    written = {k.removeprefix("gold/") for k in result.s3_keys}
    stale = [k for k in old_keys if k not in written]
    s3io.delete_keys(s3, location, stale)
    result.deleted_keys = [f"gold/{k}" for k in stale]
    return result


def _write(s3, location: str, key: str, rows: pd.DataFrame, table: str, result: SaveResult):
    s3io.put_parquet(s3, location, key, contracts.to_arrow(rows, "gold", table))
    result.s3_keys.append(f"gold/{key}")
    result.rows_written += len(rows)
