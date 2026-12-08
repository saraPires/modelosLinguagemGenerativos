"""
scorers.py
==========
As **famílias de verificadores** comparadas no benchmark — as colunas da tabela
principal do artigo. Cada uma recebe (lista de itens de diagnóstico, evidência
da nota) e devolve um escore em que *mais alto = melhor qualidade*, para que o
AUROC de "original > degradado" seja comparável entre famílias.

A tese do trabalho é que estas famílias **não** são intercambiáveis: medem
coisas diferentes e falham em classes de defeito diferentes. Resultado
preliminar que motiva o desenho: a similaridade de cosseno detecta a troca da
seção inteira com AUROC 0,94 mas é **cega** à inversão de lateralidade (0,503)
e de acuidade (0,502) — defeitos que afetam 18,1% e 31,4% das notas.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

import features as FEAT


def _join(items: list[str]) -> str:
    return "\n".join(items)


# --------------------------------------------------------------------------- #
# Família 1 — determinística / léxica (camada L0)                             #
# --------------------------------------------------------------------------- #
class DeterministicScorer:
    """Features de superfície: especificidade, linguagem, pureza de tipo.

    Não olha a evidência — por construção, é cega a nexo causal. Isso é o ponto:
    estabelece o que se consegue sem modelo algum, e o juiz LLM tem de superar
    este piso para justificar seu custo.
    """

    name = "determinístico"
    needs_evidence = False

    def score(self, items: list[str], evidence: str = "") -> float:
        s = FEAT.score_note(items)
        if not items:
            return 0.0
        return (0.25 * s["d1_completude"] + 0.45 * s["d2_especificidade"]
                + 0.30 * s["d4_linguagem"])


# --------------------------------------------------------------------------- #
# Família 2 — sobreposição léxica com a evidência (TF-IDF)                     #
# --------------------------------------------------------------------------- #
class LexicalOverlapScorer:
    """Cosseno TF-IDF entre a lista de diagnósticos e a evidência da nota.

    O vocabulário é ajustado **uma vez** sobre o corpus de referência passado em
    :meth:`fit`, para que os escores sejam comparáveis entre variantes (ajustar
    por variante vazaria a perturbação para dentro do vocabulário).
    """

    name = "léxico (TF-IDF)"
    needs_evidence = True

    def __init__(self) -> None:
        self.vec = None

    def fit(self, corpus: list[str]) -> "LexicalOverlapScorer":
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.vec = TfidfVectorizer(stop_words="english", max_features=60_000,
                                   sublinear_tf=True)
        self.vec.fit(corpus)
        return self

    def score(self, items: list[str], evidence: str = "") -> float:
        if not items or not evidence.strip() or self.vec is None:
            return 0.0
        X = self.vec.transform([_join(items), evidence])
        a, b = X[0].toarray()[0], X[1].toarray()[0]
        na, nb = np.linalg.norm(a), np.linalg.norm(b)
        if na == 0 or nb == 0:
            return 0.0
        return float(a @ b / (na * nb)) * 100.0


# --------------------------------------------------------------------------- #
# Família 3 — concordância laboratorial (determinística, com evidência)        #
# --------------------------------------------------------------------------- #
class LabConcordanceScorer:
    """Penaliza diagnósticos que os laboratórios citados pela nota refutam.

    Família livre de modelo que, ao contrário do cosseno, **enxerga** a
    contradição — porque compara contra valores estruturados, não contra a
    distribuição de palavras. É o contraponto honesto ao juiz LLM: se esta
    família resolve o eixo de nexo causal sozinha, o LLM precisa de outra
    justificativa.
    """

    name = "concordância lab."
    needs_evidence = True

    def __init__(self) -> None:
        import labs as LB
        self.LB = LB

    def score(self, items: list[str], evidence: str = "") -> float:
        if not items:
            return 0.0
        L = self.LB.extract(evidence)
        if not L:
            return 100.0          # sem laboratórios: nada a refutar
        norm = {re.sub(r"\s+", " ", t.strip().lower()) for t in items}
        hits = 0
        for dx, rule in self.LB.REFUTATION_RULES.items():
            d = dx.lower()
            if not any(d in nt or nt in d for nt in norm):
                continue
            try:
                if rule(L):
                    hits += 1     # listado E refutado pelos próprios laboratórios
            except Exception:
                pass
        return max(0.0, 100.0 - 100.0 * hits / max(len(items), 1) * 2.0)


# --------------------------------------------------------------------------- #
# Família 4 — embeddings densos                                                #
# --------------------------------------------------------------------------- #
class EmbeddingScorer:
    """Similaridade de cosseno em espaço denso entre diagnósticos e evidência.

    Usa ``transformers`` + mean-pool + normalização L2 — exatamente o que
    ``sentence-transformers`` faz para estes checkpoints, sem a dependência
    extra (que conflita com ``transformers`` 5.x nesta máquina).
    """

    needs_evidence = True

    def __init__(self, model_id: str = "sentence-transformers/all-MiniLM-L6-v2",
                 device: str | None = None, max_len: int = 256) -> None:
        import torch
        from transformers import AutoModel, AutoTokenizer
        self.torch = torch
        if device is None:
            device = ("mps" if torch.backends.mps.is_available()
                      else "cuda" if torch.cuda.is_available() else "cpu")
        self.device = device
        self.max_len = max_len
        self.tok = AutoTokenizer.from_pretrained(model_id)
        self.mod = AutoModel.from_pretrained(model_id).to(device).eval()
        self.name = f"embedding ({model_id.split('/')[-1]})"
        self._cache: dict[str, np.ndarray] = {}

    def embed(self, texts: list[str]) -> np.ndarray:
        torch = self.torch
        out = []
        todo = [t for t in texts if t not in self._cache]
        for i in range(0, len(todo), 32):
            batch = todo[i:i + 32]
            enc = self.tok(batch, padding=True, truncation=True,
                           max_length=self.max_len, return_tensors="pt").to(self.device)
            with torch.no_grad():
                h = self.mod(**enc).last_hidden_state
            m = enc["attention_mask"].unsqueeze(-1).float()
            v = (h * m).sum(1) / m.sum(1).clamp(min=1e-9)
            v = torch.nn.functional.normalize(v, dim=-1).cpu().numpy()
            for t, vec in zip(batch, v):
                self._cache[t] = vec
        for t in texts:
            out.append(self._cache[t])
        return np.vstack(out)

    def score(self, items: list[str], evidence: str = "") -> float:
        if not items or not evidence.strip():
            return 0.0
        v = self.embed([_join(items), evidence[:4000]])
        return float(v[0] @ v[1]) * 100.0


@dataclass
class ScorerSpec:
    key: str
    scorer: object

    @property
    def name(self) -> str:
        return self.scorer.name


# --------------------------------------------------------------------------- #
# Família 5 — especificidade ancorada no ICD-10-CM                             #
# --------------------------------------------------------------------------- #
class IcdSpecificityScorer:
    """Especificidade pela **profundidade hierárquica** do código casado.

    Existe porque a família determinística é cega à generalização semântica:
    `DX_VAGUIFY` (`NSTEMI` -> `Myocardial infarction`) deu AUROC 0,502 com
    features lexicais, já que a contagem de tokens quase não muda. A
    profundidade do ICD-10-CM capta isso — 3 caracteres é categoria, 7 é
    especificidade máxima.

    Usada **ordinalmente**, nunca como atribuição de código: a recuperação por
    embedding geral comete erros clinicamente perigosos (`fall complicated by
    laceration` -> *laceration of fallopian tube*), de modo que afirmar acurácia
    de codificação seria indefensável.
    """

    needs_evidence = False

    def __init__(self, ground=None, agg: str = "mean") -> None:
        self.agg = agg
        self.name = f"especificidade ICD ({agg})"
        import pandas as pd
        import config as C
        if ground is None:
            ground = pd.read_parquet(C.ICD_GROUND) if C.ICD_GROUND.exists() else None
        if ground is None:
            self.tbl = {}
            self.tau = 0.5
        else:
            self.tau = float(ground["tau"].iloc[0]) if "tau" in ground else 0.5
            self.tbl = {
                r.item_norm: (r.top1_specificity, r.top1_cosine,
                              bool(r.top1_billable), bool(r.top1_unspecified),
                              bool(r.is_symptom_chapter), bool(r.is_status_chapter))
                for r in ground.itertuples()
            }

    def score(self, items: list[str], evidence: str = "") -> float:
        import dxparse
        if not items or not self.tbl:
            return 0.0
        vals = []
        for t in items:
            hit = self.tbl.get(dxparse.normalize(t))
            if hit is None:
                vals.append(25.0)                 # não ancorado
                continue
            depth, cos, billable, unspec, sym, status = hit
            if cos < self.tau:
                vals.append(25.0)                 # abaixo do limiar de codificabilidade
                continue
            s = (depth - 3) / 4 * 60 + 20         # profundidade 3..7 -> 20..80
            if billable:
                s += 20
            if unspec:
                s -= 25
            if sym or status:
                s -= 20                           # sintoma/fator, não diagnóstico
            vals.append(max(0.0, min(100.0, s)))
        # A média dilui um único item ruim entre os demais, e pior: pode ser
        # *enganada* por injeção. Medido em n=400, `DX_CONTRADICT_LABS` dá AUROC
        # 0,294 com a média — abaixo do azar — porque um diagnóstico injetado
        # como "Hyperkalemia" ancora num código específico e faturável (E87.5) e
        # **eleva** a especificidade média, mesmo sendo refutado pelos exames.
        # O mínimo (elo mais fraco) é a agregação clinicamente relevante: um
        # único item não codificável já bloqueia a codificação da internação.
        if self.agg == "min":
            return min(vals)
        if self.agg == "worst2":
            return sum(sorted(vals)[:2]) / min(2, len(vals))
        return sum(vals) / len(vals)


# --------------------------------------------------------------------------- #
# Família 6 — juiz LLM local                                                   #
# --------------------------------------------------------------------------- #
class JudgeScorer:
    """Juiz LLM sobre o pacote de evidência compacto.

    A única família capaz, em princípio, de ver as inversões de lateralidade e
    de acuidade — às quais todas as famílias livres de modelo são cegas
    (AUROC 0,503 e 0,502). É também a mais lenta: ~15 s por chamada no
    `medgemma:27b-q8` e ~25 s no `openbiollm:70b-q4km`.

    Atenção: o escore devolvido é a **média de sustentação** do juiz, de modo
    que mais alto = melhor, igual às demais famílias. Chamadas que falham no
    parsing devolvem ``nan`` e são excluídas, com a taxa reportada à parte —
    ela própria um resultado, sobretudo nos modelos MLX, que não têm gramática.
    """

    needs_evidence = True

    def __init__(self, model: str, packets: dict[str, str] | None = None,
                 use_cache: bool = True) -> None:
        import judge as J
        self.J = J
        self.model = model
        self.packets = packets or {}
        self.use_cache = use_cache
        self.name = f"juiz {model.split(':')[0]}"
        self.n_calls = 0
        self.n_failed = 0
        self.grounded: list[float] = []

    def score(self, items: list[str], evidence: str = "") -> float:
        if not items:
            return 0.0
        # `evidence` carrega o pacote já montado pelo chamador.
        res = self.J.judge_note(self.model, evidence, list(items),
                                use_cache=self.use_cache)
        self.n_calls += 1
        if res["parse_failed"]:
            self.n_failed += 1
            return float("nan")
        if res.get("grounded") is not None:
            self.grounded.append(res["grounded"])
        return float(res["score"])

    def report(self) -> dict:
        return {
            "model": self.model,
            "calls": self.n_calls,
            "parse_failure_rate": self.n_failed / max(self.n_calls, 1),
            "mean_grounding": (sum(self.grounded) / len(self.grounded))
            if self.grounded else None,
        }


# --------------------------------------------------------------------------- #
# Família 7 — confronto determinístico de modificadores                       #
# --------------------------------------------------------------------------- #
class ModifierConcordanceScorer:
    """Confronta lateralidade e acuidade do diagnóstico contra a evidência.

    Existe por causa do resultado do juiz: com ancoragem verbatim de 100%, o
    `medgemma:27b-q8` ficou em 0,531 (acuidade) e 0,580 (lateralidade), com IC
    tocando o azar. A evidência estava em mão e não foi confrontada. Esta
    família faz exatamente o confronto que faltou, sem modelo.
    """

    name = "modificadores"
    needs_evidence = True

    def __init__(self) -> None:
        import modifiers as M
        self.M = M

    def score(self, items: list[str], evidence: str = "") -> float:
        return self.M.score_note(list(items), evidence)
