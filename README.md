# Estoque IA

Laboratório local para ver o `qwen2.5:3b` funcionando: tool calling, RAG mínimo,
temperatura, avaliação por números e Python de verdade. O domínio é uma farmácia
fictícia em SQLite somente leitura.

> Dados fictícios gerados por script. Não use com dados reais de pacientes.

## Rodar

Precisa de Python 3.11+ e Ollama. Baixe os dois modelos usados:

```bash
ollama pull qwen2.5:3b
ollama pull nomic-embed-text
```

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
python -m estoque_ia.seed --force
estoque-ia perguntar "O que vence nos próximos 30 dias?"
estoque-ia chat
estoque-ia-gui
```

`estoque-ia-gui` abre a mesma conversa numa janela Tkinter, com atalhos de
pergunta e o tempo de cada resposta.

## Como funciona

```text
pergunta -> modelo escolhe ferramenta -> SQL ou RAG -> resultado -> modelo responde
```

O modelo nunca escreve SQL: escolhe uma das 8 funções de
[ferramentas.py](src/estoque_ia/ferramentas.py), o código valida os argumentos e
consulta o SQLite aberto em `mode=ro`. O loop (máx. 5 iterações) fica em
[agente.py](src/estoque_ia/agente.py).

Quando a pergunta é sobre procedimento (armazenamento, descarte, reposição), a
ferramenta é a `buscar_documento`: a pergunta vira embedding, os parágrafos de
[rag.py](src/estoque_ia/rag.py) são comparados por cosseno e os 2 melhores
trechos voltam para o modelo. Sem vector DB, sem dependência nova.

## Laboratório

- **Temperatura**: `OLLAMA_TEMPERATURE` (padrão `0`). Rode
  `$env:OLLAMA_TEMPERATURE="0.7"; estoque-ia perguntar "..."` e compare.
- **Avaliação**: `python -m estoque_ia.avaliacao` roda 9 casos e mede ferramenta,
  fatos e latência. `--modelo llama3.2:1b` compara outro modelo; sai com 1 se
  algum caso falhar.
- **RAG**: os documentos são 3 textos fictícios em `rag.py`; para trocar o
  conteúdo, é só editar `DOCUMENTOS`.
- **Python**: cada ferramenta é uma função que recebe `conn` e devolve `dict`;
  o schema JSON fica ao lado dela, no mesmo arquivo.

## Configuração

| Variável | Padrão |
| --- | --- |
| `OLLAMA_MODEL` | `qwen2.5:3b` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` |
| `OLLAMA_TEMPERATURE` | `0` |
| `OLLAMA_TIMEOUT` | `120` |
| `OLLAMA_EMBED_MODEL` | `nomic-embed-text` |
| `ESTOQUE_DB_PATH` | `data/estoque.db` |
| `MAX_ITERACOES` | `5` |

## Testes

`pytest -q` — sem rede: o `FakeOllama` simula o `/api/chat`.

## Estrutura

```text
src/estoque_ia/
├── agente.py       cliente Ollama, prompt e loop de tool calling
├── avaliacao.py    9 casos medidos no modelo real
├── ferramentas.py  contrato, SQL e validação
├── rag.py          3 documentos, embeddings e busca por cosseno
├── gui.py          janela Tkinter (chat + atalhos)
├── cli.py
├── config.py · db.py · seed.py
```

MIT.
