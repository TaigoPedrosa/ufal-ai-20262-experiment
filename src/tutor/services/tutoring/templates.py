from tutor.enums import Acao
from tutor.schemas.case import Caso
from tutor.schemas.turn import Estado
from tutor.utils.numbers import formatar

_OPERACAO = {"+": "somar", "-": "subtrair", "*": "multiplicar", "/": "dividir"}
_LIGACAO = {"+": "com", "-": "de", "*": "por", "/": "por"}


def fala_fixa(caso: Caso, estado: Estado, acao: Acao) -> str:
    if acao is Acao.CONCLUIR or estado.concluido:
        return "Muito bem, você resolveu o problema!"
    passo = caso.passo(estado.passo_id)
    a, b = passo.operandos
    match acao:
        case Acao.PUMP:
            return "Confira sua conta. Qual deve ser o próximo passo?"
        case Acao.PROXIMO_PASSO:
            return "Isso mesmo! Qual deve ser o próximo passo?"
        case Acao.PEDIR_CONTA:
            return "Boa ideia. Faça essa conta: quanto dá?"
        case Acao.PEDIR_JUSTIFICATIVA:
            return "Como você chegou a esse valor?"
        case Acao.REPETIR_PASSO:
            return f"Vamos fazer esse passo mais uma vez, com calma. {passo.descricao}: como você faria?"
        case Acao.PEDIR_VERIFICACAO:
            return "Confira o seu valor fazendo a conta ao contrário. Ele bate com o problema?"
        case Acao.APONTAR_CONTA:
            return "Uma das suas contas não está certa. Refaça cada uma com calma: qual delas muda?"
        case Acao.CASO_SIMPLES:
            return f"Tente o mesmo raciocínio com números menores primeiro. {passo.descricao}: como você faria?"
        case Acao.RETOMAR_PREREQUISITO:
            return f"Vamos relembrar a ideia por trás deste passo: {passo.descricao.lower()}. O que ela pede?"
        case Acao.RESPONDER_DUVIDA:
            return f"Boa pergunta. Pense no que o passo pede: {passo.descricao.lower()}. O que você acha?"
        case Acao.ENCORAJAR:
            return f"Tudo bem não saber ainda. Vamos por partes: {passo.descricao.lower()}. Por onde começar?"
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
