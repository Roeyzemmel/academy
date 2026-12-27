"""Review of #180 / #181 (independent): what the keeper now accepts that it refused before
and should still refuse. Each ``expectedFailure`` is an open finding; the other tests are
refusals that hold. Expected values come from the decision table's own reading of the same
records and from the status-vocabulary tables, not from the keeper's code."""
import json
import unittest

import test_items_keeper as K
import test_stale as S

import registry
from registry.core import discharge, federation, itemedit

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
    @unittest.expectedFailure
    def test_the_record_modulo_of_a_run_without_an_item_entry_is_not_lost(self):
        """Run B gives no ``items:``: CONFIRMED on the whole *modulo lab:in-b*, which is
        open. Run A is GAP (another item), C1 CONFIRMED. ``proved`` drops B's input."""
        g = self.runs(b=("CONFIRMED", None))
        self.add("B", "modulo: [lab:in-b]")
        self.refused(g, "C1", "proved", "lab:in-b")

    @unittest.expectedFailure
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

    @unittest.expectedFailure
    def test_an_item_over_a_gap_step_is_refused(self):
        """The decision table reads such an item at GAP (#127, D5 (B)). Refused on main
        because the record says GAP."""
        g = self.steps_runs("<1>1 GAP; <1>2 GAP")
        self.refused(g, "C1", "proved")

    @unittest.expectedFailure
    def test_a_step_modulo_under_the_item_is_not_lost(self):
        """The table reads this item as confirmed *modulo lab:in-b*."""
        g = self.steps_runs("<1>1 CONFIRMED modulo lab:in-b; <1>2 GAP")
        self.refused(g, "C1", "proved", "lab:in-b")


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

    @unittest.expectedFailure
    def test_stale_when_the_record_is_still_open(self):
        self.assertFalse(self.reworded("sketch", "sketch")["established"])


if __name__ == "__main__":
    unittest.main()
