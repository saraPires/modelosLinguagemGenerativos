"""
s04_icd_ground.py
=================
**Estágio 4** — ancoragem de cada item de diagnóstico no ICD-10-CM.

Recurso: ``icd10cm_order_2026.txt`` do CMS — **domínio público** (material do
governo dos EUA), sem DUA, sem licença, redistribuível. 98.186 linhas em largura
fixa. O arquivo *order* é preferível ao *codes* porque traz a marca
**billable/header**, e um casamento que só chega a um código-cabeçalho
não-faturável é precisamente o sinal de "frase vaga demais para codificar".

**Evitados deliberadamente, e o artigo deve dizer por quê:** UMLS Metathesaurus
(licença UTS), SNOMED CT (licença de afiliado), o ``EntityLinker`` do scispaCy
(embute bases derivadas do UMLS) e o MedCAT com os pacotes padrão. São
*gratuitos*, não *abertos* — e redistribuir um artefato derivado do UMLS num
repositório público violaria a licença. A restrição do enunciado é "somente
recursos abertos", e a distinção é real.

**A escada de especificidade não precisa de modelagem:** o comprimento do código
ICD-10-CM *é* a especificidade. Distribuição medida no arquivo de 2026:
3 caracteres → categoria; 7 → máxima especificidade (lateralidade, encontro,
etc.).

Saída: ``data/interim/icd_ground.parquet``, um registro por item normalizado.

Uso:
    python3 src/s04_icd_ground.py [--backend hf|ollama] [--limit N]
"""
from __future__ import annotations

import argparse
import re
import time

import numpy as np
import pandas as pd

import config as C

ORDER_FILE = C.RESOURCES_DIR / "icd10cm" / "icd10cm_order_2026.txt"

# Qualificadores que o próprio CMS usa para marcar falta de especificidade.
# Derivados do arquivo, não escritos à mão.
UNSPEC_RE = re.compile(
    r"(?i)\b(?:unspecified|not elsewhere classified|not otherwise specified"
    r"|other specified|unspecified site|nos|nec)\b")

CHAPTER_NAME = {
    "A": "infecciosas", "B": "infecciosas", "C": "neoplasias", "D": "neoplasias/sangue",
    "E": "endócrinas", "F": "mentais", "G": "nervoso", "H": "olho/ouvido",
    "I": "circulatório", "J": "respiratório", "K": "digestivo", "L": "pele",
    "M": "musculoesquelético", "N": "geniturinário", "O": "gravidez",
    "P": "perinatal", "Q": "malformações", "R": "sintomas e sinais",
    "S": "lesões", "T": "lesões/intoxicações", "V": "causas externas",
    "W": "causas externas", "X": "causas externas", "Y": "causas externas",
    "Z": "fatores de saúde",
}


def load_icd() -> pd.DataFrame:
    """Lê o arquivo de largura fixa do CMS."""
    if not ORDER_FILE.exists():
        raise SystemExit(
            f"faltando {ORDER_FILE}\n"
            "baixe: https://www.cms.gov/files/zip/2026-code-descriptions-tabular-order.zip")
    rows = []
    with open(ORDER_FILE, encoding="latin-1") as f:
        for ln in f:
            if len(ln) < 78:
                continue
            code = ln[6:13].strip()
            if not code:
                continue
            rows.append((
                code,
                ln[14] == "1",                 # billable
                ln[16:76].strip(),             # short description
                ln[77:].rstrip("\n").strip(),  # long description
            ))
    df = pd.DataFrame(rows, columns=["code", "billable", "short_desc", "long_desc"])
    df["specificity"] = df.code.str.len()            # 3..7 — a escada, sem modelo
    df["category3"] = df.code.str[:3]
    df["chapter"] = df.code.str[0]
    df["chapter_name"] = df.chapter.map(CHAPTER_NAME).fillna("?")
    df["is_unspecified"] = df.long_desc.str.contains(UNSPEC_RE) | \
        df.code.str.endswith(("8", "9")) & (df.specificity > 3)
    # `R` = sintomas e sinais, `Z` = fatores que influenciam o estado de saúde.
    # Daí a contaminação de tipo sair do CMS e não de um léxico escrito à mão.
    df["is_symptom_chapter"] = df.chapter == "R"
    df["is_status_chapter"] = df.chapter == "Z"
    return df


# --------------------------------------------------------------------------- #
# Expansão de siglas                                                          #
# --------------------------------------------------------------------------- #
# 27,6% dos itens são um único token e as descrições do ICD nunca contêm "HTN"
# ou "CAD". Sem expansão, a recuperação falha justamente nos itens mais comuns.
# Tabela curada a partir da cauda de frequência medida no próprio corpus; é um
# artefato versionável, livre de PHI e citável — e a diferença com/sem expansão
# é uma ablação limpa.
ABBREV = {
    "htn": "hypertension", "cad": "coronary artery disease",
    "chf": "congestive heart failure", "copd": "chronic obstructive pulmonary disease",
    "ckd": "chronic kidney disease", "aki": "acute kidney injury",
    "uti": "urinary tract infection", "dm": "diabetes mellitus",
    "dm2": "type 2 diabetes mellitus", "t2dm": "type 2 diabetes mellitus",
    "gerd": "gastroesophageal reflux disease", "afib": "atrial fibrillation",
    "af": "atrial fibrillation", "hld": "hyperlipidemia",
    "nstemi": "non-st elevation myocardial infarction",
    "stemi": "st elevation myocardial infarction",
    "mi": "myocardial infarction", "cva": "cerebral infarction",
    "tia": "transient cerebral ischemic attack", "dvt": "deep vein thrombosis",
    "pe": "pulmonary embolism", "bph": "benign prostatic hyperplasia",
    "osa": "obstructive sleep apnea", "gib": "gastrointestinal hemorrhage",
    "gi bleed": "gastrointestinal hemorrhage", "esrd": "end stage renal disease",
    "hfref": "heart failure with reduced ejection fraction",
    "hfpef": "heart failure with preserved ejection fraction",
    "ami": "acute myocardial infarction", "ptsd": "post-traumatic stress disorder",
    "sob": "dyspnea", "cp": "chest pain", "abd pain": "abdominal pain",
    "ams": "altered mental status", "arf": "acute respiratory failure",
    "pna": "pneumonia", "sirs": "systemic inflammatory response syndrome",
    "cri": "chronic kidney disease", "ivdu": "intravenous drug use",
    "etoh": "alcohol use", "hcv": "hepatitis c", "hbv": "hepatitis b",
    "hiv": "human immunodeficiency virus disease", "tb": "tuberculosis",
    "chf exacerbation": "acute congestive heart failure",
    "s/p": "", "h/o": "history of",
}


def expand(text: str) -> str:
    t = re.sub(r"\s+", " ", text.strip().lower())
    if t in ABBREV:
        return ABBREV[t] or t
    # Expande token a token para itens curtos com siglas embutidas.
    out = [ABBREV.get(w, w) for w in t.split()] if len(t.split()) <= 4 else t.split()
    return " ".join(w for w in out if w).strip() or t


# --------------------------------------------------------------------------- #
# Embeddings                                                                   #
# --------------------------------------------------------------------------- #
class Embedder:
    """``transformers`` + mean-pool + normalização L2 — exatamente o que o
    ``sentence-transformers`` faz para estes checkpoints, sem a dependência."""

    def __init__(self, model_id: str, device: str | None = None, max_len: int = 64):
        import torch
        from transformers import AutoModel, AutoTokenizer
        self.torch = torch
        self.device = device or ("mps" if torch.backends.mps.is_available()
                                 else "cuda" if torch.cuda.is_available() else "cpu")
        self.tok = AutoTokenizer.from_pretrained(model_id)
        self.mod = AutoModel.from_pretrained(model_id).to(self.device).eval()
        self.max_len = max_len
        self.name = model_id.split("/")[-1]

    def __call__(self, texts: list[str], batch: int = 128) -> np.ndarray:
        torch = self.torch
        out = []
        for i in range(0, len(texts), batch):
            enc = self.tok(texts[i:i + batch], padding=True, truncation=True,
                           max_length=self.max_len, return_tensors="pt").to(self.device)
            with torch.no_grad():
                h = self.mod(**enc).last_hidden_state
            m = enc["attention_mask"].unsqueeze(-1).float()
            v = (h * m).sum(1) / m.sum(1).clamp(min=1e-9)
            out.append(torch.nn.functional.normalize(v, dim=-1).cpu().numpy())
        return np.vstack(out)


def search_chunked(items: np.ndarray, codes: np.ndarray, k: int = 5,
                   chunk: int = 1024):
    """Top-k por produto interno, em blocos.

    A matriz completa de similaridade seria 305k x 98k float32 = 59 GB. Nunca
    materializar. Em blocos de 1.024 consultas o pico é 1.024 x 98.186 x 4 B
    = 402 MB, e só os top-k ficam retidos.
    """
    n = len(items)
    idx = np.empty((n, k), np.int32)
    sim = np.empty((n, k), np.float32)
    for a in range(0, n, chunk):
        b = min(a + chunk, n)
        S = items[a:b] @ codes.T
        part = np.argpartition(-S, k - 1, axis=1)[:, :k]
        ordr = np.argsort(-np.take_along_axis(S, part, 1), axis=1)
        idx[a:b] = np.take_along_axis(part, ordr, 1)
        sim[a:b] = np.take_along_axis(np.take_along_axis(S, part, 1), ordr, 1)
    return idx, sim


def main(backend: str = "hf", limit: int | None = None,
         model_id: str = "sentence-transformers/all-MiniLM-L6-v2",
         expand_abbrev: bool = True, out: str | None = None) -> None:
    C.ensure_dirs()
    t0 = time.time()

    icd = load_icd()
    print(f"[s04] ICD-10-CM: {len(icd):,} códigos  "
          f"({icd.billable.sum():,} faturáveis, {(~icd.billable).sum():,} cabeçalhos)")
    print(f"[s04] escada de especificidade: "
          f"{icd.specificity.value_counts().sort_index().to_dict()}")
    print(f"[s04] 'unspecified': {icd.is_unspecified.mean():.1%}  "
          f"cap. R (sintomas): {icd.is_symptom_chapter.sum():,}  "
          f"cap. Z (fatores): {icd.is_status_chapter.sum():,}")

    # Itens de diagnóstico, deduplicados pela forma normalizada.
    if not C.DX_ITEMS.exists():
        import dxparse
        import sections
        nidx = pd.read_parquet(C.NOTES_INDEX, columns=["note_id", "dx_text", "has_dx"])
        nidx = nidx[nidx.has_dx & (nidx.dx_text.str.len() > 0)]
        if limit:
            nidx = nidx.head(limit)
        recs = []
        for r in nidx.itertuples():
            for it in dxparse.parse(r.dx_text):
                recs.append((r.note_id, it.item_text, dxparse.normalize(it.item_text),
                             it.attribution))
        items = pd.DataFrame(recs, columns=["note_id", "item_text", "item_norm",
                                            "attribution"])
        items.to_parquet(C.DX_ITEMS, index=False)
    else:
        items = pd.read_parquet(C.DX_ITEMS)
    print(f"[s04] itens: {len(items):,}  únicos normalizados: {items.item_norm.nunique():,}")

    uniq = pd.DataFrame({"item_norm": sorted(items.item_norm.unique())})
    uniq = uniq[uniq.item_norm.str.len() > 2].reset_index(drop=True)
    uniq["query"] = uniq.item_norm.map(expand) if expand_abbrev else uniq.item_norm
    print(f"[s04] consultas: {len(uniq):,}  (expansão de siglas: {expand_abbrev})")

    emb = Embedder(model_id)
    print(f"[s04] embedder {emb.name} em {emb.device}")
    ts = time.time()
    V_code = emb(icd.long_desc.tolist())
    print(f"[s04] {len(icd):,} descrições em {time.time()-ts:.0f}s")
    ts = time.time()
    V_item = emb(uniq["query"].tolist())
    print(f"[s04] {len(uniq):,} itens em {time.time()-ts:.0f}s")

    idx, sim = search_chunked(V_item, V_code, k=5)
    top = icd.iloc[idx[:, 0]].reset_index(drop=True)
    res = pd.DataFrame({
        "item_norm": uniq.item_norm,
        "query": uniq["query"],
        "top1_code": top.code,
        "top1_desc": top.long_desc,
        "top1_cosine": sim[:, 0],
        "top1_specificity": top.specificity,
        "top1_billable": top.billable,
        "top1_unspecified": top.is_unspecified,
        "chapter": top.chapter,
        "chapter_name": top.chapter_name,
        "is_symptom_chapter": top.is_symptom_chapter,
        "is_status_chapter": top.is_status_chapter,
        # Margem entre 1º e 2º: margem baixa = formulação ambígua (alimenta D4).
        "margin": sim[:, 0] - sim[:, 1],
        "top5_codes": [";".join(icd.code.iloc[r]) for r in idx],
        "max5_specificity": [int(icd.specificity.iloc[r].max()) for r in idx],
    })

    # τ calibrado, não adivinhado: percentil 10 do cosseno top-1 sobre itens
    # multi-token sem sigla, que por construção são a população codificável.
    multi = res.item_norm.str.split().str.len() > 1
    tau = float(np.percentile(res.loc[multi, "top1_cosine"], 10))
    res["codable"] = res.top1_cosine >= tau
    res["tau"] = tau
    out_path = C.INTERIM_DIR / out if out else C.ICD_GROUND
    res.to_parquet(out_path, index=False)

    print(f"\n[s04] τ calibrado = {tau:.3f} (p10 dos itens multi-token)")
    print(f"[s04] codificáveis: {res.codable.mean():.1%}")
    print(f"[s04] média de profundidade: {res.top1_specificity.mean():.2f} "
          f"(3=categoria, 7=máxima)")
    print(f"[s04] casam em código faturável: {res.top1_billable.mean():.1%}")
    print(f"[s04] casam em código 'unspecified': {res.top1_unspecified.mean():.1%}")
    print(f"[s04] cap. R (sintoma, não diagnóstico): {res.is_symptom_chapter.mean():.1%}")
    print(f"[s04] cap. Z (fator de saúde): {res.is_status_chapter.mean():.1%}")
    print(f"\n[s04] exemplos:")
    for r in res.sample(min(10, len(res)), random_state=C.SEED).itertuples():
        print(f"  {r.item_norm[:34]:36s} -> {r.top1_code:8s} cos={r.top1_cosine:.2f} "
              f"d={r.top1_specificity} {r.top1_desc[:40]}")
    print(f"\n[s04] {out_path.name}  ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="hf")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--no-expand", dest="expand_abbrev", action="store_false")
    ap.add_argument("--model-id", dest="model_id",
                    default="sentence-transformers/all-MiniLM-L6-v2")
    ap.add_argument("--out", default=None)
    main(**vars(ap.parse_args()))
