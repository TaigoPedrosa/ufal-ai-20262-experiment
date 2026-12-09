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


class Caminho(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    descricao: str
    passos: list[str]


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
    caminhos: list[Caminho]
    roteiro: list[FalaRoteiro]
    discordancia_esperada: bool
    protocolo: str
    fontes_curriculares: list[str]

    def passo(self, passo_id: str) -> Passo:
        for passo in self.passos:
            if passo.id == passo_id:
                return passo
        raise KeyError(passo_id)

    def caminho(self, caminho_id: str) -> Caminho:
        for caminho in self.caminhos:
            if caminho.id == caminho_id:
                return caminho
        raise KeyError(caminho_id)

    def descricao_solucao(self) -> str:
        passos = "\n".join(f"- {p.id}: {p.descricao} <<{p.calculo}>>" for p in self.passos)
        caminhos = "\n".join(f"- {c.id} ({c.descricao}): {' → '.join(c.passos)}" for c in self.caminhos)
        return f"PASSOS:\n{passos}\nCAMINHOS DE SOLUÇÃO:\n{caminhos}"

    @property
    def resultados_finais(self) -> list[float]:
        return [self.passo(c.passos[-1]).resultado for c in self.caminhos]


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
