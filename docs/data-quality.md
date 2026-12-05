# Camada Silver e Data Quality

A Lambda Silver (`src/pipeline/silver.py`) transforma o Bronze bruto em tabelas limpas, tipadas e deduplicadas, no schema dos contratos em [`src/pipeline/contracts/silver.json`](../src/pipeline/contracts/silver.json). As inconsistências tratadas são as que o OLTP gera de propósito ([`sql/oltp/README.md`](../sql/oltp/README.md)).

## Entidades

| Silver | Origem | Chave | Merge |
|---|---|---|---|
| `clientes` | `erp_hp_clie` | `id_cliente` | Snapshot: substitui tudo |
| `produtos` | `erp_it_prod` | `id_produto` | Snapshot: substitui tudo |
| `pedidos` | `erp_ov_cabe` | `id_pedido` | Upsert pela chave (extração mais recente vence) |
| `itens_pedido` | `erp_ov_item` | `id_item` | Upsert pela chave |
| `pagamentos` | `erp_fn_pgto` | `id_pagamento` | Upsert pela chave |

A ordem importa: as verificações de integridade referencial de cada entidade usam a Silver já final das anteriores. Reprocessar o mesmo Bronze é idempotente.

## Limpeza

| Problema no OLTP | Tratamento |
|---|---|
| Datas em texto: `AAAA-MM-DD`, `DD-MM-AAAA`, `MM/DD/AAAA`, `DD/MM/AAAA` | Convertidas para `date`. Com barra, se um dos lados passa de 12 o formato é deduzido |
| Barra ambígua (ex.: `03/04/2024`) | Pedidos e pagamentos: lida como `MM/DD` (formato dominante do gerador) e marcada em `data_ambigua`. Cadastros: lida como `DD/MM` |
| `'NULL'` como texto | Vira nulo de verdade (todas as colunas de texto) |
| E-mail inválido ou com caixa mista | Minúsculas; nulo se não for um e-mail |
| CPF/CNPJ formatado | Só dígitos |
| Categoria com caixa e acento variados | Grafia mais frequente do `cd_categ` (empate: a acentuada) |
| Canal (`website`, `App Mobile`, `APP_MOBIL`...) | `WEBSITE` ou `APP_MOBILE` |
| Forma de pagamento (`pix`, `Cartao Credito`...) | `PIX`, `CARTAO_CREDITO`, `CARTAO_DEBITO` ou `BOLETO` |
| `tp_pessoa` `F`/`J` e `st_ativo` `1`/`0` | `PF`/`PJ` e booleano |

## Regras de qualidade

**Bloqueantes** (a linha vai para `s3://<silver>/_quarantine/<entidade>/run_id=<id>/` com o motivo em `_dq_motivo`):

| Entidade | Regra |
|---|---|
| Todas | Chave primária nula |
| `produtos` | Preço negativo |
| `pedidos` | Data do pedido inválida; cliente inexistente |
| `itens_pedido` | Produto nulo ou inexistente; quantidade <= 0; pedido inexistente |
| `pagamentos` | Valor nulo ou negativo; pedido inexistente |

**Avisos** (só métricas; a linha segue para a Silver): e-mail nulo ou inválido, documento nulo, data inválida em cadastros, data ambígua, valores de domínio padronizados ou desconhecidos, pedidos sem pagamento e soma das parcelas diferente do total (tolerância de R$ 0,05).

Na carga de referência, os 5 itens sem produto (`cod_prod` nulo e `qt_item = 0`) vão para a quarentena e cerca de 3% dos pedidos aparecem como "sem pagamento".

## Status e métricas

- **Status:** `FAIL` se a quarentena de alguma entidade passar de `DQ_MAX_QUARANTINE_RATIO` (padrão 5%). O Step Functions interrompe o pipeline antes da Gold e notifica.
- **Relatório:** `s3://<silver>/_dq/reports/<run_id>.json`, com contagens, motivos de quarentena e avisos por entidade.
- **CloudWatch:** métricas no namespace `EcomDataPlatform` via Embedded Metric Format (sem chamada de API): `RowsIn`, `RowsQuarantined`, `RowsTotal`, `QuarantineRatio` e `Check_<aviso>` por `Layer`/`Entity`, além de `DQFailed` por `Layer`.

## Reprocessamento

`{"full_refresh": true}` no evento da Lambda reconstrói a Silver a partir de todo o Bronze (para dimensões, vale o snapshot mais recente).
