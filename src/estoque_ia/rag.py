"""RAG mínimo: 3 documentos da farmácia, chunk por parágrafo e cosseno.

Sem vector DB e sem dependência: os embeddings vêm do Ollama
(`nomic-embed-text`) e a busca é uma conta em Python. Serve para ver o modelo
responder com base em texto, e não só com SQL.
"""

import json
import math
from functools import partial
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from estoque_ia.config import Config, carregar_config

DOCUMENTOS = {
    "armazenamento": (
        "Medicamentos termolábeis, como insulina, ficam na geladeira entre 2 °C e 8 °C, "
        "longe da parede do fundo para não congelar.\n\n"
        "Os demais medicamentos ficam em armário fechado, ao abrigo de luz e umidade, "
        "com temperatura entre 15 °C e 25 °C. Não guardar caixas no chão."
    ),
    "descarte": (
        "Lote vencido é retirado da prateleira no primeiro dia do mês e separado em "
        "caixa vermelha identificada como 'não dispensar'.\n\n"
        "O descarte é registrado no livro de ocorrências com lote, quantidade e data, "
        "e a retirada física acontece em até 30 dias com a empresa coletora."
    ),
    "reposicao": (
        "Quando o estoque válido de um item fica abaixo do mínimo, abrir pedido no "
        "mesmo dia e conferir a quantidade na entrega em dupla checagem.\n\n"
        "Itens com consumo médio alto têm pedido semanal; os demais, pedido quinzenal. "
        "O pedido não pode ser feito com base em lote vencido."
    ),
}

FERRAMENTA = {
    "name": "buscar_documento",
    "description": (
        "Usar para consultar os procedimentos escritos da farmacia: onde guardar cada "
        "medicamento (geladeira ou armario), como descartar lote vencido e quando repor "
        "o estoque. E consulta interna, nao orientacao medica."
    ),
    "input_schema": {
        "type": "object",
        "properties": {"pergunta": {"type": "string"}},
        "required": ["pergunta"],
    },
}

# Embedding é a parte cara; o mesmo texto não é embedado duas vezes na sessão.
_CACHE: dict[tuple[str, str, str], list[float]] = {}

# Cosseno mínimo para considerar um trecho relevante. Valor provisório,
# calibrado com nomic-embed-text; revisar se o modelo de embedding mudar.
LIMIAR_RELEVANCIA = 0.67


def chunkar(texto: str) -> list[str]:
    """Chunk = parágrafo; estes documentos são curtos e não precisam de mais."""
    return [parte.strip() for parte in texto.split("\n\n") if parte.strip()]


def similaridade(a: list[float], b: list[float]) -> float:
    """Similaridade de cosseno entre dois vetores; vetor nulo dá 0."""
    produto = sum(x * y for x, y in zip(a, b))
    norma_a = math.sqrt(sum(x * x for x in a))
    norma_b = math.sqrt(sum(y * y for y in b))
    if norma_a == 0 or norma_b == 0:
        return 0.0
    return produto / (norma_a * norma_b)


def _embed_ollama(texto: str, config: Config | None = None) -> list[float]:
    """Gera o embedding do texto pelo Ollama, com cache em memória."""
    config = config or carregar_config()
    base, modelo = config.ollama_base_url, config.modelo_embedding
    chave = (base, modelo, texto)
    if chave in _CACHE:
        return _CACHE[chave]

    payload = json.dumps({"model": modelo, "prompt": texto}).encode("utf-8")
    requisicao = Request(
        f"{base}/api/embeddings",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(requisicao, timeout=config.timeout) as resposta:
            vetor = json.loads(resposta.read().decode("utf-8"))["embedding"]
    except (HTTPError, URLError, TimeoutError, KeyError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Falha ao gerar embedding: {exc}") from exc

    _CACHE[chave] = vetor
    return vetor


def buscar(
    pergunta: str,
    k: int = 2,
    embed=None,
    limiar: float = LIMIAR_RELEVANCIA,
    config: Config | None = None,
) -> dict:
    """Embeda a pergunta e devolve até k trechos com score >= limiar."""
    embed = embed or partial(_embed_ollama, config=config)
    consulta = embed(pergunta)

    trechos = []
    for documento, texto in DOCUMENTOS.items():
        for parte in chunkar(texto):
            trechos.append(
                {
                    "documento": documento,
                    "trecho": parte,
                    # O filtro usa o score bruto; o arredondamento é só exibição.
                    "score": similaridade(consulta, embed(parte)),
                }
            )

    trechos.sort(key=lambda item: item["score"], reverse=True)
    trechos = [trecho for trecho in trechos if trecho["score"] >= limiar][:k]
    for trecho in trechos:
        trecho["score"] = round(trecho["score"], 3)

    if not trechos:
        return {
            "pergunta": pergunta,
            "trechos": [],
            "mensagem": "Nenhum trecho relevante encontrado nos documentos.",
        }

    return {"pergunta": pergunta, "trechos": trechos}


def buscar_documento(
    conn=None, pergunta: str = "", hoje=None, config: Config | None = None
) -> dict:
    """Ferramenta do modelo; `conn` e `hoje` existem só para o registro padrão."""
    if not isinstance(pergunta, str) or not pergunta.strip():
        raise ValueError("pergunta nao pode estar vazia")
    return buscar(pergunta.strip(), config=config)
