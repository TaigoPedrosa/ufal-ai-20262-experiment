# Arquitetura

Tutor socrático de problemas de matemática em texto (PT-BR, 9º ano), na linha do MWPTutor
(Chowdhury, Zouhar e Sachan, L@S 2024), com quatro agentes de paradigmas diferentes que cooperam
sob um orquestrador. Cada caso é um problema com passos de solução e um roteiro de falas do aluno;
a cada fala, os agentes propõem uma decisão e o orquestrador resolve os conflitos.

## Decisão por fala do aluno

| Campo | Valores |
| --- | --- |
| `classe` | `correto`, `incorreto`, `parcial`, `sem_resposta`, `pede_resposta`, `fora_do_tema` |
| `acao` | `pump`, `hint`, `prompt`, `assertion`, `proximo_passo`, `concluir`, `redirecionar` |
| `diagnostico` | código de equívoco (`nenhum`, `operacao_trocada`, `porcentagem_sem_base`, `resultado_intermediario`, `soma_de_tudo`, `inverteu_proporcao`, `chute`, `indeterminado`) |

Estado do tutor: par (passo da solução, degrau da escada), como no MWPTutor §3.2, mais a habilidade
corrente no grafo curricular (pré-projeto: agente Curricular).

Transdutor (protocolo P2, `data/protocolos/protocolo_tutoria.md`):

- `correto` no passo i < último → `proximo_passo` (pump do passo i+1); no último → `concluir`.
- `incorreto`, `sem_resposta`, `pede_resposta`, `parcial` → sobe um degrau: pump→`hint`→`prompt`→`assertion`;
  na assertion repete `assertion`.
- `fora_do_tema` → `redirecionar`, estado inalterado.

## Agentes

| Agente | Paradigma | Como decide | Como explica |
| --- | --- | --- | --- |
| `regras` | Simbólico (MWPTutor cached) | Números da fala vs. RHS do passo (Algoritmo 2 do artigo) + regras de palavras-chave; transdutor de Mealy | Rastro das regras disparadas |
| `bayes` | Rede Bayesiana | Inferência exata por enumeração: domínio da habilidade (prior do histórico do aluno), correção latente da fala, equívoco latente, evidências extraídas da fala; política de ajuda pela P(domínio) | Posteriores |
| `llm` | LLM direto (gpt-6-luna) | Um prompt com o protocolo e o diálogo; devolve JSON com classe, ação, diagnóstico, fala e citações do protocolo | Justificativa citando seções do protocolo |
| `neurosimbolico` | LLM + motor de regras | LLM extrai fatos estruturados da fala; motor de encadeamento para frente valida cada fato contra o texto e contra os cálculos do passo, infere classe e equívoco, move o autômato curricular e o transdutor; LLM redige a fala, guardrails (linguagens regulares) a verificam | Fatos aceitos/rejeitados + regras disparadas |

## Orquestrador e resolução de conflitos

1. Cada agente disponível devolve uma proposta `{classe, acao, diagnostico, confianca, explicacao}`.
2. Veto simbólico: uma `acao` que não é transição legal do transdutor a partir do estado atual é descartada
   (ex.: LLM pulando para `assertion` no primeiro erro).
3. `classe`: voto ponderado pela confiança; peso por agente: neurosimbólico 1.0 (só se ≥1 fato validado),
   regras 0.8, bayes = posterior da classe, llm 0.7. Empate: neurosimbólico > regras > bayes > llm.
4. `acao`: o transdutor aplica a classe resolvida; se o `bayes` diz P(domínio) ≥ 0.85 e a classe é
   `incorreto`, trata como deslize: mantém o degrau e pede conferência (`pump` repetido).
5. `diagnostico`: neurosimbólico, se uma regra de equívoco disparou com fatos validados; senão bayes, se
   posterior ≥ 0.5; senão llm; senão `indeterminado`.
6. Fala ao aluno: gerada pelo LLM sob guardrails (hint/prompt não contêm o RHS do passo; hint não contém
   palavras de operação; assertion contém o RHS); reprovada 2 vezes → modelo de texto fixo (template).
7. Toda divergência entre agentes vira um registro em `conflitos` com a resolução aplicada.

## Ablação

Remove-se cada agente do orquestrador e mede-se a variação nas métricas; roda-se também cada agente sozinho.

## API HTTP (FastAPI, prefixo `/api`)

- `GET /api/health` → `{"llm_disponivel": bool, "modelo": str}`
- `GET /api/cases` → lista de `CaseSummary`:
  `{id, titulo, dificuldade: "facil"|"ambiguo"|"dados_faltantes", enunciado, descritor_saeb, habilidade_bncc, discordancia_esperada: bool}`
- `GET /api/cases/{id}` → `Case` (inclui `passos: [{id, descricao, calculo, resultado}]` e
  `roteiro: [{texto}]`, as falas do aluno na ordem)
- `POST /api/sessions` body `{case_id, agentes: string[], modo: "orquestrado"|"regras"|"bayes"|"llm"|"neurosimbolico"}`
  → `{session_id, estado: Estado, tutor: {texto, origem}}`
- `POST /api/sessions/{session_id}/turns` body `{texto}` → `TurnResult`
- `POST /api/sessions/{session_id}/turns/stream` body `{texto}` → `text/event-stream` (SSE). Cada evento
  é uma linha `event: <nome>` + `data: <json>`: `evento` (um `Evento`, emitido no momento em que a etapa
  acontece) e, por último, `resultado` (o `TurnResult` completo). Em erro: `erro` com `{"mensagem"}`.
- `GET /api/ontologia` → `data/ontologia.json` (habilidades BNCC com descritor SAEB e arestas de
  pré-requisito por equívoco)
- `GET /api/results` → último resultado do experimento (`results/latest.json`) ou 404

`Estado`: `{passo_id, passo_indice, total_passos, degrau: "pump"|"hint"|"prompt"|"assertion", habilidade: str, caminho_curricular: string[], concluido: bool}`

`TurnResult`:

```json
{
  "indice": 0,
  "texto_aluno": "acho que é 200",
  "estado_antes": {"...": "Estado"},
  "propostas": [
    {
      "agente": "regras",
      "disponivel": true,
      "classe": "incorreto",
      "acao": "hint",
      "diagnostico": "indeterminado",
      "confianca": 0.8,
      "vetada": false,
      "latencia_ms": 1,
      "explicacao": {
        "tipo": "regras",
        "texto": "Nenhum número da fala bate com o RHS 450 do passo A1.",
        "regras": [{"id": "R2", "descricao": "RHS ausente → incorreto"}],
        "probabilidades": {},
        "citacoes": [{"secao": "P2.1", "trecho": "..."}],
        "fatos": [{"fato": "numero_afirmado", "valor": "200", "validado": true, "motivo": "aparece no texto"}]
      }
    }
  ],
  "conflitos": [
    {"campo": "classe", "valores": {"regras": "correto", "llm": "incorreto"}, "vencedor": "neurosimbolico", "resolucao": "voto ponderado; ...", "decidido": "incorreto", "pesos": {"regras": 0.8, "llm": 0.7}}
  ],
  "decisao": {"classe": "incorreto", "acao": "hint", "diagnostico": "soma_de_tudo"},
  "tutor": {"texto": "Quanto custaram os dois casacos juntos?", "origem": "llm", "guardrail": {"aprovado": true, "tentativas": 1, "violacoes": []}},
  "estado_depois": {"...": "Estado"},
  "eventos": [
    {"t_ms": 0, "etapa": "recebida", "agente": null, "titulo": "Fala do aluno recebida", "detalhe": "acho que é 200"},
    {"t_ms": 2, "etapa": "proposta", "agente": "regras", "titulo": "Regras: incorreto → hint", "detalhe": "R3 disparou"},
    {"t_ms": 950, "etapa": "proposta", "agente": "llm", "titulo": "LLM: incorreto → hint", "detalhe": "..."},
    {"t_ms": 951, "etapa": "veto", "agente": "llm", "titulo": "Ação vetada", "detalhe": "assertion não é transição legal de (A1, pump)"},
    {"t_ms": 951, "etapa": "conflito", "agente": null, "titulo": "Conflito em classe", "detalhe": "regras=correto, llm=incorreto"},
    {"t_ms": 952, "etapa": "votacao", "agente": null, "titulo": "Classe resolvida: incorreto", "detalhe": "pesos ..."},
    {"t_ms": 952, "etapa": "transducao", "agente": null, "titulo": "(A1, pump) → (A1, hint)", "detalhe": "P2.5"},
    {"t_ms": 952, "etapa": "curriculo", "agente": null, "titulo": "EF07MA02 → EF06MA13", "detalhe": "lacuna porcentagem_sem_base"},
    {"t_ms": 1800, "etapa": "geracao", "agente": null, "titulo": "Fala gerada (tentativa 1)", "detalhe": "..."},
    {"t_ms": 1801, "etapa": "guardrail", "agente": null, "titulo": "Guardrail aprovado", "detalhe": "P4.1, P4.2"},
    {"t_ms": 1801, "etapa": "resposta", "agente": null, "titulo": "Tutor responde", "detalhe": "hint"}
  ]
}
```

`etapa` ∈ `recebida`, `proposta`, `veto`, `conflito`, `votacao`, `transducao`, `curriculo`, `geracao`, `guardrail`, `resposta`. `t_ms` é relativo ao início da fala.

Agente indisponível (sem `OPENAI_API_KEY`): `disponivel: false`, demais campos `null`.
