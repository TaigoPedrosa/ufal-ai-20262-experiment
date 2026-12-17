from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final

from tutor.clients.llm import LlmClient, LlmIndisponivelError
from tutor.enums import Acao, Diagnostico
from tutor.schemas.case import Passo
from tutor.schemas.turn import Decisao, Estado, FalaTutor, Guardrail
from tutor.services.agents.context import TurnContext
from tutor.services.tutoring.guardrails import verificar
from tutor.services.tutoring.templates import fala_fixa
from tutor.utils.misconceptions import diagnosticar
from tutor.utils.numbers import extrair_numeros, formatar
from tutor.utils.rotulos import rotulo

TENTATIVAS: Final = 2
FALAS_DE_CONTEXTO: Final = 6
ESQUEMA: Final[dict[str, Any]] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["fala"],
    "properties": {"fala": {"type": "string"}},
}
INSTRUCOES: Final = """Você é o tutor de matemática de um aluno do 9º ano, numa conversa por chat em português do
Brasil. Um sistema de controle já decidiu o TIPO da sua próxima fala e avaliou a última fala do aluno; você só
escreve o texto dessa fala.

Como escrever:
- Curta: de 1 a 3 frases, no máximo uma pergunta. Calorosa e direta, sem bajulação.
- Fale com o aluno por "você", no singular. Nunca use "vocês". O aluno não tem nome: os nomes do enunciado são de
  personagens do problema e nunca do aluno.
- Parta do que o aluno disse. Se ele mostrou um raciocínio, reconheça o que está certo e aponte, com uma pergunta,
  onde está o problema (use o equívoco informado). Se ele fez uma pergunta, responda a ela primeiro.
- Quando o sistema informar CONTAS ERRADAS DO ALUNO, aponte a conta errada e peça que ele a refaça, sem dizer o
  resultado certo dela (salvo em resposta_dada). Nunca use, repita como certo nem some um valor que veio de uma
  conta errada.
- Não diga o resultado do passo em curso, salvo no tipo "Resposta dada". Repetir um valor que o próprio aluno já
  achou é permitido.
- Texto simples: sem listas, sem markdown, sem emojis, pontuação simples ("?" ou "." no fim, nunca "?.").

Tipos de fala (exemplos de outro problema: "Um livro custa R$ 30 e um caderno R$ 12. Quanto custam os dois?"):
- pergunta_aberta (pump): convide o aluno a propor o próximo passo, sem pista. Ex.: "Por onde você começaria?"
- proximo_passo: reconheça o passo que o aluno acertou, citando o valor dele, e convide para o seguinte.
  Ex.: "Isso, o caderno custa R$ 12. E agora, o que falta descobrir?"
- dica (hint): uma pergunta que leve ao passo sem dizer o resultado nem nomear a operação (sem somar, soma,
  adicionar, subtrair, diminuir, multiplicar, vezes, produto, dividir, divisão, quociente).
  Ex.: "Se você levar o livro e o caderno juntos, quanto vai pagar no total?"
- explicacao (prompt): explique em palavras o cálculo a fazer, sem dizer o resultado.
  Ex.: "Junte o preço do livro com o do caderno: 30 mais 12. Quanto dá?"
- resposta_dada (assertion): diga o resultado do passo, com o cálculo que leva a ele, e peça que o aluno repita.
  Ex.: "30 mais 12 dá 42, então os dois custam R$ 42. Pode me dizer esse valor?"
- pedir_conta: o aluno propôs um jeito de fazer o passo; reconheça a estratégia e peça que ele faça a primeira
  conta dela, sem dizer o resultado. Ex.: "Boa ideia juntar os dois preços. Quanto dá 30 mais 12?"
- redirecionar: traga o aluno de volta ao problema com gentileza, sem mudar de passo.
- concluir: confirme a resposta final que o aluno deu, com o valor dele, e encerre com um elogio breve.

Se a tentativa anterior violou alguma regra, a nova fala precisa corrigir exatamente isso."""

_TIPOS: Final[dict[Acao, str]] = {
    Acao.PUMP: "pergunta_aberta",
    Acao.PROXIMO_PASSO: "proximo_passo",
    Acao.HINT: "dica",
    Acao.PROMPT: "explicacao",
    Acao.ASSERTION: "resposta_dada",
    Acao.REDIRECIONAR: "redirecionar",
    Acao.PEDIR_CONTA: "pedir_conta",
    Acao.CONCLUIR: "concluir",
}


def _equivoco(ctx: TurnContext, decisao: Decisao) -> str:
    if decisao.diagnostico in {Diagnostico.NENHUM, Diagnostico.INDETERMINADO}:
        return rotulo(decisao.diagnostico)
    afirmados = [n.valor for n in extrair_numeros(ctx.texto) if not n.negado]
    if not afirmados:
        return rotulo(decisao.diagnostico)
    _, motivo = diagnosticar(ctx.caso, ctx.passo, afirmados[-1])
    return f"{rotulo(decisao.diagnostico)}: {motivo}"


def montar_entrada(
    ctx: TurnContext, depois: Estado, decisao: Decisao, violacoes: list[str], contas_erradas: list[str]
) -> str:
    caso = ctx.caso
    passo = caso.passo(depois.passo_id)
    caminho = caso.caminho(depois.caminho_id)
    conversa = "\n".join(
        f"{'Tutor' if t.papel == 'tutor' else 'Aluno'}: {t.texto or '(silêncio)'}"
        for t in ctx.dialogo[1:][-FALAS_DE_CONTEXTO:]
    )
    resultado = (
        f" = {formatar(passo.resultado)} (este resultado só pode aparecer em resposta_dada)"
        if not depois.concluido
        else ""
    )
    return (
        f"PROBLEMA: {caso.enunciado}\n"
        f"ESTRATÉGIA SEGUIDA: {caminho.descricao}\n"
        f"PASSO EM CURSO: {passo.descricao}: {passo.calculo.split('=')[0]}{resultado}\n"
        f"CONVERSA ATÉ AQUI:\n{conversa or '(início)'}\n"
        f"ÚLTIMA FALA DO ALUNO: {ctx.texto or '(silêncio)'}\n"
        f"AVALIAÇÃO DO SISTEMA: {rotulo(decisao.classe)}; equívoco: {_equivoco(ctx, decisao)}\n"
        + (f"CONTAS ERRADAS DO ALUNO: {'; '.join(contas_erradas)}\n" if contas_erradas else "")
        + f"TIPO DA FALA: {_TIPOS[decisao.acao]}"
        + (f"\nA TENTATIVA ANTERIOR VIOLOU: {'; '.join(violacoes)}" if violacoes else "")
    )


class Renderer:
    def __init__(self, cliente: LlmClient) -> None:
        self._cliente = cliente

    async def redigir(
        self, ctx: TurnContext, depois: Estado, decisao: Decisao, contas_erradas: list[str]
    ) -> tuple[FalaTutor, list[tuple[str, str, str]]]:
        eventos: list[tuple[str, str, str]] = []
        violacoes: list[str] = []
        for tentativa in range(1, TENTATIVAS + 1):
            entrada = montar_entrada(ctx, depois, decisao, violacoes, contas_erradas)
            try:
                resposta = await self._cliente.json("fala_tutor", INSTRUCOES, entrada, ESQUEMA)
            except LlmIndisponivelError:
                eventos.append(("geracao", "LLM indisponível", "texto fixo do degrau"))
                break
            texto = str(resposta.dados["fala"]).strip()
            eventos.append(("geracao", f"Redação, tentativa {tentativa}", texto))
            violacoes = verificar(ctx.caso, depois, decisao.acao, texto)
            if not violacoes:
                eventos.append(("guardrail", "Guardrail aprovado", ""))
                return FalaTutor(
                    texto=texto, origem="llm", guardrail=Guardrail(aprovado=True, tentativas=tentativa, violacoes=[])
                ), eventos
            eventos.append(("guardrail", "Guardrail reprovado", "; ".join(violacoes)))
        fixa = fala_fixa(ctx.caso, depois, decisao.acao)
        return FalaTutor(
            texto=fixa,
            origem="template",
            guardrail=Guardrail(aprovado=not violacoes, tentativas=TENTATIVAS if violacoes else 0, violacoes=violacoes),
        ), eventos


INSTRUCOES_GRAFO: Final = """Você é o tutor de matemática de um aluno do 9º ano, numa conversa por chat em português do
Brasil. Um sistema de controle avaliou a última fala do aluno e liberou algumas INTENÇÕES para a sua próxima fala.
Escolha UMA delas, a que mais ajuda este aluno agora, e escreva a fala.

Como escolher: parta do que o aluno disse e de como a conversa vem indo. Prefira fazer o aluno pensar (justificar,
conferir, tentar um caso mais simples) a dar a próxima pista, e só dê a resposta quando ela estiver liberada e o
aluno estiver travado. Se o aluno fez uma pergunta, considere responder a ela. Depois de um acerto, avance quando o
aluno mostrou que entendeu; fique no passo (justificar, conferir, repetir) quando ele hesitou, errou antes neste
passo ou algum agente discordou da avaliação.

Como escrever:
- Curta: de 1 a 3 frases, no máximo uma pergunta. Calorosa e direta, sem bajulação.
- Fale com o aluno por "você", no singular. Nunca use "vocês". O aluno não tem nome: os nomes do enunciado são de
  personagens do problema e nunca do aluno.
- Não diga o resultado do passo em curso, salvo em resposta_dada. Repetir um valor que o aluno já achou é permitido.
- Quando o sistema informar CONTAS ERRADAS DO ALUNO, nunca use, repita como certo nem some um valor que veio delas.
- Texto simples: sem listas, sem markdown, sem emojis, pontuação simples.

Intenções (exemplos de outro problema: "Um livro custa R$ 30 e um caderno R$ 12. Quanto custam os dois?"):
- pump: convide a propor o próximo passo, sem pista. "Por onde você começaria?"
- proximo_passo: reconheça o passo acertado, citando o valor do aluno, e convide para o seguinte.
- concluir: confirme a resposta final do aluno, com o valor dele, e encerre pedindo, em uma frase, que ele diga o que
  aprendeu, ou com um elogio breve.
- hint: pergunta que leve ao passo, sem o resultado e sem nomear a operação (somar, multiplicar, dividir...).
- prompt: explique em palavras o cálculo do passo, sem o resultado.
- assertion: diga o resultado do passo, com o cálculo, e peça que o aluno o repita.
- pedir_justificativa: peça que o aluno explique como chegou ao valor dele. "Como você chegou a esse valor?"
- repetir_passo: fique no mesmo passo e peça que o aluno o refaça com outras palavras ou outros números, sem dar
  pista nova; serve para consolidar um acerto inseguro ou dar outra chance sem subir a ajuda.
- pedir_verificacao: peça que o aluno confira o valor dele pela operação inversa ou por uma estimativa. "Se o
  caderno custa 12, quanto sobra se você tirar 12 de 42?"
- apontar_conta: mostre qual conta do aluno está errada e peça que ele a refaça, sem dar o resultado dela.
- caso_simples: proponha o mesmo raciocínio com números bem menores e pergunte o resultado desse caso.
  "Se o livro custasse 3 e o caderno 1, quanto custariam os dois?"
- retomar_prerequisito: relembre em uma frase a ideia básica (a habilidade anterior informada) e faça uma pergunta
  que a use no passo.
- responder_duvida: responda à pergunta do aluno; não diga o resultado do passo, salvo se ele já foi dado.
- encorajar: acolha a dificuldade e proponha um primeiro movimento pequeno.
- pedir_conta: reconheça a estratégia do aluno e peça a primeira conta dela.
- redirecionar: traga o aluno de volta ao problema, sem mudar de passo.

resposta_esperada: se a sua fala faz uma pergunta cujo resultado NÃO é o do passo em curso (caso_simples,
pedir_verificacao, retomar_prerequisito), o número que responde a ela; senão null.
justificativa: em uma frase, por que essa intenção agora."""


def esquema_grafo(liberadas: list[Acao]) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["intencao", "justificativa", "fala", "resposta_esperada"],
        "properties": {
            "intencao": {"type": "string", "enum": [a.value for a in liberadas]},
            "justificativa": {"type": "string"},
            "fala": {"type": "string"},
            "resposta_esperada": {"anyOf": [{"type": "number"}, {"type": "null"}]},
        },
    }


@dataclass(frozen=True)
class Escolha:
    acao: Acao
    justificativa: str
    auxiliar: float | None
    fala: FalaTutor


def entrada_grafo(
    ctx: TurnContext,
    foco: Passo,
    respondido: Passo | None,
    decisao: Decisao,
    liberadas: list[Acao],
    contas_erradas: list[str],
    prerequisito: str | None,
    divergentes: list[str],
    violacoes: list[str],
) -> str:
    conversa = "\n".join(
        f"{'Tutor' if t.papel == 'tutor' else 'Aluno'}: {t.texto or '(silêncio)'}"
        for t in ctx.dialogo[1:][-FALAS_DE_CONTEXTO:]
    )
    opcoes = ", ".join(a.value for a in liberadas)
    return (
        f"PROBLEMA: {ctx.caso.enunciado}\n"
        + (
            f"PASSO QUE O ALUNO ACABOU DE ACERTAR: {respondido.descricao}: {respondido.calculo} (para ficar nele, "
            "pergunte sobre este passo)\nSE AVANÇAR, PRÓXIMO PASSO"
            if respondido
            else "PASSO EM FOCO"
        )
        + f": {foco.descricao}: {foco.calculo.split('=')[0]} = {formatar(foco.resultado)} "
        "(este resultado só pode aparecer em assertion)\n"
        f"CONVERSA ATÉ AQUI:\n{conversa or '(início)'}\n"
        f"ÚLTIMA FALA DO ALUNO: {ctx.texto or '(silêncio)'}\n"
        f"AVALIAÇÃO DO SISTEMA: {rotulo(decisao.classe)}; equívoco: {_equivoco(ctx, decisao)}; "
        f"tentativas neste passo: {ctx.estado.tentativas}\n"
        + (f"CONTAS ERRADAS DO ALUNO: {'; '.join(contas_erradas)}\n" if contas_erradas else "")
        + (f"HABILIDADE ANTERIOR: {prerequisito}\n" if prerequisito else "")
        + (f"AGENTES QUE DISCORDARAM DA AVALIAÇÃO: {'; '.join(divergentes)}\n" if divergentes else "")
        + (f"INTENÇÕES JÁ USADAS NESTE PASSO: {', '.join(ctx.estado.intencoes)}\n" if ctx.estado.intencoes else "")
        + f"INTENÇÕES LIBERADAS: {opcoes}"
        + (f"\nA TENTATIVA ANTERIOR VIOLOU: {'; '.join(violacoes)}" if violacoes else "")
    )


class Escolhedor:
    def __init__(self, cliente: LlmClient) -> None:
        self._cliente = cliente

    async def escolher(
        self,
        ctx: TurnContext,
        decisao: Decisao,
        liberadas: list[Acao],
        contas_erradas: list[str],
        prerequisito: str | None,
        divergentes: list[str],
        respondido: Passo | None,
        depois_de: Callable[[Acao, float | None], Estado],
    ) -> tuple[Escolha, list[tuple[str, str, str]]]:
        eventos: list[tuple[str, str, str]] = []
        violacoes: list[str] = []
        ja_revelado = ctx.estado.degrau.value == "assertion"
        for tentativa in range(1, TENTATIVAS + 1):
            foco = ctx.caso.passo(depois_de(liberadas[0], None).passo_id)
            entrada = entrada_grafo(
                ctx, foco, respondido, decisao, liberadas, contas_erradas, prerequisito, divergentes, violacoes
            )
            try:
                resposta = await self._cliente.json(
                    "escolha_tutor", INSTRUCOES_GRAFO, entrada, esquema_grafo(liberadas)
                )
            except LlmIndisponivelError:
                eventos.append(("geracao", "LLM indisponível", "texto fixo da primeira intenção liberada"))
                break
            dados = resposta.dados
            acao = Acao(dados["intencao"])
            auxiliar = None if dados["resposta_esperada"] is None else float(dados["resposta_esperada"])
            texto = str(dados["fala"]).strip()
            eventos.append(("geracao", f"Escolha: {rotulo(acao)} (tentativa {tentativa})", str(dados["justificativa"])))
            violacoes = [] if acao in liberadas else [f"P6: {rotulo(acao)} não está liberada"]
            violacoes += verificar(ctx.caso, depois_de(acao, auxiliar), acao, texto, ja_revelado=ja_revelado)
            if not violacoes:
                eventos.append(("guardrail", "Guardrail aprovado", ""))
                fala = FalaTutor(
                    texto=texto, origem="llm", guardrail=Guardrail(aprovado=True, tentativas=tentativa, violacoes=[])
                )
                return Escolha(acao, str(dados["justificativa"]), auxiliar, fala), eventos
            eventos.append(("guardrail", "Guardrail reprovado", "; ".join(violacoes)))
        acao = liberadas[0]
        fixa = fala_fixa(ctx.caso, depois_de(acao, None), acao)
        fala = FalaTutor(
            texto=fixa,
            origem="template",
            guardrail=Guardrail(aprovado=not violacoes, tentativas=TENTATIVAS if violacoes else 0, violacoes=violacoes),
        )
        return Escolha(acao, "texto fixo", None, fala), eventos
