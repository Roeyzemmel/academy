"""#194: two records that say CONFIRMED do not end the check of a proved status. The decision
table is asked about the same runs: every input it leaves the status on is in the grounds'
modulo or established now, and a run on a model that is not a primary confirms nothing. On
every route: one item, the whole record (lab, paper), a notebook's set-status."""

import json
import os
import unittest

import test_items_keeper as K
import test_s1_modulo_independent as S
from _util import write
from registry.core import discharge, itemedit, stale, tabled
from registry.profiles import fsl


class TabledGrounds(K.KeeperFixture):
    ITEMS = "C1 CONFIRMED; C2 CONFIRMED modulo lab:in-b"

    def edit(self, run, *pairs):
        p = self.lab / "reviews" / "s" / (run + ".md")
        t = p.read_text(encoding="utf-8")
        for old, new in pairs:
            self.assertIn(old, t)
            t = t.replace(old, new)
        p.write_text(t, encoding="utf-8")

    def runs(self, key="C2", modulo=(), lines="items: %s\nmodulo: lab:in-b\n" % ITEMS, **kw):
        self.lab_claim(c1="sketch", c2="sketch", status="sketch", modulo=())
        g = self.grounds("s", key, modulo=modulo, **kw)
        for run in "AB":
            self.edit(run, ("agent:", lines + "agent:"))
        return g

    def whole(self, *a, **k):
        g = self.runs(*a, **k)
        g.pop("item", None)
        g.pop("item_hash", None)
        return g

    def refused(self, call, *words):
        p = self.lab / "claims" / "lab" / "s.md"
        before = p.read_bytes()
        with self.assertRaises((itemedit.Refused, fsl.Refused)) as cm:
            call()
        self.assertEqual(p.read_bytes(), before)
        for w in words:
            self.assertIn(w, str(cm.exception))

    def test_an_item_with_an_open_input_is_not_proved(self):
        # the shape of T-2775, item C2: both records CONFIRMED, the item modulo an open input
        for kw in ({}, {"item_hash": False}):
            with self.subTest(**kw):
                g = self.runs(**kw)
                self.refused(lambda g=g: itemedit.set_item("lab:s", self.lab, "C2", "proved", g),
                             "item C2 modulo lab:in-b", "lab:in-b is open")
        itemedit.set_item("lab:s", self.lab, "C2", "proved-modulo", self.runs(modulo=["lab:in-b"]))
        self.assertEqual(self.rec("s").fields["items"]["C2"], ["proved-modulo", "lab:in-b"])
        g = self.runs(key="C1")         # the other item rests on nothing
        itemedit.set_item("lab:s", self.lab, "C1", "proved", g)
        self.assertEqual(self.rec("s").fields["items"]["C1"], ["proved"])

    def test_one_input_of_two_is_not_enough(self):
        lines = "items: C1 CONFIRMED; C2 CONFIRMED modulo lab:in-b, lab:in-c\n"
        self.plain("in-c", "sketch")
        g = self.runs(modulo=["lab:in-b"], lines=lines)
        self.refused(lambda: itemedit.set_item("lab:s", self.lab, "C2", "proved-modulo", g),
                     "modulo lab:in-c", "add it to grounds.modulo")

    def test_an_input_established_now_is_no_loss(self):
        g = self.runs(lines="items: C1 CONFIRMED; C2 CONFIRMED modulo lab:in-a\n")
        itemedit.set_item("lab:s", self.lab, "C2", "proved", g)
        self.assertEqual(self.rec("s").fields["items"]["C2"], ["proved"])

    def test_the_whole_record(self):
        g = self.whole()
        self.refused(lambda: fsl.set_status(self.lab, "lab:s", "proved", g),
                     "the claim modulo lab:in-b", "lab:in-b is open")
        fsl.set_status(self.lab, "lab:s", "proved-modulo", dict(g, modulo=["lab:in-b"]))
        self.assertEqual(self.rec("s").status, "proved-modulo")

    def test_a_non_primary_model_confirms_nothing(self):
        for new in ("model: claude-sonnet-5-5\n", ""):
            for key in ("C1", None):
                with self.subTest(model=new, key=key):
                    g = self.runs(key="C1") if key else self.whole(lines="")
                    self.edit("B", ("model: claude-opus-5-5\n", new))
                    self.refused(
                        (lambda g=g: itemedit.set_item("lab:s", self.lab, "C1", "proved", g)) if key
                        else (lambda g=g: fsl.set_status(self.lab, "lab:s", "proved", g)),
                        "proposes no status", "not a primary")

    def test_runs_that_differ_are_settled_first(self):
        g = self.whole(modulo=["lab:in-b"], lines="modulo: lab:in-b\n")
        self.edit("B", ("modulo: lab:in-b\n", "modulo: none\n"))
        self.refused(lambda: fsl.set_status(self.lab, "lab:s", "proved-modulo", g),
                     "settle-dependencies")
        # the settler's record: the input is used only formally (case 14), so it is dropped
        write(self.lab / "reviews" / "s" / "S.json",
              '{"readings": {"differ": false, "evidence": ""}, "inputs": [{"input": "lab:in-b", '
              '"case": 14, "chosen": "", "sources": [], "line": "by the convention", "remark": '
              '"", "evidence": "x"}]}')
        fsl.set_status(self.lab, "lab:s", "proved", {k: v for k, v in g.items() if k != "modulo"})
        self.assertEqual(self.rec("s").status, "proved")

    def test_a_disagreement_waits_for_the_ruling_whatever_the_grounds_name(self):
        """The union too is the human's to choose (docs/protocol.md 6.3): test_tabled_review
        applies the rulings."""
        g = self.whole(modulo=["lab:in-b"], lines="modulo: lab:in-b\nblocking: step 3\n")
        self.edit("B", ("modulo: lab:in-b\n", "modulo: none\n"))
        for status, grounds in (("proved", dict(g, modulo=None)), ("proved-modulo", g)):
            self.refused(lambda s=status, x=grounds: fsl.set_status(self.lab, "lab:s", s, x),
                         "disagreement", "lab:in-b", "the human's ruling", "grounds.ruling")

    def test_without_the_table_nothing_is_proved(self):
        g = self.runs(key="C1")
        with K.mock.patch.object(stale, "decision_table", return_value=None):
            self.refused(lambda: itemedit.set_item("lab:s", self.lab, "C1", "proved", g),
                         "decision table")

    def test_other_grounds_are_not_asked(self):
        self.lab_claim(c1="sketch", c2="sketch", status="sketch", modulo=())
        for g, status in (({"basis": "human", "quote": "yes"}, "proved"),
                          ({"basis": "proof", "note": "x"}, "sketch"), (None, "proved")):
            self.assertEqual(tabled.grounds_problems(self.store(), "s", status, g, lambda r: r), [])


class NotebookSetStatus(unittest.TestCase):
    """``registry.py set-status`` on a notebook: the route of the MCP tool too."""

    H = S.FlatShapedHome
    rec, verdicts, path, set, v2 = H.rec, H.verdicts, H.path, H.set, H.v2

    def setUp(self):
        self.H.setUp(self)
        # a workspace of its own: `flat:` is this home, whatever workspace the machine has
        ws = self.root / "workspace.json"
        write(ws, json.dumps({"instances": {"researcher@flat": {
            "role": "researcher", "ns": "flat", "home": str(self.root)}}}))
        env = K.mock.patch.dict(os.environ, {"ACADEMY_WORKSPACE": str(ws)})
        env.start()
        self.addCleanup(env.stop)

    def landed(self, *pairs):
        v = self.verdicts("FND-1")
        for run in "AB":
            p = self.root / "audits" / "FND-1" / "2026-10-12-T-0001" / (run + ".md")
            t = p.read_text(encoding="utf-8")
            for old, new in pairs:
                t = t.replace(old, new)
            p.write_text(t, encoding="utf-8")
        return v

    def refused(self, v, *argv, words=()):
        before = self.path().read_bytes()
        rc, err = self.set("FND-1", *argv, "--verdict", v)
        self.assertEqual(rc, 1, err)
        self.assertEqual(self.path().read_bytes(), before)
        for w in words:
            self.assertIn(w, err)

    def test_an_open_input_of_the_runs_is_named(self):
        v = self.landed(("landed_by", "modulo: [flat:FND-3]\nlanded_by"))
        self.refused(v, "proved", words=["modulo flat:FND-3", "FND-3 is sketch"])
        self.refused(v, "proved-modulo", "--modulo", "FND-2", words=["modulo flat:FND-3"])
        rc, err = self.set("FND-1", "proved-modulo", "--verdict", v, "--modulo", "FND-3")
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.v2()["modulo"], ["FND-3"])
        # the record's own modulo is kept, and is compared as well
        self.assertEqual(self.set("FND-1", "proved-modulo", "--verdict", v)[0], 0)

    def test_an_established_input_and_a_human_word(self):
        v = self.landed(("landed_by", "modulo: [flat:FND-2]\nlanded_by"))
        self.assertEqual(self.set("FND-1", "proved", "--verdict", v)[0], 0)
        v = self.landed(("landed_by", "modulo: [flat:FND-3]\nlanded_by"))
        rc, err = self.set("FND-1", "proved", "--verdict", v, "--human", "I checked it")
        self.assertEqual(rc, 0, err)

    def test_the_ruling_and_the_checked_citations_reach_the_table(self):
        v = self.landed(("landed_by", "modulo: [bib:K14#\u00a72.1]\nlanded_by"))
        cards = self.root / "cards"
        write(cards / "K14" / "a.md", "---\nkey: K14\npinpoint: 'NEW, \u00a72.1 Points'\nverdict: match\n---\n")
        with K.mock.patch.object(discharge, "library_cards", return_value=cards):
            self.refused(v, "proved", words=["grounds.established"])
            rc, err = self.set("FND-1", "proved", "--verdict", v, "--established", "bib:K14#\u00a72.1")
        self.assertEqual(rc, 0, err)
        p = self.root / "audits" / "FND-1" / "2026-10-12-T-0001" / "B.md"
        p.write_text(p.read_text(encoding="utf-8").replace("modulo: [bib:K14#\u00a72.1]", "modulo: []"),
                     encoding="utf-8")
        self.refused(v, "proved", words=["settle-dependencies", "grounds.ruling"])
        self.refused(v, "proved", "--ruling", "T-0777", words=["grounds.ruling T-0777 cannot be applied"])
        with K.mock.patch.object(tabled, "_ruled", return_value=tabled._said("proved", ())):
            rc, err = self.set("FND-1", "proved", "--verdict", v, "--ruling", "T-0777")
        self.assertEqual(rc, 0, err)
        row = self.v2()["history"][0]                       # what core.stale.ruled reads back
        self.assertIn("2026-10-12-T-0001/A.md on ruling T-0777)", row)
        write(p.parent / "decision.md", "- outcome: `settle-dependencies`\n")
        rec = type("R", (), {"fields": {"history": [row]}})()
        self.assertEqual(stale.ruled(rec, p.parent)["pass"], "2026-10-12-T-0001")

    def test_a_non_primary_model(self):
        v = self.landed(("claude-opus-5-5", "claude-sonnet-5-5"))
        self.refused(v, "proved", words=["not a primary"])


if __name__ == "__main__":
    unittest.main()
