from tutor_ai.enums import Classe
from tutor_ai.services.tutoring.transducer import dominio_do_historico, estado_inicial, transicao


def test_gabarito_de_cada_caso_segue_o_transdutor(base):
    for caso in base.casos:
        estado = estado_inicial(caso)
        for fala in caso.roteiro:
            acao, estado = transicao(
                caso, estado, fala.gabarito.classe, dominio=dominio_do_historico(caso.historico_aluno)
            )
            assert acao is fala.gabarito.acao, (caso.id, fala.texto)
        assert estado.concluido, caso.id


def test_transicao_erro_repetido_para_na_assertion(base):
    caso = base.caso("C06")
    estado = estado_inicial(caso)
    acoes = []
    for _ in range(5):
        acao, estado = transicao(caso, estado, Classe.INCORRETO)
        acoes.append(acao.value)
    assert acoes == ["hint", "prompt", "assertion", "assertion", "assertion"]


def test_base_tem_requisitos_minimos(base):
    assert len(base.casos) >= 10
    assert sum(c.discordancia_esperada for c in base.casos) >= 2
    assert {c.dificuldade for c in base.casos} == {"facil", "ambiguo", "dados_faltantes"}
