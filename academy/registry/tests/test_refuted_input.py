"""#203 point 6, the human's decision of 2026-12-29: ``proved-modulo`` an input that has since
been refuted is refused, on every route, and the refusal names the input and what can be done.
Records that rest on one already keep their status: ``check`` and ``stale`` report them."""

import json
import unittest

import test_items_keeper as K
import test_tabled_grounds as T
from _util import write
import registry
from registry import cli
from registry.core import discharge, itemedit, tabled
from registry.profiles import fsl, s1kb


class RefutedInput(K.KeeperFixture):
    """The lab's records, and a notebook beside it."""

    def bad(self, cid="in-x", status="refuted", history=(), **fields):
        """A lab record at ``status``; ``fields`` replace its lines, ``history`` rows go first."""
        self.plain(cid, status)
        p = self.lab / "claims" / "lab" / (cid + ".md")
        t = p.read_text(encoding="utf-8")
        for k, v in fields.items():
            old = next(ln for ln in t.splitlines() if ln.startswith(k + ":"))
            t = t.replace(old, "%s: %s" % (k, v), 1)
        t = t.replace("history:\n", "history:\n" + "".join("  - %s\n" % h for h in history), 1)
        p.write_text(t, encoding="utf-8")
        registry.clear_cache()

    def note(self, eid, status, items="", lifecycle="active", supersedes=""):
        t = K.NB.format(id=eid, status=status, modulo="", struct=(
            'hypotheses:\n  H1: "a hypothesis."\nitems:\n  %s\n' % items) if items else "")
        if not items:
            t = t.replace("**", "")
        t = t.replace("lifecycle: active", "lifecycle: " + lifecycle).replace(
            "supersedes: []", "supersedes: [%s]" % supersedes)
        write(self.nb / "objects" / "claim" / (eid + ".md"), t)
        registry.clear_cache()

    def why(self, item):
        registry.clear_cache()
        got = discharge.refuted_input(item, "lab", self.lab)
        return got and got["why"]

    def set(self, modulo, status="proved-modulo", item=None, grounds=None, human=False):
        """The change of ``lab:s`` (or its item) on agreeing reviews; the refusal, or None."""
        p = self.lab_claim(c1="sketch", c2="sketch", status="sketch", modulo=())
        g = grounds or self.grounds("s", item or "C2", modulo=modulo)
        before = p.read_bytes()
        try:
            if item:
                itemedit.set_item("lab:s", self.lab, item, status, g, human=human)
            else:
                g = {k: v for k, v in g.items() if k not in ("item", "item_hash")}
                fsl.set_status(self.lab, "lab:s", status, g, human=human)
        except (itemedit.Refused, fsl.Refused) as exc:
            self.assertEqual(p.read_bytes(), before)
            return str(exc)
        return None

    # -- which inputs are refuted -----------------------------------------------------
    def test_a_refuted_record_and_its_item(self):
        self.bad()
        self.bad("in-y", "refuted-as-stated")
        self.note("GEO-1", "refuted", "C1: [proved]\n  C2: [refuted]")
        for item, said in (("lab:in-x", "lab:in-x is refuted"), ("in-x", "lab:in-x is refuted"),
                           ("`lab:in-x`", "lab:in-x is refuted"),
                           ("lab:in-y", "lab:in-y is refuted-as-stated"),
                           ("s1:GEO-1#C2", "s1:GEO-1#C2 is refuted"),
                           ("s1:GEO-1", "s1:GEO-1 is refuted")):
            with self.subTest(item=item):
                self.assertIn(said, self.why(item))

    def test_what_is_not_refuted(self):
        self.bad("in-c", "conjectured")
        self.note("GEO-1", "refuted", "C1: [proved]\n  C2: [refuted]")
        for item in ("lab:in-a", "lab:in-b", "lab:in-c", "s1:GEO-1#C1", "s1:GEO-1#C9", "lab:none",
                     "nowhere:x", "bib:AW21#Thm1.1", "the refuted estimate", ""):
            with self.subTest(item=item):
                self.assertIsNone(self.why(item))

    def test_a_retired_input(self):
        """Merely superseded: today's rule. Refuted when it was superseded: refuted."""
        self.note("GEO-1", "proved", lifecycle="superseded")
        self.note("GEO-2", "proved", supersedes="GEO-1")
        self.assertIsNone(self.why("s1:GEO-1"))
        self.note("GEO-1", "refuted-as-stated", lifecycle="superseded")
        self.assertIn("s1:GEO-2 replaces it", self.why("s1:GEO-1"))
        self.note("GEO-1", "proved", lifecycle="superseded")
        self.note("GEO-2", "refuted", supersedes="GEO-1")       # the same statement, renamed
        self.assertIn("s1:GEO-1, now s1:GEO-2, is refuted", self.why("s1:GEO-1"))
        p = self.nb / "objects" / "claim" / "GEO-2.md"          # another statement: not this one
        p.write_text(p.read_text(encoding="utf-8").replace("one.", "one more."), encoding="utf-8")
        self.assertIsNone(self.why("s1:GEO-1"))

    def reworded(self, eid):
        p = self.nb / "objects" / "claim" / (eid + ".md")
        p.write_text(p.read_text(encoding="utf-8").replace("one.", "one, weakened."),
                     encoding="utf-8")

    def test_a_refuted_record_in_the_middle_of_the_chain(self):
        """GEO-1, then GEO-2 with its statement, refuted and corrected by GEO-3."""
        self.note("GEO-1", "proved", lifecycle="superseded")
        self.note("GEO-2", "refuted", lifecycle="superseded", supersedes="GEO-1")
        self.note("GEO-3", "conjectured", supersedes="GEO-2")
        self.reworded("GEO-3")
        why = self.why("s1:GEO-1")
        self.assertIn("s1:GEO-1, now s1:GEO-2, is refuted", why or "accepted")
        self.assertIn("s1:GEO-3 replaces it", why)
        self.note("GEO-2", "proved", lifecycle="superseded", supersedes="GEO-1")
        self.note("GEO-3", "refuted", supersedes="GEO-2")               # two steps away
        self.assertIn("now s1:GEO-3, is refuted", self.why("s1:GEO-1") or "accepted")
        self.reworded("GEO-3")                  # the correction is refuted, not the statement
        self.assertIsNone(self.why("s1:GEO-1"))
        self.note("GEO-2", "conjectured", lifecycle="superseded", supersedes="GEO-1")
        self.reworded("GEO-2")                  # a wording taken back: the statement is refuted
        self.note("GEO-3", "refuted", supersedes="GEO-2")
        self.assertIn("now s1:GEO-3, is refuted", self.why("s1:GEO-1") or "accepted")
        (self.nb / "objects" / "claim" / "GEO-2.md").unlink()           # a chain with a gap ends
        self.assertIsNone(self.why("s1:GEO-1"))

    def test_a_chain_that_closes_on_itself(self):
        self.note("GEO-1", "proved", lifecycle="superseded", supersedes="GEO-2")
        self.note("GEO-2", "proved", lifecycle="superseded", supersedes="GEO-1")
        self.assertIsNone(self.why("s1:GEO-1"))
        self.note("GEO-1", "proved", lifecycle="superseded")            # beyond the first record
        self.note("GEO-2", "proved", lifecycle="superseded", supersedes="GEO-1, GEO-3")
        self.note("GEO-3", "proved", lifecycle="superseded", supersedes="GEO-2")
        self.assertIsNone(self.why("s1:GEO-1"))

    def test_an_item_of_a_retired_record(self):
        two = "C1: [%s]\n  C2: [%s]"
        self.note("GEO-1", "proved", two % ("proved", "proved"), lifecycle="superseded")
        self.note("GEO-2", "refuted", two % ("refuted", "proved"), supersedes="GEO-1")
        why = self.why("s1:GEO-1#C1")
        self.assertIn("s1:GEO-1#C1, now s1:GEO-2#C1, is refuted", why or "accepted")
        self.assertIsNone(self.why("s1:GEO-1#C2"))                      # that one stands
        self.assertIsNone(self.why("s1:GEO-1#C9"))
        self.note("GEO-2", "refuted", two % ("refuted", "proved"), lifecycle="superseded",
                  supersedes="GEO-1")
        self.note("GEO-3", "proved", two % ("proved", "proved"), supersedes="GEO-2")
        self.reworded("GEO-3")
        self.assertIn("now s1:GEO-2#C1, is refuted", self.why("s1:GEO-1#C1") or "accepted")
        self.note("GEO-1", "proved", two % ("proved", "proved"))        # live: its own word
        self.assertIsNone(self.why("s1:GEO-1#C1"))

    # -- the refusal ------------------------------------------------------------------
    def test_every_route_of_a_lab_or_paper_record(self):
        self.bad()
        for kw in ({}, {"item": "C2"}):
            for human in (None, {"basis": "human", "quote": "yes", "modulo": ["lab:in-x"]}):
                with self.subTest(human=bool(human), **kw):
                    got = self.set(["lab:in-x"], grounds=human, human=bool(human), **kw)
                    self.assertIn("lab:in-x is refuted", got or "accepted")
                    self.assertIn("open or sketch", got)
        self.assertIsNone(self.set(["lab:in-b"]))
        self.assertIsNone(self.set(["lab:in-b"], item="C2"))

    def test_what_can_be_done_is_said(self):
        self.bad()
        self.assertIn("a proof that does not use it", self.why("lab:in-x"))
        self.note("GEO-1", "refuted-as-stated")
        self.note("GEO-2", "proved", supersedes="GEO-1")
        self.assertIn("s1:GEO-2 replaces it", self.why("s1:GEO-1"))
        self.note("GEO-3", "refuted", "C1: [proved]\n  C2: [refuted]")
        self.assertIn("name s1:GEO-3#C1", self.why("s1:GEO-3"))

    def test_other_statuses_are_not_asked(self):
        self.bad()
        self.assertEqual(discharge.refuted_problems("sketch", ["lab:in-x"], "lab", self.lab), [])
        self.assertEqual(len(discharge.refuted_problems(
            "proved-modulo", ["lab:in-x", "lab:in-b"], "lab", self.lab)), 1)

    def test_the_table_does_not_ask_to_name_it(self):
        """The runs rest on an input refuted since; the grounds leave it out."""
        self.bad()
        why = tabled.lost("lab:in-x", "lab", self.lab, [])
        self.assertIn("lab:in-x is refuted", why)
        self.lab_claim(c1="sketch", c2="sketch", status="sketch", modulo=())
        g = self.grounds("s", "C2", modulo=["lab:in-b"])
        for run in "AB":
            p = self.lab / "reviews" / "s" / (run + ".md")
            p.write_text(p.read_text(encoding="utf-8").replace(
                "agent:", "items: C1 CONFIRMED; C2 CONFIRMED modulo lab:in-b, lab:in-x\nagent:"),
                encoding="utf-8")
        with self.assertRaises(itemedit.Refused) as cm:
            itemedit.set_item("lab:s", self.lab, "C2", "proved-modulo", g)
        self.assertIn("lab:in-x is refuted", str(cm.exception))
        self.assertNotIn("add it to grounds.modulo", str(cm.exception))

    def test_a_sibling_that_rests_on_one_does_not_reach_proved_modulo_with_it(self):
        """The record would become proved-modulo a refuted input by its other item."""
        self.bad()
        self.lab_claim(c1="proved-modulo, lab:in-x", c2="sketch", status="sketch", modulo=())
        g = self.grounds("s", "C2")
        with self.assertRaises(itemedit.Refused) as cm:
            itemedit.set_item("lab:s", self.lab, "C2", "proved", g)
        self.assertIn("item C1", str(cm.exception))
        # a record that is proved-modulo it already keeps its status, its other items move
        self.lab_claim(c1="proved-modulo, lab:in-x", c2="proved-modulo, lab:in-b",
                       modulo=("lab:in-b", "lab:in-x"))
        itemedit.set_item("lab:s", self.lab, "C2", "proved", self.grounds("s", "C2"))
        self.assertEqual(self.rec("s").status, "proved-modulo")

    # -- what rests on one already ----------------------------------------------------
    def checked(self):
        registry.clear_cache()
        claims, perrs = fsl.load(fsl.registry_root(self.lab))
        errs, warns = fsl.check(claims, repo=self.lab)
        self.assertEqual(perrs + errs, [])
        return [w for w in warns if "refuted" in w]

    def test_a_record_that_rests_on_one_is_reported_and_not_changed(self):
        p = self.lab_claim()                        # C2 and the record modulo lab:in-b
        self.assertEqual(self.checked(), [])
        self.bad("in-b")
        before = p.read_bytes()
        (w,) = self.checked()
        self.assertIn("item C2 is proved-modulo lab:in-b", w)
        self.assertIn("lab:in-b is refuted", w)
        self.assertEqual(p.read_bytes(), before)
        got = discharge.rests_on_refuted(self.store())
        self.assertEqual([(g["qid"], g["item"], g["input"], g["kind"]) for g in got],
                         [("lab:s", "C2", "lab:in-b", "refuted-input")])
        self.assertEqual(discharge.rests_on_refuted(self.store(), {"in-a"}), [])

    def test_a_retired_record_is_not_reported(self):
        self.lab_claim()
        self.bad("in-b")
        p = self.lab / "claims" / "lab" / "s.md"
        p.write_text(p.read_text(encoding="utf-8").replace("lifecycle: active", "lifecycle: dropped"),
                     encoding="utf-8")
        self.assertEqual(discharge.rests_on_refuted(self.store()), [])

    def test_the_stale_command_lists_it(self):
        self.lab_claim()
        self.bad("in-b")
        (self.tmp / "Library" / "reviews").mkdir(parents=True)
        lib = K.mock.patch("registry.core.stale.reviews_root",
                           return_value=self.tmp / "Library" / "reviews")
        with lib:
            rc, out, err = K.quiet(cli.main, ["--repo", str(self.lab), "stale"])
            self.assertEqual(rc, 0, err)
            self.assertIn("1 proved modulo a refuted input", out)
            self.assertIn("lab:s item C2  proved-modulo lab:in-b", out)
            rc, out, err = K.quiet(cli.main, ["--repo", str(self.lab), "stale", "--json"])
        got = json.loads(out)
        self.assertEqual([i["qid"] for i in got["refuted_inputs"]], ["lab:s"])
        self.assertNotIn("lab:s", [i["qid"] for i in got["items"]])     # nothing to file

    def test_a_notebook_reports_it_too(self):
        self.note("GEO-1", "refuted")
        self.note("GEO-2", "proved-modulo")
        p = self.nb / "objects" / "claim" / "GEO-2.md"
        p.write_text(p.read_text(encoding="utf-8").replace("lifecycle:", "modulo: [GEO-1]\nlifecycle:"),
                     encoding="utf-8")
        registry.clear_cache()
        kb = s1kb.load_kb(self.nb)
        s1kb.run_check(kb)
        self.assertEqual(kb.errors, [])
        (w,) = [w for w in kb.warnings if "refuted" in w]
        self.assertIn("GEO-2.md", w)
        self.assertIn("s1:GEO-1 is refuted", w)


class NotebookSetStatus(unittest.TestCase):
    """``set-status`` of a notebook, the MCP tool's route too."""

    H = T.NotebookSetStatus.H
    rec, verdicts, path, set, v2 = H.rec, H.verdicts, H.path, H.set, H.v2
    setUp = T.NotebookSetStatus.setUp
    landed, refused = T.NotebookSetStatus.landed, T.NotebookSetStatus.refused

    def test_a_refuted_input(self):
        self.rec("FND-4", "refuted", "", "")
        v = self.landed()
        for extra in ([], ["--human", "I say so"]):
            with self.subTest(extra=extra):
                self.refused(v, "proved-modulo", "--modulo", "FND-4", *extra,
                             words=["flat:FND-4 is refuted", "open or sketch"])
        self.rec("FND-1", "sketch", "modulo: [FND-4]\n", "FND-2")       # the record's own
        self.refused(v, "proved-modulo", words=["flat:FND-4 is refuted"])
        rc, err = self.set("FND-1", "proved-modulo", "--verdict", v, "--modulo", "FND-3")
        self.assertEqual(rc, 0, err)


if __name__ == "__main__":
    unittest.main()
