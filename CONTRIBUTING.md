# Guia de desenvolvimento

Projeto individual de portfólio, desenvolvido com o mesmo rigor de um projeto de time.

## Setup local

Gerenciador de pacotes e ambientes: [uv](https://docs.astral.sh/uv/). O Python (3.12) é fixado em `.python-version` e as dependências ficam em `pyproject.toml` / `uv.lock` (versionar o lock).

```powershell
uv sync                                  # cria .venv e instala o grupo dev
uv run pre-commit install --install-hooks  # instala os hooks de pre-commit e commit-msg
uv run pre-commit run --all-files        # valida o repositório inteiro
uv run pytest                            # testes
uv add --dev <pacote>                    # nova dependência de desenvolvimento
docker compose up -d --build --wait      # OLTP local (Postgres com carga)
docker compose down -v                   # destrói o OLTP local
```

Os hooks de Terraform (`terraform_validate` e `terraform_tflint`) exigem Terraform >= 1.10 e TFLint no PATH:

```powershell
winget install Hashicorp.Terraform TerraformLinters.tflint
tflint --init                            # baixa o plugin AWS do TFLint (.tflint.hcl)
```

Ambientes: `.env.local` (Docker, descartável) e `.env` (AWS, real). Ambos são ignorados pelo git; os modelos são `.env.local.example` e `.env.example`. Na AWS, o login é `aws login` com o usuário IAM do projeto, e o IP da máquina precisa estar liberado no RDS (`uv run python scripts/rds_acesso_ip.py --nome <maquina>`). Detalhes em [`infra/README.md`](infra/README.md#acesso-à-conta).

Agentes de código: as skills do Claude Code ficam em `.claude/skills/` (versionadas; o resto de `.claude/` é ignorado). O [README da pasta](.claude/skills/README.md) lista as skills e como instalar as skills gerais da AWS.

## Fluxo de trabalho (trunk-based)

- `main` é sempre estável; não se commita direto nela depois da Fase 0.
- Uma branch curta por entrega: `feat/<escopo>`, `fix/<escopo>`, `docs/<escopo>`, `chore/<escopo>`.
- Integração por Pull Request, com CI verde (`pre-commit` rodando em `--all-files`).
- Cada fase do roadmap fecha com uma tag `v0.<fase>.0`.
- Todo PR atualiza a tabela de andamento do README e fecha a issue correspondente (`Closes #n`).

## Commits

Padrão [Conventional Commits](https://www.conventionalcommits.org/), validado pelo hook `commit-msg`:

```
<tipo>(<escopo opcional>): <descrição no imperativo, minúscula>

feat(extractor): add incremental extraction by watermark
fix(silver): handle dd/mm/yyyy dates
docs: update architecture diagram
```

Tipos aceitos: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, `revert`.

## Regras do repositório

- **Nunca** versionar credenciais, `.env`, `*.tfstate` ou `*.tfvars` (o `gitleaks` e o `.gitignore` ajudam, mas não substituem atenção).
- A conta AWS fica sempre no **Free plan**: nada de AWS Organizations, IAM Identity Center, Control Tower ou serviços fora do Free plan ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)).
- Toda infraestrutura via Terraform; nada criado à mão no console. Exceções documentadas: o acesso à conta (usuário, grupo e guardrail, pela CLI) e as regras de IP de admin no RDS (`scripts/rds_acesso_ip.py`).
- IAM com menor privilégio; evitar `*` em ações e recursos.
- Decisões de arquitetura relevantes viram um ADR em `docs/adr/`.
- Código Python com ruff (lint + format) e testes em `tests/`.
- Scripts SQL numerados, na ordem de execução, e com os pontos de inconsistência proposital documentados.
