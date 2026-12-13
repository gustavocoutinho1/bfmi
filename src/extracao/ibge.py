import pandas as pd
import requests

# Tabela 5932 (Contas Nacionais Trimestrais), variável 6564 = PIB, variação contra o trimestre anterior
# com ajuste sazonal (%); classificação 11255/90707 = PIB a preços de mercado
URL_PIB = "https://apisidra.ibge.gov.br/values/t/5932/n1/all/v/6564/p/all/c11255/90707"


def extracao_pib_trimestral():
    """PIB trimestral (% contra o trimestre anterior, com ajuste sazonal). Frequência nativa: trimestral."""

    resposta = requests.get(URL_PIB, timeout=30)
    resposta.raise_for_status()

    try:
        linhas = resposta.json()
    except ValueError:
        raise ValueError("A API do IBGE não retornou JSON.") from None

    # O SIDRA devolve a 1ª linha como cabeçalho (nomes das colunas), não como dado
    if not isinstance(linhas, list) or len(linhas) < 2:
        raise ValueError("A API do IBGE não retornou dados.")
    if not all(isinstance(l, dict) and {"V", "D3C"}.issubset(l) for l in linhas[1:]):
        raise ValueError("A resposta do IBGE não possui a estrutura esperada.")

    df = pd.DataFrame(linhas[1:])[["D3C", "V"]]
    # D3C = "AAAATT" (ex.: 202601 = 1º tri de 2026) -> data do 1º dia do trimestre
    df["data"] = pd.PeriodIndex.from_fields(
        year=df["D3C"].str[:4].astype(int), quarter=df["D3C"].str[4:].astype(int), freq="Q"
    ).start_time
    # Valores ausentes vêm como "...", "-" etc.: viram NaN e são descartados
    df["valor"] = pd.to_numeric(df["V"], errors="coerce")
    return df.dropna(subset=["valor"])[["data", "valor"]].reset_index(drop=True)
