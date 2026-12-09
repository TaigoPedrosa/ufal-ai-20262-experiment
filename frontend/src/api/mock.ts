import casosJson from "../../../data/casos.json";
import { ApiError } from "./client";
import {
  DEGRAUS,
  type AgenteId,
  type Case,
  type Conflito,
  type Estado,
  type Evento,
  type Proposta,
  type Results,
  type SessionRequest,
  type SessionStart,
  type TurnResult,
} from "./types";

type CasoBruto = Omit<Case, "passos" | "roteiro"> & {
  passos: (Case["passos"][number] & { habilidade: string })[];
  roteiro: { texto: string; gabarito: { classe: string; acao: string; diagnostico: string } }[];
};

const casos = (casosJson as unknown as { casos: CasoBruto[] }).casos;

// ?mock=sem-llm forces the LLM-backed agents unavailable; ?mock=sem-resultados makes /results 404.
const flags = new URLSearchParams(window.location.search).getAll("mock");
const semLlm = flags.includes("sem-llm");
const semResultados = flags.includes("sem-resultados");

type Sessao = { caso: CasoBruto; req: SessionRequest; estado: Estado; indice: number };
const sessoes = new Map<string, Sessao>();

const espera = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    const id = setTimeout(resolve, ms);
    signal?.addEventListener("abort", () => {
      clearTimeout(id);
      reject(new DOMException("aborted", "AbortError"));
    });
  });

const resumo = ({ id, titulo, dificuldade, enunciado, descritor_saeb, habilidade_bncc, discordancia_esperada }: CasoBruto) => ({
  id,
  titulo,
  dificuldade,
  enunciado,
  descritor_saeb,
  habilidade_bncc,
  discordancia_esperada,
});

const estadoInicial = (c: CasoBruto): Estado => ({
  passo_id: c.passos[0].id,
  passo_indice: 0,
  total_passos: c.passos.length,
  degrau: "pump",
  habilidade: c.passos[0].habilidade,
  caminho_curricular: [c.passos[0].habilidade],
  concluido: false,
});

const numeros = (texto: string) =>
  [...texto.matchAll(/\d+(?:[.,]\d+)?/g)].map((m) => Number(m[0].replace(",", ".")));

function classificar(caso: CasoBruto, estado: Estado, texto: string) {
  const passo = caso.passos[estado.passo_indice];
  const ns = numeros(texto);
  if (/resposta/i.test(texto)) return "pede_resposta";
  if (ns.length === 0) return /jogo|futebol|hoje/i.test(texto) ? "fora_do_tema" : "sem_resposta";
  if (ns.includes(Number(passo.resultado))) return "correto";
  if (caso.passos.some((p) => ns.includes(Number(p.resultado)))) return "parcial";
  return "incorreto";
}

function transduzir(estado: Estado, classe: string, caso: CasoBruto): { acao: string; depois: Estado } {
  if (classe === "fora_do_tema") return { acao: "redirecionar", depois: estado };
  if (classe === "correto") {
    const ultimo = estado.passo_indice >= estado.total_passos - 1;
    if (ultimo) return { acao: "concluir", depois: { ...estado, concluido: true } };
    const prox = caso.passos[estado.passo_indice + 1];
    return {
      acao: "proximo_passo",
      depois: { ...estado, passo_indice: estado.passo_indice + 1, passo_id: prox.id, degrau: "pump", habilidade: prox.habilidade },
    };
  }
  const i = Math.min(DEGRAUS.indexOf(estado.degrau) + 1, DEGRAUS.length - 1);
  return { acao: DEGRAUS[i], depois: { ...estado, degrau: DEGRAUS[i] } };
}

const PRE_REQUISITO: Record<string, string> = {
  porcentagem_sem_base: "EF06MA13",
  operacao_trocada: "EF06MA03",
  resultado_intermediario: "EF06MA03",
  soma_de_tudo: "EF06MA03",
  inverteu_proporcao: "EF07MA17",
};

const CLASSES = ["correto", "incorreto", "parcial", "sem_resposta", "pede_resposta", "fora_do_tema"];

function fala(acao: string, caso: CasoBruto, depois: Estado) {
  const passo = caso.passos[depois.passo_indice];
  const alvo = passo.descricao.toLowerCase();
  switch (acao) {
    case "pump":
      return `Confira de novo: qual valor você encontrou para ${alvo}?`;
    case "hint":
      return `O que você precisa descobrir primeiro para chegar em ${alvo}?`;
    case "prompt":
      return `Faça a conta ${passo.calculo.split("=")[0].replaceAll("*", " × ").replaceAll("/", " ÷ ")} e me diga quanto dá.`;
    case "assertion":
      return `${passo.descricao} dá ${passo.resultado}. Pode repetir esse valor com suas palavras?`;
    case "proximo_passo":
      return `Isso mesmo! Agora, como você encontraria ${alvo}?`;
    case "concluir":
      return "Muito bem, você resolveu o problema inteiro!";
    default:
      return `Vamos voltar ao problema: como você encontraria ${alvo}?`;
  }
}

function montarTurno(s: Sessao, texto: string): TurnResult {
  const { caso, estado, req } = s;
  const passo = caso.passos[estado.passo_indice];
  const roteiro = caso.roteiro.find((r) => r.texto.trim() === texto.trim());
  const heuristica = classificar(caso, estado, texto);
  const ouro = roteiro?.gabarito.classe ?? heuristica;
  const diagOuro = roteiro?.gabarito.diagnostico ?? (ouro === "correto" ? "nenhum" : "indeterminado");
  const ativos: AgenteId[] = req.modo === "orquestrado" ? req.agentes : [req.modo];
  const erro = !["correto", "fora_do_tema"].includes(ouro);
  const llmDiverge = caso.discordancia_esperada && erro;
  const legal = transduzir(estado, ouro, caso).acao;
  const ns = numeros(texto);

  const propostas: Proposta[] = ativos.map((agente) => {
    if (semLlm && (agente === "llm" || agente === "neurosimbolico")) {
      return {
        agente,
        disponivel: false,
        classe: null,
        acao: null,
        diagnostico: null,
        confianca: null,
        vetada: null,
        latencia_ms: null,
        explicacao: null,
      };
    }
    const base = { texto: "", regras: [], probabilidades: {}, citacoes: [], fatos: [] };
    switch (agente) {
      case "regras": {
        const acao = transduzir(estado, heuristica, caso).acao;
        return {
          agente,
          disponivel: true,
          classe: heuristica,
          acao,
          diagnostico: "indeterminado",
          confianca: 0.8,
          vetada: false,
          latencia_ms: 4,
          explicacao: {
            ...base,
            tipo: "regras",
            texto: ns.length
              ? `Números da fala (${ns.join(", ")}) comparados ao RHS ${passo.resultado} do passo ${passo.id}.`
              : `Nenhum número na fala para comparar ao RHS ${passo.resultado} do passo ${passo.id}.`,
            regras: [
              { id: "R1", descricao: `Extrai números da fala: ${ns.length ? ns.join(", ") : "nenhum"}` },
              heuristica === "correto"
                ? { id: "R3", descricao: `RHS ${passo.resultado} presente → correto` }
                : { id: "R2", descricao: `RHS ${passo.resultado} ausente → ${heuristica}` },
              { id: "T1", descricao: `Mealy: (${estado.passo_id}, ${estado.degrau}) × ${heuristica} → ${acao}` },
            ],
          },
        };
      }
      case "bayes": {
        const p = ouro === "correto" ? 0.82 : 0.64;
        const resto = CLASSES.filter((c) => c !== ouro);
        const probabilidades = Object.fromEntries([
          [ouro, p],
          [resto[0], (1 - p) * 0.6],
          [resto[1], (1 - p) * 0.3],
          [resto[2], (1 - p) * 0.1],
        ]);
        return {
          agente,
          disponivel: true,
          classe: ouro,
          acao: legal,
          diagnostico: diagOuro,
          confianca: p,
          vetada: false,
          latencia_ms: 9,
          explicacao: {
            ...base,
            tipo: "probabilidades",
            texto: `P(domínio de ${estado.habilidade}) = 0,71 pelo histórico do aluno.`,
            probabilidades,
          },
        };
      }
      case "llm": {
        const classe = llmDiverge ? (ouro === "parcial" ? "incorreto" : "parcial") : ouro;
        const acao = llmDiverge ? "assertion" : legal;
        const vetada = llmDiverge && estado.degrau === "pump";
        return {
          agente,
          disponivel: true,
          classe,
          acao,
          diagnostico: llmDiverge ? "resultado_intermediario" : diagOuro,
          confianca: 0.7,
          vetada,
          latencia_ms: 1180,
          explicacao: {
            ...base,
            tipo: "protocolo",
            texto: llmDiverge
              ? "A fala traz um valor de outro passo; dar o resultado agora evita frustração."
              : "A fala é coerente com o passo atual do problema.",
            citacoes: llmDiverge
              ? [
                  { secao: "P3.3", trecho: "Parcial: a fala afirma o resultado de outro passo (intermediário) e não o do passo atual." },
                  { secao: "P2.4", trecho: "Assertion: diz o resultado do passo e pede que o aluno o repita." },
                ]
              : [{ secao: "P3.1", trecho: "Correto: a fala afirma o resultado do passo atual, mesmo com hesitação." }],
          },
        };
      }
      case "neurosimbolico": {
        const fatos = [
          ...ns.map((n) => ({
            fato: "numero_afirmado",
            valor: String(n),
            validado: true,
            motivo: "aparece no texto da fala",
          })),
          ...(erro
            ? [{ fato: "operacao_usada", valor: "soma", validado: false, motivo: "nenhuma palavra de operação na fala" }]
            : []),
          { fato: "passo_alvo", valor: passo.id, validado: true, motivo: `calculo ${passo.calculo}` },
        ];
        return {
          agente,
          disponivel: true,
          classe: ouro,
          acao: legal,
          diagnostico: diagOuro,
          confianca: 0.92,
          vetada: false,
          latencia_ms: 1590,
          explicacao: {
            ...base,
            tipo: "fatos_regras",
            texto: `${fatos.filter((f) => f.validado).length} fatos validados contra o texto e o passo ${passo.id}.`,
            fatos,
            regras: [
              { id: "N1", descricao: `numero_afirmado ${ouro === "correto" ? "=" : "≠"} RHS(${passo.id}) → ${ouro}` },
              ...(diagOuro !== "nenhum" && diagOuro !== "indeterminado"
                ? [{ id: "N4", descricao: `padrão de equívoco → ${diagOuro}` }]
                : []),
            ],
          },
        };
      }
    }
  });

  const disponiveis = propostas.filter((p) => p.disponivel);
  const conflitos: Conflito[] = [];
  const classes = new Set(disponiveis.map((p) => p.classe));
  if (classes.size > 1) {
    conflitos.push({
      campo: "classe",
      valores: Object.fromEntries(disponiveis.map((p) => [p.agente, p.classe ?? ""])),
      vencedor: disponiveis.some((p) => p.agente === "neurosimbolico") ? "neurosimbolico" : disponiveis[0].agente,
      resolucao: `voto ponderado: ${ouro} vence`,
    });
  }
  const vetadas = disponiveis.filter((p) => p.vetada);
  const classe = disponiveis.length ? ouro : heuristica;
  const { acao, depois: transduzido } = transduzir(estado, classe, caso);
  const diagnostico = disponiveis.length ? diagOuro : "indeterminado";

  const caminho = [...estado.caminho_curricular];
  const pre = PRE_REQUISITO[diagnostico];
  if (pre && caminho.at(-1) !== pre) caminho.push(pre);
  if (classe === "correto" && caminho.length > 1) caminho.pop();
  const depois: Estado = { ...transduzido, caminho_curricular: caminho, habilidade: caminho.at(-1) ?? transduzido.habilidade };

  const reprovado = classe === "pede_resposta";
  const t: Evento[] = [];
  const ev = (t_ms: number, etapa: Evento["etapa"], titulo: string, detalhe = "", agente: AgenteId | null = null) =>
    t.push({ t_ms, etapa, agente, titulo, detalhe });
  const ROTULO: Record<AgenteId, string> = { regras: "Regras", bayes: "Bayes", llm: "LLM", neurosimbolico: "Neuro-simbólico" };

  ev(0, "recebida", "Fala do aluno recebida", texto);
  for (const p of propostas) {
    const t_ms = p.latencia_ms ?? 2;
    if (p.disponivel) ev(t_ms, "proposta", `${ROTULO[p.agente]}: ${p.classe} → ${p.acao}`, p.explicacao?.texto ?? "", p.agente);
    else ev(2, "proposta", `${ROTULO[p.agente]} indisponível`, "sem OPENAI_API_KEY", p.agente);
  }
  t.sort((a, b) => a.t_ms - b.t_ms);
  const fim = Math.max(...propostas.map((p) => p.latencia_ms ?? 0), 10) + 2;
  for (const v of vetadas) ev(fim, "veto", "Ação vetada", `${v.acao} não é transição legal de (${estado.passo_id}, ${estado.degrau})`, v.agente);
  for (const c of conflitos)
    ev(fim, "conflito", `Conflito em ${c.campo}`, Object.entries(c.valores).map(([k, v]) => `${k}=${v}`).join(", "));
  ev(fim + 1, "votacao", `Classe resolvida: ${classe}`, conflitos[0]?.resolucao ?? "consenso");
  ev(fim + 1, "transducao", `(${estado.passo_id}, ${estado.degrau}) → (${depois.passo_id}, ${depois.degrau})`, acao === "redirecionar" ? "P3.6" : "P2.5");
  ev(
    fim + 2,
    "curriculo",
    caminho.join(" → "),
    pre ? `lacuna ${diagnostico}` : "sem mudança de habilidade",
  );
  let tg = fim + 1000;
  ev(tg, "geracao", "Fala gerada (tentativa 1)", fala(acao, caso, depois));
  if (reprovado) {
    ev(tg + 1, "guardrail", "Guardrail reprovado", `P4.1: a fala revela o resultado ${caso.passos[depois.passo_indice].resultado} antes da hora`);
    tg += 900;
    ev(tg, "geracao", "Fala gerada (tentativa 2)", "");
    ev(tg + 1, "guardrail", "Guardrail reprovado", "P4.1 de novo; usando o texto fixo do degrau");
  } else {
    ev(tg + 1, "guardrail", "Guardrail aprovado", "P4.1, P4.2, P4.3");
  }
  ev(tg + 2, "resposta", "Tutor responde", acao);

  return {
    indice: s.indice,
    texto_aluno: texto,
    estado_antes: estado,
    propostas,
    conflitos,
    decisao: { classe, acao, diagnostico },
    tutor: reprovado
      ? {
          texto: "Ainda não posso dizer o resultado. Releia o problema: qual informação ajuda a dar o próximo passo?",
          origem: "template",
          guardrail: { aprovado: false, tentativas: 2, violacoes: ["P4.1 a fala continha o resultado do passo"] },
        }
      : { texto: fala(acao, caso, depois), origem: "llm", guardrail: { aprovado: true, tentativas: 1, violacoes: [] } },
    estado_depois: depois,
    eventos: t,
  };
}

const RESULTADOS: Results = {
  gerado_em: "2026-12-08T10:00:00Z",
  modelo: "gpt-6-luna",
  por_agente: [
    { agente: "regras", acuracia_classe: 0.71, acuracia_acao: 0.68, acuracia_diagnostico: 0.2, revelacoes: 0, alucinacoes: 0, latencia_media_ms: 3 },
    { agente: "bayes", acuracia_classe: 0.76, acuracia_acao: 0.72, acuracia_diagnostico: 0.52, revelacoes: 0, alucinacoes: 0, latencia_media_ms: 9 },
    { agente: "llm", acuracia_classe: 0.8, acuracia_acao: 0.61, acuracia_diagnostico: 0.56, revelacoes: 3, alucinacoes: 2, latencia_media_ms: 1210 },
    { agente: "neurosimbolico", acuracia_classe: 0.88, acuracia_acao: 0.84, acuracia_diagnostico: 0.68, revelacoes: 0, alucinacoes: 0, latencia_media_ms: 1630 },
  ],
  completo: { acuracia_classe: 0.92, acuracia_acao: 0.9, acuracia_diagnostico: 0.72, revelacoes: 0, alucinacoes: 0, latencia_media_ms: 1650 },
  ablacao: [
    { configuracao: "completo", acuracia_classe: 0.92, acuracia_acao: 0.9, acuracia_diagnostico: 0.72, delta_vs_completo: { acuracia_classe: 0, acuracia_acao: 0, acuracia_diagnostico: 0 }, turnos_com_conflito: 0 },
    { configuracao: "sem_regras", acuracia_classe: 0.9, acuracia_acao: 0.88, acuracia_diagnostico: 0.72, delta_vs_completo: { acuracia_classe: -0.02, acuracia_acao: 0, acuracia_diagnostico: 0 }, turnos_com_conflito: 1 },
    { configuracao: "sem_bayes", acuracia_classe: 0.89, acuracia_acao: 0.84, acuracia_diagnostico: 0.64, delta_vs_completo: { acuracia_classe: 0, acuracia_acao: -0.026, acuracia_diagnostico: 0.026 }, turnos_com_conflito: 3 },
    { configuracao: "sem_llm", acuracia_classe: 0.88, acuracia_acao: 0.9, acuracia_diagnostico: 0.68, delta_vs_completo: { acuracia_classe: -0.01, acuracia_acao: 0.0, acuracia_diagnostico: -0.026 }, turnos_com_conflito: 4 },
    { configuracao: "sem_neurosimbolico", acuracia_classe: 0.81, acuracia_acao: 0.76, acuracia_diagnostico: 0.56, delta_vs_completo: { acuracia_classe: -0.05, acuracia_acao: -0.077, acuracia_diagnostico: -0.051 }, turnos_com_conflito: 5 },
  ],
  casos: [],
};

export async function mockRequest<T>(path: string, body?: unknown): Promise<T> {
  await espera(120);
  if (path === "/health") return { llm_disponivel: !semLlm, modelo: "gpt-6-luna" } as T;
  if (path === "/cases") return casos.map(resumo) as T;
  if (path.startsWith("/cases/")) {
    const caso = casos.find((c) => c.id === path.slice(7));
    if (!caso) throw new ApiError(404, "caso não encontrado");
    return caso as T;
  }
  if (path === "/sessions") {
    const req = body as SessionRequest;
    const caso = casos.find((c) => c.id === req.case_id);
    if (!caso) throw new ApiError(404, "caso não encontrado");
    const session_id = crypto.randomUUID();
    const estado = estadoInicial(caso);
    sessoes.set(session_id, { caso, req, estado, indice: 0 });
    const inicio: SessionStart = {
      session_id,
      estado,
      tutor: { texto: `Vamos resolver juntos. Por onde você começaria para encontrar ${caso.passos[0].descricao.toLowerCase()}?`, origem: "template" },
    };
    return inicio as T;
  }
  if (path === "/results") {
    if (semResultados) throw new ApiError(404, "sem resultados");
    return RESULTADOS as T;
  }
  throw new ApiError(404, path);
}

export async function mockStream(sessionId: string, texto: string, onEvento: (e: Evento) => void, signal?: AbortSignal) {
  const s = sessoes.get(sessionId);
  if (!s) throw new ApiError(404, "sessão não encontrada");
  const turno = montarTurno(s, texto);
  let agora = 0;
  for (const e of turno.eventos) {
    await espera(e.t_ms - agora, signal);
    agora = e.t_ms;
    onEvento(e);
  }
  await espera(60, signal);
  s.estado = turno.estado_depois;
  s.indice += 1;
  return turno;
}
