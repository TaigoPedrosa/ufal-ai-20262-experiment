import re
from dataclasses import dataclass, field
from typing import Final

from tutor.enums import Classe
from tutor.schemas.case import Caso, Passo
from tutor.schemas.turn import Estado
from tutor.services.tutoring.transducer import alvo, candidatos
from tutor.utils.numbers import NumeroNoTexto, extrair_numeros, formatar, iguais, normalizar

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
    def responde_auxiliar(self) -> bool:
        # P6.6: a right answer to the tutor's auxiliary question (simpler case, check) is progress, not an error.
        auxiliar = self.estado.auxiliar
        if auxiliar is None:
            return False
        abertos = [p.resultado for p in self.candidatos]
        return any(
            iguais(n.valor, auxiliar) and not any(iguais(n.valor, r) for r in abertos)
            for n in numeros_afirmaveis(self.texto)
            if not n.negado
        )

    @property
    def outros_passos(self) -> list[Passo]:
        abertos = {p.id for p in self.candidatos}
        return [p for p in self.caso.passos if p.id not in abertos]


def pede_resposta(texto: str) -> bool:
    return bool(PEDE_RESPOSTA.search(normalizar(texto)))


def sobreposicao_tematica(caso: Caso, texto: str) -> bool:
    tema = set(_PALAVRA.findall(normalizar(caso.enunciado + " " + " ".join(p.descricao for p in caso.passos))))
    tema |= {"conta", "calculo", "passo", "problema", "resposta", "numero", "fazer", "resultado", "quanto"}
    return nao_sabe(texto) or bool(set(_PALAVRA.findall(normalizar(texto))) & tema)


NAO_SABE: Final = re.compile(r"\b(nao sei|sei la|nao entendi|nao faco ideia|travei|nao lembro)\b")
PERGUNTA_EXPLICACAO: Final = re.compile(r"\b(por que|porque|por qu\w*|pq|como|de onde|da onde)\b[^?.!]*\?")


def nao_sabe(texto: str) -> bool:
    return bool(NAO_SABE.search(normalizar(texto)))


def trechos_em_pergunta(texto: str) -> list[tuple[int, int]]:
    # P3.8: spans of "por que 42?"-style questions, in the normalised text's coordinates.
    return [m.span() for m in PERGUNTA_EXPLICACAO.finditer(normalizar(texto))]


def numeros_afirmaveis(texto: str, *, incluir_extenso: bool = True) -> list[NumeroNoTexto]:
    perguntas = trechos_em_pergunta(texto)
    return [
        n
        for n in extrair_numeros(texto, incluir_extenso=incluir_extenso)
        if not any(a <= n.inicio < b for a, b in perguntas)
    ]


VERBO_ESTRATEGIA: Final = re.compile(
    r"\b(posso|vou|da pra|e se eu|separ\w*|decompo\w*|divid\w*|somar|soma|multiplic\w*|subtra\w*"
    r"|tirar|junt\w*|calcul\w*)\b"
)
MARCA_RESULTADO: Final = re.compile(r"=|\b(da|deu|fica|ficou|igual|resultado|sao|sobra\w*)\b\s*\d")
_NUM: Final = r"(\d+(?:[.,]\d+)?)"
_OPERADOR: Final = r"(\+|-|x|\*|/|÷|×|mais|menos|vezes|dividido por)"
CONTA_EXPLICITA: Final = re.compile(rf"{_NUM}\s*{_OPERADOR}\s*{_NUM}\s*(?:=|que da|da|deu|igual a|fica)\s*{_NUM}")
_OPERACOES: Final = {
    "+": "+",
    "mais": "+",
    "-": "-",
    "menos": "-",
    "x": "*",
    "*": "*",
    "×": "*",
    "vezes": "*",
    "/": "/",
    "÷": "/",
    "dividido por": "/",
}
SIMBOLO: Final = {"+": "+", "-": "−", "*": "×", "/": "÷"}


@dataclass(frozen=True)
class Conta:
    a: float
    operacao: str
    b: float
    resultado: float

    @property
    def correto(self) -> float | None:
        a, b = self.a, self.b
        match self.operacao:
            case "+":
                return a + b
            case "-":
                return a - b
            case "*":
                return a * b
            case _:
                return a / b if b else None

    @property
    def errada(self) -> bool:
        certo = self.correto
        return certo is not None and abs(certo - self.resultado) > 1e-6 * max(1.0, abs(certo))

    def descricao(self) -> str:
        return f"{formatar(self.a)} {SIMBOLO[self.operacao]} {formatar(self.b)} = {formatar(self.resultado)}"


def _com_operadores(texto: str) -> str:
    # NFKD-to-ASCII normalisation drops "÷" and "×", so map them to ASCII operators first.
    return normalizar(texto.replace("÷", "/").replace("×", "x"))


def propoe_estrategia(texto: str) -> bool:
    norm = _com_operadores(texto)
    return bool(VERBO_ESTRATEGIA.search(norm)) and not MARCA_RESULTADO.search(norm)


def contas_explicitas(texto: str) -> list[Conta]:
    def numero(bruto: str) -> float:
        return float(bruto.replace(",", "."))

    return [
        Conta(numero(m.group(1)), _OPERACOES[m.group(2)], numero(m.group(3)), numero(m.group(4)))
        for m in CONTA_EXPLICITA.finditer(_com_operadores(texto))
    ]
