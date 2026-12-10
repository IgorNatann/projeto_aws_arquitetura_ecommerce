# Instruções para agentes de código

Plataforma de dados serverless na AWS (`us-east-2`), em AWS SAM (CloudFormation) e Python. Visão geral no [README](README.md), convenções no [CONTRIBUTING](CONTRIBUTING.md) e decisões em [`docs/adr/`](docs/adr/README.md).

## Regra 1: a conta AWS nunca sai do Free plan

A conta `aws_free_tier` está no **Free plan** e **nunca** pode ser convertida para o plano pago ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)). Antes de propor, configurar ou rodar qualquer coisa na AWS:

- **Nunca** usar o que converte a conta: AWS Organizations (criar ou entrar), Control Tower, AWS Partner Network, acordos HIPAA/SEC no AWS Artifact ou o upgrade do plano (`freetier:UpgradeAccountPlan`, console de Billing).
- **Nunca** desenhar a solução em cima de serviço fora do Free plan, por exemplo: IAM Identity Center (SSO), Security Hub, GuardDuty, Trusted Advisor, Redshift, Kinesis, EMR, Firehose, Transit Gateway, Client VPN, Savings Plans ou instâncias reservadas.
- **Serviço novo:** conferir antes se ele está na [lista do Free plan](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html). Se não estiver, pare e pergunte, sem buscar alternativa que contorne a regra.
- **Guardrail:** a policy `ecom-dp-free-plan-guardrail` ([`iam/free-plan-guardrail.json`](iam/free-plan-guardrail.json)) nega essas ações para o grupo `data_aws_retail_rds`. Não remova nem enfraqueça.
- **Custo:** o que cobra por hora (RDS, IPv4 público, Interface Endpoints, NAT) consome créditos. Prefira o que escala a zero e avise o custo antes de criar.

## Outras regras

- O `infra/sam/template.yaml` (SAM) é dono da infraestrutura das Lambdas ([ADR 0009](docs/adr/0009-sam-no-lugar-do-terraform.md)); não reintroduza Terraform. O RDS e o bucket ficam fora da stack. As exceções são as regras de IP de admin no security group do RDS ([`scripts/rds_acesso_ip.py`](scripts/rds_acesso_ip.py)), o usuário, o grupo e a policy de acesso à conta ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)) e a configuração do RDS, alterada só pela CLI e registrada em ADR ([ADR 0010](docs/adr/0010-protecoes-e-pausa-do-rds.md)). O RDS tem proteção contra exclusão e disco fixo em 20 GB: não desligue a proteção nem religue a autoescala.
- O RDS `database-erp-postgres-rds-pipeline` e o bucket `amnz-s3-datalake-ecommerce` guardam dados reais e foram criados no console e ficam fora da stack SAM ([ADR 0009](docs/adr/0009-sam-no-lugar-do-terraform.md)). Não proponha nada que os recrie, apague ou os coloque na stack: o template só os referencia.
- A zona de pouso `raw/` ([ADR 0008](docs/adr/0008-zona-de-pouso-raw.md)) está suspensa: a Lambda de extração grava direto em `bronze/` ([ADR 0009](docs/adr/0009-sam-no-lugar-do-terraform.md)). Dê a ela só `s3:PutObject` em `bronze/*`, sem acesso a outras camadas. No banco, ela entra como `etl_reader` com token IAM ([ADR 0014](docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md)): só `rds-db:connect` nesse usuário, TLS com `verify-full` e nenhuma senha nem Secrets Manager no código.
- A Lambda Silver (`lambda_silver`, [ADR 0011](docs/adr/0011-silver-dirigida-por-configuracao.md)) roda **fora da VPC**: não acessa o RDS nem o segredo e não deve gerar custo de endpoint. O IAM dela fica restrito a ler `bronze/*`, ler, gravar e apagar em `silver/*` e listar só esses prefixos. As regras de cada tabela ficam no `silver_config.py`, e nomes e tipos no contrato `contracts/silver.json`: mude os dois e as DDLs de `sql/athena/silver/` no mesmo PR.
- A Lambda Gold (`lambda_gold`, [ADR 0012](docs/adr/0012-gold-star-schema-em-lambda.md)) também roda **fora da VPC**, uma tabela por evento `{"table": ...}`. O IAM dela fica restrito a ler `silver/*`, gravar e apagar em `gold/*` e listar só esses prefixos; ela não chama a Glue API. Nomes e tipos ficam no contrato `contracts/gold.json`: mude-o junto com as DDLs de `sql/athena/gold/`. Os domínios de canal e forma de pagamento do `transform.py` seguem os do `silver_config.py`, com valor novo sempre no fim.
- Cada Lambda tem uma pasta em `src/pipeline/` (`lambda_extract_bronze/`, `lambda_extract_silver/` e `lambda_transform_gold/`). Os módulos compartilhados e os contratos ficam na raiz do pacote.
- Identidade: usuário IAM `engenheiro-dados-igor` via `aws login`, nunca access key no disco e nunca o root no dia a dia.
- Deploy: `uv run python scripts/pre_deploy.py` (testes, `sam validate --lint` e `sam build`), depois `uv run python scripts/sam_deploy.py --skip-build` (mostra o change set) e `--execute` só quando o usuário pedir ([ADR 0013](docs/adr/0013-deploy-com-role-de-servico-e-traducao-local.md)). O `sam deploy` direto falha com o `aws login`. A role de serviço `ecom-dp-cfn-deploy` fica fora da stack, com as policies em `iam/`: recurso novo de outro tipo exige ampliar a policy versionada e aplicá-la pela CLI no mesmo PR. Não a apague nem a enfraqueça a ponto de travar a stack.
- Nunca exibir segredos (senha do RDS, `.env`, `~/.aws/credentials`, `~/.aws/login/cache`).
- Commits em Conventional Commits; commit, push e PR só quando o usuário pedir.
