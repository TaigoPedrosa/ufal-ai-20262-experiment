from tutor.enums import CLASSES_DE_ERRO, DEGRAUS, Acao, Classe, Degrau
from tutor.schemas.case import Caminho, Caso, Passo
from tutor.schemas.turn import Estado
from tutor.utils.numbers import extrair_numeros, iguais

LIMIAR_DESLIZE = 0.85


def _proximo(caminho: Caminho, feitos: set[str]) -> str | None:
    return next((p for p in caminho.passos if p not in feitos), None)


def estado_inicial(caso: Caso) -> Estado:
    caminho = caso.caminhos[0]
    primeiro = caso.passo(caminho.passos[0])
    return Estado(
        passo_id=primeiro.id,
        passo_indice=0,
        total_passos=len(caminho.passos),
        degrau=Degrau.PUMP,
        habilidade=primeiro.habilidade,
        caminho_curricular=[caso.habilidade_bncc],
        concluido=False,
        caminho_id=caminho.id,
        feitos=[],
    )


def alvo(caso: Caso, estado: Estado) -> Passo:
    return caso.passo(estado.passo_id)


def candidatos(caso: Caso, estado: Estado) -> list[Passo]:
    # P2.8: the next step of any solution path is acceptable, current path first, as in MWPTutor's pump state.
    feitos = set(estado.feitos)
    ordem = sorted(caso.caminhos, key=lambda c: c.id != estado.caminho_id)
    ids = [p for c in ordem if (p := _proximo(c, feitos)) is not None]
    # P2.10: the final answer of any path, stated early, also solves the problem.
    finais = [c.passos[-1] for c in ordem if c.passos[-1] not in feitos]
    return [caso.passo(i) for i in dict.fromkeys([*ids, *finais])]


def passo_alcancado(caso: Caso, estado: Estado, texto: str) -> Passo | None:
    afirmados = [n.valor for n in extrair_numeros(texto) if not n.negado]
    opcoes = candidatos(caso, estado)
    for valor in reversed(afirmados):
        for passo in opcoes:
            if iguais(valor, passo.resultado):
                return passo
    return None


def dominio_do_historico(historico: list[int] | None) -> float:
    if not historico:
        return 0.5
    return (sum(historico) + 1) / (len(historico) + 2)


def _avancar(caso: Caso, estado: Estado, passo: Passo) -> tuple[Acao, Estado]:
    feitos = [*estado.feitos, passo.id]
    caminhos = [c for c in caso.caminhos if passo.id in c.passos]
    caminho = next((c for c in caminhos if c.id == estado.caminho_id), caminhos[0])
    proximo = None if passo.id == caminho.passos[-1] else _proximo(caminho, set(feitos))
    if proximo is None:
        return Acao.CONCLUIR, estado.model_copy(
            update={"concluido": True, "feitos": feitos, "caminho_id": caminho.id, "auxiliar": None, "pendente": None}
        )
    seguinte = caso.passo(proximo)
    return Acao.PROXIMO_PASSO, estado.model_copy(
        update={
            "passo_id": seguinte.id,
            "passo_indice": caminho.passos.index(seguinte.id),
            "total_passos": len(caminho.passos),
            "degrau": Degrau.PUMP,
            "habilidade": seguinte.habilidade,
            "deslize_usado": False,
            "caminho_id": caminho.id,
            "feitos": feitos,
            "tentativas": 0,
            "equivocos": [],
            "intencoes": [],
            "auxiliar": None,
            "pendente": None,
        }
    )


def transicao(
    caso: Caso, estado: Estado, classe: Classe, dominio: float | None = None, passo: Passo | None = None
) -> tuple[Acao, Estado]:
    if estado.concluido:
        return Acao.CONCLUIR, estado
    if classe is Classe.CORRETO:
        return _avancar(caso, estado, passo or alvo(caso, estado))
    if classe is Classe.FORA_DO_TEMA:
        return Acao.REDIRECIONAR, estado
    if classe is Classe.ESTRATEGIA:
        # P2.9, MWPTutor §4.4: a correctly proposed step is answered by asking to carry it out, without a new rung.
        return Acao.PEDIR_CONTA, estado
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
        return Acao(degrau.value), estado.model_copy(update={"degrau": degrau, "tentativas": estado.tentativas + 1})
    raise ValueError(classe)


def acoes_legais(caso: Caso, estado: Estado) -> set[Acao]:
    legais = {transicao(caso, estado, classe)[0] for classe in Classe}
    return legais | {Acao.PUMP} if estado.degrau is Degrau.PUMP else legais
