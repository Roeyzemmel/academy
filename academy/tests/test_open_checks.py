"""A card's open [CHECK] marks (#191, the human's decision of 2026-12-29): a mark is resolved
only where the card says so of the mark itself."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))

import academy_common as ac  # noqa: E402

RESOLVED = (
    # as the library's cards say it
    "The attempt's guess p. 67 [CHECK] is confirmed: printed page = extraction page + 20.",
    "Verdict match (T-0496: [CHECK] on the standing hypotheses settled above; the quote was "
    "already verbatim).",
    "[CHECK] resolved.", "The [CHECK] was settled on 2026-11-12 (T-0496).",
    "Both [CHECK]s are resolved: the hypotheses are quoted above.",
    "[CHECK T-1144] has been verified against the source.", "[check] checked: v2, p. 4.",
    "[CHECK] on p. 67 is confirmed.", "[CHECK] is confirmed on pp. 4-5 of the source.",
    "The attempt's guess p. 67 [CHECK] is confirmed: printed page = extraction page + 20 (cf. "
    "card prop-1-34). Quote is extraction text; symbols (tilde) are lost in the extraction.",
    "[CHECK] on H2 is settled below (T-0496).", "[CHECK] is resolved: the hypotheses are quoted.",
    "no mark here", "the quote is [checked]", "")
OPEN = (
    "- H2, compactness  [CHECK]", "[CHECK]", "- **[CHECK]** which object is meant",
    "is the librarian's reading, not a statement of the paper [CHECK]",
    "background knowledge, not stated in Fr23 [CHECK].",
    # the card reports somebody else's marks
    'then invokes "the Veech group is SL(L\') [CHECK]" plus "Veech groups are discrete [CHECK]"',
    "This card gives a route that avoids both [CHECK]s: Theorem 5.5 applies.",
    # said of something else, denied, put off, limited or asked
    "[CHECK] is not confirmed.", "[CHECK] to be confirmed", "[CHECK] must be settled first",
    "[CHECK] is confirmed only for genus 2.", "[CHECK] on H2 not settled above",
    "[CHECK] confirmed?", "[CHECK] until it is verified", "[CHECK] is settled except for H3",
    "[CHECK] on whether it is verified", "[CHECK] on the constant verified in Lemma 3",
    "the genus [CHECK]) and confirmed the quote", "p. 4 [CHECK]. Confirmed: the quote.",
    "p. 4 [CHECK]; the quote is confirmed", "p. 4 [CHECK]\n\nIs confirmed", "The quote is confirmed [CHECK]",
    "[CHECK the genus: confirmed]", "[CHECK is confirmed",
    # the review of 8d48957: what follows the word is read, and in doubt the mark is open
    "[CHECK] confirmed in part", "[CHECK] is verified in part.", "[CHECK] checked: false",
    "[CHECK] is checked, and found wrong", "[CHECK] resolved negatively",
    "[CHECK] is checked by nobody", "[CHECK] verified against nothing",
    "[CHECK] is confirmed\nbut: the genus is not.", "[CHECK] is confirmed\nBut only for genus 2.",
    "[CHECK] is confirmed. But H3 fails.", "[CHECK] is confirmed; however, H3 fails",
    "[CHECK] is confirmed.\n\n- except for H3", "[CHECK] is confirmed from memory",
    "[CHECK] resolved in the negative", "[CHECK] is confirmed by hearsay",
    "[CHECK] confirmed: in part", "[CHECK] checked: badly", "[CHECK] verified: p. 4 fails",
    "[CHECK] is confirmed (in part)", "[CHECK] on H2 wrongly confirmed: p. 4",
    "None of the [CHECK]s is resolved.", "Not all [CHECK]s are resolved", "Once the [CHECK] is "
    "confirmed, land it", "[CHECK] is confirmed, or so the attempt says",
    "[CHECK] is confirmed. This is wrong for H3.", "[CHECK] is confirmed: 3 of 5 cases",
    "[CHECK] confirmed as false", "[CHECK] is settled against the claim")


class OpenChecks(unittest.TestCase):
    def test_a_mark_recorded_as_checked_is_resolved(self):
        for t in RESOLVED:
            with self.subTest(text=t):
                self.assertEqual(ac.open_checks(t), [])

    def test_any_other_mark_is_open(self):
        for t in OPEN:
            with self.subTest(text=t):
                self.assertTrue(ac.open_checks(t))

    def test_each_mark_for_itself(self):
        text = "- H1 [CHECK]\n- H2 [CHECK] is confirmed: p. 3.\n- H3, [CHECK T-12]\n"
        self.assertEqual(ac.open_checks(text), ["H1 [CHECK]", "H3, [CHECK T-12]"])
        self.assertEqual(len(ac.open_checks("a [CHECK, b [CHECK] is confirmed")), 1)
        self.assertEqual(len(ac.open_checks("a [CHECK], b [CHECK] is confirmed")), 1)

    def test_a_field_of_the_frontmatter_says_nothing_of_the_line_above(self):
        for after in ("checked: 2026-11-12", "status: verified", "- confirmed by the quote"):
            self.assertTrue(ac.open_checks("pinpoint: Lemma 2 [CHECK]\n%s\n" % after), after)

    def test_a_sentence_wrapped_over_lines_is_one(self):
        self.assertEqual(ac.open_checks("p. 67 [CHECK]\nis confirmed: p. 47 + 20."), [])


if __name__ == "__main__":
    unittest.main()
