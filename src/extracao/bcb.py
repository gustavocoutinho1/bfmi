import requests
import pandas as pd
from datetime import datetime

def extracao_sgs_serie(codigo_serie, data_inicial, data_final):

    # O código entra no caminho da URL: só inteiro positivo, para impedir "432/../outra-rota"
    if isinstance(codigo_serie, bool) or not isinstance(codigo_serie, int) or codigo_serie <= 0:
        raise ValueError("codigo_serie deve ser um inteiro positivo.")

    data_incial_datetime = datetime.strptime(data_inicial, "%d/%m/%Y")
    data_final_datetime = datetime.strptime(data_final, "%d/%m/%Y")

    if data_incial_datetime > data_final_datetime:
        raise ValueError("A data inicial não pode ser posterior à data final.")

    url = (
        f"https://api.bcb.gov.br/dados/serie/"
        f"bcdata.sgs.{codigo_serie}/dados"
    )

    # O SGS recusa janelas > 10 anos em séries diárias: baixa em blocos e concatena
    data = []
    inicio = data_incial_datetime
    while inicio <= data_final_datetime:
        fim = min(inicio + pd.DateOffset(years=10) - pd.Timedelta(days=1), data_final_datetime)
        data += _baixar_janela(url, inicio, fim)
        inicio = fim + pd.Timedelta(days=1)

    if not data:
        raise ValueError("A API não retornou dados para o período informado.")

    df = pd.DataFrame(data, columns=["data", "valor"])

    df["data"] = pd.to_datetime(
        df["data"],
        format = "%d/%m/%Y"
    )

    df["valor"] = pd.to_numeric(df["valor"])

    return df


def _baixar_janela(url, inicio, fim):

    resposta = requests.get(
        url,
        params={"formato": "json", "dataInicial": inicio.strftime("%d/%m/%Y"), "dataFinal": fim.strftime("%d/%m/%Y")},
        timeout=30
    )

    resposta.raise_for_status()

    # O BCB às vezes prende uma URL em 304 sem corpo; outras datas mudam a URL e destravam
    if resposta.status_code == 304:
        # Corte no dia 1º: em série mensal, uma janela que começa no meio do mês repete o mês
        corte = (inicio + (fim - inicio) / 2).replace(day=1, hour=0)
        if corte > inicio:
            return _baixar_janela(url, inicio, corte - pd.Timedelta(days=1)) + _baixar_janela(url, corte, fim)

    # O BCB às vezes responde 200 com uma página HTML de erro: não confiar no status sozinho
    try:
        data = resposta.json()
    except ValueError:
        raise ValueError("A API não retornou JSON (instabilidade ou bloqueio no BCB).") from None

    if not isinstance(data, list):
        raise ValueError("A resposta da API possui formato inesperado.")

    if data and not all(
        isinstance(item, dict) and {"data", "valor"}.issubset(item)
        for item in data
    ):
        raise ValueError("A resposta da API não possui a estrutura esperada.")

    return data
