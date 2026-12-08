# ADR 0011: Silver dirigida por configuração, incremental e com log de qualidade

- **Status:** Aceita
- **Data:** 2026-12-08
- **Contexto do pedido:** [`prompts/transform_datalake_silver.md`](../../prompts/transform_datalake_silver.md), issue #9

## Contexto

Com o SAM ([ADR 0009](0009-sam-no-lugar-do-terraform.md)), o Bronze é um CSV por tabela e por execução da extração (`bronze/<tabela>/<tabela>_<AAAAMMDD_HHMMSS>.csv`). Cada arquivo é um snapshot completo, todo em texto. A Silver antiga (`src/pipeline/silver.py` do desenho com Terraform) lia Parquet do Bronze, tinha uma função de transformação por tabela e mandava linhas para uma quarentena. Ela nunca foi publicada.

A análise exploratória do Bronze ([EDA](../eda/eda-bronze-2026-12-07.md)) mediu os problemas que a Silver precisa tratar (EDA-001 a EDA-017).

## Decisão

**Uma Lambda, regras em configuração.**
- `lambda_silver` (handler `pipeline.lambda_extract_silver.silver.handler`) é um motor genérico de etapas: renomear, `'NULL'` em texto, chave nula, deduplicação, datas, domínios, valores canônicos, tipos, formatos, FK obrigatória, filtros, flags da linha e flags entre tabelas.
- As diferenças entre tabelas ficam todas em [`silver_config.py`](../../src/pipeline/lambda_extract_silver/silver_config.py) (`TABLE_CONFIG`). As condições são estruturadas, sem `eval`.
- Nomes e tipos vêm do contrato [`silver.json`](../../src/pipeline/contracts/silver.json). Um teste garante que o config, o contrato e as DDLs do Athena não divergem.

**Remover a linha é o último recurso.**
- Dado inválido **anula o campo** (e-mail, documento com tamanho errado, data inválida, valor fora do domínio, preço negativo).
- Fatos de negócio suspeitos viram **flag**:
  - `sem_pagamento`, `pedido_antes_do_cadastro`, `desconto_maior_que_total` e `parcelas_em_boleto` em pedidos;
  - `parcela_em_boleto` em pagamentos;
  - `documento_dv_invalido` em clientes.
- Só sai da Silver o item sem produto, com quantidade e valor zero (EDA-004), além de linhas sem chave.
- Flags entre tabelas **nunca removem** linha; a Gold decide.

**Log de qualidade no lugar da quarentena.**
- Toda linha removida e todo campo anulado vão para `silver/data_quality_log/table_name=/year=/month=/`, com a linha original já com os nomes Silver, a etapa, o campo, o valor e a ação.
- O log é consultável no Athena (`silver.data_quality_log`). Uma falha ao gravá-lo vai para o CloudWatch e não bloqueia a Silver.

**Incremental e idempotente.**
- Um watermark por tabela (`silver/_control/watermarks/<tabela>.json`) guarda o último arquivo processado. Só arquivos mais novos são lidos, e o watermark avança depois da gravação.
- **Modo `snapshot`** (`clientes`, `produtos`): o arquivo mais recente substitui a tabela.
- **Modo `upsert`** (`pagamentos`, `pedidos`, `itens_pedido`): junta pela chave com o que já está na Silver, e vence a extração mais recente. Nas tabelas particionadas por `year`/`month`, só são regravadas as partições afetadas, incluindo a antiga quando a data de uma linha muda.
- O arquivo novo é gravado antes do antigo ser apagado, e reprocessar não duplica.
- Linhas sem a data de partição vão para `year=0/month=00`.
- `{"full_refresh": true}` reconstrói tudo a partir do Bronze.

**Infra e catálogo.**
- O código de cada Lambda fica numa pasta própria dentro de `src/pipeline/`: `lambda_extract_bronze/` (extração, com o próprio `requirements.txt` e `CodeUri` só da pasta) e `lambda_extract_silver/` (`silver.py` + `silver_config.py`). Os módulos compartilhados (`cleaning`, `s3io`, `metrics` e os contratos em `contracts/`) ficam na raiz do pacote, por isso a Silver usa `CodeUri: ../../src`.
- pandas e pyarrow vêm da layer gerenciada AWS SDK for pandas (3.18.0).
- A Lambda roda fora da VPC (sem custo de endpoint).
- O IAM dá leitura em `bronze/*`, leitura, escrita e exclusão em `silver/*`, e listagem só nesses prefixos.
- O log group tem retenção de 14 dias.
- O catálogo `silver` vem de DDL ([`sql/athena/silver/`](../../sql/athena/silver/)) com *partition projection*, sem crawler e sem `MSCK REPAIR`.

**Legado.** Saem `extractor.py`, `bronze.py` e `contracts/bronze.json` (zona `raw/`, já suspensa). A Gold antiga fica até o porte (#10), com os testes suspensos.

## Ajuste em relação ao plano

O plano previa anular o CPF/CNPJ com dígito verificador inválido. Medido no OLTP, **48 dos 48** documentos preenchidos falham no dígito: são sintéticos. Anular apagaria todos. Por isso, o tamanho incoerente com o tipo de pessoa anula o campo, e o dígito verificador inválido só vira a flag `documento_dv_invalido`.

## Alternativas consideradas

- **Uma função por tabela (a Silver antiga):** mais direta, mas cada regra nova exige código, e as regras ficam espalhadas.
- **Quarentena em vez de anular:** perde a linha inteira por causa de um campo. O log preserva o valor original sem tirar a linha da análise.
- **Glue Crawler ou Glue Job:** cobram por execução ou por DPU. As DDLs versionadas fazem o mesmo trabalho sem custo.

## Consequências

- **Volume:** o upsert lê a tabela inteira da Silver a cada execução. Com kB de volume isso é irrelevante. Com volume grande, a leitura deve se restringir às partições afetadas.
- **Flags em linhas antigas:** as flags entre tabelas de linhas que não chegaram de novo pelo Bronze não são recalculadas quando a tabela de referência muda. Com a extração em snapshot completo (#8), toda execução recalcula tudo.
- **Mudanças de schema:** mudança no schema da origem exige atualizar o contrato e o config no mesmo PR. Coluna nova no Bronze aparece em `unexpected_columns` nas métricas.
