from tutor.enums import Acao, Classe, Degrau, Diagnostico
from tutor.services.tutoring.intencoes import Sinais, aplicar, liberadas
from tutor.services.tutoring.transducer import estado_inicial

ERRO = Diagnostico.INDETERMINADO


def test_resposta_dada_so_liberada_a_partir_da_terceira_tentativa(base):
    caso = base.caso("C06")
    estado = estado_inicial(caso)
    vistas = []
    for _ in range(3):
        opcoes = liberadas(caso, estado, Classe.INCORRETO, ERRO, Sinais())
        vistas.append(Acao.ASSERTION in opcoes)
        estado = aplicar(caso, estado, Classe.INCORRETO, opcoes[0], ERRO)
    assert vistas == [False, False, True]
    assert estado.tentativas == 3


def test_deslize_libera_so_conferencia(base):
    caso = base.caso("C08")
    opcoes = liberadas(
        caso, estado_inicial(caso), Classe.INCORRETO, Diagnostico.PORCENTAGEM_SEM_BASE, Sinais(dominio_historico=0.9)
    )
    assert opcoes == [Acao.PUMP, Acao.PEDIR_VERIFICACAO]


def test_conta_errada_e_pergunta_abrem_intencoes_proprias(base):
    caso = base.caso("C06")
    opcoes = liberadas(caso, estado_inicial(caso), Classe.INCORRETO, Diagnostico.CONTA_ERRADA, Sinais(pergunta=True))
    assert opcoes[:2] == [Acao.RESPONDER_DUVIDA, Acao.APONTAR_CONTA]


def test_estrategia_e_auxiliar_nao_contam_tentativa(base):
    caso = base.caso("C13")
    estado = estado_inicial(caso)
    opcoes = liberadas(caso, estado, Classe.ESTRATEGIA, ERRO, Sinais())
    assert opcoes == [Acao.PEDIR_CONTA, Acao.PEDIR_JUSTIFICATIVA]
    depois = aplicar(caso, estado, Classe.ESTRATEGIA, Acao.PEDIR_CONTA, ERRO, auxiliar=40.0)
    assert (depois.tentativas, depois.degrau, depois.auxiliar) == (0, Degrau.PUMP, 40.0)


def test_caso_simples_sobe_o_nivel_de_ajuda(base):
    caso = base.caso("C06")
    depois = aplicar(caso, estado_inicial(caso), Classe.INCORRETO, Acao.CASO_SIMPLES, ERRO)
    assert depois.degrau is Degrau.PROMPT


def test_ficar_num_acerto_credita_o_passo_na_fala_seguinte(base):
    caso = base.caso("C03")
    estado = estado_inicial(caso)
    opcoes = liberadas(caso, estado, Classe.CORRETO, Diagnostico.NENHUM, Sinais())
    assert opcoes[0] is Acao.PROXIMO_PASSO
    assert Acao.REPETIR_PASSO in opcoes
    depois = aplicar(caso, estado, Classe.CORRETO, Acao.PEDIR_JUSTIFICATIVA, Diagnostico.NENHUM)
    assert (depois.passo_id, depois.pendente, depois.tentativas) == (estado.passo_id, estado.passo_id, 0)
    justificativa = liberadas(caso, depois, Classe.SEM_RESPOSTA, Diagnostico.NENHUM, Sinais())
    assert justificativa == [Acao.PROXIMO_PASSO]
    avancou = aplicar(caso, depois, Classe.SEM_RESPOSTA, Acao.PROXIMO_PASSO, Diagnostico.NENHUM)
    assert (avancou.feitos, avancou.pendente) == ([estado.passo_id], None)


def test_erro_depois_de_ficar_num_acerto_volta_a_ajudar(base):
    caso = base.caso("C03")
    estado = estado_inicial(caso)
    depois = aplicar(caso, estado, Classe.CORRETO, Acao.REPETIR_PASSO, Diagnostico.NENHUM)
    opcoes = liberadas(caso, depois, Classe.INCORRETO, Diagnostico.INDETERMINADO, Sinais())
    assert Acao.HINT in opcoes


def test_intencao_da_fala_anterior_nao_e_liberada_de_novo(base):
    caso = base.caso("C13")
    estado = aplicar(caso, estado_inicial(caso), Classe.INCORRETO, Acao.APONTAR_CONTA, Diagnostico.CONTA_ERRADA)
    opcoes = liberadas(caso, estado, Classe.INCORRETO, Diagnostico.CONTA_ERRADA, Sinais(conta_errada=True))
    assert Acao.APONTAR_CONTA not in opcoes
    assert opcoes


def test_ajuda_ja_dada_nao_se_repete_nem_desce_depois_de_novo_erro(base):
    caso = base.caso("C07")
    depois_da_dica = aplicar(caso, estado_inicial(caso), Classe.INCORRETO, Acao.HINT, ERRO)
    opcoes = liberadas(caso, depois_da_dica, Classe.INCORRETO, ERRO, Sinais())
    assert Acao.HINT not in opcoes
    assert {Acao.PROMPT, Acao.CASO_SIMPLES} <= set(opcoes)
    depois_da_justificativa = aplicar(caso, estado_inicial(caso), Classe.INCORRETO, Acao.PEDIR_JUSTIFICATIVA, ERRO)
    assert Acao.HINT in liberadas(caso, depois_da_justificativa, Classe.INCORRETO, ERRO, Sinais())


def test_terceira_estrategia_no_passo_conta_como_tentativa(base):
    caso = base.caso("C11")
    estado = estado_inicial(caso)
    for _ in range(2):
        estado = aplicar(caso, estado, Classe.ESTRATEGIA, Acao.PEDIR_CONTA, ERRO)
    assert estado.tentativas == 0
    opcoes = liberadas(caso, estado, Classe.ESTRATEGIA, ERRO, Sinais())
    assert Acao.PEDIR_CONTA not in opcoes
    depois = aplicar(caso, estado, Classe.ESTRATEGIA, opcoes[0], ERRO)
    assert depois.tentativas == 1
