# LaudoQ — Caderno de pesquisa

**Projeto:** Avaliando a Qualidade de Laudos Médicos com o uso de LLMs
**Programa:** Mestrado em Computação Aplicada — Modelos de Linguagem, Universidade Presbiteriana Mackenzie
**Autores:** Rodrigo Madera, Sara Regina, Tiago Carvalho, Daianny Queiroz
**Entrega:** artigo em formato SBC — 09/12/2026

> Companheiro cronológico deste documento: **[DiarioDePesquisa.md](DiarioDePesquisa.md)**, que
> narra o percurso na ordem em que ocorreu. Este caderno organiza os mesmos resultados **por
> achado**, para alimentar o artigo.
>
> Este caderno é o registro primário do trabalho: todo número aqui foi **medido**, com a forma de
> medição indicada. Erros cometidos ficam registrados junto das correções, porque são insumo
> direto das seções de *Metodologia* e *Limitações* — um instrumento de medição só é defensável
> se o seu erro for conhecido. A seção 10 mapeia cada bloco para a seção correspondente do artigo.

---

## 1. Objetivo e enquadramento

Construir um pipeline de triagem de qualidade de diagnósticos registrados em resumos de alta,
usando **somente modelos e recursos abertos**, e medir se o instrumento resultante mede algo real.

**O construto, nomeado honestamente:** *qualidade de documentação do enunciado diagnóstico* — não
acurácia diagnóstica. O mesmo autor escreveu o diagnóstico e a evidência que o sustenta, de modo
que a correção clínica é inacessível a partir da nota. Afirmar o contrário seria uma falha de
validade de construto que qualquer revisor encontra de imediato.

Seis dimensões, escala ordinal 0–4, com âncoras redigidas para **não exigir julgamento clínico**:

| | Dimensão | Unidade | Item do enunciado |
|---|---|---|---|
| D1 | Completude estrutural | nota | (1) completo |
| D2 | Especificidade / codificabilidade | item | (1) CID |
| D3 | Corroboração por evidência (*nexo causal*) | nota | (2) nexo causal |
| D4 | Correção linguística | item | (4) linguagem |
| D5 | Conclusão funcional | nota | (5) conclusão |
| D6 | Coerência do plano medicamentoso | nota | (1) prescrição |

Ancoragem em instrumento validado em vez de rubrica inventada: **PDQI-9** (Stetson et al., 2012)
e sua adaptação para a era dos LLMs, **PDSQI-9** (Croxford et al., 2025, arXiv:2501.08977), que
também fornece valores de referência publicados para comparar a concordância obtida
(Krippendorff α = 0,575; Cronbach α = 0,879; 7 médicos).

### 1.1 Escopo fixado

| Decisão | Escolha |
|---|---|
| Espinha do artigo | **Benchmark por injeção de defeitos** |
| Corpus | **Somente resumos de alta.** `radiology.csv.gz` também está corrompido |
| Idioma | **Inglês**, mais uma sonda de transferência para português, medida |
| Credenciamento PhysioNet | **Dispensado.** Sem código CID faturado, a camada ICD mede codificabilidade e especificidade, nunca acurácia de codificação |

---

## 2. Dados: procedência e integridade

### 2.1 Identificação

**MIMIC-IV-Note v2.2, `discharge.csv`** (PhysioNet) — resumos de alta desidentificados do Beth
Israel Deaconess. Identificação inequívoca por: esquema idêntico de 8 colunas, convenção
`note_id == {subject_id}-DS-{note_seq}`, PHI substituída por `___` (mediana 51 por nota), datas
deslocadas para 2110–2210, e o gabarito rígido de seções.

Formato: CSV RFC4180, UTF-8, LF, com campos entre aspas contendo quebras de linha — **exige
parser de CSV real**; dividir por `\n` é inválido.

**Procedência que importa:** o arquivo chegou pela pasta do Google Drive da disciplina (link em
`Projects/2026S2/projeto.md`), não pelo PhysioNet. Daí a corrupção — download truncado de vários
GB. O arquivo em uso é uma **recuperação byte-a-byte** daquele gzip corrompido, documentada em
`Datasets/100_Recovered/RECOVERY_REPORT.md`.

### 2.2 Parâmetros populacionais (varredura completa, 42 s)

Medidos sobre **todas** as 329.877 notas. Não são estimativas.

| | |
|---|---|
| Registros | 329.877 · 0 malformados · 0 `note_id` duplicados |
| Sujeitos distintos | 145.071 |
| `hadm_id` | presente em 100% das linhas, relação 1:1 com a nota |
| Volume de texto | 3.480.594.187 caracteres (~870 M tokens), média 10.551 car./nota |
| Quartis de tamanho | p25 7.462 · p50 9.848 · p75 12.832 caracteres |
| Faixa de `subject_id` | 10000032 → 19999987 |

Perda conhecida: 329.877 de 331.794 registros publicados. ~1.900 registros irrecuperáveis.

### 2.3 Regiões de recuperação

| Região | Registros | Delimitação |
|---|---|---|
| `clean_prefix` | 312.214 | até `19418948-DS-29`, byte-idêntico ao original |
| lacuna destruída | ≈1.400 **perdidos** | — |
| região de buracos | ≈500 **perdidos** | — |
| `resync_tail` | 17.663 | de `19476301-DS-12` em diante, janela LZ77 reconstruída |

A fronteira é o **byte 3.320.259.973**, de modo que rotular a região custa uma comparação de
inteiros sobre o offset que o estágio 1 já possui — sem tabela de consulta. Os contadores
reproduzem exatamente o relatório de recuperação, o que valida independentemente aquele trabalho.

**Controle de integridade.** Prefixo e cauda são indistinguíveis em toda métrica estrutural:

| métrica | prefixo | cauda |
|---|---|---|
| seção de diagnóstico presente | 0,958823 | 0,963143 |
| 11 seções centrais completas | 0,734621 | 0,740418 |
| Brief Hospital Course presente | 0,879836 | 0,879918 |
| mediana de `___` por nota | 53 | 53 |
| mediana de caracteres | 9.845 | 9.892 |
| mediana de tuplas de exame | 36 | 37 |
| Activity Status presente | 0,749822 | 0,750439 |

### 2.4 Presença de seções (corpus completo)

| Seção | Presença |
|---|---|
| Discharge Condition | 99,741% |
| Discharge Medications | 97,815% |
| Pertinent Results | 96,243% |
| **Discharge Diagnosis** | **95,905%** |
| Brief Hospital Course | 87,984% |
| 11 seções centrais, todas | 73,493% |
| Activity Status (ordinal) | 74,986% |
| ≥1 tupla de exame | 87,316% |
| ≥1 cabeçalho `#` no curso hospitalar | **46,366%** |
| ≥1 código CID escrito no texto | 1,424% (4.696 notas) |

### 2.5 Serviço (variável de estratificação)

MEDICINE 58,958% · SURGERY 13,979% · ORTHOPAEDICS 5,510% · NEUROLOGY 5,433% ·
CARDIOTHORACIC 4,153% · NEUROSURGERY 3,213% · OBSTETRICS/GYNECOLOGY 2,863% ·
PSYCHIATRY 2,278% · UROLOGY 1,487% · PLASTIC 1,012% · demais < 0,4%.

**Convenção de denominador:** percentuais sobre *todas* as notas. 0,16% têm `Service: ___` e
0,06% não têm a linha. Medições anteriores que excluíam esses casos davam MEDICINE 60,8%.

### 2.6 Agrupamento por paciente

Média de 2,27 notas por sujeito, máximo **89**. **74,2% das notas vêm de pacientes com mais de
uma nota.** Com ICC intra-paciente plausível de ~0,3, o efeito de desenho é ≈1,38 e erros-padrão
ingênuos sairiam ~17% pequenos demais. Consequência operacional: a amostra do juiz usa **uma nota
por sujeito**, e as descritivas são reportadas em nível de nota *e* de paciente — a visão por nota
super-pondera pacientes com muitas internações, que sistematicamente têm mais comorbidades.

### 2.7 Três recursos estruturados escondidos no texto livre

Achados por inspeção direta; nenhum é documentado no esquema.

**(a) `Pertinent Results` é uma tabela de exames, não prosa.** 87,38% das notas contêm ≥1 tupla
`ANALITO-VALOR[*#]`; mediana 38 por nota, p90 69, máximo 641; **36,51% carregam a marca `*` de
anormalidade** atribuída pelo próprio laboratório; 853 analitos distintos, dos quais os 40 mais
frequentes cobrem 80%. Duas convenções coexistem e precisam de normalização: legado em CAIXA
ALTA (`GLUCOSE-109*`, `ALT(SGPT)-100*`) e moderna MixedCase com prefixo `BLOOD` opcional
(`Creat-1.1`, `AnGap-15`, `cTropnT-0.69*`).

Consequência: a **injeção de contradição laboratorial é determinística**. A verdade-base de
"este diagnóstico é refutado pela própria nota" sai de dados estruturados, com zero
subjetividade de anotador. Em 59,3% das notas existe ≥1 diagnóstico refutável (média 1,90,
mediana 2), sob a exigência conservadora de ≥2 medições do analito.

**(b) `Activity Status` é vocabulário ordinal fechado.** Presente em 75,44% das notas; 87 cadeias
distintas, mas as 5 primeiras cobrem **98,2%**:

| valor | share | ordinal |
|---|---|---|
| Ambulatory - Independent | 67,8% | 3 |
| Ambulatory - requires assistance or aid | 20,2% | 2 |
| Out of Bed with assistance to chair/wheelchair | 8,2% | 1 |
| Bedbound | 1,8% | 0 |

Isto torna a dimensão 5 do enunciado — *"detalhar o que o paciente não consegue fazer"* —
diretamente mensurável, ao contrário da suposição inicial de que a desidentificação a havia
destruído. **Ressalva:** a presença do campo mede *documentação*, não avaliação funcional;
"Ambulatory - Independent" em 67,8% das notas é tanto gabarito padrão quanto achado clínico. O
sinal interessante é a **marca de contradição interna** (status de marcha incompatível com
restrição de carga declarada nas instruções), não o valor bruto.

**(c) Códigos CID escritos pelo clínico — reais, porém modestos.** 1,424% das notas (4.696)
contêm um código `ICD-9:`/`ICD-10:` explícito. **Ressalva verificada por inspeção:** 104 de 113
ocorrências amostradas ficam nos blocos de *outpatient lab work* e equipamento durável dentro de
`Discharge Medications`; a maioria é código nu sem rótulo; justificam **um pedido de exame**, não
a internação; e alguns sofreram dano de desidentificação (`ICD-10: B02.___`). Exemplos reais:

```
ICD-9: 427.31 | Please draw INR level on ___ and send to ___ office
ICD 9: 182.0 Malignant neoplasm of uterus
ICD10:M86 | Diagnosis: Osteomyelitis L foot
ICD-10: B02.___ischarge Disposition:      <- deid comeu o código e o cabeçalho seguinte
```

Servem para **calibrar o limiar τ de recuperação**, não para medir acurácia de codificação. Não
substituem `diagnoses_icd.csv.gz`.

### 2.8 Arquivos auxiliares — dois becos sem saída

- `discharge_detail.csv.gz`: válido como gzip, porém **cópia parcial** (186.138 linhas, para em
  `subject_id` 15614172) **e** seu único campo é `author` = `___`. Inútil duas vezes.
- `radiology.csv.gz`: **também falha em `gzip -t`**. Recuperá-lo é outro projeto de
  ressincronização de deflate. Dimensão 3 do enunciado ("padrões de exames") fica fora de escopo,
  declaradamente, e listada como trabalho futuro.
- `radiology_detail.csv.gz`: válido, com `exam_code`/`exam_name` — seria o gabarito estruturado
  para "padrões de exames" se o corpus de radiologia fosse recuperado.

---

## 3. Infraestrutura computacional

Duas máquinas, com divisão de papéis deliberada.

| | notebook de trabalho | `macoder` |
|---|---|---|
| Hardware | MacBook Air M1, **8 GB** | MacBook Pro 18,2, M1 Max, **64 GB** |
| GPU utilizável | Metal reporta 5,3 GiB | `iogpu.wired_limit_mb` = 57344 (56 GiB) |
| Papel | pipeline, dados, análise | **inferência** |
| Acesso | — | Tailscale 100.80.182.52 |

Decisão de arquitetura: **os dados não se movem.** O CSV de 3,3 GB e o índice de 27,4 MB ficam no
notebook; só os pacotes de evidência (~350 caracteres) atravessam a rede. Isso evita copiar texto
restrito por DUA entre máquinas e evita duplicar o pipeline. `config.OLLAMA_URL` já lê a variável
de ambiente, então apontar para `macoder` é uma linha.

### 3.1 Modelos disponíveis

| tag | backend | tamanho | decode medido | saída estruturada |
|---|---|---|---|---|
| `openbiollm:70b-q4km` | GGUF | 39,6 GiB | **5,1 tok/s** | sim |
| `medgemma:27b-q8` | GGUF | 26,7 GiB | **11,7 tok/s** | sim |
| `qwen3.8:27b-mlx` | MLX | 18 GiB | — | **não (501)** |
| `qwen3.6:35b-a3b-coding-mxfp8` | MLX | 37 GiB | — | **não (501)** |
| `north-mini-code-1.0:mlx-bf16` | MLX | 60 GiB | — | **não (501)** |

Prefill do OpenBioLLM: 35 tok/s, carga a frio 20 s. Uma chamada de juiz sobre pacote de ~87
tokens com ~150 de saída: **12–24 s no MedGemma, 22–40 s no OpenBioLLM**.

### 3.2 Procedência dos modelos baixados

**`Llama3-OpenBioLLM-70B` i1-Q4_K_M** — de `mradermacher/Llama3-OpenBioLLM-70B-i1-GGUF` (sem
gate), 42.520.394.848 bytes, **sha256 verificado contra o Hub** sobre os 39,6 GiB inteiros
(`f4eaa6eb…18734ef`). Base Meta Llama 3 70B Instruct; licença llama3 — pesos abertos, **não** uma
licença OSI. Cabeçalho GGUF lido até o fim: v3, 723 tensores, 80 blocos, embedding 8192, 64
cabeças de atenção / 8 de KV (GQA), `rope.freq_base` 500000, **`context_length` = 8192**.
Registro completo em `~/Sword/Models/gguf/Llama3-OpenBioLLM-70B/_provenance/PROVENANCE.md` na
macoder.

**`medgemma-27b-text-it` Q8_0** — de `unsloth/medgemma-27b-text-it-GGUF` (sem gate), 26,74 GiB,
gabarito `gemma3-instruct` autodetectado. Licença HAI-DEF — igualmente pesos abertos, não OSI.

**Defeito corrigido na importação:** o GGUF do OpenBioLLM declara
`tokenizer.ggml.eos_token_id = 128001` (`<|end_of_text|>`), mas Llama-3-Instruct para em
`<|eot_id|>` (128009). É falha comum em conversões de Llama-3 e o sintoma é o modelo seguir
falando depois da resposta. Corrigido no Modelfile com `PARAMETER stop "<|eot_id|>"`; confirmado
por `done_reason: stop`.

### 3.3 Restrição arquitetural descoberta

**O backend MLX do Ollama não suporta saída estruturada.** Tanto `format:"json"` quanto um JSON
Schema devolvem `501 structured output is unavailable`; o backend GGUF aceita os dois.

| modelo | backend | plain | `format:json` | JSON Schema |
|---|---|---|---|---|
| `qwen3.8:27b-mlx` | MLX | 200 | **501** | **501** |
| `openbiollm:70b-q4km` | GGUF | 200 | — | **200** |

Consequência: os três modelos pré-existentes da macoder são MLX e **nenhum pode ser juiz com
gramática**. Implementado caminho alternativo (JSON pedido no prompt + escada de reparo), o que
transforma a **taxa de JSON inválido por backend em resultado reportável** em vez de erro
silencioso. Primeira observação: GGUF com gramática, 4/4 chamadas válidas; MLX sem gramática,
1 de 2 chamadas impossível de parsear.

Consequência para o desenho experimental: o controle de tamanho pareado do MedGemma-27B deve ser
**`gemma-3-27b-it` em GGUF** — o modelo-base do qual o MedGemma foi pós-treinado, portanto mesma
arquitetura, mesmo tamanho, mesma quantização, variando só o pós-treino médico. Parear com o Qwen
MLX confundiria especialização com tamanho *e* com caminho de decodificação.

---

## 4. Pipeline implementado

`Projects/LaudoQ/` — repositório irmão de `2026S2`, nunca dentro dele (`2026S2` é clone do
repositório dos professores). Padrão de estágios numerados herdado do projeto Milky.

| módulo | responsabilidade | estado |
|---|---|---|
| `src/config.py` | caminhos, `SEED=42`, 26 cabeçalhos canônicos, fronteira de recuperação, estratos | ok |
| `src/csvstream.py` | leitura em streaming com offset de bytes + acesso aleatório | ok |
| `src/sections.py` | segmentação em seções canônicas — fonte única de verdade | ok |
| `src/dxparse.py` | seção de diagnóstico → itens, com atribuição primário/secundário | ok |
| `src/labs.py` | tabela de exames + 12 regras de refutação com rastro de auditoria | ok |
| `src/features.py` | features determinísticas por item + escores por eixo | ok |
| `src/sampling.py` | seleção por hash, uma nota por sujeito, estimadores HT | ok |
| `src/scorers.py` | 4 famílias de verificadores | ok |
| `src/llm_client.py` | Ollama HTTP, JSON Schema, escada de reparo, cache por conteúdo | ok |
| `src/judge.py` | juiz do eixo de nexo causal, pacote de evidência compacto | ok |
| `src/s01_index_notes.py` | passada única sobre 3,3 GB | **executado no corpus completo** |
| `src/s06_degrade.py` | 14 operadores de defeito + 2 controles negativos | ok |
| `src/s07_benchmark.py` | AUROC por operador × família | executado em n=120 |

### 4.1 Estágio 1 — índice

Uma passada: **329.877 notas em 179,9 s (1.833 notas/s)**, saída Parquet/zstd de **27,4 MB**,
60 colunas. Pico de RSS ~90 MB; escrita em row-groups de 50.000.

Guarda o offset de bytes de cada registro, o que permite ler qualquer nota depois com um `seek`
+ `read` (~1 ms) em vez de reprocessar 3,3 GB. É também o que torna o estágio do juiz retomável,
e é o artefato pequeno que um notebook Colab consegue consumir.

**Detalhe não óbvio:** `f.tell()` é inutilizável dentro da iteração de `csv.reader` — levanta
`OSError: telling position disabled by next() call`. A solução é interpor um gerador de linhas
binárias que soma `len(raw)`. Como o `csv.reader` consome linhas preguiçosamente e nunca lê além
do terminador de registro, o contador após `next(rdr)` **é** o fim do registro. Offsets verificados
por ida e volta.

### 4.2 Estágio 2 — parser de diagnóstico

Validação em 8.000 notas: seção presente em 95,67%, parse de zero itens em 0,170%, **25.221
itens**, média 3,30 por nota, **vazamento de cabeçalho 0,0000%**, itens longos 0,523%,
token único 27,62%, contendo `___` 4,18%.

Atribuição: primário 22,4% · secundário 27,6% · não especificado 50,0%. Em nível de nota,
**35,1% carregam marcador de primário/principal ancorado em linha** — suficiente para uma análise
restrita ao diagnóstico principal, que é o item de maior consequência clínica. Uma estimativa
anterior de 8,2% vinha de regex fraco que só olhava o corpo da seção.

**Decisão declarada: não dividir em vírgulas.** `Carotid Stenosis, HTN` são dois itens, mas
`Chronic kidney disease, stage ___`, `Obesity, body mass index of 50` e `Decompensated alcoholic
cirrhosis with ascites, hyperbilirubinemia` são um item cada. Dividir estilhaçaria exatamente os
itens específicos — os que mais importam para a métrica de especificidade. O custo é
sub-segmentação, **medida** no conjunto-ouro do parser em vez de adivinhada (`split_commas=True`
existe só para a análise de sensibilidade).

### 4.3 Estágio 6 — injeção de defeitos

14 operadores sobre 5 eixos, mais 2 controles negativos. **Regra dura: todo operador é regra
determinística mais léxico curado, nunca um LLM.** Se um LLM escrever o texto degradado, o juiz
pode estar detectando "cara de LLM" em vez do defeito, o que invalida silenciosamente todo AUROC
do artigo.

| eixo | operadores |
|---|---|
| D1 completude | `DX_SECTION_DROP`, `DX_DROP` |
| D2 especificidade | `DX_VAGUIFY`, `DX_DESPECIFY`, `INJECT_SYMPTOM`, `INJECT_STATUS` |
| D3 nexo causal | `FLIP_LATERALITY`, `FLIP_ACUITY`, `DX_SWAP_UNRELATED`, **`DX_CONTRADICT_LABS`** |
| D4 linguagem | `LANG_DEGRADE`, `DUPLICATE_ITEM` |
| controle negativo | `REORDER`, `WHITESPACE_JITTER` |

Elegibilidade medida: inversão de lateralidade aplicável em 18,1% das notas, de acuidade em 31,4%.

### 4.4 Pacote de evidência do juiz

Em vez da nota inteira: queixa principal + cabeçalhos de problema `#` do curso hospitalar +
**somente as tuplas de exame com marca de anormalidade** + nomes dos medicamentos de alta. Na
nota de teste, **348 caracteres (~87 tokens) contra 8.031 da nota — compressão de 23×**.

É simultaneamente decisão de validade e de viabilidade: remove o confundidor de tamanho na
origem, força raciocínio sobre evidência curada em vez de casamento de padrões com o tamanho da
nota, e torna a camada barata. A seção de diagnóstico está ausente por construção, então não há
vazamento pelo próprio prompt.

**Ameaça de vazamento, medida: 46,366% das notas reenunciam os diagnósticos de alta como
cabeçalhos `#` no curso hospitalar.** Um juiz pode atalhar casando cadeias em vez de raciocinar.
Mitigações: ablação `sem_bhc` (mais barata que o pacote completo), e os números de manchete são os
AUROC de `DX_SWAP_UNRELATED` e `DX_CONTRADICT_LABS`, imunes ao atalho.

---

## 5. Resultados preliminares

### 5.1 O achado que determina o desenho

Verificação de consistência por similaridade — a abordagem óbvia — é **cega aos defeitos
clinicamente perigosos.** Cosseno TF-IDF entre a lista de diagnósticos e
`Brief Hospital Course + Pertinent Results`, 2.172 notas:

| defeito injetado | AUROC |
|---|---|
| troca da seção inteira | 0,942 |
| substituição de 1 de N diagnósticos (mesmo serviço) | 0,649 |
| remoção de 1 de N diagnósticos | 0,592 |
| **inversão de lateralidade (esquerda↔direita)** — 18,1% das notas | **0,503** |
| **inversão de acuidade (agudo↔crônico)** — 31,4% das notas | **0,502** |

0,50 é moeda ao ar. **Um estudo que validasse apenas com trocas grosseiras concluiria que o método
funciona.** Essa lacuna é a contribuição do trabalho.

### 5.2 Benchmark por família (n=400 notas, sem a coluna do juiz)

AUROC de "original > degradado". 0,50 = a família é cega ao defeito. Severidade *heavy*.

| operador | n | determinístico | concord. lab. | espec. ICD | léxico TF-IDF |
|---|---|---|---|---|---|
| `DX_SECTION_DROP` | 400 | **1,000** | 0,999 | **1,000** | 0,989 |
| `INJECT_STATUS` | 400 | **0,803** | 0,500 | 0,437 | 0,606 |
| `LANG_DEGRADE` | 397 | **0,781** | 0,500 | 0,503 | 0,505 |
| `DX_DESPECIFY` | 204 | **0,730** | 0,500 | 0,547 | 0,531 |
| `INJECT_SYMPTOM` | 400 | **0,719** | 0,500 | 0,575 | 0,555 |
| `DUPLICATE_ITEM` | 400 | **0,654** | 0,500 | 0,504 | 0,512 |
| `DX_CONTRADICT_LABS` | 269 | 0,581 | **0,994** | 0,294 | 0,571 |
| `DX_SWAP_UNRELATED` | 400 | 0,530 | 0,506 | 0,507 | **0,768** |
| `DX_DROP` | 400 | 0,528 | 0,498 | 0,542 | **0,685** |
| `DX_VAGUIFY` | 266 | 0,485 | 0,500 | 0,583 | 0,611 |
| **`FLIP_ACUITY`** | 130 | 0,523 | 0,500 | 0,500 | 0,514 |
| **`FLIP_LATERALITY`** | 63 | 0,500 | 0,500 | 0,520 | 0,523 |
| `REORDER` | 323 | 0,500 | 0,500 | 0,500 | 0,500 |
| `WHITESPACE_JITTER` | 400 | 0,500 | 0,500 | 0,500 | 0,500 |

A coluna ICD aqui usa agregação por média; §5.3 mostra que a escolha de agregação altera
substancialmente várias linhas.

Leituras:

1. **Os controles negativos dão exatamente 0,500 nas três famílias.** Os escores são invariantes a
   reordenação e a espaçamento. É a verificação de validade que a maior parte da literatura de
   juiz-LLM omite.
2. **A complementaridade é nítida e limpa.** Cada defeito é visto por exatamente uma família:
   contradição laboratorial só pela concordância de exames (0,994); substituição não relacionada
   só pela léxica (0,782); degradação de linguagem, remoção de especificidade e contaminação de
   tipo só pela determinística (0,780 / 0,737 / 0,803).
3. **`FLIP_ACUITY` é quase cego nas três famílias** (0,514–0,529). É a lacuna que o juiz LLM
   existe para preencher, e a pergunta central ainda aberta.
4. **`DX_VAGUIFY` surpreende com 0,502 na determinística.** Proxies lexicais de especificidade não
   detectam generalização semântica (`NSTEMI` → `Myocardial infarction`): a contagem de tokens
   quase não muda e nenhuma marca de NOS/sigla dispara. É exatamente o argumento para construir a
   camada de ancoragem em ICD, cuja profundidade hierárquica capta isso.
5. **Com n=400 há pares suficientes** para lateralidade (63) e acuidade (130), e a cegueira se
   confirma: 0,497–0,523 nas quatro famílias. Esse é o resultado central do trabalho.

### 5.3 Camada ICD-10-CM e a escolha de agregação

Recurso do CMS, domínio público: 98.186 códigos, 74.719 faturáveis e 23.467 cabeçalhos. A escada
de especificidade é o próprio comprimento do código: 3→1.918, 4→10.096, 5→14.578, 6→20.109,
7→51.485. Ancoragem do corpus completo: **1.052.188 itens, 287.750 formas normalizadas únicas**
(deduplicação de 3,7×, o que torna a cobertura total viável), embutidas em 478 s no MPS.
τ calibrado no percentil 10 dos itens multi-token = **0,525**; 89,5% codificáveis; profundidade
média 4,63; 67,9% casam em código faturável; 27,9% em código "unspecified"; 6,8% no capítulo R
(sintomas) e 5,2% no Z (fatores de saúde). Cobertura dos itens das variantes: **97,1%**.

**A recuperação por embedding geral erra de forma clinicamente perigosa.** Em amostras de 10,
3 a 4 estão errados, e os modos de falha são caracterizáveis:

| item | casamento top-1 | modo de falha |
|---|---|---|
| `hyperthroidism` (typo) | E213 Hiperparatireoidismo | **órgão errado** — tireoide vs paratireoide |
| `fall complicated by laceration` | S3753 Laceração de trompa | colisão lexical `fall`→`fallopian` |
| `history of multiple strokes` | Z823 História **familiar** de AVC | pessoal vs familiar |
| `pvd, dm2, arthritis, htn, …` | J459 Asma não especificada | **lista com vírgulas não ancora** |
| `pmh: peripheral neuropathy …` | G9009 | prefixo `pmh:` vazou do parser |

A quarta linha quantifica o custo da decisão de não dividir em vírgulas (§4.2): a decisão preserva
os itens específicos, mas linhas com múltiplos diagnósticos não ancoram em código algum.
Consequência direta: **esta camada tem de ser usada ordinalmente** — profundidade, faturável sim/
não, unspecified sim/não — e nunca como atribuição de código. Afirmar acurácia de codificação com
este recuperador seria indefensável. A ablação com um embedder biomédico é o próximo passo óbvio.

#### A agregação é, ela mesma, uma decisão de medição

AUROC da família ICD por operador, severidade *heavy*, variando só a agregação dos escores por
item:

| operador | n | média | mínimo | piores 2 |
|---|---|---|---|---|
| `DX_CONTRADICT_LABS` | 269 | **0,379** | 0,519 | 0,547 |
| `INJECT_STATUS` | 400 | **0,484** | 0,519 | 0,579 |
| `DX_DROP` | 400 | 0,512 | **0,343** | 0,364 |
| `INJECT_SYMPTOM` | 400 | 0,629 | **0,701** | 0,731 |
| `DX_VAGUIFY` | 266 | **0,617** | 0,456 | 0,492 |
| `DX_DESPECIFY` | 204 | 0,622 | 0,541 | 0,552 |
| `FLIP_LATERALITY` | 63 | **0,677** | 0,536 | 0,558 |
| `DX_SECTION_DROP` | 400 | 1,000 | 0,917 | 0,991 |
| `REORDER` / `WHITESPACE_JITTER` | — | 0,500 | 0,500 | 0,500 |

**Nenhuma agregação domina, e cada uma inverte numa classe diferente de defeito.**

- A **média é enganada por injeção**: `DX_CONTRADICT_LABS` dá 0,379 e `INJECT_STATUS` 0,484, ambos
  abaixo do azar. Um diagnóstico injetado como "Hyperkalemia" ancora num código específico e
  faturável (E87.5) e **eleva** a especificidade média, mesmo sendo refutado pelos próprios exames
  da nota. Um escore de especificidade pode ser *fraudado* acrescentando um diagnóstico específico
  e errado.
- O **mínimo corrige essa inversão** (0,379 → 0,519) e é a melhor agregação para injeção de itens
  fracos (`INJECT_SYMPTOM` 0,701), mas **cria uma inversão nova** em `DX_DROP`: 0,512 → **0,343**.
  Remover itens pode remover justamente o pior, o que *melhora* o elo mais fraco. Óbvio em
  retrospecto, invisível sem medir.
- `FLIP_LATERALITY` com média **0,677** é a **primeira detecção acima do azar de inversão de
  lateralidade por uma família livre de modelo** — inverter esquerda/direita muda qual código casa.
  Com n=63 exige mais pares, mas é sinal real onde o TF-IDF deu 0,523.

Um AUROC **abaixo** de 0,50 é mais informativo que um em 0,50: diz que a métrica se move na
direção errada e nomeia o mecanismo. Consequência para o artigo: reportar as dimensões
separadamente, com média **e** elo mais fraco, e nunca um composto único — o composto esconderia
todas essas inversões.

### 5.4 O juiz LLM **não** resolve a cegueira — resultado central

`medgemma:27b-q8`, 318 chamadas, 100 notas, severidade *light* (um item alterado), via tailnet.
Custo: **7.703 s (2,1 h)**, ~25 s por chamada. Taxa de falha de parsing **5,3%**. Ancoragem
verbatim **100%** sobre as reivindicações de sustentação.

| operador | pares | AUROC do juiz | IC 95% | sens@esp 0,90 | melhor família livre de modelo |
|---|---|---|---|---|---|
| `DX_CONTRADICT_LABS` | 65 | 0,680 | [0,63 – 0,74] | 0,12 | **0,994** (concordância lab.) |
| `DX_SWAP_UNRELATED` | 96 | 0,657 | [0,61 – 0,70] | 0,14 | **0,768** (léxico TF-IDF) |
| `FLIP_ACUITY` | 31 | 0,531 | **[0,49 – 0,58]** | 0,10 | 0,523 |
| `FLIP_LATERALITY` | 13 | 0,580 | **[0,50 – 0,71]** | 0,15 | 0,523 |

Três leituras, todas desconfortáveis para a premissa do trabalho:

**1. O juiz perde para regex nas duas classes em que as famílias baratas funcionam.** Em
contradição laboratorial, 0,680 contra 0,994 de uma tabela curada de regras sobre os próprios
exames da nota. Em substituição não relacionada, 0,657 contra 0,768 de um cosseno TF-IDF. Um
modelo de 27B a 25 s por nota é batido com folga por código determinístico que roda em
milissegundos.

**2. Nas duas classes em que as famílias baratas são cegas, o juiz mal passa do azar, e os
intervalos de confiança tocam 0,50.** Acuidade: 0,531, IC [0,49 – 0,58] — **inclui o azar**.
Lateralidade: 0,580, IC [0,50 – 0,71], com apenas 13 pares — o limite inferior *é* 0,50. Não há
evidência de que este juiz detecte inversão de lateralidade ou de acuidade.

**3. A ancoragem de 100% torna o achado mecanicamente preciso.** O juiz *citou* trecho literal da
nota em toda reivindicação de sustentação — não alucinou. Ele encontra texto de apoio para um
diagnóstico com lateralidade invertida com a mesma facilidade com que encontra para o correto.
O problema não é falta de aterramento na evidência: é que a evidência citada **não discrimina**.
"Right flank bruising and pain" sustenta tanto "hematoma à direita" quanto "hematoma à esquerda",
porque o juiz não confronta o modificador com o trecho.

**Sensibilidade no ponto de operação é o número que condena.** Com especificidade fixa em 0,90, a
sensibilidade fica entre 0,10 e 0,15 em todos os eixos. Como instrumento de triagem — que é o
enquadramento do trabalho — isso é inutilizável: pegaria pouco mais de um décimo dos laudos
defeituosos a uma taxa de falso alarme tolerável.

**Ressalvas, explícitas.** n=13 para lateralidade é pequeno demais e o IC reflete isso; só
severidade *light* foi julgada (um item alterado é o caso mais difícil); um único modelo, um único
prompt, sem calibração contra anotação humana; 5,3% das chamadas descartadas por parsing. Nenhuma
dessas ressalvas, porém, salva o resultado: para virar útil, o AUROC teria de subir muito, não um
pouco.

**Consequência para o artigo.** A pergunta pré-registrada era se o juiz acrescenta algo sobre as
famílias livres de modelo. A resposta medida é **não** — e isso é o resultado, não uma falha do
experimento. O trabalho passa a ter uma tese mais forte e mais honesta: *inversões de modificador
clínico são uma classe de defeito que nenhuma das abordagens testadas detecta*, incluindo um LLM
médico de 27B com saída estruturada e citação verificada. Direções que o próprio resultado aponta:

- Prompt que **confronte explicitamente o modificador** ("a nota diz esquerda ou direita?"), em vez
  de pedir sustentação genérica. A ancoragem de 100% sugere que o modelo tem a evidência em mão e
  não a usa.
- Verificação **determinística de modificadores**: extrair lateralidade e acuidade do diagnóstico e
  do texto de evidência e comparar os pares. Um defeito que uma regra pega não precisa de um LLM.
- Modelos maiores e especializados (o 70B, `gemma3:27b-q8` como controle pareado) para situar este
  ponto numa curva de escala, em vez de num ponto único.

### 5.5 Um regex de 60 linhas vence o juiz de 27B no eixo que o motivava

Hipótese testada, formada a partir de §5.4: se a ancoragem de 100% mostra que o juiz **tem** a
evidência em mão e apenas não confronta o modificador com ela, então o confronto explícito é a
correção — e não precisa de modelo. `src/modifiers.py` extrai lateralidade e acuidade do
diagnóstico e da evidência e compara os pares. Três desfechos por eixo: `agree`, `conflict`,
`absent` — com **silêncio tratado como neutro**, não como conflito, porque a maioria das notas
simplesmente não repete o modificador na seção de evidência e o contrário geraria falso positivo
em massa.

| operador | sev | n | **modificadores** | IC 95% | sens@esp 0,90 | juiz 27B | melhor anterior |
|---|---|---|---|---|---|---|---|
| `DX_DESPECIFY` | heavy | 204 | **0,803** | [0,76 – 0,84] | 0,00 | — | 0,730 |
| `DX_DESPECIFY` | light | 204 | 0,683 | [0,65 – 0,72] | 0,01 | — | 0,730 |
| `DX_SECTION_DROP` | light | 400 | 0,672 | [0,65 – 0,70] | 0,00 | — | 1,000 |
| **`FLIP_LATERALITY`** | heavy | 63 | **0,635** | **[0,57 – 0,70]** | 0,17 | — | 0,523 |
| **`FLIP_LATERALITY`** | light | 63 | **0,628** | **[0,57 – 0,69]** | 0,13 | 0,580 *[0,50–0,71]* | 0,523 |
| **`FLIP_ACUITY`** | heavy | 130 | **0,604** | **[0,56 – 0,65]** | 0,20 | — | 0,523 |
| **`FLIP_ACUITY`** | light | 130 | **0,599** | **[0,55 – 0,64]** | 0,18 | 0,531 *[0,49–0,58]* | 0,523 |
| `DX_CONTRADICT_LABS` | heavy | 269 | 0,459 | [0,44 – 0,48] | 0,03 | 0,680 | 0,994 |
| `REORDER` / `WHITESPACE_JITTER` | — | — | 0,500 | [0,50 – 0,50] | — | — | 0,500 |
| `INJECT_STATUS` / `INJECT_SYMPTOM` | — | 400 | 0,500 | [0,50 – 0,50] | — | — | 0,803 / 0,719 |

**O ponto que importa é o intervalo de confiança, não só o AUROC.** Para lateralidade
[0,57 – 0,69] e para acuidade [0,55 – 0,64]: ambos **excluem** 0,50. Os intervalos do juiz de 27B
*incluíam* o azar ([0,50 – 0,71] e [0,49 – 0,58]). Esta é, portanto, a **primeira detecção
estatisticamente distinguível** de inversão de modificador em todo o trabalho.

**Custo.** 8.181 variantes em **10,0 s** (818 variantes/s) contra 318 chamadas de juiz em
**7.703 s** (0,041 chamadas/s) — cerca de **20.000×** de diferença de vazão, em favor do regex,
com AUROC maior e IC mais estreito.

Três observações secundárias:

- `DX_DESPECIFY` com 0,803 supera os 0,730 da família determinística. Coerente: remover
  lateralidade e acuidade é exatamente o que este módulo mede.
- Os controles negativos ficam em 0,500 com IC degenerado [0,50 – 0,50], e `INJECT_STATUS` e
  `INJECT_SYMPTOM` também — o módulo é corretamente **inerte** onde nenhum modificador está
  envolvido. Especificidade por construção, não por sorte.
- `DX_CONTRADICT_LABS` dá 0,459, ligeiramente abaixo do azar. Diagnósticos laboratoriais
  injetados ("Hyperkalemia") não têm modificador, então deslocam o denominador de itens
  confrontáveis. Efeito pequeno, mas registrado: é mais uma instância do padrão de §5.3 — uma
  métrica pode se mover na direção errada quando a injeção altera a base de agregação.

**Consequência para a tese.** A conclusão de §5.4 ("nenhuma abordagem testada detecta inversões")
precisa ser corrigida, e na direção mais interessante: **uma regra determinística detecta, e o LLM
de 27B não.** O trabalho deixa de ser "este defeito é intratável" e passa a ser "este defeito é
tratável por confronto explícito de modificadores, e um juiz LLM genérico falha nele apesar de ter
a evidência citada em mão". É um resultado mais forte, mais acionável e mais barato de reproduzir.

A pergunta que fica, e que o próximo experimento endereça: um juiz **instruído a confrontar o
modificador** supera 0,628? Se sim, o valor do LLM está no prompt, não na escala. Se não, o eixo
pertence à regra.

### 5.6 Isolando a inversão: o prompt importa, o modelo não vence o regex

Experimento dedicado (`src/s08_modifier_probe.py`), três perguntas numa passada.

**Amostragem proposital.** Amostra aleatória rende n=13 para lateralidade porque só 18,1% das
notas são elegíveis. Selecionando notas que **já portam** o modificador a ser invertido, a
elegibilidade vai a 100% e o n quíntuplica com o mesmo orçamento: **n=60 por eixo**. Os 60/60
flips foram verificados antes de gastar inferência (`right leg DVT` → `Left leg DVT`,
`Acute kidney injury` → `Chronic kidney injury`).

**Dois prompts, mesmas notas.** `generic` (sustentação genérica) contra `modifier` (confronta lado
e tempo explicitamente, com a comparação como objeto da pergunta e não subproduto).
480 chamadas, 11.535 s (3,2 h), 18,8 s/chamada, 7-8 pares de 120 descartados por parsing.

| prompt | eixo | n | AUROC | IC 95% | sens@esp 0,90 |
|---|---|---|---|---|---|
| regex determinístico | `FLIP_LATERALITY` | 60 | **0,607** | [0,55 – 0,67] | 0,10 |
| `generic` | `FLIP_LATERALITY` | 54 | 0,546 | [0,52 – 0,58] | 0,00 |
| `modifier` | `FLIP_LATERALITY` | 54 | 0,591 | [0,53 – 0,65] | 0,17 |
| regex determinístico | `FLIP_ACUITY` | 60 | 0,578 | [0,50 – 0,66] | 0,22 |
| `generic` | `FLIP_ACUITY` | 58 | 0,570 | [0,53 – 0,62] | 0,10 |
| `modifier` | `FLIP_ACUITY` | 59 | **0,632** | [0,58 – 0,69] | 0,14 |

#### Comparar dois ICs sobrepostos não é teste

Os intervalos acima se sobrepõem fortemente, e a leitura ingênua ("0,632 > 0,578, o juiz vence")
é inválida. Como o juiz e o regex pontuaram **as mesmas notas**, a comparação correta é o IC
bootstrap da **diferença pareada**, reamostrando notas:

| comparação | eixo | n | Δ AUROC | IC 95% | veredito |
|---|---|---|---|---|---|
| **`modifier` − `generic`** | **`FLIP_ACUITY`** | 58 | **+0,065** | **[+0,018 – +0,115]** | **significativo** |
| `modifier` − `generic` | `FLIP_LATERALITY` | 54 | +0,045 | [−0,012 – +0,106] | não distinguível |
| `modifier` − regex | `FLIP_ACUITY` | 59 | +0,053 | [−0,034 – +0,142] | não distinguível |
| `modifier` − regex | `FLIP_LATERALITY` | 54 | −0,018 | [−0,104 – +0,064] | não distinguível |
| `generic` − regex | `FLIP_ACUITY` | 58 | −0,009 | [−0,095 – +0,079] | não distinguível |
| `generic` − regex | `FLIP_LATERALITY` | 54 | −0,063 | [−0,132 – +0,004] | não distinguível |

**O único efeito estatisticamente significativo de todo o experimento é o do prompt sobre
acuidade: +0,065 [+0,018 – +0,115].** Reformular a tarefa para confrontar o modificador melhora o
juiz de forma mensurável, **a custo computacional zero** — mesmo modelo, mesma quantização, mesmo
número de chamadas, só o texto da instrução muda. O efeito aponta na mesma direção em
lateralidade (+0,045) mas não atinge significância com n=54.

**Nenhuma configuração de juiz é distinguível do regex em nenhum dos dois eixos.** Os quatro ICs
de diferença contra o regex cruzam zero. A afirmação defensável não é "o regex vence" nem "o LLM
vence", e sim: **com n≈55 por eixo, este estudo não distingue um LLM médico de 27B de uma regra
determinística de 60 linhas** — sendo que a regra custa 10 s para 8.181 variantes e o LLM 3,2 h
para 480 chamadas.

**Potência.** A meia-largura do IC pareado é ~0,09 em n≈55. Para distinguir um Δ de 0,05 seria
preciso reduzi-la a ~0,045, ou seja **n ≈ 215 por eixo** — cerca de 4× a amostra e ~13 h de
inferência por configuração. Isso é dimensionável e fica registrado como trabalho futuro, com o
número, não como "mais dados ajudariam".

**O que nenhuma das abordagens entrega.** Sensibilidade a especificidade fixa de 0,90 fica entre
0,00 e 0,22 em toda a tabela. Para a triagem que o trabalho propõe, *nenhum* dos verificadores é
utilizável neste eixo, independentemente de qual "vence" no AUROC. Esse é o enquadramento honesto
da conclusão.

#### Correção de um erro de leitura próprio

A primeira saída do estágio marcou `modifier`/`FLIP_ACUITY` com "supera o regex" usando um limiar
fixo de 0,628, herdado da amostra **aleatória** anterior. A barra correta nesta amostra é 0,578
(acuidade) e 0,607 (lateralidade), recalculada nas mesmas 120 notas. O limiar fixo e a comparação
de ICs sobrepostos teriam produzido uma afirmação mais forte do que os dados sustentam; a
diferença pareada é o que a sustenta.

### 5.7 Escala e especialização: o pós-treino médico **piora** a lateralidade — *RETRATADO*

> **RETRATAÇÃO (25/11/2026).** O efeito de especialização reportado abaixo
> — $-0{,}083$ $[-0{,}155; -0{,}016]$, significativo — **não sobreviveu** ao
> aumento de amostra. Com $n{=}196$ pareado (§5.10) ele vale $-0{,}026$
> $[-0{,}060; +0{,}007]$: um terço do tamanho, intervalo cruzando zero. Era
> inflação de amostra pequena. A seção fica preservada porque o episódio é
> material de *Metodologia*: um efeito significativo em $n{=}54$ desapareceu em
> $n{=}196$, o que é exatamente o risco que a execução de potência existia para
> medir. As conclusões sobre **escala** (nula) e sobre **nada superar a regra**
> seguem válidas e agora bem mais apertadas.


Três modelos, mesmo prompt `modifier`, **mesmas 120 notas**, comparação pareada.
O controle é limpo por construção: `gemma3:27b-q8` é exatamente o modelo-base do qual o
`medgemma:27b-q8` foi pós-treinado, na mesma quantização e no mesmo tamanho, de modo que a
diferença entre os dois isola **só** o pós-treino médico. O `openbiollm:70b-q4km` acrescenta
2,6× de parâmetros. Custo: `gemma3` 7.151 s, `openbiollm` ~10.081 s, `medgemma` recuperado do
cache em 0 s.

| eixo | regra | `gemma3:27b` | `medgemma:27b` | `openbiollm:70b` |
|---|---|---|---|---|
| `FLIP_LATERALITY` ($n$=54) | 0,611 | **0,675** | 0,591 | 0,640 |
| `FLIP_ACUITY` ($n$=59) | 0,580 | 0,591 | **0,632** | 0,606 |

#### Diferenças pareadas

| comparação | eixo | Δ AUROC | IC 95% | veredito |
|---|---|---|---|---|
| **`medgemma` − `gemma3` (especialização)** | **lateralidade** | **−0,083** | **[−0,155; −0,016]** | **significativo** |
| `medgemma` − `gemma3` (especialização) | acuidade | +0,040 | [−0,005; +0,088] | não disting. |
| 70B − `medgemma` 27B (escala) | lateralidade | +0,049 | [−0,014; +0,110] | não disting. |
| 70B − `medgemma` 27B (escala) | acuidade | −0,027 | [−0,075; +0,019] | não disting. |
| 70B − `gemma3` 27B (escala) | lateralidade | −0,035 | [−0,111; +0,039] | não disting. |
| 70B − `gemma3` 27B (escala) | acuidade | +0,014 | [−0,040; +0,071] | não disting. |
| `gemma3` − regra | lateralidade | +0,065 | [−0,016; +0,148] | não disting. |
| `medgemma` − regra | lateralidade | −0,017 | [−0,102; +0,067] | não disting. |
| 70B − regra | lateralidade | +0,030 | [−0,046; +0,111] | não disting. |
| `gemma3` − regra | acuidade | +0,013 | [−0,074; +0,096] | não disting. |
| `medgemma` − regra | acuidade | +0,053 | [−0,036; +0,144] | não disting. |
| 70B − regra | acuidade | +0,027 | [−0,061; +0,117] | não disting. |

**1. O pós-treino médico degrada significativamente a lateralidade: −0,083 [−0,155; −0,016].**
É o segundo — e último — efeito significativo de todo o trabalho, e vai contra a hipótese que
motivou baixar o MedGemma. O sinal ainda se inverte entre eixos: na acuidade a especialização
aponta para cima (+0,040), sem significância. Portanto a especialização **não é uniformemente
benéfica**, e no eixo clinicamente mais perigoso ela custa. A comparação é limpa porque
`gemma3-27b-it` é o próprio modelo-base; não há confusão com escala nem com caminho de
decodificação.

**2. Escala não faz nada.** 2,6× de parâmetros não move nada distinguível em nenhum eixo, em
nenhuma direção — as quatro comparações de escala cruzam zero, e duas delas apontam para baixo.
O 70B custa ~50 s por chamada contra ~29 s dos 27B.

**3. Nada supera a regra.** As seis comparações modelo-contra-regra cruzam zero. Com $n$ entre 54
e 59, nenhum dos três modelos abertos se distingue de 60 linhas de expressão regular.

**4. O melhor ponto de operação do estudo inteiro** é `gemma3:27b-q8` em lateralidade, com
sensibilidade de **0,31** a especificidade 0,90 — o dobro de qualquer outra configuração, e ainda
assim insuficiente para triagem.

**Nota de leitura.** O AUROC da regra muda ligeiramente nesta tabela (0,611 e 0,580 contra 0,607 e
0,578 em §5.6) porque o subconjunto pareado descarta notas em que **qualquer** um dos três
modelos falhou o parsing. Comparar nas mesmas notas é o que torna as diferenças interpretáveis;
o preço é um denominador um pouco menor.

### 5.8 Execução de potência em $n{=}215$: o null fica apertado e a especialização cai

1.720 chamadas, 18.042 s (5,0 h), dois modelos de 27B, amostragem proposital, comparação pareada.
Tudo o que estava na fronteira em $n\approx55$ foi resolvido — e no sentido conservador.

| eixo | $n$ pareado | regra | `gemma3:27b` | `medgemma:27b` |
|---|---|---|---|---|
| `FLIP_LATERALITY` | 196 | **0,637** | 0,632 | 0,605 |
| `FLIP_ACUITY` | 211 | 0,594 | 0,618 | **0,623** |

| comparação | eixo | $n{=}54$--59 (antes) | **$n{\approx}200$ (agora)** | veredito |
|---|---|---|---|---|
| `medgemma` − `gemma3` | lateralidade | −0,083 **[−0,155; −0,016]** sig. | **−0,026 [−0,060; +0,007]** | **não disting.** |
| `medgemma` − `gemma3` | acuidade | +0,040 [−0,005; +0,088] | **+0,005 [−0,016; +0,027]** | não disting. |
| `gemma3` − regra | lateralidade | +0,065 [−0,016; +0,148] | **−0,005 [−0,053; +0,041]** | não disting. |
| `medgemma` − regra | lateralidade | −0,017 [−0,102; +0,067] | **−0,031 [−0,077; +0,015]** | não disting. |
| `gemma3` − regra | acuidade | +0,013 [−0,074; +0,096] | **+0,024 [−0,023; +0,072]** | não disting. |
| `medgemma` − regra | acuidade | +0,053 [−0,036; +0,144] | **+0,030 [−0,016; +0,077]** | não disting. |

**1. A especialização era ruído.** O efeito caiu de −0,083 para −0,026 e perdeu significância.
Na acuidade praticamente desapareceu: +0,040 → +0,005. Nenhuma das duas direções se sustenta.
O que parecia o achado mais contraintuitivo do trabalho era inflação de amostra pequena — um
lembrete de que um IC que mal exclui zero em $n{=}54$ merece desconfiança, não manchete.

**2. O null deixou de ser ignorância e virou medida.** Antes, "não distinguível" significava
meia-largura de ~0,09, ou seja, incapacidade de ver um efeito moderado. Agora as meias-larguras
estão entre **0,021 e 0,048**: a afirmação é que, se existe diferença entre um LLM aberto de 27B
e sessenta linhas de regex nesta tarefa, **ela é menor que ~0,05 de AUROC**. Isso é um resultado,
não uma lacuna.

**3. A regra é a melhor em lateralidade** (0,637 contra 0,632 e 0,605), embora dentro do ruído.
Em acuidade os dois modelos ficam ligeiramente à frente (0,618 e 0,623 contra 0,594), também
dentro do ruído.

**4. Custo da certeza.** 5,0 h de inferência para converter seis "não sei" em seis "não há
diferença apreciável". O cache tornou reutilizáveis as 240 chamadas já feitas, e o cliente
sobreviveu a uma troca de rede e a uma chamada travada de 30 min graças ao reparo da §6.12.

### 5.9 Transferência para o português: o instrumento **silencia**, não degrada

O verificador de modificadores é feito de expressões regulares **em inglês**, de modo que sua
transferência é literalmente mensurável. Três condições sobre as mesmas 200 notas, tradução com
`Helsinki-NLP/opus-mt-en-ROMANCE` (Apache-2.0, escolhido sobre o NLLB-200 por este ser CC-BY-NC
e conflitar com a exigência de recursos abertos). 3.775 textos únicos traduzidos em 622 s.

| eixo | condição | $n$ | AUROC | IC 95% | sens@esp 0,90 | **confrontável** |
|---|---|---|---|---|---|---|
| `FLIP_LATERALITY` | `en` original | 100 | 0,613 | [0,57; 0,66] | 0,15 | 92,0% |
| `FLIP_LATERALITY` | `pt`, léxico **inglês** | 100 | **0,510** | [0,50; 0,53] | 0,00 | **2,0%** |
| `FLIP_LATERALITY` | `pt`, léxico **português** | 100 | **0,722** | [0,66; 0,78] | **0,39** | 80,0% |
| `FLIP_ACUITY` | `en` original | 100 | 0,606 | [0,55; 0,66] | 0,23 | 88,0% |
| `FLIP_ACUITY` | `pt`, léxico **inglês** | 100 | **0,500** | [0,50; 0,50] | 0,00 | **0,0%** |
| `FLIP_ACUITY` | `pt`, léxico **português** | 100 | 0,573 | [0,50; 0,65] | 0,00 | 65,0% |

**1. Sem portar o léxico, o instrumento não degrada: ele silencia.** A fração de itens
confrontáveis cai de 92% para **2%** em lateralidade e de 88% para **0%** em acuidade, e o AUROC
vai a exatamente 0,500 com intervalo degenerado. Não é perda gradual de desempenho — é ausência
total de sinal. A distinção importa para quem fosse aplicar o verificador a laudos em português
sem adaptá-lo: o resultado não seria "pior", seria **silêncio que se parece com ausência de
defeito**. É o modo de falha mais perigoso possível num instrumento de triagem.

**2. Portar o léxico recupera — e em lateralidade ultrapassa o original.** 0,722 contra 0,613, com
sensibilidade de **0,39** a especificidade 0,90, o **melhor ponto de operação de todo o
trabalho**, quase o dobro do melhor resultado em inglês. A explicação plausível é gramatical: o
português marca lateralidade com adjetivo flexionado (`direito`/`direita`,
`esquerdo`/`esquerda`), ao passo que o inglês `right` é ambíguo entre lado e correção, de modo
que o padrão inglês casa em contextos não anatômicos. A tradução, ao normalizar a construção,
**desambigua**. Exemplo observado: *``Right lower extremity ischemia''* →
*``Isquemia direita inferior''*.

**3. Os dois eixos não transferem igual.** Acuidade recupera só parcialmente (0,573 contra 0,606;
confrontável 65% contra 88%): a tradução dilui ou parafraseia marcadores temporais com mais
frequência do que marcadores de lado. A transferência é, portanto, **específica do eixo**, e
reportá-la como um número único esconderia isso.

**Ressalva que limita a leitura.** Este é texto clínico **inglês traduzido por máquina**, não
redação clínica nativa em português. Laudos brasileiros reais diferem em registro, abreviatura e
convenção, e nada aqui estima esse segundo salto. O que a sonda mede é o custo da língua sobre o
instrumento, mantida a fonte constante — não o desempenho sobre laudos do SUS.

### 5.10 Ablação de embedder: dois modelos abertos discordam no capítulo CID em 34,6% dos itens

`NeuML/pubmedbert-base-embeddings` (Apache-2.0, 110 M parâmetros, pré-treinado em PubMed) contra
`all-MiniLM-L6-v2` (22 M, genérico), ambos sobre os mesmos 287.621 itens e as mesmas 98.186
descrições do CMS. Custo: 3.144 s contra 573 s — 5,5× mais caro.

| métrica | MiniLM | PubMedBERT | Δ |
|---|---|---|---|
| casa em código **"unspecified"** | 27,9% | **11,2%** | **−16,7 pp** |
| casa em código faturável | 67,9% | 64,7% | −3,2 pp |
| cosseno top-1 médio | 0,691 | 0,693 | +0,002 |
| margem 1º–2º média | 0,029 | 0,031 | +0,002 |
| τ calibrado | 0,525 | 0,533 | — |

A queda de 16,7 pontos em casamentos "unspecified" é o ganho esperado de um encoder de domínio:
ele alcança o código específico em vez de parar no guarda-chuva vago.

**Nos erros catalogados em §5.3, o resultado é misto — corrige um, mantém um, quebra um:**

| item | MiniLM | PubMedBERT | veredito |
|---|---|---|---|
| `hyperthroidism` (typo) | E213 Hiperparatireoidismo | **E05 Tireotoxicose [hipertireoidismo]** cos 0,82 | **corrigido** — órgão certo |
| `ge reflux disease` | K21 DRGE | K21 DRGE | ambos certos |
| `history of multiple strokes` | Z823 história **familiar** | Z823 história **familiar** | ambos errados, igual |
| `fall complicated by laceration` | S3753 laceração de trompa | S9782XS esmagamento de pé **esquerdo**, sequela | ambos errados, PubMedBERT inventa lateralidade |
| `urnary tract infection` (typo) | **N390 ITU** | P393 ITU **neonatal** | **regressão** — inventa neonatal |

#### O número que importa

| concordância entre os dois embedders | sobre 287.621 itens |
|---|---|
| mesmo código exato | **27,0%** |
| mesma categoria de 3 caracteres | **48,3%** |
| mesmo capítulo | **65,4%** |

**Dois embedders abertos e defensáveis discordam do capítulo CID em 34,6% dos itens — e, sem
códigos faturados como gold, nenhum dos dois é árbitro.**

Isso muda como a camada tem de ser reportada. Consequências, em ordem de gravidade:

1. **Reportar os números de um único embedder como "a" especificidade seria enganoso.** A variância
   atribuível à escolha de modelo é da ordem da variância que se pretende medir. A camada ICD
   precisa aparecer no artigo como **análise de sensibilidade entre embedders**, não como medição.
2. **As marcas de capítulo R (sintoma) e Z (fator de saúde) são instáveis.** Elas vinham sendo
   usadas como detecção de contaminação de tipo derivada do CMS em vez de léxico escrito à mão —
   o que continua correto em princípio, mas 34,6% de discordância de capítulo significa que o
   *roteamento até o capítulo* é frágil. Os agregados coincidem (6,8% vs 6,6% em R; 5,2% vs 5,1%
   em Z), então a **taxa** é estável mesmo quando a **atribuição por item** não é. Essa distinção
   precisa estar explícita.
3. **A decisão de dispensar o credenciamento PhysioNet (§1.1) deixa de ser uma limitação
   hipotética e passa a ser medida.** Sem `diagnoses_icd`, não há como escolher entre os dois
   embedders nem estimar o erro de nenhum deles. O custo daquela decisão agora tem número: 34,6%.
4. Reforça §5.3: a camada é utilizável **ordinalmente e em agregado** (profundidade média, taxa de
   faturável, taxa de "unspecified"), e **nunca** como atribuição de código por item.

**Nenhum dos dois é "o melhor".** PubMedBERT é claramente superior em terminologia
(`hyperthroidism` → tireoide) e em evitar códigos vagos, e claramente inferior em um typo comum
(`urnary tract infection` → neonatal). O artigo reporta os dois, com o Δ como medida da incerteza
do instrumento — que é a informação honesta disponível sem gold.

### 5.11 Verificação inicial do juiz (teste de fumaça, 1 nota)

Nota `10000248-DS-10`. Diagnósticos reais: *Acute muscular hematoma, right flank* e *Hemophilia,
factor VIII deficiency*. Injeção: `Leukocytosis`, refutado por `WBC 1–6,6 (n=5, sem marca de
anormalidade)`.

| modelo | CLEAN | INJECTED | lacuna | ancoragem verbatim | schema | por chamada |
|---|---|---|---|---|---|---|
| `medgemma:27b-q8` | 100,0 | 70,0 | **+30,0** | 100% | sim | 12–24 s |
| `openbiollm:70b-q4km` | 100,0 | 70,0 | **+30,0** | 100% | sim | 22–40 s |

Ambos marcaram o `Leukocytosis` injetado como `unsupported` com citação vazia — a resposta
correta. **MedGemma chega ao mesmo veredito 2,3× mais rápido com 2,3× menos parâmetros.** Isso o
torna o cavalo de batalha e o 70B o braço de qualidade: ~1,7 h contra ~2,8 h para 400 notas.

**É n=1.** Prova que o pipeline funciona com os dois modelos; não é evidência de concordância
geral. Só o benchmark estabelece isso.

**Divergência que importa:** no item injetado o OpenBioLLM devolveu `conf=1` e o MedGemma
`conf=5`. Ambas as leituras são defensáveis — "não tenho certeza" contra "tenho certeza de que
não é sustentado" — logo **confiança não é comparável entre modelos** sem calibração contra o
conjunto humano. É a razão concreta para a regressão isotônica já prevista.

---

## 6. Erros cometidos e correções

Registro honesto. Vários destes são achados metodológicos por direito próprio.

### 6.1 Segmentação: 27% de seções falsamente vazias

Um regex genérico `^[A-Z][A-Za-z ]*:` parece equivalente a ancorar em cabeçalhos conhecidos e não
é: quebra em subcabeçalhos internos como `Primary Diagnosis:`, fazendo a seção parecer vazia.
Relatava **27% de seções de diagnóstico vazias; a taxa verdadeira é 0,00%**. Correção: cortar
sempre no próximo cabeçalho da lista canônica de 26.

### 6.2 `___` colide com o padrão de régua horizontal

`^[=\-_~*]{3,}$` casa com o marcador de desidentificação. Tratá-lo como régua faz a linha
*anterior* parecer subcabeçalho sublinhado e a apaga em silêncio. Correção: remover `_` da classe.

### 6.3 `acute`/`chronic` como palavras-chave de posição consomem diagnósticos reais

Um padrão como `^(acute|chronic)\b.*:?$` engole `acute diverticulitis`, `Chronic Subdural
Hematoma`, `Acute myeloid leukemia`. Correção: exigir substantivo de diagnóstico explícito mais
`:` final ou régua; só `Primary:`/`Secondary:` valem sozinhos.

### 6.4 Subcabeçalhos com marcador perdiam a atribuição inteira

`#PRIMARY:` não era reconhecido porque a detecção rodava antes da remoção do marcador de lista.
O dano silencioso era maior que o item espúrio: **todos os itens seguintes perdiam a atribuição
primário/secundário**. Correção: classificar cabeçalho duas vezes, antes e depois de remover o
marcador. Vazamento caiu de 1,277% para **0,0000%** em 8.000 notas.

### 6.5 Prompt em português degradando modelo treinado em inglês

Erro de desenho meu. O MIMIC é inglês dos EUA e o OpenBioLLM é Llama-3 pós-treinado em texto
biomédico em inglês. Com instrução em português sobre texto clínico em inglês, o modelo:

- concatenava fragmentos de todo o pacote numa única cadeia separada por vírgulas, de modo que
  nenhuma citação era substring contígua — **ancoragem verbatim 0%**;
- emitia **a mesma evidência para todos os itens**, ou seja, não discriminava;
- lia `confidence` numa escala 0–1 apesar do esquema dizer 0–100 (1 valida em [0,100], então a
  gramática não pegava).

**Trocar o prompt para inglês corrigiu os três de uma vez** e reduziu a latência de ~46 s para
~25 s. O sintoma não era falha evidente, era degradação silenciosa. Vale uma frase na
*Metodologia*: o idioma do prompt tem de acompanhar o idioma do corpus, e o braço em português
permanece uma sonda de tradução medida à parte.

### 6.6 Escala de confiança e métrica de ancoragem

`confidence` passou a ordinal **1–5 com âncoras verbais** — modelos pequenos se agrupam nos
extremos de escalas largas. E a ancoragem passou a ser condicionada a o modelo **afirmar**
sustentação: citação vazia num veredito `unsupported` é a resposta certa, não falha de ancoragem;
contá-la como falha confundiria "não citou" com "corretamente não tinha o que citar", justamente
nas notas em que injetamos.

Passaram a ser reportadas **duas** medidas: contiguidade estrita (a manchete, que é o que "citar
verbatim" significa) e fração de fragmentos presentes (separa *inventar* texto de *concatenar*
trechos reais — modos de falha muito diferentes).

### 6.7 Coleta de lixo de blobs quebrou um modelo registrado

Ao remover blobs órfãos do Ollama, o `openbiollm:70b-q4km` deixou de resolver. **O ID de um
modelo é o digest do seu próprio manifesto, guardado como blob que nenhum manifesto referencia** —
uma varredura do conjunto referenciado por `config`/`layers` nunca o enxerga.

A verificação pós-operação com `ollama show` pegou na hora, e a recuperação foi barata porque o
blob de pesos sobreviveu: novo Modelfile com `FROM <blobs>/sha256-<pesos>` e `ollama create`
re-registra em segundos, reportando "using existing layer", sem rebaixar 40 GB.

Lição operacional: **verificar todo modelo com `ollama show` antes e depois de qualquer remoção
de blob**, e nunca remover em lote. A remoção cirúrgica subsequente — um blob verificado como não
referenciado por ambas as árvores de manifesto e não sendo auto-digest de nenhum — liberou
39,6 GiB sem incidente.

### 6.8 Diagnóstico errado sobre acesso pela rede, depois corrigido

Atribuí inicialmente a `OLLAMA_ORIGINS` o bloqueio de acesso pelo tailnet. **Estava errado.**
Testado com o host do tailnet listado explicitamente e com `*`; ambos carregam na configuração do
servidor e nenhum resolve.

O teste decisivo: um `http.server` trivial em `0.0.0.0:18080` responde em 127.0.0.1,
100.80.182.52 **e** 192.168.0.179. A máquina roteia bem. O firewall de aplicação do macOS está
ativo (State = 1, block-all desligado) e o binário `ollama` **não** consta em
`socketfilterfw --listapps`, enquanto o Python consta. ALF filtra o binário do Ollama.

Sintoma a reconhecer: servidor loga `Listening on [::]:11434`, o TCP conecta, e a conexão fecha
**sem resposta HTTP** — `curl` devolve `000`, netstat mostra `CLOSE_WAIT`. Falha igual *a partir
da própria macoder* contra o seu próprio IP de tailnet, o que descarta a rede.

**Resolvido em 23/11/2026.** Liberado o binário no ALF
(`socketfilterfw --add` e `--unblockapp` sobre `/opt/homebrew/bin/ollama`); a lista passou a
conter `(Allow incoming connections)` e o acesso direto pelo tailnet funciona, tanto por IP
quanto por nome. O túnel SSH foi desativado; `OLLAMA_URL=http://macoder:11434`. Juiz reverificado
por essa rota: `medgemma:27b-q8` devolveu score 70,0 com ancoragem verbatim de 100% na variante
injetada, em 27 s.

Observação de manutenção: uma atualização do Homebrew muda o caminho no Cellar, então a regra do
ALF pode precisar ser readicionada.

### 6.9 `ollama pull hf.co/...` trava em arquivos grandes

Reproduzido **duas vezes** no mesmo arquivo de 28,7 GB: baixa todos os 28.707.605.504 bytes
(conferidos byte a byte contra a API do Hub) e então dorme indefinidamente na finalização, com
0% de CPU, um socket aberto e os 30 trabalhadores de chunk ociosos. Contorno: `hf download`
seguido de `ollama create`, que foi o caminho que funcionou para os 42,5 GB do OpenBioLLM.

### 6.10 Medir progresso de download com `du` dá falso negativo

`du` sobre o diretório subestima e atrasa em relação ao arquivo `.incomplete` esparso que o Xet
escreve. Uma leitura dizia "0,0 MB/s, parado" quando `stat -f%z` sobre o próprio `.incomplete`
mostrava **63,2 MB/s em 32 conexões**. Medir sempre o arquivo, nunca o diretório.

### 6.11 Erros menores de implementação

- `f.tell()` dentro de `csv.reader` levanta `OSError` — exige gerador de linhas binárias.
- `@dataclass(slots=True)` não tem `__dict__`; usar `dataclasses.asdict`.
- Um walrus numa list comprehension (`[DEG := ...]`) sombreou o módulo `DEG` importado.
- `ollama create` a partir de GGUF local custa **2× o disco**: copia para `blobs/` enquanto o
  original permanece. O nome do blob *é* o sha256 do conteúdo, então o arquivo avulso é
  descartável depois. `ollama pull hf.co/...` escreveria uma cópia só — se não travasse.
- O Ollama 0.40 mantém **duas árvores de manifesto** lado a lado
  (`manifests-v2/ollama.com/library/` e `manifests/registry.ollama.ai/library/`); auditar só uma
  declara os blobs da outra como órfãos.

---

## 7. Ameaças à validade

1. **Construto.** Qualidade de documentação ≠ acurácia diagnóstica. Declarado no resumo.
2. **Circularidade de autoconsistência.** O mesmo autor escreveu diagnóstico e evidência, logo
   métricas de consistência interna medem em parte hábito de escrita. Os operadores sintéticos
   rompem esse acoplamento de forma controlada.
3. **Circularidade instrumento–verdade-base.** Quem escreve a rubrica escreve os operadores.
   Mitigação: derivar a rubrica de PDQI-9/PDSQI-9 (externa), **pré-registrar por hash de commit
   antes** de construir os operadores, e reportar os braços independentes de operador (conjunto
   humano, códigos no corpus, sonda de implicação) separadamente dos AUROC.
4. **Efeitos de teto.** 95,905% têm seção de diagnóstico; 67,8% são "Ambulatory - Independent".
   Pouca variância natural, daí o paradoxo do κ e correlações atenuadas por amplitude restrita —
   exatamente por isso a degradação sintética é a única rota para contraste por eixo em n adequado.
5. **Artefatos de desidentificação.** 4,18% dos itens de diagnóstico e 8,5% das entradas de
   medicação contêm `___`; mediana 51 por nota. Usar a contagem como covariável em toda análise e
   reportar o coeficiente converte "a desidentificação pode afetar os escores" em "a
   desidentificação deprime a estimativa de especificidade em X (IC 95% …), logo nosso número é um
   piso por essa margem".
6. **~1.900 registros perdidos** e **17.663 da cauda ressincronizada** — tratados por regressão de
   tendência sobre `subject_id` e por TOST com verificação de vocabulário fechado.
7. **Centro único, inglês dos EUA, peso de UTI, MEDICINE 59%.** Não transfere para laudos
   brasileiros; a sonda de tradução delimita o quanto.
8. **Fraqueza do juiz.** Toda concordância é piso, com a curva de escala carregando o argumento.
9. **Licenças.** Nem OpenBioLLM (llama3) nem MedGemma (HAI-DEF) são OSI-abertos. São pesos
   abertos. O artigo precisa de uma coluna de licença na tabela de modelos e de uma frase na
   *Metodologia* — a restrição do enunciado é "somente modelos abertos" e a distinção é real.
10. **Confiança não calibrada entre modelos** (§5.3).

---

## 8. Conformidade

MIMIC-IV-Note está sob o DUA do PhysioNet, que proíbe redistribuição.

- Texto de nota **nunca** vai para o GitHub: `data/` inteiro no `.gitignore` exceto `fixture/`,
  com verificação de pré-commit sobre marcadores de gabarito.
- Exemplos qualitativos no artigo têm de ser imitações sintéticas escritas à mão e rotuladas como
  tais. Não colar seções de diagnóstico reais, nem curtas.
- Nenhum texto vai para API hospedada. Todo modelo roda localmente ou na macoder, pela rede
  privada do próprio autor. Isso é simultaneamente a exigência "somente modelos abertos" do
  enunciado e o tratamento correto do dado — vale um parágrafo na *Introdução*, enquadrando a
  restrição como característica ética e não como limitação.
- Os pacotes de evidência atravessam o Tailscale entre duas máquinas do mesmo autor. Fica
  registrado; não é redistribuição a terceiros.

---

## 9. Estado atual

**Pronto:** índice do corpus completo; parser validado com 0% de vazamento; três camadas de
scorer determinístico; arnês de injeção com 14 operadores e 2 controles negativos; benchmark
executado em n=120; dois modelos médicos importados e verificados; juiz verificado ponta a ponta.

**Em aberto:**

- Executar o benchmark em n ≥ 400 com a coluna do juiz. `s07_benchmark.py` ainda não tem família
  de juiz LLM.
- Baixar `gemma-3-27b-it` em GGUF como controle pareado do MedGemma.
- Construir a camada de ancoragem em ICD-10-CM. Os descritores do CMS são de domínio público.
- Conjunto-ouro do parser com 300 seções marcadas à mão, e o erro de medição induzido pelo parser.
- Conjunto de calibração humana com 150 notas.

---

## 10. Mapeamento para as seções do artigo SBC

| Seção do artigo | Material deste caderno |
|---|---|
| **Resumo** | §1 (construto declarado como documentação, não acurácia); §5.1 (o achado) |
| **1. Introdução** | §1; §8 (pipeline local como característica ética); §5.1 com números |
| **2. Referencial Teórico** | PDQI-9 / PDSQI-9 (§1); literatura de viés de juiz-LLM; §3.3 |
| **3. Metodologia** | §2 (dados e procedência); §4 (pipeline e justificativas); §4.3 (regra de operadores determinísticos); §4.4 (pacote de evidência); §6.5 (idioma do prompt) |
| **4. Resultados** | §2.2–2.7 (parâmetros populacionais); §5.2 (tabela principal); §5.3; §3.1 (latência por modelo) |
| **5. Conclusão** | §7 (ameaças); §2.8 (radiologia fora de escopo); §9 (trabalho futuro) |
| **6. Referências** | fontes citadas em §1 e §3.2 |
| **7. Declaração do uso de IA** | a redigir |

Tabelas e figuras já com dados para serem geradas: procedência do corpus; presença de seções por
região com teste de equivalência; taxonomia de formatos da seção de diagnóstico; qualidade do
parser; estatísticas por item; AUROC por eixo × família; distribuição de tamanho do pacote;
latência × AUROC por modelo.

---

## 11. Reprodutibilidade

- `SEED = 42`; seleção amostral por `blake2b(note_id + "dxq-2026-v1")`, não por `random_state` —
  streamável, independente de ordem, e estável caso os registros perdidos sejam recuperados.
- Inferência com `temperature=0, top_k=1, top_p=1, seed=42`. Registrar tag, digest e quantização
  de cada modelo. Nota honesta: llama.cpp/Metal não é bit-determinístico mesmo a temperatura 0;
  o cache por conteúdo torna os resultados *registrados* reproduzíveis, e o artigo deve dizer isso.
- Cache endereçado por conteúdo em `data/cache/llm/`: uma execução que morre na nota 380/400
  retoma de graça, e o notebook pode ser distribuído com o cache preenchido para que um avaliador
  veja resultados reais sem rodar inferência.
- Ambiente: `requirements.txt` fixado, em venv dedicado — `transformers` 5.22.2 no ambiente base é
  um risco real de conflito para `sentence-transformers`.
