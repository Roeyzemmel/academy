"""#127: the keeper and the discharge per item of a structured record. An item is set on
grounds checked against that item's hash; the record's status is re-derived from its
items; a whole-record status change sets every item; the mechanical discharge works per
item (an item proved-modulo whose inputs are all established becomes proved)."""
import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from _util import notebook_config, write

import registry
from registry import cli
from registry.core import discharge, federation, grounds, itemedit, itemread, schema, stale
from registry.profiles import fsl, s1kb

LAB = """---
id: lab:{id}
kind: claim
title: t {id}
status: {status}
{modulo}lifecycle: active
{struct}evidence:
  - hand | notes/{id}.md | - | - | seed
history:
  - 2026-11-20 | {status} | created
---
**H1.** the surface is compact.

**C1.** the first conclusion.
**C2.** the second conclusion.
"""

STRUCT = ("hypotheses:\n  H1: compact\nitems:\n  C1: [{c1}]\n  C2: [{c2}]\n")

NB = """---
id: {id}
kind: claim
form: lemma
title: "t {id}"
status: {status}
{modulo}lifecycle: active
summary: s
depends_on: []
bears_on: []
supersedes: []
aliases: []
domain: d
tags: []
{struct}evidence: []
history:
  - "2026-11-20 | {status} | created"
---

## Statement

**H1.** a hypothesis.

**C1.** one.
**C2.** two.
"""

REVIEW = ("---\nsubject: lab:{id}\nrun: {run}\nrun_id: rv-{run}-{id}\nverdict: CONFIRMED\n"
          "statement_hash: {h}\nagent: expert:rigor-reviewer\n---\nreview\n")


def modulo_block(items):
    return "modulo:\n" + "".join("  - %s\n" % m for m in items) if items else ""


def quiet(fn, *a):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = fn(*a)
    return rc, out.getvalue(), err.getvalue()


class KeeperFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="items-keeper-"))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.lab = self.tmp / "LabHome"
        self.nb = self.tmp / "NotebookHome"
        ws = {"instances": {
            "scientist@t": {"role": "scientist", "home": str(self.lab), "ns": "lab"},
            "researcher@t": {"role": "researcher", "home": str(self.nb), "ns": "s1"}},
            "board": str(self.tmp / "board"), "human": {"name": "the human"}}
        wsp = write(self.tmp / "workspace.json", json.dumps(ws))
        old = os.environ.get("ACADEMY_WORKSPACE")
        os.environ["ACADEMY_WORKSPACE"] = str(wsp)
        self.addCleanup(lambda: os.environ.__setitem__("ACADEMY_WORKSPACE", old)
                        if old is not None else os.environ.pop("ACADEMY_WORKSPACE", None))
        self.addCleanup(registry.clear_cache)
        (self.lab / "claims" / "lab").mkdir(parents=True)
        notebook_config(self.nb, ns="s1", rules={})
        self.plain("in-a", "proved")
        self.plain("in-b", "open")

    # -- fixtures ------------------------------------------------------------
    def plain(self, cid, status):
        write(self.lab / "notes" / (cid + ".md"), "n\n")
        text = LAB.format(id=cid, status=status, modulo="", struct="").split("**H1.**")[0]
        if status == "proved":
            text = text.replace("  - hand | notes/%s.md | - | - | seed" % cid,
                                "  - citation | notes/%s.md | - | - | seed" % cid)
        write(self.lab / "claims" / "lab" / (cid + ".md"), text + "Body.\n")
        registry.clear_cache()

    def lab_claim(self, cid="s", status="proved-modulo", c1="proved",
                  c2="proved-modulo, lab:in-b", modulo=("lab:in-b",)):
        write(self.lab / "notes" / (cid + ".md"), "n\n")
        p = write(self.lab / "claims" / "lab" / (cid + ".md"), LAB.format(
            id=cid, status=status, modulo=modulo_block(modulo),
            struct=STRUCT.format(c1=c1, c2=c2)))
        registry.clear_cache()
        return p

    def store(self):
        registry.clear_cache()
        return federation.store("lab", self.lab)

    def reviews(self, cid, h):
        refs = []
        for run in "AB":
            write(self.lab / "reviews" / cid / (run + ".md"),
                      REVIEW.format(id=cid, run=run, h=h))
            refs.append(("reviews/%s/%s.md" % (cid, run), "rv-%s-%s" % (run, cid)))
        return refs

    def grounds(self, cid, key, modulo=(), item_hash=True):
        st = self.store()
        h = st.statement_hash(cid)
        g = {"basis": "proof", "producer_role": "researcher", "statement_hash": h,
             "item": key,
             "verdicts": [{"verdict": "CONFIRMED", "run_id": rid, "statement_hash": h,
                           "grader_role": "expert", "ref": ref}
                          for ref, rid in self.reviews(cid, h)]}
        if item_hash:
            g["item_hash"] = st.item_hash(cid, key)
        if modulo:
            g["modulo"] = list(modulo)
        return g

    def rec(self, cid):
        p = self.lab / "claims" / "lab" / (cid + ".md")
        return fsl.parse_text(p.read_text(encoding="utf-8"), p, fallback=False)

    def lab_errors(self):
        registry.clear_cache()
        claims, perrs = fsl.load(fsl.registry_root(self.lab))
        errs, _ = fsl.check(claims, repo=self.lab)
        return perrs + errs


class KeeperPerItem(KeeperFixture):
    # -- set one item --------------------------------------------------------
    def test_fixture_is_clean(self):
        self.lab_claim()
        self.assertEqual(self.lab_errors(), [])

    def test_setting_the_last_item_proved_makes_the_record_proved(self):
        self.lab_claim(c2="sketch", status="sketch", modulo=())
        g = self.grounds("s", "C2")
        res = itemedit.set_item("lab:s", self.lab, "C2", "proved", g, date="2026-11-27")
        self.assertEqual((res["old"], res["record_old"], res["record"]),
                         ("sketch", "sketch", "proved"))
        c = self.rec("s")
        self.assertEqual(c.fields["items"], {"C1": ["proved"], "C2": ["proved"]})
        self.assertEqual(c.status, "proved")
        self.assertTrue(c.history[0].startswith("2026-11-27 | proved | item C2 sketch -> proved"))
        rows = [r for r in c.evidence if r.startswith("verdict |")]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all("item C2" in r for r in rows))
        self.assertEqual(self.lab_errors(), [])

    def test_an_item_proved_modulo_carries_the_record_modulo(self):
        self.lab_claim(c2="sketch", status="sketch", modulo=())
        g = self.grounds("s", "C2", modulo=["lab:in-b"])
        res = itemedit.set_item("lab:s", self.lab, "C2", "proved-modulo", g)
        self.assertEqual((res["record"], res["modulo"]), ("proved-modulo", ["lab:in-b"]))
        self.assertEqual(self.rec("s").modulo, ["lab:in-b"])
        self.assertEqual(self.lab_errors(), [])

    def test_grounds_on_another_item_hash_are_refused_and_nothing_written(self):
        p = self.lab_claim(c2="sketch", status="sketch", modulo=())
        g = self.grounds("s", "C2")
        g["item_hash"] = "0" * 16
        before = p.read_bytes()
        with self.assertRaises(itemedit.Refused) as cm:
            itemedit.set_item("lab:s", self.lab, "C2", "proved", g)
        self.assertIn("is not item C2's current", str(cm.exception))
        self.assertEqual(p.read_bytes(), before)
        g = self.grounds("s", "C2")
        with self.assertRaises(itemedit.Refused) as cm:
            itemedit.set_item("lab:s", self.lab, "C1", "proved", g)
        self.assertIn("the grounds are for item C2, not C1", str(cm.exception))

    def test_a_reworded_item_does_not_invalidate_another_items_grounds(self):
        p = self.lab_claim(c2="sketch", status="sketch", modulo=())
        g = self.grounds("s", "C2")
        # C1 is reworded after the review: the whole hash moves, C2's does not
        p.write_text(p.read_text(encoding="utf-8").replace("the first conclusion",
                                                           "the first, reworded"),
                     encoding="utf-8")
        self.assertNotEqual(self.store().statement_hash("s"), g["statement_hash"])
        res = itemedit.set_item("lab:s", self.lab, "C2", "proved", g)
        self.assertEqual(res["record"], "proved")
        # ... but a changed hypothesis does
        self.lab_claim(c2="sketch", status="sketch", modulo=())
        g = self.grounds("s", "C2")
        p.write_text(p.read_text(encoding="utf-8").replace("is compact", "is closed"),
                     encoding="utf-8")
        with self.assertRaises(itemedit.Refused):
            itemedit.set_item("lab:s", self.lab, "C2", "proved", g)

    def test_whole_grounds_without_item_hash_need_the_whole_hash(self):
        p = self.lab_claim(c2="sketch", status="sketch", modulo=())
        g = self.grounds("s", "C2", item_hash=False)
        p.write_text(p.read_text(encoding="utf-8").replace("the first conclusion",
                                                           "the first, reworded"),
                     encoding="utf-8")
        with self.assertRaises(itemedit.Refused) as cm:
            itemedit.set_item("lab:s", self.lab, "C2", "proved", g)
        self.assertIn("is not the claim's current", str(cm.exception))

    def test_a_record_without_items_is_refused(self):
        with self.assertRaises(itemedit.Refused) as cm:
            itemedit.set_item("lab:in-b", self.lab, "C1", "proved", {})
        self.assertIn("has no `items`", str(cm.exception))

    def test_a_whole_record_change_sets_every_item(self):
        self.lab_claim(c2="sketch", c1="sketch", status="sketch", modulo=())
        g = self.grounds("s", None, item_hash=False)
        g.pop("item")
        g["modulo"] = ["lab:in-b"]
        fsl.set_status(self.lab, "lab:s", "proved-modulo", g)
        c = self.rec("s")
        self.assertEqual(c.fields["items"], {"C1": ["proved-modulo", "lab:in-b"],
                                             "C2": ["proved-modulo", "lab:in-b"]})
        self.assertEqual(c.status, "proved-modulo")
        self.assertEqual(self.lab_errors(), [])

    # -- discharge per item ------------------------------------------------
    def test_discharge_per_item(self):
        self.lab_claim(c2="proved-modulo, lab:in-a", modulo=("lab:in-a",))
        a = discharge.assess("lab:s", self.lab)
        self.assertTrue(a["dischargeable"], a)
        self.assertEqual(sorted(a["items"]), ["C2"])
        discharge.apply("lab:s", self.lab, date="2026-11-27")
        c = self.rec("s")
        self.assertEqual(c.fields["items"], {"C1": ["proved"], "C2": ["proved"]})
        self.assertEqual(c.status, "proved")
        self.assertNotIn("modulo", c.fields)
        rows = [r for r in c.evidence if schema.evidence_cells(r)[0] == "discharge"]
        self.assertEqual(len(rows), 1)
        self.assertIn("item C2", rows[0])
        self.assertIn("item C2 discharged: inputs lab:in-a proved", c.history[0])
        self.assertEqual(self.lab_errors(), [])

    def test_a_partial_discharge_keeps_the_record_proved_modulo(self):
        self.lab_claim(c1="proved-modulo, lab:in-a", c2="proved-modulo, lab:in-b",
                       modulo=("lab:in-a", "lab:in-b"))
        rc, out, err = quiet(cli.main, ["--repo", str(self.lab), "discharge", "lab:s"])
        self.assertEqual(rc, 0, out + err)
        self.assertIn("C1", out)
        c = self.rec("s")
        self.assertEqual(c.fields["items"], {"C1": ["proved"],
                                             "C2": ["proved-modulo", "lab:in-b"]})
        self.assertEqual((c.status, c.modulo), ("proved-modulo", ["lab:in-b"]))
        self.assertEqual(self.lab_errors(), [])
        # nothing left to discharge: held, and nothing written
        before = (self.lab / "claims" / "lab" / "s.md").read_bytes()
        a = discharge.assess("lab:s", self.lab)
        self.assertFalse(a["dischargeable"])
        with self.assertRaises(ValueError):
            discharge.apply("lab:s", self.lab)
        self.assertEqual((self.lab / "claims" / "lab" / "s.md").read_bytes(), before)

    # -- the notebook profile ----------------------------------------------
    def test_notebook_item_on_the_human_word_and_its_discharge(self):
        write(self.nb / "objects" / "claim" / "GEO-2.md", NB.format(
            id="GEO-2", status="proved", modulo="", struct="").replace("**", ""))
        p = write(self.nb / "objects" / "claim" / "GEO-1.md", NB.format(
            id="GEO-1", status="sketch", modulo="",
            struct='hypotheses:\n  H1: "a hypothesis."\nitems:\n  C1: [proved]\n'
                   "  C2: [sketch]\n"))
        registry.clear_cache()
        kb = s1kb.load_kb(self.nb)
        s1kb.run_check(kb)
        self.assertEqual(kb.errors, [])
        g = {"basis": "human", "quote": "C2 holds modulo GEO-2", "modulo": ["GEO-2"]}
        res = itemedit.set_item("s1:GEO-1", self.nb, "C2", "proved-modulo", g, human=True)
        self.assertEqual(res["record"], "proved-modulo")
        v2 = s1kb.load_kb(self.nb).entities["GEO-1"].v2
        self.assertEqual(v2["items"]["C2"], ["proved-modulo", "GEO-2"])
        self.assertEqual(v2["modulo"], ["GEO-2"])
        registry.clear_cache()
        discharge.apply("s1:GEO-1", self.nb)
        v2 = s1kb.load_kb(self.nb).entities["GEO-1"].v2
        self.assertEqual((v2["status"], v2["items"]["C2"]), ("proved", ["proved"]))
        self.assertNotIn("modulo", v2)
        self.assertIn("item C2", p.read_text(encoding="utf-8"))

    def test_notebook_whole_change_sets_every_item(self):
        write(self.nb / "objects" / "claim" / "GEO-1.md", NB.format(
            id="GEO-1", status="sketch", modulo="",
            struct='hypotheses:\n  H1: "a hypothesis."\nitems:\n  C1: [sketch]\n'
                   "  C2: [sketch]\n"))
        registry.clear_cache()
        rc, out, err = quiet(s1kb.main, ["set-status", "GEO-1", "open", "--note",
                                         "reopened", "--root", str(self.nb)])
        self.assertEqual(rc, 0, out + err)
        v2 = s1kb.load_kb(self.nb).entities["GEO-1"].v2
        self.assertEqual((v2["status"], v2["items"]), ("open", {"C1": ["open"],
                                                                "C2": ["open"]}))


class ItemWordsOfTheRuns(KeeperFixture):
    """#180: a run's word on an item is its `items:` entry for it, not the record's own
    verdict. The shape is a recorded pass: run A `verdict: GAP` because of C3 alone, `items:
    C1 CONFIRMED; C2 CONFIRMED modulo ..; C3 GAP`; run B CONFIRMED on every item. The keeper
    refused C1 and C2, which the decision table had proposed."""

    MODEL = "claude-opus-5-5"
    A_ITEMS = "C1 CONFIRMED; C2 CONFIRMED modulo lab:in-b"
    B_ITEMS = "C1 CONFIRMED; C2 CONFIRMED modulo lab:in-b"
    #: run A's items where the GAP of its record is on the item not asked about
    GAP_C1 = ("GAP", "C1 GAP; C2 CONFIRMED modulo lab:in-b")
    GAP_C2 = ("GAP", "C1 CONFIRMED; C2 GAP")

    def runs(self, a=("GAP", A_ITEMS), b=("CONFIRMED", B_ITEMS), key="C1", modulo=(),
             **over):
        """Grounds for ``key`` whose two records say ``(verdict, items line)``."""
        self.lab_claim(c1="sketch", c2="sketch", status="sketch", modulo=())
        g = self.grounds("s", key, modulo=modulo)
        for run, (word, items) in (("A", a), ("B", b)):
            p = self.lab / "reviews" / "s" / (run + ".md")
            t = p.read_text(encoding="utf-8").replace("verdict: CONFIRMED",
                                                      "verdict: " + word)
            if items is not None:
                t = t.replace("agent:", "items: %s\nagent:" % items)
            if getattr(self, "MODEL", None):
                t = t.replace("agent:", "model: %s\nagent:" % self.MODEL)
            p.write_text(t, encoding="utf-8")
        g.update(over)
        return g

    def refused(self, g, key, status, *words):
        p = self.lab / "claims" / "lab" / "s.md"
        before = p.read_bytes()
        with self.assertRaises(itemedit.Refused) as cm:
            itemedit.set_item("lab:s", self.lab, key, status, g)
        self.assertEqual(p.read_bytes(), before)
        for w in words:
            self.assertIn(w, str(cm.exception))

    def test_a_gap_on_another_item_does_not_hold_this_one(self):
        g = self.runs(self.GAP_C2)
        res = itemedit.set_item("lab:s", self.lab, "C1", "proved", g)
        self.assertEqual((res["new"], res["record"]), ("proved", "sketch"))
        rows = [r for r in self.rec("s").evidence if r.startswith("verdict |")]
        self.assertEqual(len(rows), 2)
        # the row says whose word it is: the item's, beside the record's own verdict
        self.assertIn("item C1", rows[0])
        self.assertIn("record verdict GAP", rows[0])
        self.assertNotIn("record verdict", rows[1])
        self.assertEqual(self.lab_errors(), [])

    def test_the_item_with_its_modulo(self):
        g = self.runs(self.GAP_C1, key="C2", modulo=["lab:in-b"])
        res = itemedit.set_item("lab:s", self.lab, "C2", "proved-modulo", g)
        self.assertEqual(res["new"], "proved-modulo")
        self.assertEqual(self.rec("s").fields["items"]["C2"], ["proved-modulo", "lab:in-b"])

    def test_the_item_a_run_did_not_confirm_is_refused(self):
        g = self.runs(a=("GAP", "C1 GAP; C2 CONFIRMED"))
        self.refused(g, "C1", "proved", "A.md says GAP on item C1", "the grounds say CONFIRMED")

    def test_a_confirmed_record_does_not_carry_an_item_it_calls_a_gap(self):
        g = self.runs(a=("CONFIRMED", "C1 PLAUSIBLE; C2 CONFIRMED"))
        self.refused(g, "C1", "proved", "A.md says PLAUSIBLE on item C1")

    def test_grounds_of_one_item_carry_no_other(self):
        g = self.runs()
        self.refused(g, "C2", "proved", "the grounds are for item C1, not C2")
        g["item"] = "C2"          # relabelled: the hash is still C1's
        self.refused(g, "C2", "proved", "is not item C2's current")

    def test_without_the_item_or_its_hash_the_record_verdict_counts(self):
        for k in ("item", "item_hash"):
            g = self.runs()
            g.pop(k)
            self.refused(g, "C1", "proved", "A.md says GAP, the grounds say CONFIRMED")

    def test_a_record_without_a_readable_word_on_the_item(self):
        for items, word in ((None, "A.md says GAP"),
                            ("C2 CONFIRMED", "A.md says GAP"),
                            ("C1 CONFIRMED; C1 GAP", "item C1 twice"),
                            ("C1 CONFIRMED but see below", "not `KEY VERDICT [modulo ids]`"),
                            ("C1", "not `KEY VERDICT [modulo ids]`")):
            g = self.runs(a=("GAP", items))
            self.refused(g, "C1", "proved", word)

    def test_two_independent_runs_are_still_needed(self):
        g = self.runs()
        one = dict(g, verdicts=[g["verdicts"][1]] * 2)
        self.refused(one, "C1", "proved", "must be distinct")
        self.refused(dict(g, verdicts=g["verdicts"][:1]), "C1", "proved",
                     "two agreeing verdicts are required")

    def test_the_whole_record_still_reads_the_record_verdict(self):
        g = self.runs()
        for k in ("item", "item_hash"):
            g.pop(k)
        with self.assertRaises(fsl.Refused) as cm:
            fsl.set_status(self.lab, "lab:s", "proved", g)
        self.assertIn("A.md says GAP", str(cm.exception))
        # item fields on whole-record grounds change nothing
        with self.assertRaises(fsl.Refused):
            fsl.set_status(self.lab, "lab:s", "proved", self.runs())

    def test_an_input_the_run_names_is_not_lost(self):
        # A confirms C2 modulo lab:in-b (open): `proved` would drop the input
        g = self.runs(self.GAP_C1, key="C2")
        self.refused(g, "C2", "proved", "A.md confirms item C2 modulo lab:in-b",
                     "lab:in-b is open")
        # an input established now: the table still proposes proved-modulo, which the
        # discharge then carries to proved; the keeper sets no more than the table says
        a = ("GAP", "C1 GAP; C2 CONFIRMED modulo lab:in-a")
        b = ("CONFIRMED", "C1 CONFIRMED; C2 CONFIRMED modulo lab:in-a")
        self.refused(self.runs(a, b, key="C2"), "C2", "proved",
                     "proposes proved-modulo lab:in-a")
        itemedit.set_item("lab:s", self.lab, "C2", "proved-modulo",
                          self.runs(a, b, key="C2", modulo=["lab:in-a"]))
        itemedit.set_item("lab:s", self.lab, "C2", "proved", {"basis": "discharge"})
        self.assertEqual(self.rec("s").fields["items"]["C2"], ["proved"])

    def test_a_pointer_spelling_of_a_named_input_is_the_same_input(self):
        ins = "modulo bib:Ab12#Theorem 2.1, lab:in-b (the bound)"
        g = self.runs(("GAP", "C1 GAP; C2 CONFIRMED " + ins),
                      ("CONFIRMED", "C1 CONFIRMED; C2 CONFIRMED " + ins),
                      key="C2", modulo=["bib:Ab12#theorem-2-1", "lab:in-b"])
        st = self.store()
        ok, why = itemedit.check_item_grounds(st, st.records["s"], "C2", "proved-modulo", g)
        self.assertTrue(ok, why)

    # -- when a word counts against its record's verdict (the review of #180) ---
    def edit(self, run, *pairs):
        p = self.lab / "reviews" / "s" / (run + ".md")
        t = p.read_text(encoding="utf-8")
        for old, new in pairs:
            self.assertIn(old, t)
            t = t.replace(old, new)
        p.write_text(t, encoding="utf-8")

    def test_a_gap_no_item_explains_holds_every_item(self):
        g = self.runs(("GAP", "C1 CONFIRMED; C2 CONFIRMED"))
        self.refused(g, "C1", "proved", "A.md says GAP", "no other item of that run is GAP")
        # an entry for an item the record does not have explains nothing
        g = self.runs(("GAP", "C1 CONFIRMED; C2 CONFIRMED; C9 GAP"))
        self.refused(g, "C1", "proved", "no other item of that run is GAP")
        # DISPROVED needs an item that is disproved
        g = self.runs(("DISPROVED", "C1 CONFIRMED; C2 GAP"))
        self.refused(g, "C1", "proved", "no other item of that run is DISPROVED")

    def test_a_non_primary_or_unnamed_model_is_not_read_past(self):
        for new in ("model: claude-sonnet-5-5\n", ""):
            g = self.runs(self.GAP_C2)
            self.edit("A", ("model: claude-opus-5-5\n", new))
            self.refused(g, "C1", "proved", "A.md says GAP", "is not a primary")

    def test_the_table_must_propose_it(self):
        # run B names no item: the table decides the pair on the whole (A's GAP)
        g = self.runs(self.GAP_C2, ("CONFIRMED", None))
        self.refused(g, "C1", "proved", "decides them on the whole statement")
        # an amend pair is decided on the whole
        g = self.runs(self.GAP_C2)
        for run in "AB":
            self.edit(run, ("agent:", "mode: amend\nagent:"))
        self.refused(g, "C1", "proved", "decides them on the whole statement")
        # the runs differ on the item's inputs: the table settles them first
        g = self.runs(("GAP", "C1 CONFIRMED; C2 GAP"),
                      ("CONFIRMED", "C1 CONFIRMED modulo lab:in-b; C2 CONFIRMED"),
                      modulo=["lab:in-b"])
        self.refused(g, "C1", "proved-modulo", "proposes no status")

    def test_without_the_decision_table_the_record_verdict_holds(self):
        g = self.runs(self.GAP_C2)
        with mock.patch.object(stale, "decision_table", return_value=None):
            self.refused(g, "C1", "proved", "the decision table cannot be read")

    def test_the_runs_must_be_one_pass(self):
        g = self.runs(self.GAP_C2)
        p = self.lab / "reviews" / "other" / "B.md"
        write(p, (self.lab / "reviews" / "s" / "B.md").read_text(encoding="utf-8"))
        g["verdicts"][1]["ref"] = "reviews/other/B.md"
        self.refused(g, "C1", "proved", "not the two runs of one pass")

    def test_the_items_of_the_verdict_block_count_when_the_frontmatter_has_none(self):
        g = self.runs(("CONFIRMED", None))
        self.edit("A", ("---\nreview\n", "---\nreview\n\nVERDICT\nverdict: CONFIRMED\n"
                                         "items: C1 GAP; C2 CONFIRMED\n"))
        self.refused(g, "C1", "proved", "A.md says GAP on item C1")

    def test_steps_lower_an_item_of_a_confirmed_record_too(self):
        g = self.runs(("CONFIRMED", "C1 CONFIRMED; C2 CONFIRMED"))
        self.edit("A", ("agent:", "steps: <1>1 GAP; <1>2 CONFIRMED\nagent:"))
        write(self.lab / "reviews" / "s" / "steps.json", json.dumps(
            {"steps": [{"name": "<1>1", "level": 1}, {"name": "<1>2", "level": 1}],
             "items": {"C1": {"step": "<1>1", "closure": ["<1>1"]},
                       "C2": {"step": "<1>2", "closure": ["<1>2"]}}}))
        self.refused(g, "C1", "proved", "A.md says GAP on item C1 by its steps")

    #: an items value that says GAP of C2 in a form that is not an entry of the grammar
    MALFORMED = ("[C1 CONFIRMED, C2 GAP]", "[C1 CONFIRMED; C2 GAP]", "{C1: CONFIRMED, C2: GAP}",
                 "C1 CONFIRMED, C2 GAP", "C1 CONFIRMED modulo lab:in-a, C2 GAP",
                 "C1 CONFIRMED modulo lab:in-a, C2: GAP", "C1 CONFIRMED; **C2** GAP",
                 "C1 CONFIRMED; `C2` GAP", "C1 CONFIRMED; c2 GAP", "C1 CONFIRMED; C2=GAP",
                 "C1 CONFIRMED; C2 = GAP", "C1 CONFIRMED; C2-GAP", "C1 CONFIRMED; GAP C2",
                 "C1 CONFIRMED; C2 CONFIRMED; C2 GAP", "C1 CONFIRMED; C2 CONFIRMED; it:C2 GAP",
                 "C2 CONFIRMED, C2 GAP", "C2 CONFIRMED modulo lab:in-a, C1 GAP",
                 "C1-C3 GAP", "C1\u2013C3 GAP", "C1 to C3 GAP", "C1, C2 GAP", "C1/C2 GAP",
                 "C1 CONFIRMED (see below), C2 GAP", "item C2 GAP", "it: C2 GAP",
                 "\n  - C1 CONFIRMED\n  - C2 GAP", "\n- C1 CONFIRMED\n- C2 GAP",
                 "\n  C1: CONFIRMED\n  C2: GAP", "\nC1: CONFIRMED\nC2: GAP",
                 "C1 CONFIRMED;\nC2 GAP but", "C2 CONFIRMED\nitems: C2 GAP",
                 "C1 CONFIRMED modulo lab:x (a; C2 GAP")

    def test_a_malformed_items_line_that_speaks_of_the_item_refuses(self):
        for items in self.MALFORMED:
            with self.subTest(items=items):
                g = self.runs(("CONFIRMED", items), ("CONFIRMED", None), key="C2")
                self.refused(g, "C2", "proved", "A.md", "item C2")

    def test_a_line_that_does_not_speak_of_the_item_is_no_word_on_it(self):
        for items in ("C1 GAP", "C1 CONFIRMED modulo lab:s#C2", "C20 GAP", "C2-a GAP",
                      "C1 CONFIRMED modulo C2", "C3-C9 GAP", "C1 GAP, C20 GAP"):
            with self.subTest(items=items):
                self.assertEqual(grounds.item_word(items, "C2"), (None, [], None))
        self.assertEqual(grounds.item_word("C2 CONFIRMED modulo C1, lab:s#C3", "C2"),
                         ("CONFIRMED", ["C1", "lab:s#C3"], None))

    def test_a_paper_label_key(self):
        self.assertEqual(grounds.item_word("it:part-a: CONFIRMED modulo x (a; b), y; c GAP",
                                           "part-a"),
                         ("CONFIRMED", ["x (a; b)", "y"], None))
        self.assertEqual(grounds.item_word("none", "C1"), (None, [], None))

    def test_the_reader_is_the_decision_tables(self):
        """#195: one reader, so the table never proposes what the keeper then refuses."""
        dt = stale.decision_table()
        for line in ("C1 CONFIRMED (on fable)", "C1 CONFIRMED but see", "C1 CONFIRMED, modulo x",
                     "C1 CONFIRMED modulo [lab:x, lab:y]", "C1 CONFIRMED", "C1: gap; C2 CONFIRMED",
                     "C1 CONFIRMED; C1 CONFIRMED"):
            with self.subTest(line=line):
                word, mod, bad = grounds.item_word(line, "C1")
                got, probs = dt.parse_items(line)
                self.assertEqual(bool(bad), bool(probs))
                if not bad:
                    self.assertEqual(got["C1"], {"verdict": word, "modulo": mod})

    def test_an_unreadable_line_of_another_item_stops_the_table(self):
        g = self.runs(("CONFIRMED", "C1 CONFIRMED; C2 GAP, maybe"), ("CONFIRMED", self.B_ITEMS))
        st = self.store()
        runs = itemread.Runs(st, st.records["s"], "C1", "proved", [])
        paths = [self.lab / v["ref"] for v in g["verdicts"]]
        self.assertIn("on the whole statement", runs.proposal_problem(paths))

    def test_a_wrapped_items_line_is_read_whole(self):
        text = ("---\nverdict: GAP\nitems: C1 CONFIRMED modulo lab:x,\n  lab:y; C2 GAP\n"
                "run_id: r\n---\nitems: C1 GAP\n")
        self.assertEqual(grounds.item_word(grounds.items_line(text), "C1"),
                         ("CONFIRMED", ["lab:x", "lab:y"], None))


class AnItemAsAnInput(KeeperFixture):
    """#180: `modulo` may name one item of a structured record (`GEO-140#C1`, recorded on a
    verify whose two runs agreed on that input; set-status answered "does not resolve to a
    record of this home"). The item's own status establishes it; a citation of the record
    still needs the whole record."""

    def claim(self, cid, modulo):
        self.plain(cid, "proved-modulo")
        p = self.lab / "claims" / "lab" / (cid + ".md")
        p.write_text(p.read_text(encoding="utf-8").replace(
            "lifecycle:", modulo_block(modulo) + "lifecycle:", 1), encoding="utf-8")
        registry.clear_cache()
        return p

    def note(self, eid, status="sketch", modulo=(), items="C1: [proved]\n  C2: [sketch]"):
        p = write(self.nb / "objects" / "claim" / (eid + ".md"), NB.format(
            id=eid, status=status, modulo=modulo_block(modulo),
            struct='hypotheses:\n  H1: "a hypothesis."\nitems:\n  %s\n' % items
            if items else ""))
        if not items:
            p.write_text(p.read_text(encoding="utf-8").replace("**", ""), encoding="utf-8")
        registry.clear_cache()
        return p

    def nb_check(self):
        registry.clear_cache()
        kb = s1kb.load_kb(self.nb)
        s1kb.run_check(kb)
        return kb

    def inputs(self, *refs, ns="lab"):
        return [(r["established"], r["status"]) for r in
                (discharge.resolve_input(x, ns, self.lab) for x in refs)]

    # -- what establishes it --------------------------------------------------
    def test_the_citation_decides_whose_status_counts(self):
        self.lab_claim()                      # C1 proved, C2 and the record proved-modulo
        self.assertEqual(self.inputs("lab:s#C1", "lab:s#C2", "lab:s", "s#C1", "lab:s#it:C1"),
                         [(True, "proved"), (False, "proved-modulo"),
                          (False, "proved-modulo"), (True, "proved"), (True, "proved")])
        r = discharge.resolve_input("lab:s#C2", "lab", self.lab)
        self.assertIn("lab:s#C2 is proved-modulo", r["why"])
        r = discharge.resolve_input("lab:s#C7", "lab", self.lab)
        self.assertEqual((r["established"], r["status"]), (False, None))
        self.assertIn("lab:s has no item C7 (its items: C1, C2)", r["why"])
        # an item that is not there is not established by a proved record either
        self.lab_claim(c2="proved", status="proved", modulo=())
        self.assertEqual(self.inputs("lab:s#C7", "lab:s#C2"),
                         [(False, None), (True, "proved")])
        # a record without items: the pointer is only a pointer, the record decides
        self.assertEqual(self.inputs("lab:in-a#C1", "lab:in-b#C1"),
                         [(True, "proved"), (False, "open")])

    def test_discharge_on_an_item_and_not_on_its_record(self):
        self.lab_claim()
        self.claim("on-item", ["lab:s#C1"])
        self.claim("on-record", ["lab:s"])
        self.assertEqual(self.lab_errors(), [])
        self.assertFalse(discharge.assess("lab:on-record", self.lab)["dischargeable"])
        # the item leads back to its record: what to look at once `s` moves
        self.assertEqual(sorted(discharge.candidates(self.lab, inputs=["lab:s"])),
                         ["lab:on-item", "lab:on-record"])
        discharge.apply("lab:on-item", self.lab, date="2026-12-27")
        c = self.rec("on-item")
        self.assertEqual(c.status, "proved")
        self.assertEqual(c.history[0],
                         "2026-12-27 | proved | discharged: inputs lab:s#C1 proved")
        self.assertIn("lab:s#C1", [r for r in c.evidence if r.startswith("discharge")][0])
        self.assertEqual(self.lab_errors(), [])

    # -- lab and paper records ------------------------------------------------
    def test_fsl_stores_checks_and_links_it(self):
        self.lab_claim()
        self.claim("on-item", ["lab:s#C1"])
        self.assertEqual(self.lab_errors(), [])
        st = self.store()
        self.assertIn(("modulo", "lab:s"), st.records["on-item"].links)
        self.assertEqual(self.rec("on-item").modulo, ["lab:s#C1"])
        for ref, why in (("lab:s#C7", "lab:s has no item C7"),
                         ("lab:in-a#C1", "lab:in-a has no `items`"),
                         ("lab:zz#C1", "`lab:zz` is not a claim"),
                         ("s1:GEO-9#C1", "s1:GEO-9")):
            self.claim("on-item", [ref])
            errs = self.lab_errors()
            self.assertEqual(len(errs), 1, errs)
            self.assertIn(why, errs[0])

    def test_fsl_set_status_with_an_item_input(self):
        self.lab_claim()
        self.plain("t", "sketch")
        h = self.store().statement_hash("t")
        g = {"basis": "proof", "producer_role": "researcher", "statement_hash": h,
             "modulo": ["lab:s#C1"],
             "verdicts": [{"verdict": "CONFIRMED", "run_id": i, "statement_hash": h,
                           "grader_role": "expert", "ref": r}
                          for r, i in self.reviews("t", h)]}
        with self.assertRaises(fsl.Refused):
            fsl.set_status(self.lab, "lab:t", "proved-modulo", dict(g, modulo=["lab:s#C9"]))
        fsl.set_status(self.lab, "lab:t", "proved-modulo", g)
        self.assertEqual(self.rec("t").modulo, ["lab:s#C1"])

    # -- the notebook ---------------------------------------------------------
    def test_the_notebook_keeps_an_item_of_its_own_and_of_another_home(self):
        self.lab_claim()
        self.note("GEO-1")
        self.note("GEO-2", items=None)
        kb = s1kb.load_kb(self.nb)
        keep = s1kb._modulo_items
        self.assertEqual(keep(kb, ["GEO-1#C1", "s1:GEO-1#it:C2", "lab:s#C1"]),
                         (["GEO-1#C1", "GEO-1#C2", "lab:s#C1"], []))
        for ref, why in (("GEO-1#C7", "GEO-1 has no item C7 (its items: C1, C2)"),
                         ("GEO-2#C1", "GEO-2 has no `items`"),
                         ("GEO-9#C1", "does not resolve to a record of this home"),
                         ("GEO-1#", "does not resolve to a record of this home"),
                         ("lab:s#C7", "lab:s has no item C7")):
            out, bad = keep(kb, [ref])
            self.assertEqual((out, len(bad)), ([], 1), ref)
            self.assertIn(why, bad[0])

    def test_the_notebook_checks_links_and_discharges_it(self):
        self.note("GEO-1")
        self.note("GEO-3", "proved-modulo", ["GEO-1#C1"], items=None)
        self.assertEqual(self.nb_check().errors, [])
        kb = self.nb_check()
        self.assertIn(("GEO-1", "modulo"), list(s1kb._edges_of(kb, kb.entities["GEO-3"])))
        self.assertIn("2 objects, 1 edges.", s1kb.view_graph(kb))
        self.note("GEO-3", "proved-modulo", ["GEO-1#C1", "GEO-1#C2"], items=None)
        kb = self.nb_check()
        self.assertEqual(kb.errors, [])
        self.assertIn("2 objects, 1 edges.", s1kb.view_graph(kb))
        self.assertEqual([x for x in s1kb._edges_of(kb, kb.entities["GEO-3"])
                          if x[1] == "modulo"], [("GEO-1", "modulo")])
        self.note("GEO-3", "proved-modulo", ["GEO-1#C7"], items=None)
        self.assertIn("GEO-1 has no item C7", " ".join(self.nb_check().errors))
        self.note("GEO-3", "proved-modulo", ["GEO-1#C1"], items=None)
        discharge.apply("s1:GEO-3", self.nb)
        v2 = s1kb.load_kb(self.nb).entities["GEO-3"].v2
        self.assertEqual(v2["status"], "proved")
        self.assertIn("inputs s1:GEO-1#C1 proved", v2["history"][0])


if __name__ == "__main__":
    unittest.main()
