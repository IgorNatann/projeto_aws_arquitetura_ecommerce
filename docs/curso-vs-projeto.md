# Curso × projeto: divergências

Fonte única do que o projeto faz diferente do curso "Engenharia de Dados: Pipeline de Dados Básico na AWS" (Alura). O [ADR 0009](adr/0009-sam-no-lugar-do-terraform.md) diz que a trilha do curso é a versão final do projeto. Por isso, toda diferença precisa ser **intencional** (com ADR ou documento que a justifique) ou estar **a decidir**.

Levantamento de 09/12/2026, com o curso em 24%. Fontes: o [diagrama do curso](../img/data_plataform_architecture.png), a configuração da Silver que a aula "Validação da Silver" passa no payload da Lambda e as aulas "Validação da Silver" e "Modelando a Gold". As próximas aulas (Lambda da Gold, Step Functions) podem abrir divergências novas.

**Como usar:**
- divergência nova entra na tabela da sua seção, com o mesmo formato;
- quando uma divergência "a decidir" for resolvida, aponte o ADR ou o PR e mude o status;
- ao adaptar uma aula, consulte a seção 3 antes: ela traduz os nomes do curso para os do projeto.

**Status:** ✅ intencional e documentado · ❓ a decidir · ⚠️ risco, com ação sugerida.

## 1. Direção do projeto

| Tema | Curso | Projeto | Status |
|---|---|---|---|
| Onde roda a Gold | Lambda | Lambda `lambda_gold`, como no curso ([ADR 0012](adr/0012-gold-star-schema-em-lambda.md)); SQL no Athena ou dbt ficam como evolução ([melhorias futuras](melhorias-futuras.md), item 4, e #52) | ✅ Decidido em 09/12 |
| Orquestração | Step Functions, que chama a Silver passando a configuração no payload | Step Functions como no curso, criado no console (14/12): `step-datalake-ingestion` (extração → Silver → Gold com `.sync`) e `step-datalake-sales-gold` (Map com as 7 tabelas). As definições e as roles são exportadas para [`infra/stepfunctions/`](../infra/stepfunctions/README.md); as máquinas ficam fora da stack SAM até a #11. O agendamento diário às 00h é um EventBridge Scheduler ([`infra/scheduler/`](../infra/scheduler/README.md)). O `table_configs` que o curso passa no payload da Silver está na máquina, mas a Lambda o ignora (linha abaixo) | ✅ Implantado em 14/12 |
| Configuração da Silver | JSON no evento da Lambda (`table_configs` e `processing_order`) | No código ([`silver_config.py`](../src/pipeline/lambda_extract_silver/silver_config.py)); o evento só aceita `full_refresh` e `tables` ([ADR 0011](adr/0011-silver-dirigida-por-configuracao.md)) | ❓ |

Estes três pontos vêm antes dos outros, porque mudam a #52, as melhorias e o desenho da Gold. Se o curso é a referência, a #52 e as melhorias precisam ser revistas. Se o projeto pode ir além do curso, o ADR 0009 precisa dizer isso.

## 2. Infraestrutura e catálogo

| Tema | Curso | Projeto | Status |
|---|---|---|---|
| Criação dos recursos | Console | SAM (`infra/sam/template.yaml`) | ✅ [ADR 0009](adr/0009-sam-no-lugar-do-terraform.md) |
| Acesso ao RDS | Não aparece no diagrama | Autenticação IAM do RDS (token, sem senha), Lambda na VPC, S3 por Gateway Endpoint, sem NAT nem Interface Endpoint | ✅ [README](../README.md#arquitetura) e [ADR 0014](adr/0014-autenticacao-iam-do-rds-na-extracao.md). Até 10/12/2026 era Secrets Manager por Interface Endpoint, ~US$ 22 por mês ([#46](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/46)) |
| Database `silver` | Criado no console do Glue; a Lambda registra as tabelas no catálogo | DDL no Athena ([`sql/athena/silver/`](../sql/athena/silver)), com *partition projection* | ✅ [ADR 0011](adr/0011-silver-dirigida-por-configuracao.md) |
| Log de qualidade no catálogo | Glue Crawler `dqlog` | DDL ([`06_data_quality_log.sql`](../sql/athena/silver/06_data_quality_log.sql)); o crawler está bloqueado na conta | ✅ [ADR 0011](adr/0011-silver-dirigida-por-configuracao.md) |
| Zona `raw/` | Não existe | Existe no código, suspensa; a extração grava direto em `bronze/` | ✅ [ADR 0009](adr/0009-sam-no-lugar-do-terraform.md) |
| Nome da Lambda Silver | `Transform Silver` | `lambda_silver`, na pasta `lambda_extract_silver` | ❓ Renomear a pasta é o item 8 das [melhorias futuras](melhorias-futuras.md) |

## 3. Silver: nomes e regras

| Tema | Curso | Projeto | Status |
|---|---|---|---|
| Nomes das colunas | Mantém os da origem (`cod_clie`, `nr_ov`, `cd_status`, `qt_item`) | Renomeia para nomes de negócio (`id_cliente`, `id_pedido`, `status`, `quantidade`) no contrato [`silver.json`](../src/pipeline/contracts/silver.json) | ✅ [ADR 0011](adr/0011-silver-dirigida-por-configuracao.md). Toda consulta e todo código das aulas precisa ser traduzido (tabela abaixo) |
| Chave de `itens_pedido` | (`nr_ov`, `nr_seq`) | `id_item` | ❓ A consulta de unicidade confere as duas ([`03_unicidade_chaves.sql`](queries/silver/03_unicidade_chaves.sql)) |
| Quantidade do item | Remove só `= 0`; a negativa fica, com a flag `fl_qt_negativa` | Remove `<= 0` e registra no log | ❓ A negativa some da Silver |
| Cálculo do item | Flag `fl_calc_inconsistente` na Silver: `abs(vl_tot_item − (qt_item × vl_unit − vl_desc_item)) > 0,01` | Não existe na Silver; a Gold calcula `calculo_inconsistente` ([modelo da Gold](gold_model.md)) | ✅ Calculada na Gold, item e pedido |
| Pedido sem pagamento | `fl_sem_pgto` só para status `PAGO` | `sem_pagamento` em qualquer status: 11 pedidos em 08/12, 7 deles `PAGO` | ❓ As contagens não batem com as da aula |
| Nome das flags | Prefixo `fl_` | Sem prefixo (`sem_pagamento`, `data_ambigua`) | ❓ |
| Canais permitidos | 6: `WEBSITE`, `APP_MOBILE`, `WHATSAPP`, `MARKETPLACE`, `INSTAGRAM`, `LOJA_FISICA` | Só `WEBSITE` e `APP_MOBILE`; fora disso, nulo e registro no log | ⚠️ Hoje não perde nada, porque o OLTP do projeto só gera 2 canais. Com os dados do curso, 4 canais viram nulo. Ação: ampliar o domínio no `silver_config.py` e no contrato, no mesmo PR |
| Regex do e-mail | `'^[^\\@]+@[\\w\\.]+\\.[\\w]+$'`, que no Athena marca e-mails válidos como inválidos | A de [`cleaning.py`](../src/pipeline/cleaning.py) | ✅ [Consultas da Silver](queries/README.md#validação-de-qualidade-da-silver) |
| Validação no Athena | Consultas da aula com os nomes da origem | As mesmas, traduzidas, em [`docs/queries/silver/`](queries/silver) e testadas no DuckDB | ✅ |

### Tradução de nomes (curso → projeto)

| Tabela | Curso | Projeto |
|---|---|---|
| clientes | `cod_clie`, `ds_email`, `nr_cpfcnpj`, `tp_pessoa`, `dt_cad` | `id_cliente`, `email`, `documento`, `tipo_pessoa`, `data_cadastro` |
| produtos | `cod_prod`, `dt_cad` | `id_produto`, `data_cadastro` |
| pagamentos | `id_pgto`, `nr_ov`, `dt_pgto` | `id_pagamento`, `id_pedido`, `data_pagamento` |
| pedidos | `nr_ov`, `cod_clie`, `dt_ov`, `cd_status`, `cd_canal`, `dt_pgto` | `id_pedido`, `id_cliente`, `data_pedido`, `status`, `canal`, `data_pagamento` |
| itens_pedido | `nr_ov`, `cod_prod`, `qt_item`, `vl_unit`, `vl_tot_item`, `vl_desc_item`, `nr_seq` | `id_pedido`, `id_produto`, `quantidade`, `valor_unitario`, `valor_total`, `valor_desconto`, `sequencia` |

A lista completa, com as demais colunas, está no `rename_cols` de cada tabela do [`silver_config.py`](../src/pipeline/lambda_extract_silver/silver_config.py).

## 4. Dados

| Tema | Curso | Projeto | Status |
|---|---|---|---|
| Base de origem | Base do curso: na aula, a Bronze tinha 200 clientes, que viraram 50 depois da deduplicação | Gerador próprio ([`sql/oltp/`](../sql/oltp)): 49 clientes, 30 produtos, 500 pedidos | ❓ Os números da aula e os do projeto não batem. Os canais (seção 3) são o primeiro sintoma |

## 5. Gold

O detalhe está no [modelo da Gold](gold_model.md), e as decisões no [ADR 0012](adr/0012-gold-star-schema-em-lambda.md). Em resumo:

| Tema | Curso | Projeto | Status |
|---|---|---|---|
| Nomes | `dim_customer`, `fact_sales`... com colunas do ERP (`cod_clie`, `vl_tot_item`) | Tabelas com os nomes do curso; colunas com os nomes da Silver (`id_cliente`, `valor_total`) | ✅ ADR 0012 |
| Rateio do frete | `frete × valor do item / valor total do pedido` | Pela soma dos itens do pedido, para fechar com o frete | ✅ ADR 0012 |
| Desconto | Só o desconto do item | Rateia também o desconto do cabeçalho (o do item é zero, EDA-014) | ✅ ADR 0012 |
| Dados pessoais na `dim_customer` | Nome, e-mail, CPF/CNPJ | Só nome; e-mail e documento viram `possui_email` e `possui_documento` | ✅ |
| Chaves | `customer_key = cod_clie`, `product_key = cod_prod`, `canal_key` e `pagamento_key` sequenciais | Iguais, com a sequência fixa pelo domínio da Silver e o membro `-1` | ✅ ADR 0012 |
| Catálogo | `ensure_glue_table` e `register_glue_partitions` na Lambda | DDL versionada com *partition projection* ([`sql/athena/gold/`](../sql/athena/gold/)), sem Glue API | ✅ ADR 0012 |
| `fact_inventory` | Data da execução | Data da extração no Bronze, um arquivo por dia | ✅ |
