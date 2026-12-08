"""
s11_pt_transfer.py
==================
**Estágio 11** — sonda de transferência para o português.

O corpus é inglês dos EUA; o artigo, o enunciado e o contexto clínico de destino
são brasileiros. A questão não é retórica: o verificador determinístico de
modificadores (§5.5) é construído sobre expressões regulares **em inglês**, de
modo que sua transferência é literalmente mensurável.

Três condições sobre as **mesmas** notas:

1. ``en`` --- original em inglês, léxico inglês. A linha de base.
2. ``pt_en_lex`` --- texto traduzido, léxico **inglês**. Mede o que se perde ao
   aplicar o instrumento a outra língua sem portá-lo.
3. ``pt_pt_lex`` --- texto traduzido, léxico **português**. Mede o que se
   recupera portando-o, e portanto o custo real da transferência.

A comparação é pareada: a diferença entre (1) e (3) isola o que a tradução
destrói, já que o léxico deixa de ser a variável.

Tradutor: ``Helsinki-NLP/opus-mt-en-ROMANCE`` (Apache-2.0, token ``>>pt<<``).
Escolhido sobre o NLLB-200, que é CC-BY-NC e conflitaria com a exigência de
recursos abertos, e sobre alternativas CC-BY por ser a licença menos ambígua.

Uso:
    python3 src/s11_pt_transfer.py --n-per-axis 100
"""
from __future__ import annotations

import argparse
import time

import numpy as np
import pandas as pd

import config as C
import modifiers as M
from s07_benchmark import auroc, boot_ci, sens_at_spec
from s08_modifier_probe import build

MT_MODEL = "Helsinki-NLP/opus-mt-en-ROMANCE"


class Translator:
    def __init__(self, model_id: str = MT_MODEL, device: str | None = None):
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
        self.torch = torch
        self.device = device or ("mps" if torch.backends.mps.is_available()
                                 else "cuda" if torch.cuda.is_available() else "cpu")
        self.tok = AutoTokenizer.from_pretrained(model_id)
        self.mod = AutoModelForSeq2SeqLM.from_pretrained(model_id).to(self.device).eval()
        self.cache: dict[str, str] = {}

    def __call__(self, texts: list[str], batch: int = 16, max_len: int = 384) -> list[str]:
        todo = [t for t in dict.fromkeys(texts) if t and t not in self.cache]
        for i in range(0, len(todo), batch):
            chunk = [">>pt<< " + t for t in todo[i:i + batch]]
            enc = self.tok(chunk, return_tensors="pt", padding=True,
                           truncation=True, max_length=max_len).to(self.device)
            with self.torch.no_grad():
                out = self.mod.generate(**enc, max_new_tokens=max_len,
                                        num_beams=1)
            for src, hyp in zip(todo[i:i + batch],
                                self.tok.batch_decode(out, skip_special_tokens=True)):
                self.cache[src] = hyp
        return [self.cache.get(t, t) for t in texts]


def main(n_per_axis: int = 100, seed: int = C.SEED) -> None:
    C.ensure_dirs()
    t0 = time.time()
    sets = build(n_per_axis, seed)
    recs = [r for rows in sets.values() for r in rows]
    print(f"[s11] {len(recs)} notas ({', '.join(f'{k}={len(v)}' for k,v in sets.items())})")

    tr = Translator()
    print(f"[s11] tradutor {MT_MODEL.split('/')[-1]} em {tr.device}")

    # Traduz itens e evidência. A evidência é truncada: o que importa para o
    # confronto de modificadores é a menção ao lado e ao tempo, não a nota toda.
    ts = time.time()
    for r in recs:
        r["items_clean_pt"] = tr(r["items_clean"])
        r["items_flipped_pt"] = tr(r["items_flipped"])
        r["evidence_pt"] = " ".join(tr([s for s in r["evidence"][:1500].split(". ") if s]))
    print(f"[s11] tradução de {len(tr.cache)} textos únicos em {time.time()-ts:.0f}s")

    print("\n  exemplos de tradução:")
    for r in recs[:3]:
        for a, b in list(zip(r["items_clean"], r["items_clean_pt"]))[:1]:
            print(f"    {a[:46]!r}\n      -> {b[:46]!r}")

    rows = []
    for ax, items in sets.items():
        ids = {r["note_id"] for r in items}
        sub = [r for r in recs if r["note_id"] in ids]
        conds = [
            ("en",        lambda r: (r["items_clean"],    r["items_flipped"],    r["evidence"],    "en")),
            ("pt_en_lex", lambda r: (r["items_clean_pt"], r["items_flipped_pt"], r["evidence_pt"], "en")),
            ("pt_pt_lex", lambda r: (r["items_clean_pt"], r["items_flipped_pt"], r["evidence_pt"], "pt")),
        ]
        for name, pick in conds:
            pos, neg = [], []
            for r in sub:
                ic, ifl, ev, lang = pick(r)
                pos.append(M.score_note(ic, ev, lang))
                neg.append(M.score_note(ifl, ev, lang))
            pos, neg = np.array(pos), np.array(neg)
            lo, hi = boot_ci(pos, neg)
            # fração de notas em que algo é confrontável: separa "sem sinal" de
            # "sinal errado", que o AUROC sozinho confunde
            checkable = np.mean([
                any(M.check_item(i, pick(r)[2], pick(r)[3])[k] != "absent"
                    for i in pick(r)[0] for k in ("lat_state", "acu_state"))
                for r in sub])
            rows.append({"axis": ax, "cond": name, "n": len(sub),
                         "auroc": auroc(pos, neg), "ci_lo": lo, "ci_hi": hi,
                         "sens90": sens_at_spec(pos, neg), "checkable": checkable})

    R = pd.DataFrame(rows)
    # Nome de ORIGEM distinto do da tabela formatada: o estágio 9 lê este
    # arquivo e escreve `tab_pt_transfer.csv`. Com o mesmo nome nos dois, o
    # estágio 9 sobrescrevia a própria entrada e deixava de ser idempotente —
    # na segunda execução ele lia as colunas já renomeadas e falhava em
    # silêncio.
    R.to_csv(C.TABLES_DIR / "tab_pt_transfer_raw.csv", index=False)
    print("\n" + "=" * 86)
    print("TRANSFERÊNCIA PARA O PORTUGUÊS — verificador de modificadores")
    print("=" * 86)
    print(f"{'eixo':18s} {'condição':12s} {'n':>4s} {'AUROC':>7s} {'IC95':>14s} "
          f"{'sens@.90':>9s} {'confrontável':>13s}")
    print("-" * 86)
    for _, r in R.iterrows():
        print(f"{r.axis:18s} {r['cond']:12s} {int(r.n):4d} {r.auroc:7.3f} "
              f"{('['+format(r.ci_lo,'.2f')+','+format(r.ci_hi,'.2f')+']'):>14s} "
              f"{r.sens90:9.2f} {r.checkable:12.1%}")
    print("-" * 86)
    print(f"\n[s11] tables/tab_pt_transfer_raw.csv  ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-per-axis", type=int, default=100)
    main(**{k.replace("-", "_"): v for k, v in vars(ap.parse_args()).items()})
