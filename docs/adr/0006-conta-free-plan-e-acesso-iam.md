# ADR 0006: Conta no Free plan e acesso por usuário IAM com `aws login`

- **Status:** Aceita
- **Data:** 2026-12-07

## Contexto

A conta AWS do projeto (`aws_free_tier`) está no **Free plan**: tem créditos em USD, expira em 6 meses (03/06/2027) ou quando os créditos acabam, e só dá acesso a uma [lista de serviços](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html). A regra do projeto é que **a conta nunca pode passar para o plano pago**.

Algumas ações convertem a conta para o plano pago de forma automática ([Choosing a plan](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html)): criar ou entrar numa organização do **AWS Organizations**, criar uma landing zone do **Control Tower**, entrar no AWS Partner Network, contratar Professional Services ou Enterprise Agreement, assinar o Skill Builder Team e designar a conta como HIPAA ou SEC (acordos do AWS Artifact). Fazer o upgrade pelo console ou pela API `freetier:UpgradeAccountPlan` tem o mesmo efeito.

Isso derruba o acesso planejado pelo IAM Identity Center (SSO). O Identity Center não está disponível no Free plan, e o acesso a contas por *permission sets* exige a instância de organização, que depende do AWS Organizations. A instância de conta não suporta permission sets.

O acesso à conta era feito pelo usuário root.

## Decisão

**Regra:** nenhum recurso, script ou instrução do projeto usa um serviço fora do Free plan ou uma ação que converta a conta. Antes de adotar um serviço novo, conferir a lista de serviços do Free plan. A regra também está no [`CLAUDE.md`](../../CLAUDE.md), para os agentes de código.

**Guardrail técnico:** a policy gerenciada `ecom-dp-free-plan-guardrail` ([`iam/free-plan-guardrail.json`](../../iam/free-plan-guardrail.json); estava em `infra/iam/` até a [ADR 0009](0009-sam-no-lugar-do-terraform.md)) nega explicitamente:

- as ações que convertem a conta: `freetier:UpgradeAccountPlan`, `organizations:CreateOrganization`, `organizations:AcceptHandshake`, `controltower:*`, `artifact:AcceptAgreement` e `artifact:AcceptNdaForAgreement`;
- compromissos de longo prazo: Savings Plans, instâncias reservadas (EC2, RDS, ElastiCache, DynamoDB, OpenSearch, Redshift), Capacity Blocks e assinaturas do Marketplace;
- a remoção do próprio guardrail: apagar ou versionar a policy e desanexá-la.

Uma negação explícita vence o `AdministratorAccess`, então o guardrail vale mesmo para quem é admin.

**Identidade do dia a dia:** usuário IAM `engenheiro-dados-igor` no grupo `data_aws_retail_rds`. O grupo tem `AdministratorAccess` (o bootstrap cria roles IAM e o provedor OIDC) e o guardrail. O usuário não tem access key: a CLI, o Terraform e os SDKs usam `aws login`, que troca o login do console (com MFA) por credenciais temporárias renovadas por até 12 h. O root fica reservado para tarefas que só ele faz.

**Gestão:** o grupo, o usuário e a policy foram criados pela AWS CLI, com os comandos hoje em [`docs/acesso-a-conta.md`](../acesso-a-conta.md) (antes no `infra/README.md`, removido na [ADR 0009](0009-sam-no-lugar-do-terraform.md)). Eles ficam fora do Terraform porque protegem a própria conta de onde o Terraform roda: um `terraform destroy` não pode removê-los.

## Alternativas consideradas

- **IAM Identity Center com AWS Organizations:** é o padrão de mercado, mas converte a conta para o plano pago.
- **Instância de conta do Identity Center:** não dá acesso à conta AWS, só a aplicações gerenciadas.
- **Access key de longa duração:** funciona, mas deixa uma chave em `~/.aws/credentials` que precisa de rotação. O `aws login` resolve o mesmo problema sem chave.
- **Continuar com o root:** sem guardrail possível, porque policies IAM não restringem o root.

## Consequências

- O usuário IAM precisa de senha de console e MFA, configurados no console uma vez.
- `aws login` exige AWS CLI 2.32 ou mais recente. No Python, o SDK precisa do extra `crt` (`boto3[crt]`, no grupo `ops` do `pyproject.toml`).
- O guardrail não protege contra ações feitas pelo root nem pelo console de Billing. A regra continua valendo para essas pessoas e ferramentas.
- Se o projeto precisar de um serviço fora do Free plan, isso é uma decisão nova que exige um ADR. A conta não é convertida sem essa decisão explícita.
