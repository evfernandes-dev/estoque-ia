"""Configuração lida das variáveis de ambiente."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    """Parâmetros de execução do agente."""
    db_path: Path
    modelo: str
    ollama_base_url: str
    max_iteracoes: int
    timeout: float = 120.0
    temperatura: float = 0.0
    max_tokens: int = 1024
    num_ctx: int = 4096
    modelo_embedding: str = "nomic-embed-text"


def _inteiro_positivo(nome: str, padrao: str) -> int:
    """Lê uma variável de ambiente que precisa ser um inteiro maior que zero."""
    bruto = os.environ.get(nome, padrao)
    try:
        valor = int(bruto)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{nome} deve ser um numero inteiro valido") from exc
    if valor < 1:
        raise ValueError(f"{nome} deve ser maior que zero")
    return valor


def carregar_config() -> Config:
    """Lê as configurações direto das variáveis de ambiente."""
    # Caminho relativo é resolvido a partir da pasta onde o comando rodou.
    db_path = Path(os.environ.get("ESTOQUE_DB_PATH", "data/estoque.db"))

    modelo = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b").strip()
    if not modelo:
        modelo = "qwen2.5:7b"

    modelo_embedding = os.environ.get("OLLAMA_EMBED_MODEL", "").strip()
    if not modelo_embedding:
        modelo_embedding = "nomic-embed-text"

    ollama_base_url = (
        os.environ.get(
            "OLLAMA_BASE_URL",
            "http://localhost:11434",
        )
        .strip()
        .rstrip("/")
    )

    if not ollama_base_url:
        ollama_base_url = "http://localhost:11434"

    max_iteracoes = _inteiro_positivo("MAX_ITERACOES", "5")
    max_tokens = _inteiro_positivo("MAX_TOKENS", "1024")
    num_ctx = _inteiro_positivo("OLLAMA_NUM_CTX", "4096")

    try:
        timeout = float(os.environ.get("OLLAMA_TIMEOUT", "120"))
    except (TypeError, ValueError) as exc:
        raise ValueError("OLLAMA_TIMEOUT deve ser um numero em segundos") from exc

    if timeout <= 0:
        raise ValueError("OLLAMA_TIMEOUT deve ser maior que zero")

    try:
        temperatura = float(os.environ.get("OLLAMA_TEMPERATURE", "0"))
    except (TypeError, ValueError) as exc:
        raise ValueError("OLLAMA_TEMPERATURE deve ser um numero entre 0 e 2") from exc

    if not 0 <= temperatura <= 2:
        raise ValueError("OLLAMA_TEMPERATURE deve ficar entre 0 e 2")

    return Config(
        db_path=db_path,
        modelo=modelo,
        ollama_base_url=ollama_base_url,
        max_iteracoes=max_iteracoes,
        timeout=timeout,
        temperatura=temperatura,
        max_tokens=max_tokens,
        num_ctx=num_ctx,
        modelo_embedding=modelo_embedding,
    )
