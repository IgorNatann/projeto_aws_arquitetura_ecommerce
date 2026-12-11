# Volumetria do OLTP

Quantos registros existem em cada tabela do banco de origem (`rds_erp_ecommerce`) e o que esperar de cada carga. Serve de base para dimensionar o Extractor, a Silver e o Athena.

> **No RDS, desde 11/12/2026:** duas cargas de pedidos (a original e a do [teste ponta a ponta](teste-ponta-a-ponta.md)): 49 clientes, 30 produtos, 1000 pedidos, 2958 itens e 2664 pagamentos. Cada chamada de `gerar_dados_pedidos()` soma os volumes abaixo, exceto clientes e produtos.
>
> **Medição:** 6 cargas limpas e independentes no ambiente Docker (PostgreSQL 16, mesma versão do RDS), com `docker compose down -v` entre elas. As cargas na AWS usam os mesmos scripts, então a ordem de grandeza é a mesma.

## Resumo por tabela

| Tabela | Registros | Tipo | Observação |
|---|---:|---|---|
| `erp_hp_clie` | **49** | fixo | `INSERT` literal em `03_seed_clientes.sql` |
| `erp_it_prod` | **30** | fixo | `INSERT` literal em `04_seed_produtos.sql` |
| `erp_ov_cabe` | **500** | fixo | `FOR i IN 1..500` na função geradora |
| `erp_ov_item` | **~1.496** (1.479 a 1.521) | aleatório | 1 a 5 itens por pedido, mais 5 itens sem produto |
| `erp_fn_pgto` | **~1.298** (1.244 a 1.344) | aleatório | 1 registro por parcela; ~3% dos pedidos sem pagamento |
| **Total** | **~3.373** | | |

Tamanho em disco do schema (dados e índices): **~768 kB**.

## Por que alguns números variam

A função `gerar_dados_pedidos()` usa `random()` sem semente, então cada carga produz volumes diferentes nas tabelas de itens e pagamentos. Clientes, produtos e pedidos são sempre iguais.

| Tabela | Regra | Esperado | Medido (6 cargas) |
|---|---|---|---|
| `erp_ov_item` | média de 3 itens por pedido (1 a 5), mais 5 itens extras | ~1.505 | 1.497, 1.491, 1.521, 1.500, 1.479, 1.490 |
| `erp_fn_pgto` | pix e débito: 1 parcela; boleto: 1 a 3; crédito: 1 a 12 | ~1.300 | 1.344, 1.334, 1.315, 1.293, 1.260, 1.244 |
| Pedidos sem pagamento | `random() > 0.03` | ~15 | 20, 14, 8, 14, 14, 19 |

## Valores determinísticos

- **5 itens sem produto:** os pedidos de índice 10, 50, 100, 200 e 350 recebem um item extra com `cod_prod` nulo, `qt_item = 0` e `nr_seq = 99`.
- **Período dos pedidos:** 40% em 2023 (meses 6 a 12) e 60% em 2024 (meses 1 a 12).
- **Cada pedido sorteia um cliente existente**, então um cliente pode ter vários pedidos e outros nenhum.

## Distribuições (uma carga de referência)

| Dimensão | Valores |
|---|---|
| Status do pedido | PAGO 344 (68,8%), DEVOLVIDO 54, PENDENTE 54, CANCELADO 48 |
| Itens por pedido | mínimo 1, média 2,98, máximo 6 (5 itens + o item sem produto) |
| Pagamentos por pedido | mínimo 1, média 2,59, máximo 12 (cartão em 12 parcelas) |
| Peso esperado do status | PAGO ~66,7%; os outros três ~11,1% cada |

## Tamanho em disco (uma carga de referência)

| Tabela | Dados e índices |
|---|---:|
| `erp_ov_item` | 256 kB |
| `erp_fn_pgto` | 232 kB |
| `erp_ov_cabe` | 216 kB |
| `erp_hp_clie` | 32 kB |
| `erp_it_prod` | 32 kB |
| **Schema** | **768 kB** |

## O que isso significa para a plataforma

- **Volume pequeno:** o banco inteiro cabe em memória de uma Lambda com folga. Uma carga completa a cada execução seria viável; a extração incremental por watermark é uma decisão de **arquitetura e de boas práticas**, e não uma necessidade de volume.
- **Arquivos Parquet pequenos:** com este volume, cada partição gerada terá poucos kB. Vale particionar por data de ingestão e não por data do pedido, para evitar milhares de arquivos minúsculos. Isso será decidido na Fase 3.
- **Custo do Athena:** consultas varrem kB a poucos MB, o que fica muito abaixo do mínimo cobrado por consulta (10 MB). O limite de bytes por consulta no workgroup é uma proteção contra crescimento futuro.
- **Testes de escala:** para exercitar o pipeline com mais volume, a função pode ser chamada várias vezes (`SELECT rds_erp_ecommerce.gerar_dados_pedidos();`). Cada chamada adiciona 500 pedidos e ~2.800 linhas de itens e pagamentos. Se isso virar um requisito, vale parametrizar a quantidade de pedidos.

## Como reproduzir a medição

```powershell
docker compose up -d --build --wait
docker compose exec oltp psql -U postgres -d ecommerce -f /docker-entrypoint-initdb.d/99_verificacao.sql
docker compose down -v
```

Para a AWS, o runner já imprime a mesma verificação ao final: `uv run python scripts/apply_oltp.py`.

> Atualize este documento quando o modelo, as cargas ou a função geradora mudarem.
