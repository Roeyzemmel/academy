"""#207: a notebook statement reviewed without its ``## Statement`` heading.

The engine hashes the section with its heading line; the reviews filed before T-0464 /
T-1179 hashed the text under it. ``model.statement_hash_forms`` gives that hash as one more
accepted form, the last, so those verdicts read as verdicts on the statement as it stands.
The hash that is written stays the one with the heading, and nothing else of the text may
differ."""
import hashlib
import re
import unittest

from _util import ENGINE, write
from test_items_keeper import NB, STRUCT
from test_stale import StaleHomes
from test_statement_norm import STMT, _load

import registry
from registry.core import discharge, federation, grounds, itemedit, model, structure

BODY = "Every $x$ lifts, and\nthe lift is  unique.\n\n### When $x = 0$\n\nIt is zero.\n"
MD = "## Statement\n\n" + BODY


def sha(text):
    """The hash as those reviews took it: the text given, whitespace collapsed."""
    return hashlib.sha256(re.sub(r"\s+", " ", text).strip().encode("utf-8")).hexdigest()[:16]


class TestForms(unittest.TestCase):
    def test_the_text_without_the_heading_is_the_last_form(self):
        self.assertEqual(model.statement_hash_forms(MD), [sha(MD), sha(BODY)])
        self.assertEqual(model.statement_hash_of(MD), sha(MD))      # what is written
        self.assertTrue(model.hash_matches(MD, sha(BODY)))

    def test_the_heading_line_as_the_section_reader_takes_it(self):
        for head in ("## statement", "## Statement  ", "  ## Statement", "## Statement\r"):
            self.assertEqual(model.statement_hash_forms(head + "\n" + BODY)[1:], [sha(BODY)], head)

    def test_the_reword_marks_do_not_count(self):
        marked = MD.replace("unique", "\\Reworded{unique}\\Struck{one}")
        self.assertEqual(model.statement_hash_forms(marked), [sha(MD), sha(BODY)])

    def test_any_other_difference_is_refused(self):
        stored = sha(BODY)
        for changed in (
                MD.replace("unique", "canonical"), MD.replace("Every", "Each"),
                MD.replace("### When $x = 0$\n\n", ""),                 # the second heading gone
                MD.replace("### When $x = 0$", "### When $x = 1$"),     # or changed
                MD.replace("### When", "#### When"),
                MD.replace("It is zero.", "### And\n\nIt is zero."),    # or one more
                MD.replace("## Statement", "## Statement (corrected)"),
                MD.replace("## Statement", "## Claim"), MD.replace("## Statement", "### Statement"),
                MD.replace("## Statement", "# Statement"),
                "## Statement\n" + MD, "Remark.\n\n" + MD, MD + "And more.\n"):
            self.assertNotIn(stored, model.statement_hash_forms(changed), changed)
        # one heading too many: not the text with one
        self.assertEqual(model.statement_hash_forms("## Statement\n" + MD),
                         [sha("## Statement\n" + MD)])

    def test_a_text_without_the_heading_has_one_form(self):
        # the other way round too: a verdict on the text with the heading is not one on it
        for text in (BODY, "", "## Statement", "## Statement\n", "## Statement\n \n",
                     "A title\n" + MD, "## Proof\n" + BODY):
            self.assertEqual(model.statement_hash_forms(text), [sha(text)], text)

    def test_nothing_under_the_heading_is_no_form(self):
        self.assertEqual(model.statement_hash_forms("## Statement\n\\Struck{gone}\n"),
                         [sha("## Statement")])

    def test_a_latex_statement_is_unaffected(self):
        noted = STMT.replace("closed", "closed\\Claude{n}")
        bare = [model.statement_hash_of(noted), model.legacy_statement_hash_of(noted)]
        self.assertEqual(model.statement_hash_forms(noted)[:2], bare)
        inside = STMT.replace("Every", "## Statement\nEvery")
        self.assertNotIn(sha(STMT), model.statement_hash_forms(inside))
        self.assertNotIn(model.statement_hash_of(STMT), model.statement_hash_forms(inside))

    def test_the_expert_s_and_the_author_s_readers_give_it_too(self):
        repo = ENGINE.parent
        for name, path in (("_t207_dt", "expert/scripts/decision_table.py"),
                           ("_t207_pn", "author/scripts/pinned.py")):
            mod = _load(name, repo / path)
            self.assertEqual(mod.statement_hash_forms(MD), [sha(MD), sha(BODY)], name)
            self.assertEqual(mod.statement_hash(MD), sha(MD), name)


class TestCallers(StaleHomes):
    """A notebook record whose two reviews hashed the text under the heading."""
    PASS = "2026-11-01-T-0009"

    def setUp(self):
        super().setUp()
        self.record("proved")

    def record(self, status, items=None, modulo="", eid="CRIT-2"):
        text = NB.format(id=eid, status=status, modulo=modulo, struct=STRUCT.format(
            c1=items[0], c2=items[1]) if items else "")
        if not items:
            text = text.split("**H1.**")[0] + BODY
        write(self.s1 / "claims" / (eid + ".md"), text)
        registry.clear_cache()

    def store(self):
        registry.clear_cache()
        return federation.store("s1", self.s1)

    def old(self):
        """The hash of the record's text under its heading, as it stands."""
        return sha(self.store().statement_text("CRIT-2").split("\n", 1)[1])

    def reviewed(self, h, name=PASS, verdict="CONFIRMED", extra="", eid="CRIT-2"):
        for n, run in enumerate("AB"):
            d = self.lib / "reviews" / "s1" / eid / name
            write(d / (run + ".md"),
                  "---\nsubject: s1:%s\npass: %s\nrun: %s\nrun_id: rv-%s-%d\nverdict: %s\n"
                  "modulo: []\nmodel: claude-opus-5-5\nstatement_hash: %s\n%sagent: "
                  "expert:rigor-reviewer\n---\nreview\n"
                  % (eid, name, run, name, n, verdict, h, extra))
        write(d / "decision.md", "- outcome: `confirmed`\n")
        registry.clear_cache()

    def edit(self, a, b):
        p = self.s1 / "claims" / "CRIT-2.md"
        t = p.read_text(encoding="utf-8")
        self.assertIn(a, t)
        write(p, t.replace(a, b, 1))
        registry.clear_cache()

    def grounds(self, h, **kw):
        return dict({"basis": "proof", "producer_role": "researcher", "verdicts": [
            {"verdict": "CONFIRMED", "run_id": "rv-%s-%d" % (self.PASS, n), "statement_hash": h,
             "grader_role": "expert:rigor-reviewer",
             "ref": "file:expert@t/reviews/s1/CRIT-2/%s/%s.md" % (self.PASS, r)}
            for n, r in enumerate("AB")]}, **kw)

    def check(self, h):
        return grounds.check_grounds("proved", self.grounds(h),
                                     self.store().statement_hash_forms("CRIT-2"))

    def test_the_section_reaches_the_forms_with_its_heading(self):
        st = self.store()
        self.assertTrue(st.statement_text("CRIT-2").startswith("## Statement\n"))
        self.assertEqual(st.statement_hash_forms("CRIT-2"), [st.statement_hash("CRIT-2"), self.old()])

    def test_check_grounds(self):
        h = self.old()
        self.assertTrue(self.check(h)[0])
        self.edit("unique", "canonical")
        ok, why = self.check(h)
        self.assertFalse(ok)
        # the refusal names the hash that is written, not the old form
        self.assertIn("current %s" % self.store().statement_hash("CRIT-2"), "; ".join(why))

    def test_runs_on_the_two_forms_are_still_two_statements(self):
        g = self.grounds(self.old())
        g["verdicts"][1]["statement_hash"] = self.store().statement_hash("CRIT-2")
        ok, why = grounds.check_grounds("proved", g, self.store().statement_hash_forms("CRIT-2"))
        self.assertFalse(ok)
        self.assertIn("different statements", "; ".join(why))

    def test_stale_and_discharge(self):
        self.reviewed(self.old())
        self.assertEqual(self.found("s1") + self.unreviewed("s1"), [])
        ask = lambda: discharge.established_now("s1:CRIT-2", "s1", self.s1)["established"]  # noqa: E731
        self.assertTrue(ask())
        self.edit("unique", "canonical")
        self.assertEqual([i["qid"] for i in self.found("s1")], ["s1:CRIT-2"])
        self.assertFalse(ask())

    def test_an_item_of_a_record_reviewed_so(self):
        """``itemread`` and the keeper: the item's own hash never had the heading in it."""
        self.record("sketch", items=("proved", "sketch"))
        st = self.store()
        text = st.statement_text("CRIT-2")
        self.assertEqual(structure.nb_parts(text), structure.nb_parts(text.split("\n", 1)[1]))
        h = self.old()
        self.reviewed(h, verdict="GAP", extra="items: C1 CONFIRMED; C2 GAP\n")
        ask = lambda: discharge.established_now("s1:CRIT-2#C1", "s1", self.s1)  # noqa: E731
        self.assertTrue(ask()["established"], ask())
        # a weaker word on that form counts as well
        self.reviewed(h, name="2026-11-02-T-0010", verdict="GAP", extra="items: C1 GAP; C2 GAP\n")
        self.assertFalse(ask()["established"])
        self.edit("**C2.** two.", "**C2.** two, repaired.")
        self.assertFalse(ask()["established"])

    def test_the_keeper_on_an_item(self):
        self.record("sketch", items=("sketch", "sketch"))
        h = self.old()
        self.reviewed(h, extra="items: C1 CONFIRMED; C2 CONFIRMED\n")
        ask = lambda: itemedit.check_item_grounds(  # noqa: E731
            *itemedit.locate("s1:CRIT-2", self.s1), "C1", "proved", self.grounds(h, item="C1"))
        self.assertTrue(ask()[0], ask())
        self.edit("**C2.** two.", "**C2.** two, repaired.")
        self.assertFalse(ask()[0])


if __name__ == "__main__":
    unittest.main()
