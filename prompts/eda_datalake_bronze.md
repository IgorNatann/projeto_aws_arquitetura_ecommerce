# Prompt: análise exploratória e qualidade dos dados da Bronze (Athena)

## 1. Papel e objetivo

Você é um engenheiro de dados sênior. Faça uma **análise exploratória (EDA)** dos dados do data lake `alumart` disponíveis no **database `bronze` do Amazon Athena** e identifique problemas de qualidade, tanto de **tipos indevidos** quanto das seis dimensões: **completude, unicidade, validade, integridade referencial, consistência e temporalidade**.

Entregue um **relatório organizado por criticidade**, em que cada achado traga a **referência para eu validar** (a consulta SQL e o ID da execução no Athena).

## 2. Contexto do ambiente

| Item | Valor |
|---|---|
| Conta e região | AWS (ID da conta via `aws sts get-caller-identity`), `us-east-2`. Conta no **Free plan**, que nunca sai dele |
| Identidade | Usuário IAM `engenheiro-dados-igor` (`aws login`). Nunca usar o root |
| Athena | Workgroup `primary`, database `bronze`, catálogo Glue `AwsDataCatalog` |
| Resultados | O workgroup não define local. Passe `--result-configuration OutputLocation=s3://amnz-s3-datalake-ecommerce/athena-results/` em cada consulta |
| Origem | OLTP de e-commerce (RDS PostgreSQL), schema `rds_erp_ecommerce`, extraído por Lambda para `s3://amnz-s3-datalake-ecommerce/bronze/<tabela>/` |
| Formato | CSV com cabeçalho, tabelas externas com `OpenCSVSerde`. **Todas as colunas são `STRING`**: a tipagem real é parte do que você deve avaliar |
| DDLs | `sql/athena/bronze/` |

### Tabelas, chaves e tipos esperados na origem

| Tabela | Linhas esperadas | Chave | Colunas (tipo esperado na origem) |
|---|---|---|---|
| `erp_hp_clie` (clientes) | 49 | `cod_clie` | `cod_clie` int, `nm_clie`, `ds_email`, `nr_cpfcnpj`, `tp_pessoa` (F/J), `dt_cad` (data em texto), `cd_uf`, `nm_cidade`, `st_ativo` (1/0) |
| `erp_it_prod` (produtos) | 30 | `cod_prod` | `cod_prod` int, `ds_prod`, `cd_categ`, `ds_categ`, `vl_preco` numeric(12,2), `vl_custo` numeric(12,2), `qt_estq` int, `cd_sku`, `dt_cad` (texto), `st_ativo` (1/0) |
| `erp_ov_cabe` (pedidos) | 500 | `nr_ov` | `nr_ov` int, `cod_clie` int, `dt_ov` (texto), `vl_tot`, `vl_desc`, `vl_frete` numeric, `cd_status` (PAGO, CANCELADO, PENDENTE, DEVOLVIDO), `cd_canal`, `cd_pgto`, `dt_pgto` (texto), `nr_parcelas` int |
| `erp_ov_item` (itens) | 1485 | `id_item` | `id_item` int, `nr_ov` int, `cod_prod` int, `qt_item` int, `vl_unit`, `vl_tot_item`, `vl_desc_item` numeric, `nr_seq` int |
| `erp_fn_pgto` (pagamentos) | 1384 | `id_pgto` | `id_pgto` int, `nr_ov` int, `cd_pgto` (PIX, CARTAO_CREDITO, CARTAO_DEBITO, BOLETO), `vl_pgto` numeric, `dt_pgto` (texto), `cd_status_pgto` (APROVADO, RECUSADO, PENDENTE, ESTORNADO), `cd_nsu`, `nr_parcela` int |

**Relacionamentos:** `erp_ov_cabe.cod_clie → erp_hp_clie`, `erp_ov_item.nr_ov → erp_ov_cabe`, `erp_ov_item.cod_prod → erp_it_prod`, `erp_fn_pgto.nr_ov → erp_ov_cabe`.

## 3. Restrições (obrigatórias)

1. **Somente leitura:** use apenas `SELECT`, `DESCRIBE`, `SHOW` e `EXPLAIN`. Nada de `CREATE`, `INSERT`, `DROP`, `CTAS`, `ALTER`, `MSCK REPAIR`, e nenhuma alteração em S3, Glue ou IAM.
2. **Custo:** as tabelas somam cerca de 190 KB, e o Athena cobra no mínimo 10 MB por consulta. Agrupe verificações em consultas com `UNION ALL` e evite repetir varreduras desnecessárias. Informe no relatório o total de bytes lidos.
3. **Free plan:** não use serviço fora da lista do Free plan e não rode nada que converta a conta para o plano pago.
4. **Dados pessoais:** nome, e-mail, CPF/CNPJ e cidade são pessoais. No relatório, **mascare** os exemplos (ex.: `a***@dominio.com`, `***.***.***-12`) e prefira contagens e identificadores (`cod_clie`) a valores.
5. **Segredos:** nunca exiba senhas, o `.env` nem credenciais.
6. **Honestidade:** reporte só o que foi medido. Separe **fato** (com evidência) de **hipótese** (marcada como tal). Se uma verificação não puder ser feita, diga por quê.

## 4. O que já é conhecido (não é achado novo)

O OLTP gera inconsistências **de propósito** (`sql/oltp/README.md`), e a Silver já tem regras para elas (`docs/data-quality.md`). Para cada uma, **confirme com contagem** e marque o achado como **Conhecido: sim**. O valor da EDA está em medir o tamanho e achar o que **não** está nessa lista.

- Datas como texto em formatos mistos (`AAAA-MM-DD`, `DD-MM-AAAA`, `MM/DD/AAAA`, `DD/MM/AAAA`), com ambiguidade nas datas com barra.
- Texto `'NULL'` em e-mail e CPF/CNPJ.
- Categorias com caixa e acentuação variadas.
- Canal e forma de pagamento com grafias diferentes (`pix`/`Pix`/`PIX`, `APP_MOBIL`).
- Cerca de 3% dos pedidos sem pagamento e 5 itens sem produto (`cod_prod` nulo).
- Parcelas com `vl_pgto` arredondado, então a soma pode diferir do total do pedido.

## 5. Método

1. **Inventário:** `SHOW TABLES`, `DESCRIBE` e contagem de linhas por tabela, comparada com as linhas esperadas da seção 2.
2. **Rastreabilidade das cargas:** use a pseudo-coluna `"$path"` para saber de qual arquivo cada linha veio. Verifique se há mais de um arquivo por tabela, o que **duplica linhas** quando a extração roda de novo (cada execução grava um arquivo novo e a tabela lê todos).
3. **Perfil por coluna:** nulos reais, strings vazias, o texto `'NULL'`, cardinalidade, mínimo e máximo, e comprimento.
4. **Tipos:** para cada coluna que deveria ser numérica ou data, meça quantas linhas **não convertem**, usando `TRY_CAST`, `TRY(...)` e `date_parse` com cada formato.
5. **Regras de negócio e cruzamentos:** execute as verificações do checklist da seção 6.
6. **Classificação:** associe cada achado a uma dimensão, a uma criticidade e ao tratamento sugerido na Silver.

## 6. Checklist por dimensão

**Tipos indevidos**
- Colunas numéricas (`vl_*`, `qt_*`, `nr_*`, `cod_*`, `id_*`) que não convertem para número, ou que têm separador decimal ou sinal incomuns.
- Colunas de data (`dt_*`) por formato: quantas em cada um dos 4 formatos, quantas ambíguas e quantas inválidas (ex.: `31/02`).

**Completude**
- Nulos, vazios e `'NULL'` por coluna, em quantidade e percentual.
- Campos obrigatórios por regra: chave, `cod_clie` no pedido, `cod_prod` no item, `vl_pgto`, `dt_ov`.

**Unicidade**
- Chave primária duplicada em cada tabela, e duplicidade causada por múltiplos arquivos (seção 5, item 2).
- Duplicidade de negócio: e-mail ou CPF/CNPJ repetido entre clientes, `cd_sku` repetido, (`nr_ov`, `nr_seq`) repetido nos itens, (`nr_ov`, `nr_parcela`) repetido nos pagamentos e `cd_nsu` repetido.

**Validade**
- Domínios: `tp_pessoa`, `st_ativo`, `cd_uf` (27 UFs), `cd_status`, `cd_canal`, `cd_pgto` e `cd_status_pgto`, listando os valores distintos com contagem.
- Formatos: e-mail, CPF (11 dígitos) e CNPJ (14 dígitos), com a coerência entre `tp_pessoa` e o tamanho do documento.
- Faixas: preço, custo, frete, desconto e valores negativos ou zero, `qt_item` <= 0, `nr_parcelas` < 1, desconto maior que o total.

**Integridade referencial**
- Pedidos com `cod_clie` inexistente, itens com `nr_ov` ou `cod_prod` inexistente (e nulo), pagamentos com `nr_ov` inexistente.
- Pedidos sem itens e pedidos sem pagamento, e itens ou produtos sem uso.

**Consistência**
- `vl_tot_item` = `qt_item` × `vl_unit` − `vl_desc_item`, e `vl_unit` do item contra `vl_preco` do produto.
- `vl_tot` do pedido contra a soma dos itens (considerando desconto e frete).
- Soma de `vl_pgto` contra `vl_tot` do pedido (tolerância de R$ 0,05), e `nr_parcelas` contra a quantidade de pagamentos.
- `cd_status` do pedido contra o status dos pagamentos (ex.: pedido `PAGO` com todos os pagamentos `RECUSADO`) e `cd_pgto` do pedido contra o do pagamento.
- Relação 1:1 entre `cd_categ` e `ds_categ`, e variantes de grafia do mesmo domínio.

**Temporalidade**
- Datas futuras, muito antigas ou fora da janela esperada, e o intervalo de datas por tabela.
- Ordem entre datas: `dt_pgto` antes de `dt_ov`, `dt_cad` do cliente depois do primeiro pedido.
- Frescor e carga: data de cada arquivo (`"$path"` e a data de gravação no S3) e a quantidade de cargas.

## 7. Formato do relatório

Salve em `docs/eda/eda-bronze-AAAA-MM-DD.md` (sem versionar até eu revisar) e use esta estrutura:

1. **Resumo executivo:** escopo, quantidade de achados por criticidade, e os três mais importantes.
2. **Critérios de criticidade:**

| Nível | Critério |
|---|---|
| **Crítico** | Gera perda de dados, métrica errada ou quebra a Silver (ex.: duplicação de linhas, chave duplicada, integridade quebrada em massa) |
| **Alto** | Afeta regra de negócio ou análise, mas tem tratamento claro (ex.: valores inconsistentes entre tabelas, datas inválidas) |
| **Médio** | Degrada a qualidade sem bloquear (ex.: nulos em campos opcionais, grafias variadas) |
| **Baixo / Informativo** | Observação ou confirmação de algo esperado |

3. **Achados, do mais crítico ao menos crítico.** Para cada um:

| Campo | Conteúdo |
|---|---|
| ID | `EDA-001`, `EDA-002`... |
| Local | `tabela.coluna` (ou relação entre tabelas) |
| Dimensão | Uma das seis, ou "Tipo" |
| Criticidade | Crítico, Alto, Médio ou Baixo |
| Conhecido | Sim ou não (seção 4) |
| Descrição | O problema, em uma ou duas frases |
| Evidência | Linhas afetadas, total e percentual |
| Exemplo | 1 a 3 casos, com dados pessoais mascarados |
| **Referência** | A **consulta SQL completa e reproduzível** e o **`QueryExecutionId`** do Athena |
| Tratamento sugerido | `CAST`, quarentena, aviso, deduplicação ou correção na origem, ligado às regras de `docs/data-quality.md` |

4. **Cobertura:** matriz de dimensões × 5 tabelas, marcando o que foi verificado, o que não houve problema e o que não foi possível verificar (e por quê).
5. **Resumo de custo:** número de consultas e total de bytes lidos no Athena.
6. **Apêndice:** todas as consultas executadas, em ordem, com o `QueryExecutionId` e o estado.

## 8. Critérios de aceite

- As 6 dimensões e a análise de tipos cobrem as **5 tabelas**.
- **Todo número do relatório** aponta para uma consulta e um `QueryExecutionId` que eu consiga reexecutar.
- Os achados conhecidos estão separados dos novos.
- Nenhum dado pessoal em claro, nenhum comando que altere dados ou infraestrutura.
- Cada achado crítico ou alto vem com um tratamento sugerido para a Silver.

---

<details>
<summary>Pedido original (para referência)</summary>

> Você é um engenheiro de dados especialista, que deve realizar uma análise exploratória nos dados do datalake alumart disponíveis no database bronze no AWS ATHENA na conta AWS e deve identificar problemas de qualidade nos dados. Sejam de campos com tipos indevidos ou problemas de: Completude, Unicidade, Validade, Integridade referencial, Consistência, Temporalidade. Retorne um relatório trazendo as informações organizadas por criticidade e a referência para que eu possa validar as informações do relatório.

</details>
