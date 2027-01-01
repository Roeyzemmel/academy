"""What a LaTeX statement's hash covers (the human's ruling of 2026-12-02).

"Comments do not count": the statement hash of a paper statement (a LaTeX environment)
ignores the margin notes (the note macros of every Author home's ``author.noteMacros``,
``\\Claude`` and ``\\cl`` always), the ``%`` comments, every ``\\label`` and the
environment's own name (``lem`` -> ``cor`` with the same body is no rewording), wherever
they sit in the environment. ``model.statement_hash_of`` is the one function; a text that
is not a LaTeX environment (a notebook's ``## Statement``) hashes as before.

The hashes stored before the ruling (verdicts' ``statement_hash``) were taken on the
whole text: ``model.statement_hash_forms`` gives the current hash first, then the hash as
it was computed before (``legacy_statement_hash_of``) and that legacy hash with the notes
and comments gone, so a stored hash is matched against all three and no verified hash is
invalidated by the change.
"""
import hashlib
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

from _util import Homes, write, ENGINE

import registry
from registry.core import federation, model

STMT = ("\\begin{lem}[Lift]\\label{lem:x}\n"
        "Every closed $x$ lifts.\n"
        "\\end{lem}")


def old_hash(text):
    """The hash as computed before 2026-12-02 (marks stripped, whitespace collapsed)."""
    norm = re.sub(r"\s+", " ", model.strip_marks(text or "")).strip()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


class TestNormalForm(unittest.TestCase):
    def h(self, text):
        return model.statement_hash_of(text, macros=["\\Claude", "\\cl", "\\Ada"])

    def test_notes_anywhere_in_the_environment_do_not_count(self):
        h = self.h(STMT)
        for noted in (
                STMT.replace("\\begin{lem}[Lift]", "\\begin{lem}[Lift] \\Ada{why closed?}"),
                STMT.replace("closed", "closed\\Claude{T-0001: from the lead}"),
                STMT.replace("lifts.", "lifts. \\cl[check]{an {inner} group}"),
                STMT.replace("\\end{lem}", "\\Ada{a}\\Claude{b}\n\\end{lem}")):
            self.assertEqual(self.h(noted), h, noted)

    def test_comments_do_not_count(self):
        h = self.h(STMT)
        self.assertEqual(self.h(STMT.replace("lifts.", "lifts. % see T-0002\n")), h)
        self.assertEqual(self.h(STMT.replace("\\label{lem:x}", "\\label{lem:x}%\n% two\n")),
                         h)
        # an escaped percent is a word
        self.assertNotEqual(self.h(STMT.replace("lifts.", "lifts 50\\% of the time.")),
                            self.h(STMT.replace("lifts.", "lifts 50 of the time.")))

    def test_the_environment_name_and_the_labels_do_not_count(self):
        h = self.h(STMT)
        cor = STMT.replace("{lem}", "{cor}")
        self.assertEqual(self.h(cor), h)
        self.assertEqual(self.h(cor.replace("\\label{lem:x}",
                                            "\\label{cor:x} \\label{lem:x}")), h)
        self.assertEqual(self.h(STMT.replace("\\label{lem:x}", "\\label{lem:y}")), h)

    def test_words_titles_and_inner_environments_still_count(self):
        h = self.h(STMT)
        self.assertNotEqual(self.h(STMT.replace("closed", "open")), h)
        self.assertNotEqual(self.h(STMT.replace("[Lift]", "[Descent]")), h)
        self.assertNotEqual(self.h(STMT.replace("Every closed $x$ lifts.",
                                                "\\begin{enumerate}\\item x\\end{enumerate}")),
                            self.h(STMT.replace("Every closed $x$ lifts.",
                                                "\\begin{itemize}\\item x\\end{itemize}")))
        # a macro that only starts like a note macro is no note
        self.assertNotEqual(self.h(STMT.replace("closed", "\\claim{closed}")),
                            self.h(STMT.replace("closed", "")))

    def test_item_labels_and_their_places_count(self):
        # review F1: swapping \\label{it:a} and \\label{it:b} rebinds item verdicts
        items = ("\\begin{prop}\\label{prop:x}\nThen\n\\begin{enumerate}\n"
                 "\\item\\label{it:a} One.\n\\item\\label{it:b} Two.\n"
                 "\\end{enumerate}\n\\end{prop}")
        swapped = items.replace("it:a", "it:TMP").replace("it:b", "it:a").replace(
            "it:TMP", "it:b")
        self.assertNotEqual(self.h(swapped), self.h(items))
        # the statement's own labels still do not count
        self.assertEqual(self.h(items.replace("\\label{prop:x}", "\\label{prop:y}")),
                         self.h(items))
        # an it: label written at the top level is kept too
        top = STMT.replace("Every", "\\label{it:one} Every")
        self.assertNotEqual(self.h(top), self.h(STMT.replace("Every", "\\label{it:two} Every")))

    def test_an_unclosed_note_keeps_the_text(self):
        # review F5: an unclosed note macro must not swallow the rest of the statement
        broken = STMT.replace("closed", "\\Claude{closed")
        self.assertNotEqual(self.h(broken), self.h(STMT.replace("closed", "open")))
        self.assertIn("lifts", model.strip_notes(broken, ["\\Claude"]))
        # a note whose argument starts on the next line is a note
        self.assertEqual(self.h(STMT.replace("lifts.", "lifts. \\Claude\n  {a note}")),
                         self.h(STMT))

    def test_the_typed_in_form_keeps_a_blank_inside_a_word_gap(self):
        # review F6: "non \\Claude{n}trivial" is not the text "nontrivial"
        plain = "\\begin{lem}nontrivial\\end{lem}"
        noted = "\\begin{lem}non \\Claude{n}trivial\\end{lem}"
        self.assertFalse(model.hash_matches(noted, old_hash(plain), macros=["\\Claude"]))
        # ... but a note typed in before a line end or another note still matches
        self.assertTrue(model.hash_matches(
            "\\begin{lem}\\label{l} \\Ada{a}\\Claude{b}\nBody\\end{lem}",
            old_hash("\\begin{lem}\\label{l}\nBody\\end{lem}"),
            macros=["\\Claude", "\\Ada"]))

    def test_the_marks_still_do_not_count(self):
        self.assertEqual(self.h(STMT.replace("closed", "\\Reworded{closed}\\Struck{open}")),
                         self.h(STMT))

    def test_a_text_that_is_no_environment_hashes_as_before(self):
        md = "## Statement\nAt least 50% of $x$ lift. \\Claude{x}\n"
        self.assertEqual(model.statement_hash_of(md), old_hash(md))
        plain = md.split("\n", 1)[1]            # one form; with its heading: #207
        self.assertEqual(model.statement_hash_forms(md), [old_hash(md), old_hash(plain)])
        self.assertEqual(model.statement_hash_forms(plain), [old_hash(plain)])

    def test_the_forms_give_the_new_hash_then_the_stored_kinds(self):
        noted = STMT.replace("lifts.", "lifts. \\Claude{n} % c\n")
        forms = model.statement_hash_forms(noted, macros=["\\Claude"])
        self.assertEqual(forms[0], model.statement_hash_of(noted, macros=["\\Claude"]))
        self.assertEqual(forms[1], old_hash(noted))
        self.assertEqual(model.legacy_statement_hash_of(noted), old_hash(noted))
        # the hash stored on the text before the note was added is matched
        self.assertIn(old_hash(STMT), forms)
        self.assertEqual(len(forms), len(set(forms)))

    def test_hash_matches(self):
        noted = STMT.replace("lifts.", "lifts. \\Claude{n}")
        self.assertTrue(model.hash_matches(noted, old_hash(STMT), macros=["\\Claude"]))
        self.assertTrue(model.hash_matches(noted, old_hash(noted), macros=["\\Claude"]))
        self.assertFalse(model.hash_matches(noted, old_hash(STMT.replace("x", "y")),
                                            macros=["\\Claude"]))


def _load(name, path):
    here = str(Path(path).parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestOneFunction(unittest.TestCase):
    """The Expert's decision table and the Author's pins hash as the engine does."""

    def test_decision_table_and_pinned_agree_with_the_engine(self):
        repo = ENGINE.parent
        dt = _load("_t1202_decision_table", repo / "expert" / "scripts" / "decision_table.py")
        pn = _load("_t1202_pinned", repo / "author" / "scripts" / "pinned.py")
        noted = STMT.replace("{lem}", "{cor}").replace("lifts.", "lifts. \\Claude{x} % c")
        h = model.statement_hash_of(STMT)
        self.assertEqual(model.statement_hash_of(noted), h)
        self.assertEqual(dt.statement_hash(noted), h)
        self.assertEqual(pn.statement_hash(noted), h)
        self.assertEqual(pn.norm(noted), pn.norm(STMT))
        self.assertEqual(dt.statement_hash_forms(noted), model.statement_hash_forms(noted))
        self.assertEqual(pn.statement_hash_forms(noted), model.statement_hash_forms(noted))


class TestWorkspaceMacros(Homes):
    """Without ``macros`` the note macros are the defaults and every Author home's."""

    def test_the_author_homes_note_macros_are_read(self):
        write(self.bi / ".claude" / "academy.json", json.dumps(
            {"role": "author", "instance": "author@t", "ns": "paper",
             "author": {"noteMacros": {"human": ["\\Ada"], "coauthors": ["\\bo"],
                                       "machine": ["\\Claude"]}}}))
        registry.clear_cache()
        self.assertIn("\\Ada", model.note_macros())
        self.assertIn("\\bo", model.note_macros())
        self.assertIn("\\cl", model.note_macros())          # the default machine macros
        self.assertEqual(model.statement_hash_of(STMT.replace("closed", "closed \\Ada{q}")),
                         model.statement_hash_of(STMT))

    def test_without_a_workspace_the_shipped_defaults_apply(self):
        # review F3: the set depends on the workspace; without one, the defaults
        import os
        saved = os.environ.pop("ACADEMY_WORKSPACE")
        try:
            os.environ["ACADEMY_WORKSPACE"] = str(self.tmp / "missing.json")
            registry.clear_cache()
            self.assertEqual(set(model.note_macros()) & set(model.DEFAULT_NOTE_MACROS),
                             set(model.DEFAULT_NOTE_MACROS))
        finally:
            os.environ["ACADEMY_WORKSPACE"] = saved
            registry.clear_cache()
        self.assertIn("workspace", model.note_macros.__doc__)

    def test_the_paper_store_hashes_and_lists_the_forms(self):
        write(self.bi / "claims" / "paper" / "prop__foo.md",
              "---\nid: paper:prop:foo\ntitle: prop:foo\nstatus: proved\n"
              "where: sections/a.tex\nhistory:\n  - 2026-11-02 | proved | x\n---\n")
        tex = "\\begin{prop}\\label{prop:foo}Every $x$ is fine.\\end{prop}\n"
        write(self.bi / "sections" / "a.tex", tex)
        registry.clear_cache()
        st = federation.store("paper", self.bi)
        before = st.statement_hash("prop:foo")
        legacy = old_hash(tex.strip())
        write(self.bi / "sections" / "a.tex",
              tex.replace("fine.", "fine. \\Claude{why?} % later\n"))
        registry.clear_cache()
        st = federation.store("paper", self.bi)
        self.assertEqual(st.statement_hash("prop:foo"), before)
        self.assertIn(legacy, st.statement_hash_forms("prop:foo"))


if __name__ == "__main__":
    unittest.main()
