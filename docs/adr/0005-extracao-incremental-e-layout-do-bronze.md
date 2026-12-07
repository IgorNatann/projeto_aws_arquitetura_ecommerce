# ADR 0005: Extração incremental e layout do Bronze

- **Status:** Proposta
- **Data:** 2026-12-05

## Contexto

O OLTP imita um ERP legado: não há `updated_at`, e as datas são texto em formatos mistos (`sql/oltp/README.md`). O volume é pequeno, cerca de 3,4 mil registros ([volumetria](../oltp-volumetria.md)), mas a extração precisa ser incremental por boas práticas e para ter execução previsível se o volume crescer ([ADR 0002](0002-arquitetura-medalhao-serverless.md)).

## Decisão

**Estratégia por tabela:**

| Tabela | Modo | Watermark |
|---|---|---|
| `erp_hp_clie` (clientes) | Snapshot completo | — |
| `erp_it_prod` (produtos) | Snapshot completo | — |
| `erp_ov_cabe` (pedidos) | Incremental | `nr_ov` |
| `erp_ov_item` (itens) | Incremental | `id_item` |
| `erp_fn_pgto` (pagamentos) | Incremental | `id_pgto` |

- O watermark é a chave primária `SERIAL`, monotônica, e não a data: as datas são texto em formatos ambíguos e não servem para filtrar no banco.
- O estado fica em `s3://<raw>/_control/watermarks/<tabela>.json` (zona de pouso, [ADR 0008](0008-zona-de-pouso-raw.md)). Usa o S3 Gateway Endpoint já existente, sem DynamoDB nem SSM (que exigiria Interface Endpoint).
- O watermark só avança depois que o Parquet foi gravado. Uma falha entre as duas escritas gera duplicatas no Bronze, nunca perda; a Silver deduplica pela chave (entrega *at-least-once* com consumidor idempotente).

**Layout do Bronze:** `rds_erp_ecommerce/<tabela>/ingestion_date=AAAA-MM-DD/<run_id>.parquet`.

- Partição pela data de ingestão, e não pela data do pedido, para evitar milhares de arquivos minúsculos (recomendação da volumetria).
- Os dados ficam como vieram da origem: tipos do Postgres preservados (inteiros, `decimal(p,s)` lidos do `typmod` e texto), mais as colunas de linhagem `_run_id` e `_ingested_at`.
- `run_id` é o nome da execução do Step Functions, o que liga cada arquivo à execução que o gerou.
- Execução sem linhas novas não grava arquivo.

## Alternativas consideradas

- **Watermark por data do pedido:** impossível filtrar no banco com datas em texto e formatos mistos.
- **Adicionar `updated_at` e gatilhos no OLTP:** descaracteriza o "ERP legado", que é parte do exercício.
- **CDC (DMS ou replicação lógica):** captura atualizações, mas tem custo por hora e complexidade fora do escopo.
- **Carga completa de tudo a cada execução:** viável no volume atual, mas não demonstra o padrão incremental.

## Consequências

- **Atualizações em fatos não são capturadas:** se um pedido mudar de `PENDENTE` para `PAGO` no OLTP, o Bronze não recebe a nova versão. Aceitável para o OLTP simulado, que só recebe inserts. Se isso mudar, a evolução é um `updated_at` na origem ou CDC.
- As dimensões são reescritas a cada execução (snapshot); a Silver mantém a versão mais recente de cada chave.
- Reprocessar do zero = apagar `_control/watermarks/` e rodar o pipeline de novo.
