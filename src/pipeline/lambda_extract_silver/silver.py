"""Lambda Silver: Bronze (CSV) -> Silver (Parquet), dirigida por configuracao (ADR 0011).

Le so os arquivos novos do Bronze de cada tabela (watermark em
``silver/_control/watermarks/<tabela>.json``), aplica as etapas abaixo na ordem e
grava Parquet com os nomes de negocio do contrato ``contracts/silver.json``. Toda
linha removida e todo campo anulado vao para o log de qualidade
(``silver/data_quality_log/``), consultavel no Athena.

Etapas (genericas; o que cada tabela usa esta em ``silver_config.TABLE_CONFIG``):
renomear -> 'NULL' em texto -> chave nula -> deduplicacao -> datas -> dominios ->
valores canonicos -> tipos -> formatos -> FK obrigatoria -> filtros -> flags da
linha -> flags entre tabelas -> particao.

Principios: remover linha e o ultimo recurso; flags entre tabelas nunca removem
linha; nenhum valor invalido passa adiante sem virar nulo, metrica e log.
"""

from __future__ import annotations

import io
import json
import logging
import operator
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd

from pipeline import cleaning, contracts, metrics, s3io
from pipeline.lambda_extract_silver.silver_config import TABLE_CONFIG, TABLE_ORDER

LAYER = "silver"
LOG_TABLE = "data_quality_log"
TS_FORMAT = "%Y%m%d_%H%M%S"
BRONZE_FILE = re.compile(r"_(\d{8}_\d{6})\.csv$")
LINEAGE = ("_source_file", "_bronze_ts", "_processed_at")
PARTITION_COLS = ("_year", "_month")

logger = logging.getLogger()
logger.setLevel(logging.INFO)

OPERATORS: dict[str, Callable[[Any, Any], bool]] = {
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "in": lambda a, b: a in b,
}


# --- Estado de uma tabela durante a execucao -------------------------------------


@dataclass
class TableRun:
    table: str
    config: dict[str, Any]
    run_ts: datetime
    original: pd.DataFrame = field(default_factory=pd.DataFrame)
    log: list[dict[str, Any]] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.stats = {
            "files_read": [],
            "rows_bronze": 0,
            "null_texts": 0,
            "unexpected_columns": [],
            "rows_removed_pk": 0,
            "rows_after_dedup": 0,
            "rows_removed_fk": 0,
            "rows_removed_filter": 0,
            "fields_nullified": {},
            "date_parse_failures": {},
            "ambiguous_dates": {},
            "flags": {},
            "rows_silver": 0,
            "s3_keys": {"written": [], "deleted": []},
            "dq_log_key": None,
        }

    @property
    def output_name(self) -> str:
        return self.config["output_name"]

    def record(
        self,
        idx: Any,
        step: str,
        action: str,
        field_name: str | None = None,
        value: Any = None,
    ) -> None:
        """Registra no log de qualidade a linha original (nomes Silver, valores do Bronze)."""
        row = self.original.loc[idx]
        payload = {k: _plain(v) for k, v in row.items() if k not in LINEAGE}
        self.log.append(
            {
                "run_timestamp": self.run_ts,
                "source_s3_key": row["_source_file"],
                "row_original": json.dumps(payload, ensure_ascii=False, default=str),
                "validation_step": step,
                "field_name": field_name,
                "field_value": None if cleaning.is_missing(value) else str(value),
                "action_taken": action,
            }
        )

    def nullified(self, col: str, reason: str, n: int = 1) -> None:
        by_col = self.stats["fields_nullified"].setdefault(col, {})
        by_col[reason] = by_col.get(reason, 0) + n


def _plain(value: Any) -> Any:
    return None if cleaning.is_missing(value) else value


def _missing(series: pd.Series) -> pd.Series:
    return series.map(cleaning.is_missing).astype(bool)


# --- Leitura incremental -----------------------------------------------------------


def bronze_ts(key: str) -> datetime | None:
    match = BRONZE_FILE.search(key)
    return datetime.strptime(match.group(1), TS_FORMAT) if match else None


def new_files(keys: list[str], watermark: str | None, snapshot: bool) -> list[str]:
    """Arquivos com timestamp maior que o watermark, em ordem crescente.

    Em modo ``snapshot`` cada arquivo ja e a tabela inteira: so o mais recente conta.
    """
    dated = sorted((ts, k) for k in keys if (ts := bronze_ts(k)) is not None)
    if watermark:
        limit = datetime.strptime(watermark, TS_FORMAT)
        dated = [(ts, k) for ts, k in dated if ts > limit]
    if snapshot and dated:
        dated = dated[-1:]
    return [k for _, k in dated]


def read_bronze(s3, bronze: str, keys: list[str]) -> pd.DataFrame:
    frames = []
    for key in keys:
        body = s3io.get_bytes(s3, bronze, key)
        frame = pd.read_csv(io.BytesIO(body), dtype=str, keep_default_na=False, encoding="utf-8")
        frame["_source_file"] = f"bronze/{key}"
        frame["_bronze_ts"] = bronze_ts(key)
        frames.append(frame)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


# --- Etapas ------------------------------------------------------------------------


def step_rename(df: pd.DataFrame, run: TableRun) -> pd.DataFrame:
    df = df.rename(columns=run.config.get("rename_cols", {}))
    expected = {c["name"] for c in contracts.table_contract(LAYER, run.output_name)["columns"]}
    run.stats["unexpected_columns"] = sorted(set(df.columns) - expected - set(LINEAGE))
    run.original = df.copy()
    return df


def step_null_texts(df: pd.DataFrame, run: TableRun) -> pd.DataFrame:
    """'NULL', 'N/A' e vazio viram nulo de verdade; so os textos 'NULL' sao contados."""
    for col in df.columns:
        if col in LINEAGE:
            continue
        cleaned = df[col].map(cleaning.clean_text)
        was_text = df[col].map(lambda v: isinstance(v, str) and v.strip() != "")
        run.stats["null_texts"] += int((was_text & cleaned.isna()).sum())
        df[col] = cleaned
    return df


def _remove(df: pd.DataFrame, run: TableRun, mask: pd.Series, step: str, col: str | None):
    for idx in df.index[mask]:
        run.record(
            idx, step, "row_removed", col, None if col is None else run.original.at[idx, col]
        )
    return df.loc[~mask]


def step_pk_null(df: pd.DataFrame, run: TableRun) -> pd.DataFrame:
    """Chave nula: a linha nao tem identidade e nao pode ser deduplicada."""
    mask = df[run.config["pk_cols"]].isna().any(axis=1)
    run.stats["rows_removed_pk"] += int(mask.sum())
    return _remove(df, run, mask, "pk_null", None)


def step_dedup(df: pd.DataFrame, run: TableRun) -> pd.DataFrame:
    """Vence a linha do arquivo do Bronze mais recente."""
    df = df.sort_values("_bronze_ts", kind="stable")
    mask = df.duplicated(run.config["pk_cols"], keep="last")
    if run.config.get("log_dedup"):
        for idx in df.index[mask]:
            run.record(idx, "dedup", "row_removed")
    df = df.loc[~mask]
    run.stats["rows_after_dedup"] = len(df)
    return df


def step_dates(df: pd.DataFrame, run: TableRun) -> pd.DataFrame:
    for col, opts in run.config.get("date_cols", {}).items():
        parsed = df[col].map(lambda v, o=opts: cleaning.parse_date(v, o.get("slash_order", "MDY")))
        status = parsed.map(lambda p: p.status)
        for idx in df.index[status == "invalid"]:
            run.record(idx, "date_parse", "field_nullified", col, run.original.at[idx, col])
        failures = int((status == "invalid").sum())
        run.stats["date_parse_failures"][col] = failures
        run.stats["ambiguous_dates"][col] = int((status == "ambiguous").sum())
        if failures:
            run.nullified(col, "date_parse", failures)
        df[col] = parsed.map(lambda p: p.value)
        if flag := opts.get("ambiguous_flag"):
            df[flag] = (status == "ambiguous").astype(bool)
            run.stats["flags"][flag] = int(df[flag].sum())
    return df


def _map_value(value: Any, mapping: dict[Any, Any]) -> Any:
    code = cleaning.normalize_code(value)
    if code is None:
        return None
    return mapping.get(code, code)


def step_value_mappings(df: pd.DataFrame, run: TableRun) -> pd.DataFrame:
    """Normaliza, mapeia e confere o dominio; fora dele vira nulo (sem fallback)."""
    for col, spec in run.config.get("value_mappings", {}).items():
        mapping = spec.get("map", {})
        mapped = df[col].map(lambda v, m=mapping: _map_value(v, m))
        allowed = spec["allowed"]
        invalid = ~_missing(mapped) & ~mapped.map(lambda v, a=allowed: v in a).astype(bool)
        for idx in df.index[invalid]:
            run.record(idx, "value_mapping", "field_nullified", col, run.original.at[idx, col])
        if invalid.any():
            run.nullified(col, "value_mapping", int(invalid.sum()))
        df[col] = mapped.where(~invalid, None)
    return df


def step_canonical_values(df: pd.DataFrame, run: TableRun) -> pd.DataFrame:
    for col, spec in run.config.get("canonical_values", {}).items():
        by = spec["by"]
        canonical = cleaning.canonical_categories(df[by].tolist(), df[col].tolist())
        df[col] = [
            canonical.get(str(code).upper(), name) if not cleaning.is_missing(code) else name
            for code, name in zip(df[by], df[col], strict=True)
        ]
    return df


_DECIMAL = re.compile(r"^decimal\((\d+),\s*(\d+)\)$")


def _cast(value: Any, type_name: str) -> Any:
    """Converte o texto do Bronze; levanta ValueError se nao der."""
    if type_name == "int":
        number = Decimal(str(value))
        if number != number.to_integral_value():
            raise ValueError(value)
        return int(number)
    if match := _DECIMAL.match(type_name):
        quantum = Decimal(1).scaleb(-int(match.group(2)))
        return Decimal(str(value)).quantize(quantum)
    return value


def step_types(df: pd.DataFrame, run: TableRun) -> pd.DataFrame:
    for col, type_name in run.config.get("types", {}).items():
        values = []
        for idx, value in df[col].items():
            if cleaning.is_missing(value):
                values.append(None)
                continue
            try:
                values.append(_cast(value, type_name))
            except (ValueError, InvalidOperation):
                run.record(idx, "type_cast", "field_nullified", col, run.original.at[idx, col])
                run.nullified(col, "type_cast")
                values.append(None)
        df[col] = pd.Series(values, index=df.index, dtype="object")
    return df


def _validate_email(value: Any, row: pd.Series, spec: dict) -> tuple[Any, bool]:
    cleaned = cleaning.clean_email(value)
    return cleaned, cleaned is not None


def _validate_cpf_cnpj(value: Any, row: pd.Series, spec: dict) -> tuple[Any, bool]:
    digits = cleaning.only_digits(value)
    expected = cleaning.DOCUMENT_LENGTH.get(row.get(spec.get("type_col", "")))
    if digits is None or (expected is not None and len(digits) != expected):
        return None, False
    if expected is None and len(digits) not in cleaning.DOCUMENT_LENGTH.values():
        return None, False
    return digits, True


def _validate_non_negative(value: Any, row: pd.Series, spec: dict) -> tuple[Any, bool]:
    return (value, True) if value >= 0 else (None, False)


VALIDATORS = {
    "email": _validate_email,
    "cpf_cnpj": _validate_cpf_cnpj,
    "non_negative": _validate_non_negative,
}


def step_format_validations(df: pd.DataFrame, run: TableRun) -> pd.DataFrame:
    """Anula o campo invalido e mantem a linha (principio 2a)."""
    for spec in run.config.get("format_validations", []):
        col, validator = spec["col"], VALIDATORS[spec["type"]]
        values = []
        for idx, row in df.iterrows():
            value = row[col]
            if cleaning.is_missing(value):
                values.append(None)
                continue
            new_value, ok = validator(value, row, spec)
            if not ok:
                run.record(
                    idx, "format_validation", "field_nullified", col, run.original.at[idx, col]
                )
                run.nullified(col, spec["type"])
            values.append(new_value)
        df[col] = pd.Series(values, index=df.index, dtype="object")
        if flag := spec.get("check_digit_flag"):
            df[flag] = df[col].map(
                lambda v: not cleaning.is_missing(v) and not cleaning.document_check_digits_ok(v)
            )
            run.stats["flags"][flag] = int(df[flag].sum())
    return df


def step_drop_null_fk(df: pd.DataFrame, run: TableRun) -> pd.DataFrame:
    for col in run.config.get("drop_null_fk", []):
        mask = _missing(df[col])
        run.stats["rows_removed_fk"] += int(mask.sum())
        df = _remove(df, run, mask, "drop_null_fk", col)
    return df


def evaluate(df: pd.DataFrame, condition: dict, ref: pd.DataFrame | None = None) -> pd.Series:
    """Condicao estruturada -> serie booleana. Valor nulo nunca satisfaz a condicao."""
    if "all" in condition:
        result = pd.Series(True, index=df.index)
        for sub in condition["all"]:
            result &= evaluate(df, sub, ref)
        return result
    left = df[condition["col"]]
    if "other_col" in condition:
        right = df[condition["other_col"]]
    elif "ref_col" in condition:
        right = ref[condition["ref_col"]] if ref is not None else pd.Series(None, index=df.index)
    else:
        right = pd.Series([condition["val"]] * len(df), index=df.index, dtype="object")
    op = OPERATORS[condition["op"]]
    values = [
        False if cleaning.is_missing(a) or cleaning.is_missing(b) else bool(op(a, b))
        for a, b in zip(left, right, strict=True)
    ]
    return pd.Series(values, index=df.index, dtype=bool)


def step_validity_filters(df: pd.DataFrame, run: TableRun) -> pd.DataFrame:
    for cond in run.config.get("validity_filters", []):
        mask = ~evaluate(df, cond)
        run.stats["rows_removed_filter"] += int(mask.sum())
        df = _remove(df, run, mask, "validity_filter", cond["col"])
    return df


def step_row_flags(df: pd.DataFrame, run: TableRun) -> pd.DataFrame:
    for spec in run.config.get("row_flags", []):
        df[spec["flag_col"]] = evaluate(df, spec["condition"])
        run.stats["flags"][spec["flag_col"]] = int(df[spec["flag_col"]].sum())
    return df


def step_cross_table_flags(
    df: pd.DataFrame, run: TableRun, ref_loader: Callable[[str], pd.DataFrame | None]
) -> pd.DataFrame:
    """So adiciona flags (principio 3): a resolucao, se houver, e na Gold."""
    for spec in run.config.get("cross_table_flags", []):
        flag = spec["flag_col"]
        ref = ref_loader(spec["ref_table"])
        if ref is None or ref.empty:
            logger.warning("Silver %s: tabela %s ainda vazia", run.output_name, spec["ref_table"])
            df[flag] = False
        elif spec["when"] == "missing":
            keys = set(ref[spec["ref_key"]].dropna())
            df[flag] = df[spec["self_key"]].map(
                lambda v, k=keys: not cleaning.is_missing(v) and v not in k
            )
        else:  # compare: alinha a linha de referencia pela chave
            lookup = ref.drop_duplicates(spec["ref_key"]).set_index(spec["ref_key"])
            aligned = lookup.reindex(df[spec["self_key"]].tolist())
            aligned.index = df.index
            df[flag] = evaluate(df, spec["condition"], aligned)
        df[flag] = df[flag].astype(bool)
        run.stats["flags"][flag] = int(df[flag].sum())
    return df


def partition_of(value: Any) -> tuple[int, int]:
    """(ano, mes) da data; sem data = (0, 0), para a linha nunca sumir."""
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.year, value.month
    return 0, 0


def partition_prefix(output_name: str, part: tuple[int, int]) -> str:
    return f"{output_name}/year={part[0]}/month={part[1]:02d}/"


STEPS: tuple[Callable[[pd.DataFrame, TableRun], pd.DataFrame], ...] = (
    step_null_texts,
    step_pk_null,
    step_dedup,
    step_dates,
    step_value_mappings,
    step_canonical_values,
    step_types,
    step_format_validations,
    step_drop_null_fk,
    step_validity_filters,
    step_row_flags,
)


def transform(
    raw: pd.DataFrame,
    run: TableRun,
    ref_loader: Callable[[str], pd.DataFrame | None] = lambda name: None,
) -> pd.DataFrame:
    """Aplica todas as etapas a um lote do Bronze (sem I/O)."""
    run.stats["rows_bronze"] = len(raw)
    df = step_rename(raw, run)
    for step in STEPS:
        df = step(df, run)
    df = step_cross_table_flags(df, run, ref_loader)
    df["_processed_at"] = run.run_ts
    return df


# --- Escrita -----------------------------------------------------------------------


def read_silver(s3, silver: str, output_name: str) -> tuple[pd.DataFrame, list[str]]:
    keys = s3io.list_keys(s3, silver, f"{output_name}/", ".parquet")
    frames = [s3io.read_parquet(s3, silver, k).to_pandas() for k in keys]
    frame = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    return frame, keys


def _write(s3, silver: str, key: str, rows: pd.DataFrame, run: TableRun) -> None:
    s3io.put_parquet(s3, silver, key, contracts.to_arrow(rows, LAYER, run.output_name))
    run.stats["s3_keys"]["written"].append(f"silver/{key}")
    run.stats["rows_silver"] += len(rows)


def write_table(s3, silver: str, new: pd.DataFrame, run: TableRun) -> pd.DataFrame:
    """Grava a tabela e devolve o seu conteudo completo (para as flags das proximas).

    Grava o arquivo novo antes de apagar o antigo: uma falha no meio nunca perde dado.
    """
    name, cfg = run.output_name, run.config
    stamp = run.run_ts.strftime(TS_FORMAT)
    existing, old_keys = read_silver(s3, silver, name)
    pk = cfg["pk_cols"]

    if cfg.get("mode") == "snapshot":
        _write(s3, silver, f"{name}/{name}_{stamp}.parquet", new, run)
        stale = [k for k in old_keys if not k.endswith(f"_{stamp}.parquet")]
        s3io.delete_keys(s3, silver, stale)
        run.stats["s3_keys"]["deleted"] += [f"silver/{k}" for k in stale]
        return new

    merged = pd.concat([existing.assign(_new=False), new.assign(_new=True)], ignore_index=True)
    merged = merged.sort_values(["_bronze_ts", "_new"], kind="stable")
    merged = merged.drop_duplicates(pk, keep="last").drop(columns="_new")

    date_col = cfg.get("partition_date")
    if not date_col:
        _write(s3, silver, f"{name}/{name}_{stamp}.parquet", merged, run)
        s3io.delete_keys(s3, silver, old_keys)
        run.stats["s3_keys"]["deleted"] += [f"silver/{k}" for k in old_keys]
        return merged

    merged_parts = merged[date_col].map(partition_of)
    touched = set(new[date_col].map(partition_of))
    if not existing.empty:  # linha que mudou de data sai da particao antiga
        moved = existing[pk[0]].isin(set(new[pk[0]]))
        touched |= set(existing.loc[moved, date_col].map(partition_of))
    for part in sorted(touched):
        prefix = partition_prefix(name, part)
        rows = merged.loc[merged_parts.map(lambda p, t=part: p == t).astype(bool)]
        if not rows.empty:
            _write(s3, silver, f"{prefix}{name}_{stamp}.parquet", rows, run)
        stale = [k for k in old_keys if k.startswith(prefix)]
        s3io.delete_keys(s3, silver, stale)
        run.stats["s3_keys"]["deleted"] += [f"silver/{k}" for k in stale]
    return merged


def write_quality_log(s3, silver: str, run: TableRun) -> None:
    """O log nunca bloqueia a Silver: falha vai para o CloudWatch e para as metricas."""
    if not run.log:
        return
    ts = run.run_ts
    key = (
        f"{LOG_TABLE}/table_name={run.output_name}/year={ts.year}/month={ts.month:02d}/"
        f"{run.output_name}_{ts.strftime(TS_FORMAT)}.parquet"
    )
    try:
        s3io.put_parquet(
            s3, silver, key, contracts.to_arrow(pd.DataFrame(run.log), LAYER, LOG_TABLE)
        )
        run.stats["dq_log_key"] = f"silver/{key}"
    except Exception as exc:  # noqa: BLE001 - qualquer falha do log e registrada e ignorada
        logger.exception("Falha ao gravar o log de qualidade de %s", run.output_name)
        run.stats["dq_log_key"] = f"erro: {exc.__class__.__name__}"


# --- Orquestracao ------------------------------------------------------------------


def watermark_key(table: str) -> str:
    return f"_control/watermarks/{table}.json"


def process_table(
    s3,
    bucket: str,
    table: str,
    run_ts: datetime,
    full_refresh: bool,
    ref_loader: Callable[[str], pd.DataFrame | None],
    current: dict[str, pd.DataFrame],
) -> dict[str, Any]:
    cfg = TABLE_CONFIG[table]
    table_run = TableRun(table, cfg, run_ts)
    bronze, silver = f"{bucket}/bronze", f"{bucket}/silver"

    state = {} if full_refresh else s3io.get_json(s3, silver, watermark_key(table), default={})
    keys = s3io.list_keys(s3, bronze, f"{table}/", ".csv")
    files = new_files(keys, state.get("last_bronze_ts"), cfg.get("mode") == "snapshot")
    table_run.stats["files_read"] = [f"bronze/{k}" for k in files]
    if not files:
        return table_run.stats

    clean = transform(read_bronze(s3, bronze, files), table_run, ref_loader)
    if full_refresh:  # reconstrucao: descarta a Silver atual da tabela
        _, old_keys = read_silver(s3, silver, cfg["output_name"])
        s3io.delete_keys(s3, silver, old_keys)
    current[cfg["output_name"]] = write_table(s3, silver, clean, table_run)
    write_quality_log(s3, silver, table_run)
    last = max(files, key=lambda k: bronze_ts(k) or datetime.min)
    s3io.put_json(
        s3,
        silver,
        watermark_key(table),
        {
            "last_bronze_ts": bronze_ts(last).strftime(TS_FORMAT),
            "last_file": f"bronze/{last}",
            "updated_at": run_ts.isoformat(),
        },
    )
    return table_run.stats


def run_silver(
    s3,
    bucket: str,
    *,
    full_refresh: bool = False,
    tables: list[str] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    run_ts = (now or datetime.now(UTC)).replace(tzinfo=None, microsecond=0)
    current: dict[str, pd.DataFrame] = {}

    def ref_loader(output_name: str) -> pd.DataFrame | None:
        if output_name not in current:
            current[output_name], _ = read_silver(s3, f"{bucket}/silver", output_name)
        return current[output_name]

    results = {}
    for table in tables or TABLE_ORDER:
        stats = process_table(s3, bucket, table, run_ts, full_refresh, ref_loader, current)
        name = TABLE_CONFIG[table]["output_name"]
        results[name] = stats
        nullified = sum(sum(v.values()) for v in stats["fields_nullified"].values())
        metrics.emit(
            {
                "FilesRead": len(stats["files_read"]),
                "RowsBronze": stats["rows_bronze"],
                "RowsRemoved": stats["rows_removed_pk"]
                + stats["rows_removed_fk"]
                + stats["rows_removed_filter"],
                "FieldsNullified": nullified,
                "RowsSilver": stats["rows_silver"],
            },
            {"Layer": LAYER, "Entity": name},
        )
    return {"run_ts": run_ts.isoformat(), "full_refresh": full_refresh, "tables": results}


def handler(event: dict | None = None, context: Any = None) -> dict[str, Any]:
    """Evento opcional: ``{"full_refresh": true}`` e ``{"tables": ["erp_ov_cabe", ...]}``."""
    event = event or {}
    result = run_silver(
        s3io.client(),
        os.environ["S3_BUCKET"],
        full_refresh=bool(event.get("full_refresh")),
        tables=event.get("tables"),
    )
    logger.info(json.dumps(result, default=str))
    return result
