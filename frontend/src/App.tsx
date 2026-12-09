import { useQuery } from "@tanstack/react-query";
import { Moon, Sun } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { NavLink, Route, Routes, useLocation } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { TutorPage } from "@/features/tutor/TutorPage";
import { queries } from "@/features/tutor/useTutorSession";
import { cn } from "@/lib/utils";

// Recharts only loads with the results route.
const ResultsPage = lazy(() => import("@/features/results/ResultsPage").then((m) => ({ default: m.ResultsPage })));

const link = ({ isActive }: { isActive: boolean }) =>
  cn(
    "rounded-lg px-3.5 py-1.5 text-[15px] font-semibold outline-none transition-colors focus-visible:ring-3 focus-visible:ring-ring/50",
    isActive ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:bg-muted hover:text-foreground",
  );

function Marca() {
  return (
    <svg viewBox="0 0 32 32" className="size-8" aria-hidden>
      <rect x="1" y="1" width="30" height="30" rx="8" className="fill-primary" />
      <circle cx="9" cy="10" r="2.6" className="fill-regras" />
      <circle cx="9" cy="22" r="2.6" className="fill-bayes" />
      <circle cx="16" cy="16" r="3" className="fill-primary-foreground" />
      <circle cx="23" cy="10" r="2.6" className="fill-llm" />
      <circle cx="23" cy="22" r="2.6" className="fill-neurosimbolico" />
    </svg>
  );
}

export default function App() {
  const [escuro, setEscuro] = useState(() => document.documentElement.classList.contains("dark"));
  const health = useQuery(queries.health);
  const { search } = useLocation();
  const mock = new URLSearchParams(search).getAll("mock");
  const preserva = mock.length ? `?${mock.map((m) => `mock=${m}`).join("&")}` : "";

  const alternarTema = () => {
    const proximo = !escuro;
    document.documentElement.classList.toggle("dark", proximo);
    localStorage.setItem("tema", proximo ? "escuro" : "claro");
    setEscuro(proximo);
  };

  return (
    <div className="flex h-dvh flex-col">
      <header className="flex items-center gap-5 px-5 py-3">
        <div className="flex items-center gap-2.5">
          <Marca />
          <h1 className="font-heading text-[22px] font-extrabold tracking-tight">Tutor socrático</h1>
        </div>
        <nav aria-label="Principal" className="flex gap-1">
          <NavLink to={`/${preserva}`} end className={link}>
            Tutor
          </NavLink>
          <NavLink to={`/resultados${preserva}`} className={link}>
            Resultados
          </NavLink>
        </nav>
        <div className="ml-auto flex items-center gap-3 text-sm">
          {health.data && (
            <span className="flex items-center gap-2 font-semibold">
              <span className={cn("size-2.5 rounded-full", health.data.llm_disponivel ? "bg-ok" : "bg-veto")} aria-hidden />
              {health.data.modelo}
              <span className="text-muted-foreground">{health.data.llm_disponivel ? "disponível" : "indisponível"}</span>
            </span>
          )}
          {health.isError && <span className="font-semibold text-veto">API fora do ar</span>}
          <Button variant="outline" size="icon" onClick={alternarTema} aria-label={escuro ? "Tema claro" : "Tema escuro"}>
            {escuro ? <Sun /> : <Moon />}
          </Button>
        </div>
      </header>
      <Routes>
        <Route path="/" element={<TutorPage />} />
        <Route
          path="/resultados"
          element={
            <Suspense>
              <ResultsPage />
            </Suspense>
          }
        />
      </Routes>
    </div>
  );
}
