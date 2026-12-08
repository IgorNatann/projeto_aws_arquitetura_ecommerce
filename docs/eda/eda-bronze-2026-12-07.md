# EDA da camada Bronze (Athena), 07/12/2026

Escopo: database `bronze` (5 tabelas, `us-east-2`, workgroup `primary`), executado só com `SELECT`. Todas as consultas estão em [`sql/`](sql/) e cada número abaixo cita o `QueryExecutionId` do Athena (aba "Recent queries" do console).

## 1. Resumo executivo

- **Volume e cargas:** as contagens batem com o esperado (49, 30, 500, 1485, 1384) e cada tabela tem **1 arquivo** (`"$path"`), então **não há duplicação por reextração**. Chaves primárias sem duplicidade.
- **Nenhum achado Crítico.** Não há perda de dados, chave duplicada nem referência quebrada (exceto `cod_prod` vazio, já conhecido).
- **Alto (4):** datas em texto com 4 formatos e ambiguidade, **7 pedidos `PAGO` sem nenhum pagamento**, grafias de forma de pagamento e canal (11 e 4 valores para 4 e 2 domínios reais), e 5 itens sem produto, com quantidade e valor zero.
- **Novos (não estavam na lista de inconsistências conhecidas):** pedidos `PAGO` sem pagamento, pedidos anteriores ao cadastro do cliente (194 pedidos, 35 de 49 clientes), parcelas em boleto, `st_ativo` constante e `vl_desc_item` sempre zero.
- **O que está limpo:** e-mail e CPF/CNPJ no formato, UF, `tp_pessoa` coerente com o tamanho do documento, `vl_tot_item` e `vl_tot` coerentes com as fórmulas, nenhuma data futura, nenhum pagamento antes do pedido.

## 2. Critérios de criticidade

| Nível | Critério |
|---|---|
| Crítico | Perda de dados, métrica errada ou quebra da Silver |
| Alto | Afeta regra de negócio ou análise, com tratamento claro |
| Médio | Degrada a qualidade sem bloquear |
| Baixo | Observação ou confirmação de algo esperado |

## 3. Achados

Os percentuais usam o total de linhas da tabela. "Conhecido" refere-se à lista de [`docs/data-quality.md`](../data-quality.md).

### Alto

**EDA-001 · `erp_ov_cabe` e `erp_fn_pgto` · Consistência · Conhecido: não**
- **Problema:** 11 pedidos (2,2%) não têm nenhum pagamento. Desses, **7 estão `PAGO`** e 2 `DEVOLVIDO` (sem pagamento, logo sem estorno). Os outros 2 são `PENDENTE` e `CANCELADO`, o que é aceitável.
- **Evidência:** 7 de 317 pedidos `PAGO` (2,2%). Para os 7, `dt_pgto` do pedido está preenchida.
- **Referência:** `q08` (`71b17665-7488-4acb-9445-ab384e00276e`, "pedidos sem pagamento" = 11), `q09` (`992c2619-e669-477b-930b-b2222dd04fc2`, "PAGO sem nenhum pgto" = 7, "DEVOLVIDO sem estorno" = 2), `q10` (`2d19ddef-61be-485a-931c-78e4c6f0b282`, detalhe por status).
- **Tratamento:** sinalizar `pedido_sem_pagamento` e **não** contar esses pedidos como receita paga no Gold, até a origem esclarecer.

**EDA-002 · datas em texto · Validade/Tipo · Conhecido: sim**
- **Problema:** `dt_ov`, `dt_pgto` (pedido e pagamento) e `dt_cad` (cliente) vêm em texto, com 4 formatos.
- **Evidência (`q04`, `e454287f-ddaa-4fb3-a313-add767c3f1de`):**

| Coluna | ISO | Barra | Barra ambígua | Barra MM/DD certa | Barra DD/MM certa | Vazias |
|---|---|---|---|---|---|---|
| `erp_ov_cabe.dt_ov` | 343 | 157 | 76 (15%) | 74 | 7 | 0 |
| `erp_ov_cabe.dt_pgto` | 260 | 122 | 59 | 58 | 5 | 118 |
| `erp_fn_pgto.dt_pgto` | 732 | 295 | 132 | 156 | 7 | 357 |
| `erp_hp_clie.dt_cad` | 47 | 1 | 0 | 0 | 1 | 0 (1 em `DD-MM-AAAA`) |
| `erp_it_prod.dt_cad` | 30 | 0 | 0 | 0 | 0 | 0 |

- **Hipótese (marcada como tal):** nas datas de barra sem ambiguidade, ~92% são `MM/DD`. Isso sustenta a regra da Silver (ambígua = `MM/DD` em pedidos e pagamentos). Com essa leitura, nenhum pagamento fica antes do pedido nem a mais de 30 dias dele (`q14`, `2d3d40df-f323-4539-80e2-8c9983da89e2`), o que é coerente. Não é prova: as 76 ambíguas de `dt_ov` continuam incertas e devem manter o marcador `data_ambigua`.
- **Tratamento:** converter para `date`, manter `data_ambigua`, e usar `TRY(date_parse(...))` na Silver.
- **Observação:** `q12` e `q13` leram a ambígua como `DD/MM` e ficam como comparação. Valem para o intervalo de datas, mas **não** para as regras de ordem entre datas; use `q14`.

**EDA-003 · `cd_pgto` (pedido e pagamento) e `cd_canal` · Validade · Conhecido: sim**
- **Problema:** `cd_pgto` tem 11 grafias para 4 domínios (`PIX`, `CARTAO_CREDITO`, `CARTAO_DEBITO`, `BOLETO`: `pix`/`Pix`, `Cartao Credito`, `cartao_credito`, etc.). `cd_canal` tem 4 grafias para 2 canais (`website`, `app_mobile`/`App Mobile`/`APP_MOBIL`). `APP_MOBIL` (93) é grafia truncada.
- **Evidência (`q05`, `019d7311-1cb5-4f20-b611-eb27e26aa4ed`):** `erp_fn_pgto.cd_pgto` 11 valores, `erp_ov_cabe.cd_pgto` 11, `erp_ov_cabe.cd_canal` 4.
- **Observação:** depois de normalizar (maiúsculas, espaço → `_`), o `cd_pgto` do pedido coincide com o do pagamento em 100% dos casos (`q09`).
- **Tratamento:** `upper(replace(x,' ','_'))` e mapa explícito `APP_MOBIL` → `APP_MOBILE`.

**EDA-004 · `erp_ov_item.cod_prod` · Completude/Integridade · Conhecido: sim**
- **Problema:** 5 itens (0,3%) com `cod_prod` vazio, e **os mesmos 5 têm `qt_item = 0`, `vl_unit = 0.00` e `vl_tot_item = 0.00`**.
- **Referência:** `q02` (`2f38f6aa-04af-40b7-a2e1-db4ada1320de`), `q08`, `q10`.
- **Tratamento:** quarentena (linhas sem produto, quantidade e valor não representam venda). Hoje o `vl_tot` do pedido não depende deles (`q09`: `vl_tot` = soma dos itens − desconto + frete em 100% dos pedidos).

### Médio

**EDA-005 · `erp_hp_clie` / `erp_ov_cabe` · Temporalidade · Conhecido: não**
- **Problema:** 194 pedidos (38,8%) têm `dt_ov` **anterior** ao `dt_cad` do cliente, e atingem **35 de 49 clientes**.
- **Referência:** `q14` (`2d3d40df-f323-4539-80e2-8c9983da89e2`).
- **Hipótese:** é efeito dos dados gerados (cadastro e pedido sorteados de forma independente). Em dado real seria problema grave de cadastro. Não corrigir na Silver, só sinalizar.

**EDA-006 · `erp_fn_pgto.nr_parcela` e `erp_ov_cabe.nr_parcelas` · Validade · Conhecido: não**
- **Problema:** parcelas maiores que 1 em meio que não parcela: 60 pedidos (12%) e 90 pagamentos de **boleto** (51 `BOLETO` + 39 `boleto`) com `nr_parcela` > 1. Em `PIX` e `CARTAO_DEBITO` não ocorre.
- **Referência:** `q11` (`459a4d82-b43c-481c-8c54-3dbf8ced090a`), `q13` (`16284d33-80a2-488b-9a14-1711d479023b`).
- **Observação:** boleto parcelado pode ser regra de negócio real (carnê). Confirmar com a área antes de tratar como erro.

**EDA-007 · `erp_ov_cabe.vl_desc` · Consistência · Conhecido: não**
- **Problema:** o pedido 299 tem desconto (72,07) maior que o total (21,38).
- **Referência:** `q09`, `q10`.
- **Tratamento:** sinalizar `desconto_maior_que_total`.

**EDA-008 · `erp_ov_cabe.vl_tot` x soma dos pagamentos · Consistência · Conhecido: sim**
- **Problema:** 3 pedidos (254, 361, 380) com a soma dos pagamentos R$ 0,06 acima do total (arredondamento das parcelas). As demais 486 pedidos com pagamento batem dentro de R$ 0,05.
- **Referência:** `q09`, `q10`.
- **Tratamento:** tolerância de R$ 0,05, ou ajustar a última parcela.

**EDA-009 · `erp_it_prod.ds_categ` · Consistência · Conhecido: sim**
- **Problema:** 15 grafias para 7 categorias (`cd_categ`). Ex.: `ELET` = `eletronicos` / `Eletrônicos` / `ELETRÔNICOS`; `CASA` = 3 grafias.
- **Referência:** `q05`, `q10`.
- **Observação:** `cd_categ` é consistente com o prefixo do `cd_sku` em 30/30. É a chave confiável para a categoria.
- **Tratamento:** derivar `ds_categ` de um mapa por `cd_categ`.

**EDA-010 · `erp_hp_clie` · Completude · Conhecido: sim**
- **Problema:** 1 cliente com texto `'NULL'` em `ds_email` e 1 em `nr_cpfcnpj` (2% cada). Nulos reais e vazios: 0.
- **Referência:** `q02`.
- **Tratamento:** converter `'NULL'` para `NULL`.

**EDA-011 · `erp_hp_clie.nr_cpfcnpj` · Validade · Conhecido: não**
- **Problema:** 1 documento com sequência óbvia (`000.111.222-33`), formato válido mas não é CPF real (os dígitos verificadores não foram validados, por limitação de SQL).
- **Referência:** `q02` (valor mínimo), `q11`.
- **Tratamento:** validar dígito verificador na Silver e sinalizar.

**EDA-012 · `erp_ov_cabe` · Consistência · Conhecido: sim (parcial)**
- **Problema:** 2 pedidos `DEVOLVIDO` sem pagamento, portanto sem estorno (são os mesmos do EDA-001).
- **Referência:** `q09`, `q10` (pedidos 178 e 455).

### Baixo / informativo

| ID | Observação | Referência |
|---|---|---|
| EDA-013 | `erp_hp_clie.st_ativo` e `erp_it_prod.st_ativo` valem `1` em 100% das linhas (coluna sem informação hoje). | `q02`, `q05` |
| EDA-014 | `erp_ov_item.vl_desc_item` vale `0.00` em 100% das linhas. O desconto só existe no cabeçalho (`vl_desc`, em 153 valores distintos). | `q02`, `q03` |
| EDA-015 | 54 pares (`nr_ov`, `cod_prod`) aparecem em mais de uma linha (55 linhas extras), sem repetir `nr_seq`. Pode ser o mesmo produto em linhas separadas. | `q07` (`b22ee87f-b8ee-47e0-b1e7-37034a3decf1`), `q10` |
| EDA-016 | `dt_pgto` vazia só em pagamentos `RECUSADO` (181) e `PENDENTE` (176), e em pedidos `CANCELADO` (60) e `PENDENTE` (58): **coerente**. | `q13` |
| EDA-017 | O acento aparece como `�` no terminal, mas os bytes no S3 são UTF-8 corretos (`Saúde` = `5361C3BA6465`). Não é problema de dado. | `q06` (`91d51d3e-aeba-418f-90f3-79db5e406a23`) |

## 4. Cobertura

| Dimensão | `erp_hp_clie` | `erp_it_prod` | `erp_ov_cabe` | `erp_ov_item` | `erp_fn_pgto` |
|---|---|---|---|---|---|
| Tipos | OK (`cod_clie`); datas: EDA-002 | OK; datas ISO | OK; datas: EDA-002 | OK | OK; datas: EDA-002 |
| Completude | EDA-010 | OK | EDA-001 | EDA-004 | datas vazias: EDA-016 |
| Unicidade | OK (PK, e-mail, CPF/CNPJ, nome) | OK (PK, SKU, nome) | OK | OK (PK, `nr_seq`); EDA-015 | OK (PK, `cd_nsu`, parcela) |
| Validade | EDA-011; e-mail, UF, tipo: OK | OK | EDA-003, EDA-006, EDA-007 | OK | EDA-003, EDA-006 |
| Integridade | OK (todos têm pedido) | OK (todos têm item) | OK; EDA-001 | EDA-004 | OK |
| Consistência | OK | EDA-009 | EDA-001, EDA-007, EDA-008, EDA-012 | OK (fórmula 100%) | EDA-008 |
| Temporalidade | EDA-005 | OK | EDA-002; sem datas futuras | n/a | OK (nunca antes do pedido) |

**Não verificado:**
- Dígito verificador de CPF/CNPJ (SQL do Athena não oferece função; ver EDA-011).
- Frescor das cargas pela data de gravação no S3 (só há 1 arquivo por tabela; não consultei os metadados do objeto).
- Regra de negócio sobre boleto parcelado (EDA-006), que depende da área.

## 5. Custo

- 14 consultas executadas, todas `SUCCEEDED`. Uma tentativa inicial falhou na sintaxe antes de executar e não consumiu dados.
- Dados lidos: cerca de 7,9 MB no total. Com o mínimo de 10 MB por consulta são ~140 MB faturáveis, na ordem de **US$ 0,0007**.

## 6. Apêndice: consultas

| Arquivo | O que verifica | `QueryExecutionId` | Bytes lidos |
|---|---|---|---|
| `sql/q01.sql` | Linhas e arquivos por tabela | `b915cdc4-d3e1-4df3-a8d0-498cd54d53ba` | 189.528 |
| `sql/q02.sql` | Nulos, vazios, `'NULL'`, distintos, mín/máx de cada coluna | `2f38f6aa-04af-40b7-a2e1-db4ada1320de` | 1.638.982 |
| `sql/q03.sql` | Conversão numérica, negativos e zeros | `b1414f93-c166-4c8b-8b52-6c0e981912c3` | 1.031.376 |
| `sql/q04.sql` | Formatos de data | `e454287f-ddaa-4fb3-a313-add767c3f1de` | 174.174 |
| `sql/q05.sql` | Domínios e grafias | `019d7311-1cb5-4f20-b611-eb27e26aa4ed` | 315.280 |
| `sql/q06_encoding.sql` | Bytes UTF-8 dos acentos | `91d51d3e-aeba-418f-90f3-79db5e406a23` | 2.817 |
| `sql/q07_unicidade.sql` | Chaves e duplicidades de negócio | `b22ee87f-b8ee-47e0-b1e7-37034a3decf1` | 497.968 |
| `sql/q08_integridade.sql` | Chaves estrangeiras, órfãos | `71b17665-7488-4acb-9445-ab384e00276e` | 687.954 |
| `sql/q09_consistencia.sql` | Fórmulas e status | `992c2619-e669-477b-930b-b2222dd04fc2` | 1.513.504 |
| `sql/q10_detalhes.sql` | Detalhe por pedido e categoria | `2d19ddef-61be-485a-931c-78e4c6f0b282` | 587.058 |
| `sql/q11_validade_clie.sql` | Formatos, UF, parcelas, frete | `459a4d82-b43c-481c-8c54-3dbf8ced090a` | 149.638 |
| `sql/q12_temporal.sql` | Intervalo de datas (ambígua como `DD/MM`) | `17dbbcb0-c7d8-40ad-bb05-247782b93fa9` | 300.686 |
| `sql/q13_extra.sql` | `dt_pgto` vazia por status, parcela x meio | `16284d33-80a2-488b-9a14-1711d479023b` | 305.166 |
| `sql/q14_temporal_mmdd.sql` | Ordem das datas (ambígua como `MM/DD`) | `2d3d40df-f323-4539-80e2-8c9983da89e2` | 509.591 |

Limitações: `q09` tem uma verificação de categoria (`normalize NFD`) que não remove acentos e por isso não é usada como evidência (o EDA-009 se apoia em `q05` e `q10`); `q12` usa `DD/MM` para ambíguas (ver nota no EDA-002); `q13` repete o mesmo problema só na linha "pedido anterior ao cadastro" (192), substituída por `q14` (194).
