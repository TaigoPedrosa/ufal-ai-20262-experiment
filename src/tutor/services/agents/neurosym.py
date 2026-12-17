import time
from collections.abc import Iterable
from typing import Any, Final

from tutor.clients.llm import LlmClient, LlmIndisponivelError
from tutor.enums import Agente, Classe, Diagnostico
from tutor.schemas.case import Caso, Passo
from tutor.schemas.turn import Estado, Explicacao, Fato, Proposta, RegraDisparada
from tutor.services.agents.context import (
    MARCA_RESULTADO,
    Conta,
    TurnContext,
    numeros_afirmaveis,
    trechos_em_pergunta,
)
from tutor.services.agents.rule_engine import Disparo, Regra, encadear, tem, valores
from tutor.services.agents.rule_engine import Fato as FatoMotor
from tutor.services.tutoring.transducer import transicao
from tutor.utils.misconceptions import diagnosticar
from tutor.utils.numbers import contem_valor, extrair_numeros, formatar, iguais, normalizar
from tutor.utils.rotulos import estado_legivel, rotulo

_VALOR: Final[dict[str, Any]] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["valor", "trecho", "negado"],
    "properties": {"valor": {"type": "number"}, "trecho": {"type": "string"}, "negado": {"type": "boolean"}},
}
_CONTA: Final[dict[str, Any]] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["a", "operacao", "b", "resultado", "trecho"],
    "properties": {
        "a": {"type": "number"},
        "operacao": {"type": "string", "enum": ["+", "-", "*", "/"]},
        "b": {"type": "number"},
        "resultado": {"type": "number"},
        "trecho": {"type": "string"},
    },
}
ESQUEMA: Final[dict[str, Any]] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "resposta_final",
        "valores_mencionados",
        "pede_resposta",
        "pergunta_explicacao",
        "propoe_estrategia",
        "contas",
        "fora_do_tema",
        "hesitacao",
    ],
    "properties": {
        "resposta_final": {"anyOf": [_VALOR, {"type": "null"}]},
        "valores_mencionados": {"type": "array", "items": _VALOR},
        "pede_resposta": {"type": "boolean"},
        "pergunta_explicacao": {"type": "boolean"},
        "propoe_estrategia": {"type": "boolean"},
        "contas": {"type": "array", "items": _CONTA},
        "fora_do_tema": {"type": "boolean"},
        "hesitacao": {"type": "boolean"},
    },
}
INSTRUCOES: Final = """Você extrai fatos estruturados da fala de um aluno numa tutoria de matemática do 9º ano.
Não avalie se o aluno acertou e não faça contas: registre só o que a fala diz, com trechos copiados literalmente
da fala (sem aspas em volta).
- resposta_final: o valor que o aluno PROPÕE como resposta à pergunta do tutor, mesmo com hesitação ("acho que é
  56", "dá 56?"), com o trecho onde aparece e se ele o nega. Se a fala traz um raciocínio, a resposta é o valor a
  que ele chega no fim ("60 por refeição, então 180 no dia" → 180). É null quando o aluno não propõe valor nenhum,
  inclusive quando o valor só aparece dentro de uma pergunta sobre ele ("por que 42?", "de onde veio o 12?").
  Um valor anunciado como resultado é resposta: "somo os preços: 450" → 450; "15 dá 5" → 5.
- valores_mencionados: todos os valores numéricos citados, inclusive por extenso, cada um com o trecho e se está
  negado ("não é 12" → negado).
- pede_resposta: o aluno pede que o tutor diga a resposta ("me fala logo").
- pergunta_explicacao: o aluno pergunta por que, como ou de onde vem algo ("pq 42?", "como você chegou nisso?").
- propoe_estrategia: o aluno propõe como fazer a conta, sem dizer ainda um resultado ("posso separar em 160 e 8 e
  dividir"). Se a fala já dá um resultado, não é estratégia.
- contas: cada conta que o aluno diz ter feito, com operandos, operação e o resultado que ELE deu, mesmo errado,
  inclusive quando a operação fica implícita pelo contexto ("160 dá 40 e 8 dá 4", dividindo entre 4 pessoas →
  160 / 4 = 40 e 8 / 4 = 4). Use a conversa para saber qual conta ele está fazendo ("15 dá 5" quando a parte de
  R$ 15 é dividida entre 5 pessoas → 15 / 5 = 5). Copie o trecho em que aparece o resultado dele. Não corrija nada.
- fora_do_tema: a fala não trata do problema.
- hesitacao: o aluno demonstra dúvida sobre o que propõe ("acho que", "será?")."""


def _extracao_para_fatos(ctx: TurnContext, dados: dict[str, Any]) -> tuple[set[FatoMotor], list[Fato]]:
    fatos: set[FatoMotor] = set()
    auditoria: list[Fato] = []
    texto_norm = normalizar(ctx.texto)
    negados_no_texto = {n.valor for n in extrair_numeros(ctx.texto) if n.negado}

    perguntas = trechos_em_pergunta(ctx.texto)

    def em_pergunta(trecho: str) -> bool:
        inicio = texto_norm.find(normalizar(trecho))
        return any(a <= inicio < b for a, b in perguntas)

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
        if em_pergunta(trecho):
            auditoria.append(
                Fato(fato=rotulo, valor=formatar(valor), validado=False, motivo="V5: valor dentro de uma pergunta")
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
    conhecidos = [
        n.valor for n in extrair_numeros(" ".join([ctx.caso.enunciado, ctx.texto, *[t.texto for t in ctx.dialogo]]))
    ]
    for conta in dados["contas"]:
        trecho = str(conta["trecho"]).strip().strip("'\"“”")
        c = Conta(float(conta["a"]), str(conta["operacao"]), float(conta["b"]), float(conta["resultado"]))
        if not trecho or normalizar(trecho) not in texto_norm or not contem_valor(trecho, c.resultado):
            auditoria.append(
                Fato(fato="conta", valor=c.descricao(), validado=False, motivo="V6: resultado fora da fala")
            )
            continue
        if not all(any(iguais(x, k) for k in conhecidos) for x in (c.a, c.b)):
            auditoria.append(Fato(fato="conta", valor=c.descricao(), validado=False, motivo="V6: operando inventado"))
            continue
        fatos.add(("conta", c.a, c.operacao, c.b, c.resultado))
        auditoria.append(
            Fato(fato="conta", valor=c.descricao(), validado=True, motivo="V6: trecho e operandos conferem")
        )
    afirma_resultado_de_passo = any(
        iguais(n.valor, passo.resultado) for n in numeros_afirmaveis(ctx.texto) for passo in ctx.caso.passos
    )
    conta_validada = any(f[0] == "conta" for f in fatos)
    if dados["propoe_estrategia"] and (
        MARCA_RESULTADO.search(texto_norm) or afirma_resultado_de_passo or conta_validada
    ):
        dados = {**dados, "propoe_estrategia": False}
        auditoria.append(
            Fato(fato="propoe_estrategia", valor="sim", validado=False, motivo="V7: a fala afirma um resultado")
        )
    if perguntas and not dados["pergunta_explicacao"]:
        fatos.add(("pergunta_explicacao",))
        auditoria.append(
            Fato(fato="pergunta_explicacao", valor="sim", validado=True, motivo="V5: pergunta detectada no texto")
        )
    for chave in ("pede_resposta", "pergunta_explicacao", "propoe_estrategia", "fora_do_tema", "hesitacao"):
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


def _regras(
    caso: Caso, passo: Passo, abertos: list[Passo], outros: list[Passo], texto: str, auxiliar: float | None
) -> list[Regra]:
    def e_auxiliar(v: float) -> bool:
        return auxiliar is not None and iguais(v, auxiliar)

    numeros_no_texto = extrair_numeros(texto)

    def posicao(v: float) -> int:
        return max((n.inicio for n in numeros_no_texto if iguais(n.valor, v)), default=-1)

    def aberto(v: float) -> Passo | None:
        return next((p for p in abertos if iguais(v, p.resultado)), None)

    def n0(f: frozenset[FatoMotor]) -> Iterable[Disparo]:
        mencionados = sorted(valores(f, "menciona"), key=posicao)
        if not tem(f, "afirma_final") and not tem(f, "propoe_estrategia") and mencionados:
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
                if iguais(v, outro.resultado) and not aberto(v) and not e_auxiliar(v):
                    yield ("classe", Classe.PARCIAL.value), f"afirma {formatar(v)} = RHS de {outro.id} (P3.3)"
                    yield ("diagnostico", Diagnostico.RESULTADO_INTERMEDIARIO.value), "P5.3"

    def n3(f: frozenset[FatoMotor]) -> Iterable[Disparo]:
        for v in valores(f, "afirma_final"):
            if not aberto(v) and not e_auxiliar(v) and not any(iguais(v, o.resultado) for o in outros):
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
            elif tem(f, "pergunta_explicacao"):
                yield ("classe", Classe.SEM_RESPOSTA.value), "pergunta sobre um valor, sem propor nenhum (P3.8)"
            elif tem(f, "fora_do_tema"):
                yield ("classe", Classe.FORA_DO_TEMA.value), "nenhum valor e fala fora do problema (P3.6)"
            else:
                yield ("classe", Classe.SEM_RESPOSTA.value), "nenhum valor afirmado (P3.4)"

    def n10(f: frozenset[FatoMotor]) -> Iterable[Disparo]:
        for v in valores(f, "afirma_final"):
            if e_auxiliar(v) and not aberto(v):
                yield (
                    ("classe", Classe.ESTRATEGIA.value),
                    f"afirma {formatar(v)}, a resposta da pergunta auxiliar (P6.6)",
                )

    def n7(f: frozenset[FatoMotor]) -> Iterable[Disparo]:
        if tem(f, "propoe_estrategia") and not tem(f, "afirma_final"):
            yield ("classe", Classe.ESTRATEGIA.value), "propõe como calcular, sem resultado (P3.9)"

    def n9(f: frozenset[FatoMotor]) -> Iterable[Disparo]:
        for fato in f:
            if fato[0] != "conta":
                continue
            c = Conta(float(fato[1]), str(fato[2]), float(fato[3]), float(fato[4]))
            if not c.errada:
                yield ("menciona", c.resultado), f"conta certa: {c.descricao()}"

    def n8(f: frozenset[FatoMotor]) -> Iterable[Disparo]:
        for fato in f:
            if fato[0] != "conta":
                continue
            c = Conta(float(fato[1]), str(fato[2]), float(fato[3]), float(fato[4]))
            if c.errada and c.correto is not None:
                yield ("conta_errada", c.descricao(), formatar(c.correto)), f"recalculada: {c.descricao()} está errada"
                yield ("diagnostico", Diagnostico.CONTA_ERRADA.value), "conta errada (P5.8)"

    return [
        Regra("N0", "último valor mencionado vira resposta", n0),
        Regra("N1", "resposta = RHS do passo → correto", n1),
        Regra("N2", "resposta = RHS de outro passo → parcial", n2),
        Regra("N3", "resposta ≠ RHS → incorreto + regras de equívoco", n3),
        Regra("N4", "sem valor → pede_resposta | fora_do_tema | sem_resposta", n4),
        Regra("N7", "estratégia sem resultado → estratégia", n7),
        Regra("N8", "conta recalculada errada → conta errada", n8),
        Regra("N9", "resultado de conta certa vira valor mencionado", n9),
        Regra("N10", "resposta à pergunta auxiliar → progresso", n10),
    ]


_PRIORIDADE: Final = [
    Classe.CORRETO,
    Classe.PARCIAL,
    Classe.INCORRETO,
    Classe.ESTRATEGIA,
    Classe.PEDE_RESPOSTA,
    Classe.FORA_DO_TEMA,
    Classe.SEM_RESPOSTA,
]


class NeuroSymbolicAgent:
    agente = Agente.NEUROSIMBOLICO

    def __init__(self, cliente: LlmClient) -> None:
        self._cliente = cliente

    async def propor(self, ctx: TurnContext) -> Proposta:
        conversa = "\n".join(
            f"{'Tutor' if t.papel == 'tutor' else 'Aluno'}: {t.texto or '(silêncio)'}" for t in ctx.dialogo[1:][-4:]
        )
        entrada = (
            f"PROBLEMA: {ctx.caso.enunciado}\nCONVERSA RECENTE:\n{conversa or '(início)'}\nFALA DO ALUNO: {ctx.texto!r}"
        )
        try:
            resposta = await self._cliente.json("extracao_fatos", INSTRUCOES, entrada, ESQUEMA)
        except LlmIndisponivelError as erro:
            return Proposta.indisponivel(self.agente, str(erro))
        inicio = time.perf_counter()
        fatos, auditoria = _extracao_para_fatos(ctx, resposta.dados)
        resultado = encadear(
            fatos, _regras(ctx.caso, ctx.passo, ctx.candidatos, ctx.outros_passos, ctx.texto, ctx.estado.auxiliar)
        )
        auditoria += [
            Fato(fato="conta_errada", valor=str(f[1]), validado=True, motivo=f"N8: o certo é {f[2]}")
            for f in resultado.todos("conta_errada")
        ]
        classes = {Classe(str(f[1])) for f in resultado.todos("classe")}
        classe = next(c for c in _PRIORIDADE if c in classes) if classes else Classe.SEM_RESPOSTA
        diagnosticos = [Diagnostico(str(f[1])) for f in resultado.todos("diagnostico")]
        if classe is Classe.CORRETO:
            diagnostico = Diagnostico.NENHUM
        elif classe in {Classe.INCORRETO, Classe.PARCIAL} and diagnosticos:
            diagnostico = Diagnostico.CONTA_ERRADA if Diagnostico.CONTA_ERRADA in diagnosticos else diagnosticos[0]
        else:
            diagnostico = Diagnostico.INDETERMINADO
        alcancado = resultado.primeiro("alcanca") if classe is Classe.CORRETO else None
        passo = ctx.caso.passo(str(alcancado[1])) if alcancado else None
        acao, depois = transicao(ctx.caso, ctx.estado, classe, passo=passo)
        regras = [RegraDisparada(id=rid, descricao=motivo) for rid, motivo in resultado.disparos]
        regras.append(
            RegraDisparada(
                id="T",
                descricao=f"{ctx.estado.passo_id} · {rotulo(ctx.estado.degrau)}: {rotulo(classe)} → {rotulo(acao)}",
            )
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
                    f"disparadas; estado seguinte: {_estado(depois)}."
                ),
                fatos=auditoria,
                regras=regras,
            ),
        )


def _estado(estado: Estado) -> str:
    return estado_legivel(estado.passo_id, estado.degrau, estado.concluido)
