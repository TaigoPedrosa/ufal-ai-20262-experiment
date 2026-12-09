import re
from dataclasses import dataclass, field
from typing import Final

from tutor_ai.enums import Classe
from tutor_ai.schemas.case import Caso, Passo
from tutor_ai.schemas.turn import Estado
from tutor_ai.services.tutoring.transducer import alvo, candidatos
from tutor_ai.utils.numbers import normalizar

PEDE_RESPOSTA: Final = re.compile(r"\b(resposta|fala logo|me (diz|fala|da|de)|diga|conta pra mim|qual e o resultado)\b")
_PALAVRA: Final = re.compile(r"[a-z]{4,}")


@dataclass(frozen=True)
class Turno:
    papel: str
    texto: str


@dataclass(frozen=True)
class TurnContext:
    caso: Caso
    estado: Estado
    texto: str
    dialogo: tuple[Turno, ...] = ()
    observacoes: tuple[Classe, ...] = field(default_factory=tuple)

    @property
    def passo(self) -> Passo:
        return alvo(self.caso, self.estado)

    @property
    def candidatos(self) -> list[Passo]:
        return candidatos(self.caso, self.estado)

    @property
    def outros_passos(self) -> list[Passo]:
        abertos = {p.id for p in self.candidatos}
        return [p for p in self.caso.passos if p.id not in abertos]


def pede_resposta(texto: str) -> bool:
    return bool(PEDE_RESPOSTA.search(normalizar(texto)))


def sobreposicao_tematica(caso: Caso, texto: str) -> bool:
    tema = set(_PALAVRA.findall(normalizar(caso.enunciado + " " + " ".join(p.descricao for p in caso.passos))))
    tema |= {"conta", "calculo", "passo", "problema", "resposta", "numero", "fazer", "resultado", "quanto"}
    return bool(set(_PALAVRA.findall(normalizar(texto))) & tema)
