# Decisões de arquitetura (ADRs)

Registro das decisões relevantes do projeto, no formato: contexto, decisão, alternativas e consequências. Um ADR aceito não é editado: se a decisão mudar, cria-se um novo ADR que o substitui.

| ADR | Decisão | Status |
|---|---|---|
| [0001](0001-terraform-como-iac.md) | Terraform como infraestrutura como código | Aceita |
| [0002](0002-arquitetura-medalhao-serverless.md) | Arquitetura medalhão serverless na AWS | Aceita |
| [0003](0003-ambientes-local-docker-e-aws.md) | Ambientes separados: local (Docker) e AWS | Aceita |

## Decisões em aberto

- Acesso do Lambda às credenciais do RDS (Secrets Manager com Interface Endpoint x alternativas) e desenho de rede. Será decidido na Fase 1, junto do Terraform da VPC e do RDS.
