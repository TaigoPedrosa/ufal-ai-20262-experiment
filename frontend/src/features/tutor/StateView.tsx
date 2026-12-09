import { CircleCheckBig } from "lucide-react";
import { Fragment } from "react";
import { DEGRAUS, type Estado, type Passo } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { cn } from "@/lib/utils";

type StateViewProps = { passos: Passo[]; estado: Estado | undefined; caminho: Estado[] };

export function StateView({ passos, estado, caminho }: StateViewProps) {
  const visitado = new Set(caminho.map((e) => `${e.passo_id}:${e.degrau}`));
  const atual = estado && !estado.concluido ? `${estado.passo_id}:${estado.degrau}` : null;

  return (
    <div className="flex flex-col gap-4 px-4 pb-4">
      <div
        role="group"
        aria-label="Passo × degrau"
        className="grid items-center gap-1.5"
        style={{ gridTemplateColumns: `auto repeat(${DEGRAUS.length}, minmax(0, 1fr))` }}
      >
        <span />
        {DEGRAUS.map((d) => (
          <span key={d} className="text-center text-xs font-semibold text-muted-foreground">
            {d}
          </span>
        ))}
        {passos.map((p) => (
          <Fragment key={p.id}>
            <span className="pr-1 font-heading text-sm font-bold" title={p.descricao}>
              {p.id}
            </span>
            {DEGRAUS.map((d) => {
              const k = `${p.id}:${d}`;
              const eAtual = k === atual;
              const passou = visitado.has(k);
              return (
                <span
                  key={k}
                  role="img"
                  aria-label={`${p.id} ${d}${eAtual ? " atual" : passou ? " visitado" : ""}`}
                  aria-current={eAtual ? "step" : undefined}
                  className={cn(
                    "h-8 rounded-md border transition-colors duration-300",
                    eAtual
                      ? "border-foreground bg-primary shadow-[0_0_0_4px_color-mix(in_oklab,var(--foreground)_15%,transparent)]"
                      : passou
                        ? "border-foreground/30 bg-foreground/15"
                        : "border-border bg-background",
                  )}
                />
              );
            })}
          </Fragment>
        ))}
      </div>

      {estado?.concluido && (
        <Badge className="self-start bg-ok text-background">
          <CircleCheckBig /> concluído
        </Badge>
      )}

      <Breadcrumb>
        <BreadcrumbList>
          {(estado?.caminho_curricular ?? []).map((cod, i, todos) => (
            <Fragment key={`${cod}-${i}`}>
              {i > 0 && <BreadcrumbSeparator />}
              <BreadcrumbItem>
                {i === todos.length - 1 ? (
                  <BreadcrumbPage className="rounded-md bg-muted px-2 py-0.5 font-heading font-bold">{cod}</BreadcrumbPage>
                ) : (
                  <span className="text-sm">{cod}</span>
                )}
              </BreadcrumbItem>
            </Fragment>
          ))}
        </BreadcrumbList>
      </Breadcrumb>
    </div>
  );
}
