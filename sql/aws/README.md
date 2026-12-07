# SQL exclusivo da AWS

Scripts aplicados só no RDS, **depois** de `sql/oltp/`, com `uv run python scripts/apply_oltp.py --aws`. São idempotentes: rodar de novo não muda nada.

| Script | Conteúdo |
|---|---|
| `01_etl_reader.sql` | Usuário `etl_reader` (somente leitura, login por IAM) usado pelo Extractor, com `CONNECT` no banco atual (`PGDATABASE`) |
| `02_engenheiro_dados.sql` | Usuário `engenheiro_dados_igor` (login por senha) com acesso total ao schema `rds_erp_ecommerce`: o schema e os objetos passam ao papel `rds_erp_ecommerce_owner`, do qual ele e o root são membros. Não é administrador da instância (não cria usuários). |

A senha do `engenheiro_dados_igor` não fica em SQL: `uv run python scripts/rds_admin.py senha --usuario engenheiro_dados_igor` gera, aplica e mostra uma vez.

Ficam fora de `sql/oltp/` porque dependem do papel `rds_iam`, que não existe no PostgreSQL do Docker. O IP da máquina precisa estar liberado no RDS (`scripts/rds_acesso_ip.py`).
