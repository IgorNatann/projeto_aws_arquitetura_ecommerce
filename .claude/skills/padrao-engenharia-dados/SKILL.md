---
name: padrao-engenharia-dados
description: Padrão de desenvolvimento desta plataforma de dados (medalhão Bronze/Silver/Gold em Lambda, S3, Athena e AWS SAM, conta no Free plan). Use ao escrever, alterar ou revisar código do pipeline: Lambda nova, tabela nova em qualquer camada, regra de limpeza, métrica ou dimensão da Gold, contrato de dados (`contracts/*.json`), DDL ou consulta do Athena, teste, recurso no `template.yaml` ou revisão de PR. Também quando o usuário perguntar "como fazer X do jeito do projeto", "boas práticas", "padrão", "onde coloco", "está certo assim?", mesmo sem citar a skill. Não use para comandos avulsos da AWS CLI (use `aws-cli-consultor`).
---

# Padrão de desenvolvimento da plataforma de dados

Este é o padrão que a codebase já segue, junto com o porquê de cada regra. Use-o para escrever código que se encaixa no que existe e para revisar PRs. Responda em português. As regras do [`CLAUDE.md`](../../../CLAUDE.md) vêm antes de tudo daqui. Os passos para os pedidos mais comuns (tabela nova, valor novo num domínio, Lambda nova) estão em [references/receitas.md](references/receitas.md).

## 1. Plataforma: Free plan, SAM e custo

- **A conta nunca sai do Free plan** ([ADR 0006](../../../docs/adr/0006-conta-free-plan-e-acesso-iam.md)).
  - Serviço novo só depois de conferir a [lista do Free plan](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html). Se ele não estiver na lista, pare e pergunte.
  - Não remova nem enfraqueça o guardrail `ecom-dp-free-plan-guardrail`.
- **O SAM é dono das Lambdas** ([ADR 0009](../../../docs/adr/0009-sam-no-lugar-do-terraform.md)): toda função, role e log group fica em `infra/sam/template.yaml`.
  - O RDS e o bucket `amnz-s3-datalake-ecommerce` ficam fora da stack, e o template só os referencia. Nunca os recrie.
  - Valide com `sam validate --lint`. Não faça deploy sem o usuário pedir; quando ele pedir, use `scripts/sam_deploy.py` (role de serviço e transformação local, [ADR 0013](../../../docs/adr/0013-deploy-com-role-de-servico-e-traducao-local.md)).
- **Prefira o que escala a zero.** Lambda fora da VPC quando não precisa do RDS, sem NAT e sem Interface Endpoint. O catálogo vem de DDL, não de crawler. Antes de criar o que cobra por hora, diga o custo.
- **IAM de menor privilégio por prefixo.** Cada Lambda lê a camada de entrada e grava só a própria: ações explícitas e `s3:ListBucket` com condição `s3:prefix`. Nada de `*` em ação ou recurso.

## 2. Responsabilidade de cada camada

| Camada | Faz | Não faz |
|---|---|---|
| Bronze | Guarda a extração como chegou: CSV por tabela e por execução, imutável | Limpar, tipar, apagar |
| Silver | Limpa, tipa, deduplica, renomeia para nomes de negócio, anula o inválido com log, marca flags | Agregar, modelar para análise |
| Gold | Modela para consumo (star schema), cruza tabelas e calcula métricas | Corrigir dado da Silver |

**Regra de ouro:** cada camada só lê a anterior. Correção de dado vai para a Silver, nunca para a Gold. A Gold só lê, cruza e calcula.

## 3. Contrato de dados como fonte única

- Nomes e tipos de cada tabela ficam em `src/pipeline/contracts/<camada>.json`.
- O código grava com `contracts.to_arrow(df, camada, tabela)`. A conversão falha se faltar coluna e descarta a coluna extra, então o Parquet nunca diverge do contrato em silêncio.
- As DDLs do Athena (`sql/athena/<camada>/`) repetem os mesmos nomes e tipos. Um teste por camada (`test_athena_<camada>_ddl.py`) compara a DDL com o contrato.
- **Mude no mesmo PR** o contrato, o código, a DDL e o teste. Na Silver isso inclui o `silver_config.py`.
- Tipos:
  - dinheiro em `decimal(12,2)`, nunca `double`;
  - chaves em `int` ou `bigint`;
  - datas em `date`;
  - instantes em `timestamp` em ms, UTC, sem fuso.

## 4. Configuração no lugar de código

Regra que varia por tabela é dado, não `if`. A Silver é um motor genérico de etapas, e as diferenças ficam no `TABLE_CONFIG` ([ADR 0011](../../../docs/adr/0011-silver-dirigida-por-configuracao.md)), com condições estruturadas e sem `eval`. A Gold faz o mesmo com o `catalog.TABLES` ([ADR 0012](../../../docs/adr/0012-gold-star-schema-em-lambda.md)), onde cada tabela tem as fontes, o builder, o modo de escrita e a partição. Uma tabela nova é uma entrada nova, não um fluxo novo.

## 5. Idempotência e reprocessamento

- **Rodar duas vezes dá o mesmo resultado.** O instante da execução é injetável (`now=`) e é a única fonte de tempo, então os testes são deterministas.
- **Grave o novo antes de apagar o antigo.** Uma falha no meio deixa dado duplicado e visível, nunca uma tabela vazia. Os helpers de `s3io` (`put_parquet`, `list_keys`, `delete_keys`) já trabalham assim.
- **Modos de carga explícitos:**
  - `replace`: substitui a tabela inteira (dimensões, `fact_sales`, snapshots da Silver);
  - `upsert`: junta pela chave e vence a extração mais recente (Silver incremental);
  - `append`: acrescenta e nunca apaga o histórico (`fact_inventory`). Use um arquivo por período, para que o reprocessamento substitua o período e não o duplique.
- **Incremental por watermark** (`silver/_control/watermarks/`), que avança só depois da gravação. `full_refresh` reconstrói tudo.
- **Chaves determinísticas.** Use a chave natural, a posição fixa num domínio ou `AAAAMMDD`, nunca um `row_number()` que muda quando entra uma linha nova.

## 6. Estrutura de uma Lambda

```
src/pipeline/<lambda_pasta>/
├── __init__.py          # docstring: o que a Lambda faz e o ADR
├── lambda_function.py   # handler fino: lê o evento, orquestra, devolve métricas
├── catalog.py | *_config.py   # o que processar e como (dados, não fluxo)
├── transform.py         # regras de negócio: só pandas, zero import da AWS
└── storage.py           # I/O no S3 via pipeline.s3io
```

- **Uma responsabilidade por módulo.** A regra de negócio fica pura e testável sem moto, e o I/O fica isolado.
- **O handler recebe tudo por parâmetro:** `run_x(s3, bucket, event, now=None)`. O `handler` só lê `os.environ["S3_BUCKET"]` e chama `s3io.client()`.
- **Evento pequeno e validado.** Um nome inválido falha com as opções válidas na mensagem.
- **O retorno é o relatório da execução:** tabela, linhas, chaves gravadas e apagadas, partições e `run_ts`. Ele também vai para o log em JSON.
- **Módulos compartilhados** (`s3io`, `contracts`, `metrics`, `cleaning`) ficam na raiz do pacote. Por isso o `CodeUri` é `../../src/`. pandas e pyarrow vêm da layer AWS SDK for pandas.

## 7. Qualidade de dados

- **Remover a linha é o último recurso.** Valor inválido vira nulo e vai para o `data_quality_log`. Fato de negócio suspeito vira uma flag booleana (`sem_pagamento`, `calculo_inconsistente`). Só sai a linha sem chave ou sem sentido (EDA-004).
- **Domínios fechados.** A Silver mapeia variantes (`APP_MOBIL` → `APP_MOBILE`) e anula o que está fora do domínio. A Gold falha se receber valor fora do domínio, porque isso é quebra de contrato e não deve ser engolido.
- **Membro desconhecido `-1`** em toda dimensão. O fato com referência ausente aponta para ele, para não perder a linha e a soma fechar.
- **Reconcilie.** O rateio fecha com o cabeçalho (a sobra vai para o último item), a receita das views fecha com a do fato, e Bronze = Silver + log. Escreva o teste que prova isso.
- Cada regra cita o achado da EDA que a motivou (`EDA-0xx`), no código e na doc.

## 8. Armazenamento e catálogo

- **Parquet com snappy**, um arquivo por tabela ou por partição e por execução: `<tabela>_<AAAAMMDD_HHMMSS>.parquet`.
- **Partição Hive** `year=AAAA/month=MM/`. A linha sem data vai para `year=0/month=00` e nunca some. As colunas de partição vêm do caminho, não do arquivo.
- **Catálogo por DDL versionada** com *partition projection*: sem crawler (bloqueado na conta), sem `MSCK REPAIR` e sem Glue API na Lambda. As DDLs são numeradas na ordem de execução (`00_database.sql`, `01_...`).
- **SQL** com palavras-chave em MAIÚSCULA e funções em minúscula (sqlfluff: CP01 a CP05, LT10 e LT12). Use os nomes do contrato. Coloque crase no nome reservado na DDL (`` `year` ``, `` `status` ``).

## 9. Testes

- **pytest com moto** (`mock_aws`) para tudo que toca o S3, **DuckDB** como "Athena local" para DDL, view e consulta, e uma função pura testada sem mock.
- **Reaproveite os fixtures.** `tests/test_silver.py` tem a Bronze de exemplo (`load_all`, `BUCKET`, `T1`, `T2`). A Gold e as consultas rodam sobre a Silver gerada pela própria Lambda Silver, então um nome renomeado quebra o teste a jusante.
- **O que sempre tem teste:**
  - a regra de negócio, com o caso de borda (nulo, zero, arredondamento);
  - a idempotência (rodar de novo);
  - o modo de carga (o replace apaga o antigo, o append preserva);
  - o Parquet gravado igual ao contrato;
  - a DDL igual ao contrato;
  - o domínio sincronizado entre as camadas;
  - a consulta com o resultado esperado, e não só "retornou linhas".
- Comandos: `uv run pytest`, `uvx ruff check` e `uvx ruff format` (linha de 100 caracteres), `uv run pre-commit run --all-files`.

## 10. Observabilidade

- **Log em JSON** do resultado da execução, com `logger.info(json.dumps(result, default=str))`.
- **Métricas por EMF** (`pipeline.metrics.emit`): uma linha no stdout, sem chamada de API, sem permissão extra e sem endpoint. Use as dimensões `Layer` e `Entity`.
- **Log group** declarado no template com retenção de 14 dias, nunca infinita.
- Uma falha secundária, como gravar o log de qualidade, vai para o CloudWatch e não derruba o fluxo principal.

## 11. Segurança

- **Nunca exiba nem versione segredo:** `.env`, `~/.aws/*`, a senha do RDS ou `samconfig.toml`. O gitleaks roda no pre-commit.
- **Dado pessoal fica na camada mais baixa possível.** A `dim_customer` tem `possui_email` e não o e-mail.
- **Identidade:** usuário IAM via `aws login`, sem access key no disco e sem root no dia a dia.

## 12. Documentação e fluxo

- **Uma decisão de arquitetura vira ADR** (`docs/adr/NNNN-*.md`), com contexto, decisão, alternativas e consequências. Inclua a linha no índice.
- **O mesmo PR atualiza a documentação:**
  - o README (roadmap e "Andamento atual");
  - o doc da camada (`gold_model.md`, `data-quality.md`);
  - o `CLAUDE.md`, se mudar uma regra para agentes;
  - o `curso-vs-projeto.md`, se divergir do curso.
- **Fluxo de git:** branch curta `feat|fix|docs|chore/<escopo>`, Conventional Commits, merge por rebase e tag SemVer depois do merge. Commit, push e PR só quando o usuário pedir.

## Checklist de revisão

Antes de dar o trabalho por pronto (ou ao revisar um PR), confira:

- [ ] Nada fora do Free plan; custo novo avisado; IAM por prefixo, sem `*`.
- [ ] Contrato, código, DDL e testes mudaram juntos.
- [ ] A regra de negócio está em função pura, sem import da AWS.
- [ ] Idempotente: grava o novo antes de apagar o antigo, e rodar de novo não duplica.
- [ ] Nenhuma linha some em silêncio: anulada com log, marcada com flag ou levada para o `-1`.
- [ ] Os totais reconciliam, com um teste que prova.
- [ ] Dinheiro em `decimal(12,2)`; datas em `date`; partição `year=/month=` com `0` para nulo.
- [ ] `uv run pytest`, `ruff` e `pre-commit` passam; `sam validate --lint` passa se o template mudou.
- [ ] ADR, README e docs atualizados.

## Anti-padrões que este projeto já evitou

- **Corrigir dado na Gold:** esconde o problema da Silver e quebra a reconciliação.
- **`double` para dinheiro e `row_number()` como chave:** o arredondamento não fecha, e as chaves mudam a cada carga.
- **Apagar antes de gravar:** uma falha deixa a tabela vazia.
- **Crawler, Glue Job, NAT, Interface Endpoint ou RDS ligado à toa:** cobram sem necessidade, ou estão bloqueados na conta.
- **Teste de consulta que só checa "retornou linhas":** não pega uma métrica errada.
- **Regra nova como `if tabela == ...` no meio do motor:** ela pertence à configuração.
