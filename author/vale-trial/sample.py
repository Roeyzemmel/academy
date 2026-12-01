#!/usr/bin/env python3
"""Draw the judged sample: per rule, every prose-route finding in the two current files if
there are at most 30, else 30 drawn with random.Random(141). usage: sample.py findings.tsv"""
import csv, random, sys
rows = [r for r in list(csv.reader(open(sys.argv[1]), delimiter="\t", quoting=csv.QUOTE_NONE))[1:]
        if r[0] == "prose" and r[1] in ("flat_main", "markings_main")]
by = {}
for r in rows:
    by.setdefault(r[2], []).append(r)
print("rule\tn\tfile\ttex_line\tmatch\tcontext\tverdict\tnote")
for rule, rs in sorted(by.items()):
    s = rs if len(rs) <= 30 else random.Random(141).sample(rs, 30)
    s.sort(key=lambda r: (r[1], int(r[3])))
    for i, r in enumerate(s, 1):
        print("\t".join([rule, str(i), r[1], r[3], r[4], r[5], "", ""]))
