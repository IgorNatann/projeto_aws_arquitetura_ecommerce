# Receitas: mudanças comuns, passo a passo

Cada receita lista tudo o que muda no mesmo PR. Se um passo não se aplicar, diga por quê no PR.

## Coluna nova na origem (ERP) que deve chegar à Silver

1. `src/pipeline/lambda_extract_silver/silver_config.py`: incluir a coluna no `rename_cols` da tabela e, se precisar, em `types`, `value_mappings`, `format_validations` ou `flags`.
2. `src/pipeline/contracts/silver.json`: a coluna com o tipo e o comentário, na posição em que deve aparecer.
3. `sql/athena/silver/NN_<tabela>.sql`: a mesma coluna, com o mesmo tipo e na mesma posição (`tests/test_athena_silver_ddl.py` confere).
4. Os testes em `tests/test_silver.py`: o fixture com a coluna e uma asserção da regra.
5. No Athena: `ALTER TABLE ... ADD COLUMNS` ou recriar a tabela externa, porque o Parquet antigo não tem a coluna.

## Tabela nova na Gold

1. `src/pipeline/contracts/gold.json`: a tabela com `primary_key`, `partitioned` e as colunas. A partição `year`/`month` fica fora da lista.
2. `src/pipeline/lambda_transform_gold/transform.py`: um `build_<tabela>(...)` puro. Se a tabela for particionada, ele devolve também `year` e `month`.
3. `src/pipeline/lambda_transform_gold/catalog.py`: uma entrada `GoldTable(nome, fontes, builder, mode=...)`. As fontes devem ser só as tabelas da Silver que a construção lê.
4. `sql/athena/gold/NN_<tabela>.sql`: a DDL. Se for particionada, com *partition projection*.
5. Os testes:
   - `tests/test_gold_lambda.py`: a regra e a gravação;
   - `tests/test_athena_gold_ddl.py`: a DDL, que é automática pelo contrato;
   - `test_catalog_matches_the_contract`.
6. `docs/gold_model.md`: a linhagem, a definição e a pergunta que a tabela responde.

## Valor novo num domínio (canal ou forma de pagamento)

1. `silver_config.py`: o valor no `allowed` e, se houver uma grafia variante, no `map`.
2. `lambda_transform_gold/transform.py`: o valor em `CANAIS` ou `FORMAS_PAGAMENTO`, **no fim**, porque a chave é a posição. No meio, ele mudaria as chaves já gravadas no fato.
3. O teste `test_domain_keys_follow_the_silver_domains` precisa continuar passando. Se a ordem da Silver for alfabética (`sorted`), coloque o valor novo no fim do `allowed` explicitamente, em vez de usar o `sorted`.
4. Reprocessar as dimensões e a `fact_sales`.

## Consulta ou view nova no Athena

1. Gold: `docs/queries/gold/NN_<pergunta>.sql` para consulta e `sql/athena/views/NN_<view>.sql` para view. Silver: `docs/queries/silver/`.
2. Os nomes do contrato. Palavras-chave em MAIÚSCULA e funções em minúscula (sqlfluff).
3. Um teste no DuckDB com o resultado esperado sobre os fixtures (`tests/test_athena.py` ou `tests/test_silver_quality_queries.py`).
4. Uma linha na tabela de `docs/queries/README.md`.

## Lambda nova

1. Confirmar que os serviços estão no Free plan e avisar o custo.
2. Uma pasta `src/pipeline/<nome>/` com os módulos da seção 6 do SKILL.md.
3. `infra/sam/template.yaml`:
   - a função com `FunctionName`, `CodeUri: ../../src/`, a layer de pandas (se precisar) e `S3_BUCKET`;
   - fora da VPC, a menos que acesse o RDS;
   - `Policies` por prefixo;
   - um `AWS::Logs::LogGroup` com `RetentionInDays: 14`;
   - um `Output` com o nome da função.
4. `sam validate --lint --template infra/sam/template.yaml`.
5. Um ADR novo; a regra de IAM no `CLAUDE.md`; o README (arquitetura, roadmap e estrutura de pastas).
6. Se o recurso novo for de um tipo que a stack ainda não tem, amplie `iam/cfn-deploy-role-policy.json` e aplique com `aws iam put-role-policy` (ADR 0013).
7. Deploy só quando o usuário pedir: `uv run python scripts/sam_deploy.py` (revisar o change set) e `--execute`. O `sam deploy` direto falha com o `aws login`.
