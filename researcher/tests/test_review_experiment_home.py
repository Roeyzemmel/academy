"""The home a review pass decides in (#184, #174): the ticket's Researcher home, never a guess.

The recorded failures: the workspace has two Researchers, the nested pass named no home, the
decide clerk ran reviews.py in the other one, read ``need-A`` there although run A had landed,
and run A was launched again. Here the fake clerk does what those clerks did: it runs the
command the stage gives, for real, from the **other** Researcher's home; and a fake reviewer
ends in the real land_review hook. So the test fails whenever a stage leaves the home to the
clerk's cwd. Skipped where node is not installed.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import unittest

from _fixtures import SCRIPTS, Workspace, write
import _academy as ac  # noqa: E402
import land_review  # noqa: E402
import reviews  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
REPO = os.path.dirname(PLUGIN)
SCRIPT = os.path.join(PLUGIN, "workflows", "review-experiment.js")
NODE = shutil.which("node")
SUBJ = "lab:ew-check"
RE_CMD = re.compile(r"`(py [^`]*/(?:reviews|settle)\.py[^`]*)`")

HARNESS = r"""
const fs = require('fs'), cp = require('child_process')
const src = fs.readFileSync(process.argv[2], 'utf8').replace(/^export const meta/m, 'const meta')
const plan = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'))
const calls = []
let runs = 0
// the command a stage gives, as a clerk reads it: the whole one, else (as before #184) the
// script it names plus the subcommand its label asks for. A stage that names no reviews.py is
// an error, never a reading: a test must not fail because the fake clerk had nothing to run.
function command(prompt, label) {
  const sub = /^landed /.test(label) ? 'landed' : label === 'home' ? 'home' : 'decide'
  const all = [...prompt.matchAll(/`(py [^`]*reviews\.py)([^`]*)`/g)]
  if (!all.length) throw new Error('stage ' + label + ' names no reviews.py command')
  const whole = all.find(m => m[2].split(' ').includes(sub))
  if (!whole && sub !== 'decide') throw new Error('stage ' + label + ' gives no ' + sub + ' command')
  return whole ? whole[1] + whole[2] : all[0][1] + all[0][2] + ' decide ' + plan.subject + ' --json'
}
function sh(prompt, label) {
  const cmd = command(prompt, label).replace(/^py /, '"' + plan.python + '" ')
  const r = cp.spawnSync(cmd, { shell: true, cwd: plan.clerk_cwd, encoding: 'utf8' })
  let v = null
  try { v = JSON.parse(r.stdout) } catch (e) { v = null }
  return { code: r.status, out: v, err: r.stderr }
}
async function agent(prompt, opts) {
  const call = { label: opts.label, agentType: opts.agentType, prompt }
  calls.push(call)
  const q = plan.answers[opts.label]
  if (Array.isArray(q) && q.length) return q.shift()
  if (opts.agentType === 'researcher:experiment-reviewer') {
    const run = opts.label.slice(4, 5)
    const report = plan.reports[runs++ % plan.reports.length].replace('RUN', run)
    cp.spawnSync(plan.python, [plan.scripts + '/land_review.py'], { cwd: plan.tmp, encoding: 'utf8',
      env: Object.assign({}, process.env, plan.hook_ws ? { ACADEMY_WORKSPACE: plan.hook_ws } : {}),
      input: JSON.stringify({ hook_event_name: 'SubagentStop', agent_type: opts.agentType, agent_id: 'ag-' + runs, cwd: plan.hook_cwd, last_assistant_message: report }) })
    return report
  }
  if (/^claim-keeper/.test(opts.label)) return 'done'
  if (opts.label === 'close' || opts.label === 'block') return { ok: true, detail: '' }
  const r = sh(prompt, opts.label)
  call.ran = r
  if (opts.label === 'home') return r.out || { home: '', instance: '', why: r.err }
  if (opts.label === 'prepare' || (calls.length === 1 && /^settle-(review|conclude)$/.test(plan.args.mode || ''))) return { ok: true, report: 'P-0009', result: 'results/x.json', has_candidates: false, unparsed_before: [],
    ticket_to: plan.ticket_to, decide: Object.assign({ reproduction: '' }, r.out) }
  return Object.assign({ reproduction: '' }, r.out)
}
const body = new Function('args', 'agent', 'phase', 'log', 'return (async () => {' + src + '})()')
body(plan.args, agent, () => {}, () => {}).then(
  r => console.log(JSON.stringify({ result: r, calls })),
  e => console.log(JSON.stringify({ error: String(e), calls })))
"""


def report(run="RUN", verdict="SOUND"):
    return ("## Review record\n- Subject: %s\n- Run: %s\n- Verdict: %s\n- Result: results/x.json\n"
            "- Commit: abc123\n- Validation: passed\n- Outcome: supports\n- Model: claude-fable-5-1\n"
            "- Reproduction: none\n- Ticket: T-0003\n" % (SUBJ, run, verdict))


class HomeCase(Workspace):
    """``self.R`` is the ticket's Researcher; the clerks sit in ``self.O``, the other one."""

    def setUp(self):
        super().setUp()
        meta = {"id": "T-0003", "title": "Review " + SUBJ, "kind": "review-experiment",
                "from": "scientist@t", "to": "researcher@t", "status": "in-progress", "priority": "normal",
                "ask": "a", "deliverable": "d", "refs": [SUBJ], "blocks": [], "waiting_on": [],
                "budget": {"runs": 1}, "packets": [], "created": "2026-09-28", "updated": "2026-09-28"}
        meta, body = ac.read_frontmatter(ac.new_ticket(meta))
        ac.as_store(self.B).save(meta, body)

    def land(self, run, verdict="SOUND", home=None, agent_id="old", date="2026-09-27"):
        """One landed run; in ``home``, the session's, when given: the board did not answer."""
        ws = ac.load_workspace(self.no_board()) if home else None
        return land_review.land({"agent_type": "researcher:experiment-reviewer", "cwd": home or self.R,
                                 "agent_id": agent_id, "last_assistant_message": report(run, verdict)}, ws=ws, date=date)[1]


@unittest.skipUnless(NODE, "node is not installed")
class PassHomeTests(HomeCase):
    def run_wf(self, reports=("SOUND",), answers=None, hook_cwd=None, ticket_to="researcher@t",
               board=True, clerk_cwd=None, **args):
        """``board`` False: the hook's board does not answer, so its cwd chooses the home."""
        a = {"nested": True, "models": {}, "root": REPO.replace("\\", "/"), "subject": SUBJ, "ticket": "T-0003",
             "home": self.R, "instance": "researcher@t"}
        a.update(args)
        a = {k: v for k, v in a.items() if v is not None}
        plan = {"args": a, "answers": answers or {}, "subject": SUBJ, "python": sys.executable, "tmp": self.tmp,
                "clerk_cwd": clerk_cwd or self.O, "hook_cwd": hook_cwd or self.tmp,
                "hook_ws": "" if board else self.no_board(), "scripts": SCRIPTS, "ticket_to": ticket_to,
                "reports": [report(verdict=v) for v in reports]}
        h = write(os.path.join(self.tmp, "h.js"), HARNESS)
        pf = write(os.path.join(self.tmp, "plan.json"), json.dumps(plan))
        p = subprocess.run([NODE, h, SCRIPT, pf], capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertNotIn("error", out, out.get("error"))
        return out["result"], [c["label"] for c in out["calls"]], out["calls"]

    def audits(self, home=None):
        d = os.path.join(home or self.R, "audits", "ew-check")
        return sorted(os.listdir(d)) if os.path.isdir(d) else []

    def test_the_table_is_read_in_the_tickets_home_whatever_the_clerks_cwd(self):
        """#184: two launches of A, 'run A did not land twice', with both landed."""
        res, labels, calls = self.run_wf()
        # before the fix: both runs of A here, and the clerks' readings of the other home need-A
        self.assertNotIn("run A did not land twice; the pass stops here", res["notes"],
                         "landed in the ticket's home: %s; the clerks read: %s" % (
                             self.audits(), [c["ran"]["out"]["state"] for c in calls if c.get("ran")]))
        self.assertEqual([x for x in labels if x.startswith("run ")], ["run A", "run B"], res["notes"])
        self.assertEqual(res["outcome"], "cleared")
        self.assertEqual(len(self.audits()), 2)
        self.assertTrue(res["ticket_closed"])
        self.assertEqual((res["home"], res["instance"]), (self.R, "researcher@t"))

    def test_every_script_command_names_the_home(self):
        cand = self.R + "/.academy/settle-ew-check.json"
        for mode in ("review", "settle-audit", "settle-review", "settle-conclude"):
            with self.subTest(mode=mode):
                _, _, calls = self.run_wf(mode=mode, candidates=cand, answers={
                    "settle-plan": [{"audit": "cleared", "file_now": [], "waiting": [], "deferred": [], "notes": []}],
                    "candidates state": [{"candidates": []}],
                    "settle-decide": [{"recordable": [], "rows": [], "record": "r", "note": ""}]})
                cmds = [m for c in calls for m in RE_CMD.findall(c["prompt"])]
                self.assertTrue(cmds)
                for m in cmds:
                    self.assertIn('--home "%s"' % self.R, m)

    def test_an_existing_duplicate_run_a_goes_on_to_run_b(self):
        """T-2730 as it was left: A.md SOUND and A-2.md SOUND MODULO. Run B is next, no file is
        edited, and the run the table leaves out is named in the notes and the ticket's result."""
        self.land("A", "SOUND", agent_id="a1")
        self.land("A", "SOUND MODULO the count is right", agent_id="a2")
        before = self.audits()
        self.assertEqual(before, ["2026-09-27-A-2.md", "2026-09-27-A.md"])
        res, labels, calls = self.run_wf()
        self.assertEqual([x for x in labels if x.startswith("run ")], ["run B"], res["notes"])
        self.assertEqual(self.audits()[:2], before)
        self.assertEqual(res["outcome"], "cleared")
        self.assertIn("run A SOUND MODULO (2026-09-27-A-2.md)", " ".join(res["notes"]))
        self.assertIn("landed, not counted: run A SOUND MODULO (2026-09-27-A-2.md)",
                      next(c for c in calls if c["label"] == "close")["prompt"])
        # run B's brief stays the script's: nothing of either A in it
        self.assertEqual(next(c for c in calls if c["label"] == "run B")["prompt"],
                         reviews.brief(SUBJ, "B", result="results/x.json", ticket="T-0003", report="P-0009"))

    # ---- no home given ----

    def test_without_a_home_the_ticket_or_the_instance_settles_it(self):
        for given in ({"home": None, "instance": None}, {"home": ""}, {"home": None, "ticket": None}):
            with self.subTest(given=given):
                res, labels, _ = self.run_wf(**given)
                self.assertEqual(labels[0], "home")
                self.assertEqual((res["home"], res["instance"]), (self.R, "researcher@t"))
                self.assertFalse(self.audits(self.O))
                shutil.rmtree(os.path.join(self.R, "audits"))

    def test_without_a_home_a_ticket_or_an_instance_it_does_not_start(self):
        res, labels, _ = self.run_wf(home=None, instance=None, ticket=None)
        self.assertEqual((res["outcome"], labels), ("not-started", []))
        self.assertIn("args.home", res["reason"])

    def test_a_ticket_that_settles_nothing_does_not_start_it(self):
        for given, why in (({"ticket": "T-0099"}, "T-0099"), ({"instance": "researcher@old"}, "not to researcher@old")):
            with self.subTest(given=given):
                res, labels, _ = self.run_wf(**dict({"home": None, "instance": None}, **given))
                self.assertEqual((res["outcome"], labels), ("not-started", ["home"]))
                self.assertIn("args.home", res["reason"])

    def test_the_home_of_another_researcher_than_the_tickets_is_refused(self):
        res, labels, _ = self.run_wf(home=self.O, instance=None)
        self.assertEqual((res["outcome"], labels), ("not-started", ["prepare"]))
        self.assertIn("addressed to researcher@t", res["reason"])

    # ---- a reading of another home, a run landed elsewhere, a run that did not land ----

    @staticmethod
    def table(state, home, **kw):
        return dict({"state": state, "next": "", "verdicts": [], "proposed_status": None, "grounds": None,
                     "grounds_problems": [], "reasons": [], "reproduction": "", "home": home, "landed": []}, **kw)

    def test_a_reading_of_another_home_is_read_again_never_acted_on(self):
        """#174's rerun: run B landed, the next reading said need-A, and A was launched twice more."""
        self.land("A", agent_id="a1")
        res, labels, _ = self.run_wf(answers={"decide": [self.table("need-A", self.O)]})
        self.assertEqual(labels, ["prepare", "run B", "decide", "decide (again)", "claim-keeper status", "close"])
        self.assertEqual(res["outcome"], "cleared")

    def test_two_readings_of_another_home_stop_the_pass(self):
        wrong = self.table("need-A", self.O)
        res, labels, _ = self.run_wf(answers={"decide": [wrong], "decide (again)": [wrong]})
        self.assertEqual(labels, ["prepare", "run A", "decide", "decide (again)"])
        self.assertEqual(res["outcome"], "unread")
        self.assertIn(self.O, res["reason"])

    def test_a_landed_file_of_the_run_stops_the_relaunch(self):
        """The table claims the right home and still says need-A: the file is found by its id."""
        stale = self.table("need-A", self.R)
        res, labels, _ = self.run_wf(answers={"decide": [stale]})
        self.assertEqual(labels[:6], ["prepare", "run A", "decide", "landed A", "decide (landed)", "run B"])
        self.assertEqual(res["outcome"], "cleared")
        res, labels, _ = self.run_wf(answers={
            "prepare": [{"ok": True, "report": "", "result": "", "has_candidates": False, "decide": stale}],
            "decide": [stale], "decide (landed)": [stale]})
        self.assertEqual(labels[-1], "decide (landed)")
        self.assertEqual((res["outcome"], res["runs"][-1]["landed"]), ("unread", True))

    def test_after_run_b_a_table_that_went_back_to_need_a_launches_nothing(self):
        self.land("A", agent_id="a1")
        back = self.table("need-A", self.R)
        res, labels, _ = self.run_wf(answers={"decide": [back], "landed B": [{"home": self.R, "found": []}]})
        self.assertEqual(labels, ["prepare", "run B", "decide", "landed B"])
        self.assertIn("from need-B back to need-A", res["reason"])

    def test_a_run_landed_in_another_home_is_not_relaunched(self):
        """The hook takes the session's cwd first: a session in the other Researcher's home."""
        res, labels, calls = self.run_wf(hook_cwd=self.O, board=False)
        self.assertEqual(labels, ["prepare", "run A", "decide", "landed A", "block"])
        self.assert_blocked(res, calls, self.O + "/audits/ew-check/")
        self.assertEqual(res["outcome"], "landed-elsewhere")
        self.assertIn("researcher@old", res["reason"])
        self.assertIn(self.O + "/audits/ew-check/", res["runs"][0]["file"])

    def assert_blocked(self, res, calls, where):
        """The ticket is blocked on the human, and its reason names the file and what to do."""
        self.assertTrue(res["ticket_blocked"])
        p = next(c for c in calls if c["label"] == "block")["prompt"]
        for part in ("ticket: T-0003", 'waiting_on ["human"]', "landed at " + where,
                     "move that file into %s/audits/ew-check;" % self.R, 'answer \'proceed\'', "Decline cancels the ticket"):
            self.assertIn(part, p)

    def test_a_run_landed_elsewhere_stops_a_resumed_pass_before_any_launch(self):
        self.land("A", home=self.O, agent_id="a1")
        res, labels, calls = self.run_wf()
        self.assertEqual((res["outcome"], labels), ("landed-elsewhere", ["prepare", "block"]))
        self.assert_blocked(res, calls, self.O + "/audits/ew-check/2026-09-27-A.md")
        # moved as the reason says, the pass goes on at run B
        os.makedirs(os.path.join(self.R, "audits", "ew-check"))
        shutil.move(os.path.join(self.O, "audits", "ew-check", "2026-09-27-A.md"), os.path.join(self.R, "audits", "ew-check"))
        res, labels, _ = self.run_wf()
        self.assertEqual([x for x in labels if x.startswith("run ")], ["run B"], res["notes"])
        self.assertEqual(res["outcome"], "cleared")

    def test_a_run_b_landed_elsewhere_stops_a_resumed_pass_too(self):
        self.land("A", agent_id="a1")
        self.land("B", home=self.O, agent_id="b1")
        _, labels, _ = self.run_wf()
        self.assertEqual(labels, ["prepare", "block"])

    def test_a_block_that_fails_is_said(self):
        self.land("A", home=self.O, agent_id="a1")
        res, _, _ = self.run_wf(answers={"block": [{"ok": False, "detail": "refused"}]})
        self.assertFalse(res["ticket_blocked"])
        self.assertIn("could not be blocked (refused)", " ".join(res["notes"]))

    def test_a_second_checkout_that_holds_the_same_runs_is_no_second_landing(self):
        self.land("A", agent_id="a1")
        second = os.path.join(self.tmp, "second").replace("\\", "/")
        shutil.copytree(self.R, second)
        res, labels, _ = self.run_wf(clerk_cwd=second)
        self.assertEqual([x for x in labels if x.startswith("run ")], ["run B"], res["notes"])

    def test_a_report_kept_unparsed_elsewhere_is_named(self):
        res, labels, _ = self.run_wf(answers={"landed A": [{"home": self.R, "found": [], "unparsed": [
            {"path": "/x/audits/_unparsed/d.md", "home": "/x", "instance": "researcher@old", "here": False, "problems": ["missing 'Run:'"]}]}]},
            hook_cwd=self.L, reports=["GARBLED"])
        self.assertEqual((labels[-2:], res["outcome"], res["ticket_blocked"]), (["landed A", "block"], "unlanded", True))
        self.assertIn("/x/audits/_unparsed/d.md (missing 'Run:')", res["reason"])

    def test_a_run_in_a_checkout_no_clerk_sits_in_is_not_relaunched(self):
        """#193 point 5: the board did not answer the hook, and the clerk's shell is elsewhere."""
        second = os.path.join(self.tmp, "second").replace("\\", "/")
        shutil.copytree(self.R, second)
        res, labels, calls = self.run_wf(hook_cwd=second, board=False)
        self.assertEqual(labels, ["prepare", "run A", "decide", "landed A", "block"], res["notes"])
        self.assert_blocked(res, calls, self.KEPT + "/ew-check/")
        # the next pass stops on it too, before a launch, and names the file to move or delete
        kept = self.KEPT + "/ew-check/" + os.listdir(self.KEPT + "/ew-check")[0]
        res, labels, calls = self.run_wf()
        self.assertEqual((res["outcome"], labels), ("landed-elsewhere", ["prepare", "block"]))
        self.assertIn("landed at " + kept, res["reason"])
        self.assertIn("delete " + kept, res["reason"])

    def test_a_pass_in_an_unlisted_checkout_launches_nothing(self):
        """#193 point 6: with a ticket its runs would land in the listed home."""
        second = os.path.join(self.tmp, "second").replace("\\", "/")
        shutil.copytree(self.R, second)
        res, labels, _ = self.run_wf(home=second)
        self.assertEqual((res["outcome"], labels), ("not-started", ["prepare"]))
        self.assertIn("land in %s" % self.R, res["reason"])

    def test_a_run_another_ticket_landed_meanwhile_is_not_this_ones(self):
        other = {"path": "/x/audits/ew-check/z-A.md", "home": "/x", "instance": "researcher@old", "here": False, "ticket": "T-0009"}
        res, labels, _ = self.run_wf(answers={"landed A": [{"home": self.R, "found": [other], "unparsed": []}] * 2},
                                     hook_cwd=self.L, reports=["GARBLED"])
        self.assertNotIn("block", labels)
        self.assertIn("run A did not land twice", " ".join(res["notes"]))

    def test_the_runs_land_with_the_ticket_wherever_the_session_sits(self):
        """The other Researcher's home, an unlisted checkout: both runs land where the pass decides."""
        second = os.path.join(self.tmp, "second").replace("\\", "/")
        shutil.copytree(self.R, second)
        for cwd in (self.O, second):
            with self.subTest(cwd=cwd):
                res, labels, _ = self.run_wf(hook_cwd=cwd)
                self.assertEqual([x for x in labels if x.startswith("run ")], ["run A", "run B"], res["notes"])
                self.assertEqual((res["outcome"], self.audits(cwd), len(self.audits())), ("cleared", [], 2))
                shutil.rmtree(os.path.join(self.R, "audits"))

    # ---- a home written another way, a stage that returned nothing ----

    def test_a_home_with_dots_is_the_same_home(self):
        base = self.R.rsplit("/", 1)
        for h in (base[0] + "/old/../" + base[1] + "/", base[0] + "/./" + base[1], base[0] + "//" + base[1]):
            with self.subTest(home=h):
                res, labels, _ = self.run_wf(home=h)
                self.assertEqual((res["outcome"], res["home"]), ("cleared", self.R), res["notes"])
                self.assertNotIn("decide (again)", labels)
                shutil.rmtree(os.path.join(self.R, "audits"))

    def test_a_windows_or_unc_home_is_kept_and_tidied(self):
        for given, home in (("C:\\a\\..\\b\\", "C:/b"), ("\\\\srv\\share\\.\\r", "//srv/share/r")):
            table = {"state": "cleared", "home": home.lower() if home[0] == "C" else home, "landed": [], "kept": [], "elsewhere": [], "verdicts": [], "reproduction": ""}
            res, labels, _ = self.run_wf(home=given, answers={"prepare": [
                {"ok": True, "report": "", "result": "", "has_candidates": False, "unparsed_before": [], "ticket_to": "researcher@t", "decide": table}]})
            self.assertEqual((res["home"], res["outcome"]), (home, "cleared"), labels)

    def test_a_relative_home_is_settled_by_the_ticket_or_refused(self):
        name = self.R.rsplit("/", 1)[1]
        for h in (name, "./" + name, "../" + name):
            with self.subTest(home=h):
                res, labels, _ = self.run_wf(home=h)
                self.assertEqual((labels[0], res["outcome"], res["home"]), ("home", "cleared", self.R), res["notes"])
                shutil.rmtree(os.path.join(self.R, "audits"))
        res, labels, _ = self.run_wf(home=self.O.rsplit("/", 1)[1])          # another Researcher's
        self.assertEqual((res["outcome"], labels), ("not-started", ["home"]))
        res, labels, _ = self.run_wf(home=name, ticket=None, instance=None)
        self.assertEqual((res["outcome"], labels), ("not-started", []))
        self.assertIn("not absolute", res["reason"])

    def test_a_lost_stage_never_delivers_the_ticket(self):
        res, labels, _ = self.run_wf(answers={"decide": [None]})
        self.assertEqual((res["outcome"], labels[-1]), ("unread", "decide"))
        self.land("B", agent_id="b1", date="2099-01-01")
        res, labels, _ = self.run_wf(mode="settle-conclude", candidates="/c.json", answers={"settle-decide": [None]})
        self.assertEqual((res["state"], labels), ("cleared", ["decide", "settle-decide"]))
        self.assertIn("settle-decide stage returned nothing", " ".join(res["notes"]))

    def test_a_run_of_another_ticket_elsewhere_is_no_landing_of_this_one(self):
        path = self.land("A", home=self.O, agent_id="old-1")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        write(path, text.replace("ticket: T-0003", "ticket: T-0002"))
        res, labels, calls = self.run_wf(hook_cwd=self.L, reports=["GARBLED"])
        # neither launch lands (a malformed report): the other review's run is not taken for it
        self.assertEqual([x for x in labels if x.startswith("run ")], ["run A", "run A (relaunch)"])
        self.assertIn("--known old-1", next(c for c in calls if c["label"] == "landed A")["prompt"])
        self.assertIn("run A did not land twice", " ".join(res["notes"]))
        self.assertIn("landed for another review", res["notes"][0])

    def test_a_lost_landed_stage_relaunches_nothing(self):
        res, labels, _ = self.run_wf(hook_cwd=self.L, reports=["GARBLED"], answers={"landed A": [None]})
        self.assertEqual(labels, ["prepare", "run A", "decide", "landed A"])
        self.assertEqual(res["outcome"], "unread")


if __name__ == "__main__":
    unittest.main()
