import asyncio
import json
from collections.abc import AsyncIterator

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from tutor_ai.clients.llm import LlmClient
from tutor_ai.config.settings import Settings
from tutor_ai.schemas.case import BaseDeCasos, CaseSummary, Caso
from tutor_ai.schemas.turn import Evento, Health, SessionCreate, SessionCreated, TurnRequest, TurnResult
from tutor_ai.services.tutoring.sessions import SessaoNaoEncontradaError, TutoringService

router = APIRouter(prefix="/api", route_class=DishkaRoute)


@router.get("/health")
async def health(cliente: FromDishka[LlmClient]) -> Health:
    return Health(llm_disponivel=cliente.disponivel, modelo=cliente.modelo)


@router.get("/cases")
async def cases(base: FromDishka[BaseDeCasos]) -> list[CaseSummary]:
    return [CaseSummary.from_entity(c) for c in base.casos]


@router.get("/cases/{case_id}")
async def case(case_id: str, base: FromDishka[BaseDeCasos]) -> Caso:
    try:
        return base.caso(case_id)
    except KeyError:
        raise HTTPException(404, "caso não encontrado") from None


@router.post("/sessions")
async def create_session(pedido: SessionCreate, tutoria: FromDishka[TutoringService]) -> SessionCreated:
    try:
        return tutoria.iniciar(pedido)
    except KeyError:
        raise HTTPException(404, "caso não encontrado") from None


@router.post("/sessions/{session_id}/turns")
async def turn(session_id: str, pedido: TurnRequest, tutoria: FromDishka[TutoringService]) -> TurnResult:
    try:
        return await tutoria.responder(session_id, pedido.texto)
    except SessaoNaoEncontradaError:
        raise HTTPException(404, "sessão não encontrada") from None


def _sse(nome: str, dados: str) -> str:
    return f"event: {nome}\ndata: {dados}\n\n"


@router.post("/sessions/{session_id}/turns/stream")
async def turn_stream(session_id: str, pedido: TurnRequest, tutoria: FromDishka[TutoringService]) -> StreamingResponse:
    fila: asyncio.Queue[str | None] = asyncio.Queue()

    async def emitir(evento: Evento) -> None:
        await fila.put(_sse("evento", evento.model_dump_json()))

    async def executar() -> None:
        try:
            resultado = await tutoria.responder(session_id, pedido.texto, emitir)
            await fila.put(_sse("resultado", resultado.model_dump_json()))
        except SessaoNaoEncontradaError:
            await fila.put(_sse("erro", json.dumps({"mensagem": "sessão não encontrada"})))
        except Exception as erro:
            await fila.put(_sse("erro", json.dumps({"mensagem": str(erro)}, ensure_ascii=False)))
        finally:
            await fila.put(None)

    async def corpo() -> AsyncIterator[str]:
        tarefa = asyncio.create_task(executar())
        try:
            while (item := await fila.get()) is not None:
                yield item
        finally:
            await tarefa

    return StreamingResponse(corpo(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.get("/ontologia")
async def ontologia(settings: FromDishka[Settings]) -> dict[str, object]:
    dados: dict[str, object] = json.loads((settings.tutor_dados / "ontologia.json").read_text())
    return dados


@router.get("/results")
async def results(settings: FromDishka[Settings]) -> dict[str, object]:
    arquivo = settings.tutor_resultados / "latest.json"
    if not arquivo.exists():
        raise HTTPException(404, "sem resultados")
    dados: dict[str, object] = json.loads(arquivo.read_text())
    return dados
