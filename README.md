# Tutor socrático multiagente: regras, rede bayesiana, LLM e neuro-simbólico

Experimento da disciplina de Inteligência Artificial (PPGI/UFAL, 2026.2). Um tutor de problemas de
matemática em texto, em português, para o 9º ano, na linha do MWPTutor (Chowdhury, Zouhar e Sachan,
L@S 2024): um LLM conversa, mas a estratégia de ensino é um transdutor de estados finitos. Quatro
agentes de paradigmas diferentes classificam cada fala do aluno, um orquestrador resolve os
conflitos entre eles e o tutor responde.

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
- [`data/protocolos/protocolo_tutoria.md`](data/protocolos/protocolo_tutoria.md): o protocolo que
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
uv run tutor-ai-experimento --tabelas results/tabelas   # roda a base em todas as configurações
```

Sem `OPENAI_API_KEY`, as respostas do LLM vêm do cache em `results/cache/llm/`, gravado na execução
com chave; o experimento inteiro se reproduz a partir dele sem nenhuma chamada.

## Experimento

`tutor-ai-experimento` reproduz cada fala do roteiro no estado do gabarito (teacher forcing) e roda:

- cada agente sozinho;
- o orquestrador com os quatro agentes;
- a ablação: o orquestrador sem cada um dos agentes.

Métricas: acurácia de classe, ação e diagnóstico; revelações (fala entregue que contém o resultado de
um passo em aberto); alucinações do LLM direto (números sem respaldo, citações que o protocolo não
sustenta); fatos rejeitados pela validação neuro-simbólica; conflitos, vetos e latência; e a qualidade do
texto, julgada por `gpt-6.1-terra` (`OPENAI_JUDGE_MODEL`), que revisa cada conversa ao fim numa única
chamada: cada fala do tutor recebe notas de 1 a 5 em adequação, postura socrática, correção e clareza, mais um
sinal de revelação, e a conversa recebe notas de progressão, coerência, pedagogia e global (`--sem-juiz`
desliga). A saída vai para `results/latest.json` e,
com `--tabelas`, para tabelas LaTeX. Execuções anteriores, citadas no relatório, ficam em
`results/execucao-1-protocolo-v1.json` (antes da correção do protocolo) e
`results/execucao-2-juiz-rubrica-v1.json` (antes da correção da rubrica do juiz) e
`results/execucao-3-caminho-unico.json` (um caminho por caso, juiz fala a fala).

## Uso de LLM

- No sistema: `gpt-6-luna` (OpenAI) decide e redige no agente `llm`, extrai fatos e redige as falas
  no agente `neurosimbolico`. As saídas são verificadas: fatos contra o texto do aluno, resultados
  recalculados a partir dos passos, falas por guardrails com nova geração e texto fixo de reserva,
  citações contra o protocolo. `gpt-6.1-terra` (OpenAI) é usado só na avaliação, como juiz da qualidade
  das falas e das conversas. Toda resposta fica em cache em disco para reprodutibilidade.
- No desenvolvimento: código, base de casos, regras e rascunho do relatório foram gerados com
  Claude (Anthropic) no Claude Code e revisados pelo autor.

## Estrutura

```
src/tutor_ai/
  services/agents/      regras, bayes, llm, neurosimbolico, motor de regras
  services/tutoring/    transdutor, currículo, guardrails, redação, orquestrador
  services/evaluation/  experimento e tabelas
data/                   casos, protocolo, ontologia
results/                resultados e cache do LLM
```
