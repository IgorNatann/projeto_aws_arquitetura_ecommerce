# Decisões de arquitetura (ADRs)

Registro das decisões relevantes do projeto, no formato: contexto, decisão, alternativas e consequências. Um ADR aceito não é editado: se a decisão mudar, cria-se um novo ADR que o substitui.

| ADR | Decisão | Status |
|---|---|---|
| [0001](0001-terraform-como-iac.md) | Terraform como infraestrutura como código | Substituída pela [0009](0009-sam-no-lugar-do-terraform.md) |
| [0002](0002-arquitetura-medalhao-serverless.md) | Arquitetura medalhão serverless na AWS | Aceita |
| [0003](0003-ambientes-local-docker-e-aws.md) | Ambientes separados: local (Docker) e AWS | Aceita |
| [0004](0004-rede-e-credenciais-do-rds.md) | Rede privada sem NAT; Extractor com autenticação IAM no RDS e carga do OLTP por Lambda | Substituída pela [0007](0007-adocao-do-rds-e-do-s3-existentes.md) |
| [0005](0005-extracao-incremental-e-layout-do-bronze.md) | Extração incremental por chave e layout do Bronze | Proposta |
| [0006](0006-conta-free-plan-e-acesso-iam.md) | Conta sempre no Free plan (guardrail IAM) e acesso por usuário IAM com `aws login` | Aceita |
| [0007](0007-adocao-do-rds-e-do-s3-existentes.md) | Adoção do RDS público (allowlist de IP) e do bucket único existentes | Aceita |
| [0008](0008-zona-de-pouso-raw.md) | Zona de pouso `raw/` isolada e promoção validada por contrato para o Bronze | Suspensa pela [0009](0009-sam-no-lugar-do-terraform.md) |
| [0009](0009-sam-no-lugar-do-terraform.md) | AWS SAM no lugar do Terraform | Aceita |
| [0010](0010-protecoes-e-pausa-do-rds.md) | Proteções do RDS pela CLI (sem autoescala de disco, proteção contra exclusão) e pausa diária dos serviços | Aceita |
| [0011](0011-silver-dirigida-por-configuracao.md) | Silver dirigida por configuração (`TABLE_CONFIG`), incremental por watermark e com log de qualidade no lugar da quarentena | Aceita |
| [0012](0012-gold-star-schema-em-lambda.md) | Gold em star schema por Lambda (uma tabela por evento), com rateio corrigido e catálogo por DDL | Aceita |
| [0013](0013-deploy-com-role-de-servico-e-traducao-local.md) | Deploy com role de serviço do CloudFormation e transformação do SAM local (o `sam deploy` falha com o `aws login`) | Aceita |
| [0014](0014-autenticacao-iam-do-rds-na-extracao.md) | Autenticação IAM do RDS na Lambda de extração (`etl_reader` com token), no lugar do Secrets Manager e do Interface Endpoint | Aceita e implantada em 10/12/2026 (Interface Endpoint apagado) |
| [0015](0015-alertas-eventbridge-e-alarmes-cloudwatch.md) | Alertas: fato (execução que falhou) vira regra do EventBridge, medida (erro, throttling, duração, qualidade) vira alarme do CloudWatch, num tópico SNS só, com a comparação entre os serviços | Aceita |

## Decisões em aberto

Nenhuma no momento.
