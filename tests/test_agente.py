import duckdb
import pytest

from src.agente.agente import despachar_ferramenta


@pytest.fixture
def db(tmp_path):
    caminho = tmp_path / "t.duckdb"
    con = duckdb.connect(str(caminho))
    con.execute("CREATE TABLE t AS SELECT 1 AS a")
    con.close()
    return caminho


def test_consulta_valida_retorna_csv(db):
    conteudo, erro = despachar_ferramenta("consultar_sql", {"sql": "SELECT a FROM t"}, db)
    assert not erro and conteudo.splitlines() == ["a", "1"]


def test_sql_perigoso_vira_erro_para_o_modelo(db):
    conteudo, erro = despachar_ferramenta("consultar_sql", {"sql": "DROP TABLE t"}, db)
    assert erro and "ValueError" in conteudo


@pytest.mark.parametrize("nome,entrada", [("rm", {"sql": "SELECT 1"}), ("consultar_sql", {}),
                                          ("consultar_sql", {"sql": 5})])
def test_ferramenta_ou_entrada_invalida(db, nome, entrada):
    assert despachar_ferramenta(nome, entrada, db)[1] is True


def test_argumentos_string_json(db):
    # Groq manda os argumentos como string JSON; JSON quebrado vira erro, não exceção
    assert despachar_ferramenta("consultar_sql", "{sql: quebrado", db)[1] is True
    assert despachar_ferramenta("consultar_sql", '["lista"]', db)[1] is True
    conteudo, erro = despachar_ferramenta("consultar_sql", '{"sql": "SELECT a FROM t"}', db)
    assert not erro and conteudo.splitlines() == ["a", "1"]


def test_provedor_invalido():
    from src.agente.agente import _cliente
    with pytest.raises(ValueError):
        _cliente("openai", "x")


def test_loop_anthropic_executa_ferramenta(db):
    from types import SimpleNamespace as NS
    from src.agente.agente import _loop_anthropic
    respostas = [
        NS(stop_reason="tool_use", content=[NS(type="tool_use", id="t1", name="consultar_sql",
                                                 input={"sql": "SELECT a FROM t"})]),
        NS(stop_reason="end_turn", content=[NS(type="text", text="a = 1")]),
    ]
    enviados = []

    def criar(**kw):
        enviados.append([dict(m) for m in kw["messages"]])
        return respostas.pop(0)

    cliente = NS(messages=NS(create=criar))
    assert _loop_anthropic(cliente, "quanto vale a?", db) == "a = 1"
    resultado = enviados[1][-1]["content"][0]  # 2ª chamada leva o tool_result
    assert resultado["tool_use_id"] == "t1" and resultado["content"].splitlines() == ["a", "1"]
