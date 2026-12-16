# Brazilian Financial & Macroeconomic Intelligence (BFMI)

[![Testes](https://github.com/gustavocoutinho1/bfmi/actions/workflows/testes.yml/badge.svg)](https://github.com/gustavocoutinho1/bfmi/actions/workflows/testes.yml)

Plataforma de dados sobre a economia brasileira. Ela coleta dados públicos (BCB, IBGE, B3, CVM e notícias), valida, guarda num banco analítico (DuckDB) e responde perguntas por quatro caminhos: análise estatística, um modelo de previsão de inflação, um dashboard interativo e um agente de IA que consulta o banco em linguagem natural.

> Projeto de portfólio para estágio em Ciência de Dados.

## Perguntas que o projeto responde

| Pergunta | Onde |
|---|---|
| Como Selic, IPCA, dólar, IGP-M, atividade (IBC-Br) e desemprego se comportaram de 2012 a 2025? | `notebooks/01_eda_macro.ipynb`, aba **Macro** do dashboard |
| A Selic ajuda a **prever** o IPCA? (precedência temporal, sem afirmar causalidade) | `01_eda_macro.ipynb`, teste de Granger |
| Dá para prever o IPCA do mês seguinte melhor que um baseline ingênuo? | `notebooks/02_previsao_ipca.ipynb` |
| Como andaram o Ibovespa e o PIB trimestral? | abas **Mercado** e **PIB** |
| Como estão Ibovespa, dólar, euro, S&P 500, Brent e Bitcoin **agora**? | página **Tempo real** (Yahoo, cache de 60 s; bolsas com ~15 min de atraso) |
| "Qual foi a maior Selic de 2016?", sem escrever SQL | aba **Agente** / `python -m src.agente.agente` |

## Principais resultados

- **Previsão do IPCA mensal (t+1), validação walk-forward:**

  | Modelo | RMSE |
  |---|---|
  | Ridge com defasagens | **0,345** |
  | Ingênuo (repete o último mês) | 0,434 |
  | Ingênuo sazonal (mesmo mês do ano anterior) | 0,543 |

  O teste de Diebold-Mariano (Ridge vs ingênuo) dá p = 0,004: o ganho é estatisticamente significativo.
- **Granger ΔSelic → IPCA:** p = 0,021 no lag 1. Variações da Selic trazem informação para prever o IPCA. Isso é **precedência**, não prova de causa.
- Correlação ≠ causalidade. Todas as relações citadas são associações ou precedência temporal.

## Arquitetura (resumo)

```
APIs públicas ──► extração (src/extracao) ──► validação (src/transformacao)
                                                  │ aprovado
                                                  ▼
                              data/raw/*.csv  (bruto, preservado)
                                                  │
                                                  ▼
                 DuckDB data/analytics/bfmi.duckdb  + views SQL (sql/)
                                                  │
                    ┌───────────────┬─────────────┼──────────────┐
                    ▼               ▼             ▼              ▼
                notebooks      modelagem     dashboard      agente de IA
               (EDA/estat.)   (walk-forward) (Streamlit)   (SQL guardado)
```

Detalhes em [docs/arquitetura.md](docs/arquitetura.md). Tabelas e colunas em [docs/dicionario_dados.md](docs/dicionario_dados.md).

## Como rodar

Requisitos: Python 3.13. O projeto foi testado com as versões fixadas em `requirements.txt`.

```bash
pip install -r requirements.txt

python run_bcb.py          # séries do BCB → data/raw + DuckDB + data/processado/macro_mensal.csv
python run_fontes.py       # PIB (IBGE), Ibovespa (B3), cadastro CVM, notícias (RSS)

python -m pytest -q        # testes (sem rede: as APIs são simuladas)

streamlit run dashboards/app.py
```

### Automação (GitHub Actions)

- `testes.yml` roda os testes a cada push e pull request.
- `coleta.yml` roda a coleta todo dia às 19h17 (Brasília), ou manualmente na aba **Actions**, e commita `data/analytics/bfmi.duckdb` se os testes passarem.

O banco versionado é a fonte do histórico: cada coleta parte dele. Rode `git pull` antes de trabalhar e não commite um banco gerado localmente, porque ele entra em conflito com o do robô.

### Agente de IA (opcional)

A IA usa Groq (`openai/gpt-oss-120b`, grátis), Anthropic (`claude-opus-5-5`) ou Ollama local (`llama3.1`). O servidor **não tem chave própria**: cada visitante cola a sua (BYOK), que fica só na memória da sessão. A aba **Ajuda** ensina a criar uma chave gratuita da Groq. Os SDKs não estão em `requirements.txt`, porque só a IA precisa deles.

```bash
pip install groq anthropic
export GROQ_API_KEY=...   # só no seu terminal, para a CLI
python -m src.agente.agente "Qual foi a maior Selic de 2016?"
```

Sem chave, as abas de IA mostram um aviso e o resto continua funcionando.

### Monitoramento de eventos

A aba **Eventos** detecta meses atípicos (|z| sobre média/desvio móveis de 24 meses, calculados até o mês anterior) e limites definidos pelo usuário e, sob demanda, envia o evento a três agentes: **Quantitativo** (descreve os números) → **Pesquisador** (separa fatos de hipóteses com as notícias do mês) → **Inteligência Financeira** (relatório com Evidências, Contexto, Possíveis explicações e Nível de incerteza, sem afirmar causalidade). Código: `src/eventos/motor.py` e `src/agente/investigacao.py`. As chamadas de IA têm cooldown por visitante (30–45 s; 10 tentativas durante a espera = bloqueio de 3 min), em `src/agente/limite.py`.

## Estrutura

```
run_bcb.py, run_fontes.py   pipelines (pontos de entrada)
src/config/                 códigos das séries do BCB
src/extracao/               uma função por fonte (bcb, ibge, b3, cvm, noticias)
src/transformacao/          validação (datas, nulos, duplicados)
src/armazenamento/          CSV bruto e carga no DuckDB
src/modelagem/              walk-forward e Diebold-Mariano
src/agente/                 agente de IA + guarda de SQL
sql/                        views analíticas (macro_mensal, mercado)
notebooks/                  EDA e previsão do IPCA
dashboards/app.py           Streamlit (5 abas)
tests/                      pytest
```

## Princípios

1. **Cada fonte na sua frequência nativa.** O PIB é trimestral, a Selic e o dólar são diários, o IPCA é mensal. A agregação para o mês acontece em views SQL documentadas e nunca sobrescreve o dado original.
2. **Bruto preservado.** Se uma extração falha ou é reprovada na validação, o CSV anterior fica como está.
3. **Sem vazamento no ML.** A validação é walk-forward e só usa features do passado. O modelo sempre é comparado a baselines ingênuos.
4. **Todo modelo responde a uma pergunta concreta.**

## Segurança

| Risco | Medida | Onde |
|---|---|---|
| SQL injection por nome de tabela | `_validar_nome` aceita só identificadores, e o caminho do CSV vai como parâmetro `?` | `src/armazenamento/armazenamento_duckdb.py` |
| XML malicioso no RSS (billion laughs, XXE) | limite de 2 MB e rejeição de `DOCTYPE`/`ENTITY` | `src/extracao/noticias.py` |
| Links `javascript:` vindos do feed | só passam links http(s), na extração e de novo no dashboard | `noticias.py`, `dashboards/app.py` (`links_seguros`) |
| Dados pessoais (LGPD) no cadastro da CVM | `usecols` guarda só as colunas da empresa | `src/extracao/cvm.py` |
| Agente executando SQL perigoso (prompt injection) | 4 camadas: só `SELECT`/`WITH` sem palavras perigosas, conexão `read_only`, `enable_external_access=false`, `LIMIT 200` | `src/agente/guarda_sql.py` |
| Requisições que travam | `timeout` em todas as chamadas HTTP | `src/extracao/*` |
| Vazamento de segredos | `.env` no `.gitignore` e chave só em variável de ambiente | `.gitignore` |

## Limitações conhecidas

- O RSS traz só as últimas notícias. O histórico cresce a cada coleta, e por isso hoje é pequeno. Uma coleta por dia pode perder notícias.
- O endpoint da B3 não é uma API oficial documentada e pode mudar sem aviso.
- O agente não foi testado contra a API real neste ambiente. Os testes usam um cliente falso.

## Contato

gustavo.coutinho396@gmail.com
