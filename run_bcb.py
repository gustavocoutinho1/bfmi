from datetime import date
from pathlib import Path

import duckdb
import requests

from src.extracao.bcb import extracao_sgs_serie
from src.armazenamento.armazenamento_csv import salvar_csv
from src.armazenamento.armazenamento_duckdb import carregar_duckdb
from src.config.indicadores import INDICADORES_BCB
from src.transformacao.validacao import validar_dataframe

DATA_INICIAL = "01/01/2012"  # PNAD Contínua (desemprego) começa em 2012
DATA_FINAL = date.today().strftime("%d/%m/%Y")  # sempre até hoje: a cada execução entram os meses novos
CAMINHO_DB = "data/analytics/bfmi.duckdb"
CAMINHO_MENSAL = "data/processado/macro_mensal.csv"


def caminho_raw(nome):
    return f"data/raw/{nome}.csv"


def main():

    for nome, indicador in INDICADORES_BCB.items():
        # Falha de uma série não derruba as outras; o CSV bruto anterior é preservado
        try:
            df = extracao_sgs_serie(
                codigo_serie=indicador["codigo_serie"],
                data_inicial=DATA_INICIAL,
                data_final=DATA_FINAL
            )
        except (requests.RequestException, ValueError) as erro:
            print(f"{indicador['nome']}: falha na extração ({erro}). Mantida a versão anterior.")
            continue

        resultado = validar_dataframe(df)

        if resultado["aprovado"]:
            salvar_csv(df, caminho_raw(nome))
            print(f"{indicador['nome']}: aprovado e armazenado.")
        else:
            print(f"{indicador['nome']}: reprovado. Armazenamento bloqueado.")
            print(resultado)

    # Carrega o que existe em data/raw (inclusive a última versão boa de uma série reprovada agora)
    arquivos = {
        nome: caminho_raw(nome)
        for nome in INDICADORES_BCB
        if Path(caminho_raw(nome)).exists()
    }
    if len(arquivos) < len(INDICADORES_BCB):
        print("Faltam séries brutas: base analítica não atualizada.")
        return

    carregar_duckdb(arquivos, CAMINHO_DB)
    with duckdb.connect(CAMINHO_DB, read_only=True) as con:
        salvar_csv(con.sql("SELECT * FROM macro_mensal").df(), CAMINHO_MENSAL)
    print(f"Base mensal integrada salva em {CAMINHO_MENSAL}.")


if __name__ == "__main__":
    main()
