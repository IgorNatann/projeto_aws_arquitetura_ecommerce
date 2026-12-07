# Consultas no Athena

Consultas de exemplo sobre a Gold ([modelo dimensional](../modelo-dimensional.md)). Elas eram publicadas como *saved queries* pelo Terraform (removido, ADR 0009) e rodam no workgroup e no database da Gold quando estes existirem.

| Consulta | Pergunta |
|---|---|
| [`01_top_produtos.sql`](01_top_produtos.sql) | Quais os 10 produtos com maior receita e margem? |
| [`02_vendas_por_uf.sql`](02_vendas_por_uf.sql) | Como se distribuem receita e ticket médio por estado e tipo de cliente? |
| [`03_conciliacao_pagamentos.sql`](03_conciliacao_pagamentos.sql) | Quais pedidos pagos têm valor aprovado diferente do total? |
| [`04_mix_pagamentos_por_trimestre.sql`](04_mix_pagamentos_por_trimestre.sql) | Qual a participação de cada forma de pagamento por trimestre? |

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
