"""The verify workflow (workflows/verify.js) and its launch guard (2026-10-31).

The workflow holds conclude.md's sequencing in code. These tests run the script under
node with a fake ``agent()``, so the gate is checked without any model: A GAP launches
no B; A CONFIRMED with launch_b launches B with A's brief byte for byte (run B); a
moved statement hash stops B; a lost run is not relaunched; an unlanded run is
relaunched once; a reword pass runs R alone; a GAP verdict of A, or of B after a
CONFIRMED A, files a falsifier request when none is on record or pending, blocking nothing,
and a counterexample on record concludes the pass with no B (2026-11-20). Skipped where node
is not installed.
The guard refuses a hand-launched rigor-reviewer unless the human opted out.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
SCRIPT = os.path.join(PLUGIN, "workflows", "verify.js")
sys.path.insert(0, os.path.join(PLUGIN, "scripts"))

import review_launch_guard as guard  # noqa: E402

NODE = shutil.which("node")

#: what lost_run.py prints for a Fable run stopped by Fable's limit, and by the account's own
HIT_LIMIT = {"output": '{"verdict": "usage-limit", "model": "fable", "cause": "You\'ve hit your Fable limit"}'}
HIT_ACCOUNT = {"output": '{"verdict": "other", "model": "fable", "cause": "You\'ve hit your 5-hour limit"}'}

# The harness provides agent/phase/log/args; the fake answers by stage and run label.
HARNESS = r"""
const fs = require('fs')
const src = fs.readFileSync(process.argv[2], 'utf8').replace(/^export const meta/m, 'const meta')
const plan = JSON.parse(process.argv[3])
const calls = []
async function agent(prompt, opts) {
  calls.push({ label: opts.label, agentType: opts.agentType, model: opts.model, prompt })
  const ans = plan[opts.label]
  if (ans === undefined) throw new Error('unplanned agent ' + opts.label)
  return ans
}
const body = new Function('args', 'agent', 'phase', 'log', 'return (async () => {' + src + '})()')
// the stage-order tests run nested, as from the inbox (no ship stage); the ship tests pass nested: false
// the max-tier launch models as the inbox passes them (T-1682); a test passes models: null to resolve them
body(Object.assign({ nested: true, models: { 'expert:rigor-reviewer': 'fable', 'expert:referee': 'fable', 'researcher:experiment-reviewer': 'fable', 'researcher:prover': 'fable' } }, plan.__args), agent, () => {}, () => {}).then(
  r => console.log(JSON.stringify({ result: r, calls })),
  e => console.log(JSON.stringify({ error: String(e), calls })))
"""

# the claim's falsifier as the prepare stage reports it (2026-11-20): on record, found nothing
FALS = {"source": "claim", "on": "", "evidence": "lab:x-search (results/x.json): nothing found",
        "found": "nothing", "request": "", "request_status": "", "statement_hash": "abcdef12"}
NO_FALS = {"source": "none", "on": "", "evidence": "", "found": "", "request": "",
           "request_status": "", "statement_hash": ""}
# `reviews.py snapshot`'s output for a claim with an attempt file (#176): not a tex statement
NOTEX = json.dumps({"tex": False, "written": "", "kept": False, "attested": "", "has_proof": False,
                    "reviewed": "", "reviewed_hash": "", "current": "", "current_hash": "",
                    "changed": False, "reason": "not a paper statement"})
PREP = {"ok": True, "stop_reason": "", "pass": "2026-10-31-T-0001", "snapshot": NOTEX,
        "pass_dir": "/lib/reviews/paper/lem-x/2026-10-31-T-0001", "statement_hash": "abcdef12",
        "location": "sections/a.tex:lem:x", "bundle": "", "ticket": "T-0001",
        "falsifier": FALS, "inputs": [],
        "researcher": "researcher@main", "researcher_why": "the Researcher owning the namespace"}


def tab(verdict, outcome, launch_b=False, hash_now="abcdef12", landed=True, run="A"):
    return {"landed": landed, "run_file": run + ".md", "verdict": verdict, "outcome": outcome,
            "launch_b": launch_b, "hash_now": hash_now}


DONE = {"outcome": "x", "proposed_status": "none", "record": "decision.md", "packet": "P-1",
        "tickets": [], "run_files": ["A.md"], "report": "r"}


@unittest.skipUnless(NODE, "node is not installed")
class GateTests(unittest.TestCase):
    def run_wf(self, plan, **args):
        plan = dict(plan, __args=dict({"claim": "paper:lem:x", "ticket": "T-0001"}, **args))
        d = tempfile.mkdtemp(prefix="acad-wf-")
        self.addCleanup(shutil.rmtree, d, True)
        h = os.path.join(d, "h.js")
        with open(h, "w", encoding="utf-8") as fh:
            fh.write(HARNESS)
        p = subprocess.run([NODE, h, SCRIPT, json.dumps(plan)], capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout.strip().splitlines()[-1])
        return out, [c["label"] for c in out["calls"]], out["calls"]

    def test_a_gap_launches_no_b(self):
        out, labels, _ = self.run_wf({"prepare": PREP, "run A": "report",
                                      "table A": tab("GAP", "single-negative"),
                                      "conclude": DONE})
        self.assertEqual(labels, ["prepare", "run A", "table A", "conclude"])
        self.assertIn("run B skipped by design", " ".join(out["result"]["notes"]))

    def test_a_claim_passed_by_an_alias_is_worked_under_its_registry_id(self):
        """#166 (T-2316, T-2263): the pass is opened and hashed under the registry id, so the
        brief, the landing folder and the re-hash take that id too."""
        prep = dict(PREP, claim="paper:prop:x", pass_dir="/lib/reviews/paper/prop-x/2026-10-31-T-0001")
        done = dict(DONE, run_files=["A.md", "B.md", "decision.md"])
        out, labels, calls = self.run_wf({
            "prepare": prep, "run A": "report", "table A": tab("CONFIRMED", "awaiting-b", True),
            "run B": "report", "table B": tab("CONFIRMED", "confirmed", run="B"), "conclude": done},
            claim="paper:cor:x")
        self.assertEqual(labels, ["prepare", "run A", "table A", "run B", "table B", "conclude"])
        for c in calls[1:-1]:
            self.assertNotIn("paper:cor:x", c["prompt"], c["label"])
        self.assertIn("claim: paper:prop:x\n", calls[-1]["prompt"])      # its notes name the alias
        self.assertIn("subject: paper:prop:x", calls[1]["prompt"])
        self.assertIn("hash --claim paper:prop:x", calls[2]["prompt"])
        self.assertEqual(out["result"]["claim"], "paper:prop:x")
        self.assertIn("paper:cor:x is another name of paper:prop:x", " ".join(out["result"]["notes"]))
        self.assertIn("reviews.py resolve paper:cor:x", calls[0]["prompt"])

    def test_a_pass_folder_of_another_id_starts_no_run(self):
        prep = dict(PREP, pass_dir="/lib/reviews/paper/prop-x/2026-10-31-T-0001")
        for claim in ({}, {"claim": ""}, {"claim": "paper:cor:x"}, {"claim": "nonsense"}, {"claim": "s1:X"}):
            out, labels, _ = self.run_wf({"prepare": dict(prep, **claim)}, claim="paper:cor:x")
            self.assertEqual((labels, out["result"]["outcome"]), (["prepare"], "not-started"), claim)
            self.assertIn("reviews.py resolve", out["result"]["reason"])

    def test_an_empty_re_hash_is_asked_again_and_never_read_as_moved(self):
        """#166: a re-hash that returns nothing says nothing of the statement."""
        none = tab("CONFIRMED", "awaiting-b", True, hash_now="")
        done = dict(DONE, run_files=["A.md", "B.md", "decision.md"])
        out, labels, _ = self.run_wf({
            "prepare": PREP, "run A": "report", "table A": none, "table A (hash again)": tab("CONFIRMED", "awaiting-b", True),
            "run B": "report", "table B": tab("CONFIRMED", "confirmed", run="B"), "conclude": done})
        self.assertEqual(labels, ["prepare", "run A", "table A", "table A (hash again)", "run B", "table B", "conclude"])
        # only the hash is taken from the second reading: a landed run is never launched again on it
        out, labels, _ = self.run_wf({
            "prepare": PREP, "run A": "report", "table A": none,
            "table A (hash again)": dict(tab("GAP", "single-negative"), landed=False),
            "run B": "report", "table B": tab("CONFIRMED", "confirmed", run="B"), "conclude": done})
        self.assertEqual(labels, ["prepare", "run A", "table A", "table A (hash again)", "run B", "table B", "conclude"])
        for h in ("", "unknown", "refused: no record"):
            out, labels, _ = self.run_wf({"prepare": PREP, "run A": "report", "table A": none,
                                          "table A (hash again)": dict(none, hash_now=h)})
            self.assertEqual(labels[-1], "table A (hash again)")
            res = out["result"]
            self.assertEqual(res["outcome"], "table-anomaly")
            self.assertNotIn("moved", " ".join(res["notes"]) + res["reason"])
            self.assertIn("B not launched", res["reason"])
            self.assertIn("stays open", res["reason"])
            self.assertIn("reviews.py abandon paper:lem:x " + PREP["pass"], res["reason"])
        # a statement that did move is still said to have moved
        out, labels, _ = self.run_wf({"prepare": PREP, "run A": "report",
                                      "table A": tab("CONFIRMED", "awaiting-b", True, hash_now="99999999"),
                                      "conclude": DONE})
        self.assertIn("statement moved under the review", " ".join(out["result"]["notes"]))

    def test_an_empty_re_hash_after_b_settles_nothing_and_stays_open(self):
        out, labels, _ = self.run_wf({
            "prepare": PREP, "run A": "report", "table A": tab("CONFIRMED", "awaiting-b", True), "run B": "report",
            "table B": tab("CONFIRMED", "settle-dependencies", run="B", hash_now=""),
            "table B (hash again)": tab("CONFIRMED", "settle-dependencies", run="B", hash_now="")})
        self.assertEqual(labels[-1], "table B (hash again)")
        self.assertEqual(out["result"]["outcome"], "table-anomaly")
        self.assertIn("not settled", out["result"]["reason"])

    def test_a_confirmed_launches_b_with_the_identical_brief(self):
        done = dict(DONE, run_files=["A.md", "B.md", "decision.md"])
        out, labels, calls = self.run_wf({
            "prepare": PREP, "run A": "report", "table A": tab("CONFIRMED", "awaiting-b", True),
            "run B": "report", "table B": tab("CONFIRMED", "confirmed", run="B"),
            "conclude": done})
        self.assertEqual(labels, ["prepare", "run A", "table A", "run B", "table B", "conclude"])
        a = next(c for c in calls if c["label"] == "run A")
        b = next(c for c in calls if c["label"] == "run B")
        self.assertEqual(a["agentType"], "expert:rigor-reviewer")
        self.assertEqual(a["prompt"].replace("run: A", "run: B"), b["prompt"])
        self.assertNotIn("CONFIRMED", b["prompt"])        # B is told nothing of A
        self.assertEqual(out["result"]["anomalies"], [])

    def test_a_resumed_pass_concludes_what_landed(self):
        """#89: a rerun of the ticket resumes its open pass: A (GAP) landed on this
        statement is tabled and concluded, not relaunched."""
        prep = dict(PREP, landed=[{"run": "A", "statement_hash": "abcdef12"}])
        out, labels, _ = self.run_wf({"prepare": prep, "table A": tab("GAP", "single-negative"),
                                      "conclude": DONE})
        self.assertEqual(labels, ["prepare", "table A", "conclude"])
        self.assertIn("kept, not relaunched", " ".join(out["result"]["notes"]))

    def test_a_landed_file_on_another_statement_is_never_concluded_on(self):
        """#89 review: prepare listed nothing, but the table reads an older A.md: stop."""
        t = dict(tab("GAP", "single-negative"), run_hash="00000000")
        out, labels, _ = self.run_wf({"prepare": PREP, "run A": "r", "table A": t})
        self.assertEqual(out["result"]["outcome"], "stale-pass")
        self.assertNotIn("conclude", labels)
        self.assertIn("reviews.py abandon", out["result"]["reason"])

    def test_a_resumed_pass_with_b_but_no_a_is_not_resumed(self):
        prep = dict(PREP, landed=[{"run": "B", "statement_hash": "abcdef12"}])
        out, labels, _ = self.run_wf({"prepare": prep})
        self.assertEqual((labels, out["result"]["outcome"]), (["prepare"], "not-started"))

    def test_a_resumed_pass_keeps_its_earlier_files_without_an_anomaly(self):
        prep = dict(PREP, landed=[{"run": "A", "statement_hash": "abcdef12"}])
        done = dict(DONE, run_files=["A.md", "A-2.md", "A-noverdict.md", "decision.md"])
        out, labels, _ = self.run_wf({"prepare": prep, "table A": tab("GAP", "single-negative"),
                                      "conclude": done})
        self.assertEqual(out["result"]["anomalies"], [])

    def test_a_resumed_pass_on_another_statement_is_not_mixed(self):
        prep = dict(PREP, landed=[{"run": "A.md", "statement_hash": "00000000"}])
        out, labels, _ = self.run_wf({"prepare": prep})
        self.assertEqual(labels, ["prepare"])
        self.assertEqual(out["result"]["outcome"], "not-started")
        self.assertIn("reviews.py abandon", out["result"]["reason"])

    def test_a_moved_statement_stops_b(self):
        out, labels, _ = self.run_wf({"prepare": PREP, "run A": "r",
                                      "table A": tab("CONFIRMED", "awaiting-b", True, "ffff0000"),
                                      "conclude": DONE})
        self.assertNotIn("run B", labels)
        self.assertIn("statement moved", " ".join(out["result"]["notes"]))

    def test_a_lost_run_is_not_relaunched_and_an_unlanded_one_is(self):
        # lost on Fable's usage limit: one relaunch on opus; lost again: nothing further
        out, labels, calls = self.run_wf({"prepare": PREP, "run A": None, "cause of run A": HIT_LIMIT,
                                          "run A (opus fallback)": None, "conclude": DONE})
        self.assertEqual(labels, ["prepare", "run A", "cause of run A", "run A (opus fallback)", "conclude"])
        self.assertEqual([calls[1].get("model"), calls[3].get("model")], ["fable", "opus"])
        self.assertIn("run A lost", " ".join(out["result"]["notes"]))
        # lost for any other cause, or an unknown one: not relaunched, and the record says why
        for cause, said in ((HIT_ACCOUNT, "5-hour limit"), (None, "the cause stage returned nothing")):
            out, labels, calls = self.run_wf({"prepare": PREP, "run A": None, "cause of run A": cause,
                                              "conclude": DONE})
            self.assertEqual(labels, ["prepare", "run A", "cause of run A", "conclude"])
            self.assertIn(said, " ".join(out["result"]["notes"]))
            self.assertEqual(out["result"]["model_fallbacks"], [])
        # lost on opus itself: never relaunched
        _o, labels, _ = self.run_wf({"prepare": PREP, "run A": None, "conclude": DONE},
                                    models={"expert:rigor-reviewer": "opus"})
        self.assertEqual(labels, ["prepare", "run A", "conclude"])
        plan = {"prepare": PREP, "run A": "r", "table A": tab("GAP", "x", landed=False),
                "run A (relaunch)": "r", "conclude": DONE}
        # the relaunch is checked by the same table label; the fake gives one answer per
        # label, so an unlanded A twice ends the review as lost after two attempts
        out, labels, _ = self.run_wf(plan)
        self.assertEqual(labels, ["prepare", "run A", "table A", "run A (relaunch)", "table A",
                                  "conclude"])
        self.assertIn("did not land", " ".join(out["result"]["notes"]))

    def test_a_reword_pass_runs_r_alone(self):
        prep = dict(PREP, pass_="", bundle="/s/paper-lem-x-2026-10-31-reword/reword-bundle.md")
        prep["pass"] = "2026-10-31-reword"
        out, labels, calls = self.run_wf({
            "prepare": prep, "run R": "r", "table R": tab("CONFIRMED", "confirmed", True, run="R"),
            "conclude": dict(DONE, run_files=["R.md"])}, mode="reword", base_pass="2026-10-01")
        self.assertEqual(labels, ["prepare", "run R", "table R", "conclude"])
        r = next(c for c in calls if c["label"] == "run R")
        self.assertIn("read the bundle /s/paper-lem-x-2026-10-31-reword/reword-bundle.md first", r["prompt"])
        self.assertIn("run: R", r["prompt"])

    def test_a_reword_bundle_that_is_not_the_passs_own_is_refused(self):
        # #146: two reword passes side by side shared <scratch>/bundle.md, and R read the
        # other statement's; the bundle must be at this claim's and pass's own path
        for bundle in ("/s/bundle.md", "/s/paper-lem-y-2026-10-31-reword/reword-bundle.md",
                       "/s/paper-lem-x-2026-10-30-reword/reword-bundle.md", ""):
            prep = dict(PREP, bundle=bundle)
            prep["pass"] = "2026-10-31-reword"
            out, labels, calls = self.run_wf({"prepare": prep}, mode="reword",
                                             base_pass="2026-10-01")
            self.assertEqual(labels, ["prepare"], bundle)
            self.assertEqual(out["result"]["outcome"], "not-started", bundle)
            self.assertIn("#146", out["result"]["reason"])
        p = calls[0]["prompt"]
        self.assertIn("--out-dir", p)
        self.assertNotIn("<scratch>/bundle.md`", p)

    def test_an_unknown_run_file_is_an_anomaly(self):
        out, _l, _c = self.run_wf({"prepare": PREP, "run A": "r",
                                   "table A": tab("GAP", "single-negative"),
                                   "conclude": dict(DONE, run_files=["A.md", "B.md"])})
        self.assertEqual(out["result"]["anomalies"], ["B.md"])

    def test_the_hash_is_the_engine_hash_of_the_claim(self):
        # T-0464, T-1179: prepare and the table hash the claim through the registry engine
        # (`reviews.py hash --claim`), never a hand-copied extract (`hash --file`), which
        # for s1 records dropped the '## Statement' heading the engine hashes
        _o, _l, calls = self.run_wf({
            "prepare": PREP, "run A": "report", "table A": tab("CONFIRMED", "awaiting-b", True),
            "run B": "report", "table B": tab("CONFIRMED", "confirmed", run="B"),
            "conclude": DONE})
        for label in ("prepare", "table A", "table B"):
            p = next(c for c in calls if c["label"] == label)["prompt"]
            self.assertIn("reviews.py hash --claim paper:lem:x", p, label)
            self.assertNotIn("hash --file", p, label)

    def test_a_reword_pass_hashes_the_new_statement_through_the_engine(self):
        prep = dict(PREP, bundle="/s/paper-lem-x-2026-10-31-reword/reword-bundle.md")
        prep["pass"] = "2026-10-31-reword"
        _o, _l, calls = self.run_wf({
            "prepare": prep, "run R": "r", "table R": tab("CONFIRMED", "confirmed", True, run="R"),
            "conclude": dict(DONE, run_files=["R.md"])}, mode="reword", base_pass="2026-10-01")
        p = next(c for c in calls if c["label"] == "prepare")["prompt"]
        self.assertIn("reviews.py hash --claim paper:lem:x", p)
        t = next(c for c in calls if c["label"] == "table R")["prompt"]
        self.assertIn("reviews.py hash --claim paper:lem:x", t)

    def test_a_malformed_claim_or_pass_is_refused(self):
        out, labels, _ = self.run_wf({}, claim="GEO-3")
        self.assertIn("namespaced registry id", out["error"])
        out, labels, _ = self.run_wf({}, claim="bib:AC24#Prop6.1")       # #172
        self.assertIn("expert:cite", out["error"])
        self.assertEqual(labels, [])
        out, labels, _ = self.run_wf({"prepare": dict(PREP, statement_hash="not in brief")})
        self.assertIn("malformed", out["error"])
        self.assertEqual(labels, ["prepare"])

    def test_not_started_stops_before_any_run(self):
        out, labels, _ = self.run_wf({"prepare": dict(PREP, ok=False, stop_reason="budget")})
        self.assertEqual(labels, ["prepare"])
        self.assertEqual(out["result"]["outcome"], "not-started")


@unittest.skipUnless(NODE, "node is not installed")
class StepsJsonTests(unittest.TestCase):
    """#127 phase 3c: at the pass's start the prepare stage writes the attempt's steps.json
    into the pass folder (``reviews.py steps-json``), and a stepped proof's blind briefs
    carry its step skeleton and ask for the steps: line; A's and B's stay identical."""

    STEPPED = json.dumps({
        "written": "/lib/reviews/nb/LEM-20/2026-10-31-T-0001/steps.json", "kept": False,
        "attempt": "proofs/LEM-20/attempt-2.md", "form": "steps", "level1": ["<1>1", "<1>2"],
        "violations": 0, "reason": "",
        "skeleton": "<1>1 PROVE C1.  BY H1, nb:LEM-7\n<1>2 PROVE C2.  BY C1, nb:LEM-8\n"
                    "items: C1 <- <1>1; C2 <- <1>2"})

    run_wf = GateTests.run_wf

    def test_the_prepare_stage_writes_steps_json(self):
        for mode in ({}, {"mode": "reword", "base_pass": "2026-10-01"}):
            _o, _l, calls = self.run_wf({"prepare": dict(PREP, ok=False, stop_reason="x")},
                                        **mode)
            p = calls[0]["prompt"]
            self.assertIn("reviews.py steps-json paper:lem:x <pass>", p, mode)
            self.assertIn("return its whole output verbatim as steps", p)

    def test_a_stepped_proof_gives_the_skeleton_to_a_and_b(self):
        prep = dict(PREP, steps=self.STEPPED)
        out, labels, calls = self.run_wf({
            "prepare": prep, "run A": "report", "table A": tab("CONFIRMED", "awaiting-b", True),
            "run B": "report", "table B": tab("CONFIRMED", "confirmed", run="B"),
            "conclude": DONE})
        a = next(c for c in calls if c["label"] == "run A")["prompt"]
        b = next(c for c in calls if c["label"] == "run B")["prompt"]
        self.assertIn("The proof is in the step form", a)
        self.assertIn("one word per level-1 step (<1>1, <1>2)", a)
        self.assertIn("Step skeleton (proofs/LEM-20/attempt-2.md):\n<1>1 PROVE C1.  BY H1, "
                      "nb:LEM-7\n<1>2 PROVE C2", a)
        self.assertTrue(a.rstrip().endswith("ticket: T-0001"))      # the ids line stays last
        self.assertEqual(a.replace("run: A", "run: B"), b)
        self.assertEqual(out["result"]["steps"], {
            "file": "/lib/reviews/nb/LEM-20/2026-10-31-T-0001/steps.json", "kept": False,
            "level1": ["<1>1", "<1>2"]})
        self.assertIn("steps.json written in the pass folder: 2 level-1 steps",
                      " ".join(out["result"]["notes"]))

    def test_a_proof_without_steps_keeps_todays_brief(self):
        prose = json.dumps({"written": "", "kept": False, "level1": [], "skeleton": "",
                            "reason": "the attempt a.md is not in the step form: no steps.json"})
        for st in (prose, None, "not json"):
            prep = dict(PREP, steps=st) if st is not None else PREP
            out, _l, calls = self.run_wf({"prepare": prep, "run A": "report",
                                          "table A": tab("GAP", "single-negative"),
                                          "conclude": DONE})
            a = next(c for c in calls if c["label"] == "run A")["prompt"]
            self.assertNotIn("step form", a)
            self.assertNotIn("Step skeleton", a)
            self.assertIsNone(out["result"]["steps"])
        self.assertIn("no JSON object", " ".join(out["result"]["notes"]))

    def test_a_reword_brief_is_unchanged(self):
        prep = dict(PREP, bundle="/s/paper-lem-x-2026-10-31-reword/reword-bundle.md", steps=self.STEPPED)
        prep["pass"] = "2026-10-31-reword"
        _o, _l, calls = self.run_wf({
            "prepare": prep, "run R": "r", "table R": tab("CONFIRMED", "confirmed", run="R"),
            "conclude": dict(DONE, run_files=["R.md"])}, mode="reword", base_pass="2026-10-01")
        r = next(c for c in calls if c["label"] == "run R")["prompt"]
        self.assertNotIn("Step skeleton", r)


@unittest.skipUnless(NODE, "node is not installed")
class FalsifierOnGapTests(unittest.TestCase):
    """The human's design (2026-11-20, revised the same day): a falsifier is triggered by a
    GAP verdict, never a gate between A and B. A GAP of run A (or of B after a CONFIRMED A)
    with no clean falsifier on record for this statement hash and none pending files the
    request, naming the gap, alongside the follow-up repair; it blocks nothing."""
    run_wf = GateTests.run_wf
    A_OK = tab("CONFIRMED", "awaiting-b", True)
    A_GAP = dict(tab("GAP", "single-negative"), blocking_step="Step 3: the lift is not shown to be injective")
    FILED = {"request": "T-0002", "refusal": ""}

    def test_a_confirmed_a_launches_b_at_once_with_no_falsifier_stage(self):
        for f in (NO_FALS, FALS):
            done = dict(DONE, run_files=["A.md", "B.md", "decision.md"])
            out, labels, calls = self.run_wf({"prepare": dict(PREP, falsifier=f), "run A": "r",
                                              "table A": self.A_OK, "run B": "r",
                                              "table B": tab("CONFIRMED", "confirmed", run="B"),
                                              "conclude": done})
            self.assertEqual(labels, ["prepare", "run A", "table A", "run B", "table B", "conclude"], f)
            self.assertNotEqual(out["result"]["outcome"], "awaiting-falsifier")
            self.assertIsNone(out["result"]["falsifier_request"])
            b = next(c for c in calls if c["label"] == "run B")["prompt"]
            self.assertNotIn("falsifier", b.lower())           # B stays blind: the brief as before

    def test_an_a_gap_with_none_on_record_files_the_request_and_concludes(self):
        out, labels, calls = self.run_wf({"prepare": dict(PREP, falsifier=NO_FALS), "run A": "r",
                                          "table A": self.A_GAP, "falsifier": self.FILED,
                                          "conclude": DONE})
        self.assertEqual(labels, ["prepare", "run A", "table A", "falsifier", "conclude"])
        r = out["result"]
        self.assertEqual(r["outcome"], "x")                    # the concluder's outcome, as before
        self.assertEqual(r["falsifier_request"], "T-0002")
        p = next(c for c in calls if c["label"] == "falsifier")["prompt"]
        self.assertIn("tickets_create", p)
        self.assertIn("to researcher@main", p)
        self.assertIn("final_to scientist", p)
        self.assertIn("statement hash abcdef12", p)
        self.assertIn("Step 3: the lift is not shown to be injective", p)   # the request targets the gap
        self.assertIn("never block", p)
        self.assertNotIn("status blocked", p)
        c = calls[-1]["prompt"]
        self.assertIn("T-0002", c)                             # named in the record, beside the repair
        self.assertIn("sections 2-6", c)                       # the conclusion as before
        self.assertIn("blocking step", next(x for x in calls if x["label"] == "table A")["prompt"])

    def test_an_a_gap_with_a_clean_falsifier_on_record_or_one_pending_files_none(self):
        pending = dict(NO_FALS, source="none", request="T-0009", request_status="in-progress",
                       statement_hash="abcdef12")
        unknown = dict(NO_FALS, request="T-0009", request_status="open")
        for f in (FALS, pending, unknown):
            out, labels, _c = self.run_wf({"prepare": dict(PREP, falsifier=f), "run A": "r",
                                           "table A": self.A_GAP, "conclude": DONE})
            self.assertEqual(labels, ["prepare", "run A", "table A", "conclude"], f)
            self.assertIsNone(out["result"]["falsifier_request"])
            self.assertIn("no falsifier request", " ".join(out["result"]["notes"]))

    def test_a_falsifier_that_does_not_count_is_requested_again(self):
        """The clean/hash checks decide whether a request is needed: one on another wording,
        one that has not come back clean, a pending request on another wording."""
        for f in (dict(FALS, statement_hash="00ff00ff"), dict(FALS, statement_hash=""),
                  dict(FALS, found=""), dict(FALS, source="input", on="flat:GEO-9"),
                  dict(NO_FALS, request="T-0009", request_status="open", statement_hash="00ff00ff")):
            out, labels, _c = self.run_wf({"prepare": dict(PREP, falsifier=f), "run A": "r",
                                           "table A": self.A_GAP, "falsifier": self.FILED,
                                           "conclude": DONE})
            self.assertEqual(labels, ["prepare", "run A", "table A", "falsifier", "conclude"], f)

    def test_only_the_humans_own_waiver_line_counts(self):
        """#100: a waiver quoting "- date human: ..." counts; the session's bookkeeping line
        "- date human (via main session): ..." does not, and a falsifier is requested."""
        waiver = dict(NO_FALS, source="waived", statement_hash="abcdef12")
        own = dict(waiver, evidence="- 2026-11-18 human: waive the experiment")
        out, labels, _c = self.run_wf({"prepare": dict(PREP, falsifier=own), "run A": "r",
                                       "table A": self.A_GAP, "conclude": DONE})
        self.assertEqual(labels, ["prepare", "run A", "table A", "conclude"])
        session = dict(waiver, evidence="- 2026-11-18 human (via main session): waive it")
        out, labels, _c = self.run_wf({"prepare": dict(PREP, falsifier=session), "run A": "r",
                                       "table A": self.A_GAP, "falsifier": self.FILED,
                                       "conclude": DONE})
        self.assertEqual(labels, ["prepare", "run A", "table A", "falsifier", "conclude"])
        self.assertIn('via: "human"', " ".join(out["result"]["notes"]))

    def test_a_b_gap_after_a_confirmed_a_files_the_request(self):
        done = dict(DONE, run_files=["A.md", "B.md", "decision.md"])
        out, labels, calls = self.run_wf({"prepare": dict(PREP, falsifier=NO_FALS), "run A": "r",
                                          "table A": self.A_OK, "run B": "r",
                                          "table B": dict(tab("GAP", "disagreement", run="B"), blocking_step="Lemma 2 case b"),
                                          "falsifier": self.FILED, "conclude": done})
        self.assertEqual(labels, ["prepare", "run A", "table A", "run B", "table B", "falsifier", "conclude"])
        self.assertEqual(out["result"]["falsifier_request"], "T-0002")
        self.assertIn("Lemma 2 case b", next(c for c in calls if c["label"] == "falsifier")["prompt"])

    def test_disproved_is_unchanged(self):
        out, labels, _c = self.run_wf({"prepare": dict(PREP, falsifier=NO_FALS), "run A": "r",
                                       "table A": tab("DISPROVED", "disproved"), "conclude": DONE})
        self.assertEqual(labels, ["prepare", "run A", "table A", "conclude"])
        self.assertIsNone(out["result"]["falsifier_request"])

    def test_no_researcher_files_nothing_and_notes_it(self):
        for who in ("human", ""):
            prep = dict(PREP, falsifier=NO_FALS, researcher=who, researcher_why="no rule names one")
            out, labels, _c = self.run_wf({"prepare": prep, "run A": "r", "table A": self.A_GAP, "conclude": DONE})
            self.assertEqual(labels, ["prepare", "run A", "table A", "conclude"], who)
            self.assertIn("no Researcher to ask", " ".join(out["result"]["notes"]))

    def test_without_a_ticket_the_request_is_still_filed(self):
        out, labels, calls = self.run_wf({"prepare": dict(PREP, ticket="none", falsifier=NO_FALS), "run A": "r",
                                          "table A": self.A_GAP, "falsifier": self.FILED, "conclude": DONE},
                                         ticket=None)
        self.assertEqual(labels, ["prepare", "run A", "table A", "falsifier", "conclude"])
        self.assertNotIn("parent", next(c for c in calls if c["label"] == "falsifier")["prompt"].split("refs [")[1][:40])

    def test_a_refused_or_lost_request_is_noted_and_the_pass_concludes(self):
        for ans, word in (({"request": "", "refusal": "chain: not a liaison"}, "not a liaison"),
                          (None, "returned nothing")):
            out, labels, _c = self.run_wf({"prepare": dict(PREP, falsifier=NO_FALS), "run A": "r",
                                           "table A": self.A_GAP, "falsifier": ans, "conclude": DONE})
            self.assertEqual(labels[-1], "conclude")
            self.assertIsNone(out["result"]["falsifier_request"])
            self.assertIn(word, " ".join(out["result"]["notes"]))

    def test_a_counterexample_on_record_still_concludes_without_b_or_a_status(self):
        f = {"source": "ticket", "on": "T-0002", "evidence": "T-0002 delivered: lab:x-search found EX-L3",
             "found": "counterexample", "request": "T-0002", "request_status": "delivered",
             "statement_hash": "abcdef12"}
        out, labels, calls = self.run_wf({"prepare": dict(PREP, falsifier=f), "run A": "r", "table A": self.A_OK,
                                          "conclude": dict(DONE, outcome="falsifier-counterexample")})
        self.assertEqual(labels, ["prepare", "run A", "table A", "conclude"])
        r = out["result"]
        self.assertEqual(r["outcome"], "falsifier-counterexample")
        p = calls[-1]["prompt"]
        self.assertIn("found EX-L3", p)
        self.assertIn("never claims_propose_status", p)
        self.assertIn("kind decision", p)
        self.assertIn("to human", p)
        self.assertNotIn("kind prove", p)

    def test_a_status_proposed_on_a_counterexample_is_an_anomaly(self):
        f = dict(FALS, found="counterexample")
        out, _l, _c = self.run_wf({"prepare": dict(PREP, falsifier=f), "run A": "r",
                                   "table A": self.A_OK, "conclude": dict(DONE, proposed_status="proved")})
        self.assertEqual(out["result"]["outcome"], "falsifier-counterexample")
        self.assertIn("ANOMALY", " ".join(out["result"]["notes"]))

    def test_a_reword_pass_spends_no_falsifier(self):
        prep = dict(PREP, falsifier=NO_FALS, bundle="/s/paper-lem-x-2026-10-31-reword/reword-bundle.md")
        prep["pass"] = "2026-10-31-reword"
        _o, labels, _ = self.run_wf({"prepare": prep, "run R": "r", "table R": tab("GAP", "gap", run="R"),
                                     "conclude": dict(DONE, run_files=["R.md"])}, mode="reword", base_pass="2026-10-01")
        self.assertEqual(labels, ["prepare", "run R", "table R", "conclude"])

    def test_the_prepare_stage_is_asked_for_the_falsifier_and_a_pending_request(self):
        _o, _l, calls = self.run_wf({"prepare": dict(PREP, falsifier=FALS), "run A": "r",
                                     "table A": tab("GAP", "single-negative"), "conclude": DONE})
        p = calls[0]["prompt"]
        self.assertIn("falsifier", p)
        self.assertIn("waived", p)
        self.assertIn("Falsifier for paper:lem:x", p)
        self.assertNotIn("awaiting its falsifier", p)


@unittest.skipUnless(NODE, "node is not installed")
class AmendAfterATests(unittest.TestCase):
    """The human's design (2026-11-20): A CONFIRMED with a suggested dependency pauses the
    pass; the producer adds it (a prove ticket, mode repair); on the rerun B reviews the
    amended proof in amend mode, told the suggestion only."""
    run_wf = GateTests.run_wf
    A_SUG = dict(tab("CONFIRMED", "awaiting-amendment", False), add_dependency=["paper:lem:lift"])
    FILED = {"request": "T-0003", "blocked": True, "waiting_on": ["T-0003"], "refusal": ""}
    NO_AM = {"request": "", "request_status": "", "attempt": ""}
    DONE_AM = {"request": "T-0003", "request_status": "delivered",
               "attempt": "proofs/lem-x/attempt-3.md",
               "reviewed_attempt": "proofs/lem-x/attempt-2.md"}
    LANDED_A = [{"run": "A", "statement_hash": "abcdef12"}]
    BUNDLE = {"bundle": "/lib/scratch/paper-lem-x-2026-10-31-T-0001/amend-bundle.md", "refusal": ""}

    def test_a_suggestion_files_the_repair_and_blocks_the_ticket_instead_of_b(self):
        am = dict(self.NO_AM, attempt="proofs/lem-x/attempt-2.md")     # the attempt A reviews
        out, labels, calls = self.run_wf({"prepare": dict(PREP, amendment=am), "run A": "r",
                                          "table A": self.A_SUG, "amendment": self.FILED})
        self.assertEqual(labels, ["prepare", "run A", "table A", "amendment"])
        self.assertIn("run A reviewed proofs/lem-x/attempt-2.md", calls[-1]["prompt"])
        r = out["result"]
        self.assertEqual(r["outcome"], "awaiting-amendment")
        self.assertEqual(r["amendment_request"], "T-0003")
        self.assertEqual(r["add_dependency"], ["paper:lem:lift"])
        self.assertIn("stays open", r["reason"])
        stage = calls[-1]
        self.assertEqual(stage["agentType"], "expert:review-chair")
        for want in ("tickets_create", "kind prove", "mode repair", "paper:lem:lift",
                     "depends_on", "blocked", "waiting_on", "T-0001"):
            self.assertIn(want, stage["prompt"])
        self.assertNotIn("run B", labels)

    def test_a_placeholder_attempt_is_no_record_and_no_attempt_files_no_repair(self):
        """Second look at 7044d82: '(no attempt reported)' always 'differed' from the current
        attempt; and a repair asked for with no attempt on record cannot be checked."""
        am = dict(self.DONE_AM, reviewed_attempt="(no attempt reported)")
        prep = dict(PREP, amendment=am, landed=self.LANDED_A, inputs=["paper:lem:lift"])
        out, labels, calls = self.run_wf({"prepare": prep, "table A": self.A_SUG,
                                          "amendment": [{"request": "", "blocked": True, "waiting_on": ["human"], "refusal": ""}]})
        self.assertNotIn("run B", labels)
        self.assertIn("did not record the attempt run A reviewed", " ".join(out["result"]["notes"]) + out["result"].get("reason", ""))
        prep = dict(PREP, amendment=dict(self.NO_AM, attempt=""))
        out, labels, calls = self.run_wf({"prepare": prep, "run A": "r", "table A": self.A_SUG,
                                          "amendment": [{"request": "", "blocked": True, "waiting_on": ["human"], "refusal": ""}]})
        amend = next(c for c in calls if c["label"] == "amendment")["prompt"]
        self.assertIn("file nothing", amend)
        self.assertIn("is not on record", amend)

    def test_a_pending_amendment_is_waited_on_not_filed_again(self):
        am = dict(self.NO_AM, request="T-0003", request_status="open")
        prep = dict(PREP, amendment=am, landed=self.LANDED_A)
        out, labels, calls = self.run_wf({"prepare": prep, "table A": self.A_SUG, "amendment": self.FILED})
        self.assertEqual(labels, ["prepare", "table A", "amendment"])
        self.assertEqual(out["result"]["outcome"], "awaiting-amendment")
        self.assertIn("file nothing", calls[-1]["prompt"])

    def test_a_rerun_after_the_amendment_launches_b_in_amend_mode(self):
        prep = dict(PREP, amendment=self.DONE_AM, landed=self.LANDED_A, inputs=["paper:lem:lift"])
        done = dict(DONE, run_files=["A.md", "B.md", "decision.md"])
        out, labels, calls = self.run_wf({"prepare": prep, "table A": self.A_SUG,
                                          "amend-brief": self.BUNDLE, "run B": "r",
                                          "table B": tab("CONFIRMED", "confirmed-modulo", run="B"),
                                          "conclude": done})
        self.assertEqual(labels, ["prepare", "table A", "amend-brief", "run B", "table B", "conclude"])
        brief = next(c for c in calls if c["label"] == "amend-brief")["prompt"]
        self.assertIn("reviews.py amend-brief", brief)
        self.assertIn("proofs/lem-x/attempt-3.md", brief)
        b = next(c for c in calls if c["label"] == "run B")["prompt"]
        self.assertIn("amend mode", b)
        self.assertIn(self.BUNDLE["bundle"], b)
        self.assertIn("run: B", b)
        self.assertNotIn("CONFIRMED", b)                 # told the suggestion only, via the bundle
        tb = next(c for c in calls if c["label"] == "table B")["prompt"]
        self.assertIn("A.md", tb)                        # the amend B is tabled against A
        self.assertIn("mode amend", calls[-1]["prompt"])
        self.assertEqual(out["result"]["anomalies"], [])

    def test_an_amend_bundle_off_its_per_pass_path_launches_no_b(self):
        # #146: the amend bundle too is the pass's own file (amend-brief --out-dir)
        prep = dict(PREP, amendment=self.DONE_AM, landed=self.LANDED_A, inputs=["paper:lem:lift"])
        out, labels, calls = self.run_wf({"prepare": prep, "table A": self.A_SUG,
                                          "amend-brief": {"bundle": "/lib/scratch/bundle.md",
                                                          "refusal": ""}})
        self.assertEqual(labels, ["prepare", "table A", "amend-brief"])
        self.assertEqual(out["result"]["outcome"], "awaiting-amendment")
        self.assertIn("#146", out["result"]["reason"])
        self.assertIn("--out-dir", calls[-1]["prompt"])

    def test_an_amendment_that_does_not_list_the_dependency_is_not_taken(self):
        prep = dict(PREP, amendment=self.DONE_AM, landed=self.LANDED_A, inputs=["paper:lem:other"])
        out, labels, calls = self.run_wf({"prepare": prep, "table A": self.A_SUG, "amendment": self.FILED})
        self.assertEqual(labels, ["prepare", "table A", "amendment"])
        self.assertEqual(out["result"]["outcome"], "awaiting-amendment")
        self.assertIn("paper:lem:lift", " ".join(out["result"]["notes"]))

    def test_an_item_suggested_is_declared_by_its_record(self):
        """#201: depends_on names records only, so s1:GEO-140#C1 was never found there and the
        amended proof was not recognised."""
        for dep, have, amended in (("s1:GEO-140#C1", "s1:GEO-140", True),
                                   ("s1:GEO-140#C1", "s1:GEO-140#C1", True),
                                   ("s1:GEO-140#C1", "s1:GEO-141", False),
                                   ("bib:LMW16#Thm11", "bib:LMW16", False)):
            sug = dict(self.A_SUG, add_dependency=[dep])
            out, labels, calls = self.run_wf({"prepare": dict(PREP, amendment=self.DONE_AM, landed=self.LANDED_A, inputs=[have]),
                                              "table A": sug, "amendment": self.FILED,
                                              "amend-brief": {"bundle": "", "refusal": "x"}})
            self.assertEqual("amend-brief" in labels, amended, (dep, have, labels))
        prep = dict(PREP, amendment=dict(self.NO_AM, attempt="proofs/lem-x/attempt-2.md"))
        out, labels, calls = self.run_wf({"prepare": prep, "run A": "r", "table A": sug, "amendment": self.FILED})
        self.assertIn("an item ns:id#C1 as its record", calls[-1]["prompt"])

    def test_a_refused_follow_up_is_reported(self):
        """#198, #201: the stage had no field for one, and it went unsaid."""
        plan = {"prepare": PREP, "run A": "r", "table A": tab("GAP", "gap")}
        out, _l, calls = self.run_wf(dict(plan, conclude=dict(DONE, refusals=["Repair paper:lem:x: refused: a prove ticket says ..."])))
        self.assertEqual(len(out["result"]["refusals"]), 1)
        self.assertIn("ANOMALY: a follow-up ticket was refused", " ".join(out["result"]["notes"]))
        p = next(c for c in calls if c["label"] == "conclude")
        self.assertIn("refusals", p["prompt"])
        out, _l, _c = self.run_wf(dict(plan, conclude=DONE))
        self.assertEqual(out["result"]["refusals"], [])

    def test_no_falsifier_stage_comes_before_the_amendment(self):
        am = dict(self.NO_AM, attempt="proofs/lem-x/attempt-2.md")
        out, labels, _ = self.run_wf({"prepare": dict(PREP, falsifier=NO_FALS, amendment=am),
                                      "run A": "r", "table A": self.A_SUG, "amendment": self.FILED})
        self.assertEqual(labels, ["prepare", "run A", "table A", "amendment"])
        self.assertEqual(out["result"]["outcome"], "awaiting-amendment")

    def test_a_landed_amend_b_is_tabled_not_rebriefed(self):
        prep = dict(PREP, amendment=self.DONE_AM, inputs=["paper:lem:lift"],
                    landed=self.LANDED_A + [{"run": "B", "statement_hash": "abcdef12"}])
        _o, labels, _ = self.run_wf({"prepare": prep, "table A": self.A_SUG,
                                     "table B": tab("CONFIRMED", "confirmed-modulo", run="B"),
                                     "conclude": dict(DONE, run_files=["A.md", "B.md"])})
        self.assertEqual(labels, ["prepare", "table A", "table B", "conclude"])

    def _not_done(self, am, inputs=("paper:lem:lift",), a_tab=None):
        prep = dict(PREP, amendment=dict(self.DONE_AM, **am), landed=self.LANDED_A,
                    inputs=list(inputs))
        out, labels, calls = self.run_wf({"prepare": prep, "table A": a_tab or self.A_SUG,
                                          "amendment": self.FILED})
        self.assertEqual(labels, ["prepare", "table A", "amendment"], out)
        self.assertEqual(out["result"]["outcome"], "awaiting-amendment")
        return out, calls[-1]["prompt"]

    def test_no_b_without_a_repair_this_pass_filed(self):
        """Review fix 3: the dependencies being declared already is not the amendment."""
        _o, p = self._not_done({"request": "", "request_status": ""})
        self.assertIn("tickets_create", p)

    def test_no_b_when_the_repair_did_not_end_delivered_or_closed(self):
        _o, p = self._not_done({"request_status": "rejected"})
        self.assertIn("human", p)
        self.assertIn("rejected", p)

    def test_no_b_when_the_attempt_is_the_one_a_reviewed(self):
        _o, p = self._not_done({"attempt": "proofs/lem-x/attempt-2.md"})
        self.assertIn("human", p)
        self.assertIn("attempt", p)
        _o, p = self._not_done({"reviewed_attempt": ""})
        self.assertIn("human", p)

    def test_the_pinpoint_counts(self):
        sug = dict(self.A_SUG, add_dependency=["bib:LMW16#Thm11"])
        out, _p = self._not_done({}, inputs=["bib:LMW16"], a_tab=sug)
        self.assertIn("bib:LMW16#Thm11", " ".join(out["result"]["notes"]))
        out, _p = self._not_done({}, inputs=["LMW16#Thm11"], a_tab=sug)    # the namespace counts too
        prep = dict(PREP, amendment=self.DONE_AM, landed=self.LANDED_A, inputs=["bib:LMW16#Thm-11"])
        _o, labels, _ = self.run_wf({"prepare": prep, "table A": sug, "amend-brief": self.BUNDLE,
                                     "run B": "r", "table B": tab("CONFIRMED", "confirmed-modulo", run="B"),
                                     "conclude": dict(DONE, run_files=["A.md", "B.md"])})
        self.assertIn("run B", labels)                   # canonical spelling: Thm-11 == Thm11

    def test_a_pinpoint_with_items_is_compared_in_one_spelling(self):
        """#168: depKey spells a pinpoint's items as decision_table.canon_input does."""
        sug = dict(self.A_SUG, add_dependency=["bib:Ha02#Prop1.40(a)-(c)"])
        for have in ("bib:Ha02#Prop. 1.40 (a)-(c)", "bib:Ha02#Prop 1.40 (a)--(c)",
                     "bib:Ha02#Prop1.40(a) \u2013 (c)"):
            prep = dict(PREP, amendment=self.DONE_AM, landed=self.LANDED_A, inputs=[have])
            _o, labels, _ = self.run_wf({"prepare": prep, "table A": sug, "amend-brief": self.BUNDLE,
                                         "run B": "r", "table B": tab("CONFIRMED", "confirmed-modulo", run="B"),
                                         "conclude": dict(DONE, run_files=["A.md", "B.md"])})
            self.assertIn("run B", labels, have)
        self._not_done({}, inputs=["bib:Ha02#Prop1.40(a)"], a_tab=sug)

    def test_the_repair_ask_records_the_attempt_and_the_verify_marker(self):
        am = dict(self.NO_AM, attempt="proofs/lem-x/attempt-2.md")
        _o, _l, calls = self.run_wf({"prepare": dict(PREP, amendment=am), "run A": "r",
                                     "table A": self.A_SUG, "amendment": self.FILED})
        p = calls[-1]["prompt"]
        self.assertIn("amendment for verify T-0001 pass 2026-10-31-T-0001", p)
        self.assertIn("run A reviewed proofs/lem-x/attempt-2.md", p)
        self.assertIn("no verify ticket", p)

    def test_the_table_decides_amending_not_the_verdict_alone(self):
        """Review fix 6 (and 5): a CONFIRMED A whose suggestion the table refused is not an
        amend pass."""
        t = dict(tab("CONFIRMED", "single-negative", False), add_dependency=["a lemma in words"])
        out, labels, _ = self.run_wf({"prepare": dict(PREP, amendment=self.NO_AM), "run A": "r",
                                      "table A": t, "conclude": DONE})
        self.assertEqual(labels, ["prepare", "run A", "table A", "conclude"])
        t = dict(tab("CONFIRMED", "awaiting-amendment", False), add_dependency=[])
        out, labels, _ = self.run_wf({"prepare": dict(PREP, amendment=self.NO_AM), "run A": "r",
                                      "table A": t, "conclude": DONE})
        self.assertEqual(labels, ["prepare", "run A", "table A", "conclude"])
        self.assertTrue(any("ANOMALY" in n for n in out["result"]["notes"]), out["result"]["notes"])

    def test_awaiting_b_with_a_suggestion_stops_instead_of_launching_b_blind(self):
        """#182 (T-2692), #171, #169, #165: a table that says awaiting-b, launch_b, and still
        reports an add_dependency contradicts itself: no blind B, no conclusion."""
        t = dict(tab("CONFIRMED", "awaiting-b", True), add_dependency=["paper:cor:completion-topology"])
        am = dict(self.NO_AM, attempt="proofs/lem-x/attempt-2.md")
        for prep in (dict(PREP, amendment=am), dict(PREP, amendment=am, landed=self.LANDED_A)):
            out, labels, _ = self.run_wf({"prepare": prep, "run A": "r", "table A": t})
            self.assertEqual(labels[-1], "table A")
            r = out["result"]
            self.assertEqual(r["outcome"], "table-anomaly")
            self.assertEqual(r["add_dependency"], ["paper:cor:completion-topology"])
            self.assertIn("paper:cor:completion-topology", r["reason"])
            self.assertTrue(any("ANOMALY" in n for n in r["notes"]), r["notes"])

    def test_a_resumed_blind_b_is_not_called_an_amend_run(self):
        """Review of 29f61e2: a structured pass of before #182 resumed with its blind B
        landed. Nothing was amended, so neither the notes nor the concluder may say so."""
        prep = dict(PREP, amendment=self.NO_AM,
                    landed=self.LANDED_A + [{"run": "B", "statement_hash": "abcdef12"}])
        out, labels, calls = self.run_wf({
            "prepare": prep, "table A": self.A_SUG,
            "table B": tab("CONFIRMED", "invalid-amend", run="B"),
            "conclude": dict(DONE, run_files=["A.md", "B.md"])})
        self.assertEqual(labels, ["prepare", "table A", "table B", "conclude"])
        self.assertNotIn("the producer added", " ".join(out["result"]["notes"]))
        self.assertNotIn("reviewed the proof amended", calls[-1]["prompt"])

    def _landed_b(self, am, tab_b):
        prep = dict(PREP, amendment=am, inputs=["paper:lem:lift"],
                    landed=self.LANDED_A + [{"run": "B", "statement_hash": "abcdef12"}])
        out, _l, calls = self.run_wf({"prepare": prep, "table A": self.A_SUG, "table B": tab_b,
                                      "conclude": dict(DONE, run_files=["A.md", "B.md"])})
        return (" ".join(out["result"]["notes"]), out["result"]["runs"][-1],
                {c["label"]: c["prompt"] for c in calls})

    def test_a_resumed_blind_bs_suggestion_is_filed_or_named(self):
        blind = tab("CONFIRMED", "invalid-amend", run="B")
        notes, run, p = self._landed_b(self.NO_AM, blind)
        self.assertEqual(run["mode"], "blind")
        self.assertIn("blind run", notes)
        self.assertIn("paper:lem:lift", p["conclude"])
        self.assertIn("File the table's add-dependency item", p["conclude"])
        self.assertIn("never claims_propose_status", p["conclude"])
        self.assertNotIn("an amend run, mode amend", p["table B"])
        self.assertIn("run_mode", p["table B"])
        # a repair of it still out is named, not filed twice
        notes, _r, p = self._landed_b(dict(self.DONE_AM, request_status="open"), blind)
        self.assertIn(self.DONE_AM["request"], notes)
        self.assertIn("do not file it again", p["conclude"])

    def test_a_resumed_amend_b_is_still_called_one(self):
        for outcome in ("confirmed-modulo", "invalid-amend"):
            notes, run, p = self._landed_b(
                self.DONE_AM, dict(tab("CONFIRMED", outcome, run="B"), run_mode="amend"))
            self.assertEqual(run["mode"], "amend")
            self.assertIn("amend pass", notes)
            self.assertIn("reviewed the proof amended", p["conclude"])

    # review of 9ead4be: what is left of the landed-B description.

    def test_a_resumed_amend_b_whose_mode_was_not_reported_is_not_called_blind(self):
        """run_mode is optional in the table stage's schema, and an absent one reads as blind:
        a true amend B that is invalid-amend for another reason (amended_with, a further
        suggestion) is then recorded as blind. Either the schema requires it, or an absent
        one claims nothing."""
        with open(SCRIPT, encoding="utf-8") as fh:
            src = fh.read()
        required = src.split("const TABLE = {", 1)[1].split("\n  required: [", 1)[1].split("]", 1)[0]
        if "'run_mode'" in required:
            return
        _notes, run, p = self._landed_b(self.DONE_AM, tab("CONFIRMED", "invalid-amend", run="B"))
        self.assertNotEqual(run["mode"], "blind")
        self.assertNotIn("a blind run on the proof without it", p["conclude"])

    def test_a_resumed_blind_b_that_is_disproved_or_degraded_is_not_called_an_amend_run(self):
        """The table says disproved / degraded before it says invalid-amend; B's file still
        has no mode line, so nobody may record that it reviewed the amended proof
        (conclude.md 1b: "never call B an amend run")."""
        for verdict, outcome in (("DISPROVED", "disproved"), ("PLAUSIBLE", "degraded")):
            with self.subTest(outcome=outcome):
                notes, run, p = self._landed_b(
                    self.NO_AM, dict(tab(verdict, outcome, run="B"), run_mode=""))
                self.assertNotEqual(run["mode"], "amend")
                self.assertNotIn("tabled as its amend run", notes)
                self.assertNotIn("reviewed the proof amended", p["conclude"])

    def test_a_resumed_blind_b_that_is_disproved_or_degraded_names_the_suggestion(self):
        """The table files no add-dependency item then, so the concluder names it."""
        for verdict, outcome in (("DISPROVED", "disproved"), ("PLAUSIBLE", "degraded")):
            with self.subTest(outcome=outcome):
                b = dict(tab(verdict, outcome, run="B"), run_mode="")
                notes, run, p = self._landed_b(self.NO_AM, b)
                self.assertEqual(run["mode"], "blind")
                self.assertIn("the table gives " + outcome, p["conclude"])
                self.assertIn("name A's suggestion in the packet's Decisions needed", p["conclude"])
                self.assertNotIn("File the table's add-dependency item", p["conclude"])
                self.assertEqual("counterexample" in p["conclude"].split("Then: ")[0],
                                 outcome == "disproved")
                self.assertEqual("Do not relaunch B blind" in p["conclude"], outcome == "degraded")
                notes, _r, p = self._landed_b(dict(self.DONE_AM, request_status="open"), b)
                self.assertIn(self.DONE_AM["request"], notes)
                self.assertIn("do not file it again", p["conclude"])
                # a true amend B with that outcome is an amend run
                _n, run, p = self._landed_b(self.DONE_AM, dict(b, run_mode="amend"))
                self.assertEqual(run["mode"], "amend")
                self.assertIn("reviewed the proof amended", p["conclude"])

    def test_dep_key_and_canon_input_agree_on_pinpoint_items(self):
        """#168: verify.js depKey and decision_table.canon_input, one shared list and every
        pairing of its parts (bib inputs, where canon_input touches the pinpoint only)."""
        import itertools
        import decision_table as dt
        parts = ["Prop", "Prop.", "Thm ", "item", "\u00a7", "1.40", " ", "  ", ".", "-",
                 "--", "\u2013", "(a)", "(iii)", "(1)", "(ab)", "(a\u2032)", "for", "x"]
        items = ["bib:K#" + "".join(p) for p in itertools.product(parts, repeat=3)]
        items += ["bib:K#Prop. 1.40 (a)-(c)", "bib:K#Theorem 2.6 (1)\u2013(3)",
                  "bib:K#\u00a71.3 Exercise 23", "bib:K#Prop-1.40 (a) \u2013 (c)",
                  "paper:lem:x2#item 2 (b)", "bib:K#Thm 2.6 (T-1144)"]
        with open(SCRIPT, encoding="utf-8") as fh:
            src = fh.read()
        code = src[src.index("const PIN_GLUE"):src.index("const REPAIR_DONE")] + (
            "const L = JSON.parse(require('fs').readFileSync(0, 'utf8'))\n"
            "process.stdout.write(JSON.stringify(L.map(depKey)))\n")
        p = subprocess.run([NODE, "-e", code], input=json.dumps(items), capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        want = [dt.canon_input(i, "", lambda _q: None) for i in items]
        self.assertEqual([(i, w, j) for i, w, j in zip(items, want, json.loads(p.stdout))
                          if w != j][:5], [])

    def test_the_prepare_stage_is_asked_for_the_amendment(self):
        _o, _l, calls = self.run_wf({"prepare": PREP, "run A": "r",
                                     "table A": tab("GAP", "single-negative"), "conclude": DONE})
        self.assertIn("amendment", calls[0]["prompt"])
        tab_a = next(c for c in calls if c["label"] == "table A")["prompt"]
        self.assertIn("add_dependency", tab_a)


def snap(reviewed_hash="1111aaaa2222bbbb", current_hash=None, **kw):
    """`reviews.py snapshot`'s output (#176), as the prepare stage returns it verbatim."""
    cur = current_hash or reviewed_hash
    s = {"tex": True, "written": "/lib/reviews/paper/lem-x/2026-10-31-T-0001/attempt.json",
         "kept": False, "attested": "", "has_proof": True,
         "reviewed": "sections/a.tex lines 3-5, proof lines 6-9 (proof hash %s)" % reviewed_hash
         if reviewed_hash else "",
         "reviewed_hash": reviewed_hash,
         "current": "sections/a.tex lines 3-5, proof lines 6-11 (proof hash %s)" % cur,
         "current_hash": cur, "changed": bool(reviewed_hash) and cur != reviewed_hash,
         "reason": ""}
    s.update(kw)
    return json.dumps(s)


@unittest.skipUnless(NODE, "node is not installed")
class AmendPaperStatementTests(unittest.TestCase):
    """#176 (T-2570): a paper statement has no attempt file, so the pass records the tex
    proof run A reviewed (reviews.py snapshot, attempt.json) and the amendment counts when
    that proof's hash changed; where nothing is on record, the human is offered only what
    can succeed."""
    run_wf = GateTests.run_wf
    A_SUG = AmendAfterATests.A_SUG
    FILED = AmendAfterATests.FILED
    BUNDLE = AmendAfterATests.BUNDLE
    LANDED_A = AmendAfterATests.LANDED_A
    NO_AM = {"request": "", "request_status": "", "attempt": "", "reviewed_attempt": ""}
    BACK = {"request": "T-0003", "request_status": "delivered", "attempt": "",
            "reviewed_attempt": ""}
    HUMAN = {"request": "", "blocked": True, "waiting_on": ["human"], "refusal": ""}

    def test_the_prepare_stage_is_asked_for_the_snapshot(self):
        _o, _l, calls = self.run_wf({"prepare": dict(PREP, snapshot=snap()), "run A": "r",
                                     "table A": tab("GAP", "single-negative"), "conclude": DONE})
        self.assertIn("reviews.py snapshot paper:lem:x", calls[0]["prompt"])

    def test_the_snapshot_is_the_attempt_the_repair_records(self):
        prep = dict(PREP, amendment=self.NO_AM, snapshot=snap())
        out, labels, calls = self.run_wf({"prepare": prep, "run A": "r",
                                          "table A": self.A_SUG, "amendment": self.FILED})
        self.assertEqual(labels, ["prepare", "run A", "table A", "amendment"])
        p = calls[-1]["prompt"]
        self.assertIn("tickets_create", p)
        self.assertNotIn("not on record", p)
        self.assertIn("run A reviewed sections/a.tex lines 3-5, proof lines 6-9 "
                      "(proof hash 1111aaaa2222bbbb)", p)
        self.assertIn("sections/a.tex", p.split("ask (an edit already decided")[1])   # amend the tex proof
        self.assertEqual(out["result"]["amendment_request"], "T-0003")

    def test_a_changed_tex_proof_with_the_dependency_launches_the_amend_b(self):
        prep = dict(PREP, amendment=self.BACK, landed=self.LANDED_A, inputs=["paper:lem:lift"],
                    snapshot=snap(current_hash="3333cccc4444dddd", kept=True))
        done = dict(DONE, run_files=["A.md", "B.md", "decision.md"])
        out, labels, calls = self.run_wf({"prepare": prep, "table A": self.A_SUG,
                                          "amend-brief": self.BUNDLE, "run B": "r",
                                          "table B": tab("CONFIRMED", "confirmed-modulo", run="B"),
                                          "conclude": done})
        self.assertEqual(labels, ["prepare", "table A", "amend-brief", "run B", "table B", "conclude"])
        brief = next(c for c in calls if c["label"] == "amend-brief")["prompt"]
        self.assertIn("proof hash 3333cccc4444dddd", brief)      # the amended proof, now
        self.assertEqual(out["result"]["anomalies"], [])

    def test_an_unchanged_tex_proof_is_not_the_amendment(self):
        prep = dict(PREP, amendment=self.BACK, landed=self.LANDED_A, inputs=["paper:lem:lift"],
                    snapshot=snap(kept=True))
        out, labels, calls = self.run_wf({"prepare": prep, "table A": self.A_SUG,
                                          "amendment": self.HUMAN})
        self.assertEqual(labels, ["prepare", "table A", "amendment"])
        p = calls[-1]["prompt"]
        self.assertIn("is the one run A reviewed", p)
        self.assertIn("another repair", p)
        self.assertIn("wait for the Author to land the amended proof, then rerun T-0001 "
                      "(the pass resumes)", p)                         # review 3
        self.assertNotIn("did not record", p)

    def test_no_snapshot_on_record_offers_only_what_can_succeed(self):
        """T-2570, T-2580: a pass opened before #176 (A landed, no snapshot)."""
        none = snap(reviewed_hash="", current_hash="3333cccc4444dddd",
                    written="", reason="run(s) A.md landed ... not on record")
        prep = dict(PREP, amendment=self.NO_AM, landed=self.LANDED_A, snapshot=none)
        _o, labels, calls = self.run_wf({"prepare": prep, "table A": self.A_SUG,
                                         "amendment": self.HUMAN})
        p = calls[-1]["prompt"]
        self.assertIn("file nothing", p)
        self.assertIn("is not on record", p)
        self.assertNotIn("record it and rerun", p)
        self.assertIn("reviews.py snapshot paper:lem:x 2026-10-31-T-0001 --attest", p)
        self.assertIn("fresh pass", p)
        reason = p.split('reason "', 1)[1].rsplit('".', 1)[0]
        self.assertNotIn('"', reason)                  # no quotes nested in the block reason
        # no proof follows the statement now: an attestation could record none
        noproof = dict(prep, snapshot=snap(reviewed_hash="", current_hash="3333cccc4444dddd",
                                           written="", has_proof=False))
        _o, _l, calls = self.run_wf({"prepare": noproof, "table A": self.A_SUG,
                                     "amendment": self.HUMAN})
        self.assertNotIn("--attest", calls[-1]["prompt"])
        self.assertIn("fresh pass", calls[-1]["prompt"])
        # the repair came back, but nothing records what A reviewed: a fresh pass only
        prep = dict(prep, amendment=self.BACK, inputs=["paper:lem:lift"])
        _o, labels, calls = self.run_wf({"prepare": prep, "table A": self.A_SUG,
                                         "amendment": self.HUMAN})
        self.assertNotIn("run B", labels)
        p = calls[-1]["prompt"]
        self.assertIn("did not record the attempt run A reviewed", p)
        self.assertNotIn("another repair", p)
        self.assertNotIn("--attest", p)       # the proof was repaired: no attestation now
        self.assertIn("fresh pass", p)

    def test_a_statement_with_no_proof_environment_is_told_so_and_offered_a_fresh_pass(self):
        """#164 (T-2268, paper:defn:geodesic): a definition has no proof to amend: a repair
        of its text rewords it, one of its depends_on alone is not an amendment. No repair
        is filed, and the human is not told of a missing record or an attestation."""
        why = "no proof environment follows the statement: the snapshot holds the statement alone"
        for prep in (dict(PREP, amendment=self.NO_AM, snapshot=snap(has_proof=False, reason=why)),
                     dict(PREP, amendment=self.BACK, landed=self.LANDED_A, inputs=["paper:lem:lift"],
                          snapshot=snap(has_proof=False, reason=why, kept=True))):
            out, labels, calls = self.run_wf({"prepare": prep, "run A": "r", "table A": self.A_SUG,
                                              "amendment": self.HUMAN})
            self.assertEqual(labels[-1], "amendment")
            p = calls[-1]["prompt"]
            self.assertIn("file nothing", p.lower())
            reason = p.split('reason "', 1)[1].rsplit('".', 1)[0]
            self.assertIn("has no proof environment", reason)
            self.assertIn("fresh pass", reason)
            self.assertIn("depends_on", reason)
            self.assertNotIn("not on record", reason)
            self.assertNotIn("did not record", reason)
            self.assertNotIn("added to the proof", reason)
            self.assertNotIn("--attest", p)
            self.assertNotIn("another repair", p)

    def test_a_notebook_claim_without_an_attempt_is_offered_a_fresh_pass_only(self):
        prep = dict(PREP, amendment=self.NO_AM)
        _o, _l, calls = self.run_wf({"prepare": prep, "run A": "r", "table A": self.A_SUG,
                                     "amendment": self.HUMAN})
        p = calls[-1]["prompt"]
        self.assertIn("is not on record", p)
        self.assertNotIn("record it and rerun", p)
        self.assertNotIn("--attest", p)
        self.assertIn("fresh pass", p)

    def test_a_paper_claim_without_the_snapshot_stops_before_run_a(self):
        """Review 2: the prepare stage returned no snapshot (or no JSON): an anomaly, no A."""
        for bad in (None, "reviews: refused: paper:lem:x has no open pass 'x'"):
            prep = dict(PREP, amendment=self.NO_AM)
            prep.pop("snapshot")
            if bad:
                prep["snapshot"] = bad
            out, labels, _c = self.run_wf({"prepare": prep, "run A": "r", "table A": self.A_SUG})
            self.assertEqual(labels, ["prepare"], bad)
            r = out["result"]
            self.assertEqual(r["outcome"], "not-started")
            self.assertIn("reviews.py snapshot", r["reason"])
            self.assertTrue(any("ANOMALY" in n for n in r["notes"]), r)
        # a claim of another namespace is not held to it
        prep = dict(PREP, pass_dir="/lib/reviews/flat/GEO-1/2026-10-31-T-0001")
        prep.pop("snapshot")
        _o, labels, _c = self.run_wf({"prepare": prep, "run A": "r",
                                      "table A": tab("GAP", "single-negative"), "conclude": DONE},
                                     claim="flat:GEO-1")
        self.assertIn("run A", labels)

    def test_the_settled_declaration_repair_of_a_paper_statement_names_the_tex(self):
        """Review 3: the #121 declaration repair asks for the tex proof, not an attempt file."""
        S = SettleDependenciesTests
        plan = S.plan(S(), prep=dict(PREP, snapshot=snap()))
        out, labels, calls = self.run_wf(plan)
        f = next(c for c in calls if c["label"] == "settle-file")["prompt"]
        self.assertNotIn("as a new attempt", f)
        self.assertIn("sections/a.tex", f)
        self.assertIn("run A reviewed sections/a.tex lines 3-5", f)
        self.assertIn("the amended tex proof landed", f)
        # #179: the Researcher cannot edit the tex, the Author takes no prove ticket
        self.assertIn("kind apply", f)
        self.assertIn("the Author instance", f)
        self.assertNotIn("kind prove", f)
        self.assertNotIn("researcher@", f)
        self.assertIn("amendment for verify T-0001 pass 2026-10-31-T-0001", f)
        # and no Researcher is needed to file it
        plan = S.plan(S(), prep=dict(PREP, snapshot=snap(), researcher="human", researcher_why="several"))
        out, labels, calls = self.run_wf(plan)
        self.assertIn("kind apply", next(c for c in calls if c["label"] == "settle-file")["prompt"])
        self.assertFalse(any("no declaration repair filed" in n for n in out["result"]["notes"]))

    def test_the_amendment_of_a_paper_statement_is_an_apply_ticket_to_its_author(self):
        """#179, T-2643 -> T-2644: a prove ticket to a Researcher could never land."""
        prep = dict(PREP, amendment=self.NO_AM, snapshot=snap())
        _o, _l, calls = self.run_wf({"prepare": prep, "run A": "r", "table A": self.A_SUG,
                                     "amendment": self.FILED})
        p = calls[-1]["prompt"]
        for want in ("kind apply", "the Author instance", "paper:lem:lift", "depends_on",
                     "amendment for verify T-0001 pass 2026-10-31-T-0001",
                     "run A reviewed sections/a.tex lines 3-5", "files no verify ticket",
                     "the amended tex proof landed", "not the statement", "say so instead of citing it",
                     "never run A's verdict"):
            self.assertIn(want, p)
        for no in ("kind prove", "mode repair", "Researcher", "new attempt. "):
            self.assertNotIn(no, p)

    def test_a_blind_bs_suggestion_on_a_paper_statement_gets_its_new_pass(self):
        """#179: the Author's apply ticket files no verify ticket, so the chair files it."""
        for sn, want in ((snap(), True), (NOTEX, False)):
            prep = dict(PREP, amendment=self.NO_AM, landed=self.LANDED_A + [{"run": "B", "statement_hash": "abcdef12"}],
                        snapshot=sn)
            _o, labels, calls = self.run_wf({"prepare": prep, "table A": self.A_SUG,
                                             "table B": tab("CONFIRMED", "invalid-amend", run="B"),
                                             "conclude": dict(DONE, run_files=["A.md", "B.md"])})
            p = calls[-1]["prompt"]
            self.assertEqual("waiting_on [<the id of every repair of this pass>]" in p, want, p)
            self.assertEqual("it files its own verify ticket" in p, not want, p)

    def test_the_new_pass_waits_for_every_repair_of_the_pass(self):
        """Review of 5a50a09: B was GAP, so the table also routes a prove repair for its gap.
        The new pass's one verify ticket waits for it, for the Author's apply and for a repair
        of A's suggestion already out."""
        out = dict(self.NO_AM, request="T-0003", request_status="open")
        for am, sn, paper in ((self.NO_AM, snap(), True), (out, snap(), True),
                              (self.NO_AM, NOTEX, False), (out, NOTEX, False)):
            prep = dict(PREP, amendment=am, snapshot=sn,
                        landed=self.LANDED_A + [{"run": "B", "statement_hash": "abcdef12"}])
            _o, _l, calls = self.run_wf({"prepare": prep, "table A": self.A_SUG,
                                         "table B": tab("GAP", "invalid-amend", run="B"),
                                         "falsifier": {"ticket": "T-0009"},
                                         "conclude": dict(DONE, run_files=["A.md", "B.md"])})
            p = calls[-1]["prompt"]
            self.assertEqual(calls[-1]["label"], "conclude")
            self.assertEqual("waiting_on [<the id of every repair of this pass>]" in p, paper, p)
            self.assertEqual("the prove ticket for a gap of B as well as the apply ticket" in p, paper)
            self.assertEqual("T-0003 included" in p, paper and am is out, p)
            if am is out:
                self.assertIn("do not file it again", p)

    def test_no_new_pass_after_a_counterexample(self):
        """Review of f9be7ac: with a repair of A's suggestion out, a DISPROVED blind B still
        filed a verify ticket that waited on the repairs alone."""
        out = dict(self.NO_AM, request="T-0003", request_status="open")
        for outcome, verdict, want in (("disproved", "DISPROVED", False), ("degraded", "PLAUSIBLE", True)):
            prep = dict(PREP, amendment=out, snapshot=snap(),
                        landed=self.LANDED_A + [{"run": "B", "statement_hash": "abcdef12"}])
            _o, _l, calls = self.run_wf({"prepare": prep, "table A": self.A_SUG,
                                         "table B": dict(tab(verdict, outcome, run="B"), run_mode=""),
                                         "conclude": dict(DONE, run_files=["A.md", "B.md"])})
            p = calls[-1]["prompt"]
            self.assertEqual("waiting_on [<the id of every repair of this pass>]" in p, want, p)
            self.assertEqual("File no new verify ticket" in p, not want, p)

    def test_a_snapshot_without_a_proof_is_no_record(self):
        prep = dict(PREP, amendment=self.BACK, landed=self.LANDED_A, inputs=["paper:lem:lift"],
                    snapshot=snap(current_hash="3333cccc4444dddd", has_proof=False, kept=True))
        out, labels, _c = self.run_wf({"prepare": prep, "table A": self.A_SUG,
                                       "amendment": self.HUMAN})
        self.assertNotIn("run B", labels)
        self.assertIn("no proof environment", " ".join(out["result"]["notes"]))


@unittest.skipUnless(NODE, "node is not installed")
class SettleDependenciesTests(unittest.TestCase):
    """#121 part 3: CONFIRMED x2 on differing inputs (settle-dependencies) launches one
    dependency-settler; settle_deps.py checks its record (one retry, then a disagreement
    with an anomaly) and applies it; a settled pass files its follow-ups, blocking nothing,
    and proposes the status to the keeper; a stop concludes as a disagreement."""
    run_wf = GateTests.run_wf

    RECORD = {"readings": {"differ": False, "evidence": ""},
              "inputs": [{"input": "paper:lem:b", "case": 1, "chosen": "paper:lem:b",
                          "sources": [], "line": "", "remark": "", "evidence": "l.4"}]}
    REPORT = "lem:b is the step A took as folklore.\n```json\n%s\n```\n" % json.dumps(RECORD)
    GROUNDS = {"basis": "proof", "verdicts": [{"run_id": "a"}, {"run_id": "b"}],
               "modulo": ["paper:lem:a", "paper:lem:b"], "note": "settled"}
    SETTLED = {"ok": True, "problems": [], "outcome": "confirmed-settled",
               "proposed_status": "proved-modulo", "modulo": ["paper:lem:a", "paper:lem:b"],
               "declarations": [{"dependency": "paper:lem:b", "case": 1, "from": "paper:lem:b"}],
               "notes": [], "cite": [], "stops": [], "dropped": [], "grounds": GROUNDS,
               "summary": "settled: proved-modulo paper:lem:a, paper:lem:b"}
    FILED = {"repair": "T-0004", "cite": [], "author": "", "blocked": False, "refusals": []}
    INVALID = {"ok": False, "problems": ["'paper:lem:b' is not classified"]}

    def plan(self, settle=None, settler=None, done=None, prep=PREP, **extra):
        p = {"prepare": prep, "run A": "r", "table A": tab("CONFIRMED", "awaiting-b", True),
             "run B": "r", "table B": tab("CONFIRMED", "settle-dependencies", run="B"),
             "settle-table": {"written": True, "outcome": "settle-dependencies"},
             "settler": self.REPORT if settler is None else settler,
             "settle": self.SETTLED if settle is None else settle,
             "settle-file": self.FILED,
             "conclude": dict(DONE, run_files=["A.md", "B.md"],
                              **(done or {"outcome": "confirmed-settled",
                                          "proposed_status": "proved-modulo"}))}
        p.update(extra)
        return p

    def test_a_settled_pass_files_the_repair_and_proposes_the_status(self):
        out, labels, calls = self.run_wf(self.plan())
        self.assertEqual(labels, ["prepare", "run A", "table A", "run B", "table B",
                                  "settle-table", "settler", "settle", "settle-file",
                                  "conclude"])
        by = {c["label"]: c for c in calls}
        self.assertEqual(by["settler"]["agentType"], "expert:dependency-settler")
        self.assertIsNone(by["settler"].get("model"))   # the args map names no model for it
        sp = by["settler"]["prompt"]
        for want in ("/A.md", "/B.md", "/S-table.json", "sections/a.tex:lem:x", "fenced json"):
            self.assertIn(want, sp)
        self.assertNotIn("CONFIRMED modulo", sp)
        st = by["settle"]["prompt"]
        for want in ("S.md", "S.json", "settle_deps.py check", "settle_deps.py` apply",
                     json.dumps(self.RECORD, separators=(",", ":"))):
            self.assertIn(want.replace("settle_deps.py` apply", "`settle_deps.py apply`"), st)
        f = by["settle-file"]["prompt"]
        for want in ("kind prove", "researcher@main", "paper:lem:b", "depends_on",
                     "amendment for verify T-0001 pass 2026-10-31-T-0001",
                     "files no verify ticket", "never block"):
            self.assertIn(want, f)
        c = by["conclude"]["prompt"]
        for want in ("confirmed-settled", "proved-modulo modulo paper:lem:a, paper:lem:b",
                     "claims_propose_status", json.dumps(self.GROUNDS, separators=(",", ":")), "T-0004",
                     "do not file them again", "no decision ticket"):
            self.assertIn(want, c)
        r = out["result"]
        self.assertEqual((r["outcome"], r["proposed_status"]), ("confirmed-settled", "proved-modulo"))
        self.assertEqual(r["settle"]["filed"]["repair"], "T-0004")
        self.assertEqual(r["settle"]["attempts"], 1)
        self.assertFalse(any("ANOMALY" in n for n in r["notes"]), r["notes"])

    def test_the_new_stages_require_no_free_text(self):
        with open(SCRIPT, encoding="utf-8") as fh:
            src = fh.read()
        for name in ("SETTLE_TABLE_OUT", "SETTLE_OUT", "SETTLE_FILED"):
            block = src.split("const %s = {" % name, 1)[1].split("\n}\n", 1)[0]
            self.assertIn("required: [],", block, name)

    def test_cite_and_a_paper_remark_get_their_tickets(self):
        settled = dict(self.SETTLED, declarations=[],
                       notes=[{"kind": "remark", "dependency": "bib:K#1",
                               "sources": ["bib:K#1", "bib:L#2"], "text": "L in the smooth case"},
                              {"kind": "routine", "dependency": "paper:lem:b",
                               "sources": ["paper:lem:b", "bib:M#3"]}],
                       cite=[{"input": "a classical bound", "evidence": "no source named"}])
        plan = self.plan(settle=settled)
        plan["settle-file"] = dict(self.FILED, cite=["T-0005"], author="T-0006")
        out, labels, calls = self.run_wf(plan)
        f = next(c for c in calls if c["label"] == "settle-file")["prompt"]
        self.assertIn("kind cite", f)
        self.assertIn("a classical bound", f)
        self.assertIn("kind write, to the Author", f)
        self.assertIn("L in the smooth case", f)
        self.assertIn("name every source (paper:lem:b, bib:M#3)", f)   # routine -> the repair
        r = out["result"]["settle"]["filed"]
        self.assertEqual((r["cite"], r["author"]), (["T-0005"], "T-0006"))

    def test_a_refused_settled_follow_up_is_treated_as_any_other(self):
        """Review of #201: it was filed once, noted in passing and left out of `refusals`."""
        why = "declare paper:lem:b in paper:lem:x: refused: a prove ticket says ..."
        plan = self.plan(done={"outcome": "confirmed-settled", "proposed_status": "proved-modulo",
                               "refusals": [why, "Cite: refused: ..."]})
        plan["settle-file"] = dict(self.FILED, repair="", refusals=[why, " "])
        out, _l, calls = self.run_wf(plan)
        by = {c["label"]: c["prompt"] for c in calls}
        for want in ('section 4.3, "A refusal"', "filed again once"):
            self.assertIn(want, by["settle-file"])
        self.assertIn("Refused twice and not filed: " + json.dumps([why], separators=(",", ":")), by["conclude"])
        self.assertIn("Decisions needed", by["conclude"])
        r = out["result"]
        self.assertEqual(r["refusals"], [why, "Cite: refused: ..."])          # each once
        self.assertEqual(sum("ANOMALY: a follow-up ticket was refused" in n for n in r["notes"]), 2, r["notes"])
        # the status is proposed all the same: nothing waits on a follow-up
        self.assertEqual((r["outcome"], r["proposed_status"]), ("confirmed-settled", "proved-modulo"))

    def test_an_invalid_record_is_retried_with_its_problems(self):
        plan = self.plan()
        plan["settle"] = self.INVALID
        plan["settler (retry)"] = self.REPORT
        plan["settle (retry)"] = self.SETTLED
        out, labels, calls = self.run_wf(plan)
        self.assertEqual(labels[5:], ["settle-table", "settler", "settle", "settler (retry)",
                                      "settle (retry)", "settle-file", "conclude"])
        retry = next(c for c in calls if c["label"] == "settler (retry)")
        self.assertEqual(retry["agentType"], "expert:dependency-settler")
        self.assertIn("'paper:lem:b' is not classified", retry["prompt"])
        r = out["result"]
        self.assertEqual(r["outcome"], "confirmed-settled")
        self.assertEqual(r["settle"]["attempts"], 2)
        self.assertFalse(any("ANOMALY" in n for n in r["notes"]), r["notes"])

    def test_a_settler_that_returns_nothing_is_not_relaunched(self):
        """Review of 39de757: a null run (a limit or an API error) launches nothing further;
        the pass concludes as a disagreement saying the settler returned nothing."""
        plan = self.plan(done={"outcome": "disagreement", "proposed_status": ""})
        plan["settler"] = None
        plan["cause of settler"] = HIT_ACCOUNT
        out, labels, calls = self.run_wf(plan)
        self.assertNotIn("settler (retry)", labels)
        self.assertNotIn("settle", labels)
        r = out["result"]
        self.assertIn("returned nothing", " ".join(r["notes"]))
        self.assertFalse(any("failed settle_deps.py check" in n for n in r["notes"]), r["notes"])

    def test_a_report_without_a_record_is_retried_without_a_stage(self):
        plan = self.plan(settler="no json here")
        plan["settler (retry)"] = self.REPORT
        plan["settle (retry)"] = self.SETTLED
        out, labels, calls = self.run_wf(plan)
        self.assertEqual(labels[5:8], ["settle-table", "settler", "settler (retry)"])
        self.assertIn("no fenced json block",
                      next(c for c in calls if c["label"] == "settler (retry)")["prompt"])

    def test_invalid_twice_is_a_disagreement_with_an_anomaly(self):
        plan = self.plan(settle=self.INVALID,
                         done={"outcome": "disagreement", "proposed_status": "none"})
        plan["settler (retry)"] = self.REPORT
        plan["settle (retry)"] = self.INVALID
        out, labels, calls = self.run_wf(plan)
        self.assertNotIn("settle-file", labels)
        c = calls[-1]["prompt"]
        self.assertIn("Conclude it as a disagreement", c)
        self.assertIn("is not classified", c)
        r = out["result"]
        self.assertEqual(r["outcome"], "disagreement")
        self.assertTrue(any("ANOMALY" in n and "failed settle_deps.py check twice" in n
                            for n in r["notes"]), r["notes"])

    def test_a_stop_is_a_disagreement_with_the_classification(self):
        stop = {"ok": True, "problems": [], "outcome": "disagreement", "proposed_status": "",
                "modulo": [], "stops": [{"input": "paper:lem:b", "case": 11,
                                         "name": "circular", "evidence": "reaches the subject"}],
                "summary": "not settled: paper:lem:b (case 11, circular)"}
        out, labels, calls = self.run_wf(self.plan(
            settle=stop, done={"outcome": "disagreement", "proposed_status": "none"}))
        self.assertNotIn("settle-file", labels)
        self.assertNotIn("settler (retry)", labels)
        c = calls[-1]["prompt"]
        for want in ("Conclude it as a disagreement", "never claims_propose_status",
                     "circular", "reaches the subject", "S.md", "for the human"):
            self.assertIn(want, c)
        self.assertNotIn("confirmed-settled", c)
        r = out["result"]
        self.assertEqual(r["settle"]["stops"][0]["case"], 11)
        self.assertFalse(any("ANOMALY" in n for n in r["notes"]), r["notes"])

    def test_a_status_on_a_stop_or_a_parked_settlement_is_an_anomaly(self):
        stop = {"ok": True, "outcome": "disagreement", "stops": [{"input": "x", "case": 9}]}
        out, _l, _c = self.run_wf(self.plan(settle=stop, done={"outcome": "x",
                                                               "proposed_status": "proved"}))
        self.assertTrue(any("ANOMALY" in n for n in out["result"]["notes"]))
        out, _l, _c = self.run_wf(self.plan(done={"outcome": "disagreement",
                                                  "proposed_status": "none"}))
        self.assertTrue(any("ANOMALY" in n and "settled" in n for n in out["result"]["notes"]))

    def test_no_researcher_files_no_repair_but_still_proposes(self):
        prep = dict(PREP, researcher="human", researcher_why="several Researchers")
        out, labels, calls = self.run_wf(self.plan(prep=prep))
        self.assertNotIn("settle-file", labels)       # nothing else to file
        r = out["result"]
        self.assertEqual(r["proposed_status"], "proved-modulo")
        self.assertTrue(any("no declaration repair filed" in n for n in r["notes"]))
        self.assertIn("claims_propose_status", calls[-1]["prompt"])

    def test_no_researcher_still_files_the_cite_tickets(self):
        prep = dict(PREP, researcher="human", researcher_why="several Researchers")
        settled = dict(self.SETTLED, cite=[{"input": "a bound", "evidence": ""}])
        _o, labels, calls = self.run_wf(self.plan(prep=prep, settle=settled))
        f = next(c for c in calls if c["label"] == "settle-file")["prompt"]
        self.assertIn("kind cite", f)
        self.assertNotIn("kind prove", f)

    def test_an_unwritten_table_launches_no_settler(self):
        plan = self.plan(done={"outcome": "disagreement", "proposed_status": "none"})
        plan["settle-table"] = {"written": False}
        out, labels, _c = self.run_wf(plan)
        self.assertNotIn("settler", labels)
        self.assertTrue(any("ANOMALY" in n for n in out["result"]["notes"]))

    def test_other_outcomes_launch_no_settler(self):
        plan = self.plan(done={"outcome": "disagreement", "proposed_status": "none"})
        plan["table B"] = tab("CONFIRMED", "disagreement", run="B")
        _o, labels, calls = self.run_wf(plan)
        self.assertNotIn("settle-table", labels)
        self.assertNotIn("settle-dependencies", calls[-1]["prompt"])


class MaxTierModelTests(unittest.TestCase):
    """T-1682: the reviewers launch on the workspace's max tier, never a hard-coded opus."""
    run_wf = GateTests.run_wf
    PLAN = {"prepare": PREP, "run A": "r", "table A": tab("CONFIRMED", "awaiting-b", True),
            "run B": "r", "table B": tab("CONFIRMED", "confirmed", run="B"),
            "conclude": dict(DONE, run_files=["A.md", "B.md"])}

    def test_both_runs_launch_on_the_model_the_args_give(self):
        _o, _l, calls = self.run_wf(dict(self.PLAN))
        self.assertEqual([c.get("model") for c in calls if c["label"].startswith("run ")], ["fable", "fable"])

    def test_without_args_the_models_block_resolves_the_map_once(self):
        """#83: a run without args.models launched both graders on their file's opus."""
        printed = '{"expert:rigor-reviewer": "fable", "tier:max": "fable"}\n'
        out, labels, calls = self.run_wf(dict(self.PLAN, models={"output": printed}), models=None)
        self.assertEqual(labels, ["models", "prepare", "run A", "table A", "run B", "table B", "conclude"])
        self.assertEqual(calls[0]["agentType"], "general-purpose")
        self.assertIn("models.py launches", calls[0]["prompt"])
        self.assertEqual([c.get("model") for c in calls if c["label"].startswith("run ")], ["fable", "fable"])
        self.assertEqual(out["result"]["launch_models"], {"expert:rigor-reviewer": "fable"})
        # given as {}: no override, no stage, the file's model
        out, labels, calls = self.run_wf(dict(self.PLAN), models={})
        self.assertEqual(labels, ["prepare", "run A", "table A", "run B", "table B", "conclude"])
        self.assertEqual([c.get("model") for c in calls if c["label"].startswith("run ")], [None, None])

    def test_a_value_that_is_no_alias_one_chair_stage_resolves_it(self):
        for said, want in (("fable\n", "fable"), ("opus", "opus")):
            out, labels, calls = self.run_wf(dict(self.PLAN, **{"model expert:rigor-reviewer": {"output": said}}),
                                             models={"expert:rigor-reviewer": "claude-fable-5-2"})
            self.assertEqual(labels, ["prepare", "model expert:rigor-reviewer", "run A", "table A",
                                      "run B", "table B", "conclude"])
            stage = calls[1]
            self.assertEqual(stage["agentType"], "expert:review-chair")
            self.assertIn("models.py agent expert:rigor-reviewer --launch", stage["prompt"])
            self.assertEqual([c.get("model") for c in calls if c["label"].startswith("run ")], [want, want])
            self.assertEqual(out["result"]["launch_models"], {"expert:rigor-reviewer": want})

    def test_a_fallback_reaches_the_record_and_the_ticket(self):
        out, labels, calls = self.run_wf({"prepare": PREP, "run A": None, "cause of run A": HIT_LIMIT,
                                          "run A (opus fallback)": "r",
                                          "table A": tab("GAP", "single-negative"), "conclude": DONE})
        self.assertEqual(labels, ["prepare", "run A", "cause of run A", "run A (opus fallback)", "table A", "conclude"])
        self.assertEqual(out["result"]["model_fallbacks"], ["run A: fable -> opus"])
        conclude = calls[-1]["prompt"]
        self.assertIn("relaunched once on opus", conclude)             # the process notes, for the record
        self.assertIn("say so in the record, the ticket result and its thread", conclude)
        self.assertEqual(out["result"]["anomalies"], [])


class LaunchGuardTests(unittest.TestCase):
    def ev(self, sub, tool="Agent"):
        return {"hook_event_name": "PreToolUse", "tool_name": tool,
                "tool_input": {"subagent_type": sub, "prompt": "Review x"}}

    def test_a_hand_launched_reviewer_is_denied(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ACADEMY_ALLOW_MANUAL_REVIEW", None)
            for sub in ("expert:rigor-reviewer", "rigor-reviewer"):
                for tool in ("Agent", "Task"):
                    out = guard.decide(self.ev(sub, tool))
                    self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
                    self.assertIn("workflows/verify.js",
                                  out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_other_agents_and_the_opt_out_pass(self):
        for sub in ("expert:review-chair", "researcher:experiment-reviewer", ""):
            self.assertIsNone(guard.decide(self.ev(sub)))
        self.assertIsNone(guard.decide({"tool_name": "Read", "tool_input": {}}))
        with mock.patch.dict(os.environ, {"ACADEMY_ALLOW_MANUAL_REVIEW": "1"}):
            self.assertIsNone(guard.decide(self.ev("expert:rigor-reviewer")))

    def test_relays_are_launched_only_by_the_inbox_workflow(self):
        os.environ.pop("ACADEMY_ALLOW_MANUAL_REVIEW", None)
        for sub in ('expert:research-intake', 'paper-liaison'):
            out = guard.decide(self.ev(sub))
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertIn("workflows/inbox.js", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_the_hook_is_registered(self):
        with open(os.path.join(PLUGIN, "hooks", "hooks.json"), encoding="utf-8") as fh:
            hooks = json.load(fh)["hooks"]["PreToolUse"]
        self.assertTrue(any(h.get("matcher") == "Agent|Task" and "review_launch_guard.py"
                            in h["hooks"][0]["command"] for h in hooks))


@unittest.skipUnless(NODE, "node is not installed")
class ShipTests(unittest.TestCase):
    """docs/workflows.md, "Shipping is a step of the workflow": a standalone pass ships once, by the
    inbox's own --check (which reads the ticket's state itself); a nested pass never."""
    run_wf = GateTests.run_wf
    PLAN = {"prepare": PREP, "run A": "r", "table A": tab("GAP", "single-negative"), "conclude": DONE}
    OUT = "T-0001: delivered (delivered)\nlibrary 2026-11-13/t-0001/expert @ abc (3 files) pushed\n"

    def test_standalone_ships_once_after_conclude(self):
        out, labels, calls = self.run_wf(dict(self.PLAN, ship={"status": "pushed", "detail": "", "branches": [], "output": self.OUT}),
                                         nested=False, root="/acad")
        self.assertEqual(labels, ["prepare", "run A", "table A", "conclude", "ship"])
        self.assertEqual(calls[-1]["agentType"], "expert:review-chair")
        self.assertIn("py /acad/expert/scripts/inbox.py --check T-0001", calls[-1]["prompt"])
        self.assertEqual(out["result"]["ship"]["status"], "pushed")

    def test_nested_never_ships(self):
        out, labels, _ = self.run_wf(dict(self.PLAN))
        self.assertNotIn("ship", labels)
        self.assertNotIn("ship", out["result"])

    def test_a_refusal_is_returned_and_noted_once(self):
        bad = {"status": "pushed", "detail": "", "branches": [],
               "output": "T-0001: delivered (delivered)\nlibrary 2026-11-13/t-0001/expert @ abc (3 files) PUSH FAILED: gate\n"}
        out, labels, _ = self.run_wf(dict(self.PLAN, ship=bad), nested=False)
        self.assertEqual(labels.count("ship"), 1)
        self.assertEqual(out["result"]["ship"]["status"], "refused")
        self.assertIn("ship stage was refused", " ".join(out["result"]["notes"]))

    def test_no_ticket_ships_the_slug_once(self):
        # #136 item 4: nine ticket-free verify runs on 2026-11-27 each needed the checkpoint by hand
        out, labels, _ = self.run_wf(dict(self.PLAN, prepare=dict(PREP, ticket="none"), ship={"status": "pushed", "output": "library 2026-11-27/verify-paper-lem-x/expert @ abc1234 (1 files) pushed\nverify-paper-lem-x: delivered (no ticket)\n"}),
                                     ticket=None, nested=False)
        self.assertEqual(labels.count("ship"), 1)
        self.assertEqual(out["result"]["ship"]["status"], "pushed")
        self.assertEqual(out["result"]["ship"]["branches"], ["library 2026-11-27/verify-paper-lem-x/expert"])


if __name__ == "__main__":
    unittest.main()
