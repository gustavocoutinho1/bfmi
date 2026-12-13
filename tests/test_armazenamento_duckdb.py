import duckdb
import pandas as pd
import pytest
from src.armazenamento.armazenamento_duckdb import carregar_duckdb


def _csv(tmp_path, nome, datas, valores):
    caminho = tmp_path / f"{nome}.csv"
    pd.DataFrame({"data": pd.to_datetime(datas), "valor": valores}).to_csv(caminho, index=False)
    return caminho


@pytest.fixture
def base(tmp_path):
    meses = pd.date_range("2024-01-01", periods=13, freq="MS")
    arquivos = {
        # Selic diária: muda no meio do mês -> a view deve pegar o valor do fim do mês
        "selic_meta": _csv(tmp_path, "selic", list(meses) + ["2024-01-20"], [10.0] * 13 + [11.0]),
        "ipca": _csv(tmp_path, "ipca", meses, [1.0] * 13),
        "dolar_ptax": _csv(tmp_path, "dolar", meses, [5.0] * 12 + [5.5]),
        "igpm": _csv(tmp_path, "igpm", meses, [0.5] * 13),
        # IBC-Br atrasado: último mês ainda não divulgado
        "ibc_br": _csv(tmp_path, "ibc", meses[:-1], [100.0] * 12),
        "desemprego": _csv(tmp_path, "desemprego", meses, [7.0] * 13),
    }
    db = tmp_path / "teste.duckdb"
    carregar_duckdb(arquivos, db)
    with duckdb.connect(str(db), read_only=True) as con:
        return con.sql("SELECT * FROM macro_mensal").df()


def test_view_mensal_uma_linha_por_mes(base):
    assert len(base) == 13
    assert base["mes"].is_unique


def test_selic_fim_do_mes(base):
    assert base.loc[0, "selic_meta"] == 11.0


def test_ipca_12m_composto_e_so_com_janela_completa(base):
    assert base["ipca_12m"].iloc[:11].isna().all()
    assert base["ipca_12m"].iloc[11] == pytest.approx((1.01 ** 12 - 1) * 100)


def test_variacao_dolar(base):
    assert base["dolar_var_mensal"].iloc[-1] == pytest.approx(10.0)


def test_serie_atrasada_nao_remove_o_mes(base):
    assert pd.isna(base["ibc_br"].iloc[-1])
    assert base["desemprego"].iloc[-1] == 7.0


def test_nome_tabela_malicioso_bloqueado(tmp_path):
    with pytest.raises(ValueError, match="inválido"):
        carregar_duckdb({"x; DROP TABLE ipca; --": tmp_path / "a.csv"}, tmp_path / "t.duckdb")


def test_fontes_extras_views_e_zeros_preservados(tmp_path):
    from src.armazenamento.armazenamento_duckdb import carregar_fontes_extras

    arquivos = {
        "pib": _csv(tmp_path, "pib", ["2024-01-01", "2024-04-01"], [0.8, 1.4]),
        # dois pregões em janeiro: o fechamento do mês é o do dia 31
        "ibovespa": _csv(tmp_path, "ibov", ["2024-01-02", "2024-01-31", "2024-02-29"], [130000, 100000, 110000]),
        "cvm_cadastro": tmp_path / "cvm.csv",
        "noticias": tmp_path / "noticias.csv",
    }
    pd.DataFrame({"CNPJ_CIA": ["00.000.000/0001-91"], "CD_CVM": ["001023"]}).to_csv(arquivos["cvm_cadastro"], index=False)
    pd.DataFrame({"data": ["2024-01-01"], "titulo": ["t"], "link": ["https://x"]}).to_csv(arquivos["noticias"], index=False)
    db = tmp_path / "t.duckdb"
    carregar_fontes_extras(arquivos, db)

    with duckdb.connect(str(db), read_only=True) as con:
        ibov = con.sql("SELECT * FROM ibovespa_mensal").df()
        cd_cvm = con.sql("SELECT CD_CVM FROM cvm_cadastro").fetchone()[0]
        assert con.sql("SELECT count(*) FROM pib_trimestral").fetchone()[0] == 2

    assert ibov["ibov_fechamento"].tolist() == [100000, 110000]
    assert ibov["ibov_var_mensal"].iloc[1] == pytest.approx(10.0)
    assert cd_cvm == "001023"


def test_noticias_acumulam_sem_repetir(tmp_path):
    from run_fontes import acumular_noticias

    caminho = tmp_path / "n.csv"
    pd.DataFrame({"data": ["d1"], "titulo": ["antiga"], "link": ["https://a"]}).to_csv(caminho, index=False)
    novas = pd.DataFrame({"data": ["d2", "d3"], "titulo": ["a2", "nova"], "link": ["https://a", "https://b"]})
    resultado = acumular_noticias(novas, caminho)
    assert sorted(resultado["link"]) == ["https://a", "https://b"]
