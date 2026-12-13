"""Cotações do dia (intradiário, 5 min) pelo endpoint público de gráficos do Yahoo Finance.

Bolsas chegam com atraso de ~15 min (regra das bolsas para dados gratuitos); câmbio e cripto, quase ao vivo.
shortcut: endpoint não oficial e sem contrato, pode mudar ou bloquear; se quebrar, trocar por API paga (ex.: brapi).
"""
import math

import pandas as pd
import requests

# Dois servidores do mesmo endpoint: se um recusar (ex.: 429 para IPs de nuvem), tentamos o outro
URLS = ("https://query1.finance.yahoo.com/v8/finance/chart/", "https://query2.finance.yahoo.com/v8/finance/chart/")
CABECALHO = {"User-Agent": "bfmi-estudo/1.0"}
# Lista fixa: o ticker vai no caminho da URL, então só aceitamos os nossos (nada vindo do visitante)
ATIVOS = {
    "Ibovespa": "^BVSP",
    "Dólar (R$)": "USDBRL=X",
    "Euro (R$)": "EURBRL=X",
    "S&P 500": "^GSPC",
    "Petróleo Brent (US$)": "BZ=F",
    "Bitcoin (US$)": "BTC-USD",  # Yahoo não tem par BTC-BRL (404)
}


def cotacao(ticker):
    """Preço atual, variação (%) contra o fechamento anterior, hora da última negociação e série do dia."""
    if ticker not in ATIVOS.values():
        raise ValueError("Ticker fora da lista permitida.")

    for url in URLS:
        try:
            resposta = requests.get(url + ticker, params={"range": "5d", "interval": "5m"}, headers=CABECALHO, timeout=10)
            resposta.raise_for_status()
            break
        except requests.RequestException:
            if url == URLS[-1]:
                raise
    try:
        resultado = resposta.json()["chart"]["result"][0]
        meta = resultado["meta"]
        preco, anterior = float(meta["regularMarketPrice"]), float(meta["chartPreviousClose"])
    except (ValueError, KeyError, IndexError, TypeError):
        raise ValueError("Resposta do Yahoo em formato inesperado.") from None
    if not (math.isfinite(preco) and math.isfinite(anterior) and anterior > 0):
        raise ValueError("Cotação inválida.")

    fuso = "America/Sao_Paulo"
    horas = resultado.get("timestamp") or []
    precos = (((resultado.get("indicators") or {}).get("quote") or [{}])[0].get("close")) or []
    if len(horas) != len(precos):  # série incoerente: mostramos só o preço atual
        horas, precos = [], []
    serie = pd.DataFrame({"hora": pd.to_datetime(horas, unit="s", utc=True).tz_convert(fuso),
                          "valor": pd.Series(precos, dtype=float)}).dropna()
    # Pedimos 5 dias porque "1d" às vezes volta vazio (fim de semana, outro servidor, Brent); mostramos só o último pregão
    if not serie.empty:
        serie = serie[serie["hora"].dt.date == serie["hora"].iloc[-1].date()].reset_index(drop=True)
    return {
        "preco": preco,
        "variacao": (preco / anterior - 1) * 100,
        "hora": pd.Timestamp(meta.get("regularMarketTime", 0), unit="s", tz="UTC").tz_convert(fuso),
        "serie": serie,
    }
