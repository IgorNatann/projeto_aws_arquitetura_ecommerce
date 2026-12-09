-- Distribuicao dos pedidos por canal. Esperado: so WEBSITE e APP_MOBILE, ja normalizados
-- (website, App Mobile e APP_MOBIL, EDA-003); canal nulo indica valor fora do dominio.
SELECT
    canal,
    COUNT(*) AS qtd
FROM silver.pedidos
GROUP BY canal
ORDER BY qtd DESC;
