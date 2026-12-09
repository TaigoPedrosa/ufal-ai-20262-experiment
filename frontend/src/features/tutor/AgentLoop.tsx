import { Ban, CircleSlash, PowerOff } from "lucide-react";
import { AGENTES, type AgenteId, type Etapa } from "@/api/types";
import { Spinner } from "@/components/ui/spinner";
import { AGENTE, ETAPA, percent, rotulo } from "@/lib/labels";
import { cn } from "@/lib/utils";
import { analisar, depoisDe, rotularSeta, type Status, type Vista } from "./vista";

type AgentLoopProps = {
  vista: Vista | null;
  ativos: AgenteId[];
  selecionado: AgenteId | null;
  onSelecionar: (agente: AgenteId) => void;
};

// Coordinates in a 1000×400 viewBox; nodes are placed with the same numbers as percentages.
const FALA = { x: 70, y: 200 };
const AGENTE_Y: Record<AgenteId, number> = { regras: 52, bayes: 150, llm: 250, neurosimbolico: 348 };
const AGENTE_X = 305;
const ETAPAS_POS: { etapa: Etapa; x: number; y: number }[] = [
  { etapa: "veto", x: 535, y: 200 },
  { etapa: "votacao", x: 680, y: 64 },
  { etapa: "transducao", x: 680, y: 200 },
  { etapa: "curriculo", x: 680, y: 336 },
  { etapa: "geracao", x: 880, y: 336 },
  { etapa: "guardrail", x: 880, y: 200 },
  { etapa: "resposta", x: 880, y: 64 },
];

const curva = (a: { x: number; y: number }, b: { x: number; y: number }) => {
  const mx = (a.x + b.x) / 2;
  return `M${a.x} ${a.y} C${mx} ${a.y},${mx} ${b.y},${b.x} ${b.y}`;
};

function Aresta({ d, status, alerta }: { d: string; status: Status; alerta?: boolean }) {
  return (
    <path
      d={d}
      fill="none"
      vectorEffect="non-scaling-stroke"
      strokeWidth={status === "feito" ? 2.5 : 2}
      className={cn(
        "transition-[stroke] duration-300",
        status === "feito" ? (alerta ? "stroke-conflito" : "stroke-foreground/70") : "stroke-border",
        status === "ativo" && "flow-dash stroke-foreground",
      )}
    />
  );
}

export function AgentLoop({ vista, ativos, selecionado, onSelecionar }: AgentLoopProps) {
  const a = analisar(vista, ativos);
  const statusAgente = (ag: AgenteId): Status => {
    if (!vista || a.indisponivel(ag)) return "ocioso";
    if (a.eventoProposta(ag) || a.status("veto") === "feito") return "feito";
    return vista.aoVivo ? "ativo" : "ocioso";
  };
  const pos = Object.fromEntries(ETAPAS_POS.map((p) => [p.etapa, p])) as unknown as Record<Etapa, { x: number; y: number }>;
  const cadeia: Etapa[] = ["votacao", "transducao", "curriculo", "geracao", "guardrail", "resposta"];

  const valor = (etapa: Etapa): string | undefined => {
    const e = a.ultimoDe(etapa);
    if (etapa === "veto") {
      if (a.vetos.length) return `${a.vetos.length} vetada${a.vetos.length > 1 ? "s" : ""}`;
      return a.status("veto") === "feito" ? "nenhuma" : undefined;
    }
    if (!e) return undefined;
    switch (etapa) {
      case "votacao":
        return rotulo(depoisDe(e.titulo, ":").split("→")[0].trim());
      case "transducao":
        return depoisDe(e.titulo, "→");
      case "curriculo":
        return depoisDe(e.titulo, "→");
      case "geracao":
        return depoisDe(e.titulo, "(").replace(")", "");
      case "guardrail":
        return a.guardrailFalhou ? "reprovado" : "aprovado";
      case "resposta":
        return rotulo(vista?.turno?.decisao.acao ?? e.detalhe);
      default:
        return e.titulo;
    }
  };

  return (
    <div className="graph-paper relative h-full min-h-[340px] w-full overflow-hidden rounded-xl">
      <svg viewBox="0 0 1000 400" preserveAspectRatio="none" className="absolute inset-0 size-full" aria-hidden="true">
        {AGENTES.map((ag) => (
          <Aresta key={`in-${ag}`} d={curva(FALA, { x: AGENTE_X, y: AGENTE_Y[ag] })} status={ativos.includes(ag) ? statusAgente(ag) : "ocioso"} />
        ))}
        {AGENTES.map((ag) => (
          <Aresta
            key={`out-${ag}`}
            d={curva({ x: AGENTE_X, y: AGENTE_Y[ag] }, pos.veto)}
            status={ativos.includes(ag) && a.eventoProposta(ag) && !a.indisponivel(ag) ? a.status("veto") === "feito" ? "feito" : vista?.aoVivo ? "ativo" : "feito" : "ocioso"}
            alerta={a.vetado(ag)}
          />
        ))}
        <Aresta d={curva(pos.veto, pos.votacao)} status={a.status("votacao")} />
        {cadeia.slice(1).map((etapa, i) => (
          <Aresta key={etapa} d={curva(pos[cadeia[i]], pos[etapa])} status={a.status(etapa)} />
        ))}
      </svg>

      <EtapaNo x={FALA.x} y={FALA.y} etapa="recebida" status={a.status("recebida")} valor={vista?.texto} />

      {AGENTES.map((ag) => (
        <AgenteNo
          key={ag}
          agente={ag}
          ativo={ativos.includes(ag)}
          status={statusAgente(ag)}
          analise={a}
          selecionado={selecionado === ag}
          onSelecionar={() => onSelecionar(ag)}
        />
      ))}

      {ETAPAS_POS.map(({ etapa, x, y }) => (
        <EtapaNo
          key={etapa}
          x={x}
          y={y}
          etapa={etapa}
          status={a.status(etapa)}
          valor={valor(etapa)}
          alerta={
            (etapa === "votacao" && a.conflitos.length > 0) ||
            (etapa === "veto" && a.vetos.length > 0) ||
            (etapa === "guardrail" && a.guardrailFalhou)
          }
          piscar={etapa === "votacao" && a.conflitos.length > 0}
          rotuloAlerta={etapa === "votacao" && a.conflitos.length > 0 ? `${a.conflitos.length} conflito${a.conflitos.length > 1 ? "s" : ""}` : undefined}
        />
      ))}
    </div>
  );
}

type EtapaNoProps = {
  x: number;
  y: number;
  etapa: Etapa;
  status: Status;
  valor?: string;
  alerta?: boolean;
  piscar?: boolean;
  rotuloAlerta?: string;
};

function EtapaNo({ x, y, etapa, status, valor, alerta, piscar, rotuloAlerta }: EtapaNoProps) {
  const { nome, icone: Icone } = ETAPA[etapa];
  const vermelho = alerta && etapa !== "votacao";
  return (
    <div
      className={cn(
        "absolute flex w-[136px] -translate-x-1/2 -translate-y-1/2 flex-col gap-0.5 rounded-xl border-2 bg-card px-3 py-2 transition-[border-color,box-shadow,opacity] duration-300",
        status === "ocioso" && "border-border",
        status === "pendente" && "border-border opacity-60",
        status === "ativo" && "border-foreground shadow-[0_0_0_5px_color-mix(in_oklab,var(--foreground)_14%,transparent)]",
        status === "feito" && "border-foreground/60",
        alerta && (vermelho ? "border-veto" : "border-conflito"),
        piscar && "conflict-flash",
      )}
      style={{ left: `${x / 10}%`, top: `${y / 4}%` }}
    >
      <div className="flex items-center gap-1.5 font-heading text-[15px] font-semibold">
        {status === "ativo" ? <Spinner className="size-4" /> : <Icone className={cn("size-4", alerta && (vermelho ? "text-veto" : "text-conflito"))} aria-hidden />}
        {nome}
      </div>
      {rotuloAlerta && <div className="text-[13px] font-bold text-conflito">{rotuloAlerta}</div>}
      <div className={cn("truncate text-[13px] text-muted-foreground", vermelho && "font-bold text-veto")} title={valor}>
        {valor ?? " "}
      </div>
    </div>
  );
}

type AgenteNoProps = {
  agente: AgenteId;
  ativo: boolean;
  status: Status;
  analise: ReturnType<typeof analisar>;
  selecionado: boolean;
  onSelecionar: () => void;
};

function AgenteNo({ agente, ativo, status, analise, selecionado, onSelecionar }: AgenteNoProps) {
  const v = AGENTE[agente];
  const Icone = v.icone;
  const proposta = analise.proposta(agente);
  const evento = analise.eventoProposta(agente);
  const indisponivel = analise.indisponivel(agente);
  const vetado = analise.vetado(agente);
  const resumo = proposta?.disponivel
    ? `${rotulo(proposta.classe)} → ${rotulo(proposta.acao)}`
    : evento && !indisponivel
      ? rotularSeta(depoisDe(evento.titulo, ":"), rotulo)
      : undefined;

  return (
    <button
      type="button"
      onClick={onSelecionar}
      disabled={!ativo}
      aria-pressed={selecionado}
      aria-label={`${v.nome}${resumo ? `: ${resumo}` : ""}`}
      className={cn(
        "absolute flex h-[22%] w-[27%] -translate-y-1/2 flex-col justify-center gap-1 rounded-xl border-2 border-l-[6px] bg-card px-3 text-left outline-none transition-[border-color,box-shadow,opacity,transform] duration-300 focus-visible:ring-4 focus-visible:ring-ring/50",
        v.borda,
        !ativo || indisponivel ? "border-dashed [&>*]:opacity-50" : "hover:-translate-y-[calc(50%+2px)]",
        status === "ativo" && !indisponivel && "shadow-[0_0_0_5px_color-mix(in_oklab,currentColor_16%,transparent)]",
        selecionado && "ring-4 ring-ring/40",
        vetado && "border-veto",
      )}
      style={{ left: "17.5%", top: `${AGENTE_Y[agente] / 4}%` }}
    >
      <div className={cn("flex items-center gap-1.5 font-heading text-[15px] font-bold", v.texto)}>
        <Icone className="size-4" aria-hidden />
        {v.nome}
        <span className="ml-auto flex items-center gap-1 text-xs font-semibold text-muted-foreground">
          {status === "ativo" && !indisponivel && ativo && <Spinner className="size-3.5" />}
          {proposta?.latencia_ms != null && proposta.disponivel && `${proposta.latencia_ms} ms`}
        </span>
      </div>
      {!ativo ? (
        <div className="flex items-center gap-1 text-sm text-muted-foreground">
          <PowerOff className="size-3.5" aria-hidden /> desligado
        </div>
      ) : indisponivel ? (
        <div className="flex items-center gap-1 text-sm text-muted-foreground">
          <CircleSlash className="size-3.5" aria-hidden /> indisponível
        </div>
      ) : (
        <>
          <div className="flex items-center gap-2 text-base font-bold leading-tight">
            <span className={cn("truncate", vetado && "line-through decoration-veto decoration-2")}>{resumo ?? " "}</span>
            {vetado && (
              <span className="flex shrink-0 items-center gap-1 rounded-full bg-veto/15 px-1.5 text-xs font-bold text-veto">
                <Ban className="size-3" aria-hidden />
                vetada
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
              <div
                className={cn("h-full rounded-full transition-[width] duration-500", v.fundo)}
                style={{ width: `${(proposta?.confianca ?? 0) * 100}%` }}
              />
            </div>
            <span className="w-9 text-right text-xs font-semibold tabular-nums text-muted-foreground">
              {proposta?.confianca != null ? percent(proposta.confianca) : ""}
            </span>
          </div>
        </>
      )}
    </button>
  );
}
