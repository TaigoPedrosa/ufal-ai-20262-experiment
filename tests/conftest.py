from pathlib import Path
from typing import Any

import pytest

from tutor_ai.clients.llm import LlmResposta
from tutor_ai.schemas.case import BaseDeCasos, Caso
from tutor_ai.services.agents.context import TurnContext
from tutor_ai.services.tutoring.transducer import estado_inicial

DADOS = Path(__file__).resolve().parents[1] / "data"


class FakeLlm:
    def __init__(self, respostas: dict[str, dict[str, Any]]) -> None:
        self._respostas = respostas
        self.chamadas: list[str] = []
        self.modelo = "fake"
        self.ao_vivo = False
        self.disponivel = True

    async def json(self, nome: str, instrucoes: str, entrada: str, esquema: dict[str, Any]) -> LlmResposta:
        self.chamadas.append(nome)
        return LlmResposta(self._respostas[nome], 0, do_cache=False)


@pytest.fixture(scope="session")
def base() -> BaseDeCasos:
    return BaseDeCasos.model_validate_json((DADOS / "casos.json").read_text())


def contexto(caso: Caso, texto: str) -> TurnContext:
    return TurnContext(caso=caso, estado=estado_inicial(caso), texto=texto)
