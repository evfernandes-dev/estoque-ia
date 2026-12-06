# Estoque IA

Agente local que responde sobre o estoque de uma farmácia fictícia com tool
calling e RAG, usando Ollama e SQLite.

## Como funciona

pergunta → o modelo escolhe uma ferramenta → SQL somente leitura ou busca por
embedding → resposta.

O modelo nunca escreve SQL: escolhe uma das funções de `ferramentas.py`, o código
valida os argumentos e consulta o banco.

## Stack

`Python 3.11+` · `Ollama (qwen2.5:7b + nomic-embed-text)` · `SQLite` · `pytest`

## Rodar

```bash
ollama pull qwen2.5:7b
ollama pull nomic-embed-text

python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
python -m estoque_ia.seed --force
estoque-ia perguntar "O que vence nos próximos 30 dias?"
estoque-ia chat
estoque-ia-gui
```

`estoque-ia-gui` abre o mesmo chat numa janela Tkinter (atalhos, ferramenta usada
e tempo por resposta).

## Avaliação e testes

```bash
python -m estoque_ia.avaliacao --salvar avaliacao.json
pytest -q
```

O JSON guarda modelo, temperatura, versão do prompt e cada caso. Use `--trace` em
`perguntar`/`chat` para ver uma linha por iteração (ferramenta, argumentos, ms),
ou o botão "detalhes" na GUI.
