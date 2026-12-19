# Estoque IA

Ask questions in Portuguese about a fictional pharmacy. A local Ollama model
selects a tool. Python validates the arguments, queries read-only SQLite
or retrieves one of three stock procedures using embeddings.

## Run locally

Use Python 3.11+ with Tkinter and a running Ollama server.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
python -m estoque_ia.seed
ollama pull qwen2.5:7b
ollama pull nomic-embed-text
estoque-ia perguntar "O que vence nos próximos 30 dias?" --trace
```

Use `estoque-ia chat` for the terminal or `estoque-ia-gui` for the desktop.
The seed creates `data/estoque.db`. See the [configuration](src/estoque_ia/config.py)
and [stock rules and data model][rules] (Portuguese).

## Checks

Run `pytest -q` and `ruff check .` offline. With Ollama running, use
`python -m estoque_ia.avaliacao --salvar avaliacao.json` to evaluate 20 prompts.

The evaluator checks monthly consumption against the tool result, including
the amount, units per month and time window. It uses text patterns, so wording
can affect scores. A grounding warning about unsupported medicine names
or dates also fails the case.

[MIT license](LICENSE)

[rules]: https://github.com/evfernandes-dev/estoque-ia/blob/27726b8de11767e0402fbb088aace5a79e9b81af/README.md#como-funciona
