"""
s01_index_notes.py
==================
**Estágio 1** — uma única passada de streaming sobre o CSV de 3,3 GB, gerando
``data/interim/notes_index.parquet``: uma linha por nota com metadados, flags de
presença de seção, os recursos estruturados extraídos e — crucialmente — o
**offset de bytes** de cada registro.

Por que o offset importa: o índice guarda a seção de diagnóstico (o único texto
que todos os estágios seguintes precisam) mas **não** a nota inteira. Os
estágios 5 e 6 precisam das seções de evidência apenas para a amostra sorteada;
com o offset, ler 3.000 notas é um seek + read cada (~1 ms), em vez de
reprocessar 3,3 GB. É também o que torna o estágio do juiz retomável.

Saída: ~30 MB em Parquet/zstd — pequeno o bastante para ser o insumo do
notebook Colab (mas ainda contém texto do MIMIC: nunca versionar).

Uso:
    python src/s01_index_notes.py [--limit N]
"""
from __future__ import annotations

import argparse
import re
import time

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

import config as C
import csvstream
import sections

BATCH = 50_000  # linhas por row-group: nunca segurar 330k objetos Python

# --------------------------------------------------------------------------- #
# Recursos estruturados escondidos no texto livre (todos verificados)          #
# --------------------------------------------------------------------------- #
# `Pertinent Results` é uma TABELA de laboratório, não prosa: 87,4% das notas
# têm >=1 tupla `ANALITO-VALOR[*#]`, mediana 38/nota, e 36,5% carregam a flag
# `*` de anormalidade. É o que torna a injeção de contradição laboratorial
# determinística — a verdade-base sai dos próprios dados estruturados da nota.
LAB_RE = re.compile(r"\b([A-Za-z][A-Za-z()/ -]{1,18}?)-(\d+(?:\.\d+)?)([*#]{0,2})")

# `Activity Status` é vocabulário ordinal fechado: 87 strings distintas, mas as
# 5 primeiras cobrem 98,2%. É a dimensão 5 do enunciado ("detalhar o que o
# paciente não consegue fazer"), pré-codificada.
ACTIVITY_RE = re.compile(r"^[ \t]*Activity Status:[ \t]*(.+)$", re.M)
MENTAL_RE = re.compile(r"^[ \t]*Mental Status:[ \t]*(.+)$", re.M)
LOC_RE = re.compile(r"^[ \t]*Level of Consciousness:[ \t]*(.+)$", re.M)

ACTIVITY_ORDINAL = {
    "ambulatory - independent": 3,
    "ambulatory - requires assistance or aid": 2,
    "out of bed with assistance to chair or wheelchair": 1,
    "bedbound": 0,
}

# Entradas de medicação numeradas, e completude (dose/via/frequência).
MED_ENTRY_RE = re.compile(r"^[ \t]*\d{1,2}[\).]", re.M)
DOSE_RE = re.compile(r"(?i)\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|unit|units|%|mEq|IU)\b")
ROUTE_RE = re.compile(r"(?i)\b(?:PO|IV|IM|SC|SQ|SL|PR|by mouth|topical|inhalation|ophthalmic|nasal|transdermal)\b")
FREQ_RE = re.compile(r"(?i)\b(?:QD|BID|TID|QID|QHS|PRN|Q\d+H|daily|twice a day|three times|once a day|every \d+ hours?|weekly)\b")

# Códigos CID escritos pelo clínico dentro do texto (1,33% das notas).
ICD_RE = re.compile(
    r"(?i)\bICD[\s\-]?(9|10)\b\s*(?:CM)?\s*[:\-]?\s*"
    r"([A-TV-Z]\d{2}(?:\.?\d{1,4})?(?:X{1,2}[A-S])?|\d{3}(?:\.\d{1,2})?)")

# Marcadores de problema `#` no Brief Hospital Course — a ameaça de vazamento
# para o juiz (o BHC reenuncia os diagnósticos de alta como cabeçalhos `#`).
BHC_HASH_RE = re.compile(r"^[ \t]*#+[ \t]*(\S.*)$", re.M)


def activity_ordinal(value: str) -> int:
    """Mapeia `Activity Status` para 0-3; -1 se desconhecido/ausente."""
    v = value.lower().strip().rstrip(".")
    for key, score in ACTIVITY_ORDINAL.items():
        if v.startswith(key[:28]):
            return score
    return -1


def _first(rx: re.Pattern, text: str) -> str:
    m = rx.search(text)
    return m.group(1).strip()[:80] if m else ""


def extract(row: list[str], offset: int, length: int) -> dict:
    """Todas as features por nota, de uma só passada sobre o texto."""
    note_id, subject_id, hadm_id, note_type, note_seq, charttime, storetime, text = row

    spans = sections.section_spans(text)
    rec: dict = {
        "note_id": note_id,
        "subject_id": int(subject_id),
        "hadm_id": int(hadm_id) if hadm_id.strip() else -1,
        "note_seq": int(note_seq) if note_seq.strip() else -1,
        "charttime": charttime or None,
        "storetime": storetime or None,
        "rec_offset": offset,
        "rec_length": length,
        "text_len": len(text),
        "text_lines": text.count("\n") + 1,
        "phi_count": text.count("___"),
        # Uma comparação de inteiros sobre o offset que já temos.
        "recovery_region": "tail" if offset >= C.RECOVERY_TAIL_START_BYTE else "prefix",
        "service": sections.service_of(text)[:40],
    }

    for h in C.CANONICAL_HEADINGS:
        rec[f"has_{h.lower().replace(' ', '_').replace('/', '_')}"] = h in spans
    rec["n_sections"] = len(spans)
    rec["has_core_all"] = all(h in spans for h in C.CORE_SECTIONS)
    rec["n_core"] = sum(1 for h in C.CORE_SECTIONS if h in spans)

    # --- seção de diagnóstico -------------------------------------------- #
    dx = sections.dx_section(text)
    if dx is None:
        rec.update(dx_text="", dx_start=-1, dx_len=0, has_dx=False)
    else:
        body, a, b = dx
        rec.update(dx_text=body, dx_start=a, dx_len=b - a, has_dx=True)

    # --- tabela de laboratório ------------------------------------------- #
    pr = text[slice(*spans["Pertinent Results"])] if "Pertinent Results" in spans else ""
    labs = LAB_RE.findall(pr)
    rec["n_lab"] = len(labs)
    rec["n_lab_abnormal"] = sum(1 for _, _, f in labs if "*" in f)

    # --- conclusão funcional --------------------------------------------- #
    dc = text[slice(*spans["Discharge Condition"])] if "Discharge Condition" in spans else ""
    act = _first(ACTIVITY_RE, dc)
    rec["activity_status"] = act
    rec["activity_ordinal"] = activity_ordinal(act) if act else -1
    rec["mental_status"] = _first(MENTAL_RE, dc)
    rec["has_loc"] = bool(LOC_RE.search(dc))

    # --- plano medicamentoso --------------------------------------------- #
    dm = text[slice(*spans["Discharge Medications"])] if "Discharge Medications" in spans else ""
    entries = [ln for ln in dm.split("\n") if MED_ENTRY_RE.match(ln)]
    rec["n_med"] = len(entries)
    rec["n_med_complete"] = sum(
        1 for e in entries if DOSE_RE.search(e) and ROUTE_RE.search(e) and FREQ_RE.search(e))
    rec["n_med_phi"] = sum(1 for e in entries if "___" in e)
    ma = text[slice(*spans["Medications on Admission"])] if "Medications on Admission" in spans else ""
    rec["n_med_admission"] = sum(1 for ln in ma.split("\n") if MED_ENTRY_RE.match(ln))

    # --- marcadores `#` do Brief Hospital Course (ameaça de vazamento) ---- #
    bhc = text[slice(*spans["Brief Hospital Course"])] if "Brief Hospital Course" in spans else ""
    rec["n_bhc_hash"] = len(BHC_HASH_RE.findall(bhc))
    rec["bhc_len"] = len(bhc)

    # --- códigos CID escritos pelo clínico -------------------------------- #
    icd = ICD_RE.findall(text)
    rec["n_icd_inline"] = len(icd)
    rec["icd_inline"] = ";".join(f"{v}:{c}" for v, c in icd[:6])

    return rec


def main(limit: int | None = None) -> None:
    C.ensure_dirs()
    t0 = time.time()
    print(f"[s01] lendo {C.RAW_CSV}")
    print(f"[s01] limite = {limit or 'sem limite'}")

    writer: pq.ParquetWriter | None = None
    buf: list[dict] = []
    n = 0
    schema: pa.Schema | None = None

    def flush() -> None:
        nonlocal writer, buf, schema
        if not buf:
            return
        df = pd.DataFrame(buf)
        df["service"] = df["service"].astype("category")
        df["recovery_region"] = df["recovery_region"].astype("category")
        tbl = pa.Table.from_pandas(df, preserve_index=False)
        if writer is None:
            schema = tbl.schema
            writer = pq.ParquetWriter(C.NOTES_INDEX, schema, compression="zstd")
        writer.write_table(tbl.cast(schema))
        buf = []

    for row, off, ln in csvstream.iter_records(C.RAW_CSV):
        if len(row) != 8:
            continue
        buf.append(extract(row, off, ln))
        n += 1
        if len(buf) >= BATCH:
            flush()
            el = time.time() - t0
            print(f"  {n:>7,} notas  {el:5.1f}s  {n/el:7.0f} notas/s")
        if limit and n >= limit:
            break

    flush()
    if writer is not None:
        writer.close()

    el = time.time() - t0
    size_mb = C.NOTES_INDEX.stat().st_size / 1e6
    print(f"\n[s01] {n:,} notas em {el:.1f}s ({n/el:.0f}/s)")
    print(f"[s01] {C.NOTES_INDEX.relative_to(C.PROJECT_ROOT)}  {size_mb:.1f} MB")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    main(**vars(ap.parse_args()))
