import type {
  Case,
  CaseSummary,
  Evento,
  Health,
  Results,
  SessionRequest,
  SessionStart,
  TurnResult,
} from "./types";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

const mock = import.meta.env.VITE_MOCK === "1";

async function request<T>(path: string, body?: unknown): Promise<T> {
  if (mock) {
    const { mockRequest } = await import("./mock");
    return mockRequest<T>(path, body);
  }
  const res = await fetch(`/api${path}`, {
    method: body === undefined ? "GET" : "POST",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) throw new ApiError(res.status, `${res.status} ${path}`);
  return (await res.json()) as T;
}

export type StreamHandlers = { onEvento: (evento: Evento) => void; signal?: AbortSignal };

// EventSource cannot POST, so the SSE body is parsed by hand from the fetch stream.
async function streamTurn(sessionId: string, texto: string, { onEvento, signal }: StreamHandlers) {
  if (mock) {
    const { mockStream } = await import("./mock");
    return mockStream(sessionId, texto, onEvento, signal);
  }
  const res = await fetch(`/api/sessions/${sessionId}/turns/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({ texto }),
    signal,
  });
  if (!res.ok || !res.body) throw new ApiError(res.status, `${res.status} stream`);

  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value.replaceAll("\r\n", "\n");
    let cut = buffer.indexOf("\n\n");
    while (cut !== -1) {
      const bloco = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      const nome = /^event:\s*(.+)$/m.exec(bloco)?.[1]?.trim() ?? "message";
      const data = bloco
        .split("\n")
        .filter((l) => l.startsWith("data:"))
        .map((l) => l.slice(5).trimStart())
        .join("\n");
      if (data) {
        const payload: unknown = JSON.parse(data);
        if (nome === "evento") onEvento(payload as Evento);
        else if (nome === "resultado") return payload as TurnResult;
        else if (nome === "erro") throw new ApiError(500, (payload as { mensagem: string }).mensagem);
      }
      cut = buffer.indexOf("\n\n");
    }
  }
  throw new ApiError(500, "stream terminou sem resultado");
}

export const api = {
  health: () => request<Health>("/health"),
  cases: () => request<CaseSummary[]>("/cases"),
  case: (id: string) => request<Case>(`/cases/${id}`),
  startSession: (req: SessionRequest) => request<SessionStart>("/sessions", req),
  streamTurn,
  results: () => request<Results>("/results"),
};
