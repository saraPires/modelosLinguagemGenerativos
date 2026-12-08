# LaudoQ

Pipeline de triagem de qualidade de diagnósticos em resumos de alta, com modelos de linguagem
abertos. Projeto da disciplina de Modelos de Linguagem — Mestrado em Computação Aplicada,
Universidade Presbiteriana Mackenzie.

Dois registros acompanham o trabalho:

- **[RESEARCH_LOG.md](RESEARCH_LOG.md)** — os resultados organizados **por achado**, com dados,
  decisões e números medidos. É o que alimenta o artigo.
- **[DiarioDePesquisa.md](DiarioDePesquisa.md)** — o percurso **cronológico**: a ordem real em
  que as coisas foram tentadas, o que cada passo revelou, os caminhos que não deram em nada e
  as conclusões que precisaram ser desfeitas, incluindo uma retratação.

---

## A pergunta

Avaliar automaticamente a qualidade de um laudo pressupõe que os defeitos relevantes sejam
detectáveis. Este trabalho inverte a ordem usual e pergunta primeiro: **este defeito é sequer
detectável?** Comparar modelos sobre uma classe que nenhum deles enxerga mede ruído, e o ranking
resultante é artefato do ruído.

A abordagem óbvia — similaridade entre o diagnóstico e a evidência da nota — é **cega** aos
piores defeitos. Medido em 2.172 notas com cosseno TF-IDF:

| defeito injetado | AUROC |
|---|---|
| troca da seção de diagnóstico inteira | 0,942 |
| substituição de 1 de N diagnósticos | 0,649 |
| **inversão de lateralidade (esquerda↔direita)** | **0,503** |
| **inversão de acuidade (agudo↔crônico)** | **0,502** |

0,50 é moeda ao ar. Um estudo validado apenas com trocas grosseiras concluiria que o método
funciona.

## O que foi medido

Seis famílias de verificador contra catorze operadores determinísticos de injeção de defeito,
mais dois controles negativos cujo escore **não deve** se mover.

**Resultado central.** Inversões de modificador clínico afetam 18,1% e 31,4% das notas, têm
consequência direta, e atravessam as seis famílias com AUROC entre 0,50 e 0,68. A classe de
defeito mais perigosa é a menos detectável.

**O juiz LLM não resolve.** Um modelo médico de 27B com saída estruturada por gramática obteve
citação literal verificada em **100%** das reivindicações — não alucinou — e ainda assim ficou
próximo do azar. O diagnóstico da falha é preciso: ele tem a evidência em mão e não a confronta
com o modificador. *"Right flank bruising and pain"* sustenta igualmente um hematoma à direita e
um à esquerda.

**O prompt importa; o modelo, não.** Reformular a tarefa para que o confronto seja o objeto da
pergunta é o único efeito significativo do trabalho: +0,065 [+0,018; +0,115], a custo
computacional zero. Com $n\approx200$ pareado, nenhum dos modelos se distingue de sessenta
linhas de expressão regular: se há diferença, ela é menor que ~0,05 de AUROC.

**Uma retratação.** Em $n{=}54$ o pós-treino médico parecia degradar significativamente a
lateralidade (−0,083 [−0,155; −0,016]). Com $n{=}196$ o efeito virou −0,026 [−0,060; +0,007].
Era inflação de amostra pequena. Fica registrado porque é instrutivo.

## Dados

MIMIC-IV-Note v2.2 `discharge.csv` — 329.877 notas, recuperadas byte-a-byte de um gzip
corrompido. **Não acompanham este repositório**: o DUA do PhysioNet proíbe redistribuição, e
nada derivado do texto é versionado aqui. Aponte `LAUDOQ_DATA_DIR` para a sua própria cópia.

## Estágios

| | |
|---|---|
| `s01_index_notes` | passada única sobre 3,3 GB → índice Parquet de 27 MB com offset de bytes |
| `s04_icd_ground` | ancoragem no ICD-10-CM do CMS (domínio público) |
| `s06_degrade` | 14 operadores de injeção + 2 controles negativos |
| `s07_benchmark` | AUROC por operador × família |
| `s08_modifier_probe` | inversões isoladas, amostragem proposital, 2 prompts, 3 modelos |
| `s09_tables` / `s10_figures` | tabelas e figuras do artigo |
| `s11_pt_transfer` | sonda de transferência para o português |

Módulos de apoio: `csvstream` (leitura com offset), `sections` (segmentação), `dxparse`
(itens de diagnóstico), `labs` (tabela de exames e regras de refutação), `modifiers`
(confronto de lateralidade e acuidade), `scorers`, `judge`, `llm_client`, `sampling`.

## Execução

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

export LAUDOQ_DATA_DIR=/caminho/para/os/dados
python3 src/s01_index_notes.py              # ~180 s sobre 3,3 GB
python3 src/s04_icd_ground.py               # baixa o ICD-10-CM do CMS
python3 src/s07_benchmark.py --n 400        # AUROC por operador × família
python3 src/s09_tables.py && python3 src/s10_figures.py
```

Com juiz LLM, via Ollama:

```bash
export OLLAMA_URL=http://<host>:11434
python3 src/s07_benchmark.py --n 400 --judge medgemma:27b-q8 --judge-notes 100
```

O artigo compila com `tectonic paper/main.tex`.

### Notas de operação

Três armadilhas que custaram tempo e estão documentadas no caderno:

- **O cache do cliente LLM é essencial.** Ele é endereçado por conteúdo, de modo que reexecutar
  um estágio é instantâneo e uma execução interrompida retoma de graça. Numa ocasião recuperou
  2,1 h de inferência em 0 s.
- **Ollama com `OLLAMA_MAX_LOADED_MODELS=1`** descarrega e recarrega o modelo inteiro ao trocar
  de tag; a primeira chamada depois da troca pagava essa conta dentro do próprio limite de tempo
  e derrubava a execução. Daí o pré-aquecimento por fase e o limite de 1800 s.
- **O backend MLX do Ollama não suporta saída estruturada** (`501`). Só o backend GGUF aceita
  gramática; o cliente cai para JSON pedido no prompt e reporta a taxa de falha por backend.

## Conformidade

O `.gitignore` bloqueia todo artefato derivado do texto das notas, e `.githooks/pre-commit`
recusa commits que carreguem os marcadores do gabarito de resumo de alta. Nenhum texto clínico
é enviado a API hospedada: todos os modelos rodam localmente. Exemplos no artigo são imitações
sintéticas escritas à mão, rotuladas como tais.

Para ativar o gancho num clone novo:

```bash
git config core.hooksPath .githooks
```

## Licenças dos modelos

Nem todos os pesos abertos são licenças abertas, e o artigo declara a distinção:
Qwen2.5 e BioMistral são Apache-2.0; Gemma 3 segue os *Gemma Terms of Use*; MedGemma segue as
*Health AI Developer Foundations*; derivados do Llama 3 seguem a *Llama 3 Community License*.
As descrições do ICD-10-CM do CMS são domínio público, enquanto UMLS e SNOMED CT são gratuitos
mas licenciados — e por isso deliberadamente evitados.
