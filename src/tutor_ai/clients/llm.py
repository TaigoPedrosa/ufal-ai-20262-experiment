import asyncio
import hashlib
import json
import time
from pathlib import Path
from typing import Any

import structlog
from openai import AsyncOpenAI

from tutor_ai.config.settings import Settings

log = structlog.get_logger()


class LlmIndisponivelError(RuntimeError):
    pass


class LlmResposta:
    def __init__(self, dados: dict[str, Any], latencia_ms: int, do_cache: bool) -> None:
        self.dados = dados
        self.latencia_ms = latencia_ms
        self.do_cache = do_cache


class LlmClient:
    def __init__(self, settings: Settings) -> None:
        self._modelo = settings.openai_model
        self._raciocinio = settings.tutor_raciocinio
        self._cache = settings.tutor_resultados / "cache" / "llm"
        self._cache.mkdir(parents=True, exist_ok=True)
        self._cliente = (
            AsyncOpenAI(
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url or None,
                timeout=settings.tutor_timeout_s,
            )
            if settings.openai_api_key
            else None
        )
        self._limite = asyncio.Semaphore(8)
        self._replay_latencia = settings.tutor_replay_latencia

    @property
    def modelo(self) -> str:
        return self._modelo

    @property
    def ao_vivo(self) -> bool:
        return self._cliente is not None

    @property
    def disponivel(self) -> bool:
        return self.ao_vivo or any(self._cache.glob("*.json"))

    def _arquivo(self, nome: str, instrucoes: str, entrada: str, esquema: dict[str, Any]) -> Path:
        chave = json.dumps([self._modelo, nome, instrucoes, entrada, esquema], ensure_ascii=False, sort_keys=True)
        return self._cache / f"{nome}-{hashlib.sha256(chave.encode()).hexdigest()[:24]}.json"

    async def json(self, nome: str, instrucoes: str, entrada: str, esquema: dict[str, Any]) -> LlmResposta:
        arquivo = self._arquivo(nome, instrucoes, entrada, esquema)
        if arquivo.exists():
            salvo = json.loads(arquivo.read_text())
            if self._replay_latencia:
                await asyncio.sleep(salvo["latencia_ms"] / 1000)
            return LlmResposta(salvo["saida"], salvo["latencia_ms"], do_cache=True)
        if self._cliente is None:
            raise LlmIndisponivelError("sem OPENAI_API_KEY e sem resposta em cache")
        inicio = time.perf_counter()
        extras: dict[str, Any] = {"reasoning": {"effort": self._raciocinio}} if self._raciocinio else {}
        async with self._limite:
            resposta = await self._cliente.responses.create(
                model=self._modelo,
                instructions=instrucoes,
                input=entrada,
                text={"format": {"type": "json_schema", "name": nome, "schema": esquema, "strict": True}},
                **extras,
            )
        latencia = int((time.perf_counter() - inicio) * 1000)
        saida = json.loads(resposta.output_text)
        arquivo.write_text(
            json.dumps(
                {"modelo": self._modelo, "nome": nome, "entrada": entrada, "saida": saida, "latencia_ms": latencia},
                ensure_ascii=False,
                indent=1,
            )
        )
        log.info("llm_chamada", nome=nome, latencia_ms=latencia)
        return LlmResposta(saida, latencia, do_cache=False)
