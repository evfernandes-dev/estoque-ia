"""Testes do agente e do cliente do Ollama."""

import io
import json
import logging
from datetime import date
from urllib.error import HTTPError, URLError

import pytest

from estoque_ia.agente import (
    Agente,
    ClienteOllama,
    ErroAgente,
    ErroClienteLLM,
    criar_agente,
    formatar_trace,
)
from estoque_ia.config import Config
from estoque_ia.db import conectar, criar_schema
from estoque_ia.ferramentas import (
    EXECUTORES,
    FERRAMENTAS,
    ErroFerramenta,
    executar_ferramenta,
)
from estoque_ia.seed import popular
from tests.fakes import FakeOllama, resposta_ferramenta, resposta_texto


def test_resposta_direta_sem_ferramenta(conn):
    llm = FakeOllama([resposta_texto("Tudo ok")])
    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))

    r = ag.perguntar("oi")

    assert r.texto == "Tudo ok"
    assert len(r.ferramentas_usadas) == 0
    assert r.duracao_ms >= 0
    assert len(llm.chamadas) == 1


def test_fluxo_tool_call(conn):
    llm = FakeOllama(
        [
            resposta_ferramenta("itens_vencendo", {"dias": 30}),
            resposta_texto("Vencem 4"),
        ]
    )

    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))
    r = ag.perguntar("O que vence?")

    assert r.texto == "Vencem 4"
    assert len(r.ferramentas_usadas) == 1
    assert r.ferramentas_usadas[0].nome == "itens_vencendo"

    msgs = llm.chamadas[1]["messages"]

    assert msgs[1]["role"] == "assistant"
    assert msgs[2]["role"] == "tool"
    assert msgs[2]["tool_name"] == "itens_vencendo"
    assert "name" not in msgs[2]

    data = json.loads(msgs[2]["content"])
    assert data["total_lotes"] == 4


def test_duas_tool_calls_na_mesma_resposta(conn):
    llm = FakeOllama(
        [
            {
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "function": {
                                "name": "itens_vencidos",
                                "arguments": {},
                            }
                        },
                        {
                            "function": {
                                "name": "abaixo_do_minimo",
                                "arguments": {},
                            }
                        },
                    ],
                }
            },
            resposta_texto("Consulta concluida"),
        ]
    )

    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))
    ag.perguntar("Consulte os itens")

    mensagens = llm.chamadas[1]["messages"]
    mensagens_tool = [m for m in mensagens if m["role"] == "tool"]

    assert len(mensagens_tool) == 2


def test_erros_ferramenta_continuam(conn):
    llm = FakeOllama(
        [
            resposta_ferramenta("naoexiste", {}),
            resposta_texto("Fim"),
        ]
    )

    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))
    r = ag.perguntar("x")

    assert r.ferramentas_usadas[0].erro is True
    assert ag.cliente.chamadas[1]["messages"][2]["role"] == "tool"
    assert ag.cliente.chamadas[1]["messages"][2]["content"]
    assert ag.cliente.chamadas[0]["tools"] == FERRAMENTAS


def test_limite_iteracoes(conn):
    llm = FakeOllama([resposta_ferramenta("itens_vencidos", {}) for _ in range(10)])

    ag = Agente(
        conn,
        llm,
        modelo="m",
        max_iteracoes=3,
        hoje=date(2026, 6, 15),
    )

    r = ag.perguntar("x")

    assert r.incompleta is True
    assert len(llm.chamadas) == 3


def test_perguntas_invalidas(conn):
    llm = FakeOllama([])
    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))

    try:
        ag.perguntar("")
        raise AssertionError
    except ValueError:
        pass

    try:
        ag.perguntar("a" * 1001)
        raise AssertionError
    except ValueError:
        pass

    assert len(llm.chamadas) == 0


def test_system_tem_data_e_regras(conn):
    llm = FakeOllama([resposta_texto("ok")])
    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))

    ag.perguntar("x")

    system = llm.chamadas[0]["system"]

    assert "2026-06-15" in system
    assert "somente leitura" in system
    assert "nunca inventar" in system


def test_ferramentas_e_executores_coerentes():
    assert set(EXECUTORES.keys()) == set([t["name"] for t in FERRAMENTAS])

    for ferramenta in FERRAMENTAS:
        for req in ferramenta["input_schema"].get("required", []):
            assert req in ferramenta["input_schema"]["properties"]

    json.dumps(FERRAMENTAS)


def _embed_fake(texto, config=None):
    """Embedding de brinquedo: conta palavras-chave em vez de chamar o Ollama."""
    texto = texto.lower()
    return [
        texto.count("insulina") + texto.count("geladeira") + texto.count("temperatura"),
        texto.count("vencid") + texto.count("descarte") + texto.count("lixo"),
        texto.count("repos") + texto.count("minimo") + texto.count("pedido"),
    ]


def test_executar_ferramenta_todas(conn, monkeypatch):
    monkeypatch.setattr("estoque_ia.rag._embed_ollama", _embed_fake)
    chaves = {
        "buscar_medicamento": "medicamentos",
        "itens_vencendo": "itens",
        "itens_vencidos": "itens",
        "abaixo_do_minimo": "itens",
        "consumo_medio": "encontrado",
        "sem_saida": "itens",
        "resumo_estoque": "total_lotes",
        "buscar_documento": "trechos",
    }
    for nome in EXECUTORES:
        if nome == "buscar_medicamento":
            saida = executar_ferramenta(
                conn,
                nome,
                {"nome": "dipirona"},
                hoje=date(2026, 6, 15),
            )
        elif nome in ["itens_vencendo", "sem_saida"]:
            saida = executar_ferramenta(
                conn,
                nome,
                {"dias": 30},
                hoje=date(2026, 6, 15),
            )
        elif nome == "consumo_medio":
            saida = executar_ferramenta(
                conn,
                nome,
                {"nome": "Losartana", "meses": 3},
                hoje=date(2026, 6, 15),
            )
        elif nome == "buscar_documento":
            saida = executar_ferramenta(
                conn,
                nome,
                {"pergunta": "onde guardar insulina"},
                hoje=date(2026, 6, 15),
            )
        else:
            saida = executar_ferramenta(
                conn,
                nome,
                {},
                hoje=date(2026, 6, 15),
            )
        # O retorno precisa ser JSON de verdade com a chave principal da
        # ferramenta, senão o teste passaria mesmo se tudo devolvesse {}.
        dados = json.loads(saida)
        assert isinstance(dados, dict)
        assert chaves[nome] in dados


def test_executar_ferramenta_recusa_argumento_inventado(conn):
    with pytest.raises(ErroFerramenta) as exc:
        executar_ferramenta(
            conn,
            "itens_vencendo",
            {"dias": 30, "inventado": 1},
            hoje=date(2026, 6, 15),
        )

    # A mensagem volta para o modelo, então precisa dizer o que é aceito.
    assert "Argumentos validos: dias" in str(exc.value)


def test_executar_ferramenta_converte_inteiro_em_texto(conn):
    # Modelos pequenos às vezes mandam "30" no lugar de 30.
    saida = executar_ferramenta(
        conn,
        "itens_vencendo",
        {"dias": "30"},
        hoje=date(2026, 6, 15),
    )

    assert json.loads(saida)["dias"] == 30


def test_executar_ferramenta_desconhecida(conn):
    with pytest.raises(ErroFerramenta):
        executar_ferramenta(conn, "dropar_tabela", {})


def test_criar_agente_sem_banco(tmp_path):
    cfg = Config(
        db_path=tmp_path / "naoexiste.db",
        modelo="llama3.2:1b",
        ollama_base_url="http://localhost:11434",
        max_iteracoes=5,
    )

    try:
        criar_agente(cfg)
        raise AssertionError
    except ErroAgente:
        pass


def test_falha_no_embedding_nao_derruba_o_agente(conn, monkeypatch):
    def explode(texto, config=None):
        raise RuntimeError("ollama fora")

    monkeypatch.setattr("estoque_ia.rag._embed_ollama", explode)
    llm = FakeOllama(
        [
            resposta_ferramenta("buscar_documento", {"pergunta": "insulina"}),
            resposta_texto("Nao consegui consultar os documentos."),
        ]
    )
    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))

    r = ag.perguntar("Onde guardo a insulina?")

    assert r.ferramentas_usadas[0].erro is True
    assert r.texto == "Nao consegui consultar os documentos."


def test_ausencia_de_contexto_nao_marca_erro(conn, monkeypatch):
    monkeypatch.setattr(
        "estoque_ia.rag.buscar",
        lambda pergunta, config=None: {
            "pergunta": pergunta,
            "trechos": [],
            "mensagem": "Nenhum trecho relevante encontrado nos documentos.",
        },
    )
    llm = FakeOllama(
        [
            resposta_ferramenta("buscar_documento", {"pergunta": "fora do escopo"}),
            resposta_texto("Nao encontrei contexto suficiente."),
        ]
    )
    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))

    r = ag.perguntar("Pergunta fora do escopo")

    assert len(r.ferramentas_usadas) == 1
    assert r.ferramentas_usadas[0].erro is False
    assert r.ferramentas_usadas[0].resultado["trechos"] == []
    assert r.texto == "Nao encontrei contexto suficiente."


def test_criar_agente_passa_config_para_o_cliente(tmp_path):
    db = tmp_path / "t.db"
    conexao = conectar(db)
    criar_schema(conexao)
    popular(conexao, date(2026, 6, 15))
    conexao.close()

    config = Config(
        db_path=db,
        modelo="m",
        ollama_base_url="http://localhost:11434",
        max_iteracoes=3,
        timeout=45,
        temperatura=0.7,
        max_tokens=2048,
        num_ctx=8192,
    )

    agente = criar_agente(config)

    assert agente.cliente.timeout == 45
    assert agente.cliente.temperatura == 0.7
    assert agente.cliente.num_ctx == 8192
    assert agente.max_tokens == 2048
    agente.conn.close()


def test_cliente_ollama_chamadas(monkeypatch):
    class FakeHTTPResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self):
            return json.dumps({"message": {"role": "assistant", "content": "ok"}}).encode("utf-8")

    captura = {}

    def fake_urlopen(request, timeout):
        captura["request"] = request
        captura["timeout"] = timeout
        return FakeHTTPResponse()

    monkeypatch.setattr("estoque_ia.agente.urlopen", fake_urlopen)

    cli = ClienteOllama(base_url="http://localhost:11434", temperatura=0.7)

    r = cli.criar_mensagem(
        model="llama3.2:1b",
        system="sistema",
        messages=[{"role": "user", "content": "oi"}],
        tools=FERRAMENTAS,
        max_tokens=100,
    )

    assert r["message"]["content"] == "ok"

    requisicao = captura["request"]

    assert requisicao.full_url == "http://localhost:11434/api/chat"
    assert captura["timeout"] == 120

    payload = json.loads(requisicao.data.decode("utf-8"))

    assert payload["model"] == "llama3.2:1b"
    assert payload["stream"] is False
    assert payload["options"]["temperature"] == 0.7
    assert payload["options"]["num_ctx"] == 4096
    assert payload["messages"][0]["role"] == "system"
    assert payload["messages"][1]["role"] == "user"
    assert payload["tools"][0]["function"]["name"] == FERRAMENTAS[0]["name"]


def _chamar_cliente():
    return ClienteOllama().criar_mensagem(
        model="m",
        system="s",
        messages=[{"role": "user", "content": "x"}],
        tools=[],
        max_tokens=10,
    )


def test_cliente_ollama_erro_http(monkeypatch):
    def fake_urlopen(request, timeout):
        raise HTTPError(request.full_url, 500, "erro", None, io.BytesIO(b"falha"))

    monkeypatch.setattr("estoque_ia.agente.urlopen", fake_urlopen)

    with pytest.raises(ErroClienteLLM) as exc:
        _chamar_cliente()

    assert "500" in str(exc.value)


def test_cliente_ollama_erro_de_conexao(monkeypatch):
    def fake_urlopen(request, timeout):
        raise URLError("sem conexao")

    monkeypatch.setattr("estoque_ia.agente.urlopen", fake_urlopen)

    with pytest.raises(ErroClienteLLM) as exc:
        _chamar_cliente()

    assert "conectar" in str(exc.value)


def test_cliente_ollama_timeout(monkeypatch):
    def fake_urlopen(request, timeout):
        raise TimeoutError("timeout")

    monkeypatch.setattr("estoque_ia.agente.urlopen", fake_urlopen)

    with pytest.raises(ErroClienteLLM) as exc:
        _chamar_cliente()

    assert "demorou" in str(exc.value)


def test_cliente_ollama_json_invalido(monkeypatch):
    class RespostaInvalida:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self):
            return b"{"

    monkeypatch.setattr(
        "estoque_ia.agente.urlopen", lambda *args, **kwargs: RespostaInvalida()
    )

    with pytest.raises(ErroClienteLLM) as exc:
        _chamar_cliente()

    assert "invalida" in str(exc.value)


def test_trace_registra_iteracao_e_ferramenta(conn):
    llm = FakeOllama(
        [
            resposta_ferramenta("itens_vencendo", {"dias": 30}),
            resposta_texto("Vencem 4"),
        ]
    )
    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))

    r = ag.perguntar("O que vence?")

    assert len(r.trace) == 2
    assert r.trace[0]["iteracao"] == 1
    assert r.trace[0]["ferramentas"][0]["ferramenta"] == "itens_vencendo"
    assert r.trace[0]["ferramentas"][0]["argumentos"] == {"dias": 30}
    assert r.trace[0]["ferramentas"][0]["ms"] >= 0
    assert r.trace[1]["ferramentas"] == []


def test_erro_de_ferramenta_gera_log(conn, caplog):
    llm = FakeOllama(
        [
            resposta_ferramenta("ferramenta_inexistente", {}),
            resposta_texto("ok"),
        ]
    )
    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))

    with caplog.at_level(logging.WARNING, logger="estoque_ia.agente"):
        r = ag.perguntar("teste")

    assert r.ferramentas_usadas[0].erro is True
    assert "ferramenta" in caplog.text


def test_grounding_marca_nome_sem_lastro(conn):
    llm = FakeOllama(
        [
            resposta_ferramenta("itens_vencidos", {}),
            resposta_texto("Losartana e Ibuprofeno estao vencidos."),
        ]
    )
    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))

    r = ag.perguntar("Quais lotes estao vencidos?")

    assert any("Losartana" in aviso for aviso in r.avisos)
    assert not any("Ibuprofeno" in aviso for aviso in r.avisos)


def test_grounding_aceita_nome_do_payload(conn):
    llm = FakeOllama(
        [
            resposta_ferramenta("itens_vencidos", {}),
            resposta_texto("Ibuprofeno esta vencido."),
        ]
    )
    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))

    r = ag.perguntar("Quais lotes estao vencidos?")

    assert r.avisos == []


def test_resposta_truncada_marca_incompleta(conn):
    llm = FakeOllama(
        [
            {
                "message": {"role": "assistant", "content": "Lista parcial"},
                "done_reason": "length",
            }
        ]
    )
    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))

    r = ag.perguntar("O que vence?")

    assert r.texto == "Lista parcial"
    assert r.incompleta is True


def test_resposta_com_stop_nao_marca_incompleta(conn):
    llm = FakeOllama(
        [
            {
                "message": {"role": "assistant", "content": "Resposta completa"},
                "done_reason": "stop",
            }
        ]
    )
    ag = Agente(conn, llm, modelo="m", hoje=date(2026, 6, 15))

    r = ag.perguntar("O que vence?")

    assert r.incompleta is False


def test_formatar_trace_vira_linha_legivel():
    trace = [
        {
            "iteracao": 1,
            "ms_modelo": 1200,
            "tokens": {"prompt": 300, "resposta": 40},
            "ferramentas": [
                {
                    "ferramenta": "itens_vencendo",
                    "argumentos": {"dias": 30},
                    "ms": 250,
                    "erro": False,
                }
            ],
        },
        {"iteracao": 2, "ms_modelo": 800, "ferramentas": []},
    ]

    linhas = formatar_trace(trace)

    assert linhas[0] == "[1] modelo 1.2s | 300p/40r | itens_vencendo(dias=30) 0.2s"
    assert linhas[1] == "[2] modelo 0.8s"
    assert formatar_trace([]) == []
