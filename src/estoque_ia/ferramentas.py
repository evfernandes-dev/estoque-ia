"""As ferramentas do agente: o contrato que o modelo vê e o SQL que roda.

O modelo não escreve SQL. Ele escolhe uma destas funções, o código valida os
argumentos contra a assinatura real e executa uma consulta parametrizada.
"""

import inspect
import json
import sqlite3
import unicodedata
from datetime import date, timedelta

from estoque_ia import rag
from estoque_ia.config import Config


class ErroFerramenta(ValueError):
    """Erro de entrada ou de consulta que pode ser mostrado ao usuário."""


def normalizar(texto: str | None) -> str:
    """Deixa o texto comparável: sem acento, sem caixa e sem espaços sobrando."""
    if not texto:
        return ""
    # NFKD separa a letra do acento; depois a gente joga fora só os acentos.
    decomposto = unicodedata.normalize("NFKD", str(texto))
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return sem_acento.strip().casefold()


# Contrato exposto ao modelo. A descrição é o que decide qual ferramenta ele
# escolhe, então ela importa tanto quanto o SQL.
FERRAMENTAS = [
    {
        "name": "buscar_medicamento",
        "description": (
            "Usar quando a pergunta citar o nome de um medicamento: estoque atual, "
            "lotes, validade, quando vence ou situacao."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"nome": {"type": "string"}},
            "required": ["nome"],
        },
    },
    {
        "name": "itens_vencendo",
        "description": (
            "Usar para listar lotes que vencem em ate X dias, sem citar um medicamento "
            "especifico. Nao aceita o nome de um medicamento."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"dias": {"type": "integer", "minimum": 1, "maximum": 365}},
            "required": [],
        },
    },
    {
        "name": "itens_vencidos",
        "description": "Usar quando perguntarem sobre lotes ja vencidos com estoque. Nao aceita argumentos.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "abaixo_do_minimo",
        "description": (
            "Usar quando perguntarem sobre medicamentos abaixo do estoque minimo. "
            "Nao aceita argumentos."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "consumo_medio",
        "description": (
            "Usar quando perguntarem sobre consumo medio ou autonomia de um medicamento."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "nome": {"type": "string"},
                "meses": {"type": "integer", "minimum": 1, "maximum": 12},
            },
            "required": ["nome"],
        },
    },
    {
        "name": "sem_saida",
        "description": "Usar quando perguntarem sobre medicamentos parados sem saida ha X dias.",
        "input_schema": {
            "type": "object",
            "properties": {"dias": {"type": "integer", "minimum": 1, "maximum": 365}},
            "required": [],
        },
    },
    {
        "name": "resumo_estoque",
        "description": "Usar quando perguntarem por um resumo geral do estoque. Nao aceita argumentos.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    rag.FERRAMENTA,
]


def _hoje(h: date | None = None) -> date:
    # Injetar a data deixa os testes determinísticos; em produção usa hoje.
    """Devolve a data informada ou a de hoje."""
    if h is None:
        return date.today()
    return h


def _estoque_utilizavel(cur: sqlite3.Cursor, med_id: int, hoje: date) -> int:
    """Soma só os lotes que ainda podem ser dispensados (nao vencidos).

    É a mesma regra usada por buscar_medicamento, consumo_medio e pela consulta
    agregada de sem_saida, para que "estoque atual" signifique uma coisa só.
    """
    cur.execute(
        "SELECT COALESCE(SUM(quantidade), 0) as total FROM lotes "
        "WHERE medicamento_id = ? AND validade >= ?",
        (med_id, hoje.isoformat()),
    )
    return cur.fetchone()["total"]


def buscar_medicamento(
    conn: sqlite3.Connection, nome: str, hoje: date | None = None
) -> dict:
    """Busca por nome sem diferenciar acento ou maiúscula e devolve até 5 itens.

    O estoque atual usa só lotes ainda válidos (_estoque_utilizavel), então ele
    bate com as demais ferramentas.
    """
    hoje = _hoje(hoje)
    if nome is None or str(nome).strip() == "":
        raise ErroFerramenta("Nome do medicamento nao pode estar vazio")
    if not isinstance(nome, str):
        raise ErroFerramenta("Nome do medicamento deve ser um texto")
    alvo = normalizar(nome)
    cur = conn.cursor()
    cur.execute(
        "SELECT id, nome, concentracao, categoria, estoque_minimo FROM medicamentos"
    )
    candidatos = []
    for row in cur.fetchall():
        # A comparação é feita em Python porque o SQLite não ignora acentos.
        if alvo in normalizar(row["nome"]):
            candidatos.append(dict(row))
    # Nome exato primeiro; a busca parcial continua trazendo os demais.
    candidatos.sort(key=lambda med: normalizar(med["nome"]) != alvo)
    total_correspondencias = len(candidatos)
    candidatos = candidatos[:5]
    resultado_meds = []
    for med in candidatos:
        med_id = med["id"]
        estoque_atual = _estoque_utilizavel(cur, med_id, hoje)
        situacao = (
            "abaixo do minimo" if estoque_atual < med["estoque_minimo"] else "adequado"
        )
        cur.execute(
            "SELECT numero_lote, quantidade, validade FROM lotes "
            "WHERE medicamento_id = ? ORDER BY validade",
            (med_id,),
        )
        lotes = []
        for lote in cur.fetchall():
            validade_d = date.fromisoformat(lote["validade"])
            dias_para_vencer = (validade_d - hoje).days
            lotes.append(
                {
                    "numero_lote": lote["numero_lote"],
                    "quantidade": lote["quantidade"],
                    "validade": lote["validade"],
                    "dias_para_vencer": dias_para_vencer,
                    # O lote continua no histórico, mas só pode ser dispensado
                    # se não venceu e ainda tem quantidade.
                    "disponivel": dias_para_vencer >= 0 and lote["quantidade"] > 0,
                }
            )
        resultado_meds.append(
            {
                "id": med["id"],
                "nome": med["nome"],
                "concentracao": med["concentracao"],
                "categoria": med["categoria"],
                "estoque_minimo": med["estoque_minimo"],
                "estoque_atual": estoque_atual,
                "situacao": situacao,
                "lotes": lotes,
            }
        )
    if not resultado_meds:
        return {"encontrado": False, "total_correspondencias": 0, "medicamentos": []}
    return {
        "encontrado": True,
        "total_correspondencias": total_correspondencias,
        "medicamentos": resultado_meds,
    }


def itens_vencendo(
    conn: sqlite3.Connection, dias: int = 30, hoje: date | None = None
) -> dict:
    """Lotes com estoque que vencem entre hoje e hoje + dias."""
    hoje = _hoje(hoje)
    if not isinstance(dias, int) or isinstance(dias, bool) or dias < 1 or dias > 365:
        raise ErroFerramenta("dias deve ser um inteiro entre 1 e 365")
    data_limite = hoje + timedelta(days=dias)
    cur = conn.cursor()
    cur.execute(
        """
        SELECT m.nome as medicamento, m.concentracao, l.numero_lote, l.quantidade, l.validade
        FROM lotes l
        JOIN medicamentos m ON m.id = l.medicamento_id
        WHERE l.quantidade > 0 AND l.validade >= ? AND l.validade <= ?
        ORDER BY l.validade, m.nome
        """,
        (hoje.isoformat(), data_limite.isoformat()),
    )
    itens = []
    for row in cur.fetchall():
        validade_d = date.fromisoformat(row["validade"])
        itens.append(
            {
                "medicamento": row["medicamento"],
                "concentracao": row["concentracao"],
                "numero_lote": row["numero_lote"],
                "quantidade": row["quantidade"],
                "validade": row["validade"],
                "dias_restantes": (validade_d - hoje).days,
            }
        )
    return {
        "dias": dias,
        "data_limite": data_limite.isoformat(),
        "total_lotes": len(itens),
        "itens": itens,
    }


def itens_vencidos(conn: sqlite3.Connection, hoje: date | None = None) -> dict:
    """Lotes vencidos que ainda têm quantidade em estoque."""
    hoje = _hoje(hoje)
    cur = conn.cursor()
    cur.execute(
        """
        SELECT m.nome as medicamento, m.concentracao, l.numero_lote, l.quantidade, l.validade
        FROM lotes l
        JOIN medicamentos m ON m.id = l.medicamento_id
        WHERE l.quantidade > 0 AND l.validade < ?
        ORDER BY l.validade ASC, m.nome ASC
        """,
        (hoje.isoformat(),),
    )
    itens = []
    for row in cur.fetchall():
        validade_d = date.fromisoformat(row["validade"])
        itens.append(
            {
                "medicamento": row["medicamento"],
                "concentracao": row["concentracao"],
                "numero_lote": row["numero_lote"],
                "quantidade": row["quantidade"],
                "validade": row["validade"],
                "dias_vencido": (hoje - validade_d).days,
            }
        )
    return {"total_lotes": len(itens), "itens": itens}


def abaixo_do_minimo(conn: sqlite3.Connection, hoje: date | None = None) -> dict:
    """Medicamentos cujo estoque válido ficou abaixo do estoque mínimo."""
    hoje = _hoje(hoje)
    cur = conn.cursor()
    cur.execute(
        """
        SELECT m.nome as medicamento, m.concentracao, m.estoque_minimo,
               COALESCE(SUM(l.quantidade), 0) as estoque_atual
        FROM medicamentos m
        LEFT JOIN lotes l ON l.medicamento_id = m.id AND l.validade >= ?
        GROUP BY m.id
        HAVING COALESCE(SUM(l.quantidade), 0) < m.estoque_minimo
        ORDER BY (m.estoque_minimo - COALESCE(SUM(l.quantidade), 0)) DESC, m.nome ASC
        """,
        (hoje.isoformat(),),
    )
    itens = []
    for row in cur.fetchall():
        falta = row["estoque_minimo"] - row["estoque_atual"]
        itens.append(
            {
                "medicamento": row["medicamento"],
                "concentracao": row["concentracao"],
                "estoque_atual": row["estoque_atual"],
                "estoque_minimo": row["estoque_minimo"],
                "falta": falta,
            }
        )
    return {"total": len(itens), "itens": itens}


def consumo_medio(
    conn: sqlite3.Connection, nome: str, meses: int = 3, hoje: date | None = None
) -> dict:
    """Calcula saídas, média mensal e autonomia estimada de um medicamento."""
    hoje = _hoje(hoje)
    if nome is None or str(nome).strip() == "":
        raise ErroFerramenta("Nome do medicamento nao pode estar vazio")
    if not isinstance(nome, str):
        raise ErroFerramenta("Nome do medicamento deve ser um texto")
    if not isinstance(meses, int) or isinstance(meses, bool) or meses < 1 or meses > 12:
        raise ErroFerramenta("meses deve ser um inteiro entre 1 e 12")
    busca = buscar_medicamento(conn, nome, hoje)
    if not busca["encontrado"] or busca["total_correspondencias"] == 0:
        return {"encontrado": False}

    alvo = normalizar(nome)
    exatos = [m for m in busca["medicamentos"] if normalizar(m["nome"]) == alvo]

    if len(exatos) == 1:
        med = exatos[0]
    elif len(exatos) > 1:
        # O banco pode permitir variações de caixa/acento; não escolher uma.
        return {
            "encontrado": True,
            "ambiguo": True,
            "opcoes": [m["nome"] for m in exatos],
        }
    elif busca["total_correspondencias"] > 1 or len(busca["medicamentos"]) > 1:
        opcoes = [m["nome"] for m in busca["medicamentos"]]
        return {"encontrado": True, "ambiguo": True, "opcoes": opcoes}
    else:
        med = busca["medicamentos"][0]

    med_id = med["id"]
    data_ini = hoje - timedelta(days=meses * 30)
    cur = conn.cursor()
    cur.execute(
        "SELECT COALESCE(SUM(quantidade), 0) as total FROM movimentacoes "
        "WHERE medicamento_id = ? AND tipo = 'saida' AND data >= ? AND data <= ?",
        (med_id, data_ini.isoformat(), hoje.isoformat()),
    )
    total_saidas = cur.fetchone()["total"]
    media_mensal = round(total_saidas / meses, 1) if meses > 0 else 0.0
    estoque_atual = med["estoque_atual"]
    if total_saidas == 0:
        autonomia_dias = None
    else:
        autonomia_dias = int(estoque_atual / (total_saidas / (meses * 30)))
    return {
        "encontrado": True,
        "ambiguo": False,
        "medicamento": med["nome"],
        "meses": meses,
        "total_saidas": total_saidas,
        "estoque_atual": estoque_atual,
        "media_mensal": media_mensal,
        "autonomia_dias": autonomia_dias,
    }


def sem_saida(
    conn: sqlite3.Connection, dias: int = 90, hoje: date | None = None
) -> dict:
    """Separa itens parados de itens que nunca tiveram saída registrada."""
    hoje = _hoje(hoje)
    if not isinstance(dias, int) or isinstance(dias, bool) or dias < 1 or dias > 365:
        raise ErroFerramenta("dias deve ser um inteiro entre 1 e 365")
    data_limite = hoje - timedelta(days=dias)
    cur = conn.cursor()
    # Uma consulta só: estoque válido e última movimentação por medicamento.
    # Evita o N+1 que existia quando cada item consultava seus lotes.
    cur.execute(
        """
        SELECT m.id, m.nome as medicamento,
               COALESCE(l.estoque, 0) as estoque_atual,
               mv.ultima_saida,
               mv.ultima_entrada
        FROM medicamentos m
        LEFT JOIN (
            SELECT medicamento_id, SUM(quantidade) as estoque
            FROM lotes
            WHERE validade >= ?
            GROUP BY medicamento_id
        ) l ON l.medicamento_id = m.id
        LEFT JOIN (
            SELECT medicamento_id,
                   MAX(CASE WHEN tipo = 'saida' AND data <= ? THEN data END) as ultima_saida,
                   MAX(CASE WHEN tipo = 'entrada' AND data <= ? THEN data END) as ultima_entrada
            FROM movimentacoes
            GROUP BY medicamento_id
        ) mv ON mv.medicamento_id = m.id
        """,
        (hoje.isoformat(), hoje.isoformat(), hoje.isoformat()),
    )
    itens = []
    itens_sem_historico = []
    for row in cur.fetchall():
        # Lote vencido não conta como estoque disponível para dispensar.
        estoque_atual = row["estoque_atual"]
        if estoque_atual <= 0:
            continue

        ultima_saida = row["ultima_saida"]
        ultima_entrada = row["ultima_entrada"]

        if ultima_saida is None:
            # Nunca houve saída: não dá para afirmar há quantos dias está parado.
            itens_sem_historico.append(
                {
                    "medicamento": row["medicamento"],
                    "estoque_atual": estoque_atual,
                    "ultima_saida": None,
                    "dias_sem_saida": None,
                }
            )
            continue

        # Se chegou lote novo depois da última saída, o item não está "parado".
        if ultima_entrada is not None and ultima_entrada > ultima_saida:
            continue

        ultima_d = date.fromisoformat(ultima_saida)
        if ultima_d >= data_limite:
            continue
        itens.append(
            {
                "medicamento": row["medicamento"],
                "estoque_atual": estoque_atual,
                "ultima_saida": ultima_saida,
                "dias_sem_saida": (hoje - ultima_d).days,
            }
        )

    itens.sort(key=lambda item: -item["dias_sem_saida"])
    itens_sem_historico.sort(key=lambda item: item["medicamento"])
    return {
        "dias": dias,
        "total": len(itens),
        "total_sem_historico": len(itens_sem_historico),
        "itens": itens,
        "itens_sem_historico": itens_sem_historico,
    }


def resumo_estoque(conn: sqlite3.Connection, hoje: date | None = None) -> dict:
    """Números do topo da página; reutiliza as outras ferramentas."""
    hoje = _hoje(hoje)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) as c FROM medicamentos")
    total_medicamentos = cur.fetchone()["c"]
    # Só lotes que ainda têm quantidade contam, igual às demais listas.
    cur.execute("SELECT COUNT(*) as c FROM lotes WHERE quantidade > 0")
    total_lotes = cur.fetchone()["c"]
    cur.execute(
        "SELECT COUNT(*) as c FROM lotes WHERE quantidade > 0 AND validade >= ?",
        (hoje.isoformat(),),
    )
    lotes_validos = cur.fetchone()["c"]
    abaix = abaixo_do_minimo(conn, hoje=hoje)
    venc = itens_vencendo(conn, dias=30, hoje=hoje)
    vencidos = itens_vencidos(conn, hoje=hoje)
    sem = sem_saida(conn, dias=90, hoje=hoje)
    return {
        "total_medicamentos": total_medicamentos,
        "total_lotes": total_lotes,
        "lotes_validos": lotes_validos,
        "abaixo_do_minimo": abaix["total"],
        "lotes_vencendo_30_dias": venc["total_lotes"],
        "lotes_vencidos": vencidos["total_lotes"],
        "sem_saida_90_dias": sem["total"],
        "total_sem_historico": sem["total_sem_historico"],
    }


EXECUTORES = {
    "buscar_medicamento": buscar_medicamento,
    "itens_vencendo": itens_vencendo,
    "itens_vencidos": itens_vencidos,
    "abaixo_do_minimo": abaixo_do_minimo,
    "consumo_medio": consumo_medio,
    "sem_saida": sem_saida,
    "resumo_estoque": resumo_estoque,
    "buscar_documento": rag.buscar_documento,
}


def _converter_inteiros(assinatura: inspect.Signature, argumentos: dict) -> dict:
    """Modelos pequenos às vezes mandam "30" em vez de 30; o schema pede inteiro."""
    kwargs = dict(argumentos)
    for chave, valor in kwargs.items():
        parametro = assinatura.parameters[chave]
        if parametro.annotation is int and isinstance(valor, str):
            texto = valor.strip()
            if texto.lstrip("-").isdigit():
                kwargs[chave] = int(texto)
    return kwargs


def executar_ferramenta(
    conn: sqlite3.Connection,
    nome: str,
    argumentos: dict,
    hoje: date | None = None,
    config: Config | None = None,
) -> str:
    """Valida a chamada contra a assinatura real e devolve JSON serializado."""
    if nome not in EXECUTORES:
        raise ErroFerramenta(
            f"Ferramenta '{nome}' nao existe. "
            f"Ferramentas validas: {', '.join(sorted(EXECUTORES))}."
        )
    if not isinstance(argumentos, dict):
        raise ErroFerramenta("Argumentos devem ser um dicionario")

    func = EXECUTORES[nome]
    assinatura = inspect.signature(func)
    permitidos = set(assinatura.parameters) - {"conn", "hoje", "config"}

    # Se o modelo inventou um argumento, ele recebe de volta o que é aceito.
    for chave in argumentos:
        if chave not in permitidos:
            validos = ", ".join(sorted(permitidos)) or "nenhum"
            raise ErroFerramenta(
                f"Argumento invalido '{chave}' para {nome}. "
                f"Argumentos validos: {validos}. Chame de novo com os argumentos corretos."
            )

    kwargs = _converter_inteiros(assinatura, argumentos)
    # A data "hoje" e o Config são do código, não do modelo.
    kwargs["hoje"] = hoje
    if "config" in assinatura.parameters:
        kwargs["config"] = config

    try:
        resultado = func(conn, **kwargs)
    except TypeError as exc:
        raise ErroFerramenta(f"Erro na ferramenta {nome}: {exc}") from exc

    return json.dumps(resultado, ensure_ascii=False)
