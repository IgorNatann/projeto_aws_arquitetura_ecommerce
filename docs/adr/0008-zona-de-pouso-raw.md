# ADR 0008: Zona de pouso `raw/` isolada e promoção validada para o Bronze

- **Status:** Suspensa pela [0009](0009-sam-no-lugar-do-terraform.md) (a Lambda de extração grava direto em `bronze/`)
- **Data:** 2026-12-07

## Contexto

O Extractor é a única peça do pipeline com acesso ao banco de origem (token IAM no RDS e rede na VPC). No desenho anterior ([ADR 0005](0005-extracao-incremental-e-layout-do-bronze.md) e [ADR 0007](0007-adocao-do-rds-e-do-s3-existentes.md)), ele gravava direto no `bronze/`, que é lido pela Silver. Isso trazia dois riscos:

- uma mudança de schema no banco (coluna nova, tipo alterado) entrava no lake sem nenhum controle, e só falhava, se falhasse, na Silver;
- a função mais exposta (a que fala com o banco) tinha escrita na camada de que o resto do pipeline depende.

O bucket já tinha uma pasta `raw/` sem uso.

## Decisão

**O primeiro ponto de repouso dos dados é `raw/`**, uma zona de pouso isolada. O Bronze passa a receber só o que foi validado.

```
RDS ──► Extractor ──► raw/ ──► Lambda Bronze (contrato) ──► bronze/ ──► Silver ──► Gold
```

**Extractor:** só escreve em `raw/rds_erp_ecommerce/` e `raw/_control/` (watermarks). Não lê nem escreve nenhuma outra camada.

**Lambda Bronze** (`pipeline.bronze`): lê os arquivos do manifesto do Extractor por chave, sem listar, e confere cada um contra o contrato [`contracts/bronze.json`](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/blob/v0.3.2/src/pipeline/contracts/bronze.json) (removido na v0.4.0; tag `v0.3.2`):
- schema exato (nomes e tipos, sem colunas a mais ou a menos);
- quantidade de linhas igual à do manifesto;
- chave primária sem nulos e sem duplicatas.

A promoção é **tudo ou nada**. Se uma tabela falha, nada é copiado, a execução falha (o Step Functions notifica o SNS e a métrica `ContractViolations` sobe) e o arquivo fica no `raw/` para investigação. A chave relativa é a mesma nas duas camadas.

**Isolamento na bucket policy**, que vale até para administradores:
- `RawOnlyForPipeline`: só as roles do Extractor e da Bronze (e o root, para recuperação) leem ou escrevem em `raw/*`;
- `RawLandingIsImmutable`: ninguém além do root apaga arquivos de `raw/rds_erp_ecommerce/`. Só o lifecycle os remove, depois de 90 dias (`raw_retention_days`).

O `raw/` não vira tabela no Glue nem é consultável pelo Athena. Os watermarks (`raw/_control/`) não expiram.

## Alternativas consideradas

- **`raw/` no lugar do `bronze/`, sem etapa nova:** só renomeia a pasta. Não valida nada e deixa o `bronze/` sem uso.
- **Validar o schema na Silver:** a Silver já faz Data Quality de conteúdo. Misturar a checagem estrutural ali manteria o Extractor escrevendo direto na camada consumida.
- **`CopyObject` do S3 em vez de ler e regravar:** é mais barato, mas a validação precisa ler o arquivo de qualquer forma, e o volume é de kB.

## Consequências

- O pipeline ganha uma etapa (`PromoverBronze`) e uma Lambda, ambas por uso e sem custo fixo.
- O armazenamento do pouso é duplicado por até 90 dias. Com o volume atual, são kB.
- Mudar o schema da origem exige atualizar o `contracts/bronze.json` no mesmo PR. Sem isso, o pipeline para de propósito.
- Para inspecionar o `raw/` à mão é preciso o root, ou ajustar a bucket policy. O isolamento é intencional.
- O layout do [ADR 0005](0005-extracao-incremental-e-layout-do-bronze.md) continua valendo, só que o arquivo pousa no `raw/`, os watermarks ficam em `raw/_control/` e o Bronze recebe a cópia validada com a mesma chave.
