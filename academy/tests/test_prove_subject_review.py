"""Independent review of #198: a ticket that asks for a new claim, with no ``new:`` ref, is
ambiguous (``docs/protocol.md``, "Ref forms"): it is never worked on the claim its refs hold."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))

import academy_common as ac  # noqa: E402


def mode(title):
    return ac.prove_subject({"kind": "prove", "title": title, "refs": ["s1:GEO-143"],
                             "ask": title, "deliverable": "a proof attempt"}, "s1")["mode"]


class AsAClaim(unittest.TestCase):
    def test_a_listed_verb(self):
        self.assertEqual(mode("State the converse of GEO-143 as a claim"), "ambiguous")

    def test_other_ways_to_ask_for_one(self):
        for verb in ("Extract", "Give", "Draft", "Promote"):
            with self.subTest(verb=verb):
                self.assertEqual(mode("%s the converse of GEO-143 as a claim" % verb),
                                 "ambiguous")

    def test_the_lemma_another_claim_uses_is_asked_for(self):
        """The verb of use only says which lemma."""
        for t in ("State the lemma that GEO-143 uses as a claim", "State the lemma GEO-143 uses as a claim",
                  "State the lemma GEO-143 relies on as a claim",
                  "State the bound that step 3 of GEO-143 cites without proof as a claim",
                  "State the lemma used in GEO-143 as a claim",
                  "Extract what GEO-143 takes for granted as a claim"):
            with self.subTest(t=t):
                self.assertEqual(mode(t), "ambiguous")
        for t in ("Repair GEO-143: step 3 relies on it as a claim", "Repair the step of GEO-143 that uses it as a claim",
                  "Repair GEO-143: the bound is used in step 3 as a claim", "In GEO-143 it appears as a claim"):
            with self.subTest(t=t):
                self.assertEqual(mode(t), "claim")

    def test_a_step_that_uses_it_as_one_asks_for_nothing(self):
        for t in ("Repair GEO-143: step 3 uses the bound as a claim without proof",
                  "Repair GEO-143: the proof takes it as a claim", "GEO-143 is cited there as a claim"):
            with self.subTest(t=t):
                self.assertEqual(mode(t), "claim")
        self.assertEqual(mode("Use the bound of GEO-143 and give its converse as a claim"), "ambiguous")


if __name__ == "__main__":
    unittest.main()
