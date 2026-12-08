#!/bin/bash
# Monta o pacote de redistribuição, datado.
#
#   ./scripts/build_distro.sh [AAAA-MM-DD]
#
# Sem argumento, usa a data de hoje. O pacote sai em ../LaudoQ-<data>/ e
# ../LaudoQ-<data>.tar.gz, irmãos da pasta do projeto.
#
# O nome da pasta carrega a data de propósito, para que duas entregas não se
# confundam. A detecção de raiz do notebook procura pela pasta que CONTÉM
# src/config.py, e não por um nome fixo, justamente para que isso não quebre.
set -euo pipefail

DATA="${1:-$(date +%F)}"
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
NOME="LaudoQ-${DATA}"
DEST="$(dirname "$RAIZ")/${NOME}"

echo "projeto : $RAIZ"
echo "pacote  : $DEST"
echo "commit  : $(cd "$RAIZ" && git rev-parse --short HEAD)"
echo

# ── 1. Estrutura ─────────────────────────────────────────────────────────────
rm -rf "$DEST"
mkdir -p "$DEST"/{paper,src,tables,figures,docs,notebooks,scripts,data/fixture}

# ── 2. Conteúdo ──────────────────────────────────────────────────────────────
cp "$RAIZ/paper/main.pdf"                    "$DEST/${NOME}-artigo.pdf"
cp "$RAIZ"/paper/main.tex "$RAIZ"/paper/refs.bib "$RAIZ"/paper/*.sty "$RAIZ"/paper/*.bst "$DEST/paper/"
cp "$RAIZ"/src/*.py                          "$DEST/src/"
cp "$RAIZ"/notebooks/*.ipynb                 "$DEST/notebooks/"
cp "$RAIZ"/data/fixture/*.csv                "$DEST/data/fixture/"
cp "$RAIZ"/tables/*.tex "$RAIZ"/tables/*.csv "$DEST/tables/"
cp "$RAIZ"/figures/*.pdf "$RAIZ"/figures/*.png "$DEST/figures/"
cp "$RAIZ"/README.md "$RAIZ"/RESEARCH_LOG.md "$RAIZ"/DiarioDePesquisa.md "$DEST/docs/"
cp "$RAIZ"/requirements.txt "$RAIZ"/.gitignore "$DEST/"
cp -r "$RAIZ"/.githooks                      "$DEST/"
cp "$0"                                      "$DEST/scripts/"

# ── 3. Conformidade com o DUA ────────────────────────────────────────────────
# Nenhum artefato derivado do texto real das notas pode sair daqui. O corpus
# sintético é a única exceção, e é verificável como sintético.
echo "conformidade:"
FALHA=0
for pat in "*.parquet" "*.jsonl" "*.gguf" "*.gz" "discharge*" "radiology*" \
           "notes_index*" "dx_items*" "degraded*"; do
  N=$(find "$DEST" -name "$pat" -not -name "*.py" | wc -l | tr -d ' ')
  if [ "$N" != "0" ]; then echo "  VAZAMENTO: $pat ($N)"; FALHA=1; fi
done

# Varre por marcadores do gabarito de nota.
#
# Os literais ficam partidos ao meio ("Admission"" Date:") para que ESTE arquivo
# não os contenha e não acuse a si mesmo — foi o que aconteceu na primeira
# versão, e é a mesma convenção que .githooks/pre-commit já usa. Partir o
# literal é melhor que isentar scripts/ da varredura: a guarda continua valendo
# para todo arquivo do pacote, sem exceção de pasta.
M1="Admission"" Date:"
M2="Discharge"" Diagnosis:"
MARCADOS=""
while IFS= read -r f; do
  if grep -q "$M2" "$f" 2>/dev/null; then MARCADOS="$MARCADOS $f"; fi
done < <(grep -rl "$M1" "$DEST" 2>/dev/null || true)

ESPERADO="$DEST/data/fixture/notas_sinteticas.csv"
for f in $MARCADOS; do
  if [ "$f" != "$ESPERADO" ]; then echo "  VAZAMENTO: marcadores de nota em $f"; FALHA=1; fi
done
echo "  marcadores de nota: apenas no fixture sintético"

# O fixture precisa ser demonstravelmente sintético: subject_id fora da faixa
# real do MIMIC (10000032–19999987) e toda PHI redigida.
python3 - "$ESPERADO" <<'PY' || FALHA=1
import csv, sys
csv.field_size_limit(10**9)
linhas = list(csv.reader(open(sys.argv[1], encoding="utf-8")))[1:]
ids = [int(r[1]) for r in linhas]
ok_faixa = min(ids) > 19999987 or max(ids) < 10000032
ok_phi = all("___" in r[7] for r in linhas)
print(f"  fixture: {len(linhas)} notas · subject_id {min(ids)}–{max(ids)} "
      f"({'fora da faixa real' if ok_faixa else 'COLIDE COM O MIMIC REAL'}) "
      f"· PHI redigida: {'sim' if ok_phi else 'NÃO'}")
raise SystemExit(0 if (ok_faixa and ok_phi) else 1)
PY

[ "$FALHA" = "0" ] && echo "  limpo — nenhum artefato derivado do texto real" || {
  echo "  ABORTADO por falha de conformidade"; exit 1; }

# ── 4. Datar o LEIA-ME ───────────────────────────────────────────────────────
sed -e "s|^# LaudoQ — pacote de distribuição|# LaudoQ — pacote de distribuição · ${DATA}|" \
    -e "s|LaudoQ-artigo.pdf|${NOME}-artigo.pdf|g" \
    -e "s|LaudoQ-distro.tar.gz|${NOME}.tar.gz|g" \
    -e "s|LaudoQ-distro|${NOME}|g" \
    "$RAIZ/scripts/LEIA-ME.modelo.md" > "$DEST/LEIA-ME.md"

# ── 5. Manifesto com somas de verificação ────────────────────────────────────
# Gerado de dentro do destino, para que os caminhos saiam relativos ao pacote.
COMMIT_LONGO="$(cd "$RAIZ" && git rev-parse HEAD)"
(cd "$DEST" && {
  echo "# Manifesto — ${NOME}"; echo
  echo "Data do pacote : ${DATA}"
  echo "Commit         : ${COMMIT_LONGO}"
  echo "Gerado por     : scripts/build_distro.sh"; echo
  printf "%-58s %10s  %s\n" "arquivo" "bytes" "sha256 (12)"
  find . -type f ! -name MANIFESTO.md | sort | while read -r f; do
    printf "%-58s %10d  %s\n" "${f#./}" "$(stat -f%z "$f")" "$(shasum -a 256 "$f" | cut -c1-12)"
  done
} > MANIFESTO.md)

# ── 6. Tarball ───────────────────────────────────────────────────────────────
cd "$(dirname "$DEST")"
rm -f "${NOME}.tar.gz"
tar czf "${NOME}.tar.gz" "$NOME"
echo
echo "pronto:"
echo "  $(dirname "$DEST")/${NOME}/            $(find "$DEST" -type f | wc -l | tr -d ' ') arquivos"
echo "  $(dirname "$DEST")/${NOME}.tar.gz      $(du -h "${NOME}.tar.gz" | cut -f1)"
echo "  sha256: $(shasum -a 256 "${NOME}.tar.gz" | cut -d' ' -f1)"
