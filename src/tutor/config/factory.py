from tutor.clients.llm import LlmClient
from tutor.config.settings import Settings
from tutor.enums import Agente
from tutor.schemas.case import BaseDeCasos
from tutor.services.agents.bayes import BayesAgent
from tutor.services.agents.llm import LlmAgent
from tutor.services.agents.neurosym import NeuroSymbolicAgent
from tutor.services.agents.rules import RulesAgent
from tutor.services.tutoring.curriculum import Curriculo
from tutor.services.tutoring.orchestrator import AgenteProtocol, Orchestrator
from tutor.services.tutoring.renderer import Escolhedor, Renderer
from tutor.utils.protocol import Protocolo


def construir_orquestrador(settings: Settings, cliente: LlmClient) -> Orchestrator:
    protocolo = Protocolo.of(settings.tutor_dados / "protocolo_tutoria.md")
    agentes: dict[Agente, AgenteProtocol] = {
        Agente.REGRAS: RulesAgent(),
        Agente.BAYES: BayesAgent(),
        Agente.LLM: LlmAgent(cliente, protocolo),
        Agente.NEUROSIMBOLICO: NeuroSymbolicAgent(cliente),
    }
    return Orchestrator(
        agentes, Curriculo.of(settings.tutor_dados / "ontologia.json"), Renderer(cliente), Escolhedor(cliente)
    )


def carregar_base(settings: Settings) -> BaseDeCasos:
    return BaseDeCasos.model_validate_json((settings.tutor_dados / "casos.json").read_text())
