# SQL exclusivo da AWS

Scripts aplicados pela Lambda `oltp-loader` **depois** de `sql/oltp/`, apenas no RDS. São idempotentes e rodam a cada invocação.

| Script | Conteúdo |
|---|---|
| `01_etl_reader.sql` | Usuário `etl_reader` (somente leitura, login por IAM) usado pelo Extractor |

Ficam fora de `sql/oltp/` porque dependem do papel `rds_iam`, que não existe no PostgreSQL do Docker.
