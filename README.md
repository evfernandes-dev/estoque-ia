# Estoque IA

Local agent that answers questions about a fictional pharmacy's stock using tool calling and RAG, with Ollama and SQLite.

## How it works

question → the model picks a tool → read-only SQL or embedding search → answer.

The model never writes SQL: it chooses one of the functions in `ferramentas.py`, the code validates the arguments and queries the database.

## Stack

`Python 3.11+` · `Ollama (qwen2.5:3b + nomic-embed-text)` · `SQLite` · `pytest`

## Run

```bash
ollama pull qwen2.5:3b
ollama pull nomic-embed-text

python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
python -m estoque_ia.seed --force
estoque-ia perguntar "O que vence nos próximos 30 dias?"
estoque-ia chat
```

## Evaluation and tests

```bash
python -m estoque_ia.avaliacao
pytest -q
```
