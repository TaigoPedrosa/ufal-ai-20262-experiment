from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

type Fato = tuple[str | float, ...]
type Disparo = tuple[Fato, str]


@dataclass(frozen=True)
class Regra:
    id: str
    descricao: str
    aplicar: Callable[[frozenset[Fato]], Iterable[Disparo]]


@dataclass(frozen=True)
class Resultado:
    fatos: frozenset[Fato]
    disparos: list[tuple[str, str]] = field(default_factory=list)

    def primeiro(self, predicado: str) -> Fato | None:
        return next((f for f in sorted(self.fatos, key=str) if f[0] == predicado), None)

    def todos(self, predicado: str) -> list[Fato]:
        return [f for f in self.fatos if f[0] == predicado]


def encadear(fatos: set[Fato], regras: list[Regra], limite: int = 20) -> Resultado:
    base = set(fatos)
    disparos: list[tuple[str, str]] = []
    for _ in range(limite):
        novos: list[tuple[Fato, str, str]] = []
        congelado = frozenset(base)
        for regra in regras:
            novos.extend((fato, regra.id, motivo) for fato, motivo in regra.aplicar(congelado) if fato not in base)
        if not novos:
            break
        for fato, regra_id, motivo in novos:
            if fato not in base:
                base.add(fato)
                disparos.append((regra_id, motivo))
    return Resultado(fatos=frozenset(base), disparos=disparos)


def tem(fatos: frozenset[Fato], predicado: str) -> bool:
    return any(f[0] == predicado for f in fatos)


def valores(fatos: frozenset[Fato], predicado: str) -> list[float]:
    return [float(f[1]) for f in fatos if f[0] == predicado]
