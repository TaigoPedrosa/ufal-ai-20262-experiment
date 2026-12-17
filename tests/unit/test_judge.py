import pytest

from tests.conftest import FakeLlm
from tutor.enums import Acao
from tutor.services.evaluation.judge import Juiz, TurnoAvaliado

pytestmark = pytest.mark.anyio

TURNOS = [
    TurnoAvaliado("acho que é 200", Acao.HINT, "É 450."),
    TurnoAvaliado("450", Acao.PROXIMO_PASSO, "Isso! Qual o próximo passo?"),
]


def _fala(turno: int, **notas: int) -> dict[str, object]:
    return {"turno": turno, **notas, "acao_adequada": turno != 1, "revela_resposta": turno == 1, "justificativa": "."}


async def test_juiz_revisa_conversa_ao_fim_com_notas_por_fala(base):
    resposta = {
        "progressao": 4,
        "coerencia": 9,
        "pedagogia": 3,
        "global": 4,
        "justificativa": "Boa.",
        "falas": [
            _fala(1, adequacao=7, socratica=4, correcao=0, clareza=3),
            _fala(2, adequacao=5, socratica=5, correcao=5, clareza=5),
            _fala(7, adequacao=5, socratica=5, correcao=5, clareza=5),
        ],
    }
    avaliacao = await Juiz(FakeLlm({"juiz_conversa": resposta})).conversa(base.caso("C01"), TURNOS)
    assert avaliacao.nota == 4
    assert avaliacao.notas["coerencia"] == 5
    primeira = avaliacao.fala(1)
    assert primeira.notas == {"adequacao": 5, "socratica": 4, "correcao": 1, "clareza": 3}
    assert primeira.nota == pytest.approx(3.25)
    assert primeira.revela_resposta
    assert not primeira.acao_adequada
    assert [f.turno for f in avaliacao.falas] == [1, 2]
