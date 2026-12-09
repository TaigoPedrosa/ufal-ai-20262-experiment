from pathlib import Path
from typing import Any

from tutor_ai.schemas.case import BaseDeCasos

NOMES = {
    "regras": "Regras",
    "bayes": "Rede Bayesiana",
    "llm": "LLM direto",
    "neurosimbolico": "Neuro-simbólico",
    "completo": "Orquestrado (4 agentes)",
    "sem_regras": "sem Regras",
    "sem_bayes": "sem Rede Bayesiana",
    "sem_llm": "sem LLM",
    "sem_neurosimbolico": "sem Neuro-simbólico",
}


def _pct(v: float) -> str:
    return f"{100 * v:.1f}".replace(".", "{,}") + "\\%"


def _ms(v: float) -> str:
    return "$<$1" if v < 1 else f"{v:.0f}"


def _tabela(colunas: str, cabecalho: str, linhas: list[str]) -> str:
    corpo = "\n".join(linhas)
    return (
        f"\\begin{{tabular}}{{{colunas}}}\n\\toprule\n{cabecalho} \\\\\n\\midrule\n"
        f"{corpo}\n\\bottomrule\n\\end{{tabular}}\n"
    )


def escrever(destino: Path, res: dict[str, Any], base: BaseDeCasos) -> None:
    destino.mkdir(parents=True, exist_ok=True)
    por_dif: dict[str, list[int]] = {}
    for c in base.casos:
        par = por_dif.setdefault(c.dificuldade, [0, 0, 0])
        par[0] += 1
        par[1] += len(c.roteiro)
        par[2] += c.discordancia_esperada
    rot = {"facil": "Fácil", "ambiguo": "Ambíguo", "dados_faltantes": "Dados faltantes"}
    linhas = [f"{rot[d]} & {v[0]} & {v[1]} & {v[2]} \\\\" for d, v in por_dif.items()]
    linhas.append(
        f"\\midrule Total & {len(base.casos)} & {sum(len(c.roteiro) for c in base.casos)} & "
        f"{sum(c.discordancia_esperada for c in base.casos)} \\\\"
    )
    (destino / "base.tex").write_text(_tabela("lrrr", "Tipo & Casos & Falas & Discordância esperada", linhas))

    def linha(r: dict[str, Any], nome: str) -> str:
        if not r["disponivel"]:
            return f"{nome} & \\multicolumn{{7}}{{c}}{{indisponível}} \\\\"
        return (
            f"{nome} & {_pct(r['acuracia_classe'])} & {_pct(r['acuracia_acao'])} & {_pct(r['acuracia_diagnostico'])} & "
            f"{_pct(r['acuracia_diagnostico_em_erros'])} & {r['revelacoes']} & "
            f"{r['alucinacoes']}/{r['fatos_rejeitados']} & "
            f"{_ms(r['latencia_media_ms'])} \\\\"
        )

    cab = "Configuração & Classe & Ação & Diag. & Diag. (erros) & Revel. & Aluc./Rej. & ms"
    linhas = [linha(r, NOMES[r["agente"]]) for r in res["por_agente"]]
    linhas.append("\\midrule " + linha(res["completo"], NOMES["completo"]))
    (destino / "por_agente.tex").write_text(
        _tabela(
            "lrrrrrrr",
            cab,
            linhas,
        )
    )

    def delta(v: float) -> str:
        return f"{100 * v:+.1f}".replace(".", "{,}") if v else "0"

    linhas = []
    for r in res["ablacao"]:
        d = r["delta_vs_completo"]
        linhas.append(
            f"{NOMES[r['configuracao']]} & {_pct(r['acuracia_classe'])} ({delta(d['acuracia_classe'])}) & "
            f"{_pct(r['acuracia_acao'])} ({delta(d['acuracia_acao'])}) & "
            f"{_pct(r['acuracia_diagnostico'])} ({delta(d['acuracia_diagnostico'])}) & {r['revelacoes']} & "
            f"{r['turnos_com_conflito']} \\\\"
        )
    (destino / "ablacao.tex").write_text(
        _tabela(
            "lrrrrr",
            "Configuração & Classe ($\\Delta$) & Ação ($\\Delta$) & Diag. ($\\Delta$) & Revel. & Falas c/ conflito",
            linhas,
        )
    )

    por_caso: dict[str, list[dict[str, Any]]] = {}
    for t in res["casos"]:
        por_caso.setdefault(t["caso"], []).append(t)
    linhas = []
    for caso_id, turnos in por_caso.items():
        com = [t for t in turnos if t["conflitos"]]
        campos = {
            c: sum(1 for t in turnos for k in t["conflitos"] if k["campo"] == c)
            for c in ("classe", "acao", "diagnostico")
        }
        acertos = sum(t["ok_classe"] and t["ok_acao"] for t in com)
        linhas.append(
            f"{caso_id} & {len(turnos)} & {len(com)} & {campos['classe']}/{campos['acao']}/{campos['diagnostico']} & "
            f"{acertos}/{len(com)} \\\\"
        )
    (destino / "conflitos.tex").write_text(
        _tabela("lrrrr", "Caso & Falas & Falas c/ conflito & Classe/ação/diag. & Decisão = gabarito", linhas)
    )
