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

Transdutor (protocolo P2, `data/protocolo_tutoria.md`):

- `correto` no passo i < último → `proximo_passo` (pump do passo i+1); no último → `concluir`.
- `incorreto`, `sem_resposta`, `pede_resposta`, `parcial` → sobe um degrau: pump→`hint`→`prompt`→`assertion`;
  na assertion repete `assertion`.
- `fora_do_tema` → `redirecionar`, estado inalterado.

Grafo de intenções (protocolo P6, `services/tutoring/intencoes.py`), nos modos `neurosimbolico` e orquestrado: a cada fala, `liberadas` calcula por condições simbólicas (classe, tentativas no passo,
equívocos repetidos, conta errada verificada, pergunta, domínio estimado pela rede, divergência entre agentes,
intenção anterior) o subconjunto de intenções permitidas; o LLM escolhe uma por um esquema JSON cujo enum só
contém as liberadas, com justificativa, fala e a resposta esperada de uma pergunta auxiliar. `aplicar` move o
estado: o nível de ajuda (0 a 3) é o maior já usado no passo e a resposta dada só é liberada a partir da
terceira tentativa; depois de um novo erro, a ajuda já dada não se repete nem desce (P6.11), e a terceira
estratégia proposta no passo conta como tentativa errada (P6.6). Depois de um acerto o tutor pode avançar ou ficar no passo (pedir justificativa, pedir
verificação, repetir o passo); ficar deixa o acerto pendente, creditado na fala seguinte se o aluno não errar.
No modo `llm` o grafo não restringe: o LLM direto decide sozinho a intenção e a fala, sem veto nem transdutor, e
`TurnResult.fora_do_grafo` só registra se a escolha ficaria fora das intenções liberadas.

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
4. `acao`: na escada, o transdutor aplica a classe resolvida; se o `bayes` diz P(domínio) ≥ 0.85 e a classe é
   `incorreto`, trata como deslize: mantém o degrau e pede conferência (`pump` repetido). No grafo, a
   intenção escolhida pelo LLM entre as liberadas; no orquestrado, uma ação proposta pelo agente `llm` fora
   delas é vetada.
5. `diagnostico`: neurosimbólico, se uma regra de equívoco disparou com fatos validados; senão bayes, se
   posterior ≥ 0.5; senão llm; senão `indeterminado`.
6. Fala ao aluno: gerada pelo LLM sob guardrails (hint/prompt não contêm o RHS do passo; hint não contém
   palavras de operação; assertion contém o RHS); reprovada 2 vezes → modelo de texto fixo (template).
7. Toda divergência entre agentes vira um registro em `conflitos` com a resolução aplicada.

## Ablação

Remove-se cada agente do orquestrador e mede-se a variação nas métricas; roda-se também cada agente sozinho.
