export const AGENTES = ["regras", "bayes", "llm", "neurosimbolico"] as const;
export type AgenteId = (typeof AGENTES)[number];

export type Modo = "orquestrado" | AgenteId;

export const DEGRAUS = ["pump", "hint", "prompt", "assertion"] as const;
export type Degrau = (typeof DEGRAUS)[number];

export type Dificuldade = "facil" | "ambiguo" | "dados_faltantes";

export type CaseSummary = {
  id: string;
  titulo: string;
  dificuldade: Dificuldade;
  enunciado: string;
  descritor_saeb: string;
  habilidade_bncc: string;
  discordancia_esperada: boolean;
};

export type Passo = {
  id: string;
  descricao: string;
  calculo: string;
  resultado: number | string;
  habilidade?: string;
};

export type Case = CaseSummary & { passos: Passo[]; roteiro: { texto: string }[] };

export type Estado = {
  passo_id: string;
  passo_indice: number;
  total_passos: number;
  degrau: Degrau;
  habilidade: string;
  caminho_curricular: string[];
  concluido: boolean;
};

export type TipoExplicacao = "regras" | "probabilidades" | "protocolo" | "fatos_regras" | "indisponivel";

export type Regra = { id: string; descricao: string };
export type Citacao = { secao: string; trecho: string };
export type Fato = { fato: string; valor: string; validado: boolean; motivo: string };

export type Explicacao = {
  tipo: TipoExplicacao;
  texto: string;
  regras: Regra[];
  probabilidades: Record<string, number>;
  citacoes: Citacao[];
  fatos: Fato[];
};

export type Proposta = {
  agente: AgenteId;
  disponivel: boolean;
  classe: string | null;
  acao: string | null;
  diagnostico: string | null;
  confianca: number | null;
  vetada: boolean | null;
  latencia_ms: number | null;
  explicacao: Explicacao | null;
};

export type Conflito = {
  campo: string;
  valores: Record<string, string>;
  vencedor: string;
  resolucao: string;
};

export type Guardrail = { aprovado: boolean; tentativas: number; violacoes: string[] };

export type Origem = "llm" | "template";

export type TutorFala = { texto: string; origem: Origem; guardrail?: Guardrail | null };

export const ETAPAS = [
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
] as const;
export type Etapa = (typeof ETAPAS)[number];

export type Evento = {
  t_ms: number;
  etapa: Etapa;
  agente: AgenteId | null;
  titulo: string;
  detalhe: string;
};

export type Decisao = { classe: string; acao: string; diagnostico: string };

export type TurnResult = {
  indice: number;
  texto_aluno: string;
  estado_antes: Estado;
  propostas: Proposta[];
  conflitos: Conflito[];
  decisao: Decisao;
  tutor: TutorFala;
  estado_depois: Estado;
  eventos: Evento[];
};

export type SessionStart = { session_id: string; estado: Estado; tutor: TutorFala };

export type SessionRequest = { case_id: string; agentes: AgenteId[]; modo: Modo };

export type Health = { llm_disponivel: boolean; modelo: string };

export type MetricasAgente = {
  agente: string;
  acuracia_classe: number;
  acuracia_acao: number;
  acuracia_diagnostico: number;
  revelacoes: number;
  alucinacoes: number;
  latencia_media_ms: number;
};

export type Ablacao = {
  configuracao: string;
  acuracia_classe: number;
  acuracia_acao: number;
  acuracia_diagnostico: number;
  delta_vs_completo: number | Record<string, number>;
  turnos_com_conflito?: number;
};

export type Results = {
  gerado_em: string;
  modelo: string;
  por_agente: MetricasAgente[];
  completo?: Omit<MetricasAgente, "agente">;
  ablacao: Ablacao[];
  casos: unknown[];
};
