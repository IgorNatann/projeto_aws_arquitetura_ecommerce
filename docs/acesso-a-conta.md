# Acesso à conta AWS e ao banco

**Regra:** o root é só para administração, tanto na conta AWS quanto no banco. O dia a dia usa o usuário IAM `engenheiro-dados-igor` e, no RDS, o usuário de mesmo nome. Cada aplicação tem a própria identidade, com o mínimo de permissão ([ADR 0006](adr/0006-conta-free-plan-e-acesso-iam.md), [#37](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/37)).

> **Atenção: são dois "root" diferentes.**
> - O **root da conta AWS** é o login com o e-mail da conta. Ele pode tudo, inclusive mudar o plano e encerrar a conta.
> - O **`root` do RDS** é o usuário mestre do PostgreSQL (`rds_superuser`). Ele foi criado junto com a instância e só existe dentro do banco.
>
> Os dois têm o mesmo nome, mas não têm relação. Nenhum deles deve ser usado no dia a dia nem por aplicação.

## Identidades em uso

Levantamento de 10/12/2026, feito pela CLI (IAM, RDS, Lambda e Secrets Manager).

### Conta AWS

| Identidade | Para que serve | Credencial | Situação |
|---|---|---|---|
| **Root da conta** | Só o que exige a conta raiz: plano e créditos, fechamento da conta, recuperação de acesso e criação do acesso inicial | Senha e MFA (ativo) | ⚠️ **Ainda tem uma access key ativa**, criada em 07/12. A CLI e o MCP da AWS desta máquina ainda entram como root por ela. Ver [o que falta](#o-que-falta-para-o-root-sair-do-dia-a-dia) |
| **Usuário IAM `engenheiro-dados-igor`** | Todo o dia a dia: CLI, deploy, Athena, console | `aws login` (sessão temporária de até 12 h), console com MFA, **sem access key** | ✅ Em uso. Faz os deploys desde 09/12 ([ADR 0013](adr/0013-deploy-com-role-de-servico-e-traducao-local.md)) |
| Grupo `data_aws_retail_rds` | Permissões do usuário IAM | `AdministratorAccess` + guardrail `ecom-dp-free-plan-guardrail` | ✅ |
| Role `ecom-dp-cfn-deploy` | Assumida pelo CloudFormation no deploy | Só o serviço `cloudformation.amazonaws.com` desta conta | ✅ Fora da stack, com as policies em [`iam/`](../iam/) |
| Role da Lambda de extração | `lambda_extract_bronze` | Gerenciada pela stack | ✅ `s3:PutObject` em `bronze/*`, leitura do segredo `prod/dataretail_rds/postgres` e rede da VPC |
| Role da Lambda Silver | `lambda_silver` | Gerenciada pela stack | ✅ Lê `bronze/*` e lê, grava e apaga em `silver/*` |
| Role da Lambda Gold | `lambda_gold` | Gerenciada pela stack | ✅ Lê `silver/*` e grava e apaga em `gold/*` |

### Banco (RDS `database-erp-postgres-rds-pipeline`, banco `postgres`)

| Usuário do banco | Para que serve | Login | Situação |
|---|---|---|---|
| **`root`** (usuário mestre) | Administração: criar usuários e papéis e rodar `apply_oltp.py --aws` | Senha (no `.env` local e no segredo) | ⚠️ **Ainda é usado no dia a dia**: o segredo `prod/dataretail_rds/postgres`, lido pela Lambda de extração, guarda o `root`, e o DBeaver também conecta com ele |
| **`"engenheiro-dados-igor"`** | Dia a dia: consultas e manutenção do schema `rds_erp_ecommerce`, sem ser administrador da instância | Senha, gerada por `scripts/rds_admin.py senha` | ⬜ Previsto em [`sql/aws/02_engenheiro_dados.sql`](../sql/aws/02_engenheiro_dados.sql), ainda não criado |
| Usuário só de leitura da extração | Lambda de extração: `SELECT` no schema `rds_erp_ecommerce` | Senha no segredo, no lugar do `root` | ⬜ A criar ([#37](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/37)) |
| `etl_reader` | Leitura da extração pelo desenho antigo, com autenticação IAM | Token IAM (`rds_iam`) | ⏸ Previsto em [`sql/aws/01_etl_reader.sql`](../sql/aws/01_etl_reader.sql), mas **não funciona hoje**: a autenticação IAM está desligada no RDS. Volta se a [melhoria 2](melhorias-futuras.md#2-autenticação-iam-do-rds-no-lugar-do-secrets-manager) for adotada, no lugar do usuário só de leitura com senha |

No ambiente local (Docker), o usuário é o `postgres`, com senha descartável e só em `127.0.0.1`.

### O que falta para o root sair do dia a dia

Na conta AWS:
1. Em cada máquina, entrar com `aws login` como `engenheiro-dados-igor` ([passo a passo](#em-cada-máquina)). O MCP da AWS usa a mesma credencial da CLI.
2. Tirar a access key do root do `~/.aws/credentials`. Enquanto ela estiver lá, a CLI continua usando o root mesmo depois do `aws login`.
3. Desativar e apagar a access key do root no console: **conta root > Security credentials > Access keys**. A AWS recomenda que o root não tenha nenhuma access key.

No banco:
1. Criar o `"engenheiro-dados-igor"` com `uv run python scripts/apply_oltp.py --aws` e gerar a senha com `scripts/rds_admin.py senha --usuario engenheiro-dados-igor`.
2. Trocar a conexão do DBeaver para ele.
3. Criar o usuário só de leitura da extração e passar o segredo `prod/dataretail_rds/postgres` para ele. A Lambda não muda, porque ela só lê o segredo.

O critério de pronto da [#37](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/37): nenhum uso do root no dia a dia, nem na AWS nem no banco, e a extração lendo com um usuário só de leitura.

### Como conferir

```powershell
aws sts get-caller-identity --query Arn --output text   # deve terminar em :user/engenheiro-dados-igor, nunca em :root
aws iam get-account-summary --query "SummaryMap.[AccountMFAEnabled,AccountAccessKeysPresent]" --output text   # esperado: 1 0 (MFA no root e nenhuma access key nele)
aws rds describe-db-instances --db-instance-identifier database-erp-postgres-rds-pipeline --query "DBInstances[0].[MasterUsername,IAMDatabaseAuthenticationEnabled]" --output text
```

Para saber com qual usuário a Lambda entra no banco, sem exibir a senha, consulte só o campo `username` do segredo ou o `current_user` no log da conexão. Nunca imprima o segredo inteiro.

## Criar o acesso (uma vez)

O grupo, o usuário e a policy foram criados uma vez pela CLI, com o root:

```powershell
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://iam/free-plan-guardrail.json
$conta = aws sts get-caller-identity --query Account --output text
aws iam create-policy --policy-name ecom-dp-free-plan-guardrail --policy-document file://iam/free-plan-guardrail.json
aws iam create-group --group-name data_aws_retail_rds
aws iam attach-group-policy --group-name data_aws_retail_rds --policy-arn arn:aws:iam::aws:policy/AdministratorAccess
aws iam attach-group-policy --group-name data_aws_retail_rds --policy-arn "arn:aws:iam::${conta}:policy/ecom-dp-free-plan-guardrail"
aws iam create-user --user-name engenheiro-dados-igor
aws iam add-user-to-group --group-name data_aws_retail_rds --user-name engenheiro-dados-igor
```

No console, uma vez (com o root): **IAM > Users > engenheiro-dados-igor > Security credentials**, *Enable console access* (senha) e *Assign MFA device*.

## Em cada máquina

```powershell
aws logout                            # se houver sessão do root
aws login                             # abre o navegador: entre como engenheiro-dados-igor (IAM user)
aws sts get-caller-identity           # deve mostrar :user/engenheiro-dados-igor
```

Se o `aws login` voltar com o root, o navegador reaproveitou a sessão do console: saia dela ou use uma janela anônima. Se o `get-caller-identity` continuar mostrando o root, há uma access key no `~/.aws/credentials`: remova-a (passo 2 acima).

## Conferir o guardrail

```powershell
aws iam simulate-principal-policy --policy-source-arn "arn:aws:iam::${conta}:user/engenheiro-dados-igor" --action-names organizations:CreateOrganization freetier:UpgradeAccountPlan --query "EvaluationResults[].[EvalActionName,EvalDecision]" --output table
```
