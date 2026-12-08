"""
utils.py
========
Utilitários compartilhados: geração de tabelas LaTeX (booktabs), salvamento de
figuras em alta resolução e formatação numérica. Usados por todos os estágios do
pipeline para manter consistência entre código e artigo.

"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence

import pandas as pd

from config import FIGURES_DIR, TABLES_DIR

# --------------------------------------------------------------------------- #
# Escape LaTeX                                                                 #
# --------------------------------------------------------------------------- #
_LATEX_SPECIAL = {
    "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
    # \hspace{0pt} permite quebra de linha após o underscore em colunas p{...}
    "_": r"\_\hspace{0pt}", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}

# Símbolos Unicode mapeados para comandos LaTeX (robustez independente de fonte)
_UNICODE_MAP = {
    "²": r"\textsuperscript{2}", "³": r"\textsuperscript{3}",
    "°": r"\textdegree{}", "±": r"$\pm$", "×": r"$\times$", "÷": r"$\div$",
    "–": "--", "—": "---", "≈": r"$\approx$", "≥": r"$\geq$", "≤": r"$\leq$",
    "≠": r"$\neq$", "→": r"$\rightarrow$", "·": r"$\cdot$", "µ": r"$\mu$",
}


def latex_escape(text) -> str:
    """Escapa caracteres especiais do LaTeX e mapeia símbolos Unicode de risco."""
    s = str(text)
    out = []
    for ch in s:
        rep = _LATEX_SPECIAL.get(ch)
        if rep is None:
            rep = _UNICODE_MAP.get(ch, ch)
        out.append(rep)
    return "".join(out)


# --------------------------------------------------------------------------- #
# Tabelas                                                                      #
# --------------------------------------------------------------------------- #
def dataframe_to_latex(
    df: pd.DataFrame,
    caption: str,
    label: str,
    *,
    index: bool = False,
    column_format: str | None = None,
    float_format: str = "{:.3f}",
    escape: bool = True,
    note: str | None = None,
    highlight_min_col: str | None = None,
    highlight_index: Sequence | None = None,
    small: bool = False,
    decimal_comma: bool = True,
) -> str:
    """Converte um DataFrame em uma tabela LaTeX booktabs pronta para publicação.

    - ``highlight_min_col``: nome de coluna cujo valor mínimo será destacado (\\textbf).
    - ``highlight_index``: rótulos de índice a destacar em negrito na primeira coluna.
    - ``decimal_comma``: formata floats com vírgula decimal (padrão PT-BR).
    """
    d = df.copy()

    # Formatação numérica
    def fmt(v):
        if isinstance(v, float):
            if pd.isna(v):
                return "--"
            s = float_format.format(v)
            return s.replace(".", ",") if decimal_comma else s
        return v

    # Índice a destacar
    best_labels = set(highlight_index) if highlight_index is not None else set()
    best_rows = set()
    if highlight_min_col is not None and highlight_min_col in d.columns:
        try:
            best_rows.add(d[highlight_min_col].astype(float).idxmin())
        except (ValueError, TypeError):
            pass

    cols = list(d.columns)
    ncol = len(cols) + (1 if index else 0)
    if column_format is None:
        column_format = ("l" if index else "") + "l" * 0 + "r" * len(cols)
        column_format = ("l" if index else "") + "".join(
            "r" if pd.api.types.is_numeric_dtype(d[c]) else "l" for c in cols
        )

    def cell(v):
        s = fmt(v)
        return latex_escape(s) if escape else str(s)

    header_cells = ([latex_escape(d.index.name or "")] if index else []) + [
        (latex_escape(c) if escape else str(c)) for c in cols
    ]

    lines: list[str] = []
    lines.append(r"\begin{table}[htbp]")
    lines.append(r"\centering")
    lines.append(rf"\caption{{{caption}}}")
    lines.append(rf"\label{{{label}}}")
    if small:
        lines.append(r"\small")
    lines.append(rf"\begin{{tabular}}{{{column_format}}}")
    lines.append(r"\toprule")
    lines.append(" & ".join(header_cells) + r" \\")
    lines.append(r"\midrule")

    for idx, row in d.iterrows():
        row_cells = []
        if index:
            lbl = cell(idx)
            if idx in best_labels or idx in best_rows:
                lbl = rf"\textbf{{{lbl}}}"
            row_cells.append(lbl)
        highlight_row = (idx in best_labels) or (idx in best_rows)
        for c in cols:
            cval = cell(row[c])
            if highlight_row:
                cval = rf"\textbf{{{cval}}}"
            row_cells.append(cval)
        lines.append(" & ".join(row_cells) + r" \\")

    lines.append(r"\bottomrule")
    lines.append(r"\end{tabular}")
    if note is not None:
        lines.append(rf"\\[2pt]\footnotesize {note}")
    lines.append(r"\end{table}")
    return "\n".join(lines)


def save_table(
    df: pd.DataFrame,
    name: str,
    caption: str,
    label: str,
    **kwargs,
) -> None:
    """Salva ``tables/<name>.csv`` e ``tables/<name>.tex``."""
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(TABLES_DIR / f"{name}.csv", index=kwargs.get("index", False))
    tex = dataframe_to_latex(df, caption, label, **kwargs)
    (TABLES_DIR / f"{name}.tex").write_text(tex, encoding="utf-8")
    print(f"  [tabela] tables/{name}.csv  +  tables/{name}.tex")


# --------------------------------------------------------------------------- #
# Figuras                                                                      #
# --------------------------------------------------------------------------- #
def savefig(fig, name: str, *, also_pdf: bool = True) -> None:
    """Salva figura em ``figures/<name>.png`` (300 dpi) e opcionalmente ``.pdf``."""
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES_DIR / f"{name}.png")
    if also_pdf:
        fig.savefig(FIGURES_DIR / f"{name}.pdf")
    print(f"  [figura] figures/{name}.png")
    import matplotlib.pyplot as plt
    plt.close(fig)


def fmt_pct(x: float) -> str:
    return f"{100 * x:.1f}\\%"
