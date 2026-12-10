# ADR 0014: Autenticação IAM do RDS na Lambda de extração, no lugar do Secrets Manager

- **Status:** Aceita e implantada em 10/12/2026, com o rollout completo: o Interface Endpoint foi apagado ([resultado](#resultado-do-rollout-10122026))
- **Data:** 2026-12-10
- **Contexto do pedido:** melhoria 2 de [`melhorias-futuras.md`](../melhorias-futuras.md), issues [#46](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/46) e [#37](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/37)

## Contexto

A Lambda de extração (`lambda_extract_bronze`) precisa estar na VPC para alcançar o RDS: o RDS só aceita os IPs da allowlist e o security group `default`, e uma Lambda fora da VPC sai por um IP que muda a cada execução ([ADR 0009](0009-sam-no-lugar-do-terraform.md)).

Até aqui, ela lia a senha no segredo `prod/dataretail_rds/postgres`. Dentro da VPC, sem saída para a internet, isso exigia o **Interface Endpoint do Secrets Manager**:
- ele custa ~US$ 21,9 por mês (3 AZs × US$ 0,01 por hora), o maior item da conta, acima do próprio RDS ([custos](../custos.md));
- ele não pausa: só existe ou não existe ([ADR 0010](0010-protecoes-e-pausa-do-rds.md));
- o segredo guarda o usuário mestre `root`, então a aplicação entrava no banco como administrador ([identidades](../acesso-a-conta.md#identidades-em-uso)).

## Decisão

**A Lambda de extração entra no RDS com autenticação IAM**, usando o usuário `etl_reader` (somente leitura, papel `rds_iam`, [`sql/aws/01_etl_reader.sql`](../../sql/aws/01_etl_reader.sql)):

- **Token local:** a cada invocação, a Lambda gera um token com `boto3.client("rds").generate_db_auth_token(...)`. O token é uma URL pré-assinada com SigV4, calculada localmente com as credenciais da role da função, **sem chamada de rede**. Por isso não precisa de endpoint nem de NAT.
- **Conexão:** o `psycopg2` usa o token como senha, com `sslmode=verify-full` e o pacote de CAs do RDS (`global-bundle.pem`, baixado de `https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem` e empacotado na pasta da Lambda, porque o `CodeUri` é só essa pasta).
- **IAM:** a role troca `secretsmanager:GetSecretValue` por `rds-db:connect` em `arn:aws:rds-db:us-east-2:<conta>:dbuser:<DbiResourceId>/etl_reader`. Ela só pode entrar como esse usuário, nesta instância.
- **Template:** sai o parâmetro `SecretName` e a variável `SECRET_NAME`. Entram os parâmetros `DbHost`, `DbPort`, `DbUser` e `DbiResourceId`, com o valor atual como `Default`, e as variáveis `DB_HOST`, `DB_PORT` e `DB_USER`.
- **Deploy:** o `scripts/sam_deploy.py` passou a mandar só os parâmetros que existem no template novo: um parâmetro novo usa o `Default`, e o `SecretName`, que saiu, deixa de ser enviado. Sem isso, o CloudFormation recusaria o change set.
- **Role de deploy:** a `ecom-dp-cfn-deploy` ([ADR 0013](0013-deploy-com-role-de-servico-e-traducao-local.md)) já cobre a mudança: ela altera a configuração da função e as policies inline da role da Lambda (`lambda:UpdateFunctionConfiguration`, `iam:PutRolePolicy` e `iam:DeleteRolePolicy`). A policy versionada em `iam/` não muda.

Nenhum serviço novo entra na conta: a autenticação IAM é um recurso do próprio RDS.

## Alternativas consideradas

- **Deixar o Interface Endpoint em uma só AZ** ([#46](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/46)): economiza ~US$ 14,6 por mês, mas mantém ~US$ 7,3 por mês, a senha guardada e o ponto único de falha numa AZ.
- **Usuário só de leitura com senha no segredo** ([#37](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/37)): tira o `root` da aplicação, mas mantém o endpoint e uma senha de longa duração para rotacionar.
- **NAT Gateway:** ~US$ 32 por mês mais o tráfego, mais caro que o endpoint.
- **Lambda fora da VPC:** não alcança o RDS sem abrir o security group para a internet inteira.

## Consequências

- **Custo:** depois do rollout, o Interface Endpoint pode ser apagado: **~US$ 21,9 por mês a menos**. O segredo pode ficar só para a administração (US$ 0,40 por mês) ou ser apagado.
- **Segurança:** a aplicação não usa senha nem o `root` do banco. O token vale **15 minutos** e só é aceito por TLS.
- **Limites:** o RDS recomenda a autenticação IAM para até ~200 conexões novas por segundo. A extração abre uma conexão por invocação, muito abaixo disso.
- **Rede:** a Lambda continua na VPC, porque é assim que ela alcança o RDS. O Gateway Endpoint do S3 continua, e é gratuito.
- **Local:** o OLTP do Docker continua com senha; a autenticação IAM só existe no RDS.
- **Ligar a autenticação IAM no RDS não causa indisponibilidade:** a tabela de configurações do RDS diz, para *IAM DB authentication*, "Downtime doesn't occur during this change" ([Settings for DB instances](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ModifyInstance.Settings.html)). Com `--apply-immediately`, outras modificações pendentes também seriam aplicadas; em 10/12 não havia nenhuma (`PendingModifiedValues` vazio).

## Rollout (cada passo exige aprovação)

Todos os passos foram feitos em 10/12/2026 ([resultado](#resultado-do-rollout-10122026)). A ordem evita qualquer janela sem extração:

1. **Ligar o RDS** (está parado pela pausa diária):
   `aws rds start-db-instance --db-instance-identifier database-erp-postgres-rds-pipeline`
2. **Conferir que não há modificação pendente** e **ligar a autenticação IAM**, sem indisponibilidade:
   `aws rds describe-db-instances --db-instance-identifier database-erp-postgres-rds-pipeline --query "DBInstances[0].PendingModifiedValues"`
   `aws rds modify-db-instance --db-instance-identifier database-erp-postgres-rds-pipeline --enable-iam-database-authentication --apply-immediately`
   A senha do `root` continua funcionando: o RDS passa a aceitar senha **e** IAM. Registrar o passo na [ADR 0010](0010-protecoes-e-pausa-do-rds.md) não é preciso: esta ADR é o registro.
3. **Garantir o `etl_reader`** (idempotente; IP da máquina liberado com `scripts/rds_acesso_ip.py`):
   `uv run python scripts/apply_oltp.py --aws`
4. **Role de deploy:** nenhuma mudança na policy (ver Decisão).
5. **Deploy:** `uv run python scripts/pre_deploy.py`, depois `uv run python scripts/sam_deploy.py --skip-build` (esperado: só `Modify` em `LambdaExtract` e `LambdaExtractRole`, sem substituição) e, revisado, `--skip-build --execute`.
6. **Validar:** invocar a extração e conferir os 5 CSVs novos em `bronze/`:
   `aws lambda invoke --function-name lambda_extract_bronze --cli-binary-format raw-in-base64-out --payload '{}' out.json`
   `aws s3 ls s3://amnz-s3-datalake-ecommerce/bronze/ --recursive`
7. **Só depois da extração validada:** apagar o Interface Endpoint do Secrets Manager (criado no console, fora da stack) e decidir sobre o segredo:
   `aws ec2 delete-vpc-endpoints --vpc-endpoint-ids vpce-0d32afe90635258b5`
   O segredo fica para a administração (US$ 0,40 por mês), ou sai com `aws secretsmanager delete-secret`, que agenda a exclusão com janela de recuperação de 7 a 30 dias.
8. **Rollback:**
   - antes do passo 7: reverter o PR e rodar o deploy de novo. O segredo e o endpoint ainda existem, e a senha do `root` continua aceita;
   - depois do passo 7: recriar o Interface Endpoint (VPC padrão, 3 subnets, SG `default`, DNS privado ligado) antes de reverter o código;
   - a autenticação IAM pode continuar ligada: ela não atrapalha o login por senha.

## Resultado do rollout (10/12/2026)

### O que foi feito

| Passo | Resultado |
|---|---|
| 1. Ligar o RDS | `stopped` → `available` |
| 2. Ligar a autenticação IAM | `IAMDatabaseAuthenticationEnabled = true`, sem indisponibilidade e sem modificação pendente antes ou depois. O login por senha continuou valendo durante toda a troca |
| 3. Garantir o `etl_reader` | `apply_oltp.py --aws` sem erro. Conferido no banco: faz login, é membro de `rds_iam`, tem `USAGE` no schema e `SELECT` nas 5 tabelas |
| 5. Deploy | `pre_deploy.py` com 202 testes, `sam validate --lint` e `sam build`. Change set `deploy-20261210-195113`, só `Modify` e nenhuma substituição, executado: `UPDATE_COMPLETE` |
| 6. Validar | Extração com `statusCode 200`, log `usuario etl_reader, auth IAM` e os 5 CSVs em `bronze/` (49 clientes, 30 produtos, 500 pedidos, 1485 itens e 1384 pagamentos, os mesmos volumes de antes) |
| 7. Apagar o Interface Endpoint | `vpce-0d32afe90635258b5` apagado. Uma nova extração, já sem ele, terminou com sucesso, o que prova que nada mais dependia dele. O segredo ficou para a administração (US$ 0,40 por mês) |

**Diferença em relação ao previsto:** o change set também trouxe `Modify` em `LambdaSilver` e `LambdaGold`. As duas empacotam a pasta `src/` inteira, que passou a incluir o `__init__.py` e o `global-bundle.pem` da extração. Só o pacote mudou, não a lógica, e não houve substituição.

### Economia

| Item | Antes | Depois |
|---|---|---|
| Interface Endpoint do Secrets Manager (3 AZs × US$ 0,01 por hora) | ~US$ 21,9 por mês | **0** |
| Leitura do segredo a cada execução | US$ 0,000005 | 0 (o token é gerado localmente, sem chamada de API) |
| Infraestrutura ligada (RDS, endpoint, IPv4 e segredo) | **~US$ 43 por mês** | **~US$ 21 por mês** (−51%) |

- **A economia começou em 10/12/2026**, com o endpoint apagado. O Cost Explorer deve mostrar a queda no item VPC a partir de 11/12.
- **Impacto nos créditos:** a ~US$ 43 por mês, os créditos acabariam em cerca de 3,7 meses, antes da expiração do Free plan (03/06/2027). A ~US$ 21 por mês, eles cobrem o projeto até a expiração, com folga.
- **Por que o endpoint pesava tanto:** ele cobra por hora em cada AZ e não pausa, ao contrário do RDS, que é parado todo dia ([ADR 0010](0010-protecoes-e-pausa-do-rds.md)). Era o maior item da conta, mais caro que o próprio banco, e existia só para a Lambda ler uma senha.
- **Tempo de execução:** a primeira execução, a frio, levou 9,3 s, dos quais ~8 s na primeira conexão por IAM. A segunda levou 750 ms, com ~0,5 s de conexão. Na Lambda, isso continua no nível gratuito.

### Segurança: o que foi mantido e o que melhorou

Conferido na AWS e no banco depois do deploy.

| Controle | Antes | Depois |
|---|---|---|
| Credencial da Lambda no banco | Senha do `root` (usuário mestre), de longa duração, guardada no segredo | Token IAM de **15 minutos**, gerado a cada execução e nunca guardado |
| Usuário no banco | `root`: administrador, cria usuários e escreve em tudo | `etl_reader`: sem `INSERT`, `UPDATE`, `DELETE` ou `TRUNCATE`, sem `CREATE` no schema, sem superusuário e sem criar papéis ou bancos |
| Permissão IAM da role | `secretsmanager:GetSecretValue` no segredo | `rds-db:connect` **só** em `dbuser:db-V67FK3BG3PC3NZYIXG5Q5B4TAQ/etl_reader`: só esse usuário, só esta instância. A role não lê mais o segredo |
| Criptografia em trânsito | `sslmode` padrão do libpq (`prefer`): usa TLS se o servidor oferecer, sem conferir o certificado | TLS obrigatório (o RDS só aceita token por TLS) com `sslmode=verify-full`, que confere a CA e o nome do host |
| Rede | Lambda na VPC; RDS com allowlist de IP e SG `default` | **Igual**: a Lambda continua na VPC, o RDS continua com a allowlist, e o S3 continua pelo Gateway Endpoint |
| Escrita no data lake | Só `s3:PutObject` em `bronze/*` | **Igual** |
| Rotação | A senha do `root` precisaria ser rotacionada à mão | Nada para rotacionar: o token expira sozinho e depende das credenciais temporárias da role |

- **O que continua igual de propósito:** a senha do `root` continua válida para a administração, e o segredo continua existindo. Com o endpoint apagado, o rollback exige recriá-lo antes de reverter o código (passo 8).
- **Risco residual:** quem puder assumir a role da extração consegue entrar como `etl_reader`, mas só para ler. Antes, com a mesma role, entrava-se como administrador.
