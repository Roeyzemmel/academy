"""#200, second half (the human's decision of 2026-12-29): when a sibling item is reworded, a
pass on an item still counts if the item's hash and the ``shared`` hash its ``items.json``
records are both the current ones. The weaker-word rule reads the same hashes, a pass without
``items.json`` keeps the whole-statement rule, and every reader agrees."""
import json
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

    # -- the staleness reader, and an item of a proved record -------------------------------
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

    def test_a_record_proved_item_by_item_is_reviewed(self):
        """No pass confirms the whole, and each item stands on one that confirms it."""
        self.record("proved")
        self.noted("2026-12-01-T-1")
        self.assertEqual(len(self.unreviewed()), 1)
        self.edit("the first.", "the first, stronger.")
        self.edit("the second.", "the second, repaired.")
        self.noted("2026-12-02-T-2", a=("GAP", C1_GAP), b=("GAP", C1_GAP))
        self.assertEqual(len(self.unreviewed()), 1)
        self.edit("the first, stronger.", "the first.")
        self.assertEqual(self.found() + self.unreviewed(), [])

    def test_passes_without_items_json_leave_the_staleness_reader_as_it_is(self):
        self.record("proved")
        self.noted("2026-12-01-T-1", items_json=False)
        self.assertEqual(len(self.unreviewed()), 1)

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
