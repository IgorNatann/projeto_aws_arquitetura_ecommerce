# OLTP: banco transacional do e-commerce (RDS PostgreSQL)

Scripts de criação e carga do banco de origem. O modelo imita um ERP legado (nomes crípticos, datas como texto) e carrega **inconsistências propositais**, que serão tratadas na camada Silver.

Tudo vive no schema `rds_erp_ecommerce`. Cada script define o `search_path` sozinho.

## Ordem de execução

| Script | Conteúdo |
|---|---|
| `01_create_schema.sql` | Schema `rds_erp_ecommerce` |
| `02_create_tables.sql` | 5 tabelas e índices |
| `03_seed_clientes.sql` | 49 clientes |
| `04_seed_produtos.sql` | 30 produtos |
| `05_fn_gerar_dados_pedidos.sql` | Cria a função geradora (não executa) |
| `06_seed_pedidos.sql` | Executa a função: 500 pedidos, itens e pagamentos |
| `99_verificacao.sql` | Contagem de registros por tabela |

Os scripts `01` e `02` são idempotentes. As cargas `03` a `06` **não** são: rode uma única vez por banco, ou recrie o schema antes (`DROP SCHEMA rds_erp_ecommerce CASCADE;`).

## Como aplicar

**Local (Docker):** os scripts já vão dentro da imagem e rodam na primeira subida.

```powershell
docker compose up -d --build --wait
```

**AWS (RDS) ou qualquer Postgres:** use o runner, que lê o `.env` (ou `--env-file .env.local`).

```powershell
uv run python scripts/apply_oltp.py
```

Alternativa manual com `psql` (nunca versionar credenciais):

```powershell
$env:PGPASSWORD = "<senha>"
Get-ChildItem sql/oltp/*.sql | Sort-Object Name | ForEach-Object {
    psql -h <host> -U <usuario> -d <banco> -v ON_ERROR_STOP=1 -f $_.FullName
}
```

Volumetria por tabela: [`docs/oltp-volumetria.md`](../../docs/oltp-volumetria.md).

## Tabelas

| Tabela | Legado | Descrição |
|---|---|---|
| `erp_hp_clie` | Head de Pessoa - Cliente | Clientes (PF/PJ) |
| `erp_it_prod` | Item de Produto | Produtos e categorias |
| `erp_ov_cabe` | Ordem de Venda - Cabeçalho | Pedidos |
| `erp_ov_item` | Ordem de Venda - Item | Itens do pedido |
| `erp_fn_pgto` | Financeiro - Pagamento | Pagamentos por parcela |

## Inconsistências propositais (alvo da Data Quality)

- Datas armazenadas como texto, em formatos mistos (`YYYY-MM-DD`, `MM/DD/YYYY`, `DD/MM/YYYY`, `DD-MM-YYYY`).
- Textos `'NULL'` em e-mail e CPF/CNPJ.
- Categorias de produto com caixa e acentuação variadas.
- Canal e forma de pagamento com grafias diferentes (`pix`/`Pix`/`PIX`, `APP_MOBIL`).
- ~3% dos pedidos sem pagamento e 5 itens sem produto (`cod_prod` nulo).
- Pedidos parcelados com `vl_pgto` arredondado por parcela, então a soma pode diferir do total.
