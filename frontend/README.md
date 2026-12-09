# Interface de demonstração

React 19, Vite, Tailwind e shadcn. Mostra o chat com o tutor, o laço dos quatro agentes animado pelos
eventos SSE da API, a linha do tempo de eventos e decisões, o estado (passo × degrau) e os resultados do
experimento.

```bash
pnpm install
pnpm dev                 # espera a API em 127.0.0.1:8000 (proxy /api)
VITE_MOCK=1 pnpm dev     # sem API: casos reais de data/casos.json e eventos simulados
pnpm typecheck && pnpm lint && pnpm build
```

Rotas: `/?caso=C04` (tutor) e `/resultados`. O protótipo do design está em `design/tutor.dc.html`.
