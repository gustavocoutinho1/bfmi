import json

import duckdb
import numpy as np
import pandas as pd
import pytest

from src.eventos.motor import (INDICADORES, carregar_historico, carregar_series, contexto,
                               detectar, salvar_historico, zscores)

N = 36
PICO = 30  # índice do mês com choque sintético no dólar


@pytest.fixture
def db(tmp_path):
    rng = np.random.default_rng(0)
    meses = pd.date_range("2020-01-01", periods=N, freq="MS")
    df = pd.DataFrame({"mes": meses})
    for col in INDICADORES:
        if col != "ibov_var_mensal":
            df[col] = 10 + rng.normal(0, 0.1, N)
    df["selic_meta"] = 10.75  # constante -> std 0
    df.loc[PICO, "dolar_var_mensal"] = 25.0
    ibov = pd.DataFrame({"mes": meses, "ibov_var_mensal": rng.normal(0, 1, N)})
    caminho = tmp_path / "t.duckdb"
    con = duckdb.connect(str(caminho))
    con.execute("CREATE TABLE macro_mensal AS SELECT * FROM df")
    con.execute("CREATE TABLE ibovespa_mensal AS SELECT * FROM ibov")
    con.execute("CREATE TABLE noticias (data TIMESTAMPTZ, titulo VARCHAR, link VARCHAR)")
    con.execute("INSERT INTO noticias VALUES (?, 'Dólar dispara', 'https://x'), (?, 'Fora do mês', 'https://y')",
                [meses[PICO] + pd.Timedelta(days=5), meses[PICO] + pd.Timedelta(days=40)])
    con.close()
    return caminho


def test_detecta_pico(db):
    ev = detectar(carregar_series(db))
    assert any(e["indicador"] == "dolar_var_mensal" and e["mes"] == "2022-07-01" for e in ev)


def test_sem_look_ahead(db):
    s = carregar_series(db)
    z_curto = zscores(s.iloc[:PICO + 1])["dolar_var_mensal"].iloc[-1]
    z_longo = zscores(s)["dolar_var_mensal"].iloc[PICO]
    assert z_curto == pytest.approx(z_longo)


def test_std_zero_nao_gera_evento(db):
    s = carregar_series(db)
    assert zscores(s)["selic_meta"].isna().all()
    assert not any(e["indicador"] == "selic_meta" for e in detectar(s))


def test_limite_do_usuario(db):
    ev = detectar(carregar_series(db), limites={"selic_meta": (None, 10.0)}, z_min=99)
    sel = [e for e in ev if e["indicador"] == "selic_meta"]  # o pico do dólar (z≈150) dispara mesmo com z_min=99
    assert sel and all("acima do limite 10.0" in e["motivos"] for e in sel)


def test_contexto_relacionados_e_noticias(db):
    s = carregar_series(db)
    ev = next(e for e in detectar(s) if e["indicador"] == "dolar_var_mensal" and e["mes"] == "2022-07-01")
    ctx = contexto(ev, s, db)
    rot = [r["indicador"] for r in ctx["relacionados"]]
    assert "IPCA mensal (%)" in rot and ev["rotulo"] not in rot
    assert [n["titulo"] for n in ctx["noticias"]] == ["Dólar dispara"]
    assert len(ctx["historico_13m"]) == 13


def test_historico_dedup_e_atomico(tmp_path):
    arq = tmp_path / "h" / "historico.json"
    salvar_historico([{"indicador": "a", "mes": "2024-01-01", "z": 1}], arq)
    tudo = salvar_historico([{"indicador": "a", "mes": "2024-01-01", "z": 3},
                             {"indicador": "b", "mes": "2024-02-01", "z": 2}], arq)
    assert len(tudo) == 2 and carregar_historico(arq) == tudo
    assert next(e for e in tudo if e["indicador"] == "a")["z"] == 3
    assert not list(arq.parent.glob("*.tmp"))


def test_historico_corrompido_vira_lista_vazia(tmp_path):
    arq = tmp_path / "h.json"
    arq.write_text("{quebrado", encoding="utf-8")
    assert carregar_historico(arq) == []
    assert carregar_historico(tmp_path / "nao_existe.json") == []
