# Estoque IA

Assistente de estoque de farmácia fictícia que roda 100% na sua máquina. Você pergunta em português e o agente consulta um banco SQLite somente leitura com ferramentas validadas, usando o modelo local do Ollama.

> Todos os dados são fictícios e gerados por script. Projeto de estudo, não use com dados reais de pacientes.

## Requisitos

- Python 3.11 ou mais novo
- [Ollama](https://ollama.com) rodando com o modelo `qwen2.5:3b`

```bash
ollama pull qwen2.5:3b
```

## Como rodar

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
python -m estoque_ia.seed --force
estoque-ia perguntar "O que vence nos próximos 30 dias?"
estoque-ia chat
estoque-ia ferramentas
```

No Linux ou macOS, ative a venv com `source .venv/bin/activate`.

## Exemplos de perguntas

- "O que vence nos próximos 30 dias?"
- "Quais itens estão abaixo do mínimo?"
- "Qual o consumo médio de Losartana nos últimos 3 meses?"
- "Quais medicamentos estão parados há mais de 90 dias?"

## Configuração

Tudo por variável de ambiente, sem arquivo `.env`:

| Variável | Padrão | Para que serve |
| --- | --- | --- |
| `OLLAMA_MODEL` | `qwen2.5:3b` | modelo usado no Ollama |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | endereço do Ollama |
| `ESTOQUE_DB_PATH` | `data/estoque.db` | caminho do banco SQLite |
| `MAX_ITERACOES` | `5` | limite de idas e voltas com o modelo |

## Ferramentas

| Ferramenta | O que faz |
| --- | --- |
| `buscar_medicamento` | busca por nome e mostra lotes e situação |
| `itens_vencendo` | lotes que vencem em até N dias |
| `itens_vencidos` | lotes vencidos com estoque |
| `abaixo_do_minimo` | medicamentos abaixo do estoque mínimo |
| `consumo_medio` | consumo médio e autonomia de um item |
| `sem_saida` | itens sem movimentação há N dias |
| `resumo_estoque` | resumo geral do estoque |

O modelo nunca escreve SQL: ele só escolhe uma dessas ferramentas e o código executa uma consulta parametrizada em modo somente leitura.

## Testes

```bash
pip install -e ".[dev]"
pytest -q
```

## Estrutura

```text
src/estoque_ia/
├── agente.py      loop de tool calling e cliente Ollama
├── cli.py         comandos do terminal
├── config.py      variáveis de ambiente
├── db.py          schema e conexão SQLite
├── esquemas.py    schema das ferramentas e validação
├── ferramentas.py consultas somente leitura
├── formatacao.py  resposta em texto amigável
├── roteamento.py  atalhos para perguntas comuns
├── seed.py        gera os dados fictícios
└── texto.py       normalização de texto
```

## Licença

MIT.
