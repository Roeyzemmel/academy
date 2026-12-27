"""Ticket tags a remote refuses (#160): the refusal is the evidence, said once and not
retried; ``status`` and ``tags`` show the tags only this clone has; ``tickets`` finds a
merged branch's tickets with or without them. Temp repos only."""
import json
import os
import shlex
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_ship_run_branches as trb  # noqa: E402
from test_ship_run_branches import RUN, RUN_BRANCH, CheckpointBase, ship  # noqa: E402
from ship_fixture import run  # noqa: E402

#: what git prints when the session's proxy answers a push of a tag with 403
CLOUD_403 = ("error: RPC failed; HTTP 403 curl 22 The requested URL returned error: 403\n"
             "send-pack: unexpected disconnect while reading sideband packet\n"
             "fatal: the remote end hung up unexpectedly\n")


class TagBase(CheckpointBase):
    ship = trb.RunBranchCheckpointTests.ship

    def hook(self, body, repo=None):
        """A pre-receive hook running ``body`` when a push carries a tag; it logs those pushes."""
        remote = repo or self.remote
        path = os.path.join(remote, "hooks", "pre-receive")
        log = os.path.join(remote, "tag-pushes")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("#!/bin/sh\nt=\nwhile read old new ref; do case \"$ref\" in refs/tags/*) t=1;; "
                    "esac; done\n[ -z \"$t\" ] && exit 0\necho x >> '%s'\n%s\n" % (log, body))
        os.chmod(path, 0o755)
        return path

    def tag_pushes(self, repo=None):
        try:
            with open(os.path.join(repo or self.remote, "tag-pushes"), encoding="utf-8") as f:
                return len(f.readlines())
        except OSError:
            return 0

    def ticket(self, tid, name):
        self.write(self.sub, name)
        rc, out, err = self.cp("--ticket", tid, "--run", RUN)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(run(self.remote, "rev-parse", "refs/heads/" + RUN_BRANCH),
                         run(self.sub, "rev-parse", RUN_BRANCH))
        return out

    def tags(self, repo=None):
        return run(repo or self.sub, "tag", "-l", "ticket/*").splitlines()

    def merged(self):
        """The run branch merged into main and published, as the human does."""
        run(self.sub, "switch", "-q", "main")
        tip = run(self.sub, "rev-parse", RUN_BRANCH)
        rc, out, err = self.ship("merge", "sub", RUN_BRANCH, "--sha", tip)
        self.assertEqual(rc, 0, out + err)
        text = out
        rc, out, err = self.ship("publish", "sub", "--sha", run(self.sub, "rev-parse", "main"))
        self.assertEqual(rc, 0, out + err)
        return text


class RefusalTests(TagBase):
    def test_a_refusal_is_said_once_and_never_retried(self):
        self.hook("echo 'HTTP 403' >&2; exit 1")
        out = self.ticket("T-0001", "one.txt")
        self.assertIn("tags not pushed", out)
        self.assertEqual(out.count("ship.py tickets"), 1)     # how they are found after a merge
        self.assertIn("ship.py tags", out)
        self.assertEqual(self.tag_pushes(), 1)
        out = self.ticket("T-0002", "two.txt")
        self.assertEqual(self.tag_pushes(), 1)                # no second attempt
        self.assertNotIn("tags not pushed", out)
        self.assertNotIn("ship.py tickets", out)
        self.assertRegex(out, r"tag ticket/T-0002/1 \(local only")     # and never called pushed
        self.assertEqual(self.tags(), ["ticket/T-0001/1", "ticket/T-0002/1"])

    def test_an_unchanged_checkpoint_after_a_refusal_is_unchanged(self):
        self.hook("echo 'HTTP 403' >&2; exit 1")
        self.ticket("T-0001", "one.txt")
        rc, out, err = self.cp("--ticket", "T-0001", "--run", RUN)
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, r"(?m)^sub \S+ @ \S+ \(0 files\) unchanged$")

    def test_the_reason_keeps_the_403_line(self):
        self.assertTrue(ship.TAG_REFUSAL.search(CLOUD_403))
        self.assertIn("HTTP 403", ship.push_reason(CLOUD_403))
        def note(text):
            return ship.note_tag_push(self.sub, "origin", text)
        cut = "\n".join(CLOUD_403.splitlines()[1:])
        for text in ("fatal: unable to access: Could not resolve host: x", "Connection timed out\n" + cut,
                     "error: RPC failed; HTTP 502\n" + cut, " ! [rejected] t -> t (already exists)"):
            self.assertEqual([note(text), note(text)], [False, False], text)
        self.assertEqual([note(cut), note(cut)], [False, True])       # cut off, no reason, twice
        ship.note_tag_push(self.sub, "origin")
        self.assertTrue(note(CLOUD_403 + "send failure: Broken pipe\n"))     # an answer all the same

    def test_a_network_failure_is_retried(self):
        for text in ("fatal: unable to access 'https://x/': Could not resolve host: x",
                     "fatal: unable to access 'https://x/': Recv failure: Connection reset by peer",
                     "send-pack: unexpected disconnect while reading sideband packet\n"
                     "fatal: the remote end hung up unexpectedly"):
            self.assertFalse(ship.TAG_REFUSAL.search(text), text)
        # the remote dies once with no reason: the tag goes with the next push
        hook = self.hook("kill -9 $PPID")
        out = self.ticket("T-0001", "one.txt")
        self.assertIn("tags not pushed", out)
        self.assertIn("the branch's next push", out)
        self.assertNotIn("ship.py tickets", out)
        os.remove(hook)
        self.ticket("T-0002", "two.txt")
        self.assertEqual(self.tags(self.remote), ["ticket/T-0001/1", "ticket/T-0002/1"])

    def test_cut_off_twice_while_the_branch_goes_through_is_a_refusal(self):
        self.hook("kill -9 $PPID")
        self.ticket("T-0001", "one.txt")
        out = self.ticket("T-0002", "two.txt")
        self.assertIn("ship.py tickets", out)
        self.assertEqual(self.tag_pushes(), 2)
        self.ticket("T-0003", "three.txt")
        self.assertEqual(self.tag_pushes(), 2)

    def test_a_changed_remote_url_is_asked_again(self):
        self.hook("echo 'HTTP 403' >&2; exit 1")
        self.ticket("T-0001", "one.txt")
        other = os.path.join(self._tmp.name, "moved.git")
        os.rename(self.remote, other)
        os.remove(os.path.join(other, "hooks", "pre-receive"))
        run(self.sub, "remote", "set-url", "origin", other)
        self.remote = other
        self.ticket("T-0002", "two.txt")
        self.assertEqual(self.tags(other), ["ticket/T-0001/1", "ticket/T-0002/1"])


class LocalTagTests(TagBase):
    def setUp(self):
        super().setUp()
        self.hookfile = self.hook("echo 'HTTP 403' >&2; exit 1")
        self.ticket("T-0001", "one.txt")
        self.ticket("T-0002", "two.txt")

    def test_status_counts_the_tags_the_remote_lacks(self):
        rc, out, err = self.ship("status")
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, r"(?m)^  sub\s+2 ticket tag\(s\) not on origin, 0 of them on main")
        os.remove(self.hookfile)
        self.assertEqual(self.ship("tags", "sub", "--push")[0], 0)
        self.assertNotIn("ticket tag(s)", self.ship("status")[1])

    def test_status_says_when_the_remote_could_not_be_asked(self):
        run(self.sub, "remote", "set-url", "origin", os.path.join(self._tmp.name, "nowhere.git"))
        rc, out, err = self.ship("status")
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, r"(?m)^  sub\s+2 ticket tag\(s\).*could not be asked")
        for flag in ("--push", "--drop-merged"):
            rc, out, err = self.ship("tags", "sub", flag)
            self.assertEqual(rc, 1)
            self.assertEqual(len(self.tags()), 2)

    def test_a_push_refused_again_is_not_reported_as_pushed(self):
        rc, out, err = self.ship("tags", "sub", "--push")
        self.assertEqual(rc, 1)
        self.assertIn("still not on origin", err)
        self.assertNotRegex(out, r"(?m)^\s*pushed")

    def test_drop_merged_drops_only_what_is_on_the_published_main(self):
        rc, out, err = self.ship("tags", "sub", "--drop-merged")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(len(self.tags()), 2)                # nothing is merged
        text = self.merged()
        self.assertIn("2 ticket tag(s) of this branch are only in this clone", text)
        run(self.sub, "switch", "-q", RUN_BRANCH)
        self.ticket("T-0003", "three.txt")
        was = run(self.sub, "for-each-ref", "--format=%(*objectname) %(contents)", "refs/tags/ticket/T-0001/1")
        rc, out, err = self.ship("tags", "sub", "--drop-merged")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.tags(), ["ticket/T-0003/1"])
        self.assertIn("dropped ticket/T-0001/1", out)
        # the printed command makes the same tag again, the dropped object pruned
        run(self.sub, "reflog", "expire", "--expire=now", "--all")
        run(self.sub, "gc", "-q", "--prune=now")
        cmd = [l for l in out.splitlines() if "dropped ticket/T-0001/1" in l][0].split("undo: ")[1][:-1]
        p = subprocess.run(shlex.split(cmd), cwd=self.root, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(run(self.sub, "for-each-ref", "--format=%(*objectname) %(contents)",
                             "refs/tags/ticket/T-0001/1"), was)

    def test_drop_merged_asks_the_remote_for_its_main(self):
        # finding 12: the remote's main was rewound since the last fetch, by somebody else
        before = run(self.remote, "rev-parse", "main")
        self.merged()
        run(self.remote, "update-ref", "refs/heads/main", before)
        rc, out, err = self.ship("tags", "sub", "--drop-merged")
        self.assertNotIn("dropped ticket/", out)
        self.assertEqual(len(self.tags()), 2, out + err)
        run(self.remote, "update-ref", "-d", "refs/heads/main")      # no main to fetch: refused
        rc, out, err = self.ship("tags", "sub", "--drop-merged")
        self.assertEqual(rc, 1)
        self.assertIn("nothing is dropped", err)
        self.assertEqual(len(self.tags()), 2)

    def test_a_name_the_remote_has_on_another_commit_is_not_the_same_tag(self):
        # finding 8: clones that could not push tags all number theirs from 1
        os.remove(self.hookfile)
        other = run(self.remote, "rev-parse", "main")
        run(self.remote, "tag", "-a", "-m", "another clone's", "ticket/T-0001/1", other)
        self.assertRegex(self.ship("status")[1], r"(?m)^  sub\s+2 ticket tag\(s\) not on origin.*, "
                                                 r"1 under a name it has on another commit")
        rc, out, err = self.ship("tags", "sub", "--push")
        self.assertEqual(rc, 1)
        self.assertRegex(out, r"not pushed ticket/T-0001/1 .*origin has that name on " + other[:9])
        self.assertIn("  pushed ticket/T-0002/1", out)               # the other one went
        self.assertEqual(run(self.remote, "rev-parse", "ticket/T-0001/1^{commit}"), other)
        self.assertIn("1 ticket tag(s) only in this clone", self.ship("tags", "sub")[1])

    def test_a_checkpoint_says_when_the_remote_has_the_name_on_another_commit(self):
        name = run(self.sub, "branch", "--show-current")
        os.remove(self.hookfile)
        os.remove(ship._refusal_file(self.sub))
        run(self.remote, "tag", "-a", "-m", "another clone's", "ticket/T-0001/1", "main")
        res = ship.push_tip(self.sub, name, run(self.sub, "rev-parse", "HEAD"), "origin", {"files": 1})
        self.assertEqual((res["status"], res["tags_clash"]), ("pushed", ["ticket/T-0001/1"]))
        self.assertEqual(run(self.remote, "rev-parse", "ticket/T-0001/1^{commit}"),
                         run(self.remote, "rev-parse", "main"))

    def test_a_tag_the_remote_has_is_never_dropped(self):
        os.remove(self.hookfile)
        self.assertEqual(self.ship("tags", "sub", "--push")[0], 0)
        self.merged()
        self.assertEqual(self.ship("tags", "sub", "--drop-merged")[0], 0)
        self.assertEqual(len(self.tags()), 2)


class TicketsAfterMergeTests(TagBase):
    def rows(self, *argv):
        rc, out, err = self.ship("tickets", "sub", RUN_BRANCH, "--json", *argv)
        self.assertEqual(rc, 0, out + err)
        return [(r["ticket"], r["tag"], r["subject"], r["files"]) for r in json.loads(out)]

    def test_a_merged_branch_is_listed_with_its_tags(self):
        self.ticket("T-0001", "one.txt")
        self.ticket("T-0002", "two.txt")
        before = self.rows()
        self.merged()
        # main goes on: another merge after it
        self.write(self.sub, "later.txt")
        run(self.sub, "add", "-A")
        run(self.sub, "commit", "-q", "-m", "T-0009: later on main")
        run(self.sub, "push", "-q", "origin", "main")
        self.assertEqual(self.rows(), before)
        self.assertEqual([r[0] for r in before], ["T-0001", "T-0002"])

    def test_without_the_tags_the_commits_name_the_tickets(self):
        self.write(self.sub, "half.txt")
        self.assertEqual(self.cp("--ticket", "T-0001", "--wip", "blocked", "--run", RUN)[0], 0)
        self.ticket("T-0001", "one.txt")
        self.write(self.sub, "hand.txt")
        run(self.sub, "add", "-A")
        run(self.sub, "commit", "-q", "-m", "by hand")
        run(self.sub, "push", "-q", "origin", RUN_BRANCH)
        want = [("T-0001", "", "WIP: T-0001 unfinished (blocked)", ["half.txt"]),
                ("T-0001", "", "T-0001: checkpoint", ["one.txt"])]
        for repo in (self.sub, self.remote):        # the clone that made them is gone
            for t in self.tags(repo):
                run(repo, "tag", "-d", t)
        self.assertEqual(self.rows(), want)
        self.merged()
        self.assertEqual(self.rows(), want)
        rc, out, err = self.ship("tickets", "sub", RUN_BRANCH)
        self.assertIn("2 ticket commit(s)", out)
        self.assertIn("merged into main", out)
        self.assertIn("1 other commit(s)", out)
        self.assertIn("(no tag here)", out)


class PushTimeoutTests(TagBase):
    def test_a_hanging_remote_does_not_hang_status(self):
        self.ticket("T-0001", "one.txt")
        real = subprocess.run

        def slow(cmd, *a, **k):
            if "ls-remote" in cmd:
                raise subprocess.TimeoutExpired(cmd, k.get("timeout"))
            return real(cmd, *a, **k)
        with mock.patch.object(ship.subprocess, "run", slow):
            rc, out, err = self.ship("status")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("could not be asked", out)


class TagReviewTests(TagBase):
    """Review of 31959dd."""

    def test_the_printed_restore_command_works_from_the_workspace_root(self):
        self.hook("echo 'HTTP 403' >&2; exit 1")
        self.ticket("T-0001", "one.txt")
        self.merged()
        rc, out, err = self.ship("tags", "sub", "--drop-merged")
        self.assertEqual(rc, 0, out + err)
        cmd = out.split("undo: ")[1].split(")")[0].split()
        p = subprocess.run(cmd, cwd=self.root, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.tags(), ["ticket/T-0001/1"])

    def test_tags_push_does_not_publish_what_the_push_gate_refused(self):
        self.ticket("T-0001", "one.txt")
        self.write(self.sub, "ship.json", json.dumps({"pushGate": [{"name": "s", "run": [
            "{python}", "-c", "import os,sys; sys.exit(os.path.exists('bad.txt'))"]}]}))
        self.write(self.sub, "bad.txt")
        rc, out, err = self.cp("--ticket", "T-0002", "--run", RUN)
        self.assertIn("PUSH FAILED", out)
        tip = run(self.sub, "rev-parse", "HEAD")
        self.ship("tags", "sub", "--push")
        p = subprocess.run(["git", "-C", self.remote, "cat-file", "-e", tip], capture_output=True)
        self.assertNotEqual(p.returncode, 0, "the refused commit reached the remote")

    def test_two_network_errors_are_not_a_refusal(self):
        self.hook("echo 'Connection reset by peer' >&2; exit 1")
        self.ticket("T-0001", "one.txt")
        self.ticket("T-0002", "two.txt")
        os.remove(os.path.join(self.remote, "hooks", "pre-receive"))
        self.ticket("T-0003", "three.txt")                      # the network is back
        self.assertEqual(self.tags(self.remote),
                         ["ticket/T-0001/1", "ticket/T-0002/1", "ticket/T-0003/1"])


if __name__ == "__main__":
    unittest.main()
