from unittest.mock import patch
import pandas as pd
import pytest
from run_bcb import main, caminho_raw
from src.config.indicadores import INDICADORES_BCB

NOMES = list(INDICADORES_BCB)


@pytest.fixture
def sem_duckdb():
    # Isola o teste do disco: não carrega o banco nem exporta o CSV mensal
    with patch("run_bcb.carregar_duckdb") as mock_carregar, \
         patch("run_bcb.duckdb"), \
         patch("run_bcb.restaurar_brutos"), \
         patch("run_bcb.Path") as mock_path:
        mock_path.return_value.exists.return_value = True
        yield mock_carregar


def test_armazenar_dados_aprovados(sem_duckdb):

    df = pd.DataFrame({
        "data": pd.to_datetime(["01/01/2025"]),
        "valor": [10.5]
    })

    with patch("run_bcb.extracao_sgs_serie", return_value=df), \
         patch("run_bcb.validar_dataframe", return_value={"aprovado": True}), \
         patch("run_bcb.salvar_csv") as mock_salvar:

        main()

    for nome in NOMES:
        mock_salvar.assert_any_call(df, caminho_raw(nome))
    sem_duckdb.assert_called_once()


@pytest.mark.parametrize("reprovado", NOMES)
def test_serie_reprovada_nao_e_armazenada(reprovado, sem_duckdb):

    dfs = {nome: pd.DataFrame({"data": [nome]}) for nome in NOMES}

    with patch("run_bcb.extracao_sgs_serie", side_effect=list(dfs.values())), \
         patch("run_bcb.validar_dataframe",
               side_effect=[{"aprovado": nome != reprovado} for nome in NOMES]), \
         patch("run_bcb.salvar_csv") as mock_salvar:

        main()

    # Compara por identidade: "==" entre DataFrames não vira bool
    salvos = {c.args[1]: c.args[0] for c in mock_salvar.call_args_list}
    assert caminho_raw(reprovado) not in salvos
    for nome in NOMES:
        if nome != reprovado:
            assert salvos[caminho_raw(nome)] is dfs[nome]


def test_sem_arquivos_brutos_nao_carrega_duckdb(sem_duckdb):

    with patch("run_bcb.extracao_sgs_serie", return_value=pd.DataFrame()), \
         patch("run_bcb.validar_dataframe", return_value={"aprovado": False}), \
         patch("run_bcb.salvar_csv"), \
         patch("run_bcb.Path") as mock_path:
        mock_path.return_value.exists.return_value = False

        main()

    sem_duckdb.assert_not_called()


def test_falha_de_extracao_nao_interrompe_outras_series(sem_duckdb):

    df = pd.DataFrame({"data": ["2025-01-01"], "valor": [1.0]})
    efeitos = [ValueError("A API não retornou JSON")] + [df] * (len(NOMES) - 1)

    with patch("run_bcb.extracao_sgs_serie", side_effect=efeitos), \
         patch("run_bcb.validar_dataframe", return_value={"aprovado": True}), \
         patch("run_bcb.salvar_csv") as mock_salvar:

        main()

    caminhos_salvos = [c.args[1] for c in mock_salvar.call_args_list]
    assert caminho_raw(NOMES[0]) not in caminhos_salvos
    for nome in NOMES[1:]:
        assert caminho_raw(nome) in caminhos_salvos
