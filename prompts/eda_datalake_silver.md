# Prompt: análise exploratória de qualidade dos dados da Silver (Athena)

## 1. Papel e objetivo

Você é um engenheiro de dados sênior. Faça uma **análise exploratória (EDA) focada em qualidade** dos dados do data lake `alumart` disponíveis no **database `silver` do Amazon Athena**.

A Bronze já foi analisada ([`docs/eda/eda-bronze-2026-12-07.md`](../docs/eda/eda-bronze-2026-12-07.md)), e a Silver foi construída para tratar o que ela encontrou ([`docs/data-quality.md`](../docs/data-quality.md), [ADR 0011](../docs/adr/0011-silver-dirigida-por-configuracao.md)). Por isso esta EDA responde a quatro perguntas:

1. **As regras foram aplicadas?** Cada achado da Bronze foi corrigido, anulado, sinalizado ou removido como a regra diz, sem resíduo.
2. **Nada se perdeu sem registro?** As linhas da Bronze batem com as da Silver mais as removidas no `data_quality_log`.
3. **As flags dizem a verdade?** Cada flag está `true` exatamente quando a condição dela vale nos dados de hoje.
4. **A Silver está pronta para a Gold?** Sobrou algum problema nas seis dimensões (**completude, unicidade, validade, integridade referencial, consistência e temporalidade**) que a Gold vai herdar?

Entregue um **relatório organizado por criticidade**, em que cada achado traga a **referência para eu validar** (a consulta SQL e o ID da execução no Athena).

## 2. Contexto do ambiente

| Item | Valor |
|---|---|
| Conta e região | AWS (ID da conta via `aws sts get-caller-identity`), `us-east-2`. Conta no **Free plan**, que nunca sai dele |
| Identidade | Usuário IAM `engenheiro-dados-igor` (`aws login`). Nunca usar o root |
| Athena | Workgroup `primary`, databases `silver` (alvo) e `bronze` (só para reconciliar), catálogo Glue `AwsDataCatalog` |
| Resultados | O workgroup não define local. Passe `--result-configuration OutputLocation=s3://amnz-s3-datalake-ecommerce/athena-results/` em cada consulta |
| Origem | Lambda `lambda_silver`, que lê os CSVs de `bronze/` e grava Parquet em `s3://amnz-s3-datalake-ecommerce/silver/<tabela>/` |
| Formato | Parquet (Snappy) **já tipado**: `INT`, `DECIMAL(12,2)`, `DATE`, `BOOLEAN`, `TIMESTAMP`. Nomes de negócio (`id_pedido`, `status`...), não os da origem (`nr_ov`, `cd_status`...) |
| Contrato | Nomes e tipos em [`src/pipeline/contracts/silver.json`](../src/pipeline/contracts/silver.json); regras por tabela em [`silver_config.py`](../src/pipeline/lambda_extract_silver/silver_config.py) |
| DDLs | [`sql/athena/silver/`](../sql/athena/silver). Partições por *partition projection*, sem `MSCK REPAIR` |
| Consultas de base | [`docs/queries/silver/`](../docs/queries/silver): log, pagos sem pagamento, unicidade, e-mail, quantidade, status e canal. Rode-as primeiro e aprofunde a partir delas |

### Tabelas, chaves e o que esperar

| Tabela | Origem | Chave | Modo | Partição | Referência medida em 08/12/2026 |
|---|---|---|---|---|---|
| `clientes` | `erp_hp_clie` | `id_cliente` | Snapshot (o arquivo mais recente substitui a tabela) | — | 49 linhas; 48 com `documento_dv_invalido` |
| `produtos` | `erp_it_prod` | `id_produto` | Snapshot | — | 30 linhas |
| `pagamentos` | `erp_fn_pgto` | `id_pagamento` | Upsert pela chave | `year`/`month` de `data_pagamento` (sem data = `year=0/month=00`) | 1384 na Bronze |
| `pedidos` | `erp_ov_cabe` | `id_pedido` | Upsert pela chave | `year`/`month` de `data_pedido` | 500; 11 `sem_pagamento`, 194 `pedido_antes_do_cadastro`, 1 `desconto_maior_que_total`, 69 `data_ambigua` |
| `itens_pedido` | `erp_ov_item` | `id_item` | Upsert pela chave | — | 1485 → 1480 (5 removidos) |
| `data_quality_log` | — | — | Append por execução | `table_name`, `year`/`month` da **execução** | Toda remoção e anulação |

Toda tabela de dados tem as colunas de linhagem `_source_file`, `_bronze_ts` e `_processed_at`.

**Relacionamentos:** `pedidos.id_cliente → clientes`, `itens_pedido.id_pedido → pedidos`, `itens_pedido.id_produto → produtos`, `pagamentos.id_pedido → pedidos`.

## 3. Restrições (obrigatórias)

1. **Somente leitura:** use apenas `SELECT`, `DESCRIBE`, `SHOW` e `EXPLAIN`. Nada de `CREATE`, `INSERT`, `DROP`, `CTAS`, `ALTER`, `MSCK REPAIR`, nenhuma invocação de Lambda e nenhuma alteração em S3, Glue ou IAM. No S3, só `aws s3 ls` e a leitura dos watermarks em `silver/_control/watermarks/`.
2. **Custo:** a Silver soma poucos kB, e o Athena cobra no mínimo 10 MB por consulta. Agrupe verificações com `UNION ALL` e evite varreduras repetidas. Informe no relatório o total de bytes lidos.
3. **Free plan:** não use serviço fora da lista do Free plan e não rode nada que converta a conta para o plano pago.
4. **Dados pessoais:** nome, e-mail, documento e cidade são pessoais, e o `row_original` do log traz a linha inteira. No relatório, **mascare** os exemplos (ex.: `a***@dominio.com`, `*********25`) e prefira contagens e identificadores (`id_cliente`) a valores.
5. **Segredos:** nunca exiba senhas, o `.env` nem credenciais.
6. **Honestidade:** reporte só o que foi medido. Separe **fato** (com evidência) de **hipótese** (marcada como tal). Se uma verificação não puder ser feita, diga por quê.

## 4. O que já é conhecido (não é achado novo)

Os achados da Bronze já têm regra na Silver. Para cada um, **meça o resíduo** e marque como **Conhecido: sim**. Resíduo diferente do esperado **é** achado novo.

| Achado da Bronze | Regra na Silver | Esperado na Silver |
|---|---|---|
| EDA-001, EDA-012: pedidos sem pagamento | Flag `sem_pagamento` | Flag igual ao `NOT EXISTS` em `pagamentos`; a consulta `02` não vazia |
| EDA-002: datas em texto e ambíguas | `DATE`; ambígua lida como `MM/DD` e marcada em `data_ambigua` | Nenhuma data inválida; datas nulas só onde a Bronze estava vazia ou inválida (e no log) |
| EDA-003: grafias de canal e forma de pagamento | Normalização para o domínio | Só valores do domínio; nulo só se fora do domínio (e no log) |
| EDA-004: itens sem produto ou com quantidade 0 | Remoção, registrada no log | Nenhum `id_produto` nulo nem `quantidade <= 0`; removidos = linhas no log |
| EDA-005: pedido anterior ao cadastro do cliente | Flag `pedido_antes_do_cadastro` | Flag igual a `data_pedido < data_cadastro` |
| EDA-006: boleto parcelado | Flags `parcelas_em_boleto` e `parcela_em_boleto` | Flag igual à condição |
| EDA-007: desconto maior que o total | Flag `desconto_maior_que_total` | Flag igual a `valor_desconto > valor_total` |
| EDA-008: soma das parcelas x total do pedido | **Não é tratado na Silver**: fica para a Gold, com tolerância de R$ 0,05 | Meça quantos pedidos passam da tolerância, como insumo para a Gold |
| EDA-009: grafias de categoria | A grafia mais frequente por `codigo_categoria` | Relação 1:1 entre `codigo_categoria` e `categoria` |
| EDA-010: texto `'NULL'` | Nulo de verdade | Nenhum texto `'NULL'`, `'null'` ou vazio em coluna `STRING` |
| EDA-011: dígito verificador de CPF/CNPJ | Flag `documento_dv_invalido`; documento com tamanho errado é anulado | Documento com 11 dígitos se `PF` e 14 se `PJ`, ou nulo |
| EDA-015: (`nr_ov`, `cod_prod`) repetido nos itens | Nenhuma (pode ser legítimo) | Só medir, sem tratar como erro |

## 5. Método

1. **Inventário e contrato:** `SHOW TABLES IN silver` e `DESCRIBE` de cada tabela, comparados com o `silver.json` (nomes, tipos e ordem). Coluna a mais ou a menos é achado.
2. **Reconciliação Bronze → Silver:** por tabela, compare as linhas da Bronze (o arquivo mais recente para as tabelas snapshot; as chaves distintas de todos os arquivos para as upsert, usando `"$path"`) com as linhas da Silver mais as removidas no `data_quality_log`. A diferença tem que ser zero ou explicada.
3. **Consultas de base:** rode as 7 de `docs/queries/silver/` e compare com o "Esperado" do [README](../docs/queries/README.md).
4. **Resíduos:** meça cada linha da tabela da seção 4.
5. **Verdade das flags:** recalcule cada flag em SQL a partir das colunas e conte as divergências nos dois sentidos (flag `true` sem a condição, condição sem a flag). As flags entre tabelas (`sem_pagamento`, `cliente_inexistente`, `pedido_inexistente`, `produto_inexistente`, `pedido_antes_do_cadastro`) são calculadas na gravação: em tabela upsert, elas podem ficar **velhas** se a tabela de referência mudou depois.
6. **Seis dimensões:** execute o checklist da seção 6 sobre os dados já tipados.
7. **Classificação:** associe cada achado a uma dimensão, a uma criticidade e a uma ação: corrigir a regra da Silver, tratar na Gold, corrigir na origem ou só documentar.

## 6. Checklist por dimensão

**Contrato e tipos**
- Tipos do `DESCRIBE` iguais aos do contrato; nenhum `DECIMAL` com escala diferente de 2.
- Partições: `year`/`month` de `pedidos` e `pagamentos` iguais ao ano e mês da data da linha; quantas linhas em `year=0` (sem data) e se todas têm a data nula.

**Completude**
- Nulos por coluna, em quantidade e percentual, separando os que **já eram** nulos na Bronze dos que a Silver **anulou** (estes têm linha no log com `action_taken = 'field_nullified'`).
- Campos obrigatórios: chaves, `id_cliente` no pedido, `id_pedido` e `id_produto` no item, `valor` no pagamento, `data_pedido`.
- Linhagem: `_source_file`, `_bronze_ts` e `_processed_at` preenchidos em 100% das linhas.

**Unicidade**
- Chave de cada tabela (consulta `03`).
- Duplicidade de negócio: e-mail e documento entre clientes, `sku` entre produtos, (`id_pedido`, `sequencia`) nos itens, (`id_pedido`, `parcela`) e `nsu` nos pagamentos.

**Validade**
- Domínios com contagem: `tipo_pessoa`, `uf` (27 UFs), `status` de pedido e de pagamento, `canal`, `forma_pagamento`.
- Formatos: e-mail (consulta `04`), documento por `tipo_pessoa`.
- Faixas: valores negativos (deveriam ter sido anulados), `quantidade <= 0` (consulta `05`), `parcelas < 1`, `preco` menor que `custo`.

**Integridade referencial**
- Órfãos em cada relacionamento da seção 2, conferidos contra a flag correspondente.
- Pedidos sem itens, e produtos e clientes sem uso (informativo).

**Consistência**
- `valor_total` do item igual a `quantidade × valor_unitario − valor_desconto`.
- `valor_total` do pedido contra a soma dos itens, considerando desconto e frete.
- EDA-008: soma de `pagamentos.valor` aprovados contra `pedidos.valor_total`, com tolerância de R$ 0,05.
- `status` do pedido contra o dos pagamentos (ex.: `PAGO` com todos os pagamentos `RECUSADO`), e `forma_pagamento` do pedido contra a do pagamento.
- `data_quality_log`: cada `row_removed` tem chave **ausente** da Silver; `row_original` é um JSON válido com os nomes Silver; nenhum campo do log nulo.

**Temporalidade**
- Intervalo de datas por tabela, datas futuras e datas muito antigas.
- Ordem: `data_pagamento` antes de `data_pedido`; pedido antes do cadastro (EDA-005).
- Frescor: `_bronze_ts` máximo por tabela contra o arquivo mais recente da Bronze e o watermark em `silver/_control/watermarks/<tabela>.json`; `_processed_at` da última execução.

## 7. Formato do relatório

Salve em `docs/eda/eda-silver-AAAA-MM-DD.md` (sem versionar até eu revisar), com as consultas em `docs/eda/sql/silver/qNN_<tema>.sql`, e use esta estrutura:

1. **Resumo executivo:** escopo, a resposta curta às quatro perguntas da seção 1, a quantidade de achados por criticidade e os três mais importantes.
2. **Critérios de criticidade:**

| Nível | Critério |
|---|---|
| **Crítico** | Linha perdida sem registro no log, chave duplicada, contrato divergente do DDL ou regra da Silver que não foi aplicada |
| **Alto** | Flag que mente, resíduo de achado da Bronze ou inconsistência que distorce uma métrica da Gold |
| **Médio** | Degrada a qualidade sem bloquear a Gold (ex.: nulos em campos opcionais, flag velha em caso raro) |
| **Baixo / Informativo** | Observação ou confirmação de algo esperado |

3. **Reconciliação Bronze → Silver:** uma tabela por tabela da Silver, com linhas na Bronze, removidas no log, na Silver e a diferença.
4. **Achados, do mais crítico ao menos crítico.** Para cada um:

| Campo | Conteúdo |
|---|---|
| ID | `SLV-001`, `SLV-002`... |
| Local | `tabela.coluna` (ou relação entre tabelas) |
| Dimensão | Uma das seis, ou "Contrato" |
| Criticidade | Crítico, Alto, Médio ou Baixo |
| Conhecido | Sim (com o `EDA-0xx` da Bronze) ou não |
| Descrição | O problema, em uma ou duas frases |
| Evidência | Linhas afetadas, total e percentual |
| Exemplo | 1 a 3 casos, com dados pessoais mascarados |
| **Referência** | A **consulta SQL completa e reproduzível** e o **`QueryExecutionId`** do Athena |
| Ação sugerida | Ajuste no `silver_config.py` (com a chave do config), regra na Gold, correção na origem ou só documentar |

5. **Verdade das flags:** uma linha por flag, com `true`, condição verdadeira e divergências nos dois sentidos.
6. **Cobertura:** matriz de dimensões × 6 tabelas (as 5 de dados e o log), marcando o que foi verificado, o que não houve problema e o que não foi possível verificar (e por quê).
7. **Resumo de custo:** número de consultas e total de bytes lidos no Athena.
8. **Apêndice:** todas as consultas executadas, em ordem, com o `QueryExecutionId` e o estado.

## 8. Critérios de aceite

- As quatro perguntas da seção 1 têm resposta com evidência.
- A reconciliação Bronze → Silver fecha (ou a diferença está explicada) nas 5 tabelas.
- Todas as flags têm a verificação nos dois sentidos.
- Cada achado conhecido da Bronze (seção 4) tem o resíduo medido.
- **Todo número do relatório** aponta para uma consulta e um `QueryExecutionId` que eu consiga reexecutar.
- Nenhum dado pessoal em claro, nenhum comando que altere dados ou infraestrutura.
- Cada achado crítico ou alto vem com uma ação sugerida.
