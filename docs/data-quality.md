# Camada Silver e Data Quality

A Lambda `lambda_silver` ([`src/pipeline/lambda_extract_silver/silver.py`](../src/pipeline/lambda_extract_silver/silver.py)) lê os CSVs novos do Bronze e grava Parquet em `silver/`. Os dados saem limpos, tipados, deduplicados e com nomes de negócio. As regras de cada tabela estão em [`silver_config.py`](../src/pipeline/lambda_extract_silver/silver_config.py), e nomes e tipos no contrato [`silver.json`](../src/pipeline/contracts/silver.json). As decisões estão no [ADR 0011](adr/0011-silver-dirigida-por-configuracao.md), e os problemas tratados vêm da [EDA do Bronze](eda/eda-bronze-2026-12-07.md).

## Tabelas

| Silver | Origem | Chave | Modo | Partição |
|---|---|---|---|---|
| `clientes` | `erp_hp_clie` | `id_cliente` | Snapshot: o arquivo mais recente substitui a tabela | — |
| `produtos` | `erp_it_prod` | `id_produto` | Snapshot | — |
| `pagamentos` | `erp_fn_pgto` | `id_pagamento` | Upsert pela chave | `data_pagamento` (`year`/`month`; sem data = `year=0/month=00`) |
| `pedidos` | `erp_ov_cabe` | `id_pedido` | Upsert pela chave | `data_pedido` |
| `itens_pedido` | `erp_ov_item` | `id_item` | Upsert pela chave | — |

A ordem importa: as flags entre tabelas leem a Silver das anteriores.

## Limpeza (o campo é corrigido ou anulado; a linha fica)

| Problema | Tratamento | Achado |
|---|---|---|
| Datas em texto: `AAAA-MM-DD`, `DD-MM-AAAA` e com barra | Viram `date`. Com barra, se um lado passa de 12 o formato é deduzido. Data inválida vira nulo | EDA-002 |
| Barra ambígua (ex.: `03/04/2024`) | Pedidos e pagamentos: lida como `MM/DD` e marcada em `data_ambigua`. Cadastros: `DD/MM` | EDA-002 |
| `'NULL'` como texto e vazio | Nulo de verdade, em todas as colunas | EDA-010 |
| E-mail | Minúsculas; nulo se não for um e-mail | — |
| CPF/CNPJ | Só dígitos; nulo se o tamanho não bate com o tipo (11 PF, 14 PJ). Dígito verificador inválido vira a flag `documento_dv_invalido` | EDA-011 |
| Categoria com grafias variadas | A grafia mais frequente do `codigo_categoria` | EDA-009 |
| Canal (`website`, `App Mobile`, `APP_MOBIL`) | `WEBSITE` ou `APP_MOBILE` | EDA-003 |
| Forma de pagamento (`pix`, `Cartao Credito`...) | `PIX`, `CARTAO_CREDITO`, `CARTAO_DEBITO` ou `BOLETO` | EDA-003 |
| Valor fora do domínio depois de normalizado | Nulo (sem fallback) | — |
| Tipo pessoa `F`/`J`, ativo `1`/`0`, UF | `PF`/`PJ`, booleano, uma das 27 UFs | — |
| Preço, custo ou valor negativo | Nulo | — |

## Flags (a linha fica e o fato é sinalizado)

| Tabela | Flag | Regra | Achado |
|---|---|---|---|
| `pedidos` | `sem_pagamento` | Nenhuma linha em `pagamentos`; a Gold cruza com o status | EDA-001, EDA-012 |
| `pedidos` | `pedido_antes_do_cadastro` | `data_pedido` anterior a `data_cadastro` do cliente | EDA-005 |
| `pedidos` | `desconto_maior_que_total` | `valor_desconto > valor_total` | EDA-007 |
| `pedidos` / `pagamentos` | `parcelas_em_boleto` / `parcela_em_boleto` | Boleto com mais de uma parcela | EDA-006 |
| `pedidos` | `cliente_inexistente` | `id_cliente` ausente em `clientes` | — |
| `itens_pedido` | `pedido_inexistente`, `produto_inexistente` | Referência ausente | — |
| `clientes` | `documento_dv_invalido` | Dígito verificador não confere | EDA-011 |
| `pedidos` / `pagamentos` | `data_ambigua` | Data com barra ambígua | EDA-002 |

**Na Gold, e não na Silver:** a soma das parcelas contra o total do pedido, com tolerância de R$ 0,05 (EDA-008). É uma agregação entre tabelas.

## Remoções (último recurso)

| Tabela | Regra | Motivo |
|---|---|---|
| Todas | Chave nula | Sem identidade, não há como deduplicar |
| `itens_pedido` | `id_produto` nulo ou `quantidade <= 0` | Item sem produto, com quantidade e valor zero, não representa venda (EDA-004) |

## Log de qualidade

Toda remoção e toda anulação vão para `silver/data_quality_log/table_name=<tabela>/year=<ano>/month=<mês>/` (data da execução). A tabela no Athena é `silver.data_quality_log`, com as colunas:
- `run_timestamp`;
- `source_s3_key`: arquivo do Bronze;
- `row_original`: JSON da linha com os nomes Silver e os valores originais;
- `validation_step`;
- `field_name` e `field_value`;
- `action_taken`: `row_removed` ou `field_nullified`.

```sql
SELECT table_name, validation_step, field_name, action_taken, count(*) AS linhas
FROM silver.data_quality_log
GROUP BY 1, 2, 3, 4 ORDER BY 1, 5 DESC;
```

## Execução e métricas

- **Incremental:** só arquivos do Bronze mais novos que o watermark (`silver/_control/watermarks/<tabela>.json`). Uma segunda execução sem arquivo novo não muda nada.
- **Evento:** `{"full_refresh": true}` reconstrói tudo a partir do Bronze. `{"tables": ["erp_ov_cabe"]}` limita as tabelas.
- **Retorno, por tabela:** `files_read`, `rows_bronze`, `rows_after_dedup`, `rows_removed_pk`, `rows_removed_fk`, `rows_removed_filter`, `fields_nullified` (por coluna e motivo), `date_parse_failures`, `ambiguous_dates`, `flags`, `rows_silver`, `unexpected_columns`, `s3_keys` e `dq_log_key`.
- **CloudWatch:** métricas EMF no namespace `EcomDataPlatform` (`FilesRead`, `RowsBronze`, `RowsRemoved`, `FieldsNullified` e `RowsSilver` por `Entity`), sem dados pessoais.

**Medido no RDS em 08/12/2026** (primeira execução na AWS): 1485 → 1480 itens, com os 5 removidos no log; 11 pedidos `sem_pagamento` (7 PAGO, 2 DEVOLVIDO, 1 CANCELADO e 1 PENDENTE); 194 `pedido_antes_do_cadastro`; 1 `desconto_maior_que_total`; 60 `parcelas_em_boleto`; 69 pedidos com data ambígua; 48 de 49 clientes com `documento_dv_invalido`; nenhuma chave duplicada.

**Referência medida no OLTP do Docker** (as quantidades variam a cada carga do gerador):
- 5 itens removidos;
- 15 pedidos `sem_pagamento`;
- 192 `pedido_antes_do_cadastro`;
- 1 `desconto_maior_que_total`;
- 62 pedidos e 164 pagamentos com data ambígua;
- 48 de 48 documentos com `documento_dv_invalido` (dados sintéticos).
