# Consultas no Athena

## Perguntas de negócio sobre a Gold

Uma consulta por pergunta do [modelo da Gold](../gold_model.md) (seção 4). Rodam no database `gold`, depois das DDLs de [`sql/athena/gold/`](../../sql/athena/gold/) e das views.

| Consulta | Pergunta |
|---|---|
| [`gold/01_tamanho_do_negocio.sql`](gold/01_tamanho_do_negocio.sql) | Qual o tamanho do negócio (pedidos, itens, clientes, receita e ticket médio)? |
| [`gold/02_receita_mensal.sql`](gold/02_receita_mensal.sql) | Como a receita evolui mês a mês? |
| [`gold/03_canal_mes_a_mes.sql`](gold/03_canal_mes_a_mes.sql) | Algum canal está crescendo ou caindo em relação ao mês anterior? |
| [`gold/04_top_produtos.sql`](gold/04_top_produtos.sql) | Quais os 10 produtos com maior receita e margem? |
| [`gold/05_top_clientes.sql`](gold/05_top_clientes.sql) | Quais os 10 clientes com maior receita? |
| [`gold/06_sazonalidade.sql`](gold/06_sazonalidade.sql) | Quais meses e trimestres vendem mais? |
| [`gold/07_fim_de_semana_vs_dia_util.sql`](gold/07_fim_de_semana_vs_dia_util.sql) | Fim de semana, feriado ou dia útil: qual vende mais por dia? |

## Validação de qualidade da Silver

Consultas para conferir, no Athena, o que a Silver entregou ([regras](../data-quality.md)). Foram adaptadas da aula "Validação da Silver" do curso aos nomes do contrato [`silver.json`](../../src/pipeline/contracts/silver.json): `nr_ov` virou `id_pedido`, `cd_status` virou `status`, `cod_clie` virou `id_cliente` e assim por diante. Rodam no database `silver`, uma por vez no editor.

| Consulta | Pergunta | Esperado |
|---|---|---|
| [`silver/01_log_qualidade.sql`](silver/01_log_qualidade.sql) | O que a Silver removeu ou anulou na última execução, por tabela e etapa? | Os itens removidos (EDA-004) e os campos anulados. O log acumula todas as execuções, então a consulta filtra a mais recente |
| [`silver/02_pedidos_pagos_sem_pagamento.sql`](silver/02_pedidos_pagos_sem_pagamento.sql) | Há pedido `PAGO` sem linha em `pagamentos`? | Sim: achado conhecido da origem, marcado em `sem_pagamento` (EDA-001) |
| [`silver/03_unicidade_chaves.sql`](silver/03_unicidade_chaves.sql) | As chaves das 5 tabelas são únicas? | `duplicados = 0` em todas |
| [`silver/04_emails_invalidos.sql`](silver/04_emails_invalidos.sql) | Sobrou e-mail fora do formato? | `emails_invalidos = 0`: o inválido é anulado |
| [`silver/05_quantidade_itens.sql`](silver/05_quantidade_itens.sql) | Há item com quantidade zero ou negativa? | `0` e `0`: o item é removido |
| [`silver/06_pedidos_por_status.sql`](silver/06_pedidos_por_status.sql) | Como os pedidos se distribuem por status? | Só `PAGO`, `CANCELADO`, `PENDENTE` e `DEVOLVIDO` |
| [`silver/07_pedidos_por_canal.sql`](silver/07_pedidos_por_canal.sql) | Como os pedidos se distribuem por canal? | Só `WEBSITE` e `APP_MOBILE` |

**Diferenças em relação ao curso:**
- **Regex do e-mail:** a consulta usa a mesma de [`cleaning.py`](../../src/pipeline/cleaning.py). A do curso marcava e-mails válidos como inválidos: no Athena a barra dentro das aspas não é escape.
- **Quantidade:** o curso aceita a negativa e só a sinaliza; aqui o item com quantidade `<= 0` é removido e vai para o log.
- **Log de qualidade:** a tabela `silver.data_quality_log` é criada por DDL ([`06_data_quality_log.sql`](../../sql/athena/silver/06_data_quality_log.sql)), sem crawler.

`tests/test_silver_quality_queries.py` roda as 7 consultas no DuckDB sobre a Silver gerada pelos fixtures dos testes. Assim, uma coluna renomeada quebra o teste antes de quebrar a consulta no Athena.

## Views

As views ficam em [`sql/athena/views/`](../../sql/athena/views) e são criadas (ou atualizadas) no database `gold` por um script, depois que as tabelas existirem:

```powershell
uv run python scripts/athena_views.py --dry-run   # lista as views
uv run python scripts/athena_views.py             # workgroup primary, database gold
```

| View | Conteúdo |
|---|---|
| `gold.fact_channel_performance` | Pedidos, itens, clientes únicos, receita bruta e líquida, desconto, frete, ticket médio e % de desconto por mês e canal |
| `gold.fact_product_performance` | Pedidos, itens, receita bruta e líquida, desconto, frete, ticket médio por item e margem bruta por mês e produto |

## Custo e limites

- As consultas rodam no workgroup `primary`, que não tem local de resultados nem limite de bytes lidos por consulta (pendente na [#12](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/12)). Pela CLI, passe `--result-configuration OutputLocation=s3://amnz-s3-datalake-ecommerce/athena-results/`. Os resultados ficam criptografados pela criptografia padrão do bucket (SSE-S3) e não expiram: o bucket não tem regra de ciclo de vida.
- Com o volume atual, cada consulta lê poucos kB e paga o mínimo de 10 MB por consulta (cerca de USD 0,00005).

## Testes sem AWS

`tests/test_athena.py` gera a Gold com a Lambda Gold sobre a Silver dos fixtures de teste e executa as views e as 7 consultas no DuckDB, conferindo os resultados. Isso pega erros de coluna, join e sintaxe sem custo; diferenças de dialeto entre DuckDB e Athena (Trino) ainda podem existir, então a primeira execução no Athena é a validação final.
