"""Independent review of the #184 / #174 fix: the paths where a landed run is still relaunched.

Same harness as test_review_experiment_home.py (fake clerks that run the real scripts from the
other Researcher's home, fake reviewers that end in the real land_review hook). Each
expectedFailure is a reported defect; drop the decorator with its fix.
Skipped where node is not installed.
"""

import os
import shutil
import unittest
from unittest import mock

import test_review_experiment_home as home

KEEPS_UNPARSED = home.HARNESS.replace("hook_event_name: 'SubagentStop',",
                                      "hook_event_name: 'SubagentStop', stop_hook_active: true,")
# a real agent_id is unique across passes; the shared harness numbers from 1 in each
UNIQUE_IDS = home.HARNESS.replace("agent_id: 'ag-' + runs", "agent_id: 'ag-' + process.pid + '-' + runs")


@unittest.skipUnless(home.NODE, "node is not installed")
class RelaunchTests(home.HomeCase):
    run_wf = home.PassHomeTests.run_wf
    audits = home.PassHomeTests.audits

    def launched(self, labels):
        return [x for x in labels if x.startswith("run ")]

    @unittest.expectedFailure
    def test_a_resumed_ticket_does_not_relaunch_a_run_that_landed_elsewhere(self):
        """The pass stops with landed-elsewhere and leaves the ticket in-progress, so the next
        inbox run takes it again. It reads need-A, only notes that runs have landed, and
        launches another blind A."""
        with mock.patch.object(home, "HARNESS", UNIQUE_IDS):
            first, labels, _ = self.run_wf(hook_cwd=self.O)
            self.assertEqual((first["outcome"], self.launched(labels)), ("landed-elsewhere", ["run A"]))
            _, labels, _ = self.run_wf(hook_cwd=self.O)
        self.assertEqual(self.launched(labels), [])

    @unittest.expectedFailure
    def test_a_report_kept_unparsed_in_another_home_is_not_relaunched(self):
        """#93 keeps a malformed report under the landing home's _unparsed/. The clerk lists
        only this home's, and reviews.py landed reads no _unparsed/ at all."""
        with mock.patch.object(home, "HARNESS", KEEPS_UNPARSED):
            _, labels, _ = self.run_wf(hook_cwd=self.O, reports=["GARBLED"])
        self.assertTrue(os.listdir(os.path.join(self.O, "audits", "_unparsed")))
        self.assertEqual(self.launched(labels), ["run A"])

    def test_a_report_kept_unparsed_in_this_home_is_listed_not_counted_as_landed(self):
        """Control for the one above: the copy is in the pass's own home, the fake clerk lists
        none, and the landed stage finds no parsed file, so this is the one relaunch."""
        with mock.patch.object(home, "HARNESS", KEEPS_UNPARSED):
            res, labels, _ = self.run_wf(hook_cwd=self.R, reports=["GARBLED"])
        self.assertEqual(self.launched(labels), ["run A", "run A (relaunch)"])
        self.assertEqual(self.audits(), [])
        self.assertIn("run A did not land twice", " ".join(res["notes"]))

    @unittest.expectedFailure
    def test_a_run_landed_in_a_second_checkout_is_not_relaunched(self):
        """The hook takes the session's cwd first. A second checkout (or worktree) of the
        Researcher home is not in workspace.json, so reviews.py landed never looks there."""
        second = os.path.join(self.tmp, "second-checkout").replace("\\", "/")
        shutil.copytree(self.R, second)
        _, labels, _ = self.run_wf(hook_cwd=second)
        self.assertTrue(self.audits(second))
        self.assertEqual(self.launched(labels), ["run A"])

    @unittest.expectedFailure
    def test_a_lost_reading_after_a_run_does_not_deliver_the_ticket(self):
        """As on main: the decide stage returns nothing, the state becomes 'unknown', which is
        not in the waiting list, and the ticket is delivered as 'unknown; verdicts none'."""
        _, labels, _ = self.run_wf(answers={"decide": [None]})
        self.assertNotIn("close", labels)

    def test_a_symlinked_home_is_read_and_landed_in_as_given(self):
        link = os.path.join(self.tmp, "link-home").replace("\\", "/")
        try:
            os.symlink(self.R, link)
        except (OSError, NotImplementedError):
            self.skipTest("no symlinks here")
        res, labels, _ = self.run_wf(home=link)
        self.assertEqual(self.launched(labels), ["run A", "run B"], res["notes"])
        self.assertEqual(res["outcome"], "cleared")


if __name__ == "__main__":
    unittest.main()
