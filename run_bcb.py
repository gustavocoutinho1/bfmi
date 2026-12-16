import sys
from datetime import date
from pathlib import Path

import duckdb
import requests

from src.extracao.bcb import extracao_sgs_serie
from src.armazenamento.armazenamento_csv import salvar_csv
from src.armazenamento.armazenamento_duckdb import carregar_duckdb, restaurar_brutos
from src.config.indicadores import INDICADORES_BCB
from src.transformacao.validacao import validar_dataframe

DATA_INICIAL = "01/01/2012"  # PNAD Contínua (desemprego) começa em 2012
DATA_FINAL = date.today().strftime("%d/%m/%Y")  # sempre até hoje: a cada execução entram os meses novos
CAMINHO_DB = "data/analytics/bfmi.duckdb"
CAMINHO_MENSAL = "data/processado/macro_mensal.csv"


def caminho_raw(nome):
    return f"data/raw/{nome}.csv"


def main():
    """Atualiza as séries do BCB e devolve os nomes das que falharam."""

    # O banco pode ser mais novo que data/raw (a coleta diária roda no GitHub): ele é a "versão anterior"
    restaurar_brutos({nome: caminho_raw(nome) for nome in INDICADORES_BCB}, CAMINHO_DB)
    falhas = []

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
            falhas.append(nome)
            continue

        resultado = validar_dataframe(df)

        if resultado["aprovado"]:
            salvar_csv(df, caminho_raw(nome))
            print(f"{indicador['nome']}: aprovado e armazenado.")
        else:
            print(f"{indicador['nome']}: reprovado. Armazenamento bloqueado.")
            print(resultado)
            falhas.append(nome)

    # Carrega o que existe em data/raw (inclusive a última versão boa de uma série reprovada agora)
    arquivos = {
        nome: caminho_raw(nome)
        for nome in INDICADORES_BCB
        if Path(caminho_raw(nome)).exists()
    }
    if len(arquivos) < len(INDICADORES_BCB):
        print("Faltam séries brutas: base analítica não atualizada.")
        return falhas

    carregar_duckdb(arquivos, CAMINHO_DB)
    with duckdb.connect(CAMINHO_DB, read_only=True) as con:
        salvar_csv(con.sql("SELECT * FROM macro_mensal").df(), CAMINHO_MENSAL)
    print(f"Base mensal integrada salva em {CAMINHO_MENSAL}.")
    return falhas


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
