"""Testes da linha de comando."""

from datetime import date

import pytest

from estoque_ia import cli
from estoque_ia.agente import Agente, ErroAgente, ErroClienteLLM
from tests.fakes import FakeOllama, resposta_ferramenta, resposta_texto


@pytest.fixture
def agente(conn):
    """Fábrica de agentes com respostas roteirizadas do modelo."""

    def criar(*respostas):
        return Agente(
            conn,
            FakeOllama(list(respostas)),
            modelo="fake",
            hoje=date(2026, 6, 15),
        )

    return criar


def test_perguntar(monkeypatch, capsys, agente):
    fake = agente(
        resposta_ferramenta("abaixo_do_minimo", {}),
        resposta_texto("Dipirona está abaixo do mínimo."),
    )
    monkeypatch.setattr(cli, "criar_agente", lambda config: fake)

    assert cli.main(["perguntar", "Quais itens estão abaixo do mínimo?"]) == 0
    assert "Dipirona" in capsys.readouterr().out


def test_perguntar_avisa_resposta_incompleta(monkeypatch, capsys, agente):
    fake = agente(
        {
            "message": {"role": "assistant", "content": "Lista parcial"},
            "done_reason": "length",
        }
    )
    monkeypatch.setattr(cli, "criar_agente", lambda config: fake)

    assert cli.main(["perguntar", "Lista"]) == 0

    capturado = capsys.readouterr()
    assert "Lista parcial" in capturado.out
    assert "[resposta incompleta]" in capturado.err


def test_perguntar_avisa_grounding(monkeypatch, capsys, agente):
    fake = agente(
        resposta_ferramenta("itens_vencidos", {}),
        resposta_texto("Losartana venceu."),
    )
    monkeypatch.setattr(cli, "criar_agente", lambda config: fake)

    assert cli.main(["perguntar", "Quais venceram?"]) == 0

    capturado = capsys.readouterr()
    assert "Losartana venceu." in capturado.out
    assert "[grounding]" in capturado.err
    assert "Losartana" in capturado.err


def test_perguntar_mostra_ferramentas(monkeypatch, capsys, agente):
    fake = agente(
        resposta_ferramenta("itens_vencendo", {"dias": 30}),
        resposta_texto("Quatro lotes vencem em 30 dias."),
    )
    monkeypatch.setattr(cli, "criar_agente", lambda config: fake)

    assert (
        cli.main(["perguntar", "O que vence nos próximos 30 dias?", "--mostrar-ferramentas"])
        == 0
    )
    saida = capsys.readouterr().out
    assert "[ferramentas: itens_vencendo(dias=30) |" in saida


def test_perguntar_mostra_trace(monkeypatch, capsys, agente):
    fake = agente(
        resposta_ferramenta("itens_vencendo", {"dias": 30}),
        resposta_texto("Quatro lotes vencem."),
    )
    monkeypatch.setattr(cli, "criar_agente", lambda config: fake)

    assert cli.main(["perguntar", "O que vence?", "--trace"]) == 0

    saida = capsys.readouterr().out
    assert "[trace] [1]" in saida
    assert "itens_vencendo(dias=30)" in saida


def test_chat_responde_e_sai(monkeypatch, capsys, agente):
    fake = agente(
        resposta_ferramenta("itens_vencendo", {"dias": 30}),
        resposta_texto("Paracetamol vence primeiro."),
    )
    monkeypatch.setattr(cli, "criar_agente", lambda config: fake)
    respostas = iter(["O que vence nos próximos 30 dias?", "sair"])
    monkeypatch.setattr("builtins.input", lambda _: next(respostas))

    assert cli.main(["chat"]) == 0
    assert "Paracetamol" in capsys.readouterr().out


def test_chat_ignora_linha_vazia(monkeypatch, capsys, agente):
    fake = agente()
    monkeypatch.setattr(cli, "criar_agente", lambda config: fake)
    respostas = iter(["", "sair"])
    monkeypatch.setattr("builtins.input", lambda _: next(respostas))

    assert cli.main(["chat"]) == 0
    assert fake.cliente.chamadas == []


def test_chat_encerra_com_eof(monkeypatch, agente):
    fake = agente()
    monkeypatch.setattr(cli, "criar_agente", lambda config: fake)

    def eof(_):
        raise EOFError

    monkeypatch.setattr("builtins.input", eof)

    assert cli.main(["chat"]) == 0


def test_ferramentas_nao_precisa_de_banco(monkeypatch, capsys):
    def nao_deveria_chamar(config):
        raise AssertionError("não deveria criar agente")

    monkeypatch.setattr(cli, "criar_agente", nao_deveria_chamar)

    assert cli.main(["ferramentas"]) == 0
    saida = capsys.readouterr().out
    assert "buscar_medicamento" in saida
    assert "resumo_estoque" in saida


def test_pergunta_invalida_retorna_um(monkeypatch, capsys, agente):
    fake = agente()
    monkeypatch.setattr(cli, "criar_agente", lambda config: fake)

    assert cli.main(["perguntar", "   "]) == 1
    assert "Traceback" not in capsys.readouterr().err


def test_erro_de_configuracao_retorna_dois(monkeypatch, capsys):
    def erro(config):
        raise ErroAgente("sem banco")

    monkeypatch.setattr(cli, "criar_agente", erro)

    assert cli.main(["perguntar", "oi"]) == 2
    assert "sem banco" in capsys.readouterr().err


def test_erro_do_ollama_retorna_tres(monkeypatch, capsys, conn):
    class ClienteComErro(FakeOllama):
        def criar_mensagem(self, **kwargs):
            raise ErroClienteLLM("fora do ar")

    fake = Agente(conn, ClienteComErro([]), modelo="fake", hoje=date(2026, 6, 15))
    monkeypatch.setattr(cli, "criar_agente", lambda config: fake)

    assert cli.main(["perguntar", "Oi"]) == 3
    erro = capsys.readouterr().err
    assert "Ollama" in erro
    assert "Traceback" not in erro
