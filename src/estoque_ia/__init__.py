"""Agente local que responde perguntas sobre um estoque fictício de farmácia."""

import logging

__version__ = "3.6.0"

# Biblioteca não configura logging: sem handler, fica silenciosa por padrão.
logging.getLogger(__name__).addHandler(logging.NullHandler())
