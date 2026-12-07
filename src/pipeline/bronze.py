"""Lambda Bronze: promove a zona de pouso (raw/) para o Bronze, so se o arquivo passar no contrato.

O Extractor e a unica peca com acesso ao RDS e so consegue escrever em ``raw/``
(ADR 0008). Nada le o raw/ alem desta funcao, que confere cada arquivo do
manifesto antes de copia-lo para o Bronze:

- schema exato do contrato ``contracts/bronze.json`` (nomes e tipos, sem colunas
  a mais ou a menos): uma mudanca no banco de origem nao entra no lake em silencio;
- quantidade de linhas igual a informada pelo Extractor (arquivo integro);
- chave primaria sem nulos e sem duplicatas.

A promocao e tudo ou nada: se qualquer tabela falhar, nenhuma e copiada, a
execucao falha (o Step Functions notifica o SNS) e o arquivo fica no raw/ para
investigacao. O Bronze usa a mesma chave relativa do raw/.
"""

from __future__ import annotations

import os
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc

from pipeline import contracts, metrics, s3io

LAYER = "bronze"


class ContractViolation(Exception):
    """Algum arquivo do raw/ nao bate com o contrato do Bronze."""


def validate(table_name: str, table: pa.Table, expected_rows: int) -> list[str]:
    """Lista os problemas do arquivo (vazia = pode promover)."""
    contract = contracts.table_contract(LAYER, table_name)
    expected = {f.name: f.type for f in contracts.arrow_schema(LAYER, table_name)}
    actual = {f.name: f.type for f in table.schema}
    problems = []
    missing = sorted(expected.keys() - actual.keys())
    extra = sorted(actual.keys() - expected.keys())
    if missing:
        problems.append(f"colunas ausentes {missing}")
    if extra:
        problems.append(f"colunas nao previstas {extra}")
    for name in sorted(expected.keys() & actual.keys()):
        if expected[name] != actual[name]:
            problems.append(f"{name}: tipo {actual[name]}, esperado {expected[name]}")
    if table.num_rows != expected_rows:
        problems.append(f"{table.num_rows} linhas no arquivo, {expected_rows} no manifesto")
    pk = contract["primary_key"]
    if pk in actual:
        column = table.column(pk)
        if column.null_count:
            problems.append(f"{column.null_count} chave(s) {pk} nula(s)")
        if pc.count_distinct(column).as_py() != table.num_rows - column.null_count:
            problems.append(f"chave {pk} duplicada")
    return problems


def run(s3, raw_location: str, bronze_location: str, manifest: dict) -> dict[str, Any]:
    run_id = manifest.get("run_id")
    loaded: dict[str, pa.Table] = {}
    violations: dict[str, list[str]] = {}
    for name, info in manifest.get("tables", {}).items():
        if not info.get("key"):  # sem linhas novas nesta execucao
            continue
        if name not in contracts.load(LAYER)["tables"]:
            violations[name] = ["tabela fora do contrato do Bronze"]
            continue
        table = s3io.read_parquet(s3, raw_location, info["key"])
        problems = validate(name, table, int(info.get("rows", -1)))
        if problems:
            violations[name] = problems
        else:
            loaded[name] = table

    metrics.emit({"ContractViolations": len(violations)}, {"Layer": LAYER})
    if violations:
        print({"run_id": run_id, "violations": violations})
        raise ContractViolation(f"Arquivos do raw/ fora do contrato (nada promovido): {violations}")

    tables = {}
    for name, info in manifest.get("tables", {}).items():
        promoted = dict(info)
        if name in loaded:
            promoted["bytes"] = s3io.put_parquet(s3, bronze_location, info["key"], loaded[name])
            metrics.emit({"RowsPromoted": loaded[name].num_rows}, {"Layer": LAYER, "Entity": name})
        tables[name] = promoted
    return {
        **{k: v for k, v in manifest.items() if k != "tables"},
        "raw_bucket": raw_location,
        "bronze_bucket": bronze_location,
        "tables": tables,
    }


def handler(event: dict | None = None, context: Any = None) -> dict[str, Any]:
    """Evento: o manifesto do Extractor. Saida: o mesmo manifesto, apontando para o Bronze."""
    event = event or {}
    return run(
        s3io.client(),
        event.get("raw_bucket") or os.environ["RAW_BUCKET"],
        os.environ["BRONZE_BUCKET"],
        event,
    )
