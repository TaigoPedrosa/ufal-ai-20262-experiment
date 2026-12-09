from tutor_ai.enums import CLASSES_DE_ERRO, DEGRAUS, Acao, Classe, Degrau
from tutor_ai.schemas.case import Caso
from tutor_ai.schemas.turn import Estado

LIMIAR_DESLIZE = 0.85


def estado_inicial(caso: Caso) -> Estado:
    primeiro = caso.passos[0]
    return Estado(
        passo_id=primeiro.id,
        passo_indice=0,
        total_passos=len(caso.passos),
        degrau=Degrau.PUMP,
        habilidade=primeiro.habilidade,
        caminho_curricular=[caso.habilidade_bncc],
        concluido=False,
    )


def dominio_do_historico(historico: list[int] | None) -> float:
    if not historico:
        return 0.5
    return (sum(historico) + 1) / (len(historico) + 2)


def transicao(caso: Caso, estado: Estado, classe: Classe, dominio: float | None = None) -> tuple[Acao, Estado]:
    if estado.concluido:
        return Acao.CONCLUIR, estado
    if classe is Classe.CORRETO:
        proximo = estado.passo_indice + 1
        if proximo >= len(caso.passos):
            return Acao.CONCLUIR, estado.model_copy(update={"concluido": True})
        passo = caso.passos[proximo]
        return Acao.PROXIMO_PASSO, estado.model_copy(
            update={
                "passo_id": passo.id,
                "passo_indice": proximo,
                "degrau": Degrau.PUMP,
                "habilidade": passo.habilidade,
                "deslize_usado": False,
            }
        )
    if classe is Classe.FORA_DO_TEMA:
        return Acao.REDIRECIONAR, estado
    if (
        classe is Classe.INCORRETO
        and estado.degrau is Degrau.PUMP
        and dominio is not None
        and dominio >= LIMIAR_DESLIZE
        and not estado.deslize_usado
    ):
        return Acao.PUMP, estado.model_copy(update={"deslize_usado": True})
    if classe in CLASSES_DE_ERRO:
        indice = min(DEGRAUS.index(estado.degrau) + 1, len(DEGRAUS) - 1)
        degrau = DEGRAUS[indice]
        return Acao(degrau.value), estado.model_copy(update={"degrau": degrau})
    raise ValueError(classe)


def acoes_legais(caso: Caso, estado: Estado) -> set[Acao]:
    legais = {transicao(caso, estado, classe)[0] for classe in Classe}
    return legais | {Acao.PUMP} if estado.degrau is Degrau.PUMP else legais
