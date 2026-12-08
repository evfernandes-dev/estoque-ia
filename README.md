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
- **Grounding parcial:** o agente confere nomes de medicamentos e datas citados
  na resposta contra o JSON das ferramentas e a pergunta.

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

### Estoque válido e sobreposição dos contadores

O estoque atual de todas as ferramentas usa somente lotes com
`validade >= hoje`. Por isso, um medicamento cujo único lote venceu tem estoque
válido zero e aparece tanto em `itens_vencidos` quanto em `abaixo_do_minimo`.
Os contadores do `resumo_estoque` não formam uma partição; a exceção
documentada é `sem_saida_90_dias` x `total_sem_historico`, que não se
sobrepõem.

### Modelo de dados do seed

O seed gera lotes e movimentações sintéticas. Para que as duas tabelas fechem
em uma auditoria, ele grava uma entrada de abertura com a diferença entre a
soma dos lotes e o saldo das movimentações, datada de 180 dias antes de hoje.
Com isso, para todo medicamento, `SUM(lotes.quantidade) = entradas - saídas`.
O saldo inicial é um lançamento de `entrada`; ele não altera as saídas nem o
consumo médio.

### Grounding da resposta

Antes de devolver o texto final, o agente confere duas coisas contra o JSON das
ferramentas e a pergunta: nomes de medicamentos conhecidos e datas (DD/MM/AAAA
ou ISO). Se um nome ou uma data não tiver lastro, a resposta ganha um aviso no
stderr do CLI e nos detalhes da GUI; o texto não é alterado. Quantidades e somas
ainda não são verificadas campo a campo.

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
| `OLLAMA_EMBED_MODEL` | `nomic-embed-text` | modelo de embedding do RAG |
| `MAX_ITERACOES` | `5` | limite de idas e voltas com ferramentas |
| `MAX_TOKENS` | `1024` | limite de tokens da resposta |
| `OLLAMA_NUM_CTX` | `4096` | janela de contexto enviada ao Ollama |
| `OLLAMA_TIMEOUT` | `120` | timeout em segundos |
| `OLLAMA_TEMPERATURE` | `0` | temperatura do modelo |
| `ESTOQUE_LOG_LEVEL` | (vazio) | nível de log do CLI: `INFO`, `DEBUG` etc. |

## Ver o que aconteceu

```bash
estoque-ia perguntar "O que vence nos próximos 30 dias?" --mostrar-ferramentas
estoque-ia perguntar "Onde guardo a insulina?" --trace
```

`--trace` mostra uma linha por iteração: ferramenta, argumentos e tempo. A
resposta final depende do modelo; o formato do trace é sempre o mesmo.

Para ver os eventos do agente no stderr:

```bash
ESTOQUE_LOG_LEVEL=DEBUG estoque-ia perguntar "O que vence?" --trace
```

Quando o Ollama trunca a resposta (`done_reason=length`) ou o limite de
iterações é atingido, a resposta vem marcada como incompleta: o CLI avisa no
stderr e a GUI mostra `(resposta incompleta)`. Avisos de grounding aparecem como
`[grounding] ...` no stderr.

## Avaliação e testes

```bash
ruff check .
python -m estoque_ia.avaliacao --salvar avaliacao.json
pytest -q
```

A avaliação roda contra o Ollama de verdade e compara a ferramenta escolhida e
os fatos esperados. Ela é uma medição, não uma garantia: os fatos são conferidos
por texto, não por comparação estruturada com o banco. O relatório também traz
`grounding_ok`, a contagem de respostas sem aviso de nome/data.

## Limitações conhecidas

- O RAG tem três documentos e usa um limiar provisório de similaridade (`0.67`).
  Abaixo dele, devolve lista vazia com uma mensagem. O valor depende do modelo de
  embedding e precisa ser recalibrado se `OLLAMA_EMBED_MODEL` mudar.
- O RAG lê `OLLAMA_BASE_URL`, `OLLAMA_TIMEOUT` e `OLLAMA_EMBED_MODEL` direto do
  ambiente; o `Config` cobre o chat, mas não repassa esses valores ao RAG.
- O banco é sintético: o saldo inicial do seed é uma simplificação para fechar o
  ledger, não um histórico real de compras.
- Um score alto indica semelhança com o texto, não autorização para responder
  perguntas fora do escopo; as regras do prompt continuam valendo.
- A avaliação usa correspondência de texto; números já exigem limite de palavra,
  mas ainda não é uma verificação campo a campo.
- O grounding cobre nomes e datas; quantidades, somas e relações entre itens
  ainda dependem do texto do modelo.
- A aplicação é local e não tem autenticação.
- Não existe `data_cadastro` no banco. Por isso, um produto sem histórico de
  saída não tem idade conhecida: o sistema sabe que nunca vendeu, mas não há
  como afirmar há quanto tempo está cadastrado.
- Os testes usam um fake do Ollama; o contrato é validado, mas o modelo real não
  é chamado na suíte.
