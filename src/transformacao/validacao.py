
import pandas as pd


def validar_datas(df):
    if "data" not in df.columns:
        return None

    return int(df.duplicated(subset=["data"]).sum())


def validar_dataframe(df):

    if not isinstance(df, pd.DataFrame):
        raise TypeError("A entrada deve ser um DataFrame do Pandas.")

    valores_ausentes = df.isnull().sum()
    linhas_duplicadas = int(df.duplicated().sum())
    datas_duplicadas = validar_datas(df)
    tipos_dados = df.dtypes

    validacao_datas = (
        datas_duplicadas is None or datas_duplicadas == 0
    )

    aprovado = (
        valores_ausentes.sum() == 0
        and linhas_duplicadas == 0
        and validacao_datas
    )

    resultado = {
        "valores_ausentes": valores_ausentes.to_dict(),
        "linhas_duplicadas": linhas_duplicadas,
        "datas_duplicadas": datas_duplicadas,
        "tipos_dados": tipos_dados.astype(str).to_dict(),
        "aprovado": bool(aprovado)
    }

    return resultado
