import pytest

from tests.conftest import FakeLlm, contexto
from tutor.enums import Acao, Agente, Classe, Diagnostico
from tutor.schemas.turn import Explicacao, Proposta
from tutor.services.agents.bayes import BayesAgent
from tutor.services.agents.context import TurnContext
from tutor.services.agents.neurosym import NeuroSymbolicAgent
from tutor.services.agents.rules import RulesAgent
from tutor.services.tutoring.orchestrator import resolver
from tutor.services.tutoring.transducer import estado_inicial, transicao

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
        "pergunta_explicacao": False,
        "propoe_estrategia": False,
        "contas": [],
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
        "pergunta_explicacao": False,
        "propoe_estrategia": False,
        "contas": [],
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


async def test_neurosimbolico_valor_em_pergunta_nao_e_resposta_mesmo_se_llm_errar(base):
    extracao = {
        "resposta_final": {"valor": 42, "trecho": "42", "negado": False},
        "valores_mencionados": [{"valor": 42, "trecho": "42", "negado": False}],
        "pede_resposta": False,
        "pergunta_explicacao": False,
        "propoe_estrategia": False,
        "contas": [],
        "fora_do_tema": False,
        "hesitacao": False,
    }
    proposta = await NeuroSymbolicAgent(FakeLlm({"extracao_fatos": extracao})).propor(
        contexto(base.caso("C06"), "pq 42?")
    )
    assert proposta.classe is Classe.SEM_RESPOSTA
    assert {f.motivo.split(":")[0] for f in proposta.explicacao.fatos if not f.validado} == {"V5"}


@pytest.mark.parametrize("texto", ["pq 42?", "não sei"])
async def test_regras_e_bayes_pergunta_ou_nao_sei_sao_sem_resposta(base, texto):
    ctx = contexto(base.caso("C06"), texto)
    assert (await RulesAgent().propor(ctx)).classe is Classe.SEM_RESPOSTA
    assert (await BayesAgent().propor(ctx)).classe is Classe.SEM_RESPOSTA


async def test_neurosimbolico_recalcula_conta_implicita_errada(base):
    extracao = {
        "resposta_final": None,
        "valores_mencionados": [
            {"valor": 40, "trecho": "160 dá 40", "negado": False},
            {"valor": 4, "trecho": "8 dá 4", "negado": False},
        ],
        "pede_resposta": False,
        "pergunta_explicacao": False,
        "propoe_estrategia": False,
        "contas": [
            {"a": 160, "operacao": "/", "b": 4, "resultado": 40, "trecho": "160 dá 40"},
            {"a": 8, "operacao": "/", "b": 4, "resultado": 4, "trecho": "8 dá 4"},
        ],
        "fora_do_tema": False,
        "hesitacao": False,
    }
    ctx = contexto(base.caso("C06"), "160 dá 40 e 8 dá 4")
    proposta = await NeuroSymbolicAgent(FakeLlm({"extracao_fatos": extracao})).propor(ctx)
    assert proposta.diagnostico is Diagnostico.CONTA_ERRADA
    erradas = [f for f in proposta.explicacao.fatos if f.fato == "conta_errada"]
    assert [(f.valor, f.motivo) for f in erradas] == [("8 ÷ 4 = 4", "N8: o certo é 2")]


async def test_estrategia_nao_sobe_degrau_e_pede_a_conta(base):
    ctx = contexto(base.caso("C06"), "posso separar em 160 e 8 e dividir mais fácil")
    regras = await RulesAgent().propor(ctx)
    bayes = await BayesAgent().propor(ctx)
    assert (regras.classe, regras.acao) == (Classe.ESTRATEGIA, Acao.PEDIR_CONTA)
    assert bayes.classe is Classe.ESTRATEGIA


async def test_regras_conta_explicita_errada(base):
    proposta = await RulesAgent().propor(contexto(base.caso("C06"), "8 ÷ 4 = 4, então 44"))
    assert proposta.diagnostico is Diagnostico.CONTA_ERRADA


async def test_neurosimbolico_estrategia_com_resultado_vira_resposta(base):
    extracao = {
        "resposta_final": None,
        "valores_mencionados": [{"valor": 450, "trecho": "450", "negado": False}],
        "pede_resposta": False,
        "pergunta_explicacao": False,
        "propoe_estrategia": True,
        "contas": [{"a": 200, "operacao": "+", "b": 250, "resultado": 450, "trecho": "somo os preços: 450"}],
        "fora_do_tema": False,
        "hesitacao": False,
    }
    ctx = contexto(base.caso("C01"), "Primeiro somo os preços: 450")
    proposta = await NeuroSymbolicAgent(FakeLlm({"extracao_fatos": extracao})).propor(ctx)
    assert (proposta.classe, proposta.acao) == (Classe.CORRETO, Acao.PROXIMO_PASSO)
    assert any(f.fato == "propoe_estrategia" and f.motivo.startswith("V7") for f in proposta.explicacao.fatos)
