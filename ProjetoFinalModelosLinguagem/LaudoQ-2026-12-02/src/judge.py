"""
judge.py
========
O juiz LLM do eixo **nexo causal**: cada diagnóstico é sustentado pela evidência
que a própria nota apresenta?

Duas decisões de desenho carregam este estágio.

**1. Pacote de evidência compacto, não a nota inteira.** O pacote contém só
Chief Complaint + os cabeçalhos de problema ``#`` do Brief Hospital Course + as
tuplas de laboratório **com flag de anormalidade** + os nomes dos medicamentos
de alta. Isso é simultaneamente uma decisão de validade e de viabilidade:
remove o confundidor de tamanho na origem (todos os pacotes têm tamanho
parecido), força o modelo a raciocinar sobre evidência curada em vez de casar
padrões com o tamanho da nota, e torna a camada barata.

**2. Spans de evidência verbatim, verificados em Python.** Cada citação precisa
ser substring exata do pacote. A **taxa de ancoragem** sai de graça e é um
discriminador publicável entre um juiz fraco e um utilizável: "o modelo X
produziu citações verificáveis em Y% dos casos" é um número, não uma opinião.

**Ameaça de vazamento, medida:** 46,4% das notas reenunciam os diagnósticos de
alta como cabeçalhos ``#`` no Brief Hospital Course. Um juiz pode atalhar
casando strings em vez de raciocinar. Por isso existe o pacote ``sem_bhc`` (mais
barato que o completo) como ablação, e por isso o número de manchete é o AUROC
em ``DX_SWAP_UNRELATED``/``DX_CONTRADICT_LABS``, imunes ao atalho.
"""
from __future__ import annotations

import re

import labs as LB
import llm_client as LC
import sections

# The prompt is in ENGLISH even though the paper is in Portuguese. MIMIC-IV-Note
# is US English and OpenBioLLM is Llama-3 post-trained on English biomedical text.
# A Portuguese instruction over English clinical text measurably degraded output:
# the model concatenated fragments from across the packet into one comma-joined
# string and emitted the SAME evidence for every item. The Portuguese arm of the
# study is a separate, explicitly-measured translation probe — not the judge prompt.
SYSTEM = (
    "You are a clinical documentation auditor.\n"
    "For each numbered diagnosis, decide whether the NOTE EXCERPT supports it.\n\n"
    "support:\n"
    "  supported    - explicit evidence (a finding, lab value, treatment, or stated assessment)\n"
    "  partial      - only indirect or weak evidence\n"
    "  unsupported  - no evidence anywhere in the excerpt\n"
    "  contradicted - the excerpt states the opposite, or its values rule the diagnosis out\n\n"
    "evidence: copy ONE short span from the excerpt, character for character.\n"
    "  - It MUST appear in the excerpt as a single continuous run of text.\n"
    "  - Do NOT join separate fragments with commas. Do NOT summarise or rephrase.\n"
    "  - Pick the single most specific span. Use \"\" only if there is truly none.\n"
    "  - Give a DIFFERENT span for each diagnosis unless one span genuinely covers both.\n\n"
    "confidence: an integer 1 to 5.\n"
    "  1 = guessing   2 = weak   3 = moderate   4 = strong   5 = certain\n\n"
    "Return JSON only, one entry per diagnosis, idx matching the number shown."
)

# Variante de prompt que **confronta o modificador**. Motivação: o prompt
# genérico obteve ancoragem verbatim de 100% e ainda assim AUROC 0,531 (acuidade)
# e 0,580 (lateralidade). O modelo cita a evidência e não a usa para checar o
# modificador. Aqui a tarefa é reformulada para fazer essa checagem ser o
# objeto da pergunta, e não um subproduto dela.
SYSTEM_MODIFIER = (
    "You are a clinical documentation auditor checking MODIFIERS.\n"
    "For each numbered diagnosis, check its modifiers against the NOTE EXCERPT:\n"
    "  - SIDE: left / right / bilateral\n"
    "  - TIMING: acute / chronic / acute-on-chronic\n\n"
    "Procedure, for every diagnosis:\n"
    "  1. Read the modifier stated IN THE DIAGNOSIS.\n"
    "  2. Find what the EXCERPT says about that same modifier.\n"
    "  3. Compare them directly.\n\n"
    "support:\n"
    "  contradicted - the excerpt states the OPPOSITE modifier (diagnosis says left,\n"
    "                 excerpt says right; diagnosis says chronic, excerpt says acute)\n"
    "  supported    - the excerpt states the SAME modifier, or the diagnosis has no\n"
    "                 modifier and is otherwise evidenced\n"
    "  partial      - the diagnosis states a modifier the excerpt never mentions\n"
    "  unsupported  - no evidence for the diagnosis at all\n\n"
    "A mismatched side or timing is CONTRADICTED, not supported. Check it explicitly\n"
    "even when the rest of the diagnosis clearly fits.\n\n"
    "evidence: copy ONE continuous span from the excerpt, character for character,\n"
    "  containing the modifier you compared against. Use \"\" if absent.\n"
    "confidence: integer 1 to 5.\n\n"
    "Return JSON only, one entry per diagnosis, idx matching the number shown."
)

SCHEMA = {
    "type": "object",
    "required": ["items"],
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["idx", "support", "evidence", "confidence"],
                "properties": {
                    "idx": {"type": "integer"},
                    "support": {"type": "string",
                                "enum": ["supported", "partial",
                                         "unsupported", "contradicted"]},
                    "evidence": {"type": "string", "maxLength": 200},
                    "confidence": {"type": "integer", "minimum": 1, "maximum": 5},
                },
            },
        }
    },
}

SUPPORT_SCORE = {"supported": 100.0, "partial": 55.0,
                 "unsupported": 10.0, "contradicted": 0.0}

BHC_HASH_RE = re.compile(r"^[ \t]*#+[ \t]*(\S.*)$", re.M)
MED_NAME_RE = re.compile(r"^[ \t]*\d{1,2}[\).]\s*([A-Za-z][A-Za-z0-9\-/ ]{2,38})")


def evidence_packet(text: str, *, include_bhc: bool = True,
                    max_labs: int = 24, max_meds: int = 20) -> str:
    """Pacote compacto de evidência. ~163 tokens de mediana, compressão ~15x."""
    parts = []

    cc = sections.get_section(text, "Chief Complaint")
    if cc:
        parts.append("QUEIXA PRINCIPAL: " + " ".join(cc.split())[:200])

    if include_bhc:
        bhc = sections.get_section(text, "Brief Hospital Course") or ""
        heads = [h.strip()[:90] for h in BHC_HASH_RE.findall(bhc)][:14]
        if heads:
            parts.append("PROBLEMAS (curso hospitalar):\n" +
                         "\n".join("- " + h for h in heads))

    pr = sections.get_section(text, "Pertinent Results") or ""
    L = LB.extract(pr)
    abn = []
    for analyte, vals in L.items():
        flagged = [v for v, f in vals if f]
        if flagged:
            abn.append(f"{analyte} {min(flagged):g}" +
                       (f"-{max(flagged):g}" if len(flagged) > 1 else ""))
    if abn:
        parts.append("EXAMES ALTERADOS: " + ", ".join(sorted(abn)[:max_labs]))

    dm = sections.get_section(text, "Discharge Medications") or ""
    meds = []
    for ln in dm.split("\n"):
        m = MED_NAME_RE.match(ln)
        if m:
            meds.append(m.group(1).strip())
    if meds:
        parts.append("MEDICAÇÕES DE ALTA: " + ", ".join(meds[:max_meds]))

    return "\n\n".join(parts)


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _grounding(ev: str, packet: str) -> tuple[bool, float]:
    """``(strict, fragment_frac)`` for one evidence string.

    ``strict``: the whole span is one contiguous run of the packet. This is the
    headline metric — it is what "quote verbatim" actually means.

    ``fragment_frac``: share of comma-separated pieces that each appear in the
    packet. Separates *inventing* text from *concatenating* real spans, which
    are very different failure modes and should not be reported as one number.
    """
    pk = _norm_ws(packet)
    e = _norm_ws(ev)
    if not e:
        return False, 0.0
    strict = e in pk
    parts = [p.strip() for p in re.split(r"[,;]", ev) if len(p.strip()) > 3]
    frac = (sum(1 for p in parts if _norm_ws(p) in pk) / len(parts)) if parts else 0.0
    return strict, frac


def judge_note(model: str, packet: str, items: list[str], *,
               use_cache: bool = True, prompt_variant: str = "generic") -> dict:
    """Julga todos os itens de uma nota em **uma** chamada.

    Uma chamada por nota, não por item: com mediana de 2 itens, isso amortiza o
    prefill (~973 tokens) entre todos os itens — economia de ~3x contra chamadas
    por item. A seção de diagnóstico está ausente do pacote por construção, então
    não há vazamento pelo próprio prompt.
    """
    if not items:
        return {"items": [], "score": 0.0, "parse_failed": False,
                "grounded": 0.0, "metrics": {}}

    listing = "\n".join(f"{i+1}. {t}" for i, t in enumerate(items))
    prompt = (f"### NOTE EXCERPT\n{packet}\n\n"
              f"### DIAGNOSES TO ASSESS\n{listing}")

    # Sem gramática, o formato tem de ser pedido no texto do prompt.
    base = SYSTEM_MODIFIER if prompt_variant == "modifier" else SYSTEM
    sys_msg = base if LC.supports_schema(model) else base + (
        '\n\nOutput EXACTLY this JSON shape and nothing else — no markdown, no prose:\n'
        '{"items":[{"idx":1,"support":"supported","evidence":"...","confidence":3}]}'
    )
    res = LC.chat(model, prompt, system=sys_msg, schema=SCHEMA, use_cache=use_cache)
    obj = LC.parse_json(res["content"])

    # Escada: uma nova tentativa com temperatura ligeiramente maior se o payload
    # vier semanticamente vazio apesar da gramática.
    if not obj or not obj.get("items"):
        res = LC.chat(model, prompt, system=sys_msg, schema=SCHEMA,
                      options={"temperature": 0.2}, use_cache=use_cache)
        obj = LC.parse_json(res["content"])

    if not obj or not isinstance(obj.get("items"), list) or not obj["items"]:
        return {"items": [], "score": float("nan"), "parse_failed": True,
                "grounded": float("nan"), "metrics": res.get("metrics", {}),
                "cached": res.get("cached", False)}

    verdicts, scores, grounded, frags = [], [], [], []
    for e in obj["items"]:
        try:
            idx = int(e.get("idx", 0)) - 1
        except Exception:
            idx = -1
        sup = str(e.get("support", "")).lower()
        if sup not in SUPPORT_SCORE or not (0 <= idx < len(items)):
            continue
        ev = str(e.get("evidence", ""))
        ok, frag = _grounding(ev, packet)
        verdicts.append({"idx": idx, "item": items[idx], "support": sup,
                         "evidence": ev, "evidence_verified": ok,
                         "evidence_fragment_frac": frag,
                         "confidence": e.get("confidence")})
        scores.append(SUPPORT_SCORE[sup])
        if sup in ("supported", "partial", "contradicted"):
            grounded.append(ok)
            frags.append(frag)

    if not scores:
        return {"items": [], "score": float("nan"), "parse_failed": True,
                "grounded": float("nan"), "metrics": res.get("metrics", {}),
                "cached": res.get("cached", False)}

    return {
        "items": verdicts,
        "score": sum(scores) / len(scores),
        "score_min": min(scores),
        "parse_failed": False,
        # Over claims only; None when the model asserted no evidence anywhere.
        "grounded": (sum(grounded) / len(grounded)) if grounded else None,
        "grounded_fragment": (sum(frags) / len(frags)) if frags else None,
        "n_claims": len(grounded),
        "evidence_identical": len({v["evidence"] for v in verdicts}) == 1 and len(verdicts) > 1,
        "coverage": len(scores) / len(items),
        "metrics": res.get("metrics", {}),
        "cached": res.get("cached", False),
        "schema_used": res.get("schema_used", False),
    }
