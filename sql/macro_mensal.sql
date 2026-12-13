-- Base mensal integrada. Cada série é levada à frequência mensal
-- (a menor comum entre elas) antes do JOIN, para não tratar o IPCA
-- mensal como se fosse diário.
CREATE OR REPLACE VIEW macro_mensal AS
WITH selic AS (
    SELECT date_trunc('month', data) AS mes,
           arg_max(valor, data)      AS selic_meta      -- meta vigente no fim do mês
    FROM selic_meta GROUP BY 1
),
ipca_m AS (
    SELECT date_trunc('month', data) AS mes, valor AS ipca_mensal
    FROM ipca
),
ipca_12m AS (
    SELECT mes, ipca_mensal,
           CASE WHEN count(*) OVER w = 12
                THEN (exp(sum(ln(1 + ipca_mensal / 100)) OVER w) - 1) * 100
           END AS ipca_12m                                -- acumulado composto, só com 12 meses completos
    FROM ipca_m
    WINDOW w AS (ORDER BY mes ROWS BETWEEN 11 PRECEDING AND CURRENT ROW)
),
dolar AS (
    SELECT date_trunc('month', data) AS mes,
           avg(valor)                AS dolar_medio,
           arg_max(valor, data)      AS dolar_fim
    FROM dolar_ptax GROUP BY 1
),
-- Séries mensais extras: uma linha por mês, só alinha a data
igpm AS (SELECT date_trunc('month', data) AS mes, valor AS igpm_mensal FROM igpm),
ibc AS (SELECT date_trunc('month', data) AS mes, valor AS ibc_br FROM ibc_br),
desemprego AS (SELECT date_trunc('month', data) AS mes, valor AS desemprego FROM desemprego)
SELECT s.mes,
       s.selic_meta,
       i.ipca_mensal,
       i.ipca_12m,
       s.selic_meta - i.ipca_12m AS juro_real_ex_post,
       d.dolar_medio,
       d.dolar_fim,
       (d.dolar_fim / lag(d.dolar_fim) OVER (ORDER BY s.mes) - 1) * 100 AS dolar_var_mensal,
       g.igpm_mensal,
       b.ibc_br,
       u.desemprego
FROM selic s
JOIN ipca_12m i USING (mes)
JOIN dolar d USING (mes)
-- LEFT JOIN: IBC-Br e PNAD saem com 1-2 meses de atraso; o mês não some, fica NULL
LEFT JOIN igpm g USING (mes)
LEFT JOIN ibc b USING (mes)
LEFT JOIN desemprego u USING (mes)
ORDER BY s.mes;
