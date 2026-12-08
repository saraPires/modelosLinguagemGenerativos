"""
modifiers.py
============
Confronto determinístico de **modificadores clínicos** entre o diagnóstico e a
evidência da nota.

Motivação, vinda do resultado do juiz (§5.4 do caderno): o `medgemma:27b-q8`
citou trecho literal da nota em **100%** das reivindicações de sustentação e
ainda assim ficou em AUROC 0,531 para inversão de acuidade e 0,580 para
lateralidade, com intervalos tocando o azar. Ou seja: o modelo tem a evidência
em mão e **não confronta o modificador com ela**. "Right flank bruising and
pain" sustenta igualmente "hematoma à direita" e "hematoma à esquerda".

Se o defeito é a falta desse confronto, então o confronto explícito é a
correção — e não precisa de modelo. Esta é a hipótese que o módulo testa.

Opera sobre dois eixos, os mesmos que o ICD-10-CM usa como dimensões de
especificidade e que os operadores `FLIP_LATERALITY` e `FLIP_ACUITY` invertem.
"""
from __future__ import annotations

import re

# Lateralidade. `\b(l|r)\b` fica de fora de propósito: colide com unidades e
# iniciais, e o ganho de recall não paga o ruído.
LAT_LEFT = re.compile(r"(?i)\b(left|lt\.?|l-sided|left-sided)\b")
LAT_RIGHT = re.compile(r"(?i)\b(right|rt\.?|r-sided|right-sided)\b")
LAT_BILAT = re.compile(r"(?i)\b(bilateral|bilat\.?|both)\b")

# Acuidade. "acute on chronic" é testado primeiro: contém as duas palavras e
# classificá-lo como qualquer uma delas isoladamente seria errado.
ACU_AOC = re.compile(r"(?i)\bacute on chronic\b")
ACU_ACUTE = re.compile(r"(?i)\b(acute|new[- ]onset|sudden)\b")
ACU_CHRONIC = re.compile(r"(?i)\b(chronic|long[- ]standing|longstanding)\b")


def laterality(text: str, lang: str = "en") -> set[str]:
    """Conjunto de lateralidades afirmadas num texto.

    ``lang='pt'`` acrescenta os padrões em português aos ingleses; não os
    substitui, porque texto traduzido retém termos clínicos em inglês com
    frequência.
    """
    out = set()
    pats = [(LAT_BILAT, "bilateral"), (LAT_LEFT, "left"), (LAT_RIGHT, "right")]
    if lang == "pt":
        pats += [(LAT_BILAT_PT, "bilateral"), (LAT_LEFT_PT, "left"),
                 (LAT_RIGHT_PT, "right")]
    for rx, tag in pats:
        if rx.search(text):
            out.add(tag)
    return out


def acuity(text: str, lang: str = "en") -> set[str]:
    if ACU_AOC.search(text) or (lang == "pt" and ACU_AOC_PT.search(text)):
        return {"acute_on_chronic"}
    out = set()
    pats = [(ACU_ACUTE, "acute"), (ACU_CHRONIC, "chronic")]
    if lang == "pt":
        pats += [(ACU_ACUTE_PT, "acute"), (ACU_CHRONIC_PT, "chronic")]
    for rx, tag in pats:
        if rx.search(text):
            out.add(tag)
    return out


# --------------------------------------------------------------------------- #
# Padrões em português                                                         #
# --------------------------------------------------------------------------- #
# O instrumento é específico de língua: os padrões acima só reconhecem inglês.
# A sonda de transferência (estágio 11) mede exatamente quanto se perde ao
# aplicar o verificador a texto traduzido, e quanto se recupera ao portá-lo.
LAT_LEFT_PT = re.compile(r"(?i)\b(esquerd[ao]s?|esq\.?|à esquerda)\b")
LAT_RIGHT_PT = re.compile(r"(?i)\b(direit[ao]s?|dir\.?|à direita)\b")
LAT_BILAT_PT = re.compile(r"(?i)\b(bilaterais?|bilateral|ambos|ambas)\b")
ACU_AOC_PT = re.compile(r"(?i)\bagud[ao] (?:sobre|em) crônic[ao]\b")
ACU_ACUTE_PT = re.compile(r"(?i)\b(agud[ao]s?|súbit[ao]s?|recente)\b")
ACU_CHRONIC_PT = re.compile(r"(?i)\b(crônic[ao]s?|cronic[ao]s?|de longa data)\b")

OPPOSITE = {"left": "right", "right": "left"}


def check_item(item: str, evidence: str, lang: str = "en") -> dict:
    """Confronta os modificadores de um item contra a evidência.

    Três desfechos por eixo:

    - ``agree``    — o item afirma um modificador e a evidência o confirma.
    - ``conflict`` — o item afirma um modificador, a evidência afirma **só o
      oposto**. É o sinal que pega a inversão.
    - ``absent``   — o item não afirma modificador, ou a evidência é silenciosa.
      Silêncio **não** é conflito: a maior parte das notas simplesmente não
      repete o modificador na seção de evidência, e tratar isso como defeito
      geraria falso positivo em massa.
    """
    res = {"lat_state": "absent", "acu_state": "absent"}

    il, el = laterality(item, lang), laterality(evidence, lang)
    if il and el:
        if il & el:
            res["lat_state"] = "agree"
        elif all(OPPOSITE.get(x) in el for x in il if x in OPPOSITE):
            res["lat_state"] = "conflict"
        else:
            res["lat_state"] = "agree"      # p.ex. item unilateral, evidência bilateral
    ia, ea = acuity(item, lang), acuity(evidence, lang)
    if ia and ea:
        if ia & ea or "acute_on_chronic" in (ia | ea):
            res["acu_state"] = "agree"
        else:
            res["acu_state"] = "conflict"
    return res


def score_note(items: list[str], evidence: str, lang: str = "en") -> float:
    """Escore 0-100; mais alto = melhor. Conflito pesa, ausência é neutra.

    A ausência é deliberadamente neutra e não premiada: um diagnóstico sem
    modificador algum não é confrontável, e inflar seu escore misturaria
    "consistente" com "não verificável".
    """
    if not items or not evidence.strip():
        return 50.0
    n_conf = n_agree = 0
    for it in items:
        c = check_item(it, evidence, lang)
        for k in ("lat_state", "acu_state"):
            if c[k] == "conflict":
                n_conf += 1
            elif c[k] == "agree":
                n_agree += 1
    checkable = n_conf + n_agree
    if checkable == 0:
        return 50.0                     # nada confrontável nesta nota
    return 100.0 * n_agree / checkable
