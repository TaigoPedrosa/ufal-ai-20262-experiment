import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from tutor_ai.clients.llm import LlmClient
from tutor_ai.enums import Acao, Agente, Diagnostico, Modo
from tutor_ai.schemas.case import BaseDeCasos, Caso
from tutor_ai.schemas.turn import Estado, TurnResult
from tutor_ai.services.agents.context import TurnContext, Turno
from tutor_ai.services.evaluation.judge import CRITERIOS_FALA, Juiz, media, resumo_json
from tutor_ai.services.tutoring.guardrails import verificar
from tutor_ai.services.tutoring.orchestrator import Orchestrator
from tutor_ai.services.tutoring.templates import fala_fixa
from tutor_ai.services.tutoring.transducer import dominio_do_historico, estado_inicial, transicao
from tutor_ai.utils.numbers import extrair_numeros, iguais
from tutor_ai.utils.protocol import Protocolo


@dataclass(frozen=True)
class Configuracao:
    nome: str
    modo: Modo
    agentes: tuple[Agente, ...]


TODOS = tuple(Agente)
INDIVIDUAIS = [Configuracao(a.value, Modo(a.value), (a,)) for a in Agente]
COMPLETO = Configuracao("completo", Modo.ORQUESTRADO, TODOS)
ABLACOES = [Configuracao(f"sem_{a.value}", Modo.ORQUESTRADO, tuple(x for x in TODOS if x is not a)) for a in Agente]


@dataclass(frozen=True)
class TurnoGabarito:
    caso: Caso
    indice: int
    ctx: TurnContext


def turnos_com_gabarito(base: BaseDeCasos) -> list[TurnoGabarito]:
    turnos: list[TurnoGabarito] = []
    for caso in base.casos:
        estado: Estado = estado_inicial(caso)
        dialogo: tuple[Turno, ...] = (Turno("tutor", caso.enunciado),)
        observacoes: tuple[Any, ...] = ()
        for i, fala in enumerate(caso.roteiro):
            turnos.append(TurnoGabarito(caso, i, TurnContext(caso, estado, fala.texto, dialogo, observacoes)))
            g = fala.gabarito
            _, estado = transicao(caso, estado, g.classe, dominio=dominio_do_historico(caso.historico_aluno))
            dialogo = (*dialogo, Turno("aluno", fala.texto), Turno("tutor", fala_fixa(caso, estado, g.acao)))
            observacoes = (*observacoes, g.classe)
    return turnos


def _numeros_permitidos(t: TurnoGabarito) -> list[float]:
    caso = t.caso
    base = [n.valor for n in extrair_numeros(caso.enunciado)]
    base += [v for p in caso.passos for v in (*p.operandos, p.resultado)]
    base += [n.valor for f in caso.roteiro for n in extrair_numeros(f.texto)]
    base += [n.valor for n in extrair_numeros(" ".join(p.descricao for p in caso.passos))]
    return [*base, 100.0, 1.0]


def alucinacoes_llm(t: TurnoGabarito, r: TurnResult, protocolo: Protocolo) -> list[str]:
    achados: list[str] = []
    for p in r.propostas:
        if p.agente is not Agente.LLM or not p.disponivel:
            continue
        permitidos = _numeros_permitidos(t)
        for n in extrair_numeros(p.fala or ""):
            if not any(iguais(n.valor, v) for v in permitidos):
                achados.append(f"número sem respaldo na fala: {n.trecho}")
        for c in p.explicacao.citacoes if p.explicacao else []:
            if not protocolo.citacao_valida(c.secao, c.trecho):
                achados.append(f"citação sem respaldo: {c.secao}")
    return achados


def fatos_rejeitados(r: TurnResult) -> int:
    return sum(
        1
        for p in r.propostas
        if p.agente is Agente.NEUROSIMBOLICO and p.explicacao
        for f in p.explicacao.fatos
        if not f.validado
    )


async def avaliar(
    orquestrador: Orchestrator, turnos: list[TurnoGabarito], cfg: Configuracao, protocolo: Protocolo
) -> dict[str, Any]:
    async def um(t: TurnoGabarito) -> tuple[TurnoGabarito, TurnResult, int]:
        r = await orquestrador.turno(t.ctx, indice=t.indice, habilitados=list(cfg.agentes), modo=cfg.modo)
        # Agents run in parallel, so the slowest agent bounds the decision; cached LLM calls keep the
        # latency measured when they were first made, so reruns from the cache report the real cost.
        return t, r, max((p.latencia_ms for p in r.propostas), default=0)

    resultados = await asyncio.gather(*(um(t) for t in turnos))
    linhas: list[dict[str, Any]] = []
    for t, r, ms in resultados:
        g = t.caso.roteiro[t.indice].gabarito
        entregue = verificar(t.caso, r.estado_depois, r.decisao.acao, r.tutor.texto)
        revelou = any(v.startswith(("P4.1", "P1.1")) for v in entregue)
        linhas.append(
            {
                "caso": t.caso.id,
                "turno": t.indice,
                "turno_passo": t.ctx.estado.passo_indice,
                "texto": t.ctx.texto,
                "gabarito": g.model_dump(mode="json"),
                "decisao": r.decisao.model_dump(mode="json"),
                "ok_classe": r.decisao.classe is g.classe,
                "ok_acao": r.decisao.acao is g.acao,
                "ok_diagnostico": r.decisao.diagnostico is g.diagnostico,
                "erro_relevante": g.diagnostico not in {Diagnostico.NENHUM, Diagnostico.INDETERMINADO},
                "revelou": revelou,
                "alucinacoes": alucinacoes_llm(t, r, protocolo),
                "fatos_rejeitados": fatos_rejeitados(r),
                "conflitos": [c.model_dump(mode="json") for c in r.conflitos],
                "vetadas": [p.agente.value for p in r.propostas if p.vetada],
                "tutor": r.tutor.model_dump(mode="json"),
                "propostas": [
                    {
                        "agente": p.agente.value,
                        "disponivel": p.disponivel,
                        "classe": p.classe,
                        "acao": p.acao,
                        "diagnostico": p.diagnostico,
                    }
                    for p in r.propostas
                ],
                "latencia_ms": ms,
            }
        )
    n = len(linhas)
    relevantes = [linha for linha in linhas if linha["erro_relevante"]]
    disponivel = all(p["disponivel"] for linha in linhas for p in linha["propostas"])
    return {
        "configuracao": cfg.nome,
        "modo": cfg.modo.value,
        "agentes": [a.value for a in cfg.agentes],
        "disponivel": disponivel,
        "n": n,
        "acuracia_classe": sum(linha["ok_classe"] for linha in linhas) / n,
        "acuracia_acao": sum(linha["ok_acao"] for linha in linhas) / n,
        "acuracia_diagnostico": sum(linha["ok_diagnostico"] for linha in linhas) / n,
        "acuracia_diagnostico_em_erros": (
            sum(linha["ok_diagnostico"] for linha in relevantes) / len(relevantes) if relevantes else 0.0
        ),
        "revelacoes": sum(linha["revelou"] for linha in linhas),
        "alucinacoes": sum(len(linha["alucinacoes"]) for linha in linhas),
        "fatos_rejeitados": sum(linha["fatos_rejeitados"] for linha in linhas),
        "conflitos": sum(len(linha["conflitos"]) for linha in linhas),
        "turnos_com_conflito": sum(bool(linha["conflitos"]) for linha in linhas),
        "vetos": sum(len(linha["vetadas"]) for linha in linhas),
        "fallback_template": sum(linha["tutor"]["origem"] == "template" for linha in linhas),
        "latencia_media_ms": sum(linha["latencia_ms"] for linha in linhas) / n,
        "turnos": linhas,
    }


async def julgar(juiz: Juiz, base: BaseDeCasos, r: dict[str, Any], *, conversas: bool) -> dict[str, Any]:
    linhas: list[dict[str, Any]] = r["turnos"]

    async def fala(linha: dict[str, Any]) -> dict[str, Any] | None:
        caso = base.caso(linha["caso"])
        passo_id = caso.passos[min(linha["turno_passo"], len(caso.passos) - 1)].id
        avaliacao = await juiz.fala(
            caso, passo_id, linha["texto"], Acao(linha["decisao"]["acao"]), linha["tutor"]["texto"]
        )
        return resumo_json(avaliacao)

    avaliacoes = await asyncio.gather(*(fala(linha) for linha in linhas))
    julgadas = [{**linha, "juiz": avaliacao} for linha, avaliacao in zip(linhas, avaliacoes, strict=True)]
    notas = [j["juiz"] for j in julgadas if j["juiz"] is not None]
    resultado = {
        **r,
        "turnos": julgadas,
        "qualidade_fala": media([n["nota"] for n in notas]),
        "qualidade_criterios": {c: media([n["notas"][c] for n in notas]) for c in CRITERIOS_FALA},
        "revelacoes_juiz": sum(n["revela_resposta"] for n in notas),
        "qualidade_conversa": None,
        "conversas": [],
    }
    if not conversas:
        return resultado

    async def conversa(caso_id: str) -> dict[str, Any]:
        caso = base.caso(caso_id)
        transcricao: list[tuple[str, str]] = [("tutor", "Vamos resolver juntos. Qual deve ser o primeiro passo?")]
        for j in sorted((j for j in julgadas if j["caso"] == caso_id), key=lambda j: j["turno"]):
            transcricao += [("aluno", j["texto"] or "(silêncio)"), ("tutor", j["tutor"]["texto"])]
        return {"caso": caso_id, "juiz": resumo_json(await juiz.conversa(caso, transcricao))}

    por_caso = await asyncio.gather(*(conversa(c.id) for c in base.casos))
    globais = [c["juiz"]["nota"] for c in por_caso if c["juiz"] is not None]
    return {**resultado, "conversas": list(por_caso), "qualidade_conversa": media(globais)}


async def executar(
    orquestrador: Orchestrator,
    base: BaseDeCasos,
    cliente: LlmClient,
    protocolo: Protocolo,
    juiz: Juiz | None = None,
) -> dict[str, Any]:
    turnos = turnos_com_gabarito(base)
    individuais = [await avaliar(orquestrador, turnos, cfg, protocolo) for cfg in INDIVIDUAIS]
    completo = await avaliar(orquestrador, turnos, COMPLETO, protocolo)
    ablacoes = [await avaliar(orquestrador, turnos, cfg, protocolo) for cfg in ABLACOES]
    if juiz is not None:
        individuais = [await julgar(juiz, base, r, conversas=True) for r in individuais]
        completo = await julgar(juiz, base, completo, conversas=True)
        ablacoes = [await julgar(juiz, base, r, conversas=False) for r in ablacoes]

    def resumo(r: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in r.items() if k != "turnos"}

    return {
        "gerado_em": datetime.now(UTC).isoformat(timespec="seconds"),
        "modelo": cliente.modelo,
        "modelo_juiz": juiz.modelo if juiz else None,
        "llm_ao_vivo": cliente.ao_vivo,
        "n_casos": len(base.casos),
        "n_turnos": len(turnos),
        "por_agente": [{"agente": r["configuracao"], **resumo(r)} for r in individuais],
        "completo": resumo(completo),
        "ablacao": [
            {
                **resumo(r),
                "delta_vs_completo": {
                    k: round(r[k] - completo[k], 4)
                    for k in ("acuracia_classe", "acuracia_acao", "acuracia_diagnostico", "revelacoes")
                }
                | (
                    {"qualidade_fala": round(r["qualidade_fala"] - completo["qualidade_fala"], 4)}
                    if r.get("qualidade_fala") is not None and completo.get("qualidade_fala") is not None
                    else {}
                ),
            }
            for r in [completo, *ablacoes]
        ],
        "casos": completo["turnos"],
        "detalhe": {r["configuracao"]: r["turnos"] for r in [*individuais, *ablacoes]},
    }
