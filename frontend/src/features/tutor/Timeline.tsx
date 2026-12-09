import { ShieldAlert } from "lucide-react";
import { useEffect, useRef } from "react";
import type { Evento } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { AGENTE, ETAPA, tempo } from "@/lib/labels";
import { cn } from "@/lib/utils";

export type GrupoTurno = { indice: number; texto: string; eventos: Evento[]; aoVivo: boolean };

type TimelineProps = {
  grupos: GrupoTurno[];
  selecionado: number | null;
  onSelecionar: (indice: number) => void;
};

export function Timeline({ grupos, selecionado, onSelecionar }: TimelineProps) {
  const fim = useRef<HTMLLIElement>(null);
  const total = grupos.reduce((n, g) => n + g.eventos.length, 0);

  // Follow the stream as events arrive; the scroll position lives in the DOM, not in React.
  useEffect(() => {
    fim.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [total]);

  return (
    <ol className="flex flex-col gap-3 px-4 pb-4">
      {grupos.map((g) => {
        const ativo = selecionado === g.indice;
        return (
          <li key={g.indice} className="snap-start">
            <div className="sticky top-0 z-20 -mx-4 h-12 bg-card px-4 pb-3">
            <button
              type="button"
              onClick={() => onSelecionar(g.indice)}
              aria-pressed={ativo}
              className={cn(
                "flex w-full items-center gap-2 rounded-lg border bg-card px-2.5 py-1.5 text-left outline-none transition-colors focus-visible:ring-3 focus-visible:ring-ring/50",
                ativo ? "border-foreground/50 bg-accent" : "border-border hover:bg-muted",
              )}
            >
              <span className="shrink-0 font-heading text-sm font-bold whitespace-nowrap tabular-nums">Fala {g.indice + 1}</span>
              <span className="truncate text-sm text-muted-foreground">“{g.texto || "…"}”</span>
              {g.aoVivo && (
                <Badge variant="outline" className="ml-auto shrink-0">
                  ao vivo
                </Badge>
              )}
            </button>
            </div>
            <ul className="flex flex-col">
              {g.eventos.map((e, i) => (
                <EventoLinha key={`${g.indice}-${i}-${e.etapa}-${e.agente ?? ""}`} evento={e} />
              ))}
            </ul>
          </li>
        );
      })}
      <li ref={fim} aria-hidden className="h-0" />
    </ol>
  );
}

function EventoLinha({ evento: e }: { evento: Evento }) {
  const falhaGuardrail = e.etapa === "guardrail" && /reprovad/i.test(e.titulo);
  const Icone = falhaGuardrail ? ShieldAlert : e.agente && e.etapa === "proposta" ? AGENTE[e.agente].icone : ETAPA[e.etapa].icone;
  const destaque = e.etapa === "veto" || falhaGuardrail ? "veto" : e.etapa === "conflito" ? "conflito" : null;
  return (
    <li
      className={cn(
        // Snapping each row to just below the sticky turn header keeps a half-scrolled row from peeking under it.
        "grid animate-in snap-start scroll-mt-12 grid-cols-[52px_22px_1fr] items-start gap-2 rounded-md px-1.5 py-1 fade-in slide-in-from-bottom-1 duration-300",
        destaque === "veto" && "bg-veto/10",
        destaque === "conflito" && "bg-conflito/10",
      )}
    >
      <span className="pt-0.5 text-right text-xs tabular-nums text-muted-foreground">{tempo(e.t_ms)}</span>
      <Icone
        className={cn(
          "mt-0.5 size-4",
          e.agente ? AGENTE[e.agente].texto : "text-muted-foreground",
          destaque === "veto" && "text-veto",
          destaque === "conflito" && "text-conflito",
        )}
        aria-hidden
      />
      <span className="min-w-0">
        <span
          className={cn(
            "block text-sm font-semibold leading-snug",
            destaque === "veto" && "text-veto",
            destaque === "conflito" && "text-conflito",
          )}
        >
          {e.agente && !e.titulo.startsWith(AGENTE[e.agente].curto) && !e.titulo.startsWith(AGENTE[e.agente].nome)
            ? `${AGENTE[e.agente].curto}: `
            : ""}
          {e.titulo}
        </span>
        {e.detalhe && <span className="block truncate text-xs text-muted-foreground" title={e.detalhe}>{e.detalhe}</span>}
      </span>
    </li>
  );
}
