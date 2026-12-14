# Melhorias futuras

Fonte única das melhorias de arquitetura identificadas na retrospectiva de 08/12/2026, depois da Silver (`v0.4.0`). Cada item diz o que existe hoje, o que mudar, o ganho e o custo da mudança.

**Como usar este documento:**
- quando um item for decidido, ele vira uma issue e, se mudar a arquitetura, um ADR. Aqui fica só o link;
- quando um item for concluído, marque ✅ e aponte o PR;
- item novo entra com o mesmo formato.

**Regra que vale para todos:** antes de adotar um serviço novo, confira a [lista do Free plan](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html) ([ADR 0006](adr/0006-conta-free-plan-e-acesso-iam.md)). O que cobra por hora consome créditos: avise o custo antes de criar.

## Resumo

| # | Melhoria | Ganho principal | Prioridade | Status | Issue |
|---|---|---|---|---|---|
| 1 | Alerta de orçamento e alarmes | Evita surpresa com os créditos | Alta | 🔄 E-mail de falha do pipeline desde 14/12/2026 ([`infra/alertas/`](../infra/alertas/README.md)); 7 alarmes do CloudWatch no mesmo tópico ([ADR 0015](adr/0015-alertas-eventbridge-e-alarmes-cloudwatch.md)); falta o budget | [#13](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/13) |
| 2 | Autenticação IAM do RDS no lugar do Secrets Manager | Elimina o Interface Endpoint (~US$ 22 por mês) e a senha guardada | Alta | ✅ implantada em 10/12/2026, com o endpoint apagado ([ADR 0014](adr/0014-autenticacao-iam-do-rds-na-extracao.md)) | [#46](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/46), [#37](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/37) |
| 3 | Acesso do dia a dia sem o root | Segurança e uma prática demonstrável | Alta | ⬜ | [#37](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/37) |
| 4 | Gold em SQL no Athena | Menos código, e só paga o que lê | Média | ⏸️ Gold em Lambda, como no curso ([ADR 0012](adr/0012-gold-star-schema-em-lambda.md)) | [#10](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/10) |
| 5 | Silver em tabelas Apache Iceberg | Upsert, atomicidade e histórico nativos | Média | ⬜ | — |
| 6 | Orquestração começando por um agendamento simples | Pipeline automático com o mínimo de peças | Média | 🔄 Step Functions e agendamento às 00h desde 14/12/2026 ([`infra/stepfunctions/`](../infra/stepfunctions/README.md), [`infra/scheduler/`](../infra/scheduler/README.md)); falta o SAM e o alarme | [#11](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/11) |
| 7 | Extração incremental, sem perder as exclusões | Menos volume no Bronze | Baixa | ⬜ | [#8](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/8) |
| 8 | Pendências menores (diagrama, retenção de log, nomes) | Documentação fiel ao que está implantado | Baixa | ⬜ | — |

## 1. Alerta de orçamento e alarmes

- **Hoje:** não há AWS Budget. Desde 14/12/2026, uma regra do EventBridge manda e-mail pelo SNS quando uma execução do pipeline falha ([`infra/alertas/`](../infra/alertas/README.md)), e 7 alarmes do CloudWatch avisam no mesmo tópico o erro, o throttling, a duração perto do timeout, o Scheduler sem iniciar e a qualidade ([ADR 0015](adr/0015-alertas-eventbridge-e-alarmes-cloudwatch.md)). Os créditos (US$ 157,56 em 07/12, com expiração em 03/06/2027) só são acompanhados manualmente pelo Cost Explorer.
- **Proposta:**
  - um AWS Budget mensal com alerta por e-mail em 50%, 80% e 100% de um teto (por exemplo, US$ 45);
  - um alarme de `Errors` por Lambda.
  - O desenho completo já existe em [`observabilidade.md`](observabilidade.md).
- **Ganho:** é o risco operacional mais concreto do projeto. Um recurso esquecido ligado consome os créditos sem aviso.
- **Custo:** um budget só com alertas não é cobrado (os budgets com ações têm cobrança a partir do terceiro). Os alarmes custam centavos por mês.
- **Free plan:** conferir AWS Budgets e SNS na lista antes de criar.

## 2. Autenticação IAM do RDS no lugar do Secrets Manager

> **10/12/2026:** implantada ([ADR 0014](adr/0014-autenticacao-iam-do-rds-na-extracao.md#resultado-do-rollout-10122026)). A extração entra como `etl_reader` com token IAM e foi validada com os 5 CSVs. O Interface Endpoint foi apagado no mesmo dia: ~US$ 21,9 por mês a menos. O desenho abaixo foi o ponto de partida.

- **Hoje:**
  - a Lambda de extração roda na VPC e lê a senha do segredo `prod/dataretail_rds/postgres`;
  - dentro da VPC ela não tem internet, então depende de um Interface Endpoint do Secrets Manager;
  - o endpoint custa ~US$ 21,9 por mês (3 AZs), mais da metade do custo fixo e mais que o próprio RDS ([custos](custos.md)).
- **Proposta:** usar a [autenticação IAM do RDS](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/UsingWithRDS.IAMDBAuth.html):
  - a Lambda gera um token temporário assinando localmente com a própria role, sem chamada de rede;
  - ela se conecta com esse token por TLS;
  - o desenho antigo já tinha esse modo ([`db.py`](../src/pipeline/db.py), `DB_AUTH=iam`).
- **Passos:**
  1. Habilitar a autenticação IAM no RDS pela CLI, registrada em ADR (regra do [ADR 0010](adr/0010-protecoes-e-pausa-do-rds.md)).
  2. Criar o usuário do banco com `GRANT rds_iam` e leitura no schema `rds_erp_ecommerce`.
  3. Na role da Lambda, trocar `secretsmanager:GetSecretValue` por `rds-db:connect` nesse usuário.
  4. Apagar o Interface Endpoint e manter o segredo só para administração, ou apagá-lo também (US$ 0,40 por mês).
- **Ganho:** ~US$ 22 por mês a menos (a alternativa da #46, de deixar o endpoint em 1 AZ, economiza ~US$ 14,6) e nenhuma senha usada pela aplicação.
- **Cuidados:**
  - o token vale 15 minutos;
  - o limite é de cerca de 200 conexões novas por segundo, irrelevante aqui;
  - a conexão exige SSL com o certificado da AWS.
- **Free plan:** não há serviço novo; é um recurso do RDS.

## 3. Acesso do dia a dia sem o root

- **Hoje** (levantamento completo em [`acesso-a-conta.md`](acesso-a-conta.md#identidades-em-uso)):
  - o usuário IAM `engenheiro-dados-igor`, o grupo e o guardrail existem ([ADR 0006](adr/0006-conta-free-plan-e-acesso-iam.md)), e os deploys usam o usuário IAM desde 09/12 ([ADR 0013](adr/0013-deploy-com-role-de-servico-e-traducao-local.md));
  - o root da conta ainda tem uma access key ativa, usada pela CLI e pelo MCP da AWS em uma das máquinas;
  - no banco, o usuário mestre `root` ainda é usado pela Lambda de extração (pelo segredo) e pelo DBeaver.
- **Proposta:**
  - usar o usuário IAM com `aws login` em todas as operações e apagar a access key do root;
  - reservar o root para as poucas tarefas que exigem a conta raiz;
  - criar o usuário do banco `engenheiro-dados-igor` e um usuário só de leitura para a extração, e passar o segredo para ele.
- **Ganho:** segurança e uma prática que pode ser demonstrada no portfólio. Combina com o item 2, que já cria usuários de banco.

## 4. Gold em SQL no Athena

- **Hoje:** a Gold é a Lambda `lambda_gold`, com pandas, como na aula ([ADR 0012](adr/0012-gold-star-schema-em-lambda.md)).
- **Proposta:** construir o modelo dimensional (fatos e dimensões) com SQL no próprio Athena, por uma destas vias:
  - `CREATE TABLE AS SELECT` (CTAS) ou `INSERT INTO` agendados;
  - views para o que for leve;
  - [dbt-athena](https://docs.getdbt.com/docs/core/connect-data-platform/athena-setup), se o volume de modelos crescer: testes, documentação e linhagem de graça.
- **Ganho:**
  - o modelo dimensional é essencialmente SQL (joins e agregações). Escrevê-lo em pandas é mais código para manter;
  - o Athena só cobra pelo que lê (US$ 5 por TB, com mínimo de 10 MB por consulta);
  - a regra da EDA-008 (soma das parcelas contra o total, com tolerância de R$ 0,05) cabe numa consulta.
- **Custo:** frações de centavo por execução. Os testes passam a rodar SQL, localmente pelo DuckDB, que o projeto já usa, ou contra o Athena.
- **Decisão (09/12/2026):** seguir o curso e fazer a Gold em Lambda (ADR 0012). Esta proposta fica como evolução, se o volume ou o número de modelos crescer.

## 5. Silver em tabelas Apache Iceberg

- **Hoje:** a Silver faz à mão o que um formato de tabela faz:
  - upsert pela chave;
  - regravação das partições afetadas;
  - gravar o novo antes de apagar o antigo;
  - watermark por tabela.
  - Funciona e está testado ([ADR 0011](adr/0011-silver-dirigida-por-configuracao.md)), mas é código próprio para manter.
- **Proposta:** tabelas [Iceberg no Athena](https://docs.aws.amazon.com/athena/latest/ug/querying-iceberg.html), com:
  - `MERGE INTO` para o upsert;
  - transações atômicas;
  - *time travel* (consultar a tabela como estava numa data);
  - evolução de schema sem reescrever arquivos.
  - A Lambda continuaria limpando os dados e gravaria numa tabela de staging, e o `MERGE INTO` faria o resto.
- **Ganho:** menos código e mais garantias. Leitores nunca veem uma partição pela metade.
- **Custo:**
  - mesmo modelo de cobrança do Athena;
  - a compactação (`OPTIMIZE`) e a limpeza de versões (`VACUUM`) passam a ser rotina.
- **Quando fazer:** quando o volume ou a concorrência justificarem. Com kB de dados, a solução atual basta, e ter feito à mão é um bom material para explicar o problema que o Iceberg resolve.

## 6. Orquestração começando por um agendamento simples

- **Hoje (14/12/2026):** as Lambdas são encadeadas por duas máquinas do Step Functions (Standard), criadas no console e versionadas em [`infra/stepfunctions/`](../infra/stepfunctions/README.md). A etapa 2 abaixo veio antes da 1, como no curso. O EventBridge Scheduler `ecom-dp-ingestao-diaria` inicia a ingestão às 00h de Brasília, mesmo com o RDS possivelmente pausado (decisão de 14/12: a execução falha nessas noites e o agendamento pode ser pausado junto, [`infra/scheduler/`](../infra/scheduler/README.md)). Falta levar as máquinas e o agendamento para o SAM e o alarme de falha.
- **Proposta, em duas etapas:**
  1. **Agora:** um agendamento diário (EventBridge Scheduler) que invoca a extração, e a Silver encadeada em seguida, por destino assíncrono da Lambda ou por evento do S3.
  2. **Com a Gold:** Step Functions (Standard) encadeando extração → Silver → Gold, com retries e alarme de falha. O desenho está na #11.
- **Ganho:** pipeline automático sem acrescentar peças antes de precisar delas.
- **Atenção:** a extração precisa do RDS ligado, e ele é pausado à noite ([ADR 0010](adr/0010-protecoes-e-pausa-do-rds.md)). O horário do agendamento deve respeitar a janela em que ele está no ar, ou o fluxo deve ligar o RDS, esperar e desligar.
- **Free plan:** conferir o EventBridge Scheduler na lista. O Step Functions já está previsto (4.000 transições gratuitas por mês).

## 7. Extração incremental, sem perder as exclusões

- **Hoje:** cada execução faz `SELECT *` das 5 tabelas, e o Bronze guarda um snapshot completo por execução.
- **Proposta:** extração por watermark ([ADR 0005](adr/0005-extracao-incremental-e-layout-do-bronze.md)) quando o volume crescer.
- **Troca a considerar:**
  - o snapshot completo **detecta exclusões** no RDS, porque a linha some do arquivo seguinte;
  - o incremental por data de alteração não detecta;
  - antes de migrar, decida como tratar a exclusão: *soft delete* na origem, um snapshot completo periódico ou CDC.
- **Quando fazer:** só com volume que justifique. Hoje cada extração tem ~185 KiB.

## 8. Pendências menores

- [x] **Diagrama:** [`img/arquitetura-atual.svg`](../img/arquitetura-atual.svg) e o PNG mostram a Silver e a Gold implantadas e a extração com autenticação IAM, sem Secrets Manager nem Interface Endpoint (10/12/2026).
- [ ] **Retenção do log group da extração:** declarar `/aws/lambda/lambda_extract_bronze` no template com 14 dias, como o da Silver. Hoje a retenção é infinita.
- [ ] **Nome da pasta da Silver:** `lambda_extract_silver` sugere extração, mas a Silver transforma. Algo como `lambda_transform_silver` seria mais preciso, com o handler no template ajustado junto.
- [ ] **Nome da stack:** `ecom-dp-extract` já tem a Silver e a Gold. Renomear exige recriar a stack, então só vale numa reconstrução planejada.
- [x] **Gold antiga:** `gold.py` e os testes suspensos removidos com a Gold nova (ADR 0012).
