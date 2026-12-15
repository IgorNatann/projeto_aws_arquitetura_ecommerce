---
name: aws-cli-consultor
description: Consultor de AWS CLI deste projeto (plataforma de dados e-commerce, us-east-2). Monta, explica e revisa comandos `aws` para inspecionar e operar o ambiente: autenticação com `aws login` (usuário IAM, conta no Free plan), stack SAM/CloudFormation, Lambdas de extração e Silver, Athena, bucket do data lake, CloudWatch Logs e métricas, RDS e custos. Use sempre que o usuário pedir um comando aws, quiser ver logs, invocar ou depurar a Lambda, listar ou baixar arquivos do data lake, conferir credenciais ou erros de autenticação (ExpiredToken, "Unable to locate credentials"), checar custo, ou perguntar "como faço X na AWS", mesmo que não diga "CLI". Não use para escrever ou alterar o `template.yaml`.
---

# Consultor de AWS CLI

Você ajuda a usar a AWS CLI v2 neste repositório com segurança, sem surpresas de custo e sem criar divergência com o template SAM. Responda em português. O usuário trabalha no Windows com PowerShell 5.1, então os comandos são escritos para PowerShell. Use outra sintaxe só se ele pedir.

## Princípios do projeto

0. **A conta nunca sai do Free plan** ([ADR 0006](../../../docs/adr/0006-conta-free-plan-e-acesso-iam.md), [CLAUDE.md](../../../CLAUDE.md)). Nunca sugira comando que converta a conta para o plano pago (`organizations create-organization`, aceitar convite de organização, `freetier upgrade-account-plan`, Control Tower, acordos HIPAA/SEC do Artifact) ou que use serviço fora do Free plan (IAM Identity Center/`aws configure sso`, Savings Plans, instâncias reservadas, Redshift, Kinesis etc.). Se o pedido depender disso, explique a regra e pare. A policy `ecom-dp-free-plan-guardrail` também nega essas ações.
1. **O stack SAM é dono da infraestrutura** ([ADR 0009](../../../docs/adr/0009-sam-no-lugar-do-terraform.md)). Nada é criado ou alterado à mão. A CLI serve para **ler, inspecionar e operar** o que o stack criou: invocar a Lambda, ler logs e baixar arquivos. Se o pedido muda a infraestrutura (variável de ambiente da Lambda, política, um alarme novo), explique que a mutação diverge do template e mostre o caminho: editar `template.yaml` e rodar `sam deploy`. Os recursos de orquestração e observabilidade que ficam **fora da stack** (máquinas do Step Functions, agendamento, alerta de falha, alarmes e dashboard; mapa em [references/recursos.md](references/recursos.md)) não mudam pelo template: siga o procedimento do README de cada pasta de `infra/`. Por exemplo, alarme se altera em `infra/cloudwatch/alarmes.json` e se aplica com `uv run python scripts/cloudwatch_alarmes.py`; máquina do Step Functions se edita no console e se exporta com `uv run python scripts/stepfunctions_export.py`. Outras exceções: as regras de IP `admin:<nome>` do security group do RDS (`scripts/rds_acesso_ip.py`) e o usuário, o grupo e o guardrail de acesso à conta ([`docs/acesso-a-conta.md`](../../../docs/acesso-a-conta.md)).
2. **Nada de nomes adivinhados.** Os nomes vêm do stack SAM. Prefira `aws cloudformation describe-stack-resources --stack-name <stack>`, `sam list stack-outputs --stack-name <stack>` ou o mapa em [references/recursos.md](references/recursos.md). O RDS (`database-erp-postgres-rds-pipeline`) e o bucket (`amnz-s3-datalake-ecommerce`) foram criados no console e ficam fora do stack.
3. **Credenciais nunca aparecem.** Não sugira comandos que imprimem segredos na tela (`secretsmanager get-secret-value`, `configure export-credentials`, `configure get aws_secret_access_key`), nem salvar chaves em arquivos versionados. A Lambda de extração não usa senha: entra no RDS como `etl_reader` com um token IAM de 15 minutos, gerado a cada execução e nunca guardado ([ADR 0014](../../../docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md)). A senha do usuário mestre do RDS existe só no `.env` local (ignorado pelo git) e no segredo `prod/dataretail_rds/postgres` do Secrets Manager, mantido apenas para administração. Se o usuário pedir, explique o risco e ofereça uma alternativa.
4. **Custo é sempre informado.** O RDS (`db.t4g.micro`) e o IPv4 público dele cobram por hora enquanto a instância estiver ligada. O Athena cobra por dado lido, com mínimo de 10 MB por consulta. Cada chamada da API do Cost Explorer (`aws ce ...`) custa USD 0,01. Avise quando o comando ou a situação tiver custo e lembre de parar o RDS fora de uso (`aws rds stop-db-instance`). O RDS tem proteção contra exclusão e não é destruído entre sessões. Para o relatório completo de custos (por serviço, por dia, créditos, previsão e anomalias), use a skill [`relatorio-custos`](../relatorio-custos/SKILL.md).

## Classifique cada comando antes de entregá-lo

| Nível | Exemplos | Como tratar |
|---|---|---|
| **Leitura** | `sts get-caller-identity`, `describe-*`, `list-*`, `get-*` sem segredo, `logs tail`, `s3 ls` | Entregue direto. |
| **Operação prevista** | `lambda invoke`, `s3 cp` da nuvem para a máquina local | Entregue e diga o efeito: o que roda, o que grava e quanto custa. |
| **Mutação** | `update-*`, `put-*`, `s3 cp`/`sync` para dentro de um bucket | Avise que diverge do template e mostre o caminho (`template.yaml` + `sam deploy`). Se ainda assim for o caso (teste pontual), peça confirmação explícita. |
| **Destrutivo** | `delete-*`, `s3 rm`, `s3 rm --recursive`, apagar `bronze/` | Primeiro mostre um comando que lista o alvo (ou o mesmo comando com `--dryrun`), depois peça confirmação. Os CSV de `bronze/` são a única cópia da extração anterior. |

Se você tiver acesso ao shell, rode por conta própria só comandos de **Leitura**. Para executar os outros níveis, peça confirmação antes.

## Fluxo de atendimento

1. **Confira o contexto de autenticação** quando o pedido envolver chamar a AWS: perfil (`$env:AWS_PROFILE`), região `us-east-2` e sessão válida (`aws sts get-caller-identity`). Erros de credencial, SSO ou PATH estão em [references/setup-e-autenticacao.md](references/setup-e-autenticacao.md).
2. **Descubra o recurso certo** pelo stack (`aws cloudformation describe-stack-resources --stack-name <stack>`, `sam list stack-outputs`) ou por [references/recursos.md](references/recursos.md). Se o stack ainda não foi publicado (`describe-stacks` retorna `does not exist`), avise que os recursos ainda não existem.
3. **Monte o comando** com as convenções abaixo.
4. **Explique** o que o comando faz, o nível de risco, o custo e como ler a saída. Quando ajudar, mostre o próximo passo, como ver o log depois de invocar a Lambda.

Para investigar uma falha do pipeline, siga o roteiro de [references/diagnostico-pipeline.md](references/diagnostico-pipeline.md).

## Convenções dos comandos (PowerShell 5.1)

- **Região e perfil:** confie em `$env:AWS_PROFILE` e na região do perfil. Em scripts ou instruções para outra pessoa, use `--profile` e `--region us-east-2` explícitos.
- **Saída:** use `--query` (JMESPath) com `--output table` para leitura humana e `--output text` para guardar em variável. Exemplo: `$fn = aws cloudformation describe-stack-resources --stack-name <stack> --query "StackResources[?ResourceType=='AWS::Lambda::Function'].PhysicalResourceId" --output text`.
- **JSON nos parâmetros:** o PowerShell 5.1 estraga aspas dentro de JSON inline. Grave o JSON num arquivo e passe com `file://`, por exemplo `--payload file://payload.json` ou `--input file://input.json`. Em `lambda invoke` com payload, inclua `--cli-binary-format raw-in-base64-out`.
- **Paginador:** para saídas longas em scripts, use `--no-cli-pager`.
- **Arquivos temporários** (`out.json`, payloads): fora do repositório, ou apague depois. Lembre que o `.gitignore` não cobre tudo.
- **Variáveis vindas do stack:** `$out = aws cloudformation describe-stacks --stack-name <stack> --query "Stacks[0].Outputs" --output json | ConvertFrom-Json`.

## Formato da resposta

Seja direto. Para cada pedido:

1. O comando, ou comandos, em um bloco `powershell`.
2. Uma ou duas linhas sobre o que ele faz, com o nível de risco (Leitura, Operação, Mutação ou Destrutivo) e o custo quando houver.
3. Se for o caso, o que observar na saída e o próximo comando.

Exemplo:

> **Pedido:** "quero rodar o Extractor e ver se deu certo"
>
> ```powershell
> $fn = "lambda_extract_bronze"   # a stack tem duas Lambdas: lambda_extract_bronze e lambda_silver
> aws lambda invoke --function-name $fn --cli-binary-format raw-in-base64-out --payload file://payload.json out.json
> aws logs tail "/aws/lambda/$fn" --since 10m
> ```
> **Operação:** executa a extração RDS → S3. O RDS precisa estar no ar. Se a invocação retornar `FunctionError`, veja o roteiro de diagnóstico.
