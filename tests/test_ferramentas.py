"""Testes das ferramentas de estoque."""

import json
import sqlite3
from datetime import date, timedelta

import pytest

from estoque_ia.db import conectar, criar_schema
from estoque_ia.ferramentas import (
    ErroFerramenta,
    abaixo_do_minimo,
    buscar_medicamento,
    consumo_medio,
    executar_ferramenta,
    itens_vencendo,
    itens_vencidos,
    resumo_estoque,
    sem_saida,
)
from estoque_ia.seed import popular

HOJE = date(2026, 6, 15)


def criar_medicamento_teste(conn, nome, quantidade=10, dias_validade=200):
    """Cria um medicamento e um lote para os cenários de sem_saida."""
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO medicamentos(nome,concentracao,categoria,estoque_minimo) "
        "VALUES(?,?,?,?)",
        (nome, "1 mg", "Teste", 5),
    )
    med_id = cur.lastrowid
    cur.execute(
        "INSERT INTO lotes(medicamento_id,numero_lote,quantidade,validade) "
        "VALUES(?,?,?,?)",
        (
            med_id,
            f"L-{med_id}",
            quantidade,
            (HOJE + timedelta(days=dias_validade)).isoformat(),
        ),
    )
    conn.commit()
    return med_id


def registrar_movimentacao(conn, med_id, tipo, dias_atras, quantidade=1):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO movimentacoes(medicamento_id,tipo,quantidade,data) "
        "VALUES(?,?,?,?)",
        (med_id, tipo, quantidade, (HOJE - timedelta(days=dias_atras)).isoformat()),
    )
    conn.commit()


def conferir_invariante_lotes(resumo):
    assert resumo["lotes_validos"] + resumo["lotes_vencidos"] == resumo["total_lotes"]


def test_buscar_medicamento_variacoes(conn):
    r1 = buscar_medicamento(conn, "dipirona", hoje=HOJE)
    assert r1["encontrado"] is True
    assert any(m["nome"] == "Dipirona" for m in r1["medicamentos"])
    r2 = buscar_medicamento(conn, "DIPIRONA", hoje=HOJE)
    assert r2["encontrado"] is True
    r3 = buscar_medicamento(conn, "dipi", hoje=HOJE)
    assert r3["encontrado"] is True


def test_buscar_acento(conn):
    r = buscar_medicamento(conn, "acido folico", hoje=HOJE)
    assert r["encontrado"] is True
    assert any(
        "folic" in m["nome"].lower()
        or "acido" in m["nome"].lower()
        or "Ácido" in m["nome"]
        or "Acido" in m["nome"]
        for m in r["medicamentos"]
    )


def test_buscar_inexistente(conn):
    r = buscar_medicamento(conn, "medicamento_que_nao_existe_xyz", hoje=HOJE)
    assert r["encontrado"] is False
    assert r["medicamentos"] == []


def test_buscar_sql_injection_sem_efeito(conn):
    r = buscar_medicamento(conn, "'; DROP TABLE medicamentos; --", hoje=HOJE)
    assert r["encontrado"] is False
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) as c FROM medicamentos")
    assert cur.fetchone()["c"] == 30


def test_buscar_vazio_gera_erro(conn):
    try:
        buscar_medicamento(conn, "", hoje=HOJE)
        raise AssertionError
    except ErroFerramenta:
        pass
    try:
        buscar_medicamento(conn, "   ", hoje=HOJE)
        raise AssertionError
    except ErroFerramenta:
        pass


def test_buscar_limite_5(conn):
    r = buscar_medicamento(conn, "a", hoje=HOJE)
    assert len(r["medicamentos"]) <= 5
    assert r["total_correspondencias"] >= len(r["medicamentos"])


def test_itens_vencendo_30(conn):
    r = itens_vencendo(conn, dias=30, hoje=HOJE)
    assert r["dias"] == 30
    assert r["total_lotes"] == 4
    nomes = [i["medicamento"] for i in r["itens"]]
    for n in ["Paracetamol", "Losartana", "Omeprazol", "Metformina"]:
        assert n in nomes
    vals = [i["validade"] for i in r["itens"]]
    assert vals == sorted(vals)


def test_itens_vencendo_validacao(conn):
    for bad in [0, 366, "30"]:
        try:
            itens_vencendo(conn, dias=bad, hoje=HOJE)
            raise AssertionError
        except ErroFerramenta:
            pass


def test_itens_vencendo_365(conn):
    r = itens_vencendo(conn, dias=365, hoje=HOJE)
    assert r["total_lotes"] >= 4
    limite = HOJE + timedelta(days=365)
    for i in r["itens"]:
        validade = date.fromisoformat(i["validade"])
        assert HOJE <= validade <= limite


def test_itens_vencidos(conn):
    r = itens_vencidos(conn, hoje=HOJE)
    assert r["total_lotes"] == 2
    nomes = [i["medicamento"] for i in r["itens"]]
    for n in ["Ibuprofeno", "Nistatina"]:
        assert n in nomes
    for i in r["itens"]:
        assert i["dias_vencido"] > 0


def test_abaixo_do_minimo(conn):
    r = abaixo_do_minimo(conn)
    nomes = [i["medicamento"] for i in r["itens"]]
    for n in ["Dipirona", "Amoxicilina", "Insulina NPH"]:
        assert n in nomes
    for i in r["itens"]:
        assert i["falta"] == i["estoque_minimo"] - i["estoque_atual"]


def test_consumo_medio_normal(conn):
    r = consumo_medio(conn, "Losartana", meses=3, hoje=HOJE)
    assert r["encontrado"] is True
    assert r["ambiguo"] is False
    assert r["total_saidas"] > 0
    assert r["media_mensal"] == round(r["total_saidas"] / 3, 1)
    assert r["autonomia_dias"] == int(
        r["estoque_atual"] / (r["total_saidas"] / (3 * 30))
    )


def test_consumo_medio_validacao(conn):
    for bad in [0, 13]:
        try:
            consumo_medio(conn, "Losartana", meses=bad, hoje=HOJE)
            raise AssertionError
        except ErroFerramenta:
            pass


def test_consumo_medio_ambiguo(conn):
    r = consumo_medio(conn, "a", meses=3, hoje=HOJE)
    assert r["encontrado"] is True
    assert r["ambiguo"] is True


def test_busca_e_consumo_priorizam_nome_exato(conn):
    criar_medicamento_teste(conn, "Insulina")

    busca = buscar_medicamento(conn, "Insulina", hoje=HOJE)
    assert busca["medicamentos"][0]["nome"] == "Insulina"
    assert busca["total_correspondencias"] == 2

    r = consumo_medio(conn, "Insulina", meses=3, hoje=HOJE)
    assert r["encontrado"] is True
    assert r["ambiguo"] is False
    assert r["medicamento"] == "Insulina"


def test_consumo_medio_parcial_com_um_resultado(conn):
    r = consumo_medio(conn, "Losart", meses=3, hoje=HOJE)

    assert r["encontrado"] is True
    assert r["ambiguo"] is False
    assert r["medicamento"] == "Losartana"


def test_consumo_medio_parcial_com_varios_resultados_continua_ambiguo(conn):
    criar_medicamento_teste(conn, "Insulina")

    r = consumo_medio(conn, "Ins", meses=3, hoje=HOJE)

    assert r["encontrado"] is True
    assert r["ambiguo"] is True
    assert set(r["opcoes"]) == {"Insulina", "Insulina NPH"}


def test_consumo_medio_nome_exato_inexistente(conn):
    r = consumo_medio(conn, "Medicamento Inexistente", meses=3, hoje=HOJE)

    assert r["encontrado"] is False


def test_busca_exata_ignora_caixa(conn):
    criar_medicamento_teste(conn, "Insulina")

    busca = buscar_medicamento(conn, "INSULINA", hoje=HOJE)
    assert busca["medicamentos"][0]["nome"] == "Insulina"

    r = consumo_medio(conn, "INSULINA", meses=3, hoje=HOJE)
    assert r["encontrado"] is True
    assert r["ambiguo"] is False
    assert r["medicamento"] == "Insulina"


def test_consumo_medio_nao_escolhe_entre_exatos_duplicados(conn):
    # O UNIQUE do SQLite é case-sensitive; os dois nomes normalizam igual.
    criar_medicamento_teste(conn, "Insulina")
    criar_medicamento_teste(conn, "insulina")

    r = consumo_medio(conn, "INSULINA", meses=3, hoje=HOJE)

    assert r["encontrado"] is True
    assert r["ambiguo"] is True
    assert set(r["opcoes"]) == {"Insulina", "insulina"}


def test_consumo_medio_inexistente(conn):
    r = consumo_medio(conn, "naoexiste123", meses=3, hoje=HOJE)
    assert r["encontrado"] is False


def test_consumo_medio_sem_saida(conn):
    r = consumo_medio(conn, "Albendazol", meses=1, hoje=HOJE)
    assert r["encontrado"] is True
    assert r["ambiguo"] is False
    assert r["total_saidas"] == 0
    assert r["autonomia_dias"] is None


def test_sem_saida_90(conn):
    r = sem_saida(conn, dias=90, hoje=HOJE)
    nomes = [i["medicamento"] for i in r["itens"]]
    for n in ["Albendazol", "Fluconazol", "Cefalexina"]:
        assert n in nomes
    for i in r["itens"]:
        assert i["dias_sem_saida"] > 90


def test_sem_saida_validacao(conn):
    for bad in [0, 366, -1, "90", True]:
        with pytest.raises(ErroFerramenta):
            sem_saida(conn, dias=bad, hoje=HOJE)


def test_sem_saida_sem_historico_nunca_movimentado(conn):
    nome = "Teste Nunca Movimentado"
    criar_medicamento_teste(conn, nome)

    r = sem_saida(conn, dias=90, hoje=HOJE)
    item = next(i for i in r["itens_sem_historico"] if i["medicamento"] == nome)

    assert item["ultima_saida"] is None
    assert item["dias_sem_saida"] is None
    assert nome not in [i["medicamento"] for i in r["itens"]]


def test_sem_saida_sem_historico_com_apenas_entrada(conn):
    nome = "Teste Apenas Entrada"
    med_id = criar_medicamento_teste(conn, nome)
    registrar_movimentacao(conn, med_id, "entrada", 200)

    r = sem_saida(conn, dias=90, hoje=HOJE)

    assert nome in [i["medicamento"] for i in r["itens_sem_historico"]]
    assert nome not in [i["medicamento"] for i in r["itens"]]


def test_sem_saida_120_dias(conn):
    nome = "Teste Saida 120"
    med_id = criar_medicamento_teste(conn, nome)
    registrar_movimentacao(conn, med_id, "saida", 120)

    r = sem_saida(conn, dias=90, hoje=HOJE)
    item = next(i for i in r["itens"] if i["medicamento"] == nome)

    assert item["dias_sem_saida"] == 120
    assert nome not in [i["medicamento"] for i in r["itens_sem_historico"]]


def test_sem_saida_exatamente_90_dias(conn):
    nome = "Teste Saida 90"
    med_id = criar_medicamento_teste(conn, nome)
    registrar_movimentacao(conn, med_id, "saida", 90)

    r = sem_saida(conn, dias=90, hoje=HOJE)

    assert nome not in [i["medicamento"] for i in r["itens"]]
    assert nome not in [i["medicamento"] for i in r["itens_sem_historico"]]


def test_sem_saida_30_dias(conn):
    nome = "Teste Saida 30"
    med_id = criar_medicamento_teste(conn, nome)
    registrar_movimentacao(conn, med_id, "saida", 30)

    r = sem_saida(conn, dias=90, hoje=HOJE)

    assert nome not in [i["medicamento"] for i in r["itens"]]
    assert nome not in [i["medicamento"] for i in r["itens_sem_historico"]]


def test_sem_saida_usa_a_saida_mais_recente(conn):
    antigo = "Teste Saida Antiga"
    med_antigo = criar_medicamento_teste(conn, antigo)
    registrar_movimentacao(conn, med_antigo, "saida", 200)
    registrar_movimentacao(conn, med_antigo, "saida", 30)

    recente = "Teste Saida 120 Mult"
    med_recente = criar_medicamento_teste(conn, recente)
    registrar_movimentacao(conn, med_recente, "saida", 200)
    registrar_movimentacao(conn, med_recente, "saida", 120)

    itens = {
        item["medicamento"]: item
        for item in sem_saida(conn, dias=90, hoje=HOJE)["itens"]
    }

    assert antigo not in itens
    assert itens[recente]["dias_sem_saida"] == 120


def test_sem_saida_ignora_saida_futura_quando_ha_saida_antiga(conn):
    nome = "Teste Saida Antiga E Futura"
    med_id = criar_medicamento_teste(conn, nome)
    registrar_movimentacao(conn, med_id, "saida", 120)
    registrar_movimentacao(conn, med_id, "saida", -10)  # futura

    r = sem_saida(conn, dias=90, hoje=HOJE)
    item = next(i for i in r["itens"] if i["medicamento"] == nome)

    assert item["dias_sem_saida"] == 120
    assert item["ultima_saida"] == (HOJE - timedelta(days=120)).isoformat()
    assert nome not in [i["medicamento"] for i in r["itens_sem_historico"]]


def test_sem_saida_somente_saida_futura_fica_sem_historico(conn):
    nome = "Teste Somente Saida Futura"
    med_id = criar_medicamento_teste(conn, nome)
    registrar_movimentacao(conn, med_id, "saida", -10)  # futura

    r = sem_saida(conn, dias=90, hoje=HOJE)
    item = next(
        i for i in r["itens_sem_historico"] if i["medicamento"] == nome
    )

    assert item["ultima_saida"] is None
    assert item["dias_sem_saida"] is None
    assert nome not in [i["medicamento"] for i in r["itens"]]


def test_sem_saida_ignora_entrada_futura_para_classificar_parado(conn):
    nome = "Teste Saida Antiga Entrada Futura"
    med_id = criar_medicamento_teste(conn, nome)
    registrar_movimentacao(conn, med_id, "saida", 120)
    registrar_movimentacao(conn, med_id, "entrada", -10)  # futura

    r = sem_saida(conn, dias=90, hoje=HOJE)
    item = next(i for i in r["itens"] if i["medicamento"] == nome)

    assert item["dias_sem_saida"] == 120


def test_sem_saida_saida_futura_com_entrada_passada_fica_sem_historico(conn):
    nome = "Teste Entrada Passada Saida Futura"
    med_id = criar_medicamento_teste(conn, nome)
    registrar_movimentacao(conn, med_id, "entrada", 200)  # passada
    registrar_movimentacao(conn, med_id, "saida", -10)  # futura

    r = sem_saida(conn, dias=90, hoje=HOJE)

    assert nome in [i["medicamento"] for i in r["itens_sem_historico"]]
    assert nome not in [i["medicamento"] for i in r["itens"]]


def test_sem_saida_91_dias_entra_como_parado(conn):
    nome = "Teste Saida 91"
    med_id = criar_medicamento_teste(conn, nome)
    registrar_movimentacao(conn, med_id, "saida", 91)

    r = sem_saida(conn, dias=90, hoje=HOJE)
    item = next(i for i in r["itens"] if i["medicamento"] == nome)

    assert item["dias_sem_saida"] == 91


def test_sem_saida_estoque_valido_zero_nao_entra(conn):
    nome = "Teste Estoque Vencido"
    criar_medicamento_teste(conn, nome, dias_validade=-1)

    r = sem_saida(conn, dias=90, hoje=HOJE)

    assert nome not in [i["medicamento"] for i in r["itens"]]
    assert nome not in [i["medicamento"] for i in r["itens_sem_historico"]]


def test_resumo_nao_conta_sem_historico_como_parado(conn):
    antes = resumo_estoque(conn, hoje=HOJE)
    nome = "Teste Resumo Sem Historico"
    criar_medicamento_teste(conn, nome)

    r = sem_saida(conn, dias=90, hoje=HOJE)
    depois = resumo_estoque(conn, hoje=HOJE)

    assert depois["sem_saida_90_dias"] == antes["sem_saida_90_dias"] == r["total"]
    assert depois["total_sem_historico"] == r["total_sem_historico"] == 1
    assert nome in [i["medicamento"] for i in r["itens_sem_historico"]]


def test_resumo_total_sem_historico_com_somente_entrada(conn):
    antes = resumo_estoque(conn, hoje=HOJE)
    nome = "Teste Resumo Apenas Entrada"
    med_id = criar_medicamento_teste(conn, nome)
    registrar_movimentacao(conn, med_id, "entrada", 200)

    r = sem_saida(conn, dias=90, hoje=HOJE)
    depois = resumo_estoque(conn, hoje=HOJE)

    assert depois["total_sem_historico"] == antes["total_sem_historico"] + 1
    assert depois["sem_saida_90_dias"] == antes["sem_saida_90_dias"] == r["total"]
    assert nome in [i["medicamento"] for i in r["itens_sem_historico"]]


def test_resumo_total_sem_historico_ignora_estoque_zero(conn):
    antes = resumo_estoque(conn, hoje=HOJE)
    nome = "Teste Resumo Estoque Zero"
    criar_medicamento_teste(conn, nome, dias_validade=-1)

    r = sem_saida(conn, dias=90, hoje=HOJE)
    depois = resumo_estoque(conn, hoje=HOJE)

    assert depois["total_sem_historico"] == antes["total_sem_historico"]
    assert depois["sem_saida_90_dias"] == antes["sem_saida_90_dias"]
    assert nome not in [i["medicamento"] for i in r["itens_sem_historico"]]


def test_resumo_estoque(conn):
    r = resumo_estoque(conn, hoje=HOJE)
    assert r["total_medicamentos"] == 30
    assert r["total_lotes"] == 46
    assert r["lotes_validos"] == 44
    # 3 plantados pelo seed + Ibuprofeno e Nistatina, que so tem lote vencido.
    assert r["abaixo_do_minimo"] == 5
    assert r["lotes_vencendo_30_dias"] == 4
    assert r["lotes_vencidos"] == 2
    assert r["sem_saida_90_dias"] == 3
    assert r["total_sem_historico"] == 0
    conferir_invariante_lotes(r)

    # O resumo tem que bater com as ferramentas individuais.
    assert r["abaixo_do_minimo"] == abaixo_do_minimo(conn, hoje=HOJE)["total"]
    assert r["lotes_vencendo_30_dias"] == itens_vencendo(conn, dias=30, hoje=HOJE)["total_lotes"]
    assert r["lotes_vencidos"] == itens_vencidos(conn, hoje=HOJE)["total_lotes"]
    assert r["sem_saida_90_dias"] == sem_saida(conn, dias=90, hoje=HOJE)["total"]
    assert r["total_sem_historico"] == sem_saida(conn, dias=90, hoje=HOJE)["total_sem_historico"]


def test_resumo_lotes_validos_com_lote_valido_novo(conn):
    antes = resumo_estoque(conn, hoje=HOJE)
    criar_medicamento_teste(conn, "Teste Lote Valido Novo")

    depois = resumo_estoque(conn, hoje=HOJE)

    assert depois["total_lotes"] == antes["total_lotes"] + 1
    assert depois["lotes_validos"] == antes["lotes_validos"] + 1
    assert depois["lotes_vencidos"] == antes["lotes_vencidos"]
    conferir_invariante_lotes(depois)


def test_resumo_lotes_validos_com_lote_vencido_novo(conn):
    antes = resumo_estoque(conn, hoje=HOJE)
    criar_medicamento_teste(conn, "Teste Lote Vencido Novo", dias_validade=-1)

    depois = resumo_estoque(conn, hoje=HOJE)

    assert depois["total_lotes"] == antes["total_lotes"] + 1
    assert depois["lotes_validos"] == antes["lotes_validos"]
    assert depois["lotes_vencidos"] == antes["lotes_vencidos"] + 1
    conferir_invariante_lotes(depois)


def test_resumo_lotes_validos_ignora_lote_valido_com_quantidade_zero(conn):
    antes = resumo_estoque(conn, hoje=HOJE)
    criar_medicamento_teste(conn, "Teste Lote Zero Valido", quantidade=0)

    depois = resumo_estoque(conn, hoje=HOJE)

    assert depois["total_lotes"] == antes["total_lotes"]
    assert depois["lotes_validos"] == antes["lotes_validos"]
    assert depois["lotes_vencidos"] == antes["lotes_vencidos"]
    conferir_invariante_lotes(depois)


def test_resumo_lotes_validos_ignora_lote_vencido_com_quantidade_zero(conn):
    antes = resumo_estoque(conn, hoje=HOJE)
    criar_medicamento_teste(
        conn, "Teste Lote Zero Vencido", quantidade=0, dias_validade=-1
    )

    depois = resumo_estoque(conn, hoje=HOJE)

    assert depois["total_lotes"] == antes["total_lotes"]
    assert depois["lotes_validos"] == antes["lotes_validos"]
    assert depois["lotes_vencidos"] == antes["lotes_vencidos"]
    conferir_invariante_lotes(depois)


def test_resumo_lotes_validos_com_validade_hoje(conn):
    antes = resumo_estoque(conn, hoje=HOJE)
    criar_medicamento_teste(
        conn, "Teste Validade Hoje", quantidade=5, dias_validade=0
    )

    depois = resumo_estoque(conn, hoje=HOJE)

    assert depois["total_lotes"] == antes["total_lotes"] + 1
    assert depois["lotes_validos"] == antes["lotes_validos"] + 1
    assert depois["lotes_vencidos"] == antes["lotes_vencidos"]
    conferir_invariante_lotes(depois)


def test_resumo_lotes_validos_com_validade_ontem(conn):
    antes = resumo_estoque(conn, hoje=HOJE)
    criar_medicamento_teste(
        conn, "Teste Validade Ontem", quantidade=5, dias_validade=-1
    )

    depois = resumo_estoque(conn, hoje=HOJE)

    assert depois["total_lotes"] == antes["total_lotes"] + 1
    assert depois["lotes_validos"] == antes["lotes_validos"]
    assert depois["lotes_vencidos"] == antes["lotes_vencidos"] + 1
    conferir_invariante_lotes(depois)


def test_somente_leitura_json(conn, tmp_path):
    db = tmp_path / "t.db"
    c2 = conectar(db)
    criar_schema(c2)
    popular(c2, HOJE)
    c2.close()
    c3 = conectar(db, somente_leitura=True)
    from estoque_ia import ferramentas as f

    r = f.resumo_estoque(c3, hoje=HOJE)
    assert json.dumps(r)
    c3.close()


def test_banco_somente_leitura_recusa_escrita(tmp_path):
    db = tmp_path / "ro.db"
    c2 = conectar(db)
    criar_schema(c2)
    popular(c2, HOJE)
    c2.close()

    c3 = conectar(db, somente_leitura=True)
    try:
        # O bloqueio vem do driver (mode=ro), não do código da ferramenta.
        try:
            c3.execute("UPDATE medicamentos SET estoque_minimo = 0")
            raise AssertionError
        except sqlite3.OperationalError:
            pass
        # E a leitura continua funcionando.
        assert resumo_estoque(c3, hoje=HOJE)["total_medicamentos"] == 30
    finally:
        c3.close()


def test_estoque_atual_ignora_lote_vencido(conn):
    # Ibuprofeno só tem lote vencido: o estoque utilizável deve ser zero.
    r = buscar_medicamento(conn, "Ibuprofeno", hoje=HOJE)
    med = r["medicamentos"][0]
    assert med["estoque_atual"] == 0
    assert med["situacao"] == "abaixo do minimo"
    assert med["lotes"][0]["quantidade"] > 0
    assert med["lotes"][0]["disponivel"] is False
    assert sum(lote["quantidade"] for lote in med["lotes"] if lote["disponivel"]) == 0


def test_buscar_medicamento_lote_valido_esta_disponivel(conn):
    r = buscar_medicamento(conn, "Paracetamol", hoje=HOJE)
    med = r["medicamentos"][0]

    assert med["lotes"]
    assert all(lote["disponivel"] is True for lote in med["lotes"])
    assert sum(lote["quantidade"] for lote in med["lotes"]) == med["estoque_atual"]


def test_buscar_medicamento_quantidade_disponivel_bate_com_estoque(conn):
    # Mistura um lote vencido com os lotes válidos da Dipirona.
    cur = conn.cursor()
    cur.execute("SELECT id FROM medicamentos WHERE nome = 'Dipirona'")
    med_id = cur.fetchone()["id"]
    cur.execute(
        "INSERT INTO lotes(medicamento_id,numero_lote,quantidade,validade) VALUES(?,?,?,?)",
        (med_id, "L-VENCIDO-TESTE", 10, (HOJE - timedelta(days=1)).isoformat()),
    )
    conn.commit()

    med = buscar_medicamento(conn, "Dipirona", hoje=HOJE)["medicamentos"][0]
    vencidos = [lote for lote in med["lotes"] if not lote["disponivel"]]
    disponiveis = [lote for lote in med["lotes"] if lote["disponivel"]]

    assert len(vencidos) == 1
    assert vencidos[0]["quantidade"] == 10
    assert sum(lote["quantidade"] for lote in disponiveis) == med["estoque_atual"]


def test_abaixo_do_minimo_exclui_quem_esta_no_limite(conn):
    nomes = {i["medicamento"] for i in abaixo_do_minimo(conn, hoje=HOJE)["itens"]}
    # Os 3 plantados pelo seed.
    assert {"Dipirona", "Amoxicilina", "Insulina NPH"} <= nomes
    # Itens cujo estoque util é só o lote vencido tambem entram na conta.
    assert {"Ibuprofeno", "Nistatina"} <= nomes
    # Ja quem tem lote valido cobrindo o minimo fica de fora.
    assert "Paracetamol" not in nomes
    for i in abaixo_do_minimo(conn, hoje=HOJE)["itens"]:
        assert i["estoque_atual"] < i["estoque_minimo"]


def test_sem_saida_ignora_quem_recebeu_lote_depois_da_ultima_saida(conn):
    cur = conn.cursor()
    cur.execute("SELECT id FROM medicamentos WHERE nome = 'Albendazol'")
    med_id = cur.fetchone()["id"]
    cur.execute("DELETE FROM movimentacoes WHERE medicamento_id = ?", (med_id,))
    cur.execute(
        "INSERT INTO movimentacoes(medicamento_id,tipo,quantidade,data) VALUES(?,?,?,?)",
        (med_id, "saida", 5, (HOJE - timedelta(days=200)).isoformat()),
    )
    cur.execute(
        "INSERT INTO movimentacoes(medicamento_id,tipo,quantidade,data) VALUES(?,?,?,?)",
        (med_id, "entrada", 50, (HOJE - timedelta(days=10)).isoformat()),
    )
    conn.commit()

    nomes = [i["medicamento"] for i in sem_saida(conn, dias=90, hoje=HOJE)["itens"]]
    assert "Albendazol" not in nomes


def test_hoje_padrao_nao_erro(conn):
    _ = buscar_medicamento(conn, "dipirona")


def test_buscar_documento_sem_contexto_e_resultado_normal(conn, monkeypatch):
    monkeypatch.setattr(
        "estoque_ia.rag.buscar",
        lambda pergunta, config=None: {
            "pergunta": pergunta,
            "trechos": [],
            "mensagem": "Nenhum trecho relevante encontrado nos documentos.",
        },
    )

    saida = executar_ferramenta(
        conn,
        "buscar_documento",
        {"pergunta": "fora do escopo"},
        hoje=HOJE,
    )
    dados = json.loads(saida)

    assert dados["trechos"] == []
    assert "mensagem" in dados
