import {
  Ban,
  BrainCircuit,
  GitFork,
  GraduationCap,
  ListChecks,
  MessageCircleReply,
  MessageSquareText,
  Network,
  PenLine,
  Route,
  ShieldCheck,
  Sparkles,
  TriangleAlert,
  Vote,
  type LucideIcon,
} from "lucide-react";
import type { AgenteId, Dificuldade, Etapa } from "@/api/types";

type AgenteVisual = {
  nome: string;
  curto: string;
  icone: LucideIcon;
  texto: string;
  fundo: string;
  borda: string;
  suave: string;
};

// Literal class names so Tailwind can see them; one colour per agent everywhere.
export const AGENTE: Record<AgenteId, AgenteVisual> = {
  regras: {
    nome: "Regras",
    curto: "Regras",
    icone: ListChecks,
    texto: "text-regras",
    fundo: "bg-regras",
    borda: "border-regras",
    suave: "bg-regras/12",
  },
  bayes: {
    nome: "Rede Bayesiana",
    curto: "Bayes",
    icone: Network,
    texto: "text-bayes",
    fundo: "bg-bayes",
    borda: "border-bayes",
    suave: "bg-bayes/12",
  },
  llm: {
    nome: "LLM direto",
    curto: "LLM",
    icone: Sparkles,
    texto: "text-llm",
    fundo: "bg-llm",
    borda: "border-llm",
    suave: "bg-llm/12",
  },
  neurosimbolico: {
    nome: "Neuro-simbólico",
    curto: "Neuro-simb.",
    icone: BrainCircuit,
    texto: "text-neurosimbolico",
    fundo: "bg-neurosimbolico",
    borda: "border-neurosimbolico",
    suave: "bg-neurosimbolico/12",
  },
};

export const ETAPA: Record<Etapa, { nome: string; icone: LucideIcon }> = {
  recebida: { nome: "Fala", icone: MessageSquareText },
  proposta: { nome: "Proposta", icone: GitFork },
  veto: { nome: "Veto", icone: Ban },
  conflito: { nome: "Conflito", icone: TriangleAlert },
  votacao: { nome: "Votação", icone: Vote },
  transducao: { nome: "Transdutor", icone: Route },
  curriculo: { nome: "Currículo", icone: GraduationCap },
  geracao: { nome: "Geração", icone: PenLine },
  guardrail: { nome: "Guardrail", icone: ShieldCheck },
  resposta: { nome: "Tutor", icone: MessageCircleReply },
};

export const DIFICULDADE_LABEL: Record<Dificuldade, string> = {
  facil: "fácil",
  ambiguo: "ambíguo",
  dados_faltantes: "dados faltantes",
};

const ROTULOS: Record<string, string> = {
  proximo_passo: "próximo passo",
  sem_resposta: "sem resposta",
  pede_resposta: "pede resposta",
  fora_do_tema: "fora do tema",
  operacao_trocada: "operação trocada",
  porcentagem_sem_base: "porcentagem sem base",
  resultado_intermediario: "resultado intermediário",
  soma_de_tudo: "soma de tudo",
  inverteu_proporcao: "inverteu proporção",
  numero_afirmado: "número afirmado",
  operacao_usada: "operação usada",
  passo_alvo: "passo alvo",
};

export const rotulo = (valor: string | null | undefined) => (valor ? (ROTULOS[valor] ?? valor) : "");

export const percent = (v: number) => `${Math.round(v * 100)}%`;

export const tempo = (ms: number) =>
  ms < 1000 ? `${ms} ms` : `${(ms / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} s`;
