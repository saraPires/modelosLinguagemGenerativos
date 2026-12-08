"""
features.py
===========
Features determinísticas por item de diagnóstico — a camada **L0**: barata,
auditável, e cobertura de 100% do corpus. Também é o scorer de referência
contra o qual o juiz LLM tem de provar que acrescenta algo.

Nenhuma dependência de recurso licenciado. O único léxico externo é
``/usr/share/dict/words`` (presente em todo macOS/BSD), usado só para decidir
se um token em caixa alta é uma sigla.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

TOKEN_RE = re.compile(r"[A-Za-z0-9/+-]+")

MOD_ACUITY = re.compile(r"(?i)\b(acute on chronic|acute|chronic|subacute|recurrent|new[- ]onset|exacerbation|decompensated)\b")
MOD_LATERALITY = re.compile(r"(?i)\b(left|right|bilateral|unilateral)\b")
MOD_STAGE = re.compile(r"(?i)\b(stage\s*(i{1,3}v?|[1-5])|grade\s*[1-4]|class\s*i{1,3}v?|gold\s*[1-4]|nyha|type\s*(i{1,2}|[12]))\b")
MOD_ETIOLOGY = re.compile(r"(?i)(due to|secondary to|in the setting of|s/p|status post|caused by|2/2|from)\b")
NOS_RE = re.compile(r"(?i)\b(nos|unspecified|not otherwise specified|nec|unknown etiology|idiopathic)\b|\?")
PROCEDURE_RE = re.compile(r"(?i)\b(s/p|status post|repair|ectomy|ostomy|plasty|graft|bypass|placement|resection|biopsy|closure|fixation|orif|amputation|stenting|implant)\b")
SYMPTOM_RE = re.compile(r"(?i)\b(pain|fatigue|dizziness|nausea|vomiting|weakness|malaise|discomfort|distension|swelling|cough|fever|syncope|headache)\b")
STATUS_RE = re.compile(r"(?i)\b(deceased|expired|death|died|hospice|comfort measures only|cmo|palliative|dnr|dni)\b")


@lru_cache(maxsize=1)
def _dictionary() -> frozenset[str]:
    for p in ("/usr/share/dict/words", "/usr/dict/words"):
        f = Path(p)
        if f.exists():
            return frozenset(w.strip().lower() for w in
                             f.read_text(errors="ignore").splitlines() if w.strip())
    return frozenset()


def is_abbrev(text: str) -> bool:
    """Sigla: <=6 chars, caixa alta ou CamelCase, e ausente do dicionário.

    Conjunção de três regras. Sem a checagem de dicionário, palavras curtas
    legítimas (``Gout``, ``Fall``) contariam como sigla.
    """
    t = text.strip()
    if len(t) > 6 or " " in t or not t:
        return False
    if not (t.isupper() or (t[0].isupper() and any(c.isupper() for c in t[1:]))):
        return False
    d = _dictionary()
    return bool(d) and t.lower() not in d


def item_features(text: str) -> dict:
    """Todas as features determinísticas de um item."""
    t = text.strip()
    toks = TOKEN_RE.findall(t)
    return {
        "n_chars": len(t),
        "n_tokens": len(toks),
        "phi_count": t.count("___"),
        "phi_only": bool(t) and t.replace("_", "").strip(" .,;:-") == "",
        "is_allcaps": bool(t) and t.upper() == t and bool(re.search(r"[A-Z]{3}", t)),
        "is_abbrev": is_abbrev(t),
        "mod_acuity": bool(MOD_ACUITY.search(t)),
        "mod_laterality": bool(MOD_LATERALITY.search(t)),
        "mod_stage": bool(MOD_STAGE.search(t)),
        "mod_etiology": bool(MOD_ETIOLOGY.search(t)),
        "nos_unspecified": bool(NOS_RE.search(t)),
        "is_procedure": bool(PROCEDURE_RE.search(t)),
        "is_symptom_only": bool(SYMPTOM_RE.search(t)) and len(toks) <= 3,
        "is_status": bool(STATUS_RE.search(t)),
    }


def n_modifiers(f: dict) -> int:
    return sum(f[k] for k in ("mod_acuity", "mod_laterality", "mod_stage", "mod_etiology"))


# --------------------------------------------------------------------------- #
# Escores por eixo, a partir das features dos itens de uma nota               #
# --------------------------------------------------------------------------- #
def score_note(items: list[str]) -> dict:
    """Escores 0-100 por eixo para uma lista de itens de diagnóstico.

    Três agregações por eixo baseado em item, e cada uma responde a uma pergunta
    diferente: a **média** é o padrão geral de documentação; o **mínimo** é o
    elo mais fraco (clinicamente relevante — um item não codificável bloqueia a
    codificação da internação); e o **n** contextualiza as duas.
    """
    if not items:
        return {"d1_completude": 0.0, "d2_especificidade": 0.0,
                "d2_especificidade_min": 0.0, "d4_linguagem": 0.0,
                "d4_linguagem_min": 0.0, "n_items": 0, "defect_count": 4}

    F = [item_features(t) for t in items]
    n = len(F)

    # D1 completude: há itens, nenhum é só `___`.
    d1 = 100.0 * (1.0 - sum(f["phi_only"] for f in F) / n)

    # D2 especificidade: tokens + modificadores, penalizando NOS/sigla/PHI.
    def spec(f):
        s = 0.0
        s += min(f["n_tokens"], 6) / 6 * 40          # comprimento informativo
        s += min(n_modifiers(f), 3) / 3 * 40         # eixos de especificidade do ICD
        s += 20 if not f["is_abbrev"] else 0         # termo expandido
        if f["nos_unspecified"]:
            s -= 25
        if f["phi_count"]:
            s -= 20
        return max(0.0, min(100.0, s))

    sv = [spec(f) for f in F]

    # D4 linguagem: caixa correta, sem duplicata, sem contaminação de tipo.
    norm = [re.sub(r"\s+", " ", t.strip().lower()) for t in items]
    dup = {x for x in norm if norm.count(x) > 1}

    def lang(f, t):
        s = 100.0
        if f["is_allcaps"]:
            s -= 30
        if f["is_abbrev"]:
            s -= 25
        if re.sub(r"\s+", " ", t.strip().lower()) in dup:
            s -= 20
        if f["is_procedure"]:
            s -= 15
        if f["is_symptom_only"]:
            s -= 15
        if f["is_status"]:
            s -= 25
        return max(0.0, min(100.0, s))

    lv = [lang(f, t) for f, t in zip(F, items)]

    out = {
        "d1_completude": d1,
        "d2_especificidade": sum(sv) / n,
        "d2_especificidade_min": min(sv),
        "d4_linguagem": sum(lv) / n,
        "d4_linguagem_min": min(lv),
        "n_items": n,
    }
    out["defect_count"] = sum(
        1 for k in ("d1_completude", "d2_especificidade", "d4_linguagem")
        if out[k] <= 25)
    return out
