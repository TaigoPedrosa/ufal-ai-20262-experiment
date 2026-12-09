import pytest

from tests.conftest import FakeLlm, contexto
from tutor_ai.enums import Acao, Agente, Classe, Diagnostico
from tutor_ai.schemas.turn import Explicacao, Proposta
from tutor_ai.services.agents.bayes import BayesAgent
from tutor_ai.services.agents.context import TurnContext
from tutor_ai.services.agents.neurosym import NeuroSymbolicAgent
from tutor_ai.services.agents.rules import RulesAgent
from tutor_ai.services.tutoring.orchestrator import resolver
from tutor_ai.services.tutoring.transducer import estado_inicial, transicao

pytestmark = pytest.mark.anyio

TEXTO_C03 = "São 60 copos por refeição, então 60 vezes 3 dá 180 no dia"


async def test_regras_aceita_valor_intermediario_como_no_mwptutor(base):
    proposta = await RulesAgent().propor(contexto(base.caso("C03"), TEXTO_C03))
    assert proposta.classe is Classe.CORRETO


async def test_bayes_negacao_classifica_incorreto(base):
    proposta = await BayesAgent().propor(contexto(base.caso("C04"), "o aumento não é 12, né? acho que é 15 reais"))
    assert proposta.classe is Classe.INCORRETO
    assert proposta.diagnostico is Diagnostico.PORCENTAGEM_SEM_BASE


async def test_bayes_aluno_forte_erro_vira_deslize(base):
    proposta = await BayesAgent().propor(contexto(base.caso("C08"), "dá 1000"))
    assert proposta.acao is Acao.PUMP


async def test_neurosimbolico_rejeita_valor_alucinado_e_infere_equivoco(base):
    extracao = {
        "resposta_final": {"valor": 180, "trecho": "dá 180 no dia", "negado": False},
        "valores_mencionados": [{"valor": 75, "trecho": "75 copos", "negado": False}],
        "pede_resposta": False,
        "fora_do_tema": False,
        "hesitacao": False,
    }
    agente = NeuroSymbolicAgent(FakeLlm({"extracao_fatos": extracao}))
    proposta = await agente.propor(contexto(base.caso("C03"), TEXTO_C03))
    assert proposta.classe is Classe.INCORRETO
    assert proposta.diagnostico is Diagnostico.RESULTADO_INTERMEDIARIO
    rejeitados = [f for f in proposta.explicacao.fatos if not f.validado]
    assert [f.valor for f in rejeitados] == ["75"]


async def test_neurosimbolico_trecho_entre_aspas_e_validado(base):
    extracao = {
        "resposta_final": {"valor": 192, "trecho": "'192'", "negado": False},
        "valores_mencionados": [],
        "pede_resposta": False,
        "fora_do_tema": False,
        "hesitacao": False,
    }
    caso = base.caso("C02")
    _, depois_de_s1 = transicao(caso, estado_inicial(caso), Classe.CORRETO, passo=caso.passo("S1"))
    ctx = TurnContext(caso=caso, estado=depois_de_s1, texto="192")
    proposta = await NeuroSymbolicAgent(FakeLlm({"extracao_fatos": extracao})).propor(ctx)
    assert proposta.classe is Classe.CORRETO


async def test_resolver_veta_acao_ilegal_e_registra_conflito(base):
    ctx = contexto(base.caso("C04"), "o aumento não é 12, né? acho que é 15 reais")
    regras = await RulesAgent().propor(ctx)
    bayes = await BayesAgent().propor(ctx)
    llm = Proposta(
        agente=Agente.LLM,
        disponivel=True,
        classe=Classe.INCORRETO,
        acao=Acao.ASSERTION,
        diagnostico=Diagnostico.PORCENTAGEM_SEM_BASE,
        confianca=0.9,
        explicacao=Explicacao(tipo="protocolo", texto=""),
    )
    resolucao = resolver(ctx, [regras, bayes, llm])
    assert resolucao.vetadas == {Agente.LLM}
    assert resolucao.decisao.classe is Classe.INCORRETO
    assert resolucao.decisao.acao is Acao.HINT
    assert any(c.campo == "classe" for c in resolucao.conflitos)
