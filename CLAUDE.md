# Instruções para agentes de código

Plataforma de dados serverless na AWS (`us-east-2`), em Terraform e Python. Visão geral no [README](README.md), convenções no [CONTRIBUTING](CONTRIBUTING.md) e decisões em [`docs/adr/`](docs/adr/README.md).

## Regra 1: a conta AWS nunca sai do Free plan

A conta `aws_free_tier` está no **Free plan** e **nunca** pode ser convertida para o plano pago ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)). Antes de propor, configurar ou rodar qualquer coisa na AWS:

- **Nunca** usar o que converte a conta: AWS Organizations (criar ou entrar), Control Tower, AWS Partner Network, acordos HIPAA/SEC no AWS Artifact ou o upgrade do plano (`freetier:UpgradeAccountPlan`, console de Billing).
- **Nunca** desenhar a solução em cima de serviço fora do Free plan, por exemplo: IAM Identity Center (SSO), Security Hub, GuardDuty, Trusted Advisor, Redshift, Kinesis, EMR, Firehose, Transit Gateway, Client VPN, Savings Plans ou instâncias reservadas.
- **Serviço novo:** conferir antes se ele está na [lista do Free plan](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html). Se não estiver, pare e pergunte, sem buscar alternativa que contorne a regra.
- **Guardrail:** a policy `ecom-dp-free-plan-guardrail` ([`infra/iam/free-plan-guardrail.json`](infra/iam/free-plan-guardrail.json)) nega essas ações para o grupo `data_aws_retail_rds`. Não remova nem enfraqueça.
- **Custo:** o que cobra por hora (RDS, IPv4 público, Interface Endpoints, NAT) consome créditos. Prefira o que escala a zero e avise o custo antes de criar.

## Outras regras

- O Terraform é dono da infraestrutura ([ADR 0001](docs/adr/0001-terraform-como-iac.md)). As exceções são as regras de IP de admin no security group do RDS ([`scripts/rds_acesso_ip.py`](scripts/rds_acesso_ip.py)) e o usuário, o grupo e a policy de acesso à conta ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)).
- O RDS `database-erp-postgres-rds-pipeline` e o bucket `amnz-s3-datalake-ecommerce` guardam dados reais e foram adotados por import ([ADR 0007](docs/adr/0007-adocao-do-rds-e-do-s3-existentes.md)). Não proponha nada que os recrie: confira no `plan` que não há `must be replaced` nem `destroy`.
- A zona de pouso `raw/` é isolada de propósito ([ADR 0008](docs/adr/0008-zona-de-pouso-raw.md)): só o Extractor escreve, só a Lambda Bronze lê, e só o que passa no contrato `src/pipeline/contracts/bronze.json` chega ao Bronze. Não afrouxe a bucket policy nem dê ao Extractor acesso a outras camadas.
- Identidade: usuário IAM `engenheiro-dados-igor` via `aws login`, nunca access key no disco e nunca o root no dia a dia.
- Nunca exibir segredos (senha do RDS, `.env`, `~/.aws/credentials`, `~/.aws/login/cache`).
- Commits em Conventional Commits; commit, push e PR só quando o usuário pedir.
