from types import SimpleNamespace

from estoque_ia.gui import linha_ferramentas


def chamada(nome_, **argumentos):
    return SimpleNamespace(nome=nome_, argumentos=argumentos)


def test_sem_ferramenta():
    assert linha_ferramentas([]) == "sem ferramenta"


def test_ferramenta_com_argumento():
    resumo = linha_ferramentas([chamada("itens_vencendo", dias=30)])

    assert resumo == "itens_vencendo(dias=30)"


def test_ferramenta_sem_argumento():
    assert linha_ferramentas([chamada("resumo_estoque")]) == "resumo_estoque"


def test_varias_ferramentas():
    chamadas = [
        chamada("itens_vencidos"),
        chamada("consumo_medio", nome="Losartana", meses=3),
    ]

    resumo = linha_ferramentas(chamadas)

    assert resumo == "itens_vencidos · consumo_medio(nome=Losartana, meses=3)"
