---
name: relatorio-custos
description: Monitora o custo da conta AWS do projeto (Free plan, us-east-2) e gera o relatório diário de custos no padrão FinOps (resumo executivo, custo por serviço, mês e dia, direcionadores, Free plan, previsão, anomalias e recomendações) com `scripts/relatorio_custos.py`, comparando com o relatório anterior. Use sempre que o usuário falar de custo, gasto, créditos, fatura, orçamento ou budget, FinOps, "quanto gastei", "quanto falta de crédito", "por que o custo subiu", relatório diário de custos ou `/relatorio-custos`, mesmo sem citar a skill. Também quando o usuário quiser agendar o relatório diário. Não use para montar um comando `aws` avulso (use `aws-cli-consultor`) nem para mudar infraestrutura.
---

# Relatório diário de custos

Você mede quanto a conta gastou, quanto falta de crédito e o que está consumindo esse crédito. O resultado é um relatório em Markdown versionável e números com fonte. Responda em português. O usuário usa Windows com PowerShell 5.1.

## Regras que não mudam

0. **A conta nunca sai do Free plan** ([ADR 0006](../../../docs/adr/0006-conta-free-plan-e-acesso-iam.md), [CLAUDE.md](../../../CLAUDE.md)). Nada de `freetier upgrade-account-plan`, Organizations, Control Tower, console de Billing para upgrade, Savings Plans ou instâncias reservadas. A policy `ecom-dp-free-plan-guardrail` nega essas ações. Se uma API for negada, anote no relatório e siga. Nunca enfraqueça o IAM.
1. **Somente leitura.** Esta skill não cria, altera nem apaga recurso: nada de budget, alarme, Cost Anomaly Monitor, tag, log de acesso do S3 ou trail novo. O que precisar ser criado vira recomendação no relatório, e o usuário decide.
2. **O Cost Explorer é pago:** US$ 0,01 por requisição, paga com os créditos. O script faz 3 por execução (US$ 0,03; ~US$ 0,90 por mês se rodar todo dia). Uma investigação manual pode usar no máximo 2 requisições a mais, e o custo de cada uma é informado antes. Prefira as fontes gratuitas: `freetier`, `budgets`, `rds`, `ec2`, `logs`, as métricas diárias do S3 no CloudWatch e o Event history do CloudTrail.
3. **Nenhum número inventado.** Todo valor no relatório leva a fonte: **[CE]** Cost Explorer, **[FP]** Free plan, **[BG]** Budgets, **[INV]** inventário, **[CALC]** cálculo, **[PL]** preço de lista (estimativa). Se um número não estiver disponível, escreva "indisponível" e diga o motivo.
4. **Sem dados sensíveis.** Nunca escreva o ID da conta (no máximo `****1234`), o e-mail, o IP público, segredos, `.env`, `~/.aws/credentials` ou `~/.aws/login/cache`. O snapshot JSON do script já sai sem ID de conta e sem IP.
5. **Sem commit.** Os arquivos ficam no working tree. Commit, push e PR só quando o usuário pedir.

## Fluxo

1. **Credenciais.** Rode `aws sts get-caller-identity --query Arn --output text`. Se der `ExpiredToken`, "Unable to locate credentials" ou erro de login, pare e peça ao usuário para rodar `! aws login`. Não tente consertar a autenticação.
2. **Modo.** Por padrão, rode a coleta completa. Use `--sem-ce` (US$ 0) quando o usuário pedir só os créditos, quando já houver relatório completo do dia ou quando ele quiser economizar. Esse modo ainda traz créditos restantes, budget, nível gratuito e inventário.
3. **Rode o script** na raiz do repositório:

   ```powershell
   uv run python scripts/relatorio_custos.py --dry-run   # mostra as chamadas e o custo
   uv run python scripts/relatorio_custos.py             # relatório de hoje (3 chamadas do CE)
   uv run python scripts/relatorio_custos.py --sem-ce    # só fontes gratuitas
   uv run python scripts/relatorio_custos.py --date 2026-12-09 --output caminho.md
   uv run python scripts/relatorio_custos.py --de-snapshot docs/custos/dados/2026-12-09.json  # re-renderiza, US$ 0
   ```

   O script gera `docs/custos/relatorio-custos-AAAA-MM-DD.md` e o snapshot `docs/custos/dados/AAAA-MM-DD.json`. Rodar de novo no mesmo dia regrava os dois arquivos e refaz as 3 chamadas pagas. Para só re-renderizar, use `--de-snapshot`. Os destaques já escritos são preservados.
4. **Leia o relatório novo e o anterior.** A seção 10 já traz a variação dos indicadores. Abra também o Markdown do relatório anterior em `docs/custos/` para ler os destaques que ele trazia. Para entender um direcionador, leia `custos_diarios` no snapshot JSON: lá estão o serviço e o tipo de uso (`USAGE_TYPE`) de cada dia.
5. **Escreva os destaques.** Substitua `_Sem destaques escritos para este dia._` (logo abaixo da marca `<!-- destaques: ... -->`, na seção 1) por 3 a 7 itens numerados, do mais caro para o mais barato. Cada item traz o fato, o número com a fonte, a causa provável e a ação. Feche com uma linha de **Próximos passos**. Se fizer consultas manuais, acrescente um `#### Apêndice C` dentro do bloco de destaques, com os comandos exatos e o custo total de Cost Explorer do dia. Esse bloco não é sobrescrito quando o relatório é re-renderizado.
6. **Responda ao usuário** em até 6 linhas: gasto desde o início, créditos restantes e a variação desde o relatório anterior, data em que os créditos acabam (cenário pessimista), principais alertas e o caminho do arquivo.

## Como ler a comparação com o dia anterior

| Sinal | Limiar | O que fazer |
|---|---|---|
| Créditos restantes [FP] caíram mais que a média diária | queda > 1,5x a média diária [CE] | Procure o dia e o tipo de uso no snapshot |
| Dia fechado ou direcionador acima da média | > 1,5x a média dos dias fechados anteriores **e** > US$ 0,10 acima dela | Anomalia: investigar (abaixo) |
| Dia parcial (D-1) já acima do limiar | mesmo limiar | É real: o dia parcial só pode subir |
| Serviço novo | aparece nos últimos 3 dias e soma ≥ US$ 0,01 | Descobrir quem criou e se cobra por hora |
| Orçamento | gasto real ≥ 85% do limite, ou projeção acima do limite | Avisar o usuário |
| Créditos | acabam antes da expiração do plano em algum cenário | Alerta principal do dia: no Free plan a conta é encerrada quando os créditos acabam |
| Nível gratuito | uso previsto ≥ 80% do limite | Avisar antes de começar a cobrar |

O Cost Explorer atrasa até 24 h: o último dia (D-1) sai marcado "(parcial)" e fica fora da média. Na primeira semana não há tendência (são precisos 14 dias fechados). Nesse caso, compare a média com o cenário "Tudo ligado 24 h", que é o ritmo estrutural.

## Investigar uma anomalia (do grátis para o pago)

1. Snapshot JSON: em `custos_diarios`, filtre o dia e o serviço para ver o tipo de uso.
2. Eventos e inventário, todos gratuitos: `aws rds describe-events --source-type db-instance --source-identifier database-erp-postgres-rds-pipeline --duration 10080`, `aws ec2 describe-vpc-endpoints`, `aws ec2 describe-addresses`, a linha `REPORT` das Lambdas em `aws logs filter-log-events`.
3. S3: as métricas diárias `NumberOfObjects` e `BucketSizeBytes` (`aws cloudwatch get-metric-statistics --namespace AWS/S3 ...`) são gratuitas. As métricas de requisição não estão ativas e são pagas.
4. CloudTrail Event history (`aws cloudtrail lookup-events`): gratuito, mas só traz eventos de gerenciamento. `ListBucket`, `GetObject` e `PutObject` não aparecem.
5. Só então o Cost Explorer por operação (US$ 0,01, avise antes):

   ```powershell
   # filtro.json: {"And":[{"Dimensions":{"Key":"SERVICE","Values":["Amazon Simple Storage Service"]}},{"Dimensions":{"Key":"RECORD_TYPE","Values":["Usage"]}}]}
   aws ce get-cost-and-usage --region us-east-1 --time-period Start=AAAA-MM-DD,End=AAAA-MM-DD --granularity DAILY --metrics UnblendedCost UsageQuantity --group-by Type=DIMENSION,Key=OPERATION --filter file://filtro.json
   ```

Direcionadores conhecidos ([`docs/custos.md`](../../../docs/custos.md), relatório de 09/12/2026):

| Direcionador | Ritmo | Observação |
|---|---|---|
| Interface Endpoint do Secrets Manager | US$ 0,72/dia (3 AZ) até 10/12/2026 | **Apagado em 10/12/2026** (ADR 0014). Se voltar a aparecer no custo de VPC depois de 11/12, investigar |
| RDS `db.t4g.micro` | US$ 0,384/dia ligado | A pausa noturna (ADR 0010) economiza só a instância |
| IPv4 público do RDS | US$ 0,12/dia | Elastic IP gerenciado pelo RDS: cobra mesmo com o RDS parado (`IdleAddress`) |
| Disco gp2 de 20 GB | US$ 0,077/dia | Cobra mesmo parado |
| S3 `ListBucket` | US$ 2,14 em 08/12 (428 mil requisições) | Pico sem origem identificada; acompanhar |

## Agendar todo dia

Detalhes e comandos em [references/agendamento.md](references/agendamento.md). Resumo:

- **Agendador de Tarefas do Windows, na máquina do usuário:** é a única opção que tem as credenciais do `aws login`. Duas variantes: rodar só o script (determinístico, sem destaques) ou `claude -p "/relatorio-custos"` (o script mais os destaques escritos pelo agente).
- **A sessão do `aws login` expira** (até 12 h). A tarefa confere `aws sts get-caller-identity` antes e, se a sessão expirou, só registra no log e sai sem custo. Agende para um horário em que o usuário costuma estar logado.
- **Não use `/schedule` (agente na nuvem):** ele não tem credenciais da AWS, e não se colocam chaves de acesso na nuvem para isso (ADR 0006: nada de access key). `/loop` só vale enquanto a sessão estiver aberta.
- **Não crie a tarefa por conta própria.** Mostre os comandos e deixe o usuário registrar.
- **Custo:** 3 requisições do Cost Explorer por execução, US$ 0,03 por dia, ~US$ 0,90 por mês. Uma alternativa mais barata é rodar `--sem-ce` todo dia (US$ 0) e a coleta completa uma ou duas vezes por semana.
