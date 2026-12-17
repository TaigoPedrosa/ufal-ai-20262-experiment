import re
import time
from dataclasses import dataclass
from typing import Final

from tutor.enums import CLASSES_DE_ERRO, Agente, Classe, Diagnostico
from tutor.schemas.turn import Explicacao, Proposta
from tutor.services.agents.context import (
    TurnContext,
    contas_explicitas,
    numeros_afirmaveis,
    pede_resposta,
    propoe_estrategia,
    sobreposicao_tematica,
)
from tutor.services.tutoring.transducer import dominio_do_historico, passo_alcancado, transicao
from tutor.utils.misconceptions import diagnosticar
from tutor.utils.numbers import extrair_numeros, iguais, normalizar
from tutor.utils.rotulos import EVIDENCIAS, decimal, rotulo

DESLIZE: Final = 0.1
ACERTO_AO_ACASO: Final = 0.2
APRENDIZADO: Final = 0.15

P_CLASSE_DADO_DOMINIO: Final[dict[bool, dict[Classe, float]]] = {
    True: {
        Classe.CORRETO: 0.75,
        Classe.INCORRETO: 0.08,
        Classe.PARCIAL: 0.05,
        Classe.SEM_RESPOSTA: 0.04,
        Classe.PEDE_RESPOSTA: 0.03,
        Classe.FORA_DO_TEMA: 0.05,
        Classe.ESTRATEGIA: 0.08,
    },
    False: {
        Classe.CORRETO: 0.15,
        Classe.INCORRETO: 0.35,
        Classe.PARCIAL: 0.12,
        Classe.SEM_RESPOSTA: 0.20,
        Classe.PEDE_RESPOSTA: 0.10,
        Classe.FORA_DO_TEMA: 0.08,
        Classe.ESTRATEGIA: 0.04,
    },
}
_ORDEM: Final = list(Classe)
# Colunas na ordem de Classe: correto, incorreto, parcial, sem_resposta, pede_resposta, fora_do_tema, estrategia.
P_EVIDENCIA_DADO_CLASSE: Final[dict[str, tuple[float, ...]]] = {
    "rhs_afirmado": (0.93, 0.25, 0.05, 0.02, 0.02, 0.01, 0.03),
    "rhs_negado": (0.02, 0.20, 0.03, 0.02, 0.02, 0.01, 0.01),
    "ultimo_numero_e_rhs": (0.88, 0.04, 0.03, 0.01, 0.01, 0.01, 0.02),
    "outro_passo": (0.15, 0.15, 0.90, 0.02, 0.02, 0.01, 0.05),
    "tem_numero": (0.97, 0.95, 0.97, 0.08, 0.05, 0.10, 0.60),
    "pede_resposta": (0.01, 0.02, 0.02, 0.10, 0.90, 0.05, 0.02),
    "tema": (0.97, 0.95, 0.95, 0.85, 0.70, 0.10, 0.95),
    "hesitacao": (0.25, 0.30, 0.25, 0.40, 0.10, 0.35, 0.20),
    "propoe_estrategia": (0.03, 0.03, 0.03, 0.05, 0.02, 0.02, 0.90),
}
P_EQUIVOCO: Final[dict[Diagnostico, float]] = {
    Diagnostico.OPERACAO_TROCADA: 0.20,
    Diagnostico.PORCENTAGEM_SEM_BASE: 0.15,
    Diagnostico.RESULTADO_INTERMEDIARIO: 0.20,
    Diagnostico.SOMA_DE_TUDO: 0.10,
    Diagnostico.INVERTEU_PROPORCAO: 0.10,
    Diagnostico.CONTA_ERRADA: 0.15,
    Diagnostico.INDETERMINADO: 0.15,
}
P_CHUTE: Final[dict[bool, float]] = {True: 0.35, False: 0.05}
_HESITACAO: Final = re.compile(r"\b(acho|talvez|uns|umas|sera)\b|\?")


@dataclass(frozen=True)
class Evidencias:
    valores: dict[str, bool]
    candidato: Diagnostico

    @classmethod
    def of(cls, ctx: TurnContext) -> Evidencias:
        numeros = extrair_numeros(ctx.texto)
        afirmados = [n for n in numeros_afirmaveis(ctx.texto) if not n.negado]
        abertos = [p.resultado for p in ctx.candidatos]

        def e_rhs(valor: float) -> bool:
            return any(iguais(valor, r) for r in abertos)

        candidato = Diagnostico.INDETERMINADO
        if any(c.errada for c in contas_explicitas(ctx.texto)):
            candidato = Diagnostico.CONTA_ERRADA
        elif afirmados and not e_rhs(afirmados[-1].valor):
            candidato = diagnosticar(ctx.caso, ctx.passo, afirmados[-1].valor)[0]
        return cls(
            valores={
                "rhs_afirmado": any(e_rhs(n.valor) for n in afirmados),
                "rhs_negado": any(e_rhs(n.valor) for n in numeros if n.negado),
                "ultimo_numero_e_rhs": bool(afirmados) and e_rhs(afirmados[-1].valor),
                "outro_passo": any(
                    iguais(n.valor, p.resultado) and not e_rhs(n.valor) for n in afirmados for p in ctx.outros_passos
                ),
                "tem_numero": bool(afirmados),
                "pede_resposta": pede_resposta(ctx.texto),
                "tema": not ctx.texto.strip() or bool(numeros) or sobreposicao_tematica(ctx.caso, ctx.texto),
                "hesitacao": bool(_HESITACAO.search(normalizar(ctx.texto))),
                "propoe_estrategia": propoe_estrategia(ctx.texto) or ctx.responde_auxiliar,
            },
            candidato=candidato,
        )


def dominio_atual(historico: list[int] | None, observacoes: tuple[Classe, ...]) -> float:
    p = dominio_do_historico(historico)
    for classe in observacoes:
        if classe is Classe.CORRETO:
            p = p * (1 - DESLIZE) / (p * (1 - DESLIZE) + (1 - p) * ACERTO_AO_ACASO)
        elif classe in CLASSES_DE_ERRO:
            p = p * DESLIZE / (p * DESLIZE + (1 - p) * (1 - ACERTO_AO_ACASO))
        p = p + (1 - p) * APRENDIZADO
    return p


def _verossimilhanca_equivoco(equivoco: Diagnostico, candidato: Diagnostico) -> float:
    if equivoco is candidato:
        return 0.85
    if candidato is Diagnostico.INDETERMINADO and equivoco in {Diagnostico.CHUTE, Diagnostico.INDETERMINADO}:
        return 0.8
    return 0.03


@dataclass(frozen=True)
class Posterior:
    classe: dict[Classe, float]
    equivoco: dict[Diagnostico, float]
    dominio: float


def inferir(prior_dominio: float, ev: Evidencias) -> Posterior:
    conjunta_classe = dict.fromkeys(Classe, 0.0)
    conjunta_equivoco = dict.fromkeys(Diagnostico, 0.0)
    conjunta_dominio = 0.0
    for dominio in (True, False):
        p_d = prior_dominio if dominio else 1 - prior_dominio
        for classe in Classe:
            p = p_d * P_CLASSE_DADO_DOMINIO[dominio][classe]
            coluna = _ORDEM.index(classe)
            for nome, observado in ev.valores.items():
                lik = P_EVIDENCIA_DADO_CLASSE[nome][coluna]
                p *= lik if observado else 1 - lik
            if classe in {Classe.INCORRETO, Classe.PARCIAL}:
                equivocos = {**P_EQUIVOCO, Diagnostico.CHUTE: P_CHUTE[dominio]}
                normal = sum(equivocos.values())
                for equivoco, prior in equivocos.items():
                    pm = p * prior / normal * _verossimilhanca_equivoco(equivoco, ev.candidato)
                    conjunta_equivoco[equivoco] += pm
                    conjunta_classe[classe] += pm
                    conjunta_dominio += pm if dominio else 0.0
            else:
                conjunta_classe[classe] += p
                conjunta_dominio += p if dominio else 0.0
    total = sum(conjunta_classe.values())
    total_equivoco = sum(conjunta_equivoco.values()) or 1.0
    return Posterior(
        classe={c: v / total for c, v in conjunta_classe.items()},
        equivoco={d: v / total_equivoco for d, v in conjunta_equivoco.items() if v > 0},
        dominio=conjunta_dominio / total,
    )


class BayesAgent:
    agente = Agente.BAYES

    async def propor(self, ctx: TurnContext) -> Proposta:
        inicio = time.perf_counter()
        prior = dominio_atual(ctx.caso.historico_aluno, ctx.observacoes)
        ev = Evidencias.of(ctx)
        post = inferir(prior, ev)
        classe = max(post.classe, key=lambda c: post.classe[c])
        if classe is Classe.CORRETO:
            diagnostico = Diagnostico.NENHUM
        elif classe in {Classe.INCORRETO, Classe.PARCIAL}:
            diagnostico = max(post.equivoco, key=lambda d: post.equivoco[d])
        else:
            diagnostico = Diagnostico.INDETERMINADO
        historico = dominio_do_historico(ctx.caso.historico_aluno)
        alcancado = passo_alcancado(ctx.caso, ctx.estado, ctx.texto) if classe is Classe.CORRETO else None
        acao, _ = transicao(ctx.caso, ctx.estado, classe, dominio=historico, passo=alcancado)
        probabilidades = {
            "P(domínio) do histórico": round(historico, 4),
            "P(domínio) a priori": round(prior, 4),
            "P(domínio | fala)": round(post.dominio, 4),
        }
        probabilidades |= {f"P(classe={c})": round(p, 4) for c, p in post.classe.items()}
        if classe in {Classe.INCORRETO, Classe.PARCIAL}:
            top = sorted(post.equivoco.items(), key=lambda kv: -kv[1])[:3]
            probabilidades |= {f"P(equívoco={d})": round(p, 4) for d, p in top}
        observadas = [nome for nome, v in ev.valores.items() if v]
        deslize = acao.value == "pump" and classe is Classe.INCORRETO
        return Proposta(
            agente=self.agente,
            disponivel=True,
            classe=classe,
            acao=acao,
            diagnostico=diagnostico,
            confianca=round(post.classe[classe], 4),
            latencia_ms=int((time.perf_counter() - inicio) * 1000),
            explicacao=Explicacao(
                tipo="probabilidades",
                texto=(
                    f"Evidências observadas: {', '.join(EVIDENCIAS[n] for n in observadas) or 'nenhuma'}. "
                    f"P({rotulo(classe)}) = {decimal(post.classe[classe])}; P(domínio) a priori = {decimal(prior)}."
                    + (" Domínio alto: erro tratado como deslize (P2.7)." if deslize else "")
                ),
                probabilidades=probabilidades,
            ),
        )
