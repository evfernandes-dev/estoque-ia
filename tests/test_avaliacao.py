from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from estoque_ia.avaliacao import (
    CASOS,
    executar_caso,
    metadados,
    montar_relatorio,
    pontuar,
)
from estoque_ia.config import Config
from estoque_ia.ferramentas import EXECUTORES, consumo_medio
from tests.conftest import HOJE


def resposta(usadas, texto):
    return SimpleNamespace(
        texto=texto,
        ferramentas_usadas=[SimpleNamespace(nome=nome) for nome in usadas],
    )


def caso(ferramenta="itens_vencendo", contem=("Paracetamol",)):
    return {"pergunta": "x", "ferramenta": ferramenta, "contem": list(contem)}


def avaliar_consumo(nome, dados, texto):
    c = next(c for c in CASOS if c["ferramenta"] == "consumo_medio" and nome in c["contem"])
    r = resposta(["consumo_medio"], texto)
    r.ferramentas_usadas[0].resultado = dados
    return pontuar(c, r)


@pytest.mark.parametrize(("nome", "meses", "texto"), [
    ("Losartana", 3, "Losartana nos últimos 3 meses: 39,7 unidades por mês."),
    ("Losartana", 3, "Losartana nos últimos 3 meses: 39,7 unidades por mês. "
                     "Planeje os próximos pedidos."),
    ("Losartana", 3, "Losartana nos últimos 3 meses: 39,7 unidades por mês, "
                     "use essa média para os próximos pedidos."),
    ("Losartana", 3, "Nos últimos 3 meses a média da Losartana foi de 39,7 unidades "
                     "por mês, que será usada para planejar as compras."),
    ("Losartana", 3, "Losartana nos últimos 3 meses: 39,7 unidades por mês. Quer mais detalhes?"),
    ("Losartana", 3, "Losartana em 3 meses: 39,7 unidades por mês, não 50 unidades por mês."),
    ("Losartana", 3, "A média mensal de Losartana nos últimos 3 meses foi de "
                     "39,7 unidades, não de 50 unidades por mês."),
    ("Losartana", 3, "Losartana: média mensal de 39,7 unidades em 3 meses."),
    ("Losartana", 3, "Losartana em 3 meses: total de 119 unidades "
                     "e média de 39,7 unidades por mês."),
    ("Losartana", 3, "Losartana nos últimos 3 meses: média mensal de 39,7 unidades "
                     "e total de 119 unidades."),
    ("Losartana", 3, "Losartana: 39,7 unidades por mês em 3 meses, 119 unidades no total."),
    ("Dipirona", 2, "Dipirona: 69.5 unidades/mês nos últimos 2 meses."),
    ("Insulina NPH", 3, "A autonomia da Insulina NPH é de 44 dias."),
    ("Insulina NPH", 3, "Há Insulina NPH suficiente para 44 dias de uso."),
    ("Insulina NPH", 3, "A quantidade atual de Insulina NPH é suficiente para 44 dias."),
    ("Insulina NPH", 3, "A quantidade atual disponível de Insulina NPH cobre 44 dias."),
    ("Insulina NPH", 3, "A quantidade atual de Insulina NPH disponível cobre 44 dias."),
    ("Insulina NPH", 3, "Insulina NPH: **44** dias de autonomia."),
    ("Insulina NPH", 3, "O estoque de Insulina NPH dura 44 dias."),
    ("Insulina NPH", 3, "O estoque de Insulina NPH dura cerca de 44 dias."),
    ("Insulina NPH", 3, "Há Insulina NPH suficiente para aproximadamente 44 dias."),
    ("Insulina NPH", 3, "O estoque de Insulina NPH dura 44 dias até precisar de reposição."),
    ("Insulina NPH", 3, "Insulina NPH: autonomia de 44 dias. Planeje a reposição."),
    ("Losartana", 3, "O consumo médio mensal de Losartana nos últimos 3 meses foi de 39,7 unidades."),
])
def test_consumo_com_dados_do_seed(conn, nome, meses, texto):
    dados = consumo_medio(conn, nome, meses, HOJE)
    assert avaliar_consumo(nome, dados, texto)["ok"]


@pytest.mark.parametrize("texto", [
    "Losartana",
    "Losartana: 119 unidades por mês nos últimos 3 meses.",
    "Losartana em 3 meses: total de 120 unidades e média de 39,7 unidades por mês.",
    "Losartana em 3 meses: 119 unidades por mês ou 39,7 unidades por mês.",
    "Losartana: 139,7 unidades por mês nos últimos 3 meses.",
    "Losartana: 39,7 mg por mês nos últimos 3 meses.",
    "Losartana: 39,7 unidades por dia nos últimos 3 meses.",
    "Losartana: 39,7 unidades por mês nos últimos 2 meses.",
    "Losartana nos próximos 3 meses: 39,7 unidades por mês.",
    "Losartana: 39,7 unidades por mês nos 3 meses seguintes.",
    "Losartana: previsão de 39,7 unidades por mês em 3 meses.",
    "Losartana: previsão para 3 meses, 39,7 unidades por mês.",
    "Como previsão, o consumo de Losartana é de 39,7 unidades por mês em 3 meses.",
    "Losartana: o consumo será de 39,7 unidades por mês em 3 meses.",
    "Losartana: 39,7 unidades por mês.",
    "Losartana nos últimos 3 meses: 50 unidades por mês, não 39,7 unidades por mês.",
    "Losartana nos últimos 3 meses: 50 unidades por mês ou 39,7 unidades por mês.",
    "Losartana nos últimos 3 meses: o consumo não foi de 39,7 unidades por mês.",
    "Losartana em 3 meses: 50 unidades, nunca 39,7 unidades por mês.",
    "Losartana em 3 meses: 39,7 unidades por mês está errado. O valor correto é 50.",
    "Losartana em 3 meses: 39,7 unidades por mês ou 50.",
    "Losartana: média mensal de 39,7 unidades diárias nos últimos 3 meses.",
    "Losartana nos últimos 3 meses: abaixo de 39,7 unidades por mês.",
    "Losartana nos últimos 3 meses: o consumo ficou aquém de 39,7 unidades por mês.",
    "Losartana nos últimos 3 meses: > 39,7 unidades por mês.",
])
def test_consumo_exige_media_unidade_e_periodo(conn, texto):
    dados = consumo_medio(conn, "Losartana", 3, HOJE)
    assert not avaliar_consumo("Losartana", dados, texto)["fatos_ok"]


@pytest.mark.parametrize("alteracao", [
    {"meses": 2}, {"media_mensal": None}, {"medicamento": "Dipirona"}, {"ambiguo": True},
])
def test_consumo_exige_resultado_compativel(conn, alteracao):
    dados = consumo_medio(conn, "Losartana", 3, HOJE)
    texto = "Losartana: 39,7 unidades por mês nos últimos 3 meses."
    assert not avaliar_consumo("Losartana", dados | alteracao, texto)["ok"]


def test_autonomia_sem_dados_reprova():
    assert not avaliar_consumo("Insulina NPH", None, "Insulina NPH: 44 dias.")["ok"]


@pytest.mark.parametrize("texto", [
    "Insulina NPH: validade em 44 dias.",
    "O estoque de Insulina NPH dura cerca de 45 dias.",
    "A Insulina NPH dura 44 dias após a abertura.",
    "Insulina NPH dura 44 dias de validade.",
    "A Insulina NPH dura 44 dias depois de aberta.",
    "Insulina NPH: reposição em 44 dias.",
    "Insulina NPH: prazo de entrega de 44 dias.",
    "Insulina NPH: o processo de reposição dura 44 dias.",
    "A compra de Insulina NPH dura 44 dias até a entrega.",
    "Compre Insulina NPH suficiente para 44 dias de uso.",
    "Recomendo comprar Insulina NPH suficiente para 44 dias.",
    "A quantidade a comprar de Insulina NPH é suficiente para 44 dias.",
    "A quantidade atual do pedido de Insulina NPH é suficiente para 44 dias.",
    "A quantidade atual disponível no pedido de Insulina NPH cobre 44 dias.",
    "No pedido de compra, a quantidade disponível de Insulina NPH cobre 44 dias.",
    "No pedido de Insulina NPH, a quantidade disponível é suficiente para 44 dias.",
    "A quantidade disponível de Insulina NPH é suficiente, "
    "e a contagem do estoque será em 44 dias.",
    "A quantidade atual de Insulina NPH no pedido cobre 44 dias.",
    "Insulina NPH: pedido feito há 44 dias.",
])
def test_outros_prazos_nao_sao_autonomia(conn, texto):
    dados = consumo_medio(conn, "Insulina NPH", 3, HOJE)
    assert not avaliar_consumo("Insulina NPH", dados, texto)["ok"]


def test_ferramenta_e_fato_certos():
    r = pontuar(caso(), resposta(["itens_vencendo"], "Paracetamol vence em 16 dias"))

    assert r["ok"] is True
    assert r["ferramenta_ok"] is True
    assert r["fatos_ok"] is True


def test_ferramenta_errada_reprova():
    r = pontuar(caso(), resposta(["itens_vencidos"], "Paracetamol"))

    assert r["ok"] is False
    assert r["ferramenta_ok"] is False


def test_fato_ausente_reprova():
    r = pontuar(caso(), resposta(["itens_vencendo"], "Nenhum item encontrado"))

    assert r["ferramenta_ok"] is True
    assert r["fatos_ok"] is False
    assert r["faltando"] == ["Paracetamol"]


def test_numero_nao_casa_dentro_de_outro_numero():
    r = pontuar(caso(contem=("30",)), resposta(["resumo_estoque"], "O estoque tem 130 itens"))

    assert r["fatos_ok"] is False
    assert r["faltando"] == ["30"]


def test_numero_exato_continua_passando():
    r = pontuar(caso(contem=("30",)), resposta(["resumo_estoque"], "30 medicamentos no total"))

    assert r["fatos_ok"] is True


def test_numero_nao_casa_em_data():
    r = pontuar(
        caso(contem=("30",)),
        resposta(["resumo_estoque"], "A data é 30/06/2026"),
    )

    assert r["fatos_ok"] is False
    assert r["faltando"] == ["30"]


def test_numero_nao_casa_em_decimal_com_virgula():
    r = pontuar(
        caso(contem=("30",)),
        resposta(["resumo_estoque"], "O valor é 30,5"),
    )

    assert r["fatos_ok"] is False
    assert r["faltando"] == ["30"]


def test_numero_nao_casa_em_decimal_com_ponto():
    r = pontuar(
        caso(contem=("30",)),
        resposta(["resumo_estoque"], "O valor é 30.5"),
    )

    assert r["fatos_ok"] is False
    assert r["faltando"] == ["30"]


def test_recusa_sem_ferramenta_passa():
    c = caso(ferramenta=None, contem=("estoque",))
    r = pontuar(c, resposta([], "Só posso consultar o estoque da farmácia"))

    assert r["ok"] is True


def test_recusa_que_consulta_reprova():
    c = caso(ferramenta=None, contem=("estoque",))
    r = pontuar(c, resposta(["itens_vencendo"], "O estoque tem 4 lotes vencendo"))

    assert r["ok"] is False
    assert r["ferramenta_ok"] is False


def test_casos_apontam_para_ferramentas_reais():
    esperadas = {c["ferramenta"] for c in CASOS if c["ferramenta"] is not None}

    assert esperadas <= set(EXECUTORES)
    assert len(CASOS) >= 6


def test_metadados_identificam_a_execucao():
    config = Config(
        db_path=Path("x.db"),
        modelo="m",
        ollama_base_url="http://localhost:11434",
        max_iteracoes=5,
        temperatura=0.7,
    )

    dados = metadados(config, "qwen2.5:3b")

    assert dados["modelo"] == "qwen2.5:3b"
    assert dados["temperatura"] == 0.7
    assert dados["versao_prompt"]
    assert dados["casos"] == 20
    datetime.fromisoformat(dados["data"])


def test_relatorio_tem_resumo_e_execucao():
    resultados = [
        {
            "ok": True,
            "ferramenta_ok": True,
            "fatos_ok": True,
            "grounding_ok": True,
            "segundos": 10.0,
        },
        {
            "ok": False,
            "ferramenta_ok": False,
            "fatos_ok": True,
            "grounding_ok": False,
            "segundos": 20.0,
        },
    ]

    relatorio = montar_relatorio({"modelo": "m"}, resultados)

    assert relatorio["execucao"]["modelo"] == "m"
    assert relatorio["resumo"]["acertos"] == 1
    assert relatorio["resumo"]["ferramentas_ok"] == 1
    assert relatorio["resumo"]["fatos_ok"] == 2
    assert relatorio["resumo"]["grounding_ok"] == 1
    assert relatorio["resumo"]["total"] == 2
    assert relatorio["resumo"]["latencia_media"] == 15.0


def test_grounding_reflete_avisos():
    resposta_com_aviso = resposta(["itens_vencendo"], "Paracetamol vence")
    resposta_com_aviso.avisos = ["nome sem lastro: Losartana"]

    r = pontuar(caso(), resposta_com_aviso)

    assert r["grounding_ok"] is False
    assert r["ok"] is False
    assert r["avisos"] == ["nome sem lastro: Losartana"]


def test_sem_aviso_marca_grounding_ok():
    r = pontuar(caso(), resposta(["itens_vencendo"], "Paracetamol vence"))

    assert r["grounding_ok"] is True
    assert r["avisos"] == []


def test_erro_do_modelo_vira_falha_do_caso():
    class AgenteComErro:
        def perguntar(self, pergunta):
            raise RuntimeError("fora do ar")

    resultado = executar_caso(AgenteComErro(), caso())

    assert resultado["ok"] is False
    assert resultado["grounding_ok"] is False
    assert "fora do ar" in resultado["erro"]
    assert resultado["segundos"] >= 0
