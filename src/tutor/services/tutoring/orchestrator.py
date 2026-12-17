import asyncio
import re
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Final, Protocol

from tutor.enums import Acao, Agente, Classe, Degrau, Diagnostico, Etapa, Modo
from tutor.schemas.case import Passo
from tutor.schemas.turn import Conflito, Decisao, Estado, Evento, FalaTutor, Guardrail, Proposta, TurnResult
from tutor.services.agents.context import TurnContext, contas_explicitas, trechos_em_pergunta
from tutor.services.tutoring.curriculum import Curriculo
from tutor.services.tutoring.guardrails import verificar
from tutor.services.tutoring.intencoes import Sinais, aplicar, liberadas
from tutor.services.tutoring.renderer import Escolhedor, Renderer
from tutor.services.tutoring.templates import fala_fixa
from tutor.services.tutoring.transducer import dominio_do_historico, passo_alcancado, transicao
from tutor.utils.numbers import formatar, normalizar
from tutor.utils.rotulos import CAMPOS, decimal, rotulo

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
    detalhe = ", ".join(f"{rotulo(c)} {decimal(v)}" for c, v in sorted(votos.items(), key=lambda kv: -kv[1]))
    if len({p.classe for p in ativas.values()}) > 1:
        conflitos.append(
            Conflito(
                campo="classe",
                valores={a.value: str(p.classe) for a, p in ativas.items()},
                vencedor=(vencedor.value if vencedor else "voto"),
                resolucao=f"voto ponderado: {detalhe}"
                + ("; empate decidido pela prioridade dos agentes" if len(empatadas) > 1 else ""),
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
                resolucao=f"transdutor: {rotulo(classe)} em {ctx.estado.passo_id}, {rotulo(ctx.estado.degrau)}"
                + ("; deslize pelo histórico do aluno (P2.7)" if acao is Acao.PUMP else ""),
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
                resolucao=_motivo_diagnostico(classe, origem),
                decidido=diagnostico.value,
            )
        )
    return Resolucao(Decisao(classe=classe, acao=acao, diagnostico=diagnostico), conflitos, vetadas, detalhe)


def _diagnostico(classe: Classe, ativas: dict[Agente, Proposta]) -> tuple[Diagnostico, str]:
    if classe is Classe.CORRETO:
        return Diagnostico.NENHUM, "classe"
    if classe not in {Classe.INCORRETO, Classe.PARCIAL}:
        return Diagnostico.INDETERMINADO, "classe"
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
    return Diagnostico.INDETERMINADO, "nenhum"


def _motivo_diagnostico(classe: Classe, origem: str) -> str:
    if origem == "classe":
        return f"decidido pela classe: {rotulo(classe)}"
    if origem == "nenhum":
        return "nenhum agente com diagnóstico confiável"
    return f"{rotulo(origem)}; prioridade: neuro-simbólico com fatos validados, rede bayesiana com P ≥ 0,5, LLM, regras"


MODOS_GRAFO: Final = {Modo.LLM, Modo.NEUROSIMBOLICO, Modo.ORQUESTRADO}
_HESITACAO: Final = re.compile(r"\b(acho|talvez|uns|umas|sera)\b|\?")


def _divergentes(propostas: list[Proposta], classe: Classe) -> list[str]:
    return [
        f"{rotulo(p.agente)}: {rotulo(p.classe)}"
        for p in propostas
        if p.disponivel and not p.vetada and p.classe is not None and p.classe is not classe
    ]


def _sinais(
    ctx: TurnContext, propostas: list[Proposta], ativos: list[Agente], contas: list[str], divergentes: list[str]
) -> Sinais:
    bayes = next((p for p in propostas if p.agente is Agente.BAYES and p.disponivel), None)
    atual = bayes.explicacao.probabilidades.get("P(domínio | fala)") if bayes and bayes.explicacao else None
    return Sinais(
        hesitacao=bool(_HESITACAO.search(normalizar(ctx.texto))),
        pergunta=bool(trechos_em_pergunta(ctx.texto)),
        conta_errada=bool(contas),
        dominio_historico=dominio_do_historico(ctx.caso.historico_aluno) if Agente.BAYES in ativos else None,
        dominio_atual=atual,
        divergencia=bool(divergentes),
    )


def _contas_erradas(ctx: TurnContext, propostas: list[Proposta]) -> list[str]:
    explicitas = [
        f"{c.descricao()} (o certo é {formatar(c.correto)})"
        for c in contas_explicitas(ctx.texto)
        if c.errada and c.correto is not None
    ]
    recalculadas = [
        f"{f.valor} ({f.motivo.removeprefix('N8: ')})"
        for p in propostas
        if p.explicacao
        for f in p.explicacao.fatos
        if f.fato == "conta_errada"
    ]
    return list(dict.fromkeys([*explicitas, *recalculadas]))


class Orchestrator:
    def __init__(
        self,
        agentes: dict[Agente, AgenteProtocol],
        curriculo: Curriculo,
        renderer: Renderer,
        escolhedor: Escolhedor,
    ) -> None:
        self._agentes = agentes
        self._curriculo = curriculo
        self._renderer = renderer
        self._escolhedor = escolhedor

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

        async def emit(
            etapa: Etapa,
            titulo: str,
            detalhe: str = "",
            agente: Agente | None = None,
            *,
            proposta: Proposta | None = None,
            decisao: Decisao | None = None,
        ) -> None:
            evento = Evento(
                t_ms=int((time.perf_counter() - inicio) * 1000),
                etapa=etapa,
                agente=agente,
                titulo=titulo,
                detalhe=detalhe,
                proposta=proposta,
                decisao=decisao,
            )
            eventos.append(evento)
            await emitir(evento)

        await emit(Etapa.RECEBIDA, "Fala do aluno recebida", ctx.texto or "(vazia)")
        ativos = [a for a in PRIORIDADE if a in habilitados] if modo is Modo.ORQUESTRADO else [Agente(modo.value)]
        propostas = await self._coletar(ctx, ativos, emit)
        resolucao = resolver(ctx, propostas) if modo is Modo.ORQUESTRADO else self._resolucao_unica(ctx, propostas[0])
        for agente in resolucao.vetadas:
            p = next(p for p in propostas if p.agente is agente)
            await emit(
                Etapa.VETO,
                f"{rotulo(p.acao)} vetada",
                f"não é a transição do protocolo para {rotulo(p.classe)} em {rotulo(ctx.estado.degrau)}",
                agente,
            )
        propostas = [p.model_copy(update={"vetada": p.agente in resolucao.vetadas}) for p in propostas]
        for conflito in resolucao.conflitos:
            await emit(
                Etapa.CONFLITO,
                f"Conflito em {CAMPOS[conflito.campo]}",
                "; ".join(f"{rotulo(a)}: {rotulo(v)}" for a, v in conflito.valores.items())
                + f" → {rotulo(conflito.decidido)}",
            )
        decisao = resolucao.decisao
        if modo is Modo.ORQUESTRADO:
            await emit(
                Etapa.VOTACAO,
                f"{rotulo(decisao.classe)} → {rotulo(decisao.acao)}",
                resolucao.detalhe_voto,
                decisao=decisao,
            )

        if modo in MODOS_GRAFO and redigir:
            return await self._turno_grafo(ctx, indice, modo, ativos, propostas, resolucao, decisao, emit, eventos)

        dominio = dominio_do_historico(ctx.caso.historico_aluno) if decisao.acao is Acao.PUMP else None
        _, depois = transicao(
            ctx.caso, ctx.estado, decisao.classe, dominio=dominio, passo=_alcancado(ctx, decisao.classe)
        )
        deslize = decisao.acao is Acao.PUMP and decisao.classe is Classe.INCORRETO
        await emit(
            Etapa.TRANSDUCAO,
            f"{ctx.estado.passo_id} · {rotulo(ctx.estado.degrau)} → "
            + ("concluído" if depois.concluido else f"{depois.passo_id} · {rotulo(depois.degrau)}"),
            "deslize (P2.7)" if deslize else "",
        )
        caminho, motivo = (
            (list(ctx.estado.caminho_curricular), "deslize: sem lacuna (P2.7)")
            if deslize
            else self._curriculo.mover(ctx.estado, decisao.classe, decisao.diagnostico)
        )
        depois = depois.model_copy(update={"caminho_curricular": caminho})
        await emit(Etapa.CURRICULO, " → ".join(caminho), motivo)

        tutor = await self._fala(ctx, depois, decisao, modo, propostas, emit, redigir=redigir)
        await emit(Etapa.RESPOSTA, rotulo(decisao.acao), tutor.texto)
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

    async def _turno_grafo(
        self,
        ctx: TurnContext,
        indice: int,
        modo: Modo,
        ativos: list[Agente],
        propostas: list[Proposta],
        resolucao: Resolucao,
        decisao: Decisao,
        emit: Callable[..., Awaitable[None]],
        eventos: list[Evento],
    ) -> TurnResult:
        alcancado = _alcancado(ctx, decisao.classe)
        contas = _contas_erradas(ctx, propostas)
        divergentes = _divergentes(propostas, decisao.classe)
        sinais = _sinais(ctx, propostas, ativos, contas, divergentes)
        opcoes = liberadas(ctx.caso, ctx.estado, decisao.classe, decisao.diagnostico, sinais, passo=alcancado)
        if modo is not Modo.LLM:
            await emit(Etapa.INTENCOES, "Intenções liberadas", ", ".join(rotulo(a) for a in opcoes))

        def depois_de(acao: Acao, auxiliar: float | None) -> Estado:
            return aplicar(
                ctx.caso, ctx.estado, decisao.classe, acao, decisao.diagnostico, passo=alcancado, auxiliar=auxiliar
            )

        if modo is Modo.LLM:
            # LLM direto decides alone: no veto, no transducer; the graph only measures how far it strays.
            proposta = propostas[0]
            escolhida = decisao.acao
            depois = depois_de(escolhida, None)
            texto = proposta.fala or fala_fixa(ctx.caso, depois, escolhida)
            violacoes = verificar(ctx.caso, depois, escolhida, texto, ja_revelado=ctx.estado.degrau is Degrau.ASSERTION)
            await emit(Etapa.GERACAO, "Fala do LLM direto", texto, Agente.LLM)
            await emit(
                Etapa.GUARDRAIL, "Guardrail aprovado" if not violacoes else "Guardrail reprovado", "; ".join(violacoes)
            )
            tutor = FalaTutor(
                texto=texto,
                origem="llm",
                guardrail=Guardrail(aprovado=not violacoes, tentativas=1, violacoes=violacoes),
            )
        else:
            escolha, passos = await self._escolhedor.escolher(
                ctx,
                decisao,
                opcoes,
                contas,
                self._prerequisito(ctx, decisao),
                divergentes,
                (alcancado or ctx.caso.passo(ctx.estado.passo_id))
                if len(opcoes) > 1 and decisao.classe is Classe.CORRETO
                else None,
                depois_de,
            )
            for etapa, titulo, detalhe in passos:
                await emit(Etapa(etapa), titulo, detalhe)
            escolhida = escolha.acao
            depois = depois_de(escolhida, escolha.auxiliar)
            tutor = escolha.fala
        decisao = decisao.model_copy(update={"acao": escolhida})
        if modo is not Modo.LLM:
            await emit(
                Etapa.TRANSDUCAO,
                f"{ctx.estado.passo_id} · {rotulo(ctx.estado.degrau)} → "
                + ("concluído" if depois.concluido else f"{depois.passo_id} · {rotulo(depois.degrau)}"),
                rotulo(escolhida),
            )
        if escolhida is Acao.RETOMAR_PREREQUISITO:
            caminho, motivo = self._curriculo.descer(ctx.estado, decisao.diagnostico)
        elif escolhida is Acao.PUMP and decisao.classe is Classe.INCORRETO:
            caminho, motivo = list(ctx.estado.caminho_curricular), "deslize: sem lacuna (P2.7)"
        else:
            caminho, motivo = self._curriculo.mover(ctx.estado, decisao.classe, decisao.diagnostico)
        depois = depois.model_copy(update={"caminho_curricular": caminho})
        await emit(Etapa.CURRICULO, " → ".join(caminho), motivo)
        await emit(Etapa.RESPOSTA, rotulo(escolhida), tutor.texto)
        return TurnResult(
            indice=indice,
            texto_aluno=ctx.texto,
            estado_antes=ctx.estado,
            propostas=propostas,
            conflitos=[c for c in resolucao.conflitos if c.campo != "acao"],
            decisao=decisao,
            tutor=tutor,
            estado_depois=depois,
            eventos=eventos,
            liberadas=[] if modo is Modo.LLM else opcoes,
            fora_do_grafo=modo is Modo.LLM and escolhida not in opcoes,
        )

    def _prerequisito(self, ctx: TurnContext, decisao: Decisao) -> str | None:
        destino = self._curriculo.prerequisito(ctx.estado.caminho_curricular[-1], decisao.diagnostico)
        if destino is None:
            return None
        return f"{destino}: {self._curriculo.habilidades[destino]['descricao']}"

    async def _coletar(
        self, ctx: TurnContext, ativos: list[Agente], emit: Callable[..., Awaitable[None]]
    ) -> list[Proposta]:
        async def rodar(agente: Agente) -> Proposta:
            proposta = await self._agentes[agente].propor(ctx)
            if proposta.disponivel:
                await emit(
                    Etapa.PROPOSTA,
                    f"{rotulo(proposta.classe)} → {rotulo(proposta.acao)}",
                    proposta.explicacao.texto if proposta.explicacao else "",
                    agente,
                    proposta=proposta,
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
        return Resolucao(decisao, [], set(), rotulo(proposta.agente))

    async def _fala(
        self,
        ctx: TurnContext,
        depois: Estado,
        decisao: Decisao,
        modo: Modo,
        propostas: list[Proposta],
        emit: Callable[..., Awaitable[None]],
        *,
        redigir: bool,
    ) -> FalaTutor:
        if modo is Modo.LLM and propostas[0].fala is not None:
            violacoes = verificar(ctx.caso, depois, decisao.acao, propostas[0].fala)
            await emit(Etapa.GERACAO, "Fala do LLM direto", propostas[0].fala, Agente.LLM)
            await emit(
                Etapa.GUARDRAIL, "aprovada" if not violacoes else "reprovada (não aplicada)", "; ".join(violacoes)
            )
            return FalaTutor(
                texto=propostas[0].fala,
                origem="llm",
                guardrail=Guardrail(aprovado=not violacoes, tentativas=1, violacoes=violacoes),
            )
        if modo in {Modo.REGRAS, Modo.BAYES} or not redigir:
            texto = fala_fixa(ctx.caso, depois, decisao.acao)
            await emit(Etapa.GERACAO, "Texto fixo", texto)
            return FalaTutor(
                texto=texto, origem="template", guardrail=Guardrail(aprovado=True, tentativas=0, violacoes=[])
            )
        fala, passos = await self._renderer.redigir(ctx, depois, decisao, _contas_erradas(ctx, propostas))
        for etapa, titulo, detalhe in passos:
            await emit(Etapa(etapa), titulo, detalhe)
        return fala
