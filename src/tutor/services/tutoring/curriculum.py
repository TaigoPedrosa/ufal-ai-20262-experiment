import json
from pathlib import Path

from tutor.enums import CLASSES_DE_ERRO, Classe, Diagnostico
from tutor.schemas.turn import Estado
from tutor.utils.rotulos import rotulo


class Curriculo:
    def __init__(self, habilidades: dict[str, dict[str, str]], prerequisitos: dict[str, dict[str, str]]) -> None:
        self.habilidades = habilidades
        self.prerequisitos = prerequisitos

    @classmethod
    def of(cls, arquivo: Path) -> Curriculo:
        dados = json.loads(arquivo.read_text())
        return cls(dados["habilidades"], dados["prerequisitos"])

    def mover(self, estado: Estado, classe: Classe, diagnostico: Diagnostico) -> tuple[list[str], str]:
        caminho = list(estado.caminho_curricular)
        atual = caminho[-1]
        if classe is Classe.CORRETO and len(caminho) > 1:
            return caminho[:-1], f"acerto: volta de {atual} para {caminho[-2]} (P5.7)"
        if classe in CLASSES_DE_ERRO and diagnostico not in {Diagnostico.NENHUM, Diagnostico.INDETERMINADO}:
            arestas = self.prerequisitos.get(atual, {})
            destino = arestas.get(diagnostico.value) or arestas.get("padrao")
            if destino and destino not in caminho:
                return [*caminho, destino], f"lacuna ({rotulo(diagnostico)}): desce de {atual} para {destino} (P5.7)"
        return caminho, f"permanece em {atual}"

    def prerequisito(self, habilidade: str, diagnostico: Diagnostico) -> str | None:
        arestas = self.prerequisitos.get(habilidade, {})
        return arestas.get(diagnostico.value) or arestas.get("padrao")

    def descer(self, estado: Estado, diagnostico: Diagnostico) -> tuple[list[str], str]:
        caminho = list(estado.caminho_curricular)
        destino = self.prerequisito(caminho[-1], diagnostico)
        if destino is None or destino in caminho:
            return caminho, f"permanece em {caminho[-1]}"
        return [*caminho, destino], f"retomar pré-requisito: desce de {caminho[-1]} para {destino} (P6.1)"
