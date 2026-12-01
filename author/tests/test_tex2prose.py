"""tex2prose.py (#141): a section file to plain prose with an exact map back to the .tex,
and the sentence splitter the style table runs on."""

import os
import subprocess
import sys
import tempfile
import unittest

from fixtures import SCRIPTS

sys.path.insert(0, SCRIPTS)
import tex2prose as tp  # noqa: E402


def sents(prose):
    return [prose.text[a:b] for a, b in tp.sentences(prose.text)]


class Extract(unittest.TestCase):
    def test_math_becomes_numbered_tokens(self):
        p = tp.extract("Let $x$ be a point and $y$ another.\n")
        self.assertEqual(p.text, "Let MATHX1 be a point and MATHX2 another.")

    def test_display_math_and_math_envs(self):
        p = tp.extract("We have \\[ a = b \\] and\n\\begin{equation}\nc\n\\end{equation}\nso.")
        self.assertEqual(p.text, "We have MATHX1 and MATHX2 so.")

    def test_display_math_keeps_its_final_period(self):
        p = tp.extract("Then \\[ x = y. \\] Hence $z$ holds.")
        self.assertEqual(sents(p), ["Then MATHX1.", "Hence MATHX2 holds."])

    def test_items_are_paragraphs(self):
        src = ("\\begin{enumerate}\n  \\item \\label{it:x} $K$ is finite;\n"
               "  \\item[(b)] $L$ is finite.\n\\end{enumerate}\n")
        p = tp.extract(src)
        self.assertEqual(p.text.split("\n\n"), ["MATHX1 is finite;", "MATHX2 is finite."])

    def test_note_macros_are_dropped_with_their_argument(self):
        src = "We \\Claude{a note. $x$ starts {here}} prove \\Claude[await]{T-1} it \\rz{why?}."
        p = tp.extract(src, drop_macros=["\\Claude", "rz"])
        self.assertEqual(p.text, "We prove it.")
        kept = tp.extract(src)
        self.assertIn("a note.", kept.text)

    def test_emph_and_textbf_keep_their_text(self):
        p = tp.extract("\\emph{Foo} bar and \\textbf{baz}.\n\n\\emph{$X$ is open.}")
        self.assertEqual(p.text.split("\n\n"), ["Foo bar and baz.", "MATHX1 is open."])

    def test_refs_cites_labels_and_comments(self):
        p = tp.extract("By \\cref{lem:a} and \\cite[Thm.~2]{K} % a comment $x$\nit holds."
                       "\\label{eq:z} 50\\% of it.")
        self.assertEqual(p.text, "By Ref and Cite it holds. 50% of it.")

    def test_line_map_is_exact(self):
        src = "First line.\n% comment\nSecond $x$\n  is compact.\n\nThird\n\\[\n a \\]\nend."
        p = tp.extract(src)
        for word, line in (("First", 1), ("Second", 3), ("compact", 4), ("Third", 6),
                           ("end", 9)):
            self.assertEqual(p.line_at(p.text.index(word)), line, word)
        self.assertEqual(p.line_at(p.text.index("MATHX2")), 7)
        self.assertEqual(src[p.offsets[p.text.index("compact")]:][:7], "compact")

    def test_statement_text_is_flagged(self):
        src = ("Intro $a$.\n\\begin{lem}[Title]\\label{lem:a}\n$X$ is finite.\n\\end{lem}\n"
               "\\begin{proof}\n$Y$ too.\n\\end{proof}\n")
        p = tp.extract(src, statement_envs=["lem"])
        self.assertEqual(p.text.split("\n\n"), ["Intro MATHX1.", "MATHX2 is finite.",
                                                "MATHX3 too."])
        i = p.text.index("MATHX2")
        self.assertEqual(p.statement_at(i), ("lem", 2))
        self.assertIsNone(p.statement_at(p.text.index("MATHX3")))
        self.assertIsNone(p.statement_at(0))

    def test_dropped_environments_and_line_breaks(self):
        p = tp.extract("A.\\\\[2pt] B.\n\\begin{tikzpicture}\\draw (0,0);\\end{tikzpicture}\nC.")
        self.assertEqual(sents(p), ["A.", "B.", "C."])

    def test_note_macros_from_author_block(self):
        block = {"noteMacros": {"human": ["\\ada"], "coauthors": ["\\bo"],
                                "machine": ["\\Claude"]}}
        self.assertEqual(sorted(tp.note_macros(block)), ["Claude", "ada", "bo"])
        self.assertEqual(tp.note_macros(None), [])


class Sentences(unittest.TestCase):
    def test_abbreviations_do_not_end_a_sentence(self):
        text = ("Take a cover, e.g. MATHX1 of degree two. This is, i.e. MATHX2, open. "
                "See Cite (loc. cit., p. 508). Compare cf. Ref and resp. MATHX3 here. "
                "So do Smith et al. in their work. Fig. 2 shows it. vs. this.")
        self.assertEqual(
            [text[a:b] for a, b in tp.sentences(text)],
            ["Take a cover, e.g. MATHX1 of degree two.", "This is, i.e. MATHX2, open.",
             "See Cite (loc. cit., p. 508).", "Compare cf. Ref and resp. MATHX3 here.",
             "So do Smith et al. in their work.", "Fig. 2 shows it. vs. this."])

    def test_sentence_ends_split(self):
        text = ("It is open. MATHX1 is closed! Why? \"Quoted.\" Then (a) holds by Ref. "
                "Hence Cite. So.\n\nNext")
        self.assertEqual([text[a:b] for a, b in tp.sentences(text)],
                         ["It is open.", "MATHX1 is closed!", "Why?", "\"Quoted.\"",
                          "Then (a) holds by Ref.", "Hence Cite.", "So.", "Next"])

    def test_a_single_capital_ends_a_sentence(self):
        text = "This is Theorem A. MATHX1 is open. Done."
        self.assertEqual([text[a:b] for a, b in tp.sentences(text)],
                         ["This is Theorem A.", "MATHX1 is open.", "Done."])


class Cli(unittest.TestCase):
    def test_cli_prints_sentences_with_lines(self):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(d, True))
        path = os.path.join(d, "s.tex")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("One.\n$X$ is two.\n")
        res = subprocess.run([sys.executable, os.path.join(SCRIPTS, "tex2prose.py"), path,
                              "--sentences"], capture_output=True, timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.decode("utf-8").splitlines(),
                         ["1\tOne.", "2\tMATHX1 is two."])


if __name__ == "__main__":
    unittest.main()
