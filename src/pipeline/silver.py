"""Lambda Silver: Bronze -> Silver com limpeza, Data Quality e quarentena.

Para cada entidade, na ordem das dependencias (clientes, produtos, pedidos, itens,
pagamentos):

1. le o Parquet novo do Bronze indicado no manifesto do Extractor;
2. limpa e tipa (``cleaning``) e separa as linhas que violam regras bloqueantes
   (quarentena, com o motivo em ``_dq_motivo``);
3. faz o merge com a Silver existente: snapshot substitui (dimensoes) e
   incremental faz upsert pela chave, mantendo a extracao mais recente (fatos);
4. grava ``silver/<entidade>/data.parquet`` no schema do contrato.

Regras bloqueantes (quarentena) x avisos (so metrica):

- Bloqueantes: chave nula, data do pedido invalida, cliente/pedido/produto
  inexistente, item sem produto ou com quantidade <= 0, valor negativo.
- Avisos: e-mail/documento nulos, data ambigua, dominios padronizados, pedidos
  sem pagamento e soma das parcelas diferente do total.

O status de DQ e FAIL se a quarentena de alguma entidade passar de
``DQ_MAX_QUARANTINE_RATIO`` (padrao 5%); o Step Functions interrompe o pipeline.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pandas as pd
import pyarrow as pa

from pipeline import cleaning, contracts, metrics, s3io

LAYER = "silver"
BRONZE_PREFIX = "rds_erp_ecommerce"
DEFAULT_MAX_QUARANTINE_RATIO = 0.05
PAYMENT_TOLERANCE = Decimal("0.05")


@dataclass
class Transformed:
    clean: pd.DataFrame
    quarantine: pd.DataFrame
    checks: dict[str, int] = field(default_factory=dict)


def _lineage(raw: pd.DataFrame) -> dict[str, Any]:
    ingested = pd.to_datetime(raw["_ingested_at"], utc=True).dt.tz_localize(None)
    return {"_run_id": raw["_run_id"], "_ingested_at": ingested}


def _split(raw: pd.DataFrame, clean: pd.DataFrame, reasons: list[list[str]]) -> Transformed:
    """Separa as linhas com motivo de rejeicao (quarentena) das validas."""
    motivo = pd.Series([";".join(r) for r in reasons], index=raw.index, dtype="object")
    rejected = motivo != ""
    quarantine = raw.loc[rejected].copy()
    quarantine["_dq_motivo"] = motivo[rejected]
    return Transformed(clean.loc[~rejected].reset_index(drop=True), quarantine)


def _ids(frame: pd.DataFrame | None, column: str) -> set:
    if frame is None or frame.empty:
        return set()
    return set(frame[column].dropna().astype(int))


def _changed(raw: pd.Series, final: pd.Series) -> int:
    return int(sum(1 for a, b in zip(raw, final, strict=True) if cleaning.clean_text(a) != b))


def transform_clientes(raw: pd.DataFrame, ctx: dict[str, pd.DataFrame]) -> Transformed:
    dates = [cleaning.parse_date(v, slash_order="DMY") for v in raw["dt_cad"]]
    clean = pd.DataFrame(
        {
            "id_cliente": raw["cod_clie"],
            "nome": [cleaning.clean_text(v) for v in raw["nm_clie"]],
            "email": [cleaning.clean_email(v) for v in raw["ds_email"]],
            "documento": [cleaning.only_digits(v) for v in raw["nr_cpfcnpj"]],
            "tipo_pessoa": [
                cleaning.TIPOS_PESSOA.get(cleaning.normalize_code(v)) for v in raw["tp_pessoa"]
            ],
            "data_cadastro": [d.value for d in dates],
            "uf": [cleaning.normalize_code(v) for v in raw["cd_uf"]],
            "cidade": [cleaning.clean_text(v) for v in raw["nm_cidade"]],
            "ativo": raw["st_ativo"].fillna(0).astype(int) == 1,
            **_lineage(raw),
        }
    )
    reasons = [["id_nulo"] if cleaning.is_missing(v) else [] for v in raw["cod_clie"]]
    result = _split(raw, clean, reasons)
    result.checks = {
        "email_nulo_ou_invalido": int(clean["email"].isna().sum()),
        "documento_nulo": int(clean["documento"].isna().sum()),
        "data_invalida": sum(d.status == "invalid" for d in dates),
    }
    return result


def transform_produtos(raw: pd.DataFrame, ctx: dict[str, pd.DataFrame]) -> Transformed:
    canonical = cleaning.canonical_categories(list(raw["cd_categ"]), list(raw["ds_categ"]))
    codes = [cleaning.normalize_code(v) for v in raw["cd_categ"]]
    categories = [canonical.get(c) for c in codes]
    dates = [cleaning.parse_date(v, slash_order="DMY") for v in raw["dt_cad"]]
    clean = pd.DataFrame(
        {
            "id_produto": raw["cod_prod"],
            "descricao": [cleaning.clean_text(v) for v in raw["ds_prod"]],
            "codigo_categoria": codes,
            "categoria": categories,
            "preco": raw["vl_preco"],
            "custo": raw["vl_custo"],
            "estoque": raw["qt_estq"],
            "sku": [cleaning.clean_text(v) for v in raw["cd_sku"]],
            "data_cadastro": [d.value for d in dates],
            "ativo": raw["st_ativo"].fillna(0).astype(int) == 1,
            **_lineage(raw),
        }
    )
    reasons = []
    for pk, preco in zip(raw["cod_prod"], raw["vl_preco"], strict=True):
        motivo = []
        if cleaning.is_missing(pk):
            motivo.append("id_nulo")
        if not cleaning.is_missing(preco) and Decimal(str(preco)) < 0:
            motivo.append("preco_negativo")
        reasons.append(motivo)
    result = _split(raw, clean, reasons)
    result.checks = {
        "categoria_padronizada": _changed(raw["ds_categ"], clean["categoria"]),
        "data_invalida": sum(d.status == "invalid" for d in dates),
    }
    return result


def transform_pedidos(raw: pd.DataFrame, ctx: dict[str, pd.DataFrame]) -> Transformed:
    order_dates = [cleaning.parse_date(v) for v in raw["dt_ov"]]
    pay_dates = [cleaning.parse_date(v) for v in raw["dt_pgto"]]
    canais = [cleaning.normalize_domain(v, cleaning.CANAIS) for v in raw["cd_canal"]]
    formas = [cleaning.normalize_domain(v, cleaning.FORMAS_PAGAMENTO) for v in raw["cd_pgto"]]
    clean = pd.DataFrame(
        {
            "id_pedido": raw["nr_ov"],
            "id_cliente": raw["cod_clie"],
            "data_pedido": [d.value for d in order_dates],
            "data_ambigua": [d.status == "ambiguous" for d in order_dates],
            "valor_total": raw["vl_tot"],
            "valor_desconto": raw["vl_desc"],
            "valor_frete": raw["vl_frete"],
            "status": [cleaning.normalize_code(v) for v in raw["cd_status"]],
            "canal": [c for c, _ in canais],
            "forma_pagamento": [f for f, _ in formas],
            "data_pagamento": [d.value for d in pay_dates],
            "parcelas": raw["nr_parcelas"],
            **_lineage(raw),
        }
    )
    clientes = _ids(ctx.get("clientes"), "id_cliente")
    reasons = []
    for pk, cliente, parsed in zip(raw["nr_ov"], raw["cod_clie"], order_dates, strict=True):
        motivo = []
        if cleaning.is_missing(pk):
            motivo.append("id_nulo")
        if parsed.value is None:
            motivo.append("data_pedido_invalida")
        if cleaning.is_missing(cliente) or int(cliente) not in clientes:
            motivo.append("cliente_inexistente")
        reasons.append(motivo)
    result = _split(raw, clean, reasons)
    result.checks = {
        "data_ambigua": sum(d.status == "ambiguous" for d in order_dates),
        "canal_padronizado": _changed(raw["cd_canal"], clean["canal"]),
        "forma_pagamento_padronizada": _changed(raw["cd_pgto"], clean["forma_pagamento"]),
        "dominio_desconhecido": sum(not ok for _, ok in canais + formas),
    }
    return result


def transform_itens_pedido(raw: pd.DataFrame, ctx: dict[str, pd.DataFrame]) -> Transformed:
    clean = pd.DataFrame(
        {
            "id_item": raw["id_item"],
            "id_pedido": raw["nr_ov"],
            "id_produto": raw["cod_prod"],
            "quantidade": raw["qt_item"],
            "valor_unitario": raw["vl_unit"],
            "valor_total": raw["vl_tot_item"],
            "valor_desconto": raw["vl_desc_item"],
            "sequencia": raw["nr_seq"],
            **_lineage(raw),
        }
    )
    pedidos = _ids(ctx.get("pedidos"), "id_pedido")
    produtos = _ids(ctx.get("produtos"), "id_produto")
    reasons = []
    for pk, pedido, produto, qtd in zip(
        raw["id_item"], raw["nr_ov"], raw["cod_prod"], raw["qt_item"], strict=True
    ):
        motivo = []
        if cleaning.is_missing(pk):
            motivo.append("id_nulo")
        if cleaning.is_missing(pedido) or int(pedido) not in pedidos:
            motivo.append("pedido_inexistente")
        if cleaning.is_missing(produto):
            motivo.append("produto_nulo")
        elif int(produto) not in produtos:
            motivo.append("produto_inexistente")
        if cleaning.is_missing(qtd) or int(qtd) <= 0:
            motivo.append("quantidade_invalida")
        reasons.append(motivo)
    return _split(raw, clean, reasons)


def transform_pagamentos(raw: pd.DataFrame, ctx: dict[str, pd.DataFrame]) -> Transformed:
    dates = [cleaning.parse_date(v) for v in raw["dt_pgto"]]
    formas = [cleaning.normalize_domain(v, cleaning.FORMAS_PAGAMENTO) for v in raw["cd_pgto"]]
    clean = pd.DataFrame(
        {
            "id_pagamento": raw["id_pgto"],
            "id_pedido": raw["nr_ov"],
            "forma_pagamento": [f for f, _ in formas],
            "valor": raw["vl_pgto"],
            "data_pagamento": [d.value for d in dates],
            "status": [cleaning.normalize_code(v) for v in raw["cd_status_pgto"]],
            "nsu": [cleaning.clean_text(v) for v in raw["cd_nsu"]],
            "parcela": raw["nr_parcela"],
            **_lineage(raw),
        }
    )
    pedidos = _ids(ctx.get("pedidos"), "id_pedido")
    reasons = []
    for pk, pedido, valor in zip(raw["id_pgto"], raw["nr_ov"], raw["vl_pgto"], strict=True):
        motivo = []
        if cleaning.is_missing(pk):
            motivo.append("id_nulo")
        if cleaning.is_missing(pedido) or int(pedido) not in pedidos:
            motivo.append("pedido_inexistente")
        if cleaning.is_missing(valor) or Decimal(str(valor)) < 0:
            motivo.append("valor_invalido")
        reasons.append(motivo)
    result = _split(raw, clean, reasons)
    result.checks = {
        "forma_pagamento_padronizada": _changed(raw["cd_pgto"], clean["forma_pagamento"]),
        "dominio_desconhecido": sum(not ok for _, ok in formas),
    }
    return result


@dataclass(frozen=True)
class Entity:
    name: str
    source: str
    primary_key: str
    snapshot: bool
    transform: Callable[[pd.DataFrame, dict[str, pd.DataFrame]], Transformed]


ENTITIES: tuple[Entity, ...] = (
    Entity("clientes", "erp_hp_clie", "id_cliente", True, transform_clientes),
    Entity("produtos", "erp_it_prod", "id_produto", True, transform_produtos),
    Entity("pedidos", "erp_ov_cabe", "id_pedido", False, transform_pedidos),
    Entity("itens_pedido", "erp_ov_item", "id_item", False, transform_itens_pedido),
    Entity("pagamentos", "erp_fn_pgto", "id_pagamento", False, transform_pagamentos),
)


def silver_key(entity: str) -> str:
    return f"{entity}/data.parquet"


def merge(entity: Entity, existing: pd.DataFrame | None, new: pd.DataFrame) -> pd.DataFrame:
    """Snapshot substitui; incremental faz upsert pela chave (extracao mais recente vence)."""
    if entity.snapshot and not new.empty:
        frames = [new]
    else:
        frames = [f for f in (existing, new) if f is not None and not f.empty]
    if not frames:
        return new
    combined = pd.concat(frames, ignore_index=True) if len(frames) > 1 else frames[0]
    combined = combined.sort_values("_ingested_at", kind="stable")
    combined = combined.drop_duplicates(entity.primary_key, keep="last")
    return combined.sort_values(entity.primary_key).reset_index(drop=True)


def _read_bronze(s3, bucket: str, entity: Entity, manifest: dict, full_refresh: bool):
    if full_refresh:
        keys = s3io.list_keys(s3, bucket, f"{BRONZE_PREFIX}/{entity.source}/", ".parquet")
    else:
        key = manifest.get("tables", {}).get(entity.source, {}).get("key")
        keys = [key] if key else []
    if not keys:
        return None
    frames = [s3io.read_parquet(s3, bucket, k).to_pandas() for k in keys]
    raw = pd.concat(frames, ignore_index=True) if len(frames) > 1 else frames[0]
    if entity.snapshot and full_refresh:  # so o snapshot mais recente vale
        raw = raw.loc[raw["_ingested_at"] == raw["_ingested_at"].max()]
    return raw.reset_index(drop=True)


def _read_silver(s3, bucket: str, entity: Entity) -> pd.DataFrame | None:
    key = silver_key(entity.name)
    if not s3io.exists(s3, bucket, key):
        return None
    return s3io.read_parquet(s3, bucket, key).to_pandas()


def cross_checks(ctx: dict[str, pd.DataFrame]) -> dict[str, int]:
    """Avisos que cruzam entidades, calculados sobre a Silver final."""
    pedidos, pagamentos = ctx.get("pedidos"), ctx.get("pagamentos")
    if pedidos is None or pedidos.empty:
        return {}
    pagos = pagamentos if pagamentos is not None else pd.DataFrame(columns=["id_pedido", "valor"])
    soma = {}
    for pedido, valor in zip(pagos["id_pedido"], pagos["valor"], strict=True):
        soma[int(pedido)] = soma.get(int(pedido), Decimal(0)) + Decimal(str(valor))
    sem_pagamento = divergentes = 0
    for pedido, total in zip(pedidos["id_pedido"], pedidos["valor_total"], strict=True):
        if int(pedido) not in soma:
            sem_pagamento += 1
        elif abs(soma[int(pedido)] - Decimal(str(total))) > PAYMENT_TOLERANCE:
            divergentes += 1
    return {"pedidos_sem_pagamento": sem_pagamento, "pagamento_divergente_do_total": divergentes}


def run(
    s3,
    bronze_bucket: str,
    silver_bucket: str,
    manifest: dict,
    *,
    full_refresh: bool = False,
    max_quarantine_ratio: float = DEFAULT_MAX_QUARANTINE_RATIO,
    now: datetime | None = None,
) -> dict[str, Any]:
    run_id = manifest.get("run_id") or f"manual-{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    ctx: dict[str, pd.DataFrame] = {}
    report: dict[str, Any] = {}
    status = "PASS"
    for entity in ENTITIES:
        existing = None if full_refresh else _read_silver(s3, silver_bucket, entity)
        raw = _read_bronze(s3, bronze_bucket, entity, manifest, full_refresh)
        if raw is None or raw.empty:
            final = existing
            outcome = Transformed(pd.DataFrame(), pd.DataFrame())
            rows_in = 0
        else:
            outcome = entity.transform(raw, ctx)
            final = merge(entity, existing, outcome.clean)
            rows_in = len(raw)
            table = contracts.to_arrow(final, LAYER, entity.name)
            s3io.put_parquet(s3, silver_bucket, silver_key(entity.name), table)
            # Volta do schema do contrato: as proximas entidades usam os tipos finais.
            final = table.to_pandas()
        if not outcome.quarantine.empty:
            s3io.put_parquet(
                s3,
                silver_bucket,
                f"_quarantine/{entity.name}/run_id={run_id}/data.parquet",
                pa.Table.from_pandas(outcome.quarantine, preserve_index=False),
            )
        ctx[entity.name] = final if final is not None else pd.DataFrame()
        quarantined = len(outcome.quarantine)
        ratio = quarantined / rows_in if rows_in else 0.0
        if ratio > max_quarantine_ratio:
            status = "FAIL"
        report[entity.name] = {
            "rows_in": rows_in,
            "rows_quarantined": quarantined,
            "rows_total": len(ctx[entity.name]),
            "quarantine_ratio": round(ratio, 4),
            "quarantine_reasons": (
                outcome.quarantine["_dq_motivo"].value_counts().to_dict() if quarantined else {}
            ),
            "checks": outcome.checks,
        }
        metrics.emit(
            {
                "RowsIn": rows_in,
                "RowsQuarantined": quarantined,
                "RowsTotal": len(ctx[entity.name]),
                "QuarantineRatio": ratio,
                **{f"Check_{k}": v for k, v in outcome.checks.items()},
            },
            {"Layer": LAYER, "Entity": entity.name},
        )

    cross = cross_checks(ctx)
    metrics.emit({f"Check_{k}": v for k, v in cross.items()}, {"Layer": LAYER, "Entity": "_cross"})
    metrics.emit({"DQFailed": int(status == "FAIL")}, {"Layer": LAYER})
    result = {
        "run_id": run_id,
        "silver_bucket": silver_bucket,
        "dq_status": status,
        "max_quarantine_ratio": max_quarantine_ratio,
        "entities": report,
        "cross_checks": cross,
        "processed_at": (now or datetime.now(UTC)).isoformat(),
    }
    result["report_key"] = f"_dq/reports/{run_id}.json"
    s3io.put_json(s3, silver_bucket, result["report_key"], result)
    return result


def handler(event: dict | None = None, context: Any = None) -> dict[str, Any]:
    """Evento: o manifesto do Extractor. ``{"full_refresh": true}`` reprocessa todo o Bronze."""
    event = event or {}
    return run(
        s3io.client(),
        event.get("bronze_bucket") or os.environ["BRONZE_BUCKET"],
        os.environ["SILVER_BUCKET"],
        event,
        full_refresh=bool(event.get("full_refresh")),
        max_quarantine_ratio=float(
            os.environ.get("DQ_MAX_QUARANTINE_RATIO", DEFAULT_MAX_QUARANTINE_RATIO)
        ),
    )
