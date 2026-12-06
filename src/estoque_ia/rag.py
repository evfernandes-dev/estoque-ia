"""RAG mínimo: 3 documentos da farmácia separados em parágrafos.

O embedding e a busca por cosseno entram depois; aqui é só o conteúdo e a
quebra em chunks.
"""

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


def chunkar(texto: str) -> list[str]:
    """Chunk = parágrafo; estes documentos são curtos e não precisam de mais."""
    return [parte.strip() for parte in texto.split("\n\n") if parte.strip()]
