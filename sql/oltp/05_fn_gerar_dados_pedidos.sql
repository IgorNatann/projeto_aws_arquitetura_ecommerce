-- OLTP (RDS PostgreSQL) - Passo 5: funcao geradora de pedidos, itens e pagamentos.
-- Gera 500 pedidos entre 2023-06 e 2024-12 com inconsistencias propositais
-- (datas em formatos mistos, canal/pagamento com grafias variadas, pedidos sem
-- pagamento e itens sem produto) para exercitar a camada Silver.
-- Apenas cria a funcao; a execucao esta em 06_seed_pedidos.sql.
-- O search_path fica fixo na funcao (SET no fim): os nomes das tabelas no corpo
-- resolvem sempre no schema do projeto, seja qual for a sessao que chama.
SET search_path TO rds_erp_ecommerce;

CREATE OR REPLACE FUNCTION gerar_dados_pedidos()
RETURNS VOID AS $$
DECLARE
    v_nr_ov         INTEGER;
    v_cod_clie      INTEGER;
    v_dt_pedido     TEXT;
    v_canal         TEXT;
    v_pgto          TEXT;
    v_status        TEXT;
    v_num_items     INTEGER;
    v_cod_prod      INTEGER;
    v_qt            INTEGER;
    v_vl_unit       NUMERIC;
    v_vl_tot_item   NUMERIC;
    v_vl_tot_pedido NUMERIC;
    v_vl_desc       NUMERIC;
    v_vl_frete      NUMERIC;
    v_dt_pgto       TEXT;
    v_seq           INTEGER;
    v_parcelas      INTEGER;
    v_vl_parcela    NUMERIC;
    i               INTEGER;
    j               INTEGER;
    k               INTEGER;
    v_canais        TEXT[] := ARRAY['website', 'website', 'website', 'app_mobile', 'App Mobile', 'APP_MOBIL'];
    v_pgtos         TEXT[] := ARRAY['pix', 'Pix', 'PIX', 'cartao_credito', 'Cartao Credito', 'CARTAO_CREDITO', 'boleto', 'BOLETO', 'cartao_debito', 'Cartao Debito', 'CARTAO_DEBITO'];
    v_status_list   TEXT[] := ARRAY['PAGO', 'PAGO', 'PAGO', 'PAGO', 'PAGO', 'PAGO', 'CANCELADO', 'PENDENTE', 'DEVOLVIDO'];
    v_dia           INTEGER;
    v_mes           INTEGER;
    v_ano           INTEGER;
BEGIN
    -- Gerar 500 pedidos distribuidos entre 2023-06 e 2024-12
    FOR i IN 1..500 LOOP
        -- Selecionar cliente aleatório entre os existentes
        SELECT cod_clie INTO v_cod_clie FROM erp_hp_clie ORDER BY random() LIMIT 1;

        -- Gerar data aleatória entre 2023-06 e 2024-12
        v_ano := CASE WHEN random() < 0.4 THEN 2023 ELSE 2024 END;

        IF v_ano = 2023 THEN
            v_mes := (floor(random() * 7) + 6)::INTEGER;
        ELSE
            v_mes := (floor(random() * 12) + 1)::INTEGER;
        END IF;

        v_dia := (floor(random() * 28) + 1)::INTEGER;

        -- Formatar data (intencionalmente em formatos variados!)
        IF random() < 0.7 THEN
            v_dt_pedido := v_ano || '-' || lpad(v_mes::TEXT, 2, '0') || '-' || lpad(v_dia::TEXT, 2, '0');
        ELSIF random() < 0.85 THEN
            v_dt_pedido := lpad(v_mes::TEXT, 2, '0') || '/' || lpad(v_dia::TEXT, 2, '0') || '/' || v_ano;
        ELSE
            v_dt_pedido := lpad(v_dia::TEXT, 2, '0') || '/' || lpad(v_mes::TEXT, 2, '0') || '/' || v_ano;
        END IF;

        -- Canal e pagamento aleatórios (com inconsistências propositais)
        v_canal := v_canais[floor(random() * array_length(v_canais, 1)) + 1];
        v_pgto := v_pgtos[floor(random() * array_length(v_pgtos, 1)) + 1];
        v_status := v_status_list[floor(random() * array_length(v_status_list, 1)) + 1];

        -- Numero de items por pedido (1-5)
        v_num_items := (floor(random() * 5) + 1);

        -- Desconto e frete
        v_vl_desc := CASE WHEN random() < 0.3 THEN round((random() * 100)::NUMERIC, 2) ELSE 0 END;
        v_vl_frete := CASE WHEN random() < 0.4 THEN 0 ELSE round((random() * 50 + 10)::NUMERIC, 2) END;

        -- Parcelas
        v_parcelas := CASE
            WHEN v_pgto ILIKE '%pix%' OR v_pgto ILIKE '%debito%' THEN 1
            WHEN v_pgto ILIKE '%boleto%' THEN (floor(random() * 3) + 1)::INTEGER
            ELSE (floor(random() * 12) + 1)::INTEGER
        END;

        -- Data de pagamento
        IF v_status IN ('PAGO', 'pago', 'Pago') THEN
            v_dt_pgto := v_dt_pedido;
        ELSIF v_status = 'DEVOLVIDO' THEN
            v_dt_pgto := v_dt_pedido;
        ELSE
            v_dt_pgto := NULL;
        END IF;

        -- Inserir cabeçalho (valor total será atualizado depois)
        INSERT INTO erp_ov_cabe (
            cod_clie,
            dt_ov,
            vl_tot,
            vl_desc,
            vl_frete,
            cd_status,
            cd_canal,
            cd_pgto,
            dt_pgto,
            nr_parcelas
        )
        VALUES (
            v_cod_clie,
            v_dt_pedido,
            0,
            v_vl_desc,
            v_vl_frete,
            v_status,
            v_canal,
            v_pgto,
            v_dt_pgto,
            v_parcelas
        )
        RETURNING nr_ov INTO v_nr_ov;

        v_vl_tot_pedido := 0;

        -- Inserir itens
        FOR j IN 1..v_num_items LOOP
            v_cod_prod := (floor(random() * 30) + 1)::INTEGER;
            v_qt := (floor(random() * 3) + 1)::INTEGER;

            SELECT vl_preco
            INTO v_vl_unit
            FROM erp_it_prod
            WHERE cod_prod = v_cod_prod;

            v_vl_tot_item := v_qt * v_vl_unit;
            v_vl_tot_pedido := v_vl_tot_pedido + v_vl_tot_item;
            v_seq := j;

            INSERT INTO erp_ov_item (
                nr_ov,
                cod_prod,
                qt_item,
                vl_unit,
                vl_tot_item,
                vl_desc_item,
                nr_seq
            )
            VALUES (
                v_nr_ov,
                v_cod_prod,
                v_qt,
                v_vl_unit,
                v_vl_tot_item,
                0,
                v_seq
            );
        END LOOP;

        -- Atualizar total do pedido
        v_vl_tot_pedido := v_vl_tot_pedido - v_vl_desc + v_vl_frete;

        UPDATE erp_ov_cabe
        SET vl_tot = v_vl_tot_pedido
        WHERE nr_ov = v_nr_ov;

        -- Inserir pagamento(s)
        -- Alguns pedidos sem pagamento (~3%) para gerar inconsistência
        IF random() > 0.03 THEN
            IF v_parcelas = 1 THEN
                INSERT INTO erp_fn_pgto (
                    nr_ov,
                    vl_pgto,
                    cd_pgto,
                    dt_pgto,
                    cd_status_pgto,
                    cd_nsu,
                    nr_parcela
                )
                VALUES (
                    v_nr_ov,
                    v_vl_tot_pedido,
                    v_pgto,
                    v_dt_pgto,
                    CASE v_status
                        WHEN 'CANCELADO' THEN 'RECUSADO'
                        WHEN 'PENDENTE' THEN 'PENDENTE'
                        WHEN 'DEVOLVIDO' THEN 'ESTORNADO'
                        ELSE 'APROVADO'
                    END,
                    'NSU-' || lpad(v_nr_ov::TEXT, 8, '0') || '-001',
                    1
                );
            ELSE
                v_vl_parcela := round(v_vl_tot_pedido / v_parcelas, 2);

                FOR k IN 1..v_parcelas LOOP
                    INSERT INTO erp_fn_pgto (
                        nr_ov,
                        vl_pgto,
                        cd_pgto,
                        dt_pgto,
                        cd_status_pgto,
                        cd_nsu,
                        nr_parcela
                    )
                    VALUES (
                        v_nr_ov,
                        v_vl_parcela,
                        v_pgto,
                        v_dt_pgto,
                        CASE v_status
                            WHEN 'CANCELADO' THEN 'RECUSADO'
                            WHEN 'PENDENTE' THEN 'PENDENTE'
                            WHEN 'DEVOLVIDO' THEN 'ESTORNADO'
                            ELSE 'APROVADO'
                        END,
                        'NSU-' || lpad(v_nr_ov::TEXT, 8, '0') || '-' || lpad(k::TEXT, 3, '0'),
                        k
                    );
                END LOOP;
            END IF;
        END IF;

        -- Inserir ~5 pedidos com item sem produto (cod_prod NULL e valores zerados)
        IF i IN (10, 50, 100, 200, 350) THEN
            INSERT INTO erp_ov_item (
                nr_ov,
                cod_prod,
                qt_item,
                vl_unit,
                vl_tot_item,
                vl_desc_item,
                nr_seq
            )
            VALUES (
                v_nr_ov,
                NULL,
                0,
                0,
                0,
                0,
                99
            );
        END IF;
    END LOOP;
END;
$$ LANGUAGE plpgsql
SET search_path = rds_erp_ecommerce;
