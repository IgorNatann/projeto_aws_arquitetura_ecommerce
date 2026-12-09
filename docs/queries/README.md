# Consultas no Athena

Consultas de exemplo sobre a Gold ([modelo dimensional](../modelo-dimensional.md)). Elas eram publicadas como *saved queries* pelo Terraform (removido, ADR 0009) e rodam no workgroup e no database da Gold quando estes existirem.

| Consulta | Pergunta |
|---|---|
| [`01_top_produtos.sql`](01_top_produtos.sql) | Quais os 10 produtos com maior receita e margem? |
| [`02_vendas_por_uf.sql`](02_vendas_por_uf.sql) | Como se distribuem receita e ticket médio por estado e tipo de cliente? |
| [`03_conciliacao_pagamentos.sql`](03_conciliacao_pagamentos.sql) | Quais pedidos pagos têm valor aprovado diferente do total? |
| [`04_mix_pagamentos_por_trimestre.sql`](04_mix_pagamentos_por_trimestre.sql) | Qual a participação de cada forma de pagamento por trimestre? |

## Validação de qualidade da Silver

Consultas para conferir, no Athena, o que a Silver entregou ([regras](../data-quality.md)). Foram adaptadas da aula "Validação da Silver" do curso aos nomes do contrato [`silver.json`](../../src/pipeline/contracts/silver.json): `nr_ov` virou `id_pedido`, `cd_status` virou `status`, `cod_clie` virou `id_cliente` e assim por diante. Rodam no database `silver`, uma por vez no editor.

| Consulta | Pergunta | Esperado |
|---|---|---|
| [`silver/01_log_qualidade.sql`](silver/01_log_qualidade.sql) | O que a Silver removeu ou anulou, por tabela e etapa? | Os itens removidos (EDA-004) e os campos anulados |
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

As views ficam em [`sql/athena/views/`](../../sql/athena/views) e são criadas (ou atualizadas) no database Gold por um script, depois que as tabelas existirem:

```powershell
uv run python scripts/athena_views.py      # --workgroup e --database têm os valores do dev como padrão
```

| View | Conteúdo |
|---|---|
| `vw_vendas_mensais` | Pedidos, unidades, receita e ticket médio por mês e canal |
| `vw_receita_por_categoria` | Receita, custo e margem bruta por mês e categoria |
| `vw_resumo_clientes` | Pedidos, receita, primeiro e último pedido por cliente (base para RFM) |

## Custo e limites

- O workgroup força o resultado criptografado em `s3://amnz-s3-datalake-ecommerce/athena-results/` (expira em 7 dias) e corta qualquer consulta que leia mais de 100 MB (`athena_bytes_scanned_cutoff`).
- Com o volume atual, cada consulta lê poucos kB e paga o mínimo de 10 MB por consulta (cerca de USD 0,00005).

## Testes sem AWS

`tests/test_athena.py` roda o pipeline contra o OLTP do Docker e executa todas as views e consultas no DuckDB sobre o Parquet da Gold. Isso pega erros de coluna, join e sintaxe sem custo; diferenças de dialeto entre DuckDB e Athena (Trino) ainda podem existir, então a primeira execução no Athena é a validação final.
