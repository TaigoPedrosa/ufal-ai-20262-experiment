from pathlib import Path
from typing import Any

from tutor.schemas.case import BaseDeCasos

NOMES = {
    "regras": "Regras",
    "bayes": "Rede Bayesiana",
    "llm": "LLM direto",
    "neurosimbolico": "Neuro-simbólico",
    "completo": "Orquestrado",
    "sem_regras": "sem Regras",
    "sem_bayes": "sem Rede Bayesiana",
    "sem_llm": "sem LLM",
    "sem_neurosimbolico": "sem Neuro-simbólico",
}


def _pct(v: float) -> str:
    return f"{100 * v:.1f}".replace(".", "{,}") + "\\%"


def _nota(v: float | None) -> str:
    return "--" if v is None else f"{v:.2f}".replace(".", "{,}")


def _media_criterios(conversas: list[dict[str, Any]]) -> dict[str, float]:
    notas = [c["juiz"]["notas"] for c in conversas if c.get("juiz")]
    if not notas:
        return {}
    return {k: sum(n[k] for n in notas) / len(notas) for k in notas[0]}


def _num(v: float | None, casas: int = 1) -> str:
    return "--" if v is None else f"{v:.{casas}f}".replace(".", "{,}")


def _p(v: float | None) -> str:
    return "--" if v is None else _num(100 * v)


def _s(ms: float) -> str:
    return "$\\approx$0" if ms < 50 else _num(ms / 1000)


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
            return f"{nome} & \\multicolumn{{8}}{{c}}{{indisponível}} \\\\"
        return (
            f"{nome} & {_p(r['acuracia_classe'])} & {_p(r['acuracia_diagnostico_em_erros'])} & "
            f"{_p(r['acuracia_acao'])} & {_p(r.get('acao_juiz'))} & {r['revelacoes']} & "
            f"{_num(r.get('qualidade_fala'), 2)} & {_num(r.get('qualidade_conversa'), 2)} & "
            f"{_s(r['latencia_media_ms'])} \\\\"
        )

    cab = (
        "& \\multicolumn{4}{c}{Acerto (\\%)} & & \\multicolumn{2}{c}{Juiz (1--5)} & \\\\\n"
        "\\cmidrule(lr){2-5}\\cmidrule(lr){7-8}\n"
        "Configuração & Classe & Diag. & Ação & Ação (juiz) & Revel. & Fala & Conversa & Lat. (s)"
    )
    linhas = [linha(r, NOMES[r["agente"]]) for r in res["por_agente"]]
    linhas.append("\\midrule " + linha(res["completo"], NOMES["completo"]))
    (destino / "por_agente.tex").write_text(_tabela("lrrrrrrrr", cab, linhas))

    configs = [*res["por_agente"], res["completo"]]
    if any(r.get("qualidade_fala") is not None for r in configs):
        linhas = []
        for r in configs:
            criterios = r.get("qualidade_criterios") or {}
            conversa = _media_criterios(r.get("conversas") or [])
            linhas.append(
                f"{NOMES[r['configuracao']]} & "
                + " & ".join(_nota(criterios.get(c)) for c in ("adequacao", "socratica", "correcao", "clareza"))
                + f" & {r.get('revelacoes_juiz', 0)} & "
                + " & ".join(_nota(conversa.get(c)) for c in ("progressao", "coerencia", "pedagogia", "global"))
                + " \\\\"
            )
        (destino / "juiz.tex").write_text(
            _tabela(
                "lrrrrrrrrr",
                "& \\multicolumn{5}{c}{Fala do tutor} & \\multicolumn{4}{c}{Conversa} \\\\\n"
                "\\cmidrule(lr){2-6}\\cmidrule(lr){7-10}\n"
                "Configuração & Adeq. & Socr. & Corr. & Clar. & Revela & Progr. & Coer. & Pedag. & Global",
                linhas,
            )
        )

    completo = res["completo"]

    def delta(valor: float, casas: int = 1) -> str:
        if abs(valor) < 0.05:
            return "igual"
        texto = f"{abs(valor):.{casas}f}".replace(".", "{,}")
        return ("+" if valor > 0 else "$-$") + texto

    metricas = ("acuracia_classe", "acuracia_diagnostico_em_erros", "acuracia_acao", "acao_juiz")
    contagens = ("revelacoes", "turnos_com_conflito")
    linhas = [
        f"{NOMES['completo']} & "
        + " & ".join(_p(completo.get(k)) for k in metricas)
        + " & "
        + " & ".join(str(completo[k]) for k in contagens)
        + " \\\\\n\\midrule"
    ]
    for r in res["ablacao"]:
        if r["configuracao"] == "completo":
            continue
        celulas = [
            "--" if r.get(k) is None or completo.get(k) is None else delta(100 * (r[k] - completo[k])) for k in metricas
        ]
        celulas += [delta(r[k] - completo[k], 0) for k in contagens]
        linhas.append(f"{NOMES[r['configuracao']]} & " + " & ".join(celulas) + " \\\\")
    (destino / "ablacao.tex").write_text(
        _tabela(
            "lrrrrrr",
            "Configuração & Classe & Diag. & Ação & Ação (juiz) & Revel. & Conflitos",
            linhas,
        )
    )

    por_caso: dict[str, list[dict[str, Any]]] = {}
    for t in res["casos"]:
        por_caso.setdefault(t["caso"], []).append(t)
    linhas = []
    for caso_id, turnos in por_caso.items():
        com = [t for t in turnos if t["conflitos"]]
        if not com:
            continue
        campos = {
            c: sum(1 for t in turnos for k in t["conflitos"] if k["campo"] == c)
            for c in ("classe", "acao", "diagnostico")
        }
        acertos = sum(t["ok_classe"] and t["acao_legal"] for t in com)
        linhas.append(
            f"{caso_id} & {len(turnos)} & {len(com)} & {campos['classe']}/{campos['acao']}/{campos['diagnostico']} & "
            f"{acertos}/{len(com)} \\\\"
        )
    (destino / "conflitos.tex").write_text(
        _tabela("lrrrr", "Caso & Falas & Falas c/ conflito & Classe/ação/diag. & Decisão = gabarito", linhas)
    )

    simulacao = res.get("simulacao")
    if simulacao:
        linhas = [
            f"{NOMES[r['modo']] if r['modo'] in NOMES else NOMES['completo']} & {_p(r['sucesso'])} & "
            f"{_num(r['turnos_medios'])} & {r['acoes_distintas']} & {_p(r.get('acao_juiz'))} & "
            f"{round(r['revelacao'] * r['conversas'])} ({r['revelacao_fora_da_resposta_dada']}) & "
            f"{_num(r['nota_conversa'], 2)} \\\\"
            for r in simulacao["por_modo"]
        ]
        (destino / "simulacao.tex").write_text(
            _tabela(
                "lrrrrrr",
                "Modo & Sucesso (\\%) & Falas & Intenções & Ação (juiz, \\%) & Revelou & Conversa",
                linhas,
            )
        )
