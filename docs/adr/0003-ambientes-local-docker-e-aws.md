# ADR 0003: Ambientes separados, local (Docker) e AWS

- **Status:** Aceita
- **Data:** 2026-12-04

## Contexto

O banco de origem fica no RDS, que cobra por hora. Desenvolver e testar os scripts e o pipeline direto na AWS aumentaria custo e risco, e impediria que o CI validasse a origem sem credenciais.

## Decisão

Manter dois ambientes explícitos para o OLTP:

| | Local | AWS |
|---|---|---|
| Banco | PostgreSQL 16 em container (`compose.yaml`) | RDS PostgreSQL |
| Carga | Automática na primeira subida (`docker-entrypoint-initdb.d`) | `scripts/apply_oltp.py` |
| Configuração | `.env.local` (de `.env.local.example`) | `.env` (de `.env.example`) |
| Credenciais | Descartáveis | Reais, nunca versionadas |

Regras que sustentam a separação:

- O mesmo `sql/oltp/` alimenta os dois ambientes, e a versão do PostgreSQL do container acompanha a do RDS.
- O `compose.yaml` usa só variáveis `OLTP_*`, para nunca absorver credenciais do `.env` da AWS (o Compose lê esse arquivo automaticamente).
- O runner usa **apenas** o arquivo passado em `--env-file` e imprime o destino antes de executar, ignorando `PG*` do shell.
- O CI sobe a imagem e valida a carga (smoke test), sem tocar na AWS.

## Alternativas consideradas

- **Testar só no RDS:** custo e risco maiores, e sem validação no CI.
- **Postgres instalado na máquina:** não é reproduzível nem portátil entre desenvolvedores e CI.

## Consequências

- Novos componentes devem nascer com um equivalente local sempre que possível (por exemplo, LocalStack para S3 e Lambda), avaliado fase a fase.
- Há dois arquivos de ambiente para manter em sincronia com os exemplos.
- A carga local é gratuita e descartável (`docker compose down -v`), o que permite repetir a validação do zero.
