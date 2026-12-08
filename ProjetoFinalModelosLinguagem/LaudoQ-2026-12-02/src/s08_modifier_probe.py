"""
s08_modifier_probe.py
=====================
**Estágio 8** — a inversão de modificador, isolada.

Responde de uma só passada a três perguntas que sobraram:

1. **Pares suficientes.** Em amostra aleatória, lateralidade rende n=13 e
   acuidade n=31, porque só 18,1% e 31,4% das notas são elegíveis. Aqui a
   amostragem é **proposital**: só entram notas cujos itens de diagnóstico já
   contêm o modificador que vamos inverter. Isso leva a elegibilidade a 100% e
   multiplica o n por ~5 com o mesmo orçamento de inferência.

2. **O prompt é a correção?** Dois prompts nas **mesmas** notas, pareados:
   ``generic`` (sustentação genérica, o que deu 0,531/0,580 com ancoragem
   verbatim de 100%) e ``modifier`` (confronta explicitamente lado e tempo).
   A barra a superar é **0,628**, do regex de `modifiers.py`.

3. **Especialização importa?** Dois modelos de 27B, mesma quantização e mesmo
   tamanho: `medgemma:27b-q8` (pós-treino médico) contra `gemma3:27b-q8` (o
   modelo-base do qual o MedGemma partiu). Só o pós-treino difere, de modo que
   a comparação isola especialização, sem confundir com escala nem com caminho
   de decodificação.

Uso:
    OLLAMA_URL=http://macoder:11434 python3 src/s08_modifier_probe.py \\
        --n-per-axis 60 --models medgemma:27b-q8 --prompts generic modifier
"""
from __future__ import annotations

import argparse
import time

import numpy as np
import pandas as pd

import config as C
import csvstream
import dxparse
import judge as J
import llm_client as LC
import modifiers as M
import s06_degrade as DEG
import sampling
import scorers as SC
import sections
from s07_benchmark import auroc, boot_ci, sens_at_spec


def build(n_per_axis: int, seed: int = C.SEED):
    """Amostra proposital: notas já portadoras do modificador a ser invertido."""
    idx = pd.read_parquet(C.NOTES_INDEX, columns=[
        "note_id", "subject_id", "service", "dx_text", "has_dx",
        "has_brief_hospital_course", "has_pertinent_results",
        "rec_offset", "rec_length", "text_len"])
    idx = idx[idx.has_dx & idx.has_brief_hospital_course & idx.has_pertinent_results]
    idx = sampling.exclude_pilot(idx)
    idx = sampling.one_per_subject(idx)
    idx["_u"] = sampling.u_series(idx.note_id)
    idx = idx.sort_values("_u")

    rng = np.random.default_rng(seed)
    out = {"FLIP_LATERALITY": [], "FLIP_ACUITY": []}
    for r in idx.itertuples():
        if all(len(v) >= n_per_axis for v in out.values()):
            break
        items = [it.item_text for it in dxparse.parse(r.dx_text)]
        if len(items) < 2:
            continue
        joined = "\n".join(items)
        has_lat = bool(M.laterality(joined))
        has_acu = bool(M.acuity(joined))
        if not (has_lat or has_acu):
            continue
        axis = ("FLIP_LATERALITY" if has_lat and len(out["FLIP_LATERALITY"]) < n_per_axis
                else "FLIP_ACUITY" if has_acu and len(out["FLIP_ACUITY"]) < n_per_axis
                else None)
        if axis is None:
            continue
        text = csvstream.read_record_at(C.RAW_CSV, r.rec_offset, r.rec_length)[7]
        res = DEG.OPERATORS[axis]["fn"](items, "light", rng)
        if res is None:
            continue
        flipped, n_changed, _ = res
        if flipped == items:
            continue
        ev = ((sections.get_section(text, "Brief Hospital Course") or "") + "\n" +
              (sections.get_section(text, "Pertinent Results") or "")).strip()
        out[axis].append({
            "note_id": r.note_id, "axis": axis, "service": r.service,
            "items_clean": items, "items_flipped": flipped,
            "packet": J.evidence_packet(text), "evidence": ev,
        })
    return out


def main(n_per_axis: int = 60, models: list[str] | None = None,
         prompts: list[str] | None = None, seed: int = C.SEED) -> None:
    C.ensure_dirs()
    models = models or ["medgemma:27b-q8"]
    prompts = prompts or ["generic", "modifier"]
    t0 = time.time()

    sets = build(n_per_axis, seed)
    for ax, rows in sets.items():
        print(f"[s08] {ax}: {len(rows)} notas elegíveis por construção")
    recs = [r for rows in sets.values() for r in rows]
    n_calls = len(recs) * 2 * len(models) * len(prompts)
    print(f"[s08] {n_calls} chamadas  (~{n_calls*25/3600:.1f} h a 25 s)")

    # Referência livre de modelo, para a mesma amostra.
    mod = SC.ModifierConcordanceScorer()
    print("\n[s08] referência determinística nesta amostra:")
    for ax, rows in sets.items():
        if not rows:
            continue
        pos = np.array([mod.score(r["items_clean"], r["evidence"]) for r in rows])
        neg = np.array([mod.score(r["items_flipped"], r["evidence"]) for r in rows])
        lo, hi = boot_ci(pos, neg)
        print(f"  {ax:18s} n={len(rows):3d}  modificadores AUROC {auroc(pos,neg):.3f} "
              f"[{lo:.2f},{hi:.2f}]  sens@.90 {sens_at_spec(pos,neg):.2f}")

    results = []
    for model in models:
        for variant in prompts:
            print(f"\n[s08] === {model} / prompt={variant} ===", flush=True)
            # Aquece antes do lote: a carga do modelo acontece uma vez, fora do
            # limite de tempo de qualquer chamada individual.
            LC.warm(model)
            ts = time.time()
            scored = {ax: {"pos": [], "neg": []} for ax in sets}
            fails = 0
            n = 0
            for r in recs:
                a = J.judge_note(model, r["packet"], r["items_clean"],
                                 prompt_variant=variant)
                b = J.judge_note(model, r["packet"], r["items_flipped"],
                                 prompt_variant=variant)
                n += 2
                if a["parse_failed"] or b["parse_failed"]:
                    fails += 1
                else:
                    scored[r["axis"]]["pos"].append(a["score"])
                    scored[r["axis"]]["neg"].append(b["score"])
                if n % 40 == 0:
                    el = time.time() - ts
                    print(f"  {n}/{len(recs)*2}  {el/n:.1f}s/chamada  "
                          f"eta {(len(recs)*2-n)*el/n/60:.0f} min", flush=True)
            for ax, d in scored.items():
                if len(d["pos"]) < 10:
                    continue
                pos, neg = np.array(d["pos"]), np.array(d["neg"])
                lo, hi = boot_ci(pos, neg)
                results.append({
                    "model": model, "prompt": variant, "axis": ax,
                    "n": len(pos), "auroc": auroc(pos, neg), "ci_lo": lo, "ci_hi": hi,
                    "sens90": sens_at_spec(pos, neg),
                    "pair_fail_rate": fails / max(len(recs), 1),
                    "secs": time.time() - ts,
                })
            print(f"[s08] {time.time()-ts:.0f}s  pares descartados {fails}/{len(recs)}")

    R = pd.DataFrame(results)
    R.to_csv(C.TABLES_DIR / "tab_modifier_probe.csv", index=False)
    print("\n" + "=" * 94)
    print("INVERSÃO DE MODIFICADOR — juiz por prompt e por modelo (barra do regex: 0,628 / 0,599)")
    print("=" * 94)
    print(f"{'modelo':18s} {'prompt':9s} {'eixo':18s} {'n':>4s} {'AUROC':>7s} {'IC95':>14s} {'sens@.90':>9s}")
    print("-" * 94)
    for _, r in R.sort_values(["axis", "model", "prompt"]).iterrows():
        beats = "  <<< supera o regex" if r.auroc > 0.628 else ""
        excl = "" if r.ci_lo > 0.50 else "  (IC inclui o azar)"
        print(f"{r.model:18s} {r.prompt:9s} {r.axis:18s} {int(r.n):4d} {r.auroc:7.3f} "
              f"{('['+format(r.ci_lo,'.2f')+','+format(r.ci_hi,'.2f')+']'):>14s} "
              f"{r.sens90:9.2f}{beats}{excl}")
    print("-" * 94)
    print(f"\n[s08] tables/tab_modifier_probe.csv  ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-per-axis", type=int, default=60)
    ap.add_argument("--models", nargs="*", default=["medgemma:27b-q8"])
    ap.add_argument("--prompts", nargs="*", default=["generic", "modifier"])
    main(**{k.replace("-", "_"): v for k, v in vars(ap.parse_args()).items()})
