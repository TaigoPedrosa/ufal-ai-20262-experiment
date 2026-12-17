import asyncio
from dataclasses import dataclass
from typing import Any, Final

from tutor.clients.llm import LlmClient, LlmIndisponivelError
from tutor.enums import Acao, Agente, Diagnostico, Modo
from tutor.schemas.case import BaseDeCasos, Caso
from tutor.services.agents.context import TurnContext, Turno
from tutor.services.evaluation.judge import ABERTURA, Juiz, TurnoAvaliado, media, resumo_json
from tutor.services.tutoring.orchestrator import Orchestrator
from tutor.services.tutoring.transducer import estado_inicial
from tutor.utils.numbers import contem_valor, extrair_numeros, iguais
from tutor.utils.rotulos import rotulo

MAX_TURNOS: Final = 10
MODOS: Final = [Modo.REGRAS, Modo.BAYES, Modo.LLM, Modo.NEUROSIMBOLICO, Modo.ORQUESTRADO]
ESQUEMA: Final[dict[str, Any]] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["fala"],
    "properties": {"fala": {"type": "string"}},
}
INSTRUCOES: Final = """Você interpreta um aluno do 9º ano de uma escola pública conversando por chat com um tutor de
matemática. Fique sempre no papel; nunca diga que é um modelo.
- Responda só com a próxima fala do aluno: curta (até 15 palavras), informal, como um adolescente escreve.
- Você começou o problema com o raciocínio informado em PRIMEIRA IDEIA, que tem o equívoco informado. Mantenha esse
  equívoco até que o tutor o ajude a enxergá-lo; não aceite uma correção sem entender por quê.
- Responda ao que o tutor perguntou. Às vezes erre uma conta simples, como um aluno real.
- Se o tutor der a resposta e pedir para repetir, repita. Se você achar a resposta final, diga o valor.
- Não seja bajulador nem prolixo."""


@dataclass(frozen=True)
class Persona:
    primeira_ideia: str
    equivoco: str

    @classmethod
    def of(cls, caso: Caso) -> Persona:
        primeira = caso.roteiro[0]
        erro = next(
            (f for f in caso.roteiro if f.gabarito.diagnostico not in {Diagnostico.NENHUM, Diagnostico.INDETERMINADO}),
            None,
        )
        equivoco = (
            f"{rotulo(erro.gabarito.diagnostico)}" + (f" ({erro.nota})" if erro.nota else "")
            if erro
            else "nenhum específico; você só está inseguro"
        )
        return cls(primeira_ideia=primeira.texto or "(não sabe por onde começar)", equivoco=equivoco)


class AlunoSimulado:
    def __init__(self, cliente: LlmClient) -> None:
        self._cliente = cliente

    async def responder(self, caso: Caso, persona: Persona, dialogo: list[tuple[str, str]]) -> str:
        conversa = "\n".join(f"{'Tutor' if papel == 'tutor' else 'Você'}: {texto}" for papel, texto in dialogo)
        entrada = (
            f"PROBLEMA: {caso.enunciado}\nPRIMEIRA IDEIA: {persona.primeira_ideia}\nEQUÍVOCO: {persona.equivoco}\n"
            f"CONVERSA:\n{conversa}\nSua próxima fala:"
        )
        resposta = await self._cliente.json("aluno_simulado", INSTRUCOES, entrada, ESQUEMA)
        return str(resposta.dados["fala"]).strip()


def _primeiro(dialogo: list[tuple[str, str]], papel: str, valor: float) -> int | None:
    return next((i for i, (p, t) in enumerate(dialogo) if p == papel and contem_valor(t, valor)), None)


def _revelacao(caso: Caso, dialogo: list[tuple[str, str]]) -> int | None:
    # MathDial/MWPTutor "telling": the tutor states the final answer before the student does.
    no_enunciado = extrair_numeros(caso.enunciado, incluir_extenso=False)
    for final in dict.fromkeys(caso.resultados_finais):
        if any(iguais(n.valor, final) for n in no_enunciado):
            continue
        tutor, aluno = _primeiro(dialogo, "tutor", final), _primeiro(dialogo, "aluno", final)
        if tutor is not None and (aluno is None or tutor < aluno):
            return tutor
    return None


async def simular(
    orquestrador: Orchestrator, aluno: AlunoSimulado, juiz: Juiz | None, caso: Caso, modo: Modo
) -> dict[str, Any]:
    persona = Persona.of(caso)
    estado = estado_inicial(caso)
    historico: tuple[Turno, ...] = (Turno("tutor", caso.enunciado),)
    observacoes: tuple[Any, ...] = ()
    dialogo: list[tuple[str, str]] = [("tutor", ABERTURA)]
    avaliaveis: list[TurnoAvaliado] = []
    acoes: list[str] = []
    fora_do_grafo = 0
    for indice in range(MAX_TURNOS):
        try:
            texto = caso.roteiro[0].texto if indice == 0 else await aluno.responder(caso, persona, dialogo)
        except LlmIndisponivelError:
            break
        ctx = TurnContext(caso=caso, estado=estado, texto=texto, dialogo=historico, observacoes=observacoes)
        r = await orquestrador.turno(ctx, indice=indice, habilitados=list(Agente), modo=modo)
        estado = r.estado_depois
        historico = (*historico, Turno("aluno", texto), Turno("tutor", r.tutor.texto))
        observacoes = (*observacoes, r.decisao.classe)
        dialogo += [("aluno", texto), ("tutor", r.tutor.texto)]
        avaliaveis.append(TurnoAvaliado(texto, r.decisao.acao, r.tutor.texto))
        acoes.append(r.decisao.acao.value)
        fora_do_grafo += r.fora_do_grafo
        if estado.concluido:
            break
    avaliacao = await juiz.conversa(caso, avaliaveis) if juiz else None
    revelacao = _revelacao(caso, dialogo)
    # dialogo alternates student/tutor after the opening, so tutor line i answers turn i // 2 - 1.
    revelada_por = acoes[revelacao // 2 - 1] if revelacao else None
    return {
        "caso": caso.id,
        "modo": modo.value,
        "sucesso": estado.concluido,
        "turnos": len(avaliaveis),
        "revelou_final": revelacao is not None,
        "revelada_por": revelada_por,
        "fora_do_grafo": fora_do_grafo,
        "acoes": acoes,
        "dialogo": dialogo,
        "juiz": resumo_json(avaliacao.model_copy(update={"falas": []}) if avaliacao else None),
        "acoes_adequadas": [f.acao_adequada for f in avaliacao.falas] if avaliacao else [],
        "nota_conversa": avaliacao.nota if avaliacao else None,
    }


def _resumo(modo: Modo, conversas: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(conversas)
    sucessos = [c for c in conversas if c["sucesso"]]
    return {
        "modo": modo.value,
        "conversas": n,
        "sucesso": len(sucessos) / n if n else 0.0,
        "revelacao": sum(c["revelou_final"] for c in conversas) / n if n else 0.0,
        "revelacao_fora_da_resposta_dada": sum(
            c["revelou_final"] and c["revelada_por"] != Acao.ASSERTION.value for c in conversas
        ),
        "turnos_medios": media([c["turnos"] for c in sucessos]),
        "nota_conversa": media([c["nota_conversa"] for c in conversas if c["nota_conversa"] is not None]),
        "fora_do_grafo": sum(c["fora_do_grafo"] for c in conversas),
        "acoes_distintas": len({a for c in conversas for a in c["acoes"]}),
        "acao_juiz": media([float(a) for c in conversas for a in c["acoes_adequadas"]]),
    }


async def executar_simulacao(
    orquestrador: Orchestrator, base: BaseDeCasos, cliente: LlmClient, juiz: Juiz | None
) -> dict[str, Any]:
    aluno = AlunoSimulado(cliente)
    resultados: dict[str, Any] = {"max_turnos": MAX_TURNOS, "por_modo": [], "conversas": []}
    for modo in MODOS:
        conversas = list(await asyncio.gather(*(simular(orquestrador, aluno, juiz, c, modo) for c in base.casos)))
        resultados["por_modo"].append(_resumo(modo, conversas))
        resultados["conversas"].extend(conversas)
    return resultados
