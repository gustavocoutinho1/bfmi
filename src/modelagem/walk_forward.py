"""Validação temporal sem vazamento: cada previsão usa só o passado."""
import numpy as np
import pandas as pd
from scipy import stats


def walk_forward(X: pd.DataFrame, y: pd.Series, criar_modelo, inicio_teste: int) -> pd.Series:
    """Janela expansiva: para cada mês i >= inicio_teste, treina em [0, i) e prevê i.

    criar_modelo() deve devolver um modelo NOVO (sklearn-like) a cada chamada,
    para que nenhum estado de um passo vaze para o seguinte.
    """
    if not X.index.equals(y.index):
        raise ValueError("X e y precisam do mesmo índice.")
    if not 0 < inicio_teste < len(y):
        raise ValueError("inicio_teste precisa deixar pelo menos 1 mês de treino e 1 de teste.")
    previsoes = {}
    for i in range(inicio_teste, len(y)):
        modelo = criar_modelo().fit(X.iloc[:i], y.iloc[:i])
        previsoes[y.index[i]] = float(modelo.predict(X.iloc[[i]])[0])
    return pd.Series(previsoes, name="previsao")


def diebold_mariano(erros_a: pd.Series, erros_b: pd.Series) -> tuple[float, float]:
    """Teste DM (h=1, perda quadrática). H0: os dois modelos têm o mesmo erro esperado.

    Estatística negativa => A erra menos que B. Devolve (estatística, p-valor bicaudal).
    """
    d = np.asarray(erros_a, dtype=float) ** 2 - np.asarray(erros_b, dtype=float) ** 2
    if len(d) < 3 or d.std(ddof=1) == 0:
        raise ValueError("Diferenças de perda insuficientes para o teste.")
    estat = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
    return float(estat), float(2 * stats.norm.sf(abs(estat)))
