import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

import pandas as pd
import requests

URL_RSS = "https://agenciabrasil.ebc.com.br/rss/economia/feed.xml"
LIMITE_BYTES = 2_000_000
# O servidor devolve 500 para o User-Agent padrão "python-requests"; um UA genérico (sem dado pessoal) resolve
HEADERS = {"User-Agent": "bfmi-estudo/1.0"}


def extracao_noticias(url=URL_RSS):
    """Manchetes de economia (RSS). Frequência: evento (sem agregação temporal)."""

    resposta = requests.get(url, headers=HEADERS, timeout=30)
    resposta.raise_for_status()
    return ler_rss(resposta.content)


def ler_rss(conteudo):
    # XML externo é entrada não confiável: limita tamanho e recusa DTD/entidades
    # (bloqueia "billion laughs" e XXE). Um feed RSS legítimo não usa DOCTYPE.
    if len(conteudo) > LIMITE_BYTES:
        raise ValueError("Feed RSS grande demais.")
    if b"<!DOCTYPE" in conteudo.upper() or b"<!ENTITY" in conteudo.upper():
        raise ValueError("Feed RSS com DTD/entidades recusado.")

    try:
        raiz = ET.fromstring(conteudo)
    except ET.ParseError:
        raise ValueError("O feed não é um XML válido.") from None

    noticias = []
    for item in raiz.iter("item"):
        titulo = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        # O link vai virar <a href> no app: só http(s), nunca "javascript:..."
        if not titulo or not link.startswith(("https://", "http://")):
            continue
        try:
            data = parsedate_to_datetime(item.findtext("pubDate") or "")
        except (TypeError, ValueError):
            data = None
        noticias.append({"data": data, "titulo": titulo, "link": link})

    if not noticias:
        raise ValueError("O feed não trouxe notícias válidas.")
    return pd.DataFrame(noticias)
