"""Why a workflow's agent returned nothing (``academy/scripts/lost_run.py``): the signal the
max-tier retry rests on (docs/config.md, "Max-tier launches"). The transcripts here have the
shape Claude Code wrote for the limit failures of 2026-12 (59 of them: 34 "Fable limit", 25
"5-hour limit"); the workflow's own use of the verdict is in test_workflow_max_tier.py."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")
sys.path.insert(0, SCRIPTS)

import lost_run  # noqa: E402

FABLE = "You've hit your Fable limit · resets 8pm (UTC). Switch to another model to continue."
FIVE_HOUR = "You've hit your 5-hour limit · resets 2am (UTC)"
REVIEWER = "expert:rigor-reviewer"


def turn(model="claude-fable-5-2", text="x"):
    return {"type": "assistant", "message": {"role": "assistant", "model": model,
                                             "content": [{"type": "text", "text": text}]}}


def tool_result(text):
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "t", "content": text}]}}


def api_error(text, error="rate_limit", status=429, api="usage_limit_reached"):
    return {"type": "assistant", "error": error, "isApiErrorMessage": True,
            "apiErrorStatus": status, "apiError": api,
            "message": {"role": "assistant", "model": "<synthetic>",
                        "content": [{"type": "text", "text": text}]}}


def call(command, tid="c1"):
    """An agent's shell call, not answered yet."""
    return {"type": "assistant", "message": {"role": "assistant", "model": "claude-haiku-5-5", "content": [
        {"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": command}}]}}


def answer(text="{}", tid="c1"):
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": tid, "content": text}]}}


#: the transcript of the cause stage while this script runs for it
BRIEF = {"type": "user", "message": {"role": "user", "content": "WORKFLOW STAGE lost-run. Run `py lost_run.py`"}}
ASKING = [BRIEF, call('py /acad/academy/scripts/lost_run.py --label "run A" --agent expert:rigor-reviewer')]
INTERRUPTED = {"type": "user", "message": {"role": "user", "content": [
    {"type": "text", "text": "[Request interrupted by user]"}]}}


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="acad-lost-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def workflow(self, runs, wf="wf_1", session="s1"):
        """``runs``: (label, rows, options) in launch order; options: agent, model (the
        launch's), done (it returned), meta (False: no meta file), rows None: no transcript."""
        d = os.path.join(self.tmp, "-proj", session, "subagents", "workflows", wf)
        os.makedirs(d, exist_ok=True)
        journal = [{"type": "launched"}]
        for i, (label, rows, opt) in enumerate(runs):
            aid = "%s%02d" % (wf, i)
            journal.append({"type": "started", "key": "k%d" % i, "agentId": aid, "label": label})
            if opt.get("done"):
                journal.append({"type": "result", "key": "k%d" % i, "agentId": aid, "result": "r"})
            if opt.get("meta", True):
                meta = {"agentType": opt.get("agent", REVIEWER), "model": opt.get("model", "fable")}
                with open(os.path.join(d, "agent-%s.meta.json" % aid), "w", encoding="utf-8") as fh:
                    json.dump({k: v for k, v in meta.items() if v}, fh)
            if rows is not None:
                with open(os.path.join(d, "agent-%s.jsonl" % aid), "w", encoding="utf-8") as fh:
                    fh.write("".join(json.dumps(r) + "\n" for r in rows))
        with open(os.path.join(d, "journal.jsonl"), "w", encoding="utf-8") as fh:
            fh.write("".join(json.dumps(r) + "\n" for r in journal))
        return d

    def why(self, label="run A", agent=REVIEWER, session="s1"):
        return lost_run.classify(label, agent, session=session, projects=self.tmp, wait=0)

    def lost(self, *rows, **opt):
        """The verdict on one lost run A whose transcript is ``rows``, asked by its stage."""
        self.workflow([("run A", list(rows), opt), ("cause of run A", ASKING, {"agent": "x:clerk"})])
        return self.why()


class TheVerdict(Case):
    def test_a_model_limit_is_a_usage_limit(self):
        r = self.lost(turn(), api_error(FABLE))
        self.assertEqual((r["verdict"], r["model"]), ("usage-limit", "fable"))
        self.assertIn("Fable limit", r["cause"])

    def test_a_run_that_hit_the_limit_on_its_first_turn(self):
        r = self.lost(api_error(FABLE))
        self.assertEqual((r["verdict"], r["model"]), ("usage-limit", "fable"))

    def test_entries_that_are_no_turn_may_follow_the_error(self):
        r = self.lost(turn(), api_error(FABLE), {"type": "attachment"}, {"type": "system"})
        self.assertEqual(r["verdict"], "usage-limit")

    def test_the_account_limit_is_other_with_its_cause(self):
        """The 5-hour limit stops every model: the relaunches on opus of 2026-12 all failed."""
        r = self.lost(turn(), api_error(FIVE_HOUR))
        self.assertEqual((r["verdict"], r["model"]), ("other", "fable"))
        self.assertIn("5-hour limit", r["cause"])
        self.assertEqual(self.lost(api_error("You've hit your weekly limit · resets Fri"))["verdict"], "other")

    def test_an_opus_limit_names_opus(self):
        r = self.lost(turn("claude-opus-5-6"), api_error("You've hit your Opus limit · resets 8pm"), model="opus")
        self.assertEqual((r["verdict"], r["model"]), ("usage-limit", "opus"))
        # the model is the launch's, whichever form it has
        r = self.lost(api_error("You've hit your Opus limit · resets 8pm"), model="claude-opus-5-6")
        self.assertEqual((r["verdict"], r["model"]), ("usage-limit", "opus"))

    def test_the_limit_of_another_model_than_the_launched_one_is_other(self):
        r = self.lost(turn(), api_error("You've hit your Opus limit · switch to Fable to continue"))
        self.assertEqual((r["verdict"], r["model"]), ("other", "fable"))

    def test_the_advice_after_the_limit_names_no_limit(self):
        r = self.lost(api_error("You've hit your 5-hour limit · the Fable limit resets later"))
        self.assertEqual(r["verdict"], "other")

    def test_another_api_error_is_other(self):
        r = self.lost(turn(), api_error("API Error: Connection lost mid-response.", "server_error", None, None))
        self.assertEqual(r["verdict"], "other")
        self.assertIn("Connection lost", r["cause"])
        # the words without the structured rate-limit mark are no limit
        r = self.lost(turn(), api_error(FABLE, "server_error", 500, None))
        self.assertEqual(r["verdict"], "other")

    def test_a_user_skip_is_other(self):
        r = self.lost(turn(), INTERRUPTED)
        self.assertEqual(r["verdict"], "other")
        self.assertIn("interrupted by the user", r["cause"])

    def test_a_transcript_that_just_ends_is_unknown(self):
        self.assertEqual(self.lost(turn(), tool_result("ok"))["verdict"], "unknown")
        self.assertEqual(self.lost()["verdict"], "unknown")

    def test_the_words_in_a_tool_result_or_a_turn_are_no_signal(self):
        """An agent that read this very file, or quoted the message, was not limited."""
        for row in (tool_result(json.dumps(api_error(FABLE))), turn(text=FABLE)):
            self.assertEqual(self.lost(turn(), row)["verdict"], "unknown")
        faked = dict(api_error(FABLE), message={"role": "assistant", "model": "claude-fable-5-2",
                                                "content": [{"type": "text", "text": FABLE}]})
        self.assertEqual(self.lost(faked)["verdict"], "unknown")

    def test_an_error_the_run_got_over_is_no_cause(self):
        self.assertEqual(self.lost(api_error(FABLE), turn())["verdict"], "unknown")

    def test_no_launch_model_on_record(self):
        # the turns name it; without them it is not guessed
        r = self.lost(turn("claude-fable-5-2"), api_error(FABLE), model=None)
        self.assertEqual((r["verdict"], r["model"]), ("usage-limit", "fable"))
        r = self.lost(api_error(FABLE), model=None)
        self.assertEqual((r["verdict"], r["model"]), ("unknown", None))


class WhichRun(Case):
    STAGE = ("cause of run A", ASKING, {"agent": "x:clerk"})

    def test_the_last_run_of_that_label_before_the_stage(self):
        """An inbox run holds every ticket's agents: an earlier ticket's lost run A is not
        this one."""
        self.workflow([("run A", [api_error(FABLE)], {}), ("cause of run A", [], {"done": True}),
                       ("run A", [turn(), INTERRUPTED], {}), self.STAGE])
        self.assertEqual(self.why()["verdict"], "other")

    def test_a_run_that_returned_is_not_lost(self):
        self.workflow([("run A", [api_error(FABLE)], {}), ("run A", [turn()], {"done": True}), self.STAGE])
        self.assertEqual(self.why()["verdict"], "unknown")

    def test_another_agents_run_is_not_taken(self):
        self.workflow([("run A", [api_error(FABLE)], {"agent": "researcher:experiment-reviewer"}), self.STAGE])
        self.assertEqual(self.why()["verdict"], "unknown")
        self.workflow([("run A", [api_error(FABLE)], {"meta": False}), self.STAGE])
        self.assertEqual(self.why()["verdict"], "unknown")

    def test_only_the_workflow_whose_stage_is_asking(self):
        self.workflow([("run A", [api_error(FABLE)], {})], wf="wf_other")
        self.workflow([("run A", [turn(), INTERRUPTED], {}), self.STAGE], wf="wf_mine")
        self.assertEqual(self.why()["verdict"], "other")

    def test_two_workflows_asking_at_once_must_agree(self):
        self.workflow([("run A", [api_error(FABLE)], {}), self.STAGE], wf="wf_a")
        self.workflow([("run A", [api_error(FABLE)], {}), self.STAGE], wf="wf_b")
        self.assertEqual(self.why()["verdict"], "usage-limit")
        self.workflow([("run A", [turn(), INTERRUPTED], {}), self.STAGE], wf="wf_b")
        r = self.why()
        self.assertEqual(r["verdict"], "unknown")
        self.assertIn("2 workflows", r["cause"])

    def test_a_dead_cause_stage_asks_nothing(self):
        """Review of 7b86975: under the 5-hour limit the cause stage is lost too, and its journal
        keeps a started row with no result (nor a failed one, on record). A later Fable
        limit of the same label in the session must still be read."""
        self.workflow([("run A", [turn(), api_error(FABLE)], {}), self.STAGE], wf="wf_now")
        dead = {"the limit at once": [BRIEF, api_error(FIVE_HOUR)],
                "the limit during the call": ASKING + [api_error(FIVE_HOUR)],
                "the limit after the answer": ASKING + [answer(), api_error(FIVE_HOUR)],
                "interrupted": ASKING + [INTERRUPTED],
                "never got a turn": [BRIEF],
                "the call was answered": ASKING + [answer()],
                "no transcript": None}
        for why, rows in dead.items():
            with self.subTest(why):
                self.workflow([("run A", [turn(), api_error(FIVE_HOUR)], {}),
                               ("cause of run A", rows, {"agent": "x:clerk"})], wf="wf_before")
                self.assertEqual(self.why()["verdict"], "usage-limit")

    def aged(self, folder, wf, seconds):
        """The cause stage of ``wf`` last wrote ``seconds`` ago."""
        path = os.path.join(folder, "agent-%s01.jsonl" % wf)
        then = os.path.getmtime(path) - seconds
        os.utime(path, (then, then))

    def test_a_stage_killed_during_the_call_still_counts_however_old(self):
        """The session died while the script ran: the call stays open for ever. Nothing on
        record tells it from a caller held by a permission prompt, so it is not dropped."""
        self.workflow([("run A", [turn(), api_error(FABLE)], {}), self.STAGE], wf="wf_now")
        d = self.workflow([("run A", [turn(), INTERRUPTED], {}), self.STAGE], wf="wf_before")
        self.assertEqual(self.why()["verdict"], "unknown")
        self.aged(d, "wf_before", 10 * 86400)
        self.assertEqual(self.why()["verdict"], "unknown")

    def test_a_caller_held_for_hours_never_gets_another_workflows_loss(self):
        """Review of 5d0603f: the caller waited over an hour for its permission prompt (its own
        run was skipped by the user) while a second workflow began to ask about a Fable
        limit. The age of a stage decides nothing: they disagree, so unknown."""
        d = self.workflow([("run A", [turn(), INTERRUPTED], {}), self.STAGE], wf="wf_me")
        self.workflow([("run A", [turn(), api_error(FABLE)], {}), self.STAGE], wf="wf_other")
        self.aged(d, "wf_me", 3660)
        r = self.why()
        self.assertEqual((r["verdict"], r["model"]), ("unknown", None))
        self.assertIn("2 workflows", r["cause"])

    def test_the_only_stage_asking_is_the_caller_however_long_it_waited(self):
        """A permission prompt can hold the call for hours."""
        d = self.workflow([("run A", [turn(), api_error(FABLE)], {}), self.STAGE])
        os.utime(os.path.join(d, "agent-wf_101.jsonl"), (1, 1))
        self.assertEqual(self.why()["verdict"], "usage-limit")

    @staticmethod
    def asking(token, *more):
        return ("cause of run A", [BRIEF, call('py /a/lost_run.py --label "run A" --agent x:y --token %s' % token)]
                + list(more), {"agent": "x:clerk"})

    def test_only_the_stage_that_carries_the_token_is_the_caller(self):
        """#187: the caller's call was answered at once (a background command), and one stale open
        stage of the same label gave its loss for the caller's."""
        ask = lambda t: lost_run.classify("run A", REVIEWER, session="s1", projects=self.tmp, wait=0, token=t)  # noqa: E731
        self.workflow([("run A", [turn(), api_error(FABLE)], {}), self.asking("aa11")], wf="wf_stale")
        self.workflow([("run A", [turn(), INTERRUPTED], {}), self.asking("bb22", answer("in the background"))], wf="wf_me")
        self.assertEqual(self.why()["verdict"], "usage-limit")          # without a token: the stale one
        self.assertEqual(ask("bb22")["verdict"], "other")
        self.assertEqual(ask("aa11")["verdict"], "usage-limit")
        for t in ("cc33", "bb2", "aa1"):
            self.assertEqual(ask(t)["verdict"], "unknown", t)
        self.assertIn("with the token cc33", ask("cc33")["cause"])
        # the same run started again: both carry it, so they must agree
        self.workflow([("run A", [turn(), api_error(FABLE)], {}), self.asking("bb22")], wf="wf_before")
        self.assertEqual(ask("bb22")["verdict"], "unknown")

    def test_a_call_beside_another_one_is_asking(self):
        self.workflow([("run A", [turn(), api_error(FABLE)], {}),
                       ("cause of run A", ASKING + [call("ls", "c2"), answer(tid="c2")], {"agent": "x:clerk"})])
        self.assertEqual(self.why()["verdict"], "usage-limit")

    def test_nothing_to_read_is_unknown(self):
        self.assertEqual(self.why()["verdict"], "unknown")                 # no session folder
        self.assertEqual(self.why(session="")["verdict"], "unknown")       # no session id
        self.assertEqual(self.why(session="../s1")["verdict"], "unknown")
        self.workflow([("run A", None, {}), self.STAGE])                   # no transcript
        self.assertEqual(self.why()["verdict"], "unknown")

    def test_malformed_lines_are_skipped(self):
        d = self.workflow([("run A", [turn(), api_error(FABLE)], {}), self.STAGE])
        for name in ("journal.jsonl", "agent-wf_100.jsonl"):
            with open(os.path.join(d, name), "a", encoding="utf-8") as fh:
                fh.write('{"type": "assist\n[1]\n')
        self.assertEqual(self.why()["verdict"], "usage-limit")

    def test_it_waits_for_an_error_still_being_written(self):
        """The relaunches of 2026-12 started 7 ms after the error: the entry may land after
        the stage asks."""
        d = self.workflow([("run A", [turn()], {}), self.STAGE])
        path = os.path.join(d, "agent-wf_100.jsonl")

        def late(_seconds):
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(api_error(FABLE)) + "\n")
        r = lost_run.classify("run A", REVIEWER, session="s1", projects=self.tmp, wait=2, sleep=late)
        self.assertEqual(r["verdict"], "usage-limit")


class TheCommand(Case):
    def test_it_prints_one_ascii_json_object(self):
        self.workflow([("run A", [turn(), api_error(FABLE)], {}), WhichRun.STAGE])
        env = dict(os.environ, CLAUDE_CODE_SESSION_ID="s1")
        p = subprocess.run([sys.executable, os.path.join(SCRIPTS, "lost_run.py"), "--label", "run A",
                            "--agent", REVIEWER, "--projects", self.tmp, "--wait", "0"],
                           capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(len(p.stdout.strip().splitlines()), 1)
        self.assertTrue(p.stdout.isascii())
        r = json.loads(p.stdout)
        self.assertEqual((r["verdict"], r["model"], r["label"]), ("usage-limit", "fable", "run A"))

    def test_a_journal_can_be_named(self):
        d = self.workflow([("run A", [turn(), api_error(FABLE)], {})])
        r = lost_run.classify("run A", REVIEWER, journal=os.path.join(d, "journal.jsonl"), wait=0)
        self.assertEqual(r["verdict"], "usage-limit")


if __name__ == "__main__":
    unittest.main()
