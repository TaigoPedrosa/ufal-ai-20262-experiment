from tutor.enums import Acao
from tutor.services.tutoring.guardrails import verificar
from tutor.services.tutoring.transducer import estado_inicial


def test_hint_com_resultado_e_operacao_reprovado(base):
    caso = base.caso("C01")
    violacoes = verificar(caso, estado_inicial(caso), Acao.HINT, "Basta somar: dá 450, certo?")
    assert {v.split(":")[0] for v in violacoes} == {"P4.1", "P4.2"}


def test_assertion_sem_resultado_reprovada(base):
    caso = base.caso("C01")
    assert verificar(caso, estado_inicial(caso), Acao.ASSERTION, "Some os preços.")[0].startswith("P4.3")


def test_resultado_igual_a_dado_do_enunciado_nao_conta_como_revelacao(base):
    caso = base.caso("C03")
    assert verificar(caso, estado_inicial(caso), Acao.PROMPT, "Você precisa multiplicar 3 por 20. Quanto dá?") == []


def test_fala_no_plural_e_pontuacao_dupla_reprovadas(base):
    caso = base.caso("C06")
    violacoes = verificar(caso, estado_inicial(caso), Acao.CONCLUIR, "Parabéns, vocês resolveram, só?.")
    assert [v.split(":")[0] for v in violacoes] == ["P4.5", "P4.5"]
