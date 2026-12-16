from pathlib import Path

import duckdb

from src.armazenamento.armazenamento_csv import salvar_csv

SQL_DIR = Path(__file__).resolve().parents[2] / "sql"


def _validar_nome(tabela):
    # Nomes de tabela não aceitam parâmetro (?): só identificadores simples, contra SQL injection
    if not tabela.isidentifier():
        raise ValueError(f"Nome de tabela inválido: {tabela!r}")


def restaurar_brutos(arquivos_raw, caminho_db):
    """Recria os CSVs brutos ({tabela: caminho}) a partir do banco, que é o único dado versionado."""

    if not Path(caminho_db).exists():
        return
    with duckdb.connect(str(caminho_db), read_only=True) as con:
        existentes = {nome for (nome,) in con.execute("SHOW TABLES").fetchall()}
        for tabela, caminho_csv in arquivos_raw.items():
            if tabela in existentes:
                salvar_csv(con.table(tabela).df(), caminho_csv)


def carregar_duckdb(arquivos_raw, caminho_db):
    """Carrega os CSVs brutos ({tabela: caminho}) no DuckDB e cria as views analíticas."""

    caminho_db = Path(caminho_db)
    caminho_db.parent.mkdir(parents=True, exist_ok=True)

    with duckdb.connect(str(caminho_db)) as con:
        for tabela, caminho_csv in arquivos_raw.items():
            _validar_nome(tabela)
            con.execute(
                f"CREATE OR REPLACE TABLE {tabela} AS "
                "SELECT CAST(data AS DATE) AS data, CAST(valor AS DOUBLE) AS valor "
                "FROM read_csv(?, header = true)",
                [str(caminho_csv)],
            )
        con.execute((SQL_DIR / "macro_mensal.sql").read_text(encoding="utf-8"))


def carregar_fontes_extras(arquivos_raw, caminho_db):
    """Carrega PIB, Ibovespa, CVM e notícias (esquemas próprios) e cria as views de mercado."""

    with duckdb.connect(str(caminho_db)) as con:
        for tabela, caminho_csv in arquivos_raw.items():
            _validar_nome(tabela)
            # all_varchar só no cadastro: CNPJ/CD_CVM perderiam zeros à esquerda se virassem número
            con.execute(
                f"CREATE OR REPLACE TABLE {tabela} AS SELECT * FROM read_csv(?, header = true, all_varchar = ?)",
                [str(caminho_csv), tabela == "cvm_cadastro"],
            )
        con.execute((SQL_DIR / "mercado.sql").read_text(encoding="utf-8"))
