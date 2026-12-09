from dishka import Provider, Scope, provide

from tutor_ai.clients.llm import LlmClient
from tutor_ai.config.settings import Settings
from tutor_ai.enums import Agente
from tutor_ai.schemas.case import BaseDeCasos
from tutor_ai.services.agents.bayes import BayesAgent
from tutor_ai.services.agents.llm import LlmAgent
from tutor_ai.services.agents.neurosym import NeuroSymbolicAgent
from tutor_ai.services.agents.rules import RulesAgent
from tutor_ai.services.tutoring.curriculum import Curriculo
from tutor_ai.services.tutoring.orchestrator import AgenteProtocol, Orchestrator
from tutor_ai.services.tutoring.renderer import Renderer
from tutor_ai.services.tutoring.sessions import SessionStore, TutoringService
from tutor_ai.utils.protocol import Protocolo


def construir_orquestrador(settings: Settings, cliente: LlmClient) -> Orchestrator:
    protocolo = Protocolo.of(settings.tutor_dados / "protocolos" / "protocolo_tutoria.md")
    agentes: dict[Agente, AgenteProtocol] = {
        Agente.REGRAS: RulesAgent(),
        Agente.BAYES: BayesAgent(),
        Agente.LLM: LlmAgent(cliente, protocolo),
        Agente.NEUROSIMBOLICO: NeuroSymbolicAgent(cliente),
    }
    return Orchestrator(agentes, Curriculo.of(settings.tutor_dados / "ontologia.json"), Renderer(cliente))


def carregar_base(settings: Settings) -> BaseDeCasos:
    return BaseDeCasos.model_validate_json((settings.tutor_dados / "casos.json").read_text())


class AppProvider(Provider):
    @provide(scope=Scope.APP)
    def settings(self) -> Settings:
        return Settings()

    @provide(scope=Scope.APP)
    def llm(self, settings: Settings) -> LlmClient:
        return LlmClient(settings)

    @provide(scope=Scope.APP)
    def base(self, settings: Settings) -> BaseDeCasos:
        return carregar_base(settings)

    @provide(scope=Scope.APP)
    def orquestrador(self, settings: Settings, cliente: LlmClient) -> Orchestrator:
        return construir_orquestrador(settings, cliente)

    sessoes = provide(SessionStore, scope=Scope.APP)
    tutoria = provide(TutoringService, scope=Scope.APP)
