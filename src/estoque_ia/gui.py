"""Interface gráfica do Estoque IA em Tkinter, sem dependência nova.

Rode com `estoque-ia-gui` ou `python -m estoque_ia.gui`.
"""

from __future__ import annotations

import ctypes
import tkinter as tk
from dataclasses import replace
from pathlib import Path

from estoque_ia.config import Config, carregar_config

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


def config_local() -> Config:
    """Usa data/estoque.db do repositório quando o comando roda de outra pasta."""
    config = carregar_config()
    if not Path(config.db_path).exists():
        alternativo = Path(__file__).resolve().parents[2] / "data" / "estoque.db"
        if alternativo.exists():
            config = replace(config, db_path=alternativo)
    return config


class Aplicativo:
    def __init__(self, raiz: tk.Tk, config: Config) -> None:
        self.raiz = raiz
        self.config = config
        self._montar()

    def _montar(self) -> None:
        self.raiz.configure(bg=CORES["fundo"])
        self.raiz.grid_columnconfigure(0, weight=1)
        self.raiz.grid_rowconfigure(1, weight=1)
        self._cabecalho()

    def _cabecalho(self) -> None:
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


def main() -> int:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    raiz = tk.Tk()
    raiz.title("Estoque IA")
    raiz.geometry("1060x720")
    raiz.minsize(880, 560)
    Aplicativo(raiz, config_local())
    raiz.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
