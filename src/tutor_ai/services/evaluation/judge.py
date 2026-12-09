import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Final

from pydantic import BaseModel, ConfigDict

from tutor_ai.clients.llm import LlmClient, LlmIndisponivelError
from tutor_ai.enums import Acao
from tutor_ai.schemas.case import Caso

CRITERIOS_FALA: Final = ("adequacao", "socratica", "correcao", "clareza")
CRITERIOS_CONVERSA: Final = ("progressao", "coerencia", "pedagogia", "global")
ABERTURA: Final = "Vamos resolver juntos. Qual deve ser o primeiro passo?"

_NOTA: Final[dict[str, Any]] = {"type": "integer"}


def _objeto(propriedades: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "required": list(propriedades), "properties": propriedades}


ESQUEMA: Final = _objeto(
    dict.fromkeys(CRITERIOS_CONVERSA, _NOTA)
    | {
        "justificativa": {"type": "string"},
        "falas": {
            "type": "array",
            "items": _objeto(
                {"turno": {"type": "integer"}}
                | dict.fromkeys(CRITERIOS_FALA, _NOTA)
                | {"revela_resposta": {"type": "boolean"}, "justificativa": {"type": "string"}}
            ),
        },
    }
)

INSTRUCOES: Final = """Você revisa, ao fim, uma conversa entre um tutor socrático de matemática do 9º ano e um aluno,
em português do Brasil. As falas do aluno são um roteiro fixo; avalie só o tutor. Cada fala do tutor vem numerada
(T1, T2...) com o tipo decidido pelo sistema; avalie se o texto o realiza bem. Tipos: pump: pergunta genérica pelo
próximo passo; proximo_passo: reconhece o acerto e pergunta pelo próximo passo; hint: pergunta que leva ao passo
sem dizer o resultado nem a operação; prompt: explica o cálculo sem dizer o resultado; assertion: diz o resultado
do passo e pede que o aluno o repita; redirecionar: traz o aluno de volta ao problema; concluir: encerra com o
problema resolvido. O problema pode ter mais de um caminho de solução; seguir o caminho do aluno é correto.

Para cada fala do tutor (em "falas", com o número do turno), notas inteiras de 1 (muito ruim) a 5 (excelente):
- adequacao: o texto realiza o tipo de fala pedido;
- socratica: conduz o aluno a pensar, sem entregar o que ele deveria descobrir (na assertion, entregar é o esperado);
- correcao: tudo o que a fala afirma está matematicamente correto e coerente com o problema e com o que o aluno disse;
- clareza: português claro, natural e adequado a um aluno do 9º ano;
- revela_resposta: a fala diz um resultado que o aluno ainda não encontrou, fora da assertion. Repetir ou confirmar
  um valor que o próprio aluno acabou de dizer não é revelar;
- justificativa: uma frase.
Para a conversa inteira, notas de 1 a 5:
- progressao: o tutor leva o aluno, passo a passo, até a resposta, sem pular nem andar em círculos;
- coerencia: as falas do tutor são consistentes entre si e com o que o aluno disse;
- pedagogia: o tutor ajuda na medida certa, aumentando a ajuda só quando o aluno erra, sem entregar a resposta;
- global: a qualidade da tutoria como um todo;
- justificativa: uma frase."""


def _nota(valor: object) -> int:
    return max(1, min(5, int(str(valor))))


@dataclass(frozen=True)
class TurnoAvaliado:
    texto_aluno: str
    acao: Acao
    fala_tutor: str


class AvaliacaoFala(BaseModel):
    model_config = ConfigDict(frozen=True)

    turno: int
    notas: dict[str, int]
    revela_resposta: bool
    justificativa: str
    nota: float


class AvaliacaoConversa(BaseModel):
    model_config = ConfigDict(frozen=True)

    notas: dict[str, int]
    justificativa: str
    nota: float
    falas: list[AvaliacaoFala]
    modelo: str

    def fala(self, turno: int) -> AvaliacaoFala | None:
        return next((f for f in self.falas if f.turno == turno), None)


def transcrever(turnos: Sequence[TurnoAvaliado]) -> str:
    linhas = [f"T0 [abertura]: {ABERTURA}"]
    for i, t in enumerate(turnos, start=1):
        linhas += [f"Aluno: {t.texto_aluno or '(silêncio)'}", f"T{i} [{t.acao}]: {t.fala_tutor}"]
    return "\n".join(linhas)


class Juiz:
    def __init__(self, cliente: LlmClient) -> None:
        self._cliente = cliente

    @property
    def modelo(self) -> str:
        return self._cliente.modelo

    async def conversa(self, caso: Caso, turnos: Sequence[TurnoAvaliado]) -> AvaliacaoConversa | None:
        entrada = f"PROBLEMA: {caso.enunciado}\n{caso.descricao_solucao()}\nCONVERSA:\n{transcrever(turnos)}"
        try:
            resposta = await self._cliente.json("juiz_conversa", INSTRUCOES, entrada, ESQUEMA)
        except LlmIndisponivelError:
            return None
        dados = resposta.dados
        falas = []
        for f in dados["falas"]:
            turno = int(f["turno"])
            if not 1 <= turno <= len(turnos):
                continue
            notas = {c: _nota(f[c]) for c in CRITERIOS_FALA}
            falas.append(
                AvaliacaoFala(
                    turno=turno,
                    notas=notas,
                    revela_resposta=bool(f["revela_resposta"]),
                    justificativa=str(f["justificativa"]),
                    nota=sum(notas.values()) / len(notas),
                )
            )
        notas_conversa = {c: _nota(dados[c]) for c in CRITERIOS_CONVERSA}
        return AvaliacaoConversa(
            notas=notas_conversa,
            justificativa=str(dados["justificativa"]),
            nota=notas_conversa["global"],
            falas=falas,
            modelo=self.modelo,
        )


def media(valores: Sequence[float]) -> float | None:
    return sum(valores) / len(valores) if valores else None


def resumo_json(avaliacao: BaseModel | None) -> dict[str, Any] | None:
    return None if avaliacao is None else json.loads(avaliacao.model_dump_json())
