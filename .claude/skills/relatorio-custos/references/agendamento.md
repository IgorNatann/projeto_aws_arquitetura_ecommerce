# Agendar o relatório diário de custos

O relatório precisa das credenciais do `aws login` (usuário IAM `engenheiro-dados-igor`, [ADR 0006](../../../../docs/adr/0006-conta-free-plan-e-acesso-iam.md)), que só existem na máquina do usuário. Por isso o agendamento é feito no **Agendador de Tarefas do Windows**, com o usuário logado. Quem registra a tarefa é o usuário: a skill só mostra os comandos.

## Pré-requisitos

- AWS CLI 2.32 ou mais recente, `uv` no PATH e o repositório clonado (nos exemplos, `F:\github\projeto_aws_arquitetura_ecommerce`).
- Sessão válida do `aws login`. Ela dura até 12 h, então uma tarefa às 7 h da manhã falha se o login foi feito na véspera. Agende para um horário em que o usuário costuma estar logado (por exemplo, 18 h) ou rode a tarefa à mão depois do `aws login`.
- Na sessão da tarefa, o perfil e a região padrão são os mesmos do terminal do usuário. Se ele usa um perfil nomeado, acrescente `--profile <perfil>` ao script.

## Variante A: só o script (determinístico, sem LLM)

Gera o relatório e o snapshot. Os destaques ficam em branco e podem ser escritos depois com `/relatorio-custos`.

O wrapper fica fora do repositório, em `%LOCALAPPDATA%\ecom-dp`. Ele confere a sessão antes de qualquer chamada paga:

```powershell
$dir = "$env:LOCALAPPDATA\ecom-dp"
New-Item -ItemType Directory -Force $dir | Out-Null
@'
$repo = "F:\github\projeto_aws_arquitetura_ecommerce"
$log  = "$env:LOCALAPPDATA\ecom-dp\relatorio-custos.log"
Set-Location $repo
aws sts get-caller-identity *> $null
if ($LASTEXITCODE -ne 0) {
    "$(Get-Date -Format s) sessao do aws login expirada; nada coletado" | Add-Content $log
    exit 0
}
uv run python scripts/relatorio_custos.py *>> $log
'@ | Set-Content -Encoding utf8 "$dir\relatorio-custos.ps1"

$acao    = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$dir\relatorio-custos.ps1`""
$gatilho = New-ScheduledTaskTrigger -Daily -At 18:00
Register-ScheduledTask -TaskName "ecom-dp-relatorio-custos" -Action $acao -Trigger $gatilho -Description "Relatorio diario de custos AWS (3 chamadas do Cost Explorer = US$ 0,03)"
```

A tarefa roda com o usuário logado (padrão do `Register-ScheduledTask` sem `-User`), que é quem tem o cache do `aws login`. Para uma execução de custo zero, troque a última linha do wrapper por `uv run python scripts/relatorio_custos.py --sem-ce *>> $log`.

## Variante B: Claude Code headless (script mais destaques)

Roda a skill sem interação. Em modo `-p` não há como aprovar permissões, então elas são liberadas na linha de comando e limitadas ao necessário:

```powershell
claude -p "/relatorio-custos" --allowedTools "Bash(aws sts get-caller-identity:*)" "Bash(uv run python scripts/relatorio_custos.py:*)" "Read" "Edit"
```

Use esse comando no lugar da linha `uv run ...` do wrapper da variante A, mantendo a checagem do `aws sts`. Além das 3 chamadas do Cost Explorer, cada execução consome tokens do Claude. As consultas extras de investigação ficam de fora porque não estão liberadas. Se o usuário quiser que o agente investigue sozinho, ele libera também `"Bash(aws cloudwatch get-metric-statistics:*)"` e `"Bash(aws rds describe-events:*)"`, que são gratuitas.

## Conferir, rodar à mão e remover

```powershell
Get-ScheduledTask -TaskName "ecom-dp-relatorio-custos" | Get-ScheduledTaskInfo   # última execução e resultado
Start-ScheduledTask -TaskName "ecom-dp-relatorio-custos"                         # roda agora
Get-Content "$env:LOCALAPPDATA\ecom-dp\relatorio-custos.log" -Tail 20
Unregister-ScheduledTask -TaskName "ecom-dp-relatorio-custos" -Confirm:$false     # remove
```

## O que não funciona

- **`/schedule` (agente na nuvem):** não tem credenciais da AWS. Dar a ele uma access key contraria a [ADR 0006](../../../../docs/adr/0006-conta-free-plan-e-acesso-iam.md).
- **`/loop`:** só repete enquanto a sessão do Claude Code estiver aberta.
- **Lambda agendada na própria conta:** possível no Free plan, mas cada execução chamaria o Cost Explorer com a role da Lambda e criaria infraestrutura nova na stack SAM. Isso é uma decisão de arquitetura, e não algo que esta skill faz.
