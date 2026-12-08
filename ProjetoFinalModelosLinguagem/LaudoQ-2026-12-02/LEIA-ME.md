# LaudoQ — pacote de distribuição · 2026-12-02

**Projeto:** Avaliando a Qualidade de Laudos Médicos com o uso de LLMs
**Autores:** Rodrigo Madera, Sara Regina, Tiago Carvalho
Mestrado em Computação Aplicada — Universidade Presbiteriana Mackenzie

---

## Por onde começar

| quero… | abra |
|---|---|
| ler o trabalho | **`LaudoQ-2026-12-02-artigo.pdf`** (14 páginas) |
| entender um resultado em detalhe | `docs/RESEARCH_LOG.md` — organizado **por achado** |
| entender como chegamos lá | `docs/DiarioDePesquisa.md` — **cronológico**, inclui os erros |
| rodar o pipeline | `docs/README.md` e `src/` |
| recompilar o artigo | `paper/` — `tectonic main.tex` |

## O que está aqui

```
LaudoQ-2026-12-02-artigo.pdf      o artigo compilado, formato SBC
paper/                 fonte LaTeX, bibliografia, template SBC
src/                   14 módulos do pipeline
tables/                11 tabelas, em .tex e .csv
figures/               4 figuras, em .pdf e .png
docs/                  README, caderno de pesquisa, diário
requirements.txt       dependências fixadas
.githooks/pre-commit   guarda que recusa commits com texto de nota
```

## O que **não** está aqui, e por quê

**Os dados.** O MIMIC-IV-Note está sob o acordo de uso credenciado do PhysioNet, que proíbe
redistribuição. Nenhum artefato derivado do texto das notas acompanha este pacote — nem o corpus,
nem o índice, nem as seções de diagnóstico extraídas, nem as transcrições do juiz. Para rodar o
pipeline é preciso ter a própria cópia e apontar `LAUDOQ_DATA_DIR` para ela.

As tabelas e figuras aqui contêm apenas contagens, taxas e intervalos — nenhum texto clínico.
Os exemplos citados no artigo são imitações sintéticas escritas à mão.

**Os modelos.** Rodam localmente via Ollama; não são redistribuídos. As tags usadas estão no
caderno de pesquisa, com licença de cada uma.

## Estado do trabalho

**O que está fechado.** Corpus indexado com parâmetros populacionais sobre as 329.877 notas;
segmentador com vazamento de subcabeçalho em 0,0000%; seis famílias de verificador; benchmark com
catorze operadores de injeção e dois controles negativos em n=400; juiz LLM com n≈200 pareado,
dois prompts e três modelos; ablação de embedder; sonda de transferência para o português;
artigo completo em 14 páginas.

**O que não foi feito, e está declarado no artigo:**

| pendência | custo estimado |
|---|---|
| conjunto-ouro de 300 seções marcadas à mão, para o F1 de fronteira do segmentador | ~1 dia |
| calibração contra anotação clínica humana (~150 notas) | ~15 h |
| credenciamento PhysioNet, para o *gold* de código faturado | 1 a 4 semanas |
| corpus de radiologia (o arquivo de origem também está corrompido) | outro projeto |

**Exigências do enunciado ainda em aberto:** o notebook Colab executável de ponta a ponta e o
repositório GitHub público. O pipeline roda localmente por linha de comando; nada nele depende
de um notebook, mas o enunciado pede um.

## Resumo dos achados

1. **Inversões de modificador clínico** — trocar esquerda por direita, agudo por crônico —
   afetam 18,1% e 31,4% das notas e atravessam as seis famílias de verificador com AUROC entre
   0,50 e 0,68. A classe de defeito mais perigosa é a menos detectável.
2. **O juiz LLM não resolve**, apesar de citação literal verificada em 100% das reivindicações.
   O mecanismo da falha é preciso: ele tem a evidência em mão e não a confronta com o modificador.
3. **Sessenta linhas de expressão regular igualam um modelo de 27B** nesse eixo. Com n≈200
   pareado, qualquer diferença entre eles é menor que 0,05 de AUROC.
4. **O prompt é o único efeito significativo** de todo o trabalho: +0,065 [+0,018; +0,115], a
   custo computacional zero. Escala não move nada.
5. **Uma retratação.** Um efeito de especialização significativo em n=54 desapareceu em n=196.
   Registrado por ser instrutivo.
6. **Transferência de língua falha em silêncio.** Aplicado ao português sem portar o léxico, o
   verificador não degrada: para de encontrar o que confrontar em 98% dos itens e devolve AUROC
   de exatamente 0,500 — indistinguível, num painel, de laudos sem defeito.

## Verificação de conformidade

Este pacote foi conferido contra: artefatos de dados (`.parquet`, `.jsonl`, `.gguf`, `.gz`),
nomes de arquivo do corpus, marcadores do gabarito de resumo de alta em qualquer arquivo de
texto, e linhas longas em CSV. Resultado: limpo.
