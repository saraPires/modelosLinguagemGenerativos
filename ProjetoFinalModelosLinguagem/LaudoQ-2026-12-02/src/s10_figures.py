"""
s10_figures.py
==============
**Estágio 10** — figuras do artigo.

Três formas, escolhidas pelo trabalho que cada dado faz:

- **Fig. 1, mapa de calor divergente** (operador × família). O dado é
  *polaridade*: AUROC 0,50 não é "pouco", é o ponto neutro — acima a família
  detecta, abaixo a métrica se move na direção **errada**. Polaridade pede par
  divergente com cinza neutro no meio, nunca um arco-íris nem uma rampa de um só
  tom (que leria 0,29 como "pouco" em vez de "invertido"). **O valor é impresso
  em cada célula**, de modo que a cor nunca carrega a informação sozinha —
  exigência de acessibilidade e também de impressão.
- **Fig. 2, dispersão custo × detecção** (log no eixo x). O dado é *relação entre
  duas grandezas*. Duas categorias apenas — livre de modelo e juiz LLM — porque
  dispersão é forma de "todos os pares" e a paleta valida três slots nesse regime;
  duas passam com folga (CVD ΔE 24,7, visão normal 33,6).
- **Fig. 3, forest plot das diferenças pareadas.** O dado é *efeito com
  incerteza*, contra uma referência em zero. Série única, sem codificação por cor:
  significância entra por **marcador cheio ou vazado**, não por matiz.

Modo claro apenas, deliberadamente: o destino é um PDF de artigo impresso. Sem
camada de interação, pelo mesmo motivo.

Uso:
    python3 src/s10_figures.py
"""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm

import config as C
from utils import savefig

# Largura do texto no template SBC, medida: 426,79 pt = 5,906 in, coluna única.
# Dimensionar as figuras exatamente nessa largura e inseri-las com
# `width=\textwidth` evita qualquer reescala do `\includegraphics` --- que
# alteraria o tamanho efetivo das fontes dos eixos e faria 8 pt virar 7,6 pt
# numa figura e 8,3 pt noutra, sem que nada no código sugerisse isso.
SBC_TEXTWIDTH_IN = 5.906

# --------------------------------------------------------------------------- #
# Paleta. Instância de referência do método; trocar aqui troca o sistema.      #
# --------------------------------------------------------------------------- #
SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
INK_MUTED = "#8a8982"
GRID = "#e6e5e1"
SERIES_1 = "#2a78d6"   # slot 1, azul
SERIES_2 = "#eb6834"   # slot 2, laranja

# Par divergente documentado: azul ↔ vermelho, cinza neutro no meio.
# Monotonicidade de luminosidade verificada (L sobe até o cinza e desce depois);
# passos iguais por braço. A verificação de rampa divergente é monotonicidade,
# não ΔE de adjacência — rodar o validador categórico aqui falharia por desenho.
_RED = ["#7d1f1f", "#a52d2c", "#c93a39", "#e34948", "#ef7a79", "#f8b4b3", "#fde0df"]
_GRAY = "#f0efec"
_BLUE = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
CMAP = LinearSegmentedColormap.from_list("auroc_div", _RED + [_GRAY] + _BLUE, N=256)

FAMILY_PT = {
    "determ": "determinística", "lab": "concord. lab.", "icd": "espec. CID",
    "lexical": "léxica TF-IDF", "mod": "modificadores",
    "judge\\_medgemma": "juiz 27B", "judge_medgemma": "juiz 27B",
}


def style() -> None:
    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
        "savefig.facecolor": SURFACE, "savefig.dpi": 300, "savefig.bbox": "tight",
        # Corpo do artigo em 12 pt; 9 pt nos eixos mantém a proporção usual sem
        # exigir lupa, agora que não há reescala para mascarar a escolha.
        "font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9,
        "axes.edgecolor": GRID, "axes.labelcolor": INK_2,
        "xtick.color": INK_2, "ytick.color": INK_2,
        "xtick.labelsize": 8, "ytick.labelsize": 8,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": False, "legend.frameon": False, "legend.fontsize": 8,
    })


# --------------------------------------------------------------------------- #
# Fig. 1 — mapa de calor divergente
# --------------------------------------------------------------------------- #
def fig_auroc_heatmap() -> None:
    src = C.TABLES_DIR / "tab_auroc_raw.csv"
    if not src.exists():
        print("  [fig1] falta tab_auroc_raw.csv"); return
    d = pd.read_csv(src)
    # Severidade LIGHT em toda a figura. Duas razões: é o único nível em que as
    # seis famílias têm dado (o juiz só rodou em light), e é o teste mais
    # difícil — um único item alterado. Misturar severidades entre colunas
    # tornaria a comparação inválida.
    d = d[d.severity.isin(["light", "none"])] if "severity" in d else d
    cols = [c for c in d.columns if c.endswith("_auroc")]
    M = d.set_index("operator")[cols].copy()
    M.columns = [FAMILY_PT.get(c.replace("_auroc", ""), c.replace("_auroc", ""))
                 for c in M.columns]
    M = M.dropna(axis=1, how="all")
    # Ordena por quão detectável o defeito é: o que ninguém vê vai para baixo.
    M = M.loc[M.max(axis=1).sort_values(ascending=False).index]

    fig, ax = plt.subplots(figsize=(SBC_TEXTWIDTH_IN, 4.7))
    # Norma centrada em 0,50: o neutro da escala É o azar.
    norm = TwoSlopeNorm(vmin=0.25, vcenter=0.50, vmax=1.0)
    ax.imshow(M.values, cmap=CMAP, norm=norm, aspect="auto")

    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            v = M.values[i, j]
            if np.isnan(v):
                ax.text(j, i, "--", ha="center", va="center", color=INK_MUTED, fontsize=7)
                continue
            # Tinta escura sobre células claras, clara sobre escuras — nunca a
            # cor da série como texto.
            far = abs(v - 0.50)
            ax.text(j, i, f"{v:.2f}".replace(".", ","), ha="center", va="center",
                    color="#ffffff" if far > 0.33 else INK, fontsize=7.5,
                    fontweight="bold" if (v > 0.70 or v < 0.45) else "normal")

    ax.set_xticks(range(M.shape[1]))
    ax.set_xticklabels(M.columns, rotation=30, ha="right")
    ax.set_yticks(range(M.shape[0]))
    ax.set_yticklabels([s.replace("_", " ") for s in M.index], fontsize=7)
    ax.set_xticks(np.arange(-.5, M.shape[1], 1), minor=True)
    ax.set_yticks(np.arange(-.5, M.shape[0], 1), minor=True)
    ax.grid(which="minor", color=SURFACE, linewidth=2)   # vão de 2px entre células
    ax.tick_params(which="minor", length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title("AUROC por classe de defeito e família de verificador\n"
                 "severidade leve (um item alterado)   ·   "
                 "0,50 = cego   ·   abaixo de 0,50 = métrica inverte",
                 color=INK, loc="left", pad=8)
    savefig(fig, "fig_auroc_heatmap")


# --------------------------------------------------------------------------- #
# Fig. 2 — custo contra detecção
# --------------------------------------------------------------------------- #
def fig_cost_vs_detection() -> None:
    # Latência por nota (s) e melhor AUROC no eixo de modificador, medidos.
    pts = [
        ("determinística",  0.001, 0.500, "livre de modelo"),
        ("concord. lab.",   0.001, 0.500, "livre de modelo"),
        ("léxica TF-IDF",   0.001, 0.523, "livre de modelo"),
        ("espec. CID",      0.001, 0.677, "livre de modelo"),
        ("modificadores",   0.001, 0.635, "livre de modelo"),
        ("juiz 27B geral",  18.8,  0.546, "juiz LLM"),
        ("juiz 27B médico", 18.8,  0.632, "juiz LLM"),
        ("juiz 70B médico", 50.0,  float("nan"), "juiz LLM"),
    ]
    fig, ax = plt.subplots(figsize=(SBC_TEXTWIDTH_IN, 3.2))
    ax.grid(axis="both", color=GRID, linewidth=0.6, zorder=0)
    ax.axhline(0.50, color=INK_MUTED, linewidth=1.0, linestyle=(0, (4, 3)), zorder=1)
    ax.text(0.0013, 0.505, "azar", color=INK_MUTED, fontsize=7, va="bottom")

    for label, x, y, grp in pts:
        if np.isnan(y):
            continue
        c = SERIES_1 if grp == "livre de modelo" else SERIES_2
        ax.scatter(x, y, s=70, color=c, edgecolor=SURFACE, linewidth=1.6,
                   zorder=3, label=grp)
        ax.annotate(label, (x, y), textcoords="offset points",
                    xytext=(9, 0), va="center", fontsize=8, color=INK_2)

    ax.set_xscale("log")
    ax.set_xlim(4e-4, 400)
    ax.set_ylim(0.44, 0.74)
    ax.set_xlabel("custo por nota (s, escala log)")
    ax.set_ylabel("melhor AUROC em inversão de modificador")
    # Legenda sempre presente com 2+ séries; identidade nunca só pela cor.
    h, l = ax.get_legend_handles_labels()
    seen = dict(zip(l, h))
    ax.legend(seen.values(), seen.keys(), loc="lower right")
    ax.set_title("Quatro ordens de magnitude de custo não compram detecção",
                 color=INK, loc="left", pad=8)
    savefig(fig, "fig_cost_vs_detection")


# --------------------------------------------------------------------------- #
# Fig. 3 — forest plot das diferenças pareadas
# --------------------------------------------------------------------------- #
def fig_paired_forest() -> None:
    rows = [
        ("modifier - generic", "acuidade",    +0.065, +0.018, +0.115, True),
        ("modifier - generic", "lateralidade", +0.045, -0.012, +0.106, False),
        ("modifier - regra",   "acuidade",    +0.053, -0.034, +0.142, False),
        ("modifier - regra",   "lateralidade", -0.018, -0.104, +0.064, False),
        ("generic - regra",    "acuidade",    -0.009, -0.095, +0.079, False),
        ("generic - regra",    "lateralidade", -0.063, -0.132, +0.004, False),
    ]
    fig, ax = plt.subplots(figsize=(SBC_TEXTWIDTH_IN, 3.0))
    ax.axvline(0.0, color=INK, linewidth=1.0, zorder=2)
    ys = list(range(len(rows)))[::-1]
    for y, (cmp_, axis, d, lo, hi, sig) in zip(ys, rows):
        ax.plot([lo, hi], [y, y], color=INK_2, linewidth=1.6,
                solid_capstyle="round", zorder=3)
        # Significância por FORMA (cheio/vazado), não por matiz.
        ax.scatter(d, y, s=58, zorder=4,
                   color=SERIES_1 if sig else SURFACE,
                   edgecolor=SERIES_1, linewidth=1.6)
        if sig:
            ax.annotate("significativo", (hi, y), textcoords="offset points",
                        xytext=(7, 0), va="center", fontsize=7,
                        color=INK, fontweight="bold")
    ax.set_yticks(ys)
    ax.set_yticklabels([f"{c}  ·  {a}" for c, a, *_ in rows], fontsize=8)
    ax.set_xlabel("Δ AUROC (diferença pareada, IC 95 % bootstrap)")
    ax.set_xlim(-0.17, 0.21)
    ax.grid(axis="x", color=GRID, linewidth=0.6, zorder=0)
    ax.set_title("Só o prompt move o juiz; o modelo não se distingue da regra",
                 color=INK, loc="left", pad=8)
    # Marcador cheio = IC exclui zero. Legenda textual, não dependente de cor.
    ax.scatter([], [], s=58, color=SERIES_1, edgecolor=SERIES_1,
               label="IC exclui zero")
    ax.scatter([], [], s=58, color=SURFACE, edgecolor=SERIES_1,
               label="IC cruza zero")
    ax.legend(loc="lower right")
    savefig(fig, "fig_paired_forest")


# --------------------------------------------------------------------------- #
# Fig. 4 — o que a potência fez com os intervalos
# --------------------------------------------------------------------------- #
def fig_power_retraction() -> None:
    """Antes e depois da ampliação da amostra, nos mesmos seis contrastes.

    Série única com duas condições, distinguidas por **forma e posição**, não por
    matiz: marcador cheio quando o intervalo exclui zero. Mostra de uma vez que
    um efeito significativo em n=54 desapareceu em n=196 e que, ao mesmo tempo,
    todos os intervalos encolheram --- o null deixou de ser ignorância.
    """
    rows = [  # (rótulo, n pequeno: d, lo, hi | n grande: d, lo, hi)
        ("medgemma − gemma3\nlateralidade", -0.083, -0.155, -0.016, -0.026, -0.060, +0.007),
        ("medgemma − gemma3\nacuidade",     +0.040, -0.005, +0.088, +0.005, -0.016, +0.027),
        ("gemma3 − regra\nlateralidade",    +0.065, -0.016, +0.148, -0.005, -0.053, +0.041),
        ("medgemma − regra\nlateralidade",  -0.017, -0.102, +0.067, -0.031, -0.077, +0.015),
        ("gemma3 − regra\nacuidade",        +0.013, -0.074, +0.096, +0.024, -0.023, +0.072),
        ("medgemma − regra\nacuidade",      +0.053, -0.036, +0.144, +0.030, -0.016, +0.077),
    ]
    fig, ax = plt.subplots(figsize=(SBC_TEXTWIDTH_IN, 4.2))
    ax.axvline(0.0, color=INK, linewidth=1.0, zorder=2)
    ax.grid(axis="x", color=GRID, linewidth=0.6, zorder=0)
    ys = np.arange(len(rows))[::-1].astype(float)
    off = 0.19
    for y, (lbl, d1, l1, h1, d2, l2, h2) in zip(ys, rows):
        for dy, (d, lo, hi), col in ((+off, (d1, l1, h1), INK_MUTED),
                                     (-off, (d2, l2, h2), SERIES_1)):
            sig = lo > 0 or hi < 0
            ax.plot([lo, hi], [y + dy, y + dy], color=col, linewidth=1.8,
                    solid_capstyle="round", zorder=3)
            ax.scatter(d, y + dy, s=52, zorder=4,
                       color=col if sig else SURFACE, edgecolor=col, linewidth=1.6)
    ax.set_yticks(ys)
    ax.set_yticklabels([r[0] for r in rows], fontsize=7.5)
    ax.set_xlabel("Δ AUROC (diferença pareada, IC 95 %)")
    ax.set_xlim(-0.20, 0.20)
    ax.set_title("O que a potência fez: um efeito some, todos os intervalos encolhem",
                 color=INK, loc="left", pad=8)
    ax.plot([], [], color=INK_MUTED, linewidth=1.8, label="n ≈ 55")
    ax.plot([], [], color=SERIES_1, linewidth=1.8, label="n ≈ 200")
    ax.scatter([], [], s=52, color=INK, edgecolor=INK, label="IC exclui zero")
    ax.scatter([], [], s=52, color=SURFACE, edgecolor=INK, label="IC cruza zero")
    # Legenda abaixo dos eixos: em "lower right" ela cobria a linha inferior.
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=4,
              fontsize=8, handletextpad=0.5, columnspacing=1.4)
    savefig(fig, "fig_power_retraction")


def main() -> None:
    C.ensure_dirs()
    style()
    fig_power_retraction()
    fig_auroc_heatmap()
    fig_cost_vs_detection()
    fig_paired_forest()
    print(f"\n[s10] figuras em {C.FIGURES_DIR.relative_to(C.PROJECT_ROOT)}/")


if __name__ == "__main__":
    main()
