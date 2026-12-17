import re
from typing import Final

from tutor.enums import Acao
from tutor.schemas.case import Caso
from tutor.schemas.turn import Estado
from tutor.utils.numbers import contem_valor, extrair_numeros, formatar, iguais, normalizar

PALAVRAS_DE_OPERACAO: Final = re.compile(
    r"\b(soma\w*|som[ae]|adicion\w*|subtra\w*|diminu\w*|multiplic\w*|vezes|produto|divid\w*|divisao|quociente)\b"
)
PLURAL: Final = re.compile(r"\bvoces\b")
PONTUACAO_DUPLA: Final = re.compile(r"[?!]\s*\.(?!\.)|\.\s*[?!]")


def _estilo(texto: str) -> list[str]:
    violacoes = []
    if PLURAL.search(normalizar(texto)):
        violacoes.append('P4.5: fala com o aluno no plural ("vocês")')
    if PONTUACAO_DUPLA.search(texto):
        violacoes.append("P4.5: pontuação dupla")
    return violacoes


def verificar(caso: Caso, estado_depois: Estado, acao: Acao, texto: str, *, ja_revelado: bool = False) -> list[str]:
    violacoes = _estilo(texto)
    if estado_depois.concluido or acao is Acao.CONCLUIR:
        return violacoes
    if ja_revelado and acao is Acao.RESPONDER_DUVIDA:
        # P6.8: once the step's result has been given, answering the student's question may restate it.
        return violacoes
    aberto = caso.passo(estado_depois.passo_id)
    if acao is Acao.ASSERTION:
        if not contem_valor(texto, aberto.resultado):
            violacoes.append(f"P4.3: resposta dada sem o resultado {formatar(aberto.resultado)}")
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
        violacoes.append("P4.2: dica com palavra de operação")
    return violacoes
