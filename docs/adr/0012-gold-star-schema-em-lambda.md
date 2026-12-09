# ADR 0012: Gold em star schema por Lambda, uma tabela por evento

- **Status:** Aceita
- **Data:** 2026-12-09
- **Contexto do pedido:** [`prompts/gold_prompt.txt`](../../prompts/gold_prompt.txt), aula "Construindo o Lambda da Gold", issues #10 e #52

## Contexto

A Silver dirigida por configuração ([ADR 0011](0011-silver-dirigida-por-configuracao.md)) está publicada. A Gold antiga (`src/pipeline/gold.py`, do desenho com Terraform) dependia da Silver antiga e estava com os testes suspensos.

O desenho da Gold (antes `gold-modelagem.md`, hoje [`gold_model.md`](../gold_model.md)) deixou quatro decisões em aberto. A comparação com o curso ([`curso-vs-projeto.md`](../curso-vs-projeto.md)) e o item 4 das [melhorias futuras](../melhorias-futuras.md) propunham fazer a Gold em SQL (CTAS ou dbt). O [ADR 0009](0009-sam-no-lugar-do-terraform.md) diz que o curso é a trilha final.

## Decisão

Em 09/12/2026, o dono do projeto escolheu seguir a aula, com quatro ajustes.

**Lambda, como no curso.**
- A `lambda_gold` (handler `pipeline.lambda_transform_gold.lambda_function.handler`) processa uma tabela por evento: `{"table": "<tabela>"}`.
- O código fica em quatro módulos, um por responsabilidade:
  - `lambda_function.py`: o handler e a orquestração;
  - `catalog.py`: as fontes de cada tabela, o builder, o modo de escrita e a partição;
  - `transform.py`: as regras de negócio, só com pandas e sem import da AWS;
  - `storage.py`: a leitura da Silver e a gravação da Gold no S3.
- As dimensões e a `fact_sales` são substituídas por inteiro, gravando o arquivo novo antes de apagar o antigo.
- A `fact_inventory` é APPEND, com um arquivo por dia de snapshot, e nunca apaga o histórico.

**1. Nomes:** as tabelas usam os nomes do curso (`dim_customer`, `dim_product`, `dim_canal`, `dim_pagamento`, `dim_date`, `fact_sales` e `fact_inventory`). As colunas usam os nomes da Silver do projeto.

**2. Métricas corrigidas:** o desconto e o frete do cabeçalho do pedido são rateados pela soma dos itens, em centavos, com a sobra no último item. A soma fecha com o pedido. A aula divide o frete pelo total do pedido e ignora o desconto do cabeçalho (EDA-014).

**3. Catálogo por DDL versionada:**
- [`sql/athena/gold/`](../../sql/athena/gold/) cria o catálogo, com *partition projection*, como na Silver.
- Um teste compara as DDLs com o contrato [`gold.json`](../../src/pipeline/contracts/gold.json).
- A Lambda não chama a Glue API. A aula criava as tabelas e as partições com `ensure_glue_table` e `register_glue_partitions`.

**4. Chaves como no curso:**
- `customer_key` e `product_key` são a chave natural.
- `canal_key` e `pagamento_key` são a posição do valor no domínio da Silver, em ordem fixa conferida por teste.
- Toda dimensão tem o membro desconhecido `-1`.

**Infra.**
- A `lambda_gold` roda fora da VPC, sem acesso ao RDS nem ao segredo e sem custo de endpoint.
- Usa a layer AWS SDK for pandas e um log group com 14 dias de retenção.
- O IAM dá leitura em `silver/*`, escrita e exclusão em `gold/*` e listagem só desses prefixos.

**Legado.** Saem `src/pipeline/gold.py`, `tests/test_gold.py`, o `gold.json` antigo, as views de `sql/athena/views/` e as consultas de `docs/queries/` da Gold antiga. O [`modelo-dimensional.md`](../modelo-dimensional.md) fica como histórico.

## Alternativas consideradas

- **Gold em SQL no Athena (CTAS ou dbt),** proposta no item 4 das melhorias futuras. O modelo é join e agregação, e o SQL seria mais curto. Mas foge da aula, que é a trilha do projeto (ADR 0009), e cobra por dado escaneado a cada reconstrução. Continua como evolução possível.
- **Surrogate key por hash** (primeiro desenho da Gold). É estável e não depende de ordem, mas diverge da aula e dificulta conferir a dimensão contra a Silver a olho.
- **Registro no Glue pela Lambda,** como na aula. Exige `glue:*` no IAM da função e espalha o schema entre o código e o catálogo. A DDL versionada segue o mesmo contrato do Parquet e é testada.

## Consequências

- **Domínios:** um canal ou forma de pagamento novo exige mudar o `silver_config.py` e o `transform.py` no mesmo PR, com o valor novo no fim da lista para não mudar as chaves existentes. Um teste falha se os dois divergirem.
- **Orquestração:** ainda não há. Cada tabela é uma invocação; encadear Silver → Gold (Step Functions ou EventBridge, ambos no Free plan) fica para a próxima etapa.
- **Volume:** a Gold relê a Silver inteira das fontes de cada tabela. Com volume grande, a `fact_sales` deve regravar só as partições afetadas.
- **Margem:** a margem por produto usa o custo atual. O custo de cada dia passa a existir com os snapshots da `fact_inventory`.
