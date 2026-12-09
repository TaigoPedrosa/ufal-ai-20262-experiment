import { CornerDownLeft, ListPlus, RotateCcw, SendHorizontal, ShieldAlert, ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Case, TurnResult, TutorFala } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Kbd } from "@/components/ui/kbd";
import { Textarea } from "@/components/ui/textarea";
import { ETAPA, rotulo } from "@/lib/labels";
import { cn } from "@/lib/utils";
import type { Vista } from "./vista";

type ChatProps = {
  caso: Case | undefined;
  abertura: TutorFala | undefined;
  turnos: TurnResult[];
  vivo: Vista | null;
  selecionado: number | null;
  concluido: boolean;
  erro: string | null;
  onSelecionar: (indice: number) => void;
  onEnviar: (texto: string) => void;
  onReiniciar: () => void;
};

export function Chat({ caso, abertura, turnos, vivo, selecionado, concluido, erro, onSelecionar, onEnviar, onReiniciar }: ChatProps) {
  const [texto, setTexto] = useState("");
  const fim = useRef<HTMLDivElement>(null);
  const enviando = vivo !== null;
  const proxima = caso?.roteiro[turnos.length]?.texto;

  // Keep the newest bubble in view; scrolling is DOM state outside React.
  useEffect(() => {
    fim.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [turnos.length, vivo?.eventos.length]);

  const enviar = () => {
    if (enviando || concluido) return;
    onEnviar(texto);
    setTexto("");
  };

  const etapaAtual = vivo?.eventos.at(-1)?.etapa;

  return (
    <section aria-label="Conversa" className="flex min-h-0 flex-col overflow-hidden rounded-2xl border bg-card">
      <header className="border-b px-5 pt-4 pb-4">
        <h2 className="font-heading text-xl font-bold tracking-tight">{caso?.titulo ?? " "}</h2>
        <p className="mt-1.5 text-[17px] leading-snug text-pretty">{caso?.enunciado}</p>
      </header>

      <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-5 py-4" aria-live="polite">
        {abertura && <BolhaTutor fala={abertura} />}
        {turnos.map((t) => (
          <div key={t.indice} className="flex flex-col gap-3">
            <BolhaAluno texto={t.texto_aluno} />
            <BolhaTutor
              fala={t.tutor}
              acao={t.decisao.acao}
              selecionada={selecionado === t.indice}
              onSelecionar={() => onSelecionar(t.indice)}
            />
          </div>
        ))}
        {vivo && (
          <>
            <BolhaAluno texto={vivo.texto} />
            <div className="flex animate-in items-center gap-3 self-start rounded-2xl rounded-bl-sm bg-muted px-4 py-3 fade-in slide-in-from-bottom-2">
              <span className="flex gap-1" aria-hidden>
                {[0, 150, 300].map((d) => (
                  <span key={d} className="typing-dot size-2 rounded-full bg-muted-foreground" style={{ animationDelay: `${d}ms` }} />
                ))}
              </span>
              <span className="text-sm font-semibold text-muted-foreground">{etapaAtual ? ETAPA[etapaAtual].nome : "Fala"}</span>
            </div>
          </>
        )}
        {erro && <p className="self-center rounded-lg bg-veto/10 px-3 py-1.5 text-sm font-semibold text-veto">{erro}</p>}
        <div ref={fim} />
      </div>

      <form
        className="flex flex-col gap-2 border-t p-3"
        onSubmit={(e) => {
          e.preventDefault();
          enviar();
        }}
      >
        <Textarea
          aria-label="Fala do aluno"
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              enviar();
            }
          }}
          disabled={concluido}
          className="min-h-[68px] resize-none text-base md:text-base"
        />
        <div className="flex items-center gap-2">
          <Button type="button" variant="outline" disabled={!proxima || enviando || concluido} onClick={() => setTexto(proxima ?? "")}>
            <ListPlus /> Próxima fala
          </Button>
          <Button type="button" variant="ghost" onClick={onReiniciar}>
            <RotateCcw /> Reiniciar
          </Button>
          <Kbd className="ml-auto">
            <CornerDownLeft />
          </Kbd>
          <Button type="submit" disabled={enviando || concluido}>
            <SendHorizontal /> Enviar
          </Button>
        </div>
      </form>
    </section>
  );
}

function BolhaAluno({ texto }: { texto: string }) {
  return (
    <div className="max-w-[85%] animate-in self-end rounded-2xl rounded-br-sm bg-primary px-4 py-2.5 text-[17px] leading-snug text-primary-foreground fade-in slide-in-from-bottom-2 duration-300">
      {texto || <span className="italic opacity-70">(em branco)</span>}
    </div>
  );
}

type BolhaTutorProps = { fala: TutorFala; acao?: string; selecionada?: boolean; onSelecionar?: () => void };

function BolhaTutor({ fala, acao, selecionada, onSelecionar }: BolhaTutorProps) {
  const g = fala.guardrail;
  return (
    <div
      className={cn(
        "max-w-[88%] animate-in self-start rounded-2xl rounded-bl-sm border bg-muted px-4 py-2.5 fade-in slide-in-from-bottom-2 duration-300",
        selecionada ? "border-foreground/40" : "border-transparent",
      )}
    >
      <p className="text-[17px] leading-snug">{fala.texto}</p>
      {acao && (
        <button
          type="button"
          onClick={onSelecionar}
          aria-pressed={selecionada}
          aria-label={`Ver decisão: ${rotulo(acao)}`}
          className="mt-2 flex flex-wrap gap-1.5 rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <Badge className="font-heading">{rotulo(acao)}</Badge>
          <Badge variant="outline">{fala.origem === "llm" ? "LLM" : "template"}</Badge>
          {g && (
            <Badge variant="outline" className={g.aprovado ? "border-ok/50 text-ok" : "border-veto/60 text-veto"}>
              {g.aprovado ? <ShieldCheck /> : <ShieldAlert />}
              {g.aprovado ? "guardrail ok" : `guardrail reprovado ${g.tentativas}×`}
            </Badge>
          )}
        </button>
      )}
    </div>
  );
}
