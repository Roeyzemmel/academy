#!/bin/sh
# usage: make_native.sh OUT_DIR
# Writes OUT_DIR/native/: the AcademyTrial rules with scope "text", for the native .tex route
# (Vale 3.13.1 runs no sentence-scope rule on a .tex file), and its native.vale.ini. The two
# occurrence rules have no meaning at text scope and are left out; SymbolStart looks for a
# raw "$" after a sentence end or an \item (with its \label).
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
N="$1/native"
mkdir -p "$N/styles/AcademyTrial"
for f in "$HERE"/styles/AcademyTrial/*.yml; do
  b=$(basename "$f")
  case "$b" in LongSentence.yml|TwoInferences.yml) continue;; esac
  sed -e 's/^scope: sentence/scope: text/' -e 's/MATHX\\d+/\\$/g' "$f" > "$N/styles/AcademyTrial/$b"
done
cat > "$N/styles/AcademyTrial/SymbolStart.yml" <<'EOR'
# Native-route copy of SymbolStart (see styles/AcademyTrial/SymbolStart.yml for the source).
extends: existence
message: "Sentence begins with a symbol ('%s')."
level: warning
scope: text
nonword: true
tokens:
  - '(?:[.!?]\s+|\\item(?:\[[^\]]*\])?\s*(?:\\label\{[^}]*\}\s*)?)(?:\$|\\\(|[0-9])'
EOR
printf 'StylesPath = %s\nMinAlertLevel = suggestion\n[*.tex]\nBasedOnStyles = AcademyTrial\n' "$N/styles" > "$N/native.vale.ini"
