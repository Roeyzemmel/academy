#!/usr/bin/env python3
"""The same 12 rules as a plain regex table over the tex2prose output (no Vale), for the
comparison in REPORT.md: what does Vale add over ~30 lines in check_paper?

usage: regex_table.py STEM.md [STEM.md ...]   (the .map.json next to each gives tex lines)
Prints per file: rule -> count, the run time, and the tex lines per rule as JSON.
"""
import json
import re
import sys
import time

I = re.I
# (rule, kind, pattern, max) ; kind "first" = at the sentence start, "any" = anywhere,
# "count" = more than max occurrences in one sentence, "words" = more than max words
TABLE = [
    ("SymbolStart", "first", re.compile(r'[\s("\[]*(?:MATHX\d+|[0-9])'), 0),
    ("ColonJustification", "any", re.compile(r':\s+(?:the|it|its|this|these|there|they|both|each|every|no|by|for|since|because|as|otherwise|MATHX\d+)\b'), 0),
    ("JustifyByIndeed", "any", re.compile(r'\b(?:this is because|the reason is that|the reason being|to see this|to see that|this holds because|this is so because|this is true because|in fact)\b', I), 0),
    ("IndeedComma", "any", re.compile(r'\bIndeed\s+[A-Za-z]'), 0),
    ("WeTense", "any", re.compile(r"\b(?:we (?:will|shall|would|are going to)|we (?:have|had) (?:seen|shown|proved|proven|defined|introduced|established|used|chosen|fixed)|we (?:saw|showed|proved|defined|introduced|established|chose|fixed|did|had)|let us|let's)\b", I), 0),
    ("FutureTense", "any", re.compile(r'\b(?:(?:it|this|these|they|which|that|there|MATHX\d+|Ref|section|lemma|proof) (?:will|shall)|will (?:be|now|then|also|need|use|show|give|follow))\b', I), 0),
    ("ImpersonalVoice", "any", re.compile(r'\b(?:one (?:can|could|may|might|has|gets|obtains|checks|sees|verifies|finds|needs|should|must)|it (?:can|could|may) (?:be|easily be) (?:shown|seen|checked|verified|proved|deduced)|it is (?:easily )?(?:seen|checked|verified|shown)|the reader)\b', I), 0),
    ("OffListConnective", "any", re.compile(r'\b(?:consequently|accordingly|whence|thence|thereby|ergo|as a consequence|as a result)\b', I), 0),
    ("ItFollows", "any", re.compile(r'\b(?:it follows|this follows|follows (?:easily|immediately|directly|readily))\b', I), 0),
    ("NoObviousReason", "any", re.compile(r'\b(?:clearly|obviously|trivially|evidently|it is easy to see|it is clear that|it is obvious|it is straightforward)\b', I), 0),
    ("LongSentence", "words", None, 50),
    ("TwoInferences", "count", re.compile(r'(?i)\b(?:hence|thus|therefore|consequently|whence)\b|, so\b'), 1),
]
# a sentence ends at . ! ? followed by space, or at a blank line (a paragraph or an item)
SENT = re.compile(r'(?<=[.!?])\s+(?=\S)|\n\s*\n')


def run(path):
    text = open(path, encoding="utf-8").read()
    cmap = json.load(open(path[:-3] + ".map.json"))
    starts = [0] + [m.start() for m in re.finditer("\n", text)]

    def tex_line(off):
        ln = text.count("\n", 0, off)
        row = cmap[ln]
        col = off - (starts[ln] + (1 if ln else 0))
        return row[min(col, len(row) - 1)] if row else 0

    hits = {r[0]: [] for r in TABLE}
    pos = 0
    bounds = [m.end() for m in SENT.finditer(text)] + [len(text)]
    for end in bounds:
        s = text[pos:end]
        lead = len(s) - len(s.lstrip())
        for rule, kind, pat, mx in TABLE:
            if kind == "first":
                m = pat.match(s, lead)
                if m and m.group().strip():
                    hits[rule].append(tex_line(pos + lead))
            elif kind == "any":
                hits[rule] += [tex_line(pos + m.start()) for m in pat.finditer(s)]
            elif kind == "count":
                ms = list(pat.finditer(s))
                if len(ms) > mx:
                    hits[rule].append(tex_line(pos + ms[0].start()))
            elif kind == "words" and len(s.split()) > mx:
                hits[rule].append(tex_line(pos + lead))
        pos = end
    return hits


if __name__ == "__main__":
    for p in sys.argv[1:]:
        t0 = time.perf_counter()
        h = run(p)
        ms = (time.perf_counter() - t0) * 1000
        print(json.dumps({"file": p, "ms": round(ms, 1),
                          "counts": {k: len(v) for k, v in h.items() if v}, "lines": h}))
