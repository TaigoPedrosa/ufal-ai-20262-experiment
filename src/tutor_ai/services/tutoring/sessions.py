import uuid
from dataclasses import dataclass, replace

from tutor_ai.enums import Agente, Classe, Modo
from tutor_ai.schemas.case import BaseDeCasos, Caso
from tutor_ai.schemas.turn import Estado, Evento, FalaTutor, SessionCreate, SessionCreated, TurnResult
from tutor_ai.services.agents.context import TurnContext, Turno
from tutor_ai.services.tutoring.orchestrator import Emissor, Orchestrator
from tutor_ai.services.tutoring.transducer import estado_inicial


class SessaoNaoEncontradaError(KeyError):
    pass


@dataclass(frozen=True)
class Sessao:
    id: str
    caso: Caso
    estado: Estado
    agentes: tuple[Agente, ...]
    modo: Modo
    dialogo: tuple[Turno, ...]
    observacoes: tuple[Classe, ...]
    turnos: int


class SessionStore:
    def __init__(self) -> None:
        self._sessoes: dict[str, Sessao] = {}

    def salvar(self, sessao: Sessao) -> None:
        self._sessoes[sessao.id] = sessao

    def obter(self, sessao_id: str) -> Sessao:
        try:
            return self._sessoes[sessao_id]
        except KeyError:
            raise SessaoNaoEncontradaError(sessao_id) from None


async def _nada(_: Evento) -> None:
    return None


class TutoringService:
    def __init__(self, base: BaseDeCasos, orquestrador: Orchestrator, sessoes: SessionStore) -> None:
        self._base = base
        self._orquestrador = orquestrador
        self._sessoes = sessoes

    def iniciar(self, pedido: SessionCreate) -> SessionCreated:
        caso = self._base.caso(pedido.case_id)
        estado = estado_inicial(caso)
        abertura = "Vamos resolver juntos. Qual deve ser o primeiro passo?"
        sessao = Sessao(
            id=uuid.uuid4().hex,
            caso=caso,
            estado=estado,
            agentes=tuple(pedido.agentes),
            modo=pedido.modo,
            # Same opening history as the experiment runner, so scripted demo lines hit the recorded LLM cache.
            dialogo=(Turno("tutor", caso.enunciado),),
            observacoes=(),
            turnos=0,
        )
        self._sessoes.salvar(sessao)
        return SessionCreated(session_id=sessao.id, estado=estado, tutor=FalaTutor(texto=abertura, origem="template"))

    async def responder(self, sessao_id: str, texto: str, emitir: Emissor = _nada) -> TurnResult:
        sessao = self._sessoes.obter(sessao_id)
        ctx = TurnContext(
            caso=sessao.caso, estado=sessao.estado, texto=texto, dialogo=sessao.dialogo, observacoes=sessao.observacoes
        )
        resultado = await self._orquestrador.turno(
            ctx, indice=sessao.turnos, habilitados=list(sessao.agentes), modo=sessao.modo, emitir=emitir
        )
        self._sessoes.salvar(
            replace(
                sessao,
                estado=resultado.estado_depois,
                dialogo=(*sessao.dialogo, Turno("aluno", texto), Turno("tutor", resultado.tutor.texto)),
                observacoes=(*sessao.observacoes, resultado.decisao.classe),
                turnos=sessao.turnos + 1,
            )
        )
        return resultado
