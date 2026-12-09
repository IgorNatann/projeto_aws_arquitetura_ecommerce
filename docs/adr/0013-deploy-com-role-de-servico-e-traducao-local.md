# ADR 0013: Deploy com role de serviço do CloudFormation e transformação do SAM local

- **Status:** Aceita
- **Data:** 2026-12-09
- **Contexto do pedido:** deploy da Gold ([ADR 0012](0012-gold-star-schema-em-lambda.md)), issue #37

## Contexto

Até 08/12, os três `sam deploy` da stack `ecom-dp-extract` foram feitos com o **root**, segundo o CloudTrail. Em 09/12, o primeiro deploy com o usuário IAM `engenheiro-dados-igor`, autenticado pelo `aws login` ([ADR 0006](0006-conta-free-plan-e-acesso-iam.md)), falhou no CloudFormation antes de mudar qualquer recurso.

| Tentativa | O que o CloudFormation faz em nome de quem chamou | Erro |
|---|---|---|
| `sam deploy` | Ler o template que o SAM enviou ao bucket | `S3 error: Access Denied` |
| Template inline, sem S3 | Rodar a transformação `AWS::Serverless-2016-10-31` | `The security token included in the request is invalid` |
| Template já traduzido, sem role | Validar o parâmetro `SubnetIds` (`ec2:DescribeSubnets`) | `AccessDenied. User doesn't have permission to call ec2:DescribeSubnets` (rollback automático) |
| `sam deploy --role-arn` | Ler o template no S3 (a leitura continua usando quem chamou) | `S3 error: Access Denied` |

**O que foi descartado:**
- O usuário tem `AdministratorAccess`, sem permissions boundary.
- A policy do bucket do SAM só nega acesso sem TLS.
- O guardrail não toca em S3, EC2 nem CloudFormation.
- Com a mesma credencial, a leitura direta do template no S3 (`head-object`) funciona, e o `GetTemplateSummary` também.

**Diagnóstico:**
- A credencial do `aws login` é uma sessão derivada do login no console. No CloudTrail, o `userIdentity` traz um `signInSessionArn` (`arn:aws:signin:...`).
- Sem uma role de serviço, o CloudFormation faz todas as chamadas em nome de quem chamou com essa sessão, e essas chamadas falham.
- O Athena usa a mesma sessão para chamar o Glue sem erro (`CreateTable` com `invokedBy=athena.amazonaws.com`). Portanto, a falha é de como o CloudFormation repassa essa sessão, não de permissão.
- Não encontramos isso documentado pela AWS. A conclusão vem dos testes acima.

## Decisão

O deploy passa a usar o [`scripts/sam_deploy.py`](../../scripts/sam_deploy.py), que evita as três chamadas em nome de quem chamou.

1. **`sam package`** envia o código ao bucket do SAM. É uma chamada direta ao S3, que funciona.
2. **A transformação do SAM roda localmente**, com a mesma biblioteca que a AWS usa (`aws-sam-translator`, grupo `ops`). Sai um CloudFormation puro, sem `Transform`.
3. **O template vai inline** no `CreateChangeSet`. Ele tem cerca de 10 kB, e o limite é 51.200 bytes, então o CloudFormation não lê nada do S3.
4. **Role de serviço `ecom-dp-cfn-deploy`**, assumida pelo CloudFormation para validar os parâmetros e criar, alterar e apagar os recursos.
   - Policies versionadas em [`iam/cfn-deploy-role-trust.json`](../../iam/cfn-deploy-role-trust.json) e [`iam/cfn-deploy-role-policy.json`](../../iam/cfn-deploy-role-policy.json).
   - A trust policy aceita só o CloudFormation desta conta.
   - As permissões cobrem só os recursos da stack, sempre por prefixo:
     - funções `lambda_*`;
     - roles `ecom-dp-extract-*`, com `iam:PassRole` só para o serviço Lambda;
     - log groups `/aws/lambda/lambda_*`;
     - leitura do código no bucket do SAM e da layer de pandas;
     - `ec2:Describe*` de subnets, security groups e VPCs, exigidos pela Lambda na VPC.
5. **O script mostra o change set antes de executar.** Sem `--execute`, nada é aplicado. Change set sem mudança é apagado.

A role fica **fora da stack**, como o usuário, o grupo e o guardrail: ela é quem atualiza a stack e não pode depender dela. Foi criada pela CLI em 09/12:

```powershell
aws iam create-role --role-name ecom-dp-cfn-deploy --assume-role-policy-document file://iam/cfn-deploy-role-trust.json
aws iam put-role-policy --role-name ecom-dp-cfn-deploy --policy-name ecom-dp-cfn-deploy --policy-document file://iam/cfn-deploy-role-policy.json
```

**Validação (09/12):**
- O deploy da Gold por esse caminho terminou em `UPDATE_COMPLETE`. Foram adicionados `LambdaGold`, `LambdaGoldRole` e `LambdaGoldLogGroup`, e a `LambdaSilver` foi modificada sem substituição.
- A `lambda_gold` gerou as 7 tabelas.
- No Athena, a `fact_sales` fecha com a Silver: 953 itens pagos, receita bruta de R$ 2.955.461,20 e frete rateado de R$ 6.729,62 nos dois lados, sem linha no membro `-1`.

## Alternativas consideradas

- **Deploy com o root**, como até 08/12. Funciona, mas vai contra a regra de não usar o root no dia a dia (ADR 0006, #37).
- **Só a role de serviço.** Não basta: a leitura do template no S3 e, ao que tudo indica, a transformação continuam sendo feitas com a credencial de quem chamou.
- **Só a tradução local.** Também não basta: a validação dos parâmetros e a criação dos recursos ainda usam a sessão de quem chamou, e o deploy sofre rollback.
- **Access key do usuário IAM** (credencial comum, sem sessão de console). É proibida: nunca access key no disco (ADR 0006).
- **IAM Identity Center (SSO).** Está fora do Free plan.

## Consequências

- **Rotina:** o portão `uv run python scripts/pre_deploy.py` (testes das Lambdas, `sam validate --lint` e `sam build`), depois `uv run python scripts/sam_deploy.py --skip-build` (revisar o change set) e `--skip-build --execute`. O `sam deploy` direto continua falhando com o `aws login`.
- **A stack passa a guardar o template já traduzido**, sem `Transform`. A fonte continua sendo o `template.yaml` em SAM. Um `sam deploy` com o root, se um dia for preciso, volta a enviar o SAM e funciona.
- **A role fica associada à stack:** as próximas operações, incluindo rollback, usam a `ecom-dp-cfn-deploy`. Apagá-la ou retirar permissões dela pode travar a stack. Recurso novo de outro tipo exige ampliar a policy versionada e aplicá-la pela CLI (`put-role-policy`) no mesmo PR.
- **Custo:** nenhum. IAM e CloudFormation não cobram.
