"""Cotações do dia (intradiário, 5 min) pelo endpoint público de gráficos do Yahoo Finance, com reservas sem chave.

Se o Yahoo bloquear o servidor: B3 (Ibovespa; futuros de dólar e S&P 500), AwesomeAPI (câmbio, bitcoin) e Kraken (bitcoin).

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
# Reservas sem chave quando o Yahoo bloqueia o servidor (Brent ainda não tem)
RESERVA_B3 = "https://cotacao.b3.com.br/mds/api/v1/DailyFluctuationHistory/"  # a própria bolsa, endpoint do site
RESERVA = "https://economia.awesomeapi.com.br/json/"
KRAKEN = "https://api.kraken.com/0/public/OHLC"
MESES = "FGHJKMNQUVXZ"  # letra do mês de vencimento dos futuros na B3 (jan..dez)


def _futuro(raiz, hoje=None):
    """Código do contrato futuro mais negociado agora (ex.: WDOF27 = mini dólar de jan/2027).

    shortcut: regra de calendário simplificada (ignora feriado no dia da virada); se a B3 mudar, ler a lista de vencimentos.
    """
    hoje = hoje or pd.Timestamp.now(tz="America/Sao_Paulo")
    if raiz == "WDO":  # mini dólar: o líquido é sempre o do mês seguinte
        mes, ano = hoje.month % 12 + 1, hoje.year + (hoje.month == 12)
    else:  # ISP (S&P 500): trimestral (mar/jun/set/dez), vence perto do dia 15
        mes, ano = -(-hoje.month // 3) * 3, hoje.year
        if hoje.month == mes and hoje.day > 15:
            mes += 3
        if mes > 12:
            mes, ano = mes - 12, ano + 1
    return f"{raiz}{MESES[mes - 1]}{ano % 100:02d}"


# Ordem de tentativa depois do Yahoo; B3 primeiro onde der, porque é a fonte que a nuvem comprovadamente alcança
RESERVAS = {
    "^BVSP": [lambda: _cotacao_b3("IBOV")],
    "USDBRL=X": [lambda: _cotacao_reserva("USD-BRL"), lambda: _cotacao_b3(_futuro("WDO"), divisor=1000)],
    "EURBRL=X": [lambda: _cotacao_reserva("EUR-BRL")],
    "^GSPC": [lambda: _cotacao_b3(_futuro("ISP"))],
    "BTC-USD": [lambda: _cotacao_reserva("BTC-USD"), lambda: _cotacao_kraken()],
}


def cotacao(ticker):
    """Preço atual, variação (%) contra o fechamento anterior, hora da última negociação e série do dia."""
    if ticker not in ATIVOS.values():
        raise ValueError("Ticker fora da lista permitida.")
    try:
        return _cotacao_yahoo(ticker)
    except (requests.RequestException, ValueError) as erro:
        # Nuvem bloqueada costuma vir como erro HTTP OU como resposta 200 sem os dados; nos dois casos, reservas
        ultimo = erro
    for reserva in RESERVAS.get(ticker, []):
        try:
            return reserva()
        except (requests.RequestException, ValueError) as erro:
            # Log do servidor: diz QUAL reserva caiu (só ticker fixo e tipo do erro)
            print(f"[tempo real] reserva de {ticker} falhou: {type(erro).__name__}: {erro}", flush=True)
            ultimo = erro
    raise ultimo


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


def _cotacao_b3(simbolo, divisor=1):
    """Último pregão direto da B3 (pontos a cada 30 s, horário de Brasília). Futuro de dólar vem em R$ por US$ 1.000."""
    resposta = requests.get(RESERVA_B3 + simbolo, headers=CABECALHO, timeout=10)
    resposta.raise_for_status()
    try:
        pregao = resposta.json()["TradgFlr"]
        pontos = pregao["scty"]["lstQtn"]
        serie = pd.DataFrame({"hora": pd.to_datetime([f'{pregao["date"]} {p["dtTm"]}' for p in pontos]),
                              "valor": [float(p["closPric"]) / divisor for p in pontos]})
        # Índice traz a variação oficial; no futuro o campo vem 0, então medimos contra a abertura do dia
        variacao = float(pontos[-1]["prcFlcn"]) if simbolo == "IBOV" else (serie["valor"].iloc[-1] / serie["valor"].iloc[0] - 1) * 100
    except (ValueError, KeyError, IndexError, TypeError, ZeroDivisionError):
        raise ValueError("Resposta da B3 em formato inesperado.") from None
    serie["hora"] = serie["hora"].dt.tz_localize("America/Sao_Paulo")
    preco = serie["valor"].iloc[-1]
    if not (math.isfinite(preco) and math.isfinite(variacao)):
        raise ValueError("Cotação inválida.")
    return {"preco": preco, "variacao": variacao, "hora": serie["hora"].iloc[-1], "serie": serie}


def _cotacao_kraken():
    """Bitcoin em US$ pela Kraken (velas de 5 min, 24 h por dia); variação contra 24 h atrás."""
    resposta = requests.get(KRAKEN, params={"pair": "XBTUSD", "interval": 5}, headers=CABECALHO, timeout=10)
    resposta.raise_for_status()
    try:
        velas = resposta.json()["result"]["XXBTZUSD"]  # erro da Kraken vem 200 com "result" ausente -> KeyError
        serie = pd.DataFrame({"hora": pd.to_datetime([int(v[0]) for v in velas], unit="s", utc=True),
                              "valor": [float(v[4]) for v in velas]})  # v[4] = fechamento da vela
        serie["hora"] = serie["hora"].dt.tz_convert("America/Sao_Paulo")
        preco = serie["valor"].iloc[-1]
        anterior = serie.loc[serie["hora"] <= serie["hora"].iloc[-1] - pd.Timedelta("24h"), "valor"].iloc[-1]
    except (ValueError, KeyError, IndexError, TypeError):
        raise ValueError("Resposta da Kraken em formato inesperado.") from None
    if not (math.isfinite(preco) and math.isfinite(anterior) and anterior > 0):
        raise ValueError("Cotação inválida.")
    serie = serie[serie["hora"].dt.date == serie["hora"].iloc[-1].date()].reset_index(drop=True)
    return {"preco": preco, "variacao": (preco / anterior - 1) * 100, "hora": serie["hora"].iloc[-1], "serie": serie}
