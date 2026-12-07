# Setup e autenticação da AWS CLI

## Instalação (Windows)

```powershell
winget install --id Amazon.AWSCLI -e
aws --version          # esperado: aws-cli/2.32 ou mais recente (exigido pelo aws login)
```

O executável fica em `C:\Program Files\Amazon\AWSCLIV2\aws.exe`. Terminais abertos **antes** da instalação não encontram o `aws` (`command not found` / `not recognized`). Terminais integrados herdam o PATH do editor, então feche **todas** as janelas do VS Code (ou o Windows Terminal) e abra de novo.

## Autenticação: usuário IAM com `aws login`

A conta está no **Free plan** e não pode ser convertida para o plano pago ([ADR 0006](../../../../docs/adr/0006-conta-free-plan-e-acesso-iam.md)). Por isso o projeto **não usa IAM Identity Center (SSO)**: ele não está disponível no Free plan, e o acesso a contas por permission sets exige o AWS Organizations, que converte a conta. **Nunca sugira `aws configure sso`** nem ativar Organizations ou Identity Center.

Identidade do dia a dia: usuário IAM `engenheiro-dados-igor`, no grupo `data_aws_retail_rds` (`AdministratorAccess` + guardrail `ecom-dp-free-plan-guardrail`). Ele não tem access key. O `aws login` troca o login do console (senha + MFA) por credenciais temporárias, renovadas pela CLI por até 12 h.

```powershell
aws login                         # abre o navegador; entre como engenheiro-dados-igor
aws sts get-caller-identity       # esperado: arn:aws:iam::<conta>:user/engenheiro-dados-igor
aws logout                        # encerra a sessão nesta máquina
```

Se o `aws sts get-caller-identity` mostrar `:root`, a máquina está logada com o usuário root: rode `aws logout` e `aws login` de novo com o usuário IAM. O root é só para o que só ele faz (Billing, recuperar o usuário IAM).

O SAM CLI (`sam deploy`) usa as mesmas credenciais, sem configuração extra. Scripts Python com `boto3` precisam do extra `crt` (`boto3[crt]`, grupo `ops` do `pyproject.toml`, instalado pelo `uv sync`). Sem ele, o erro é `MissingDependencyException: ... requires an additional dependency ... botocore[crt]`.

Perfis nomeados (`aws login --profile <nome>` e `$env:AWS_PROFILE`) são opcionais. O padrão do projeto é o perfil `default`.

## Alternativa: access key

Só se o `aws login` não for possível, por exemplo numa máquina sem navegador (para esse caso também existe `aws login --remote`). A chave fica em `~/.aws/credentials`, fora do repositório, e exige rotação. Nunca crie access key para o root.

## Erros comuns

| Sintoma | Causa provável | Ação |
|---|---|---|
| `aws: command not found` / `not recognized` | PATH do terminal ou do editor anterior à instalação | Fechar e reabrir o editor ou o terminal |
| `Unable to locate credentials` | Nenhuma sessão ativa | `aws login` |
| `ExpiredToken` / sessão expirada | Passaram as 12 h do `aws login` | `aws login` |
| `MissingDependencyException ... botocore[crt]` | Script Python sem o extra `crt` | `uv sync` (grupo `ops`) |
| `explicitDeny` / `AccessDenied` em Organizations, Free Tier, compras reservadas | Guardrail do Free plan, funcionando como esperado | Não contornar. A ação converteria a conta ou criaria compromisso pago. |
| `could not be found` para recurso que existe | Região errada | Conferir `aws configure get region`; usar `--region us-east-2` |
| `AccessDenied` em outro serviço | Perfil errado ou sessão do usuário errado | `aws sts get-caller-identity` para ver quem está autenticado |
| Timeout conectando no RDS (DBeaver, `apply_oltp.py`) | IP da máquina não liberado, ou mudou | `uv run python scripts/rds_acesso_ip.py --nome <maquina>` |
| `ResourceNotFoundException` em tudo do projeto | Stack ainda não publicado | `aws cloudformation describe-stacks --stack-name <stack>` (`does not exist`: rode `sam deploy`) |
| Saída abre num pager e "trava" | Paginador da CLI | `--no-cli-pager` ou `$env:AWS_PAGER = ""` |

## Arquivos de configuração

- `~/.aws/config`: perfis, região e a sessão do `aws login` (`login_session`). Pode ser exibido.
- `~/.aws/login/cache/`: tokens do `aws login`. **Não exiba o conteúdo.**
- `~/.aws/credentials`: access keys, se houver. **Não exiba o conteúdo.**
