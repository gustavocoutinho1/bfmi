from unittest.mock import patch

import duckdb
import pandas as pd
import requests

import run_fontes


def test_coleta_em_maquina_limpa_preserva_o_banco(tmp_path):
    """Como no GitHub Actions: só o banco existe, uma fonte cai e as notícias novas vêm em outro fuso."""
    db = tmp_path / "bfmi.duckdb"
    with duckdb.connect(str(db)) as con:
        for tabela in ("pib", "ibovespa"):
            con.execute(f"CREATE TABLE {tabela} AS SELECT DATE '2024-01-01' AS data, 1.5 AS valor")
        con.execute("CREATE TABLE cvm_cadastro AS SELECT '001234' AS CD_CVM, NULL::VARCHAR AS SIT")
        con.execute(
            "CREATE TABLE noticias AS SELECT TIMESTAMPTZ '2024-01-01 09:00:00-03:00' AS data, "
            "'antiga' AS titulo, 'https://a' AS link"
        )

    def fora_do_ar():
        raise requests.ConnectionError("fora do ar")

    serie = pd.DataFrame({"data": pd.to_datetime(["2024-01-01", "2024-04-01"]), "valor": [1.5, 2.5]})
    nova = pd.DataFrame({
        "data": [pd.Timestamp("2024-01-02 10:00:00+00:00")], "titulo": ["nova"], "link": ["https://b"],
    })
    fontes = {
        "pib": (lambda: serie, True),
        "ibovespa": (fora_do_ar, True),
        "cvm_cadastro": (fora_do_ar, False),
        "noticias": (lambda: nova, False),
    }
    with patch.object(run_fontes, "FONTES", fontes), \
         patch.object(run_fontes, "CAMINHO_DB", str(db)), \
         patch.object(run_fontes, "caminho_raw", lambda nome: str(tmp_path / "raw" / f"{nome}.csv")):
        falhas = run_fontes.main()

    assert falhas == ["ibovespa", "cvm_cadastro"]
    with duckdb.connect(str(db), read_only=True) as con:
        noticias = con.execute("SELECT link, epoch(data) FROM noticias ORDER BY link").fetchall()
        assert noticias == [("https://a", 1704110400.0), ("https://b", 1704189600.0)]
        assert con.execute("SELECT CD_CVM, SIT FROM cvm_cadastro").fetchall() == [("001234", None)]
        assert con.execute("SELECT count(*) FROM pib").fetchone() == (2,)
        assert con.execute("SELECT count(*) FROM ibovespa").fetchone() == (1,)
