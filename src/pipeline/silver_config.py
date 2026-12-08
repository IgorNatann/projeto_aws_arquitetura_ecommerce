"""Configuracao da camada Silver: toda a diferenca entre tabelas vive aqui (ADR 0011).

O motor (``pipeline.silver``) nao conhece nenhuma tabela pelo nome. Regra nova =
chave nova no config de uma tabela. Todas as chaves, exceto ``rename_cols``, usam
os nomes Silver (pos-renomeacao), que sao os do contrato ``contracts/silver.json``.

Chaves de cada tabela:

- ``output_name``: nome de negocio (prefixo S3, arquivo e tabela no Glue).
- ``rename_cols``: {nome_erp: nome_silver}, aplicado antes de qualquer regra.
- ``pk_cols``: chave da deduplicacao (vence o arquivo do Bronze mais recente).
- ``log_dedup``: registrar no log as duplicatas descartadas.
- ``mode``: ``snapshot`` (o arquivo novo substitui a tabela) ou ``upsert`` (pela chave).
- ``partition_date``: coluna de data que define ``year=``/``month=`` (omitida = sem particao).
- ``date_cols``: {coluna: {"slash_order": "MDY"|"DMY", "ambiguous_flag": coluna_flag}}.
- ``value_mappings``: {coluna: {"map": {...}, "allowed": [...]}}; o valor e normalizado
  (maiusculas, sem acento, separadores -> "_") antes do mapa.
- ``canonical_values``: {coluna: {"by": coluna_codigo}}: grafia mais frequente por codigo.
- ``types``: tipos finais vindos do contrato (int, decimal, boolean); falha -> nulo + log.
- ``format_validations``: anulam o campo e mantem a linha. Tipos: ``email``,
  ``cpf_cnpj`` (com ``type_col``) e ``non_negative``.
- ``drop_null_fk`` e ``validity_filters``: removem a linha (motivo no comentario).
- ``row_flags``: flags da propria linha.
- ``cross_table_flags``: flags contra outra tabela Silver (nunca removem linha).

Condicoes sao estruturadas, sem ``eval``: ``{"col", "op", "val"}``, ``{"col", "op",
"other_col"}`` ou ``{"all": [condicoes]}``. Operadores: ==, !=, >, >=, <, <=, in.
"""

from __future__ import annotations

from pipeline import cleaning

UFS = [
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA",
    "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
]  # fmt: skip
FORMAS_PAGAMENTO = sorted(set(cleaning.FORMAS_PAGAMENTO.values()))
ATIVO = {"map": {"1": True, "0": False}, "allowed": [True, False]}
FORMA_PAGAMENTO = {"map": dict(cleaning.FORMAS_PAGAMENTO), "allowed": FORMAS_PAGAMENTO}
BOLETO_PARCELADO = "BOLETO"

# Ordem de processamento: as flags entre tabelas leem a Silver das anteriores.
TABLE_CONFIG: dict[str, dict] = {
    "erp_hp_clie": {
        "output_name": "clientes",
        "rename_cols": {
            "cod_clie": "id_cliente",
            "nm_clie": "nome",
            "ds_email": "email",
            "nr_cpfcnpj": "documento",
            "tp_pessoa": "tipo_pessoa",
            "dt_cad": "data_cadastro",
            "cd_uf": "uf",
            "nm_cidade": "cidade",
            "st_ativo": "ativo",
        },
        "pk_cols": ["id_cliente"],
        "log_dedup": False,
        "mode": "snapshot",
        # Cadastros: barra ambigua lida como DD/MM (docs/data-quality.md, EDA-002).
        "date_cols": {"data_cadastro": {"slash_order": "DMY"}},
        "value_mappings": {
            "tipo_pessoa": {"map": dict(cleaning.TIPOS_PESSOA), "allowed": ["PF", "PJ"]},
            "uf": {"map": {}, "allowed": UFS},
            "ativo": ATIVO,
        },
        "types": {"id_cliente": "int"},
        "format_validations": [
            {"col": "email", "type": "email"},
            # Formato invalido (tamanho incoerente com tipo_pessoa) anula o campo. O digito
            # verificador so vira flag: os documentos do OLTP sao sinteticos (EDA-011).
            {
                "col": "documento",
                "type": "cpf_cnpj",
                "type_col": "tipo_pessoa",
                "check_digit_flag": "documento_dv_invalido",
            },
        ],
    },
    "erp_it_prod": {
        "output_name": "produtos",
        "rename_cols": {
            "cod_prod": "id_produto",
            "ds_prod": "descricao",
            "cd_categ": "codigo_categoria",
            "ds_categ": "categoria",
            "vl_preco": "preco",
            "vl_custo": "custo",
            "qt_estq": "estoque",
            "cd_sku": "sku",
            "dt_cad": "data_cadastro",
            "st_ativo": "ativo",
        },
        "pk_cols": ["id_produto"],
        "log_dedup": False,
        "mode": "snapshot",
        "date_cols": {"data_cadastro": {"slash_order": "DMY"}},
        "value_mappings": {"ativo": ATIVO},
        # 15 grafias para 7 categorias: vale a mais frequente do codigo (EDA-009).
        "canonical_values": {"categoria": {"by": "codigo_categoria"}},
        "types": {
            "id_produto": "int",
            "preco": "decimal(12,2)",
            "custo": "decimal(12,2)",
            "estoque": "int",
        },
        "format_validations": [
            {"col": "preco", "type": "non_negative"},
            {"col": "custo", "type": "non_negative"},
        ],
    },
    "erp_fn_pgto": {
        "output_name": "pagamentos",
        "rename_cols": {
            "id_pgto": "id_pagamento",
            "nr_ov": "id_pedido",
            "cd_pgto": "forma_pagamento",
            "vl_pgto": "valor",
            "dt_pgto": "data_pagamento",
            "cd_status_pgto": "status",
            "cd_nsu": "nsu",
            "nr_parcela": "parcela",
        },
        "pk_cols": ["id_pagamento"],
        "log_dedup": False,
        "mode": "upsert",
        # Pagamento recusado ou pendente nao tem data (EDA-016): vai para year=0/month=00.
        "partition_date": "data_pagamento",
        # Pedidos e pagamentos: barra ambigua lida como MM/DD (EDA-002).
        "date_cols": {"data_pagamento": {"slash_order": "MDY", "ambiguous_flag": "data_ambigua"}},
        "value_mappings": {
            "forma_pagamento": FORMA_PAGAMENTO,  # 11 grafias para 4 formas (EDA-003)
            "status": {"map": {}, "allowed": ["APROVADO", "RECUSADO", "PENDENTE", "ESTORNADO"]},
        },
        "types": {
            "id_pagamento": "int",
            "id_pedido": "int",
            "valor": "decimal(12,2)",
            "parcela": "int",
        },
        "format_validations": [{"col": "valor", "type": "non_negative"}],
        "row_flags": [
            {  # Boleto nao parcela (EDA-006)
                "flag_col": "parcela_em_boleto",
                "condition": {
                    "all": [
                        {"col": "forma_pagamento", "op": "==", "val": BOLETO_PARCELADO},
                        {"col": "parcela", "op": ">", "val": 1},
                    ]
                },
            },
        ],
    },
    "erp_ov_cabe": {
        "output_name": "pedidos",
        "rename_cols": {
            "nr_ov": "id_pedido",
            "cod_clie": "id_cliente",
            "dt_ov": "data_pedido",
            "vl_tot": "valor_total",
            "vl_desc": "valor_desconto",
            "vl_frete": "valor_frete",
            "cd_status": "status",
            "cd_canal": "canal",
            "cd_pgto": "forma_pagamento",
            "dt_pgto": "data_pagamento",
            "nr_parcelas": "parcelas",
        },
        "pk_cols": ["id_pedido"],
        "log_dedup": False,
        "mode": "upsert",
        "partition_date": "data_pedido",
        "date_cols": {
            "data_pedido": {"slash_order": "MDY", "ambiguous_flag": "data_ambigua"},
            "data_pagamento": {"slash_order": "MDY"},
        },
        "value_mappings": {
            "status": {"map": {}, "allowed": ["PAGO", "CANCELADO", "PENDENTE", "DEVOLVIDO"]},
            # APP_MOBIL e grafia truncada de APP_MOBILE (EDA-003)
            "canal": {
                "map": {"APP_MOBIL": "APP_MOBILE"},
                "allowed": ["WEBSITE", "APP_MOBILE"],
            },
            "forma_pagamento": FORMA_PAGAMENTO,
        },
        "types": {
            "id_pedido": "int",
            "id_cliente": "int",
            "valor_total": "decimal(12,2)",
            "valor_desconto": "decimal(12,2)",
            "valor_frete": "decimal(12,2)",
            "parcelas": "int",
        },
        "format_validations": [
            {"col": "valor_total", "type": "non_negative"},
            {"col": "valor_desconto", "type": "non_negative"},
            {"col": "valor_frete", "type": "non_negative"},
        ],
        "row_flags": [
            {  # Pedido 299: desconto maior que o total (EDA-007)
                "flag_col": "desconto_maior_que_total",
                "condition": {"col": "valor_desconto", "op": ">", "other_col": "valor_total"},
            },
            {  # Boleto nao parcela (EDA-006)
                "flag_col": "parcelas_em_boleto",
                "condition": {
                    "all": [
                        {"col": "forma_pagamento", "op": "==", "val": BOLETO_PARCELADO},
                        {"col": "parcelas", "op": ">", "val": 1},
                    ]
                },
            },
        ],
        "cross_table_flags": [
            {  # 11 pedidos sem pagamento; a Gold cruza com o status (EDA-001, EDA-012)
                "flag_col": "sem_pagamento",
                "ref_table": "pagamentos",
                "self_key": "id_pedido",
                "ref_key": "id_pedido",
                "when": "missing",
            },
            {
                "flag_col": "cliente_inexistente",
                "ref_table": "clientes",
                "self_key": "id_cliente",
                "ref_key": "id_cliente",
                "when": "missing",
            },
            {  # 194 pedidos anteriores ao cadastro do cliente (EDA-005)
                "flag_col": "pedido_antes_do_cadastro",
                "ref_table": "clientes",
                "self_key": "id_cliente",
                "ref_key": "id_cliente",
                "when": "compare",
                "condition": {"col": "data_pedido", "op": "<", "ref_col": "data_cadastro"},
            },
        ],
    },
    "erp_ov_item": {
        "output_name": "itens_pedido",
        "rename_cols": {
            "nr_ov": "id_pedido",
            "cod_prod": "id_produto",
            "qt_item": "quantidade",
            "vl_unit": "valor_unitario",
            "vl_tot_item": "valor_total",
            "vl_desc_item": "valor_desconto",
            "nr_seq": "sequencia",
        },
        "pk_cols": ["id_item"],
        "log_dedup": False,
        "mode": "upsert",
        "types": {
            "id_item": "int",
            "id_pedido": "int",
            "id_produto": "int",
            "quantidade": "int",
            "valor_unitario": "decimal(12,2)",
            "valor_total": "decimal(12,2)",
            "valor_desconto": "decimal(12,2)",
            "sequencia": "int",
        },
        # Item sem produto, com quantidade e valor zero, nao representa venda nem
        # receita: nao ha o que agregar na Gold (EDA-004). Remocao registrada no log.
        "drop_null_fk": ["id_produto"],
        "validity_filters": [{"col": "quantidade", "op": ">", "val": 0}],  # mesmo motivo
        "cross_table_flags": [
            {
                "flag_col": "pedido_inexistente",
                "ref_table": "pedidos",
                "self_key": "id_pedido",
                "ref_key": "id_pedido",
                "when": "missing",
            },
            {
                "flag_col": "produto_inexistente",
                "ref_table": "produtos",
                "self_key": "id_produto",
                "ref_key": "id_produto",
                "when": "missing",
            },
        ],
    },
}

TABLE_ORDER = list(TABLE_CONFIG)
