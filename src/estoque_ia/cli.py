"""Interface de linha de comando do agente."""

import argparse
import logging
import os
import sys

from estoque_ia.agente import ErroClienteLLM, criar_agente, formatar_trace
from estoque_ia.config import carregar_config
from estoque_ia.ferramentas import FERRAMENTAS

ERRO_OLLAMA = "Erro ao consultar o Ollama. Verifique se ele está em execução."


def _configurar_log() -> None:
    """Log é opt-in: só liga quando ESTOQUE_LOG_LEVEL é válido."""
    nivel = os.environ.get("ESTOQUE_LOG_LEVEL", "").strip().upper()
    if not nivel or not isinstance(getattr(logging, nivel, None), int):
        return
    logging.basicConfig(
        level=nivel,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def _resumo_chamada(chamada) -> str:
    """Mostra a ferramenta e os argumentos que o modelo mandou."""
    if not chamada.argumentos:
        return chamada.nome
    argumentos = ", ".join(f"{chave}={valor}" for chave, valor in chamada.argumentos.items())
    return f"{chamada.nome}({argumentos})"


def _imprimir_resposta(
    resposta, mostrar_ferramentas: bool, mostrar_trace: bool = False
) -> None:
    """Imprime a resposta; avisos vão para o stderr."""
    print(resposta.texto)

    if resposta.incompleta:
        print("[resposta incompleta]", file=sys.stderr)

    for aviso in resposta.avisos:
        print(f"[grounding] {aviso}", file=sys.stderr)

    if mostrar_trace:
        for linha in formatar_trace(resposta.trace):
            print(f"[trace] {linha}")

    if not mostrar_ferramentas:
        return

    nomes = ", ".join(_resumo_chamada(chamada) for chamada in resposta.ferramentas_usadas)
    nomes = nomes or "nenhuma"
    print(f"[ferramentas: {nomes} | {resposta.duracao_ms / 1000:.1f}s]")


def main(argv: list[str] | None = None) -> int:
    """CLI: 0 ok, 1 pergunta inválida, 2 config/banco, 3 erro do Ollama."""
    _configurar_log()
    parser = argparse.ArgumentParser(prog="estoque-ia")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_perg = sub.add_parser("perguntar")
    p_perg.add_argument("texto")
    p_perg.add_argument("--mostrar-ferramentas", action="store_true")
    p_perg.add_argument("--trace", action="store_true")

    p_chat = sub.add_parser("chat")
    p_chat.add_argument("--mostrar-ferramentas", action="store_true")
    p_chat.add_argument("--trace", action="store_true")

    sub.add_parser("ferramentas")

    args = parser.parse_args(argv)

    if args.cmd == "ferramentas":
        # Esse comando não precisa de banco nem de Ollama; serve de documentação.
        for ferramenta in FERRAMENTAS:
            nome = ferramenta["name"]
            descricao = ferramenta.get("description", "")
            print(f"- {nome}: {descricao}")
        return 0

    try:
        agente = criar_agente(carregar_config())
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if args.cmd == "perguntar":
        try:
            resposta = agente.perguntar(args.texto)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        except ErroClienteLLM:
            print(ERRO_OLLAMA, file=sys.stderr)
            return 3

        _imprimir_resposta(resposta, args.mostrar_ferramentas, args.trace)
        return 0

    if args.cmd == "chat":
        while True:
            try:
                linha = input("voce> ")
            except (EOFError, KeyboardInterrupt):
                break

            if linha.strip().lower() in ("sair", "exit"):
                break

            if not linha.strip():
                continue

            try:
                resposta = agente.perguntar(linha)
            except ValueError as exc:
                print(str(exc), file=sys.stderr)
                continue
            except ErroClienteLLM:
                print(ERRO_OLLAMA, file=sys.stderr)
                continue

            _imprimir_resposta(resposta, args.mostrar_ferramentas, args.trace)

        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
