"""#181: a cited input (`bib:KEY#PIN`) in a paper record's `modulo`.

Recorded: grounds modulo `bib:LMW16#§2.1, bib:Yo10#Prop6.2, bib:Yo10#§6.9,
paper:fact:labelled-cover` were refused ("modulo `bib:..` is not a claim in the
registry"), while `bib:EMM15#Theorem 2.1` on another record was accepted, because its
space made it free text. Both spellings are one kind of input: stored as given, shown,
rendered, checked and discharged as in a notebook."""
import io
import unittest
from contextlib import redirect_stderr, redirect_stdout

from _util import Homes, notebook_config, write

import registry
from registry import cli
from registry.core import discharge, federation, schema
from registry.profiles import fsl, s1kb

PAPER = """---
id: paper:{id}
kind: claim
title: {id}
status: {status}
{modulo}lifecycle: active
where: sections/a.tex
evidence:
  - citation | sections/a.tex | - | - | seed
history:
  - 2026-12-20 | {status} | created
---
"""

NOTE = """---
id: {id}
kind: claim
form: lemma
title: "t"
status: proved-modulo
modulo:
{modulo}lifecycle: active
summary: s
depends_on: []
bears_on: []
supersedes: []
aliases: []
domain: d
tags: []
evidence: []
history:
  - "2026-12-20 | proved-modulo | created"
---

## Statement

X.
"""

BIBS = ["bib:LMW16#§2.1", "bib:Yo10#Prop6.2", "bib:EMM15#Theorem 2.1", "bib:Yo10#§6.9-6.10"]


def lines(items):
    return "".join("  - %s\n" % m for m in items)


class BibInputs(Homes):
    def setUp(self):
        super().setUp()
        with open(self.bi / "sections" / "a.tex", "a", encoding="utf-8") as fh:
            fh.write("\\begin{lem}\\label{lem:chart}A chart.\\end{lem}\n"
                     "\\begin{fact}\\label{fact:cover}A cover.\\end{fact}\n")
        self.record("lem:chart", "sketch")
        self.record("fact:cover", "proved")
        for run in "AB":
            write(self.bi / "reviews" / (run + ".md"),
                  "---\nsubject: paper:lem:chart\nrun: %s\nrun_id: rv-%s\nverdict: CONFIRMED\n"
                  "model: claude-opus-5-5\nstatement_hash: %s\nagent: expert:rigor-reviewer\n"
                  "---\nr\n" % (run, run, federation.store("paper", self.bi).statement_hash("lem:chart")))

    def path(self, cid):
        return self.bi / "claims" / "paper" / (cid.replace(":", "__") + ".md")

    def record(self, cid, status, modulo=()):
        registry.clear_cache()
        return write(self.path(cid), PAPER.format(
            id=cid, status=status, modulo="modulo:\n" + lines(modulo) if modulo else ""))

    def rec(self, cid="lem:chart"):
        p = self.path(cid)
        return fsl.parse_text(p.read_text(encoding="utf-8"), p, fallback=False)

    def found(self):
        """(errors, warnings) of the paper that speak of a modulo."""
        registry.clear_cache()
        claims, perrs = fsl.load(fsl.registry_root(self.bi))
        errs, warns = fsl.check(claims, repo=self.bi)
        return perrs + [e for e in errs if "modulo" in e], [w for w in warns if "modulo" in w]

    def grounds(self, modulo):
        h = federation.store("paper", self.bi).statement_hash("lem:chart")
        return {"basis": "proof", "producer_role": "author", "statement_hash": h,
                "modulo": modulo,
                "verdicts": [{"verdict": "CONFIRMED", "run_id": "rv-" + r, "statement_hash": h,
                              "grader_role": "expert", "ref": "reviews/%s.md" % r}
                             for r in "AB"]}

    def test_the_recorded_grounds_are_stored_whole_and_in_order(self):
        want = BIBS + ["paper:fact:cover"]
        fsl.set_status(self.bi, "paper:lem:chart", "proved-modulo", self.grounds(want))
        self.assertEqual((self.rec().status, self.rec().modulo), ("proved-modulo", want))
        self.assertEqual(self.found(), ([], []))

    def test_an_unknown_claim_beside_it_is_still_refused(self):
        before = self.path("lem:chart").read_bytes()
        for bad in ("paper:lem:nowhere", "nons:thing"):
            with self.assertRaises(fsl.Refused) as cm:
                fsl.set_status(self.bi, "paper:lem:chart", "proved-modulo",
                               self.grounds([BIBS[0], bad]))
            self.assertIn("modulo `%s` is not a claim in the registry" % bad,
                          str(cm.exception))
            self.assertEqual(self.path("lem:chart").read_bytes(), before)

    def test_a_modulo_given_as_text_is_one_input(self):
        # `modulo: "bib:.."` was written one character per line
        fsl.set_status(self.bi, "paper:lem:chart", "proved-modulo", self.grounds(BIBS[0]))
        self.assertEqual(self.rec().modulo, [BIBS[0]])

    def test_it_is_shown_rendered_and_queried_and_is_no_link(self):
        want = BIBS + ["paper:fact:cover"]
        self.record("lem:chart", "proved-modulo", want)
        registry.clear_cache()
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            cli.main(["--repo", str(self.bi), "show", "paper:lem:chart"])
        page = fsl.render_html([self.rec()])
        db = fsl.to_sqlite([self.rec()])
        items = [r[0] for r in db.execute("select item from open_items")]
        for b in BIBS:
            self.assertIn(b, out.getvalue())
            self.assertIn(b, page)
            self.assertIn(b, items)
        self.assertEqual(db.execute("select rel, dst from links").fetchall(),
                         [("modulo", "paper:fact:cover")])

    def test_the_two_profiles_agree_on_it(self):
        notebook_config(self.s1, rules={})
        write(self.s1 / "objects" / "claim" / "L1.md",
              NOTE.format(id="L1", modulo=lines(BIBS + ["bib:Yo10"])))
        registry.clear_cache()
        kb = s1kb.load_kb(self.s1)
        s1kb.run_check(kb)
        self.assertEqual([m for m in kb.errors + kb.warnings if "modulo" in m], [])
        self.record("lem:chart", "proved-modulo", BIBS + ["bib:Yo10"])
        self.assertEqual(self.found(), ([], []))

    def test_it_holds_the_discharge_until_its_card_matches(self):
        lib = self.tmp / "Library"
        import json
        ws = json.loads(self.ws.read_text(encoding="utf-8"))
        ws["instances"]["expert@t"] = {"role": "expert", "home": str(lib)}
        self.ws.write_text(json.dumps(ws), encoding="utf-8")
        card = "---\nkey: Yo10\npinpoint: Prop. 6.2\nverdict: %s\n---\n"
        self.record("lem:chart", "proved-modulo", ["bib:Yo10#Prop6.2", "paper:fact:cover"])
        for verdict, ok in (("partial", False), ("match", True)):
            write(lib / "cards" / "Yo10" / "prop-6-2.md", card % verdict)
            registry.clear_cache()
            a = discharge.assess("paper:lem:chart", self.bi)
            self.assertEqual(a["dischargeable"], ok, a)
        discharge.apply("paper:lem:chart", self.bi, date="2026-12-27")
        self.assertEqual(self.rec().status, "proved")
        self.assertIn("bib:Yo10#Prop6.2 cited, paper:fact:cover proved", self.rec().history[0])
        self.assertEqual([schema.evidence_cells(r)[0] for r in self.rec().evidence],
                         ["citation", "discharge"])
        self.assertEqual(self.found(), ([], []))


if __name__ == "__main__":
    unittest.main()
