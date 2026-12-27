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

    @unittest.expectedFailure   # finding: the brackets are dropped, the GAP with them
    def test_a_gap_said_in_brackets_refuses(self):
        self.assertTrue(routes._review_refuses(
            {"result": "C1 CONFIRMED x2; item C2 (GAP by run A at <2>1, repair T-9) no status"}))


if __name__ == "__main__":
    unittest.main()
