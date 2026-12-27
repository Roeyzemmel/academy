"""The max-tier model of the workflows (T-1682; docs/config.md, "How the map takes effect").

The workflow runtime cannot import across files, so every workflow that launches a max-tier
agent (the prover and the graders) carries the same block (``launchModel`` / ``launchMax``).
This pins that the block is identical in each, that no workflow launches a max-tier agent
around it or hard-codes its model, and runs the block under node: the launch value from the
Models block's map (``args.models``, or the map that block resolved once by ``models.py
launches`` when none was given, #83), a value that is no alias resolved by one clerk stage
running ``models.py agent <name> --launch`` (once per agent and run), an unusable value
launching on the agent file's model, and the retry (2026-12-26): a run that returns nothing is
relaunched once on opus only when it was launched on Fable and one clerk stage running
``lost_run.py`` (test_lost_run.py) says it hit that model's usage limit. The per-workflow runs are in each
plugin's workflow tests; the inbox's one resolution per run in test_inbox_workflow.py.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
NODE = shutil.which("node")
LAUNCHING = ["expert/workflows/verify.js", "expert/workflows/referee.js",
             "researcher/workflows/prove.js", "researcher/workflows/review-experiment.js",
             "researcher/workflows/generalize.js", "academy/workflows/workplan.js"]
MAX_TIER = ("expert:rigor-reviewer", "expert:dependency-settler", "expert:referee", "researcher:experiment-reviewer",
            "researcher:prover")
BLOCK = re.compile(r"^// ---- Max-tier model \(docs/config\.md.*?^const fallbackLine = [^\n]*\n",
                   re.M | re.S)

HARNESS = r"""
const block = require('fs').readFileSync(process.argv[2], 'utf8')
const plan = JSON.parse(process.argv[3])
const calls = []
async function agent(prompt, opts) {
  calls.push({ label: opts.label, agentType: opts.agentType, model: opts.model, prompt })
  const q = plan.answers[opts.label]
  if (!Array.isArray(q) || !q.length) throw new Error('unplanned agent ' + opts.label)
  return q.shift()
}
// the Models block's launch(): an exactModel (resolved, or the fallback) becomes the model
async function launch(prompt, opts) {
  const o = Object.assign({}, opts)
  if (o.exactModel) { o.model = o.exactModel; delete o.exactModel }
  return agent(prompt, o)
}
// the Models block's map (a stub: the real block runs in WithTheModelsBlock)
const prelude = 'const TIER_MODELS = Object.assign({}, A.models || {}); const modelsMap = async () => TIER_MODELS;'
const body = new Function('agent', 'launch', 'A', 'AR', 'ROOT', 'plan', 'return (async () => {' + (plan.real ? '' : prelude) + block + `
  const s = { agentType: 'x:clerk', phase: 'P', notes: [] }
  const results = []
  for (const l of plan.launches) results.push(await launchMax('brief', { label: l.label, agentType: l.agentType, phase: 'P' }, s))
  return { results, notes: s.notes, fallbacks: MODEL_FALLBACKS, line: fallbackLine() }})()`)
body(agent, launch, plan.A, plan.AR || '/acad', '/acad', plan).then(r => console.log(JSON.stringify({ result: r, calls })),
  e => console.log(JSON.stringify({ error: String(e), calls })))
"""


MODELS_BLOCK = re.compile(r"^// ---- Models \(docs/workflows\.md.*?^// ---- end Models\n", re.M | re.S)


def block_of(rel):
    m = BLOCK.search((REPO / rel).read_text(encoding="utf-8"))
    return m.group(0) if m else None


def outside_blocks(rel):
    """The workflow's text without the max-tier block and the Models block (T-0350's
    launch(), which sets the model of every launch)."""
    text = (REPO / rel).read_text(encoding="utf-8").replace(block_of(rel) or "", "")
    return MODELS_BLOCK.sub("", text)


class SameBlockEverywhere(unittest.TestCase):
    def test_every_launching_workflow_carries_the_same_block(self):
        blocks = {rel: block_of(rel) for rel in LAUNCHING}
        self.assertEqual([r for r, b in blocks.items() if not b], [])
        self.assertEqual(len(set(blocks.values())), 1, "the max-tier block differs between workflows")

    def test_no_max_tier_agent_is_launched_around_the_block(self):
        """Every launch of a max-tier agent goes through launchMax, and no workflow hard-codes
        the model of one (verify.js passed model: 'opus', T-1682). A call is the text from
        ``agent(`` or ``launchMax(`` to the next one; its first agentType names the agent."""
        launchers = set()
        for path in sorted(REPO.glob("*/workflows/*.js")):
            rel = path.relative_to(REPO).as_posix()
            text = outside_blocks(rel)
            consts = dict(re.findall(r"const (\w+) = '([a-z]+:[a-z-]+)'", text))
            parts = re.split(r"(\blaunchMax\(|(?<![\w.])(?:agent|launch)\()", text)
            for opener, seg in zip(parts[1::2], parts[2::2]):
                m = re.search(r"agentType: (\w+|'[^']+')", seg)
                if not m:
                    continue
                name = consts.get(m.group(1), m.group(1).strip("'"))
                if name in MAX_TIER:
                    self.assertEqual(opener, "launchMax(", "%s launches %s without launchMax" % (rel, name))
                    launchers.add(rel)
            if rel in LAUNCHING:
                self.assertNotRegex(text, r"model: '(opus|fable)'", rel)
        self.assertEqual(sorted(launchers), sorted(LAUNCHING))


class LaunchSites(unittest.TestCase):
    """The launch sites of every workflow, outside the block (test-engineer's review of 1f149b8)."""

    @staticmethod
    def segments():
        for path in sorted(REPO.glob("*/workflows/*.js")):
            rel = path.relative_to(REPO).as_posix()
            text = outside_blocks(rel)
            consts = dict(re.findall(r"const (\w+) = '([a-z]+:[a-z-]+)'", text))
            parts = re.split(r"(\blaunchMax\(|(?<![\w.])(?:agent|launch)\()", text)
            for opener, seg in zip(parts[1::2], parts[2::2]):
                yield rel, opener, seg, consts, text

    def test_every_launch_names_its_agent_type(self):
        for rel, opener, seg, _c, _t in self.segments():
            self.assertIn("agentType:", seg, "%s: an %s call without agentType" % (rel, opener))

    def test_a_max_tier_agent_is_only_ever_the_agent_of_a_launch_max(self):
        for rel, opener, seg, consts, _t in self.segments():
            types = [consts.get(t, t.strip("'")) for t in re.findall(r"agentType: (\w+|'[^']+')", seg)]
            for k, name in enumerate(types):
                if name in MAX_TIER:
                    self.assertEqual((opener, k), ("launchMax(", 0), "%s: %s launched outside launchMax" % (rel, name))

    def test_no_launching_workflow_sets_a_model_outside_the_block(self):
        for rel in LAUNCHING:
            self.assertNotRegex(outside_blocks(rel), r"\bmodel\s*:", rel)


@unittest.skipUnless(NODE, "node is not installed")
class TheBlock(unittest.TestCase):
    def run_block(self, launches, answers, models=None):
        d = tempfile.mkdtemp(prefix="acad-max-")
        self.addCleanup(shutil.rmtree, d, True)
        h, b = os.path.join(d, "h.js"), os.path.join(d, "b.js")
        with open(h, "w", encoding="utf-8") as fh:
            fh.write(HARNESS)
        with open(b, "w", encoding="utf-8") as fh:
            fh.write(block_of(LAUNCHING[0]))
        plan = {"A": {"models": models} if models is not None else {},
                "launches": [{"label": l, "agentType": t} for l, t in launches], "answers": answers}
        p = subprocess.run([NODE, h, b, json.dumps(plan)], capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertNotIn("error", out, out.get("error"))
        return out["result"], out["calls"]

    def test_the_args_give_the_model_and_no_stage_runs(self):
        res, calls = self.run_block([("run A", "expert:rigor-reviewer")], {"run A": ["v"]},
                                    {"expert:rigor-reviewer": "fable"})
        self.assertEqual([(c["label"], c["model"]) for c in calls], [("run A", "fable")])
        self.assertEqual(res["results"], ["v"])
        self.assertEqual(res["notes"], [])

    def test_a_value_that_is_no_alias_is_resolved_once_by_a_clerk_stage(self):
        res, calls = self.run_block(
            [("run A", "expert:rigor-reviewer"), ("run B", "expert:rigor-reviewer")],
            {"model expert:rigor-reviewer": [{"output": "fable\n"}], "run A": ["a"], "run B": ["b"]},
            {"expert:rigor-reviewer": "claude-fable-5-2"})
        self.assertEqual([(c["label"], c.get("model")) for c in calls],
                         [("model expert:rigor-reviewer", None), ("run A", "fable"), ("run B", "fable")])
        self.assertEqual(calls[0]["agentType"], "x:clerk")
        self.assertIn("py /acad/academy/scripts/models.py agent expert:rigor-reviewer --launch", calls[0]["prompt"])

    def test_an_agent_the_map_leaves_out_runs_on_its_file_model_with_no_stage(self):
        res, calls = self.run_block([("attempt", "researcher:prover")], {"attempt": ["x"]}, {})
        self.assertEqual([(c["label"], c.get("model")) for c in calls], [("attempt", None)])
        self.assertEqual(res["notes"], [])

    def test_an_unusable_value_launches_on_the_file_model_and_is_noted(self):
        res, calls = self.run_block([("attempt", "researcher:prover")],
                                    {"model researcher:prover": [{"output": "models: workspace.json not found"}],
                                     "attempt": ["x"]}, {"researcher:prover": "fable-ish"})
        self.assertNotIn("model", calls[-1])
        self.assertIn("was not resolved", " ".join(res["notes"]))
        # a full id in args.models is no alias: resolved by the stage instead
        res, calls = self.run_block([("attempt", "researcher:prover")],
                                    {"model researcher:prover": [{"output": "fable"}], "attempt": ["x"]},
                                    {"researcher:prover": "claude-fable-5-2"})
        self.assertEqual(calls[-1]["model"], "fable")
        self.assertIn("no launch alias", " ".join(res["notes"]))

    # ---- the retry: Fable, and a usage limit of that model on record; nothing else
    LIMIT = "You've hit your Fable limit \u00b7 resets 8pm (UTC)"

    @staticmethod
    def cause(verdict, model, cause="why", **extra):
        """The stage's answer: what lost_run.py prints."""
        return [{"output": json.dumps(dict({"verdict": verdict, "model": model, "cause": cause,
                                            "label": "referee", "run": "a1"}, **extra)) + "\n"}]

    def lose(self, given, answer, relaunch=None):
        """A lost referee run: the map's launch value (None: the map leaves the agent out),
        what the cause stage answers (None: no stage is planned), the relaunch's answer."""
        plan = {"referee": [None]}
        if answer is not None:
            plan["cause of referee"] = answer
        if relaunch is not None:
            plan["referee (opus fallback)"] = relaunch
        return self.run_block([("referee", "expert:referee")], plan,
                              {"expert:referee": given} if given else {})

    def assert_not_relaunched(self, res, calls, *labels):
        self.assertEqual([c["label"] for c in calls], ["referee"] + list(labels))
        self.assertEqual((res["results"], res["fallbacks"], res["line"]), ([None], [], ""))

    def test_fable_on_its_usage_limit_is_relaunched_once_on_opus(self):
        res, calls = self.lose("fable", self.cause("usage-limit", "fable", self.LIMIT), ["report"])
        self.assertEqual([(c["label"], c.get("model")) for c in calls],
                         [("referee", "fable"), ("cause of referee", None), ("referee (opus fallback)", "opus")])
        self.assertEqual(res["results"], ["report"])
        self.assertEqual(res["fallbacks"], ["referee: fable -> opus"])
        self.assertEqual(res["line"], "; model fallback: referee: fable -> opus")
        self.assertEqual(len(res["notes"]), 1)
        self.assertIn("relaunched once on opus", res["notes"][0])
        self.assertIn(self.LIMIT, res["notes"][0])
        # the lost run may have filed or written something: the relaunch is told to check first
        self.assertEqual(calls[2]["prompt"], "A previous run of this stage was cut off: check what it already did "
                         "(files written, tickets filed) before doing it again.\nbrief")
        self.assertEqual(calls[0]["prompt"], "brief")

    def test_the_cause_stage_is_a_clerk_running_the_script(self):
        _res, calls = self.lose("fable", self.cause("other", "fable"))
        self.assertEqual(calls[1]["agentType"], "x:clerk")
        self.assertIn('py /acad/academy/scripts/lost_run.py --label "referee" --agent expert:referee', calls[1]["prompt"])
        sys.path.insert(0, str(REPO / "academy" / "scripts"))
        import lost_run                                     # the script finds its caller by this label
        self.assertEqual(calls[1]["label"], lost_run.STAGE_PREFIX + "referee")

    def cause_commands(self, ar, **extra):
        plan = {"A": dict({"models": {"expert:referee": "fable"}}, **extra), "AR": ar,
                "launches": [{"label": "referee", "agentType": "expert:referee"}] * 2,
                "answers": {"referee": [None, None], "cause of referee": self.cause("other", "fable") * 2}}
        d = tempfile.mkdtemp(prefix="acad-max-")
        self.addCleanup(shutil.rmtree, d, True)
        h, b = os.path.join(d, "h.js"), os.path.join(d, "b.js")
        with open(h, "w", encoding="utf-8") as fh:
            fh.write(HARNESS)
        with open(b, "w", encoding="utf-8") as fh:
            fh.write(block_of(LAUNCHING[0]))
        p = subprocess.run([NODE, h, b, json.dumps(plan)], capture_output=True, text=True, timeout=60)
        calls = json.loads(p.stdout.strip().splitlines()[-1])["calls"]
        return [re.search(r"`(py [^`]*)`", c["prompt"]).group(1) for c in calls if c["label"] == "cause of referee"]

    def test_a_pinned_run_calls_the_script_of_the_main_checkout(self):
        """#187: the permission rule names that path; the script reads no pinned code."""
        for ar, want in (("/w/academy", "/w/academy"), ("/w/academy/.worktrees/run-0123456789ab", "/w/academy"),
                         ("C:\\w\\academy\\.worktrees\\run-0123456789ab", "C:\\w\\academy"),
                         ("/w/academy/.worktrees/feature", "/w/academy/.worktrees/feature"),
                         ("/w/.worktrees/run-0123456789ab/x", "/w/.worktrees/run-0123456789ab/x")):
            for cmd in self.cause_commands(ar):
                self.assertTrue(cmd.startswith("py %s/academy/scripts/lost_run.py --label " % want), cmd)

    def test_each_question_carries_its_own_token(self):
        token = lambda c: re.search(r" --token ([0-9a-f]{16})$", c).group(1)      # noqa: E731
        one, two = map(token, self.cause_commands("/w/academy", claim="s1:X-1"))
        other, _ = map(token, self.cause_commands("/w/academy", claim="s1:X-2"))
        self.assertEqual(len({one, two, other}), 3)
        self.assertEqual(one, token(self.cause_commands("/w/academy", claim="s1:X-1")[0]))   # a resume asks the same

    def test_fable_lost_for_another_cause_is_not_relaunched(self):
        res, calls = self.lose("fable", self.cause("other", "fable", "You've hit your 5-hour limit"))
        self.assert_not_relaunched(res, calls, "cause of referee")
        self.assertIn("5-hour limit", " ".join(res["notes"]))
        self.assertIn("not relaunched", " ".join(res["notes"]))

    def test_fable_lost_for_an_unknown_cause_is_not_relaunched(self):
        for answer in (self.cause("unknown", "fable"), [None], [{"output": ""}],
                       [{"output": "python3: can't open file lost_run.py"}],
                       [{"output": "The run hit its usage-limit on fable."}],
                       [{"output": "[]"}], [{"output": "null"}],
                       [{"output": '{"verdict": ["usage-limit"], "model": "fable"}'}],
                       self.cause("usage-limit", None), self.cause("Usage-Limit", "fable")):
            with self.subTest(answer=answer):
                res, calls = self.lose("fable", list(answer))
                self.assert_not_relaunched(res, calls, "cause of referee")
                self.assertIn("not relaunched", " ".join(res["notes"]))

    def test_opus_is_never_relaunched(self):
        # named by the map: no stage is spent, the retry is for Fable alone
        res, calls = self.lose("opus", None)
        self.assert_not_relaunched(res, calls)
        # the agent file's model (the map leaves it out): the model on record decides
        res, calls = self.lose(None, self.cause("usage-limit", "opus", "You've hit your Opus limit"))
        self.assert_not_relaunched(res, calls, "cause of referee")
        self.assertIn("Opus limit", " ".join(res["notes"]))

    def test_an_agent_file_that_says_fable_is_fable(self):
        """The map leaves the agent out, so the script does not know the model: it is the one
        Claude Code recorded for the lost run, never a guess."""
        res, calls = self.lose(None, self.cause("usage-limit", "fable"), ["report"])
        self.assertEqual([(c["label"], c.get("model")) for c in calls],
                         [("referee", None), ("cause of referee", None), ("referee (opus fallback)", "opus")])
        self.assertEqual(res["fallbacks"], ["referee: fable -> opus"])

    def test_the_map_said_fable_but_the_run_was_not(self):
        res, calls = self.lose("fable", self.cause("usage-limit", "opus"))
        self.assert_not_relaunched(res, calls, "cause of referee")

    def test_a_second_failure_is_not_relaunched(self):
        res, calls = self.lose("fable", self.cause("usage-limit", "fable"), [None])
        self.assertEqual([c["label"] for c in calls], ["referee", "cause of referee", "referee (opus fallback)"])
        self.assertEqual(res["results"], [None])

    def test_a_code_fence_around_the_answer_is_read(self):
        out = self.cause("usage-limit", "fable")[0]["output"]
        res, _calls = self.lose("fable", [{"output": "```json\n%s```" % out}], ["report"])
        self.assertEqual(res["results"], ["report"])

    def test_a_label_cannot_leave_its_quotes(self):
        _res, calls = self.run_block([('run "$(x)`', "expert:referee")],
                                     {'run "$(x)`': [None], 'cause of run "$(x)`': self.cause("other", "fable")},
                                     {"expert:referee": "fable"})
        self.assertIn('--label "run (x)" --agent', calls[1]["prompt"])


@unittest.skipUnless(NODE, "node is not installed")
class WithTheModelsBlock(unittest.TestCase):
    """The max-tier block run on the real Models block's launch() (T-1682 on T-0350):
    the review of 338addd found a resolved value lost to a raw map entry, and a clerk
    stage spent on a map the skill passed as {}."""

    def run_both(self, launches, answers, models):
        d = tempfile.mkdtemp(prefix="acad-max2-")
        self.addCleanup(shutil.rmtree, d, True)
        h, b = os.path.join(d, "h.js"), os.path.join(d, "b.js")
        src = (REPO / LAUNCHING[0]).read_text(encoding="utf-8")
        both = MODELS_BLOCK.search(src).group(0) + block_of(LAUNCHING[0])
        harness = HARNESS.replace("const body = new Function('agent', 'launch', ",
                                  "const body = new Function('agent', 'launch_unused', ")
        assert harness != HARNESS
        with open(h, "w", encoding="utf-8") as fh:
            fh.write(harness)
        with open(b, "w", encoding="utf-8") as fh:
            fh.write(both)
        plan = {"A": {"models": models} if models is not None else {}, "real": True,
                "launches": [{"label": l, "agentType": t} for l, t in launches], "answers": answers}
        p = subprocess.run([NODE, h, b, json.dumps(plan)], capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertNotIn("error", out, out.get("error"))
        return out["result"], out["calls"]

    def test_without_a_map_the_models_block_resolves_it_once_and_no_agent_stage_runs(self):
        """#83: no args.models used to mean one models.py agent stage per max-tier agent, and
        an inbox passed {} down instead, which launched the graders on their file's opus."""
        printed = json.dumps({"expert:rigor-reviewer": "fable", "researcher:prover": "fable", "tier:max": "fable"})
        res, calls = self.run_both([("run A", "expert:rigor-reviewer"), ("attempt", "researcher:prover"),
                                    ("run B", "expert:rigor-reviewer")],
                                   {"models": [{"output": printed}], "run A": ["a"], "attempt": ["p"], "run B": ["b"]},
                                   None)
        self.assertEqual([(c["label"], c["model"]) for c in calls],
                         [("models", "haiku"), ("run A", "fable"), ("attempt", "fable"), ("run B", "fable")])
        self.assertIn("models.py launches", calls[0]["prompt"])
        self.assertEqual(res["results"], ["a", "p", "b"])
        self.assertEqual(res["notes"], [])

    def test_a_resolved_value_wins_over_a_raw_map_entry(self):
        res, calls = self.run_both([("run A", "expert:rigor-reviewer")],
                                   {"model expert:rigor-reviewer": [{"output": "sonnet"}], "run A": ["v"]},
                                   {"expert:rigor-reviewer": "claude-sonnet-4"})
        self.assertEqual(calls[-1]["model"], "sonnet")

    def test_an_empty_map_passed_runs_no_stage(self):
        res, calls = self.run_both([("run A", "expert:rigor-reviewer")], {"run A": ["v"]}, {})
        self.assertEqual([c["label"] for c in calls], ["run A"])
        self.assertIsNone(calls[0].get("model"))

    def test_the_fallback_beats_the_map(self):
        limit = [{"output": json.dumps({"verdict": "usage-limit", "model": "fable", "cause": "c"})}]
        res, calls = self.run_both([("run A", "expert:rigor-reviewer")],
                                   {"run A": [None], "cause of run A": limit, "run A (opus fallback)": ["v"]},
                                   {"expert:rigor-reviewer": "fable"})
        self.assertEqual([c.get("model") for c in calls], ["fable", None, "opus"])
        self.assertEqual(res["results"], ["v"])


if __name__ == "__main__":
    unittest.main()
