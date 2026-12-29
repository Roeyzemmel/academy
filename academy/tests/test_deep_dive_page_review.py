"""Review of deep_dive_page.py (#186): defects found, each pinned by a test (all fixed since).

Expected values come from academy/references/deep-dive-page.md ("Statuses are small and
honest", "Where a statement's status comes from") and from the page contract, not from
the renderer's output.
"""

import json
import os
import re
import unittest

from test_deep_dive_page import PageCase, rp, write


class TestReviewHonesty(PageCase):
    def open_subject(self, status="open"):
        self.g["object"]["status"] = self.g["statements"][0]["status"] = status

    def add(self, block):
        self.w["sections"][1]["blocks"].append(block)

    def box(self, key):
        return re.search(r'<div class="thm[^"]*" id="p-%s">.*?</div>' % key,
                         self.page(), re.S).group(0)

    def test_the_diagram_does_not_call_an_open_statement_proved(self):
        self.open_subject()
        for k in ("count", "base"):
            s = self.stmt(k)
            s.pop("part_of", None)
            s.pop("id", None)
            s["status"] = "not reviewed"
        self.assertNotIn(">proved here<", self.page())

    def test_a_refuted_record_typed_remark_shows_that_it_is_false(self):
        self.g["statements"][2]["status"] = "refuted"
        self.add({"statement": "x", "type": "Remark", "id": "s1:GEO-3",
                  "title": "all", "text": "Every point is periodic."})
        self.assertRegex(self.box("x"), r">(false|Refuted[^<]*)<|Refuted claim")

    def test_a_remark_with_no_record_says_it_is_not_reviewed(self):
        self.add({"statement": "x", "type": "Remark", "title": "all",
                  "text": "Every point is periodic."})
        refused = any("'x'" in p for p in self.problems())
        self.assertTrue(refused or "not reviewed" in self.box("x"))

    def test_no_proof_stands_under_a_refuted_statement(self):
        self.open_subject("refuted")
        self.assertTrue(self.problems())

    def test_a_step_of_a_proved_modulo_record_names_the_open_input(self):
        for s in (self.g["object"], self.g["statements"][0]):
            s.update(status="proved-modulo", modulo=["s1:GEO-2"])
        page = self.page()
        step = page[page.index('id="p-count"'):page.index('id="proof-count"')]
        self.assertIn("Proved only given", step)

    def written_with_citation(self, status):
        gp = os.path.join(self.dir, "g.json")
        write(gp, json.dumps(self.g))
        self.w["statements"] = [{"id": "bib:AB#T1", "title": "x", "status": status}]
        self.add({"statement": "y", "type": "Theorem", "id": "bib:AB#T1",
                  "quoted": "[[@P|T1]]", "text": "X."})
        return gp

    def test_the_writer_cannot_call_a_citation_proved(self):
        gp = self.written_with_citation("proved")
        with self.assertRaises(rp.ac.AcademyError):
            rp.merge_sections(self.w, gp)

    def test_a_card_that_does_not_match_is_not_called_unchecked(self):
        gp = self.written_with_citation("cited (card verified, mismatch: other bound)")
        page = rp.render_deep_dive(rp.merge_sections(self.w, gp))
        self.assertNotIn(">published, quote not checked<", page)

    def test_the_written_file_cannot_replace_the_gathered_statuses(self):
        # older than this branch: a "subject" key makes the writer's file the whole bundle
        self.open_subject()
        gp = os.path.join(self.dir, "g.json")
        write(gp, json.dumps(self.g))
        forged = dict(self.w, subject="s1:GEO-1",
                      object={"id": "s1:GEO-1", "status": "proved"},
                      statements=[{"id": i, "status": "proved"}
                                  for i in ("s1:GEO-1", "paper:lem:base")])
        try:
            out = rp.merge_sections(forged, gp)
        except rp.ac.AcademyError:
            return
        self.assertEqual(out["object"]["status"], "open")


class TestPinpointsOfCards(unittest.TestCase):
    """#196: a card at Theorem 11.2 said nothing of Thm1.12, and its status was shown."""

    def test_the_card_of_the_same_number_only(self):
        import deep_dive_page as page
        card = {"key": "AB", "pinpoint": "theorem-11-2",
                "text": "---\npinpoint: Theorem 11.2\nverdict: match\nstatus: verified\n---\n"}
        for pin, want in (("Thm11.2", "cited (card verified, match)"),
                          ("Theorem 11.2", "cited (card verified, match)"),
                          ("Thm1.12", "cited (no card)"), ("Thm11.2(1)", "cited (no card)")):
            self.assertEqual(page.cite_status("bib:AB#" + pin, [card]), want, pin)


    def test_a_card_with_an_open_check_is_not_shown_as_checked(self):
        """#191: the page says of a card what the registry counts."""
        import deep_dive_page as page
        card = ("---\npinpoint: Theorem 1.2\nverdict: match\nread_from: extraction\n---\n"
                "## Hypotheses\n\n- genus at least 2 [CHECK]%s\n")
        for more, rank, words in ((" is confirmed: p. 3.", 2, "published"),
                                  ("", 1, "published, a [CHECK] of its card is open")):
            st = page.cite_status("bib:AB#Thm1.2", [{"key": "AB", "pinpoint": "theorem-1-2",
                                                     "text": card % more}])
            self.assertEqual((page.cite_rank(st), page.cite_words(st)), (rank, words), st)
            self.assertTrue(page.RE_CITED.match(st), st)


class TestReviewSafety(PageCase):
    BAD = '<img src=x onerror=alert(1)>'

    def test_the_type_of_a_statement_is_text(self):
        self.stmt("count")["type"] = self.BAD
        if not self.problems():
            self.assertNotIn(self.BAD, self.page())

    def test_a_written_macro_cannot_close_its_script(self):
        bad = "</script><script>alert(2)</script>"
        gp = os.path.join(self.dir, "g.json")
        write(gp, json.dumps(self.g))
        self.w["macros"] = {"\\x": bad}
        self.assertNotIn(bad, rp.render_deep_dive(rp.merge_sections(self.w, gp)))

    def test_a_figure_whose_code_does_not_parse_is_not_left_blank(self):
        # DD.figure is never called, so neither data-error nor the message appears
        self.w["hero"]["draw"] = "D.plane(0, 1, 0, 1;"
        if not self.problems():
            fig = re.search(r'<figure id="p-hero">.*?</figure>', self.page(), re.S).group(0)
            self.assertIn("could not be drawn", fig)


class TestReviewRefusals(PageCase):
    def test_a_record_link_with_one_word_is_accepted(self):
        self.w["sections"][0]["blocks"].append({"text": "Compare [[s1:GEO-3|this]]."})
        self.assertEqual(self.problems(), [])

    def test_an_outline_that_is_shown_is_checked(self):
        self.w["sections"][1]["outline"] = "counts, see [[#nowhere]]."
        self.assertTrue(any("nowhere" in p for p in self.problems()))

    def test_a_slider_with_one_bound_is_a_refusal_not_a_traceback(self):
        self.w["hero"]["controls"] = [{"name": "a", "range": [1]}]
        if not self.problems():
            self.page()


if __name__ == "__main__":
    unittest.main()
