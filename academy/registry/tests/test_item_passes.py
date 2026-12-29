"""#200, second half (the human's decision of 2026-12-29): when a sibling item is reworded, a
pass on an item still counts if the item's hash and the ``shared`` hash its ``items.json``
records are both the current ones. The weaker-word rule reads the same hashes, a pass without
``items.json`` keeps the whole-statement rule, and every reader agrees."""
import json
import shutil
import unittest

import test_item_input_drift as D
import test_keeper_grounds_review as R
from _util import write

import registry
from registry.core import discharge, federation, itemedit, stale

BOTH = "items: C1 CONFIRMED; C2 CONFIRMED\n"
C1_GAP = "items: C1 GAP; C2 CONFIRMED\n"


def recorded(st, rid, pass_, **over):
    """What ``reviews.py new-pass`` writes for the statement as it stands."""
    s = st.structure(rid)
    return dict({"subject": "%s:%s" % (st.ns, rid), "pass": pass_, "statement_hash":
                 st.statement_hash(rid), "shared": s["shared"], "items": s["hashes"]}, **over)


class PassFixture(D.DriftFixture):
    """The record is ``sketch``, its C1 ``proved`` and its C2 ``sketch``, unless said."""

    def store(self):
        registry.clear_cache()
        return federation.store("paper", self.bi)

    def noted(self, name, items_json=True, a=None, b=None, **over):
        """A closed pass on the statement as it stands, C1 confirmed and C2 a gap."""
        gap = ("GAP", self.GAP_C2)
        d = self.items_pass(name, self.hash_of("lem:two"), a or gap, b or gap)
        if items_json:
            write(d / "items.json", json.dumps(recorded(self.store(), "lem:two", name, **over)))
        return d

    def edit(self, old, new):
        self.assertIn(old, self.tex["a.tex"])
        self.tex["a.tex"] = self.tex["a.tex"].replace(old, new)
        self._write_tex()

    def record(self, status, c1="proved", c2="proved"):
        text = R.StaleItemInput.REC.format(status=status, c2=c2).replace(
            "C1: [proved]", "C1: [%s]" % c1)
        if status == "proved-modulo":
            text = text.replace("lifecycle:", "modulo:\n  - lem:bar\nlifecycle:")
        write(self.bi / "claims" / "paper" / "lem__two.md", text)
        registry.clear_cache()


    def reword_run(self, name, verdict, items="", items_json=True):
        """A reword pass on the statement as it stands: its one run R says ``verdict``."""
        d = self.run_record("lem:two", name, "R", self.hash_of("lem:two"), verdict,
                            extra="mode: reword\nbase_pass: 2026-12-01-T-1\nbase_hash: %s\n"
                                  "reword_scope: equivalent\n%s" % ("0" * 16, items))
        write(d / "decision.md", "# decision\n\n- outcome: `reword-gap`\n")
        if items_json:
            write(d / "items.json", json.dumps(recorded(self.store(), "lem:two", name)))
        return d

    def negatives(self):
        """``(what, write)`` of a later pass that is negative on C1 or on the whole."""
        name = "2026-12-02-T-2"
        for ij in (True, False):
            for verdict in ("GAP", "DISPROVED", "PLAUSIBLE"):
                run = (verdict, "")
                yield "A and B %s, no items line, %s" % (verdict, ij), \
                    lambda r=run, j=ij: self.noted(name, items_json=j, a=r, b=r)
                yield "R %s, no items line, %s" % (verdict, ij), \
                    lambda v=verdict, j=ij: self.reword_run(name, v, items_json=j)
            only2, whole = ("GAP", "items: C2 GAP\n"), ("GAP", BOTH)
            yield "no word on C1, %s" % ij, \
                lambda j=ij, r=only2: self.noted(name, items_json=j, a=r, b=r)
            yield "a doubt no item carries, %s" % ij, \
                lambda j=ij, r=whole: self.noted(name, items_json=j, a=r, b=r)
            yield "R, C1 GAP, %s" % ij, lambda j=ij: self.reword_run(name, "GAP", C1_GAP, j)

    def forget(self, name):
        shutil.rmtree(str(stale.subject_dir(self.lib / "reviews", "paper:lem:two") / name))
        registry.clear_cache()


class ItemPasses(PassFixture):
    # -- an input ---------------------------------------------------------------------
    def test_a_reworded_sibling_leaves_the_item(self):
        self.noted("2026-12-01-T-1")
        self.edit("the second.", "the second, repaired.")
        self.assertEqual(self.reads(), (True, ""))

    def test_a_pass_confirmed_as_a_whole_carries_its_items_too(self):
        self.noted("2026-12-01-T-1", a=("CONFIRMED", ""), b=("CONFIRMED", ""))
        self.edit("the second.", "the second, repaired.")
        self.assertTrue(self.reads()[0])

    def test_without_items_json_today_s_rule(self):
        self.noted("2026-12-01-T-1", items_json=False)
        self.edit("the second.", "the second, repaired.")
        ok, why = self.reads()
        self.assertFalse(ok)
        self.assertIn("no review pass confirms it on the current statement", why)

    def test_the_item_or_what_the_items_share_reworded(self):
        self.noted("2026-12-01-T-1")
        was = self.tex["a.tex"]
        for old, new in (("the first.", "the first, stronger."),
                         ("Let $S$ be compact.", "Let $S$ be closed."),
                         ("\\end{enumerate}", "\\item\\label{it:C3} a third.\n\\end{enumerate}")):
            self.edit(old, new)
            self.assertFalse(self.reads()[0], new)
            self.tex["a.tex"] = was
            self._write_tex()
        self.assertTrue(self.reads()[0])

    def test_a_changed_hypothesis_of_the_record(self):
        """The paper's hypotheses stand in the record, in no statement hash."""
        self.noted("2026-12-01-T-1")
        self.edit("the second.", "the second, repaired.")
        p = self.bi / "claims" / "paper" / "lem__two.md"
        write(p, p.read_text(encoding="utf-8").replace("H1: compact", "H1: closed"))
        self.assertFalse(self.reads()[0])

    def test_an_items_json_that_is_not_the_runs(self):
        for n, over in enumerate((
                {"statement_hash": "0123456789abcdef"}, {"subject": "paper:lem:bar"},
                {"pass": "2026-12-09-T-9"}, {"shared": None}, {"shared": ""}, {"items": {}},
                {"items": ["C1"]})):
            self.noted("2026-12-0%d-T-%d" % (n + 1, n + 1), **over)
        d = self.noted("2026-12-08-T-8")
        write(d / "items.json", "{")
        self.assertTrue(self.reads()[0])                    # the whole statement, as today
        self.edit("the second.", "the second, repaired.")
        self.assertFalse(self.reads()[0])

    def test_two_statements_without_a_shared_hash_are_not_one(self):
        """An item text that stands twice gives ``shared`` None on both sides."""
        self.edit("\\end{enumerate}", "\\end{enumerate} \\item\\label{it:C1} the first.\n")
        st = self.store()
        self.assertIsNone(st.structure("lem:two")["shared"])
        self.noted("2026-12-01-T-1")
        self.edit("the second.", "the second, repaired.")
        self.assertFalse(self.reads()[0])

    # -- the weaker word --------------------------------------------------------------
    def test_a_later_weaker_word_on_the_same_hashes_stops_it(self):
        self.noted("2026-12-01-T-1")
        self.edit("the second.", "the second, repaired.")
        self.noted("2026-12-02-T-2", a=("GAP", C1_GAP), b=("GAP", C1_GAP))
        self.edit("repaired.", "repaired again.")
        ok, why = self.reads()
        self.assertFalse(ok)
        self.assertIn("2026-12-02-T-2", why)
        self.noted("2026-12-03-T-3")                        # a newer pass restores it
        self.edit("repaired again.", "repaired once more.")
        self.assertTrue(self.reads()[0])

    def test_a_weaker_word_on_the_same_item_stops_the_whole_statement_s_pass_too(self):
        """The statement went back to a wording an older pass confirmed."""
        self.noted("2026-12-01-T-1")
        self.edit("the second.", "the second, repaired.")
        self.noted("2026-12-02-T-2", a=("GAP", C1_GAP), b=("GAP", C1_GAP))
        self.edit("the second, repaired.", "the second.")
        self.assertFalse(self.reads()[0])

    def test_a_later_weaker_word_on_another_wording_of_the_item(self):
        self.noted("2026-12-01-T-1")
        self.edit("the first.", "the first, stronger.")
        self.noted("2026-12-02-T-2", a=("GAP", C1_GAP), b=("GAP", C1_GAP))
        self.edit("the first, stronger.", "the first.")
        self.edit("the second.", "the second, repaired.")
        self.assertTrue(self.reads()[0])

    def test_a_later_weaker_word_on_a_text_not_known(self):
        """No ``items.json``: whether that run read the item as it stands cannot be told."""
        self.noted("2026-12-01-T-1")
        self.edit("the second.", "the second, repaired.")
        self.noted("2026-12-02-T-2", items_json=False, a=("GAP", C1_GAP), b=("GAP", C1_GAP))
        self.edit("repaired.", "repaired again.")
        ok, why = self.reads()
        self.assertFalse(ok)
        self.assertIn("2026-12-02-T-2", why)
        self.edit("the second, repaired again.", "the second.")
        self.assertTrue(self.reads()[0])                    # the whole statement, as today

    def test_a_later_negative_pass_of_any_form_stops_what_counts_by_its_hashes(self):
        """The review of 8d48957: reword runs were skipped, and a run that gives the item no
        word of its own was read as saying nothing."""
        self.noted("2026-12-01-T-1")
        self.edit("the second.", "the second, repaired.")
        self.assertTrue(self.reads()[0])
        for what, later in self.negatives():
            with self.subTest(what):
                later()
                ok, why = self.reads()
                self.assertFalse(ok)
                self.assertIn("2026-12-02-T-2", why)
                self.forget("2026-12-02-T-2")
        self.noted("2026-12-02-T-2")                        # C2 a gap, C1 confirmed again
        self.assertTrue(self.reads()[0])
        self.reword_run("2026-12-03-T-3", "GAP", self.GAP_C2)       # so does R
        self.assertTrue(self.reads()[0])

    def test_a_later_negative_pass_on_another_wording_of_the_item(self):
        self.noted("2026-12-01-T-1")
        self.edit("the first.", "the first, stronger.")
        self.noted("2026-12-02-T-2", a=("DISPROVED", ""), b=("DISPROVED", ""))
        self.reword_run("2026-12-03-T-3", "GAP")
        self.edit("the first, stronger.", "the first.")
        self.edit("the second.", "the second, repaired.")
        self.assertTrue(self.reads()[0])

    def test_a_whole_word_beside_the_statement_s_own_pass_is_read_as_today(self):
        self.noted("2026-12-01-T-1")
        self.noted("2026-12-02-T-2", a=("GAP", ""), b=("GAP", ""))
        self.assertTrue(self.reads()[0])

    # -- the staleness reader, and an item of a proved record -------------------------------
    def test_a_record_whose_newest_pass_is_negative_stays_listed(self):
        """Every item stood by its own hashes, so the record left the list (8d48957)."""
        self.record("proved")
        self.noted("2026-12-01-T-1")
        self.edit("the first.", "the first, stronger.")
        self.edit("the second.", "the second, repaired.")
        self.noted("2026-12-02-T-2", a=("GAP", C1_GAP), b=("GAP", C1_GAP))
        self.edit("the first, stronger.", "the first.")
        self.assertEqual([i["standing"] for i in self.unreviewed()], [["C1", "C2"]])
        bad = ("DISPROVED", "")
        for later in (lambda n: self.noted(n, a=bad, b=bad),
                      lambda n: self.noted(n, items_json=False, a=bad, b=bad),
                      lambda n: self.noted(n, a=("GAP", BOTH), b=("GAP", BOTH)),
                      lambda n: self.reword_run(n, "GAP", "items: C1 GAP; C2 GAP\n"),
                      lambda n: self.reword_run(n, "GAP")):
            later("2026-12-03-T-3")
            registry.clear_cache()
            self.assertEqual([i["standing"] for i in self.unreviewed()], [[]])
            self.forget("2026-12-03-T-3")

    def test_an_item_of_a_proved_record_whose_sibling_is_reworded(self):
        self.record("proved")
        self.noted("2026-12-01-T-1", a=("CONFIRMED", BOTH), b=("CONFIRMED", BOTH))
        self.assertEqual(self.found(), [])
        self.edit("the second.", "the second, repaired.")
        (it,) = self.found()
        self.assertEqual((it["qid"], it["standing"]), ("paper:lem:two", ["C1"]))
        self.assertIn("C1", stale.warning(it))
        ask = lambda x: discharge.established_now(x, "paper", self.bi)  # noqa: E731
        self.assertTrue(ask("lem:two#C1")["established"])
        self.assertFalse(ask("lem:two#C2")["established"])
        self.assertFalse(ask("lem:two")["established"])
        rc, out = self.cli("stale")
        self.assertIn("item(s) C1", out)

    def test_a_record_whose_every_item_stands_is_not_stale(self):
        """C1 reworded and reviewed, the change taken back while C2 is reworded: no pass is on
        the whole statement, and each item is confirmed as it stands."""
        self.record("proved")
        both = {"a": ("CONFIRMED", BOTH), "b": ("CONFIRMED", BOTH)}
        self.edit("the first.", "the first, stronger.")
        self.noted("2026-12-01-T-1", **both)
        self.edit("the first, stronger.", "the first.")
        self.edit("the second.", "the second, repaired.")
        self.noted("2026-12-02-T-2", **both)
        self.edit("the first.", "the first, stronger.")
        self.assertEqual(self.found() + self.unreviewed(), [])
        self.assertTrue(discharge.established_now("lem:two", "paper", self.bi)["established"])
        self.edit("Let $S$ be compact.", "Let $S$ be closed.")
        self.assertEqual([i["standing"] for i in self.found()], [[]])

    def test_a_record_proved_item_by_item_stays_listed_after_a_negative_pass(self):
        """Each item stands on a pass that confirms it, and the newest pass is a GAP, though on
        another wording of C1: the record stays listed, with the items that stand."""
        self.record("proved")
        self.noted("2026-12-01-T-1")
        self.assertEqual(len(self.unreviewed()), 1)
        self.edit("the first.", "the first, stronger.")
        self.edit("the second.", "the second, repaired.")
        self.noted("2026-12-02-T-2", a=("GAP", C1_GAP), b=("GAP", C1_GAP))
        self.assertEqual(len(self.unreviewed()), 1)
        self.edit("the first, stronger.", "the first.")
        self.assertEqual([i["standing"] for i in self.unreviewed()], [["C1", "C2"]])
        # an open pass whose one run confirms takes nothing back
        self.run_record("lem:two", "2026-12-03-T-3", "A", self.hash_of("lem:two"), "CONFIRMED",
                        extra=BOTH)
        self.assertEqual(len(self.unreviewed()), 1)

    def test_an_open_or_abandoned_pass_beside_items_that_stand(self):
        self.record("proved")
        both = {"a": ("CONFIRMED", BOTH), "b": ("CONFIRMED", BOTH)}
        self.edit("the first.", "the first, stronger.")
        self.noted("2026-12-01-T-1", **both)
        self.edit("the first, stronger.", "the first.")
        self.edit("the second.", "the second, repaired.")
        self.noted("2026-12-02-T-2", **both)
        self.edit("the first.", "the first, stronger.")
        self.assertEqual(self.found(), [])
        h = self.hash_of("lem:two")
        self.run_record("lem:two", "2026-12-03-T-3", "A", h, "CONFIRMED", extra=BOTH)
        self.assertEqual(self.found(), [])
        d = self.run_record("lem:two", "2026-12-04-T-4", "A", h, "GAP", extra=BOTH)
        self.assertEqual(len(self.found()), 1)
        write(d / "abandoned.md", "# abandoned\n")
        self.assertEqual(self.found(), [])
        write(d.parent / ".open" / "2026-12-05-T-5", "")            # a pass without a folder yet
        self.assertEqual(self.found(), [])

    def test_a_stale_record_stays_listed_after_a_negative_pass(self):
        self.record("proved")
        both = {"a": ("CONFIRMED", BOTH), "b": ("CONFIRMED", BOTH)}
        self.noted("2026-12-01-T-1", **both)
        self.edit("the second.", "the second, repaired.")
        self.noted("2026-12-02-T-2", a=("GAP", "items: C1 GAP; C2 CONFIRMED\n"),
                   b=("GAP", "items: C1 CONFIRMED; C2 CONFIRMED\n"))
        self.assertEqual([i["qid"] for i in self.found()], ["paper:lem:two"])

    def test_passes_without_items_json_leave_the_staleness_reader_as_it_is(self):
        self.record("proved")
        self.noted("2026-12-01-T-1", items_json=False)
        self.assertEqual(len(self.unreviewed()), 1)

    def test_a_pass_without_items_json_beside_one_with_it(self):
        """What makes a record stand item by item is the hashes alone: C2 is confirmed only by
        a pass that records none, so it is not said to stand."""
        self.record("proved")
        other = ("GAP", "items: C1 GAP; C2 CONFIRMED\n")
        self.noted("2026-12-01-T-1", items_json=False, a=other, b=other)
        self.edit("the second.", "the second, repaired.")
        self.noted("2026-12-02-T-2")
        self.edit("the second, repaired.", "the second.")
        self.assertEqual([i["standing"] for i in self.unreviewed()], [["C1"]])

    def test_the_file_new_pass_writes(self):
        """End to end: the Expert's own ``pass_items``."""
        rv = stale._load("rv", stale.DT_PATH.parent / "reviews.py", "_academy_test_reviews")
        st = self.store()
        s = st.structure("lem:two")
        d = stale.subject_dir(self.lib / "reviews", "paper:lem:two") / "2026-12-01-T-1"
        rv.pass_items(str(self.lib), "paper:lem:two", d.name, read=lambda _s: {
            "statement_hash": st.statement_hash("lem:two"), "shared": s["shared"],
            "items": s["hashes"]})
        self.assertTrue((d / "items.json").is_file())
        self.noted(d.name, items_json=False)
        self.edit("the second.", "the second, repaired.")
        self.assertTrue(self.reads()[0])


class Keeper(PassFixture):
    """The keeper setting C1 on a pass older than the rewording of C2."""

    def setUp(self):
        super().setUp()
        self.record("sketch", c1="sketch", c2="sketch")

    def grounds(self, name):
        st, d = self.store(), "file:expert@t/reviews/paper/lem-two/%s/" % name
        old = stale.latest_records(stale.subject_dir(self.lib / "reviews", "paper:lem:two") / name)
        return {"basis": "proof", "producer_role": "researcher", "item": "C1",
                "item_hash": st.item_hash("lem:two", "C1"),
                "verdicts": [{"verdict": "CONFIRMED", "run_id": old[k][1]["run_id"],
                              "statement_hash": old[k][1]["statement_hash"],
                              "grader_role": "expert", "ref": d + k + ".md"} for k in "AB"]}

    def ask(self, name="2026-12-01-T-1"):
        g = self.grounds(name)
        st, rec = itemedit.locate("paper:lem:two", self.bi)
        ok, why = itemedit.check_item_grounds(st, rec, "C1", "proved", g)
        return ok, "; ".join(why)

    def reads(self):
        """C1 as an input, once it is recorded proved."""
        self.record("sketch", c2="sketch")
        got = super().reads()
        self.record("sketch", c1="sketch", c2="sketch")
        return got

    def test_the_keeper_takes_it(self):
        self.noted("2026-12-01-T-1")
        self.edit("the second.", "the second, repaired.")
        self.assertTrue(self.ask()[0], self.ask())
        self.assertTrue(self.reads()[0])

    def test_a_discharge_list_is_resolved_here(self):
        """Proof grounds that carry ``discharge``: never the caller's word (#204)."""
        self.noted("2026-12-01-T-1")
        said = [{"input": "lem:two#C2", "id": "paper:lem:two", "status": "proved",
                 "established": True}]
        st, rec = itemedit.locate("paper:lem:two", self.bi)
        ok, why = itemedit.check_item_grounds(st, rec, "C1", "proved", dict(
            self.grounds("2026-12-01-T-1"), modulo=["lem:two#C2"], discharge=said))
        self.assertFalse(ok)
        self.assertIn("'lem:two#C2' is not established", "; ".join(why))

    def test_the_shared_text_changed(self):
        self.noted("2026-12-01-T-1")
        self.edit("Let $S$ be compact.", "Let $S$ be closed.")
        ok, why = self.ask()
        self.assertFalse(ok)
        self.assertIn("share", why)
        self.assertFalse(self.reads()[0])

    def test_without_items_json_the_item_hash_decides_as_today(self):
        self.noted("2026-12-01-T-1", items_json=False)
        self.edit("Let $S$ be compact.", "Let $S$ be closed.")
        self.assertTrue(self.ask()[0])

    def test_a_later_weaker_word(self):
        self.noted("2026-12-01-T-1")
        self.edit("the second.", "the second, repaired.")
        self.noted("2026-12-02-T-2", a=("GAP", C1_GAP), b=("GAP", C1_GAP))
        ok, why = self.ask()
        self.assertFalse(ok)
        self.assertIn("2026-12-02-T-2", why)

    def test_a_later_negative_pass_of_any_form(self):
        """The keeper reads them as :func:`itemread.unconfirmed` does."""
        self.noted("2026-12-01-T-1")
        self.edit("the second.", "the second, repaired.")
        self.assertTrue(self.ask()[0], self.ask())
        for what, later in self.negatives():
            with self.subTest(what):
                later()
                ok, why = self.ask()
                self.assertEqual((ok, self.reads()[0]), (False, False))
                self.assertIn("2026-12-02-T-2", why)
                self.forget("2026-12-02-T-2")

    def test_a_text_not_known_beside_the_statement_s_own_pass(self):
        """The grounds are on the whole statement as it stands: today's rule."""
        self.noted("2026-12-01-T-1")
        self.edit("the second.", "the second, repaired.")
        self.noted("2026-12-02-T-2", items_json=False, a=("GAP", C1_GAP), b=("GAP", C1_GAP))
        self.assertFalse(self.ask()[0])
        self.edit("the second, repaired.", "the second.")
        self.assertEqual((self.ask()[0], self.reads()[0]), (True, True))
        self.noted("2026-12-03-T-3", items_json=False, a=("GAP", C1_GAP), b=("GAP", C1_GAP))
        self.assertEqual((self.ask()[0], self.reads()[0]), (False, False))   # on this very text

    def test_the_table_gives_the_item_hash_on_the_same_hashes(self):
        """What the keeper asks for is what ``decision_table.py`` prints."""
        dt = stale.decision_table()
        d = self.noted("2026-12-01-T-1")

        def grounds():
            st = self.store()
            s = st.structure("lem:two")
            reg = {"hash": st.statement_hash("lem:two"), "shared": s["shared"],
                   "items": {k: {"hash": h} for k, h in s["hashes"].items()}}
            res = dt.decide(dt.read_record(str(d / "A.md")), dt.read_record(str(d / "B.md")),
                            items_of=lambda _q: reg, recorded=dt.items_beside(d / "A.md", "paper:lem:two"))
            return res["items"]["C1"]["grounds"].get("item_hash")
        now = self.store().item_hash("lem:two", "C1")
        self.assertEqual(grounds(), now)
        self.edit("the second.", "the second, repaired.")
        self.assertEqual(grounds(), now)
        self.edit("Let $S$ be compact.", "Let $S$ be closed.")
        self.assertIsNone(grounds())


if __name__ == "__main__":
    unittest.main()
