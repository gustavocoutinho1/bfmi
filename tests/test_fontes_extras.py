from unittest.mock import Mock, patch

import pandas as pd
import pytest

from src.extracao.b3 import _numero_br, extracao_ibovespa
from src.extracao.cvm import extracao_cadastro_cvm
from src.extracao.ibge import extracao_pib_trimestral
from src.extracao.noticias import ler_rss


def _resposta(json=None, content=None):
    r = Mock()
    r.raise_for_status.return_value = None
    r.json.return_value = json
    r.content = content
    return r


# ---------- IBGE ----------
@patch("src.extracao.ibge.requests.get")
def test_pib_pula_cabecalho_e_converte_trimestre(mock_get):
    mock_get.return_value = _resposta(json=[
        {"V": "Valor", "D3C": "Trimestre (Código)"},  # cabeçalho do SIDRA
        {"V": "0.3", "D3C": "202601"},
        {"V": "...", "D3C": "202602"},  # ausente -> descartado
        {"V": "-0.4", "D3C": "202603"},
    ])
    df = extracao_pib_trimestral()
    assert list(df["data"]) == [pd.Timestamp("2026-01-01"), pd.Timestamp("2026-07-01")]
    assert list(df["valor"]) == [0.3, -0.4]


@patch("src.extracao.ibge.requests.get")
def test_pib_resposta_sem_estrutura(mock_get):
    mock_get.return_value = _resposta(json=[{"V": "Valor"}, {"x": 1}])
    with pytest.raises(ValueError, match="estrutura"):
        extracao_pib_trimestral()


# ---------- B3 ----------
def test_numero_br():
    assert _numero_br("128.481,02") == 128481.02


@patch("src.extracao.b3.requests.get")
def test_ibovespa_tabela_dia_por_mes(mock_get):
    mock_get.return_value = _resposta(json={"results": [
        {"day": 2, "rateValue1": "100,50", "rateValue2": None},
        {"day": 31, "rateValue1": "1.000,00", "rateValue2": None},
    ]})
    df = extracao_ibovespa(2024, 2024)
    assert list(df["data"]) == [pd.Timestamp("2024-01-02"), pd.Timestamp("2024-01-31")]
    assert list(df["valor"]) == [100.5, 1000.0]


def test_ibovespa_anos_invalidos():
    with pytest.raises(ValueError):
        extracao_ibovespa(2025, 2024)


# ---------- CVM ----------
@patch("src.extracao.cvm.requests.get")
def test_cvm_descarta_dados_pessoais(mock_get):
    csv = ("CNPJ_CIA;DENOM_SOCIAL;CD_CVM;SIT;DT_REG;SETOR_ATIV;UF;RESP;EMAIL_RESP;TEL_RESP\n"
           "00.000.000/0001-91;BANCO X;001023;ATIVO;1977-07-20;Bancos;DF;Fulano;f@x.com;9999\n")
    mock_get.return_value = _resposta(content=csv.encode("latin1"))
    df = extracao_cadastro_cvm()
    assert "EMAIL_RESP" not in df.columns and "RESP" not in df.columns
    assert df.loc[0, "CD_CVM"] == "001023"  # zero à esquerda preservado


# ---------- Notícias (RSS) ----------
RSS_OK = b"""<?xml version="1.0"?><rss><channel>
<item><title>Selic sobe</title><link>https://agenciabrasil.ebc.com.br/a</link>
<pubDate>Fri, 12 Dec 2025 10:00:00 -0300</pubDate></item>
<item><title>Golpe</title><link>javascript:alert(1)</link></item>
</channel></rss>"""


def test_rss_descarta_link_inseguro():
    df = ler_rss(RSS_OK)
    assert list(df["titulo"]) == ["Selic sobe"]


def test_rss_recusa_entidades():
    bomba = b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaa">]><rss>&a;</rss>'
    with pytest.raises(ValueError, match="DTD"):
        ler_rss(bomba)


def test_rss_recusa_feed_gigante():
    with pytest.raises(ValueError, match="grande"):
        ler_rss(b"x" * 2_000_001)
