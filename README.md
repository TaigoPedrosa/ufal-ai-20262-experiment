# Tutor socrático multiagente: regras, rede bayesiana, LLM e neuro-simbólico

Experimento da disciplina de Inteligência Artificial (PPGI/UFAL, 2026.2). Um tutor de problemas de
matemática em texto, em português, para o 9º ano, na linha do MWPTutor (Chowdhury, Zouhar e Sachan,
L@S 2024): um LLM conversa, mas a estratégia de ensino é um transdutor de estados finitos. Quatro
agentes de paradigmas diferentes classificam cada fala do aluno, um orquestrador resolve os
conflitos entre eles e o tutor responde. Regras e rede bayesiana seguem a escada do MWPTutor (pump, dica,
explicação, resposta dada); nos modos neuro-simbólico e orquestrado, um grafo de intenções na linha do StratL
(Puech et al., 2025) libera por condições simbólicas as intenções possíveis (pedir justificativa, repetir o passo,
caso mais simples, apontar a conta, retomar pré-requisito...) e o LLM escolhe uma (protocolo P6). O LLM direto
decide sozinho, sem grafo nem transdutor.

| Agente | Paradigma | Explica por |
| --- | --- | --- |
| `regras` | regras do MWPTutor cached (números da fala × resultado do passo) | rastro das regras disparadas |
| `bayes` | rede bayesiana (domínio, classe da fala, equívoco), inferência exata | probabilidades a posteriori |
| `llm` | LLM direto (`gpt-6-luna`) com o protocolo no prompt | justificativa com citações do protocolo |
| `neurosimbolico` | LLM extrai fatos; motor de regras valida e infere; LLM redige sob guardrails | fatos aceitos/rejeitados e regras |

Arquitetura e política de conflitos: [`docs/arquitetura.md`](docs/arquitetura.md).

## Dados

- [`data/casos.json`](data/casos.json): 12 casos, 39 falas de aluno com gabarito (classe, ação,
  diagnóstico) por fala. Casos fáceis, ambíguos e com dados faltantes; 6 com discordância esperada
  entre agentes. Cada caso traz a fonte (adaptação do MWPTutor ou sintético no formato GSM8K/MathDial)
  e a habilidade BNCC e o descritor SAEB. Dez casos têm mais de um caminho de solução (`caminhos`); o tutor
  aceita o próximo passo de qualquer caminho e passa a seguir o do aluno (protocolo P2.8).
- [`data/protocolo_tutoria.md`](data/protocolo_tutoria.md): o protocolo que
  os agentes seguem e citam (seções P1–P5), adaptado do MWPTutor (§3, §4.3–4.5) e do AutoTutor.
- [`data/ontologia.json`](data/ontologia.json): habilidades da BNCC, descritores do SAEB e as arestas
  de pré-requisito por equívoco que o autômato curricular percorre.

A ação do gabarito é a que o protocolo P2 produz a partir da classe do gabarito;
`tests/unit/test_transducer.py` confere isso em todos os casos.

## Como rodar

Requer [uv](https://docs.astral.sh/uv/) e Python 3.14.

```bash
cp .env.example .env          # OPENAI_API_KEY; OPENAI_MODEL (padrão gpt-6-luna); OPENAI_BASE_URL opcional
uv sync
uv run pytest                 # testes
uv run tutor-experimento --tabelas results/tabelas   # roda a base em todas as configurações
uv run tutor-experimento --simulacao                  # inclui as conversas com o aluno simulado
```

Sem `OPENAI_API_KEY`, as respostas do LLM vêm do cache em `results/cache/llm/`, gravado na execução
com chave; o experimento inteiro se reproduz a partir dele sem nenhuma chamada.

## Experimento

`tutor-experimento` reproduz cada fala do roteiro no estado do gabarito (teacher forcing) e roda:

- cada agente sozinho;
- o orquestrador com os quatro agentes;
- a ablação: o orquestrador sem cada um dos agentes.

Com `--simulacao`, roda também 13 casos × 5 modos de conversa com um aluno simulado por `gpt-6-luna`, que
começa pela primeira fala do roteiro e mantém o equívoco do caso, por até 10 falas; mede sucesso, turnos,
revelação da resposta final (e por qual intenção), intenções usadas, a fração de ações que o juiz julga
adequadas e a nota do juiz para a conversa.

Métricas: acurácia de classe, ação e diagnóstico, em que a ação vale se é a do gabarito ou, depois de um acerto,
uma permanência no passo (P6.3); a ação idêntica à escada; a ação legal (liberada pelo grafo no estado do gabarito); revelações (fala entregue que contém o resultado de
um passo em aberto); alucinações do LLM direto (números sem respaldo, citações que o protocolo não
sustenta); fatos rejeitados pela validação neuro-simbólica; conflitos, vetos e latência; e a qualidade do
texto, julgada por `gpt-6.1-terra` (`OPENAI_JUDGE_MODEL`), que revisa cada conversa ao fim numa única
chamada: cada fala do tutor recebe notas de 1 a 5 em adequação, postura socrática, correção e clareza, mais um
sinal de revelação e um veredito de ação adequada ao momento, e a conversa recebe notas de progressão, coerência, pedagogia e global (`--sem-juiz`
desliga). A saída vai para `results/resultado.json` e, com `--tabelas`, para tabelas LaTeX.

## Uso de LLM

- No sistema: `gpt-6-luna` (OpenAI) decide e redige no agente `llm`, extrai fatos e redige as falas
  no agente `neurosimbolico`, escolhe a intenção nos modos com grafo e faz o papel do aluno simulado. As saídas são verificadas: fatos contra o texto do aluno, resultados
  recalculados a partir dos passos, falas por guardrails com nova geração e texto fixo de reserva,
  citações contra o protocolo. `gpt-6.1-terra` (OpenAI) é usado só na avaliação, como juiz da qualidade
  das falas e das conversas. Toda resposta fica em cache em disco para reprodutibilidade.
- No desenvolvimento: código, base de casos, regras e rascunho do relatório foram gerados com
  Claude (Anthropic) no Claude Code e revisados pelo autor.

## Estrutura

```
src/tutor/
  services/agents/      regras, bayes, llm, neurosimbolico, motor de regras
  services/tutoring/    transdutor, grafo de intenções, currículo, guardrails, redação, orquestrador
  services/evaluation/  experimento, aluno simulado, juiz e tabelas
data/                   casos, protocolo, ontologia
results/                resultados e cache do LLM
```
