# ADR 0007: Adoção do RDS e do bucket S3 existentes

- **Status:** Aceita
- **Data:** 2026-12-07
- **Substitui:** [ADR 0004](0004-rede-e-credenciais-do-rds.md)

## Contexto

O Terraform do projeto foi escrito para criar tudo do zero: uma VPC privada nova, um RDS PostgreSQL 16 privado com a senha no Secrets Manager, uma Lambda de carga na VPC com Interface Endpoint e quatro buckets (um por camada). Esse código nunca foi aplicado.

Enquanto isso, a conta já tinha, criados pelo console junto ao curso:

| Recurso | Configuração real |
|---|---|
| RDS `database-erp-postgres-rds-pipeline` | PostgreSQL 18.3, `db.t4g.micro`, 20 GB gp2, criptografado, **público** na VPC padrão, usuário mestre `root`, sem banco inicial (o schema `rds_erp_ecommerce` está no banco `postgres`), autoescala de disco até 1000 GB, sem proteção contra exclusão |
| Security group `database-erp-postgres-rds-pipeline` | Porta 5432 liberada só para o IP de casa. O RDS também estava no SG `default` da VPC. |
| Bucket `amnz-s3-datalake-ecommerce` | Privado, SSE-S3, sem versionamento, com as pastas `raw/`, `bronze/`, `silver/` e `gold/` |

O banco é acessado da máquina de desenvolvimento pelo DBeaver. Recriar a arquitetura planejada apagaria esses recursos e duplicaria o custo. A conta também está no Free plan ([ADR 0006](0006-conta-free-plan-e-acesso-iam.md)), então cada hora de Interface Endpoint e cada GB a mais consome créditos.

## Decisão

**O Terraform adota os recursos existentes com blocos `import`** ([`infra/envs/dev/imports.tf`](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/blob/pre-sam/infra/envs/dev/imports.tf), na tag `pre-sam`), sem recriar nada. Os atributos que forçam recriação (identificador, usuário mestre, subnet group, banco inicial, descrição do SG) espelham o que existe. O `plan` foi conferido contra a conta: 3 imports, 0 destruições.

**RDS público com allowlist de IP.**
- O endpoint continua público, mas o security group só libera a 5432 para IPs `/32` das máquinas de desenvolvimento e para o SG das Lambdas.
- As regras de IP têm a descrição `admin:<nome>` e são geridas por [`scripts/rds_acesso_ip.py`](../../scripts/rds_acesso_ip.py), fora do Terraform. São acesso operacional: o IP residencial muda, e um `apply` rodado no CI não pode apagar o acesso de quem está trabalhando. O SG não declara regras inline, então o Terraform não as remove.
- O TLS é obrigatório: `rds.force_ssl` vem ligado por padrão no PostgreSQL 15+ do RDS, e o parameter group padrão foi mantido para evitar reboot.

**Correções aplicadas pelo Terraform no RDS (em place, sem reboot):**
- autoescala de disco desligada (`max_allocated_storage = 0`), porque 1000 GB sairia do Free plan (aplicada pela CLI na [ADR 0010](0010-protecoes-e-pausa-do-rds.md));
- proteção contra exclusão ligada e snapshot final no `destroy`, porque agora o banco guarda os dados do projeto e não é destruído entre as sessões;
- autenticação IAM ligada, para o Extractor;
- SG `default` removido do RDS, que fica só com o SG dedicado (menor privilégio).

**Extractor na VPC padrão.** A Lambda roda nas subnets da VPC padrão, num SG próprio, e entra no banco como `etl_reader` com token IAM, como no ADR 0004. Lambdas na VPC não recebem IP público, então o S3 é alcançado por um **Gateway Endpoint** (gratuito) na tabela de rotas principal. Não há NAT nem Interface Endpoint.

**Carga do OLTP da máquina de desenvolvimento.** Com o IP liberado, `scripts/apply_oltp.py` aplica `sql/oltp/` e `scripts/apply_oltp.py --aws` aplica `sql/aws/` (usuário `etl_reader`). Saem a Lambda `oltp-loader`, o Interface Endpoint do Secrets Manager e o segredo gerenciado.

**Bucket único, uma pasta por camada.** As Lambdas recebem o local de cada camada como `bucket/prefixo` (`amnz-s3-datalake-ecommerce/bronze`), e o `s3io` resolve as chaves relativas ao prefixo. As policies IAM e as tabelas do Glue apontam para os prefixos.

| Prefixo | Conteúdo | Retenção |
|---|---|---|
| `raw/` | Zona de pouso do Extractor e `_control/` (watermarks), isolada ([ADR 0008](0008-zona-de-pouso-raw.md)) | Pouso expira em 90 dias |
| `bronze/` | Cópia validada do `raw/` | Sem expiração |
| `silver/` | Dados limpos, `_quarantine/` e relatórios de DQ | Quarentena expira em 90 dias |
| `gold/` | Modelo dimensional | Sem expiração |
| `athena-results/` | Resultados das consultas | Expira em 7 dias |

O bucket não tem versionamento: o Bronze é reconstruível a partir do RDS, e a Silver e a Gold a partir do Bronze. Ele recebe `prevent_destroy`, política só HTTPS e bloqueio de SSE-C.

**PostgreSQL 18 também no Docker**, para o ambiente local seguir a versão do RDS ([ADR 0003](0003-ambientes-local-docker-e-aws.md)).

## Alternativas consideradas

- **Aplicar a arquitetura original (RDS privado novo):** perde o banco existente e o acesso pelo DBeaver, e exige Interface Endpoint (~USD 0,01/h) ou bastion para a carga.
- **Tornar o RDS existente privado:** exige mover o subnet group para subnets privadas (recriação) e perder o acesso direto da máquina de desenvolvimento.
- **Lambda fora da VPC acessando o endpoint público:** exigiria liberar a 5432 para a internet inteira, porque os IPs das Lambdas não são fixos.
- **IPs de desenvolvimento no Terraform (`tfvars`):** o CI não tem os IPs, então um `plan` ou `apply` no GitHub tentaria removê-los.
- **Um bucket por camada:** é o desenho original, com isolamento mais forte por bucket. Ficaria com dois data lakes na conta, e o bucket atual já é usado.

## Consequências

- **Dois caminhos documentados:** o mesmo recurso pode nascer no console ou no Terraform. A [comparação console × Terraform](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/blob/pre-sam/infra/README.md#console-ou-terraform-os-dois-caminhos) (tag `pre-sam`) liga cada escolha do console ao atributo do código.
- **Exposição:** o RDS fica exposto à internet, só para IPs da allowlist. A segurança depende de manter a lista curta, usar senha forte no usuário mestre e revogar IPs antigos (`rds_acesso_ip.py --nome <x> --revogar`).
- **Custo:** o RDS público usa um IPv4 público (~USD 0,005/h) e fica ligado de forma contínua. Para poupar créditos, pare a instância fora de uso (`aws rds stop-db-instance`). A AWS religa a instância sozinha depois de 7 dias.
- **Gateway Endpoint:** o endpoint do S3 vale para toda a VPC padrão. É gratuito e só muda a rota do tráfego para o S3.
- **Policies IAM:** as Lambdas dividem o bucket, então o isolamento entre camadas passa a depender das policies por prefixo. O `ListBucket` do Extractor não tem condição de prefixo, porque o S3 só devolve 404 (watermark inexistente) com `ListBucket` sem condição.
- **Imports:** depois do primeiro `apply`, os blocos `import` viram no-op e podem ser removidos.
