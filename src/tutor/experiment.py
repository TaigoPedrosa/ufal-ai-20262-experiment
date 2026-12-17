import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

import structlog

from tutor.clients.llm import LlmClient
from tutor.config.factory import carregar_base, construir_orquestrador
from tutor.config.settings import Settings
from tutor.services.evaluation.judge import Juiz
from tutor.services.evaluation.latex import escrever
from tutor.services.evaluation.runner import executar
from tutor.services.evaluation.simulacao import executar_simulacao
from tutor.utils.protocol import Protocolo

log = structlog.get_logger()


def main() -> None:
    parser = argparse.ArgumentParser(description="Roda a base de casos em todas as configurações de agentes.")
    parser.add_argument("--tabelas", type=Path, help="pasta onde gravar as tabelas LaTeX")
    parser.add_argument("--sem-juiz", action="store_true", help="não avalia as falas com o LLM juiz")
    parser.add_argument("--simulacao", action="store_true", help="roda também as conversas com o aluno simulado")
    args = parser.parse_args()
    settings = Settings()
    cliente = LlmClient(settings)
    juiz = None if args.sem_juiz else Juiz(LlmClient(settings, settings.openai_judge_model))
    base = carregar_base(settings)
    protocolo = Protocolo.of(settings.tutor_dados / "protocolo_tutoria.md")
    orquestrador = construir_orquestrador(settings, cliente)

    async def tudo() -> dict[str, Any]:
        resultado = await executar(orquestrador, base, cliente, protocolo, juiz)
        if args.simulacao:
            resultado["simulacao"] = await executar_simulacao(orquestrador, base, cliente, juiz)
        return resultado

    resultado = asyncio.run(tudo())
    for r in resultado.get("simulacao", {}).get("por_modo", []):
        log.info("simulacao", **r)
    saida = settings.tutor_resultados / "resultado.json"
    saida.write_text(json.dumps(resultado, ensure_ascii=False, indent=1, default=str))
    if args.tabelas:
        escrever(args.tabelas, resultado, base)
    for r in [*resultado["por_agente"], resultado["completo"]]:
        log.info(
            "configuracao",
            nome=r["configuracao"],
            classe=round(r["acuracia_classe"], 3),
            acao=round(r["acuracia_acao"], 3),
            diagnostico=round(r["acuracia_diagnostico"], 3),
            revelacoes=r["revelacoes"],
            alucinacoes=r["alucinacoes"],
            conflitos=r["turnos_com_conflito"],
            qualidade_fala=r.get("qualidade_fala"),
            qualidade_conversa=r.get("qualidade_conversa"),
        )
    log.info("salvo", arquivo=str(saida))
