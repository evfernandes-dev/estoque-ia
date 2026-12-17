"""Conferência simples de nomes e datas citados na resposta final.

Não tenta validar toda a semântica: confere o que é barato e útil — nomes de
medicamentos conhecidos e datas. Se o texto citar um nome ou uma data que não
aparece na pergunta nem no JSON das ferramentas, o agente avisa.
"""

import re
import sqlite3
from datetime import date
from typing import Any

from estoque_ia.ferramentas import normalizar

_DATA_BR = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")
_DATA_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")


def _textos(dados: Any) -> list[str]:
    """Junta todas as strings de uma estrutura aninhada."""
    if isinstance(dados, dict):
        textos: list[str] = []
        for valor in dados.values():
            textos.extend(_textos(valor))
        return textos
    if isinstance(dados, (list, tuple)):
        textos = []
        for item in dados:
            textos.extend(_textos(item))
        return textos
    if isinstance(dados, str):
        return [dados]
    return []


def _bate(nome_norm: str, texto_norm: str) -> bool:
    """Aceita o nome completo ou uma palavra longa dele.

    "Insulina NPH" é considerada com lastro se a pergunta ou o documento falam
    apenas "insulina". Palavras com menos de 4 letras não bastam.
    """
    if nome_norm in texto_norm:
        return True
    return any(
        palavra in texto_norm for palavra in nome_norm.split() if len(palavra) >= 4
    )


def _datas(texto: str) -> set[str]:
    """Extrai datas BR ou ISO do texto, ignorando as inválidas."""
    datas: set[str] = set()
    for dia, mes, ano in _DATA_BR.findall(texto):
        try:
            datas.add(date(int(ano), int(mes), int(dia)).isoformat())
        except ValueError:
            continue
    for ano, mes, dia in _DATA_ISO.findall(texto):
        try:
            datas.add(date(int(ano), int(mes), int(dia)).isoformat())
        except ValueError:
            continue
    return datas


def verificar_resposta(
    conn: sqlite3.Connection,
    pergunta: str,
    texto: str,
    resultados: list[Any],
    hoje: date,
) -> list[str]:
    """Devolve avisos para nomes/datas sem lastro no banco ou na pergunta."""
    texto_norm = normalizar(texto)
    pergunta_norm = normalizar(pergunta)
    lastro_norm = normalizar(" ".join(_textos(resultados)))

    avisos: list[str] = []
    cur = conn.cursor()
    for (nome,) in cur.execute("SELECT nome FROM medicamentos"):
        nome_norm = normalizar(nome)
        if not nome_norm or nome_norm not in texto_norm:
            continue
        if _bate(nome_norm, pergunta_norm) or _bate(nome_norm, lastro_norm):
            continue
        avisos.append(f"nome sem lastro: {nome}")

    datas_permitidas = _datas(pergunta) | {hoje.isoformat()}
    for resultado in resultados:
        for parte in _textos(resultado):
            datas_permitidas |= _datas(parte)

    for data_iso in sorted(_datas(texto)):
        if data_iso not in datas_permitidas:
            avisos.append(f"data sem lastro: {data_iso}")

    return avisos
