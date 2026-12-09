import re
import unicodedata
from dataclasses import dataclass
from typing import Final

_DIGITOS: Final = re.compile(r"\d+(?:[.,]\d+)*")
_UNIDADES: Final = {
    "zero": 0,
    "um": 1,
    "uma": 1,
    "dois": 2,
    "duas": 2,
    "tres": 3,
    "quatro": 4,
    "cinco": 5,
    "seis": 6,
    "sete": 7,
    "oito": 8,
    "nove": 9,
    "dez": 10,
    "onze": 11,
    "doze": 12,
    "treze": 13,
    "quatorze": 14,
    "catorze": 14,
    "quinze": 15,
    "dezesseis": 16,
    "dezessete": 17,
    "dezoito": 18,
    "dezenove": 19,
    "vinte": 20,
    "trinta": 30,
    "quarenta": 40,
    "cinquenta": 50,
    "sessenta": 60,
    "setenta": 70,
    "oitenta": 80,
    "noventa": 90,
    "cem": 100,
    "cento": 100,
    "duzentos": 200,
    "duzentas": 200,
    "trezentos": 300,
    "quatrocentos": 400,
    "quinhentos": 500,
    "seiscentos": 600,
    "setecentos": 700,
    "oitocentos": 800,
    "novecentos": 900,
}
_NEGACAO: Final = re.compile(r"\bnao\s+(?:e|eh|da|deu|seria|sao)?\s*(?:o|a)?\s*$")
EPSILON: Final = 1e-6


@dataclass(frozen=True)
class NumeroNoTexto:
    valor: float
    inicio: int
    trecho: str
    negado: bool


def normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sem_acento.lower()


def _valor_digitos(bruto: str) -> float:
    if "," in bruto:
        return float(bruto.replace(".", "").replace(",", "."))
    partes = bruto.split(".")
    if len(partes) > 1 and all(len(p) == 3 for p in partes[1:]):
        return float("".join(partes))
    return float(bruto)


def _numeros_por_extenso(texto: str) -> list[tuple[float, int, str]]:
    achados: list[tuple[float, int, str]] = []
    tokens = list(re.finditer(r"[a-z]+", texto))
    i = 0
    while i < len(tokens):
        if tokens[i].group() not in _UNIDADES:
            i += 1
            continue
        inicio, total, j = tokens[i].start(), 0, i
        while j < len(tokens) and tokens[j].group() in _UNIDADES:
            total += _UNIDADES[tokens[j].group()]
            fim = tokens[j].end()
            if j + 2 < len(tokens) and tokens[j + 1].group() == "e" and tokens[j + 2].group() in _UNIDADES:
                j += 2
            else:
                j += 1
        if not (total == 1 and tokens[i].group() in {"um", "uma"}):
            achados.append((float(total), inicio, texto[inicio:fim]))
        i = j
    return achados


def extrair_numeros(texto: str, *, incluir_extenso: bool = True) -> list[NumeroNoTexto]:
    norm = normalizar(texto)
    brutos = [(_valor_digitos(m.group()), m.start(), m.group()) for m in _DIGITOS.finditer(norm)]
    if incluir_extenso:
        brutos += _numeros_por_extenso(norm)
    brutos.sort(key=lambda b: b[1])
    return [
        NumeroNoTexto(valor=v, inicio=ini, trecho=tr, negado=bool(_NEGACAO.search(norm[max(0, ini - 20) : ini])))
        for v, ini, tr in brutos
    ]


def iguais(a: float, b: float) -> bool:
    return abs(a - b) < EPSILON * max(1.0, abs(a), abs(b))


def contem_valor(texto: str, valor: float, *, incluir_extenso: bool = True) -> bool:
    return any(iguais(n.valor, valor) for n in extrair_numeros(texto, incluir_extenso=incluir_extenso))


def formatar(valor: float) -> str:
    return str(int(valor)) if valor == int(valor) else f"{valor:.2f}".rstrip("0").replace(".", ",")
