import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import type { AgenteId, Estado } from "@/api/types";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { AGENTE } from "@/lib/labels";
import { cn } from "@/lib/utils";
import { AgentDetail } from "./AgentDetail";
import { AgentLoop } from "./AgentLoop";
import { Chat } from "./Chat";
import { Controls } from "./Controls";
import { StateView } from "./StateView";
import { Timeline, type GrupoTurno } from "./Timeline";
import { queries, useTutorSession } from "./useTutorSession";
import type { Vista } from "./vista";

export function TutorPage() {
  const [params, setParams] = useSearchParams();
  const casos = useQuery(queries.cases);
  const caseId = params.get("caso") ?? casos.data?.[0]?.id;
  const caso = useQuery({ ...queries.case(caseId ?? ""), enabled: caseId !== undefined });
  const s = useTutorSession(caseId);
  const [turnoSel, setTurnoSel] = useState<number | null>(null);
  const [agenteSel, setAgenteSel] = useState<AgenteId>("regras");

  const ativos = s.config.agentes;
  const selecionado = turnoSel !== null && turnoSel < s.turnos.length && !s.vivo ? turnoSel : null;
  const turnoVisto = selecionado !== null ? s.turnos[selecionado] : s.vivo ? null : s.turnos.at(-1);

  const vista: Vista | null = turnoVisto
    ? { eventos: turnoVisto.eventos, turno: turnoVisto, aoVivo: false, texto: turnoVisto.texto_aluno }
    : s.vivo
      ? { eventos: s.vivo.eventos, turno: null, aoVivo: true, texto: s.vivo.texto }
      : null;

  const ate = turnoVisto ? turnoVisto.indice : s.turnos.length - 1;
  const caminho: Estado[] = [
    ...(s.sessao.data ? [s.sessao.data.estado] : []),
    ...s.turnos.slice(0, ate + 1).flatMap((t) => [t.estado_antes, t.estado_depois]),
  ];
  const estadoVisto = turnoVisto?.estado_depois ?? s.estado;

  const grupos: GrupoTurno[] = [
    ...s.turnos.map((t) => ({ indice: t.indice, texto: t.texto_aluno, eventos: t.eventos, aoVivo: false })),
    ...(s.vivo ? [{ indice: s.turnos.length, texto: s.vivo.texto, eventos: s.vivo.eventos, aoVivo: true }] : []),
  ];

  const erro = s.sessao.error
    ? "Não foi possível iniciar a sessão."
    : s.erroEnvio
      ? "A fala não foi processada."
      : casos.error
        ? "Não foi possível carregar os casos."
        : null;

  const agenteVisual = AGENTE[agenteSel];

  return (
    <div className="grid min-h-0 flex-1 grid-cols-[minmax(360px,29%)_1fr] gap-4 px-5 pb-5">
      <Chat
        caso={caso.data}
        abertura={s.sessao.data?.tutor}
        turnos={s.turnos}
        vivo={s.vivo ? vista : null}
        selecionado={selecionado}
        concluido={s.estado?.concluido ?? false}
        erro={erro}
        onSelecionar={setTurnoSel}
        onEnviar={(texto) => {
          setTurnoSel(null);
          s.enviar(texto);
        }}
        onReiniciar={() => {
          setTurnoSel(null);
          s.reiniciar();
        }}
      />

      <div className="grid min-h-0 grid-rows-[auto_minmax(340px,1.05fr)_minmax(0,1fr)] gap-4">
        <Controls
          casos={casos.data ?? []}
          caseId={caseId}
          onCaso={(id) => {
            setTurnoSel(null);
            setParams((p) => {
              p.set("caso", id);
              return p;
            });
          }}
          config={s.config}
          onConfig={(c) => {
            setTurnoSel(null);
            s.setConfig(c);
          }}
        />

        <section aria-label="Ciclo dos agentes" className="min-h-0 overflow-hidden rounded-2xl border bg-card">
          <AgentLoop vista={vista} ativos={s.modo === "orquestrado" ? ativos : [s.modo]} selecionado={agenteSel} onSelecionar={setAgenteSel} />
        </section>

        <div className="grid min-h-0 grid-cols-[1.25fr_1fr_0.8fr] gap-4">
          <Painel titulo="Linha do tempo" rolagem="snap-y snap-mandatory">
            {grupos.length ? (
              <Timeline grupos={grupos} selecionado={selecionado ?? (s.vivo ? null : (s.turnos.at(-1)?.indice ?? null))} onSelecionar={setTurnoSel} />
            ) : null}
          </Painel>
          <Painel
            titulo={agenteVisual.nome}
            icone={<agenteVisual.icone className={cn("size-5", agenteVisual.texto)} aria-hidden />}
          >
            <AgentDetail
              agente={agenteSel}
              ativo={(s.modo === "orquestrado" ? ativos : [s.modo]).includes(agenteSel)}
              proposta={vista?.turno?.propostas.find((p) => p.agente === agenteSel)}
            />
          </Painel>
          <Painel titulo="Estado">
            <StateView passos={caso.data?.passos ?? []} estado={estadoVisto} caminho={caminho} />
          </Painel>
        </div>
      </div>
    </div>
  );
}

type PainelProps = { titulo: string; icone?: React.ReactNode; rolagem?: string; children: React.ReactNode };

function Painel({ titulo, icone, rolagem, children }: PainelProps) {
  return (
    <Card className="min-h-0 gap-0 rounded-2xl py-0">
      <CardHeader className="flex flex-row items-center gap-2 px-4 pt-3.5 pb-2.5">
        {icone}
        <CardTitle className="font-heading text-base font-bold">{titulo}</CardTitle>
      </CardHeader>
      <CardContent className={cn("min-h-0 flex-1 overflow-y-auto px-0", rolagem)}>{children}</CardContent>
    </Card>
  );
}
