import operator
from collections.abc import Callable

from tutor.enums import Diagnostico
from tutor.schemas.case import Caso, Passo
from tutor.utils.numbers import extrair_numeros, formatar, iguais


def _divide(a: float, b: float) -> float:
    return a / b if b else float("nan")


_OPS: dict[str, Callable[[float, float], float]] = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": _divide,
}


def _trocas(passo: Passo) -> list[float]:
    a, b = passo.operandos
    outros = [op for op in _OPS if op != passo.operador]
    return [_OPS[op](x, y) for op in outros for x, y in ((a, b), (b, a))]


def _sem_base(passo: Passo, valor: float) -> bool:
    a, b = passo.operandos
    if passo.operador != "*" or not (0 < b < 1):
        return False
    candidatos = [b * 100, a * b * 10, a * b * 100]
    return any(iguais(valor, c) for c in candidatos)


def diagnosticar(caso: Caso, passo: Passo, valor: float) -> tuple[Diagnostico, str]:
    a, b = passo.operandos
    if passo.proporcao_inversa and iguais(valor, a * b):
        return (
            Diagnostico.INVERTEU_PROPORCAO,
            f"{formatar(valor)} = {formatar(a)} × {formatar(b)}: proporção direta numa relação inversa (P5.5)",
        )
    if _sem_base(passo, valor):
        return Diagnostico.PORCENTAGEM_SEM_BASE, f"{formatar(valor)} trata a porcentagem como número absoluto (P5.2)"
    for outro in caso.passos:
        if outro.id == passo.id:
            continue
        if iguais(valor, outro.resultado):
            return Diagnostico.RESULTADO_INTERMEDIARIO, f"{formatar(valor)} é o resultado do passo {outro.id} (P5.3)"
    if any(iguais(valor, passo.resultado * x) for x in (a, b) if x not in (0, 1)):
        return Diagnostico.RESULTADO_INTERMEDIARIO, f"{formatar(valor)} reaplica o resultado do passo (P5.3)"
    if any(iguais(valor, t) for t in _trocas(passo)):
        return (
            Diagnostico.OPERACAO_TROCADA,
            f"{formatar(valor)} sai dos operandos {formatar(a)} e {formatar(b)} com outra operação (P5.1)",
        )
    numeros = [n.valor for n in extrair_numeros(caso.enunciado, incluir_extenso=False)]
    if len(numeros) > 2 and iguais(valor, sum(numeros)):
        return Diagnostico.SOMA_DE_TUDO, f"{formatar(valor)} é a soma de todos os números do enunciado (P5.4)"
    return Diagnostico.INDETERMINADO, "nenhuma regra de equívoco casa com o valor"
