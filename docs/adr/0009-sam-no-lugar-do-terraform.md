# ADR 0009: AWS SAM no lugar do Terraform

- **Status:** Aceita
- **Data:** 2026-12-07
- **Substitui:** [0001](0001-terraform-como-iac.md) e as partes de Terraform das ADRs [0004](0004-rede-e-credenciais-do-rds.md) e [0007](0007-adocao-do-rds-e-do-s3-existentes.md)

## Contexto

O projeto seguia o curso e foi construído com Terraform. O curso não usa Terraform neste momento, e a trilha dele passa a ser a versão final do projeto: a infraestrutura das Lambdas sai de um `infra/sam/template.yaml` (SAM) e a plataforma evolui por etapas, começando por uma Lambda que lê o RDS e grava no S3.

## Decisão

- **AWS SAM (CloudFormation)** é a ferramenta de infraestrutura: `infra/sam/template.yaml`, com a Lambda em `infra/sam/lambda_extract/` (desde 2026-12-08 em `src/pipeline/lambda_extract_bronze/`, junto do código da Silver; [ADR 0011](0011-silver-dirigida-por-configuracao.md)); comandos `sam validate --lint`, `sam build` e `sam deploy`.
- O **RDS** `database-erp-postgres-rds-pipeline` e o bucket `amnz-s3-datalake-ecommerce` continuam como estão, criados no console, e **ficam fora da stack**. O template só os referencia (parâmetros e variáveis de ambiente). Assim, apagar a stack nunca apaga dados reais.
- **Bibliotecas da Lambda de extração:** `psycopg2-binary` 2.9.10 (empacotado pelo `sam build` a partir do `requirements.txt`) e `boto3` (já presente no runtime Python 3.12). Lê o segredo no Secrets Manager e grava CSV em `bronze/` do bucket. O código do `src/pipeline/` continua com `pg8000` e `pyarrow` (layer AWS SDK for pandas).
- Todo o Terraform foi removido (módulos, ambientes e bootstrap de `infra/`, workflow, hooks e TFLint). A pasta `infra/` agora só tem `sam/`. O último commit com ele está na tag `pre-sam`.
- O **guardrail** do Free plan segue valendo e foi movido para `iam/free-plan-guardrail.json`. O acesso à conta está em [`docs/acesso-a-conta.md`](../acesso-a-conta.md).

## Decisões de rede, credenciais e destino

- **Credenciais do banco:** segredo `prod/dataretail_rds/postgres` no Secrets Manager (já existe; custa cerca de US$ 0,40 ao mês). Ele traz `username`, `password`, `host` e `port`, mas não o nome do banco, que vem da variável `DB_NAME` (`postgres`).
- **Rede:** a Lambda roda nas 3 subnets da VPC padrão com o security group `default` (`sg-09e6…`). Esse SG se autorreferencia e está anexado ao RDS e ao Interface Endpoint do Secrets Manager, que já existem na VPC, então não há NAT novo. O endpoint cobra por hora e por AZ.
- **Destino:** a Lambda grava CSV direto em `bronze/` do bucket (`s3:PutObject` só em `bronze/*`). A zona `raw/` e a promoção por contrato da [ADR 0008](0008-zona-de-pouso-raw.md) ficam suspensas por esta decisão.

## Alternativas consideradas

- **Manter o Terraform:** é o que o projeto tinha, mas diverge do curso e do objetivo de consolidar os conceitos dele.
- **Manter as duas ferramentas:** dois donos para a mesma Lambda gerariam conflito e confusão.

## Consequências

- Perde-se o `import` e o `plan` do Terraform. O `sam deploy` usa um change set do CloudFormation, que mostra o que muda antes de aplicar.
- O state remoto do Terraform deixa de existir. O bucket de state (`ecom-dp-tfstate-<conta>-us-east-2`), se foi criado, pode ser removido da conta.
- A SAM CLI passa a ser pré-requisito da máquina de desenvolvimento e do deploy.
- A regra do Free plan continua valendo: CloudFormation e Lambda estão na lista; o SAM é só a CLI sobre o CloudFormation.
