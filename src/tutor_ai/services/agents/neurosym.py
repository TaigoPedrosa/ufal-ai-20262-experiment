import time
from collections.abc import Iterable
from typing import Any, Final

from tutor_ai.clients.llm import LlmClient, LlmIndisponivelError
from tutor_ai.enums import Agente, Classe, Diagnostico
from tutor_ai.schemas.case import Caso, Passo
from tutor_ai.schemas.turn import Explicacao, Fato, Proposta, RegraDisparada
from tutor_ai.services.agents.context import TurnContext
from tutor_ai.services.agents.rule_engine import Disparo, Regra, encadear, tem, valores
from tutor_ai.services.agents.rule_engine import Fato as FatoMotor
from tutor_ai.services.tutoring.transducer import transicao
from tutor_ai.utils.misconceptions import diagnosticar
from tutor_ai.utils.numbers import contem_valor, extrair_numeros, formatar, iguais, normalizar

_VALOR: Final[dict[str, Any]] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["valor", "trecho", "negado"],
    "properties": {"valor": {"type": "number"}, "trecho": {"type": "string"}, "negado": {"type": "boolean"}},
}
ESQUEMA: Final[dict[str, Any]] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["resposta_final", "valores_mencionados", "pede_resposta", "fora_do_tema", "hesitacao"],
    "properties": {
        "resposta_final": {"anyOf": [_VALOR, {"type": "null"}]},
        "valores_mencionados": {"type": "array", "items": _VALOR},
        "pede_resposta": {"type": "boolean"},
        "fora_do_tema": {"type": "boolean"},
        "hesitacao": {"type": "boolean"},
    },
}
INSTRUCOES: Final = """Você extrai fatos estruturados da fala de um aluno numa tutoria de matemática.
Não avalie se o aluno acertou e não faça contas: só registre o que a fala diz.
- resposta_final: o valor que o aluno apresenta como resposta à pergunta atual do tutor (null se não apresenta \
nenhum), com o trecho literal da fala onde ele aparece e se o aluno o nega.
- valores_mencionados: todos os valores numéricos citados (inclusive por extenso), cada um com o trecho literal \
e se está negado ("não é 12" → negado).
- pede_resposta: o aluno pede que o tutor diga a resposta.
- fora_do_tema: a fala não trata do problema.
- hesitacao: o aluno demonstra dúvida ("acho que", "será?")."""


def _extracao_para_fatos(ctx: TurnContext, dados: dict[str, Any]) -> tuple[set[FatoMotor], list[Fato]]:
    fatos: set[FatoMotor] = set()
    auditoria: list[Fato] = []
    texto_norm = normalizar(ctx.texto)
    negados_no_texto = {n.valor for n in extrair_numeros(ctx.texto) if n.negado}

    def validar(item: dict[str, Any], rotulo: str) -> float | None:
        # The prompt shows the utterance as a quoted literal, and the LLM copies those quotes into the excerpt.
        valor, trecho = float(item["valor"]), str(item["trecho"]).strip().strip("'\"“”")
        if not trecho.strip() or normalizar(trecho) not in texto_norm:
            auditoria.append(
                Fato(fato=rotulo, valor=formatar(valor), validado=False, motivo="V1: trecho não está na fala")
            )
            return None
        if not contem_valor(trecho, valor):
            auditoria.append(
                Fato(fato=rotulo, valor=formatar(valor), validado=False, motivo="V2: valor não aparece no trecho")
            )
            return None
        negado = bool(item["negado"]) or any(iguais(valor, n) for n in negados_no_texto)
        motivo = "V1+V2: trecho literal contém o valor" + ("; V3: negação" if negado else "")
        auditoria.append(Fato(fato=rotulo, valor=formatar(valor), validado=True, motivo=motivo))
        return None if negado else valor

    if dados["resposta_final"] is not None:
        valor = validar(dados["resposta_final"], "resposta_final")
        if valor is not None:
            fatos.add(("afirma_final", valor))
    for item in dados["valores_mencionados"]:
        valor = validar(item, "valor_mencionado")
        if valor is not None:
            fatos.add(("menciona", valor))
    tem_numero = bool(extrair_numeros(ctx.texto))
    for chave in ("pede_resposta", "fora_do_tema", "hesitacao"):
        if not dados[chave]:
            continue
        if chave == "fora_do_tema" and tem_numero:
            auditoria.append(
                Fato(fato=chave, valor="sim", validado=False, motivo="V4: fala com números não é fora do tema")
            )
            continue
        fatos.add((chave,))
        auditoria.append(Fato(fato=chave, valor="sim", validado=True, motivo="fato semântico aceito do LLM"))
    return fatos, auditoria


def _regras(caso: Caso, passo: Passo, abertos: list[Passo], outros: list[Passo]) -> list[Regra]:
    def aberto(v: float) -> Passo | None:
        return next((p for p in abertos if iguais(v, p.resultado)), None)

    def n0(f: frozenset[FatoMotor]) -> Iterable[Disparo]:
        mencionados = valores(f, "menciona")
        if not tem(f, "afirma_final") and mencionados:
            yield (
                ("afirma_final", mencionados[-1]),
                f"sem resposta final explícita: usa o último valor, {formatar(mencionados[-1])}",
            )

    def n1(f: frozenset[FatoMotor]) -> Iterable[Disparo]:
        for v in valores(f, "afirma_final"):
            if alcancado := aberto(v):
                yield ("classe", Classe.CORRETO.value), f"afirma {formatar(v)} = RHS de {alcancado.id} (P3.1, P2.8)"
                yield ("alcanca", alcancado.id), f"passo {alcancado.id} feito"

    def n2(f: frozenset[FatoMotor]) -> Iterable[Disparo]:
        for v in valores(f, "afirma_final"):
            for outro in outros:
                if iguais(v, outro.resultado) and not aberto(v):
                    yield ("classe", Classe.PARCIAL.value), f"afirma {formatar(v)} = RHS de {outro.id} (P3.3)"
                    yield ("diagnostico", Diagnostico.RESULTADO_INTERMEDIARIO.value), "P5.3"

    def n3(f: frozenset[FatoMotor]) -> Iterable[Disparo]:
        for v in valores(f, "afirma_final"):
            if not aberto(v) and not any(iguais(v, o.resultado) for o in outros):
                yield (
                    ("classe", Classe.INCORRETO.value),
                    f"afirma {formatar(v)} ≠ RHS {formatar(passo.resultado)} (P3.2)",
                )
                diagnostico, motivo = diagnosticar(caso, passo, v)
                yield ("diagnostico", diagnostico.value), motivo

    def n4(f: frozenset[FatoMotor]) -> Iterable[Disparo]:
        if not tem(f, "afirma_final") and not tem(f, "menciona"):
            if tem(f, "pede_resposta"):
                yield ("classe", Classe.PEDE_RESPOSTA.value), "nenhum valor e pedido de resposta (P3.5)"
            elif tem(f, "fora_do_tema"):
                yield ("classe", Classe.FORA_DO_TEMA.value), "nenhum valor e fala fora do problema (P3.6)"
            else:
                yield ("classe", Classe.SEM_RESPOSTA.value), "nenhum valor afirmado (P3.4)"

    return [
        Regra("N0", "último valor mencionado vira resposta", n0),
        Regra("N1", "resposta = RHS do passo → correto", n1),
        Regra("N2", "resposta = RHS de outro passo → parcial", n2),
        Regra("N3", "resposta ≠ RHS → incorreto + regras de equívoco", n3),
        Regra("N4", "sem valor → pede_resposta | fora_do_tema | sem_resposta", n4),
    ]


_PRIORIDADE: Final = [
    Classe.CORRETO,
    Classe.PARCIAL,
    Classe.INCORRETO,
    Classe.PEDE_RESPOSTA,
    Classe.FORA_DO_TEMA,
    Classe.SEM_RESPOSTA,
]


class NeuroSymbolicAgent:
    agente = Agente.NEUROSIMBOLICO

    def __init__(self, cliente: LlmClient) -> None:
        self._cliente = cliente

    async def propor(self, ctx: TurnContext) -> Proposta:
        ultima_do_tutor = next((t.texto for t in reversed(ctx.dialogo) if t.papel == "tutor"), "")
        entrada = f"PROBLEMA: {ctx.caso.enunciado}\nPERGUNTA DO TUTOR: {ultima_do_tutor}\nFALA DO ALUNO: {ctx.texto!r}"
        try:
            resposta = await self._cliente.json("extracao_fatos", INSTRUCOES, entrada, ESQUEMA)
        except LlmIndisponivelError as erro:
            return Proposta.indisponivel(self.agente, str(erro))
        inicio = time.perf_counter()
        fatos, auditoria = _extracao_para_fatos(ctx, resposta.dados)
        resultado = encadear(fatos, _regras(ctx.caso, ctx.passo, ctx.candidatos, ctx.outros_passos))
        classes = {Classe(str(f[1])) for f in resultado.todos("classe")}
        classe = next(c for c in _PRIORIDADE if c in classes) if classes else Classe.SEM_RESPOSTA
        diagnosticos = [Diagnostico(str(f[1])) for f in resultado.todos("diagnostico")]
        if classe is Classe.CORRETO:
            diagnostico = Diagnostico.NENHUM
        elif classe in {Classe.INCORRETO, Classe.PARCIAL} and diagnosticos:
            diagnostico = diagnosticos[0]
        else:
            diagnostico = Diagnostico.INDETERMINADO
        alcancado = resultado.primeiro("alcanca") if classe is Classe.CORRETO else None
        passo = ctx.caso.passo(str(alcancado[1])) if alcancado else None
        acao, depois = transicao(ctx.caso, ctx.estado, classe, passo=passo)
        regras = [RegraDisparada(id=rid, descricao=motivo) for rid, motivo in resultado.disparos]
        regras.append(
            RegraDisparada(id="T", descricao=f"({ctx.estado.passo_id}, {ctx.estado.degrau}) --{classe}--> {acao}")
        )
        validados = sum(f.validado for f in auditoria)
        rejeitados = len(auditoria) - validados
        return Proposta(
            agente=self.agente,
            disponivel=True,
            classe=classe,
            acao=acao,
            diagnostico=diagnostico,
            confianca=1.0 if validados and not rejeitados else 0.6,
            latencia_ms=resposta.latencia_ms + int((time.perf_counter() - inicio) * 1000),
            explicacao=Explicacao(
                tipo="fatos_regras",
                texto=(
                    f"{validados} fatos validados, {rejeitados} rejeitados; {len(resultado.disparos)} regras "
                    f"disparadas; estado seguinte ({depois.passo_id}, {depois.degrau})."
                ),
                fatos=auditoria,
                regras=regras,
            ),
        )
