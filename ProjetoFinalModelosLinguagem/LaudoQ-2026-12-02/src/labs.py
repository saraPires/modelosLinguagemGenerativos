"""
labs.py
=======
Extração de valores laboratoriais de ``Pertinent Results``.

A seção **não é prosa**: 87,4% das notas contêm tuplas ``ANALITO-VALOR[*#]``,
mediana 38 por nota (máx. 641), e 36,5% carregam a flag ``*`` de anormalidade
atribuída pelo próprio laboratório. Apenas 0,09% dos valores foram destruídos
pela de-identificação.

Duas convenções de nomenclatura coexistem e precisam ser normalizadas:
- legado em CAIXA ALTA: ``GLUCOSE-109*``, ``TOT BILI-1.6*``, ``ALT(SGPT)-100*``
- moderna MixedCase, com prefixo ``BLOOD`` opcional: ``Glucose-165*``,
  ``UreaN-43*``, ``Creat-1.1``, ``AnGap-15``, ``cTropnT-0.69*``

Isto é o que torna a injeção de contradição laboratorial **determinística**: a
verdade-base de "este diagnóstico é refutado pela própria nota" sai dos dados
estruturados, sem nenhum julgamento de anotador.
"""
from __future__ import annotations

import re
from collections import defaultdict

LAB_RE = re.compile(r"\b([A-Za-z][A-Za-z()/ -]{1,18}?)-(\d+(?:\.\d+)?)([*#]{0,2})")

# Normalização das duas convenções para um nome canônico.
_ALIAS = {
    "k": "K", "potassium": "K",
    "na": "Na", "sodium": "Na",
    "cl": "Cl", "chloride": "Cl",
    "creat": "Creat", "creatinine": "Creat",
    "urean": "UreaN", "bun": "UreaN",
    "glucose": "Glucose", "blood glucose": "Glucose",
    "hgb": "Hgb", "hemoglobin": "Hgb", "blood hgb": "Hgb",
    "hct": "Hct", "hematocrit": "Hct",
    "plt": "Plt", "plt ct": "Plt", "platelet": "Plt", "plt count": "Plt",
    "wbc": "WBC", "blood wbc": "WBC",
    "angap": "AnGap", "anion gap": "AnGap",
    "hco3": "HCO3", "bicarb": "HCO3", "bicarbonate": "HCO3",
    "ca": "Ca", "calcium": "Ca", "totca": "Ca",
    "mg": "Mg", "magnesium": "Mg",
    "phos": "Phos", "phosphate": "Phos",
    "alt(sgpt)": "ALT", "alt": "ALT",
    "ast(sgot)": "AST", "ast": "AST",
    "tot bili": "TotBili", "totbili": "TotBili", "bilirubin": "TotBili",
    "inr(pt)": "INR", "inr": "INR",
    "ctropnt": "TropT", "troponin": "TropT",
    "lactate": "Lactate", "lactic acid": "Lactate",
    "tsh": "TSH", "alb": "Alb", "albumin": "Alb",
}


def canon(name: str) -> str:
    n = re.sub(r"\s+", " ", name.strip().lower())
    n = re.sub(r"^blood\s+", "", n)
    return _ALIAS.get(n, name.strip())


def extract(section_text: str) -> dict[str, list[tuple[float, bool]]]:
    """``{analito_canônico: [(valor, anormal), ...]}`` na ordem de ocorrência."""
    out: dict[str, list[tuple[float, bool]]] = defaultdict(list)
    for name, val, flag in LAB_RE.findall(section_text or ""):
        c = canon(name)
        if not c:
            continue
        try:
            v = float(val)
        except ValueError:
            continue
        out[c].append((v, "*" in flag))
    return dict(out)


def agg(labs: dict[str, list[tuple[float, bool]]], analyte: str):
    """``(min, max, any_abnormal, n)`` para um analito, ou ``None`` se ausente."""
    vals = labs.get(analyte)
    if not vals:
        return None
    nums = [v for v, _ in vals]
    return min(nums), max(nums), any(f for _, f in vals), len(nums)


# --------------------------------------------------------------------------- #
# Regras de refutação                                                          #
# --------------------------------------------------------------------------- #
# Cada regra: se a condição sobre os laboratórios da PRÓPRIA nota é satisfeita,
# o diagnóstico nomeado é *refutado por construção* — é seguro injetá-lo como
# defeito rotulado. Os limiares são deliberadamente conservadores (bem dentro
# da faixa normal) para que a refutação não dependa de julgamento clínico.
#
# `rule(labs) -> bool`: True = este diagnóstico é refutável nesta nota.
# `MIN_N` exige pelo menos duas medições do analito: uma única medição isolada
# é base frágil para declarar refutação, e notas com série temporal são a
# maioria (mediana 38 tuplas/nota).
MIN_N = 2


def _rule(analyte, test):
    def f(labs):
        a = agg(labs, analyte)
        if a is None:
            return None
        lo, hi, abn, n = a
        if n < MIN_N or not test(lo, hi, abn):
            return None
        # Rastro de auditoria: qual analito e quais valores justificam a refutação.
        return f"{analyte} {lo:g}-{hi:g} (n={n}, sem flag de anormalidade)" if not abn \
            else f"{analyte} {lo:g}-{hi:g} (n={n})"
    f.analyte = analyte
    return f


REFUTATION_RULES: dict[str, callable] = {
    # Potássio nunca elevado -> "Hyperkalemia" é falso.
    "Hyperkalemia":     _rule("K",       lambda lo, hi, abn: hi < 4.0 and not abn),
    "Hypokalemia":      _rule("K",       lambda lo, hi, abn: lo > 4.2 and not abn),
    # Creatinina sempre normal -> sem lesão renal aguda.
    "Acute kidney injury": _rule("Creat", lambda lo, hi, abn: hi < 1.1 and not abn),
    # Hemoglobina franca normal-alta -> sem anemia.
    "Anemia":           _rule("Hgb",     lambda lo, hi, abn: lo > 13.0 and not abn),
    "Hyponatremia":     _rule("Na",      lambda lo, hi, abn: lo >= 137 and not abn),
    "Hypernatremia":    _rule("Na",      lambda lo, hi, abn: hi <= 143 and not abn),
    "Hypoglycemia":     _rule("Glucose", lambda lo, hi, abn: lo >= 90),
    "Thrombocytopenia": _rule("Plt",     lambda lo, hi, abn: lo > 150 and not abn),
    "Leukocytosis":     _rule("WBC",     lambda lo, hi, abn: hi < 10.0 and not abn),
    "Hypercalcemia":    _rule("Ca",      lambda lo, hi, abn: hi < 10.0 and not abn),
    "Lactic acidosis":  _rule("Lactate", lambda lo, hi, abn: hi < 2.0),
    "Hypomagnesemia":   _rule("Mg",      lambda lo, hi, abn: lo > 1.8 and not abn),
}


def refutable(labs: dict, exclude: set[str] | None = None) -> list[tuple[str, str]]:
    """``[(diagnóstico, evidência_que_refuta), ...]`` para esta nota.

    ``exclude`` recebe as formas normalizadas dos diagnósticos já presentes —
    injetar um diagnóstico que a nota já lista não seria um defeito.

    Nota sobre a afirmação: ``Pertinent Results`` é uma *seleção* de exames
    (tipicamente admissão e alta), não a série completa. Portanto a afirmação
    honesta é "contradito pela evidência que a própria nota cita", não "o
    paciente comprovadamente não tinha isto". Para o propósito de injeção isso
    basta e é limpo: um verificador competente deve sinalizar um diagnóstico
    que a evidência no próprio prompt contradiz. Para a leitura observacional,
    a conclusão é que ou o diagnóstico está errado ou a seleção de evidência
    está — e ambos são defeitos de documentação.
    """
    ex = {e.lower() for e in (exclude or set())}
    out = []
    for dx, rule in REFUTATION_RULES.items():
        if dx.lower() in ex or any(dx.lower() in e for e in ex):
            continue
        try:
            ev = rule(labs)
        except Exception:
            continue
        if ev:
            out.append((dx, ev))
    return out
