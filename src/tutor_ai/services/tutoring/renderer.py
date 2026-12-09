from typing import Any, Final

from tutor_ai.clients.llm import LlmClient, LlmIndisponivelError
from tutor_ai.enums import Acao
from tutor_ai.schemas.case import Caso
from tutor_ai.schemas.turn import Estado, FalaTutor, Guardrail
from tutor_ai.services.tutoring.guardrails import verificar
from tutor_ai.services.tutoring.templates import fala_fixa
from tutor_ai.utils.numbers import formatar

TENTATIVAS: Final = 2
ESQUEMA: Final[dict[str, Any]] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["fala"],
    "properties": {"fala": {"type": "string"}},
}
INSTRUCOES: Final = """Você redige uma única fala curta (até 2 frases) de um tutor socrático de matemática do 9º ano,
em português do Brasil, caloroso e direto. O tipo da fala já foi decidido; não decida nada além do texto.
- pump: pergunte qual deve ser o próximo passo, sem dar pistas.
- proximo_passo: elogie brevemente o acerto e pergunte qual deve ser o próximo passo.
- hint: faça uma pergunta que leve ao passo; não diga o resultado e não use palavras de operação \
(somar, soma, adicionar, subtrair, diminuir, multiplicar, vezes, produto, dividir, divisão, quociente).
- prompt: explique em palavras o cálculo a fazer, sem dizer o resultado.
- assertion: diga o resultado do passo e peça que o aluno o repita.
- redirecionar: traga o aluno de volta ao problema, sem mudar de passo.
- concluir: parabenize pelo problema resolvido."""


class Renderer:
    def __init__(self, cliente: LlmClient) -> None:
        self._cliente = cliente

    async def redigir(
        self, caso: Caso, depois: Estado, acao: Acao, texto_aluno: str
    ) -> tuple[FalaTutor, list[tuple[str, str]]]:
        eventos: list[tuple[str, str]] = []
        violacoes: list[str] = []
        passo = caso.passos[min(depois.passo_indice, len(caso.passos) - 1)]
        for tentativa in range(1, TENTATIVAS + 1):
            entrada = (
                f"PROBLEMA: {caso.enunciado}\nTIPO DA FALA: {acao}\n"
                f"PASSO: {passo.descricao} <<{passo.calculo}>>"
                + (
                    f" (resultado {formatar(passo.resultado)}, só pode aparecer na assertion)"
                    if acao is not Acao.CONCLUIR
                    else ""
                )
                + f"\nÚLTIMA FALA DO ALUNO: {texto_aluno!r}"
                + (f"\nA tentativa anterior violou: {'; '.join(violacoes)}. Corrija." if violacoes else "")
            )
            try:
                resposta = await self._cliente.json("fala_tutor", INSTRUCOES, entrada, ESQUEMA)
            except LlmIndisponivelError:
                eventos.append(("geracao", "LLM indisponível: texto fixo do degrau"))
                break
            texto = str(resposta.dados["fala"]).strip()
            eventos.append(("geracao", f"tentativa {tentativa}: {texto}"))
            violacoes = verificar(caso, depois, acao, texto)
            if not violacoes:
                eventos.append(("guardrail", "aprovada"))
                return FalaTutor(
                    texto=texto, origem="llm", guardrail=Guardrail(aprovado=True, tentativas=tentativa, violacoes=[])
                ), eventos
            eventos.append(("guardrail", "reprovada: " + "; ".join(violacoes)))
        fixa = fala_fixa(caso, depois, acao)
        return FalaTutor(
            texto=fixa,
            origem="template",
            guardrail=Guardrail(aprovado=not violacoes, tentativas=TENTATIVAS if violacoes else 0, violacoes=violacoes),
        ), eventos
