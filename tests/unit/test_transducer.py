from tutor.enums import Acao, Classe
from tutor.services.tutoring.transducer import (
    candidatos,
    dominio_do_historico,
    estado_inicial,
    passo_alcancado,
    transicao,
)


def test_gabarito_de_cada_caso_segue_o_transdutor(base):
    for caso in base.casos:
        estado = estado_inicial(caso)
        for fala in caso.roteiro:
            passo = passo_alcancado(caso, estado, fala.texto) if fala.gabarito.classe is Classe.CORRETO else None
            acao, estado = transicao(
                caso, estado, fala.gabarito.classe, dominio=dominio_do_historico(caso.historico_aluno), passo=passo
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


def test_candidatos_iniciais_incluem_primeiro_passo_de_cada_caminho(base):
    caso = base.caso("C01")
    assert [p.id for p in candidatos(caso, estado_inicial(caso))] == ["A1", "B1", "B2", "A2", "B3"]


def test_resposta_final_antecipada_conclui(base):
    caso = base.caso("C03")
    estado = estado_inicial(caso)
    passo = passo_alcancado(caso, estado, "faltam 60 menos 15 menos 25, então 20 copos")
    acao, depois = transicao(caso, estado, Classe.CORRETO, passo=passo)
    assert (passo.id, acao, depois.concluido) == ("S3", Acao.CONCLUIR, True)


def test_acerto_em_caminho_alternativo_troca_de_caminho_e_conclui_por_ele(base):
    caso = base.caso("C01")
    estado = estado_inicial(caso)
    for texto, esperado in (("o primeiro dá 40 de lucro", Acao.PROXIMO_PASSO), ("e o outro 50", Acao.PROXIMO_PASSO)):
        passo = passo_alcancado(caso, estado, texto)
        acao, estado = transicao(caso, estado, Classe.CORRETO, passo=passo)
        assert acao is esperado
    assert estado.caminho_id == "B"
    assert estado.passo_id == "B3"
    acao, estado = transicao(caso, estado, Classe.CORRETO, passo=passo_alcancado(caso, estado, "90"))
    assert acao is Acao.CONCLUIR


def test_resultado_de_passo_ainda_fechado_nao_e_alcancado(base):
    caso = base.caso("C12")
    assert passo_alcancado(caso, estado_inicial(caso), "22") is None


def test_base_tem_requisitos_minimos(base):
    assert len(base.casos) >= 10
    assert sum(c.discordancia_esperada for c in base.casos) >= 2
    assert {c.dificuldade for c in base.casos} == {"facil", "ambiguo", "dados_faltantes"}
    assert sum(len(c.caminhos) > 1 for c in base.casos) >= 8
