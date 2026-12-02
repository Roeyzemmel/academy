"""Any verified version is a valid base (the human's ruling of 2026-12-02).

A proved / proved-modulo statement is **not stale** when its current hash is the
statement hash of any verified version on record: any positive pass of its own (not only
the latest), a positive pass elsewhere that its record's evidence cites (a renamed
record's), or a human attestation with a hash. Same-day passes are ordered by their runs'
``run_id`` times, so the last positive pass is the one reviewed last. A hash stored before
the hash ignored notes, comments, labels and the environment's name is matched through
``model.statement_hash_forms`` and, for a paper statement, through the text that hash was
taken of, read from the paper's git history.
"""
import hashlib
import os
import re
import subprocess
import unittest

from _util import write
from test_stale import StaleHomes

from registry.core import history, model
from registry.profiles import fsl


def old_hash(text):
    norm = re.sub(r"\s+", " ", model.strip_marks(text or "")).strip()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def env_of(tex, label):
    i = tex.index("\\label{%s}" % label)
    b = tex.rfind("\\begin{", 0, i)
    e = tex.index("\\end{", i)
    return tex[b:tex.index("}", e) + 1]


class TestAnyVerified(StaleHomes):
    def test_any_positive_pass_is_a_verified_version(self):
        """lem:periodic-one-point: the latest pass by name (T-1690) is on another hash;
        an earlier-named pass of the same day (T-1488) is on the current one."""
        self.claim("prop:foo", status="proved-modulo")
        h = self.hash_of("prop:foo")
        for run, t in (("A", "173107"), ("B", "173656")):
            self.run_record("prop:foo", "2026-11-19-T-1488", run, h,
                            run_id="rv-20261119-%s-a%s" % (t, run.lower()))
        write(self.lib / "reviews" / "paper" / "prop-foo" / "2026-11-19-T-1488" /
              "decision.md", "- outcome: `confirmed`\n")
        for run, t in (("A", "115335"), ("B", "115921")):
            self.run_record("prop:foo", "2026-11-19-T-1690", run, "bbdd2b17f0b21a02",
                            run_id="rv-20261119-%s-b%s" % (t, run.lower()))
        write(self.lib / "reviews" / "paper" / "prop-foo" / "2026-11-19-T-1690" /
              "decision.md", "- outcome: `confirmed`\n")
        self.assertEqual(self.found(), [])
        # an older verified text is a valid base too
        self.reword_text("prop:foo", "Every $x$ is very fine.")
        self.assertEqual(len(self.found()), 1)
        self.tex["a.tex"] = self.tex["a.tex"].replace("very fine", "fine")
        self._write_tex()
        self.assertEqual(self.found(), [])

    def test_same_day_passes_are_ordered_by_their_runs(self):
        """cor:finite-fibre-dim: 2026-10-18-0446 ran after 2026-10-18-T-0535."""
        self.claim("prop:foo")
        for name, t, hh in (("2026-10-18-0446", "045101", "03a90eb18d4adffe"),
                            ("2026-10-18-T-0535", "043825", "3af39f0ad8cd4e58")):
            for run in "AB":
                self.run_record("prop:foo", name, run, hh,
                                run_id="rv-20261018-%s-%s" % (t, run.lower()))
            write(self.lib / "reviews" / "paper" / "prop-foo" / name / "decision.md",
                  "- outcome: `confirmed`\n")
        (it,) = self.found()
        self.assertEqual((it["pass"], it["pass_hash"], it["base_pass"]),
                         ("2026-10-18-0446", "03a90eb18d4adffe", "2026-10-18-0446"))
        self.assertEqual([v["pass"] for v in it["verified"]],
                         ["2026-10-18-0446", "2026-10-18-T-0535"])
        self.assertEqual([v["hash"] for v in it["verified"]],
                         ["03a90eb18d4adffe", "3af39f0ad8cd4e58"])

    def test_a_hash_stored_before_the_notes_were_added_still_matches(self):
        self.claim("prop:foo")
        env = env_of(self.tex["a.tex"], "prop:foo")
        self.blind_pass("prop:foo", "2026-11-01-T-0001", old_hash(env))    # legacy form
        self.assertEqual(self.found(), [])
        self.tex["a.tex"] = self.tex["a.tex"].replace(
            "\\label{prop:foo}", "\\label{prop:foo} \\Claude{a note} % a comment\n")
        self._write_tex()
        self.assertEqual(self.found(), [])
        self.reword_text("prop:foo", "Every $x$ is very fine.")
        self.assertEqual(len(self.found()), 1)

    def evidence(self, rows):
        p = self.bi / "claims" / "paper" / "prop__foo.md"
        text = p.read_text(encoding="utf-8")
        text = text.replace("evidence:\n", "evidence:\n" + "".join(
            "  - %s\n" % r for r in rows))
        p.write_text(text, encoding="utf-8")

    def test_a_positive_pass_the_evidence_cites_is_a_verified_version(self):
        self.claim("prop:foo")
        self.blind_pass("prop:foo", "2026-11-01-T-0001", "0123456789abcdef")
        h = self.hash_of("prop:foo")
        self.assertEqual(len(self.found()), 1)
        d = self.blind_pass("prop:old", "2026-11-02-T-0002", h)      # a renamed record's
        self.evidence(["verdict | file:expert@t/reviews/paper/prop-old/2026-11-02-T-0002/A.md"
                       " | CONFIRMED | rv-20261101-000001-a | the old label's pass"])
        self.assertEqual(self.found(), [])
        # a pass that is not positive (B found a gap) verifies nothing
        (d / "B.md").write_text((d / "B.md").read_text(encoding="utf-8").replace(
            "verdict: CONFIRMED", "verdict: GAP"), encoding="utf-8")
        self.assertEqual(len(self.found()), 1)

    def test_a_human_attestation_with_a_hash_is_a_verified_version(self):
        self.claim("prop:foo")
        self.blind_pass("prop:foo", "2026-11-01-T-0001", "0123456789abcdef")
        h = self.hash_of("prop:foo")
        write(self.lib / "reviews" / "paper" / "prop-foo" / "2026-11-03-attestation.md",
              "---\nid: 2026-11-03-attestation\nkind: attestation\nsubjects: [paper:prop:foo]\n"
              "statement_hash: %s\nsource: \"Ada, in session\"\n---\nAda attests.\n" % h)
        self.evidence(["verdict | file:expert@t/reviews/paper/prop-foo/2026-11-03-attestation.md"
                       " | CONFIRMED | - | Ada's attestation"])
        self.assertEqual(self.found(), [])


class TestTypeChangeOnHistory(StaleHomes):
    """lem:unfolding-blocking-lift: lem -> cor and an added label, reviewed on a hash
    taken before the change of rule. The text that hash was taken of is in git."""

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.bi)] + list(args), check=True,
                       capture_output=True)

    def test_a_type_change_and_a_label_are_no_rewording(self):
        self.claim("lem:bar")
        reviewed = env_of(self.tex["a.tex"], "lem:bar")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "reviewed")
        self.blind_pass("lem:bar", "2026-11-19-T-1484", old_hash(reviewed))
        self.assertEqual(self.found(), [])
        self.tex["a.tex"] = self.tex["a.tex"].replace(
            "\\begin{lem}\\label{lem:bar}Bar holds.\\end{lem}",
            "\\begin{cor}\\label{cor:bar} \\label{lem:bar}Bar holds.\\end{cor}")
        self._write_tex()
        self.assertEqual(self.found(), [])
        # a real rewording is still stale, with its base pass
        self.tex["a.tex"] = self.tex["a.tex"].replace("Bar holds.", "Bar always holds.")
        self._write_tex()
        (it,) = self.found()
        self.assertEqual(it["pass"], "2026-11-19-T-1484")


class TestHistory(StaleHomes):
    """Review findings F2, F7, F8 on ``core.history``."""

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.bi)] + list(args), check=True,
                       capture_output=True)

    def commit(self, msg, date=None):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        if date:
            env["GIT_COMMITTER_DATE"] = env["GIT_AUTHOR_DATE"] = date
        subprocess.run(["git", "-C", str(self.bi), "add", "-A"], check=True,
                       capture_output=True, env=env)
        subprocess.run(["git", "-C", str(self.bi), "commit", "-qm", msg], check=True,
                       capture_output=True, env=env)

    def ex(self, label, text):
        return fsl._paper_statement(None, label, [text])

    def test_git_absent_is_no_history(self):
        self.claim("lem:bar")
        reviewed = env_of(self.tex["a.tex"], "lem:bar")
        self.git("init", "-q")
        self.commit("reviewed")
        self.blind_pass("lem:bar", "2026-11-19-T-1484", old_hash(reviewed))
        self.tex["a.tex"] = self.tex["a.tex"].replace(
            "\\begin{lem}", "\\begin{cor}").replace("\\end{lem}", "\\end{cor}")
        self._write_tex()
        saved = os.environ["PATH"]
        os.environ["PATH"] = "/nonexistent"
        try:
            history.clear()
            self.assertEqual(len(self.found()), 1)          # no history: stale, no crash
            self.assertIsNone(history.presented(self.bi, "lem:bar", "2026-11-19", self.ex))
        finally:
            os.environ["PATH"] = saved
            history.clear()
        self.assertEqual(self.found(), [])                  # with git: not stale

    def test_only_this_branch_and_origin_main_are_searched(self):
        self.claim("lem:bar")
        self.git("init", "-q", "-b", "work")
        self.commit("base")
        self.git("checkout", "-qb", "side")
        self.tex["a.tex"] = self.tex["a.tex"].replace("Bar holds.", "Bar holds twice.")
        self._write_tex()
        self.commit("side")
        side_env = env_of(self.tex["a.tex"], "lem:bar")
        side = subprocess.run(["git", "-C", str(self.bi), "rev-parse", "HEAD"],
                              capture_output=True).stdout.decode().strip()
        self.git("checkout", "-q", "work")
        self.tex["a.tex"] = self.tex["a.tex"].replace("Bar holds twice.", "Bar holds.")
        self._write_tex()
        h = old_hash(side_env)
        self.assertEqual(history.recover(self.bi, {"lem:bar": {h}}, self.ex), {})
        self.git("update-ref", "refs/remotes/origin/main", side)
        history.clear()
        got = history.recover(self.bi, {"lem:bar": {h}}, self.ex)
        self.assertEqual(got["lem:bar"][h]["commit"], side)

    def test_merged_branches_are_searched_in_full(self):
        # a text reviewed on a branch merged into HEAD, the merge leaving the folder as it
        # was: git's history simplification hides that branch's commits (63 of 508 in
        # the paper); the search reads the full history
        self.claim("lem:bar")
        self.git("init", "-q", "-b", "work")
        self.commit("base")
        self.git("checkout", "-qb", "side")
        self.tex["a.tex"] = self.tex["a.tex"].replace("Bar holds.", "Bar holds twice.")
        self._write_tex()
        self.commit("reviewed")
        h = old_hash(env_of(self.tex["a.tex"], "lem:bar"))
        self.tex["a.tex"] = self.tex["a.tex"].replace("Bar holds twice.", "Bar holds.")
        self._write_tex()
        self.commit("back")
        self.git("checkout", "-q", "work")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "merge", "-q", "--no-ff",
                 "-m", "merge", "side")
        self.git("branch", "-qD", "side")
        got = history.recover(self.bi, {"lem:bar": {h}}, self.ex)
        self.assertIn(h, got.get("lem:bar", {}))

    def test_presented_uses_the_run_time_when_known(self):
        self.claim("lem:bar")
        self.git("init", "-q")
        self.commit("c1", "2026-11-05T08:00:00Z")
        self.tex["a.tex"] = self.tex["a.tex"].replace("Bar holds.", "Bar holds v2.")
        self._write_tex()
        self.commit("c2", "2026-11-05T12:00:00Z")
        self.assertIn("v2", history.presented(self.bi, "lem:bar", "2026-11-05", self.ex)["text"])
        r = history.presented(self.bi, "lem:bar", "20261105093000", self.ex)
        self.assertNotIn("v2", r["text"])
        self.assertIn("Bar holds.", r["text"])

    def test_close_closes_the_pipes(self):
        self.git("init", "-q")
        self.commit("c1")
        g = history.GitTexts(self.bi)
        tsha, _tree = g.tree(g.commits()[0][0])
        self.assertTrue(tsha)
        proc = g.proc
        g.close()
        self.assertTrue(proc.stdout.closed)
        self.assertTrue(proc.stdin.closed)


if __name__ == "__main__":
    unittest.main()
