# Modelagem da Gold: da Silver ao esquema estrela

Este documento parte das perguntas de negócio, define o fato e as dimensões e mapeia, coluna a coluna, o que cada tabela da Gold busca na Silver. No fim está a geração da `dim_data`. Ele segue a aula "Modelando a Gold" do curso, adaptada aos nomes do contrato [`silver.json`](../src/pipeline/contracts/silver.json) e ao que a [EDA da Bronze](eda/eda-bronze-2026-12-07.md) encontrou.

> **Status:** desenho, ainda não implementado. Substitui o desenho da Gold antiga ([`modelo-dimensional.md`](modelo-dimensional.md)) quando as decisões da última seção forem registradas em ADR (item 4 das [melhorias futuras](melhorias-futuras.md), issue [#10](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/10)).

## 1. Perguntas de negócio

| Pergunta | Precisamos de | Responde com |
|---|---|---|
| Qual o tamanho do negócio? | Receita, pedidos, clientes e ticket médio no total | `fato_vendas` |
| Como evoluiu a receita ao longo do tempo? | Data da venda e valor, com corte por período | `fato_vendas` × `dim_data` |
| Qual canal está crescendo ou caindo? | Canal de cada venda, ao longo do tempo | `fato_vendas` × `dim_canal` × `dim_data` |
| Quais produtos geram mais receita? | Produto de cada item e o valor vendido | `fato_vendas` × `dim_produto` |
| Quais clientes geram mais receita? | Cliente de cada venda e o valor | `fato_vendas` × `dim_cliente` |
| Existe sazonalidade? | Receita por mês, dia da semana, feriado e fim de semana | `fato_vendas` × `dim_data` |
| Quais meses e trimestres vendem mais? | Datas agrupadas em mês e trimestre | `dim_data` (`mes`, `trimestre`) |
| Como o estoque evolui? | Posição de estoque por produto e dia | `fato_inventario` |

## 2. O fato de vendas

- **Evento medido:** a venda paga.
- **Grão:** uma linha por **item de pedido** de pedido com `status = 'PAGO'`. É o menor grão que responde a todas as perguntas: o item tem produto; o pedido tem cliente, canal, forma de pagamento e data.
- **Filtro de carga:** só pedidos `PAGO`. Cancelado, pendente e devolvido não são receita, e a análise não pede o grão do cancelamento.

### Métricas

| Métrica | Cálculo | Observação |
|---|---|---|
| `quantidade` | `itens_pedido.quantidade` | |
| `valor_unitario` | `itens_pedido.valor_unitario` | |
| `valor_bruto` | `itens_pedido.valor_total` | |
| `desconto_item` | `itens_pedido.valor_desconto` | Hoje é `0,00` em 100% das linhas (EDA-014) |
| `desconto_rateado` | `pedidos.valor_desconto × valor_bruto / soma(valor_bruto do pedido)` | **Diferente do curso.** O desconto real está no cabeçalho do pedido (EDA-014). Sem o rateio, a receita líquida ignoraria todo desconto |
| `receita_liquida` | `valor_bruto − desconto_item − desconto_rateado` | Métrica central |
| `frete_rateado` | `pedidos.valor_frete × valor_bruto / soma(valor_bruto do pedido)` | **Diferente do curso**, que divide por `pedidos.valor_total`. Como o total já inclui o frete e desconta o desconto, a soma do frete rateado não fecharia com o frete do pedido. Pela soma dos itens, fecha |
| `custo_total` | `quantidade × produtos.custo` | Aproximação: o ERP só guarda o custo atual |
| `margem_bruta` | `receita_liquida − custo_total` | |

O último item de cada pedido recebe a diferença de arredondamento do rateio, para que a soma do `desconto_rateado` e a do `frete_rateado` fechem com o cabeçalho.

### Flags (herdadas da qualidade de dados)

| Flag | Regra | Origem |
|---|---|---|
| `calculo_inconsistente` | `abs(valor_bruto − (quantidade × valor_unitario − desconto_item)) > 0,01`, ou o pedido com `abs(valor_total − (soma dos itens − valor_desconto + valor_frete)) > 0,01` | Aula: marcar para poder filtrar |
| `desconto_maior_que_total` | `pedidos.desconto_maior_que_total` | EDA-007 |
| `sem_pagamento` | `pedidos.sem_pagamento`: pedido `PAGO` sem linha em `pagamentos` | EDA-001 |
| `data_ambigua` | `pedidos.data_ambigua` | EDA-002 |
| `pedido_antes_do_cadastro` | `pedidos.pedido_antes_do_cadastro` | EDA-005 |

A soma das parcelas contra o total do pedido, com tolerância de R$ 0,05 (EDA-008), entra como `pagamento_divergente` quando a `dim_pagamento` ganhar o detalhe das parcelas. Por ora ela não muda o grão do fato.

## 3. Mapeamento Silver → Gold

### Chaves

- **Chave natural:** a do ERP (`id_cliente`, `id_produto`...). Fica na dimensão para rastrear a origem.
- **Surrogate key:** chave do modelo analítico, usada para ligar fato e dimensão: `customer_key`, `product_key`, `date_key`, `channel_key` e `payment_key`.
  - `date_key` é `AAAAMMDD` (inteiro).
  - As demais são determinísticas: `xxhash64` da chave natural, convertido para `BIGINT`. A mesma chave natural gera a mesma surrogate key em toda reconstrução, sem tabela de controle. Um `row_number()` mudaria as chaves quando uma linha nova entrasse no meio da ordem.
  - Cada dimensão tem um **membro desconhecido** com chave `-1`. Ele recebe o fato com a referência ausente (`cliente_inexistente`, `produto_inexistente`) ou com o canal ou a forma de pagamento nulos. O fato não perde a linha, e a receita fecha com a Silver.

### `fato_vendas`

Origem: `silver.itens_pedido` `JOIN silver.pedidos` (por `id_pedido`, só `status = 'PAGO'`), `LEFT JOIN silver.produtos` (custo).

| Coluna Gold | Origem na Silver | Regra |
|---|---|---|
| `id_item` | `itens_pedido.id_item` | Dimensão degenerada |
| `id_pedido` | `itens_pedido.id_pedido` | Dimensão degenerada |
| `sequencia` | `itens_pedido.sequencia` | |
| `date_key` | `pedidos.data_pagamento` | `AAAAMMDD`. Data em que a receita entra, como na aula. Na Bronze, todo pedido `PAGO` tinha data de pagamento (EDA-016); se a Silver anular uma data inválida, usa `data_pedido` |
| `date_key_pedido` | `pedidos.data_pedido` | Segundo papel da `dim_data`, para o funil pedido → pagamento |
| `customer_key` | `pedidos.id_cliente` | Hash; `-1` se `cliente_inexistente` |
| `product_key` | `itens_pedido.id_produto` | Hash; `-1` se `produto_inexistente` |
| `channel_key` | `pedidos.canal` | Hash; `-1` se nulo |
| `payment_key` | `pedidos.forma_pagamento` | Hash; `-1` se nulo |
| `parcelas` | `pedidos.parcelas` | |
| Métricas e flags | Seção 2 | |

Partição: `ano`/`mes` da `date_key`.

### `dim_data`

Gerada, não lida da Silver. Ver seção 4.

### `dim_cliente`

Origem: `silver.clientes` (snapshot: o estado atual, SCD tipo 1).

| Coluna Gold | Origem na Silver | Regra |
|---|---|---|
| `customer_key` | `id_cliente` | Hash |
| `id_cliente` | `id_cliente` | Chave natural |
| `nome` | `nome` | |
| `tipo_pessoa` | `tipo_pessoa` | `PF` ou `PJ`: o corte "pessoa física ou jurídica" da aula |
| `uf`, `cidade` | `uf`, `cidade` | O recorte geográfico. Os dados são todos do Brasil, então a "nacionalidade" da aula vira UF e cidade |
| `data_cadastro` | `data_cadastro` | |
| `ativo` | `ativo` | |
| `possui_email` | `email IS NOT NULL` | O e-mail e o documento **não** vão para a Gold: são dados pessoais que nenhuma pergunta usa |
| `possui_documento` | `documento IS NOT NULL` | |
| `documento_dv_invalido` | `documento_dv_invalido` | EDA-011 |

### `dim_produto`

Origem: `silver.produtos` (snapshot, SCD tipo 1).

| Coluna Gold | Origem na Silver | Regra |
|---|---|---|
| `product_key` | `id_produto` | Hash |
| `id_produto` | `id_produto` | Chave natural |
| `descricao`, `sku` | `descricao`, `sku` | |
| `codigo_categoria`, `categoria` | `codigo_categoria`, `categoria` | A grafia já vem única por código (EDA-009) |
| `preco_atual`, `custo_atual` | `preco`, `custo` | |
| `ativo` | `ativo` | |

### `dim_canal`

Origem: `SELECT DISTINCT canal FROM silver.pedidos`. Não há tabela de canal na origem; a Silver já normalizou as grafias (EDA-003).

| Coluna Gold | Origem na Silver | Regra |
|---|---|---|
| `channel_key` | `canal` | Hash |
| `canal` | `canal` | `WEBSITE` ou `APP_MOBILE` |
| `nome_canal` | — | `Site` ou `Aplicativo` |

### `dim_pagamento`

Origem: `SELECT DISTINCT forma_pagamento FROM silver.pedidos`. É a forma escolhida no pedido; o detalhe por parcela fica em `silver.pagamentos`.

| Coluna Gold | Origem na Silver | Regra |
|---|---|---|
| `payment_key` | `forma_pagamento` | Hash |
| `forma_pagamento` | `forma_pagamento` | `PIX`, `CARTAO_CREDITO`, `CARTAO_DEBITO` ou `BOLETO` |
| `nome_forma_pagamento` | — | `Pix`, `Cartão de crédito`, `Cartão de débito` ou `Boleto` |
| `parcelavel` | — | `true` só para `CARTAO_CREDITO` (boleto parcelado é o EDA-006) |

### `fato_inventario`

Origem: `silver.produtos`. **Grão:** um produto por dia de foto.

| Coluna Gold | Origem na Silver | Regra |
|---|---|---|
| `date_key` | `produtos._bronze_ts` | Dia da extração que gerou a foto |
| `product_key` | `id_produto` | Hash |
| `estoque` | `estoque` | |
| `custo_unitario` | `custo` | |
| `valor_estoque` | `estoque × custo` | |

A Silver de produtos é snapshot: guarda só o estoque atual. A história só existe se a Gold **acrescentar** uma foto por dia, sem reescrever as anteriores. É o único fato incremental; os demais são reconstruídos inteiros. Partição por `date_key`.

## 4. `dim_data`

A origem não tem mês, trimestre, fim de semana nem feriado. A `dim_data` é gerada por um calendário e serve de referência para todas as datas do modelo.

### Intervalo

Do primeiro dia do ano da menor data até o último dia do ano da maior. As datas consideradas são `pedidos.data_pedido`, `pedidos.data_pagamento` e `pagamentos.data_pagamento`. Usar anos completos evita que um filtro por mês ou trimestre perca dias sem venda.

### Colunas

| Coluna | Tipo | Regra |
|---|---|---|
| `date_key` | `INT` | `AAAAMMDD` |
| `data` | `DATE` | |
| `ano` | `INT` | |
| `trimestre` | `INT` | 1 a 4 |
| `mes` | `INT` | 1 a 12 |
| `nome_mes` | `STRING` | `janeiro` a `dezembro` |
| `ano_mes` | `STRING` | `AAAA-MM` |
| `dia` | `INT` | Dia do mês |
| `dia_semana` | `INT` | ISO: 1 = segunda, 7 = domingo |
| `nome_dia_semana` | `STRING` | `segunda-feira` a `domingo` |
| `semana_ano` | `INT` | Semana ISO |
| `fim_de_semana` | `BOOLEAN` | Sábado ou domingo |
| `feriado` | `BOOLEAN` | Feriado nacional (abaixo) |
| `nome_feriado` | `STRING` | Nulo se não for feriado |
| `dia_util` | `BOOLEAN` | Nem fim de semana nem feriado |

### Feriados nacionais

- **Fixos:** 01/01 Confraternização Universal, 21/04 Tiradentes, 01/05 Dia do Trabalho, 07/09 Independência, 12/10 Nossa Senhora Aparecida, 02/11 Finados, 15/11 Proclamação da República, 20/11 Consciência Negra (nacional a partir de 2024, Lei 14.759/2023) e 25/12 Natal.
- **Móvel:** Sexta-feira Santa, dois dias antes da Páscoa. A Páscoa sai do algoritmo de Meeus/Jones/Butcher (conferido: 09/04/2023, 31/03/2024, 20/04/2025 e 05/04/2026).
- **Fora da lista:** Carnaval e Corpus Christi são ponto facultativo, não feriado nacional. Feriados estaduais e municipais também ficam fora. Se a análise de sazonalidade pedir, eles entram como outra coluna, sem mudar `feriado`.

### Geração no Athena

A consulta abaixo, em SQL do Athena (Trino), gera a dimensão inteira. Serve tanto para um `CREATE TABLE AS` quanto como referência para uma implementação em Python. **Ainda não foi executada no Athena.**

```sql
WITH datas AS (
    SELECT data_pedido AS data FROM silver.pedidos
    UNION ALL
    SELECT data_pagamento FROM silver.pedidos
    UNION ALL
    SELECT data_pagamento FROM silver.pagamentos
),

limites AS (
    SELECT
        date_trunc('year', min(data)) AS inicio,
        date_add('day', -1, date_add('year', 1, date_trunc('year', max(data)))) AS fim
    FROM datas
    WHERE data IS NOT NULL
),

calendario AS (
    SELECT t.dia AS data
    FROM limites
    CROSS JOIN UNNEST(sequence(limites.inicio, limites.fim, INTERVAL '1' DAY)) AS t (dia)
),

anos AS (
    SELECT DISTINCT year(data) AS ano FROM calendario
),

-- Pascoa (algoritmo de Meeus/Jones/Butcher), em etapas porque o Trino nao reaproveita
-- um alias no mesmo SELECT. Divisao entre inteiros trunca, como o algoritmo pede.
p1 AS (
    SELECT ano, ano % 19 AS a, ano / 100 AS b, ano % 100 AS c FROM anos
),

p2 AS (
    SELECT
        ano, a, b, c,
        b / 4 AS d, b % 4 AS e,
        (b - (b + 8) / 25 + 1) / 3 AS g,
        c / 4 AS i, c % 4 AS k
    FROM p1
),

p3 AS (
    SELECT ano, a, e, i, k, (19 * a + b - d - g + 15) % 30 AS h FROM p2
),

p4 AS (
    SELECT ano, a, h, (32 + 2 * e + 2 * i - h - k) % 7 AS l FROM p3
),

pascoa AS (
    SELECT
        ano,
        CAST(format(
            '%04d-%02d-%02d',
            ano,
            (h + l - 7 * ((a + 11 * h + 22 * l) / 451) + 114) / 31,
            (h + l - 7 * ((a + 11 * h + 22 * l) / 451) + 114) % 31 + 1
        ) AS DATE) AS data
    FROM p4
),

feriados AS (
    SELECT
        CAST(format('%04d-%s', anos.ano, f.mes_dia) AS DATE) AS data,
        f.nome
    FROM anos
    CROSS JOIN (
        VALUES
        ('01-01', 'Confraternização Universal'),
        ('04-21', 'Tiradentes'),
        ('05-01', 'Dia do Trabalho'),
        ('09-07', 'Independência do Brasil'),
        ('10-12', 'Nossa Senhora Aparecida'),
        ('11-02', 'Finados'),
        ('11-15', 'Proclamação da República'),
        ('11-20', 'Dia da Consciência Negra'),
        ('12-25', 'Natal')
    ) AS f (mes_dia, nome)
    WHERE NOT (f.mes_dia = '11-20' AND anos.ano < 2024)
    UNION ALL
    SELECT date_add('day', -2, data), 'Sexta-feira Santa' FROM pascoa
)

SELECT
    CAST(year(c.data) * 10000 + month(c.data) * 100 + day(c.data) AS INTEGER) AS date_key,
    c.data,
    CAST(year(c.data) AS INTEGER) AS ano,
    CAST(quarter(c.data) AS INTEGER) AS trimestre,
    CAST(month(c.data) AS INTEGER) AS mes,
    element_at(
        ARRAY[
            'janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho',
            'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'
        ],
        month(c.data)
    ) AS nome_mes,
    format('%04d-%02d', year(c.data), month(c.data)) AS ano_mes,
    CAST(day(c.data) AS INTEGER) AS dia,
    CAST(day_of_week(c.data) AS INTEGER) AS dia_semana,
    element_at(
        ARRAY[
            'segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira',
            'sexta-feira', 'sábado', 'domingo'
        ],
        day_of_week(c.data)
    ) AS nome_dia_semana,
    CAST(week_of_year(c.data) AS INTEGER) AS semana_ano,
    day_of_week(c.data) IN (6, 7) AS fim_de_semana,
    f.nome IS NOT NULL AS feriado,
    f.nome AS nome_feriado,
    day_of_week(c.data) < 6 AND f.nome IS NULL AS dia_util
FROM calendario AS c
LEFT JOIN feriados AS f ON c.data = f.data
ORDER BY c.data;
```

**Conferências depois de gerar:**
- uma linha por dia, sem buraco: `count(*) = date_diff('day', min(data), max(data)) + 1`;
- `date_key` única;
- todo `date_key` e `date_key_pedido` do `fato_vendas` existe na `dim_data`;
- 10 feriados em 2024 e 2025, e 9 em 2023 (sem a Consciência Negra).

## 5. Esquema estrela

```
                       dim_data
                  (date_key, date_key_pedido)
                           │
dim_cliente ──────── fato_vendas ──────── dim_produto ──── fato_inventario
(customer_key)      (item de pedido PAGO)   (product_key)    (produto × dia)
                      │          │                                │
                 dim_canal   dim_pagamento                      dim_data
              (channel_key)  (payment_key)
```

## 6. Decisões pendentes (para o ADR)

| Decisão | Recomendação | Alternativa |
|---|---|---|
| Onde roda a Gold | SQL no Athena (CTAS), como no item 4 das [melhorias futuras](melhorias-futuras.md): o modelo é join e agregação | Lambda em Python, como na aula |
| Chave das dimensões | Surrogate key por hash da chave natural, com membro `-1` (aula) | Chave natural, como na Gold antiga |
| Data do fato | `data_pagamento` (aula), com `data_pedido` como segundo papel | Só `data_pedido` |
| Rateio de desconto e frete | Pela soma dos itens do pedido, com o resto no último item | Pelo `valor_total` do pedido, como na aula |
