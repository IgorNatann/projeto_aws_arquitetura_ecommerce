# ADR 0004: Rede privada sem NAT e acesso das Lambdas ao RDS

- **Status:** Substituída pela [ADR 0007](0007-adocao-do-rds-e-do-s3-existentes.md)
- **Data:** 2026-12-05

## Contexto

O [ADR 0002](0002-arquitetura-medalhao-serverless.md) deixou em aberto como as Lambdas alcançam o RDS e obtêm credenciais sem um NAT Gateway (~USD 32/mês fixos, mais caro que o resto da plataforma). Restrições:

- O RDS não pode ser público.
- Nenhuma senha no repositório, no state do Terraform ou em variáveis de ambiente.
- O custo por hora deve existir só enquanto o ambiente está de pé (o RDS é destruído fora das sessões).
- Os scripts de `sql/oltp/` precisam ser aplicados no RDS (a "carga pelo runner" da Fase 1), mas a máquina de desenvolvimento não alcança uma subnet privada.

## Decisão

**Rede:** VPC com duas subnets privadas (o DB subnet group exige duas AZs), sem Internet Gateway e sem NAT. O S3 é acessado por um **Gateway Endpoint** (gratuito). Somente as Lambdas que falam com o banco rodam na VPC; Silver e Gold rodam fora dela.

**Extractor: autenticação IAM no banco.** O RDS tem `iam_database_authentication_enabled`. O Extractor entra com o usuário `etl_reader` (somente leitura, papel `rds_iam`) e um token temporário gerado por `generate_db_auth_token`. Gerar o token é uma assinatura SigV4 local, sem chamada de rede: o Extractor não precisa de NAT, de endpoint nem de segredo. A permissão é `rds-db:connect` restrita a `dbuser:<resource-id>/etl_reader`.

**Usuário mestre: segredo gerenciado pelo RDS.** `manage_master_user_password = true`: o RDS gera e guarda a senha no Secrets Manager. Ela nunca passa pelo Terraform nem pelo state.

**Carga do OLTP: Lambda `oltp-loader` na VPC.** Ela lê o segredo mestre por um **Interface Endpoint do Secrets Manager** (em uma única subnet, ~USD 0,01/h) e aplica os mesmos scripts de `sql/oltp/` usados no Docker, numa única transação e só se o banco estiver vazio. Depois aplica `sql/aws/` (idempotente), que cria o `etl_reader`. O endpoint pode ser desligado após a carga (`enable_secretsmanager_endpoint = false`).

**TLS:** `rds.force_ssl = 1` no parameter group e verificação do certificado com a CA do RDS empacotada junto do código.

## Alternativas consideradas

- **NAT Gateway:** resolve tudo, mas custa ~USD 32/mês fixos mais tráfego.
- **Secrets Manager também para o Extractor:** exigiria o Interface Endpoint sempre ligado e uma senha de longa duração para a aplicação.
- **RDS público com security group restrito ao IP do desenvolvedor:** mais simples para a carga, mas expõe o banco à internet e obriga subnets públicas no DB subnet group.
- **Bastion (EC2 + SSM Session Manager):** permite `apply_oltp.py` da máquina local via port forwarding, mas adiciona uma instância e três Interface Endpoints de SSM.
- **Senha em variável de ambiente da Lambda (via `random_password`):** a senha ficaria no state e visível no console.

## Consequências

- `scripts/apply_oltp.py` continua sendo o runner do Docker e de qualquer Postgres alcançável; no RDS privado a carga é feita pela Lambda `oltp-loader` (`aws lambda invoke`).
- O papel `rds_iam` só existe no RDS, então `sql/aws/` fica fora de `sql/oltp/` e não roda no Docker. No ambiente local o Extractor usa `DB_AUTH=password`.
- A autenticação IAM tem limite de novas conexões por segundo, irrelevante para um Extractor que abre uma conexão por execução.
- Se o pipeline precisar de outros serviços da AWS a partir da VPC (por exemplo, SSM ou CloudWatch), cada um exigirá o seu Interface Endpoint, ou a Lambda deve sair da VPC.
