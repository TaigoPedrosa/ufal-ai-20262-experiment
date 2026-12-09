import { useQuery } from "@tanstack/react-query";
import { FileX, TriangleAlert } from "lucide-react";
import { Bar, BarChart, CartesianGrid, LabelList, ReferenceLine, XAxis, YAxis } from "recharts";
import { ApiError, api } from "@/api/client";
import { AGENTES, type Ablacao, type AgenteId, type Results } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ChartContainer, ChartLegend, ChartLegendContent, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";
import { Empty, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { AGENTE, percent } from "@/lib/labels";
import { cn } from "@/lib/utils";

const ehAgente = (a: string): a is AgenteId => (AGENTES as readonly string[]).includes(a);
const nomeDe = (a: string) => (ehAgente(a) ? AGENTE[a].nome : a === "orquestrado" ? "Orquestrado" : a);
// Older payloads carried a single class delta; current ones carry one delta per metric.
const delta = (a: Ablacao, chave: string) =>
  typeof a.delta_vs_completo === "number"
    ? chave === "acuracia_classe"
      ? a.delta_vs_completo
      : 0
    : (a.delta_vs_completo[chave] ?? 0);
const pp = (v: number) => Math.round(v * 1000) / 10;
const rotuloPp = (v: number) => (v === 0 ? "0 p.p." : `${v > 0 ? "+" : "−"}${Math.abs(pp(v))} p.p.`);
const nomeConfig = (c: string) => {
  if (c === "completo") return "Completo";
  const removido = c.replace(/^sem[_ ]/, "");
  return removido !== c ? `sem ${ehAgente(removido) && removido === "llm" ? "LLM" : nomeDe(removido)}` : nomeDe(c);
};
const corDe = (a: string) => (ehAgente(a) ? `var(--${a})` : "var(--foreground)");
const latencia = (ms: number) => (ms < 1 ? "<1 ms" : `${Math.round(ms)} ms`);

const METRICAS = [
  { chave: "acuracia_classe", nome: "Classe", delta: "Δ classe" },
  { chave: "acuracia_acao", nome: "Ação", delta: "Δ ação" },
  { chave: "acuracia_diagnostico", nome: "Diagnóstico", delta: "Δ diag." },
] as const;

const configMetricas = Object.fromEntries(
  METRICAS.map((m) => [m.chave, { label: m.nome, color: `var(--metrica-${m.chave.replace("acuracia_", "")})` }]),
) satisfies ChartConfig;

export function ResultsPage() {
  const q = useQuery({ queryKey: ["results"], queryFn: api.results, retry: false });

  return (
    <main className="min-h-0 flex-1 overflow-y-auto px-5 pb-8">
      <div className="mx-auto flex max-w-[1500px] flex-col gap-5">
        <div className="flex flex-wrap items-baseline gap-3">
          <h2 className="font-heading text-3xl font-extrabold tracking-tight">Resultados do experimento</h2>
          {q.data && (
            <>
              <Badge variant="outline" className="text-sm">
                {q.data.modelo}
              </Badge>
              <span className="text-sm text-muted-foreground">{new Date(q.data.gerado_em).toLocaleString("pt-BR")}</span>
            </>
          )}
        </div>
        {q.isPending ? (
          <div className="grid gap-5 lg:grid-cols-2">
            <Skeleton className="h-[380px] rounded-2xl" />
            <Skeleton className="h-[380px] rounded-2xl" />
          </div>
        ) : q.error ? (
          <Empty className="min-h-[50vh] rounded-2xl border">
            <EmptyHeader>
              <EmptyMedia variant="icon">{q.error instanceof ApiError && q.error.status === 404 ? <FileX /> : <TriangleAlert />}</EmptyMedia>
              <EmptyTitle className="font-heading text-xl">
                {q.error instanceof ApiError && q.error.status === 404 ? "Nenhum resultado gerado" : "Não foi possível carregar os resultados"}
              </EmptyTitle>
            </EmptyHeader>
          </Empty>
        ) : (
          <Conteudo r={q.data} />
        )}
      </div>
    </main>
  );
}

function Conteudo({ r: bruto }: { r: Results }) {
  // The orchestrated run arrives as a separate top-level object; chart and table show it as one more row.
  const r = bruto.completo
    ? { ...bruto, por_agente: [...bruto.por_agente.filter((m) => m.agente !== "orquestrado"), { ...bruto.completo, agente: "orquestrado" }] }
    : bruto;
  const config = Object.fromEntries(r.por_agente.map((m) => [m.agente, { label: nomeDe(m.agente), color: corDe(m.agente) }])) satisfies ChartConfig;
  const porMetrica = METRICAS.map(({ chave, nome }) => ({
    metrica: nome,
    ...Object.fromEntries(r.por_agente.map((m) => [m.agente, m[chave]])),
  }));
  const ablacao = r.ablacao
    .filter((a) => a.configuracao !== "completo")
    .map((a) => ({
      nome: nomeConfig(a.configuracao),
      acuracia_classe: pp(delta(a, "acuracia_classe")),
      acuracia_acao: pp(delta(a, "acuracia_acao")),
      acuracia_diagnostico: pp(delta(a, "acuracia_diagnostico")),
    }));
  // Symmetric around zero so gains and losses read at the same scale; never narrower than ±3 p.p.
  const limite = Math.max(3, Math.ceil(Math.max(0, ...ablacao.flatMap((a) => METRICAS.map((m) => Math.abs(a[m.chave]))))));
  const passo = Math.ceil(limite / 3);
  const marcas = Array.from({ length: Math.floor(limite / passo) * 2 + 1 }, (_, k) => (k - Math.floor(limite / passo)) * passo);

  return (
    <>
      <div className="grid gap-5 xl:grid-cols-[1.4fr_1fr]">
        <Card className="rounded-2xl">
          <CardHeader>
            <CardTitle className="font-heading text-lg">Acurácia por agente</CardTitle>
          </CardHeader>
          <CardContent>
            <ChartContainer config={config} className="h-[340px] w-full">
              <BarChart data={porMetrica} barGap={2} barCategoryGap="22%" accessibilityLayer>
                <CartesianGrid vertical={false} />
                <XAxis dataKey="metrica" tickLine={false} axisLine={false} tickMargin={10} fontSize={14} />
                <YAxis domain={[0, 1]} tickFormatter={percent} tickLine={false} axisLine={false} width={44} fontSize={13} />
                <ChartTooltip cursor={{ fillOpacity: 0.15 }} content={<ChartTooltipContent />} />
                <ChartLegend itemSorter={null} content={<ChartLegendContent />} />
                {r.por_agente.map((m) => (
                  <Bar key={m.agente} dataKey={m.agente} fill={`var(--color-${m.agente})`} radius={[4, 4, 0, 0]} />
                ))}
              </BarChart>
            </ChartContainer>
          </CardContent>
        </Card>

        <Card className="rounded-2xl">
          <CardHeader>
            <CardTitle className="font-heading text-lg">Ablação: variação vs. completo (p.p.)</CardTitle>
          </CardHeader>
          <CardContent>
            <ChartContainer config={configMetricas} className="h-[340px] w-full">
              <BarChart data={ablacao} layout="vertical" margin={{ left: 8, right: 40 }} barGap={2} barCategoryGap="18%" accessibilityLayer>
                <CartesianGrid horizontal={false} />
                <YAxis type="category" dataKey="nome" tickLine={false} axisLine={false} width={150} fontSize={14} />
                <XAxis
                  type="number"
                  domain={[-limite, limite]}
                  ticks={marcas}
                  tickLine={false}
                  axisLine={false}
                  fontSize={13}
                  tickFormatter={(v: number) => `${v > 0 ? "+" : ""}${v} p.p.`}
                />
                <ReferenceLine x={0} className="stroke-foreground" strokeWidth={1.5} />
                <ChartTooltip cursor={{ fillOpacity: 0.15 }} content={<ChartTooltipContent />} />
                <ChartLegend itemSorter={null} content={<ChartLegendContent />} />
                {METRICAS.map((m) => (
                  <Bar key={m.chave} dataKey={m.chave} fill={`var(--color-${m.chave})`} radius={3}>
                    <LabelList
                      dataKey={m.chave}
                      position="right"
                      className="fill-foreground"
                      fontSize={12}
                      formatter={(v) => (Number(v) === 0 ? "" : `${Number(v) > 0 ? "+" : "−"}${Math.abs(Number(v))}`)}
                    />
                  </Bar>
                ))}
              </BarChart>
            </ChartContainer>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-5 2xl:grid-cols-[1fr_1.2fr]">
        <Card className="rounded-2xl">
          <CardHeader>
            <CardTitle className="font-heading text-lg">Por agente</CardTitle>
          </CardHeader>
          <CardContent>
            <Table className="text-[15px]">
              <TableHeader>
                <TableRow>
                  <TableHead>Agente</TableHead>
                  <TableHead className="text-right">Classe</TableHead>
                  <TableHead className="text-right">Ação</TableHead>
                  <TableHead className="text-right">Diagnóstico</TableHead>
                  <TableHead className="text-right">Revelações</TableHead>
                  <TableHead className="text-right">Alucinações</TableHead>
                  <TableHead className="text-right">Latência média</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {r.por_agente.map((m) => (
                  <TableRow key={m.agente}>
                    <TableCell>
                      <span className="flex items-center gap-2 font-semibold">
                        <span className="size-2.5 rounded-full" style={{ background: corDe(m.agente) }} aria-hidden />
                        {nomeDe(m.agente)}
                      </span>
                    </TableCell>
                    <TableCell className="text-right tabular-nums">{percent(m.acuracia_classe)}</TableCell>
                    <TableCell className="text-right tabular-nums">{percent(m.acuracia_acao)}</TableCell>
                    <TableCell className="text-right tabular-nums">{percent(m.acuracia_diagnostico)}</TableCell>
                    <TableCell className={cn("text-right tabular-nums", m.revelacoes > 0 && "font-bold text-veto")}>{m.revelacoes}</TableCell>
                    <TableCell className={cn("text-right tabular-nums", m.alucinacoes > 0 && "font-bold text-veto")}>{m.alucinacoes}</TableCell>
                    <TableCell className="text-right tabular-nums">{latencia(m.latencia_media_ms)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>

        <Card className="rounded-2xl">
          <CardHeader>
            <CardTitle className="font-heading text-lg">Ablação</CardTitle>
          </CardHeader>
          <CardContent>
            <Table className="text-[15px]">
              <TableHeader>
                <TableRow>
                  <TableHead>Configuração</TableHead>
                  <TableHead className="text-right">Classe</TableHead>
                  <TableHead className="text-right">Ação</TableHead>
                  <TableHead className="text-right">Diagnóstico</TableHead>
                  {METRICAS.map((m) => (
                    <TableHead key={m.chave} className="text-right">
                      {m.delta}
                    </TableHead>
                  ))}
                  <TableHead className="text-right">Falas c/ conflito</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {r.ablacao.map((a) => (
                  <TableRow key={a.configuracao}>
                    <TableCell className="font-semibold">{nomeConfig(a.configuracao)}</TableCell>
                    <TableCell className="text-right tabular-nums">{percent(a.acuracia_classe)}</TableCell>
                    <TableCell className="text-right tabular-nums">{percent(a.acuracia_acao)}</TableCell>
                    <TableCell className="text-right tabular-nums">{percent(a.acuracia_diagnostico)}</TableCell>
                    {METRICAS.map((m) => {
                      const v = delta(a, m.chave);
                      return (
                        <TableCell key={m.chave} className={cn("text-right font-semibold tabular-nums", v < 0 && "text-veto", v > 0 && "text-ok")}>
                          {rotuloPp(v)}
                        </TableCell>
                      );
                    })}
                    <TableCell className="text-right tabular-nums">{a.turnos_com_conflito ?? "—"}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
