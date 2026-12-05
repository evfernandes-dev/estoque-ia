from datetime import date

from estoque_ia.agente import Agente
from tests.fakes import FakeOllama


def test_roteamento_itens_vencendo(conn):
    llm = FakeOllama([])
    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))
    r = ag.perguntar("O que vence nos próximos 30 dias?")
    assert len(r.ferramentas_usadas) == 1
    assert r.ferramentas_usadas[0].nome == "itens_vencendo"
    assert "paracetamol" in r.texto.lower() or "vencendo" in r.texto.lower()


def test_roteamento_itens_vencidos(conn):
    llm = FakeOllama([])
    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))
    r = ag.perguntar("Quais lotes ja venceram?")
    assert len(r.ferramentas_usadas) == 1
    assert r.ferramentas_usadas[0].nome == "itens_vencidos"


def test_roteamento_abaixo_minimo(conn):
    llm = FakeOllama([])
    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))
    r = ag.perguntar("Quais medicamentos estao abaixo do estoque minimo?")
    assert len(r.ferramentas_usadas) == 1
    assert r.ferramentas_usadas[0].nome == "abaixo_do_minimo"


def test_roteamento_consumo_com_meses(conn):
    """Regressão: 'pecou no int(match[1])' derrubava a CLI com IndexError."""
    llm = FakeOllama([])
    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))
    r = ag.perguntar("Qual o consumo medio da Losartana nos ultimos 3 meses?")
    assert len(r.ferramentas_usadas) == 1
    chamada = r.ferramentas_usadas[0]
    assert chamada.nome == "consumo_medio"
    assert chamada.argumentos["meses"] == 3
    assert chamada.argumentos["nome"] == "Losartana"


def test_roteamento_com_nome_nao_lista_generica(conn):
    """Com nome de medicamento + pedido de lista, o atalho devolve None."""
    from estoque_ia.roteamento import detectar_roteamento

    assert detectar_roteamento("O Paracetamol vence quando?") is None
    assert detectar_roteamento("O que vence nos proximos 30 dias?") is not None
