#!/usr/bin/env python3
"""Measure the AcademyTrial Vale rules on LaTeX section files, by two input routes.

usage: measure.py --vale BIN --out DIR --native-ini INI [--notes ACADEMY_JSON]
                  NAME=PATH.tex [NAME=PATH.tex ...]

Route "prose": tex2prose.py extracts the prose (math -> MATHX<n>), Vale lints the .md with
the sentence-scope rules, and each finding is mapped back to its .tex line through the map.
Route "native": Vale reads the .tex itself with the same rules (and, for comparison, a
text-scope copy of them from make_native.sh).

Writes, in DIR: findings.tsv (route, file, rule, tex line, match, the sentence or source
lines around it), summary.json (counts per route, file and rule; ms per file and per rule).
Run from the directory holding .vale.ini, styles/ and tex2prose.py.
"""
import argparse
import collections
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RULES = sorted(f[:-4] for f in os.listdir(os.path.join(HERE, "styles", "AcademyTrial"))
               if f.endswith(".yml"))


def vale(binary, path, cwd, rule=None, config=None):
    cmd = [binary, "--no-wrap", "--output=JSON"]
    if config:
        cmd.append("--config=" + config)
    if rule:
        cmd.append('--filter=.Name == "AcademyTrial.%s"' % rule)
    cmd.append(path)
    t0 = time.perf_counter()
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    ms = (time.perf_counter() - t0) * 1000
    out = json.loads(p.stdout or "{}")
    alerts = [a for v in out.values() for a in v]
    return alerts, ms


def timed(fn, reps=3):
    runs = [fn() for _ in range(reps)]
    return runs[0][0], statistics.median(r[1] for r in runs)


def sentence_at(text_lines, line, col):
    """The sentence of the extracted text around (line, col), for reading a finding."""
    flat, off = "", 0
    for i, ln in enumerate(text_lines, 1):
        if i == line:
            off = len(flat) + col - 1
        flat += ln + "\n"
    starts = [m.end() for m in re.finditer(r"[.!?]\s+|\n\s*\n", flat[:off])]
    s = starts[-1] if starts else 0
    m = re.search(r"[.!?](\s|$)|\n\s*\n", flat[off:])
    e = off + (m.end() if m else len(flat) - off)
    return " ".join(flat[s:e].split())[:400]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vale", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--native-ini", required=True, help="from make_native.sh")
    ap.add_argument("--notes", help="the paper home's .claude/academy.json (its note macros)")
    ap.add_argument("inputs", nargs="+")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rows, summary = [], {"rules": RULES, "files": {}}
    for item in a.inputs:
        name, path = item.split("=", 1)
        stem = os.path.join(a.out, name)
        t0 = time.perf_counter()
        subprocess.run([sys.executable, "-I", os.path.join(HERE, "tex2prose.py"), path, stem]
                       + (["--notes", a.notes] if a.notes else []), check=True)
        extract_ms = (time.perf_counter() - t0) * 1000
        cmap = json.load(open(stem + ".map.json"))
        text_lines = open(stem + ".md", encoding="utf-8").read().split("\n")
        tex_lines = open(path, encoding="utf-8").read().replace("\r\n", "\n").split("\n")
        shutil.copy(path, stem + ".tex")
        fs = summary["files"][name] = {"source": path, "tex_lines": len(tex_lines),
                                        "extract_ms": round(extract_ms)}
        # --- prose route -------------------------------------------------------------
        alerts, ms = timed(lambda st=stem: vale(a.vale, st + ".md", HERE))
        fs["prose_all_rules_ms"] = round(ms)
        counts = collections.Counter()
        for al in alerts:
            rule = al["Check"].split(".", 1)[1]
            counts[rule] += 1
            ln, col = al["Line"], al["Span"][0]
            row = cmap[ln - 1] if ln - 1 < len(cmap) else [0]
            src = row[min(col - 1, len(row) - 1)] if row else 0
            rows.append(["prose", name, rule, src, al["Match"],
                         sentence_at(text_lines, ln, col)])
        fs["prose_counts"] = dict(counts)
        fs["vale_no_rule_ms"] = round(timed(lambda st=stem: vale(a.vale, st + ".md", HERE, "none"))[1])
        fs["prose_rule_ms"] = {r: round(timed(lambda st=stem, r=r: vale(a.vale, st + ".md", HERE, r))[1])
                               for r in RULES}
        # --- native route: same rules on the .tex --------------------------------------
        alerts, ms = timed(lambda st=stem: vale(a.vale, st + ".tex", HERE))
        fs["native_all_rules_ms"] = round(ms)
        fs["native_counts"] = dict(collections.Counter(x["Check"].split(".", 1)[1]
                                                        for x in alerts))
        # --- native route, text-scope copy of the rules (make_native.sh) --------------
        nat_ini = os.path.abspath(a.native_ini)
        alerts, ms = timed(lambda st=stem, ini=nat_ini: vale(a.vale, st + ".tex", HERE, config=ini))
        fs["native_textscope_ms"] = round(ms)
        counts = collections.Counter()
        for al in alerts:
            rule = al["Check"].split(".", 1)[1]
            counts[rule] += 1
            ln = al["Line"]
            ctx = " / ".join(x.strip() for x in tex_lines[max(0, ln - 2): ln + 1])[:400]
            rows.append(["native-text", name, rule, ln, al["Match"], ctx])
        fs["native_textscope_counts"] = dict(counts)
    with open(os.path.join(a.out, "findings.tsv"), "w", encoding="utf-8") as f:
        f.write("route\tfile\trule\ttex_line\tmatch\tcontext\n")
        for r in rows:
            f.write("\t".join(" ".join(str(x).split()) for x in r) + "\n")
    with open(os.path.join(a.out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
