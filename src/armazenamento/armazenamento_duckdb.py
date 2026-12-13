from pathlib import Path

import duckdb

SQL_DIR = Path(__file__).resolve().parents[2] / "sql"


def _validar_nome(tabela):
    # Nomes de tabela não aceitam parâmetro (?): só identificadores simples, contra SQL injection
    if not tabela.isidentifier():
        raise ValueError(f"Nome de tabela inválido: {tabela!r}")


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
