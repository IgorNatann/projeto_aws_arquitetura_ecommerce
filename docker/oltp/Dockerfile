# Imagem do OLTP local: PostgreSQL com o schema e a carga do e-commerce embutidos.
# Os .sql em /docker-entrypoint-initdb.d rodam em ordem alfabetica na primeira
# inicializacao do volume de dados, com ON_ERROR_STOP (falha = container nao sobe).
# Mantenha PG_VERSION igual a versao do RDS.
ARG PG_VERSION=18
FROM postgres:${PG_VERSION}-alpine

COPY sql/oltp/*.sql /docker-entrypoint-initdb.d/
