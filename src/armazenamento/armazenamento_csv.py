import pandas as pd
import os

def salvar_csv(df, caminho_arquivo):

    if not isinstance(df, pd.DataFrame):
        raise TypeError("A entrada deve ser um DataFrame do Pandas.")

    diretorio = os.path.dirname(caminho_arquivo)

    if diretorio:
        os.makedirs(diretorio, exist_ok=True)
    
    df.to_csv(caminho_arquivo, index=False)