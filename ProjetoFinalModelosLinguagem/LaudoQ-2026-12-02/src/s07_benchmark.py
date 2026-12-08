"""
s07_benchmark.py
================
**Estágio 7** — o experimento principal: para cada classe de defeito e cada
família de verificadores, qual o AUROC de distinguir a nota original da nota
degradada?

Lê ``notes_index.parquet``, lê as notas amostradas por offset de bytes, gera as
variantes rotuladas (estágio 6) e emite ``tables/tab_auroc.*``.

AUROC 0,50 significa que a família é **cega** àquele defeito. Esse é o resultado
que o artigo persegue: um estudo que valide só com trocas grosseiras (seção
inteira) concluiria que o método funciona.

Uso:
    python src/s07_benchmark.py --n 400 [--embedding]
"""
from __future__ import annotations

import argparse
import collections
import dataclasses
import time

import numpy as np
import pandas as pd

import config as C
import csvstream
import dxparse
import labs as LB
import judge as JUDGE
import s06_degrade as DEG
import sampling
import scorers as SC
import sections


def auroc(pos: np.ndarray, neg: np.ndarray) -> float:
    """AUROC por estatística de Mann-Whitney (ranks, trata empates)."""
    pos, neg = np.asarray(pos, float), np.asarray(neg, float)
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    allv = np.concatenate([pos, neg])
    order = np.argsort(allv, kind="mergesort")
    ranks = np.empty(len(allv), float)
    ranks[order] = np.arange(1, len(allv) + 1)
    # média dos ranks em empates
    s = pd.Series(allv)
    ranks = s.rank(method="average").to_numpy()
    r_pos = ranks[:len(pos)].sum()
    return float((r_pos - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def boot_ci(pos: np.ndarray, neg: np.ndarray, *, n: int = 2000,
            seed: int = C.SEED) -> tuple[float, float]:
    """IC 95% bootstrap **pareado por nota** — as variantes de uma mesma nota não
    são independentes, então reamostramos notas, não variantes."""
    rng = np.random.default_rng(seed)
    pos, neg = np.asarray(pos, float), np.asarray(neg, float)
    k = min(len(pos), len(neg))
    if k < 5:
        return float("nan"), float("nan")
    vals = []
    for _ in range(n):
        idx = rng.integers(0, k, size=k)
        vals.append(auroc(pos[idx], neg[idx]))
    lo, hi = np.nanpercentile(vals, [2.5, 97.5])
    return float(lo), float(hi)


def sens_at_spec(pos, neg, spec: float = 0.90) -> float:
    """Sensibilidade no ponto de operação de especificidade fixa.

    Para um instrumento de triagem o ponto de operação importa mais que a área.
    """
    pos, neg = np.asarray(pos, float), np.asarray(neg, float)
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    thr = np.quantile(pos, 1 - spec)     # 90% dos originais acima do limiar
    return float((neg < thr).mean())


def build_corpus(n: int, *, require_labs: bool = True, seed: int = C.SEED):
    """Amostra notas utilizáveis e devolve ``(registros, pool_de_doadores)``."""
    idx = pd.read_parquet(C.NOTES_INDEX, columns=[
        "note_id", "subject_id", "service", "text_len", "has_dx",
        "has_brief_hospital_course", "has_pertinent_results",
        "rec_offset", "rec_length", "recovery_region"])
    idx = idx[idx.has_dx & idx.has_brief_hospital_course & idx.has_pertinent_results]
    idx = sampling.exclude_pilot(idx)          # piloto congelado fora
    idx = sampling.one_per_subject(idx)        # remove agrupamento por paciente
    want = max(n * 3, n + 500)
    idx["_u"] = sampling.u_series(idx.note_id)
    cand = idx.nsmallest(want, "_u")

    recs, donors = [], collections.defaultdict(list)
    for r in cand.itertuples():
        row = csvstream.read_record_at(C.RAW_CSV, r.rec_offset, r.rec_length)
        text = row[7]
        dx = sections.dx_section(text)
        if not dx:
            continue
        items = [it.item_text for it in dxparse.parse(dx[0])]
        if len(items) < 2:
            continue
        bhc = sections.get_section(text, "Brief Hospital Course") or ""
        pr = sections.get_section(text, "Pertinent Results") or ""
        evidence = (bhc + "\n" + pr).strip()
        if len(evidence) < 400:
            continue
        L = LB.extract(pr)
        if require_labs and not L:
            continue
        for it in items:
            donors[r.service].append(it)
        recs.append({"note_id": r.note_id, "service": r.service, "items": items,
                     "evidence": evidence, "packet": JUDGE.evidence_packet(text),
                     "labs": L, "region": r.recovery_region})
        if len(recs) >= n:
            break
    return recs, donors


def main(n: int = 400, embedding: bool = False, seed: int = C.SEED,
         judge_models: list[str] | None = None, judge_notes: int = 100,
         judge_ops: str = "FLIP_LATERALITY,FLIP_ACUITY,DX_SWAP_UNRELATED,DX_CONTRADICT_LABS",
         ) -> None:
    C.ensure_dirs()
    t0 = time.time()
    print(f"[s07] amostrando {n} notas utilizáveis…")
    recs, donors = build_corpus(n, seed=seed)
    print(f"[s07] {len(recs)} notas  ({time.time()-t0:.1f}s)")

    rng = np.random.default_rng(seed)

    # Gerar variantes rotuladas.
    rows = []
    for rec in recs:
        present = {dxparse.normalize(t) for t in rec["items"]}
        vs = DEG.make_variants(
            rec["note_id"], rec["items"], rng,
            donor_pool=donors.get(rec["service"], []),
            note_labs=rec["labs"], present=present)
        for v in vs:
            rows.append({**dataclasses.asdict(v), "evidence": rec["evidence"],
                         "packet": rec["packet"], "service": rec["service"],
                         "region": rec["region"]})
    V = pd.DataFrame(rows)
    print(f"[s07] {len(V)} variantes  ({V.operator.nunique()} operadores)")
    print(V.groupby("operator", observed=True).size().sort_values(ascending=False).to_string())

    # Famílias de verificadores.
    specs: list[SC.ScorerSpec] = [
        SC.ScorerSpec("determ", SC.DeterministicScorer()),
        SC.ScorerSpec("lab", SC.LabConcordanceScorer()),
    ]
    specs.append(SC.ScorerSpec("mod", SC.ModifierConcordanceScorer()))
    if C.ICD_GROUND.exists():
        specs.append(SC.ScorerSpec("icd", SC.IcdSpecificityScorer()))
    else:
        print("[s07] sem icd_ground.parquet — rode s04 para incluir a família ICD")
    lex = SC.LexicalOverlapScorer().fit(
        ["\n".join(r["items"]) for r in recs] + [r["evidence"] for r in recs])
    specs.append(SC.ScorerSpec("lexical", lex))
    if embedding:
        print("[s07] carregando embedder…")
        specs.append(SC.ScorerSpec("embed", SC.EmbeddingScorer()))

    # Pontuar as famílias baratas sobre TODAS as variantes.
    for sp in specs:
        ts = time.time()
        V[sp.key] = [sp.scorer.score(list(it), ev)
                     for it, ev in zip(V["items"], V["evidence"])]
        print(f"[s07] {sp.name:28s} {time.time()-ts:6.1f}s")

    # O juiz é caro: ~15 s por chamada. Restringir a um subconjunto de notas e
    # aos operadores em que ele é de fato necessário — inversões e substituições,
    # às quais toda família livre de modelo é cega.
    judge_specs: list[SC.ScorerSpec] = []
    if judge_models:
        ops = [o.strip() for o in judge_ops.split(",") if o.strip()]
        keep_ids = set(V[V.operator == "NONE"].note_id.drop_duplicates().head(judge_notes))
        mask = V.note_id.isin(keep_ids) & (
            (V.operator == "NONE") | (V.operator.isin(ops) & (V.severity != "heavy")))
        sub = V[mask]
        print(f"\n[s07] juiz: {len(sub)} variantes "
              f"({len(keep_ids)} notas x {sub.operator.nunique()} operadores) "
              f"x {len(judge_models)} modelo(s)")
        print(f"[s07] estimativa: {len(sub)*len(judge_models)*15/3600:.1f} h a 15 s/chamada")
        for model in judge_models:
            sc = SC.JudgeScorer(model)
            sp = SC.ScorerSpec(f"judge_{model.split(':')[0]}", sc)
            ts = time.time()
            vals = {}
            for i, (nid, it, pk) in enumerate(
                    zip(sub.variant_id, sub["items"], sub["packet"]), 1):
                vals[nid] = sc.score(list(it), pk)
                if i % 25 == 0:
                    el = time.time() - ts
                    print(f"  {model} {i}/{len(sub)}  {el/i:.1f}s/chamada  "
                          f"eta {(len(sub)-i)*el/i/60:.0f} min", flush=True)
            V[sp.key] = V.variant_id.map(vals)
            rep = sc.report()
            print(f"[s07] {sp.name:28s} {time.time()-ts:6.0f}s  "
                  f"falha de parsing {rep['parse_failure_rate']:.1%}  "
                  f"ancoragem média "
                  f"{'n/a' if rep['mean_grounding'] is None else format(rep['mean_grounding'],'.0%')}")
            judge_specs.append(sp)
        specs += judge_specs

    # AUROC por (operador, família).
    clean = V[V.operator == "NONE"].set_index("note_id")
    out = []
    for op, grp in V[V.operator != "NONE"].groupby("operator", observed=True):
        for sev, g in grp.groupby("severity", observed=True):
            common = g.note_id[g.note_id.isin(clean.index)]
            if len(common) < 20:
                continue
            row = {"operator": op, "axis": g.axis.iloc[0], "severity": sev,
                   "n": len(common)}
            for sp in specs:
                pos = clean.loc[common, sp.key].to_numpy(dtype=float)
                neg = g.set_index("note_id").loc[common, sp.key].to_numpy(dtype=float)
                # O juiz pontua só um subconjunto das variantes, de modo que a
                # maioria das linhas é NaN. Sem descartar os pares incompletos
                # o AUROC sai `nan` para toda a coluna — e duas horas de
                # inferência parecem perdidas quando não estão.
                ok = ~(np.isnan(pos) | np.isnan(neg))
                pos, neg = pos[ok], neg[ok]
                row[f"{sp.key}_n"] = int(ok.sum())
                if ok.sum() < 10:
                    row[f"{sp.key}_auroc"] = float("nan")
                    row[f"{sp.key}_ci"] = "-"
                    row[f"{sp.key}_sens90"] = float("nan")
                    continue
                lo, hi = boot_ci(pos, neg)
                row[f"{sp.key}_auroc"] = auroc(pos, neg)
                row[f"{sp.key}_ci"] = f"[{lo:.2f},{hi:.2f}]"
                row[f"{sp.key}_sens90"] = sens_at_spec(pos, neg)
            out.append(row)

    R = pd.DataFrame(out).sort_values(["axis", "operator", "severity"])
    R.to_csv(C.TABLES_DIR / "tab_auroc_raw.csv", index=False)
    V.drop(columns=["evidence", "packet"]).to_parquet(C.DEGRADED, index=False)

    # Relatório legível.
    keys = [sp.key for sp in specs]
    names = {sp.key: sp.name for sp in specs}
    print("\n" + "=" * 96)
    print("AUROC — 'original > degradado'.  0,50 = a família é CEGA ao defeito")
    print("=" * 96)
    hdr = f"{'operador':22s} {'sev':6s} {'n':>5s}  " + "  ".join(f"{names[k][:16]:>16s}" for k in keys)
    print(hdr); print("-" * len(hdr))
    for _, r in R.iterrows():
        cells = "  ".join(f"{r[f'{k}_auroc']:16.3f}" for k in keys)
        print(f"{r.operator:22s} {r.severity:6s} {r.n:5d}  {cells}")
    print("-" * len(hdr))
    nc = R[R.axis == "CONTROLE_NEGATIVO"]
    if len(nc):
        print("\nCONTROLES NEGATIVOS (o escore NÃO deve se mover; esperado ~0,50):")
        for _, r in nc.iterrows():
            cells = "  ".join(f"{names[k][:16]}={r[f'{k}_auroc']:.3f}" for k in keys)
            print(f"  {r.operator:20s} {cells}")
    print(f"\n[s07] tables/tab_auroc_raw.csv  +  {C.DEGRADED.name}   ({time.time()-t0:.1f}s)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--embedding", action="store_true")
    ap.add_argument("--judge", dest="judge_models", nargs="*", default=None,
                    help="tags de modelo Ollama, ex. medgemma:27b-q8")
    ap.add_argument("--judge-notes", type=int, default=100)
    ap.add_argument("--judge-ops", type=str,
                    default="FLIP_LATERALITY,FLIP_ACUITY,DX_SWAP_UNRELATED,DX_CONTRADICT_LABS")
    main(**vars(ap.parse_args()))
