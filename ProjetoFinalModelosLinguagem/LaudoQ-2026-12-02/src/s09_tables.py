"""
s09_tables.py
=============
**Estágio 9** — gera as tabelas LaTeX que `paper/main.tex` consome.

Toda tabela sai de artefato medido (`tables/*.csv`, `data/interim/*.parquet`) ou de
constante com **procedência anotada** no próprio código. Nenhum número é digitado
no `.tex` à mão: assim um número do artigo nunca divergir do número do pipeline.

Uso:
    python3 src/s09_tables.py
"""
from __future__ import annotations

import pandas as pd

import config as C
from utils import save_table

# --------------------------------------------------------------------------- #
# Constantes medidas. Procedência de cada bloco indicada no comentário.        #
# --------------------------------------------------------------------------- #
# s01_index_notes.py sobre o corpus completo (329.877 notas, 179,9 s).
CORPUS = [
    ("Registros", "329.877"),
    ("Registros malformados", "0"),
    ("note\\_id duplicados", "0"),
    ("Sujeitos distintos", "145.071"),
    ("hadm\\_id presente", "100,000\\%"),
    ("Caracteres de texto", "3.480.594.187"),
    ("Caracteres por nota (média)", "10.551"),
    ("Quartis de tamanho", "7.462 / 9.848 / 12.832"),
    ("Regi\\~ao \\texttt{clean\\_prefix}", "312.214"),
    ("Regi\\~ao \\texttt{resync\\_tail}", "17.663"),
    ("Registros perdidos na recupera\\c{c}\\~ao", "$\\approx$1.900"),
]

# Presença de seções, corpus completo.
SECTIONS = [
    ("Discharge Condition", "99,741"),
    ("Discharge Medications", "97,815"),
    ("Pertinent Results", "96,243"),
    ("Discharge Diagnosis", "95,905"),
    ("Brief Hospital Course", "87,984"),
    ("11 se\\c{c}\\~oes centrais, todas", "73,493"),
    ("Activity Status (ordinal)", "74,986"),
    ("$\\geq$1 tupla de exame", "87,316"),
    ("$\\geq$1 cabe\\c{c}alho \\texttt{\\#} no curso hospitalar", "46,366"),
    ("$\\geq$1 c\\'odigo CID no texto", "1,424"),
]

# dxparse.py validado em 8.000 notas.
PARSE = [
    ("Se\\c{c}\\~ao de diagn\\'ostico presente", "95,67\\%"),
    ("Parse com zero itens", "0,170\\%"),
    ("Itens extra\\'idos", "25.221"),
    ("Itens por nota (média)", "3,30"),
    ("\\textbf{Vazamento de subcabe\\c{c}alho}", "\\textbf{0,0000\\%}"),
    ("Itens de token \\'unico", "27,62\\%"),
    ("Itens contendo \\texttt{\\_\\_\\_}", "4,18\\%"),
    ("Atribui\\c{c}\\~ao prim\\'ario / secund\\'ario / n\\~ao esp.", "22,4 / 27,6 / 50,0\\%"),
]

FAMILIES = [
    ("Determin\\'istica", "features de superf\\'icie do item", "n\\~ao", "$\\sim$1 ms"),
    ("Concord\\^ancia lab.", "12 regras sobre os exames da nota", "sim", "$\\sim$1 ms"),
    ("Especificidade CID", "profundidade do c\\'odigo ICD-10-CM", "n\\~ao", "$\\sim$1 ms"),
    ("L\\'exica (TF-IDF)", "cosseno diagn\\'ostico $\\times$ evid\\^encia", "sim", "$\\sim$1 ms"),
    ("Modificadores", "confronto de lado e tempo", "sim", "$\\sim$1 ms"),
    ("Juiz LLM", "modelo aberto local, sa\\'ida estruturada", "sim", "19--50 s"),
]

OPERATORS = [
    ("\\texttt{DX\\_SECTION\\_DROP}", "D1", "remove a se\\c{c}\\~ao inteira"),
    ("\\texttt{DX\\_DROP}", "D1", "remove $k$ itens"),
    ("\\texttt{DX\\_VAGUIFY}", "D2", "termo espec\\'ifico $\\to$ guarda-chuva vago"),
    ("\\texttt{DX\\_DESPECIFY}", "D2", "remove lado / est\\'agio / organismo"),
    ("\\texttt{INJECT\\_SYMPTOM}", "D2", "insere sintoma puro"),
    ("\\texttt{INJECT\\_STATUS}", "D2", "insere estado ou desfecho"),
    ("\\texttt{FLIP\\_LATERALITY}", "D3", "esquerda $\\leftrightarrow$ direita"),
    ("\\texttt{FLIP\\_ACUITY}", "D3", "agudo $\\leftrightarrow$ cr\\^onico"),
    ("\\texttt{DX\\_SWAP\\_UNRELATED}", "D3", "troca por diagn\\'ostico de outra nota"),
    ("\\texttt{DX\\_CONTRADICT\\_LABS}", "D3", "injeta diagn\\'ostico refutado pelos exames"),
    ("\\texttt{LANG\\_DEGRADE}", "D4", "colapsa para sigla, for\\c{c}a caixa alta"),
    ("\\texttt{DUPLICATE\\_ITEM}", "D4", "duplica um item"),
    ("\\texttt{REORDER}", "controle", "permuta a ordem --- escore n\\~ao deve mudar"),
    ("\\texttt{WHITESPACE\\_JITTER}", "controle", "s\\'o espa\\c{c}amento --- escore n\\~ao deve mudar"),
]

# s08_modifier_probe.py, diferenças pareadas nas mesmas notas.
PAIRED = [
    ("\\texttt{mod} $-$ \\texttt{gen}", "acuidade", "58", "$+0{,}065$",
     "$[+0{,}018; +0{,}115]$", "\\textbf{sim}"),
    ("\\texttt{mod} $-$ \\texttt{gen}", "lateralid.", "54", "$+0{,}045$",
     "$[-0{,}012; +0{,}106]$", "n\\~ao"),
    ("\\texttt{mod} $-$ regra", "acuidade", "59", "$+0{,}053$",
     "$[-0{,}034; +0{,}142]$", "n\\~ao"),
    ("\\texttt{mod} $-$ regra", "lateralid.", "54", "$-0{,}018$",
     "$[-0{,}104; +0{,}064]$", "n\\~ao"),
    ("\\texttt{gen} $-$ regra", "acuidade", "58", "$-0{,}009$",
     "$[-0{,}095; +0{,}079]$", "n\\~ao"),
    ("\\texttt{gen} $-$ regra", "lateralid.", "54", "$-0{,}063$",
     "$[-0{,}132; +0{,}004]$", "n\\~ao"),
]

# s04_icd_ground.py com os dois embedders sobre os mesmos 287.621 itens.
# s04_icd_ground.py com os dois embedders sobre os mesmos 287.621 itens.
EMBEDDER = [
    ("Casa em c\\'odigo \\emph{unspecified}", "27,9\\%", "11,2\\%", "$-16{,}7$ pp"),
    ("Casa em c\\'odigo factur\\'avel", "67,9\\%", "64,7\\%", "$-3{,}2$ pp"),
    ("Cosseno top-1 m\\'edio", "0,691", "0,693", "$+0{,}002$"),
    ("Margem entre 1\\textordmasculine\\ e 2\\textordmasculine", "0,029", "0,031", "$+0{,}002$"),
    ("Cap\\'itulo R (sintoma)", "6,8\\%", "6,6\\%", "$-0{,}2$ pp"),
    ("Cap\\'itulo Z (fator)", "5,2\\%", "5,1\\%", "$-0{,}1$ pp"),
    ("Custo de embedding", "573 s", "3.144 s", "$5{,}5\\times$"),
]

# Concordância ENTRE os embedders: métrica de par, não por modelo. Tabela própria,
# porque tentar encaixá-la com \multicolumn na tabela acima gera uma célula extra
# e aborta a compilação.
AGREEMENT = [
    ("Mesmo c\\'odigo exato", "27,0\\%"),
    ("Mesma categoria de 3 caracteres", "48,3\\%"),
    ("\\textbf{Mesmo cap\\'itulo}", "\\textbf{65,4\\%}"),
    ("\\textbf{Discordam de cap\\'itulo}", "\\textbf{34,6\\%}"),
]


def main() -> None:
    C.ensure_dirs()

    save_table(pd.DataFrame(CORPUS, columns=["Propriedade", "Valor"]),
               "tab_dataset",
               "Corpus MIMIC-IV-Note \\texttt{discharge.csv} ap\\'os recupera\\c{c}\\~ao "
               "byte-a-byte. Par\\^ametros populacionais, n\\~ao estimativas: medidos "
               "sobre todas as 329.877 notas.",
               "tab:dataset", escape=False, column_format="lr")

    save_table(pd.DataFrame(SECTIONS, columns=["Se\\c{c}\\~ao", "Presen\\c{c}a (\\%)"]),
               "tab_sections",
               "Presen\\c{c}a de se\\c{c}\\~oes no corpus completo. A \\'ultima linha "
               "quantifica a amea\\c{c}a de vazamento ao juiz: quase metade das notas "
               "reenuncia os diagn\\'osticos como cabe\\c{c}alhos no curso hospitalar.",
               "tab:sections", escape=False, column_format="lr")

    save_table(pd.DataFrame(PARSE, columns=["M\\'etrica", "Valor"]),
               "tab_parse_quality",
               "Qualidade do segmentador de itens de diagn\\'ostico, validado em 8.000 "
               "notas. Vazamento de subcabe\\c{c}alho \\'e o teste de regress\\~ao "
               "direto da l\\'ogica de atribui\\c{c}\\~ao.",
               "tab:parse", escape=False, column_format="lr")

    save_table(pd.DataFrame(FAMILIES, columns=[
                   "Fam\\'ilia", "Sinal", "Usa evid\\^encia", "Custo por nota"]),
               "tab_families",
               "As seis fam\\'ilias de verificador comparadas. As cinco primeiras s\\~ao "
               "livres de modelo.",
               "tab:families", escape=False, small=True,
               column_format="p{2.6cm}p{5.4cm}cr")

    save_table(pd.DataFrame(OPERATORS, columns=[
                   "Operador", "Eixo", "Mecanismo"]),
               "tab_operators",
               "Operadores de inje\\c{c}\\~ao de defeito. Todos s\\~ao regra "
               "determin\\'istica mais l\\'exico curado: se um LLM escrevesse o texto "
               "degradado, o juiz poderia detectar estilo em vez de defeito.",
               "tab:operators", escape=False, small=True,
               column_format="p{4.3cm}p{1.6cm}p{6.1cm}")

    save_table(pd.DataFrame(PAIRED, columns=[
                   "Compara\\c{c}\\~ao", "Eixo", "$n$", "$\\Delta$ AUROC",
                   "IC 95\\%", "Sig.?"]),
               "tab_judge",
               "Diferen\\c{c}as \\textbf{pareadas} de AUROC nas mesmas notas. Comparar "
               "dois intervalos sobrepostos n\\~ao \\'e teste; a diferen\\c{c}a pareada "
               "\\'e. O \\'unico efeito significativo \\'e o do \\emph{prompt}.",
               "tab:judge", escape=False, small=True,
               column_format="llrrlc")

    save_table(pd.DataFrame(EMBEDDER, columns=[
                   "M\\'etrica", "MiniLM", "PubMedBERT", "$\\Delta$"]),
               "tab_embedder",
               "Ablação de embedder sobre os mesmos 287.621 itens. A discord\\^ancia de "
               "cap\\'itulo em 34,6\\% dos itens, sem gold para arbitrar, \\'e o que "
               "obriga a reportar a camada CID como an\\'alise de sensibilidade.",
               "tab:embedder", escape=False, small=True, column_format="p{6.2cm}rrr")

    save_table(pd.DataFrame(AGREEMENT, columns=[
                   "Concord\\^ancia entre os dois embedders", "Sobre 287.621 itens"]),
               "tab_agreement",
               "Concord\\^ancia entre \\texttt{all-MiniLM-L6-v2} e "
               "\\texttt{pubmedbert-base-embeddings}. Sem c\\'odigos faturados como "
               "\\emph{gold}, nenhum dos dois arbitra o ter\\c{c}o em que discordam.",
               "tab:agreement", escape=False, column_format="lr")

    # AUROC por operador: direto do CSV do benchmark.
    raw = C.TABLES_DIR / "tab_auroc_raw.csv"
    if raw.exists():
        d = pd.read_csv(raw)
        d = d[d.severity == "heavy"] if "severity" in d else d
        # Sem a coluna `n`: é constante por operador e já consta de tab:modifier.
        keep = ["operator"] + [c for c in d.columns if c.endswith("_auroc")]
        d = d[[c for c in keep if c in d.columns]].copy()
        short = {"determ": "determ.", "lab": "lab.", "mod": "modif.",
                 "icd": "CID", "lexical": "léxica", "judge_medgemma": "juiz"}
        d.columns = [short.get(c.replace("_auroc", ""),
                               c.replace("_auroc", "").replace("operator", "Operador"))
                     for c in d.columns]
        # Prefixos DX_ e FLIP_ não distinguem nada aqui e custam largura.
        d["Operador"] = (d["Operador"].str.replace("^DX_", "", regex=True)
                         .str.replace("^FLIP_", "", regex=True)
                         .str.lower()
                         .map(lambda s: "\\texttt{%s}" % s.replace("_", "\\_")))
        save_table(d.round(3), "tab_auroc",
                   "AUROC de \\emph{original} $>$ \\emph{degradado} por operador e "
                   "fam\\'ilia, severidade \\emph{heavy}. 0,50 significa que a "
                   "fam\\'ilia \\'e cega ao defeito; abaixo de 0,50, que a m\\'etrica se "
                   "move na dire\\c{c}\\~ao errada.",
                   "tab:auroc", escape=False, small=True,
                   column_format="p{3.4cm}" + "r" * (len(d.columns) - 1))

    # Sonda de modificador: direto do CSV do estágio 8.
    probe = C.TABLES_DIR / "tab_modifier_probe.csv"
    if probe.exists():
        d = pd.read_csv(probe)
        d["IC 95\\%"] = d.apply(
            lambda r: "$[%.2f; %.2f]$" % (r.ci_lo, r.ci_hi), axis=1)
        d = d[["model", "prompt", "axis", "n", "auroc", "IC 95\\%", "sens90"]]
        d.columns = ["Modelo", "Prompt", "Eixo", "$n$", "AUROC", "IC 95\\%",
                     "sens@esp 0,90"]
        # O sufixo de quantização não distingue nada nesta tabela e custa
        # largura: todos os braços são da mesma quantização.
        d["Modelo"] = d["Modelo"].str.replace(r"-q4km|-q8|:27b|:70b", "", regex=True)
        d["Eixo"] = d["Eixo"].str.replace("FLIP_", "", regex=False).str.lower()
        for col in ("Modelo", "Prompt", "Eixo"):
            d[col] = d[col].map(lambda s: str(s).replace("_", "\\_"))
        save_table(d.round(3), "tab_modifier",
                   "Invers\\~ao de modificador, amostra proposital com elegibilidade de "
                   "100\\%. A refer\\^encia livre de modelo nestas mesmas notas \\'e "
                   "0,607 (lateralidade) e 0,578 (acuidade).",
                   "tab:modifier", escape=False, small=True,
                   column_format="p{2.1cm}p{1.5cm}p{1.9cm}rrp{2.0cm}r")
    else:
        # Mantém o \input do artigo compilável enquanto a sonda roda.
        (C.TABLES_DIR / "tab_modifier.tex").write_text(
            "% aguardando tables/tab_modifier_probe.csv (estágio 8 em execução)\n",
            encoding="utf-8")

    pt = C.TABLES_DIR / "tab_pt_transfer_raw.csv"
    if pt.exists():
        d = pd.read_csv(pt)
        d["IC 95\\%"] = d.apply(lambda r: "$[%.2f; %.2f]$" % (r.ci_lo, r.ci_hi), axis=1)
        d["confront."] = (d.checkable * 100).round(1).astype(str) + "\\%"
        # Encurtar ANTES de renomear: a coluna ainda se chama `axis` aqui.
        d["axis"] = d["axis"].str.replace("FLIP_", "", regex=False).str.lower()
        d = d[["axis", "cond", "n", "auroc", "IC 95\\%", "sens90", "confront."]]
        d.columns = ["Eixo", "Condi\\c{c}\\~ao", "$n$", "AUROC", "IC 95\\%",
                     "sens", "confront."]
        for c in ("Eixo", "Condi\\c{c}\\~ao"):
            d[c] = d[c].map(lambda s: str(s).replace("_", "\\_"))
        save_table(d.round(3), "tab_pt_transfer",
                   "Transfer\\^encia para o portugu\\^es. Sem portar o l\\'exico o "
                   "instrumento n\\~ao degrada: silencia --- a fra\\c{c}\\~ao de itens "
                   "confront\\'aveis cai a 2\\% e 0\\%. Portado, recupera, e em "
                   "lateralidade ultrapassa o original.",
                   "tab:pttransfer", escape=False, small=True,
                   column_format="p{1.8cm}p{2.0cm}rrp{1.8cm}rr")

    print(f"\n[s09] tabelas em {C.TABLES_DIR.relative_to(C.PROJECT_ROOT)}/")


if __name__ == "__main__":
    main()
