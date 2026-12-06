# Estoque IA

Laboratório local para ver o `qwen2.5:3b` funcionando: tool calling, RAG mínimo,
temperatura, avaliação por números e Python de verdade. O domínio é uma farmácia
fictícia em SQLite somente leitura.

> Dados fictícios gerados por script. Não use com dados reais de pacientes.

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
