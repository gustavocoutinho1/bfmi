import base64
import json

import pandas as pd
import requests

URL_B3 = "https://sistemaswebb3-listados.b3.com.br/indexStatisticsProxy/IndexCall/GetPortfolioDay/"


def extracao_ibovespa(ano_inicial, ano_final):
    """Fechamento diário do Ibovespa (pontos). Frequência nativa: diária (dias de pregão)."""

    if not (isinstance(ano_inicial, int) and isinstance(ano_final, int)) or ano_inicial > ano_final:
        raise ValueError("Anos inválidos.")

    linhas = []
    for ano in range(ano_inicial, ano_final + 1):
        linhas += _baixar_ano(ano)

    if not linhas:
        raise ValueError("A B3 não retornou dados para o período informado.")
    return pd.DataFrame(linhas, columns=["data", "valor"]).sort_values("data").reset_index(drop=True)


def _baixar_ano(ano):
    # A B3 recebe os parâmetros como JSON em base64 no caminho; json.dumps garante que nada vira código de rota
    parametros = json.dumps({"language": "pt-br", "index": "IBOV", "year": str(ano)})
    resposta = requests.get(URL_B3 + base64.b64encode(parametros.encode()).decode(), timeout=30)
    resposta.raise_for_status()

    try:
        corpo = resposta.json()
    except ValueError:
        raise ValueError("A B3 não retornou JSON.") from None

    resultados = corpo.get("results") if isinstance(corpo, dict) else None
    if not isinstance(resultados, list):
        raise ValueError("A resposta da B3 possui formato inesperado.")

    # Tabela "dia x mês": linha = dia (1..31), rateValue1..12 = fechamento de cada mês; dia sem pregão = None
    linhas = []
    for item in resultados:
        dia = item.get("day")
        for mes in range(1, 13):
            texto = item.get(f"rateValue{mes}")
            if not texto:
                continue
            data = pd.Timestamp(year=ano, month=mes, day=dia)
            linhas.append((data, _numero_br(texto)))
    return linhas


def _numero_br(texto):
    """'128.481,02' -> 128481.02 (ponto de milhar, vírgula decimal)."""
    return float(texto.replace(".", "").replace(",", "."))
