import { Ban, Check, CircleSlash, Quote, X } from "lucide-react";
import type { AgenteId, Explicacao, Proposta } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Empty, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { AGENTE, percent, rotulo } from "@/lib/labels";
import { cn } from "@/lib/utils";

type AgentDetailProps = { agente: AgenteId; proposta: Proposta | undefined; ativo: boolean };

export function AgentDetail({ agente, proposta, ativo }: AgentDetailProps) {
  const v = AGENTE[agente];
  const Icone = v.icone;

  if (!ativo || !proposta || !proposta.disponivel || !proposta.explicacao) {
    const indisponivel = proposta?.disponivel === false;
    return (
      <Empty className="h-full border-0">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            {indisponivel || !ativo ? <CircleSlash /> : <Icone className={v.texto} />}
          </EmptyMedia>
          <EmptyTitle>{!ativo ? `${v.nome} desligado` : indisponivel ? `${v.nome} indisponível` : `${v.nome} sem proposta`}</EmptyTitle>
        </EmptyHeader>
      </Empty>
    );
  }

  const ex = proposta.explicacao;
  return (
    <div className="flex flex-col gap-3 px-4 pb-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant="outline" className="text-sm">
          {rotulo(proposta.classe)}
        </Badge>
        <span className="text-muted-foreground">→</span>
        <Badge variant="outline" className={cn("text-sm", proposta.vetada && "border-veto text-veto line-through")}>
          {rotulo(proposta.acao)}
        </Badge>
        {proposta.vetada && (
          <Badge className="bg-veto text-background">
            <Ban /> vetada
          </Badge>
        )}
        <span className="ml-auto text-sm tabular-nums text-muted-foreground">
          {percent(proposta.confianca ?? 0)} · {rotulo(proposta.diagnostico)}
        </span>
      </div>
      {ex.texto && <p className="text-[15px] leading-snug">{ex.texto}</p>}
      <Corpo ex={ex} agente={agente} />
    </div>
  );
}

function Corpo({ ex, agente }: { ex: Explicacao; agente: AgenteId }) {
  const v = AGENTE[agente];
  switch (ex.tipo) {
    case "probabilidades": {
      const linhas = Object.entries(ex.probabilidades).sort((a, b) => b[1] - a[1]);
      return (
        <dl className="grid grid-cols-[minmax(110px,auto)_1fr_44px] items-center gap-x-3 gap-y-2">
          {linhas.map(([nome, p]) => (
            <div key={nome} className="contents">
              <dt className="text-sm">{rotulo(nome)}</dt>
              <dd className="h-2.5 overflow-hidden rounded-full bg-muted">
                <div className={cn("h-full rounded-full transition-[width] duration-700", v.fundo)} style={{ width: `${p * 100}%` }} />
              </dd>
              <dd className="text-right text-sm font-semibold tabular-nums">{percent(p)}</dd>
            </div>
          ))}
        </dl>
      );
    }
    case "protocolo":
      return (
        <ul className="flex flex-col gap-2">
          {ex.citacoes.map((c) => (
            <li key={c.secao} className={cn("flex gap-2 rounded-lg border-l-4 py-1.5 pr-2 pl-3", v.borda, v.suave)}>
              <Quote className={cn("mt-0.5 size-4 shrink-0", v.texto)} aria-hidden />
              <div>
                <div className="font-heading text-sm font-bold">{c.secao}</div>
                <blockquote className="text-sm leading-snug">{c.trecho}</blockquote>
              </div>
            </li>
          ))}
        </ul>
      );
    case "fatos_regras":
      return (
        <>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Fato</TableHead>
                <TableHead>Valor</TableHead>
                <TableHead>Validação</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {ex.fatos.map((f) => (
                <TableRow key={`${f.fato}-${f.valor}`}>
                  <TableCell className="font-medium">{rotulo(f.fato)}</TableCell>
                  <TableCell className="tabular-nums">{f.valor}</TableCell>
                  <TableCell className="whitespace-normal">
                    <span className={cn("inline-flex items-center gap-1 font-semibold", f.validado ? "text-ok" : "text-veto")}>
                      {f.validado ? <Check className="size-4" aria-hidden /> : <X className="size-4" aria-hidden />}
                      {f.validado ? "validado" : "rejeitado"}
                    </span>
                    <span className="block text-xs text-muted-foreground">{f.motivo}</span>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <Regras regras={ex.regras} agente={agente} />
        </>
      );
    default:
      return <Regras regras={ex.regras} agente={agente} />;
  }
}

function Regras({ regras, agente }: { regras: Explicacao["regras"]; agente: AgenteId }) {
  if (!regras.length) return null;
  return (
    <ol className="flex flex-col gap-1.5">
      {regras.map((r) => (
        <li key={r.id} className="flex items-baseline gap-2.5 text-sm">
          <span className={cn("rounded-md px-1.5 py-0.5 font-heading text-xs font-bold", AGENTE[agente].suave, AGENTE[agente].texto)}>
            {r.id}
          </span>
          {r.descricao}
        </li>
      ))}
    </ol>
  );
}
