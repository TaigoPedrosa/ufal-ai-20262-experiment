from enum import StrEnum


class Classe(StrEnum):
    CORRETO = "correto"
    INCORRETO = "incorreto"
    PARCIAL = "parcial"
    SEM_RESPOSTA = "sem_resposta"
    PEDE_RESPOSTA = "pede_resposta"
    FORA_DO_TEMA = "fora_do_tema"
    ESTRATEGIA = "estrategia"


class Acao(StrEnum):
    PUMP = "pump"
    HINT = "hint"
    PROMPT = "prompt"
    ASSERTION = "assertion"
    PROXIMO_PASSO = "proximo_passo"
    CONCLUIR = "concluir"
    REDIRECIONAR = "redirecionar"
    PEDIR_CONTA = "pedir_conta"
    PEDIR_JUSTIFICATIVA = "pedir_justificativa"
    PEDIR_VERIFICACAO = "pedir_verificacao"
    APONTAR_CONTA = "apontar_conta"
    CASO_SIMPLES = "caso_simples"
    RETOMAR_PREREQUISITO = "retomar_prerequisito"
    RESPONDER_DUVIDA = "responder_duvida"
    ENCORAJAR = "encorajar"
    REPETIR_PASSO = "repetir_passo"


class Degrau(StrEnum):
    PUMP = "pump"
    HINT = "hint"
    PROMPT = "prompt"
    ASSERTION = "assertion"


class Diagnostico(StrEnum):
    NENHUM = "nenhum"
    OPERACAO_TROCADA = "operacao_trocada"
    PORCENTAGEM_SEM_BASE = "porcentagem_sem_base"
    RESULTADO_INTERMEDIARIO = "resultado_intermediario"
    SOMA_DE_TUDO = "soma_de_tudo"
    INVERTEU_PROPORCAO = "inverteu_proporcao"
    CHUTE = "chute"
    CONTA_ERRADA = "conta_errada"
    INDETERMINADO = "indeterminado"


class Agente(StrEnum):
    REGRAS = "regras"
    BAYES = "bayes"
    LLM = "llm"
    NEUROSIMBOLICO = "neurosimbolico"


class Modo(StrEnum):
    ORQUESTRADO = "orquestrado"
    REGRAS = "regras"
    BAYES = "bayes"
    LLM = "llm"
    NEUROSIMBOLICO = "neurosimbolico"


class Etapa(StrEnum):
    RECEBIDA = "recebida"
    PROPOSTA = "proposta"
    VETO = "veto"
    CONFLITO = "conflito"
    VOTACAO = "votacao"
    TRANSDUCAO = "transducao"
    INTENCOES = "intencoes"
    CURRICULO = "curriculo"
    GERACAO = "geracao"
    GUARDRAIL = "guardrail"
    RESPOSTA = "resposta"


DEGRAUS: tuple[Degrau, ...] = (Degrau.PUMP, Degrau.HINT, Degrau.PROMPT, Degrau.ASSERTION)
CLASSES_DE_ERRO: frozenset[Classe] = frozenset(
    {Classe.INCORRETO, Classe.PARCIAL, Classe.SEM_RESPOSTA, Classe.PEDE_RESPOSTA}
)
