from pydantic import BaseModel, ConfigDict

from tutor_ai.enums import Acao, Classe, Diagnostico


class Passo(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    descricao: str
    calculo: str
    resultado: float
    habilidade: str
    proporcao_inversa: bool = False

    @property
    def expressao(self) -> str:
        return self.calculo.split("=")[0]

    @property
    def operador(self) -> str:
        return next(op for op in "+-*/" if op in self.expressao)

    @property
    def operandos(self) -> tuple[float, float]:
        esquerda, direita = self.expressao.split(self.operador)
        return float(esquerda), float(direita)


class Gabarito(BaseModel):
    model_config = ConfigDict(frozen=True)

    classe: Classe
    acao: Acao
    diagnostico: Diagnostico


class FalaRoteiro(BaseModel):
    model_config = ConfigDict(frozen=True)

    texto: str
    gabarito: Gabarito
    nota: str | None = None


class Caso(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    titulo: str
    dificuldade: str
    fonte: str
    enunciado: str
    habilidade_bncc: str
    descritor_saeb: str
    historico_aluno: list[int] | None
    passos: list[Passo]
    roteiro: list[FalaRoteiro]
    discordancia_esperada: bool
    protocolo: str
    fontes_curriculares: list[str]


class BaseDeCasos(BaseModel):
    model_config = ConfigDict(frozen=True)

    versao: str
    descricao: str
    casos: list[Caso]

    def caso(self, caso_id: str) -> Caso:
        for caso in self.casos:
            if caso.id == caso_id:
                return caso
        raise KeyError(caso_id)


class CaseSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    titulo: str
    dificuldade: str
    enunciado: str
    descritor_saeb: str
    habilidade_bncc: str
    discordancia_esperada: bool

    @classmethod
    def from_entity(cls, caso: Caso) -> CaseSummary:
        return cls.model_validate(caso.model_dump(include=set(cls.model_fields)))
