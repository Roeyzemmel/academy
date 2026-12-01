"""The style pattern table (#141): the plugin's rows (author/references/style-patterns.md),
a paper's own rows (its .claude/rules/style.md), and check_paper's W6 warnings."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from fixtures import PLUGIN, REPO, SCRIPTS

sys.path.insert(0, SCRIPTS)
import _author as au  # noqa: E402
import style_patterns as sp  # noqa: E402
import tex2prose as tp  # noqa: E402

GUIDE = os.path.join(REPO, "academy", "references", "writing-style.md")

SHIPPED = {"SymbolStart", "LongSentence", "TwoInferences", "WeTense", "FutureTense",
           "ImpersonalVoice", "OffListConnective", "ItFollows", "NoObviousReason",
           "JustifyByIndeed", "IndeedComma"}

#: one sentence per rule that the rule must flag (the trial's fixtures/positives.tex)
POSITIVES = {
    "SymbolStart": "$X$ is compact.",
    "JustifyByIndeed": "This is because the charts are translations.",
    "IndeedComma": "Indeed the charts are translations.",
    "WeTense": "We will prove the bound.",
    "FutureTense": "This will be used later.",
    "ImpersonalVoice": "One can check that the map is open.",
    "OffListConnective": "Consequently the map is open.",
    "ItFollows": "It follows that the map is open.",
    "NoObviousReason": "Clearly the map is open.",
    "TwoInferences": "The map is open, hence closed, so a homeomorphism.",
    "LongSentence": ("This sentence goes on and on with one clause after another, and then "
                     "another clause, and then one more clause, and then yet another clause, "
                     "and then one more clause again, and then a final clause, and then a "
                     "clause after the final clause, and still more words to pass the "
                     "limit."),
}

NEGATIVES = (
    "We prove the bound. As $g > 1$, the form $\\omega$ has a zero; let $\\sigma$ be one. "
    "Indeed, the charts are translations. Hence the map is open. "
    "The map is open, e.g.\\ $X$ is. See \\cite[loc.\\ cit., p.~508]{K}. "
    "In particular the cover has degree $2$.\n\n"
    "\\begin{enumerate}\n\\item The set $K$ is finite;\n\\item the set $L$ is finite.\n"
    "\\end{enumerate}\n"
)


def hits(text, rows=None, **kw):
    prose = tp.extract(text, **kw)
    return sp.check(prose, rows if rows is not None else sp.default_rows())


class Table(unittest.TestCase):
    def setUp(self):
        self.rows = sp.default_rows()

    def test_the_shipped_rules(self):
        self.assertEqual({r.id for r in self.rows}, SHIPPED)
        self.assertNotIn("ColonJustification", {r.id for r in self.rows})

    def test_every_row_compiles_and_is_a_warning(self):
        for row in self.rows:
            self.assertIsInstance(row.regex, re.Pattern, row.id)
            self.assertEqual(row.level, "W", row.id)
            self.assertIn(row.scope, ("sentence", "paragraph"), row.id)
            self.assertRegex(row.test, r"^(start|match|count>\d+)$", row.id)
            self.assertTrue(row.message, row.id)

    def test_every_source_line_exists_and_says_what_is_quoted(self):
        with open(GUIDE, encoding="utf-8") as fh:
            guide = fh.read().splitlines()
        for row in self.rows:
            ref = row.source_ref()
            self.assertIsNotNone(ref, "%s: source %r" % (row.id, row.source))
            name, line, quote = ref
            self.assertEqual(name, "writing-style.md", row.id)
            self.assertTrue(quote, row.id)
            self.assertTrue(1 <= line <= len(guide), row.id)
            self.assertIn(quote, guide[line - 1],
                          "%s: %r is not on writing-style.md line %d" % (row.id, quote, line))

    def test_each_rule_fires_on_its_positive(self):
        for rule, sentence in POSITIVES.items():
            found = {h.rule for h in hits(sentence)}
            self.assertIn(rule, found, sentence)

    def test_the_positives_fire_nothing_else_than_expected(self):
        found = [h.rule for h in hits("\n".join(POSITIVES.values()))]
        self.assertEqual(sorted(set(found)), sorted(SHIPPED))

    def test_negatives_fire_nothing(self):
        self.assertEqual([(h.rule, h.sentence) for h in hits(NEGATIVES)], [])

    def test_a_statement_or_item_that_opens_with_math(self):
        src = ("\\begin{lem}\\label{lem:a}\n$X$ is finite.\n\\end{lem}\n"
               "\\begin{itemize}\n\\item $K$ is finite.\n\\end{itemize}\n"
               "\\emph{$Y$ is open.}\n\n$2$ points.")
        found = hits(src, statement_envs=["lem"])
        self.assertEqual([(h.rule, h.line, h.statement) for h in found],
                         [("SymbolStart", 2, ("lem", 1)), ("SymbolStart", 5, None),
                          ("SymbolStart", 7, None), ("SymbolStart", 9, None)])

    def test_one_finding_per_rule_and_sentence(self):
        found = hits("Clearly, obviously, the map is open.")
        self.assertEqual([h.rule for h in found], ["NoObviousReason"])

    def test_the_key_ignores_math_numbering(self):
        a = hits("$a$ here. $X$ is compact.")[1]
        b = hits("$X$ is compact.")[0]
        self.assertEqual(a.key, b.key)
        self.assertRegex(a.key, r"^[0-9a-f]{8}$")


class PaperRows(unittest.TestCase):
    STYLE = """# Style

Some prose.

## Style patterns

| id | pattern | scope | test | level | source | message |
|---|---|---|---|---|---|---|
| NoLetUs | `(?i)\\blet us\\b` | sentence | match | W | style.md:3 "Some prose" | Write "we". |
| LongSentence | `\\S+` | sentence | count>80 | W | style.md:3 "Some prose" | Longer than 80 words. |
| ItFollows | `x` | sentence | match | off | style.md:3 "Some prose" | off here |
| Alt | `(?:foo\\|bar)` | paragraph | match | W | style.md:3 "Some prose" | no foo or bar |

After the table.
"""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, "style.md")
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write(self.STYLE)

    def test_paper_rows_add_replace_and_switch_off(self):
        rows, problems = sp.load_rows(self.path)
        self.assertEqual(problems, [])
        self.assertEqual([r.id for r in rows], ["NoLetUs", "LongSentence", "ItFollows", "Alt"])
        merged = sp.merge(sp.default_rows(), rows)
        ids = [r.id for r in merged]
        self.assertIn("NoLetUs", ids)
        self.assertNotIn("ItFollows", ids)
        self.assertEqual(next(r for r in merged if r.id == "LongSentence").test, "count>80")
        self.assertEqual(next(r for r in merged if r.id == "Alt").regex.pattern,
                         "(?:foo|bar)")
        self.assertEqual([h.rule for h in hits("Let us see. It follows.", merged)],
                         ["WeTense", "NoLetUs"])

    def test_a_bad_row_is_reported_not_fatal(self):
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write("\n## Style patterns\n\n| id | pattern | scope | test | level | source |"
                     " message |\n|---|---|---|---|---|---|---|\n"
                     "| Bad | `(` | sentence | match | W | x | m |\n"
                     "| Odd | `x` | page | match | W | x | m |\n")
        rows, problems = sp.load_rows(self.path)
        self.assertEqual(len(rows), 4)
        self.assertEqual(len(problems), 2)
        self.assertIn("Bad", problems[0])

    def test_no_table_no_rows(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("# Style\n\nNothing.\n")
        self.assertEqual(sp.load_rows(self.path), ([], []))
        self.assertEqual(sp.load_rows(os.path.join(self.dir, "missing.md")), ([], []))


MAIN = r"""\documentclass{amsart}
\begin{document}
\section{Alpha}
\input{sections/alpha}
\end{document}
"""

ALPHA = r"""\label{sec:alpha}
We set up notation. $X$ is a surface.
\begin{lem}\label{lem:a}
$K$ is finite.
\end{lem}
\begin{proof}
Immediate. \Claude{$Z$ starts this note.}
\end{proof}
"""


def write_record(root, label, status, kind="claim", evidence=()):
    """A paper claim record ``claims/paper/<label>.md`` (the registry's v2 rows)."""
    path = os.path.join(root, "claims", "paper", label.replace(":", "__") + ".md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rows = "".join('  - "%s"\n' % row for row in evidence)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("---\nid: paper:%s\nkind: %s\ntitle: %s\nstatus: %s\n"
                 "where: sections/alpha.tex\nevidence:%s\nhistory:\n"
                 "  - 2026-11-02 | %s | x\n---\n"
                 % (label, kind, label, status, "\n" + rows.rstrip("\n") if rows else " []",
                    status))


#: a SymbolStart hit in each kind of statement (the human's ruling of 2026-12-01, #141)
BETA = r"""\label{sec:beta}
\begin{lem}\label{lem:proved}
$A$ is proved.
\end{lem}
\begin{lem}\label{lem:pending}
$B$ is under review.
\end{lem}
\begin{lem}\label{lem:gapped}
$C$ had a gap.
\end{lem}
\begin{lem}\label{lem:plain}
$D$ has no review.
\end{lem}
\begin{rmk}\label{rmk:r}
$E$ is a remark.
\end{rmk}
\begin{defn}\label{defn:d}
$F$ is defined.
\end{defn}
\begin{ex}\label{ex:e}
$G$ is an example.
\end{ex}
\begin{lem}\label{lem:broken}
$H$ has an unreadable record.
\end{lem}
\begin{prop}\label{prop:renamed} \label{lem:old}
$I$ keeps its record under the old label.
\end{prop}
"""

REVIEW = "verdict | file:expert@t/reviews/paper/%s/2026-11-30-T-0001/A.md | %s | rv-1 | m"


class ReviewedStatementText(unittest.TestCase):
    """Only a reviewed claim's sentence is protected (statement text of ...)."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        os.makedirs(os.path.join(self.root, "sections"))
        for rel, text in (("main.tex", MAIN.replace("alpha", "beta")),
                          ("sections/beta.tex", BETA)):
            with open(os.path.join(self.root, rel), "w", encoding="utf-8") as fh:
                fh.write(text)
        os.makedirs(os.path.join(self.root, ".claude"))
        with open(os.path.join(self.root, ".claude", "academy.json"), "w") as fh:
            json.dump({"role": "author", "instance": "author@t"}, fh)
        write_record(self.root, "lem:proved", "proved-modulo")
        write_record(self.root, "lem:pending", "sketch",
                     evidence=[REVIEW % ("lem-pending", "CONFIRMED")])
        write_record(self.root, "lem:gapped", "sketch",
                     evidence=[REVIEW % ("lem-gapped", "GAP")])
        write_record(self.root, "lem:plain", "sketch")
        write_record(self.root, "lem:old", "proved")
        write_record(self.root, "rmk:r", "proved")
        write_record(self.root, "defn:d", "proved", kind="definition",
                     evidence=[REVIEW % ("defn-d", "CONFIRMED")])
        write_record(self.root, "ex:e", "proved", kind="example")
        with open(os.path.join(self.root, "claims", "paper", "lem__broken.md"), "w",
                  encoding="utf-8") as fh:
            fh.write("---\nid: paper:lem:broken\nkind: claim\n  bad indent\n"
                     "status: proved\n---\n")

    def style(self):
        res = subprocess.run([sys.executable, os.path.join(SCRIPTS, "check_paper.py"),
                              "--root", self.root, "--style"],
                             capture_output=True, timeout=120,
                             env=dict(os.environ, ACADEMY_ROOT=REPO))
        out = res.stdout.decode("utf-8")
        hits = {}
        for ln in out.splitlines():
            m = re.search(r'\[W6\] "\$(\w)\$', ln)
            if m:
                hits[m.group(1)] = ln
        return res.returncode, hits, out, res.stderr.decode("utf-8")

    def test_only_reviewed_claims_are_protected(self):
        code, hits, out, err = self.style()
        self.assertEqual(code, 0, out + err)
        self.assertEqual(sorted(hits), list("ABCDEFGHI"), out)
        protected = {k for k, ln in hits.items() if "statement text of" in ln}
        # proved-modulo, a sketch with a CONFIRMED review, an unreadable record, and a
        # record under the statement's second label
        self.assertEqual(protected, {"A", "B", "H", "I"}, out)
        self.assertIn("statement text of prop:renamed", hits["I"])
        self.assertIn("statement text of lem:proved", hits["A"])
        self.assertIn("statement text of lem:pending", hits["B"])
        self.assertIn("lem:broken", err)              # said in a NOTE
        self.assertIn("NOTE: W6", err)

    def test_an_unreadable_registry_protects_every_claim_environment(self):
        sys.path.insert(0, SCRIPTS)
        import check_paper as cp
        from unittest import mock
        with mock.patch.object(cp, "reviewed_labels",
                               return_value=({}, "no engine")):
            cp.configure({})
            paper = cp.build_paper(self.root)
            import io
            from contextlib import redirect_stderr
            buf = io.StringIO()
            with redirect_stderr(buf):
                found = cp.rule_style(paper, self.root)
        protected = {f.message.split('"')[1][1] for f in found
                     if "statement text of" in f.message}
        self.assertEqual(protected, set("ABCDGHI"))   # not the remark nor the definition
        self.assertIn("could not be read (no engine)", buf.getvalue())


class CheckPaperStyle(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        os.makedirs(os.path.join(self.root, "sections"))
        os.makedirs(os.path.join(self.root, ".claude", "rules"))
        for rel, text in (("main.tex", MAIN), ("sections/alpha.tex", ALPHA)):
            with open(os.path.join(self.root, rel), "w", encoding="utf-8") as fh:
                fh.write(text)
        with open(os.path.join(self.root, ".claude", "academy.json"), "w") as fh:
            json.dump({"role": "author", "instance": "author@t",
                       "author": {"noteMacros": {"machine": ["\\Claude"]}}}, fh)
        write_record(self.root, "lem:a", "proved")

    def run_cp(self, *args):
        res = subprocess.run([sys.executable, os.path.join(SCRIPTS, "check_paper.py"),
                              "--root", self.root, "--no-log", "--no-registry"] + list(args),
                             capture_output=True, timeout=120)
        return res.returncode, res.stdout.decode("utf-8"), res.stderr.decode("utf-8")

    def test_style_findings_are_w6_warnings_keyed_for_the_baseline(self):
        code, out, err = self.run_cp()
        self.assertEqual(code, 0, out + err)
        lines = [ln.strip() for ln in out.splitlines() if "[W6]" in ln]
        self.assertEqual(len(lines), 2, out)
        self.assertRegex(lines[0], r'^sections/alpha\.tex:2: style:SymbolStart#[0-9a-f]{8}: '
                                   r'\[W6\] "\$X\$ is a surface\." ')
        self.assertRegex(lines[1], r'^sections/alpha\.tex:4: style:SymbolStart#[0-9a-f]{8}: '
                                   r'\[W6\] "\$K\$ is finite\." .*statement text of lem:a')
        self.assertNotIn("$Z$", out)                  # the note macro's text is not prose
        keys = au.findings(out)
        self.assertEqual(len(keys), 2)
        self.assertTrue(all(k.endswith("|W6") for k in keys))
        self.assertEqual(au.new_findings(self.root, {}, out), {})   # never blocking

    def test_strict_does_not_fail_on_style(self):
        # without a build, R7 (a warning) fails --strict either way: the style findings
        # must not change the exit code
        code, out, err = self.run_cp("--strict")
        self.assertIn("[W6]", out)
        code_without, out_without, _ = self.run_cp("--strict", "--no-style")
        self.assertNotIn("[W6]", out_without)
        self.assertEqual(code, code_without, out + err)
        os.makedirs(os.path.join(self.root, ".build"))
        with open(os.path.join(self.root, ".build", "main.pdf"), "wb") as fh:
            fh.write(b"%PDF-1.4\n")
        code, out, err = self.run_cp("--strict")
        if "[R7]" not in out:                       # a clean run: only the style warnings
            self.assertEqual(code, 0, out + err)

    def test_style_only_and_no_style(self):
        code, out, _ = self.run_cp("--style")
        self.assertEqual(code, 0)
        self.assertIn("STYLE (2;", out)
        self.assertNotIn("VIOLATIONS", out)
        code, out, _ = self.run_cp("--no-style")
        self.assertEqual(code, 0)
        self.assertNotIn("[W6]", out)

    def test_paper_rows_are_read_from_its_style_file(self):
        with open(os.path.join(self.root, ".claude", "rules", "style.md"), "w",
                  encoding="utf-8") as fh:
            fh.write("## Style patterns\n\n| id | pattern | scope | test | level | source | "
                     "message |\n|---|---|---|---|---|---|---|\n"
                     "| NoSetUp | `\\bset up\\b` | sentence | match | W | style.md:1 \"x\" | "
                     "say define |\n| SymbolStart | `x` | sentence | start | off | - | - |\n")
        code, out, err = self.run_cp("--style")
        self.assertEqual(code, 0, out + err)
        self.assertIn("style:NoSetUp#", out)
        self.assertNotIn("style:SymbolStart#", out)

    def test_a_strict_warning_that_is_not_style_still_fails(self):
        with open(os.path.join(self.root, "sections", "alpha.tex"), "a",
                  encoding="utf-8") as fh:
            fh.write("\\begin{lem}\nNo label.\n\\end{lem}\n")
        code, out, _ = self.run_cp("--strict")
        self.assertEqual(code, 1, out)


class Docs(unittest.TestCase):
    def test_the_table_is_documented(self):
        with open(os.path.join(PLUGIN, "README.md"), encoding="utf-8") as fh:
            self.assertIn("style-patterns.md", fh.read())
        with open(GUIDE, encoding="utf-8") as fh:
            self.assertIn("author/references/style-patterns.md", fh.read())


if __name__ == "__main__":
    unittest.main()
