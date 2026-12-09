import time

from tutor_ai.enums import Agente, Classe, Diagnostico
from tutor_ai.schemas.turn import Explicacao, Proposta, RegraDisparada
from tutor_ai.services.agents.context import TurnContext, pede_resposta, sobreposicao_tematica
from tutor_ai.services.tutoring.transducer import transicao
from tutor_ai.utils.misconceptions import diagnosticar
from tutor_ai.utils.numbers import extrair_numeros, formatar, iguais

CONFIANCA = 0.8


class RulesAgent:
    agente = Agente.REGRAS

    async def propor(self, ctx: TurnContext) -> Proposta:
        inicio = time.perf_counter()
        regras: list[RegraDisparada] = []
        numeros = [n.valor for n in extrair_numeros(ctx.texto, incluir_extenso=False)]
        passo = ctx.passo
        diagnostico = Diagnostico.NENHUM
        if not numeros:
            if pede_resposta(ctx.texto):
                classe = Classe.PEDE_RESPOSTA
                regras.append(RegraDisparada(id="R5", descricao="sem números e pedido de resposta → pede_resposta"))
            elif ctx.texto.strip() and not sobreposicao_tematica(ctx.caso, ctx.texto):
                classe = Classe.FORA_DO_TEMA
                regras.append(
                    RegraDisparada(id="R6", descricao="sem números e sem palavras do problema → fora_do_tema")
                )
            else:
                classe = Classe.SEM_RESPOSTA
                regras.append(RegraDisparada(id="R4", descricao="nenhum número na fala → sem_resposta"))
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
        acao, depois = transicao(ctx.caso, ctx.estado, classe, passo=passo if classe is Classe.CORRETO else None)
        regras.append(
            RegraDisparada(id="T", descricao=f"({ctx.estado.passo_id}, {ctx.estado.degrau}) --{classe}--> {acao}")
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
                texto=f"{len(regras)} regras disparadas; estado seguinte ({depois.passo_id}, {depois.degrau}).",
                regras=regras,
            ),
        )
