import re
from pathlib import Path

from tutor_ai.utils.numbers import normalizar

_SECAO = re.compile(r"^(P\d\.\d+)\s+(.*)$")


class Protocolo:
    def __init__(self, texto: str, secoes: dict[str, str]) -> None:
        self.texto = texto
        self.secoes = secoes

    @classmethod
    def of(cls, arquivo: Path) -> Protocolo:
        texto = arquivo.read_text()
        secoes: dict[str, str] = {}
        atual: str | None = None
        for linha in texto.splitlines():
            if m := _SECAO.match(linha):
                atual = m.group(1)
                secoes[atual] = m.group(2)
            elif atual and linha.startswith("     "):
                secoes[atual] += " " + linha.strip()
            else:
                atual = None
        return cls(texto, secoes)

    def citacao_valida(self, secao: str, trecho: str) -> bool:
        alvo = self.secoes.get(secao)
        if alvo is None:
            return False
        palavras = set(re.findall(r"[a-z]{3,}", normalizar(trecho)))
        if not palavras:
            return False
        return len(palavras & set(re.findall(r"[a-z]{3,}", normalizar(alvo)))) / len(palavras) >= 0.6
