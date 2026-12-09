import asyncio
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Final, Protocol

from tutor_ai.enums import Acao, Agente, Classe, Degrau, Diagnostico, Etapa, Modo
from tutor_ai.schemas.case import Passo
from tutor_ai.schemas.turn import Conflito, Decisao, Estado, Evento, FalaTutor, Guardrail, Proposta, TurnResult
from tutor_ai.services.agents.context import TurnContext
from tutor_ai.services.tutoring.curriculum import Curriculo
from tutor_ai.services.tutoring.guardrails import verificar
from tutor_ai.services.tutoring.renderer import Renderer
from tutor_ai.services.tutoring.templates import fala_fixa
from tutor_ai.services.tutoring.transducer import dominio_do_historico, passo_alcancado, transicao

PRIORIDADE: Final = [Agente.NEUROSIMBOLICO, Agente.REGRAS, Agente.BAYES, Agente.LLM]
PESO_FIXO: Final = {Agente.REGRAS: 0.8, Agente.LLM: 0.7}
LIMIAR_DIAGNOSTICO_BAYES: Final = 0.5

type Emissor = Callable[[Evento], Awaitable[None]]


class AgenteProtocol(Protocol):
    agente: Agente

    async def propor(self, ctx: TurnContext) -> Proposta: ...


async def _ignorar(_: Evento) -> None:
    return None


@dataclass(frozen=True)
class Resolucao:
    decisao: Decisao
    conflitos: list[Conflito]
    vetadas: set[Agente]
    detalhe_voto: str


def _alcancado(ctx: TurnContext, classe: Classe | None) -> Passo | None:
    return passo_alcancado(ctx.caso, ctx.estado, ctx.texto) if classe is Classe.CORRETO else None


def _acao_legal(ctx: TurnContext, proposta: Proposta) -> bool:
    if proposta.classe is None or proposta.acao is None:
        return False
    esperada, _ = transicao(ctx.caso, ctx.estado, proposta.classe, passo=_alcancado(ctx, proposta.classe))
    deslize = proposta.acao is Acao.PUMP and proposta.classe is Classe.INCORRETO and ctx.estado.degrau is Degrau.PUMP
    return proposta.acao is esperada or deslize


def _peso(proposta: Proposta) -> float:
    if proposta.agente is Agente.NEUROSIMBOLICO:
        fatos = proposta.explicacao.fatos if proposta.explicacao else []
        return 1.0 if any(f.validado for f in fatos) else 0.5
    if proposta.agente is Agente.BAYES:
        return proposta.confianca or 0.0
    return PESO_FIXO[proposta.agente]


def _prob_equivoco_bayes(proposta: Proposta, diagnostico: Diagnostico) -> float:
    probs = proposta.explicacao.probabilidades if proposta.explicacao else {}
    return probs.get(f"P(equívoco={diagnostico})", 0.0)


def resolver(ctx: TurnContext, propostas: list[Proposta]) -> Resolucao:
    ativas = {p.agente: p for p in propostas if p.disponivel and p.classe is not None}
    vetadas = {a for a, p in ativas.items() if not _acao_legal(ctx, p)}
    conflitos: list[Conflito] = []

    votos: dict[Classe, float] = defaultdict(float)
    for _agente, p in ativas.items():
        if p.classe is not None:
            votos[p.classe] += _peso(p)
    if not votos:
        votos[Classe.SEM_RESPOSTA] = 1.0
    melhor = max(votos.values())
    empatadas = {c for c, v in votos.items() if abs(v - melhor) < 1e-9}
    vencedor = next((a for a in PRIORIDADE if a in ativas and ativas[a].classe in empatadas), None)
    classe_vencedora = ativas[vencedor].classe if vencedor else None
    classe: Classe = classe_vencedora if classe_vencedora is not None else next(iter(empatadas))
    detalhe = ", ".join(f"{c}={v:.2f}" for c, v in sorted(votos.items(), key=lambda kv: -kv[1]))
    if len({p.classe for p in ativas.values()}) > 1:
        conflitos.append(
            Conflito(
                campo="classe",
                valores={a.value: str(p.classe) for a, p in ativas.items()},
                vencedor=(vencedor.value if vencedor else "voto"),
                resolucao=f"voto ponderado ({detalhe})"
                + ("; empate decidido por prioridade" if len(empatadas) > 1 else ""),
                decidido=classe.value,
                pesos={a.value: round(_peso(p), 4) for a, p in ativas.items()},
            )
        )

    dominio = dominio_do_historico(ctx.caso.historico_aluno) if Agente.BAYES in ativas else None
    acao, _ = transicao(ctx.caso, ctx.estado, classe, dominio=dominio, passo=_alcancado(ctx, classe))
    acoes = {a: p.acao for a, p in ativas.items() if a not in vetadas and p.acao is not None}
    if len(set(acoes.values()) | {acao}) > 1:
        conflitos.append(
            Conflito(
                campo="acao",
                valores={a.value: str(v) for a, v in acoes.items()},
                vencedor="transdutor",
                decidido=acao.value,
                resolucao=f"transdutor aplica a classe resolvida ({classe}) ao estado ({ctx.estado.passo_id}, "
                f"{ctx.estado.degrau})" + (" com deslize do agente bayesiano (P2.7)" if acao is Acao.PUMP else ""),
            )
        )

    diagnostico, origem = _diagnostico(classe, ativas)
    diagnosticos = {a: p.diagnostico for a, p in ativas.items() if p.diagnostico is not None}
    if len(set(diagnosticos.values()) | {diagnostico}) > 1:
        conflitos.append(
            Conflito(
                campo="diagnostico",
                valores={a.value: str(v) for a, v in diagnosticos.items()},
                vencedor=origem,
                resolucao="neuro-simbólico com fatos validados > bayes com posterior ≥ 0,5 > llm > regras",
                decidido=diagnostico.value,
            )
        )
    return Resolucao(Decisao(classe=classe, acao=acao, diagnostico=diagnostico), conflitos, vetadas, detalhe)


def _diagnostico(classe: Classe, ativas: dict[Agente, Proposta]) -> tuple[Diagnostico, str]:
    if classe is Classe.CORRETO:
        return Diagnostico.NENHUM, "classe correta"
    if classe not in {Classe.INCORRETO, Classe.PARCIAL}:
        return Diagnostico.INDETERMINADO, "sem valor afirmado"
    ns = ativas.get(Agente.NEUROSIMBOLICO)
    if ns and ns.classe is classe and ns.diagnostico not in {None, Diagnostico.INDETERMINADO} and _peso(ns) == 1.0:
        return Diagnostico(str(ns.diagnostico)), Agente.NEUROSIMBOLICO.value
    bayes = ativas.get(Agente.BAYES)
    if bayes and bayes.diagnostico and _prob_equivoco_bayes(bayes, bayes.diagnostico) >= LIMIAR_DIAGNOSTICO_BAYES:
        return bayes.diagnostico, Agente.BAYES.value
    for agente in (Agente.LLM, Agente.REGRAS):
        p = ativas.get(agente)
        if p and p.diagnostico not in {None, Diagnostico.NENHUM}:
            return Diagnostico(str(p.diagnostico)), agente.value
    return Diagnostico.INDETERMINADO, "nenhum agente"


class Orchestrator:
    def __init__(self, agentes: dict[Agente, AgenteProtocol], curriculo: Curriculo, renderer: Renderer) -> None:
        self._agentes = agentes
        self._curriculo = curriculo
        self._renderer = renderer

    async def turno(
        self,
        ctx: TurnContext,
        *,
        indice: int,
        habilitados: list[Agente],
        modo: Modo,
        emitir: Emissor = _ignorar,
        redigir: bool = True,
    ) -> TurnResult:
        inicio = time.perf_counter()
        eventos: list[Evento] = []

        async def emit(etapa: Etapa, titulo: str, detalhe: str = "", agente: Agente | None = None) -> None:
            evento = Evento(
                t_ms=int((time.perf_counter() - inicio) * 1000),
                etapa=etapa,
                agente=agente,
                titulo=titulo,
                detalhe=detalhe,
            )
            eventos.append(evento)
            await emitir(evento)

        await emit(Etapa.RECEBIDA, "Fala do aluno recebida", ctx.texto or "(vazia)")
        ativos = [a for a in PRIORIDADE if a in habilitados] if modo is Modo.ORQUESTRADO else [Agente(modo.value)]
        propostas = await self._coletar(ctx, ativos, emit)
        resolucao = resolver(ctx, propostas) if modo is Modo.ORQUESTRADO else self._resolucao_unica(ctx, propostas[0])
        for agente in resolucao.vetadas:
            p = next(p for p in propostas if p.agente is agente)
            await emit(Etapa.VETO, f"Ação {p.acao} vetada", f"não é transição legal para classe {p.classe}", agente)
        propostas = [p.model_copy(update={"vetada": p.agente in resolucao.vetadas}) for p in propostas]
        for conflito in resolucao.conflitos:
            await emit(
                Etapa.CONFLITO,
                f"Conflito em {conflito.campo}",
                ", ".join(f"{a}={v}" for a, v in conflito.valores.items()) + f" → {conflito.vencedor}",
            )
        decisao = resolucao.decisao
        await emit(Etapa.VOTACAO, f"Decisão: {decisao.classe} → {decisao.acao}", resolucao.detalhe_voto)

        dominio = dominio_do_historico(ctx.caso.historico_aluno) if decisao.acao is Acao.PUMP else None
        _, depois = transicao(
            ctx.caso, ctx.estado, decisao.classe, dominio=dominio, passo=_alcancado(ctx, decisao.classe)
        )
        await emit(
            Etapa.TRANSDUCAO,
            f"({ctx.estado.passo_id}, {ctx.estado.degrau}) → "
            + ("concluído" if depois.concluido else f"({depois.passo_id}, {depois.degrau})"),
            "P2",
        )
        caminho, motivo = self._curriculo.mover(ctx.estado, decisao.classe, decisao.diagnostico)
        depois = depois.model_copy(update={"caminho_curricular": caminho})
        await emit(Etapa.CURRICULO, " → ".join(caminho), motivo)

        tutor = await self._fala(ctx, depois, decisao.acao, modo, propostas, emit, redigir=redigir)
        await emit(Etapa.RESPOSTA, f"Tutor responde ({decisao.acao})", tutor.texto)
        return TurnResult(
            indice=indice,
            texto_aluno=ctx.texto,
            estado_antes=ctx.estado,
            propostas=propostas,
            conflitos=resolucao.conflitos,
            decisao=decisao,
            tutor=tutor,
            estado_depois=depois,
            eventos=eventos,
        )

    async def _coletar(
        self, ctx: TurnContext, ativos: list[Agente], emit: Callable[..., Awaitable[None]]
    ) -> list[Proposta]:
        async def rodar(agente: Agente) -> Proposta:
            proposta = await self._agentes[agente].propor(ctx)
            if proposta.disponivel:
                await emit(
                    Etapa.PROPOSTA,
                    f"{proposta.classe} → {proposta.acao}",
                    proposta.explicacao.texto if proposta.explicacao else "",
                    agente,
                )
            else:
                await emit(
                    Etapa.PROPOSTA, "indisponível", proposta.explicacao.texto if proposta.explicacao else "", agente
                )
            return proposta

        resultados = await asyncio.gather(*(rodar(a) for a in ativos))
        return list(resultados)

    @staticmethod
    def _resolucao_unica(ctx: TurnContext, proposta: Proposta) -> Resolucao:
        if not proposta.disponivel or proposta.classe is None:
            decisao = Decisao(
                classe=Classe.SEM_RESPOSTA,
                acao=transicao(ctx.caso, ctx.estado, Classe.SEM_RESPOSTA)[0],
                diagnostico=Diagnostico.INDETERMINADO,
            )
            return Resolucao(decisao, [], set(), "agente indisponível")
        decisao = Decisao(
            classe=proposta.classe,
            acao=proposta.acao or Acao.PUMP,
            diagnostico=proposta.diagnostico or Diagnostico.INDETERMINADO,
        )
        return Resolucao(decisao, [], set(), f"agente único: {proposta.agente}")

    async def _fala(
        self,
        ctx: TurnContext,
        depois: Estado,
        acao: Acao,
        modo: Modo,
        propostas: list[Proposta],
        emit: Callable[..., Awaitable[None]],
        *,
        redigir: bool,
    ) -> FalaTutor:
        if modo is Modo.LLM and propostas[0].fala is not None:
            violacoes = verificar(ctx.caso, depois, acao, propostas[0].fala)
            await emit(Etapa.GERACAO, "Fala do próprio agente LLM", propostas[0].fala, Agente.LLM)
            await emit(
                Etapa.GUARDRAIL, "aprovada" if not violacoes else "reprovada (não aplicada)", "; ".join(violacoes)
            )
            return FalaTutor(
                texto=propostas[0].fala,
                origem="llm",
                guardrail=Guardrail(aprovado=not violacoes, tentativas=1, violacoes=violacoes),
            )
        if modo in {Modo.REGRAS, Modo.BAYES} or not redigir:
            texto = fala_fixa(ctx.caso, depois, acao)
            await emit(Etapa.GERACAO, "Texto fixo do degrau", texto)
            return FalaTutor(
                texto=texto, origem="template", guardrail=Guardrail(aprovado=True, tentativas=0, violacoes=[])
            )
        fala, passos = await self._renderer.redigir(ctx.caso, depois, acao, ctx.texto)
        for etapa, detalhe in passos:
            await emit(Etapa(etapa), detalhe.split(":")[0], detalhe)
        return fala
