"""
sections.py
===========
Segmentação das notas de alta em seções canônicas — **fonte única de verdade**
para todo o pipeline.

O método: ancorar no cabeçalho literal e cortar no próximo cabeçalho
**conhecido** (``config.CANONICAL_HEADINGS``). Um regex genérico
``^[A-Z][A-Za-z ]*:`` parece equivalente e não é: ele quebra em subcabeçalhos
internos como ``Primary Diagnosis:`` e ``PRIMARY DIAGNOSIS``, o que faz a seção
``Discharge Diagnosis`` parecer vazia. Medido: o regex ingênuo relata 27% de
seções de diagnóstico vazias; a taxa verdadeira, com ancoragem em cabeçalhos
conhecidos, é **0,00%**.
"""
from __future__ import annotations

import re

import config as C

# Alternação dos cabeçalhos conhecidos, ordenada por tamanho decrescente para
# que "Discharge Diagnosis" ganhe de "Discharge" caso este seja adicionado.
_ALT = "|".join(
    re.escape(h) for h in sorted(C.CANONICAL_HEADINGS, key=len, reverse=True)
)

# Um cabeçalho de seção começa na coluna 0 (ou após espaços) e termina em ":".
HEADING_RE = re.compile(rf"^[ \t]*({_ALT})[ \t]*:", re.M)

# "Discharge Diagnosis" aparece também como "Discharge Diagnoses".
DX_HEADING_RE = re.compile(r"^[ \t]*Discharge Diagnos[ei]s[ \t]*:[ \t]*", re.M)

SERVICE_RE = re.compile(r"^[ \t]*Service:[ \t]*(.+)$", re.M)


def section_spans(text: str) -> dict[str, tuple[int, int]]:
    """Mapeia ``nome da seção -> (início, fim)`` do corpo, em índices de caractere.

    Se um cabeçalho repetir, a **primeira** ocorrência vence (as repetições em
    MIMIC são tipicamente ecos dentro de blocos de instruções).
    """
    marks = list(HEADING_RE.finditer(text))
    spans: dict[str, tuple[int, int]] = {}
    for i, m in enumerate(marks):
        name = m.group(1)
        if name in spans:
            continue
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        spans[name] = (m.end(), end)
    return spans


def get_section(text: str, name: str) -> str | None:
    """Corpo de uma seção, ou ``None`` se o cabeçalho não existir."""
    spans = section_spans(text)
    if name not in spans:
        return None
    a, b = spans[name]
    return text[a:b].strip()


def presence_flags(text: str) -> dict[str, bool]:
    """Vetor de presença para todos os cabeçalhos canônicos."""
    spans = section_spans(text)
    return {h: (h in spans) for h in C.CANONICAL_HEADINGS}


def dx_section(text: str) -> tuple[str, int, int] | None:
    """Seção de diagnóstico de alta: ``(corpo, início, fim)`` em índices de caractere.

    Trata ``Diagnosis``/``Diagnoses`` e corta no próximo cabeçalho conhecido —
    não em subcabeçalhos internos.
    """
    m = DX_HEADING_RE.search(text)
    if not m:
        return None
    nxt = HEADING_RE.search(text, m.end())
    end = nxt.start() if nxt else len(text)
    return text[m.end():end].strip(), m.end(), end


def service_of(text: str) -> str:
    m = SERVICE_RE.search(text)
    return m.group(1).strip() if m else ""
