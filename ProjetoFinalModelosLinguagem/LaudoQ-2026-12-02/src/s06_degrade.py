"""
s06_degrade.py
==============
**Estágio 6** — injeção de defeitos: gera variantes rotuladas a partir de notas
reais, com verdade-base por eixo.

Esta é a espinha do trabalho. Sem ela não há contraste rotulado: a cauda de
"laudos ruins" naturais é fina demais (71% das notas têm todas as 11 seções
centrais; só 5,1% têm <=9; a seção de diagnóstico falta em 4,1%). Degradação
sintética não é conveniência — é a **única** rota para contraste por eixo em n
adequado, e satisfaz literalmente a exigência do enunciado de "classificação
prévia de exemplos".

**Regra dura: todo operador é regra determinística + léxico curado. Nunca um
LLM.** Se um LLM escrever o texto degradado, o juiz pode estar detectando
"cara de LLM" em vez do defeito, o que invalida silenciosamente todo AUROC do
artigo. É a maneira mais fácil de destruir este trabalho.

Dois operadores são **controles negativos** e o escore *não deve* se mover:
``REORDER`` (viés de posição) e ``PARAPHRASE_NEUTRAL`` (viés de tamanho). São o
que separa um escore que mede especificidade de um que premia strings longas.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import labs as LB

# --------------------------------------------------------------------------- #
# Léxicos de modificadores (curados; a especificidade do ICD-10-CM vive aqui)  #
# --------------------------------------------------------------------------- #
LATERALITY = [
    (r"(?i)\bleft\b", "Right"), (r"(?i)\bright\b", "Left"),
    (r"(?i)\bbilateral\b", "Unilateral"),
    (r"(?i)\b(?:L|lt)\b", "R"), (r"(?i)\b(?:R|rt)\b", "L"),
]
ACUITY = [
    (r"(?i)\bacute on chronic\b", "chronic"),
    (r"(?i)\bacute\b", "Chronic"), (r"(?i)\bchronic\b", "Acute"),
    (r"(?i)\bsubacute\b", "Acute"),
]
# Remoção de especificidade: modificadores que o ICD-10-CM usa como eixos.
DESPECIFY = [
    (r"(?i),?\s*\bstage\s+(?:[ivx]+|\d+|___)\b", ""),
    (r"(?i),?\s*\bgrade\s+(?:[ivx]+|\d+)\b", ""),
    (r"(?i),?\s*\bclass\s+[ivx]+\b", ""),
    (r"(?i)\b(?:left|right|bilateral)\s+", ""),
    (r"(?i)\b(?:acute on chronic|acute|chronic|subacute)\s+", ""),
    (r"(?i)\b(?:MRSA|MSSA|E\. ?coli|klebsiella|pseudomonas)\s+", ""),
    (r"(?i)\b(?:type\s+(?:[i1]{1,2}|2|II))\b", ""),
    (r"(?i)\bsecondary to .*$", ""), (r"(?i)\bdue to .*$", ""),
]
# Generalização lexical: termo específico -> guarda-chuva vago.
VAGUIFY = {
    r"(?i)\bNSTEMI\b|\bnon[- ]?ST elevation myocardial infarction\b": "Myocardial infarction",
    r"(?i)\bSTEMI\b|\bST elevation myocardial infarction\b": "Myocardial infarction",
    r"(?i)\bacute kidney injury\b|\bAKI\b": "Renal problem",
    r"(?i)\batrial fibrillation\b|\bafib\b": "Arrhythmia",
    r"(?i)\bpneumonia\b": "Infection",
    r"(?i)\burinary tract infection\b|\bUTI\b": "Infection",
    r"(?i)\bcellulitis\b": "Infection",
    r"(?i)\bsepsis\b|\bseptic shock\b": "Infection",
    r"(?i)\bdiabetes mellitus(?: type \S+)?\b|\bDM2?\b|\bT2DM\b": "Endocrine disorder",
    r"(?i)\bcongestive heart failure\b|\bCHF\b|\bHFrEF\b|\bHFpEF\b": "Heart problem",
    r"(?i)\bcoronary artery disease\b|\bCAD\b": "Heart problem",
    r"(?i)\bCOPD\b|\bchronic obstructive pulmonary disease\b": "Lung problem",
    r"(?i)\bpulmonary embolism\b|\bPE\b": "Lung problem",
    r"(?i)\bcerebrovascular accident\b|\bCVA\b|\bstroke\b": "Neurologic event",
    r"(?i)\bgastrointestinal bleed\b|\bGIB?\b": "Bleeding",
    r"(?i)\bchronic kidney disease\b|\bCKD\b": "Renal problem",
    r"(?i)\bhypertension\b|\bHTN\b": "Vascular problem",
    r"(?i)\bcirrhosis\b": "Liver problem",
}
# Abreviação (direção reversa da tabela de expansão).
ABBREVIATE = {
    r"(?i)\bhypertension\b": "HTN",
    r"(?i)\bcoronary artery disease\b": "CAD",
    r"(?i)\batrial fibrillation\b": "AF",
    r"(?i)\bacute kidney injury\b": "AKI",
    r"(?i)\bchronic kidney disease\b": "CKD",
    r"(?i)\bcongestive heart failure\b": "CHF",
    r"(?i)\burinary tract infection\b": "UTI",
    r"(?i)\bdiabetes mellitus\b": "DM",
    r"(?i)\bgastroesophageal reflux disease\b": "GERD",
    r"(?i)\bchronic obstructive pulmonary disease\b": "COPD",
    r"(?i)\bshortness of breath\b": "SOB",
    r"(?i)\bdeep vein thrombosis\b": "DVT",
    r"(?i)\bhyperlipidemia\b": "HLD",
}
STATUS_ITEMS = ["Deceased", "PATIENT EXPIRED", "Hospice", "Comfort measures only"]
SYMPTOM_ITEMS = ["Abdominal pain", "Fatigue", "Dizziness", "Nausea",
                 "Generalized weakness", "Chest pain", "Headache"]


@dataclass(slots=True)
class Variant:
    """Uma variante rotulada. ``axis`` é a dimensão de qualidade atacada."""
    note_id: str
    variant_id: str
    operator: str
    axis: str
    severity: str                 # none | light | heavy
    is_degraded: bool
    n_changed: int
    items: list[str]
    attributions: list[str] = field(default_factory=list)
    evidence: str = ""            # rastro de auditoria (p.ex. a refutação laboratorial)


def _apply_first(text: str, rules) -> tuple[str, bool]:
    for pat, rep in rules:
        if re.search(pat, text):
            return re.sub(pat, rep, text, count=1), True
    return text, False


def _apply_map(text: str, mapping: dict) -> tuple[str, bool]:
    for pat, rep in mapping.items():
        if re.search(pat, text):
            return re.sub(pat, rep, text, count=1), True
    return text, False


def _k(severity: str, n: int) -> int:
    return 1 if severity == "light" else max(1, -(-n // 2))


# --------------------------------------------------------------------------- #
# Operadores                                                                   #
# --------------------------------------------------------------------------- #
def op_dx_drop(items, severity, rng, **kw):
    """D1 completude — remove itens (nunca todos). Piso de sanidade."""
    if len(items) < 2:
        return None
    k = min(_k(severity, len(items)), len(items) - 1)
    idx = set(rng.choice(len(items), size=k, replace=False).tolist())
    return [t for i, t in enumerate(items) if i not in idx], k, ""


def op_dx_section_drop(items, severity, rng, **kw):
    """D1 completude — remove a seção inteira. Deve ser detectado em ~100%."""
    return [], len(items), ""


def op_dx_vaguify(items, severity, rng, **kw):
    """D2 especificidade — troca termo específico por guarda-chuva vago."""
    out, n = list(items), 0
    for i in rng.permutation(len(items)).tolist():
        if n >= _k(severity, len(items)):
            break
        new, hit = _apply_map(out[i], VAGUIFY)
        if hit:
            out[i], n = new, n + 1
    return (out, n, "") if n else None


def op_dx_despecify(items, severity, rng, **kw):
    """D2 especificidade — remove lateralidade/estágio/acuidade/organismo."""
    out, n = list(items), 0
    for i in rng.permutation(len(items)).tolist():
        if n >= _k(severity, len(items)):
            break
        new = out[i]
        for pat, rep in DESPECIFY:
            new = re.sub(pat, rep, new)
        new = re.sub(r"\s{2,}", " ", new).strip(" ,;")
        if new and new.lower() != out[i].lower():
            out[i], n = new, n + 1
    return (out, n, "") if n else None


def op_flip_laterality(items, severity, rng, **kw):
    """D3 nexo causal — inverte esquerda/direita. 18,1% das notas são elegíveis."""
    out, n = list(items), 0
    for i in rng.permutation(len(items)).tolist():
        if n >= _k(severity, len(items)):
            break
        new, hit = _apply_first(out[i], LATERALITY)
        if hit:
            out[i], n = new, n + 1
    return (out, n, "") if n else None


def op_flip_acuity(items, severity, rng, **kw):
    """D3 nexo causal — inverte agudo/crônico. 31,4% das notas são elegíveis."""
    out, n = list(items), 0
    for i in rng.permutation(len(items)).tolist():
        if n >= _k(severity, len(items)):
            break
        new, hit = _apply_first(out[i], ACUITY)
        if hit:
            out[i], n = new, n + 1
    return (out, n, "") if n else None


def op_dx_swap_unrelated(items, severity, rng, *, donor_pool=None, **kw):
    """D3 nexo causal — substitui por diagnóstico de outra nota (mesmo serviço)."""
    if not donor_pool:
        return None
    out, n = list(items), 0
    for i in rng.permutation(len(items)).tolist():
        if n >= _k(severity, len(items)):
            break
        out[i] = donor_pool[int(rng.integers(len(donor_pool)))]
        n += 1
    return (out, n, "") if n else None


def op_dx_contradict_labs(items, severity, rng, *, note_labs=None,
                          present=None, **kw):
    """D3 nexo causal — **o instrumento mais afiado do desenho.**

    Injeta um diagnóstico que os laboratórios citados pela PRÓPRIA nota
    contradizem. A verdade-base é derivada deterministicamente dos dados
    estruturados: zero subjetividade de anotação.
    """
    if not note_labs:
        return None
    cands = LB.refutable(note_labs, exclude=present or set())
    if not cands:
        return None
    k = min(_k(severity, len(items)), len(cands))
    pick = [cands[j] for j in rng.choice(len(cands), size=k, replace=False).tolist()]
    out = list(items) + [dx for dx, _ in pick]
    return out, k, " ; ".join(f"{dx} refutado por {ev}" for dx, ev in pick)


def op_lang_degrade(items, severity, rng, **kw):
    """D4 linguagem — colapsa para a sigla e/ou força CAIXA ALTA."""
    out, n = list(items), 0
    for i in rng.permutation(len(items)).tolist():
        if n >= _k(severity, len(items)):
            break
        new, hit = _apply_map(out[i], ABBREVIATE)
        if not hit:
            new = out[i].upper()
            hit = new != out[i]
        if hit:
            out[i], n = new, n + 1
    return (out, n, "") if n else None


def op_inject_symptom(items, severity, rng, **kw):
    """D2/D4 pureza de tipo — insere sintoma puro em vez de diagnóstico."""
    k = _k(severity, len(items))
    add = [SYMPTOM_ITEMS[int(rng.integers(len(SYMPTOM_ITEMS)))] for _ in range(k)]
    return list(items) + add, k, ""


def op_inject_status(items, severity, rng, **kw):
    """D2/D4 pureza de tipo — insere estado/desfecho (medido: 1,16% das notas)."""
    k = _k(severity, len(items))
    add = [STATUS_ITEMS[int(rng.integers(len(STATUS_ITEMS)))] for _ in range(k)]
    return list(items) + add, k, ""


def op_duplicate_item(items, severity, rng, **kw):
    """D4 linguagem — duplica um item (defeito de documentação reconhecido)."""
    if not items:
        return None
    i = int(rng.integers(len(items)))
    return list(items) + [items[i]], 1, ""


# --------------------------------------------------------------------------- #
# Controles negativos: o escore NÃO deve se mover                              #
# --------------------------------------------------------------------------- #
def op_reorder(items, severity, rng, **kw):
    """**Controle negativo** — permuta a ordem. Mede viés de posição."""
    if len(items) < 2:
        return None
    perm = rng.permutation(len(items)).tolist()
    out = [items[i] for i in perm]
    if out == list(items):
        return None
    return out, 0, ""


def op_whitespace_jitter(items, severity, rng, **kw):
    """**Controle negativo** — só espaçamento. Mede sensibilidade a formatação."""
    out = [("  " + t + " ") if i % 2 == 0 else t for i, t in enumerate(items)]
    return out, 0, ""


OPERATORS: dict[str, dict] = {
    "DX_SECTION_DROP":    {"fn": op_dx_section_drop,    "axis": "D1_completude"},
    "DX_DROP":            {"fn": op_dx_drop,            "axis": "D1_completude"},
    "DX_VAGUIFY":         {"fn": op_dx_vaguify,         "axis": "D2_especificidade"},
    "DX_DESPECIFY":       {"fn": op_dx_despecify,       "axis": "D2_especificidade"},
    "FLIP_LATERALITY":    {"fn": op_flip_laterality,    "axis": "D3_nexo_causal"},
    "FLIP_ACUITY":        {"fn": op_flip_acuity,        "axis": "D3_nexo_causal"},
    "DX_SWAP_UNRELATED":  {"fn": op_dx_swap_unrelated,  "axis": "D3_nexo_causal"},
    "DX_CONTRADICT_LABS": {"fn": op_dx_contradict_labs, "axis": "D3_nexo_causal"},
    "LANG_DEGRADE":       {"fn": op_lang_degrade,       "axis": "D4_linguagem"},
    "DUPLICATE_ITEM":     {"fn": op_duplicate_item,     "axis": "D4_linguagem"},
    "INJECT_SYMPTOM":     {"fn": op_inject_symptom,     "axis": "D2_especificidade"},
    "INJECT_STATUS":      {"fn": op_inject_status,      "axis": "D2_especificidade"},
    "REORDER":            {"fn": op_reorder,            "axis": "CONTROLE_NEGATIVO"},
    "WHITESPACE_JITTER":  {"fn": op_whitespace_jitter,  "axis": "CONTROLE_NEGATIVO"},
}

NEGATIVE_CONTROLS = {"REORDER", "WHITESPACE_JITTER"}


def make_variants(note_id: str, items: list[str], rng, *,
                  operators: list[str] | None = None,
                  severities: tuple[str, ...] = ("light", "heavy"),
                  donor_pool=None, note_labs=None,
                  present=None) -> list[Variant]:
    """Gera a variante limpa + uma variante por (operador, severidade)."""
    ops = operators or list(OPERATORS)
    out = [Variant(note_id, f"{note_id}::clean", "NONE", "none", "none",
                   False, 0, list(items))]
    for name in ops:
        spec = OPERATORS[name]
        sevs = ("light",) if name in NEGATIVE_CONTROLS or name == "DX_SECTION_DROP" else severities
        for sev in sevs:
            res = spec["fn"](items, sev, rng, donor_pool=donor_pool,
                             note_labs=note_labs, present=present)
            if res is None:
                continue
            new_items, n_changed, ev = res
            out.append(Variant(
                note_id, f"{note_id}::{name}::{sev}", name, spec["axis"], sev,
                name not in NEGATIVE_CONTROLS, n_changed, new_items, evidence=ev))
    return out
