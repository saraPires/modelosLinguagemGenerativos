"""
dxparse.py
==========
Converte o corpo da seção ``Discharge Diagnosis`` em itens de diagnóstico
individuais, com atribuição primário/secundário.

A seção não tem formato fixo. Medido no corpus: marcadores ``-`` (4,4%),
``#`` (2,7%), numerados ``1)``/``1.`` (6,0%), réguas ``===``/``---`` (6,1%),
subcabeçalhos ``Primary:``/``Secondary:`` (28,9% têm algum), linhas quebradas
em ~65 colunas (17,1%), prosa corrida, e 28,9% dos itens com um único token
(``HTN``, ``CAD``, ``GERD``).

Duas armadilhas que travam qualquer implementação escrita só a partir da
descrição do formato:

1. **``___`` colide com o padrão de régua horizontal.** ``^[=\\-_~*]{3,}$``
   casa com o marcador de de-identificação do MIMIC. Tratá-lo como régua faz a
   linha *anterior* parecer um subcabeçalho sublinhado e a apaga silenciosamente.
   0,93% das seções de diagnóstico contêm uma linha só com ``___``.
   Correção: remover ``_`` da classe de caracteres de régua.

2. **``acute``/``chronic`` não podem ser palavras-chave de subcabeçalho
   sozinhas.** Um padrão como ``^(acute|chronic)\\b.*:?$`` consome diagnósticos
   reais: ``acute diverticulitis``, ``Chronic Subdural Hematoma``,
   ``Acute on Chronic Vertigo``, ``Acute myeloid leukemia``.
   Correção: exigir um substantivo de diagnóstico explícito
   (``diagnos(i|e)s|dx|issues|problems|conditions``) **e** um ``:`` final ou
   uma régua de sublinhado. Só ``Primary:``/``Secondary:`` valem sozinhos.

Decisão deliberada: **não dividir em vírgulas.** ``Carotid Stenosis, HTN`` são
dois itens, mas ``Chronic kidney disease, stage ___``, ``Obesity, body mass
index of 50`` e ``Decompensated alcoholic cirrhosis with ascites,
hyperbilirubinemia`` são um item cada. Dividir estilhaçaria exatamente os itens
específicos — os que mais importam para a métrica de especificidade. O custo é
sub-segmentação, que é *medida* no conjunto-ouro do parser em vez de adivinhada
(ver ``split_commas=True`` para a análise de sensibilidade).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import config as C

# --------------------------------------------------------------------------- #
# Armadilha 1: `_` FORA da classe de régua (senão `___` apaga a linha anterior) #
# --------------------------------------------------------------------------- #
RULE_RE = re.compile(r"^[ \t]*[=\-–—~*]{3,}[ \t]*$")

# Marcadores de lista. Note `#+[ \t]*` e não `#+[ \t]+`: ocorre
# `#Functional neurological disorder` sem espaço.
BULLET_RE = re.compile(r"^[ \t]*(?:[-–—•*>o]+|#+|\(?\d{1,2}[\).]|[a-z][\).])[ \t]*")

# --------------------------------------------------------------------------- #
# Armadilha 2: palavras-chave de posição exigem um substantivo de diagnóstico   #
# --------------------------------------------------------------------------- #
_DXNOUN = r"(?:diagnos[ei]s|diagnoses|dx|issues?|problems?|conditions?)"
_PRIMARY_KW = r"(?:primary|principal|principle|main|acute|active|final|admission)"
_SECONDARY_KW = r"(?:secondary|secondaries|chronic|other|additional|comorbid\w*|past|minor)"

# Com substantivo de diagnóstico exigido — seguro para `acute`/`chronic`.
HDR_P_RE = re.compile(rf"^[ \t]*{_PRIMARY_KW}\b[\w \t/&-]{{0,25}}{_DXNOUN}\b[ \t]*:?[ \t]*$", re.I)
HDR_S_RE = re.compile(rf"^[ \t]*{_SECONDARY_KW}\b[\w \t/&-]{{0,25}}{_DXNOUN}\b[ \t]*:?[ \t]*$", re.I)

# Só estes valem como palavra-chave isolada (sem substantivo de diagnóstico).
# O ":" é OPCIONAL: `PRIMARY` e `SECONDARY` nus, sem dois-pontos e sem régua de
# sublinhado, ocorrem no corpus e vazavam como itens de diagnóstico (1,28% dos
# itens antes desta correção). Uma linha que é SÓ a palavra-chave não pode ser
# um diagnóstico.
BARE_P_RE = re.compile(r"^[ \t]*(?:primary|principal|principle)[ \t]*:?[ \t]*$", re.I)
BARE_S_RE = re.compile(r"^[ \t]*(?:secondary|secondaries)[ \t]*:?[ \t]*$", re.I)

# Palavra-chave + 1-2 palavras curtas, nada mais: absorve erros de digitação do
# substantivo de diagnóstico (`Secondary diganosis`, `Primary Dx`) que o
# HDR_*_RE, que exige a grafia correta, não captura.
TYPO_P_RE = re.compile(r"^[ \t]*(?:primary|principal|principle)[ \t]+[a-z]{2,12}(?:es|is|s)?[ \t]*:?[ \t]*$", re.I)
TYPO_S_RE = re.compile(r"^[ \t]*(?:secondary|secondaries)[ \t]+[a-z]{2,12}(?:es|is|s)?[ \t]*:?[ \t]*$", re.I)

# Subcabeçalho na mesma linha do conteúdo: `Primary diagnosis: sepsis, ...`
INL_P_RE = re.compile(rf"^[ \t]*{_PRIMARY_KW}\b[\w \t/&-]{{0,25}}{_DXNOUN}?\b[ \t]*:[ \t]*(?=\S)", re.I)
INL_S_RE = re.compile(rf"^[ \t]*{_SECONDARY_KW}\b[\w \t/&-]{{0,25}}{_DXNOUN}?\b[ \t]*:[ \t]*(?=\S)", re.I)

# Linhas que legitimamente não contêm diagnóstico algum.
NOISE_RE = re.compile(
    r"^(?:\.+|n/?a|none|nil|see (?:above|below)|as above|per .+|_+|[^\w]*)$", re.I)

# Continuação de linha quebrada: começa em minúscula/abre-parêntese/vírgula.
CONT_START_RE = re.compile(r"^[a-z(,]")

COMMA_SPLIT_RE = re.compile(r"[;,](?!\s*and\b)")
# Não dividir itens que contenham estes: a vírgula é interna ao diagnóstico.
NO_SPLIT_RE = re.compile(r"(?i)\bs/p\b|status post|\bwith\b|\bx\d|and the|to the|due to|\bindex\b|\bstage\b")


def classify_header(line: str) -> tuple[str | None, str]:
    """``(atribuição, rótulo)`` se a linha é um subcabeçalho de posição.

    Aplicada duas vezes no laço: na linha crua e **novamente após remover o
    marcador de lista**. Subcabeçalhos com marcador (``#PRIMARY:``,
    ``# SECONDARY``) existem no corpus e, sem a segunda checagem, vazavam como
    itens de diagnóstico *e* zeravam a atribuição de todos os itens seguintes —
    o dano silencioso era maior que o item espúrio.
    """
    t = line.strip()
    if not t:
        return None, ""
    if BARE_P_RE.match(t) or HDR_P_RE.match(t) or TYPO_P_RE.match(t):
        return "primary", t.rstrip(":").strip()
    if BARE_S_RE.match(t) or HDR_S_RE.match(t) or TYPO_S_RE.match(t):
        return "secondary", t.rstrip(":").strip()
    return None, ""


@dataclass(slots=True)
class DxItem:
    item_text: str
    attribution: str          # primary | secondary | unspecified
    bucket_label: str         # rótulo bruto do subcabeçalho, preservado
    had_bullet: bool
    was_continuation: bool
    split_by_comma: bool
    src_line: int


def _norm(s: str) -> str:
    """Forma normalizada para deduplicação e casamento com vocabulários."""
    s = s.lower().strip()
    s = re.sub(r"\s+", " ", s)
    return s.strip(" .,;:-")


def parse(body: str, *, wrap_width: int = C.WRAP_WIDTH,
          split_commas: bool = False) -> list[DxItem]:
    """Segmenta o corpo da seção de diagnóstico em itens.

    ``split_commas`` existe apenas para a análise de sensibilidade do parser;
    o padrão é ``False`` (sub-segmentação declarada — ver docstring do módulo).
    """
    if not body or not body.strip():
        return []

    lines = body.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    # Passo 1: marcar quais linhas são réguas e, portanto, sublinham a anterior.
    is_rule = [bool(RULE_RE.match(ln)) for ln in lines]
    underlined = [False] * len(lines)
    for i, r in enumerate(is_rule):
        if r and i > 0:
            underlined[i - 1] = True

    items: list[DxItem] = []
    attribution = "unspecified"
    bucket = ""
    open_idx: int | None = None   # índice do último item, para continuações

    for i, raw in enumerate(lines):
        if is_rule[i]:
            continue
        stripped = raw.strip()
        if not stripped:
            open_idx = None       # linha em branco fecha o item aberto
            continue

        # Passo 2: subcabeçalhos de posição (linha crua).
        att, lbl = classify_header(stripped)
        if att is not None:
            attribution, bucket, open_idx = att, lbl, None
            continue
        if underlined[i]:
            low = stripped.lower()
            if re.search(r"\b(primary|principal|principle|main|final)\b", low):
                attribution, bucket, open_idx = "primary", stripped, None
                continue
            if re.search(r"\b(secondary|other|additional|comorbid)\b", low):
                attribution, bucket, open_idx = "secondary", stripped, None
                continue
            # Sublinhado mas sem palavra-chave: é um item, NÃO descartar.

        # Subcabeçalho em linha com conteúdo: muda a atribuição e segue.
        m = INL_P_RE.match(stripped)
        if m and len(stripped) > m.end():
            attribution, bucket = "primary", stripped[:m.end()].rstrip(": ").strip()
            stripped = stripped[m.end():].strip()
        else:
            m = INL_S_RE.match(stripped)
            if m and len(stripped) > m.end():
                attribution, bucket = "secondary", stripped[:m.end()].rstrip(": ").strip()
                stripped = stripped[m.end():].strip()

        # Passo 3: remover marcador de lista.
        had_bullet = bool(BULLET_RE.match(stripped))
        content = BULLET_RE.sub("", stripped).strip() if had_bullet else stripped

        # Passo 3b: re-checar subcabeçalho SEM o marcador (`#PRIMARY:`).
        if had_bullet:
            att, lbl = classify_header(content)
            if att is not None:
                attribution, bucket, open_idx = att, lbl, None
                continue

        # Passo 4: continuação de linha quebrada.
        if (open_idx is not None and not had_bullet
                and CONT_START_RE.match(content)
                and len(lines[i - 1].rstrip()) >= wrap_width):
            items[open_idx].item_text = (items[open_idx].item_text + " " + content).strip()
            items[open_idx].was_continuation = True
            continue

        # Passo 5: rejeitar ruído.
        if not content or NOISE_RE.match(content):
            open_idx = None
            continue

        # Passo 6: divisão por vírgula (desligada por padrão).
        pieces = [content]
        did_split = False
        if split_commas and not NO_SPLIT_RE.search(content):
            cand = [p.strip() for p in COMMA_SPLIT_RE.split(content) if p.strip()]
            if len(cand) > 1 and all(1 <= len(p.split()) <= 6 for p in cand):
                pieces, did_split = cand, True

        for piece in pieces:
            items.append(DxItem(
                item_text=piece,
                attribution=attribution,
                bucket_label=bucket,
                had_bullet=had_bullet,
                was_continuation=False,
                split_by_comma=did_split,
                src_line=i,
            ))
        open_idx = len(items) - 1

    return items


# --------------------------------------------------------------------------- #
# Contabilidade de falhas de parsing (vai para tables/tab_parse_quality.tex)   #
# --------------------------------------------------------------------------- #
# ANCORADO NAS DUAS PONTAS. Um `^(?:primary|secondary)\b` sem a âncora final
# marcaria diagnósticos reais que apenas começam com a palavra
# (`primary low transverse cesarean section`) como falha do parser.
SUSPECT_LEAK_RE = re.compile(
    r"^(?:primary|secondary|secondaries|principal|principle)"
    r"(?:[ \t]+(?:diagnos[ei]s|diagnoses|dx|dignosis|diganosis))?[ \t]*:?[ \t]*$", re.I)


def is_leak(item_text: str) -> bool:
    """**Falha do parser**: um subcabeçalho emitido como item de diagnóstico.

    Teste de regressão direto do Passo 2. Sem a lógica de subcabeçalho, estes
    aparecem aos milhares. Alvo: < 0,1% dos itens.
    """
    return bool(SUSPECT_LEAK_RE.match(item_text.strip()))


def is_long(item_text: str) -> bool:
    """**Propriedade do corpus**, não falha: item longo em prosa.

    Dois casos se misturam aqui e só o conjunto-ouro do parser os separa:
    (a) diagnósticos legitimamente longos e específicos — ``Depressive disorder
    Not-Otherwise-Specified (Considerations include...)``, ``Stage IIB Grade 3
    ovarian CA s/p ex-lap, TAH/BSO, pelvic tumor resection`` — que a decisão de
    não dividir em vírgulas preserva de propósito; e (b) listas separadas por
    vírgula genuinamente fundidas. É exatamente a taxa de sub-segmentação que a
    validação do parser mede, por isso é reportada e não tratada como erro.
    """
    return len(item_text) > 120 or len(item_text.split()) > 15


def is_suspect(item_text: str) -> bool:
    """Retrocompatível: união de falha e propriedade. Prefira os dois acima."""
    return is_leak(item_text) or is_long(item_text)


def normalize(item_text: str) -> str:
    return _norm(item_text)
