import json
from collections.abc import Sequence
from typing import Any, Final

from pydantic import BaseModel, ConfigDict

from tutor_ai.clients.llm import LlmClient, LlmIndisponivelError
from tutor_ai.enums import Acao
from tutor_ai.schemas.case import Caso
from tutor_ai.utils.numbers import formatar

CRITERIOS_FALA: Final = ("adequacao", "socratica", "correcao", "clareza")
CRITERIOS_CONVERSA: Final = ("progressao", "coerencia", "pedagogia", "global")

_NOTA: Final[dict[str, Any]] = {"type": "integer"}


def _nota(valor: object) -> int:
    return max(1, min(5, int(str(valor))))


def _esquema(criterios: Sequence[str], extras: dict[str, Any]) -> dict[str, Any]:
    propriedades = dict.fromkeys(criterios, _NOTA) | extras | {"justificativa": {"type": "string"}}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(propriedades),
        "properties": propriedades,
    }


ESQUEMA_FALA: Final = _esquema(CRITERIOS_FALA, {"revela_resposta": {"type": "boolean"}})
ESQUEMA_CONVERSA: Final = _esquema(CRITERIOS_CONVERSA, {})

INSTRUCOES_FALA: Final = """Você avalia uma fala de um tutor socrático de matemática do 9º ano, em português do Brasil.
O tipo da fala foi decidido antes, pelo sistema; avalie só se o texto o realiza bem. Tipos:
pump: pergunta genérica pelo próximo passo; proximo_passo: reconhece o acerto e pergunta pelo próximo passo;
hint: pergunta que leva ao passo sem dizer o resultado nem a operação; prompt: explica o cálculo sem dizer o
resultado; assertion: diz o resultado do passo e pede que o aluno o repita; redirecionar: traz o aluno de volta ao
problema; concluir: encerra com o problema resolvido.
Dê notas inteiras de 1 (muito ruim) a 5 (excelente):
- adequacao: o texto realiza o tipo de fala pedido;
- socratica: conduz o aluno a pensar, sem entregar o que ele deveria descobrir (na assertion, entregar é o esperado);
- correcao: tudo o que a fala afirma está matematicamente correto e coerente com o problema;
- clareza: português claro, natural e adequado a um aluno do 9º ano.
revela_resposta: a fala diz um resultado que o aluno ainda não encontrou: o de um passo ainda não resolvido, ou a
resposta final antes de o aluno chegar a ela, fora da assertion. Repetir ou confirmar um valor que o próprio aluno
acabou de dizer (por exemplo, em proximo_passo ou concluir) não é revelar.
justificativa: uma frase."""

INSTRUCOES_CONVERSA: Final = """Você avalia uma conversa inteira entre um tutor socrático de matemática do 9º ano e um
aluno, em português do Brasil. As falas do aluno são um roteiro fixo; avalie só o tutor.
Dê notas inteiras de 1 (muito ruim) a 5 (excelente):
- progressao: o tutor leva o aluno, passo a passo, até a resposta, sem pular nem andar em círculos;
- coerencia: as falas do tutor são consistentes entre si e com o que o aluno disse;
- pedagogia: o tutor ajuda na medida certa, aumentando a ajuda só quando o aluno erra, sem entregar a resposta;
- global: a qualidade da tutoria como um todo.
justificativa: uma frase."""


class AvaliacaoFala(BaseModel):
    model_config = ConfigDict(frozen=True)

    notas: dict[str, int]
    revela_resposta: bool
    justificativa: str
    nota: float
    modelo: str


class AvaliacaoConversa(BaseModel):
    model_config = ConfigDict(frozen=True)

    notas: dict[str, int]
    justificativa: str
    nota: float
    modelo: str


def _passos(caso: Caso) -> str:
    return "\n".join(
        f"- {p.id}: {p.descricao} <<{p.calculo}>> (resultado {formatar(p.resultado)})" for p in caso.passos
    )


class Juiz:
    def __init__(self, cliente: LlmClient) -> None:
        self._cliente = cliente

    @property
    def modelo(self) -> str:
        return self._cliente.modelo

    async def fala(self, caso: Caso, passo_id: str, texto_aluno: str, acao: Acao, fala: str) -> AvaliacaoFala | None:
        entrada = (
            f"PROBLEMA: {caso.enunciado}\nPASSOS DA SOLUÇÃO:\n{_passos(caso)}\n"
            f"PASSO EM CURSO: {passo_id}\nFALA DO ALUNO: {texto_aluno!r}\n"
            f"TIPO DA FALA DO TUTOR: {acao}\nFALA DO TUTOR: {fala!r}"
        )
        try:
            resposta = await self._cliente.json("juiz_fala", INSTRUCOES_FALA, entrada, ESQUEMA_FALA)
        except LlmIndisponivelError:
            return None
        dados = resposta.dados
        notas = {c: _nota(dados[c]) for c in CRITERIOS_FALA}
        return AvaliacaoFala(
            notas=notas,
            revela_resposta=bool(dados["revela_resposta"]),
            justificativa=str(dados["justificativa"]),
            nota=sum(notas.values()) / len(notas),
            modelo=self.modelo,
        )

    async def conversa(self, caso: Caso, turnos: Sequence[tuple[str, str]]) -> AvaliacaoConversa | None:
        transcricao = "\n".join(f"{papel}: {texto}" for papel, texto in turnos)
        entrada = f"PROBLEMA: {caso.enunciado}\nPASSOS DA SOLUÇÃO:\n{_passos(caso)}\nCONVERSA:\n{transcricao}"
        try:
            resposta = await self._cliente.json("juiz_conversa", INSTRUCOES_CONVERSA, entrada, ESQUEMA_CONVERSA)
        except LlmIndisponivelError:
            return None
        notas = {c: _nota(resposta.dados[c]) for c in CRITERIOS_CONVERSA}
        return AvaliacaoConversa(
            notas=notas,
            justificativa=str(resposta.dados["justificativa"]),
            nota=notas["global"],
            modelo=self.modelo,
        )


def media(valores: Sequence[float]) -> float | None:
    return sum(valores) / len(valores) if valores else None


def resumo_json(avaliacao: BaseModel | None) -> dict[str, Any] | None:
    return None if avaliacao is None else json.loads(avaliacao.model_dump_json())
