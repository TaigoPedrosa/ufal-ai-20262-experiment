import time

from tutor.enums import Agente, Classe, Diagnostico
from tutor.schemas.turn import Estado, Explicacao, Proposta, RegraDisparada
from tutor.services.agents.context import (
    TurnContext,
    contas_explicitas,
    numeros_afirmaveis,
    pede_resposta,
    propoe_estrategia,
    sobreposicao_tematica,
    trechos_em_pergunta,
)
from tutor.services.tutoring.transducer import transicao
from tutor.utils.misconceptions import diagnosticar
from tutor.utils.numbers import formatar, iguais
from tutor.utils.rotulos import estado_legivel, rotulo

CONFIANCA = 0.8


class RulesAgent:
    agente = Agente.REGRAS

    async def propor(self, ctx: TurnContext) -> Proposta:
        inicio = time.perf_counter()
        regras: list[RegraDisparada] = []
        numeros = [n.valor for n in numeros_afirmaveis(ctx.texto, incluir_extenso=False)]
        passo = ctx.passo
        diagnostico = Diagnostico.NENHUM
        contas_erradas = [c for c in contas_explicitas(ctx.texto) if c.errada]
        if ctx.responde_auxiliar:
            classe = Classe.ESTRATEGIA
            diagnostico = Diagnostico.INDETERMINADO
            regras.append(RegraDisparada(id="R10", descricao="responde à pergunta auxiliar do tutor (P6.6)"))
        elif propoe_estrategia(ctx.texto):
            classe = Classe.ESTRATEGIA
            diagnostico = Diagnostico.INDETERMINADO
            regras.append(RegraDisparada(id="R8", descricao="propõe como calcular, sem resultado → estratégia (P3.9)"))
        elif not numeros:
            if pede_resposta(ctx.texto):
                classe = Classe.PEDE_RESPOSTA
                regras.append(RegraDisparada(id="R5", descricao="sem números e pedido de resposta → pede_resposta"))
            elif trechos_em_pergunta(ctx.texto):
                classe = Classe.SEM_RESPOSTA
                regras.append(
                    RegraDisparada(id="R7", descricao="número só dentro de uma pergunta → sem resposta (P3.8)")
                )
            elif ctx.texto.strip() and not sobreposicao_tematica(ctx.caso, ctx.texto):
                classe = Classe.FORA_DO_TEMA
                regras.append(
                    RegraDisparada(id="R6", descricao="sem números e sem palavras do problema → fora_do_tema")
                )
            else:
                classe = Classe.SEM_RESPOSTA
                regras.append(RegraDisparada(id="R4", descricao="nenhum número afirmado → sem resposta (P3.4)"))
            diagnostico = Diagnostico.INDETERMINADO
        elif alcancado := next((p for p in ctx.candidatos if any(iguais(n, p.resultado) for n in numeros)), None):
            classe = Classe.CORRETO
            passo = alcancado
            regras.append(
                RegraDisparada(id="R1", descricao=f"RHS {formatar(passo.resultado)} do passo {passo.id} está na fala")
            )
        elif outro := next((p for p in ctx.outros_passos if any(iguais(n, p.resultado) for n in numeros)), None):
            classe = Classe.PARCIAL
            diagnostico = Diagnostico.RESULTADO_INTERMEDIARIO
            regras.append(
                RegraDisparada(id="R2", descricao=f"RHS {formatar(outro.resultado)} do passo {outro.id}, não do atual")
            )
        else:
            classe = Classe.INCORRETO
            regras.append(
                RegraDisparada(id="R3", descricao=f"números {[formatar(n) for n in numeros]} ≠ RHS do passo {passo.id}")
            )
            diagnostico, motivo = next(
                (
                    d
                    for d in (diagnosticar(ctx.caso, passo, n) for n in numeros)
                    if d[0] is not Diagnostico.INDETERMINADO
                ),
                (Diagnostico.INDETERMINADO, "nenhuma regra de equívoco casou"),
            )
            regras.append(RegraDisparada(id="D", descricao=motivo))
        if contas_erradas and classe in {Classe.INCORRETO, Classe.PARCIAL}:
            diagnostico = Diagnostico.CONTA_ERRADA
            regras.append(
                RegraDisparada(
                    id="R9",
                    descricao="conta errada: " + "; ".join(c.descricao() for c in contas_erradas) + " (P5.8)",
                )
            )
        acao, depois = transicao(ctx.caso, ctx.estado, classe, passo=passo if classe is Classe.CORRETO else None)
        regras.append(
            RegraDisparada(
                id="T",
                descricao=f"{ctx.estado.passo_id} · {rotulo(ctx.estado.degrau)}: {rotulo(classe)} → {rotulo(acao)}",
            )
        )
        return Proposta(
            agente=self.agente,
            disponivel=True,
            classe=classe,
            acao=acao,
            diagnostico=diagnostico,
            confianca=CONFIANCA,
            latencia_ms=int((time.perf_counter() - inicio) * 1000),
            explicacao=Explicacao(
                tipo="regras",
                texto=f"{len(regras)} regras disparadas; estado seguinte: {_estado(depois)}.",
                regras=regras,
            ),
        )


def _estado(estado: Estado) -> str:
    return estado_legivel(estado.passo_id, estado.degrau, estado.concluido)
