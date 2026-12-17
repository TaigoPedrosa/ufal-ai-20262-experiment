import json
from typing import Any, Final

from tutor.clients.llm import LlmClient, LlmIndisponivelError
from tutor.enums import Acao, Agente, Classe, Diagnostico
from tutor.schemas.turn import Citacao, Explicacao, Proposta
from tutor.services.agents.context import TurnContext
from tutor.utils.numbers import formatar
from tutor.utils.protocol import Protocolo

ESQUEMA: Final[dict[str, Any]] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["classe", "acao", "diagnostico", "confianca", "fala", "justificativa", "citacoes"],
    "properties": {
        "classe": {"type": "string", "enum": [c.value for c in Classe]},
        "acao": {"type": "string", "enum": [a.value for a in Acao]},
        "diagnostico": {"type": "string", "enum": [d.value for d in Diagnostico]},
        "confianca": {"type": "number"},
        "fala": {"type": "string"},
        "justificativa": {"type": "string"},
        "citacoes": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["secao", "trecho"],
                "properties": {"secao": {"type": "string"}, "trecho": {"type": "string"}},
            },
        },
    },
}

INSTRUCOES: Final = """Você é um tutor socrático de matemática do 9º ano, em português do Brasil.
Siga estritamente o protocolo abaixo. Para a fala do aluno, decida:
- classe da fala (P3), ação seguinte do tutor (P2) e diagnóstico de equívoco (P5; use "nenhum" quando a fala está \
correta e "indeterminado" quando não há valor para diagnosticar);
- confianca entre 0 e 1;
- fala: o que o tutor diz ao aluno agora, de 1 a 3 frases, respeitando os guardrails (P4): fale com o aluno por \
"você", parta do que ele disse (reconheça o raciocínio, aponte o erro com uma pergunta, responda se ele perguntou \
algo) e não diga o resultado do passo em curso, salvo na assertion;
- justificativa: por que, com base no protocolo, em uma ou duas frases;
- citacoes: as seções do protocolo usadas (com o número completo, como P3.2), com o trecho literal de cada uma.

PROTOCOLO
{protocolo}"""


def montar_entrada(ctx: TurnContext) -> str:
    dialogo = "\n".join(f"{t.papel}: {t.texto}" for t in ctx.dialogo[-4:]) or "(início)"
    feitos = ", ".join(ctx.estado.feitos) or "nenhum"
    abertos = ", ".join(f"{p.id} (resultado {formatar(p.resultado)})" for p in ctx.candidatos)
    return (
        f"PROBLEMA: {ctx.caso.enunciado}\n"
        f"{ctx.caso.descricao_solucao()}\n"
        f"ESTADO: caminho {ctx.estado.caminho_id}, passo {ctx.estado.passo_id}, degrau {ctx.estado.degrau}; "
        f"passos feitos: {feitos}; próximos passos aceitos (P2.8): {abertos}\n"
        f"HISTÓRICO DO ALUNO (1 = acerto): {json.dumps(ctx.caso.historico_aluno)}\n"
        f"DIÁLOGO RECENTE:\n{dialogo}\n"
        f"FALA DO ALUNO: {ctx.texto!r}"
    )


class LlmAgent:
    agente = Agente.LLM

    def __init__(self, cliente: LlmClient, protocolo: Protocolo) -> None:
        self._cliente = cliente
        self._protocolo = protocolo

    async def propor(self, ctx: TurnContext) -> Proposta:
        try:
            resposta = await self._cliente.json(
                "agente_llm", INSTRUCOES.format(protocolo=self._protocolo.texto), montar_entrada(ctx), ESQUEMA
            )
        except LlmIndisponivelError as erro:
            return Proposta.indisponivel(self.agente, str(erro))
        dados = resposta.dados
        citacoes = [Citacao(secao=c["secao"], trecho=c["trecho"]) for c in dados["citacoes"]]
        invalidas = [c.secao for c in citacoes if not self._protocolo.citacao_valida(c.secao, c.trecho)]
        aviso = f" Citações sem respaldo no protocolo: {', '.join(invalidas)}." if invalidas else ""
        return Proposta(
            agente=self.agente,
            disponivel=True,
            classe=Classe(dados["classe"]),
            acao=Acao(dados["acao"]),
            diagnostico=Diagnostico(dados["diagnostico"]),
            confianca=max(0.0, min(1.0, float(dados["confianca"]))),
            latencia_ms=resposta.latencia_ms,
            fala=dados["fala"],
            explicacao=Explicacao(tipo="protocolo", texto=dados["justificativa"] + aviso, citacoes=citacoes),
        )
