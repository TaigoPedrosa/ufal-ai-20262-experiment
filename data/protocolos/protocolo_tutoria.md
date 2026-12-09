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

## P4 Guardrails das falas do tutor

P4.1 Hint e prompt não contêm o resultado do passo atual.
P4.2 Hint não contém palavras que indicam a operação (somar, soma, adicionar, subtrair, diminuir,
     multiplicar, vezes, produto, dividir, divisão, quociente).
P4.3 Assertion contém o resultado do passo atual.
P4.4 Fala reprovada é gerada de novo; após duas reprovações, usa-se o texto fixo do degrau.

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
