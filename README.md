# Estoque IA

Agente local que responde perguntas sobre o estoque de uma farmácia fictícia com
tool calling e RAG, usando Ollama e SQLite.

```
pergunta -> modelo escolhe uma ferramenta -> código valida os argumentos
         -> SQL somente leitura ou busca por embedding -> resposta
```

- **O modelo nunca escreve SQL.** Ele escolhe uma função; o código confere os
  argumentos e executa SQL parametrizado. Se inventar uma ferramenta ou um
  argumento, recebe o erro e pode corrigir na próxima iteração.
- **Banco somente leitura:** o agente abre o SQLite em `mode=ro`.
- **RAG sem vector DB:** embeddings do Ollama e cosseno em Python puro, sobre três
  procedimentos internos.
- **Grounding parcial:** nome de medicamento ou data que não veio das ferramentas
  nem da pergunta gera um aviso. A resposta não é bloqueada nem alterada.

`Python 3.11+` · `Ollama (qwen2.5:7b + nomic-embed-text)` · `SQLite` · `pytest`

## Rodar

Com o Ollama em execução:

```bash
ollama pull qwen2.5:7b
ollama pull nomic-embed-text

python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
python -m estoque_ia.seed --force

estoque-ia perguntar "O que vence nos próximos 30 dias?" --trace
estoque-ia chat
estoque-ia-gui                  # o mesmo chat numa janela Tkinter
```

Testes e lint não precisam do Ollama:

```bash
pytest -q
ruff check .
```

## Resultado da avaliação

São 20 perguntas contra o modelo real, medindo a ferramenta escolhida, os fatos na
resposta e os avisos de grounding. **O resultado ainda não foi publicado.** Para gerar:

```bash
python -m estoque_ia.avaliacao --salvar docs/avaliacao.json
```

## Limites

- A avaliação confere os fatos por texto, não campo a campo contra o banco.
- O grounding cobre nomes e datas. Quantidades e somas dependem do texto do modelo.
- O limiar do RAG (`0.67`) é provisório e muda com o modelo de embedding.
- Os testes usam um Ollama falso: validam o contrato, não a qualidade do modelo.
- Dados sintéticos, uso local, sem autenticação.

As regras de cada ferramenta, a configuração e os limites completos estão em
[docs/regras.md](docs/regras.md).
