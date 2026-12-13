import duckdb
import pytest

from src.agente.guarda_sql import executar_sql, validar_sql


@pytest.fixture
def db(tmp_path):
    caminho = tmp_path / "t.duckdb"
    with duckdb.connect(str(caminho)) as con:
        con.execute("CREATE TABLE t AS SELECT range AS x FROM range(500)")
    return caminho


@pytest.mark.parametrize("sql", [
    "DROP TABLE t",
    "SELECT 1; DROP TABLE t",
    "select * from read_csv('data/raw/pib.csv')",
    "SELECT * FROM glob('*')",
    "WITH a AS (SELECT 1) INSERT INTO t SELECT * FROM a",
    "ATTACH 'x.db'",
    "",
])
def test_rejeita_perigosas(sql):
    with pytest.raises(ValueError):
        validar_sql(sql)


def test_aceita_select_e_ponto_e_virgula_final():
    assert validar_sql("  SELECT 1;  ") == "SELECT 1"


def test_coluna_com_nome_parecido_nao_e_bloqueada():
    # \b evita falso positivo em nomes como "updated_at" ou "offset"
    assert validar_sql("SELECT updated_at FROM x")


def test_executa_com_limite(db):
    df = executar_sql("SELECT * FROM t", db)
    assert len(df) == 200


def test_conexao_bloqueia_arquivos_mesmo_sem_validacao(db, tmp_path):
    from src.agente.guarda_sql import conectar_leitura
    with conectar_leitura(db) as con, pytest.raises(duckdb.Error):
        con.execute(f"SELECT * FROM read_csv('{tmp_path / 'x.csv'}')")
