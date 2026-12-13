"""Motor de monitoramento: detecta movimentos atípicos nos indicadores mensais.

Atípico = |z-score| >= Z_PADRAO contra a janela móvel dos 24 meses ANTERIORES
(shift(1): o mês avaliado não entra na própria média -> sem vazamento do futuro),
ou valor fora de um limite definido pelo usuário.
"""

import json
import os
import tempfile
from pathlib import Path

import pandas as pd

from src.agente.guarda_sql import DB_PADRAO, conectar_leitura

RAIZ = Path(__file__).resolve().parents[2]
HISTORICO_PADRAO = RAIZ / "data" / "eventos" / "historico.json"
JANELA, MIN_PERIODOS, Z_PADRAO = 24, 12, 2.0

# coluna -> (rótulo, tipo). "variacao": z do próprio valor; "nivel": z da diferença mensal.
INDICADORES = {
    "ipca_mensal": ("IPCA mensal (%)", "variacao"),
    "igpm_mensal": ("IGP-M mensal (%)", "variacao"),
    "dolar_var_mensal": ("Dólar – variação mensal (%)", "variacao"),
    "ibov_var_mensal": ("Ibovespa – variação mensal (%)", "variacao"),
    "selic_meta": ("Selic meta (% a.a.)", "nivel"),
    "ipca_12m": ("IPCA 12 meses (%)", "nivel"),
    "juro_real_ex_post": ("Juro real ex-post (%)", "nivel"),
    "dolar_medio": ("Dólar médio (R$)", "nivel"),
    "ibc_br": ("IBC-Br (índice)", "nivel"),
    "desemprego": ("Desemprego (%)", "nivel"),
}


def carregar_series(caminho_db=DB_PADRAO) -> pd.DataFrame:
    """Uma linha por mês, uma coluna por indicador (macro + Ibovespa)."""
    cols = ", ".join(f"m.{c}" for c in INDICADORES if c != "ibov_var_mensal")
    sql = (f"SELECT m.mes, {cols}, i.ibov_var_mensal FROM macro_mensal m "
           "LEFT JOIN ibovespa_mensal i USING (mes) ORDER BY m.mes")
    with conectar_leitura(caminho_db) as con:
        df = con.execute(sql).df()
    return df.set_index("mes")


def zscores(series: pd.DataFrame) -> pd.DataFrame:
    """z de cada indicador contra os 24 meses anteriores (sem look-ahead)."""
    out = {}
    for col, (_, tipo) in INDICADORES.items():
        if col not in series:
            continue
        s = series[col] if tipo == "variacao" else series[col].diff()
        hist = s.shift(1).rolling(JANELA, min_periods=MIN_PERIODOS)
        std = hist.std().where(lambda x: x > 0)  # std 0 (ex.: Selic parada) -> z indefinido, não infinito
        out[col] = (s - hist.mean()) / std
    return pd.DataFrame(out, index=series.index)


def detectar(series: pd.DataFrame, limites: dict | None = None, z_min: float = Z_PADRAO) -> list[dict]:
    """Lista de eventos. limites = {coluna: (min|None, max|None)} sobre o valor observado."""
    limites = limites or {}
    z = zscores(series)
    eventos = []
    for col in z.columns:
        lo, hi = limites.get(col, (None, None))
        for mes, zv in z[col].items():
            valor = series.at[mes, col]
            if pd.isna(valor):
                continue
            motivos = []
            if pd.notna(zv) and abs(zv) >= z_min:
                motivos.append(f"|z| = {abs(zv):.1f} ≥ {z_min}")
            if lo is not None and valor < lo:
                motivos.append(f"abaixo do limite {lo}")
            if hi is not None and valor > hi:
                motivos.append(f"acima do limite {hi}")
            if motivos:
                eventos.append({
                    "indicador": col, "rotulo": INDICADORES[col][0], "mes": str(pd.Timestamp(mes).date()),
                    "valor": round(float(valor), 4), "z": None if pd.isna(zv) else round(float(zv), 2),
                    "motivos": motivos,
                })
    return sorted(eventos, key=lambda e: e["mes"], reverse=True)


def contexto(evento: dict, series: pd.DataFrame, caminho_db=DB_PADRAO) -> dict:
    """Evidências para os agentes: outros indicadores no mesmo mês + notícias do mês."""
    mes = pd.Timestamp(evento["mes"])
    z = zscores(series)
    relacionados = []
    for col in INDICADORES:
        if col == evento["indicador"] or col not in series or mes not in series.index:
            continue
        v, zv = series.at[mes, col], z.at[mes, col]
        if pd.notna(v):
            relacionados.append({"indicador": INDICADORES[col][0], "valor": round(float(v), 4),
                                 "z": None if pd.isna(zv) else round(float(zv), 2)})
    fim = mes + pd.offsets.MonthBegin(1)
    with conectar_leitura(caminho_db) as con:
        noticias = con.execute(
            "SELECT CAST(data AS DATE)::VARCHAR AS data, titulo FROM noticias "
            "WHERE data >= ? AND data < ? ORDER BY data LIMIT 20", [mes, fim]).fetchall()
    janela = series.loc[:mes, evento["indicador"]].tail(13)
    return {
        "evento": evento,
        "historico_13m": {str(pd.Timestamp(k).date()): round(float(v), 4) for k, v in janela.dropna().items()},
        "relacionados": relacionados,
        "noticias": [{"data": d, "titulo": t} for d, t in noticias],
    }


def carregar_historico(caminho=HISTORICO_PADRAO) -> list[dict]:
    try:
        return json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def salvar_historico(novos: list[dict], caminho=HISTORICO_PADRAO) -> list[dict]:
    """Mescla por (indicador, mes) -> o arquivo cresce no máximo 1 linha por indicador/mês."""
    caminho = Path(caminho)
    por_chave = {(e["indicador"], e["mes"]): e for e in carregar_historico(caminho)}
    por_chave.update({(e["indicador"], e["mes"]): e for e in novos})
    todos = sorted(por_chave.values(), key=lambda e: e["mes"], reverse=True)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    # escrita atômica: grava em arquivo temporário e troca; uma queda no meio não corrompe o histórico
    fd, tmp = tempfile.mkstemp(dir=caminho.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(todos, f, ensure_ascii=False, indent=1)
    os.replace(tmp, caminho)
    return todos
