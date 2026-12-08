from datetime import date

from estoque_ia import grounding

HOJE = date(2026, 6, 15)


def test_nome_do_payload_nao_gera_aviso(conn):
    avisos = grounding.verificar_resposta(
        conn,
        "Quais lotes venceram?",
        "Ibuprofeno venceu em 01/06/2026.",
        [{"itens": [{"medicamento": "Ibuprofeno", "validade": "2026-06-01"}]}],
        HOJE,
    )

    assert avisos == []


def test_nome_sem_lastro_gera_aviso(conn):
    avisos = grounding.verificar_resposta(
        conn,
        "Quais lotes venceram?",
        "Losartana venceu.",
        [{"itens": [{"medicamento": "Ibuprofeno"}]}],
        HOJE,
    )

    assert avisos == ["nome sem lastro: Losartana"]


def test_nome_da_pergunta_nao_gera_aviso(conn):
    avisos = grounding.verificar_resposta(
        conn,
        "O que aconteceu com a Losartana?",
        "Losartana nao aparece nos vencidos.",
        [{"itens": [{"medicamento": "Ibuprofeno"}]}],
        HOJE,
    )

    assert avisos == []


def test_nome_composto_aceita_palavra_do_contexto(conn):
    avisos = grounding.verificar_resposta(
        conn,
        "Onde guardo a insulina?",
        "Insulina NPH fica na geladeira.",
        [{"trecho": "Medicamentos termolabeis, como insulina, ficam na geladeira."}],
        HOJE,
    )

    assert avisos == []


def test_nome_desconhecido_nao_e_checado(conn):
    avisos = grounding.verificar_resposta(
        conn,
        "O que temos?",
        "Aspirina nao esta no estoque.",
        [{"itens": []}],
        HOJE,
    )

    assert avisos == []


def test_data_do_payload_nao_gera_aviso(conn):
    avisos = grounding.verificar_resposta(
        conn,
        "Quando vence?",
        "Vence em 2026-06-01.",
        [{"validade": "2026-06-01"}],
        HOJE,
    )

    assert avisos == []


def test_data_inventada_gera_aviso(conn):
    avisos = grounding.verificar_resposta(
        conn,
        "Quando vence?",
        "Vence em 01/01/2030.",
        [{"validade": "2026-06-01"}],
        HOJE,
    )

    assert avisos == ["data sem lastro: 2030-01-01"]


def test_data_de_hoje_nao_gera_aviso(conn):
    avisos = grounding.verificar_resposta(
        conn,
        "Que dia e hoje?",
        "Hoje e 15/06/2026.",
        [],
        HOJE,
    )

    assert avisos == []


def test_numero_solto_nao_e_confundido_com_data(conn):
    avisos = grounding.verificar_resposta(
        conn,
        "O que vence?",
        "Vencem 30 lotes em 7 dias.",
        [],
        HOJE,
    )

    assert avisos == []
