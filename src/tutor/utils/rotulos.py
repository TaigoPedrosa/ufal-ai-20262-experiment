from enum import StrEnum
from typing import Final

from tutor.enums import Acao, Agente, Classe, Degrau, Diagnostico

ROTULOS: Final[dict[str, str]] = {
    Classe.CORRETO: "correto",
    Classe.INCORRETO: "incorreto",
    Classe.PARCIAL: "parcial",
    Classe.SEM_RESPOSTA: "sem resposta",
    Classe.PEDE_RESPOSTA: "pede a resposta",
    Classe.FORA_DO_TEMA: "fora do tema",
    Classe.ESTRATEGIA: "propõe estratégia",
    Acao.PUMP: "Pergunta aberta",
    Acao.HINT: "Dica",
    Acao.PROMPT: "Explicação",
    Acao.ASSERTION: "Resposta dada",
    Acao.PROXIMO_PASSO: "Próximo passo",
    Acao.CONCLUIR: "Concluir",
    Acao.REDIRECIONAR: "Redirecionar",
    Acao.PEDIR_CONTA: "Pedir a conta",
    Acao.PEDIR_JUSTIFICATIVA: "Pedir justificativa",
    Acao.PEDIR_VERIFICACAO: "Pedir verificação",
    Acao.REPETIR_PASSO: "Repetir o passo",
    Acao.APONTAR_CONTA: "Apontar a conta",
    Acao.CASO_SIMPLES: "Caso mais simples",
    Acao.RETOMAR_PREREQUISITO: "Retomar pré-requisito",
    Acao.RESPONDER_DUVIDA: "Responder dúvida",
    Acao.ENCORAJAR: "Encorajar",
    Diagnostico.NENHUM: "nenhum",
    Diagnostico.OPERACAO_TROCADA: "operação trocada",
    Diagnostico.PORCENTAGEM_SEM_BASE: "porcentagem sem base",
    Diagnostico.RESULTADO_INTERMEDIARIO: "resultado intermediário",
    Diagnostico.SOMA_DE_TUDO: "soma de tudo",
    Diagnostico.INVERTEU_PROPORCAO: "proporção invertida",
    Diagnostico.CHUTE: "chute",
    Diagnostico.CONTA_ERRADA: "conta errada",
    Diagnostico.INDETERMINADO: "indeterminado",
    Agente.REGRAS: "Regras",
    Agente.BAYES: "Rede Bayesiana",
    Agente.LLM: "LLM direto",
    Agente.NEUROSIMBOLICO: "Neuro-simbólico",
}
DEGRAUS_PT: Final[dict[Degrau, str]] = {
    Degrau.PUMP: "Pergunta aberta",
    Degrau.HINT: "Dica",
    Degrau.PROMPT: "Explicação",
    Degrau.ASSERTION: "Resposta dada",
}
CAMPOS: Final[dict[str, str]] = {"classe": "classe", "acao": "ação", "diagnostico": "diagnóstico"}


EVIDENCIAS: Final[dict[str, str]] = {
    "rhs_afirmado": "resultado do passo afirmado",
    "rhs_negado": "resultado do passo negado",
    "ultimo_numero_e_rhs": "último número é o resultado",
    "outro_passo": "resultado de outro passo",
    "tem_numero": "há número",
    "pede_resposta": "pede a resposta",
    "tema": "trata do problema",
    "hesitacao": "hesitação",
    "propoe_estrategia": "propõe estratégia",
}


def estado_legivel(passo_id: str, degrau: StrEnum, concluido: bool) -> str:
    return "concluído" if concluido else f"{passo_id} · {rotulo(degrau)}"


def rotulo(valor: StrEnum | str | None) -> str:
    if valor is None:
        return "—"
    if isinstance(valor, Degrau):
        return DEGRAUS_PT[valor]
    return ROTULOS.get(str(valor), str(valor))


def decimal(valor: float, casas: int = 2) -> str:
    return f"{valor:.{casas}f}".replace(".", ",")
