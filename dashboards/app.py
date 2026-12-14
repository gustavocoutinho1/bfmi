"""Dashboard Streamlit do BFMI.  Rodar da raiz:  streamlit run dashboards/app.py

Só lê o DuckDB (conexão read_only + sem acesso externo, via guarda_sql).
Exceção: a página Tempo real busca cotações (lista fechada de ativos) com cache de 60 s no servidor.
IA só com a chave do próprio visitante (BYOK) ou Ollama local: o servidor não tem chave.
"""
import html
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # permite "from src..." ao rodar via streamlit

import pandas as pd
import plotly.express as px
import streamlit as st

from src.agente.guarda_sql import DB_PADRAO, conectar_leitura
from src.agente.limite import Limitador
from src.eventos import motor
from src.extracao.noticias import imagem_noticia
from src.extracao.tempo_real import ATIVOS, cotacao

AZUL, LARANJA = "#257de0", "#f47230"  # positivo / negativo
px.defaults.color_discrete_sequence = [AZUL, LARANJA, "#6b7a8f"]

INDICADORES = {
    "Selic meta (% a.a.)": "selic_meta",
    "IPCA mensal (%)": "ipca_mensal",
    "IPCA 12 meses (%)": "ipca_12m",
    "Juro real ex-post (%)": "juro_real_ex_post",
    "Dólar médio (R$)": "dolar_medio",
    "IGP-M mensal (%)": "igpm_mensal",
    "IBC-Br (índice)": "ibc_br",
    "Desemprego (%)": "desemprego",
}
KPIS = [("Selic meta", "selic_meta", "% a.a."), ("IPCA 12 meses", "ipca_12m", "%"),
        ("Dólar médio", "dolar_medio", "R$"), ("Desemprego", "desemprego", "%")]
PROVEDORES_UI = {"Groq (grátis)": "groq", "Anthropic": "anthropic", "Ollama (local)": "ollama"}

PAGINAS = ["Macro", "Mercado", "Tempo real", "PIB", "Notícias", "Eventos", "Agente", "Ajuda"]
# Paleta por tema. O escuro é o tema nativo (.streamlit/config.toml); o claro é sobreposto por CSS,
# porque trocar o tema do Streamlit pelo código muda o config global = o tema de TODOS os visitantes.
TEMAS = {
    "Escuro": dict(fundo="#0b1017", painel="#0e141d", card="#121a25", borda="#1e2937", texto="#e6ebf2",
                   sub="#8a97aa", grade="#1a2330", hover="#16202d", sombra="rgba(0,0,0,.35)"),
    "Claro": dict(fundo="#f5f7fa", painel="#ffffff", card="#ffffff", borda="#e2e8f0", texto="#0f172a",
                  sub="#5b6678", grade="#edf1f6", hover="#eef2f7", sombra="rgba(15,23,42,.06)"),
}
DESCRICOES = {
    "Macro": "Juros, inflação, câmbio, atividade e emprego: séries mensais do BCB e do IBGE.",
    "Mercado": "Ibovespa: fechamento e variação mensal.",
    "Tempo real": "Cotações ao vivo de bolsas, câmbio, commodities e cripto. Atualiza a cada 60 s.",
    "PIB": "Variação trimestral do Produto Interno Bruto (IBGE).",
    "Notícias": "Últimas manchetes econômicas coletadas por RSS.",
    "Eventos": "Detecção de movimentos atípicos nas séries (z-score) e explicação por IA.",
    "Agente": "Pergunte em português: o agente consulta o banco só com SELECT.",
    "Ajuda": "Como obter sua chave de IA e como o projeto funciona.",
}
# Fontes do sistema: carregar Google Fonts revelaria o IP de cada visitante a terceiros.
CSS = """<style>
html, body, .stApp {font-family: -apple-system, "Segoe UI", "Inter", Roboto, "Helvetica Neue", Arial, sans-serif;
  -webkit-font-smoothing: antialiased;}
.stApp {background: %(fundo)s;}
#MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDecoration"] {display: none;}
.block-container {padding-top: 3.6rem; padding-bottom: 3rem; max-width: 1240px;}  /* header fixo do Streamlit (~3.75rem) cobria o título */
/* números alinhados em coluna: essencial em painel financeiro */
[data-testid="stMetricValue"], [data-testid="stMetricDelta"], .bfmi-card .preco, .bfmi-pill, .bfmi-card .hora {font-variant-numeric: tabular-nums;}
[data-testid="stSidebar"] {background: %(painel)s; border-right: 1px solid %(borda)s;}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {padding-top: 1.2rem;}
[data-testid="stSidebar"] hr {margin: 14px 0; border-color: %(borda)s;}
/* Navegação: esconde a bolinha do radio e transforma cada opção num item de menu */
[data-testid="stSidebar"] [role="radiogroup"] {gap: 2px;}
[data-testid="stSidebar"] [role="radiogroup"] label > div:first-child {display: none;}
[data-testid="stSidebar"] [role="radiogroup"] label {width: 100%%; margin: 0; padding: 7px 12px; border-radius: 6px;
  cursor: pointer; transition: background .12s, color .12s; border-left: 2px solid transparent;}
[data-testid="stSidebar"] [role="radiogroup"] label:hover {background: %(hover)s;}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {background: %(hover)s; border-left-color: #3b82f6;}
[data-testid="stSidebar"] [role="radiogroup"] label p {font-size: .9rem; color: %(sub)s;}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {color: %(texto)s; font-weight: 600;}
[data-testid="stSidebar"] [role="radiogroup"][aria-orientation="horizontal"] label,
[data-testid="stSidebar"] [role="radiogroup"]:has(label:nth-child(2):last-child) label {width: auto; flex: 1; text-align: center;
  border-left: 0; justify-content: center;}
[data-testid="stSidebar"] [role="radiogroup"]:has(label:nth-child(2):last-child) {gap: 2px; background: %(fundo)s;
  border: 1px solid %(borda)s; border-radius: 8px; padding: 3px; flex-wrap: nowrap;}
.bfmi-secao {font-size: .68rem; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: %(sub)s;
  padding: 0 12px; margin: 6px 0 8px;}
.block-container .bfmi-secao {padding: 0; margin: 1.6rem 0 .7rem;}
/* Marca */
.bfmi-marca {display: flex; align-items: center; gap: 10px; padding: 0 12px;}
.bfmi-logo {width: 30px; height: 30px; border-radius: 7px; background: linear-gradient(135deg, #3b82f6, #1d4ed8);
  color: #fff; font-weight: 700; font-size: .95rem; display: grid; place-items: center; letter-spacing: -.02em;}
.bfmi-marca b {display: block; font-size: .98rem; color: %(texto)s; letter-spacing: .02em;}
.bfmi-marca small {display: block; font-size: .72rem; color: %(sub)s;}
.bfmi-rodape {font-size: .74rem; color: %(sub)s; padding: 0 12px; line-height: 1.55;}
.bfmi-rodape a {color: %(sub)s; text-decoration: none; border-bottom: 1px dotted %(sub)s;}
/* Cabeçalho da página */
.bfmi-top {display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; padding: 0 0 18px;
  margin-bottom: 1.6rem; border-bottom: 1px solid %(borda)s;}
.bfmi-eyebrow {font-size: .7rem; font-weight: 600; letter-spacing: .1em; text-transform: uppercase; color: #3b82f6; margin-bottom: 6px;}
.bfmi-top h1 {font-size: 1.75rem; font-weight: 650; margin: 0; padding: 0; line-height: 1.25; color: %(texto)s; letter-spacing: -.02em;}
.bfmi-top p {margin: 6px 0 0; color: %(sub)s; font-size: .92rem;}
.bfmi-tag {font-size: .74rem; font-weight: 500; color: %(sub)s; border: 1px solid %(borda)s; border-radius: 6px;
  padding: 4px 10px; white-space: nowrap;}
/* Cartões (KPIs nativos + cotações) */
[data-testid="stMetric"], .bfmi-card, [data-testid="stPlotlyChart"] {background: %(card)s; border: 1px solid %(borda)s;
  border-radius: 10px; box-shadow: 0 1px 2px %(sombra)s;}
[data-testid="stMetric"] {padding: 14px 18px;}
[data-testid="stPlotlyChart"] {padding: 6px 8px;}
[data-testid="stMetricLabel"] p {font-size: .74rem; font-weight: 500; letter-spacing: .03em; text-transform: uppercase; color: %(sub)s;}
[data-testid="stMetricValue"] {font-size: 1.6rem; font-weight: 600; letter-spacing: -.01em;}
.stButton button, [data-testid="stFormSubmitButton"] button {border-radius: 8px; font-weight: 500;}
[data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div {border-radius: 8px;}
.bfmi-grade {display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 12px; margin-bottom: 1rem;}
.bfmi-card {padding: 14px 16px;}
.bfmi-card .nome {font-size: .74rem; font-weight: 500; letter-spacing: .03em; text-transform: uppercase; color: %(sub)s;}
.bfmi-card .linha {display: flex; align-items: baseline; justify-content: space-between; gap: 8px; margin: 6px 0 4px;}
.bfmi-card .preco {font-size: 1.45rem; font-weight: 600; color: %(texto)s; letter-spacing: -.01em;}
.bfmi-card .hora {font-size: .72rem; color: %(sub)s;}
.bfmi-pill {display: inline-block; font-size: .76rem; font-weight: 600; border-radius: 5px; padding: 2px 7px;}
.bfmi-pill.alta {background: rgba(37,125,224,.14); color: #3b8ee8;}
.bfmi-pill.baixa {background: rgba(244,114,48,.14); color: #f47230;}
/* Feed de notícias estilo Instagram: uma coluna central de posts */
.bfmi-feed {max-width: 540px; margin: 0 auto; display: flex; flex-direction: column; gap: 22px;}
.bfmi-post {background: %(card)s; border: 1px solid %(borda)s; border-radius: 12px; overflow: hidden; box-shadow: 0 1px 2px %(sombra)s;}
.bfmi-post .topo {display: flex; align-items: center; gap: 10px; padding: 12px 14px;}
.bfmi-post .avatar {width: 34px; height: 34px; border-radius: 50%%; padding: 2px;
  background: linear-gradient(45deg, #f59e0b, #ef4444, #a855f7);}
.bfmi-post .avatar span {display: grid; place-items: center; width: 100%%; height: 100%%; border-radius: 50%%;
  background: %(card)s; color: %(texto)s; font-weight: 700; font-size: .8rem; border: 2px solid %(card)s;}
.bfmi-post .quem b {display: block; font-size: .85rem; color: %(texto)s;}
.bfmi-post .quem small {font-size: .72rem; color: %(sub)s;}
.bfmi-post .arte {aspect-ratio: 1 / 1; display: flex; align-items: flex-end; padding: 28px;
  background: linear-gradient(160deg, #1d4ed8 0%%, #0b1017 100%%);}
.bfmi-post .arte p {margin: 0; color: #fff; font-size: 1.45rem; font-weight: 700; line-height: 1.3; letter-spacing: -.01em;}
.bfmi-post img {display: block; width: 100%%; aspect-ratio: 1 / 1; object-fit: cover;}
.bfmi-post .legenda {padding: 12px 14px 14px;}
.bfmi-post .legenda p {margin: 0 0 8px; color: %(texto)s; font-size: .95rem; line-height: 1.45;}
.bfmi-post .legenda p b {margin-right: 6px;}
.bfmi-post .legenda a {font-size: .85rem; font-weight: 600; color: #3b82f6; text-decoration: none;}
</style>"""
CSS_CLARO = """<style>
.stApp, [data-testid="stHeader"] {background: %(fundo)s; color: %(texto)s;}
.stApp h1, .stApp h2, .stApp h3, .stApp p, .stApp label, .stApp li, [data-testid="stCaptionContainer"] {color: %(texto)s;}
[data-testid="stMetricValue"] {color: %(texto)s;}
[data-baseweb="select"] > div, [data-baseweb="input"], [data-baseweb="textarea"], .stApp input, .stApp textarea,
[data-baseweb="popover"] ul, [data-baseweb="popover"] li {background: %(card)s !important; color: %(texto)s !important;}
.stButton button {background: %(card)s; color: %(texto)s; border-color: %(borda)s;}
[data-testid="stExpander"] details {background: %(card)s; border-color: %(borda)s;}
/* shortcut: a tabela (canvas) segue o tema nativo escuro; inverter cores a deixa clara. Upgrade: Streamlit >=1.46 com [theme.light]. */
[data-testid="stDataFrame"] {filter: invert(1) hue-rotate(180deg);}
</style>"""


def links_seguros(df: pd.DataFrame) -> pd.DataFrame:
    """Mantém só links http(s): bloqueia javascript:, data: etc. vindos do RSS."""
    return df[df["link"].str.match(r"https?://", case=False, na=False)]


ARTES = ["#1d4ed8", "#7c3aed", "#0f766e", "#b45309", "#be123c", "#0369a1"]


def card_noticia(data, titulo: str, link: str, imagem: str | None = None) -> str:
    """Um 'post' de feed. Título e link vêm do RSS (terceiros): tudo passa por html.escape.
    `imagem` é um data URI já gerado no servidor (ou None -> fundo em gradiente com o título)."""
    site = (urlparse(link).hostname or "").removeprefix("www.")
    quando = pd.Timestamp(data).strftime("%d/%m/%Y · %H:%M") if pd.notna(data) else ""
    e = html.escape
    if imagem and imagem.startswith("data:image/jpeg;base64,"):
        foto = f'<img src="{e(imagem)}" alt="" loading="lazy">'
    else:
        arte = ARTES[sum(map(ord, site)) % len(ARTES)]
        foto = (f'<div class="arte" style="background: linear-gradient(160deg, {arte} 0%, #0b1017 100%)">'
                f'<p>{e(titulo)}</p></div>')
    return (f'<div class="bfmi-post"><div class="topo"><div class="avatar"><span>{e(site[:1].upper() or "?")}</span></div>'
            f'<div class="quem"><b>{e(site or "fonte")}</b><small>{e(quando)}</small></div></div>{foto}'
            f'<div class="legenda"><p><b>{e(site or "fonte")}</b>{e(titulo)}</p>'
            f'<a href="{e(link)}" target="_blank" rel="noopener noreferrer">Ler matéria →</a></div></div>')


@st.cache_data(ttl=6 * 3600, show_spinner="Carregando as fotos das matérias…")
def imagens(links: tuple) -> list:
    # Em paralelo: 50 páginas uma a uma levariam ~1 min; o cache evita refazer a cada visita
    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(imagem_noticia, links))


@st.cache_data(ttl=3600)
def consultar(sql: str) -> pd.DataFrame:
    # SQL fixo escrito por nós; a entrada do usuário só escolhe coluna de um dict fechado.
    with conectar_leitura(DB_PADRAO) as con:
        return con.execute(sql).df()


@st.cache_data(ttl=60, show_spinner=False)
def cotacao_cache(ticker: str):
    # Cache compartilhado: no máximo 1 chamada por ativo/minuto ao provedor, não importa quantos visitantes.
    try:
        return cotacao(ticker)
    except Exception as erro:  # rede/formato: o card mostra "indisponível" em vez de derrubar a página
        # Vai para os logs do servidor (Manage app → logs): só tipo do erro e ticker fixo, nada do visitante
        print(f"[tempo real] {ticker}: {type(erro).__name__}: {erro}", flush=True)
        return None


@st.fragment(run_every=60)
def pagina_tempo_real():
    st.markdown('<div class="bfmi-secao">Cotações agora</div>', unsafe_allow_html=True)
    cards = []
    for nome, ticker in ATIVOS.items():
        c = cotacao_cache(ticker)
        if c is None:
            corpo = '<div class="preco">—</div><div class="hora">indisponível no momento</div>'
        else:
            classe = "alta" if c["variacao"] >= 0 else "baixa"
            corpo = (f'<div class="linha"><span class="preco">{c["preco"]:,.2f}</span>'
                     f'<span class="bfmi-pill {classe}">{c["variacao"]:+.2f}%</span></div>'
                     f'<div class="hora">último negócio {c["hora"]:%d/%m %H:%M}</div>')
        cards.append(f'<div class="bfmi-card"><div class="nome">{html.escape(nome)}</div>{corpo}</div>')
    # Só texto nosso + números formatados entram no HTML; o nome passa por html.escape mesmo sendo fixo.
    st.markdown(f'<div class="bfmi-grade">{"".join(cards)}</div>', unsafe_allow_html=True)
    st.markdown('<div class="bfmi-secao">Intradiário</div>', unsafe_allow_html=True)
    nome = st.selectbox("Ativo", list(ATIVOS))
    c = cotacao_cache(ATIVOS[nome])
    if c is not None and not c["serie"].empty:
        fig = px.line(c["serie"], x="hora", y="valor", title=f"{nome}: pregão de {c['serie']['hora'].iloc[-1]:%d/%m}")
        fig.update_traces(line_color=AZUL if c["variacao"] >= 0 else LARANJA, line_width=2)
        st.plotly_chart(estilo(fig), use_container_width=True)
    elif c is None:
        st.warning("Não foi possível falar com a fonte de cotações agora (o Yahoo às vezes bloqueia servidores "
                   "de nuvem, e as reservas também falharam). Tentamos de novo a cada 60 s.")
    else:
        st.info(f"Sem negociações hoje para este ativo. Último negócio: {c['hora']:%d/%m %H:%M}.")
    st.caption("Fonte: Yahoo Finance (endpoint público, não oficial); reservas: B3, AwesomeAPI e Kraken. Bolsas com ~15 min de atraso; câmbio e "
               "cripto quase em tempo real. Na reserva da B3, dólar e S&P 500 vêm do contrato futuro (variação contra a abertura). Atualiza a cada 60 s. Não é recomendação de investimento.")


@st.cache_data(ttl=3600)
def series_eventos() -> pd.DataFrame:
    return motor.carregar_series(DB_PADRAO)


def estilo(fig):
    cor = TEMAS[st.session_state.get("tema", "Escuro")]
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color=cor["sub"],
                      xaxis_title=None, yaxis_title=None, hovermode="x unified", margin=dict(l=8, r=8, t=48, b=8),
                      font=dict(family="-apple-system, Segoe UI, Roboto, sans-serif", size=12),
                      title=dict(font=dict(size=14, color=cor["texto"]), x=0.01, xanchor="left"),
                      hoverlabel=dict(bgcolor=cor["card"], bordercolor=cor["borda"], font_color=cor["texto"]))
    fig.update_xaxes(showgrid=False, linecolor=cor["borda"], ticks="outside", tickcolor=cor["borda"])
    fig.update_yaxes(gridcolor=cor["grade"], zeroline=False)
    return fig


def grafico_linha(df, x, y, titulo):
    fig = px.line(df, x=x, y=y, title=titulo)
    fig.update_traces(line_width=2)
    return estilo(fig)


def barras_sinal(df, x, y, titulo):
    fig = px.bar(df, x=x, y=y, title=titulo)
    fig.update_traces(marker_color=[AZUL if v >= 0 else LARANJA for v in df[y].fillna(0)])
    return estilo(fig)


@st.cache_resource
def limitador() -> Limitador:
    return Limitador()  # um só para o servidor inteiro: o limite vale entre sessões


def liberado() -> bool:
    """Aplica o cooldown por visitante (IP; sem IP, a sessão) e avisa quando bloqueia."""
    visitante = st.context.ip_address or st.session_state.setdefault("_visitante", uuid.uuid4().hex)
    espera = limitador().tentar(visitante)
    if espera:
        st.warning(f"Aguarde {espera} s antes da próxima requisição. "
                   "Insistir durante a espera (10 tentativas) bloqueia por 3 minutos.")
    return not espera


def credencial(chave_widget: str):
    """Seletor de provedor + chave. A chave fica só na memória da sessão: nunca vai para disco nem logs."""
    c1, c2 = st.columns([1, 2])
    provedor = PROVEDORES_UI[c1.selectbox("Provedor de IA", list(PROVEDORES_UI), key=f"prov_{chave_widget}")]
    chave = None
    if provedor != "ollama":
        chave = c2.text_input("Sua chave de API", type="password", key=f"key_{chave_widget}",
                              help="Obrigatória. Usada só nesta sessão e enviada só ao provedor escolhido. "
                                   "Não tem? Veja a página Ajuda (Groq é grátis).").strip() or None
    return provedor, chave


def kpis():
    df = consultar("SELECT mes, selic_meta, ipca_12m, dolar_medio, desemprego FROM macro_mensal ORDER BY mes")
    for coluna_st, (rotulo, col, unid) in zip(st.columns(len(KPIS)), KPIS):
        s = df[["mes", col]].dropna()
        if len(s) < 2:
            continue
        atual, ant = s[col].iloc[-1], s[col].iloc[-2]
        valor = f"R$ {atual:.2f}" if unid == "R$" else f"{atual:.2f} {unid}"
        # inverse: alta de juros/inflação/desemprego aparece em laranja
        coluna_st.metric(f"{rotulo} · {s['mes'].iloc[-1]:%m/%Y}", valor, f"{atual - ant:+.2f}", delta_color="inverse")


def aba_eventos():
    st.markdown("Detecta movimentos atípicos (|z| sobre janela móvel de 24 meses) ou limites que você definir, "
                "e envia o evento a três agentes: **Quantitativo → Pesquisador → Inteligência Financeira**.")
    series = series_eventos()
    with st.expander("Configurar detecção", expanded=False):
        z_min = st.slider("Sensibilidade (|z| mínimo)", 1.5, 4.0, 2.0, 0.1)
        st.caption("Limites opcionais por indicador (sobre o valor observado). Vazio = sem limite.")
        limites = {}
        for col, (rotulo, _) in motor.INDICADORES.items():
            a, b, c = st.columns([2, 1, 1])
            a.write(rotulo)
            lo = b.number_input("mín", value=None, key=f"lo_{col}", label_visibility="collapsed", placeholder="mín")
            hi = c.number_input("máx", value=None, key=f"hi_{col}", label_visibility="collapsed", placeholder="máx")
            if lo is not None or hi is not None:
                limites[col] = (lo, hi)

    eventos = motor.detectar(series, limites, z_min)
    m1, m2 = st.columns(2)
    m1.metric("Eventos detectados", len(eventos))
    m2.metric("Mês mais recente com evento", eventos[0]["mes"][:7] if eventos else "—")

    if not eventos:
        st.info("Nenhum evento com esses parâmetros.")
        return
    tabela = pd.DataFrame(eventos).assign(motivos=lambda d: d["motivos"].str.join("; "))
    st.dataframe(tabela[["mes", "rotulo", "valor", "z", "motivos"]], hide_index=True, use_container_width=True,
                 height=280, column_config={"rotulo": "Indicador", "mes": "Mês"})

    st.subheader("Análise manual")
    opcoes = {f"{e['mes'][:7]} · {e['rotulo']} · z={e['z']}": e for e in eventos}
    evento = opcoes[st.selectbox("Evento", list(opcoes))]
    ctx = motor.contexto(evento, series, DB_PADRAO)
    c1, c2 = st.columns([3, 2])
    hist = pd.DataFrame(list(ctx["historico_13m"].items()), columns=["mes", "valor"])
    c1.plotly_chart(grafico_linha(hist, "mes", "valor", f"{evento['rotulo']}: 13 meses até o evento"),
                    use_container_width=True)
    rel = pd.DataFrame(ctx["relacionados"])
    if not rel.empty:
        c2.dataframe(rel.sort_values("z", key=abs, ascending=False), hide_index=True, use_container_width=True,
                     height=330, column_config={"indicador": "Indicador relacionado (mesmo mês)"})
    if not ctx["noticias"]:
        st.caption("Sem notícias na base para este mês: o relatório deve indicar incerteza maior.")

    st.subheader("Investigar com IA")
    st.caption("O relatório traz evidências, contexto e hipóteses com nível de incerteza; não afirma causalidade.")
    provedor, chave = credencial("eventos")
    if st.button("Investigar com IA", type="primary"):
        if provedor != "ollama" and not chave:
            st.warning("Cole sua chave de API (veja a página Ajuda).")
        elif liberado():
            from src.agente.investigacao import investigar  # import tardio: SDKs são opcionais
            with st.spinner("Agentes trabalhando (3 chamadas)..."):
                try:
                    # guarda na sessão: reruns do Streamlit não refazem (nem recobram) as chamadas
                    st.session_state["investigacao"] = (evento, investigar(ctx, provedor, chave))
                except (RuntimeError, ValueError) as e:
                    st.warning(str(e))
    salvo = st.session_state.get("investigacao")
    if salvo and salvo[0] == evento:
        r = salvo[1]
        st.markdown(r["relatorio"])
        with st.expander("Analista Quantitativo"):
            st.markdown(r["quant"])
        with st.expander("Pesquisador de Mercado (fatos × hipóteses)"):
            st.markdown(r["pesquisador"])


def aba_ajuda():
    st.markdown("""
#### Como conseguir sua chave gratuita da Groq
1. Acesse **console.groq.com** e entre com Google, GitHub ou e-mail.
2. No menu lateral, abra **API Keys** e clique em **Create API Key**.
3. Dê um nome (ex.: `bfmi`), confirme e **copie a chave** (começa com `gsk_`). Ela só aparece uma vez.
4. Cole no campo **Sua chave de API** das abas *Eventos* ou *Agente*, com o provedor **Groq (grátis)**.

#### O que acontece com a sua chave
- Fica **só na memória desta sessão** do navegador: não é salva em disco, banco ou log.
- É enviada **apenas** ao provedor escolhido. Fechou a aba, ela some.
- O plano gratuito da Groq tem limites por minuto/dia; se aparecer "limite atingido", espere um pouco.
- Para revogar: console.groq.com → API Keys → lixeira ao lado da chave. Revogue se achar que vazou.

#### Alternativa sem chave: Ollama (só rodando o projeto na sua máquina)
1. Instale em **ollama.com/download**.
2. No terminal: `ollama pull llama3.1`
3. Escolha **Ollama (local)** como provedor. Nada sai do seu computador.

#### Sobre os relatórios
Os agentes descrevem **associações**, não causas. Cada relatório traz *Evidências*, *Contexto*,
*Possíveis explicações* e *Nível de incerteza*. Use como ponto de partida para investigação, não como conclusão.
""")


def main():
    st.set_page_config(page_title="BFMI · Inteligência Macro Brasil", page_icon="📊", layout="wide")
    with st.sidebar:
        st.markdown('<div class="bfmi-marca"><div class="bfmi-logo">B</div>'
                    '<div><b>BFMI</b><small>Inteligência Macro Brasil</small></div></div>', unsafe_allow_html=True)
        st.divider()
        st.markdown('<div class="bfmi-secao">Painéis</div>', unsafe_allow_html=True)
        pagina = st.radio("Navegação", PAGINAS, label_visibility="collapsed")
        st.divider()
        st.markdown('<div class="bfmi-secao">Configurações</div>', unsafe_allow_html=True)
        tema = st.radio("Tema", list(TEMAS), horizontal=True, key="tema")
        st.divider()
        st.markdown('<div class="bfmi-rodape">Fontes: BCB, IBGE, B3, CVM<br>Contato: <a href="mailto:gustavo.coutinho396@gmail.com">'
                    'gustavo.coutinho396@gmail.com</a></div>', unsafe_allow_html=True)
    # CSS fixo nosso, só com cores da tabela TEMAS; nada do usuário passa por unsafe_allow_html
    st.markdown(CSS % TEMAS[tema] + (CSS_CLARO % TEMAS[tema] if tema == "Claro" else ""), unsafe_allow_html=True)
    st.markdown('<div class="bfmi-top"><div><div class="bfmi-eyebrow">Brazilian Financial &amp; Macroeconomic Intelligence</div>'
                f'<h1>{html.escape(pagina)}</h1><p>{html.escape(DESCRICOES[pagina])}</p></div>'
                '<span class="bfmi-tag">Dados públicos · BYOK</span></div>', unsafe_allow_html=True)
    if not Path(DB_PADRAO).exists():
        st.error("Banco não encontrado. Rode `python run_bcb.py` e `python run_fontes.py` primeiro.")
        return
    if pagina != "Tempo real":  # Tempo real mostra só cotações ao vivo; macro mensal ali poluía a tela
        kpis()
    if pagina == "Macro":
        rotulo = st.selectbox("Indicador", list(INDICADORES))
        col = INDICADORES[rotulo]  # whitelist: nunca interpolar texto livre em SQL
        df = consultar(f"SELECT mes, {col} FROM macro_mensal ORDER BY mes")
        st.plotly_chart(grafico_linha(df, "mes", col, rotulo), use_container_width=True)
        st.caption("Correlação entre indicadores não implica causalidade.")

    elif pagina == "Tempo real":
        pagina_tempo_real()

    elif pagina == "Mercado":
        df = consultar("SELECT mes, ibov_fechamento, ibov_var_mensal FROM ibovespa_mensal ORDER BY mes")
        st.plotly_chart(grafico_linha(df, "mes", "ibov_fechamento", "Ibovespa: fechamento mensal (pontos)"),
                        use_container_width=True)
        st.plotly_chart(barras_sinal(df, "mes", "ibov_var_mensal", "Ibovespa: variação mensal (%)"),
                        use_container_width=True)

    elif pagina == "PIB":
        df = consultar("SELECT trimestre, pib_var_trim FROM pib_trimestral ORDER BY trimestre")
        st.plotly_chart(barras_sinal(df, "trimestre", "pib_var_trim", "PIB: variação trimestral (%)"),
                        use_container_width=True)

    elif pagina == "Notícias":
        df = links_seguros(consultar("SELECT data, titulo, link FROM noticias ORDER BY data DESC LIMIT 50"))
        # Só links http(s) chegam aqui (links_seguros); sem imagens de terceiros, que revelariam o IP do visitante.
        fotos = imagens(tuple(df["link"]))
        cards = "".join(card_noticia(r.data, r.titulo, r.link, f) for r, f in zip(df.itertuples(), fotos))
        st.markdown(f'<div class="bfmi-feed">{cards}</div>' if cards else "", unsafe_allow_html=True)
        if not cards:
            st.info("Nenhuma notícia no banco ainda.")

    elif pagina == "Eventos":
        aba_eventos()

    elif pagina == "Agente":
        provedor, chave = credencial("agente")
        pergunta = st.text_input("Pergunta", max_chars=500)
        if st.button("Perguntar") and pergunta.strip():
            if provedor == "ollama":
                st.warning("O agente SQL usa ferramentas e roda só com Groq ou Anthropic.")
            elif not chave:
                st.warning("Cole sua chave de API (veja a página Ajuda).")
            elif liberado():
                from src.agente.agente import perguntar  # import tardio: o SDK é opcional
                with st.spinner("Consultando..."):
                    try:
                        st.markdown(perguntar(pergunta, provedor=provedor, chave=chave))
                    except (RuntimeError, ValueError) as e:
                        st.warning(str(e))

    elif pagina == "Ajuda":
        aba_ajuda()


if __name__ == "__main__":
    main()
