"""Guarda de SQL para o agente de IA: só leitura, uma instrução, sem arquivos.

Defesa em camadas (nenhuma sozinha basta):
1. validação textual (uma instrução, começa com SELECT/WITH, sem palavras perigosas);
2. conexão DuckDB read_only=True  -> o banco recusa qualquer escrita;
3. enable_external_access=False   -> o DuckDB recusa ler/escrever arquivos e URLs;
4. LIMIT externo                  -> resposta pequena para o modelo e para a tela.
"""
import re
from pathlib import Path

import duckdb

DB_PADRAO = Path(__file__).resolve().parents[2] / "data" / "analytics" / "bfmi.duckdb"
LIMITE_LINHAS = 200

_PROIBIDAS = re.compile(
    r"\b(insert|update|delete|drop|create|alter|attach|detach|copy|pragma|install|"
    r"load|export|import|call|set|reset|checkpoint|vacuum|truncate)\b"
    r"|\b(read_\w+|glob|sniff_csv|parquet_\w+)\s*\(",
    re.IGNORECASE,
)


def validar_sql(sql: str) -> str:
    """Devolve a consulta limpa ou levanta ValueError explicando o motivo."""
    q = sql.strip().rstrip(";").strip()
    if not q:
        raise ValueError("consulta vazia")
    if ";" in q:
        raise ValueError("apenas uma instrução por vez")
    if not re.match(r"(select|with)\b", q, re.IGNORECASE):
        raise ValueError("apenas SELECT/WITH são permitidos")
    m = _PROIBIDAS.search(q)
    if m:
        raise ValueError(f"palavra não permitida: {m.group(0).strip()}")
    return q


def conectar_leitura(caminho_db=DB_PADRAO):
    """Conexão só leitura e sem acesso a arquivos/rede (reutilizada pelo dashboard)."""
    return duckdb.connect(str(caminho_db), read_only=True,
                          config={"enable_external_access": False})


def executar_sql(sql: str, caminho_db=DB_PADRAO):
    """Valida, executa com LIMIT e devolve um DataFrame."""
    q = validar_sql(sql)
    with conectar_leitura(caminho_db) as con:
        return con.execute(f"SELECT * FROM ({q}) AS sub LIMIT {LIMITE_LINHAS}").df()
