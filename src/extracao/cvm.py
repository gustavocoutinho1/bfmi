import io

import pandas as pd
import requests

URL_CADASTRO = "https://dados.cvm.gov.br/dados/CIA_ABERTA/CAD/DADOS/cad_cia_aberta.csv"

# Minimização de dados (LGPD): o arquivo traz nome, e-mail e telefone do diretor de RI.
# O projeto não precisa disso, então essas colunas nem chegam a ser lidas.
COLUNAS = ["CNPJ_CIA", "DENOM_SOCIAL", "CD_CVM", "SIT", "DT_REG", "SETOR_ATIV", "UF"]


def extracao_cadastro_cvm():
    """Cadastro de companhias abertas (CVM). Retrato atual, sem série temporal."""

    resposta = requests.get(URL_CADASTRO, timeout=60)
    resposta.raise_for_status()

    try:
        df = pd.read_csv(
            io.BytesIO(resposta.content), sep=";", encoding="latin1",
            usecols=COLUNAS, dtype=str,  # dtype=str: CNPJ e código CVM perdem zeros à esquerda como número
        )
    except ValueError as erro:
        raise ValueError(f"CSV da CVM fora do formato esperado: {erro}") from None

    if df.empty:
        raise ValueError("A CVM não retornou dados.")
    df["DT_REG"] = pd.to_datetime(df["DT_REG"], errors="coerce")
    return df[COLUNAS]
