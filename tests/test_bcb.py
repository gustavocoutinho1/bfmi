import pandas as pd
import pytest
import requests
from unittest.mock import patch, Mock
from src.extracao.bcb import extracao_sgs_serie

@patch("src.extracao.bcb.requests.get")
def test_extracao_sgs_serie(mock_get):

    mock_resposta = Mock()

    mock_resposta.json.return_value = [
        {"data": "01/01/2026", "valor": "13.75"},
        {"data": "02/01/2026", "valor": "13.75"}
    ]

    mock_resposta.raise_for_status.return_value = None

    mock_get.return_value = mock_resposta

    df = extracao_sgs_serie(
        codigo_serie= 432,
        data_inicial= "01/01/2026",
        data_final= "02/01/2026"
    )

    assert isinstance(df, pd.DataFrame)
    assert list(df.columns) == ["data", "valor"]
    assert len(df) == 2
    assert df["valor"].dtype == "float64"
    assert pd.api.types.is_datetime64_any_dtype(df["data"])

    mock_get.assert_called_once_with(
        "https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados",
        params= {
            "formato" : "json",
            "dataInicial" : "01/01/2026",
            "dataFinal" : "02/01/2026"
        },
        timeout= 30
    )

@patch("src.extracao.bcb.requests.get")
def test_extracao_sgs_serie_erro_http(mock_get):

    mock_resposta = Mock()

    mock_resposta.raise_for_status.side_effect = (
        requests.exceptions.HTTPError("Erro 500")
    )

    mock_get.return_value = mock_resposta

    with pytest.raises(requests.exceptions.HTTPError):
        extracao_sgs_serie(
            codigo_serie= 432,
            data_inicial= "01/01/2026",
            data_final= "02/01/2026"
        )

@patch("src.extracao.bcb.requests.get")
def test_extracao_sgs_serie_erro_timeout(mock_get):

    mock_get.side_effect = requests.exceptions.Timeout(
        "Tempo limite excedido"
    )

    with pytest.raises(requests.exceptions.Timeout):
        extracao_sgs_serie(
            codigo_serie= 432,
            data_inicial= "01/01/2026",
            data_final= "02/01/2026"
        )

@patch("src.extracao.bcb.requests.get")
def test_extracao_sgs_resposta_json_invalida(mock_get):

    mock_resposta = Mock()

    mock_resposta.json.return_value = {
        "erro": "Parâmetros inválidos"
    }

    mock_get.return_value = mock_resposta

    with pytest.raises(ValueError, match="formato inesperado"):
        extracao_sgs_serie(
            codigo_serie=432,
            data_inicial="01/01/2026",
            data_final="02/01/2026"
        )

def test_extracao_sgs_data_inicial_posterior():

    with pytest.raises(ValueError):
        extracao_sgs_serie(
            codigo_serie = 432,
            data_inicial = "31/12/2025",
            data_final = "01/01/2020"
        )

def test_extracao_sgs_data_invalida():

    with pytest.raises(ValueError):
        extracao_sgs_serie(
            codigo_serie = 432,
            data_inicial = "35/15/2025",
            data_final = "01/01/2026"
        )

@pytest.mark.parametrize("codigo", ["432/../../outra", "432", 0, -1, True, 4.32])
def test_extracao_sgs_codigo_invalido(codigo):

    with pytest.raises(ValueError, match="codigo_serie"):
        extracao_sgs_serie(codigo, "01/01/2026", "02/01/2026")


@patch("src.extracao.bcb.requests.get")
def test_extracao_sgs_resposta_vazia(mock_get):

    mock_get.return_value.json.return_value = []

    with pytest.raises(ValueError, match="não retornou dados"):
        extracao_sgs_serie(432, "01/01/2026", "02/01/2026")


@patch("src.extracao.bcb.requests.get")
def test_extracao_sgs_resposta_html(mock_get):
    # Status 200 com página HTML de erro no lugar do JSON
    mock_get.return_value.json.side_effect = ValueError("Expecting value")

    with pytest.raises(ValueError, match="não retornou JSON"):
        extracao_sgs_serie(432, "01/01/2026", "02/01/2026")


@patch("src.extracao.bcb.requests.get")
def test_periodo_longo_dividido_em_janelas_de_10_anos(mock_get):

    mock_resposta = Mock()
    mock_resposta.raise_for_status.return_value = None
    mock_resposta.json.side_effect = [
        [{"data": "02/01/2004", "valor": "3.0"}],
        [{"data": "02/01/2014", "valor": "2.4"}],
    ]
    mock_get.return_value = mock_resposta

    df = extracao_sgs_serie(codigo_serie=1, data_inicial="01/01/2004", data_final="31/12/2015")

    janelas = [(c.kwargs["params"]["dataInicial"], c.kwargs["params"]["dataFinal"]) for c in mock_get.call_args_list]
    assert janelas == [("01/01/2004", "31/12/2013"), ("01/01/2014", "31/12/2015")]
    assert len(df) == 2


@patch("src.extracao.bcb.requests.get")
def test_304_sem_corpo_divide_a_janela(mock_get):
    # raise_for_status() não acusa 304: sem o tratamento, a série inteira falharia
    preso = Mock(status_code=304)
    preso.json.side_effect = ValueError("Expecting value")
    mock_get.side_effect = [
        preso,
        Mock(status_code=200, **{"json.return_value": [{"data": "01/01/2026", "valor": "1.0"}]}),
        Mock(status_code=200, **{"json.return_value": [{"data": "01/03/2026", "valor": "2.0"}]}),
    ]

    df = extracao_sgs_serie(189, "01/01/2026", "30/04/2026")

    janelas = [(c.kwargs["params"]["dataInicial"], c.kwargs["params"]["dataFinal"]) for c in mock_get.call_args_list]
    assert janelas == [("01/01/2026", "30/04/2026"), ("01/01/2026", "28/02/2026"), ("01/03/2026", "30/04/2026")]
    assert df["valor"].tolist() == [1.0, 2.0]


@patch("src.extracao.bcb.requests.get")
def test_304_em_todas_as_janelas_falha(mock_get):
    mock_get.return_value = Mock(status_code=304, **{"json.side_effect": ValueError("Expecting value")})

    with pytest.raises(ValueError, match="não retornou JSON"):
        extracao_sgs_serie(189, "01/01/2012", "16/12/2026")

    assert mock_get.call_count < 20
