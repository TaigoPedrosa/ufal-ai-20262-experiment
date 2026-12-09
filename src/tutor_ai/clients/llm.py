import asyncio
import hashlib
import json
import time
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
    def __init__(self, settings: Settings, modelo: str | None = None) -> None:
        self._modelo = modelo or settings.openai_model
        self._raciocinio = settings.tutor_raciocinio
        do_experimento = settings.tutor_resultados / "cache" / "llm"
        self._cache = settings.tutor_cache_llm or do_experimento
        self._cache.mkdir(parents=True, exist_ok=True)
        # A separate write cache (the demo's) still replays every reply the experiment recorded.
        self._leitura = list(dict.fromkeys([self._cache, do_experimento]))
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
        return self.ao_vivo or any(any(d.glob("*.json")) for d in self._leitura)

    def _nome_arquivo(self, nome: str, instrucoes: str, entrada: str, esquema: dict[str, Any]) -> str:
        chave = json.dumps([self._modelo, nome, instrucoes, entrada, esquema], ensure_ascii=False, sort_keys=True)
        return f"{nome}-{hashlib.sha256(chave.encode()).hexdigest()[:24]}.json"

    async def json(self, nome: str, instrucoes: str, entrada: str, esquema: dict[str, Any]) -> LlmResposta:
        nome_arquivo = self._nome_arquivo(nome, instrucoes, entrada, esquema)
        arquivo = self._cache / nome_arquivo
        salvo_em = next((d / nome_arquivo for d in self._leitura if (d / nome_arquivo).exists()), None)
        if salvo_em is not None:
            salvo = json.loads(salvo_em.read_text())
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
