# Segurança

## Como reportar uma vulnerabilidade

Não abra uma issue pública. Use o **reporte privado de vulnerabilidades** do GitHub: aba **Security > Report a vulnerability** deste repositório. Descreva o problema, como reproduzir e o impacto. A resposta vem em até 7 dias.

## O que este repositório contém, e o que não contém

- **Nenhuma credencial.** Senhas, chaves e o `.env` nunca são versionados. O `gitleaks` roda em todo commit e no CI, e o histórico completo foi varrido antes de o repositório se tornar público.
- **Identificadores de infraestrutura.** O template SAM, as policies de `iam/` e os arquivos de `infra/` (Step Functions, Scheduler, alertas e CloudWatch) citam o ID da conta AWS e IDs de recursos (ARNs, subnets, security group, instância RDS). O e-mail que recebe os alertas não é versionado. Eles não são segredos: sem credenciais da conta, não dão acesso a nada.
- **Dados sintéticos.** Clientes, pedidos e pagamentos do OLTP são gerados pelos scripts de `sql/oltp/`. Nenhum dado pessoal real.

## Como o ambiente é protegido

- O RDS aceita conexões só dos IPs da allowlist e do security group da Lambda. A Lambda de extração entra com token IAM de 15 minutos, como usuário só de leitura e por TLS com verificação do certificado ([ADR 0014](docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md)).
- Cada Lambda tem IAM de menor privilégio, restrito aos prefixos do S3 da própria camada.
- Um guardrail IAM impede a conta de sair do Free plan ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)).
- Identidades e acessos: [`docs/acesso-a-conta.md`](docs/acesso-a-conta.md).
