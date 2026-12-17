from pydantic import BaseModel, ConfigDict, Field

from tutor.enums import Acao, Agente, Classe, Degrau, Diagnostico, Etapa, Modo


class Estado(BaseModel):
    model_config = ConfigDict(frozen=True)

    passo_id: str
    passo_indice: int
    total_passos: int
    degrau: Degrau
    habilidade: str
    caminho_curricular: list[str]
    concluido: bool
    deslize_usado: bool = False
    caminho_id: str = ""
    feitos: list[str] = Field(default_factory=list)
    tentativas: int = 0
    equivocos: list[str] = Field(default_factory=list)
    intencoes: list[str] = Field(default_factory=list)
    pendente: str | None = None
    auxiliar: float | None = None


class RegraDisparada(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    descricao: str


class Citacao(BaseModel):
    model_config = ConfigDict(frozen=True)

    secao: str
    trecho: str


class Fato(BaseModel):
    model_config = ConfigDict(frozen=True)

    fato: str
    valor: str
    validado: bool
    motivo: str


class Explicacao(BaseModel):
    model_config = ConfigDict(frozen=True)

    tipo: str
    texto: str
    regras: list[RegraDisparada] = Field(default_factory=list)
    probabilidades: dict[str, float] = Field(default_factory=dict)
    citacoes: list[Citacao] = Field(default_factory=list)
    fatos: list[Fato] = Field(default_factory=list)


class Proposta(BaseModel):
    model_config = ConfigDict(frozen=True)

    agente: Agente
    disponivel: bool
    classe: Classe | None = None
    acao: Acao | None = None
    diagnostico: Diagnostico | None = None
    confianca: float | None = None
    vetada: bool = False
    latencia_ms: int = 0
    explicacao: Explicacao | None = None
    fala: str | None = None

    @classmethod
    def indisponivel(cls, agente: Agente, motivo: str) -> Proposta:
        return cls(agente=agente, disponivel=False, explicacao=Explicacao(tipo="indisponivel", texto=motivo))


class Conflito(BaseModel):
    model_config = ConfigDict(frozen=True)

    campo: str
    valores: dict[str, str]
    vencedor: str
    resolucao: str
    decidido: str = ""
    pesos: dict[str, float] = Field(default_factory=dict)


class Decisao(BaseModel):
    model_config = ConfigDict(frozen=True)

    classe: Classe
    acao: Acao
    diagnostico: Diagnostico


class Guardrail(BaseModel):
    model_config = ConfigDict(frozen=True)

    aprovado: bool
    tentativas: int
    violacoes: list[str]


class FalaTutor(BaseModel):
    model_config = ConfigDict(frozen=True)

    texto: str
    origem: str
    guardrail: Guardrail | None = None


class Evento(BaseModel):
    model_config = ConfigDict(frozen=True)

    t_ms: int
    etapa: Etapa
    agente: Agente | None
    titulo: str
    detalhe: str
    proposta: Proposta | None = None
    decisao: Decisao | None = None


class TurnResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    indice: int
    texto_aluno: str
    estado_antes: Estado
    propostas: list[Proposta]
    conflitos: list[Conflito]
    decisao: Decisao
    tutor: FalaTutor
    estado_depois: Estado
    eventos: list[Evento]
    liberadas: list[Acao] = Field(default_factory=list)
    fora_do_grafo: bool = False


class SessionCreate(BaseModel):
    model_config = ConfigDict(frozen=True)

    case_id: str
    agentes: list[Agente] = Field(default_factory=lambda: list(Agente))
    modo: Modo = Modo.ORQUESTRADO


class SessionCreated(BaseModel):
    model_config = ConfigDict(frozen=True)

    session_id: str
    estado: Estado
    tutor: FalaTutor


class TurnRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    texto: str = Field(max_length=2000)


class Health(BaseModel):
    model_config = ConfigDict(frozen=True)

    llm_disponivel: bool
    modelo: str
