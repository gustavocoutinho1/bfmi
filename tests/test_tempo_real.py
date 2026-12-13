import pandas as pd
import pytest
import requests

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


def test_servidor_reserva_quando_o_primeiro_recusa(monkeypatch):
    chamadas = []

    def get(url, **k):
        chamadas.append(url)
        if "query1" in url:
            raise requests.HTTPError("429 Too Many Requests")
        return Resposta(yahoo([1765000000], [100.0]))

    monkeypatch.setattr(tempo_real.requests, "get", get)
    assert tempo_real.cotacao("^BVSP")["preco"] == 110.0  # preço padrão do helper yahoo()
    assert len(chamadas) == 2 and "query2" in chamadas[1]


def test_os_dois_servidores_falham_propaga_erro(monkeypatch):
    def get(url, **k):
        raise requests.ConnectionError("sem rede")

    monkeypatch.setattr(tempo_real.requests, "get", get)
    with pytest.raises(requests.RequestException):
        tempo_real.cotacao("^BVSP")


def test_serie_mostra_so_o_ultimo_pregao(monkeypatch):
    dia = 86400
    falso(monkeypatch, yahoo([1765000000, 1765000000 + dia, 1765000300 + dia], [90.0, 101.0, 110.0]))
    assert tempo_real.cotacao("^BVSP")["serie"]["valor"].tolist() == [101.0, 110.0]


def test_yahoo_bloqueado_usa_awesomeapi_para_cambio(monkeypatch):
    def get(url, **k):
        if "yahoo" in url:
            raise requests.HTTPError("429 Too Many Requests")
        assert url.endswith("/USD-BRL/60")
        return Resposta([{"bid": "5.75", "pctChange": "-0.5", "timestamp": "1765000300"},
                         {"bid": "5.70", "pctChange": "-1.0", "timestamp": "1765000000"}])

    monkeypatch.setattr(tempo_real.requests, "get", get)
    r = tempo_real.cotacao("USDBRL=X")
    assert r["preco"] == 5.75 and r["variacao"] == -0.5
    assert r["serie"]["valor"].tolist() == [5.70, 5.75]  # ordem cronológica


def test_yahoo_bloqueado_usa_b3_para_ibovespa(monkeypatch):
    def get(url, **k):
        if "yahoo" in url:
            raise requests.HTTPError("429 Too Many Requests")
        assert "b3.com.br" in url
        return Resposta({"TradgFlr": {"date": "2026-12-11", "scty": {"lstQtn": [
            {"closPric": 165000.0, "dtTm": "10:00:30", "prcFlcn": 0.1},
            {"closPric": 165174.38, "dtTm": "18:21:00", "prcFlcn": -0.24}]}}})

    monkeypatch.setattr(tempo_real.requests, "get", get)
    r = tempo_real.cotacao("^BVSP")
    assert r["preco"] == 165174.38 and r["variacao"] == -0.24
    assert f"{r['hora']:%d/%m %H:%M}" == "11/12 18:21"


def test_yahoo_200_sem_dados_tambem_usa_reserva(monkeypatch):
    def get(url, **k):
        if "yahoo" in url:
            return Resposta({"chart": {"result": None, "error": {"code": "Unauthorized"}}})
        return Resposta({"TradgFlr": {"date": "2026-12-11", "scty": {"lstQtn": [
            {"closPric": 165174.38, "dtTm": "18:21:00", "prcFlcn": -0.24}]}}})

    monkeypatch.setattr(tempo_real.requests, "get", get)
    assert tempo_real.cotacao("^BVSP")["preco"] == 165174.38


@pytest.mark.parametrize("dia, wdo, isp", [("2026-12-13", "WDOF27", "ISPZ26"), ("2026-12-20", "WDOF27", "ISPH27"),
                                           ("2027-02-10", "WDOH27", "ISPH27")])
def test_codigo_do_futuro(dia, wdo, isp):
    hoje = pd.Timestamp(dia)
    assert tempo_real._futuro("WDO", hoje) == wdo and tempo_real._futuro("ISP", hoje) == isp


def test_dolar_cai_no_futuro_da_b3_quando_yahoo_e_awesomeapi_falham(monkeypatch):
    def get(url, **k):
        if "b3.com.br" not in url:
            raise requests.HTTPError("429 Too Many Requests")
        assert "/WDO" in url
        return Resposta({"TradgFlr": {"date": "2026-12-11", "scty": {"lstQtn": [
            {"closPric": 5000.0, "dtTm": "09:00:00", "prcFlcn": 0},
            {"closPric": 5050.0, "dtTm": "18:29:00", "prcFlcn": 0}]}}})

    monkeypatch.setattr(tempo_real.requests, "get", get)
    r = tempo_real.cotacao("USDBRL=X")
    assert r["preco"] == 5.05 and r["variacao"] == pytest.approx(1.0)  # R$/US$ 1.000 -> R$; variação contra a abertura


def test_bitcoin_cai_na_kraken(monkeypatch):
    inicio = int(pd.Timestamp("2026-12-12 12:00", tz="UTC").timestamp())
    velas = [[inicio + i * 300, "0", "0", "0", str(100.0 + i), "0", "0", 1] for i in range(289)]  # 24 h de velas

    def get(url, **k):
        if "kraken" not in url:
            raise requests.ConnectionError("bloqueado")
        return Resposta({"error": [], "result": {"XXBTZUSD": velas, "last": 0}})

    monkeypatch.setattr(tempo_real.requests, "get", get)
    r = tempo_real.cotacao("BTC-USD")
    assert r["preco"] == 388.0 and r["variacao"] == pytest.approx(288.0)
