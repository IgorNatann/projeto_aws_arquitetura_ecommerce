# Acesso à conta AWS

O acesso é pelo usuário IAM `engenheiro-dados-igor`, no grupo `data_aws_retail_rds` (`AdministratorAccess` + guardrail `ecom-dp-free-plan-guardrail`, em [`iam/free-plan-guardrail.json`](../iam/free-plan-guardrail.json)). Ele não tem access key: CLI e SDKs usam `aws login`, com credenciais temporárias de até 12 h. Foram criados uma vez pela CLI, com o root:

```powershell
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://iam/free-plan-guardrail.json
$conta = aws sts get-caller-identity --query Account --output text
aws iam create-policy --policy-name ecom-dp-free-plan-guardrail --policy-document file://iam/free-plan-guardrail.json
aws iam create-group --group-name data_aws_retail_rds
aws iam attach-group-policy --group-name data_aws_retail_rds --policy-arn arn:aws:iam::aws:policy/AdministratorAccess
aws iam attach-group-policy --group-name data_aws_retail_rds --policy-arn "arn:aws:iam::${conta}:policy/ecom-dp-free-plan-guardrail"
aws iam create-user --user-name engenheiro-dados-igor
aws iam add-user-to-group --group-name data_aws_retail_rds --user-name engenheiro-dados-igor
```

No console, uma vez (com o root): **IAM > Users > engenheiro-dados-igor > Security credentials**, *Enable console access* (senha) e *Assign MFA device*. Em cada máquina:

```powershell
aws logout                            # se houver sessão do root
aws login                             # abre o navegador: entre como engenheiro-dados-igor (IAM user)
aws sts get-caller-identity           # deve mostrar :user/engenheiro-dados-igor
```

Se o `aws login` voltar com o root, o navegador reaproveitou a sessão do console: saia dela ou use uma janela anônima.

Para conferir o guardrail:

```powershell
aws iam simulate-principal-policy --policy-source-arn "arn:aws:iam::${conta}:user/engenheiro-dados-igor" --action-names organizations:CreateOrganization freetier:UpgradeAccountPlan --query "EvaluationResults[].[EvalActionName,EvalDecision]" --output table
```
