import numpy as np
import pandas as pd
import pytest
from src.modelagem.walk_forward import diebold_mariano, walk_forward


class EspiaoDeTreino:
    """Modelo falso que registra o último índice visto no treino."""
    vistos = []

    def fit(self, X, y):
        EspiaoDeTreino.vistos.append(X.index.max())
        self.media = y.mean()
        return self

    def predict(self, X):
        return np.full(len(X), self.media)


def test_walk_forward_nunca_treina_com_o_mes_previsto():
    idx = pd.date_range("2020-01-01", periods=10, freq="MS")
    X, y = pd.DataFrame({"x": range(10)}, index=idx), pd.Series(range(10), index=idx, dtype=float)
    EspiaoDeTreino.vistos = []
    prev = walk_forward(X, y, EspiaoDeTreino, inicio_teste=6)
    assert list(prev.index) == list(idx[6:])
    # treino do mês i termina em i-1: sem vazamento
    assert EspiaoDeTreino.vistos == list(idx[5:9])
    assert prev.iloc[0] == pytest.approx(np.mean(range(6)))


def test_walk_forward_rejeita_indices_diferentes():
    X = pd.DataFrame({"x": [1, 2, 3]})
    y = pd.Series([1.0, 2.0, 3.0], index=[5, 6, 7])
    with pytest.raises(ValueError):
        walk_forward(X, y, EspiaoDeTreino, inicio_teste=1)


def test_diebold_mariano_detecta_modelo_melhor():
    rng = np.random.default_rng(0)
    bom, ruim = rng.normal(0, 1, 200), rng.normal(0, 2, 200)
    estat, p = diebold_mariano(bom, ruim)
    assert estat < 0 and p < 0.01
    # dois modelos igualmente bons: não deve rejeitar H0
    estat, p = diebold_mariano(rng.normal(0, 1, 200), rng.normal(0, 1, 200))
    assert p > 0.05
