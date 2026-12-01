#!/bin/sh
# Reproduces the Vale trial of academy issue #141 (phase 0); see REPORT.md.
# usage: run.sh VALE_BIN PAPER_REPO OUT_DIR
#   VALE_BIN    a Vale 3.x binary (the trial used 3.13.1, linux 64-bit, its tarball checked
#               against the release's checksums.txt)
#   PAPER_REPO  a clone of the paper's repository (read with git show; its tree is untouched)
#   OUT_DIR     where the inputs, the extracted prose, findings.tsv, summary.json,
#               regex.jsonl and sample.tsv go
set -e
VALE=$1; PAPER=$2; OUT=$3
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$OUT/src"
# the inputs: sec:flat and the markings section at the paper's main tip of the trial, and
# sec:flat at 57b3e21, before the fixes of the 2026-11-27 style audit
git -C "$PAPER" show 0ccf720a:sections/flat_structures.tex > "$OUT/src/flat_main.tex"
git -C "$PAPER" show 0ccf720a:sections/markings.tex > "$OUT/src/markings_main.tex"
git -C "$PAPER" show 57b3e21:sections/flat_structures.tex > "$OUT/src/flat_57b3e21.tex"
# the margin-note macros the extractor drops: the paper home's author.noteMacros
git -C "$PAPER" show 0ccf720a:.claude/academy.json > "$OUT/src/academy.json"
# self-check: every rule fires on its positive example
python3 -I "$HERE/tex2prose.py" "$HERE/fixtures/positives.tex" "$OUT/positives"
(cd "$HERE" && "$VALE" --no-wrap --output=JSON "$OUT/positives.md") | python3 -I -c '
import json, os, sys
d = json.load(sys.stdin)
fired = {a["Check"].split(".")[1] for v in d.values() for a in v}
rules = {f[:-4] for f in os.listdir(sys.argv[1]) if f.endswith(".yml")}
missing = sorted(rules - fired)
print("self-check:", "every rule fires" if not missing else "NOT FIRING: %s" % missing)
sys.exit(1 if missing else 0)' "$HERE/styles/AcademyTrial"
sh "$HERE/make_native.sh" "$OUT"
python3 -I "$HERE/measure.py" --vale "$VALE" --out "$OUT" --native-ini "$OUT/native/native.vale.ini" \
  --notes "$OUT/src/academy.json" \
  flat_main="$OUT/src/flat_main.tex" markings_main="$OUT/src/markings_main.tex" \
  flat_57b3e21="$OUT/src/flat_57b3e21.tex" > "$OUT/summary.out"
python3 -I "$HERE/regex_table.py" "$OUT/flat_main.md" "$OUT/markings_main.md" \
  "$OUT/flat_57b3e21.md" > "$OUT/regex.jsonl"
python3 -I "$HERE/sample.py" "$OUT/findings.tsv" > "$OUT/sample.tsv"
echo "done: $OUT/summary.json, findings.tsv, regex.jsonl, sample.tsv (judged: judgements.tsv)"
