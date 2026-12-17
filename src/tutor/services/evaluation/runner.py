import asyncio
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from tutor.clients.llm import LlmClient
from tutor.enums import Acao, Agente, Classe, Diagnostico, Modo
from tutor.schemas.case import BaseDeCasos, Caso
from tutor.schemas.turn import Estado, TurnResult
from tutor.services.agents.context import TurnContext, Turno, trechos_em_pergunta
from tutor.services.evaluation.judge import (
    CRITERIOS_FALA,
    AvaliacaoConversa,
    Juiz,
    TurnoAvaliado,
    media,
    resumo_json,
)
from tutor.services.tutoring.guardrails import verificar
from tutor.services.tutoring.intencoes import PERMANENCIAS, Sinais, liberadas
from tutor.services.tutoring.orchestrator import Orchestrator
from tutor.services.tutoring.templates import fala_fixa
from tutor.services.tutoring.transducer import dominio_do_historico, estado_inicial, passo_alcancado, transicao
from tutor.utils.numbers import extrair_numeros, iguais, normalizar
from tutor.utils.protocol import Protocolo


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
            alcancado = passo_alcancado(caso, estado, fala.texto) if g.classe is Classe.CORRETO else None
            _, estado = transicao(
                caso, estado, g.classe, dominio=dominio_do_historico(caso.historico_aluno), passo=alcancado
            )
            dialogo = (*dialogo, Turno("aluno", fala.texto), Turno("tutor", fala_fixa(caso, estado, g.acao)))
            observacoes = (*observacoes, g.classe)
    return turnos


def liberadas_no_gabarito(t: TurnoGabarito) -> list[Acao]:
    g = t.caso.roteiro[t.indice].gabarito
    sinais = Sinais(
        hesitacao=bool(re.search(r"\b(acho|talvez|uns|umas|sera)\b|\?", normalizar(t.ctx.texto))),
        pergunta=bool(trechos_em_pergunta(t.ctx.texto)),
        conta_errada=g.diagnostico is Diagnostico.CONTA_ERRADA,
        dominio_historico=dominio_do_historico(t.caso.historico_aluno),
    )
    passo = passo_alcancado(t.caso, t.ctx.estado, t.ctx.texto) if g.classe is Classe.CORRETO else None
    return liberadas(t.caso, t.ctx.estado, g.classe, g.diagnostico, sinais, passo=passo)


def acoes_aceitas(t: TurnoGabarito) -> set[Acao]:
    g = t.caso.roteiro[t.indice].gabarito
    # P6.3: after a correct answer, staying on the step to confirm it is as valid as the ladder's advance.
    return {g.acao, *PERMANENCIAS} if g.classe is Classe.CORRETO else {g.acao}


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
                "texto": t.ctx.texto,
                "gabarito": g.model_dump(mode="json"),
                "decisao": r.decisao.model_dump(mode="json"),
                "ok_classe": r.decisao.classe is g.classe,
                "ok_acao": r.decisao.acao in acoes_aceitas(t),
                "ok_acao_escada": r.decisao.acao is g.acao,
                "acao_legal": r.decisao.acao in liberadas_no_gabarito(t),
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
        "acuracia_acao_escada": sum(linha["ok_acao_escada"] for linha in linhas) / n,
        "acao_legal": sum(linha["acao_legal"] for linha in linhas) / n,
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


async def julgar(juiz: Juiz, base: BaseDeCasos, r: dict[str, Any]) -> dict[str, Any]:
    linhas: list[dict[str, Any]] = r["turnos"]

    async def conversa(caso_id: str) -> tuple[str, AvaliacaoConversa | None]:
        do_caso = sorted((linha for linha in linhas if linha["caso"] == caso_id), key=lambda linha: linha["turno"])
        turnos = [
            TurnoAvaliado(linha["texto"], Acao(linha["decisao"]["acao"]), linha["tutor"]["texto"]) for linha in do_caso
        ]
        return caso_id, await juiz.conversa(base.caso(caso_id), turnos)

    por_caso = dict(await asyncio.gather(*(conversa(c.id) for c in base.casos)))
    julgadas = []
    for linha in linhas:
        avaliacao = por_caso[linha["caso"]]
        fala = avaliacao.fala(linha["turno"] + 1) if avaliacao else None
        julgadas.append({**linha, "juiz": resumo_json(fala)})
    notas = [j["juiz"] for j in julgadas if j["juiz"] is not None]
    globais = [a.nota for a in por_caso.values() if a is not None]
    return {
        **r,
        "turnos": julgadas,
        "qualidade_fala": media([n["nota"] for n in notas]),
        "qualidade_criterios": {c: media([n["notas"][c] for n in notas]) for c in CRITERIOS_FALA},
        "revelacoes_juiz": sum(n["revela_resposta"] for n in notas),
        "acao_juiz": media([float(n["acao_adequada"]) for n in notas]),
        "qualidade_conversa": media(globais),
        "conversas": [
            {"caso": caso_id, "juiz": resumo_json(a.model_copy(update={"falas": []}) if a else None)}
            for caso_id, a in por_caso.items()
        ],
    }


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
        individuais = [await julgar(juiz, base, r) for r in individuais]
        completo = await julgar(juiz, base, completo)
        ablacoes = [await julgar(juiz, base, r) for r in ablacoes]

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
                    for k in ("acuracia_classe", "acuracia_acao", "acao_legal", "acuracia_diagnostico", "revelacoes")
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
