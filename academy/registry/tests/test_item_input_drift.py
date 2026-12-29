"""An item of a record that is not itself proved, cited as an input (#180): it counts only
when a verified version of the current statement confirms it (the review of #180, 4)."""
import json
import re
import unittest

import test_keeper_grounds_review as R
import test_stale as S
from _util import write

import registry
from registry.core import discharge, federation


class DriftFixture(S.StaleHomes):
    """``lem:two``, a sketch whose item C1 is proved, and passes that read it item by item."""

    GAP_C2 = "items: C1 CONFIRMED; C2 GAP\n"

    def setUp(self):
        super().setUp()
        self.text = ("\\begin{lem}\\label{lem:two}Let $S$ be compact.\\begin{enumerate}\n"
                     "\\item\\label{it:C1} the first.\n\\item\\label{it:C2} the second.\n"
                     "\\end{enumerate}\\end{lem}\n")
        self.tex["a.tex"] += self.text
        self._write_tex()
        write(self.bi / "claims" / "paper" / "lem__two.md",
              R.StaleItemInput.REC.format(status="sketch", c2="sketch"))
        registry.clear_cache()

    def items_pass(self, name, h, a=("GAP", GAP_C2), b=("GAP", GAP_C2), model=None,
                   close="decision.md"):
        kw = {"model": model} if model else {}
        self.run_record("lem:two", name, "A", h, a[0], extra=a[1], **kw)
        d = self.run_record("lem:two", name, "B", h, b[0], extra=b[1], **kw)
        if close:
            write(d / close, "# decision\n\n- outcome: `per-item`\n")
        return d

    def reads(self):
        registry.clear_cache()
        now = discharge.established_now("paper:lem:two#C1", "paper", self.bi)
        self.assertEqual(discharge.resolve_input("paper:lem:two#C1", "paper",
                                                 self.bi)["established"], now["established"])
        return now["established"], now["why"]


class ItemInputDrift(DriftFixture):
    def test_a_pass_that_confirms_the_item_alone_establishes_it(self):
        (self.lib / "reviews").mkdir()
        self.assertFalse(self.reads()[0])                  # a library, and no pass at all
        self.items_pass("2026-11-01-T-1", self.hash_of("lem:two"))
        self.assertEqual(self.reads(), (True, ""))

    def test_a_reworded_item_does_not_count_until_a_pass_on_the_new_text(self):
        self.items_pass("2026-11-01-T-1", self.hash_of("lem:two"))
        self.tex["a.tex"] = self.tex["a.tex"].replace("the first.", "the first, stronger.")
        self._write_tex()
        ok, why = self.reads()
        self.assertFalse(ok)
        self.assertIn("paper:lem:two#C1 is proved in a record that is sketch, and no review "
                      "pass confirms it on the current statement", why)
        self.items_pass("2026-11-02-T-2", self.hash_of("lem:two"))
        self.assertTrue(self.reads()[0])

    def test_what_confirms_nothing(self):
        h = self.hash_of("lem:two")
        for n, kw in enumerate((
                {"close": None}, {"close": "abandoned.md"}, {"model": "claude-sonnet-5-5"},
                {"a": ("GAP", "items: C1 GAP; C2 CONFIRMED\n")},
                {"b": ("CONFIRMED", "")})):
            self.items_pass("2026-11-0%d-T-%d" % (n + 1, n + 1), h, **kw)
            self.assertFalse(self.reads()[0], kw)

    def test_a_newer_weaker_word_on_the_same_text_stops_it(self):
        h, gap = self.hash_of("lem:two"), "items: C1 GAP; C2 CONFIRMED\n"
        self.items_pass("2026-11-01-T-1", h)
        self.assertTrue(self.reads()[0])
        self.items_pass("2026-11-02-T-2", h, close="abandoned.md", a=("GAP", gap))
        self.assertTrue(self.reads()[0])                          # an abandoned pass says nothing
        self.run_record("lem:two", "2026-11-03-T-3", "A", h, "GAP", extra=gap)   # A alone, open
        ok, why = self.reads()
        self.assertFalse(ok)
        self.assertIn("the pass 2026-11-03-T-3 on the current statement does not confirm it", why)
        self.items_pass("2026-11-04-T-4", h)                      # and a newer one restores it
        self.assertTrue(self.reads()[0])

    def test_a_weaker_word_on_another_text_or_item_does_not(self):
        h = self.hash_of("lem:two")
        self.items_pass("2026-11-01-T-1", h)
        self.items_pass("2026-11-02-T-2", "0123456789abcdef", a=("GAP", "items: C1 GAP; C2 GAP\n"))
        self.items_pass("2026-11-03-T-3", h, b=("CONFIRMED", ""))
        self.assertTrue(self.reads()[0])

    def test_a_gap_step_under_the_item_confirms_nothing(self):
        x = self.GAP_C2 + "steps: <1>1 GAP; <1>2 GAP\n"
        d = self.items_pass("2026-11-01-T-1", self.hash_of("lem:two"), ("GAP", x), ("GAP", x))
        write(d / "steps.json", json.dumps(
            {"steps": [{"name": "<1>1", "level": 1}, {"name": "<1>2", "level": 1}],
             "items": {"C1": {"step": "<1>1", "closure": ["<1>1"]},
                       "C2": {"step": "<1>2", "closure": ["<1>2"]}}}))
        self.assertFalse(self.reads()[0])

    def test_a_confirmed_whole_covers_its_items(self):
        self.blind_pass("lem:two", "2026-11-01-T-1", self.hash_of("lem:two"))
        self.assertTrue(self.reads()[0])
        self.assertIsNotNone(federation.store("paper", self.bi).structure("lem:two"))


class DischargeByAnItem(DriftFixture):
    """#204: a discharge writes ``proved`` from an item only when a pass confirms it."""

    def setUp(self):
        super().setUp()
        (self.lib / "reviews").mkdir()
        self.tex["a.tex"] += "\\begin{lem}\\label{lem:three}Three.\\end{lem}\n"
        self._write_tex()
        self.three = self.bi / "claims" / "paper" / "lem__three.md"

    def three_is(self, structured):
        t = R.StaleItemInput.REC.format(status="proved-modulo", c2="proved")
        t = t.replace("lem:two", "lem:three").replace("title: two", "title: three")
        if structured:
            t = t.replace("C1: [proved]", "C1: [proved-modulo, lem:two#C1]")
        else:
            t = re.sub(r"(?m)^(hypotheses|items|modulo):\n(  .*\n)+", "", t)
        write(self.three, t.replace("lifecycle:", "modulo:\n  - lem:two#C1\nlifecycle:"))
        registry.clear_cache()

    def test_an_input_item_that_no_pass_confirms(self):
        for structured in (False, True):
            with self.subTest(structured=structured):
                self.three_is(structured)
                was = self.three.read_bytes()
                a = discharge.assess("paper:lem:three", self.bi)
                self.assertEqual([i["status"] for i in a["inputs"]], ["proved"])
                self.assertFalse(a["dischargeable"])
                self.assertIn("no review pass confirms it", " ".join(a["problems"]))
                with self.assertRaises(ValueError):
                    discharge.apply("paper:lem:three", self.bi)
                self.assertEqual(self.three.read_bytes(), was)
        self.items_pass("2026-11-01-T-1", self.hash_of("lem:two"))
        registry.clear_cache()
        self.assertTrue(discharge.assess("paper:lem:three", self.bi)["dischargeable"])


if __name__ == "__main__":
    unittest.main()
