import pytest

from tests.conftest import FakeLlm
from tutor_ai.enums import Acao
from tutor_ai.services.evaluation.judge import Juiz

pytestmark = pytest.mark.anyio


async def test_juiz_fala_limita_notas_e_calcula_media(base):
    resposta = {
        "adequacao": 7,
        "socratica": 4,
        "correcao": 0,
        "clareza": 3,
        "revela_resposta": True,
        "justificativa": "Entrega o resultado.",
    }
    avaliacao = await Juiz(FakeLlm({"juiz_fala": resposta})).fala(
        base.caso("C01"), "A1", "acho que é 200", Acao.HINT, "É 450."
    )
    assert avaliacao.notas == {"adequacao": 5, "socratica": 4, "correcao": 1, "clareza": 3}
    assert avaliacao.nota == pytest.approx(3.25)
    assert avaliacao.revela_resposta


async def test_juiz_conversa_usa_nota_global(base):
    resposta = {"progressao": 4, "coerencia": 5, "pedagogia": 3, "global": 4, "justificativa": "Boa."}
    avaliacao = await Juiz(FakeLlm({"juiz_conversa": resposta})).conversa(
        base.caso("C01"), [("aluno", "450"), ("tutor", "Isso!")]
    )
    assert avaliacao.nota == 4
