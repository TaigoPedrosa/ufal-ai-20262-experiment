import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError, api } from "@/api/client";
import { AGENTES, type AgenteId, type Evento, type Modo, type TurnResult } from "@/api/types";

export type Config = { modo: "orquestrado" | "unico"; agentes: AgenteId[] };

type AoVivo = { sessionId: string; texto: string; eventos: Evento[] };

export const queries = {
  health: { queryKey: ["health"], queryFn: api.health },
  cases: { queryKey: ["cases"], queryFn: api.cases },
  case: (id: string) => ({ queryKey: ["case", id], queryFn: () => api.case(id) }),
};

export function useTutorSession(caseId: string | undefined) {
  const [config, setConfig] = useState<Config>({ modo: "orquestrado", agentes: [...AGENTES] });
  const [reinicios, setReinicios] = useState(0);
  const [historico, setHistorico] = useState<{ sessionId: string; turnos: TurnResult[] }>({
    sessionId: "",
    turnos: [],
  });
  const [aoVivo, setAoVivo] = useState<AoVivo | null>(null);

  const modo: Modo = config.modo === "orquestrado" ? "orquestrado" : config.agentes[0];

  // Each distinct (case, mode, agents, reset) is a fresh server session, so the key carries all four.
  const sessao = useQuery({
    queryKey: ["session", caseId, modo, config.agentes, reinicios],
    queryFn: () => api.startSession({ case_id: caseId!, modo, agentes: config.agentes }),
    enabled: caseId !== undefined && config.agentes.length > 0,
    staleTime: Infinity,
    gcTime: 0,
    retry: false,
    refetchOnWindowFocus: false,
  });

  const sessionId = sessao.data?.session_id;
  const turnos = historico.sessionId === sessionId ? historico.turnos : [];
  const vivo = aoVivo && aoVivo.sessionId === sessionId ? aoVivo : null;

  const envio = useMutation({
    mutationFn: async ({ id, texto }: { id: string; texto: string }) => {
      setAoVivo({ sessionId: id, texto, eventos: [] });
      return {
        id,
        turno: await api.streamTurn(id, texto, {
          onEvento: (e) =>
            setAoVivo((atual) => (atual && atual.sessionId === id ? { ...atual, eventos: [...atual.eventos, e] } : atual)),
        }),
      };
    },
    onSuccess: ({ id, turno }) => {
      setHistorico((h) => (h.sessionId === id ? { sessionId: id, turnos: [...h.turnos, turno] } : { sessionId: id, turnos: [turno] }));
      setAoVivo(null);
    },
    onError: (erro) => {
      setAoVivo(null);
      // The backend keeps sessions in memory; after a restart the old id is gone, so open a new one.
      if (erro instanceof ApiError && erro.status === 404) setReinicios((n) => n + 1);
    },
  });

  return {
    config,
    setConfig,
    modo,
    sessao,
    turnos,
    vivo,
    enviando: envio.isPending,
    erroEnvio: envio.error && !(envio.error instanceof ApiError && envio.error.status === 404) ? envio.error : null,
    estado: turnos.at(-1)?.estado_depois ?? sessao.data?.estado,
    enviar: (texto: string) => sessionId && envio.mutate({ id: sessionId, texto }),
    reiniciar: () => {
      envio.reset();
      setAoVivo(null);
      setReinicios((n) => n + 1);
    },
  };
}

export type TutorSession = ReturnType<typeof useTutorSession>;
