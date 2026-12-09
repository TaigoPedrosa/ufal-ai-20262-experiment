import { AGENTES, type CaseSummary } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Select, SelectContent, SelectItem, SelectTrigger } from "@/components/ui/select";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { AGENTE, DIFICULDADE_LABEL } from "@/lib/labels";
import { cn } from "@/lib/utils";
import type { Config } from "./useTutorSession";

type ControlsProps = {
  casos: CaseSummary[];
  caseId: string | undefined;
  onCaso: (id: string) => void;
  config: Config;
  onConfig: (c: Config) => void;
};

const DIFICULDADE_COR = {
  facil: "border-ok/50 text-ok",
  ambiguo: "border-conflito/50 text-conflito",
  dados_faltantes: "border-veto/50 text-veto",
} as const;

function Codigos({ c }: { c: CaseSummary }) {
  return (
    <span className="flex items-center gap-1.5">
      <Badge variant="outline" className={DIFICULDADE_COR[c.dificuldade]}>
        {DIFICULDADE_LABEL[c.dificuldade]}
      </Badge>
      <Badge variant="secondary">{c.descritor_saeb}</Badge>
      <Badge variant="secondary">{c.habilidade_bncc}</Badge>
    </span>
  );
}

export function Controls({ casos, caseId, onCaso, config, onConfig }: ControlsProps) {
  const atual = casos.find((c) => c.id === caseId);
  const unico = config.modo === "unico";

  return (
    <div className="flex flex-wrap items-center gap-3">
      <Select value={caseId ?? null} onValueChange={(v) => v && onCaso(v)}>
        <SelectTrigger aria-label="Caso" className="h-11 min-w-[400px] max-w-[520px] flex-1 gap-3 rounded-xl bg-card px-3 text-base">
          {atual ? (
            <span className="flex flex-1 items-center gap-2.5 text-left">
              <span className="font-heading font-bold tabular-nums text-muted-foreground">{atual.id}</span>
              <span className="truncate font-semibold">{atual.titulo}</span>
              <span className="ml-auto">
                <Codigos c={atual} />
              </span>
            </span>
          ) : (
            <span className="flex-1" />
          )}
        </SelectTrigger>
        <SelectContent className="min-w-[480px]">
          {casos.map((c) => (
            <SelectItem key={c.id} value={c.id} className="py-2">
              <span className="w-8 font-heading font-bold tabular-nums text-muted-foreground">{c.id}</span>
              <span className="flex-1 font-semibold">{c.titulo}</span>
              <Codigos c={c} />
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <ToggleGroup
        aria-label="Modo"
        value={[config.modo]}
        onValueChange={(v: string[]) => {
          const modo = v[0] as Config["modo"] | undefined;
          if (!modo || modo === config.modo) return;
          onConfig(modo === "unico" ? { modo, agentes: [config.agentes[0] ?? "regras"] } : { modo, agentes: [...AGENTES] });
        }}
        variant="outline"
        spacing={0}
        className="rounded-xl bg-card"
      >
        <ToggleGroupItem value="orquestrado" className="h-11 px-4 text-[15px] aria-pressed:bg-primary aria-pressed:text-primary-foreground">
          Orquestrado
        </ToggleGroupItem>
        <ToggleGroupItem value="unico" className="h-11 px-4 text-[15px] aria-pressed:bg-primary aria-pressed:text-primary-foreground">
          Agente único
        </ToggleGroupItem>
      </ToggleGroup>

      <ToggleGroup
        aria-label="Agentes"
        multiple={!unico}
        value={config.agentes}
        onValueChange={(v: string[]) => {
          const agentes = unico ? AGENTES.filter((a) => a === v.at(-1)) : AGENTES.filter((a) => v.includes(a));
          if (agentes.length) onConfig({ ...config, agentes });
        }}
        variant="outline"
        spacing={0}
        className="rounded-xl bg-card"
      >
        {AGENTES.map((a) => {
          const v = AGENTE[a];
          const on = config.agentes.includes(a);
          return (
            <ToggleGroupItem key={a} value={a} aria-label={v.nome} className="h-11 gap-2 px-3.5 text-[15px]">
              <span className={cn("size-2.5 rounded-full transition-opacity", v.fundo, !on && "opacity-30")} aria-hidden />
              <span className={cn(!on && "text-muted-foreground line-through decoration-1")}>{v.curto}</span>
            </ToggleGroupItem>
          );
        })}
      </ToggleGroup>
    </div>
  );
}
