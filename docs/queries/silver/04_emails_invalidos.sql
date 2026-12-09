-- E-mails fora do formato. Esperado: emails_invalidos = 0, porque a Silver anula o e-mail
-- invalido (o valor original fica no data_quality_log, field_name = 'email').
-- A regex e a mesma de src/pipeline/cleaning.py (EMAIL_RE). A do curso,
-- '^[^\@]+@[\w\.]+\.[\w]+$', marca e-mails validos como invalidos: no Athena a barra
-- dentro das aspas nao e escape, entao [\w] casa "\" e "w", e nao letras.
SELECT
    count(*) AS total_clientes,
    count(email) AS total_com_email,
    count(*) - count(email) AS total_sem_email,
    sum(
        CASE
            WHEN email IS NOT NULL
                AND NOT regexp_like(email, '^[^@\s]+@[^@\s]+\.[a-z]{2,}$')
            THEN 1
            ELSE 0
        END
    ) AS emails_invalidos
FROM silver.clientes;
