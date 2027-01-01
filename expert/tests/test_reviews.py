"""reviews.py new-pass: one open pass per statement (workflow fix 8, 2026-10-09)."""

import json
import os
import sys
import unittest

import fixtures

SUBJ = "paper:lem:strip-bound"


class NewPassTests(unittest.TestCase):
    def setUp(self):
        self.sb = fixtures.Sandbox()
        self.addCleanup(self.sb.close)

    def run_cli(self, *args):
        return fixtures.run_script("reviews.py", args=list(args) + ["--home", self.sb.lib])

    def test_second_concurrent_pass_refused(self):
        code, name, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-0007")
        self.assertEqual(code, 0, err)
        self.assertTrue(str(name).endswith("-T-0007"))
        # the same step again: the same pass, not a refusal
        code, again, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-0007")
        self.assertEqual((code, again), (0, name), err)
        code, out, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-0009")
        self.assertEqual(code, 1)
        self.assertIn("already has an open pass", err)
        # another statement is not affected
        code, out, err = self.run_cli("new-pass", "paper:lem:other", "--ticket", "T-0009")
        self.assertEqual(code, 0, err)

    def test_a_concluded_or_abandoned_pass_is_closed(self):
        code, name, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-0007")
        code, d, err = self.run_cli("dir", SUBJ, name)
        os.makedirs(d)
        with open(os.path.join(d, "decision.md"), "w") as fh:
            fh.write("decided\n")
        code, out, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-0009")
        self.assertEqual(code, 0, err)
        code, out2, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-0011")
        self.assertEqual(code, 1)
        code, path, err = self.run_cli("abandon", SUBJ, out, "--reason", "relaunched")
        self.assertEqual(code, 0, err)
        self.assertTrue(str(path).endswith("abandoned.md"))
        code, out3, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-0011")
        self.assertEqual(code, 0, err)

    def test_an_abandoned_pass_is_not_reopened_by_the_same_ticket_on_the_same_day(self):
        """#171 (T-2495): new-pass gave the abandoned folder back, its stale A.md in it."""
        code, name, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-2495")
        code, d, err = self.run_cli("dir", SUBJ, name)
        os.makedirs(d)
        with open(os.path.join(d, "A.md"), "w") as fh:
            fh.write("---\nrun: A\n---\n")
        for want in (name + "-2", name + "-3"):
            code, out, err = self.run_cli("abandon", SUBJ, name if want.endswith("2") else
                                          name + "-2", "--reason", "statement changed")
            self.assertEqual(code, 0, err)
            code, out, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-2495")
            self.assertEqual((code, out), (0, want), err)
            # a rerun resumes it
            code, out, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-2495")
            self.assertEqual((code, out), (0, want), err)

    def test_a_suffixed_pass_is_its_tickets_own_on_another_day(self):
        import reviews
        d = os.path.join(self.sb.lib, "reviews", "paper", "lem-strip-bound",
                         "2026-09-28-T-2495-2")
        os.makedirs(d)               # no .open note: the name says the ticket
        with open(os.path.join(d, "A.md"), "w") as fh:
            fh.write("---\nrun: A\n---\n")
        code, out, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-2495")
        self.assertEqual((code, out), (0, "2026-09-28-T-2495-2"), err)
        for n in ("2026-09-28-T-2495", "2026-09-28-T-2495-2-reword", "2026-09-28-T-2495-reword"):
            self.assertEqual(reviews._pass_ticket(self.sb.lib, SUBJ, n), "T-2495", n)

    def test_landed_runs_without_decision_count_as_open(self):
        d = os.path.join(self.sb.lib, "reviews", "paper", "lem-strip-bound", "2026-09-28-x")
        os.makedirs(d)
        with open(os.path.join(d, "A.md"), "w") as fh:
            fh.write("---\nrun: A\n---\n")
        code, out, err = self.run_cli("new-pass", SUBJ)
        self.assertEqual(code, 1)
        self.assertIn("2026-09-28-x", err)


OLD = "Let $M$ be a compact translation surface. Then every point is illuminated."
NEW = "Let $M$ be a translation surface. Then every point of $M$ is illuminated."


class RewordPassTests(unittest.TestCase):
    """T-0347: a reword pass on a statement reworded after a CONFIRMED x2 pass."""

    def setUp(self):
        import decision_table as dt
        self.dt = dt
        self.sb = fixtures.Sandbox()
        self.addCleanup(self.sb.close)
        self.old_hash = dt.statement_hash(OLD)
        self.base = "2026-09-28-T-0007"
        self.bdir = os.path.join(self.sb.lib, "reviews", "paper", "lem-strip-bound",
                                 self.base)
        os.makedirs(self.bdir)
        for run in ("A", "B"):
            self.write_run(run, "CONFIRMED")
        with open(os.path.join(self.bdir, "decision.md"), "w", encoding="utf-8") as fh:
            fh.write("# decision\noutcome: confirmed\n")

    def write_run(self, run, verdict, h=None):
        with open(os.path.join(self.bdir, run + ".md"), "w", encoding="utf-8") as fh:
            fh.write("---\nsubject: %s\npass: %s\nrun: %s\nrun_id: rv-%s\n"
                     "verdict: %s\nmodulo: []\nmodel: claude-opus-5-5\n"
                     "statement_hash: %s\n---\n\nRun %s report: the proof uses "
                     "compactness in step 2.\n"
                     % (SUBJ, self.base, run, run, verdict, h or self.old_hash, run))

    def run_cli(self, *args):
        return fixtures.run_script("reviews.py", args=list(args) + ["--home", self.sb.lib])

    def test_reword_pass_opens_on_a_confirmed_base(self):
        code, name, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-0347",
                                       "--reword-of", self.base)
        self.assertEqual(code, 0, err)
        self.assertTrue(str(name).endswith("-T-0347-reword"), name)
        # one open pass per statement still holds
        code, out, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-0400")
        self.assertEqual(code, 1)

    def test_a_rerun_of_the_same_ticket_resumes_its_open_pass(self):
        """#89: T-0895's pass opened one day is resumed by the same ticket the next day;
        another ticket is still refused while it is open."""
        import datetime
        import reviews
        day1, day2 = datetime.datetime(2026, 11, 19, 9), datetime.datetime(2026, 11, 20, 9)
        p1 = reviews.open_pass(self.sb.lib, "paper:lem:fresh", "T-0895", now=day1)
        self.assertEqual(p1, "2026-11-19-T-0895")
        self.assertEqual(reviews.open_pass(self.sb.lib, "paper:lem:fresh", "T-0895", now=day2), p1)
        with self.assertRaises(reviews.Refused):
            reviews.open_pass(self.sb.lib, "paper:lem:fresh", "T-0900", now=day2)
        with self.assertRaises(reviews.Refused):
            reviews.open_pass(self.sb.lib, "paper:lem:fresh", None, now=day2)

    def test_list_shows_each_pass_recorded_outcome(self):
        """#147: the prove workflow reads whether a repair answers a reword-gap pass from
        the outcome each pass's decision.md records, which list prints (and abandoned)."""
        d = os.path.join(self.sb.lib, "reviews", "paper", "lem-strip-bound",
                         "2026-11-27-T-0500-reword")
        os.makedirs(d)
        with open(os.path.join(d, "decision.md"), "w", encoding="utf-8") as fh:
            fh.write("# decision\n\n- outcome: `reword-gap`\n- base_outcome: `confirmed`\n")
        a = os.path.join(self.sb.lib, "reviews", "paper", "lem-strip-bound", "2026-11-28-x")
        os.makedirs(a)
        with open(os.path.join(a, "abandoned.md"), "w", encoding="utf-8") as fh:
            fh.write("relaunched\n")
        code, out, err = self.run_cli("list", SUBJ, "--json")
        self.assertEqual(code, 0, err)
        rows = {r["pass"]: r for r in (out if isinstance(out, list) else json.loads(out))}
        self.assertEqual((rows[self.base]["outcome"], rows[self.base]["abandoned"]),
                         ("confirmed", False))
        self.assertEqual(rows["2026-11-27-T-0500-reword"]["outcome"], "reword-gap")
        self.assertEqual((rows["2026-11-28-x"]["outcome"], rows["2026-11-28-x"]["abandoned"]),
                         ("", True))
        code, out, err = self.run_cli("list", SUBJ)
        self.assertEqual(code, 0, err)
        lines = {ln.split("\t")[0]: ln for ln in out.splitlines()}
        self.assertIn("[outcome reword-gap]", lines["2026-11-27-T-0500-reword"])
        self.assertIn("[outcome confirmed]", lines[self.base])
        self.assertIn("[abandoned]", lines["2026-11-28-x"])

    def test_reword_brief_tells_r_the_proof_changed(self):
        """#147 (the human's ruling, 2026-11-28: after a reword GAP the next review is a reword against the
        last confirmed statement, even if the proof was rewritten): the brief inlines the
        proof now and the proof the base pass reviewed, and says the proof changed."""
        code, name, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-0600",
                                       "--reword-of", self.base)
        self.assertEqual(code, 0, err)
        scratch = os.path.join(self.sb.lib, "scratch")
        os.makedirs(scratch)
        newp, oldp = os.path.join(scratch, "attempt-2.md"), os.path.join(scratch, "attempt-1.md")
        with open(newp, "w", encoding="utf-8") as fh:
            fh.write("Step 2 now uses the systole bound instead of compactness.\n")
        with open(oldp, "w", encoding="utf-8") as fh:
            fh.write("Step 2 uses compactness.\n")
        code, out, err = self.run_cli("reword-brief", SUBJ, name, "--old-text", OLD,
                                      "--new-text", NEW, "--proof-file", newp,
                                      "--base-proof-file", oldp)
        self.assertEqual(code, 0, err)
        self.assertIn("The proof changed since the base pass", out)
        self.assertIn("## The proof now", out)
        self.assertIn("systole bound instead of compactness", out)
        self.assertIn("## The proof as the base pass reviewed it", out)
        self.assertIn("Step 2 uses compactness.", out)
        self.assertLess(out.index("## The proof now"), out.index("## The base pass's decision"))
        # without --proof-file the brief is as before: nothing about a changed proof
        code, out, err = self.run_cli("reword-brief", SUBJ, name, "--old-text", OLD,
                                      "--new-text", NEW)
        self.assertEqual(code, 0, err)
        self.assertNotIn("The proof changed", out)
        self.assertNotIn("## The proof now", out)
        # a base proof without the proof now is refused: there is nothing to compare
        code, out, err = self.run_cli("reword-brief", SUBJ, name, "--old-text", OLD,
                                      "--new-text", NEW, "--base-proof-file", oldp)
        self.assertEqual(code, 1)
        self.assertIn("--proof-file", err)
        # a named proof file that is missing is refused, not shown as missing
        code, out, err = self.run_cli("reword-brief", SUBJ, name, "--old-text", OLD,
                                      "--new-text", NEW, "--proof-file", newp + ".nope")
        self.assertEqual(code, 1)

    def test_reword_pass_refused_without_a_confirmed_base(self):
        code, out, err = self.run_cli("new-pass", SUBJ, "--reword-of", "2026-01-01-none")
        self.assertEqual(code, 1)
        self.assertIn("base pass", err)
        self.write_run("B", "GAP")
        code, out, err = self.run_cli("new-pass", SUBJ, "--reword-of", self.base)
        self.assertEqual(code, 1)
        self.assertIn("not CONFIRMED x2", err)
        self.write_run("B", "CONFIRMED")
        with open(os.path.join(self.bdir, "abandoned.md"), "w", encoding="utf-8") as fh:
            fh.write("dead\n")
        code, out, err = self.run_cli("new-pass", SUBJ, "--reword-of", self.base)
        self.assertEqual(code, 1)

    def test_the_brief_bundle(self):
        code, name, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-0347",
                                       "--reword-of", self.base)
        old = self.sb.write("scratch/old.txt", OLD)
        new = self.sb.write("scratch/new.txt", NEW)
        finding = self.sb.write("scratch/finding.md", "Wording: compact is redundant.")
        out_path = self.sb.path("scratch/bundle.md")
        code, out, err = self.run_cli("reword-brief", SUBJ, name, "--old-file", old,
                                      "--new-file", new, "--findings", finding,
                                      "--findings", "T-0301 thread, 2026-10-11",
                                      "--ticket", "T-0347", "--out", out_path)
        self.assertEqual(code, 0, err)
        with open(out_path, encoding="utf-8") as fh:
            b = fh.read()
        for want in ("run: R", "mode: reword", "base_pass: %s" % self.base,
                     "base_hash: %s" % self.old_hash,
                     "statement_hash: %s" % self.dt.statement_hash(NEW),
                     "pass: %s" % name, "ticket: T-0347", OLD, NEW,
                     "[-compact-]", "{+of $M$+}", "decision.md", "A.md", "B.md",
                     "uses compactness in step 2", "compact is redundant",
                     "T-0301 thread"):
            self.assertIn(want, b)

    def test_two_passes_get_two_bundle_paths(self):
        # #146: parallel reword passes in one session shared <scratch>/bundle.md; the
        # bundle path is per claim and pass
        import reviews
        scratch = self.sb.path("scratch")
        a = reviews.bundle_path(scratch, "paper:defn:dihedral-flat-structure",
                                "2026-11-27-2326-reword")
        b = reviews.bundle_path(scratch, "paper:defn:gluing-model", "2026-11-27-2327-reword")
        c = reviews.bundle_path(scratch, "paper:defn:gluing-model", "2026-11-27-2326-reword")
        self.assertEqual(len({a, b, c}), 3)
        self.assertIn("paper-defn-gluing-model-2026-11-27-2327-reword", b)
        self.assertNotEqual(reviews.bundle_path(scratch, SUBJ, "p", "amend"),
                            reviews.bundle_path(scratch, SUBJ, "p", "reword"))
        code, name, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-0347",
                                       "--reword-of", self.base)
        old = self.sb.write("scratch/old.txt", OLD)
        new = self.sb.write("scratch/new.txt", NEW)
        code, out, err = self.run_cli("reword-brief", SUBJ, name.strip(), "--old-file", old,
                                      "--new-file", new, "--out-dir", scratch)
        self.assertEqual(code, 0, err)
        path = out.strip()
        self.assertEqual(os.path.normcase(os.path.abspath(path)),
                         os.path.normcase(os.path.abspath(
                             reviews.bundle_path(scratch, SUBJ, name.strip()))))
        with open(path, encoding="utf-8") as fh:
            self.assertIn("pass: %s" % name.strip(), fh.read())

    def test_the_brief_refuses_a_wrong_old_statement(self):
        code, name, err = self.run_cli("new-pass", SUBJ, "--reword-of", self.base)
        code, out, err = self.run_cli("reword-brief", SUBJ, name, "--old-text", "other",
                                      "--new-text", NEW)
        self.assertEqual(code, 1)
        self.assertIn("base_hash", err)
        code, out, err = self.run_cli("reword-brief", SUBJ, name, "--old-text", OLD,
                                      "--new-text", OLD + "  ")
        self.assertEqual(code, 1)
        self.assertIn("did not change", err)
        # a pass that is not a reword pass has no bundle
        code, out, err = self.run_cli("reword-brief", SUBJ, self.base, "--old-text", OLD,
                                      "--new-text", NEW)
        self.assertEqual(code, 1)

    def test_a_base_hash_stored_before_the_notes_stopped_counting(self):
        # 2026-12-02: the base pass hashed a LaTeX statement with its note in it (the
        # legacy form); the brief takes that text, and a new text differing only by the
        # note is no change
        import hashlib
        old = ("\\begin{lem}\\label{lem:strip-bound} \\Claude{a note}\n" + OLD +
               "\n\\end{lem}")
        legacy = hashlib.sha256(" ".join(old.split()).encode("utf-8")).hexdigest()[:16]
        self.assertNotEqual(legacy, self.dt.statement_hash(old))
        for run in ("A", "B"):
            self.write_run(run, "CONFIRMED", h=legacy)
        code, name, err = self.run_cli("new-pass", SUBJ, "--reword-of", self.base)
        self.assertEqual(code, 0, err)
        new = old.replace(OLD, NEW).replace(" \\Claude{a note}", "")
        code, out, err = self.run_cli("reword-brief", SUBJ, name.strip(), "--old-text", old,
                                      "--new-text", new)
        self.assertEqual(code, 0, err)
        self.assertIn("base_hash: %s" % legacy, out)
        code, out, err = self.run_cli("reword-brief", SUBJ, name.strip(), "--old-text", old,
                                      "--new-text", old.replace(" \\Claude{a note}", ""))
        self.assertEqual(code, 1)
        self.assertIn("did not change", err)
        # review F9: the base matched in a legacy form is said so
        self.assertIn("matches the base pass (legacy hash form)", err)

    def test_a_base_hash_stored_without_the_statement_heading(self):
        # #207: the base pass hashed a notebook statement without its `## Statement` line
        old, new = "## Statement\n\n" + OLD + "\n", "## Statement\n\n" + NEW + "\n"
        bare = self.dt.statement_hash(OLD)
        for run in ("A", "B"):
            self.write_run(run, "CONFIRMED", h=bare)
        code, name, err = self.run_cli("new-pass", SUBJ, "--reword-of", self.base)
        self.assertEqual(code, 0, err)
        code, out, err = self.run_cli("reword-brief", SUBJ, name.strip(), "--old-text", old,
                                      "--new-text", new)
        self.assertEqual(code, 0, err)
        self.assertIn("base_hash: %s" % bare, out)
        self.assertIn("statement_hash: %s" % self.dt.statement_hash(new), out)
        code, out, err = self.run_cli("reword-brief", SUBJ, name.strip(), "--old-text", OLD,
                                      "--new-text", old)
        self.assertEqual(code, 1)
        self.assertIn("did not change", err)
        self.assertIn("without its `## Statement` heading", err)
        self.assertNotIn("notes", err)

    def land_reword(self, pass_, base, base_hash, new_hash, run_id, verdict="CONFIRMED"):
        d = os.path.join(self.sb.lib, "reviews", "paper", "lem-strip-bound", pass_)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "R.md"), "w", encoding="utf-8") as fh:
            fh.write("---\nsubject: %s\npass: %s\nrun: R\nrun_id: %s\nverdict: %s\n"
                     "modulo: []\nmodel: claude-opus-5-5\nstatement_hash: %s\n"
                     "mode: reword\nbase_pass: %s\nbase_hash: %s\n"
                     "reword_scope: equivalent\n---\n\nRun R report.\n"
                     % (SUBJ, pass_, run_id, verdict, new_hash, base, base_hash))
        with open(os.path.join(d, "decision.md"), "w", encoding="utf-8") as fh:
            fh.write("outcome: confirmed\n")

    def test_a_reword_of_a_reword_of_a_reword(self):
        """#127: a three-link chain. Each new pass stands on the last confirmed one; the
        old statement is the wording that pass confirmed, and the note names the root."""
        third = NEW.replace("illuminated", "lit")
        fourth = third.replace("translation surface", "surface")
        h1, h2, h3 = (self.dt.statement_hash(t) for t in (NEW, third, fourth))
        p1, p2 = "2026-10-01-T-0100-reword", "2026-10-05-T-0200-reword"
        self.land_reword(p1, self.base, self.old_hash, h1, "rv-R1")
        self.land_reword(p2, p1, h1, h2, "rv-R2")
        code, name, err = self.run_cli("new-pass", SUBJ, "--ticket", "T-0300",
                                       "--reword-of", p2)
        self.assertEqual(code, 0, err)
        import reviews
        note = reviews.pass_note(self.sb.lib, SUBJ, name)
        self.assertEqual((note["reword_of"], note["base_hash"], note["root_pass"],
                          note["root_hash"]), (p2, h2, self.base, self.old_hash))
        self.assertEqual(note["chain"], " -> ".join([self.base, p1, p2]))
        code, out, err = self.run_cli("reword-brief", SUBJ, name, "--old-text", third,
                                      "--new-text", fourth)
        self.assertEqual(code, 0, err)
        for want in ("base_pass: %s" % p2, "base_hash: %s" % h2,
                     "root_pass: %s" % self.base, "root_hash: %s" % self.old_hash,
                     "statement_hash: %s" % h3, "[-translation-]",
                     "%s/R.md" % p2):
            self.assertIn(want, out)
        # the diff is the last step only: the first wording is not the reference
        for old in (OLD, NEW):
            code, out, err = self.run_cli("reword-brief", SUBJ, name, "--old-text", old,
                                          "--new-text", fourth)
            self.assertEqual(code, 1, out)
            self.assertIn("base_hash", err)

    def test_a_broken_chain_is_refused(self):
        third = NEW.replace("illuminated", "lit")
        h1, h2 = (self.dt.statement_hash(t) for t in (NEW, third))
        p1, p2 = "2026-10-01-T-0100-reword", "2026-10-05-T-0200-reword"
        # the second link checked against the root's wording, not the first link's
        self.land_reword(p1, self.base, self.old_hash, h1, "rv-R1")
        self.land_reword(p2, p1, self.old_hash, h2, "rv-R2")
        code, out, err = self.run_cli("new-pass", SUBJ, "--reword-of", p2)
        self.assertEqual(code, 1, out)
        # the first link GAP
        self.land_reword(p2, p1, h1, h2, "rv-R2")
        self.land_reword(p1, self.base, self.old_hash, h1, "rv-R1", verdict="GAP")
        code, out, err = self.run_cli("new-pass", SUBJ, "--reword-of", p2)
        self.assertEqual(code, 1, out)
        self.assertIn("does not confirm", err)
        # the blind root not CONFIRMED x2
        self.land_reword(p1, self.base, self.old_hash, h1, "rv-R1")
        self.write_run("B", "GAP")
        code, out, err = self.run_cli("new-pass", SUBJ, "--reword-of", p2)
        self.assertEqual(code, 1, out)

    def test_word_diff(self):
        import reviews
        self.assertEqual(reviews.word_diff("a b c", "a x c"), "a [-b-] {+x+} c")
        self.assertEqual(reviews.word_diff("a b", "a b"), "a b")


NEW_SUBJ = "paper:cor:strip-bound"
COR_RECORD = """---
id: paper:cor:strip-bound
kind: claim
title: "strip bound, as a corollary"
status: sketch
lifecycle: active
where: sections/a.tex
{sup}evidence: []
history:
  - 2026-10-17 | sketch | renamed from lem:strip-bound
---
Body.
"""


class RewordRenamedTests(unittest.TestCase):
    """T-0476: a reword pass on a renamed record (``paper:cor:strip-bound`` supersedes
    ``paper:lem:strip-bound``) whose CONFIRMED x2 base pass is filed under the old id."""

    # the same base pass as RewordPassTests (filed under SUBJ), without rerunning its tests
    setUp = RewordPassTests.setUp
    write_run = RewordPassTests.write_run
    run_cli = RewordPassTests.run_cli

    def record(self, sup="supersedes:\n  - paper:lem:strip-bound\n"):
        self.sb.write("paperhome/claims/paper/cor__strip-bound.md",
                      COR_RECORD.format(sup=sup))

    def test_reword_pass_on_a_base_of_the_superseded_id(self):
        self.record()
        code, name, err = self.run_cli("new-pass", NEW_SUBJ, "--ticket", "T-0476",
                                       "--reword-of", self.base, "--base-subject", SUBJ)
        self.assertEqual(code, 0, err)
        self.assertTrue(str(name).endswith("-T-0476-reword"), name)
        note = os.path.join(self.sb.lib, "reviews", "paper", "cor-strip-bound", ".open",
                            name)
        with open(note, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("base_subject: %s" % SUBJ, text)
        self.assertIn("reword_of: %s" % self.base, text)
        self.assertIn("base_hash: %s" % self.old_hash, text)
        # no new text given: the registry's statement of NEW_SUBJ, the one a status
        # change checks the reword verdict's hash against (T-0464)
        code, out, err = self.run_cli("reword-brief", NEW_SUBJ, name, "--old-text", OLD)
        self.assertEqual(code, 0, err)
        import reviews
        _t, now = reviews.registry_statement(NEW_SUBJ)
        self.assertIsNotNone(now)
        self.assertIn("statement_hash: %s" % now, out)
        for want in ("subject: %s" % NEW_SUBJ, "base_subject: %s" % SUBJ,
                     "base_pass: %s" % self.base, "base_hash: %s" % self.old_hash,
                     "lem-strip-bound/%s/A.md" % self.base, "uses compactness in step 2"):
            self.assertIn(want, out)

    def test_a_new_text_the_registry_does_not_hash_alike_is_refused(self):
        # T-0464: a hand-copied new statement (here not the record's statement text)
        # would pin the reword verdict on a hash claims_set_status then rejects
        self.record()
        code, name, err = self.run_cli("new-pass", NEW_SUBJ, "--reword-of", self.base,
                                       "--base-subject", SUBJ)
        self.assertEqual(code, 0, err)
        code, out, err = self.run_cli("reword-brief", NEW_SUBJ, name, "--old-text", OLD,
                                      "--new-text", NEW)
        self.assertEqual(code, 1, out)
        self.assertIn("hash --claim %s" % NEW_SUBJ, err)

    def test_refused_unless_the_record_supersedes_the_base_subject(self):
        # no record at all: supersedes cannot be read
        code, out, err = self.run_cli("new-pass", NEW_SUBJ, "--reword-of", self.base,
                                      "--base-subject", SUBJ)
        self.assertEqual(code, 1, out)
        self.assertIn("supersedes", err)
        self.record(sup="")
        code, out, err = self.run_cli("new-pass", NEW_SUBJ, "--reword-of", self.base,
                                      "--base-subject", SUBJ)
        self.assertEqual(code, 1, out)
        self.assertIn("supersedes", err)
        self.record(sup="supersedes:\n  - paper:lem:other\n")
        code, out, err = self.run_cli("new-pass", NEW_SUBJ, "--reword-of", self.base,
                                      "--base-subject", SUBJ)
        self.assertEqual(code, 1, out)
        self.assertIn("supersedes", err)

    def test_refused_without_base_subject_or_with_a_bare_one(self):
        self.record()
        # the base pass is not under the new id: without --base-subject it is missing
        code, out, err = self.run_cli("new-pass", NEW_SUBJ, "--reword-of", self.base)
        self.assertEqual(code, 1, out)
        self.assertIn("base pass", err)
        code, out, err = self.run_cli("new-pass", NEW_SUBJ, "--reword-of", self.base,
                                      "--base-subject", "lem-strip-bound")
        self.assertEqual(code, 1, out)
        self.assertIn("namespaced", err)

    def test_base_subject_needs_reword_of(self):
        code, out, err = self.run_cli("new-pass", NEW_SUBJ, "--base-subject", SUBJ)
        self.assertEqual(code, 1, out)
        self.assertIn("--reword-of", err)

    def test_an_unconfirmed_base_under_the_old_id_is_refused(self):
        # the CONFIRMED x2 rule still applies to the pass filed under base_subject
        self.record()
        self.write_run("B", "GAP")
        code, out, err = self.run_cli("new-pass", NEW_SUBJ, "--reword-of", self.base,
                                      "--base-subject", SUBJ)
        self.assertEqual(code, 1, out)
        self.assertIn("not CONFIRMED x2", err)


class CheckBaseSubjectTests(unittest.TestCase):
    """T-0476 (test-engineer review): which ``supersedes`` entries admit a base_subject.
    ``supersedes_of`` replaces the registry lookup."""

    def check(self, sup, base="paper:lem:x", subject="paper:cor:x"):
        import reviews
        reviews.check_base_subject(subject, base, lambda s: sup)

    def refused(self, sup, **kw):
        import reviews
        with self.assertRaises(reviews.Refused):
            self.check(sup, **kw)

    def test_accepted_forms(self):
        self.check(["paper:lem:x"])
        self.check(["paper:lem:y", "paper:lem:x"])
        self.check(["lem:x"])                      # bare: the record's own namespace
        self.check(["s1:CEX-3"], base="s1:CEX-3")  # another namespace, written in full

    def test_refused_forms(self):
        self.refused([])
        self.refused(["paper:lem:y"])
        self.refused(["lab:lem:x"])                # same local id, another namespace
        self.refused(["paper:lem:mid"])            # mid supersedes nothing here
        self.refused(["lem:x"], subject="lab:cor:x")   # bare means lab:lem:x
        self.refused(None)                         # record unreadable
        self.refused(["paper:lem:x"], base="lem:x")    # bare base_subject

    def test_a_base_subject_equal_to_the_subject_needs_no_supersedes(self):
        self.check([], base="paper:cor:x")

    def test_a_chain_of_renames_is_followed(self):
        """#127: cor:x supersedes lem:mid, which supersedes lem:x (bare, in its own
        namespace): a base pass of lem:x counts for cor:x; an unreadable or unrelated
        middle record does not reach it."""
        import reviews
        recs = {"paper:cor:x": ["paper:lem:mid"], "paper:lem:mid": ["lem:x"]}
        reviews.check_base_subject("paper:cor:x", "paper:lem:x", recs.get)
        recs3 = {"paper:cor:x": ["paper:lem:m2"], "paper:lem:m2": ["paper:lem:m1"],
                 "paper:lem:m1": ["paper:lem:x"]}
        reviews.check_base_subject("paper:cor:x", "paper:lem:x", recs3.get)
        for broken in ({"paper:cor:x": ["paper:lem:mid"]},
                       {"paper:cor:x": ["paper:lem:mid"], "paper:lem:mid": ["paper:lem:y"]},
                       {"paper:cor:x": ["paper:lem:mid"], "paper:lem:mid": ["paper:cor:x"]}):
            with self.assertRaises(reviews.Refused):
                reviews.check_base_subject("paper:cor:x", "paper:lem:x", broken.get)


S1_GEO = """---
id: GEO-1
kind: claim
form: claim
title: saturation
status: open
lifecycle: active
summary: the saturation lemma
evidence: []
history:
  - 2026-11-07 | open | created
---
## Statement

Let $Q$ be a group and $G \\le Q \\times Q$ a subgroup with both
projections onto $Q$. Then every element of $Q$ is $g h^{-1}$.

## Proof

See `proofs/GEO-1/attempt-1.md`.
"""

#: the '## Statement' section's body without its heading: what the verify chair hashed
#: by hand for s1:GEO-70/71/72 (T-1179), which the registry engine never hashes
S1_GEO_BODY_ONLY = ("Let $Q$ be a group and $G \\le Q \\times Q$ a subgroup with both\n"
                    "projections onto $Q$. Then every element of $Q$ is $g h^{-1}$.\n")


class HashFromRegistryTests(unittest.TestCase):
    """T-1179: ``reviews.py hash --claim <ns:id>`` hashes the registry engine's own
    statement text (``py -m registry statement``), so the verify pass's statement_hash
    and the hash ``claims_set_status`` checks the grounds against are one computation.
    The s1 case: the engine's text is the '## Statement' section, heading included."""

    def setUp(self):
        self.sb = fixtures.Sandbox()
        self.addCleanup(self.sb.close)
        ws = json.loads(self.sb.read("workspace.json"))
        ws["instances"]["researcher@main"] = {
            "role": "researcher", "home": self.sb.path("nbhome").replace("\\", "/"),
            "domains": ["translation-surfaces"], "ns": "s1"}
        self.sb.write("workspace.json", json.dumps(ws))
        self.sb.write("nbhome/.claude/academy.json",
                      json.dumps({"ns": "s1", "registry": {"profile": "notebook",
                                                           "root": "objects"}}))
        self.sb.write("nbhome/objects/claim/GEO-1.md", S1_GEO)
        # a second notebook as FlatStructuresResearch is configured (its academy.json:
        # registry profile "s1", root "objects"; namespace flat, kebab-case ids): the
        # T-0464 case, flat:cornered-torus-arithmetic. On the real home `reviews.py hash
        # --claim flat:cornered-torus-arithmetic` gave b64557717a0e40a6 (2026-11-16), the
        # ticket's heading-included hash
        ws["instances"]["researcher@flat"] = {
            "role": "researcher", "home": self.sb.path("flathome").replace("\\", "/"),
            "domains": ["translation-surfaces"], "ns": "flat"}
        self.sb.write("workspace.json", json.dumps(ws))
        self.sb.write("flathome/.claude/academy.json",
                      json.dumps({"ns": "flat", "registry": {"profile": "s1",
                                                             "root": "objects"}}))
        self.sb.write("flathome/objects/claim/cornered-torus-arithmetic.md",
                      S1_GEO.replace("id: GEO-1", "id: cornered-torus-arithmetic"))

    def run_cli(self, *args):
        # `hash` reads the registry through the workspace, not the expert home
        return fixtures.run_script("reviews.py", args=list(args))

    def test_hash_claim_is_the_engine_hash_on_an_s1_record(self):
        import decision_table as dt
        code, out, err = self.run_cli("hash", "--claim", "s1:GEO-1")
        self.assertEqual(code, 0, err)
        # the engine's own computation, independently: the s1 store's statement_hash
        engine = os.path.join(os.path.dirname(fixtures.PLUGIN), "academy")
        if engine not in sys.path:
            sys.path.insert(0, engine)
        from registry.core import federation
        federation.CACHE.clear()
        st = federation.store("s1", self.sb.path("nbhome"))
        self.assertEqual(str(out), st.statement_hash("GEO-1"))
        # the rule: the section with its heading, up to the next section
        self.assertTrue(st.statement_text("GEO-1").lstrip().startswith("## Statement"))
        self.assertEqual(str(out), dt.statement_hash(
            "## Statement\n\n" + S1_GEO_BODY_ONLY))
        # the hand extraction that broke GEO-70/71/72 is a different hash
        self.assertNotEqual(str(out), dt.statement_hash(S1_GEO_BODY_ONLY))

    def test_hash_claim_on_a_flat_notebook_object(self):
        import decision_table as dt
        code, out, err = self.run_cli("hash", "--claim", "flat:cornered-torus-arithmetic")
        self.assertEqual(code, 0, err)
        self.assertEqual(str(out), dt.statement_hash("## Statement\n\n" + S1_GEO_BODY_ONLY))
        self.assertNotEqual(str(out), dt.statement_hash(S1_GEO_BODY_ONLY))
        # the engine's own CLI prints the same hash (`py -m registry statement`)
        import subprocess
        engine = os.path.join(os.path.dirname(fixtures.PLUGIN), "academy")
        res = subprocess.run([sys.executable, "-m", "registry", "--repo",
                              self.sb.path("flathome"), "statement",
                              "flat:cornered-torus-arithmetic"],
                             cwd=engine, capture_output=True, text=True, timeout=60,
                             env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("hash: %s" % out, res.stdout)

    def test_hash_claim_refuses_a_record_the_engine_cannot_read(self):
        code, out, err = self.run_cli("hash", "--claim", "s1:GEO-99")
        self.assertEqual(code, 1, out)
        self.assertIn("s1:GEO-99", err)
        code, out, err = self.run_cli("hash", "--claim", "GEO-1")
        self.assertEqual(code, 1, out)
        self.assertIn("ns:id", err)

    def test_resolve_gives_the_registry_id_of_an_alias(self):
        """#166: a claim passed by an old label is resolved once, and the commands that open or
        hash a pass name the id instead of working under the alias."""
        self.sb.write("nbhome/objects/claim/GEO-1.md", S1_GEO.replace(
            "status: open\n", "status: open\naliases: [N22]\n", 1))
        ws = json.loads(self.sb.read("workspace.json"))
        ws["instances"]["author@p"] = {"role": "author", "home": self.sb.path("paperhome").replace("\\", "/"),
                                       "domains": ["translation-surfaces"], "ns": "paper"}
        self.sb.write("workspace.json", json.dumps(ws))
        self.sb.write("paperhome/.claude/academy.json",
                      json.dumps({"ns": "paper", "registry": {"profile": "paper", "root": "claims"}}))
        rec = ("---\nid: paper:%s\nkind: claim\ntitle: \"T\"\nstatus: sketch\nlifecycle: active\n"
               "domain: translation-surfaces\nevidence: []\nhistory:\n  - 2026-10-10 | sketch | created\n---\n")
        for i in ("prop:x", "lem:y", "lem:z"):
            self.sb.write("paperhome/claims/paper/%s.md" % i.replace(":", "__"), rec % i)
        self.sb.write("paperhome/sections/a.tex",
                      "\\begin{cor}[X] \\label{cor:x} \\label{prop:x}\nX holds: \\begin{equation}\\label{eq:q} 1 "
                      "\\end{equation}\n\\end{cor}\n\\begin{lem}\\label{lem:y}\\label{lem:z}\\label{lem:w} Y. \\end{lem}\n"
                      "\\begin{lem}\\label{lem:alone} Z. \\end{lem}\n")
        for given, want in (("s1:GEO-1", "s1:GEO-1"), ("s1:N22", "s1:GEO-1"), ("paper:prop:x", "paper:prop:x"),
                            ("paper:cor:x", "paper:prop:x"), ("paper:lem:y", "paper:lem:y")):
            code, out, err = self.run_cli("resolve", given)
            self.assertEqual((code, str(out).strip()), (0, want), err)
        for given, word in (("s1:GEO-99", "no record"), ("paper:lem:w", "paper:lem:y, paper:lem:z"),
                            ("paper:lem:alone", "no record"), ("paper:eq:q", "no record"), ("GEO-1", "ns:id")):
            code, out, err = self.run_cli("resolve", given)
            self.assertEqual(code, 1, given)
            self.assertIn(word, err)
        for given, want in (("s1:N22", "s1:GEO-1"), ("paper:cor:x", "paper:prop:x")):
            for args in (("hash", "--claim", given), ("new-pass", given, "--ticket", "T-0001"),
                         ("snapshot", given, "2026-10-31-T-0001"), ("steps-json", given, "2026-10-31-T-0001")):
                code, out, err = self.run_cli(*args)
                self.assertEqual(code, 1, (args, out))
                self.assertIn("is another name of %s" % want, err)
        code, out, err = self.run_cli("new-pass", "paper:prop:x", "--ticket", "T-0001", "--home", self.sb.lib)
        self.assertEqual(code, 0, err)

    def test_a_label_outside_every_statement_is_no_other_name(self):
        """Review of #166: ``_same_environment`` takes the last ``\\begin`` before the label,
        closed or not, and reads on to the next ``\\end`` of that name, so a section label
        between two lemmas resolves to the later one, and ``hash`` then tells the caller to
        use it. On the paper: ``paper:sec:basics-local`` -> ``paper:lem:chart-disc-separation``,
        and four more section labels."""
        ws = json.loads(self.sb.read("workspace.json"))
        ws["instances"]["author@p"] = {"role": "author", "home": self.sb.path("paperhome").replace("\\", "/"),
                                       "domains": ["translation-surfaces"], "ns": "paper"}
        self.sb.write("workspace.json", json.dumps(ws))
        self.sb.write("paperhome/.claude/academy.json",
                      json.dumps({"ns": "paper", "registry": {"profile": "paper", "root": "claims"}}))
        self.sb.write("paperhome/claims/paper/lem__b.md",
                      "---\nid: paper:lem:b\nkind: claim\ntitle: \"T\"\nstatus: sketch\nlifecycle: active\n"
                      "domain: translation-surfaces\nevidence: []\nhistory:\n  - 2026-10-10 | sketch | created\n---\n")
        self.sb.write("paperhome/sections/a.tex",
                      "\\begin{lem}\\label{lem:a} A. \\end{lem}\n\\section{S}\\label{sec:s}\n"
                      "\\begin{lem}\\label{lem:b} B. \\end{lem}\n")
        code, out, err = self.run_cli("resolve", "paper:sec:s")
        self.assertEqual(code, 1, out)
        self.assertNotIn("is another name of", self.run_cli("hash", "--claim", "paper:sec:s")[2])

    def test_only_a_label_directly_in_a_closed_statement_is_another_name(self):
        ws = json.loads(self.sb.read("workspace.json"))
        ws["instances"]["author@p"] = {"role": "author", "home": self.sb.path("paperhome").replace("\\", "/"),
                                       "domains": ["translation-surfaces"], "ns": "paper"}
        self.sb.write("workspace.json", json.dumps(ws))
        self.sb.write("paperhome/.claude/academy.json",
                      json.dumps({"ns": "paper", "registry": {"profile": "paper", "root": "claims"}}))
        for i in ("lem:b", "sec:rec"):
            self.sb.write("paperhome/claims/paper/%s.md" % i.replace(":", "__"),
                          "---\nid: paper:%s\nkind: claim\ntitle: \"T\"\nstatus: sketch\nlifecycle: active\n"
                          "domain: translation-surfaces\nevidence: []\nhistory:\n  - 2026-10-10 | sketch | created\n---\n" % i)
        self.sb.write("paperhome/sections/a.tex",
                      "\\begin{sketch}\\label{w:out}\n\\begin{lem}\\begin{enumerate}\\item\\label{it:one} x\\end{enumerate}\n"
                      "\\begin{equation}\\label{eq:b} 1\\end{equation} B. % \\label{lem:gone}\n"
                      "\\[ 2 \\label{eq:c} \\]\n"
                      "\\label{lem:b}\\label{lem:late}\\label{it:bare}\\end{lem}\n\\label{w:after}\\end{sketch}\n"
                      "\\begin{proof}\\label{pf:b} P.\\end{proof}\n\\begin{figure}\\label{sec:rec}\\label{fig:x}\\end{figure}\n"
                      "%\\begin{lem}\n\\section{S}\\label{sec:s}\n\\begin{lem}\\label{lem:open} never closed, \\label{lem:o2}\n")
        self.assertEqual(self.run_cli("resolve", "paper:lem:late")[1], "paper:lem:b")
        for name in ("w:out", "it:one", "eq:b", "eq:c", "lem:gone", "it:bare", "w:after", "pf:b", "fig:x", "sec:s", "lem:open", "lem:o2"):
            code, out, err = self.run_cli("resolve", "paper:" + name)
            self.assertEqual(code, 1, (name, out))

    def test_an_id_with_an_ending_is_no_other_name_of_the_record(self):
        """Review F7: the notebook reads ``GEO-1b`` as GEO-1, whose statement is another one."""
        self.sb.write("nbhome/objects/claim/GEO-1.md", S1_GEO.replace(
            "status: open\n", "status: open\naliases: [N22, N8p]\n", 1))
        for given in ("s1:GEO-1b", "s1:GEO-1\u2032", "s1:GEO-1'", "s1:N22b"):
            for args in (("resolve", given), ("hash", "--claim", given), ("snapshot", given, "2026-10-31-T-0001"),
                         ("steps-json", given, "2026-10-31-T-0001"), ("new-pass", given, "--ticket", "T-0001", "--home", self.sb.lib)):
                code, out, err = self.run_cli(*args)
                self.assertEqual((code, out), (1, None), args)
                self.assertIn("no record", err)
                self.assertNotIn("another name", err)
        self.assertEqual(self.run_cli("resolve", "s1:N8p")[1], "s1:GEO-1")       # a label that ends so

    def test_hash_claim_and_file_are_exclusive(self):
        code, out, err = self.run_cli("hash", "--claim", "s1:GEO-1", "--text", "x")
        self.assertNotEqual(code, 0, out)

    def test_hash_item_of_a_structured_record(self):
        """#127: ``hash --claim ID --item KEY`` is the engine's item hash."""
        self.sb.write("nbhome/objects/claim/GEO-2.md", S1_GEO.replace(
            "id: GEO-1", "id: GEO-2").replace(
            "status: open\n", "status: open\nhypotheses:\n  H1: Q a group\n"
                              "items:\n  C1: [open]\n").replace(
            "Let $Q$ be a group", "**H1.** $Q$ is a group.\n\n**C1.** Let $Q$ be a group"))
        code, out, err = self.run_cli("hash", "--claim", "s1:GEO-2", "--item", "C1")
        self.assertEqual(code, 0, err)
        engine = os.path.join(os.path.dirname(fixtures.PLUGIN), "academy")
        if engine not in sys.path:
            sys.path.insert(0, engine)
        from registry.core import federation
        federation.CACHE.clear()
        st = federation.store("s1", self.sb.path("nbhome"))
        self.assertEqual(str(out), st.item_hash("GEO-2", "C1"))
        self.assertNotEqual(str(out), st.statement_hash("GEO-2"))
        code, out, err = self.run_cli("hash", "--claim", "s1:GEO-2", "--item", "C9")
        self.assertEqual(code, 1, out)
        self.assertIn("no item C9", err)

    def test_registry_statement_gives_the_text_and_its_hash(self):
        import decision_table as dt
        import reviews
        text, h = reviews.registry_statement("s1:GEO-1")
        self.assertTrue(text.lstrip().startswith("## Statement"), text)
        self.assertNotIn("## Proof", text)
        self.assertEqual(h, dt.statement_hash(text))
        self.assertEqual(reviews.registry_statement("s1:GEO-99"), (None, None))


class RewordStatusTests(unittest.TestCase):
    """T-0347 review, finding 7: expert_status lists an undecided reword pass."""

    def test_an_undecided_reword_pass_is_listed(self):
        import expert_status
        sb = fixtures.Sandbox()
        self.addCleanup(sb.close)
        d = os.path.join(sb.lib, "reviews", "paper", "lem-x", "2026-10-12-T-0347-reword")
        os.makedirs(d)
        with open(os.path.join(d, "R.md"), "w", encoding="utf-8") as fh:
            fh.write("---\nrun: R\nmode: reword\nverdict: CONFIRMED\n---\n")
        st = expert_status.review_state(sb.lib)
        self.assertEqual((st["passes"], st["undecided"]),
                         (1, ["paper/lem-x/2026-10-12-T-0347-reword"]))
        with open(os.path.join(d, "decision.md"), "w", encoding="utf-8") as fh:
            fh.write("decided\n")
        self.assertEqual(expert_status.review_state(sb.lib)["undecided"], [])



class AmendBriefTests(unittest.TestCase):
    """2026-11-20: run B of a pass whose run A is CONFIRMED with add_dependency reviews the
    amended proof, informed of the suggestion only (never of A's report)."""

    PASS = "2026-11-20-T-0900"

    def setUp(self):
        import decision_table as dt
        self.dt = dt
        self.sb = fixtures.Sandbox()
        self.addCleanup(self.sb.close)
        self.h = dt.statement_hash(OLD)
        self.pdir = os.path.join(self.sb.lib, "reviews", "paper", "lem-strip-bound", self.PASS)
        os.makedirs(self.pdir)
        self.write_a("CONFIRMED", "[paper:lem:lift, 'bib:LMW16#Thm11']")

    def write_a(self, verdict, add):
        with open(os.path.join(self.pdir, "A.md"), "w", encoding="utf-8") as fh:
            fh.write("---\nsubject: %s\npass: %s\nrun: A\nrun_id: rv-A\nverdict: %s\n"
                     "modulo: []\nadd_dependency: %s\nmodel: claude-opus-5-5\n"
                     "statement_hash: %s\n---\n\nRun A report: SECRET-FINDING in step 2.\n"
                     % (SUBJ, self.PASS, verdict, add, self.h))

    def brief(self, **kw):
        import reviews
        kw.setdefault("current", lambda s: (OLD, self.h))
        return reviews.amend_brief(self.sb.lib, SUBJ, self.PASS, **kw)

    def test_the_bundle_gives_the_suggestion_and_the_amended_attempt_only(self):
        att = self.sb.write("scratch/attempt-3.md", "Proof. By lem:lift and [LMW16, Thm 11] ...")
        b = self.brief(attempt=att, ticket="T-0900")
        for want in ("run: B", "mode: amend", "pass: %s" % self.PASS,
                     "base_pass: %s" % self.PASS, "base_hash: %s" % self.h,
                     "statement_hash: %s" % self.h,
                     "amended_with: paper:lem:lift, bib:LMW16#Thm11", "ticket: T-0900",
                     "By lem:lift and [LMW16, Thm 11]"):
            self.assertIn(want, b)
        self.assertNotIn("SECRET-FINDING", b)       # never A's report
        self.assertNotIn("CONFIRMED", b)            # nor A's verdict

    def test_the_cli_writes_the_bundle(self):
        out_path = self.sb.path("scratch/amend.md")
        code, out, err = fixtures.run_script(
            "reviews.py", args=["amend-brief", SUBJ, self.PASS, "--attempt",
                                "proofs/lem-strip-bound/attempt-3.md", "--out", out_path,
                                "--home", self.sb.lib])
        # the sandbox registry has no such record: the statement is not re-checked, and
        # an attempt that is no file is given as the pointer it is
        self.assertEqual(code, 0, err)
        with open(out_path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("mode: amend", text)
        self.assertIn("proofs/lem-strip-bound/attempt-3.md", text)

    def test_the_cli_writes_the_bundle_to_a_per_pass_path(self):
        # #146: --out-dir names a file of this claim and pass, never a shared bundle.md
        import reviews
        scratch = self.sb.path("scratch")
        code, out, err = fixtures.run_script(
            "reviews.py", args=["amend-brief", SUBJ, self.PASS, "--attempt",
                                "proofs/lem-strip-bound/attempt-3.md", "--out-dir", scratch,
                                "--home", self.sb.lib])
        self.assertEqual(code, 0, err)
        path = out.strip() if isinstance(out, str) else out
        self.assertEqual(os.path.abspath(path),
                         os.path.abspath(reviews.bundle_path(scratch, SUBJ, self.PASS, "amend")))
        with open(path, encoding="utf-8") as fh:
            self.assertIn("mode: amend", fh.read())

    def test_refused_without_a_suggestion_or_on_a_moved_statement(self):
        import reviews
        with self.assertRaises(reviews.Refused):
            self.brief(current=lambda s: (NEW, self.dt.statement_hash(NEW)))
        self.write_a("CONFIRMED", "none")
        with self.assertRaises(reviews.Refused):
            self.brief()
        self.write_a("GAP", "[paper:lem:lift]")
        with self.assertRaises(reviews.Refused):
            self.brief()

    def test_refused_once_b_has_landed(self):
        import reviews
        with open(os.path.join(self.pdir, "B.md"), "w", encoding="utf-8") as fh:
            fh.write("---\nrun: B\n---\n")
        with self.assertRaises(reviews.Refused):
            self.brief()


STEPPED = """---
object: nb:LEM-20
attempt: 2
by: prover
date: 2026-12-02
outcome: complete
form: steps
dependencies: [nb:LEM-7, nb:LEM-8]
---

## Statement as attempted

**H1.** $u$ is a function on $M$.
**C1.** $u$ is bounded.
**C2.** $u$ is constant.

## Proof

**<1>1.** PROVE C1.  BY H1, nb:LEM-7.
**<1>2.** PROVE C2.  BY C1, nb:LEM-8.
  **<2>1.** u is harmonic.  BY H1.
  **<2>2.** QED.  BY <2>1, <1>1.

## Gaps

None.
"""


class ItemHashesOfAPass(unittest.TestCase):
    """#200: the item hashes a pass reviews are recorded with it, from the registry."""

    NOTE = ("**H1.** S is compact.\n\n**Notation.** Q is the double of S.\n\n"
            "**C1.** Q is closed.\n**C2.** %s\n")

    def setUp(self):
        self.sb = fixtures.Sandbox()
        self.addCleanup(self.sb.close)

    def read(self, second="Q is even."):
        """The structure as the registry engine reads this note."""
        import reviews
        sys.path.insert(0, os.path.join(fixtures.REPO, "academy"))
        from registry.core import structure
        text = self.NOTE % second
        hyps, items = structure.nb_parts(text)
        return reviews, {"statement_hash": structure.statement_hash_of(text),
                         "shared": structure.shared_hash(text, items),
                         "items": structure.item_hashes(hyps, items)}

    def test_written_until_a_run_lands(self):
        reviews, one = self.read()
        name = reviews.open_pass(self.sb.lib, "nb:LEM-20", "T-0009")
        path = reviews.pass_items(self.sb.lib, "nb:LEM-20", name, read=lambda _s: one)
        self.assertTrue(path.endswith("items.json"))
        _r, two = self.read("Q is odd.")
        self.assertNotEqual(one["statement_hash"], two["statement_hash"])
        self.assertEqual(one["items"]["C1"], two["items"]["C1"])      # the sibling, untouched
        self.assertNotEqual(one["items"]["C2"], two["items"]["C2"])
        self.assertEqual(one["shared"], two["shared"])
        reviews.pass_items(self.sb.lib, "nb:LEM-20", name, read=lambda _s: two)
        with open(path, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["items"], two["items"])
        with open(os.path.join(os.path.dirname(path), "A.md"), "w") as fh:
            fh.write("---\nrun: A\n---\n")
        self.assertEqual(reviews.pass_items(self.sb.lib, "nb:LEM-20", name, read=lambda _s: one), "")
        with open(path, encoding="utf-8") as fh:
            got = json.load(fh)
        self.assertEqual((got["items"], got["pass"], got["statement_hash"]),
                         (two["items"], name, two["statement_hash"]))
        # the pass is still the subject's one open pass
        self.assertEqual(reviews.open_passes(self.sb.lib, "nb:LEM-20"), [name])

    def test_a_shared_paragraph_is_in_no_item_hash(self):
        """``**Notation.**``: no item hash moves with it, the shared hash does."""
        sys.path.insert(0, os.path.join(fixtures.REPO, "academy"))
        from registry.core import structure
        t = "**H1.** S.\n\n**Notation.** Q is %s.\n\n**C1.** Q is closed."
        a, b = t % "the double of S", t % "the unfolding of S"
        pa, pb = structure.nb_parts(a), structure.nb_parts(b)
        self.assertEqual(structure.item_hashes(*pa), structure.item_hashes(*pb))
        self.assertNotEqual(structure.shared_hash(a, pa[1]), structure.shared_hash(b, pb[1]))
        self.assertIsNone(structure.shared_hash("x y x", {"C1": "x"}))

    def test_nothing_for_a_record_without_items(self):
        import reviews
        name = reviews.open_pass(self.sb.lib, "nb:LEM-20", "T-0009")
        for got in (None, {"items": {}}):
            self.assertEqual(reviews.pass_items(self.sb.lib, "nb:LEM-20", name,
                                                read=lambda _s, g=got: g), "")
        self.assertFalse(os.path.isdir(reviews.pass_dir(self.sb.lib, "nb:LEM-20", name)))


class StepsJsonTests(unittest.TestCase):
    """#127 phase 3c: ``reviews.py steps-json`` writes the attempt's step tree into the pass
    folder at the pass's start (through ``registry.py steps --json``), once."""

    def setUp(self):
        self.sb = fixtures.Sandbox()
        self.addCleanup(self.sb.close)

    def run_cli(self, *args):
        return fixtures.run_script("reviews.py", args=list(args) + ["--home", self.sb.lib])

    def test_a_stepped_attempt_is_written_once(self):
        att = self.sb.write("nb/proofs/LEM-20/attempt-2.md", STEPPED)
        code, out, err = self.run_cli("steps-json", "nb:LEM-20", "2026-12-02-T-0009",
                                      "--attempt", att)
        self.assertEqual(code, 0, err)
        self.assertTrue(out["written"].endswith("/nb/LEM-20/2026-12-02-T-0009/steps.json"),
                        out)
        self.assertFalse(out["kept"])
        self.assertEqual(out["level1"], ["<1>1", "<1>2"])
        self.assertEqual(out["violations"], 0)
        self.assertIn("<1>1 PROVE C1.  BY H1, nb:LEM-7", out["skeleton"])
        self.assertIn("\n  <1>2.<2>1 u is harmonic.  BY H1", out["skeleton"])
        self.assertIn("items: C1 <- <1>1; C2 <- <1>2", out["skeleton"])
        with open(out["written"], encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["subject"], "nb:LEM-20")
        self.assertEqual([x["name"] for x in data["steps"]],
                         ["<1>1", "<1>2", "<1>2.<2>1", "<1>2.<2>2"])
        self.assertTrue(all(x["hash"] for x in data["steps"]))
        self.assertEqual(data["items"]["C2"]["closure"],
                         ["<1>1", "<1>2", "<1>2.<2>1", "<1>2.<2>2"])
        # a rerun (a resumed pass) keeps the file: it records what run A reviewed
        with open(att, "w", encoding="utf-8") as fh:
            fh.write(STEPPED.replace("u is harmonic", "u is subharmonic"))
        code, again, err = self.run_cli("steps-json", "nb:LEM-20", "2026-12-02-T-0009",
                                        "--attempt", att)
        self.assertTrue(again["kept"])
        self.assertEqual(again["skeleton"], out["skeleton"])

    def test_a_prose_attempt_writes_nothing(self):
        prose = STEPPED.replace("form: steps\n", "").split("## Proof")[0] + \
            "## Proof\n\nBy nb:LEM-7 and nb:LEM-8.\n\n## Gaps\n\nNone.\n"
        att = self.sb.write("nb/proofs/LEM-20/attempt-1.md", prose)
        code, out, err = self.run_cli("steps-json", "nb:LEM-20", "2026-12-02-T-0009",
                                      "--attempt", att)
        self.assertEqual(code, 0, err)
        self.assertEqual(out["written"], "")
        self.assertIn("not in the step form", out["reason"])
        d = os.path.join(self.sb.lib, "reviews", "nb", "LEM-20", "2026-12-02-T-0009")
        self.assertFalse(os.path.exists(os.path.join(d, "steps.json")))

    def test_no_attempt_file_writes_nothing(self):
        code, out, err = self.run_cli("steps-json", "paper:lem:x", "2026-12-02-T-0009")
        self.assertEqual(code, 0, err)
        self.assertEqual(out["written"], "")
        self.assertIn("no step tree for paper:lem:x", out["reason"])

    def test_the_decision_table_reads_it_beside_the_runs(self):
        import decision_table as dt
        att = self.sb.write("nb/proofs/LEM-20/attempt-2.md", STEPPED)
        _c, out, _e = self.run_cli("steps-json", "nb:LEM-20", "2026-12-02-T-0009",
                                   "--attempt", att)
        a = os.path.join(os.path.dirname(out["written"]), "A.md")
        with open(a, "w", encoding="utf-8") as fh:
            fh.write("VERDICT\nsubject: nb:LEM-20\npass: 2026-12-02-T-0009\nrun: A\n"
                     "verdict: CONFIRMED\nmodulo: none\nmodel: claude-fable-5-1\n"
                     "statement_hash: abc123\nblocking: none\nsteps: <1>1 CONFIRMED\n")
        st = dt.steps_beside(a)
        self.assertEqual(st["subject"], "nb:LEM-20")
        res = dt.decide(dt.read_record(a), steps=st, canon=lambda _q: None)
        self.assertTrue(any("steps-incomplete: run A gave no word for <1>2" in x
                            for x in res["anomalies"]), res["anomalies"])


TEX = """\\section{A}
\\begin{lem}[Strip] \\label{lem:x}
Every point is illuminated.
\\end{lem}
\\begin{proof}
By compactness.
\\end{proof}

\\begin{lem} \\label{lem:bare}
Every point is lit.
\\end{lem}
"""


class SnapshotTests(unittest.TestCase):
    """#176: a statement with no proof attempt file (a paper label, its proof in the tex)
    gets the statement and proof run A reviews recorded in the pass folder at the pass's
    start (``attempt.json``), so a repair is recognised as the amendment when the proof
    changed since; a pass where a run landed first records nothing (unless the human
    attests that the proof is unchanged since run A)."""

    PASS = "2026-12-24-T-0900"

    def setUp(self):
        self.sb = fixtures.Sandbox()
        self.addCleanup(self.sb.close)
        self.tex = self.sb.write("paperhome/sections/a.tex", TEX)
        self.pdir = os.path.join(self.sb.lib, "reviews", "paper", "lem-x", self.PASS)
        for slug in ("paper/lem-x", "paper/lem-bare", "paper/lem-nowhere", "nb/LEM-20"):
            self.sb.write("papers/reviews/%s/.open/%s" % (slug, self.PASS),
                          "ticket: T-0900\nopened: 2026-12-24 10:00\n")     # as new-pass notes it

    def run_cli(self, *args):
        return fixtures.run_script("reviews.py", args=list(args) + ["--home", self.sb.lib])

    def land_a(self):
        os.makedirs(self.pdir, exist_ok=True)
        with open(os.path.join(self.pdir, "A.md"), "w", encoding="utf-8") as fh:
            fh.write("---\nrun: A\nverdict: CONFIRMED\n---\n")

    def test_a_tex_statement_is_snapshot_once_and_a_changed_proof_is_seen(self):
        import decision_table as dt
        code, out, err = self.run_cli("snapshot", "paper:lem:x", self.PASS)
        self.assertEqual(code, 0, err)
        self.assertTrue(out["tex"], out)
        self.assertTrue(out["written"].endswith("/paper/lem-x/%s/attempt.json" % self.PASS), out)
        self.assertFalse(out["kept"])
        self.assertTrue(out["has_proof"])
        self.assertEqual(out["reviewed_hash"], dt.statement_hash(
            "\\begin{proof}\nBy compactness.\n\\end{proof}"))
        self.assertEqual((out["current"], out["current_hash"]),
                         (out["reviewed"], out["reviewed_hash"]))
        self.assertFalse(out["changed"])
        self.assertIn("sections/a.tex", out["reviewed"])
        self.assertIn(out["reviewed_hash"], out["reviewed"])
        self.assertNotIn("By compactness", json.dumps(out))     # the texts stay in the file
        with open(out["written"], encoding="utf-8") as fh:
            snap = json.load(fh)
        self.assertEqual(snap["subject"], "paper:lem:x")
        self.assertIn("Every point is illuminated.", snap["statement"])
        self.assertIn("By compactness.", snap["proof"])
        self.assertEqual(snap["proof_hash"], out["reviewed_hash"])
        # run A lands; the repair amends the proof: a rerun keeps the snapshot, says it changed
        self.land_a()
        with open(self.tex, "w", encoding="utf-8") as fh:
            fh.write(TEX.replace("By compactness.", "By compactness and \\cref{lem:lift}."))
        code, again, err = self.run_cli("snapshot", "paper:lem:x", self.PASS)
        self.assertEqual(code, 0, err)
        self.assertTrue(again["kept"])
        self.assertEqual(again["reviewed_hash"], out["reviewed_hash"])
        self.assertNotEqual(again["current_hash"], out["reviewed_hash"])
        self.assertTrue(again["changed"])
        with open(out["written"], encoding="utf-8") as fh:
            self.assertIn("By compactness.", json.load(fh)["proof"])    # never rewritten

    def test_before_any_run_lands_a_rerun_refreshes_the_snapshot(self):
        """Review 4: run A lost, the tex edited, the pass rerun: A will review the new text."""
        _c, out, _e = self.run_cli("snapshot", "paper:lem:x", self.PASS)
        with open(self.tex, "w", encoding="utf-8") as fh:
            fh.write(TEX.replace("By compactness.", "By compactness and more."))
        code, again, err = self.run_cli("snapshot", "paper:lem:x", self.PASS)
        self.assertEqual(code, 0, err)
        self.assertFalse(again["kept"])
        self.assertEqual(again["written"], out["written"])
        self.assertNotEqual(again["reviewed_hash"], out["reviewed_hash"])
        self.assertEqual(again["reviewed_hash"], again["current_hash"])
        self.assertFalse(again["changed"])
        with open(again["written"], encoding="utf-8") as fh:
            self.assertIn("and more.", json.load(fh)["proof"])

    def test_changed_is_read_from_the_stored_proof_text(self):
        """Review 7: the stored text is re-hashed, not its stored hash trusted."""
        _c, out, _e = self.run_cli("snapshot", "paper:lem:x", self.PASS)
        self.land_a()
        with open(out["written"], encoding="utf-8") as fh:
            snap = json.load(fh)
        snap["proof"] = snap["proof"].replace("compactness", "something else")
        with open(out["written"], "w", encoding="utf-8") as fh:
            json.dump(snap, fh)
        _c, again, _e = self.run_cli("snapshot", "paper:lem:x", self.PASS)
        self.assertTrue(again["kept"])
        self.assertTrue(again["changed"])
        self.assertNotEqual(again["reviewed_hash"], again["current_hash"])

    def test_only_an_open_pass_takes_a_snapshot(self):
        """Review 5: a mistyped pass, or a concluded one, is refused (no phantom pass)."""
        code, out, err = self.run_cli("snapshot", "paper:lem:x", "2026-12-24-T-0901")
        self.assertEqual(code, 1, out)
        self.assertIn("no open pass", err)
        self.assertFalse(os.path.exists(os.path.join(self.sb.lib, "reviews", "paper", "lem-x",
                                                     "2026-12-24-T-0901")))
        self.land_a()
        with open(os.path.join(self.pdir, "decision.md"), "w", encoding="utf-8") as fh:
            fh.write("---\n---\n")
        code, out, err = self.run_cli("snapshot", "paper:lem:x", self.PASS, "--attest", "Ada: yes")
        self.assertEqual(code, 1, out)
        self.assertIn("no open pass", err)
        self.assertFalse(os.path.exists(os.path.join(self.pdir, "attempt.json")))

    def test_a_blank_attestation_is_none(self):
        self.land_a()
        code, out, err = self.run_cli("snapshot", "paper:lem:x", self.PASS, "--attest", "  ")
        self.assertEqual(code, 0, err)
        self.assertEqual((out["written"], out["attested"]), ("", ""))

    def test_a_pass_where_a_run_landed_first_records_nothing_unless_attested(self):
        self.land_a()
        code, out, err = self.run_cli("snapshot", "paper:lem:x", self.PASS)
        self.assertEqual(code, 0, err)
        self.assertTrue(out["tex"])
        self.assertEqual((out["written"], out["reviewed"]), ("", ""))
        self.assertIn("not on record", out["reason"])
        self.assertIn("--attest", out["reason"])
        self.assertNotIn('"', out["reason"])           # the nit: no quotes to nest in a reason
        self.assertTrue(out["current_hash"])
        self.assertTrue(out["has_proof"])        # one follows the statement now
        self.assertFalse(os.path.exists(os.path.join(self.pdir, "attempt.json")))
        code, out, err = self.run_cli("snapshot", "paper:lem:x", self.PASS, "--attest",
                                      "Ada, 2026-12-24: the proof is unchanged since run A")
        self.assertEqual(code, 0, err)
        self.assertTrue(out["written"], out)
        self.assertIn("unchanged since run A", out["attested"])
        self.assertEqual(out["reviewed_hash"], out["current_hash"])
        with open(out["written"], encoding="utf-8") as fh:
            self.assertIn("unchanged since run A", json.load(fh)["attested"])
        # an attestation never replaces a snapshot on record
        code, again, err = self.run_cli("snapshot", "paper:lem:x", self.PASS, "--attest", "x")
        self.assertTrue(again["kept"])
        self.assertIn("unchanged since run A", again["attested"])

    def test_a_statement_with_no_proof_environment_is_recorded_without_one(self):
        code, out, err = self.run_cli("snapshot", "paper:lem:bare", self.PASS)
        self.assertEqual(code, 0, err)
        self.assertTrue(out["written"], out)
        self.assertFalse(out["has_proof"])
        self.assertIn("no proof environment", out["reason"])

    def test_a_proof_given_elsewhere_is_the_one_recorded(self):
        self.sb.write("paperhome/sections/b.tex",
                      "\\begin{proof}[Proof of \\cref{lem:bare}]\nIt is lit.\n\\end{proof}\n")
        code, out, err = self.run_cli("snapshot", "paper:lem:bare", self.PASS)
        self.assertEqual(code, 0, err)
        self.assertTrue(out["has_proof"], out)
        self.assertIn("proof sections/b.tex lines 1-3", out["reviewed"])
        with open(out["written"], encoding="utf-8") as fh:
            self.assertIn("It is lit.", json.load(fh)["proof"])

    def test_a_missing_label_writes_nothing(self):
        code, out, err = self.run_cli("snapshot", "paper:lem:nowhere", self.PASS)
        self.assertEqual(code, 0, err)
        self.assertTrue(out["tex"])
        self.assertEqual(out["written"], "")
        self.assertIn("lem:nowhere", out["reason"])

    def test_a_notebook_claim_keeps_its_attempt_file(self):
        code, out, err = self.run_cli("snapshot", "nb:LEM-20", self.PASS)
        self.assertEqual(code, 0, err)
        self.assertFalse(out["tex"])
        self.assertEqual(out["written"], "")
        self.assertIn("attempt file", out["reason"])
        self.assertFalse(os.path.exists(os.path.join(self.sb.lib, "reviews", "nb", "LEM-20",
                                                     self.PASS, "attempt.json")))


if __name__ == "__main__":
    unittest.main()
