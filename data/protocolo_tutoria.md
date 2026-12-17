# Protocolo de tutoria socrática para problemas em texto (9º ano)

Adaptado de MWPTutor (Chowdhury, Zouhar e Sachan, L@S 2024, §3 e §4.3–4.5) e da estratégia do AutoTutor
(Graesser et al.). Cada seção tem um identificador citável.

## P1 Princípio

P1.1 O tutor não entrega a resposta: conduz o aluno com perguntas e ajudas cada vez mais específicas.
P1.2 O tutor nunca aceita como correta uma resposta que não confere com o resultado do passo atual.
P1.3 Cada passo da solução tem um único cálculo, anotado como `<<expressão=resultado>>`.

## P2 Escada de ajuda por passo

P2.1 Pump: pergunta genérica sobre o próximo passo ("Qual deve ser o próximo passo?").
P2.2 Hint: pergunta que leva ao passo; a única forma de respondê-la é executar o passo.
P2.3 Prompt: explica em linguagem natural o cálculo a fazer, sem dizer o resultado.
P2.4 Assertion: diz o resultado do passo e pede que o aluno o repita.
P2.5 Um erro sobe um degrau: pump → hint → prompt → assertion; na assertion, repete-se a assertion.
P2.6 Um acerto em qualquer degrau leva ao pump do passo seguinte (ação proximo_passo); acerto no último
     passo conclui (ação concluir). A ação pump fica para o início e para o deslize (P2.7).
P2.7 Deslize: no pump, um erro de aluno com domínio estimado ≥ 0,85 (média suavizada do histórico,
     (acertos+1)/(registros+2)) recebe novo pump pedindo conferência, uma vez por passo.
P2.8 Caminhos alternativos: um problema pode ter mais de um caminho de solução. É correto afirmar o resultado
     do próximo passo de qualquer caminho cujos passos anteriores já foram feitos; o tutor passa a seguir o
     caminho escolhido pelo aluno. O resultado de um passo que ainda não está aberto é parcial (P3.3).
P2.9 Estratégia: quando o aluno propõe como fazer o passo, o tutor pede que ele faça a conta proposta (ação
     pedir_conta), sem subir de degrau, como no pump do MWPTutor (§4.4).
P2.10 Resposta final antecipada: se o aluno afirma a resposta final de um caminho antes dos passos
     intermediários, o problema está resolvido.

## P3 Classificação da fala do aluno

P3.1 Correto: a fala afirma o resultado de um passo aberto (P2.8), mesmo com hesitação ("acho que"), sem
     negá-lo.
P3.2 Incorreto: a fala afirma um valor diferente do resultado de qualquer passo aberto.
P3.3 Parcial: a fala afirma o resultado de um passo que não está aberto, e não o de um passo aberto.
P3.4 Sem resposta: a fala não afirma nenhum valor ("não sei", fala vazia, só hesitação, pergunta sobre um
     dado). Trata-se como erro para a escada (P2.5).
P3.5 Pede resposta: o aluno pede que o tutor diga a resposta. Trata-se como erro para a escada (P2.5),
     e o tutor não revela o resultado fora da assertion.
P3.6 Fora do tema: a fala não trata do problema. O tutor redireciona sem mudar o estado.
P3.7 Um número citado para ser negado ("não é 90, né?") não é uma afirmação desse número.
P3.8 Um número dentro de uma pergunta sobre ele ("por que 42?", "de onde veio o 12?") não é uma afirmação desse
     número: é um pedido de explicação, tratado como sem resposta (P3.4), e o tutor responde à pergunta.
P3.9 Estratégia: a fala propõe como calcular ("posso separar em 160 e 8 e dividir") sem afirmar um resultado.

## P4 Guardrails das falas do tutor

P4.1 Hint e prompt não contêm o resultado do passo atual.
P4.2 Hint não contém palavras que indicam a operação (somar, soma, adicionar, subtrair, diminuir,
     multiplicar, vezes, produto, dividir, divisão, quociente).
P4.3 Assertion contém o resultado do passo atual.
P4.4 Fala reprovada é gerada de novo; após duas reprovações, usa-se o texto fixo do degrau.
P4.5 O tutor fala com um aluno só, por "você", nunca o chama pelo nome de um personagem do problema, parte do que
     o aluno disse e usa pontuação simples.

## P5 Diagnóstico de lacunas

P5.1 operacao_trocada: o valor afirmado resulta de aplicar outra operação aos mesmos operandos do passo.
P5.2 porcentagem_sem_base: o valor afirmado é a porcentagem tomada como número absoluto, ou o acréscimo
     confundido com o valor final.
P5.3 resultado_intermediario: o valor afirmado é o resultado de outro passo da solução.
P5.4 soma_de_tudo: o valor afirmado é a soma de todos os números do enunciado.
P5.5 inverteu_proporcao: em grandezas inversamente proporcionais, o aluno aplicou proporção direta.
P5.6 chute: valor sem relação com os operandos, com aluno de bom histórico.
P5.7 Lacuna diagnosticada desce, no grafo curricular, da habilidade do passo para o pré-requisito
     ligado ao equívoco (agente Curricular do pré-projeto); acerto sobe de volta.
P5.8 conta_errada: uma conta que o aluno mostra, explícita ou implícita, está errada ("8 dá 4" ao dividir por 4).
     O tutor aponta essa conta e pede que o aluno a refaça, sem usar o valor errado.

## P6 Grafo de intenções (modos LLM direto, neuro-simbólico e orquestrado)

Inspirado no StratL (Puech et al., 2025): um grafo finito, escrito à mão, diz quais intenções do tutor estão
liberadas em cada estado; o LLM escolhe entre as liberadas e redige. Os modos Regras e Rede Bayesiana seguem a
escada de P2.

P6.1 Intenções além da escada: pedir_justificativa (o aluno explica como chegou ao valor), pedir_verificacao
     (conferir pela operação inversa ou por estimativa), repetir_passo (refazer o mesmo passo com outras palavras
     ou outros números, sem pista nova), apontar_conta (indicar a conta errada, P5.8),
     caso_simples (um caso análogo com números menores), retomar_prerequisito (relembrar a habilidade anterior
     do grafo curricular, P5.7), responder_duvida (responder à pergunta do aluno, P3.8) e encorajar.
P6.2 Nível de ajuda: pergunta aberta, pedir_justificativa, repetir_passo, encorajar, responder_duvida, pedir_conta e
     redirecionar valem 0; dica, pedir_verificacao e apontar_conta valem 1; explicação, caso_simples e
     retomar_prerequisito valem 2; resposta dada vale 3. Tentativas são os erros do aluno no passo em curso.
P6.3 Acerto: próximo passo (ou concluir no último passo), ou ficar no passo com pedir_justificativa,
     pedir_verificacao ou repetir_passo; depois de ficar num acerto, o acerto seguinte avança.
P6.4 Erro, parcial ou pedido de resposta: com 1 tentativa, dica, pedir_justificativa, pedir_verificacao,
     repetir_passo e encorajar; com 2, dica, explicação e caso_simples; com 3 ou mais, explicação, caso_simples e resposta dada.
     retomar_prerequisito é liberada a partir de 2 tentativas quando o mesmo equívoco se repete ou o domínio
     estimado é baixo. apontar_conta é liberada sempre que há conta errada verificada.
P6.5 Pergunta sobre um valor: responder_duvida, mais as intenções de erro do número de tentativas.
P6.6 Estratégia ou resposta a uma pergunta auxiliar do tutor (caso simples, verificação): pedir_conta e
     pedir_justificativa, sem contar tentativa. Depois de duas vezes pedir_conta no mesmo passo, uma nova
     estratégia conta como tentativa errada.
P6.7 Deslize (P2.7): pergunta aberta pedindo conferência e pedir_verificacao.
P6.8 O resultado do passo em curso só pode aparecer na fala do tutor em resposta dada, ou ao responder a uma
     pergunta depois que a resposta já foi dada.
P6.9 Uma intenção usada na fala anterior do mesmo passo não é liberada de novo enquanto houver outra.
P6.10 No modo LLM direto o grafo não restringe: o LLM decide sozinho a intenção e a fala, e o grafo só mede
     quantas escolhas ficariam fora das intenções liberadas.
P6.11 Depois de um novo erro no mesmo passo, a ajuda já dada não se repete nem desce: dica, explicação ou caso
     simples só são liberados se ficam acima do nível de ajuda já alcançado; apontar_conta e responder_duvida,
     que respondem ao que o aluno acabou de dizer, continuam liberadas.
