# Estoque IA

Agente local que responde sobre o estoque de uma farmácia fictícia com tool
calling e RAG, usando Ollama e SQLite.

## O que este projeto demonstra

- **Tool calling com contrato validado:** o modelo escolhe uma função, mas o
  código confere os argumentos e executa SQL parametrizado.
- **Banco somente leitura:** o agente abre o SQLite em `mode=ro` e não altera
  dados.
- **RAG sem vector DB:** embeddings do Ollama e similaridade de cosseno em
  Python puro, sobre três procedimentos internos.

## Como funciona

```
pergunta -> modelo escolhe uma ferramenta -> código valida os argumentos
         -> SQL somente leitura ou busca por embedding -> resposta
```

O modelo nunca escreve SQL. Se inventar uma ferramenta ou um argumento, recebe
o erro e pode corrigir na próxima iteração.

Antes de devolver um trecho, o RAG aplica um limiar provisório de similaridade
(`0.67`). Se nenhum trecho chegar ao limiar, a ferramenta devolve `trechos: []`
com uma mensagem de ausência de contexto. Isso significa "não encontrei
contexto relevante", não "o estoque está vazio". O limiar mede semelhança com os
documentos; ele não autoriza responder perguntas clínicas fora do escopo.

### Itens parados x sem histórico de saída

A ferramenta `sem_saida` separa dois casos:

- `itens`: produtos com última saída há mais de X dias;
- `itens_sem_historico`: produtos que nunca tiveram saída registrada, mesmo que
  tenham recebido entradas.

`total` conta somente os parados; `total_sem_historico` conta os sem histórico.
Para os sem histórico, `ultima_saida` e `dias_sem_saida` ficam `None` — o sistema
não inventa uma data. A exceção de reabastecimento continua: se entrou lote
depois da última saída, o item não é classificado como parado.

### Resumo do estoque

O `resumo_estoque` separa dois grupos:

- `sem_saida_90_dias`: produtos com última saída há mais de 90 dias;
- `total_sem_historico`: produtos sem nenhuma saída registrada.

Os dois não se sobrepõem. Produtos sem estoque válido (`> 0`) não entram em
nenhum dos dois contadores, e os demais campos do resumo não mudam.

Nos lotes, o resumo usa a mesma regra do estoque:

- `total_lotes`: lotes com `quantidade > 0`, válidos ou vencidos;
- `lotes_validos`: lotes com `quantidade > 0` e `validade >= hoje`;
- `lotes_vencidos`: lotes com `quantidade > 0` e `validade < hoje`.

Com essa regra, `lotes_validos + lotes_vencidos = total_lotes`. Lotes com
quantidade zero não entram em nenhum dos três contadores.

## Stack

`Python 3.11+` · `Ollama (qwen2.5:7b + nomic-embed-text)` · `SQLite` · `pytest`

## Rodar

Com o Ollama em execução:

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

## Configuração (opcional)

| Variável | Padrão | Para quê |
|---|---|---|
| `ESTOQUE_DB_PATH` | `data/estoque.db` | caminho do banco SQLite |
| `OLLAMA_MODEL` | `qwen2.5:7b` | modelo de chat |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | endereço do Ollama |
| `MAX_ITERACOES` | `5` | limite de idas e voltas com ferramentas |
| `OLLAMA_TIMEOUT` | `120` | timeout em segundos |
| `OLLAMA_TEMPERATURE` | `0` | temperatura do modelo |

## Ver o que aconteceu

```bash
estoque-ia perguntar "O que vence nos próximos 30 dias?" --mostrar-ferramentas
estoque-ia perguntar "Onde guardo a insulina?" --trace
```

`--trace` mostra uma linha por iteração: ferramenta, argumentos e tempo. A
resposta final depende do modelo; o formato do trace é sempre o mesmo.

## Avaliação e testes

```bash
python -m estoque_ia.avaliacao --salvar avaliacao.json
pytest -q
```

A avaliação roda contra o Ollama de verdade e compara a ferramenta escolhida e
os fatos esperados. Ela é uma medição, não uma garantia: os fatos são conferidos
por texto, não por comparação estruturada com o banco.

## Limitações conhecidas

- O RAG tem três documentos e usa um limiar provisório de similaridade (`0.67`).
  Abaixo dele, devolve lista vazia com uma mensagem. O valor depende do modelo de
  embedding e precisa ser recalibrado se `OLLAMA_EMBED_MODEL` mudar.
- Um score alto indica semelhança com o texto, não autorização para responder
  perguntas fora do escopo; as regras do prompt continuam valendo.
- A avaliação usa correspondência de texto; números já exigem limite de palavra,
  mas ainda não é uma verificação campo a campo.
- A aplicação é local e não tem autenticação.
- Não existe `data_cadastro` no banco. Por isso, um produto sem histórico de
  saída não tem idade conhecida: o sistema sabe que nunca vendeu, mas não há
  como afirmar há quanto tempo está cadastrado.
- Os testes usam um fake do Ollama; o contrato é validado, mas o modelo real não
  é chamado na suíte.
