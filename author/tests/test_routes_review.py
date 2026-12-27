"""Independent review of the landing check: a verify result with a GAP of a run does not let
its attempt be landed, also when the pair's word stands beside it and the GAP is said in
brackets."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "scripts"))
import routes  # noqa: E402


class GapInBrackets(unittest.TestCase):
    def test_a_gap_said_outside_brackets_refuses(self):
        self.assertTrue(routes._review_refuses(
            {"result": "C1 CONFIRMED x2; C2 GAP by run A, repair T-9"}))

    def test_a_gap_said_in_brackets_refuses(self):
        self.assertTrue(routes._review_refuses(
            {"result": "C1 CONFIRMED x2; item C2 (GAP by run A at <2>1, repair T-9) no status"}))

    def test_a_disproof_or_a_repair_in_brackets_refuses(self):
        for b in ("(C2 DISPROVED by run B)", "(C2: GAP, repair T-9 of step 3)", "(sketch, GAP T-3)", "(B's counterexample at n = 2)"):
            with self.subTest(b=b):
                self.assertTrue(routes._review_refuses({"result": "CONFIRMED x2 " + b}))

    def test_an_input_s_state_or_a_repaired_gap_does_not(self):
        for r in ("paper:fact:x: two GAPs (passes 0830, 0839) repaired; pass 2026-10-08-0847 CONFIRMED x2, "
                  "modulo none.",                                                       # T-0147
                  "CONFIRMED x2 (both opus), no modulo; proved proposed; packet P-0632; input risk: "
                  "prop:flat-morphism-covering GAP (T-1382)",                           # T-1815
                  "CONFIRMED x2 (modulo prop:y, not proved yet)",
                  "CONFIRMED x2 modulo lem:y (sketch, GAP on items ii, iii: T-2641); proposed",    # T-2612
                  "CONFIRMED x2 (pass 0720, hash 0a; supersedes pass 0649, A CONFIRMED/B GAP), modulo none"):
            with self.subTest(r=r):
                self.assertFalse(routes._review_refuses({"result": r}))
        for r in ("CONFIRMED x2; C2 GAP, the first repaired", "two GAPs repaired; A CONFIRMED, B GAP",
                  "CONFIRMED x2 on C1; two GAPs repaired in C2",
                  "CONFIRMED x2 modulo lem:y (sketch, C2 GAP by run A)",
                  "CONFIRMED x2 modulo lem:y (sketch) (C2 GAP)",
                  "CONFIRMED x2; input risk: prop:y GAP and C2 GAP by run A"):
            with self.subTest(r=r):
                self.assertTrue(routes._review_refuses({"result": r}))


if __name__ == "__main__":
    unittest.main()
