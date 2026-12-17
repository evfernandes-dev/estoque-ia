"""Modelo falso para testar sem precisar do Ollama."""

class FakeOllama:
    """Simula o /api/chat do Ollama sem rede."""

    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.chamadas = []

    def criar_mensagem(self, **kwargs):
        # O contrato do Ollama usa tool_name nas mensagens de ferramenta.
        for mensagem in kwargs.get("messages", []):
            if mensagem.get("role") == "tool":
                if "tool_name" not in mensagem or "name" in mensagem:
                    raise AssertionError(
                        "Mensagem de ferramenta fora do contrato do Ollama: "
                        "use tool_name, nao name."
                    )
        self.chamadas.append(kwargs)
        if not self.respostas:
            return {"message": {"role": "assistant", "content": "Sem resposta"}}
        return self.respostas.pop(0)


def resposta_texto(texto):
    return {"message": {"role": "assistant", "content": texto}}


def resposta_ferramenta(nome, argumentos):
    return {
        "message": {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"function": {"name": nome, "arguments": argumentos}}],
        }
    }
