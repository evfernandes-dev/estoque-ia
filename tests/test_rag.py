import pytest

from estoque_ia import rag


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


def test_buscar_documento_recusa_pergunta_vazia():
    with pytest.raises(ValueError):
        rag.buscar_documento(pergunta="   ")


def test_ferramenta_tem_schema_minimo():
    assert rag.FERRAMENTA["name"] == "buscar_documento"
    assert rag.FERRAMENTA["input_schema"]["required"] == ["pergunta"]
