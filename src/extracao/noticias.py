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


# --- Foto do card: o SERVIDOR busca a imagem (og:image) e a entrega embutida (data URI).
# Assim o navegador do visitante nunca fala com o site da notícia (não expõe o IP dele).
HOSTS_IMAGEM = ("ebc.com.br",)  # só o domínio da nossa fonte: o servidor não vira "proxy" para qualquer URL (SSRF)
LIMITE_PAGINA = 1_500_000
LIMITE_IMAGEM = 3_000_000


def host_permitido(url):
    from urllib.parse import urlparse
    p = urlparse(url)
    host = (p.hostname or "").lower()
    return p.scheme == "https" and any(host == h or host.endswith("." + h) for h in HOSTS_IMAGEM)


def og_imagem(pagina_html):
    """URL da imagem de capa (<meta property="og:image">) ou None."""
    import re
    m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', pagina_html, re.I)
    return m.group(1) if m else None


def _baixar(url, limite):
    # Sem seguir redirecionamentos: um redirect poderia levar para fora da lista de hosts
    r = requests.get(url, headers=HEADERS, timeout=8, stream=True, allow_redirects=False)
    r.raise_for_status()
    dados = r.raw.read(limite + 1, decode_content=True)
    if len(dados) > limite:
        raise ValueError("Conteúdo grande demais.")
    return dados


def miniatura(dados, largura=540):
    """Reabre a imagem com o Pillow e regrava como JPEG limpo e pequeno.
    Regravar descarta metadados/conteúdo escondido e recusa arquivos que não são imagem."""
    import base64
    import io
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = 40_000_000  # recusa "bombas de descompressão"
    img = Image.open(io.BytesIO(dados))
    img.thumbnail((largura, largura))
    saida = io.BytesIO()
    img.convert("RGB").save(saida, "JPEG", quality=78)
    return "data:image/jpeg;base64," + base64.b64encode(saida.getvalue()).decode()


def imagem_noticia(link):
    """data URI da foto da matéria, ou None (o card cai no fundo em gradiente). Nunca levanta erro."""
    try:
        if not host_permitido(link):
            return None
        url = og_imagem(_baixar(link, LIMITE_PAGINA).decode("utf-8", "ignore"))
        if not url or not host_permitido(url):
            return None
        return miniatura(_baixar(url, LIMITE_IMAGEM))
    except Exception:
        return None
