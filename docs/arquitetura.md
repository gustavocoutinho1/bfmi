# Arquitetura

## Camadas

| Camada | Pasta | Responsabilidade |
|---|---|---|
| Extração | `src/extracao/` | Uma função por fonte. Devolve um `DataFrame` com colunas padronizadas e não grava nada. |
| Validação | `src/transformacao/validacao.py` | `validar_dataframe` checa colunas, datas, nulos e duplicados e devolve `{"aprovado": bool, ...}`. |
| Armazenamento | `src/armazenamento/` | `salvar_csv` grava o bruto em `data/raw/`. `carregar_duckdb` e `carregar_fontes_extras` carregam no banco. |
| Modelo analítico | `sql/` | Views que agregam para o mês ou o trimestre sem alterar as tabelas brutas. |
| Consumo | `notebooks/`, `src/modelagem/`, `dashboards/`, `src/agente/` | Análise, previsão, visualização e perguntas em linguagem natural. |

## Fluxo dos pipelines

### `run_bcb.py`

Para cada série de `src/config/indicadores.py`:

1. `extracao_sgs_serie` chama a API SGS do BCB, de 01/01/2012 até hoje. Se o BCB responder 304 sem corpo, a janela é dividida em duas.
2. `validar_dataframe` valida. Se reprovar, a série não é gravada.
3. `salvar_csv` grava em `data/raw/<nome>.csv`.
4. `carregar_duckdb` cria ou substitui a tabela `<nome>`.

Uma falha de rede em uma série não derruba as outras. Depois do laço, o pipeline executa `sql/macro_mensal.sql` e exporta a view para `data/processado/macro_mensal.csv`.

### `run_fontes.py`

As fontes ficam em `FONTES`: PIB, Ibovespa, cadastro CVM e notícias. Só as séries temporais (PIB e Ibovespa) passam pelo validador. O cadastro tem campos vazios legítimos, e as notícias repetem datas. As notícias são acumuladas com o histórico e deduplicadas pelo `link` (`acumular_noticias`). Ao final, `carregar_fontes_extras` carrega tudo e cria as views de `sql/mercado.sql`.

## Decisões de projeto

- **DuckDB:** banco analítico em arquivo único. Lê CSV direto, não precisa de servidor e funciona bem com SQL de janelas.
- **CSVs lidos com `all_varchar`, com o `CAST` feito nas views:** a tipagem fica explícita, em um lugar só, versionada em SQL.
- **Frequência nativa:** cada tabela guarda o dado como a fonte publica. `macro_mensal` define a regra de agregação de cada série: média, fim de mês ou acumulado em 12 meses.
- **Erros isolados por fonte:** `try/except` por série e por fonte, com mensagem clara. O bruto anterior é mantido, e o script termina com código 1 para a falha aparecer no GitHub Actions.
- **Histórico no banco versionado:** `data/raw/` não vai para o Git. Antes de coletar, `restaurar_brutos` recria os CSVs a partir do DuckDB, para uma máquina limpa não apagar o histórico.
- **Coleta diária (`.github/workflows/coleta.yml`):** coleta, testa e só então commita o banco. Uma fonte com falha não impede o commit das outras, mas deixa a execução vermelha.

## Modelagem (`src/modelagem/walk_forward.py`)

- `walk_forward`: treina com os meses até t e prevê t+1, avançando um mês por vez. É o mesmo cenário de uso real e evita vazamento.
- `diebold_mariano`: testa se a diferença de erro entre dois modelos é significativa.
- O notebook `02_previsao_ipca.ipynb` compara o Ridge com dois baselines: o ingênuo e o ingênuo sazonal.

## Dashboard (`dashboards/app.py`)

As 5 abas são Macro, Mercado, PIB, Notícias e Agente.

- O SQL é fixo no código. A entrada do usuário só escolhe chaves de dicionários fechados (`INDICADORES`).
- A conexão é somente leitura (`conectar_leitura`) e as consultas passam por `@st.cache_data(ttl=3600)`.
- Os links de notícia passam por `links_seguros`.
- Visualização: um eixo por gráfico. Azul `#257de0` marca o positivo e laranja `#f47230` o negativo.

## Agente de IA (`src/agente/`)

```
pergunta ─► Groq (openai/gpt-oss-120b) ou Anthropic (claude-opus-5-5, thinking adaptativo)
              │ message.tool_calls não vazio
              ▼
        consultar_sql(sql) ─► validar_sql ─► DuckDB read_only, sem acesso externo, LIMIT 200
              │ mensagem role="tool" (prefixo "ERRO:" se falhou)
              ▼
        volta ao modelo … até vir resposta sem tool_calls ou MAX_ITERACOES = 8
```

- `guarda_sql.py` aplica as 4 camadas de defesa. O texto da regra fica na própria função `validar_sql`.
- Um erro de SQL volta ao modelo como mensagem `tool` com prefixo `ERRO:`, e o modelo corrige a consulta sozinho.
- Os argumentos da ferramenta chegam como **string JSON** escrita pelo modelo: são tratados como entrada não confiável (JSON inválido vira erro devolvido ao modelo, nunca exceção).
- **BYOK:** no app a chave vem só do campo de senha do visitante (memória da sessão, nunca gravada); o servidor não tem chave, então ninguém gasta a cota do dono do site. A CLI local lê `GROQ_API_KEY` do ambiente de quem a roda. Mensagens de erro não repetem a chave.
- Na Anthropic o laço é o mesmo: `stop_reason == "tool_use"` → executa → devolve `tool_result` (com `is_error`).
- `tests/test_agente.py` testa o despacho da ferramenta, o parsing dos argumentos e o laço da Anthropic com cliente falso, sem rede e sem custo.

## Motor de eventos e investigação multiagente

```
macro_mensal + ibovespa ─► carregar_series ─► zscores (rolling 24m sobre shift(1))
   variação: z do valor │ nível: z de diff()
                        ▼
   detectar(limites do usuário, z_min) ─► salvar_historico (JSON, escrita atômica)
                        ▼
   contexto: 13 meses + outros indicadores no mês + notícias do mês
                        ▼
   Quant ─► Pesquisador (fatos × hipóteses) ─► Inteligência (4 seções, sem causalidade)
```

- `shift(1)`: o mês avaliado não entra na própria média/desvio; senão um choque "se esconde" ao inflar o desvio.
- Contexto vai entre `<dados>…</dados>` e o prompt manda tratá-lo como dado: um título de notícia não pode dar ordens ao modelo (prompt injection).
- Ollama: o endereço vem só de `OLLAMA_HOST` no servidor; o usuário nunca escolhe URL (evita SSRF). Num deploy em nuvem não há Ollama: use Groq.

## Testes

Rode `python -m pytest -q`. Nenhum teste acessa a rede: as respostas HTTP e do modelo são simuladas. Os testes cobrem:

- extração;
- validação;
- armazenamento, incluindo nomes maliciosos;
- pipeline;
- walk-forward;
- guarda de SQL, com tentativas de ataque;
- loop do agente;
- dashboard, via `streamlit.testing.AppTest`.
