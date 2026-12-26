"""The workplan workflow (academy/workflows/workplan.js), campaign and cowork with shared
components, and the inbox's nested mode, 2026-10-31. Under node with fake agent() and
workflow(); skipped without node."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
WORKPLAN = os.path.join(PLUGIN, "workflows", "workplan.js")
INBOX = os.path.join(PLUGIN, "workflows", "inbox.js")
NODE = shutil.which("node")

HARNESS = r"""
const fs = require('fs')
const src = fs.readFileSync(process.argv[2], 'utf8').replace(/^export const meta/m, 'const meta')
const plan = JSON.parse(process.argv[3])
const calls = []
async function agent(prompt, opts) {
  calls.push({ label: opts.label, agentType: opts.agentType, model: opts.model, prompt, schema: opts.schema })
  const q = plan[opts.label]
  if (!Array.isArray(q) || !q.length) throw new Error('unplanned agent ' + opts.label)
  return q.shift()
}
async function workflow(ref, a) {
  const name = ref.scriptPath.split('/').pop()
  calls.push({ label: 'workflow ' + name, args: a })
  const q = plan['workflow ' + name]
  if (!Array.isArray(q) || !q.length) throw new Error('unplanned workflow ' + name)
  return q.shift()
}
const budget = { total: null, spent: () => 0, remaining: () => Infinity }
const body = new Function('args', 'agent', 'phase', 'log', 'workflow', 'budget', 'return (async () => {' + src + '})()')
// the max-tier launch models as the inbox passes them (T-1682); a test passes models: null to resolve them;
// pin: false, the code pin (#97) has its own tests (test_workflow_code_pin.py)
body(Object.assign({ models: { 'expert:rigor-reviewer': 'fable', 'expert:referee': 'fable', 'researcher:experiment-reviewer': 'fable', 'researcher:prover': 'fable' }, pin: false }, plan.__args), agent, () => {}, () => {}, workflow, budget).then(
  r => console.log(JSON.stringify({ result: r, calls })),
  e => console.log(JSON.stringify({ error: String(e), calls })))
"""


def run(script, plan, args):
    d = tempfile.mkdtemp(prefix="acad-wp-")
    try:
        h = os.path.join(d, "h.js")
        with open(h, "w", encoding="utf-8") as fh:
            fh.write(HARNESS)
        p = subprocess.run([NODE, h, script, json.dumps(dict(plan, __args=args))],
                           capture_output=True, text=True, timeout=60)
    finally:
        shutil.rmtree(d, True)
    out = json.loads(p.stdout.strip().splitlines()[-1])
    return out.get("result"), [c["label"] for c in out["calls"]], out["calls"], out.get("error")


def st(state="ACTIVE", approaches=None, ok=True, target="open", receivers=("researcher@u",), **kw):
    s = {"state": state, "decision": [], "out": [], "own": [], "receivers": list(receivers),
         "approaches": approaches or [], "approach_count_ok": ok, "target_status": target,
         "target_statement": "S"}
    s.update(kw)
    return s


def ap(name, state="ACTIVE", life="active", dirs=("D-1",)):
    return {"approach": name, "lifecycle": life, "state": state, "directions": list(dirs),
            "waiting_tickets": [], "decision_tickets": []}


MAXMAP = {"expert:rigor-reviewer": "fable", "expert:referee": "fable", "researcher:experiment-reviewer": "fable",
          "researcher:prover": "fable"}
CAPS = {"ok": True, "error": "", "rounds": 2, "agents": 2, "runs": 0, "profile": None}
INB = {"taken": [], "notes": [], "count": 0}
LEAD = {"updates": ["AP-1 continue"], "tickets_filed": [], "notes": ""}
CAMPAIGN = {"kind": "campaign", "root": "/academy", "home": "/h/nb", "instance": "researcher@u",
            "target": "flat:T-1", "rounds": 2, "agents": 2}


@unittest.skipUnless(NODE, "node is not installed")
class SharedStopRules(unittest.TestCase):
    """One set of stop rules, both kinds."""

    def test_pause_and_done_stop_both_kinds(self):
        for kind, args in (("campaign", CAMPAIGN), ("cowork", {"kind": "cowork", "root": "/a", "slug": "s"})):
            # a campaign first takes what came back (it may lift the pause), then checks
            plan = {"state": [st("ACTIVE", [ap("AP-1")])], "workflow inbox.js": [INB],
                    "state round 1": [st("PAUSE", [ap("AP-1")], decision=["T-9"])],
                    "state before": [st("PAUSE", decision=["T-9"])],
                    "caps": [CAPS], "state final": [st("PAUSE")]}
            res, labels, _, err = run(WORKPLAN, plan, args)
            self.assertIsNone(err, err)
            self.assertIn("PAUSE", res["stopped"], kind)
            self.assertEqual(res["for_main"][0]["tickets"], ["T-9"])

    def test_missing_caps_stop_and_ask(self):
        res, labels, _, err = run(WORKPLAN, {"caps": [dict(CAPS, ok=False, error="--rounds is required")]}, CAMPAIGN)
        self.assertIn("suggest 3 rounds and 4 agents", res["stopped"])
        self.assertEqual(labels, ["caps"])

    def test_caps_without_error_lose_nothing(self):
        """#124 follow-up 2: CAPS asks for error and does not require it; a refusal without
        one says 'no reason given'."""
        caps = dict(CAPS, ok=False)
        del caps["error"]
        res, labels, calls, err = run(WORKPLAN, {"caps": [caps]}, CAMPAIGN)
        self.assertIsNone(err, err)
        schema = calls[0]["schema"]
        self.assertIn("error", schema["properties"])
        self.assertNotIn("error", schema["required"])
        self.assertIn("caps: no reason given", res["stopped"])
        self.assertNotIn("undefined", json.dumps(res))


@unittest.skipUnless(NODE, "node is not installed")
class CampaignTests(unittest.TestCase):
    def test_seed_then_blind_provers_per_round_under_the_agents_cap(self):
        aps = [ap("AP-1"), ap("AP-2"), ap("AP-3", "WAITING"), ap("AP-4")]
        art = lambda n: {"artifact": "objects/claim/%s.md" % n, "kind": "lemma", "summary": "s"}
        plan = {"caps": [CAPS], "state": [st(ok=False)], "seed": [LEAD], "state after seeding": [st(approaches=aps)],
                "workflow inbox.js": [INB, INB],
                "state round 1": [st(approaches=aps)], "state round 2": [st(approaches=aps)],
                "next D-1": [{"items": ["try X"]}] * 6,
                "prover AP-1 r1": [art("L1")], "prover AP-2 r1": [art("L2")],
                "prover AP-1 r2": [art("L3")], "prover AP-2 r2": [art("L4")],
                "exists AP-1 r1": [{"exists": True}], "exists AP-2 r1": [{"exists": False}],
                "exists AP-1 r2": [{"exists": True}], "exists AP-2 r2": [{"exists": True}],
                "lead r1": [LEAD], "lead r2": [LEAD], "state final": [st(approaches=aps)]}
        res, labels, calls, err = run(WORKPLAN, plan, CAMPAIGN)
        self.assertIsNone(err, err)
        provers = [l for l in labels if l.startswith("prover")]
        self.assertEqual(provers, ["prover AP-1 r1", "prover AP-2 r1", "prover AP-1 r2", "prover AP-2 r2"])
        self.assertNotIn("prover AP-3 r1", labels)               # WAITING gets no prover
        self.assertNotIn("prover AP-4 r1", labels)               # --agents 2 per round
        self.assertIn("wasted slot", " ".join(res["notes"]))
        p = next(c for c in calls if c["label"] == "prover AP-1 r1")
        self.assertNotIn("AP-2", p["prompt"])                    # blind to the other approaches
        self.assertEqual({c.get("model") for c in calls if c["label"].startswith("prover")}, {"fable"})   # T-1682
        # AP-3 (waiting) and AP-4 (over the cap) never had a prover: no survivor-wide two rounds
        for r in ("lead r1", "lead r2"):
            self.assertIn("No cross-pollination", next(c for c in calls if c["label"] == r)["prompt"])
        inbox = next(c for c in calls if c["label"] == "workflow inbox.js")
        self.assertEqual(inbox["args"]["campaign"], "flat:T-1")
        self.assertTrue(inbox["args"]["nested"])
        self.assertIn("--rounds (2) reached", res["stopped"])
        # the campaign's own writes belong to no ticket: not-run, with the command (docs/workflows.md)
        self.assertEqual(res["ship"]["status"], "not-run")
        self.assertEqual(res["ship"]["command"],
                         "py scripts/ship.py checkpoint --ticket campaign-flat-t-1 --role researcher --only <home submodule> board")

    def test_cross_pollination_after_every_survivor_had_two_rounds(self):
        aps = [ap("AP-1"), ap("AP-2")]
        art = {"artifact": "a.md", "kind": "lemma", "summary": "s"}
        plan = {"caps": [CAPS], "state": [st(approaches=aps)], "workflow inbox.js": [INB, INB],
                "state round 1": [st(approaches=aps)], "state round 2": [st(approaches=aps)],
                "next D-1": [{"items": ["x"]}] * 4,
                "prover AP-1 r1": [art], "prover AP-2 r1": [art], "prover AP-1 r2": [art], "prover AP-2 r2": [art],
                "exists AP-1 r1": [{"exists": True}], "exists AP-2 r1": [{"exists": True}],
                "exists AP-1 r2": [{"exists": True}], "exists AP-2 r2": [{"exists": True}],
                "lead r1": [LEAD], "lead r2": [LEAD], "state final": [st(approaches=aps)]}
        res, labels, calls, err = run(WORKPLAN, plan, CAMPAIGN)
        self.assertIsNone(err, err)
        self.assertIn("No cross-pollination", next(c for c in calls if c["label"] == "lead r1")["prompt"])
        self.assertIn("may call cross-pollination", next(c for c in calls if c["label"] == "lead r2")["prompt"])

    def test_a_proved_target_stops_and_a_failed_wave_reseeds(self):
        aps = [ap("AP-1")]
        plan = {"caps": [CAPS], "state": [st(approaches=aps)], "workflow inbox.js": [INB, INB],
                "state round 1": [st(approaches=aps)], "next D-1": [{"items": ["x"]}] * 3,
                "prover AP-1 r1": [{"artifact": "", "kind": "none", "summary": "nothing"}],
                "lead r1": [LEAD], "state round 2": [st(approaches=aps)],
                "reseed 2": [LEAD], "state round 2 reseeded": [st(approaches=aps)],
                "prover AP-1 r2": [{"artifact": "a.md", "kind": "lemma", "summary": "s"}],
                "exists AP-1 r2": [{"exists": True}], "lead r2": [LEAD], "state final": [st(approaches=aps)]}
        res, labels, _, err = run(WORKPLAN, plan, CAMPAIGN)
        self.assertIsNone(err, err)
        self.assertIn("reseed 2", labels)
        plan = {"caps": [CAPS], "state": [st(approaches=aps)], "workflow inbox.js": [INB],
                "state round 1": [st(approaches=aps, target="proved")], "state final": [st(target="proved")]}
        res, labels, _, err = run(WORKPLAN, plan, CAMPAIGN)
        self.assertIn("target is proved", res["stopped"])
        self.assertFalse(any(l.startswith("prover") for l in labels))
        self.assertNotIn("ship", res)            # a cowork writes only through the nested inbox, whose --check ships

    def test_a_hand_back_from_the_inbox_ends_the_rounds(self):
        # T-1271: the nested inbox stops at its first for_main, so every later round would stop
        # at the same ticket (and re-run its lead) until the session has run it
        prove = {"why": "run /researcher:prove flat:FND-2 with ticket T-5", "ticket": "T-5", "instance": "researcher@u",
                 "skill": "researcher:prove", "handback": "lead-researcher", "args": {"claim": "flat:FND-2", "ticket": "T-5"}}
        aps = [ap("AP-1")]
        plan = {"caps": [CAPS], "state": [st(approaches=aps)],
                "workflow inbox.js": [dict(INB, for_main=prove)], "state final": [st(approaches=aps)]}
        res, labels, calls, err = run(WORKPLAN, plan, CAMPAIGN)
        self.assertIsNone(err, err)
        self.assertEqual([prove], res["for_main"])
        self.assertIn("for_main", res["stopped"])
        self.assertFalse(any(l.startswith(("prover", "lead")) for l in labels))
        self.assertEqual(0, res["rounds_run"])

    def test_a_for_main_that_does_not_stop_the_inbox_does_not_end_the_rounds(self):
        # the cost gate (and a nested route's own for_main) cost no lead run when met again:
        # the campaign goes on past them, as before T-1271
        for fm in ({"why": "T-5 costs about 9 agent runs: approve it or leave it", "ticket": "T-5", "instance": "researcher@u"},
                   {"why": "the researcher:prove workflow cannot nest inside this nested run", "ticket": "T-6",
                    "instance": "researcher@u", "skill": "researcher:prove"}):
            aps = [ap("AP-1")]
            plan = {"caps": [dict(CAPS, rounds=1)], "state": [st(approaches=aps)], "workflow inbox.js": [dict(INB, for_main=fm)],
                    "state round 1": [st(approaches=aps)], "next D-1": [{"items": ["x"]}],
                    "prover AP-1 r1": [{"artifact": "a.md", "kind": "lemma", "summary": "s"}],
                    "exists AP-1 r1": [{"exists": True}], "lead r1": [LEAD], "state final": [st(approaches=aps)]}
            res, labels, calls, err = run(WORKPLAN, plan, dict(CAMPAIGN, rounds=1))
            self.assertIsNone(err, err)
            self.assertIn("lead r1", labels)
            self.assertEqual(1, res["rounds_run"])
            self.assertEqual([fm], res["for_main"])           # still reported to the session

    def test_the_round_lead_is_told_it_cannot_launch_prover(self):
        aps = [ap("AP-1")]
        plan = {"caps": [dict(CAPS, rounds=1)], "state": [st(approaches=aps)], "workflow inbox.js": [INB],
                "state round 1": [st(approaches=aps)], "next D-1": [{"items": ["x"]}],
                "prover AP-1 r1": [{"artifact": "a.md", "kind": "lemma", "summary": "s"}],
                "exists AP-1 r1": [{"exists": True}], "lead r1": [LEAD], "state final": [st(approaches=aps)]}
        res, labels, calls, err = run(WORKPLAN, plan, dict(CAMPAIGN, rounds=1))
        self.assertIsNone(err, err)
        lead = next(c for c in calls if c["label"] == "lead r1")["prompt"]
        self.assertIn("cannot launch prover", lead)
        self.assertIn("a prove ticket to this instance tagged campaign flat:T-1", lead)


@unittest.skipUnless(NODE, "node is not installed")
class CoworkTests(unittest.TestCase):
    def test_one_pass_runs_the_next_actors_within_agents(self):
        plan = {"state before": [st(receivers=["author@t", "expert@t", "human"], out=["T-1", "T-2"])],
                "workflow inbox.js": [{"taken": [{"id": "T-1", "instance": "author@t", "outcome": "worked", "detail": "d"}],
                                       "notes": [], "count": 1}],
                "state after": [st("WAITING", out=["T-2"])]}
        res, labels, calls, err = run(WORKPLAN, plan, {"kind": "cowork", "root": "/a", "slug": "flat-foundations", "agents": 1})
        self.assertIsNone(err, err)
        inbox = next(c for c in calls if c["label"] == "workflow inbox.js")
        self.assertEqual(inbox["args"]["only"], ["author@t", "expert@t"])   # never 'human'
        self.assertEqual((inbox["args"]["cap"], inbox["args"]["cowork"]), (1, "flat-foundations"))
        self.assertEqual(res["plan_log"], ["T-1 (author@t): worked - d"])
        self.assertIn("/author:sweep", " ".join(res["notes"]))
        self.assertFalse(any(l.startswith("prover") for l in labels))

    def test_a_pass_that_hands_back_says_so(self):
        prove = {"why": "run /researcher:prove flat:FND-2 with ticket T-5", "ticket": "T-5", "instance": "researcher@u",
                 "skill": "researcher:prove", "args": {"claim": "flat:FND-2", "ticket": "T-5"}}
        plan = {"state before": [st(receivers=["researcher@u"], own=["T-5"])],
                "workflow inbox.js": [dict(INB, for_main=prove)],
                "state after": [st(receivers=["researcher@u"], own=["T-5"])]}
        res, labels, calls, err = run(WORKPLAN, plan, {"kind": "cowork", "root": "/a", "slug": "s"})
        self.assertIsNone(err, err)
        self.assertEqual([prove], res["for_main"])
        self.assertIn("run each for_main item", res["stopped"])


@unittest.skipUnless(NODE, "node is not installed")
class InboxNestedTests(unittest.TestCase):
    def test_nested_routes_come_back_for_main(self):
        row = {"id": "T-1", "kind": "verify", "status": "open", "from": "a", "to": "expert@t", "final_to": "",
               "refs": ["paper:lem:x"], "budget_runs": 1, "route": {"how": "skill", "target": "expert:verify", "why": ""},
               "return": False, "released": False, "over_budget": None}
        listed = {"instances": [{"name": "expert@t", "role": "expert", "home": "/h", "waiting": 1, "rows": [row]}]}
        res, labels, _, err = run(INBOX, {"list": [listed]}, {"root": "/a", "nested": True})
        self.assertIsNone(err, err)
        self.assertEqual(res["for_main"]["skill"], "expert:verify")
        self.assertNotIn("workflow verify.js", labels)

    def test_a_prove_ticket_runs_prove_nested(self):
        row = {"id": "T-2", "kind": "prove", "status": "open", "from": "a", "to": "researcher@u", "final_to": "",
               "refs": ["flat:GEO-3"], "budget_runs": 1, "route": {"how": "skill", "target": "researcher:prove", "why": ""},
               "return": False, "released": False, "over_budget": None}
        listed = {"instances": [{"name": "researcher@u", "role": "researcher", "home": "/h/nb", "waiting": 1, "rows": [row]}]}
        res, labels, calls, err = run(INBOX, {"list": [listed],
                                              "workflow prove.js": [{"outcome": "verify-filed", "verify_ticket": "T-9"}],
                                              "check T-2": [{"exit": 0, "status": "delivered", "detail": ""}]},
                                      {"root": "/a"})
        self.assertIsNone(err, err)
        wf = next(c for c in calls if c["label"] == "workflow prove.js")
        self.assertEqual(wf["args"]["claim"], "flat:GEO-3")
        self.assertEqual(res["taken"][0]["outcome"], "verify-filed")
        # #85: a proved claim with no repair asked comes back to the main session, undelivered
        res, labels, calls, err = run(INBOX, {"list": [listed],
                                              "workflow prove.js": [{"outcome": "already-proved", "already_proved": True}]},
                                      {"root": "/a"})
        self.assertIsNone(err, err)
        self.assertEqual(res["for_main"]["skill"], "researcher:prove")
        self.assertEqual(res["for_main"]["mode"], "repair")
        self.assertEqual(res["for_main"]["claim"], "flat:GEO-3")
        self.assertEqual(res["for_main"]["args"], {"claim": "flat:GEO-3", "ticket": "T-2", "home": "/h/nb",
                                                    "instance": "researcher@u", "root": "/a", "mode": "repair"})
        self.assertEqual(res["for_main"]["handback"], "prove")


    def test_a_nested_lead_hands_prove_back_like_a_top_level_one(self):
        row = {"id": "T-5", "kind": "research", "status": "open", "from": "expert@t", "to": "researcher@u",
               "final_to": "researcher", "refs": [], "budget_runs": 1,
               "route": {"how": "agent", "target": "lead-researcher", "why": ""},
               "return": False, "released": False, "over_budget": None}
        listed = {"instances": [{"name": "researcher@u", "role": "researcher", "home": "/h/nb", "waiting": 1, "rows": [row]}]}
        res, labels, calls, err = run(INBOX, {"list": [listed], "T-5 start": [{"ok": True, "status": "in-progress", "detail": ""}],
                                              "lead-researcher T-5": [{"decision": "prove", "claim": "flat:FND-2", "created": False,
                                                                       "brief": "b", "falsifier": "T-9 delivered", "pending": [],
                                                                       "report": "r"}],
                                              "T-5 falsifier note": [{"ok": True, "status": "in-progress", "detail": ""}],
                                              "claim flat:FND-2": [{"exit": 0, "output": "hash: ab"}]},
                                      {"root": "/a", "nested": True, "cowork": "s"})
        self.assertIsNone(err, err)
        self.assertEqual("researcher:prove", res["for_main"]["skill"])
        self.assertEqual("flat:FND-2", res["for_main"]["args"]["claim"])
        self.assertNotIn("workflow prove.js", labels)

    def _one(self, target, kind, refs, to="researcher@u", role="researcher"):
        row = {"id": "T-3", "kind": kind, "status": "open", "from": "a", "to": to, "final_to": "",
               "refs": refs, "budget_runs": 1, "route": {"how": "skill", "target": target, "why": ""},
               "return": False, "released": False, "over_budget": None}
        return {"instances": [{"name": to, "role": role, "home": "/h", "waiting": 1, "rows": [row]}]}

    def test_cite_explore_and_generalize_run_nested(self):
        res, labels, calls, err = run(INBOX, {"list": [self._one("expert:cite", "cite", [], "expert@t", "expert")],
                                              "workflow cite.js": [{"outcome": "cited", "key": "SW10"}],
                                              "check T-3": [{"exit": 0, "status": "delivered", "detail": ""}]}, {"root": "/a"})
        self.assertIsNone(err, err)
        self.assertEqual(next(c for c in calls if c["label"] == "workflow cite.js")["args"],
                         {"nested": True, "root": "/a", "ticket": "T-3", "home": "/h", "instance": "expert@t", "models": MAXMAP})   # the harness's map, passed on
        res, labels, calls, err = run(INBOX, {"list": [self._one("researcher:explore", "question", ["flat:DIR-2"])],
                                              "workflow explore.js": [{"outcome": "moved", "anomalies": []}],
                                              "check T-3": [{"exit": 0, "status": "delivered", "detail": ""}]}, {"root": "/a"})
        self.assertEqual(next(c for c in calls if c["label"] == "workflow explore.js")["args"]["direction"], "DIR-2")
        res, labels, calls, err = run(INBOX, {"list": [self._one("researcher:generalize", "generalize", ["P-0009"])],
                                              "workflow generalize.js": [{"outcome": "proposed", "to_file": [{"command": "c"}]}]}, {"root": "/a"})
        self.assertIn("falsifier tests are left to file", res["for_main"]["why"])
        self.assertEqual(res["for_main"]["to_file"][0]["command"], "c")

    def test_referee_and_domain_run_nested(self):
        for target, kind, wf in (("expert:referee", "referee", "referee.js"), ("expert:domain", "notation", "domain.js")):
            res, labels, calls, err = run(INBOX, {"list": [self._one(target, kind, [], "expert@t", "expert")],
                                                  "workflow " + wf: [{"outcome": "done", "packet": "P-1"}],
                                                  "check T-3": [{"exit": 0, "status": "delivered", "detail": ""}]},
                                         {"root": "/a", "models": {"expert:referee": "fable"}})
            self.assertIsNone(err, err)
            self.assertEqual(next(c for c in calls if c["label"] == "workflow " + wf)["args"],
                             dict({"nested": True, "root": "/a", "ticket": "T-3", "home": "/h", "models": {"expert:referee": "fable"}},
                                  **({"instance": "expert@t"} if wf == "domain.js" else {})))   # referee.js's instance is an Author
            self.assertIsNone(res["for_main"])

if __name__ == "__main__":
    unittest.main()
