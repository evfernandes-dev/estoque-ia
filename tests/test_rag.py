"""Testes da busca por similaridade, com embeddings falsos."""

import json
import math
from urllib.error import URLError

import pytest

from estoque_ia import rag
from estoque_ia.agente import criar_agente
from estoque_ia.config import Config
from estoque_ia.db import conectar, criar_schema
from tests.fakes import FakeOllama, resposta_ferramenta, resposta_texto


def embed_fake(texto):
    texto = texto.lower()
    return [
        texto.count("insulina") + texto.count("geladeira") + texto.count("temperatura"),
        texto.count("vencid") + texto.count("descarte") + texto.count("lixo"),
        texto.count("repos") + texto.count("minimo") + texto.count("pedido"),
    ]


def test_chunkar_quebra_por_paragrafo():
    assert rag.chunkar("um\n\n dois \n\n\n") == ["um", "dois"]


def test_similaridade():
    assert rag.similaridade([1, 0], [1, 0]) == pytest.approx(1.0)
    assert rag.similaridade([1, 0], [0, 1]) == pytest.approx(0.0)
    assert rag.similaridade([0, 0], [1, 0]) == 0.0


def test_buscar_acha_o_documento_certo():
    resultado = rag.buscar("onde devo guardar a insulina?", embed=embed_fake)

    assert resultado["trechos"][0]["documento"] == "armazenamento"
    assert "geladeira" in resultado["trechos"][0]["trecho"]


def test_buscar_limita_k():
    resultado = rag.buscar("descarte de vencido", k=2, embed=embed_fake)

    assert len(resultado["trechos"]) == 2
    assert resultado["trechos"][0]["documento"] == "descarte"


def embed_com_score(score):
    """Todos os trechos têm o mesmo cosseno controlado com a pergunta."""
    vetor_doc = [score, math.sqrt(max(0.0, 1 - score**2))]

    def embed(texto):
        if texto == "pergunta":
            return [1.0, 0.0]
        return vetor_doc

    return embed


def test_buscar_sem_relevancia_retorna_lista_vazia():
    resultado = rag.buscar("pergunta", k=2, embed=embed_com_score(0.0), limiar=0.67)

    assert resultado["trechos"] == []
    assert "mensagem" in resultado
    assert "estoque" not in resultado["mensagem"].lower()
    assert "vazio" not in resultado["mensagem"].lower()


def test_buscar_relevante_retorna_trecho():
    resultado = rag.buscar("pergunta", k=2, embed=embed_com_score(1.0), limiar=0.67)

    assert resultado["trechos"]
    assert resultado["trechos"][0]["score"] == 1.0
    assert "mensagem" not in resultado


def test_buscar_score_exatamente_no_limiar_passa():
    resultado = rag.buscar("pergunta", k=1, embed=embed_com_score(0.67), limiar=0.67)

    assert len(resultado["trechos"]) == 1
    assert resultado["trechos"][0]["score"] == 0.67


def test_buscar_score_abaixo_do_limiar_nao_passa():
    resultado = rag.buscar("pergunta", k=2, embed=embed_com_score(0.66), limiar=0.67)

    assert resultado["trechos"] == []


def test_buscar_limiar_usa_score_bruto_antes_de_arredondar():
    # 0.6696 arredondado seria 0.67, mas o score real fica abaixo do limiar.
    resultado = rag.buscar("pergunta", k=2, embed=embed_com_score(0.6696), limiar=0.67)

    assert resultado["trechos"] == []


def test_buscar_retorna_so_um_quando_apenas_um_passa():
    trecho_bom = rag.chunkar(rag.DOCUMENTOS["armazenamento"])[0]

    def embed(texto):
        if texto in ("pergunta", trecho_bom):
            return [1.0, 0.0]
        return [0.0, 1.0]

    resultado = rag.buscar("pergunta", k=2, embed=embed, limiar=0.67)

    assert len(resultado["trechos"]) == 1
    assert resultado["trechos"][0]["documento"] == "armazenamento"


def test_buscar_falha_de_embedding_continua_erro():
    def explode(texto):
        raise RuntimeError("falha no embedding")

    with pytest.raises(RuntimeError):
        rag.buscar("pergunta", embed=explode, limiar=0.67)


def test_buscar_documento_sem_contexto_nao_e_erro(monkeypatch):
    monkeypatch.setattr(
        rag,
        "buscar",
        lambda pergunta, config=None: {
            "pergunta": pergunta,
            "trechos": [],
            "mensagem": "Nenhum trecho relevante encontrado nos documentos.",
        },
    )

    resultado = rag.buscar_documento(pergunta="fora do escopo")

    assert resultado["trechos"] == []
    assert "mensagem" in resultado


def test_buscar_documento_recusa_pergunta_vazia():
    with pytest.raises(ValueError):
        rag.buscar_documento(pergunta="   ")


def test_ferramenta_tem_schema_minimo():
    assert rag.FERRAMENTA["name"] == "buscar_documento"
    assert rag.FERRAMENTA["input_schema"]["required"] == ["pergunta"]


class RespostaFake:
    def __init__(self, corpo):
        self.corpo = corpo

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def read(self):
        return self.corpo


def test_embed_ollama_erro_de_rede_vira_runtimeerror(monkeypatch):
    rag._CACHE.clear()

    def explode(*args, **kwargs):
        raise URLError("fora do ar")

    monkeypatch.setattr("estoque_ia.rag.urlopen", explode)

    with pytest.raises(RuntimeError):
        rag._embed_ollama("texto-erro-rede")


def test_embed_ollama_json_invalido_vira_runtimeerror(monkeypatch):
    rag._CACHE.clear()
    monkeypatch.setattr(
        "estoque_ia.rag.urlopen", lambda *args, **kwargs: RespostaFake(b"{")
    )

    with pytest.raises(RuntimeError):
        rag._embed_ollama("texto-json-invalido")


def test_embedding_usa_o_config_do_agente_e_nao_o_ambiente(tmp_path, monkeypatch):
    rag._CACHE.clear()
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://do-ambiente:1")
    monkeypatch.setenv("OLLAMA_EMBED_MODEL", "embed-do-ambiente")
    monkeypatch.setenv("OLLAMA_TIMEOUT", "1")
    pedidos = []

    def fake_urlopen(request, timeout):
        pedidos.append((request.full_url, json.loads(request.data)["model"], timeout))
        return RespostaFake(b'{"embedding": [1.0]}')

    monkeypatch.setattr("estoque_ia.rag.urlopen", fake_urlopen)
    config = Config(
        db_path=tmp_path / "t.db",
        modelo="m",
        ollama_base_url="http://do-config:11434",
        max_iteracoes=2,
        timeout=45,
        modelo_embedding="embed-do-config",
    )
    with conectar(config.db_path) as conexao:
        criar_schema(conexao)
    agente = criar_agente(config)
    agente.cliente = FakeOllama(
        [resposta_ferramenta("buscar_documento", {"pergunta": "insulina"}), resposta_texto("ok")]
    )

    agente.perguntar("Onde guardo a insulina?")
    agente.conn.close()

    assert set(pedidos) == {("http://do-config:11434/api/embeddings", "embed-do-config", 45)}


def test_embed_ollama_reaproveita_cache(monkeypatch):
    rag._CACHE.clear()
    chamadas = []

    def fake_urlopen(request, timeout):
        chamadas.append(request)
        return RespostaFake(json.dumps({"embedding": [1.0, 2.0]}).encode("utf-8"))

    monkeypatch.setattr("estoque_ia.rag.urlopen", fake_urlopen)

    primeiro = rag._embed_ollama("texto-cache")
    segundo = rag._embed_ollama("texto-cache")

    assert primeiro == [1.0, 2.0]
    assert segundo == [1.0, 2.0]
    assert len(chamadas) == 1
