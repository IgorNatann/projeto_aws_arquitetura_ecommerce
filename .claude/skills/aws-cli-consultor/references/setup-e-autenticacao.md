# Setup e autenticação da AWS CLI

## Instalação (Windows)

```powershell
winget install --id Amazon.AWSCLI -e
aws --version          # esperado: aws-cli/2.x
```

O executável fica em `C:\Program Files\Amazon\AWSCLIV2\aws.exe`. Terminais abertos **antes** da instalação não encontram o `aws` (`command not found` / `not recognized`): abra um terminal novo ou reinicie o editor ou o Claude Code.

## Autenticação recomendada: IAM Identity Center (SSO)

O projeto não usa access keys de longa duração. Pré-requisito na conta AWS (feito uma vez, no console):

1. Ativar o **IAM Identity Center** na região `us-east-2` (com AWS Organizations).
2. Criar um usuário (com MFA) e um *permission set* `AdministratorAccess` com sessão de 8 h. O bootstrap cria roles IAM e o provedor OIDC, por isso precisa de admin.
3. Atribuir o usuário e o permission set à conta, em *AWS accounts*.
4. Copiar o **AWS access portal URL** (`https://d-xxxxxxxxxx.awsapps.com/start`).

Na máquina:

```powershell
aws configure sso
#   SSO session name: ecom
#   SSO start URL:    <access portal URL>
#   SSO region:       us-east-2
#   (login no navegador) -> escolher conta e role
#   Default region:   us-east-2   | Output: json | Profile name: ecom-dev
$env:AWS_PROFILE = "ecom-dev"
aws sts get-caller-identity
```

No dia a dia:

```powershell
aws sso login --profile ecom-dev      # renova a sessão expirada
$env:AWS_PROFILE = "ecom-dev"         # vale só para o terminal atual
```

Para fixar o perfil em todos os terminais, use `setx AWS_PROFILE ecom-dev`. Isso só vale para terminais novos, e o efeito é global, então mencione essa ressalva.

O Terraform lê o mesmo `AWS_PROFILE`, sem configuração extra.

## Alternativa: usuário IAM com access key

Use só se o Identity Center não for uma opção. A chave fica em `~/.aws/credentials`, fora do repositório. Ative MFA no usuário e faça rotação.

```powershell
aws configure --profile ecom-dev
```

## Erros comuns

| Sintoma | Causa provável | Ação |
|---|---|---|
| `aws: command not found` / `not recognized` | PATH do terminal anterior à instalação | Abrir um terminal novo |
| `Unable to locate credentials` | Nenhum perfil ativo | `$env:AWS_PROFILE = "ecom-dev"` ou `--profile` |
| `The SSO session associated with this profile has expired` / `ExpiredToken` | Sessão SSO venceu | `aws sso login --profile ecom-dev` |
| `could not be found` para recurso que existe | Região errada | Conferir `aws configure get region`; usar `--region us-east-2` |
| `AccessDenied` | Role sem permissão ou perfil errado | `aws sts get-caller-identity` para ver quem está autenticado |
| `ResourceNotFoundException` em tudo do projeto | Ambiente não aplicado ou já destruído | `terraform -chdir=infra/envs/dev output` |
| Saída abre num pager e "trava" | Paginador da CLI | `--no-cli-pager` ou `$env:AWS_PAGER = ""` |

## Arquivos de configuração

- `~/.aws/config`: perfis, região e sessão SSO. Pode ser exibido.
- `~/.aws/credentials`: access keys. **Não exiba o conteúdo.**
- `~/.aws/sso/cache/`: tokens SSO. **Não exiba o conteúdo.**
