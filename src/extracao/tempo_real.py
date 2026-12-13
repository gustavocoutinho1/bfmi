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
# Reservas sem chave quando o Yahoo bloqueia o servidor (S&P 500 e Brent ainda não têm)
RESERVA_B3 = "https://cotacao.b3.com.br/mds/api/v1/DailyFluctuationHistory/IBOV"  # a própria bolsa, endpoint do site
RESERVA = "https://economia.awesomeapi.com.br/json/"
PARES_RESERVA = {"USDBRL=X": "USD-BRL", "EURBRL=X": "EUR-BRL", "BTC-USD": "BTC-USD"}


def cotacao(ticker):
    """Preço atual, variação (%) contra o fechamento anterior, hora da última negociação e série do dia."""
    if ticker not in ATIVOS.values():
        raise ValueError("Ticker fora da lista permitida.")
    try:
        return _cotacao_yahoo(ticker)
    except (requests.RequestException, ValueError):
        # Nuvem bloqueada costuma vir como erro HTTP OU como resposta 200 sem os dados; nos dois casos, reserva
        if ticker == "^BVSP":
            return _cotacao_b3()
        if ticker in PARES_RESERVA:
            return _cotacao_reserva(PARES_RESERVA[ticker])
        raise


def _cotacao_yahoo(ticker):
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


def _cotacao_reserva(par):
    """Mesmo formato de cotacao(), a partir das últimas 60 cotações da AwesomeAPI (mais recente primeiro)."""
    resposta = requests.get(RESERVA + par + "/60", headers=CABECALHO, timeout=10)
    resposta.raise_for_status()
    try:
        dados = resposta.json()
        preco, variacao = float(dados[0]["bid"]), float(dados[0]["pctChange"])
        serie = pd.DataFrame({"hora": pd.to_datetime([int(d["timestamp"]) for d in dados], unit="s", utc=True),
                              "valor": [float(d["bid"]) for d in dados]})
    except (ValueError, KeyError, IndexError, TypeError):
        raise ValueError("Resposta da AwesomeAPI em formato inesperado.") from None
    if not (math.isfinite(preco) and math.isfinite(variacao)):
        raise ValueError("Cotação inválida.")
    serie["hora"] = serie["hora"].dt.tz_convert("America/Sao_Paulo")
    serie = serie.sort_values("hora")
    serie = serie[serie["hora"].dt.date == serie["hora"].iloc[-1].date()].reset_index(drop=True)
    return {"preco": preco, "variacao": variacao, "hora": serie["hora"].iloc[-1], "serie": serie}


def _cotacao_b3():
    """Ibovespa do último pregão direto da B3 (pontos a cada 30 s, horário de Brasília)."""
    resposta = requests.get(RESERVA_B3, headers=CABECALHO, timeout=10)
    resposta.raise_for_status()
    try:
        pregao = resposta.json()["TradgFlr"]
        pontos = pregao["scty"]["lstQtn"]
        serie = pd.DataFrame({"hora": pd.to_datetime([f'{pregao["date"]} {p["dtTm"]}' for p in pontos]),
                              "valor": [float(p["closPric"]) for p in pontos]})
        variacao = float(pontos[-1]["prcFlcn"])
    except (ValueError, KeyError, IndexError, TypeError):
        raise ValueError("Resposta da B3 em formato inesperado.") from None
    serie["hora"] = serie["hora"].dt.tz_localize("America/Sao_Paulo")
    preco = serie["valor"].iloc[-1]
    if not (math.isfinite(preco) and math.isfinite(variacao)):
        raise ValueError("Cotação inválida.")
    return {"preco": preco, "variacao": variacao, "hora": serie["hora"].iloc[-1], "serie": serie}
