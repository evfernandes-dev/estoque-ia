"""Interface gráfica do Estoque IA em Tkinter, sem dependência nova.

Rode com `estoque-ia-gui` ou `python -m estoque_ia.gui`.
"""

from __future__ import annotations

import ctypes
import queue
import threading
import tkinter as tk
from dataclasses import replace
from pathlib import Path
from tkinter import messagebox, scrolledtext

from estoque_ia.agente import ErroClienteLLM, criar_agente, formatar_trace
from estoque_ia.config import Config, carregar_config
from estoque_ia.ferramentas import FERRAMENTAS

CORES = {
    "fundo": "#0e1014",
    "painel": "#161a21",
    "painel_claro": "#1f242d",
    "chat": "#0a0c10",
    "texto": "#e6e8ec",
    "fraco": "#8a92a0",
    "borda": "#232833",
    "destaque": "#5aa9ff",
    "erro": "#ff6b6b",
}

FONTES = {
    "titulo": ("Segoe UI", 16, "bold"),
    "subtitulo": ("Segoe UI", 9),
    "rotulo": ("Segoe UI", 8, "bold"),
    "texto": ("Segoe UI", 11),
    "botao": ("Segoe UI", 9, "bold"),
    "mono": ("Consolas", 9),
}

EXEMPLOS = [
    ("Resumo do estoque", "Me dê um resumo geral do estoque."),
    ("Vence em 30 dias", "O que vence nos próximos 30 dias?"),
    ("Abaixo do mínimo", "Quais itens estão abaixo do mínimo?"),
    ("Lotes vencidos", "Quais lotes já venceram?"),
    ("Consumo da Losartana", "Qual o consumo médio de Losartana nos últimos 3 meses?"),
    ("Procedimento (RAG)", "Onde devo guardar a insulina?"),
]


def config_local() -> Config:
    """Usa data/estoque.db do repositório quando o comando roda de outra pasta."""
    config = carregar_config()
    if not Path(config.db_path).exists():
        alternativo = Path(__file__).resolve().parents[2] / "data" / "estoque.db"
        if alternativo.exists():
            config = replace(config, db_path=alternativo)
    return config


def linha_ferramentas(chamadas) -> str:
    """Resume as ferramentas de uma resposta para a linha de rodapé do chat."""
    if not chamadas:
        return "sem ferramenta"
    partes = []
    for chamada in chamadas:
        if chamada.argumentos:
            argumentos = ", ".join(f"{k}={v}" for k, v in chamada.argumentos.items())
            partes.append(f"{chamada.nome}({argumentos})")
        else:
            partes.append(chamada.nome)
    return " · ".join(partes)


def executar(pergunta: str, config: Config, fila: "queue.Queue") -> None:
    """Roda a pergunta fora da thread do Tk para a janela não congelar."""
    agente = None
    try:
        agente = criar_agente(config)
        resposta = agente.perguntar(pergunta)
        fila.put(
            {
                "texto": resposta.texto,
                "ferramentas": resposta.ferramentas_usadas,
                "segundos": resposta.duracao_ms / 1000,
                "incompleta": resposta.incompleta,
                "trace": resposta.trace,
                "avisos": resposta.avisos,
            }
        )
    except ErroClienteLLM:
        fila.put({"erro": "Ollama fora do ar. Rode `ollama serve` e tente de novo."})
    except Exception as exc:
        fila.put({"erro": f"Erro inesperado: {exc}"})
    finally:
        if agente is not None:
            agente.conn.close()


class Aplicativo:
    """Janela de chat do Estoque IA feita com Tkinter."""
    def __init__(self, raiz: tk.Tk, config: Config) -> None:
        self.raiz = raiz
        self.config = config
        self.fila: "queue.Queue" = queue.Queue()
        self.ocupado = False
        self.botoes: list[tk.Button] = []
        self.ultimo_trace: list[dict] = []
        self.ultimos_avisos: list[str] = []
        self._montar()

    def _montar(self) -> None:
        """Monta a janela."""
        self.raiz.configure(bg=CORES["fundo"])
        self.raiz.grid_columnconfigure(0, weight=1)
        self.raiz.grid_rowconfigure(1, weight=1)
        self._cabecalho()
        self._corpo()

    def _cabecalho(self) -> None:
        """Cria o topo com o título."""
        topo = tk.Frame(self.raiz, bg=CORES["painel"], height=78)
        topo.grid(row=0, column=0, sticky="ew")
        topo.grid_columnconfigure(0, weight=1)

        tk.Label(
            topo,
            text="Estoque IA",
            bg=CORES["painel"],
            fg=CORES["texto"],
            font=FONTES["titulo"],
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=20, pady=(14, 0))

        tk.Label(
            topo,
            text="laboratório de tool calling · SQLite somente leitura",
            bg=CORES["painel"],
            fg=CORES["fraco"],
            font=FONTES["subtitulo"],
            anchor="w",
        ).grid(row=1, column=0, sticky="w", padx=20, pady=(0, 14))

        tk.Label(
            topo,
            text=f"{self.config.modelo} · temperatura {self.config.temperatura:g}",
            bg=CORES["painel"],
            fg=CORES["fraco"],
            font=FONTES["subtitulo"],
        ).grid(row=0, column=1, rowspan=2, sticky="e", padx=20)

    def _corpo(self) -> None:
        """Cria a área central."""
        corpo = tk.Frame(self.raiz, bg=CORES["fundo"])
        corpo.grid(row=1, column=0, sticky="nsew", padx=16, pady=12)
        corpo.grid_rowconfigure(0, weight=1)
        corpo.grid_columnconfigure(1, weight=1)
        self._sidebar(corpo)
        self._area_chat(corpo)
        self._rodape(corpo)

    def _sidebar(self, corpo: tk.Frame) -> None:
        """Cria os atalhos de perguntas."""
        lado = tk.Frame(corpo, bg=CORES["painel"], width=220)
        lado.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        lado.grid_propagate(False)

        tk.Label(
            lado,
            text="PERGUNTAS",
            bg=CORES["painel"],
            fg=CORES["fraco"],
            font=FONTES["rotulo"],
            anchor="w",
        ).pack(fill="x", padx=14, pady=(14, 6))

        for titulo, pergunta in EXEMPLOS:
            botao = tk.Button(
                lado,
                text=titulo,
                command=lambda q=pergunta: self._enviar(q),
                bg=CORES["painel_claro"],
                fg=CORES["texto"],
                activebackground=CORES["borda"],
                activeforeground=CORES["texto"],
                relief="flat",
                bd=0,
                anchor="w",
                padx=10,
                pady=6,
                font=FONTES["botao"],
                cursor="hand2",
            )
            botao.pack(fill="x", padx=8, pady=2)
            self.botoes.append(botao)

        tk.Label(
            lado,
            text="FERRAMENTAS",
            bg=CORES["painel"],
            fg=CORES["fraco"],
            font=FONTES["rotulo"],
            anchor="w",
        ).pack(fill="x", padx=14, pady=(16, 6))

        grade = tk.Frame(lado, bg=CORES["painel"])
        grade.pack(fill="x", padx=10)
        for indice, ferramenta in enumerate(FERRAMENTAS):
            tk.Label(
                grade,
                text=ferramenta["name"],
                bg=CORES["painel"],
                fg=CORES["texto"],
                font=("Consolas", 8),
                anchor="w",
            ).grid(row=indice // 2, column=indice % 2, sticky="w", padx=2, pady=1)

    def _area_chat(self, corpo: tk.Frame) -> None:
        """Cria a área de conversa."""
        quadro = tk.Frame(
            corpo,
            bg=CORES["chat"],
            highlightbackground=CORES["borda"],
            highlightthickness=1,
        )
        quadro.grid(row=0, column=1, sticky="nsew")
        quadro.grid_rowconfigure(0, weight=1)
        quadro.grid_columnconfigure(0, weight=1)

        self.chat = scrolledtext.ScrolledText(
            quadro,
            bg=CORES["chat"],
            fg=CORES["texto"],
            relief="flat",
            wrap="word",
            padx=18,
            pady=14,
            insertbackground=CORES["texto"],
            font=FONTES["texto"],
            state="disabled",
            cursor="arrow",
        )
        self.chat.grid(row=0, column=0, sticky="nsew")

        self._tags()
        self._boas_vindas()

    def _tags(self) -> None:
        """Define os estilos de texto do chat."""
        self.chat.tag_configure(
            "rotulo_usuario",
            foreground=CORES["destaque"],
            font=FONTES["rotulo"],
            spacing1=10,
        )
        self.chat.tag_configure(
            "usuario", foreground=CORES["texto"], font=FONTES["texto"], spacing3=6
        )
        self.chat.tag_configure(
            "rotulo_bot", foreground=CORES["fraco"], font=FONTES["rotulo"], spacing1=8
        )
        self.chat.tag_configure(
            "bot", foreground=CORES["texto"], font=FONTES["texto"], spacing3=4
        )
        self.chat.tag_configure(
            "ferramenta", foreground=CORES["fraco"], font=FONTES["mono"], spacing3=10
        )
        self.chat.tag_configure(
            "erro", foreground=CORES["erro"], font=FONTES["texto"], spacing3=8
        )

    def _boas_vindas(self) -> None:
        """Escreve a mensagem inicial."""
        self._escrever("estoque ia\n", "rotulo_bot")
        self._escrever(
            "Pergunte sobre o estoque da farmácia fictícia. "
            "Use os atalhos à esquerda ou digite abaixo.\n",
            "bot",
        )

    def _rodape(self, corpo: tk.Frame) -> None:
        """Cria o campo de pergunta e os botões."""
        rodape = tk.Frame(corpo, bg=CORES["fundo"])
        rodape.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        rodape.grid_columnconfigure(0, weight=1)

        self.entrada = tk.Entry(
            rodape,
            bg=CORES["painel"],
            fg=CORES["texto"],
            insertbackground=CORES["texto"],
            relief="flat",
            font=("Segoe UI", 11),
            highlightthickness=1,
            highlightbackground=CORES["borda"],
            highlightcolor=CORES["destaque"],
        )
        self.entrada.grid(row=0, column=0, sticky="ew", ipady=9, padx=(0, 8))
        self.entrada.bind("<Return>", lambda _evento: self._enviar())

        self.botao = tk.Button(
            rodape,
            text="Enviar",
            command=self._enviar,
            bg=CORES["destaque"],
            fg="#08131f",
            activebackground="#7cc0ff",
            activeforeground="#08131f",
            relief="flat",
            bd=0,
            padx=20,
            pady=9,
            font=FONTES["botao"],
            cursor="hand2",
        )
        self.botao.grid(row=0, column=1)

        self.detalhes = tk.Button(
            rodape,
            text="detalhes",
            command=self._mostrar_detalhes,
            bg=CORES["painel"],
            fg=CORES["fraco"],
            activebackground=CORES["painel_claro"],
            activeforeground=CORES["texto"],
            relief="flat",
            bd=0,
            padx=12,
            pady=9,
            font=FONTES["subtitulo"],
            cursor="hand2",
            state="disabled",
        )
        self.detalhes.grid(row=0, column=2, padx=(8, 0))

        self.status = tk.Label(
            rodape,
            text="pronto",
            bg=CORES["fundo"],
            fg=CORES["fraco"],
            font=FONTES["subtitulo"],
            anchor="w",
        )
        self.status.grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))

    def _enviar(self, pergunta: str | None = None) -> None:
        """Envia a pergunta em uma thread para não travar a janela."""
        if self.ocupado:
            return
        texto = (pergunta if pergunta is not None else self.entrada.get()).strip()
        if not texto:
            return
        self.entrada.delete(0, "end")
        self._usuario(texto)
        self._ocupar()
        threading.Thread(
            target=executar,
            args=(texto, self.config, self.fila),
            daemon=True,
        ).start()

    def _usuario(self, texto: str) -> None:
        """Mostra a pergunta no chat."""
        self._escrever("você\n", "rotulo_usuario")
        self._escrever(texto + "\n\n", "usuario")

    def _ocupar(self) -> None:
        """Bloqueia os controles enquanto o modelo responde."""
        self.ocupado = True
        self.entrada.configure(state="disabled")
        self.botao.configure(state="disabled")
        self.detalhes.configure(state="disabled")
        for botao in self.botoes:
            botao.configure(state="disabled")
        self.status.configure(text="consultando o modelo…", fg=CORES["destaque"])

    def _liberar(self) -> None:
        """Reativa os controles."""
        self.ocupado = False
        self.entrada.configure(state="normal")
        self.botao.configure(state="normal")
        self.detalhes.configure(
            state="normal" if self.ultimo_trace or self.ultimos_avisos else "disabled"
        )
        for botao in self.botoes:
            botao.configure(state="normal")
        self.entrada.focus_set()

    def _poll(self) -> None:
        """Verifica a fila de resultados periodicamente."""
        try:
            while True:
                self._resultado(self.fila.get_nowait())
        except queue.Empty:
            pass
        self.raiz.after(120, self._poll)

    def _resultado(self, resultado: dict) -> None:
        """Trata o que chegou da thread."""
        self.ultimo_trace = resultado.get("trace") or []
        self.ultimos_avisos = resultado.get("avisos") or []
        self._liberar()
        if "erro" in resultado:
            self._erro(resultado["erro"])
            return
        self._bot(resultado)

    def _bot(self, resultado: dict) -> None:
        """Mostra a resposta do agente."""
        self._escrever("estoque ia\n", "rotulo_bot")
        self._escrever(resultado["texto"].strip() + "\n", "bot")
        self._ferramenta(resultado["ferramentas"], resultado["segundos"])
        if resultado.get("incompleta"):
            self._escrever("  (resposta incompleta)\n", "ferramenta")
        if resultado.get("avisos"):
            self._escrever("  (aviso de grounding; veja detalhes)\n", "ferramenta")
        self._escrever("\n", "bot")
        self.status.configure(
            text=f"pronto · {resultado['segundos']:.1f}s", fg=CORES["fraco"]
        )

    def _ferramenta(self, chamadas, segundos: float) -> None:
        """Mostra as ferramentas usadas e o tempo."""
        if not chamadas:
            return
        self._escrever(f"  {linha_ferramentas(chamadas)} · {segundos:.1f}s\n", "ferramenta")

    def _mostrar_detalhes(self) -> None:
        """Abre os avisos e o trace da última resposta."""
        if not self.ultimo_trace and not self.ultimos_avisos:
            return
        linhas = [f"aviso: {aviso}" for aviso in self.ultimos_avisos]
        linhas.extend(formatar_trace(self.ultimo_trace))
        messagebox.showinfo(
            "Detalhes da resposta",
            "\n".join(linhas),
            parent=self.raiz,
        )

    def _erro(self, mensagem: str) -> None:
        """Mostra uma falha no chat."""
        self._escrever("falha\n", "rotulo_bot")
        self._escrever(mensagem + "\n\n", "erro")
        self.status.configure(text="falhou", fg=CORES["erro"])

    def _escrever(self, texto: str, tag: str) -> None:
        """Acrescenta texto ao chat, que é somente leitura."""
        self.chat.configure(state="normal")
        self.chat.insert("end", texto, tag)
        self.chat.configure(state="disabled")
        self.chat.see("end")


def main() -> int:
    """Abre a janela e inicia o loop do Tkinter."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    raiz = tk.Tk()
    raiz.title("Estoque IA")
    raiz.geometry("1060x720")
    raiz.minsize(880, 560)
    app = Aplicativo(raiz, config_local())
    raiz.after(120, app._poll)
    app.entrada.focus_set()
    raiz.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
