from pathlib import Path

from estoque_ia.config import carregar_config


def test_valores_padrao(monkeypatch):
    monkeypatch.delenv("ESTOQUE_DB_PATH", raising=False)
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    monkeypatch.delenv("MAX_ITERACOES", raising=False)

    config = carregar_config()

    assert config.db_path == Path("data/estoque.db")
    assert config.modelo == "qwen2.5:7b"
    assert config.ollama_base_url == "http://localhost:11434"
    assert config.max_iteracoes == 5


def test_sobrescrita_por_variavel_de_ambiente(monkeypatch):
    monkeypatch.setenv("ESTOQUE_DB_PATH", "meu/estoque.db")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:7b")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11434/")
    monkeypatch.setenv("MAX_ITERACOES", "10")

    config = carregar_config()

    assert config.db_path == Path("meu/estoque.db")
    assert config.modelo == "qwen2.5:7b"
    assert config.ollama_base_url == "http://localhost:11434"
    assert config.max_iteracoes == 10


def test_max_iteracoes_invalido_gera_valueerror(monkeypatch):
    monkeypatch.setenv("MAX_ITERACOES", "abc")

    try:
        carregar_config()
        raise AssertionError("Deveria ter gerado ValueError")
    except ValueError as exc:
        assert "inteiro" in str(exc).lower()


def test_max_iteracoes_zero_gera_valueerror(monkeypatch):
    monkeypatch.setenv("MAX_ITERACOES", "0")

    try:
        carregar_config()
        raise AssertionError("Deveria ter gerado ValueError")
    except ValueError as exc:
        assert "maior que zero" in str(exc).lower()


def test_timeout_padrao_e_sobrescrita(monkeypatch):
    monkeypatch.delenv("OLLAMA_TIMEOUT", raising=False)
    assert carregar_config().timeout == 120.0

    monkeypatch.setenv("OLLAMA_TIMEOUT", "45")
    assert carregar_config().timeout == 45.0


def test_timeout_invalido_gera_valueerror(monkeypatch):
    monkeypatch.setenv("OLLAMA_TIMEOUT", "abc")

    try:
        carregar_config()
        raise AssertionError("Deveria ter gerado ValueError")
    except ValueError as exc:
        assert "OLLAMA_TIMEOUT" in str(exc)


def test_temperatura_padrao_e_sobrescrita(monkeypatch):
    monkeypatch.delenv("OLLAMA_TEMPERATURE", raising=False)
    assert carregar_config().temperatura == 0.0

    monkeypatch.setenv("OLLAMA_TEMPERATURE", "0.7")
    assert carregar_config().temperatura == 0.7


def test_temperatura_fora_da_faixa_gera_valueerror(monkeypatch):
    monkeypatch.setenv("OLLAMA_TEMPERATURE", "3")

    try:
        carregar_config()
        raise AssertionError("Deveria ter gerado ValueError")
    except ValueError as exc:
        assert "entre 0 e 2" in str(exc).lower()


def test_max_tokens_e_num_ctx_padrao(monkeypatch):
    monkeypatch.delenv("MAX_TOKENS", raising=False)
    monkeypatch.delenv("OLLAMA_NUM_CTX", raising=False)

    config = carregar_config()

    assert config.max_tokens == 1024
    assert config.num_ctx == 4096


def test_max_tokens_e_num_ctx_sobrescritos(monkeypatch):
    monkeypatch.setenv("MAX_TOKENS", "2048")
    monkeypatch.setenv("OLLAMA_NUM_CTX", "8192")

    config = carregar_config()

    assert config.max_tokens == 2048
    assert config.num_ctx == 8192


def test_modelo_de_embedding_padrao_e_sobrescrito(monkeypatch):
    monkeypatch.delenv("OLLAMA_EMBED_MODEL", raising=False)
    assert carregar_config().modelo_embedding == "nomic-embed-text"

    monkeypatch.setenv("OLLAMA_EMBED_MODEL", "outro-embed")
    assert carregar_config().modelo_embedding == "outro-embed"


def test_max_tokens_zero_gera_valueerror(monkeypatch):
    monkeypatch.setenv("MAX_TOKENS", "0")

    try:
        carregar_config()
        raise AssertionError("Deveria ter gerado ValueError")
    except ValueError as exc:
        assert "MAX_TOKENS" in str(exc)
        assert "maior que zero" in str(exc).lower()
