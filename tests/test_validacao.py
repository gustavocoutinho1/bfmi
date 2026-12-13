
import pandas as pd
import pytest
from src.transformacao.validacao import validar_dataframe


def test_validar_dataframe_com_dataframe_valido():

    df = pd.DataFrame({
        "data": pd.to_datetime(["01/01/2026", "02/01/2026"]),
        "valor": [13.75, 13.75]
    })

    resultado = validar_dataframe(df)

    assert resultado["aprovado"] is True
    assert resultado["linhas_duplicadas"] == 0
    assert resultado["datas_duplicadas"] == 0


def test_validar_dataframe_sem_coluna_data():

    df = pd.DataFrame({
        "produto": ["A", "B"],
        "valor": [100, 200]
    })

    resultado = validar_dataframe(df)

    assert resultado["aprovado"] is True
    assert resultado["datas_duplicadas"] is None


def test_validar_dataframe_com_datas_duplicadas():

    df = pd.DataFrame({
        "data": pd.to_datetime(["01/01/2026", "01/01/2026"]),
        "valor": [13.75, 14.25]
    })

    resultado = validar_dataframe(df)

    assert resultado["aprovado"] is False
    assert resultado["datas_duplicadas"] == 1


def test_validar_dataframe_com_valores_ausentes():

    df = pd.DataFrame({
        "data": pd.to_datetime(["01/01/2026", "02/01/2026"]),
        "valor": [13.75, None]
    })

    resultado = validar_dataframe(df)

    assert resultado["aprovado"] is False
    assert resultado["valores_ausentes"]["valor"] == 1


def test_validar_dataframe_com_linhas_duplicadas():

    df = pd.DataFrame({
        "data": pd.to_datetime(["01/01/2026", "01/01/2026"]),
        "valor": [13.75, 13.75]
    })

    resultado = validar_dataframe(df)

    assert resultado["aprovado"] is False
    assert resultado["linhas_duplicadas"] == 1


def test_validar_dataframe_com_entrada_invalida():

    with pytest.raises(TypeError):
        validar_dataframe("Isso não é um DataFrame")
