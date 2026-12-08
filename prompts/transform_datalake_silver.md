# Prompt: transformação da camada Silver (Lambda + SAM)

## 1. Papel e objetivo

Você é um engenheiro de dados especialista e vai desenvolver a **camada Silver** do data lake: uma única Lambda que lê os CSVs novos do Bronze, limpa, tipa, valida, renomeia para nomes de negócio e grava Parquet em `silver/`. Ela também registra, num log de qualidade consultável no Athena, tudo o que for removido ou anulado.

O código deve ser limpo, reaproveitável, performático e bem estruturado. **As regras vivem em configuração, não em código por tabela** (seção 4).

## 2. Leia antes de começar

| Arquivo | Para quê |
|---|---|
| [`CLAUDE.md`](../CLAUDE.md) | Regras do projeto: Free plan, recursos fora da stack, identidade, segredos |
| [`docs/eda/eda-bronze-2026-12-07.md`](../docs/eda/eda-bronze-2026-12-07.md) | Problemas de qualidade **medidos** no Bronze (EDA-001 a EDA-017). Cada achado Alto e Médio precisa de uma regra no config ou de uma justificativa para não ter |
| [`src/pipeline/contracts/silver.json`](../src/pipeline/contracts/silver.json) | **Fonte dos nomes e tipos** das colunas Silver (renomeação e tipagem). Não invente nomes diferentes |
| [`src/pipeline/cleaning.py`](../src/pipeline/cleaning.py) e testes | Funções já testadas: datas em 4 formatos com ambiguidade, `'NULL'` em texto, e-mail, só dígitos, mapas de canal, pagamento e tipo de pessoa, e categoria canônica. **Reaproveite** em vez de reescrever |
| [`docs/data-quality.md`](../docs/data-quality.md) | Regras de limpeza já decididas (ex.: data com barra ambígua = `MM/DD` em pedidos e pagamentos, `DD/MM` em cadastros) |
| [`infra/sam/template.yaml`](../infra/sam/template.yaml) e [`src/pipeline/lambda_extract_bronze/`](../src/pipeline/lambda_extract_bronze/) | Padrão da stack e da Lambda de extração |
| [`sql/athena/bronze/`](../sql/athena/bronze/) | Padrão das DDLs no Athena |

O `src/pipeline/silver.py` do desenho anterior (lia Parquet do Bronze e gravava quarentena) foi substituído pela implementação deste prompt ([ADR 0011](../docs/adr/0011-silver-dirigida-por-configuracao.md)); o anterior está no histórico do git (tag `v0.3.2`).

## 3. Contexto

| Item | Valor |
|---|---|
| Conta e região | `us-east-2`, conta no **Free plan**, que nunca sai dele |
| Bucket | `amnz-s3-datalake-ecommerce` (criado no console, **fora da stack**) |
| Entrada | `bronze/<tabela>/<tabela>_<AAAAMMDD_HHMMSS>.csv`: CSV com cabeçalho, **tudo texto**, um arquivo por execução da extração. Hoje cada arquivo é um **snapshot completo** da tabela (#8), e o timestamp do nome está em UTC |
| Infra | AWS SAM: nova função em `infra/sam/lambda_silver/`, declarada no mesmo `template.yaml` |
| Bibliotecas | pandas e pyarrow pela layer gerenciada **AWS SDK for pandas** (Python 3.12; confira a versão mais recente do ARN em `us-east-2` na documentação da AWS). Nada de dependência pesada no `requirements.txt` |
| Rede | Fora da VPC: a Silver não acessa o RDS, então não precisa de endpoint nem de NAT |
| Consumo | Athena, database `silver` no Glue |

### Tabelas, chaves e dependências

| Bronze (ERP) | Silver (`output_name`) | Chave (pós-renomeação) | Data de partição |
|---|---|---|---|
| `erp_hp_clie` | `clientes` | `id_cliente` | — |
| `erp_it_prod` | `produtos` | `id_produto` | — |
| `erp_fn_pgto` | `pagamentos` | `id_pagamento` | `data_pagamento` |
| `erp_ov_cabe` | `pedidos` | `id_pedido` | `data_pedido` |
| `erp_ov_item` | `itens_pedido` | `id_item` | — |

**Ordem de processamento:** a da tabela. As flags entre tabelas leem a Silver já gravada das tabelas anteriores (ex.: `pedidos` precisa de `pagamentos`).

## 4. Princípios que guiam todas as decisões

**1. Configuração primeiro.** Existe **uma** Lambda Silver. A diferença entre tabelas vive no `TABLE_CONFIG`, não em funções ou arquivos por tabela. Regra nova = chave nova no config de uma tabela. O motor (funções genéricas por etapa) não conhece nenhuma tabela pelo nome.

**2. Remover a linha é o último recurso.** Diante de dado inválido, nesta ordem:
- (a) **anular o campo** e manter a linha (e-mail malformado, CPF/CNPJ inválido: o cliente existe e tem valor);
- (b) **marcar com flag booleana** na própria linha (pedido `PAGO` sem pagamento: o pedido existe, e a inconsistência é um fato de negócio a investigar);
- (c) **remover a linha** só quando ela é estruturalmente inútil para qualquer análise (item sem produto, com quantidade e valor zero: EDA-004).

Toda remoção tem o motivo em comentário no config.

**3. Validação entre tabelas nunca remove dados.** Inconsistências que exigem cruzar tabelas (ex.: pedido `PAGO` sem linha em pagamentos) só **adicionam uma flag**. A resolução, se houver, é na Gold.

**4. Nenhuma falha silenciosa.** Todo valor que não puder ser transformado (data em formato desconhecido, valor fora do domínio depois de normalizado) vira `pd.NA`. Isso nunca derruba a Lambda e nunca deixa passar o valor original sem aviso. Cada caso é **contado nas métricas** e **registrado no log de qualidade** como `field_nullified`.

**5. Processamento incremental e idempotente.**
- A Lambda lê só os arquivos do Bronze com timestamp **maior** que o último processado da tabela, guardado em `silver/_control/watermarks/<tabela>.json`. Se houver mais de um arquivo novo, ela processa em ordem crescente e, na deduplicação, vence o mais recente.
- O watermark só avança **depois** que a Silver e o log forem gravados.
- **Reprocessar o mesmo arquivo não pode duplicar linhas.** A Silver nunca tem chave duplicada quando consultada no Athena.
- Tabelas sem data de partição (`clientes`, `produtos`, `itens_pedido`): a Silver é a versão mais recente, e o arquivo novo substitui o anterior.
- Tabelas particionadas: *upsert* pela chave **nas partições afetadas**. Leia a partição, junte, deduplique, grave o arquivo novo e só então apague o anterior.
- Evento `{"full_refresh": true}` ignora o watermark e reconstrói a partir de todo o Bronze.

## 5. `TABLE_CONFIG`

As chaves abaixo são o contrato do config. Exceto `rename_cols`, todas usam os **nomes Silver** (pós-renomeação).

```python
TABLE_CONFIG = {
    "erp_ov_cabe": {
        # Nome de negócio: prefixo S3, nome do arquivo e tabela no Glue
        "output_name": "pedidos",
        # Renomeação {nome_erp: nome_silver}, aplicada ANTES de qualquer regra.
        # Colunas fora do mapa mantêm o nome (nunca erro). Nomes: contrato silver.json
        "rename_cols": {"nr_ov": "id_pedido", "cod_clie": "id_cliente", "dt_ov": "data_pedido", ...},
        # Chave para deduplicação (keep="last" pelo timestamp do arquivo do Bronze)
        "pk_cols": ["id_pedido"],
        # Registrar no log as duplicatas descartadas (evita volume em reprocessamento)
        "log_dedup": False,
        # Datas em texto -> date. Formatos: AAAA-MM-DD, DD-MM-AAAA e barra.
        # slash_order decide a barra ambígua; a flag guarda que ela foi ambígua (EDA-002)
        "date_cols": {"data_pedido": {"slash_order": "MDY", "ambiguous_flag": "data_ambigua"},
                      "data_pagamento": {"slash_order": "MDY"}},
        # Tipos finais (do contrato): int, decimal(p,s), boolean, string
        "types": {"id_pedido": "int", "valor_total": "decimal(12,2)", ...},
        # Domínios: normaliza (maiúsculas, sem acento, espaço -> "_"), aplica o mapa
        # e confere a lista permitida. Fora dela = pd.NA + métrica + log (princípio 4)
        "value_mappings": {
            "canal": {"map": {"APP_MOBIL": "APP_MOBILE"}, "allowed": ["WEBSITE", "APP_MOBILE"]},
        },
        # Partição year=/month= por esta coluna (omitir = sem partição)
        "partition_date": "data_pedido",
        # FK obrigatória: remove a linha se nula (motivo obrigatório no comentário)
        "drop_null_fk": [],
        # Filtros de validade: remove a linha se a condição for falsa
        "validity_filters": [],
        # Validações de formato: anulam o campo, mantêm a linha. Tipos: "email",
        # "cpf_cnpj" (só dígitos, tamanho coerente com tipo_pessoa e dígito verificador, EDA-011)
        "format_validations": [],
        # Flags da própria linha (sem cruzar tabelas), ex.: EDA-007
        "row_flags": [
            {"flag_col": "desconto_maior_que_total",
             "condition": {"col": "valor_desconto", "op": ">", "other_col": "valor_total"}},
        ],
        # Flags entre tabelas: só adicionam coluna; ref_table já está na Silver
        "cross_table_flags": [
            {"flag_col": "pago_sem_pagamento",                                  # EDA-001
             "condition": {"col": "status", "op": "==", "val": "PAGO"},
             "ref_table": "pagamentos", "self_key": "id_pedido", "ref_key": "id_pedido",
             "when": "missing"},                                                # sem linha na ref
        ],
    },
}
```

- **Condições são estruturadas** (`col`, `op`, `val` ou `other_col`). Nada de `eval` nem de expressões em texto.
- O config completo das 5 tabelas é **seu primeiro entregável** (seção 8, passo 1).

## 6. Saídas no S3

| O quê | Caminho |
|---|---|
| Silver, sem partição | `silver/<output_name>/<output_name>_<ts>.parquet` |
| Silver, particionada | `silver/<output_name>/year=AAAA/month=MM/<output_name>_<ts>.parquet` |
| Linhas com a data de partição nula | `year=0/month=0`: a linha **não** some (ex.: pagamento recusado sem `data_pagamento`, EDA-016) |
| Log de qualidade | `silver/data_quality_log/table_name=<output_name>/year=AAAA/month=MM/<output_name>_<ts>.parquet` (ano e mês da **execução**) |
| Watermark | `silver/_control/watermarks/<tabela>.json` |

`<ts>` é o timestamp da execução, em UTC, no formato `AAAAMMDD_HHMMSS` (igual ao do Bronze). Parquet com compressão snappy e tipos do contrato. Datas são `date`, e não texto.

### Log de qualidade (obrigatório)

Toda linha removida e todo campo anulado, em qualquer etapa, vai para o log. O log é separado do dado limpo.

| Campo | Conteúdo |
|---|---|
| `table_name` | `output_name` da tabela |
| `run_timestamp` | Timestamp da execução |
| `source_s3_key` | Arquivo do Bronze lido |
| `row_original` | JSON da linha **com os nomes Silver** e os valores originais (antes de converter tipos) |
| `validation_step` | `dedup`, `drop_null_fk`, `validity_filter`, `format_validation`, `date_parse`, `value_mapping` |
| `field_name` | Campo que causou o registro (nulo em `dedup`) |
| `field_value` | Valor original do campo |
| `action_taken` | `row_removed` ou `field_nullified` |

- Linha removida por `drop_null_fk` ou `validity_filters` → `row_removed`.
- Campo anulado por formato, data ou domínio → `field_nullified` (a linha segue na Silver).
- Duplicata descartada → só se `log_dedup: True`.
- **O log nunca bloqueia a Silver:** falha ao gravá-lo vai para o CloudWatch (`try/except` com o erro), e a Silver é gravada mesmo assim.

## 7. Restrições

1. **Free plan:** só serviços da [lista do Free plan](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html); nada que converta a conta. Sem Glue Crawler e sem Glue Job: o catálogo vem de DDL.
2. **Fora da stack:** o template só **referencia** o bucket, sem criá-lo, alterá-lo ou apagá-lo.
3. **Menor privilégio no IAM:** `s3:GetObject` em `bronze/*`; `s3:GetObject`, `s3:PutObject` e `s3:DeleteObject` em `silver/*`; `s3:ListBucket` no bucket com condição de prefixo (`bronze/*`, `silver/*`). Nada em outras camadas.
4. **Dados pessoais:** nome, e-mail, CPF/CNPJ e cidade nunca vão para o CloudWatch. Lá entram só contagens e chaves. O log de qualidade no S3 pode guardar os valores, porque é a mesma fronteira de acesso da Silver.
5. **Segredos:** nunca exiba senhas, o `.env` nem credenciais.
6. **Sem deploy sem aprovação:** `sam deploy` só depois que eu aprovar o change set.
7. **Honestidade:** reporte só o que foi medido. Se uma regra do EDA não puder ser aplicada, diga por quê.

## 8. Entregáveis, em ordem

1. **Plano para aprovação, antes de qualquer código:** o `TABLE_CONFIG` das 5 tabelas e uma tabela que liga cada achado Alto e Médio do EDA à regra que o trata (ou à justificativa para não tratar).
2. **Código:**
   - `infra/sam/lambda_silver/` com o motor genérico, o config e o handler;
   - a função no `template.yaml` (layer AWS SDK for pandas, sem VPC, timeout e memória justificados);
   - log group com retenção de 14 dias.
3. **Testes** (`pytest` com `moto`, em `tests/`):
   - cada etapa do motor isolada;
   - incremental e idempotência (rodar duas vezes não duplica);
   - flags entre tabelas;
   - log de qualidade;
   - uma execução de ponta a ponta sobre CSVs no formato do Bronze.

   Também devem passar `uv run pytest`, `uv run ruff check` e `sam validate --lint`.
4. **Catálogo:** DDLs em `sql/athena/silver/` (database `silver`, uma tabela por `output_name` mais a `data_quality_log`), com **partition projection** em `year`/`month`. Assim não há `MSCK REPAIR` nem crawler.
5. **Publicação**, depois da minha aprovação: `sam build` e `sam deploy`. Rode a Lambda e valide no Athena:
   - contagens de Bronze contra Silver, mais o log;
   - zero chaves duplicadas;
   - uma segunda execução sem arquivo novo não muda nada.
6. **Documentação:**
   - atualizar `docs/data-quality.md` para o novo desenho;
   - um ADR para as decisões da Silver (config, incremental, log no lugar da quarentena);
   - roadmap do README e issue #9.

   Commits em Conventional Commits. Commit e push só quando eu pedir.

## 9. Métricas no retorno do handler

Por tabela processada:

| Métrica | Conteúdo |
|---|---|
| `files_read` | Arquivos do Bronze lidos (vazio = nada novo) |
| `rows_bronze` | Linhas lidas |
| `rows_after_dedup` | Linhas após a deduplicação |
| `rows_removed_fk` | Removidas por FK nula |
| `rows_removed_filter` | Removidas por `validity_filters` |
| `fields_nullified` | Campos anulados, por coluna e por motivo (formato, data, domínio) |
| `date_parse_failures` | Datas que viraram `pd.NA`, por coluna |
| `ambiguous_dates` | Datas com barra ambígua, por coluna |
| `flags` | Linhas marcadas, por flag |
| `rows_silver` | Linhas gravadas |
| `s3_keys` | Arquivos Silver gravados (e apagados, nas partições reescritas) |
| `dq_log_key` | Arquivo do log de qualidade (ou o erro, se falhou) |

Some também as mesmas contagens num resumo no CloudWatch (uma linha JSON por tabela, sem dados pessoais).
