from tutor_ai.enums import Acao
from tutor_ai.schemas.case import Caso
from tutor_ai.schemas.turn import Estado
from tutor_ai.utils.numbers import formatar

_OPERACAO = {"+": "somar", "-": "subtrair", "*": "multiplicar", "/": "dividir"}
_LIGACAO = {"+": "com", "-": "de", "*": "por", "/": "por"}


def fala_fixa(caso: Caso, estado: Estado, acao: Acao) -> str:
    if acao is Acao.CONCLUIR or estado.concluido:
        return "Muito bem, você resolveu o problema!"
    passo = caso.passos[estado.passo_indice]
    a, b = passo.operandos
    match acao:
        case Acao.PUMP:
            return "Confira sua conta. Qual deve ser o próximo passo?"
        case Acao.PROXIMO_PASSO:
            return "Isso mesmo! Qual deve ser o próximo passo?"
        case Acao.HINT:
            return f"Pense nisto: {passo.descricao.lower()}. Quanto dá?"
        case Acao.PROMPT:
            if passo.operador == "-":
                return f"Você precisa subtrair {formatar(b)} de {formatar(a)}. Quanto dá?"
            return (
                f"Você precisa {_OPERACAO[passo.operador]} {formatar(a)} {_LIGACAO[passo.operador]} {formatar(b)}. "
                "Quanto dá?"
            )
        case Acao.ASSERTION:
            conta = f"{formatar(a)} {passo.operador} {formatar(b)} = {formatar(passo.resultado)}"
            return f"{passo.descricao}: {conta}. Pode repetir esse valor?"
        case _:
            return f"Vamos voltar ao problema. {passo.descricao}: quanto dá?"
