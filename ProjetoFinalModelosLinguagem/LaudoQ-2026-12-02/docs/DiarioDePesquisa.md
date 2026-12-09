# Diário de pesquisa — LaudoQ

**Projeto:** Avaliando a Qualidade de Laudos Médicos com o uso de LLMs
**Autores:** Rodrigo Madera, Sara Regina, Tiago Carvalho, Daianny Queiroz · Mestrado em Computação Aplicada, Mackenzie
**Registro:** por etapas, na ordem em que o trabalho ocorreu

> Este diário é o registro **cronológico** do trabalho: a ordem real em que as coisas foram
> tentadas, o que cada passo revelou, e por que o passo seguinte foi aquele e não outro. Ele é
> complementar ao [RESEARCH_LOG.md](RESEARCH_LOG.md), que organiza os mesmos resultados **por
> achado** para alimentar o artigo. A diferença importa: o caderno mostra o que se concluiu; o
> diário mostra como se chegou lá, incluindo os caminhos que não deram em nada e as conclusões
> que precisaram ser desfeitas.
>
> Decisões erradas ficam registradas com a mesma clareza das certas. Um projeto em que nada deu
> errado é um projeto em que não se olhou direito.
>
> **Sobre a voz.** O diário é mantido na primeira pessoa do singular, por um dos autores em nome
> do grupo. A escolha é deliberada: boa parte do valor deste registro está em frases como *"a
> causa era minha: escrevi o prompt em português"*, e passá-las ao plural ou dilui a
> responsabilidade por um erro individual entre três pessoas, ou esvazia justamente a franqueza
> que torna o relato útil. O artigo, onde as afirmações são do grupo, usa a primeira pessoa do
> plural.

---

## Primeira etapa — reconhecer o material e fixar o desenho

### 1.1 Ponto de partida: um arquivo e nenhuma informação

O material inicial era um único CSV de 3,3 GB e a instrução de descobrir o formato, a origem, e
como avaliar a qualidade dos diagnósticos. Nada mais.

**Primeiro passo:** olhar o arquivo antes de teorizar. O cabeçalho
`note_id,subject_id,hadm_id,note_type,note_seq,charttime,storetime,text` e o primeiro registro já
bastaram para identificar **MIMIC-IV-Note v2.2** — a convenção `{subject_id}-DS-{note_seq}`, a PHI
substituída por `___`, as datas deslocadas para 2110–2210 e o gabarito de seções são
inconfundíveis.

**Decisão:** não confiar só no reconhecimento. Uma varredura completa (42 s) confirmou 329.877
registros, 145.071 sujeitos, `hadm_id` 1:1, zero malformados. Isso transformou "parece MIMIC" em
"é MIMIC, e eis os parâmetros".

**Descoberta lateral que mudou o enquadramento:** o diretório tinha um `RECOVERY_REPORT.md`. O
arquivo era a recuperação byte-a-byte de um gzip corrompido, com ~1.900 registros perdidos. Isso
não era trivia: significava que **toda nota precisava carregar um rótulo de procedência**, e que
a equivalência entre a região íntegra e a ressincronizada precisava ser *testada*, não assumida.

### 1.2 Buscar o contexto antes de propor método

Antes de desenhar qualquer coisa, procurei o enunciado. Encontrar `Projects/2026S2/projeto.md`
mudou tudo: o trabalho tinha restrições duras (somente modelos abertos, artigo SBC, prazo
fixo de entrega) e cinco dimensões de qualidade especificadas pelo professor.

**Conclusão:** qualquer método proposto sem ler aquele arquivo teria sido desenhado para a
pergunta errada. O custo de procurar foi de minutos; o de não procurar seria o projeto inteiro.

**Também descoberto:** os dados vieram do Google Drive da disciplina, não do PhysioNet. Isso
explica a corrupção (download truncado de vários GB) e tem consequência prática — recuperar os
registros perdidos seria mais fácil pelo Drive do que por credenciamento.

### 1.3 O experimento que decidiu o desenho

A abordagem óbvia para "o diagnóstico é compatível com os dados" é similaridade entre o
diagnóstico e a evidência da nota. Antes de construir isso, **testei se funcionaria**.

Peguei 2.172 notas e perturbei a seção de diagnóstico de quatro maneiras, medindo o AUROC do
cosseno TF-IDF:

| perturbação | AUROC |
|---|---|
| trocar a seção inteira | 0,942 |
| substituir 1 de N diagnósticos | 0,649 |
| remover 1 de N | 0,592 |
| **inverter lateralidade** | **0,503** |
| **inverter acuidade** | **0,502** |

**Este foi o momento decisivo do projeto.** A similaridade detecta trocas grosseiras com AUROC
0,94 e é **cega** às inversões de modificador — justamente os defeitos clinicamente perigosos.
Um estudo que validasse só com trocas de seção inteira concluiria que o método funciona.

**Decisão derivada:** a espinha do trabalho deixou de ser "construir um verificador" e passou a
ser "**medir o que cada verificador enxerga, por classe de defeito**". A pergunta anterior —
*este defeito é detectável?* — passou a preceder *qual modelo é melhor?*.

**Por que isso também resolve um problema prático:** o enunciado pedia "comparativo de bons e
maus laudos (requer a classificação prévia de exemplos)". A injeção de defeitos produz essa
classificação sem anotação manual, com verdade-base por eixo e em qualquer escala.

### 1.4 Decisões de escopo, com uma rejeitada

Quatro perguntas ficaram em aberto e foram decididas explicitamente:

| decisão | escolha | motivo |
|---|---|---|
| espinha | benchmark por injeção | o resultado de 1.3 |
| corpus | só resumos de alta | `radiology.csv.gz` também está corrompido; recuperá-lo é outro projeto |
| idioma | inglês + sonda de transferência | MT introduz erro em toda medida; melhor medi-lo à parte |
| credenciamento PhysioNet | dispensado | 1 a 4 semanas de aprovação contra um prazo de 16 dias |

A decisão sobre o credenciamento foi a mais desconfortável, porque custava o *gold* de código
faturado. Ficou registrada como limitação — e, na quarta etapa, ganhou um número (§4.4).

### 1.5 Construir o alicerce, e descobrir que o óbvio está errado

O primeiro código foi a segmentação em seções. A implementação óbvia — um regex
`^[A-Z][A-Za-z ]*:` para achar cabeçalhos — **relatou 27% de seções de diagnóstico vazias**.

Não aceitei o número. Vinte e sete por cento é alto demais para um campo que o gabarito exige.
Inspecionando os casos, o regex quebrava em subcabeçalhos internos (`Primary Diagnosis:`) e
truncava a seção antes do conteúdo. **A taxa verdadeira é 0,00%.**

**Lição aplicada ao resto do projeto:** quando uma medida surpreende, suspeitar primeiro do
instrumento. Passei a ancorar a segmentação numa lista fechada de 26 cabeçalhos canônicos.

O parser de itens de diagnóstico revelou mais três armadilhas, todas encontradas por olhar a
saída em vez de confiar nela:

1. **`___` colide com o padrão de régua horizontal** `^[=\-_]{3,}$`. Tratá-lo como régua fazia a
   linha *anterior* parecer um subcabeçalho sublinhado e a apagava em silêncio.
2. **`acute`/`chronic` como palavras-chave de posição** engoliam diagnósticos reais:
   `acute diverticulitis`, `Chronic Subdural Hematoma`.
3. **Subcabeçalhos com marcador** (`#PRIMARY:`) não eram reconhecidos porque a detecção rodava
   antes de remover o marcador — e o dano era maior que o item espúrio: **todos os itens
   seguintes perdiam a atribuição primário/secundário**.

Depois das três correções: vazamento de subcabeçalho em **0,0000%** sobre 8.000 notas.

### 1.6 Três recursos escondidos no texto livre

Ao explorar o corpus, três coisas apareceram que não constam do esquema publicado e que mudaram
o que era possível medir:

- **`Pertinent Results` é uma tabela**, não prosa: 87,4% das notas têm tuplas `ANALITO-VALOR`,
  com 36,5% marcadas como anormais pelo próprio laboratório. **Isto tornou determinística a
  injeção de contradição laboratorial** — a verdade-base sai dos dados estruturados da nota, sem
  julgamento de anotador.
- **`Activity Status` é vocabulário ordinal fechado** (75,4% das notas, top-5 cobre 98,2%). Eu
  havia dado a dimensão 5 do enunciado como perdida para a desidentificação; estava errado.
- **1,4% das notas contêm códigos CID escritos pelo clínico.** Investigados: ficam em blocos de
  pedido de exame, a maioria sem rótulo, alguns danificados pela desidentificação. **Úteis para
  calibrar o limiar de recuperação, inúteis como *gold*** — registrado como tal para não serem
  superestimados depois.

---

## Segunda etapa — a infraestrutura de inferência

### 2.1 A máquina errada

O notebook de trabalho é um MacBook Air M1 de 8 GB; o Metal reporta 5,3 GiB utilizáveis. Modelos
de 7B em diante não cabem. Isso limitava o painel de juízes a 4B.

**Informação do orientador do projeto:** existe uma segunda máquina, `macoder`, M1 Max com 64 GB.
Isso reabriu o painel inteiro — 27B, 70B, e um braço biomédico de verdade.

**Decisão de arquitetura, tomada antes de mover qualquer coisa:** *os dados não se movem*. O CSV
de 3,3 GB e o índice ficam no notebook; só os pacotes de evidência (~350 caracteres) atravessam
a rede. Isso evita copiar texto restrito por DUA entre máquinas e evita duplicar o pipeline.

### 2.2 Quatro obstáculos de infraestrutura, e o que cada um ensinou

Nada na macoder funcionou de primeira, e cada falha virou documentação:

1. **`ollama list` vinha vazio.** O store está num caminho customizado; sem `OLLAMA_MODELS`
   exportado, o CLI não vê nada. Trivial, mas custa meia hora a quem não sabe.
2. **O backend MLX não suporta saída estruturada.** `format:"json"` e JSON Schema devolvem
   `501`. Os três modelos pré-existentes da máquina são todos MLX, logo **nenhum pode ser juiz
   com gramática**. Implementei um caminho alternativo com JSON pedido no prompt e escada de
   reparo — e a taxa de JSON inválido por backend virou um resultado reportável em vez de um
   erro silencioso.
3. **`ollama pull hf.co/...` trava.** Reproduzido duas vezes num arquivo de 28,7 GB: baixa todos
   os bytes e depois dorme na finalização. Contorno: `hf download` seguido de `ollama create`.
4. **Acesso pela rede não funcionava.** Diagnostiquei errado na primeira tentativa, culpando
   `OLLAMA_ORIGINS` — testei com o host listado e com `*`, e nenhum resolveu. O teste que
   resolveu foi um controle: um `http.server` trivial em `0.0.0.0` respondia nos três endereços,
   provando que a máquina roteava bem. **A causa era o firewall de aplicação do macOS filtrando
   o binário do Ollama.**

**Lição transversal:** em três dos quatro casos, o sintoma apontava para a explicação errada. O
que destravou cada um foi um **controle** — comparar contra um caso que deveria funcionar.

### 2.3 A decisão de infraestrutura que mais rendeu

Implementei cache endereçado por conteúdo no cliente LLM antes de rodar qualquer lote grande.
Pareceu zelo excessivo na hora.

Rendeu três vezes: recuperou **2,1 h de inferência em 0 s** quando um reprocessamento sobrescreveu
uma coluna; permitiu reiniciar uma execução de 12 h sem perder as 200 chamadas já feitas; e fez
cada nova configuração reaproveitar as notas em comum com a anterior.

---

## Terceira etapa — o benchmark e o juiz

### 3.1 O benchmark sem modelo

Com o parser estável, rodei as famílias livres de modelo sobre 400 notas e catorze operadores.
Dois resultados imediatos:

**Os controles negativos valem exatamente 0,500.** Permutar a ordem dos itens ou mexer no
espaçamento não move nada. Era a verificação que tornava interpretável tudo o que viesse depois.

**As famílias são complementares, não redundantes.** Cada defeito é detectado por essencialmente
uma família. Isso já sugeria que a pergunta "qual verificador é melhor" estava mal posta.

**E uma métrica se movia na direção errada:** a especificidade codificada deu **0,43** em
contradição laboratorial — abaixo do azar. Investigando: um diagnóstico injetado como
*Hyperkalemia* ancora num código específico e faturável e **eleva** a especificidade média. **Um
escore de especificidade pode ser fraudado acrescentando um diagnóstico específico e errado.**

Tentei corrigir com agregação pelo elo mais fraco. Corrigiu aquela inversão e **criou outra** em
remoção de itens — remover pode remover o pior item e melhorar o mínimo. Nenhuma agregação
domina. Conclusão: reportar as dimensões separadamente, nunca um índice composto.

### 3.2 O juiz, e um erro meu que quase passou

Montei o juiz LLM com saída estruturada por gramática, pacote de evidência compacto (compressão
de 23×) e exigência de citação literal verificada em Python.

O primeiro teste pareceu funcionar: CLEAN 100,0 → INJECTED 70,0, com o diagnóstico injetado
corretamente marcado como não sustentado. Mas dois campos estavam errados: **ancoragem de 0%** e
**confiança sempre 1**.

Inspecionando a saída bruta: o modelo concatenava fragmentos de todo o pacote numa única cadeia
separada por vírgulas — cada fragmento era literal, mas a concatenação não era substring — e
emitia **a mesma evidência para todos os itens**. Além disso lia `confidence` numa escala 0–1
apesar do esquema dizer 0–100.

**A causa era minha: eu havia escrito o prompt em português para um modelo treinado em inglês
lendo notas em inglês.** Trocar o prompt para inglês corrigiu os três problemas de uma vez e
reduziu a latência de ~46 s para ~25 s.

**O que torna este erro instrutivo:** não houve falha visível. O sistema respondia, parseava,
produzia escores plausíveis. Só a inspeção da saída bruta revelou que a ancoragem era fictícia.

### 3.3 O resultado central, e a hipótese que ele gerou

Rodei o juiz sobre 318 chamadas, 2,1 h. Resultado:

| defeito | juiz 27B | melhor família livre de modelo |
|---|---|---|
| contradição laboratorial | 0,680 | **0,994** (concordância lab.) |
| substituição não relacionada | 0,657 | **0,768** (léxica) |
| inversão de acuidade | 0,531 *[0,49–0,58]* | 0,523 |
| inversão de lateralidade | 0,580 *[0,50–0,71]* | 0,523 |

O juiz **perde para regex** onde as famílias baratas funcionam, e mal passa do azar onde elas são
cegas, com intervalos tocando 0,50.

**Mas o dado mais útil foi outro: a ancoragem verbatim era de 100%.** O modelo citava trecho
literal em toda reivindicação — não alucinava. Isso transformou um resultado decepcionante em
**mecanismo**: ele tem a evidência em mão e **não a confronta com o modificador**. *"Right flank
bruising and pain"* sustenta igualmente um hematoma à direita e um à esquerda.

**Hipótese derivada:** se o problema é a falta desse confronto, então o confronto explícito é a
correção — e não precisa de modelo.

### 3.4 Testar a hipótese barata antes da cara

Tinha quatro experimentos aprovados pela frente. **Ordenei por informação por hora**, e não pela
ordem em que foram listados: o verificador determinístico de modificadores custava minutos e
podia invalidar os outros três.

Sessenta linhas de expressão regular, confrontando lateralidade e acuidade entre diagnóstico e
evidência:

| defeito | **modificadores** | IC 95% | juiz 27B |
|---|---|---|---|
| lateralidade | **0,628** | [0,57–0,69] | 0,580 *[0,50–0,71]* |
| acuidade | **0,599** | [0,55–0,64] | 0,531 *[0,49–0,58]* |

**Os intervalos do regex excluem 0,50; os do juiz o incluíam.** 8.181 variantes em 10 s contra
318 chamadas em 2,1 h.

Isso reordenou os três experimentos restantes: a pergunta deixou de ser "o LLM resolve?" e passou
a ser "algum modelo supera um regex?".

### 3.5 Um desenho experimental em vez de três

Em vez de rodar os três restantes isoladamente (~10 h), fundi dois num só desenho:

- **Amostragem proposital.** Amostra aleatória dava n=13 para lateralidade, porque só 18,1% das
  notas são elegíveis. Selecionar notas que **já portam** o modificador leva a elegibilidade a
  100% e quintuplica o n com o mesmo orçamento.
- **Dois prompts nas mesmas notas**, pareados.
- **Linha de base recalculada na mesma amostra**, em vez de citar o número de outra.

Verifiquei que os 60/60 flips aplicavam antes de gastar 3 h de inferência.

### 3.6 A diferença entre comparar e justapor

O resultado bruto sugeria que o prompt de confronto superava o regex. **A saída do meu próprio
script marcou "supera o regex"** — usando um limiar fixo herdado de outra amostra.

Os verificadores pontuavam as **mesmas** notas, então a comparação correta é o IC bootstrap da
**diferença pareada**, não a justaposição de intervalos sobrepostos:

| comparação | Δ AUROC | IC 95% | veredito |
|---|---|---|---|
| `modifier` − `generic`, acuidade | +0,065 | [+0,018; +0,115] | **significativo** |
| `modifier` − regra, acuidade | +0,053 | [−0,034; +0,142] | não distinguível |
| `modifier` − regra, lateralidade | −0,018 | [−0,104; +0,064] | não distinguível |

**O prompt importa; o modelo não vence o regex.** A marca automática do meu script estava errada
duas vezes: limiar de outra amostra, e comparação de intervalos em vez de diferença.

---

## Quarta etapa — potência, retratação e escrita

### 4.1 O achado contraintuitivo

Rodei os três modelos — o geral de 27B, o médico de 27B e o de 70B — sobre as mesmas notas. O
controle era limpo por construção: `gemma3:27b-q8` é o próprio modelo-base do qual o
`medgemma:27b-q8` foi pós-treinado, mesma quantização e tamanho.

Resultado pareado: **o pós-treino médico degradava significativamente a lateralidade**, −0,083
[−0,155; −0,016]. O modelo especializado era pior que a própria base no eixo mais perigoso.

Reportei como o achado mais contraintuitivo do trabalho.

### 4.2 E a retratação

A amostra era n=54. O intervalo mal excluía zero. Levei a n≈200 — 1.720 chamadas, 5,0 h.

| | n=54 | **n=196** |
|---|---|---|
| `medgemma` − `gemma3`, lateralidade | −0,083 **[−0,155; −0,016]** | **−0,026 [−0,060; +0,007]** |
| `medgemma` − `gemma3`, acuidade | +0,040 [−0,005; +0,088] | **+0,005 [−0,016; +0,027]** |

**O efeito não sobreviveu.** Um terço do tamanho, intervalo cruzando zero. Era inflação de
amostra pequena — o clássico viés do vencedor.

**Esta é a entrada mais importante deste diário.** Eu havia publicado internamente um achado
significativo, com mecanismo plausível e narrativa atraente, e ele evaporou ao ser medido
direito. A execução de potência existia exatamente para isso, e valeu as 5 h.

**O ganho não foi só a retratação.** As meias-larguras caíram de ~0,09 para 0,021–0,048. O
resultado nulo deixou de ser ignorância e virou medida: **se há diferença entre um modelo aberto
de 27B e sessenta linhas de regex nesta tarefa, ela é menor que ~0,05 de AUROC.**

Escala, medida no mesmo desenho, não move nada: 2,6× os parâmetros, quatro comparações, todas
cruzando zero.

### 4.3 Transferência para o português

O verificador é feito de regex **em inglês**, logo sua transferência é literalmente mensurável.
Traduzi 200 notas e apliquei em três condições.

| eixo | condição | AUROC | **confrontável** |
|---|---|---|---|
| lateralidade | original em inglês | 0,613 | 92,0% |
| lateralidade | pt, léxico inglês | **0,510** | **2,0%** |
| lateralidade | pt, léxico portado | **0,722** | 80,0% |
| acuidade | pt, léxico inglês | **0,500** | **0,0%** |

**Sem portar o léxico, o instrumento não degrada: silencia.** A fração de itens confrontáveis cai
a 2% e a 0%. Para quem aplicasse isso a laudos em português sem adaptar, o resultado não seria
"pior" — seria **silêncio indistinguível de ausência de defeito**, o pior modo de falha possível
numa triagem.

**E portado, ultrapassa o original**: 0,722 contra 0,613, com a melhor sensibilidade de todo o
trabalho (0,39). A explicação plausível é gramatical — o português marca lateralidade com
adjetivo flexionado, enquanto o inglês *right* é ambíguo entre lado e correção, de modo que a
tradução **desambigua**.

### 4.4 A sensibilidade do próprio instrumento

Rodei a camada de codificação com dois embedders abertos sobre os mesmos 287.621 itens. O
biomédico corrige o erro de órgão (`hyperthroidism` → tireotoxicose, não hiperparatireoidismo) e
**regride** num erro de digitação comum (ITU → ITU neonatal).

O número que importa: **concordam no código exato em 27,0% e no capítulo em 65,4%**. Discordam de
capítulo em **34,6% dos itens**, e sem *gold* nenhum dos dois arbitra.

**Consequência metodológica:** a variância atribuível à escolha de embedder é da ordem da
variância que se pretende medir. Reportar um único embedder como "a" especificidade seria
enganoso; a camada entra no artigo como análise de sensibilidade. E a decisão de dispensar o
credenciamento (§1.4) deixou de ser limitação hipotética — ganhou o número 34,6%.

### 4.5 Escrever o artigo, e encontrar que ele se contradizia

Com os resultados fechados, escrevi as seis seções. Na leitura de coerência, sete problemas, um
grave:

**A introdução listava como achado secundário exatamente a afirmação que a seção 4 retrata.** O
artigo se contradizia entre a página 1 e a página 9. Não foi descuido de redação: escrevi a
introdução antes da execução de potência e não voltei nela depois.

Os outros seis: duas faixas de AUROC descrevendo escopos diferentes sem dizer; duas referências
na bibliografia sem citação, resíduo de um `\nocite{*}` deixado como andaime; aspas retas; uma
porcentagem que valia só para um dos eixos; e uma figura incluída mas nunca referenciada.

**Lição:** um artigo construído em paralelo com os experimentos acumula afirmações que os
experimentos posteriores invalidam. A leitura de coerência não é polimento — é verificação.

### 4.6 Figuras, tabelas e dois bugs de pipeline

A largura do texto no template SBC é 426,79 pt = 5,906 in. Minhas figuras tinham entre 5,6 e
6,2 in e eram **reescaladas** pelo `includegraphics`, de modo que o mesmo "8 pt" virava 7,6 pt
numa figura e 8,3 pt noutra.

Quatro tabelas estouravam a caixa. Estreitar as colunas **piorou** — forçava quebra e o estouro
migrava para as células. A correção foi reduzir conteúdo que não distinguia nada.

Dois bugs apareceram no caminho. O estágio de tabelas **lia e escrevia o mesmo arquivo**,
sobrescrevendo a própria entrada e falhando em silêncio na segunda execução. E eu encurtava uma
coluna antes de renomeá-la.

---

## O que o percurso ensinou

Sete lições, cada uma paga com tempo real:

1. **Testar a premissa antes de construir sobre ela.** O experimento de 1.3 custou vinte minutos
   e redefiniu o projeto. Construir o verificador de similaridade primeiro teria custado dias
   para chegar à mesma conclusão por um caminho pior.

2. **Quando uma medida surpreende, suspeitar do instrumento.** 27% de seções vazias eram um bug
   de regex. 0,43 de AUROC era uma métrica fraudável. 100% de ancoragem com AUROC no azar era o
   mecanismo da falha.

3. **Um controle vale mais que um diagnóstico.** Três obstáculos de infraestrutura apontavam para
   a explicação errada; o que resolveu cada um foi comparar contra um caso que deveria funcionar.
   Os controles negativos do benchmark cumprem o mesmo papel no plano científico.

4. **Comparar intervalos sobrepostos não é um teste.** Duas vezes o script marcou "supera" onde a
   diferença pareada dizia "não distinguível".

5. **Um intervalo que mal exclui zero merece desconfiança, não manchete.** O efeito de
   especialização era bonito, tinha mecanismo plausível, e não existia.

6. **Ordenar por informação por hora, não pela ordem da lista.** O regex de sessenta linhas
   custava minutos e reordenou os três experimentos seguintes.

7. **Resultado nulo bem medido é resultado.** "Não distinguível" com meia-largura de 0,09 é
   ignorância; com 0,03, é a afirmação de que a diferença, se existe, é menor que 0,05.

### O que ficou por fazer, com números

- Credenciamento no PhysioNet daria o *gold* de código faturado e arbitraria os 34,6% de
  discordância entre embedders.
- O corpus de radiologia, cuja estrutura separa achados de impressão, oferece um teste de nexo
  causal mais limpo — mas está corrompido e recuperá-lo é outro projeto.
- Calibração contra anotação clínica humana: ~150 notas, cerca de 15 h de anotação.
- Laudos nativos em português, que a sonda de tradução não substitui.
