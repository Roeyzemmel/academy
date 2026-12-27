"""Review of #180 / #181 (independent): what the keeper now accepts that it refused before
and should still refuse. Expected values come from the decision table's own reading of the same
records and from the status-vocabulary tables, not from the keeper's code."""
import json
import unittest

import test_items_keeper as K
import test_stale as S

import registry
from registry.core import discharge, federation

PRIMARY = "claude-opus-5-5"


class KeeperRefusals(K.KeeperFixture):
    A_ITEMS = K.ItemWordsOfTheRuns.A_ITEMS
    B_ITEMS = K.ItemWordsOfTheRuns.B_ITEMS
    runs = K.ItemWordsOfTheRuns.runs
    refused = K.ItemWordsOfTheRuns.refused

    def add(self, run, text):
        """Further frontmatter lines of one run's record."""
        p = self.lab / "reviews" / "s" / (run + ".md")
        p.write_text(p.read_text(encoding="utf-8").replace("agent:", text + "\nagent:"),
                     encoding="utf-8")

    # -- refusals that hold ---------------------------------------------------
    def test_a_sibling_item_named_as_input_is_not_lost(self):
        g = self.runs(a=("GAP", "C1 CONFIRMED modulo lab:s#C2; C2 GAP"),
                      b=("CONFIRMED", "C1 CONFIRMED modulo lab:s#C2"))
        self.refused(g, "C1", "proved", "modulo lab:s#C2", "lab:s#C2 is sketch")

    def test_an_item_is_not_its_record_in_the_grounds_modulo(self):
        g = self.runs(a=("GAP", "C1 CONFIRMED modulo lab:in-b"),
                      b=("CONFIRMED", "C1 CONFIRMED modulo lab:in-b"),
                      modulo=["lab:in-b#C1"])
        self.refused(g, "C1", "proved-modulo", "modulo lab:in-b")

    # -- findings -------------------------------------------------------------
    def test_the_record_modulo_of_a_run_without_an_item_entry_is_not_lost(self):
        """Run B gives no ``items:``: CONFIRMED on the whole *modulo lab:in-b*, which is
        open. Run A is GAP (another item), C1 CONFIRMED. ``proved`` drops B's input."""
        g = self.runs(b=("CONFIRMED", None))
        self.add("B", "modulo: [lab:in-b]")
        self.refused(g, "C1", "proved", "lab:in-b")

    def test_a_fallback_models_plausible_run_does_not_clear_an_item(self):
        """A verdict on a non-primary model is PLAUSIBLE at most and never counts
        (status-vocabulary; the decision table says ``degraded`` of these records)."""
        g = self.runs(a=("PLAUSIBLE", "C1 CONFIRMED; C2 CONFIRMED"),
                      b=("PLAUSIBLE", "C1 CONFIRMED; C2 CONFIRMED"))
        for run in "AB":
            self.add(run, "model: claude-sonnet-5-5")
        self.refused(g, "C1", "proved", "PLAUSIBLE")

    def steps_runs(self, steps):
        g = self.runs(a=("GAP", "C1 CONFIRMED; C2 GAP"), b=("GAP", "C1 CONFIRMED; C2 GAP"))
        for run in "AB":
            self.add(run, "model: %s\nsteps: %s" % (PRIMARY, steps))
        data = {"steps": [{"name": "<1>1", "level": 1}, {"name": "<1>2", "level": 1}],
                "items": {"C1": {"step": "<1>1", "closure": ["<1>1"], "inputs": []},
                          "C2": {"step": "<1>2", "closure": ["<1>2"], "inputs": []}}}
        (self.lab / "reviews" / "s" / "steps.json").write_text(json.dumps(data),
                                                             encoding="utf-8")
        return g

    def test_an_item_over_a_gap_step_is_refused(self):
        """The decision table reads such an item at GAP (#127, D5 (B)). Refused on main
        because the record says GAP."""
        g = self.steps_runs("<1>1 GAP; <1>2 GAP")
        self.refused(g, "C1", "proved")

    def test_a_step_modulo_under_the_item_is_not_lost(self):
        """The table reads this item as confirmed *modulo lab:in-b*."""
        g = self.steps_runs("<1>1 CONFIRMED modulo lab:in-b; <1>2 GAP")
        self.refused(g, "C1", "proved", "lab:in-b")


class KeeperSecondRound(K.KeeperFixture):
    """Second round (ec2a0c3..67829d2), every run on a primary model."""

    MODEL = PRIMARY
    A_ITEMS = K.ItemWordsOfTheRuns.A_ITEMS
    B_ITEMS = K.ItemWordsOfTheRuns.B_ITEMS
    runs = K.ItemWordsOfTheRuns.runs
    refused = K.ItemWordsOfTheRuns.refused
    add = KeeperRefusals.add
    GAP_C2 = K.ItemWordsOfTheRuns.GAP_C2

    def relaunch(self, run, rid, items):
        """``<run>-2.md``: a later record of the same run letter."""
        d = self.lab / "reviews" / "s"
        t = (d / (run + ".md")).read_text(encoding="utf-8")
        t = t.replace("run_id: rv-%s-s" % run, "run_id: " + rid)
        t = t.replace("items: " + self.GAP_C2[1], "items: " + items)
        (d / (run + "-2.md")).write_text(t, encoding="utf-8")

    @unittest.expectedFailure
    def test_a_step_lowered_word_does_not_support_refuted(self):
        """Both runs CONFIRMED, record and items; step <1>1 under C1 reads DISPROVED. A false
        step refutes no statement: the table proposes no status and sends it to the human."""
        g = self.runs(a=("CONFIRMED", "C1 CONFIRMED; C2 CONFIRMED"),
                      b=("CONFIRMED", "C1 CONFIRMED; C2 CONFIRMED"))
        for run in "AB":
            self.add(run, "steps: <1>1 DISPROVED; <1>2 CONFIRMED")
        (self.lab / "reviews" / "s" / "steps.json").write_text(json.dumps(
            {"steps": [{"name": "<1>1", "level": 1}, {"name": "<1>2", "level": 1}],
             "items": {"C1": {"step": "<1>1", "closure": ["<1>1"]},
                       "C2": {"step": "<1>2", "closure": ["<1>2"]}}}), encoding="utf-8")
        for row in g["verdicts"]:
            row["verdict"] = "DISPROVED"
        self.refused(g, "C1", "refuted")

    @unittest.expectedFailure
    def test_two_records_of_run_a_do_not_stand_for_a_and_b(self):
        """Run B calls C1 a GAP; the grounds take A and its relaunch instead."""
        g = self.runs(a=self.GAP_C2, b=("GAP", "C1 GAP; C2 GAP"))
        self.relaunch("A", "rv-A2-s", self.GAP_C2[1])
        g["verdicts"][1] = dict(g["verdicts"][0], run_id="rv-A2-s", ref="reviews/s/A-2.md")
        self.refused(g, "C1", "proved")

    @unittest.expectedFailure
    def test_a_superseded_record_of_a_run_is_not_read_past_its_verdict(self):
        g = self.runs(a=self.GAP_C2, b=self.GAP_C2)
        self.relaunch("A", "rv-z-A2-s", "C1 GAP; C2 GAP")
        self.refused(g, "C1", "proved")

    @unittest.expectedFailure
    def test_an_abandoned_pass_is_not_read_past_its_verdicts(self):
        g = self.runs(a=self.GAP_C2, b=self.GAP_C2)
        (self.lab / "reviews" / "s" / "abandoned.md").write_text(
            "---\nsubject: lab:s\nabandoned: 2026-12-01\n---\n", encoding="utf-8")
        self.refused(g, "C1", "proved")


class StaleItemInput(S.StaleHomes):
    """An item input of a record that is not itself proved / proved-modulo is never looked
    at by the staleness check, so a reworded item still counts as established."""

    REC = ("---\nid: paper:lem:two\nkind: claim\ntitle: two\nstatus: {status}\n"
           "where: sections/a.tex\nlifecycle: active\nhypotheses:\n  H1: compact\n"
           "items:\n  C1: [proved]\n  C2: [{c2}]\nevidence:\n"
           "  - citation | sections/a.tex | - | - | seed\nhistory:\n"
           "  - 2026-11-02 | {status} | x\n---\n")

    def reworded(self, status, c2):
        self.tex["a.tex"] += ("\\begin{lem}\\label{lem:two}Let $S$ be compact."
                              "\\begin{enumerate}\n\\item\\label{it:C1} the first.\n"
                              "\\item\\label{it:C2} the second.\n\\end{enumerate}\\end{lem}\n")
        self._write_tex()
        K.write(self.bi / "claims" / "paper" / "lem__two.md",
                self.REC.format(status=status, c2=c2))
        registry.clear_cache()
        self.blind_pass("lem:two", "2026-11-01-T-1", self.hash_of("lem:two"))
        store = federation.store("paper", self.bi)
        before = store.item_hash("lem:two", "C1")
        self.tex["a.tex"] = self.tex["a.tex"].replace("the first.", "the first, stronger.")
        self._write_tex()
        self.assertNotEqual(federation.store("paper", self.bi).item_hash("lem:two", "C1"),
                            before)
        registry.clear_cache()
        return discharge.established_now("paper:lem:two#C1", "paper", self.bi)

    def test_stale_when_the_record_is_proved(self):
        self.assertFalse(self.reworded("proved", "proved")["established"])

    def test_stale_when_the_record_is_still_open(self):
        self.assertFalse(self.reworded("sketch", "sketch")["established"])


if __name__ == "__main__":
    unittest.main()
