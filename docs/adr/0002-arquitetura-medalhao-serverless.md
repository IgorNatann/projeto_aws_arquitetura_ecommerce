# ADR 0002: Arquitetura medalhão serverless na AWS

- **Status:** Aceita
- **Data:** 2026-12-04

## Contexto

É preciso uma plataforma de dados de e-commerce com baixo custo, que escale a zero e demonstre os conceitos de ingestão, qualidade, modelagem e consumo. O desenho está em `img/data_plataform_architecture.png`.

## Decisão

Pipeline em camadas na região **us-east-2 (Ohio)**:

`RDS PostgreSQL -> Lambda Extractor -> S3 Bronze -> Lambda Silver (Data Quality) -> S3 Silver -> Lambda Gold (modelo OLAP) -> S3 Gold -> Athena`

- **Orquestração:** AWS Step Functions envolve todo o fluxo.
- **Governança:** IAM e Glue Data Catalog.
- **Observabilidade:** CloudWatch e SNS.
- **Formato:** Parquet nas camadas Silver e Gold.
- **Gold:** star schema (fatos de pedidos, itens e pagamentos; dimensões de cliente, produto e tempo).

Adições mínimas ao diagrama: EventBridge Scheduler como gatilho do Step Functions.

## Alternativas consideradas

- **Glue (PySpark) em vez de Lambda:** mais escalável, porém mais caro e desnecessário para o volume atual (ver [volumetria do OLTP](../oltp-volumetria.md): ~3,4 mil registros).
- **Redshift Serverless como warehouse:** custo bem maior e menos portável.
- **Streaming (Kinesis/MSK):** fora do escopo do diagrama; aumentaria custo e complexidade.

## Consequências

- Lambda tem limite de 15 minutos e de memória; o volume pequeno cabe com folga, e a extração incremental por watermark mantém a execução previsível se o volume crescer.
- Para alcançar o RDS, as Lambdas precisam estar na VPC. Isso exige S3 Gateway Endpoint (gratuito) e uma decisão sobre acesso às credenciais, sem NAT Gateway (caro). **Em aberto**, a decidir na Fase 1.
- Se o volume crescer muito, a camada de transformação pode migrar para Glue sem mudar os contratos entre as camadas.
- Os dados "sujos" do OLTP são propositais e serão tratados na Silver (ver `sql/oltp/README.md`).
