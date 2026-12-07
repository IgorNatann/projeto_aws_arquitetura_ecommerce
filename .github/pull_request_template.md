## O que muda e por quê

<!-- Contexto da mudança em 2 ou 3 linhas. -->

## Fase do roadmap

<!-- Ex.: Fase 1 - Fonte -->

## Checklist

- [ ] `pre-commit run --all-files` passa
- [ ] Testes adicionados ou atualizados (quando aplicável)
- [ ] Sem credenciais ou segredos no diff
- [ ] Tabela de andamento do README atualizada (roadmap e "Andamento atual")
- [ ] Docs atualizados (quando aplicável)
- [ ] Impacto de custo AWS considerado (quando aplicável)
- [ ] Nada fora do Free plan nem ação que converta a conta para paga ([CLAUDE.md](../CLAUDE.md))
- [ ] `terraform plan` sem `destroy` nem `must be replaced` no RDS e no bucket adotados (quando mexer em `infra/`)
- [ ] Commits organizados para o merge por rebase; tag da versão definida (`feat` → minor, demais → patch)
