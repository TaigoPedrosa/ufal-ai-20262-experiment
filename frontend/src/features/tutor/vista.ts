import type { AgenteId, Etapa, Evento, Proposta, TurnResult } from "@/api/types";

export type Vista = { eventos: Evento[]; turno: TurnResult | null; aoVivo: boolean; texto: string };

const ORDEM: Etapa[] = [
  "recebida",
  "proposta",
  "veto",
  "conflito",
  "votacao",
  "transducao",
  "curriculo",
  "geracao",
  "guardrail",
  "resposta",
];

export type Status = "ocioso" | "pendente" | "ativo" | "feito";

export function analisar(vista: Vista | null, ativos: AgenteId[]) {
  const eventos = vista?.eventos ?? [];
  const ultimo = Math.max(-1, ...eventos.map((e) => ORDEM.indexOf(e.etapa)));
  const propostas = new Map<AgenteId, Evento>();
  for (const e of eventos) if (e.etapa === "proposta" && e.agente) propostas.set(e.agente, e);
  const todasPropostas = ativos.every((a) => propostas.has(a)) || ultimo > ORDEM.indexOf("proposta");

  const feito = (etapa: Etapa) =>
    etapa === "proposta" ? todasPropostas : eventos.some((e) => e.etapa === etapa) || ultimo > ORDEM.indexOf(etapa);

  const proxima = ORDEM.find((e) => e !== "conflito" && !feito(e));

  const status = (etapa: Etapa): Status => {
    if (!vista) return "ocioso";
    if (feito(etapa)) return "feito";
    return vista.aoVivo ? (etapa === proxima ? "ativo" : "pendente") : "ocioso";
  };

  const ultimoDe = (etapa: Etapa) => eventos.findLast((e) => e.etapa === etapa);

  const proposta = (agente: AgenteId): Proposta | undefined => vista?.turno?.propostas.find((p) => p.agente === agente);

  return {
    status,
    ultimoDe,
    eventoProposta: (a: AgenteId) => propostas.get(a),
    proposta,
    indisponivel: (a: AgenteId) =>
      proposta(a)?.disponivel === false || /indispon/i.test(propostas.get(a)?.titulo ?? ""),
    vetado: (a: AgenteId) => eventos.some((e) => e.etapa === "veto" && e.agente === a) || proposta(a)?.vetada === true,
    vetos: eventos.filter((e) => e.etapa === "veto"),
    conflitos: eventos.filter((e) => e.etapa === "conflito"),
    guardrailFalhou:
      vista?.turno?.tutor.guardrail?.aprovado === false ||
      eventos.some((e) => e.etapa === "guardrail" && /reprovad/i.test(e.titulo)),
  };
}

export const depoisDe = (texto: string, sep: string) => {
  const i = texto.lastIndexOf(sep);
  return i === -1 ? texto : texto.slice(i + sep.length).trim();
};

export const rotularSeta = (texto: string, rotular: (v: string) => string) =>
  texto
    .split("→")
    .map((parte) => rotular(parte.trim()))
    .join(" → ");
