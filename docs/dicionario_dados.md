# Dicionário de dados

Banco: `data/analytics/bfmi.duckdb`. Período: 2012-01 a 2025-12.

## Fontes

| Fonte | Endpoint | Frequência |
|---|---|---|
| BCB – SGS | `https://api.bcb.gov.br/dados/serie/bcdata.sgs.<código>/dados` | diária ou mensal, conforme a série |
| IBGE – SIDRA | tabela 5932: PIB, variação trimestral com ajuste sazonal | trimestral |
| B3 | `indexStatisticsProxy/IndexCall/GetPortfolioDay` (Ibovespa) | diária |
| CVM | `dados.cvm.gov.br/.../cad_cia_aberta.csv` | cadastro (sem série temporal) |
| Agência Brasil | RSS de economia | por notícia |

## Tabelas brutas

Todas as séries temporais têm o formato `data DATE, valor DOUBLE`.

| Tabela | Código SGS | Descrição | Unidade | Frequência |
|---|---|---|---|---|
| `selic_meta` | 432 | Meta da taxa Selic | % a.a. | diária |
| `ipca` | 433 | IPCA, variação mensal | % | mensal |
| `dolar_ptax` | 1 | Dólar comercial (venda), PTAX | R$ | diária |
| `igpm` | 189 | IGP-M, variação mensal | % | mensal |
| `ibc_br` | 24364 | IBC-Br com ajuste sazonal (proxy mensal do PIB) | índice | mensal |
| `desemprego` | 24369 | Taxa de desocupação, PNAD Contínua (trimestre móvel) | % | mensal |
| `pib` | — (IBGE) | PIB, variação contra o trimestre anterior | % | trimestral |
| `ibovespa` | — (B3) | Fechamento do Ibovespa | pontos | diária |

### Tabelas sem série temporal

| Tabela | Colunas | Observação |
|---|---|---|
| `cvm_cadastro` | `CNPJ_CIA, DENOM_SOCIAL, CD_CVM, SIT, DT_REG, SETOR_ATIV, UF` (todas texto) | Só dados da empresa. As colunas de pessoas físicas ficam de fora (LGPD). |
| `noticias` | `data TIMESTAMPTZ, titulo, link` | Histórico acumulado e deduplicado por `link`. |

## Views

### `macro_mensal` (`sql/macro_mensal.sql`)

Tem uma linha por mês (168 linhas).

| Coluna | Regra |
|---|---|
| `mes` | primeiro dia do mês |
| `selic_meta` | média da meta no mês (% a.a.) |
| `ipca_mensal` | variação do IPCA no mês (%) |
| `ipca_12m` | IPCA acumulado nos últimos 12 meses (%), por janela `ROWS 11 PRECEDING` |
| `juro_real_ex_post` | Selic contra o IPCA 12m: juro real observado |
| `dolar_medio` | média da PTAX no mês |
| `dolar_fim` | última PTAX do mês |
| `dolar_var_mensal` | variação % do `dolar_fim` contra o mês anterior |
| `igpm_mensal` | variação do IGP-M no mês (%) |
| `ibc_br` | índice IBC-Br |
| `desemprego` | taxa de desocupação (%) |

### `ibovespa_mensal` (`sql/mercado.sql`)

| Coluna | Regra |
|---|---|
| `mes` | primeiro dia do mês |
| `ibov_fechamento` | último fechamento do mês |
| `ibov_var_mensal` | variação % contra o mês anterior |

### `pib_trimestral` (`sql/mercado.sql`)

| Coluna | Regra |
|---|---|
| `trimestre` | primeiro dia do trimestre |
| `pib_var_trim` | variação % contra o trimestre anterior, com ajuste sazonal |

## Arquivos

- `data/raw/<tabela>.csv`: bruto, exatamente como foi extraído e validado.
- `data/processado/macro_mensal.csv`: exportação da view `macro_mensal`.
- Os dados ficam fora do versionamento (`.gitignore`) e podem ser recriados rodando os pipelines.
