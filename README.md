# Estoque IA

AI agent that answers questions about a fictional pharmacy inventory. It uses a local Ollama model and read-only Python tools to query SQLite.

> All data is fictional. This is a study project, not for real patient data.

## Stack

Python 3.11+ · FastAPI · SQLite · Ollama · Docker · pytest · Ruff

## Run with Docker

```bash
ollama pull llama3.2:1b
docker compose up -d --build
```

Open http://localhost:8000.

## Run locally

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
Copy-Item .env.example .env
python -m estoque_ia.seed --force
uvicorn estoque_ia.api:app --reload
```

## Tests

```bash
pytest -q
ruff check .
```

The agent never writes SQL and cannot change the database.
