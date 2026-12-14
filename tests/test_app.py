from pathlib import Path

import pandas as pd
import pytest

from dashboards.app import links_seguros
from src.agente.guarda_sql import DB_PADRAO


def test_links_seguros_remove_esquemas_perigosos():
    df = pd.DataFrame({"link": ["https://g1.com/a", "javascript:alert(1)", "data:text/html,x", None, "HTTP://x.br"]})
    assert links_seguros(df)["link"].tolist() == ["https://g1.com/a", "HTTP://x.br"]


@pytest.mark.skipif(not Path(DB_PADRAO).exists(), reason="sem banco local")
def test_app_renderiza_sem_erro(monkeypatch):
    import requests
    from streamlit.testing.v1 import AppTest

    def sem_rede(*a, **k):  # teste não depende do Yahoo: página Tempo real mostra "indisponível"
        raise requests.ConnectionError("rede desligada no teste")
    monkeypatch.setattr("src.extracao.tempo_real.requests.get", sem_rede)
    at = AppTest.from_file("dashboards/app.py", default_timeout=30).run()
    assert not at.exception
    assert at.sidebar.radio[0].options == ["Macro", "Mercado", "Tempo real", "PIB", "Notícias", "Eventos", "Agente", "Ajuda"]
    assert at.sidebar.radio[1].value == "Escuro"  # escuro é o padrão
    for pagina in at.sidebar.radio[0].options:  # toda página renderiza nos dois temas
        for tema in ("Claro", "Escuro"):
            at.sidebar.radio[1].set_value(tema)
            at.sidebar.radio[0].set_value(pagina).run()
            assert not at.exception, (pagina, tema)


def test_card_noticia_escapa_conteudo_do_rss():
    from dashboards.app import card_noticia
    h = card_noticia(None, '<script>alert(1)</script>', 'https://www.g1.com/a?x="><img src=x>')
    assert "<script>" not in h and "<img" not in h
    assert "&lt;script&gt;" in h and "<b>g1.com</b>" in h


def test_card_noticia_usa_so_imagem_gerada_no_servidor():
    from dashboards.app import card_noticia
    com = card_noticia(None, "T", "https://agenciabrasil.ebc.com.br/x", "data:image/jpeg;base64,AAAA")
    assert '<img src="data:image/jpeg;base64,AAAA"' in com and "♡" not in com
    # URL externa (exporia o IP do visitante) é ignorada: cai no gradiente
    assert "<img" not in card_noticia(None, "T", "https://x.com/a", "https://evil.com/p.jpg")


def test_foto_da_noticia_seguranca():
    import io
    from PIL import Image
    from src.extracao.noticias import host_permitido, miniatura, og_imagem
    assert host_permitido("https://imagens.ebc.com.br/a.jpg")
    for ruim in ("http://imagens.ebc.com.br/a.jpg", "https://ebc.com.br.evil.com/a", "https://169.254.169.254/"):
        assert not host_permitido(ruim)
    assert og_imagem('<meta property="og:image" content="https://imagens.ebc.com.br/f.jpeg" />') == "https://imagens.ebc.com.br/f.jpeg"
    assert og_imagem("<html></html>") is None
    png = io.BytesIO(); Image.new("RGB", (1600, 800)).save(png, "PNG")
    assert miniatura(png.getvalue()).startswith("data:image/jpeg;base64,")
    import pytest
    with pytest.raises(Exception):
        miniatura(b"<svg onload=alert(1)>")
