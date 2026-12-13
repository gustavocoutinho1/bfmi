import pandas as pd
from src.armazenamento.armazenamento_csv import salvar_csv
import pytest

def test_salvar_csv(tmp_path):
    df = pd.DataFrame({
        "data": ["01/01/2006"],
        "valor": [13.75]
    })

    diretorio_arquivo = tmp_path / "teste.csv"

    salvar_csv(df, str(diretorio_arquivo))

    assert diretorio_arquivo.exists()

def test_salvar_csv_com_entrada_invalida(tmp_path):
    diretorio_arquivo = tmp_path / "erro.csv"

    with pytest.raises(TypeError):
        salvar_csv("Isso não é um DataFrame", str(diretorio_arquivo))

def test_integracao_salvar_e_ler_csv(tmp_path):
    df = pd.DataFrame({
        "data": ["01/01/2026", "02/01/2026"],
        "valor": [13.75, 13.75]
    })

    diretorio_arquivo = tmp_path / "integracao.csv"

    salvar_csv(df, str(diretorio_arquivo))

    df_recuperado = pd.read_csv(diretorio_arquivo)

    pd.testing.assert_frame_equal(
        df,
        df_recuperado
    )