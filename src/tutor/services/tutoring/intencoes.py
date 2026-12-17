from dataclasses import dataclass
from typing import Final

from tutor.enums import CLASSES_DE_ERRO, DEGRAUS, Acao, Classe, Degrau, Diagnostico
from tutor.schemas.case import Caso, Passo
from tutor.schemas.turn import Estado
from tutor.services.tutoring.transducer import LIMIAR_DESLIZE, transicao

NIVEL: Final[dict[Acao, int]] = {
    Acao.PUMP: 0,
    Acao.PEDIR_JUSTIFICATIVA: 0,
    Acao.ENCORAJAR: 0,
    Acao.REPETIR_PASSO: 0,
    Acao.RESPONDER_DUVIDA: 0,
    Acao.PEDIR_CONTA: 0,
    Acao.REDIRECIONAR: 0,
    Acao.PROXIMO_PASSO: 0,
    Acao.CONCLUIR: 0,
    Acao.HINT: 1,
    Acao.PEDIR_VERIFICACAO: 1,
    Acao.APONTAR_CONTA: 1,
    Acao.PROMPT: 2,
    Acao.CASO_SIMPLES: 2,
    Acao.RETOMAR_PREREQUISITO: 2,
    Acao.ASSERTION: 3,
}
DOMINIO_BAIXO: Final = 0.4
PERMANENCIAS: Final = {Acao.PEDIR_JUSTIFICATIVA, Acao.PEDIR_VERIFICACAO, Acao.REPETIR_PASSO}
_EQUIVOCOS_VAZIOS: Final = {Diagnostico.NENHUM, Diagnostico.INDETERMINADO}


@dataclass(frozen=True)
class Sinais:
    hesitacao: bool = False
    pergunta: bool = False
    conta_errada: bool = False
    dominio_historico: float | None = None
    dominio_atual: float | None = None
    divergencia: bool = False


def _estrategia_esgotada(estado: Estado) -> bool:
    # P6.6: a strategy that has already been asked for its sum twice on this step counts as a wrong attempt,
    # otherwise a student who keeps proposing a wrong plan never sees the help escalate.
    return estado.intencoes.count(Acao.PEDIR_CONTA.value) >= 2


def efetiva(estado: Estado, classe: Classe) -> Classe:
    return Classe.INCORRETO if classe is Classe.ESTRATEGIA and _estrategia_esgotada(estado) else classe


def _sem_repeticao(estado: Estado, acoes: list[Acao]) -> list[Acao]:
    unicas = list(dict.fromkeys(acoes))
    # P6.9: an intent that just failed on this step is not offered again while another one is.
    novas = [a for a in unicas if not estado.intencoes or a.value != estado.intencoes[-1]]
    return novas or unicas


def liberadas(
    caso: Caso, estado: Estado, classe: Classe, diagnostico: Diagnostico, sinais: Sinais, passo: Passo | None = None
) -> list[Acao]:
    if estado.concluido:
        return [Acao.CONCLUIR]
    classe = efetiva(estado, classe)
    # P6.3: after staying on a correct answer, the step is credited on the next line unless the student errs.
    if estado.pendente and classe not in {Classe.INCORRETO, Classe.PARCIAL}:
        return [transicao(caso, estado, Classe.CORRETO, passo=caso.passo(estado.pendente))[0]]
    if classe is Classe.CORRETO:
        avanco, _ = transicao(caso, estado, classe, passo=passo)
        return [avanco, Acao.PEDIR_JUSTIFICATIVA, Acao.PEDIR_VERIFICACAO, Acao.REPETIR_PASSO]
    if classe is Classe.FORA_DO_TEMA:
        return [Acao.REDIRECIONAR]
    if classe is Classe.ESTRATEGIA:
        return [Acao.PEDIR_CONTA, Acao.PEDIR_JUSTIFICATIVA]
    deslize = (
        classe is Classe.INCORRETO
        and estado.degrau is Degrau.PUMP
        and sinais.dominio_historico is not None
        and sinais.dominio_historico >= LIMIAR_DESLIZE
        and not estado.deslize_usado
    )
    if deslize:
        return [Acao.PUMP, Acao.PEDIR_VERIFICACAO]
    tentativa = estado.tentativas + 1
    if tentativa == 1:
        acoes = [Acao.HINT, Acao.PEDIR_JUSTIFICATIVA, Acao.PEDIR_VERIFICACAO, Acao.REPETIR_PASSO, Acao.ENCORAJAR]
    elif tentativa == 2:
        acoes = [Acao.HINT, Acao.PROMPT, Acao.CASO_SIMPLES]
    else:
        acoes = [Acao.PROMPT, Acao.CASO_SIMPLES, Acao.ASSERTION]
    if classe in {Classe.SEM_RESPOSTA, Classe.PEDE_RESPOSTA}:
        acoes = [a for a in acoes if a not in PERMANENCIAS - {Acao.REPETIR_PASSO}]
    # P6.11: after another error, help already given on this step is neither repeated nor lowered.
    dada = DEGRAUS.index(estado.degrau)
    if tentativa >= 2 and dada >= 1:
        acoes = [a for a in acoes if NIVEL[a] == 0 or NIVEL[a] > dada] or acoes
    repetido = diagnostico not in _EQUIVOCOS_VAZIOS and diagnostico.value in estado.equivocos
    baixo = sinais.dominio_atual is not None and sinais.dominio_atual < DOMINIO_BAIXO
    if tentativa >= 2 and (repetido or baixo):
        acoes.append(Acao.RETOMAR_PREREQUISITO)
    if sinais.conta_errada or diagnostico is Diagnostico.CONTA_ERRADA:
        acoes.insert(0, Acao.APONTAR_CONTA)
    if sinais.pergunta:
        acoes.insert(0, Acao.RESPONDER_DUVIDA)
    return _sem_repeticao(estado, acoes)


def aplicar(
    caso: Caso,
    estado: Estado,
    classe: Classe,
    acao: Acao,
    diagnostico: Diagnostico,
    *,
    passo: Passo | None = None,
    auxiliar: float | None = None,
) -> Estado:
    classe = efetiva(estado, classe)
    alvo = passo or (caso.passo(estado.pendente) if estado.pendente else None)
    if acao in {Acao.PROXIMO_PASSO, Acao.CONCLUIR}:
        return transicao(caso, estado, Classe.CORRETO, passo=alvo)[1]
    if classe is Classe.CORRETO and acao in PERMANENCIAS:
        respondido = alvo or caso.passo(estado.passo_id)
        return estado.model_copy(
            update={"pendente": respondido.id, "intencoes": [*estado.intencoes, acao.value], "auxiliar": auxiliar}
        )
    if acao is Acao.REDIRECIONAR:
        return estado
    if acao is Acao.PUMP and classe is Classe.INCORRETO:
        return estado.model_copy(update={"deslize_usado": True, "auxiliar": auxiliar})
    nivel = max(DEGRAUS.index(estado.degrau), NIVEL.get(acao, 0))
    erro = classe in CLASSES_DE_ERRO
    equivocos = (
        [*estado.equivocos, diagnostico.value] if erro and diagnostico not in _EQUIVOCOS_VAZIOS else estado.equivocos
    )
    return estado.model_copy(
        update={
            "degrau": DEGRAUS[nivel],
            "tentativas": estado.tentativas + (1 if erro else 0),
            "equivocos": equivocos,
            "auxiliar": auxiliar,
            "intencoes": [*estado.intencoes, acao.value],
            "pendente": None,
        }
    )
