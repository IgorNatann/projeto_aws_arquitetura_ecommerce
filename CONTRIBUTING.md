# Guia de desenvolvimento

Projeto individual de portfólio, desenvolvido com o mesmo rigor de um projeto de time.

## Setup local

Gerenciador de pacotes e ambientes: [uv](https://docs.astral.sh/uv/). O Python (3.12) é fixado em `.python-version` e as dependências ficam em `pyproject.toml` / `uv.lock` (versionar o lock).

```powershell
uv sync                                  # cria .venv com os grupos dev, oltp, lambda e ops
uv run pre-commit install --install-hooks  # instala os hooks de pre-commit, commit-msg e pre-push
uv run pre-commit run --all-files        # valida o repositório inteiro
uv run pytest                            # testes
uv add --dev <pacote>                    # nova dependência de desenvolvimento
docker compose up -d --build --wait      # OLTP local (Postgres 18 com carga, 127.0.0.1:5433)
docker compose down -v                   # destrói o OLTP local
```

A Lambda de extração (`src/pipeline/lambda_extract_bronze/`) tem as próprias dependências em `requirements.txt` (`psycopg2-binary`; `boto3` já vem no runtime), separadas do `pyproject.toml`. O deploy usa a [SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html) (`winget install Amazon.SAM-CLI`) e o script [`scripts/sam_deploy.py`](scripts/sam_deploy.py) ([ADR 0013](docs/adr/0013-deploy-com-role-de-servico-e-traducao-local.md)):

```powershell
uv run python scripts/pre_deploy.py                           # portao: testes das Lambdas, sam validate --lint e sam build
uv run python scripts/sam_deploy.py --skip-build              # package, traduz o SAM e mostra o change set
uv run python scripts/sam_deploy.py --skip-build --execute    # aplica, com a role de servico ecom-dp-cfn-deploy
```

O portão para no primeiro erro, e o deploy só segue com ele verde. Os mesmos passos rodam no CI (jobs `testes das Lambdas` e `sam`), e os testes rodam também no hook `pre-push`.

O `sam deploy` direto **não funciona** com a credencial do `aws login`: o CloudFormation falha em tudo o que faz em nome dela (ler o template no S3, rodar a transformação do SAM e validar parâmetros). O script traduz o SAM localmente, manda o template inline e usa a role de serviço. O `sam build` precisa de um Python 3.12 com pip no PATH; no Windows, `uv venv --seed --python 3.12 $env:TEMP\sam-py312` e ponha a pasta `Scripts` dele no PATH da sessão.

Ambientes: `.env.local` (Docker, descartável) e `.env` (AWS, real). Ambos são ignorados pelo git; os modelos são `.env.local.example` e `.env.example`. Na AWS, o login é `aws login` com o usuário IAM do projeto, e o IP da máquina precisa estar liberado no RDS (`uv run python scripts/rds_acesso_ip.py --nome <maquina>`). Detalhes em [`docs/acesso-a-conta.md`](docs/acesso-a-conta.md).

Agentes de código seguem o [`CLAUDE.md`](CLAUDE.md) (regra do Free plan, recursos adotados, zona `raw/`). As skills do Claude Code ficam em `.claude/skills/` (versionadas; o resto de `.claude/` é ignorado). O [README da pasta](.claude/skills/README.md) lista as skills e como instalar as skills gerais da AWS.

## Fluxo de trabalho (trunk-based)

- `main` é sempre estável e **nunca** recebe commit ou push direto: tudo entra por Pull Request. A proteção tem duas camadas: localmente, os hooks `no-commit-to-branch` (commit) e `no-push-to-main` (push) bloqueiam a `main`; no GitHub, o ruleset `protecao-main` exige PR, os 4 jobs do CI verdes (`pre-commit`, `testes das Lambdas`, `sam (validate e build)` e `oltp-docker (smoke test)`) e histórico linear, e bloqueia force push e exclusão da branch. Para conferir: `gh api repos/IgorNatann/projeto_aws_arquitetura_ecommerce/rulesets`. Não use `--no-verify` para contornar os hooks.
- Uma branch curta por entrega: `feat/<escopo>`, `fix/<escopo>`, `docs/<escopo>`, `chore/<escopo>`.
- Integração por Pull Request, com CI verde (`pre-commit` em `--all-files`, testes e smoke test do OLTP).
- **Merge só por rebase** (*Rebase and merge*): cada commit do PR, já validado no padrão Conventional Commits, entra na `main` como está, com histórico linear. Organize os commits antes do merge. A branch é apagada depois do merge.
- Todo PR fecha a issue correspondente (`Closes #n`) e atualiza a documentação que muda com ele (README, ADR, `docs/`).

## Versões (tags)

A partir de `v0.1.0`, toda entrega que chega à `main` ganha uma tag anotada [SemVer](https://semver.org/lang/pt-BR/), criada logo após o merge:

| O PR tem | Versão sobe | Exemplo |
|---|---|---|
| Algum commit `feat` | minor | `v0.1.0` → `v0.2.0` |
| Só `fix`, `docs`, `refactor`, `test`, `build`, `ci`, `chore` | patch | `v0.2.0` → `v0.2.1` |
| Mudança incompatível (`!` ou `BREAKING CHANGE`) | major (era minor enquanto a versão foi `0.x`) | `v1.2.0` → `v2.0.0` |

```powershell
git switch main; git pull --ff-only
git tag -a v0.2.0 -m "feat: <título do PR> (#n)"
git push origin v0.2.0
```

A `v1.0.0` (15/12/2026) marca o fim do curso, com a plataforma inteira aplicada na AWS. Daí em diante vale a mesma tabela, com `feat` subindo a minor (`v1.1.0`) e mudança incompatível subindo a major.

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

- **Nunca** versionar credenciais, `.env` ou `samconfig.toml` (o `gitleaks` e o `.gitignore` ajudam, mas não substituem atenção).
- A conta AWS fica sempre no **Free plan**: nada de AWS Organizations, IAM Identity Center, Control Tower ou serviços fora do Free plan ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)).
- A infraestrutura das Lambdas é declarada em `infra/sam/template.yaml` (SAM/CloudFormation) e implantada com `sam deploy` ([ADR 0009](docs/adr/0009-sam-no-lugar-do-terraform.md)). O RDS e o bucket nasceram no console e **não** pertencem à stack: o template só os referencia. Fora do template: o acesso à conta (usuário, grupo e guardrail, pela CLI), a role de serviço do deploy (`ecom-dp-cfn-deploy`, em [`iam/`](iam/)) e as regras de IP de admin no RDS (`scripts/rds_acesso_ip.py`).
- Mudança no schema do banco de origem ou nas regras da Silver exige atualizar, no mesmo PR, o `silver_config.py`, o contrato `src/pipeline/contracts/silver.json` e as DDLs de `sql/athena/silver/`. Na Gold, o contrato `gold.json` muda junto com as DDLs de `sql/athena/gold/`. Os testes `test_silver_config.py`, `test_athena_silver_ddl.py` e `test_athena_gold_ddl.py` falham se eles divergirem ([ADR 0011](docs/adr/0011-silver-dirigida-por-configuracao.md), [ADR 0012](docs/adr/0012-gold-star-schema-em-lambda.md)).
- **Root só para administração**, na conta AWS e no banco: o dia a dia é com o usuário IAM `engenheiro-dados-igor` e, no RDS, com o usuário de mesmo nome. O root da conta não tem access key, e o usuário mestre `root` do RDS não é usado por aplicação. O estado atual e o que falta estão em [`docs/acesso-a-conta.md`](docs/acesso-a-conta.md#identidades-em-uso).
- IAM com menor privilégio; evitar `*` em ações e recursos.
- Decisões de arquitetura relevantes viram um ADR em `docs/adr/`.
- Código Python com ruff (lint + format) e testes em `tests/`.
- Scripts SQL numerados, na ordem de execução, e com os pontos de inconsistência proposital documentados.
