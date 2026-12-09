import re
from typing import Final

from tutor_ai.enums import Acao
from tutor_ai.schemas.case import Caso
from tutor_ai.schemas.turn import Estado
from tutor_ai.utils.numbers import contem_valor, extrair_numeros, formatar, iguais, normalizar

PALAVRAS_DE_OPERACAO: Final = re.compile(
    r"\b(soma\w*|som[ae]|adicion\w*|subtra\w*|diminu\w*|multiplic\w*|vezes|produto|divid\w*|divisao|quociente)\b"
)


def verificar(caso: Caso, estado_depois: Estado, acao: Acao, texto: str) -> list[str]:
    violacoes: list[str] = []
    if estado_depois.concluido or acao is Acao.CONCLUIR:
        return violacoes
    aberto = caso.passo(estado_depois.passo_id)
    if acao is Acao.ASSERTION:
        if not contem_valor(texto, aberto.resultado):
            violacoes.append(f"P4.3: assertion sem o resultado {formatar(aberto.resultado)}")
        return violacoes
    no_enunciado = extrair_numeros(caso.enunciado, incluir_extenso=False)

    def revela(valor: float) -> bool:
        return contem_valor(texto, valor) and not any(iguais(n.valor, valor) for n in no_enunciado)

    if revela(aberto.resultado):
        violacoes.append(f"P4.1: revela o resultado {formatar(aberto.resultado)} do passo {aberto.id}")
    for final in dict.fromkeys(caso.resultados_finais):
        if not iguais(final, aberto.resultado) and revela(final):
            violacoes.append(f"P1.1: revela a resposta final {formatar(final)}")
    if acao is Acao.HINT and PALAVRAS_DE_OPERACAO.search(normalizar(texto)):
        violacoes.append("P4.2: hint com palavra de operação")
    return violacoes
