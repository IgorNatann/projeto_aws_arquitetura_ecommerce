# SQL exclusivo da AWS

Scripts aplicados só no RDS, **depois** de `sql/oltp/`, com `uv run python scripts/apply_oltp.py --aws`. São idempotentes: rodar de novo não muda nada.

| Script | Conteúdo |
|---|---|
| `01_etl_reader.sql` | Usuário `etl_reader` (somente leitura, login por IAM), com `CONNECT` no banco atual (`PGDATABASE`). **Não é usado hoje:** a autenticação IAM está desligada no RDS, e a Lambda de extração entra com o usuário do segredo. Fica para a [melhoria 2](../../docs/melhorias-futuras.md#2-autenticação-iam-do-rds-no-lugar-do-secrets-manager) |
| `02_engenheiro_dados.sql` | Usuário `engenheiro-dados-igor` (login por senha; mesmo nome do usuário IAM, entre aspas duplas no SQL por causa do hífen) com acesso total ao schema `rds_erp_ecommerce`: o schema e os objetos passam ao papel `rds_erp_ecommerce_owner`, do qual ele e o root são membros. Não é administrador da instância (não cria usuários). |

A senha do `engenheiro-dados-igor` não fica em SQL: `uv run python scripts/rds_admin.py senha --usuario engenheiro-dados-igor` gera, aplica e mostra uma vez. Ele é o usuário do dia a dia no banco; o `root` (usuário mestre do RDS) fica para administração. Quem usa cada usuário hoje, e o que falta: [`docs/acesso-a-conta.md`](../../docs/acesso-a-conta.md#identidades-em-uso).

Ficam fora de `sql/oltp/` porque só fazem sentido no RDS: o `01` depende do papel `rds_iam`, que não existe no PostgreSQL do Docker, e o `02` cria o usuário pessoal do engenheiro. O IP da máquina precisa estar liberado no RDS (`scripts/rds_acesso_ip.py`).
