# Histórico do projeto

Diário de bordo da construção da plataforma, de 07 a 15/12/2026, acompanhando o curso "Engenharia de Dados: Pipeline de Dados Básico na AWS" (Alura). O [README](../README.md) mostra o resultado; aqui ficam o andamento por data e a tabela de fases, como estavam ao fim do projeto. As tags SemVer marcam cada entrega (`git tag -n`).

## Marcos

- **07/12/2026:** primeiro deploy na AWS. A Lambda de extração lê o RDS e grava 5 CSVs no `bronze/` (49 clientes, 30 produtos, 500 pedidos, 1485 itens e 1384 pagamentos).
- **08/12/2026:** a Lambda Silver foi implantada na mesma stack, executada e validada no Athena:
  - 49 clientes, 30 produtos, 1384 pagamentos, 500 pedidos e 1480 itens;
  - 5 itens sem produto removidos e registrados no log de qualidade;
  - nenhuma chave duplicada;
  - uma segunda execução não leu nenhum arquivo.
- A Gold ([modelo](gold_model.md), [ADR 0012](adr/0012-gold-star-schema-em-lambda.md)) está publicada: as 7 tabelas e as 2 views estão no Athena e fecham com a Silver. A orquestração chegou em 14/12 (abaixo).
- **11/12/2026:** teste ponta a ponta com dados novos na origem ([roteiro e resultado](teste-ponta-a-ponta.md)):
  - +500 pedidos no RDS e um pedido alterado de `PENDENTE` para `PAGO`;
  - extração por token IAM, Silver incremental (um arquivo novo por tabela, sem chave duplicada, com o pedido alterado atualizado) e as 7 tabelas da Gold;
  - a `fact_sales` (1870 linhas) fecha com os itens de pedidos pagos da Silver.
- **14/12/2026:** orquestração pelo Step Functions ([máquinas e permissões](../infra/stepfunctions/README.md), [resultado](teste-ponta-a-ponta.md#execução-de-14122026-pelo-step-functions)):
  - `step-datalake-ingestion` roda extração → Silver → Gold em 29 s e espera a Gold terminar (`startExecution.sync`);
  - `step-datalake-sales-gold` constrói as 7 tabelas da Gold em paralelo num Map, em 8 s;
  - o EventBridge Scheduler `ecom-dp-ingestao-diaria` inicia a ingestão todo dia às 00h de Brasília ([agendamento](../infra/scheduler/README.md)), dentro do Free Tier;
  - o dashboard `ecom-dp-pipeline` do CloudWatch reúne as execuções, a saúde das Lambdas e as linhas por tabela ([painel](../infra/cloudwatch/README.md)), também no Free Tier;
  - as máquinas foram criadas no console, como no curso, e ficam fora da stack SAM. A definição e as roles são exportadas para o repositório (`scripts/stepfunctions_export.py`, com `--check` para apontar divergência), e um teste confere transições, Lambdas, permissões e o Map contra o catálogo da Gold;
  - um e-mail avisa quando uma execução falha, dá timeout ou é abortada: regra do EventBridge `ecom-dp-pipeline-falha` → tópico SNS `ecom-dp-alertas` ([`infra/alertas/`](../infra/alertas/README.md));
  - 7 alarmes do CloudWatch avisam no mesmo tópico o que só a métrica mostra: erro de qualquer Lambda, throttling, duração perto do timeout, o Scheduler sem conseguir iniciar o pipeline e a Silver removendo mais de 1% dos itens ([`infra/cloudwatch/alarmes.json`](../infra/cloudwatch/alarmes.json), [ADR 0015](adr/0015-alertas-eventbridge-e-alarmes-cloudwatch.md));
  - o agendamento, o dashboard e os alertas também ficam fora da stack, aplicados pela CLI a partir de arquivos versionados em `infra/`, cada um com o seu teste.
- **15/12/2026:** curso concluído. O README virou vitrine do projeto, este histórico saiu dele e a `v1.0.0` marca a plataforma completa. O que ficou de fora está em [melhorias futuras](melhorias-futuras.md).

## Andamento por fase

**Andamento ao fim do curso:**
- **Primeiro deploy concluído (07/12/2026).** A stack `ecom-dp-extract` (Lambda e role, via SAM) leu o RDS e gravou 5 CSVs no `bronze/`, conferidos no S3. O RDS, o bucket, o segredo e o Interface Endpoint do Secrets Manager já existiam e ficam fora da stack.
- **Troca para SAM:** o Terraform foi removido (a tag `pre-sam` guarda o estado anterior) e a infraestrutura é o `infra/sam/template.yaml` ([ADR 0009](adr/0009-sam-no-lugar-do-terraform.md)).
- **Silver implantada (08/12/2026):**
  - A Lambda `lambda_silver`, dirigida por configuração ([ADR 0011](adr/0011-silver-dirigida-por-configuracao.md)), foi testada localmente (moto e OLTP no Docker) e entrou na stack por `sam deploy`.
  - O change set teve só 3 inclusões (função, role e log group com 14 dias); a extração não mudou.
  - Cada Lambda tem uma pasta em `src/pipeline/` (`lambda_extract_bronze/` e `lambda_extract_silver/`).
  - As 6 tabelas `silver` foram criadas no Athena pelas DDLs de `sql/athena/silver/`.
  - **Primeira execução:** 5,9 s, com 215 MB de memória.
  - **Validação no Athena:**
    - Bronze = Silver + linhas no log de qualidade;
    - nenhuma chave duplicada;
    - flags em pedidos: 11 `sem_pagamento`, 194 `pedido_antes_do_cadastro` e 1 `desconto_maior_que_total`;
    - uma segunda execução sem arquivo novo não mudou nada ([#9](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/9)).
- **Orquestração (14/12/2026):** Step Functions criado no console e versionado em [`infra/stepfunctions/`](../infra/stepfunctions/README.md), com agendamento diário às 00h pelo EventBridge Scheduler ([`infra/scheduler/`](../infra/scheduler/README.md)); levá-los para o SAM continua na [#11](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/11).
- **Observabilidade (14/12/2026):** dashboard `ecom-dp-pipeline` no CloudWatch, aplicado pela CLI e versionado em [`infra/cloudwatch/`](../infra/cloudwatch/README.md) ([painel](../infra/cloudwatch/README.md)).
- **Alerta de falha (14/12/2026):** execução do Step Functions com falha, timeout ou abortada vira e-mail, por uma regra do EventBridge e um tópico SNS ([`infra/alertas/`](../infra/alertas/README.md)).
- **Alarmes do CloudWatch (14/12/2026):** 7 alarmes, 8 das 10 métricas gratuitas, no tópico do alerta. Aplicados por `scripts/cloudwatch_alarmes.py`, com `--check` ([`infra/cloudwatch/alarmes.json`](../infra/cloudwatch/alarmes.json)). A diferença entre EventBridge, Scheduler, alarmes, dashboard e SNS está no [ADR 0015](adr/0015-alertas-eventbridge-e-alarmes-cloudwatch.md).
- **Sem infraestrutura ainda:** o AWS Budget ([#13](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/13)). A extração incremental e a promoção por contrato saíram do código na `v0.4.0` (histórico na tag `v0.3.2`).
- **Bronze consultável (08/12/2026):** 5 tabelas externas no database `bronze` do Glue, criadas por DDL no Athena (`sql/athena/bronze/`). O **Glue Crawler está bloqueado na conta** (`CreateCrawler` retorna *Account is denied access*, também para o root), então o catálogo é mantido por DDL. Cada execução da Lambda grava arquivos novos e a tabela lê todos, de modo que reextrair duplica as linhas na Bronze. A Silver deduplica. Em 14/12 cada tabela tinha 7 arquivos, de extrações entre 07 e 14/12.
- **Custo medido (último levantamento, 07/12):** US$ 2,26 de uso bruto de 01 a 07/12, todo coberto por créditos; sobram US$ 157,56 ([detalhes](custos.md)).
- **Ficou para depois** ([melhorias futuras](melhorias-futuras.md)):
  - o acesso do dia a dia sem o `root` ([#37](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/37));
  - a retenção do log group da extração e um alerta de orçamento ([#13](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/13));
  - levar as máquinas do Step Functions e o agendamento para o SAM ([#11](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/11)).

**Melhorias de arquitetura** identificadas na retrospectiva de 08/12 (autenticação IAM do RDS, Gold em SQL no Athena, Iceberg, orquestração e outras): [`docs/melhorias-futuras.md`](melhorias-futuras.md).

Legenda: ✅ concluído · ➡️ entregue em parte; o restante seguiu para as [melhorias futuras](melhorias-futuras.md) · ⬜ pendente. O detalhe de cada item está nas [issues](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues).

| Fase | Item | Status | Issue |
|---|---|---|---|
| 0 – Fundação | Tooling: uv, pre-commit, CI, convenções | ✅ | [#1](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/1) |
| 0 – Fundação | ADRs: arquitetura medalhão, ambientes, SAM ([`docs/adr/`](adr/README.md)) | ✅ | [#20](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/20) |
| 0 – Fundação | Bootstrap do Terraform removido: o SAM não precisa de state remoto ([ADR 0009](adr/0009-sam-no-lugar-do-terraform.md)) | ✅ | [#5](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/5) |
| 0 – Fundação | Usuário IAM e guardrail do Free plan ([ADR 0006](adr/0006-conta-free-plan-e-acesso-iam.md)) prontos; falta tirar o `root` do dia a dia (na conta e no banco), apagar a access key do root e criar os usuários do banco ([identidades](acesso-a-conta.md#identidades-em-uso)) | ➡️ | [#37](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/37) |
| 1 – Fonte | Scripts SQL do OLTP (`sql/oltp/`) | ✅ | [#2](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/2) |
| 1 – Fonte | Runner de carga com conexão via `.env` | ✅ | [#3](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/3) |
| 1 – Fonte | Ambiente local do OLTP com Docker | ✅ | [#4](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/4) |
| 1 – Fonte | RDS PostgreSQL existente (fora da stack), allowlist de IP e carga por `apply_oltp.py` ([ADR 0007](adr/0007-adocao-do-rds-e-do-s3-existentes.md)) | ✅ | [#6](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/6) |
| 2 – Data lake | Bucket existente (uma pasta por camada), IAM de menor privilégio por prefixo e databases `bronze` (5 tabelas), `silver` (6 tabelas) e `gold` (7 tabelas e 2 views) no Glue ✅ | ✅ | [#7](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/7) |
| 3 – Extractor | Lambda RDS → `bronze/` (CSV, extração completa) implantada via SAM e validada no S3 ✅. Extração incremental ([ADR 0005](adr/0005-extracao-incremental-e-layout-do-bronze.md)) e promoção por contrato ([ADR 0008](adr/0008-zona-de-pouso-raw.md), suspensa) ⬜ | ✅ | [#8](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/8) |
| 4 – Silver | Lambda Silver dirigida por configuração, com log de qualidade ([regras](data-quality.md), [ADR 0011](adr/0011-silver-dirigida-por-configuracao.md)), implantada via SAM, executada e validada no Athena em 08/12 | ✅ | [#9](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/9) |
| 5 – Gold | Star schema ([modelo](gold_model.md), [ADR 0012](adr/0012-gold-star-schema-em-lambda.md)): Lambda `lambda_gold` com 5 dimensões e 2 fatos, DDLs em [`sql/athena/gold/`](../sql/athena/gold/), publicada em 09/12 e conciliada com a Silver ✅ | ✅ | [#10](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/10) |
| 6 – Orquestração | Step Functions e agendamento às 00h desde 14/12, versionados em `infra/` e fora do SAM; levá-los ao SAM ficou para depois | ➡️ | [#11](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/11) |
| 7 – Consumo | Consulta à Bronze no Athena ✅ (DDLs em [`sql/athena/bronze/`](../sql/athena/bronze/)); views e [consultas das perguntas de negócio](queries/README.md) sobre a Gold, testadas no DuckDB e rodando no Athena ✅ | ✅ | [#12](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/12) |
| 8 – Observabilidade | Log groups da Silver e da Gold com 14 dias e métricas EMF ✅; dashboard pela CLI ✅ (14/12, [`infra/cloudwatch/`](../infra/cloudwatch/README.md)); e-mail de falha do pipeline por EventBridge e SNS e 7 alarmes do CloudWatch ✅ (14/12, [`infra/alertas/`](../infra/alertas/README.md), [ADR 0015](adr/0015-alertas-eventbridge-e-alarmes-cloudwatch.md)); AWS Budget ⬜ ([detalhes](observabilidade.md)) | ➡️ | [#13](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/13) |
| 9 – CI/CD | Primeiro deploy na AWS: Lambda de extração via `sam deploy` e custos medidos ([custos](custos.md)) | ✅ | [#38](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/38) |
| 9 – CI/CD | Segundo deploy: Lambda Silver na mesma stack, change set só com inclusões | ✅ | [#9](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/9) |
| 9 – CI/CD | Terceiro deploy: Lambda Gold, com role de serviço e change set traduzido localmente ([ADR 0013](adr/0013-deploy-com-role-de-servico-e-traducao-local.md)) | ✅ | [#10](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/10) |
| 9 – CI/CD | `sam validate --lint` e `sam build` no CI ✅; deploy pelo GitHub (OIDC) ⬜ | ➡️ | [#14](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/14) |
| Custos | RDS com disco fixo, proteção contra exclusão e pausa diária ([ADR 0010](adr/0010-protecoes-e-pausa-do-rds.md)) ✅; autenticação IAM do RDS e Interface Endpoint apagado em 10/12 ([ADR 0014](adr/0014-autenticacao-iam-do-rds-na-extracao.md)), ~US$ 21,9 por mês a menos ✅ | ✅ | [#46](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/46) |
