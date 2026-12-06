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
estoque-ia-gui
```

`estoque-ia-gui` opens the same chat in a Tkinter window (shortcuts + tool name and
latency per answer).

## Evaluation and tests

```bash
python -m estoque_ia.avaliacao --salvar avaliacao.json
pytest -q
```

The JSON records model, temperature, prompt version and each case. Add `--trace`
to `perguntar`/`chat` to print one line per model iteration (tool, arguments, ms),
or use the "detalhes" button in the GUI.

## License

MIT. See [LICENSE](LICENSE).
