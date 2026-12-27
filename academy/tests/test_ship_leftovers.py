"""#101, what stayed open: a home holding a dirty ledger, a generated view or an earlier
ticket's unshipped files refused every later run's checkpoint there, and nobody was told
which file held it back nor what never shipped. Temp repos only."""
import contextlib
import io
import json
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import _academy as ac  # noqa: E402
import test_ship_checkpoint as tsc  # noqa: E402
from test_ship_checkpoint import CheckpointBase, ship  # noqa: E402
from ship_fixture import run  # noqa: E402

OLD, NEW = "inbox-all-20261226T200049-4ea8", "inbox-all-20261227T011507-08de"


class LeftoverBase(CheckpointBase):
    lease = tsc.TestCheckpointLeases.lease

    def setUp(self):
        super().setUp()
        self.old, self.new = (ship.run_branch_name(r, "expert") for r in (OLD, NEW))
        self.write(self.sub, ".claude/academy.json", json.dumps(
            {"role": "researcher", "paths": {"views": ["INDEX.md", "views"]}}))
        for name in ("INDEX.md", "main.tex", ".errors/w.jsonl"):
            self.write(self.sub, name, "0\n")
        run(self.sub, "switch", "-q", "-c", self.old)
        run(self.sub, "add", "-A")
        run(self.sub, "commit", "-q", "-m", "home")

    def ship(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = ship.main(list(argv))
        return rc, out.getvalue(), err.getvalue()

    def pending(self, tid, repos, run_id=OLD, hashes=True, kept=None):
        path = os.path.join(self.root, ".academy", "manifests", tid + ".json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"ticket": tid, "run": run_id, "repos": repos, "kept": kept or {}, "hashes": {
                t: {p: ac.manifest_hash(os.path.join(self.root, t, p)) for p in ps}
                for t, ps in repos.items()} if hashes else None}, f)
        return path

    def check(self, paths, tid="T-0002", run_id=NEW):
        """The checkpoint of ``tid``, worked in run ``run_id``, whose manifest is ``paths``."""
        for p in paths:
            self.write(self.sub, p, "the ticket's\n")
        path = self.pending(tid, {"sub": paths}, run_id)
        return self.cp("--ticket", tid, "--role", "expert", "--manifest", path)

    def dirty(self):
        return sorted(l[2:].strip() for l in run(self.sub, "status", "--porcelain",
                                                 "--untracked-files=all").splitlines())


class CarriedTests(LeftoverBase):
    def test_a_dirty_ledger_or_view_does_not_refuse_the_next_run(self):
        self.write(self.sub, ".errors/w.jsonl", "0\n1\n")
        self.write(self.sub, "INDEX.md", "rebuilt\n")
        rc, out, err = self.check(["claims/c.md"])
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(ship.current(self.sub), self.new)
        self.assertEqual(self.files(self.sub), ["claims/c.md"])          # and only that
        self.assertEqual(run(self.remote, "rev-parse", "refs/heads/" + self.new),
                         run(self.sub, "rev-parse", "HEAD"))
        self.assertEqual(self.dirty(), [".errors/w.jsonl", "INDEX.md"])  # still there, uncommitted
        self.assertIn("not committed: .errors/w.jsonl, INDEX.md", out)

    def test_an_earlier_tickets_unshipped_files_do_not_block_the_next(self):
        self.write(self.sub, "reviews/A.md", "T-0001's\n")
        self.pending("T-0001", {"sub": ["reviews/A.md"]})
        rc, out, err = self.check(["claims/c.md"])
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.files(self.sub), ["claims/c.md"])
        self.assertEqual(self.dirty(), ["reviews/A.md"])
        self.assertIn("not committed: reviews/A.md", out)

    def test_an_edit_made_since_to_such_a_file_does_block(self):
        # manifests are kept for weeks: a file one names may be the human's work by now
        self.write(self.sub, "main.tex", "T-0001's\n")
        self.pending("T-0001", {"sub": ["main.tex"]})
        self.write(self.sub, "main.tex", "the human's\n")
        rc, out, err = self.check(["claims/c.md"])
        self.assertEqual(rc, 1)
        self.assertEqual(ship.current(self.sub), self.old)
        self.pending("T-0001", {"sub": ["main.tex"]}, hashes=False)     # an older manifest
        self.assertEqual(self.check(["claims/c.md"])[0], 1)
        self.assertEqual(ship.current(self.sub), self.old)

    def test_a_live_runs_unshipped_files_do(self):
        self.write(self.sub, "reviews/A.md", "a live run's\n")
        self.pending("T-0001", {"sub": ["reviews/A.md"]})
        self.lease("other", OLD)
        rc, out, err = self.check(["claims/c.md"])
        self.assertEqual(rc, 1)
        self.assertEqual(ship.current(self.sub), self.old)
        self.assertEqual(self.dirty(), ["claims/c.md", "reviews/A.md"])

    def test_a_live_claim_without_a_lease_counts_as_live(self):
        self.write(self.sub, "reviews/A.md", "a live run's\n")
        self.pending("T-0001", {"sub": ["reviews/A.md"]})
        d = os.path.join(self.root, ".academy", "run-claims")
        os.makedirs(d)
        with open(os.path.join(d, "x.json"), "w", encoding="utf-8") as f:
            json.dump({"run": OLD, "ticket": "T-0003", "started": time.time(), "repos": {}}, f)
        self.assertEqual(self.check(["claims/c.md"])[0], 1)
        self.assertEqual(ship.current(self.sub), self.old)

    def test_the_humans_edit_still_refuses_and_is_named(self):
        self.write(self.sub, "main.tex", "the human's\n")
        self.write(self.sub, ".errors/w.jsonl", "0\n1\n")
        rc, out, err = self.check(["claims/c.md"])
        self.assertEqual(rc, 1)
        line = [l for l in out.splitlines() if l.startswith("sub ")][0]
        self.assertIn("REFUSED: %s has other uncommitted changes besides claims/c.md" % self.old, line)
        self.assertIn("main.tex", line)
        self.assertNotIn(".errors/w.jsonl", line)
        self.assertNotIn("stash", line)
        self.assertEqual(ship.current(self.sub), self.old)
        self.assertEqual(self.remote_branches(self.remote), ["refs/heads/main"])

    def test_staged_leftovers_stay_staged_and_uncommitted(self):
        self.write(self.sub, "INDEX.md", "rebuilt\n")
        run(self.sub, "add", "INDEX.md")
        rc, out, err = self.check(["claims/c.md"])
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.files(self.sub), ["claims/c.md"])
        self.assertEqual(run(self.sub, "diff", "--cached", "--name-only"), "INDEX.md")

    def test_a_leftover_the_branch_would_overwrite_is_a_refusal(self):
        run(self.sub, "switch", "-q", "-c", self.new)
        self.write(self.sub, "INDEX.md", "another\n")
        run(self.sub, "commit", "-q", "-am", "view")
        run(self.sub, "switch", "-q", self.old)
        self.write(self.sub, "INDEX.md", "rebuilt\n")
        rc, out, err = self.check(["claims/c.md"])
        self.assertEqual(rc, 1)
        self.assertIn("REFUSED", out)
        self.assertEqual(ship.current(self.sub), self.old)
        self.assertEqual(self.dirty(), ["INDEX.md", "claims/c.md"])

    def test_a_home_on_main_is_still_refused(self):
        run(self.sub, "switch", "-q", "main")
        self.write(self.sub, ".errors/w.jsonl", "0\n1\n")
        rc, out, err = self.check(["claims/c.md"])
        self.assertEqual(rc, 1)
        self.assertIn("REFUSED: dirty on main", out)
        self.assertEqual(ship.current(self.sub), "main")


class CarriedReviewTests(LeftoverBase):
    """Review of 31959dd."""

    def test_files_carried_into_a_refusal_after_the_switch_are_listed(self):
        self.author_home(self.sub)
        run(self.sub, "commit", "-q", "-am", "author home")
        self.write(self.sub, "reviews/A.md", "T-0001's\n")
        self.pending("T-0001", {"sub": ["reviews/A.md"]})
        self.env("STUB_FINDINGS", json.dumps({"x": "bad"}))
        rc, out, err = self.check(["claims/c.md"])
        self.assertEqual((rc, ship.current(self.sub)), (1, self.new))     # moved, then refused
        self.assertIn("reviews/A.md", out)

    def test_a_finished_tickets_deletion_is_not_undone_by_the_switch(self):
        self.write(self.sub, "reviews/A.md", "v1\n")
        run(self.sub, "add", "-A")
        run(self.sub, "commit", "-q", "-m", "a")
        run(self.sub, "switch", "-q", "-c", self.new)
        self.write(self.sub, "reviews/A.md", "v2\n")
        run(self.sub, "commit", "-q", "-am", "differs")
        run(self.sub, "switch", "-q", self.old)
        os.remove(os.path.join(self.sub, "reviews", "A.md"))             # T-0001's, unshipped
        self.pending("T-0001", {"sub": ["reviews/A.md"]})
        self.check(["claims/c.md"])
        self.assertFalse(os.path.exists(os.path.join(self.sub, "reviews", "A.md")))


    def test_the_tickets_own_deletion_is_not_undone_either(self):
        run(self.sub, "switch", "-q", "-c", self.new)
        self.write(self.sub, "main.tex", "v2\n")
        run(self.sub, "commit", "-q", "-am", "differs")
        run(self.sub, "switch", "-q", self.old)
        os.remove(os.path.join(self.sub, "main.tex"))
        path = self.pending("T-0002", {"sub": ["main.tex"]}, NEW)
        rc, out, err = self.cp("--ticket", "T-0002", "--role", "expert", "--manifest", path)
        self.assertEqual((rc, ship.current(self.sub)), (1, self.old))
        self.assertRegex(out, r"REFUSED: deleted here and different on .*main\.tex")
        self.assertEqual(self.dirty(), ["main.tex"])

    def test_a_carried_deletion_that_the_switch_keeps_is_carried(self):
        self.write(self.sub, "reviews/A.md", "v1\n")
        run(self.sub, "add", "-A")
        run(self.sub, "commit", "-q", "-m", "a")
        os.remove(os.path.join(self.sub, "reviews", "A.md"))
        self.pending("T-0001", {"sub": ["reviews/A.md"]})
        rc, out, err = self.check(["claims/c.md"])
        self.assertEqual((rc, ship.current(self.sub)), (0, self.new), out + err)
        self.assertEqual(self.dirty(), ["reviews/A.md"])

    def test_a_file_kept_back_as_perhaps_anothers_is_not_carried(self):
        self.write(self.sub, "main.tex", "whose?\n")
        self.pending("T-0001", {"sub": ["main.tex"]}, kept={"sub": ["main.tex"]})
        rc, out, err = self.check(["claims/c.md"])
        self.assertEqual((rc, ship.current(self.sub)), (1, self.old))
        self.assertIn("main.tex", out)

    def test_a_gate_that_ran_over_carried_files_says_so(self):
        # finding 9: the gate judges the working tree; the commit alone would fail it here
        self.write(self.sub, "ship.json", json.dumps({"pushGate": [{"name": "s", "run": [
            "{python}", "-c", "import sys; sys.exit(open('INDEX.md').read() == '0\\n')"]}]}))
        run(self.sub, "add", "-A")
        run(self.sub, "commit", "-q", "-m", "gate")
        self.write(self.sub, "INDEX.md", "rebuilt\n")
        rc, out, err = self.check(["claims/c.md"])
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, r"push gate passed on the working tree, not on the commit alone: .*INDEX\.md")
        run(self.sub, "commit", "-q", "-am", "clean")
        rc, out, err = self.check(["claims/d.md"], tid="T-0004")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("push gate passed on", out)


class StatusTests(LeftoverBase):
    def test_status_names_the_files_no_checkpoint_shipped(self):
        self.write(self.sub, "reviews/A.md", "unshipped\n")
        self.write(self.sub, "INDEX.md", "rebuilt\n")
        self.pending("T-0001", {"sub": ["INDEX.md", "gone.md", "reviews/A.md"]})
        self.pending("T-0003", {"sub": ["INDEX.md"], "nope": ["x"]})     # a view: rebuilt, not lost
        rc, out, err = self.ship("status")
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, r"(?m)^  T-0001\s+sub\s+1 file\(s\): reviews/A\.md$")
        self.assertNotIn("T-0003", out)
        self.pending("T-0001", {"sub": ["reviews/A.md"]}, hashes=False)
        self.assertRegex(self.ship("status")[1], r"(?m)^  T-0001 .*reviews/A\.md \(an older manifest")
        self.pending("T-0001", {"sub": ["reviews/A.md"]})
        self.write(self.sub, "reviews/A.md", "edited since\n")
        self.assertNotIn("T-0001", self.ship("status")[1])
        self.pending("T-0001", {"sub": ["reviews/A.md"]})
        run(self.sub, "add", "-A")
        run(self.sub, "commit", "-q", "-m", "by hand")
        self.assertNotIn("T-0001", self.ship("status")[1])

    def test_an_unreadable_manifest_is_named(self):
        path = self.pending("T-0001", {})
        with open(path, "w", encoding="utf-8") as f:
            f.write("{")
        rc, out, err = self.ship("status")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("T-0001", out)


class BoardTests(CheckpointBase):
    setUp = tsc.TestCheckpointBoardDir.setUp
    workspace = tsc.TestCheckpointBoardDir.workspace
    on_template = tsc.TestCheckpointBoardDir.on_template
    pending = LeftoverBase.pending

    def test_a_dirty_error_ledger_does_not_hold_back_the_packet(self):
        # the live case of 2026-12-24 to 27: board/.errors/*.jsonl refused every packet
        self.on_template()
        for name in ("board/.errors/w.jsonl", "board/.ids/next-packet", "board/packets/expert@t/P-1.md"):
            self.write(self.root, name)
        m = self.pending("T-0002", {"board": ["packets/expert@t/P-1.md"]}, NEW)
        rc, out, err = self.cp("--ticket", "T-0002", "--role", "expert", "--manifest", m)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.files(self.root), ["board/packets/expert@t/P-1.md"])
        self.assertEqual(ship.current(self.root), ship.run_branch_name(NEW, "expert"))
        self.assertIn("board/.errors/w.jsonl", run(self.root, "status", "--porcelain", "-uall"))


if __name__ == "__main__":
    unittest.main()
