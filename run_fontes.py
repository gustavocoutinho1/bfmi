from datetime import date
from pathlib import Path

import pandas as pd
import requests

from run_bcb import CAMINHO_DB, caminho_raw
from src.armazenamento.armazenamento_csv import salvar_csv
from src.armazenamento.armazenamento_duckdb import carregar_fontes_extras
from src.extracao.b3 import extracao_ibovespa
from src.extracao.cvm import extracao_cadastro_cvm
from src.extracao.ibge import extracao_pib_trimestral
from src.extracao.noticias import extracao_noticias
from src.transformacao.validacao import validar_dataframe

FONTES = {
    "pib": (extracao_pib_trimestral, True),
    "ibovespa": (lambda: extracao_ibovespa(2012, date.today().year), True),
    # Cadastro tem campos vazios legítimos e notícias repetem datas: só séries temporais passam no validador
    "cvm_cadastro": (extracao_cadastro_cvm, False),
    "noticias": (extracao_noticias, False),
}


def acumular_noticias(novas, caminho):
    """RSS só traz as últimas notícias: junta com o histórico e remove repetidas pelo link."""
    if Path(caminho).exists():
        novas = pd.concat([pd.read_csv(caminho), novas], ignore_index=True)
    return novas.drop_duplicates(subset="link", keep="last").reset_index(drop=True)


def main():
    for nome, (extrair, serie_temporal) in FONTES.items():
        try:
            df = extrair()
        except (requests.RequestException, ValueError) as erro:
            print(f"{nome}: falha na extração ({erro}). Mantida a versão anterior.")
            continue

        if serie_temporal and not validar_dataframe(df)["aprovado"]:
            print(f"{nome}: reprovado. Armazenamento bloqueado.")
            continue

        if nome == "noticias":
            df = acumular_noticias(df, caminho_raw(nome))
        salvar_csv(df, caminho_raw(nome))
        print(f"{nome}: {len(df)} linhas armazenadas.")

    if not all(Path(caminho_raw(n)).exists() for n in FONTES):
        print("Faltam fontes brutas: views de mercado não atualizadas.")
        return

    carregar_fontes_extras({n: caminho_raw(n) for n in FONTES}, CAMINHO_DB)
    print(f"Fontes extras carregadas em {CAMINHO_DB}.")


if __name__ == "__main__":
    main()
