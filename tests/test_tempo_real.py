import pytest

from src.extracao import tempo_real


class Resposta:
    def __init__(self, dados):
        self.dados = dados

    def raise_for_status(self):
        pass

    def json(self):
        if isinstance(self.dados, Exception):
            raise self.dados
        return self.dados


def yahoo(horas, fechamentos, preco=110.0, anterior=100.0):
    return {"chart": {"result": [{
        "meta": {"regularMarketPrice": preco, "chartPreviousClose": anterior, "regularMarketTime": 1765000000},
        "timestamp": horas,
        "indicators": {"quote": [{"close": fechamentos}]},
    }]}}


def falso(monkeypatch, dados):
    monkeypatch.setattr(tempo_real.requests, "get", lambda *a, **k: Resposta(dados))


def test_cotacao_valida(monkeypatch):
    falso(monkeypatch, yahoo([1765000000, 1765000300, 1765000600], [101.0, None, 110.0]))
    r = tempo_real.cotacao("^BVSP")
    assert r["preco"] == 110.0
    assert r["variacao"] == pytest.approx(10.0)
    assert r["serie"]["valor"].tolist() == [101.0, 110.0]  # buraco (None) descartado
    assert str(r["hora"].tz) == "America/Sao_Paulo"


def test_ticker_fora_da_lista_nem_chama_a_rede(monkeypatch):
    def explode(*a, **k):
        raise AssertionError("não devia chamar a rede")
    monkeypatch.setattr(tempo_real.requests, "get", explode)
    with pytest.raises(ValueError):
        tempo_real.cotacao("../../outra-coisa")


@pytest.mark.parametrize("dados", [ValueError("não é JSON"), {"chart": {"result": []}}, {"x": 1}])
def test_resposta_malformada_vira_value_error(monkeypatch, dados):
    falso(monkeypatch, dados)
    with pytest.raises(ValueError):
        tempo_real.cotacao("^BVSP")


def test_preco_anterior_zero_e_invalido(monkeypatch):
    falso(monkeypatch, yahoo([], [], anterior=0))
    with pytest.raises(ValueError):
        tempo_real.cotacao("^BVSP")


def test_serie_incoerente_fica_vazia(monkeypatch):
    falso(monkeypatch, yahoo([1765000000, 1765000300], [101.0]))
    r = tempo_real.cotacao("^BVSP")
    assert r["serie"].empty and r["preco"] == 110.0
