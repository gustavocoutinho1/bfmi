-- PIB já vem trimestral (frequência nativa): a view só tipa as colunas
CREATE OR REPLACE VIEW pib_trimestral AS
SELECT CAST(data AS DATE) AS trimestre, CAST(valor AS DOUBLE) AS pib_var_trim
FROM pib
ORDER BY trimestre;

-- Ibovespa diário -> mensal: fechamento = último pregão do mês
CREATE OR REPLACE VIEW ibovespa_mensal AS
WITH mensal AS (
    SELECT date_trunc('month', CAST(data AS DATE)) AS mes,
           arg_max(CAST(valor AS DOUBLE), CAST(data AS DATE)) AS ibov_fechamento
    FROM ibovespa
    GROUP BY 1
)
SELECT mes,
       ibov_fechamento,
       (ibov_fechamento / lag(ibov_fechamento) OVER (ORDER BY mes) - 1) * 100 AS ibov_var_mensal
FROM mensal
ORDER BY mes;
