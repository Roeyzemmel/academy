"""The prove workflow (workflows/prove.js), 2026-10-31: an attack-only run first when none
exists, the outcome read from the attempt file, a verify ticket only for a complete attempt
(filed by the prover, checked), nothing above sketch. Since 2026-11-20 (the human's design):
the attempt goes ahead with no falsifier on record (a failed or incomplete attempt files one
through lead-researcher; the result and the verify ask say whether one is on record), a clerk stage lists the
related registry statements for the prover's brief (cite, never reprove), and the attempt
declares its dependencies in its frontmatter: a complete attempt without them is not filed.
Under node with a fake agent(); skipped without node."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "workflows", "prove.js")
NODE = shutil.which("node")

#: what lost_run.py prints for a Fable run stopped by Fable's own limit
HIT_LIMIT = {"output": '{"verdict": "usage-limit", "model": "fable", "cause": "You\'ve hit your Fable limit"}'}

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
const body = new Function('args', 'agent', 'phase', 'log', 'return (async () => {' + src + '})()')
// the stage-order tests run nested, as from the inbox (no ship stage); the ship tests pass nested: false
// the max-tier launch models as the inbox passes them (T-1682); a test passes models: null to resolve them
body(Object.assign({ nested: true, models: { 'expert:rigor-reviewer': 'fable', 'expert:referee': 'fable', 'researcher:experiment-reviewer': 'fable', 'researcher:prover': 'fable' } }, plan.__args), agent, () => {}, () => {}).then(
  r => console.log(JSON.stringify({ result: r, calls })),
  e => console.log(JSON.stringify({ error: String(e), calls })))
"""


def state(**kw):
    s = {"ok": True, "stop_reason": "", "status": "open", "unsettled_inputs": [], "attempts": [],
         "falsified": True, "falsifier_evidence": "explore D-1", "attack_exists": True,
         "statement_hash": "0123456789abcdef", "falsifier_statement_hash": "0123456789abcdef"}
    s.update(kw)
    return s


MOVE = {"ok": True, "detail": ""}
# #85: a repair records, before its attempt, the proof its status was reviewed on
REPAIR_BEFORE = {"confirmed_pass": "2026-11-01-T-0007", "reviewed_proof": "proofs/GEO-3/attempt-1.md",
                 "reviewed_proof_hash": "aaaa1111bbbb", "proof": "proofs/GEO-3/attempt-1.md"}
RELATED_NONE = {"related": [], "queries": ["registry.py find GEO"]}
WAIVER_NONE = {"ok": True, "waived": False, "why": "no cowork on the ticket"}
INPUTS_NONE = {"ok": True, "rows": []}
# #127 phase 3d: the step parse (registry.py steps --json --prove) of a clean stepped attempt
STEPS_CLEAN = {"ran": True, "exit_code": 0, "form": "steps", "stepped": True, "composite": False,
               "violations": [], "gap_steps": [], "gaps": []}


def done(**kw):
    """The outcome stage's answer for a complete attempt that declares its dependencies."""
    o = {"exists": True, "outcome": "complete", "gaps": [], "objects": [],
         "dependencies_declared": True, "dependencies": [], "inputs_listed": [], "inputs_not_used": []}
    o.update(kw)
    return o


@unittest.skipUnless(NODE, "node is not installed")
class ProveTests(unittest.TestCase):
    def run_wf(self, plan, **args):
        a = {"claim": "flat:GEO-3", "home": "/h/nb", "ticket": "T-0010"}
        a.update(args)
        plan = dict(plan, __args=a)
        # 2026-11-20: every run past the state stage has the related-statements clerk stage;
        # a plan that does not care gets an empty answer
        plan.setdefault("related", [RELATED_NONE])
        # #126: the scoped-waiver stage (only before a falsifier would be filed) finds none, and
        # the inputs stage (only for a complete attempt resting on unreviewed inputs) links none
        plan.setdefault("waiver", [WAIVER_NONE])
        plan.setdefault("inputs", [INPUTS_NONE])
        # #127 phase 3d: the steps stage (only for a stepped attempt, or one that may owe the
        # step form) reads a clean parse
        plan.setdefault("steps", [STEPS_CLEAN])
        d = tempfile.mkdtemp(prefix="acad-pv-")
        self.addCleanup(shutil.rmtree, d, True)
        h = os.path.join(d, "h.js")
        with open(h, "w", encoding="utf-8") as fh:
            fh.write(HARNESS)
        p = subprocess.run([NODE, h, SCRIPT, json.dumps(plan)], capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertNotIn("error", out, out.get("error"))
        return out["result"], [c["label"] for c in out["calls"]], out["calls"]

    # ---- 2026-11-20: attempt first, related statements, declared dependencies ----------------

    def test_no_falsifier_on_record_still_gets_an_attempt(self):
        """Was test_no_falsifier_means_explore_first (needs-explore, nothing attempted): the
        attempt goes ahead (a falsifier is triggered by a failed attempt or a GAP verdict) and the
        result and the verify ask say that none is on record."""
        res, labels, calls = self.run_wf(dict(self.COMPLETE, state=[state(falsified=False, falsifier_source="none")]))
        self.assertNotIn("needs_explore", res)
        self.assertIn("attempt", labels)
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertFalse(res["falsifier_on_record"])
        self.assertEqual(res["falsifier_source"], "none")
        filed = next(c for c in calls if c["label"] == "file verify")["prompt"]
        self.assertIn("no falsifier on record", filed)
        self.assertIn("no falsifier on record", calls[-1]["prompt"])          # the delivered result line

    def test_a_falsifier_on_record_is_named_in_the_verify_ask(self):
        res, labels, calls = self.run_wf(dict(self.COMPLETE, state=[state(falsifier_source="claim", falsifier_evidence="T-0099 delivered: none up to 12")]))
        self.assertTrue(res["falsifier_on_record"])
        filed = next(c for c in calls if c["label"] == "file verify")["prompt"]
        self.assertIn("falsifier on record: claim", filed)
        self.assertIn("T-0099 delivered", filed)

    RELATED = {"related": [
        {"id": "flat:GEO-7", "status": "open", "statement": "an open neighbour"},
        {"id": "paper:lem:unfold", "status": "proved", "statement": "the unfolding is a translation surface"},
        {"id": "flat:GEO-3", "status": "open", "statement": "the claim itself"},
        {"id": "flat:GEO-5", "status": "proved-modulo", "statement": "a modulo result"},
        {"id": "paper:lem:unfold", "status": "proved", "statement": "a duplicate row"}],
        "queries": ["registry.py find unfolding", "registry.py --repo paper grep unfolding"]}

    @staticmethod
    def confirm(rel, missing=(), status=None, claim="flat:GEO-3"):
        """The confirm stage's answer: every listed id found (claims_show), but those in missing."""
        status = status or {}
        return {"claim_id": claim, "rows": [
            {"id": r["id"], "qualified": r["id"], "found": r["id"] not in missing,
             "status": status.get(r["id"], r["status"]) if r["id"] not in missing else ""}
            for r in rel["related"]]}

    def test_the_prover_brief_carries_the_related_statements(self):
        res, labels, calls = self.run_wf(dict(self.COMPLETE, related=[self.RELATED], **{"confirm related": [self.confirm(self.RELATED)]}))
        self.assertLess(labels.index("related"), labels.index("confirm related"))
        self.assertLess(labels.index("confirm related"), labels.index("attempt"))
        rel = calls[labels.index("related")]
        self.assertEqual(rel["agentType"], "researcher:review-clerk")
        self.assertIn("paper:", rel["prompt"])
        prompt = next(c for c in calls if c["label"] == "attempt")["prompt"]
        self.assertIn("paper:lem:unfold (proved): the unfolding is a translation surface", prompt)
        self.assertIn("flat:GEO-5 (proved-modulo)", prompt)
        self.assertNotIn("the claim itself", prompt)                     # the claim is not its own input
        self.assertEqual(prompt.count("paper:lem:unfold (proved)"), 1)    # deduplicated
        # proved and proved-modulo first
        self.assertLess(prompt.index("paper:lem:unfold"), prompt.index("flat:GEO-7"))
        self.assertLess(prompt.index("flat:GEO-5"), prompt.index("flat:GEO-7"))
        for duty in ("never reprove", "used as input", "or why not"):
            self.assertIn(duty, prompt)
        self.assertEqual([r["id"] for r in res["related"]], ["paper:lem:unfold", "flat:GEO-5", "flat:GEO-7"])

    def test_related_ids_are_confirmed_and_an_unconfirmed_one_is_dropped(self):
        """Review of fd04646, finding 4: each listed id is checked with claims_show by one clerk
        stage; one it could not confirm is dropped (noted), and the confirmed status stands."""
        conf = self.confirm(self.RELATED, missing=("flat:GEO-5",), status={"flat:GEO-7": "proved"})
        res, labels, calls = self.run_wf(dict(self.COMPLETE, related=[self.RELATED], **{"confirm related": [conf]}))
        c = calls[labels.index("confirm related")]
        self.assertEqual(c["agentType"], "researcher:review-clerk")
        self.assertIn("claims_show", c["prompt"])
        for i in ("flat:GEO-7", "paper:lem:unfold", "flat:GEO-5"):
            self.assertIn(i, c["prompt"])
        self.assertEqual(c["prompt"].count("paper:lem:unfold"), 1)          # asked once
        self.assertEqual([(r["id"], r["status"]) for r in res["related"]], [("flat:GEO-7", "proved"), ("paper:lem:unfold", "proved")])   # both proved: the clerk's order
        prompt = next(x for x in calls if x["label"] == "attempt")["prompt"]
        self.assertNotIn("flat:GEO-5", prompt)
        self.assertIn("flat:GEO-5", " ".join(res["notes"]))
        self.assertIn("not confirmed", " ".join(res["notes"]))
        # a confirm stage that returns nothing confirms none: the prover searches itself
        res, labels, calls = self.run_wf(dict(self.COMPLETE, related=[self.RELATED], **{"confirm related": [None]}))
        self.assertEqual(res["related"], [])
        self.assertIn("search it yourself", next(x for x in calls if x["label"] == "attempt")["prompt"])
        self.assertEqual(res["outcome"], "verify-filed")

    def test_related_dedupe_compares_qualified_ids(self):
        """Review of fd04646, finding 4: s1:GEO-3 is not the claim flat:GEO-3, and flat:GEO-7
        and s1:GEO-7 are two statements; a bare listed id is resolved by the confirm stage."""
        rel = {"related": [{"id": "s1:GEO-3", "status": "proved", "statement": "another notebook's GEO-3"},
                           {"id": "s1:GEO-7", "status": "proved", "statement": "s1 seven"},
                           {"id": "flat:GEO-7", "status": "open", "statement": "flat seven"},
                           {"id": "GEO-3", "status": "open", "statement": "the claim, written bare"},
                           {"id": "lem:unfold", "status": "proved", "statement": "bare paper lemma"},
                           {"id": "paper:lem:unfold", "status": "proved", "statement": "the same lemma"}], "queries": []}
        conf = self.confirm(rel)
        for row in conf["rows"]:
            if row["id"] == "GEO-3":
                row["qualified"] = "flat:GEO-3"
            if row["id"] == "lem:unfold":
                row["qualified"] = "paper:lem:unfold"
        res, labels, calls = self.run_wf(dict(self.COMPLETE, related=[rel], **{"confirm related": [conf]}))
        self.assertEqual([r["id"] for r in res["related"]], ["s1:GEO-3", "s1:GEO-7", "paper:lem:unfold", "flat:GEO-7"])
        # a confirmed id that is not the listed one is dropped (second look at 864cc32)
        rel2 = {"related": [{"id": "s1:GEO-9", "status": "proved", "statement": "nine"}], "queries": []}
        conf2 = self.confirm(rel2)
        conf2["rows"][0]["qualified"] = "s1:GEO-90"
        res, labels, calls = self.run_wf(dict(self.COMPLETE, related=[rel2], **{"confirm related": [conf2]}))
        self.assertEqual(res["related"], [])
        self.assertIn("confirmed as s1:GEO-90", " ".join(res["notes"]))

    def test_the_related_list_is_capped_and_a_lost_stage_is_noted(self):
        many = {"related": [{"id": "flat:X-%d" % i, "status": "proved", "statement": "s%d" % i} for i in range(20)], "queries": []}
        res, labels, calls = self.run_wf(dict(self.COMPLETE, related=[many], **{"confirm related": [self.confirm(many)]}))
        self.assertEqual(len(res["related"]), 12)
        res, labels, calls = self.run_wf(dict(self.COMPLETE, related=[None]))
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertIn("related-statements stage returned nothing", " ".join(res["notes"]))
        self.assertNotIn("confirm related", labels)                             # nothing to confirm

    def test_the_declared_dependencies_go_to_the_result_and_the_verify_ticket(self):
        deps = ["paper:lem:unfold", "bib:LMW16#Theorem 11"]
        plan = dict(self.COMPLETE, outcome=[done(dependencies=deps, inputs_listed=["lem:unfold", "bib:LMW16#Theorem 11"])],
                    **{"check verify": [{"found": True, "to": "expert@t", "kind": "verify",
                                         "refs": ["flat:GEO-3", "file:x", "paper:lem:unfold", "bib:LMW16#Theorem 11"]}]})
        res, labels, calls = self.run_wf(plan)
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertEqual(res["dependencies"], deps)
        o = next(c for c in calls if c["label"] == "outcome")["prompt"]
        self.assertIn("dependencies:", o)
        filed = next(c for c in calls if c["label"] == "file verify")["prompt"]
        self.assertIn("paper:lem:unfold, bib:LMW16#Theorem 11]", filed)     # in refs
        self.assertIn("dependencies: paper:lem:unfold; bib:LMW16#Theorem 11", filed)   # in the ask
        self.assertNotIn("ANOMALY", " ".join(res["notes"]))
        # a filed ticket that drops a dependency from its refs is an anomaly
        plan["check verify"] = [{"found": True, "to": "expert@t", "kind": "verify", "refs": ["flat:GEO-3", "file:x"]}]
        res, labels, calls = self.run_wf(plan)
        self.assertIn("ANOMALY", " ".join(res["notes"]))
        self.assertIn("bib:LMW16#Theorem 11", " ".join(res["notes"]))

    def test_an_attempt_without_declared_dependencies_is_not_complete(self):
        """After one fix round that leaves them undeclared (review of fd04646, finding 3)."""
        for o in (done(dependencies_declared=False),                                   # no dependencies: in the frontmatter
                  done(dependencies=["flat:GEO-2"], inputs_listed=["flat:GEO-2", "bib:K#1"]),    # an input left out of it
                  done(dependencies=[], inputs_listed=["flat:GEO-2"])):                # an empty list, an input used
            plan = dict(self.COMPLETE, outcome=[o], **{"fix dependencies": ["fixed"], "outcome (after fix)": [o]})
            res, labels, calls = self.run_wf(plan)
            self.assertEqual(res["outcome"], "attempt-incomplete", o)
            self.assertEqual(labels.count("fix dependencies"), 1, o)                  # one fix round, no more
            self.assertNotIn("file verify", labels)
            self.assertIn("dependencies", calls[-1]["prompt"])                         # the delivered result says why
            self.assertIn("after one fix round", calls[-1]["prompt"])
        self.assertIn("flat:GEO-2", " ".join(res["dependency_gaps"]))                 # the empty list names what it uses
        # the attempt prompt asks for the list
        prompt = next(c for c in calls if c["label"] == "attempt")["prompt"]
        self.assertIn("dependencies:", prompt)

    def test_undeclared_dependencies_get_one_fix_round_of_the_same_file(self):
        """Review of fd04646, finding 3: the prover is asked once to fix the frontmatter of
        the same attempt file, the outcome is read again, and a fixed list is filed."""
        bad = done(dependencies=[], inputs_listed=["paper:lem:unfold"])
        good = done(dependencies=["paper:lem:unfold"], inputs_listed=["paper:lem:unfold"])
        plan = dict(self.COMPLETE, outcome=[bad], **{"fix dependencies": ["fixed"], "outcome (after fix)": [good],
                    "check verify": [{"found": True, "to": "expert@t", "kind": "verify", "refs": ["flat:GEO-3", "paper:lem:unfold"]}]})
        res, labels, calls = self.run_wf(plan)
        self.assertEqual(labels[labels.index("outcome"):labels.index("file verify")], ["outcome", "fix dependencies", "outcome (after fix)"])
        fix = calls[labels.index("fix dependencies")]
        self.assertEqual(fix["agentType"], "researcher:prover")
        self.assertEqual(fix["model"], "fable")                                        # the prover's max-tier model
        for s in ("proofs/GEO-3/attempt-2.md", "dependencies:", "same attempt file", "paper:lem:unfold"):
            self.assertIn(s, fix["prompt"])
        self.assertIn("proofs/GEO-3/attempt-2.md", calls[labels.index("outcome (after fix)")]["prompt"])
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertEqual(res["dependencies"], ["paper:lem:unfold"])
        self.assertIn("fix round", " ".join(res["notes"]))
        # an incomplete attempt (gaps, or not complete) gets no fix round: nothing would be filed anyway
        res, labels, calls = self.run_wf(dict(self.COMPLETE, outcome=[done(outcome="partial", gaps=["step 2"], dependencies_declared=False)]))
        self.assertEqual(res["outcome"], "attempt-incomplete")
        self.assertNotIn("fix dependencies", labels)

    def test_an_input_marked_not_used_need_not_be_declared(self):
        o = done(dependencies=["flat:GEO-2"], inputs_listed=["flat:GEO-2", "flat:GEO-9"], inputs_not_used=["flat:GEO-9"])
        res, labels, calls = self.run_wf(dict(self.COMPLETE, outcome=[o]))
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertNotIn("fix dependencies", labels)
        self.assertIn("not used", calls[labels.index("outcome")]["prompt"])           # the clerk is asked for them
        # an empty list is declared only when the Inputs section names no input it uses
        o = done(dependencies=[], inputs_listed=["flat:GEO-9"], inputs_not_used=["flat:GEO-9"])
        res, labels, calls = self.run_wf(dict(self.COMPLETE, outcome=[o]))
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertIn("dependencies: none declared", calls[labels.index("file verify")]["prompt"])

    def test_the_attempt_template_declares_no_dependencies_by_default(self):
        """An untouched template must not read as declared (review of fd04646, finding 3):
        its frontmatter carries no dependencies: key; the comment says how to add it."""
        tpl = os.path.join(os.path.dirname(HERE), "templates", "notebook", "_templates", "attempt.md")
        with open(tpl, encoding="utf-8") as fh:
            text = fh.read()
        front = text.split("---")[1]
        self.assertNotRegex(front, r"(?m)^dependencies:")
        body = text.split("---", 2)[2]
        self.assertIn("frontmatter key `dependencies`", body)                       # how to add it
        self.assertIn("an empty list only for a", body)
        # no body line starts like the key, which a reader could take for a declaration
        self.assertNotRegex(body, r"(?m)^dependencies:")

    def test_a_complete_attempt_files_a_checked_verify_ticket(self):
        res, labels, calls = self.run_wf({
            "state": [state(attack_exists=False)], "attack": ["no counterexample"],
            "attempt path": [{"path": "proofs/GEO-3/attempt-2.md"}], "attempt": ["done, complete"],
            "outcome": [done()],
            "file verify": [{"ticket": "T-0020", "proposal": "T-0021", "refusal": ""}],
            "check verify": [{"found": True, "to": "expert@t", "kind": "verify", "refs": ["flat:GEO-3", "file:x"]}],
            "close": [MOVE]})
        # 2026-11-20: the related-statements clerk stage runs after the state stage
        self.assertEqual(labels, ["state", "related", "attack", "attempt path", "attempt", "outcome", "file verify",
                                  "check verify", "close"])
        self.assertEqual(res["outcome"], "verify-filed")
        f = next(c for c in calls if c["label"] == "file verify")
        self.assertEqual(f["agentType"], "researcher:prover")
        self.assertIn("propose sketch", f["prompt"])          # the claim was open
        self.assertIn("T-0020", next(c for c in calls if c["label"] == "close")["prompt"])

    COMPLETE = {"state": [state(attack_exists=False)], "attack": ["none"],
                "attempt path": [{"path": "proofs/GEO-3/attempt-2.md"}], "attempt": ["done"],
                "outcome": [done()],
                "file verify": [{"ticket": "T-0020", "proposal": "", "refusal": ""}],
                "check verify": [{"found": True, "to": "expert@t", "kind": "verify", "refs": ["flat:GEO-3"]}],
                "close": [MOVE]}

    # ---- #124: a state stage that leaves out attack_exists costs no run ----------------------

    # -- #189: the claim is checked against the ticket's own words before the ticket is taken
    def test_a_ticket_whose_subject_is_another_claim_is_not_started(self):
        why = "refs hold new:s1: register the new claim first (claims_new)"
        res, labels, calls = self.run_wf({"state": [state(ok=False, subject_ok=False, subject_why=why)]})
        self.assertEqual(labels, ["state"])
        self.assertEqual((res["outcome"], res["subject_refused"]), ("not-started", True))
        self.assertIn("new:s1", res["reason"])
        # the code decides on the script's word, not on the stage's ok
        res, labels, _c = self.run_wf({"state": [state(subject_ok=False, subject_why=why)]})
        self.assertEqual((labels, res["outcome"]), (["state"], "not-started"))
        p = calls[0]["prompt"]
        self.assertIn("prove_inputs.py subject --claim flat:GEO-3 --ticket T-0010", p)
        self.assertLess(p.index("prove_inputs.py subject"), p.index("open -> accepted"))
        self.assertNotIn("subject_ok", calls[0]["schema"]["required"])

    def test_an_item_is_proved_as_an_item_of_its_record(self):
        """#198: the ref s1:GEO-143#C2 threw ("must be a registry id")."""
        for args in ({"claim": "flat:GEO-3#C2"}, {"claim": "flat:GEO-3", "item": "C2"}):
            res, _l, calls = self.run_wf(self.COMPLETE, **args)
            self.assertEqual((res["claim"], res["item"], res["outcome"]), ("flat:GEO-3", "C2", "verify-filed"))
            self.assertIn("asks for item C2 of flat:GEO-3", next(c for c in calls if c["label"] == "attempt")["prompt"])
            self.assertIn("--claim flat:GEO-3 --ticket", calls[0]["prompt"])
        res, _l, calls = self.run_wf(self.COMPLETE, claim="flat:GA-2T′")
        self.assertIsNone(res["item"])
        self.assertNotIn("asks for item", next(c for c in calls if c["label"] == "attempt")["prompt"])

    def test_the_subject_check_needs_a_ticket_and_its_absence_is_noted(self):
        res, _l, calls = self.run_wf(self.COMPLETE, ticket=None)
        self.assertNotIn("prove_inputs.py subject", calls[0]["prompt"])
        self.assertFalse(any("subject" in n for n in res["notes"]))
        res, _l, calls = self.run_wf(self.COMPLETE)
        self.assertTrue(any("subject was not checked" in n for n in res["notes"]))
        res, _l, calls = self.run_wf(dict(self.COMPLETE, state=[state(subject_ok=True)]))
        self.assertFalse(any("subject was not checked" in n for n in res["notes"]))

    def test_the_state_schema_does_not_require_attack_exists(self):
        """#124: 22 review-clerk runs failed 'must have required property attack_exists' (ledger
        since 2026-11-14): the property stays, the stage names it, and it is not required."""
        _res, _labels, calls = self.run_wf(dict(self.COMPLETE))
        c = next(c for c in calls if c["label"] == "state")
        self.assertIn("attack_exists", c["schema"]["properties"])
        self.assertNotIn("attack_exists", c["schema"]["required"])
        self.assertIn("attack_exists", c["prompt"])                     # named explicitly in the stage

    UNKNOWN_ATTACK = "If proofs/<id>/attack.md already exists, read it first and stop there"

    def test_a_missing_attack_exists_still_gets_the_attack_run_once(self):
        """#124 follow-up (review of 0881c94): missing is unknown, never false, and never a
        silent skip: the header makes the attack the first step for an unattacked statement. The
        attack-only run goes ahead once, told to read an existing proofs/<id>/attack.md first and
        stop if one is present (nothing overwritten); a note says the state was unknown."""
        s = state()
        del s["attack_exists"]
        res, labels, calls = self.run_wf(dict(self.COMPLETE, state=[s]))
        self.assertEqual(labels.count("attack"), 1)
        self.assertEqual(labels.index("attack") + 1, labels.index("attempt path"))
        self.assertEqual(res["outcome"], "verify-filed")
        atk = next(c for c in calls if c["label"] == "attack")["prompt"]
        self.assertIn(self.UNKNOWN_ATTACK, atk)
        self.assertIn("statement_hash: 0123456789abcdef", atk)
        notes = " ".join(res["notes"])
        self.assertIn("attack_exists", notes)
        self.assertIn("unknown", notes)
        self.assertIn("Read proofs/<id>/attack.md first.", next(c for c in calls if c["label"] == "attempt")["prompt"])
        # a non-boolean is unknown too
        res, labels, calls = self.run_wf(dict(self.COMPLETE, state=[state(attack_exists="unknown")]))
        self.assertEqual(labels.count("attack"), 1)
        self.assertIn(self.UNKNOWN_ATTACK, next(c for c in calls if c["label"] == "attack")["prompt"])
        # a lost unknown-state attack run launches nothing further, as a lost one always did
        res, labels, _ = self.run_wf(dict(self.COMPLETE, state=[s], attack=[None], **{"cause of attack": [HIT_LIMIT],
                                                                                              "attack (opus fallback)": [None]}))
        self.assertEqual(res["outcome"], "lost")
        self.assertNotIn("attempt", labels)

    def test_a_known_attack_exists_is_read_as_before(self):
        """true: no attack run; false: one attack run, without the unknown-state clause or note."""
        res, labels, calls = self.run_wf(dict(self.COMPLETE, state=[state(attack_exists=True)]))
        self.assertNotIn("attack", labels)
        self.assertNotIn("attack_exists", " ".join(res["notes"]))
        res, labels, calls = self.run_wf(dict(self.COMPLETE, state=[state(attack_exists=False)]))
        self.assertEqual(labels.count("attack"), 1)
        self.assertNotIn(self.UNKNOWN_ATTACK, next(c for c in calls if c["label"] == "attack")["prompt"])
        self.assertNotIn("attack_exists", " ".join(res["notes"]))
        self.assertIn("Read proofs/<id>/attack.md first.", next(c for c in calls if c["label"] == "attempt")["prompt"])

    # ---- #124 follow-up 2: stop_reason and detail are not required; the attack overwrite check --

    def test_state_and_move_do_not_require_their_free_text(self):
        _res, _labels, calls = self.run_wf(dict(self.COMPLETE, close=[{"ok": True}]))
        for label, field in (("state", "stop_reason"), ("close", "detail")):
            schema = next(c for c in calls if c["label"] == label)["schema"]
            self.assertIn(field, schema["properties"], label)
            self.assertNotIn(field, schema["required"], label)
        s = state(ok=False)
        del s["stop_reason"]
        res, labels, _ = self.run_wf({"state": [s]})
        self.assertEqual((res["outcome"], res["reason"]), ("not-started", "no reason given"))

    def test_the_attack_run_says_whether_attack_md_existed_and_requires_nothing(self):
        res, _labels, calls = self.run_wf(dict(self.COMPLETE, attack=[{"existed_before": False, "wrote": True, "summary": "s"}]))
        schema = next(c for c in calls if c["label"] == "attack")["schema"]
        self.assertLessEqual({"existed_before", "wrote"}, set(schema["properties"]))
        self.assertEqual(schema["required"], [])
        self.assertEqual(res["attack"], {"existed_before": False, "wrote": True})
        self.assertNotIn("ANOMALY", " ".join(res["notes"]))
        self.assertEqual(res["outcome"], "verify-filed")

    def test_an_overwritten_attack_md_is_an_anomaly(self):
        """The b5470b7 review: a check, not a prompt sentence. Unknown state, and the run says
        attack.md existed and it wrote it: ANOMALY. Known absent and found: also an ANOMALY when
        written, a plain note when left alone."""
        s = state()
        del s["attack_exists"]
        res, _labels, _ = self.run_wf(dict(self.COMPLETE, state=[s], attack=[{"existed_before": True, "wrote": True}]))
        notes = " ".join(res["notes"])
        self.assertIn("ANOMALY: the attack run overwrote an existing proofs/<id>/attack.md", notes)
        self.assertEqual(res["attack"], {"existed_before": True, "wrote": True})
        res, _labels, _ = self.run_wf(dict(self.COMPLETE, state=[s], attack=[{"existed_before": True}]))
        self.assertIn("ANOMALY: the attack run may have overwritten", " ".join(res["notes"]))
        res, _labels, _ = self.run_wf(dict(self.COMPLETE, state=[s], attack=[{"existed_before": True, "wrote": False}]))
        self.assertNotIn("ANOMALY", " ".join(res["notes"]))           # it read the file and stopped, as told
        res, _labels, _ = self.run_wf(dict(self.COMPLETE, attack=[{"existed_before": True, "wrote": True}]))
        self.assertIn("that the state stage reported absent", " ".join(res["notes"]))
        res, _labels, _ = self.run_wf(dict(self.COMPLETE, attack=[{"existed_before": True, "wrote": False}]))
        notes = " ".join(res["notes"])
        self.assertNotIn("ANOMALY", notes)
        self.assertIn("although the state stage reported none", notes)

    def test_an_attack_answer_without_the_fields_is_noted_unknown(self):
        res, _labels, _ = self.run_wf(dict(self.COMPLETE, attack=[{"summary": "s"}]))
        self.assertEqual(res["attack"], {"existed_before": None, "wrote": None})
        self.assertIn("existed_before missing", " ".join(res["notes"]))
        self.assertNotIn("ANOMALY", " ".join(res["notes"]))
        self.assertEqual(res["outcome"], "verify-filed")

    def test_every_prover_launch_is_on_the_max_model(self):
        """T-1682: attack, attempt and filing launch on the args' model, or one clerk stage resolves it."""
        res, labels, calls = self.run_wf(dict(self.COMPLETE))
        self.assertEqual([(c["label"], c.get("model")) for c in calls if c["agentType"] == "researcher:prover"],
                         [("attack", "fable"), ("attempt", "fable"), ("file verify", "fable")])
        res, labels, calls = self.run_wf(dict(self.COMPLETE, **{"model researcher:prover": [{"output": "fable"}]}),
                                         models={"researcher:prover": "claude-fable-5-2"})
        self.assertEqual(labels.count("model researcher:prover"), 1)          # resolved once per run
        self.assertEqual(calls[labels.index("model researcher:prover")]["agentType"], "researcher:review-clerk")
        self.assertEqual({c.get("model") for c in calls if c["agentType"] == "researcher:prover"}, {"fable"})
        # no map given (#83): resolved once by the Models block, first; no per-agent stage
        res, labels, calls = self.run_wf(dict(self.COMPLETE, models=[{"output": '{"researcher:prover": "fable"}'}]), models=None)
        self.assertEqual((labels[0], labels.count("models")), ("models", 1))
        self.assertNotIn("model researcher:prover", labels)
        self.assertEqual({c.get("model") for c in calls if c["agentType"] == "researcher:prover"}, {"fable"})

    def test_the_attack_line_follows_the_attack_run_not_the_notes(self):
        """The attempt is told to read attack.md only when this run made it, whatever notes the
        model block added (an unresolved model adds one)."""
        bad = {"model researcher:prover": [{"output": "models: workspace.json not found"}]}
        odd = {"researcher:prover": "fable-ish"}
        res, labels, calls = self.run_wf(dict(self.COMPLETE, state=[state(attack_exists=True)], **bad), models=odd)
        self.assertIn("was not resolved", " ".join(res["notes"]))
        self.assertNotIn("attack.md first", next(c for c in calls if c["label"] == "attempt")["prompt"])
        res, labels, calls = self.run_wf(dict(self.COMPLETE, **bad), models=odd)
        self.assertIn("Read proofs/<id>/attack.md first.", next(c for c in calls if c["label"] == "attempt")["prompt"])

    def test_a_lost_attempt_falls_back_to_opus_and_the_ticket_says_so(self):
        res, labels, calls = self.run_wf(dict(self.COMPLETE, attempt=[None], **{"cause of attempt": [HIT_LIMIT],
                                                                                "attempt (opus fallback)": ["done"]}))
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertEqual(res["model_fallbacks"], ["attempt: fable -> opus"])
        self.assertIn("model fallback: attempt: fable -> opus", calls[-1]["prompt"])

    def test_the_outcome_comes_from_the_file_not_the_summary(self):
        res, labels, _ = self.run_wf({
            "state": [state()], "attempt path": [{"path": "p.md"}],
            "attempt": ["COMPLETE! the proof is done"],                      # the summary claims success
            "outcome": [{"exists": True, "outcome": "failed", "gaps": ["step 3"], "objects": []}],
            "close": [MOVE]})
        self.assertEqual(res["outcome"], "attempt-incomplete")
        self.assertNotIn("file verify", labels)

    def test_an_incomplete_attempt_marks_the_ticket_partial_never_delivered(self):
        """#100 part 1: the work done, the deliverable not met."""
        res, labels, calls = self.run_wf({
            "state": [state()], "attempt path": [{"path": "p.md"}], "attempt": ["x"],
            "outcome": [{"exists": True, "outcome": "incomplete", "gaps": ["step 3"], "objects": []}],
            "close": [MOVE]})
        self.assertEqual(res["outcome"], "attempt-incomplete")
        p = next(c for c in calls if c["label"] == "close")["prompt"]
        self.assertIn("status partial", p)
        self.assertIn("never deliver: true", p)
        self.assertIn("partial: attempt p.md incomplete", p)
        self.assertTrue(res["ticket_partial"])
        self.assertFalse(res["ticket_delivered"])
        # a complete attempt is still delivered
        res, labels, calls = self.run_wf({
            "state": [state()], "attempt path": [{"path": "p.md"}], "attempt": ["x"],
            "outcome": [done()], "file verify": [{"ticket": "T-0020", "proposal": "", "refusal": ""}],
            "check verify": [{"found": True, "to": "expert@t", "kind": "verify", "refs": ["flat:GEO-3"]}],
            "close": [MOVE]})
        p = next(c for c in calls if c["label"] == "close")["prompt"]
        self.assertIn("deliver: true", p)
        self.assertNotIn("status partial", p)

    def test_already_proved_and_a_bad_verify_ticket(self):
        res, labels, _ = self.run_wf({"state": [state(status="proved", repair=False)]})
        self.assertEqual(res["outcome"], "already-proved")
        self.assertTrue(res["already_proved"])
        self.assertNotIn("attempt", labels)
        self.assertNotIn("close", labels)                 # #85: never delivered with nothing done
        self.assertFalse(res.get("ticket_delivered"))
        res, labels, _ = self.run_wf({
            "state": [state(status="sketch")], "attempt path": [{"path": "p.md"}], "attempt": ["x"],
            "outcome": [done()],
            "file verify": [{"ticket": "T-0020", "proposal": "", "refusal": ""}],
            "check verify": [{"found": True, "to": "author@t", "kind": "write", "refs": []}],
            "close": [MOVE]})
        self.assertIn("ANOMALY", " ".join(res["notes"]))


    def test_a_repair_of_a_proved_claim_is_attempted(self):
        """#85: a repair ticket on a proved claim (here proved on the human's word, with an
        open GAP and no falsifier on record) gets a new attempt and a verify ticket."""
        plan = dict(self.COMPLETE, state=[state(status="proved", falsified=False, repair=True,
                                                repair_ask="close the GAP in step 3 (T-1243)")],
                    **{"repair before": [REPAIR_BEFORE]})
        res, labels, calls = self.run_wf(plan)
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertTrue(res["repair"])
        prompt = next(c for c in calls if c["label"] == "attempt")["prompt"]
        self.assertIn("This is a repair of a proved claim", prompt)
        self.assertIn("close the GAP in step 3", prompt)
        filed = next(c for c in calls if c["label"] == "file verify")["prompt"]
        self.assertIn("(a repair of the proved claim)", filed)
        self.assertNotIn("propose sketch", filed)

    def test_a_falsifier_on_a_declared_input_or_the_parent_counts(self):
        """#117: T-0825 and the parked T-1425, 1384, 1231, 1523, 1651."""
        for kw in ({"falsifier_source": "input", "falsifier_on": "flat:GEO-2", "inputs": ["flat:GEO-2"]},
                   {"falsifier_source": "parent", "falsifier_on": "flat:DIR-3", "inputs": []},
                   {"falsifier_source": "waived", "falsifier_evidence": "- 2026-11-18 human: waive the experiment", "inputs": []},
                   {"falsifier_source": "input", "falsifier_on": "s1:GEO-2", "inputs": ["GEO-2"]}):
            plan = dict(self.COMPLETE, state=[state(attack_exists=False, falsified=True, **kw)])
            res, labels, calls = self.run_wf(plan)
            self.assertEqual(res["outcome"], "verify-filed", kw)
            self.assertEqual(res["falsifier"]["source"], kw["falsifier_source"])
            self.assertIn("falsifier accepted: " + kw["falsifier_source"], calls[-1]["prompt"])

    def test_a_falsifier_that_does_not_count_is_not_on_record(self):
        """Was ..._is_refused_with_what_would (needs-explore): a source that does not count is
        still checked as before (#117), but now the attempt goes ahead with none on record."""
        for kw in ({"falsifier_source": "input", "falsifier_on": "flat:GEO-9", "inputs": ["flat:GEO-2"]},
                   {"falsifier_source": "waived", "falsifier_evidence": "the lead thinks it is fine", "inputs": []},
                   {"falsifier_source": "none", "falsified": False, "inputs": []},
                   {"falsifier_source": "waived", "falsifier_evidence": "the lead says no human has waived this", "inputs": []},
                   # #100: the session's bookkeeping line is not the human's waiver
                   {"falsifier_source": "waived", "falsifier_evidence": "- 2026-11-18 human (via main session): waive the experiment", "inputs": []},
                   {"falsifier_source": "ticket", "falsifier_evidence": "", "inputs": []},
                   {"falsifier_source": "whatever", "inputs": []},
                   {"falsifier_source": "parent", "falsifier_on": "", "inputs": []}):
            res, labels, calls = self.run_wf(dict(self.COMPLETE, state=[state(**dict({"falsified": True}, **kw))]))
            self.assertEqual(res["outcome"], "verify-filed", kw)
            self.assertFalse(res["falsifier_on_record"], kw)
            self.assertNotIn("falsifier", res)
            self.assertIn("What counts", " ".join(res["notes"]))
            self.assertIn("no falsifier on record", next(c for c in calls if c["label"] == "file verify")["prompt"])

    def test_mode_repair_forces_a_repair(self):
        res, labels, _ = self.run_wf(dict(self.COMPLETE, state=[state(status="proved", repair=False)],
                                          **{"repair before": [REPAIR_BEFORE]}), mode="repair")
        self.assertEqual(res["outcome"], "verify-filed")

    def test_a_repair_of_an_unreviewed_claim_needs_no_falsifier_first(self):
        """Was ..._still_needs_a_falsifier: no attempt waits for a falsifier any more (2026-11-20)."""
        res, labels, _ = self.run_wf(dict(self.COMPLETE, state=[state(status="sketch", falsified=False, repair=True)],
                                          **{"repair before": [REPAIR_BEFORE]}))
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertFalse(res["falsifier_on_record"])


    # ---- a repair a verify pass asked for (the dependency amendment, review fix 1) ----
    AMEND = {"state": [state(status="sketch", falsified=False, falsifier_evidence="", repair=True,
                             for_verify="T-0007", for_verify_pass="2026-11-20-T-0007",
                             repair_ask="add bib:LMW16#Thm11 to the proof")],
             "attempt path": [{"path": "proofs/GEO-3/attempt-3.md"}], "attempt": ["done"],
             "outcome": [done(dependencies=["bib:LMW16#Thm11"], inputs_listed=["bib:LMW16#Thm11"])],
             "check for-verify": [{"found": True, "kind": "verify", "refs": ["flat:GEO-3", "T-0001"],
                                   "status": "blocked", "waiting_on": ["T-0010"], "this_parent": "T-0007"}],
             "close": [MOVE]}

    def test_a_repair_for_a_verify_pass_files_no_verify_ticket(self):
        res, labels, calls = self.run_wf(self.AMEND)
        self.assertEqual(labels, ["state", "check for-verify", "related", "attempt path", "attempt", "outcome", "close"])
        self.assertEqual(res["outcome"], "amendment-delivered")
        self.assertEqual(res["for_verify"], "T-0007")
        self.assertNotIn("verify_ticket", res)
        close = calls[-1]["prompt"]
        self.assertIn("proofs/GEO-3/attempt-3.md", close)
        self.assertIn("no verify ticket", close)
        self.assertIn("T-0007", close)
        self.assertTrue(any("no verify ticket" in n for n in res["notes"]), res["notes"])

    def test_a_repair_for_a_verify_pass_with_no_falsifier_gets_its_attempt(self):
        # the falsifier gate is gone on main (attempt first): no needs-explore for any attempt
        res, labels, _ = self.run_wf(self.AMEND)
        self.assertEqual(res["outcome"], "amendment-delivered")
        self.assertIn("attempt", labels)

    def test_the_marker_can_come_as_an_argument(self):
        plan = dict(self.AMEND, state=[state(status="sketch", falsified=False, falsifier_evidence="", repair=True)])
        res, labels, _ = self.run_wf(plan, for_verify="T-0007")
        self.assertEqual(res["outcome"], "amendment-delivered")
        self.assertNotIn("file verify", labels)

    def test_a_marker_the_named_verify_ticket_does_not_back_is_ignored(self):
        """Second look at 7044d82: on its shape alone, any prove ticket quoting the marker
        would skip its own verify ticket. Not waiting on this ticket, another claim, not a
        verify ticket, not found: the marker is ignored and the verify ticket is filed."""
        good = self.AMEND["check for-verify"][0]
        for bad in (dict(good, waiting_on=["T-0999"], this_parent=""),
                    dict(good, waiting_on=["human"], this_parent="T-0007"),      # a child, not its repair
                    dict(good, status="in-progress"),
                    dict(good, refs=["flat:GEO-4"]), dict(good, kind="prove"), dict(good, found=False)):
            plan = dict(self.AMEND, **{"check for-verify": [bad], "repair before": [REPAIR_BEFORE],
                                       "file verify": [{"ticket": "T-0020", "proposal": "", "refusal": ""}],
                                       "check verify": [{"found": True, "to": "expert@t", "kind": "verify",
                                                         "refs": ["flat:GEO-3", "bib:LMW16#Thm11"]}]})
            res, labels, _ = self.run_wf(plan)
            self.assertNotIn("for_verify", res, bad)
            self.assertIn("file verify", labels, bad)
            self.assertTrue(any("the marker names T-0007, but" in n for n in res["notes"]), res["notes"])

    def test_a_malformed_marker_is_ignored(self):
        plan = dict(self.AMEND, state=[state(status="sketch", falsified=False, falsifier_evidence="",
                                             repair=True, for_verify="see the ticket")])
        plan.update({"repair before": [REPAIR_BEFORE], "file verify": [{"ticket": "T-0020", "proposal": "", "refusal": ""}],
                     "check verify": [{"found": True, "to": "expert@t", "kind": "verify",
                                       "refs": ["flat:GEO-3", "bib:LMW16#Thm11"]}]})
        res, labels, _ = self.run_wf(plan)
        self.assertNotIn("for_verify", res)                   # an ordinary repair: it files its verify ticket
        self.assertIn("file verify", labels)

    def test_an_incomplete_amendment_is_not_delivered(self):
        plan = dict(self.AMEND, outcome=[done(outcome="partial", gaps=["step 2"])],
                    block=[MOVE], **{"file falsifier": [{"ticket": "T-0030", "proposal": "", "refusal": ""}],
                                     "check falsifier": [{"found": True, "to": "scientist@t", "kind": "test", "refs": ["flat:GEO-3"]}]})
        plan.pop("close")
        res, labels, calls = self.run_wf(plan)
        self.assertEqual(res["outcome"], "amendment-incomplete")
        self.assertEqual(labels[-1], "block")
        self.assertIn("blocked", calls[-1]["prompt"])
        self.assertIn("human", calls[-1]["prompt"])

    def test_the_state_stage_is_asked_for_the_marker(self):
        _r, _l, calls = self.run_wf(self.COMPLETE)
        self.assertIn("amendment for verify", calls[0]["prompt"])


@unittest.skipUnless(NODE, "node is not installed")
class RepairRecordTests(unittest.TestCase):
    """#85, the rest (audit of 2026-11-20): a repair that edits the claim's record (its
    statement, or the proof its status was reviewed on) re-checks the status on the new text:
    a reword verify when only the statement moved over a CONFIRMED x2 pass, else a blind one;
    or the result names why none is needed. The dependency amendment is unchanged."""
    run_wf = ProveTests.run_wf
    PASS = "2026-11-01-T-0007"
    BEFORE = REPAIR_BEFORE
    SAME = {"statement_hash": "0123456789abcdef", "reviewed_proof_hash": "aaaa1111bbbb",
            "proof": "proofs/GEO-3/attempt-1.md"}
    FILED = {"ticket": "T-0040", "proposal": "", "refusal": ""}
    CHECK = {"found": True, "to": "expert@t", "kind": "verify", "refs": ["flat:GEO-3"],
             "title": "Verify flat:GEO-3 (reword of 2026-11-01-T-0007)"}

    def plan(self, after=None, before=None, outcome=None, st=None, **extra):
        p = {"state": [state(**dict(dict(status="proved", repair=True, repair_ask="restate with g >= 2 (T-1626)"), **(st or {})))],
             "repair before": [self.BEFORE if before is None else before],
             "attempt path": [{"path": "proofs/GEO-3/attempt-2.md"}], "attempt": ["done"],
             "outcome": [outcome or done(outcome="partial", gaps=["step 2"])],
             "repair after": [self.SAME if after is None else after], "close": [MOVE]}
        p.update(extra)
        return p

    def test_a_reworded_statement_files_a_reword_verify(self):
        after = dict(self.SAME, statement_hash="fedcba9876543210")
        res, labels, calls = self.run_wf(self.plan(after, **{"file record verify": [self.FILED], "check record verify": [self.CHECK]}))
        self.assertEqual(res["outcome"], "attempt-incomplete")
        self.assertLess(labels.index("repair before"), labels.index("attempt"))
        self.assertEqual(labels[-4:], ["repair after", "file record verify", "check record verify", "close"])
        before = calls[labels.index("repair before")]
        self.assertEqual(before["agentType"], "researcher:review-clerk")
        self.assertIn("reviews.py list", before["prompt"])
        self.assertIn("reviews.py hash --file", before["prompt"])
        aft = calls[labels.index("repair after")]
        self.assertIn("reviews.py hash --claim flat:GEO-3", aft["prompt"])
        self.assertIn("proofs/GEO-3/attempt-1.md", aft["prompt"])                       # the same file hashed again
        f = calls[labels.index("file record verify")]
        self.assertEqual(f["agentType"], "researcher:lead-researcher")                  # a researcher->expert liaison
        for s in ("kind verify", "Verify flat:GEO-3 (reword of 2026-11-01-T-0007)", "mode reword",
                  "base_pass 2026-11-01-T-0007", "0123456789abcdef", "fedcba9876543210", "parent T-0010"):
            self.assertIn(s, f["prompt"])
        self.assertEqual(res["record_verify"], {"ticket": "T-0040", "mode": "reword", "base_pass": self.PASS})
        self.assertEqual(res["record_change"]["statement"], "changed")
        self.assertEqual(res["record_change"]["proof"], "same")
        close = calls[-1]["prompt"]
        self.assertIn("reword verify ticket T-0040", close)
        self.assertIn("the attempt is filed for no review", close)                      # consistent with the ticket filed
        self.assertNotIn("nothing filed for review", close)
        self.assertNotIn("ANOMALY", " ".join(res["notes"]))

    def test_a_confirmed_reword_pass_is_the_reword_base(self):
        """#127: the last confirmed pass may itself be a reword pass; the next reword
        stands on it (its title names it, which the inbox reads as reword mode)."""
        rp = "2026-11-05-T-0020-reword"
        before = dict(self.BEFORE, confirmed_pass=rp)
        after = dict(self.SAME, statement_hash="fedcba9876543210")
        check = dict(self.CHECK, title="Verify flat:GEO-3 (reword of %s)" % rp)
        res, labels, calls = self.run_wf(self.plan(after, before=before, **{
            "file record verify": [self.FILED], "check record verify": [check]}))
        f = calls[labels.index("file record verify")]
        self.assertIn("Verify flat:GEO-3 (reword of %s)" % rp, f["prompt"])
        self.assertEqual(res["record_verify"], {"ticket": "T-0040", "mode": "reword",
                                                "base_pass": rp})
        self.assertNotIn("ANOMALY", " ".join(res["notes"]))
        self.assertIn("-reword pass included", calls[labels.index("repair before")]["prompt"])

    def test_a_changed_reviewed_proof_files_no_verify_and_says_the_status_is_stale(self):
        """Review of 62be9fa, point 2: after an incomplete attempt a changed proof would send an
        attempt the prover reported incomplete to a blind pass (a GAP, nothing gained). No
        ticket: the result and a thread note say the status no longer stands on the reviewed
        text and that a verify follows the next complete attempt."""
        for after in (dict(self.SAME, reviewed_proof_hash="cccc2222dddd"),                # the reviewed file edited
                      dict(self.SAME, proof="proofs/GEO-3/attempt-2.md"),                 # the record's proof moved
                      dict(self.SAME, statement_hash="fedcba9876543210", proof="proofs/GEO-3/attempt-2.md")):
            res, labels, calls = self.run_wf(self.plan(after))
            self.assertNotIn("file record verify", labels, after)
            self.assertIsNone(res["record_verify"], after)
            self.assertEqual(res["record_change"]["proof"], "changed", after)
            self.assertTrue(res["record_stale"], after)
            for s in ("no longer stands on the reviewed text", "a verify follows the next complete attempt"):
                self.assertIn(s, res["record_verify_why"], after)
            close = calls[-1]["prompt"]
            self.assertIn("no longer stands on the reviewed text", close)                   # the result
            self.assertIn('note "', close)                                                   # and a thread note
            self.assertIn("nothing filed for review", close)

    def test_an_untouched_record_writes_no_thread_note(self):
        res, labels, calls = self.run_wf(self.plan())
        self.assertNotIn('note "', calls[-1]["prompt"])
        self.assertFalse(res.get("record_stale"))

    def test_a_confirmed_pass_that_names_no_reviewed_proof_never_files_a_reword(self):
        """Review of 62be9fa, point 1: nothing compared is unknown, not untouched."""
        after = dict(self.SAME, statement_hash="fedcba9876543210", proof="")
        before = dict(self.BEFORE, reviewed_proof="", reviewed_proof_hash="", proof="")
        res, labels, calls = self.run_wf(self.plan(after, before=before, **{"file record verify": [self.FILED],
                                                   "check record verify": [dict(self.CHECK, title="Verify flat:GEO-3")]}))
        self.assertEqual(res["record_change"]["proof"], "unknown")
        f = calls[labels.index("file record verify")]["prompt"]
        self.assertNotIn("(reword of", f)
        self.assertNotIn("untouched", f)
        self.assertEqual(res["record_verify"]["mode"], "blind")
        # the statement unchanged: nothing compared is the hand check, no ticket
        res, labels, calls = self.run_wf(self.plan(dict(self.SAME, proof=""), before=before))
        self.assertNotIn("file record verify", labels)
        self.assertIn("could not be compared", res["record_verify_why"])

    def test_the_result_line_matches_what_was_filed_on_undeclared_dependencies(self):
        """Review of 62be9fa, point 3: a complete attempt with undeclared dependencies takes the
        incomplete path; its line must not say "nothing filed for review" next to a ticket."""
        undeclared = done(dependencies_declared=False)
        extra = {"fix dependencies": ["fixed"], "outcome (after fix)": [undeclared]}
        after = dict(self.SAME, statement_hash="fedcba9876543210")
        res, labels, calls = self.run_wf(self.plan(after, outcome=undeclared, **dict(extra, **{
            "file record verify": [self.FILED], "check record verify": [self.CHECK]})))
        close = calls[-1]["prompt"]
        self.assertNotIn("nothing filed for review", close)
        self.assertIn("the attempt is filed for no review", close)
        self.assertIn("reword verify ticket T-0040", close)
        # a proof change there files nothing, and the line says nothing was filed
        res, labels, calls = self.run_wf(self.plan(dict(self.SAME, proof="proofs/GEO-3/attempt-2.md"), outcome=undeclared, **extra))
        self.assertNotIn("file record verify", labels)
        self.assertIn("nothing filed for review", calls[-1]["prompt"])
        self.assertNotIn("verify ticket T-", calls[-1]["prompt"])

    def test_no_confirmed_pass_files_a_blind_verify_on_a_proved_claim(self):
        """T-1626: proved on the human's word, no CONFIRMED x2 pass to reword from."""
        after = dict(self.SAME, statement_hash="fedcba9876543210")
        res, labels, calls = self.run_wf(self.plan(after, before=dict(self.BEFORE, confirmed_pass=""),
                                                   **{"file record verify": [self.FILED],
                                                      "check record verify": [dict(self.CHECK, title="Verify flat:GEO-3")]}))
        f = calls[labels.index("file record verify")]["prompt"]
        self.assertNotIn("(reword of", f)
        self.assertIn("no confirmed pass", f)
        self.assertEqual(res["record_verify"]["mode"], "blind")

    def test_an_untouched_record_files_none_and_says_why(self):
        res, labels, calls = self.run_wf(self.plan())
        self.assertNotIn("file record verify", labels)
        self.assertIsNone(res["record_verify"])
        why = res["record_verify_why"]
        self.assertIn("statement hash 0123456789abcdef unchanged", why)
        self.assertIn("proofs/GEO-3/attempt-1.md untouched", why)
        self.assertIn("no verify ticket needed", calls[-1]["prompt"])
        self.assertIn("statement hash 0123456789abcdef unchanged", calls[-1]["prompt"])

    def test_a_record_no_review_stands_on_files_none(self):
        after = dict(self.SAME, statement_hash="fedcba9876543210")
        res, labels, calls = self.run_wf(self.plan(after, before=dict(self.BEFORE, confirmed_pass=""), st={"status": "sketch"}))
        self.assertNotIn("file record verify", labels)
        self.assertIsNone(res["record_verify"])
        self.assertIn("no review stands on the old text", res["record_verify_why"])
        self.assertIn("no review stands on the old text", calls[-1]["prompt"])

    def test_a_reword_over_a_confirmed_pass_of_a_sketch_claim_is_filed(self):
        """A CONFIRMED x2 pass whose status is not yet set still stands on the old text."""
        after = dict(self.SAME, statement_hash="fedcba9876543210")
        res, labels, _c = self.run_wf(self.plan(after, st={"status": "sketch"},
                                                **{"file record verify": [self.FILED], "check record verify": [self.CHECK]}))
        self.assertEqual(res["record_verify"]["mode"], "reword")

    def test_an_unknown_comparison_files_none_and_names_the_check(self):
        for after, before in ((dict(self.SAME, statement_hash=""), None),               # hash not reported
                              (None, dict(self.BEFORE, reviewed_proof_hash=""))):        # proof hash not reported
            res, labels, calls = self.run_wf(self.plan(after, before=before))
            self.assertNotIn("file record verify", labels)
            self.assertIn("could not be compared", res["record_verify_why"])
            self.assertIn("reviews.py hash --claim flat:GEO-3", calls[-1]["prompt"])
        # a lost after stage, or a lost before stage: no ticket, and the result says how to check
        res, labels, calls = self.run_wf(self.plan(**{"repair after": [None]}))
        self.assertNotIn("file record verify", labels)
        self.assertIn("record check", res["record_verify_why"])
        res, labels, calls = self.run_wf(self.plan(**{"repair before": [None]}))
        self.assertNotIn("repair after", labels)
        self.assertIn("record check", res["record_verify_why"])
        self.assertIn("0123456789abcdef", calls[-1]["prompt"])

    def test_a_bad_record_verify_ticket_is_an_anomaly_and_a_refusal_a_note(self):
        after = dict(self.SAME, statement_hash="fedcba9876543210")
        res, _l, _c = self.run_wf(self.plan(after, **{"file record verify": [self.FILED],
                                                      "check record verify": [dict(self.CHECK, title="Verify flat:GEO-3")]}))
        self.assertIn("ANOMALY", " ".join(res["notes"]))                                 # the marker the inbox reads is gone
        res, labels, calls = self.run_wf(self.plan(after, **{"file record verify": [{"ticket": "", "proposal": "", "refusal": "chain: no"}]}))
        self.assertIsNone(res["record_verify"])
        self.assertIn("chain: no", " ".join(res["notes"]))
        self.assertNotIn("check record verify", labels)
        self.assertIn("not filed", calls[-1]["prompt"])

    def test_a_complete_repair_files_its_blind_verify_only(self):
        """The complete attempt's verify ticket re-checks the new text: no second ticket, no after stage."""
        plan = dict(ProveTests.COMPLETE, state=[state(status="proved", repair=True)], **{"repair before": [self.BEFORE]})
        res, labels, calls = self.run_wf(plan)
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertNotIn("repair after", labels)
        self.assertNotIn("file record verify", labels)
        self.assertIn("the verify ticket T-0020 reviews the new attempt", res["record_verify_why"])

    # ---- #147 (the human's ruling, 2026-11-28, "Reword question- I choose (a)"): after a reword GAP the next
    # review is always a reword against the last confirmed statement, even if the proof was
    # rewritten. The signal: the claim's newest decided, not abandoned pass records reword-gap
    # (reviews.py list prints each pass's recorded outcome), read by the repair-before clerk.
    GAP_PASS = "2026-11-27-T-0090-reword"
    BEFORE_GAP = dict(REPAIR_BEFORE, last_pass="2026-11-27-T-0090-reword", last_outcome="reword-gap")
    REWORD_CHECK = {"found": True, "to": "expert@t", "kind": "verify", "refs": ["flat:GEO-3"],
                    "title": "Verify flat:GEO-3 (reword of 2026-11-01-T-0007)"}

    def test_the_repair_before_clerk_reports_the_newest_pass_and_its_outcome(self):
        res, labels, calls = self.run_wf(self.plan())
        before = calls[labels.index("repair before")]
        self.assertIn("last_pass", before["prompt"])
        self.assertIn("last_outcome", before["prompt"])
        self.assertIn("[outcome", before["prompt"])               # what reviews.py list prints
        for k in ("last_pass", "last_outcome"):
            self.assertIn(k, before["schema"]["properties"])

    def test_a_complete_repair_after_a_reword_gap_files_a_reword_verify(self):
        """The proof was rewritten (a new complete attempt): still a reword on the last
        confirmed pass, never the blind verify, and the ask says the proof changed."""
        plan = dict(ProveTests.COMPLETE, state=[state(status="proved", repair=True)],
                    **{"repair before": [self.BEFORE_GAP], "check verify": [self.REWORD_CHECK]})
        res, labels, calls = self.run_wf(plan)
        self.assertEqual(res["outcome"], "verify-filed")
        f = calls[labels.index("file verify")]["prompt"]
        for s in ("Verify flat:GEO-3 (reword of 2026-11-01-T-0007)", "mode reword",
                  "base_pass 2026-11-01-T-0007", self.GAP_PASS, "reword-gap",
                  "the proof changed", "proofs/GEO-3/attempt-2.md", "proofs/GEO-3/attempt-1.md", "#147"):
            self.assertIn(s, f)
        self.assertNotIn('title "Verify flat:GEO-3",', f)
        self.assertEqual(res["record_verify"], {"ticket": "T-0020", "mode": "reword", "base_pass": self.PASS})
        self.assertIn("reword-gap", res["record_verify_why"])
        self.assertNotIn("ANOMALY", " ".join(res["notes"]))
        # the check reads the marker the inbox needs: a title without it is an anomaly
        plan["check verify"] = [dict(self.REWORD_CHECK, title="Verify flat:GEO-3")]
        res, _l, _c = self.run_wf(plan)
        self.assertIn("ANOMALY", " ".join(res["notes"]))

    def test_a_complete_repair_after_another_outcome_keeps_the_blind_verify(self):
        for last in ("single-negative", "full-pass-needed", "confirmed", "", "reword-gap-ish"):
            plan = dict(ProveTests.COMPLETE, state=[state(status="proved", repair=True)],
                        **{"repair before": [dict(REPAIR_BEFORE, last_pass=self.GAP_PASS, last_outcome=last)]})
            res, labels, calls = self.run_wf(plan)
            f = calls[labels.index("file verify")]["prompt"]
            self.assertIn('title "Verify flat:GEO-3",', f, last)
            self.assertNotIn("(reword of", f, last)
            self.assertIsNone(res["record_verify"], last)

    def test_a_reword_gap_with_no_confirmed_pass_keeps_the_blind_verify(self):
        plan = dict(ProveTests.COMPLETE, state=[state(status="proved", repair=True)],
                    **{"repair before": [dict(self.BEFORE_GAP, confirmed_pass="")]})
        res, labels, calls = self.run_wf(plan)
        f = calls[labels.index("file verify")]["prompt"]
        self.assertNotIn("(reword of", f)
        self.assertIn("no confirmed pass", " ".join(res["notes"]))

    def test_an_incomplete_repair_after_a_reword_gap_rewords_even_without_a_proof_comparison(self):
        """recheckRecord: the statement moved and the reviewed proof could not be compared
        (a blind pass today): after a reword GAP it is a reword on the last confirmed pass."""
        after = dict(self.SAME, statement_hash="fedcba9876543210")
        before = dict(self.BEFORE_GAP, reviewed_proof="", reviewed_proof_hash="", proof="")
        res, labels, calls = self.run_wf(self.plan(dict(after, proof=""), before=before, **{
            "file record verify": [self.FILED], "check record verify": [self.CHECK]}))
        self.assertEqual(res["record_change"]["proof"], "unknown")
        f = calls[labels.index("file record verify")]["prompt"]
        self.assertIn("Verify flat:GEO-3 (reword of 2026-11-01-T-0007)", f)
        self.assertIn(self.GAP_PASS, f)
        self.assertEqual(res["record_verify"]["mode"], "reword")
        # without the reword GAP the same comparison stays the blind pass
        before = dict(REPAIR_BEFORE, reviewed_proof="", reviewed_proof_hash="", proof="")
        res, labels, calls = self.run_wf(self.plan(dict(after, proof=""), before=before, **{
            "file record verify": [self.FILED], "check record verify": [dict(self.CHECK, title="Verify flat:GEO-3")]}))
        self.assertEqual(res["record_verify"]["mode"], "blind")

    def test_an_incomplete_repair_that_changed_the_proof_after_a_reword_gap_files_nothing_yet(self):
        """An incomplete attempt is reviewed by nobody: the next complete attempt files the
        reword (the result says so)."""
        res, labels, calls = self.run_wf(self.plan(dict(self.SAME, proof="proofs/GEO-3/attempt-2.md"),
                                                   before=self.BEFORE_GAP))
        self.assertNotIn("file record verify", labels)
        self.assertTrue(res["record_stale"])
        self.assertIn("reword", res["record_verify_why"])
        self.assertIn("2026-11-01-T-0007", res["record_verify_why"])

    def test_not_a_repair_runs_no_record_check(self):
        res, labels, _c = self.run_wf(dict(ProveTests.COMPLETE))
        self.assertNotIn("repair before", labels)
        self.assertNotIn("record_verify", res)

    def test_the_dependency_amendment_runs_no_record_check(self):
        res, labels, _c = self.run_wf(ProveTests.AMEND)
        self.assertNotIn("repair before", labels)
        self.assertNotIn("record_verify", res)
        plan = dict(ProveTests.AMEND, outcome=[done(outcome="partial", gaps=["step 2"])], block=[MOVE],
                    **{"file falsifier": [FalsifierOnFailureTests.FILED_F], "check falsifier": [FalsifierOnFailureTests.CHECK_F]})
        plan.pop("close")
        res, labels, _c = self.run_wf(plan)
        self.assertEqual(res["outcome"], "amendment-incomplete")
        self.assertNotIn("repair after", labels)
        self.assertNotIn("file record verify", labels)


def shipped(t, line):
    return {"status": "nothing", "detail": "", "branches": [], "output": "%s: delivered (delivered)\n%s\n" % (t, line)}


@unittest.skipUnless(NODE, "node is not installed")
class FalsifierOnFailureTests(unittest.TestCase):
    """The human's design (2026-11-20, revised the same day): a failed or incomplete attempt on a
    claim with no falsifier on record and none pending files one, through lead-researcher (a
    liaison toward the Scientist; the prover is none); the delivery is unchanged."""
    run_wf = ProveTests.run_wf
    NONE = dict(falsified=False, falsifier_source="none", falsifier_evidence="")
    FILED_F = {"ticket": "T-0030", "proposal": "", "refusal": ""}
    CHECK_F = {"found": True, "to": "scientist@t", "kind": "experiment", "refs": ["flat:GEO-3"]}

    def plan(self, outcome, st=None, **extra):
        p = {"state": [state(**(st if st is not None else self.NONE))],
             "attempt path": [{"path": "proofs/GEO-3/attempt-2.md"}], "attempt": ["done"],
             "outcome": [outcome], "close": [MOVE]}
        p.update(extra)
        return p

    def test_a_failed_attempt_files_a_falsifier_through_lead_researcher(self):
        for o in (done(outcome="failed", gaps=["step 4: the cylinder bound fails for slope 2"]),
                  done(outcome="complete", gaps=["step 4: the cylinder bound fails for slope 2"])):
            res, labels, calls = self.run_wf(self.plan(o, **{"file falsifier": [self.FILED_F], "check falsifier": [self.CHECK_F]}))
            self.assertEqual(res["outcome"], "attempt-incomplete", o)
            self.assertEqual(labels[-3:], ["file falsifier", "check falsifier", "close"], o)
            f = next(c for c in calls if c["label"] == "file falsifier")
            self.assertEqual(f["agentType"], "researcher:lead-researcher")    # a liaison, not the prover
            self.assertIn("step 4: the cylinder bound fails for slope 2", f["prompt"])   # targets the failed step
            self.assertIn("kind experiment", f["prompt"])
            self.assertIn("parent T-0010", f["prompt"])
            self.assertEqual(res["falsifier_ticket"], "T-0030")
            close = calls[-1]["prompt"]
            self.assertIn("nothing filed for review", close)                 # the delivery as before
            self.assertIn("falsifier filed: T-0030", close)
            self.assertNotIn("ANOMALY", " ".join(res["notes"]))

    def test_undeclared_dependencies_after_the_fix_round_file_none(self):
        """Was ..._file_one_too: #126 (the human, 2026-11-21): an undeclared dependencies list is
        bookkeeping, nothing in doubt to test; the attempt stays incomplete and files no falsifier."""
        o = done(dependencies_declared=False)
        res, labels, _c = self.run_wf(self.plan(o, **{"fix dependencies": ["fixed"], "outcome (after fix)": [o]}))
        self.assertEqual(res["outcome"], "attempt-incomplete")
        self.assertNotIn("file falsifier", labels)
        self.assertIn("only the dependencies list is undeclared", res["falsifier_skipped"])

    # ---- #126 (the human, 2026-11-21): a falsifier only for an unclear fix or a new assumption ----

    def gap(self, text, cls, tagged=True, rests_on=()):
        return {"text": text, "class": cls, "tagged": tagged, "rests_on": list(rests_on)}

    def test_each_gap_class(self):
        files = {"file falsifier": [self.FILED_F], "check falsifier": [self.CHECK_F]}
        cases = [
            ("fix-unclear", True), ("needs-assumption", True),
            ("fix-known", False), ("not-a-gap", False)]
        for cls, filed in cases:
            o = done(outcome="partial", gaps=[self.gap("step 3", cls)])
            res, labels, calls = self.run_wf(self.plan(o, **(files if filed else {})))
            self.assertEqual("file falsifier" in labels, filed, cls)
            if filed:
                f = next(c for c in calls if c["label"] == "file falsifier")["prompt"]
                self.assertIn("[%s] step 3" % cls, f)               # the target names the class
            else:
                self.assertIn("no falsifier filed", " ".join(res["notes"]), cls)
        # a mixed list files one, aimed at the unclear gap only
        o = done(outcome="partial", gaps=[self.gap("cite LMW16", "fix-known"), self.gap("the bound at slope 2", "needs-assumption")])
        res, labels, calls = self.run_wf(self.plan(o, **files))
        f = next(c for c in calls if c["label"] == "file falsifier")["prompt"]
        self.assertIn("the bound at slope 2", f)
        self.assertNotIn("cite LMW16", f)

    def test_a_failed_attempt_still_files_one_whatever_its_gaps(self):
        o = done(outcome="failed", gaps=[self.gap("the induction does not close", "fix-known", tagged=False)])
        res, labels, _c = self.run_wf(self.plan(o, **{"file falsifier": [self.FILED_F], "check falsifier": [self.CHECK_F]}))
        self.assertIn("file falsifier", labels)

    def test_complete_modulo_declared_inputs_goes_to_verify_with_no_falsifier(self):
        """FND-34's shape: "None in this attempt. The attempt rests on flat:FND-48, which is
        unreviewed": a dependency on a declared input is not a gap; the verify ask names it."""
        o = done(gaps=[self.gap("None in this attempt. The attempt rests on flat:FND-48, which is unreviewed", "fix-known",
                                tagged=False, rests_on=["flat:FND-48"])],
                 dependencies=["flat:FND-48", "flat:FND-21"], inputs_listed=["flat:FND-48", "flat:FND-21"])
        plan = dict(ProveTests.COMPLETE, state=[state(attack_exists=False, **self.NONE)], outcome=[o])
        res, labels, calls = self.run_wf(plan)
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertNotIn("file falsifier", labels)
        self.assertEqual(res["inputs_to_settle"], ["flat:FND-48"])
        self.assertIn("complete modulo the unreviewed inputs flat:FND-48", next(c for c in calls if c["label"] == "file verify")["prompt"])
        # resting on an input the attempt does not declare is a fix-known gap: incomplete, still no falsifier
        o2 = dict(o, dependencies=["flat:FND-21"], inputs_listed=["flat:FND-21"])
        res, labels, _c = self.run_wf(self.plan(o2))
        self.assertEqual(res["outcome"], "attempt-incomplete")
        self.assertNotIn("file falsifier", labels)

    def test_the_five_cowork_attempts_file_no_falsifier(self):
        """The 2026-11-20/21 flat-structures cowork (T-1807, T-1822, T-1831, T-1832, T-1834):
        each Gaps section says there is none in the argument; graded only on unreviewed inputs."""
        nones = ["None.", "None in the argument from its stated inputs.", "none",
                 "No gaps.", "None in the argument from its stated inputs; flat:FND-40 is open."]
        for t in nones:
            for item in (t, self.gap(t, "not-a-gap", tagged=False)):    # a legacy string, and the clerk's reading
                o = done(gaps=[item])
                plan = dict(ProveTests.COMPLETE, state=[state(attack_exists=False, **self.NONE)], outcome=[o])
                res, labels, _c = self.run_wf(plan)
                self.assertNotIn("file falsifier", labels, item)
                self.assertEqual(res["outcome"], "verify-filed", item)

    def test_an_unclassed_legacy_gap_is_read_conservatively(self):
        o = done(outcome="partial", gaps=["step 4: the cylinder bound fails for slope 2"])
        res, labels, _c = self.run_wf(self.plan(o, **{"file falsifier": [self.FILED_F], "check falsifier": [self.CHECK_F]}))
        self.assertIn("file falsifier", labels)

    def test_a_template_only_attempt_is_lost_with_no_falsifier(self):
        """T-1806: the prover returned the empty template (outcome in-progress)."""
        for o in (done(template_only=True, outcome="complete"),
                  done(outcome="in-progress", dependencies_declared=False)):
            res, labels, _c = self.run_wf(self.plan(o))
            self.assertEqual(res["outcome"], "lost", o)
            self.assertNotIn("file falsifier", labels)
            self.assertNotIn("close", labels)                          # not delivered
            self.assertIn("template", res["reason"])

    def test_a_sentence_that_starts_with_none_is_still_a_gap(self):
        """Review of c4cde59, finding 1: only an item that as a whole says "no gap" is dropped."""
        for t in ("None of the cases k>=3 is handled.", "No gap-free route for n=2 is known.",
                  "None of the three sublemmas is proved; the bound is unclear.",
                  # review of 00254bc: text after "in"/"from", and a tail clause that names no id
                  "None in the family F_k for k>=3 has been checked.",
                  "None in the argument from its stated inputs, except step 3, which is unproved",
                  "None from the cylinder case onward is proved",
                  "None; step 4 is open (no route known)",
                  "none in the argument; step 4 is still open"):
            for item in (t, self.gap(t, "fix-known", tagged=False)):
                res, labels, _c = self.run_wf(self.plan(done(gaps=[item]), **{"file falsifier": [self.FILED_F], "check falsifier": [self.CHECK_F]}))
                self.assertEqual(res["outcome"], "attempt-incomplete", item)
                self.assertEqual(res["gaps"], [t], item)
        # a class the prover tagged stands, even on a "None"-shaped text
        res, labels, _c = self.run_wf(self.plan(done(gaps=[self.gap("None.", "fix-unclear")]),
                                                **{"file falsifier": [self.FILED_F], "check falsifier": [self.CHECK_F]}))
        self.assertIn("file falsifier", labels)

    def test_a_failed_attempt_with_only_why_it_fails_is_not_lost(self):
        """Finding 2: a failed outcome is never read as the template, and files its falsifier."""
        o = done(outcome="failed", template_only=True, dependencies_declared=False)
        res, labels, _c = self.run_wf(self.plan(o, **{"file falsifier": [self.FILED_F], "check falsifier": [self.CHECK_F]}))
        self.assertEqual(res["outcome"], "attempt-incomplete")
        self.assertIn("file falsifier", labels)
        # an in-progress attempt that names inputs is a written attempt, not the template
        o = done(outcome="in-progress", dependencies_declared=False, inputs_listed=["flat:GEO-2"])
        res, labels, _c = self.run_wf(self.plan(o))
        self.assertEqual(res["outcome"], "attempt-incomplete")
        self.assertIn("close", labels)

    def test_a_dependency_gap_on_an_undeclared_input_gets_the_fix_round(self):
        """Finding 4: complete, dependencies: missing, the only gap resting on a listed input:
        the fix round declares it and the attempt goes to verify."""
        g = self.gap("rests on flat:FND-48, unreviewed", "fix-known", tagged=False, rests_on=["flat:FND-48"])
        before = done(gaps=[g], dependencies_declared=False, dependencies=[], inputs_listed=["flat:FND-48"])
        after = done(gaps=[g], dependencies=["flat:FND-48"], inputs_listed=["flat:FND-48"])
        plan = dict(ProveTests.COMPLETE, state=[state(attack_exists=False, **self.NONE)], outcome=[before],
                    **{"fix dependencies": ["fixed"], "outcome (after fix)": [after]})
        res, labels, _c = self.run_wf(plan)
        self.assertIn("fix dependencies", labels)
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertNotIn("file falsifier", labels)

    def test_a_none_item_naming_its_input_still_names_it_to_settle(self):
        g = self.gap("None in this attempt; it rests on flat:FND-48, which is unreviewed", "not-a-gap", tagged=False, rests_on=["flat:FND-48"])
        o = done(gaps=[g], dependencies=["flat:FND-48"], inputs_listed=["flat:FND-48"])
        plan = dict(ProveTests.COMPLETE, state=[state(attack_exists=False, **self.NONE)], outcome=[o])
        res, labels, calls = self.run_wf(plan)
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertEqual(res["inputs_to_settle"], ["flat:FND-48"])

    def test_the_amendment_path_under_the_rule(self):
        """Finding 7: an incomplete amendment with fix-known gaps only stays blocked and files
        none; complete modulo declared inputs is delivered; needs-assumption files one."""
        amend = ProveTests.AMEND
        o = done(outcome="partial", gaps=[self.gap("cite LMW16 Thm 11 by pinpoint", "fix-known")])
        plan = dict(amend, outcome=[o], block=[MOVE]); plan.pop("close")
        res, labels, calls = self.run_wf(plan)
        self.assertEqual(res["outcome"], "amendment-incomplete")
        self.assertNotIn("file falsifier", labels)
        self.assertEqual(labels[-1], "block")
        o = done(gaps=[self.gap("rests on bib:LMW16#Thm11", "fix-known", rests_on=["bib:LMW16#Thm11"])],
                 dependencies=["bib:LMW16#Thm11"], inputs_listed=["bib:LMW16#Thm11"])
        res, labels, _c = self.run_wf(dict(amend, outcome=[o]))
        self.assertEqual(res["outcome"], "amendment-delivered")
        o = done(outcome="partial", gaps=[self.gap("needs k odd", "needs-assumption")])
        plan = dict(amend, outcome=[o], block=[MOVE], **{"file falsifier": [self.FILED_F], "check falsifier": [self.CHECK_F]}); plan.pop("close")
        res, labels, calls = self.run_wf(plan)
        self.assertEqual(labels[-3:], ["file falsifier", "check falsifier", "block"])

    def test_the_result_line_names_the_inputs_when_only_dependencies_remain(self):
        g = self.gap("rests on flat:FND-48", "fix-known", rests_on=["flat:FND-48"])
        o = done(outcome="partial", gaps=[g], dependencies=["flat:FND-48"], inputs_listed=["flat:FND-48"])
        res, labels, calls = self.run_wf(self.plan(o))
        self.assertEqual(res["outcome"], "attempt-incomplete")
        self.assertIn("none but the unreviewed inputs flat:FND-48", calls[-1]["prompt"])

    def test_the_outcome_stage_asks_for_the_gap_classes(self):
        _r, _l, calls = self.run_wf(self.plan(done(outcome="partial", gaps=[self.gap("g", "fix-known")])))
        c = next(c for c in calls if c["label"] == "outcome")
        for w in ("fix-known", "fix-unclear", "needs-assumption", "not-a-gap", "template_only", "rests_on"):
            self.assertIn(w, c["prompt"])
        self.assertEqual(c["schema"]["properties"]["gaps"]["items"]["properties"]["class"]["enum"],
                         ["fix-known", "fix-unclear", "needs-assumption", "not-a-gap"])

    def test_a_bad_falsifier_ticket_is_an_anomaly_and_a_refusal_a_note(self):
        res, _l, _c = self.run_wf(self.plan(done(outcome="failed", gaps=["g"]), **{"file falsifier": [self.FILED_F],
                                  "check falsifier": [dict(self.CHECK_F, to="expert@t")]}))
        self.assertIn("ANOMALY", " ".join(res["notes"]))
        res, labels, calls = self.run_wf(self.plan(done(outcome="failed", gaps=["g"]),
                                         **{"file falsifier": [{"ticket": "", "proposal": "", "refusal": "chain: not a liaison"}]}))
        self.assertEqual(res["outcome"], "attempt-incomplete")
        self.assertIn("not a liaison", " ".join(res["notes"]))
        self.assertNotIn("check falsifier", labels)
        self.assertNotIn("falsifier filed", calls[-1]["prompt"])

    def test_a_complete_attempt_files_no_falsifier(self):
        plan = dict(ProveTests.COMPLETE, state=[state(attack_exists=False, **self.NONE)])
        res, labels, _c = self.run_wf(plan)
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertNotIn("file falsifier", labels)

    def test_on_record_or_pending_files_none(self):
        for st in (dict(falsified=True, falsifier_evidence="explore D-1"),
                   dict(self.NONE, falsifier_pending="T-0031", falsifier_pending_status="in-progress")):
            res, labels, _c = self.run_wf(self.plan(done(outcome="failed", gaps=["g"]), st=st))
            self.assertEqual(res["outcome"], "attempt-incomplete", st)
            self.assertNotIn("file falsifier", labels, st)
            self.assertIn("no falsifier filed", " ".join(res["notes"]), st)
        # a "pending" one that ended is not pending
        res, labels, _c = self.run_wf(self.plan(done(outcome="failed", gaps=["g"]),
                                      st=dict(self.NONE, falsifier_pending="T-0031", falsifier_pending_status="delivered"),
                                      **{"file falsifier": [self.FILED_F], "check falsifier": [self.CHECK_F]}))
        self.assertIn("file falsifier", labels)

    def test_a_lost_prover_run_files_nothing(self):
        res, labels, _c = self.run_wf({"state": [state(**self.NONE)], "attempt path": [{"path": "proofs/GEO-3/attempt-2.md"}],
                                       "attempt": [None], "cause of attempt": [HIT_LIMIT],
                                       "attempt (opus fallback)": [None]})
        self.assertEqual(res["outcome"], "lost")
        self.assertNotIn("file falsifier", labels)

    def test_an_incomplete_amendment_files_one_and_stays_blocked(self):
        plan = dict(ProveTests.AMEND, outcome=[done(outcome="partial", gaps=["step 2"])], block=[MOVE],
                    **{"file falsifier": [self.FILED_F], "check falsifier": [self.CHECK_F]})
        plan.pop("close")
        res, labels, calls = self.run_wf(plan)
        self.assertEqual(res["outcome"], "amendment-incomplete")
        self.assertEqual(labels[-3:], ["file falsifier", "check falsifier", "block"])
        self.assertIn("waiting_on [human]", calls[-1]["prompt"])
        self.assertIn("falsifier filed: T-0030", calls[-1]["prompt"])

    def test_a_falsifier_counts_only_on_the_current_statement_hash(self):
        """As verify.js counts it (2026-11-20): another hash or none is not on record (and a
        failed attempt then files one); a waiver counts without a hash."""
        for st in (dict(falsified=True, falsifier_evidence="explore D-1", falsifier_statement_hash="ffffffffffffffff"),
                   dict(falsified=True, falsifier_evidence="explore D-1", falsifier_statement_hash="")):
            res, labels, calls = self.run_wf(self.plan(done(outcome="failed", gaps=["g"]), st=st,
                                             **{"file falsifier": [self.FILED_F], "check falsifier": [self.CHECK_F]}))
            self.assertFalse(res["falsifier_on_record"], st)
            self.assertIn("file falsifier", labels, st)
            self.assertIn("statement hash 0123456789abcdef", next(c for c in calls if c["label"] == "file falsifier")["prompt"])
        res, labels, _c = self.run_wf(self.plan(done(outcome="failed", gaps=["g"]),
                                      st=dict(falsifier_source="waived", falsified=True, falsifier_statement_hash="",
                                              falsifier_evidence="- 2026-11-20 human: no falsifier needed")))
        self.assertTrue(res["falsifier_on_record"])
        self.assertNotIn("file falsifier", labels)

    def test_the_attack_records_the_statement_hash(self):
        _r, _l, calls = self.run_wf(dict(ProveTests.COMPLETE))
        self.assertIn("statement_hash: 0123456789abcdef", next(c for c in calls if c["label"] == "attack")["prompt"])
        self.assertIn("falsifies:", calls[0]["prompt"])

    def test_the_state_stage_is_asked_whether_one_is_pending(self):
        _r, _l, calls = self.run_wf(dict(ProveTests.COMPLETE))
        self.assertIn("falsifier_pending", calls[0]["prompt"])


@unittest.skipUnless(NODE, "node is not installed")
class StepFormTests(unittest.TestCase):
    """#127 phase 3d (design section 5; the human's decisions of 2026-12-02): a stepped
    attempt's outcome is read from the step parse (registry.py steps --json --prove, through
    the clerk), a GAP step's falsifier attacks the step as a conjecture, D4 (b) is enforced on
    a repair after an unpinned GAP and on a composite proof, and the input rows name their
    steps."""
    run_wf = ProveTests.run_wf
    NONE = FalsifierOnFailureTests.NONE
    FILES = {"file falsifier": [FalsifierOnFailureTests.FILED_F],
             "check falsifier": [FalsifierOnFailureTests.CHECK_F]}

    def plan(self, outcome, steps=None, st=None, **extra):
        p = dict(ProveTests.COMPLETE, state=[state(**(st if st is not None else self.NONE))],
                 outcome=[outcome])
        if steps is not None:
            p["steps"] = [steps]
        p.update(extra)
        return p

    def stepped(self, **kw):
        return done(**dict(dict(form="steps", step_lines=True), **kw))

    def test_a_clean_stepped_attempt_is_complete(self):
        res, labels, calls = self.run_wf(self.plan(self.stepped()))
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertLess(labels.index("outcome"), labels.index("steps"))
        self.assertLess(labels.index("steps"), labels.index("file verify"))
        c = calls[labels.index("steps")]
        self.assertEqual(c["agentType"], "researcher:review-clerk")
        self.assertIn("registry.py steps flat:GEO-3 --attempt proofs/GEO-3/attempt-2.md --json --prove", c["prompt"])
        self.assertEqual(c["schema"]["required"], [])
        self.assertTrue(res["steps"]["stepped"])
        self.assertTrue(res["steps"]["parsed"])
        # a prose attempt reads no parse (the stage is not run)
        res, labels, _c = self.run_wf(self.plan(done()))
        self.assertNotIn("steps", labels)

    def test_violations_make_it_incomplete_with_fix_known_gaps(self):
        sv = dict(STEPS_CLEAN, exit_code=1, violations=[
            {"step": "<1>2", "line": 31, "message": "BY <1>4: a forward reference (<1>4 comes after)"}])
        res, labels, calls = self.run_wf(self.plan(self.stepped(), sv))
        self.assertEqual(res["outcome"], "attempt-incomplete")
        self.assertNotIn("file verify", labels)
        self.assertNotIn("file falsifier", labels)                         # fix-known only
        close = calls[-1]["prompt"]
        self.assertIn("the step form: <1>2: BY <1>4: a forward reference", close)
        g = [x for x in res["gap_classes"] if x.get("step") == "<1>2"]
        self.assertEqual((g[0]["class"], g[0]["tagged"]), ("fix-known", True))
        self.assertEqual(res["steps"]["violations"], 1)

    def test_a_parse_that_does_not_check_out_is_not_complete(self):
        for sv in (None, dict(STEPS_CLEAN, ran=False), dict(STEPS_CLEAN, exit_code=2),
                   dict(STEPS_CLEAN, exit_code=0, violations=[{"step": "", "message": "x"}]),
                   dict(STEPS_CLEAN, exit_code=1)):
            res, labels, _c = self.run_wf(self.plan(self.stepped(), sv) if sv is not None
                                          else dict(self.plan(self.stepped()), steps=[None]))
            self.assertEqual(res["outcome"], "attempt-incomplete", sv)
            self.assertTrue(any("the step parse of" in n for n in res["notes"]), sv)

    # -- #188: in the step form the BY lines, DEF and dependencies: declare, the Inputs prose never
    DEPS = ["paper:defn:double-table", "s1:GEO-136", "s1:GEO-139"]
    #: s1:GEO-140, attempt-3 (T-2766): named under "The chain below", what the inputs rest on
    CHAIN = ["s1:GEO-135", "paper:lem:illumination-open", "bib:LMW16#Theorem11", "paper:thm:periodicity-invariance"]

    def dep_violation(self, id_="s1:GEO-9", step="<1>2"):
        return {"step": step, "line": 31, "message": "%s is cited in the step but declared nowhere" % id_, "kind": "dependencies"}

    def test_ids_named_only_in_the_inputs_section_are_no_undeclared_dependencies(self):
        """T-2766: complete, the declared list equal to the BY ids, 0 violations; it ended
        partial with no verify ticket because the Inputs prose named the inputs' own inputs."""
        o = self.stepped(dependencies=self.DEPS, inputs_listed=self.DEPS + self.CHAIN)
        sv = dict(STEPS_CLEAN, inputs=self.DEPS, dependencies=self.DEPS)
        res, labels, calls = self.run_wf(self.plan(o, sv))
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertNotIn("fix dependencies", labels)
        self.assertNotIn("dependency_gaps", res)
        self.assertEqual(res["dependencies"], self.DEPS)
        filed = next(c for c in calls if c["label"] == "file verify")["prompt"]
        self.assertNotIn("s1:GEO-135", filed)                              # no dependency: not in the ask or the refs
        self.assertTrue(any("s1:GEO-135" in n and "Inputs" in n for n in res["notes"]), res["notes"])

    def test_an_id_a_step_cites_undeclared_gets_the_fix_round_and_is_caught(self):
        o = self.stepped(dependencies=self.DEPS, inputs_listed=self.DEPS)       # the Inputs section does not name it
        bad = dict(STEPS_CLEAN, exit_code=1, inputs=self.DEPS, dependencies=self.DEPS, violations=[self.dep_violation()])
        good = dict(STEPS_CLEAN, inputs=self.DEPS + ["s1:GEO-9"], dependencies=self.DEPS + ["s1:GEO-9"])
        o2 = dict(o, dependencies=self.DEPS + ["s1:GEO-9"])
        fix = {"fix dependencies": ["fixed"], "outcome (after fix)": [o2]}
        res, labels, calls = self.run_wf(self.plan(o, bad, **dict(fix, **{"steps (after fix)": [good]})))
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertEqual(labels[labels.index("outcome"):labels.index("file verify")],
                         ["outcome", "steps", "fix dependencies", "outcome (after fix)", "steps (after fix)"])
        f = calls[labels.index("fix dependencies")]["prompt"]
        for x in ("<1>2: s1:GEO-9 is cited in the step but declared nowhere", "BY", "DEF", "same attempt file"):
            self.assertIn(x, f)
        self.assertEqual(res["dependencies"], self.DEPS + ["s1:GEO-9"])
        # still there after the one round: incomplete, nothing filed for review, no falsifier
        res, labels, calls = self.run_wf(self.plan(o, bad, **dict(fix, **{"steps (after fix)": [bad]})))
        self.assertEqual(res["outcome"], "attempt-incomplete")
        self.assertEqual(labels.count("fix dependencies"), 1)
        self.assertNotIn("file verify", labels)
        self.assertNotIn("file falsifier", labels)
        self.assertIn("s1:GEO-9 is cited in the step but declared nowhere", calls[-1]["prompt"])
        self.assertIn("s1:GEO-9", res["dependency_gaps"][0])

    def test_a_lost_parse_after_the_fix_round_is_not_noted_as_declared(self):
        """Review of 9bb6636: the second steps stage returns nothing; the attempt is rightly
        incomplete, but the notes say "one fix round declared the dependencies"."""
        o = self.stepped(dependencies=self.DEPS)
        bad = dict(STEPS_CLEAN, exit_code=1, inputs=self.DEPS, dependencies=self.DEPS, violations=[self.dep_violation()])
        res, _l, _c = self.run_wf(self.plan(o, bad, **{"fix dependencies": ["fixed"], "outcome (after fix)": [o],
                                                      "steps (after fix)": [None]}))
        self.assertEqual(res["outcome"], "attempt-incomplete")
        self.assertFalse([n for n in res["notes"] if "declared the dependencies" in n], res["notes"])
        self.assertTrue([n for n in res["notes"] if "the step tree was not read again" in n], res["notes"])

    def test_the_inputs_note_says_what_was_checked(self):
        o = self.stepped(dependencies=self.DEPS, inputs_listed=self.DEPS + self.CHAIN)
        res, _l, _c = self.run_wf(self.plan(o, dict(STEPS_CLEAN, inputs=self.DEPS, dependencies=self.DEPS)))
        n = [x for x in res["notes"] if self.CHAIN[0] in x]
        self.assertEqual(len(n), 1, res["notes"])
        self.assertIn("not a citation written without bib:", n[0])

    def test_a_dropped_violation_or_kind_never_passes(self):
        o = self.stepped(dependencies=self.DEPS, inputs_listed=self.DEPS)
        v = self.dep_violation()
        del v["kind"]
        for sv in (dict(STEPS_CLEAN, exit_code=1),                           # the clerk dropped the violation
                   dict(STEPS_CLEAN, exit_code=1, violations=[v])):          # or its kind
            res, labels, _c = self.run_wf(self.plan(o, sv))
            self.assertEqual(res["outcome"], "attempt-incomplete")
            self.assertNotIn("file verify", labels)

    def test_no_fix_round_when_the_step_tree_is_broken_too(self):
        o = self.stepped(dependencies=self.DEPS)
        sv = dict(STEPS_CLEAN, exit_code=1, violations=[self.dep_violation(), {"step": "<1>3", "line": 4, "message": "BY <1>9: no such step"}])
        res, labels, calls = self.run_wf(self.plan(o, sv))
        self.assertEqual(res["outcome"], "attempt-incomplete")
        self.assertNotIn("fix dependencies", labels)
        self.assertIn("no such step", calls[-1]["prompt"])
        self.assertIn("s1:GEO-9", calls[-1]["prompt"])

    def test_a_stepped_attempt_without_a_dependencies_key_gets_the_fix_round(self):
        o = self.stepped(dependencies_declared=False)
        sv = dict(STEPS_CLEAN, exit_code=1, inputs=["s1:GEO-136"], violations=[
            {"step": "", "line": 1, "message": "the frontmatter declares no `dependencies:`", "kind": "dependencies"}])
        o2 = self.stepped(dependencies=["s1:GEO-136"])
        res, labels, calls = self.run_wf(self.plan(o, sv, **{"fix dependencies": ["fixed"], "outcome (after fix)": [o2],
                                                            "steps (after fix)": [STEPS_CLEAN]}))
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertIn("s1:GEO-136", calls[labels.index("fix dependencies")]["prompt"])

    def test_a_prose_attempt_is_still_checked_against_its_inputs_section(self):
        o = done(dependencies=self.DEPS, inputs_listed=self.DEPS + ["s1:GEO-9"])
        res, labels, _c = self.run_wf(self.plan(o, **{"fix dependencies": ["fixed"], "outcome (after fix)": [o]}))
        self.assertEqual(res["outcome"], "attempt-incomplete")
        self.assertIn("s1:GEO-9", res["dependency_gaps"][0])
        # and the clerk is told that what an input itself rests on is no input of the proof
        self.assertIn("rests on", json.dumps(_c[labels.index("outcome")]["schema"]["properties"]["inputs_not_used"]))

    def gap_step(self, cls, step="<1>4"):
        return {"step": step, "class": cls, "text": "no bound on the height", "rests_on": [], "gap": True,
                "conjecture": "%s: under the statement's hypotheses (H1), given <1>3: v is a cylinder, v is bounded." % step}

    def test_a_gap_step_with_each_class(self):
        for cls, filed in (("fix-unclear", True), ("needs-assumption", True), ("fix-known", False)):
            o = self.stepped(outcome="partial", gaps=[{"text": "<1>4: no bound on the height", "class": cls,
                                                       "tagged": True, "step": "<1>4"}])
            sv = dict(STEPS_CLEAN, gap_steps=["<1>4"], gaps=[self.gap_step(cls)])
            res, labels, calls = self.run_wf(self.plan(o, sv, **(self.FILES if filed else {})))
            self.assertEqual(res["outcome"], "attempt-incomplete", cls)
            self.assertEqual("file falsifier" in labels, filed, cls)
            g = [x for x in res["gap_classes"] if x.get("step") == "<1>4"]
            self.assertEqual(len(g), 1, cls)                               # the parse replaced the clerk's item
            self.assertEqual(g[0]["class"], cls)
            if filed:
                f = next(c for c in calls if c["label"] == "file falsifier")["prompt"]
                self.assertIn("attack its GAP step <1>4", f)
                self.assertIn("<1>4: under the statement's hypotheses (H1), given <1>3: v is a cylinder, v is bounded.", f)
                self.assertEqual(res["falsifier_steps"], ["<1>4"])
            else:
                self.assertNotIn("falsifier_steps", res)

    def test_several_gap_steps_go_in_one_falsifier(self):
        o = self.stepped(outcome="partial", gaps=[])
        sv = dict(STEPS_CLEAN, gap_steps=["<1>2", "<1>4"],
                  gaps=[self.gap_step("fix-unclear", "<1>2"), self.gap_step("fix-known", "<1>3"),
                        self.gap_step("needs-assumption", "<1>4")])
        res, labels, calls = self.run_wf(self.plan(o, sv, **self.FILES))
        self.assertEqual(labels.count("file falsifier"), 1)
        f = next(c for c in calls if c["label"] == "file falsifier")["prompt"]
        self.assertIn("each of its GAP steps <1>2, <1>4", f)
        self.assertIn("(1) <1>2: under", f)
        self.assertIn("(2) <1>4: under", f)
        self.assertNotIn("<1>3: under", f)                               # a fix-known step is not attacked
        self.assertEqual(res["falsifier_steps"], ["<1>2", "<1>4"])

    def repair_plan(self, outcome, blocking, **extra):
        st = dict(self.NONE, status="sketch", repair=True, repair_ask="answer the GAP of pass P",
                  gap_verdict=True, gap_blocking=blocking)
        return self.plan(outcome, st=st, **dict({"repair before": [REPAIR_BEFORE],
                                                 "repair after": [RepairRecordTests.SAME]}, **extra))

    def test_a_repair_after_an_unpinned_gap_requires_the_step_form(self):
        prose = done()
        sv = dict(STEPS_CLEAN, form="", stepped=False)
        res, labels, calls = self.run_wf(self.repair_plan(prose, "the induction does not close", steps=[sv]))
        brief = next(c for c in calls if c["label"] == "attempt")["prompt"]
        self.assertIn("write ## Proof in the step form", brief)
        self.assertIn("the step form is required (D4)", " ".join(res["notes"]) + calls[-1]["prompt"])
        self.assertEqual(res["outcome"], "attempt-incomplete")
        self.assertNotIn("file falsifier", labels)                         # fix-known
        self.assertTrue(res["steps"]["d4_repair"])
        self.assertTrue(res["steps"]["d4_required"])
        self.assertIn("steps", labels)                                     # the script decides it is prose
        # the same repair written in the step form is complete
        res, labels, _c = self.run_wf(self.repair_plan(self.stepped(), "the induction does not close"))
        self.assertEqual(res["outcome"], "verify-filed")
        # a GAP verdict with no blocking line is unpinned too
        res, _l, calls = self.run_wf(self.repair_plan(prose, "", steps=[sv]))
        self.assertEqual(res["outcome"], "attempt-incomplete")

    def test_a_repair_after_a_pinned_gap_may_stay_prose(self):
        res, labels, calls = self.run_wf(self.repair_plan(done(), "<1>4.<2>2: the torsion needs G finite"))
        brief = next(c for c in calls if c["label"] == "attempt")["prompt"]
        self.assertNotIn("write ## Proof in the step form", brief)
        self.assertNotIn("steps", labels)
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertFalse(res["steps"]["d4_repair"])
        # and a repair that answers no GAP verdict is not held to it
        st = dict(self.NONE, status="sketch", repair=True, repair_ask="restyle", gap_verdict=False, gap_blocking="")
        res, labels, _c = self.run_wf(self.plan(done(), st=st, **{"repair before": [REPAIR_BEFORE]}))
        self.assertFalse(res["steps"]["d4_repair"])
        self.assertEqual(res["outcome"], "verify-filed")

    def test_a_composite_prose_proof_is_refused(self):
        o = done(run_in_labels=True)
        res, labels, calls = self.run_wf(self.plan(o, dict(STEPS_CLEAN, form="", stepped=False, composite=True)))
        self.assertIn("steps", labels)
        self.assertEqual(res["outcome"], "attempt-incomplete")
        self.assertIn("a composite proof kept together", calls[-1]["prompt"])
        self.assertIn("the step form is required (D4)", calls[-1]["prompt"])
        # the brief says so to every prover
        self.assertIn("A composite proof kept together", next(c for c in calls if c["label"] == "attempt")["prompt"])
        # labels the script does not call composite (an attempt dated before the ruling) pass
        res, labels, _c = self.run_wf(self.plan(o, dict(STEPS_CLEAN, form="", stepped=False, composite=False)))
        self.assertEqual(res["outcome"], "verify-filed")

    def test_input_rows_name_their_steps_and_items(self):
        gaps = [{"text": "<1>3: rests on flat:FND-48, unreviewed", "class": "fix-known", "tagged": True,
                 "rests_on": ["flat:FND-48"], "step": "<1>3"}]
        o = self.stepped(gaps=gaps, dependencies=["flat:FND-48"], inputs_listed=["flat:FND-48"])
        sv = dict(STEPS_CLEAN, gaps=[{"step": "<1>3", "class": "fix-known", "text": "rests on flat:FND-48, unreviewed",
                                      "rests_on": ["flat:FND-48"], "gap": False, "conjecture": "x"}])
        rows = [{"id": "flat:FND-48", "status": "sketch", "action": "verify", "to": "expert@t", "ticket": "",
                 "steps": ["<1>3"], "items": ["C2", "C3"]}]
        plan = self.plan(o, sv, inputs=[{"ok": True, "rows": rows}],
                         **{"file inputs": [{"filed": [{"id": "flat:FND-48", "ticket": "T-0041"}]}],
                            "check inputs": [{"tickets": [{"id": "T-0041", "found": True, "to": "expert@t",
                                                           "kind": "verify", "refs": ["flat:FND-48"]}]}]})
        res, labels, calls = self.run_wf(plan)
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertIn("--attempt proofs/GEO-3/attempt-2.md", next(c for c in calls if c["label"] == "inputs")["prompt"])
        f = next(c for c in calls if c["label"] == "file inputs")["prompt"]
        self.assertIn("used at step <1>3 (items C2, C3 stay proved-modulo it until it is settled)", f)
        self.assertEqual(res["input_tickets"], [{"id": "flat:FND-48", "ticket": "T-0041", "action": "verify",
                                                 "steps": ["<1>3"], "items": ["C2", "C3"]}])
        # a prose attempt's inputs stage takes no --attempt
        res, labels, calls = self.run_wf(ScopedWaiverAndInputsTests.complete_on(ScopedWaiverAndInputsTests(), "flat:FND-48"))
        self.assertNotIn("--attempt", next(c for c in calls if c["label"] == "inputs")["prompt"])

    def test_the_outcome_stage_asks_for_the_step_fields(self):
        _r, _l, calls = self.run_wf(ProveTests.COMPLETE)
        c = next(x for x in calls if x["label"] == "outcome")
        for k in ("step", "form", "step_lines", "run_in_labels"):
            self.assertIn(k, json.dumps(c["schema"]))
        self.assertIn("run_in_labels", c["prompt"])
        self.assertNotIn("form", c["schema"]["required"])
        st = calls[0]
        self.assertIn("gap_blocking", st["prompt"])
        self.assertNotIn("gap_verdict", st["schema"]["required"])


@unittest.skipUnless(NODE, "node is not installed")
class ShipTests(unittest.TestCase):
    """docs/workflows.md, "Shipping is a step of the workflow": standalone ships once; nested never."""
    run_wf = ProveTests.run_wf
    PLAN = {"state": [state()], "attempt path": [{"path": "proofs/GEO-3/attempt-2.md"}], "attempt": ["done"],
            "outcome": [{"exists": True, "outcome": "partial", "gaps": ["g"], "objects": []}], "close": [MOVE]}

    def test_standalone_ships_once_and_nested_never(self):
        line = "notebook 2026-11-13/t-0010/researcher @ a (2 files) pushed"
        res, labels, calls = self.run_wf(dict(self.PLAN, ship=[shipped("T-0010", line)]), nested=False, root="/acad", instance="researcher@u")
        self.assertEqual(labels[-2:], ["close", "ship"])
        self.assertEqual(calls[-1]["agentType"], "researcher:review-clerk")
        self.assertIn("py /acad/researcher/scripts/inbox.py --instance researcher@u --check T-0010", calls[-1]["prompt"])
        self.assertEqual(res["ship"]["status"], "pushed")
        res, labels, _ = self.run_wf(dict(self.PLAN))
        self.assertNotIn("ship", labels)
        self.assertNotIn("ship", res)

    def test_a_refusal_is_returned_once(self):
        bad = shipped("T-0010", "notebook main @ a (0 files) REFUSED: dirty on main")
        res, labels, _ = self.run_wf(dict(self.PLAN, ship=[bad, bad]), nested=False)
        self.assertEqual(labels.count("ship"), 1)
        self.assertEqual(res["ship"]["status"], "refused")
        self.assertIn("ship stage was refused", " ".join(res["notes"]))

    def test_no_ticket_ships_the_slug_once(self):
        # #136 item 4: through inbox.py --ship-slug, under --check's guards and scope
        plan = dict(self.PLAN, ship=[{"status": "pushed", "output": "home 2026-11-27/prove-flat-geo-3/researcher @ abc1234 (1 files) pushed\nprove-flat-geo-3: delivered (no ticket)\n"}])
        del plan["close"]
        res, labels, _ = self.run_wf(plan, ticket=None, nested=False)
        self.assertEqual(labels.count("ship"), 1)
        self.assertEqual(res["ship"]["status"], "pushed")


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(NODE, "node is not installed")
class ScopedWaiverAndInputsTests(unittest.TestCase):
    """#126, points 4 and 2 (2026-11-27): a cowork- or config-scoped waiver of the human's
    stops a falsifier; a complete attempt's unreviewed inputs get their own ticket or are
    linked to the one open."""
    run_wf = ProveTests.run_wf
    plan = FalsifierOnFailureTests.plan
    NONE = FalsifierOnFailureTests.NONE
    FILES = {"file falsifier": [FalsifierOnFailureTests.FILED_F],
             "check falsifier": [FalsifierOnFailureTests.CHECK_F]}
    LINE = "- 2026-11-19 human: none of the flat-structure falsifiers for now"

    def failed(self):
        return done(outcome="failed", gaps=["step 4: the bound fails"])

    def test_a_cowork_waiver_files_no_falsifier(self):
        w = {"ok": True, "waived": True, "source": "cowork", "scope": "flat-structures", "line": self.LINE}
        res, labels, calls = self.run_wf(self.plan(self.failed(), waiver=[w]))
        self.assertIn("waiver", labels)
        self.assertNotIn("file falsifier", labels)
        self.assertIn("cowork flat-structures", res["falsifier_skipped"])
        self.assertEqual(res["falsifier_waiver"]["line"], self.LINE)
        w_call = next(c for c in calls if c["label"] == "waiver")["prompt"]
        self.assertIn("prove_inputs.py waiver --claim flat:GEO-3 --ticket T-0010 --home /h/nb", w_call)

    def test_a_waiver_without_the_human_line_or_source_does_not_count(self):
        for w in ({"ok": True, "waived": True, "source": "cowork", "scope": "x",
                   "line": "- 2026-11-19 human (via main session): no falsifiers"},
                  {"ok": True, "waived": True, "source": "ticket", "scope": "x", "line": self.LINE},
                  {"ok": False, "waived": False}):
            res, labels, _c = self.run_wf(self.plan(self.failed(), waiver=[w], **self.FILES))
            self.assertIn("file falsifier", labels, w)

    def test_no_waiver_stage_when_no_falsifier_would_be_filed(self):
        res, labels, _c = self.run_wf(dict(ProveTests.COMPLETE, state=[state(**self.NONE)]))
        self.assertNotIn("waiver", labels)

    def complete_on(self, *inputs):
        gaps = [{"text": "None; it rests on %s, unreviewed" % i, "class": "fix-known", "tagged": False,
                 "rests_on": [i]} for i in inputs]
        o = done(gaps=gaps, dependencies=list(inputs), inputs_listed=list(inputs))
        return dict(ProveTests.COMPLETE, state=[state(attack_exists=False, **self.NONE)], outcome=[o])

    def test_inputs_get_a_verify_a_prove_or_a_link(self):
        rows = [{"id": "flat:FND-48", "status": "sketch", "action": "verify", "to": "expert@t", "ticket": ""},
                {"id": "flat:FND-49", "status": "open", "action": "prove", "to": "researcher@flat", "ticket": ""},
                {"id": "flat:FND-50", "status": "sketch", "action": "link", "ticket": "T-0040", "to": ""},
                {"id": "flat:FND-51", "status": "proved", "action": "none", "ticket": "", "to": ""}]
        plan = self.complete_on("flat:FND-48", "flat:FND-49", "flat:FND-50", "flat:FND-51")
        plan.update({"inputs": [{"ok": True, "rows": rows}],
                     "file inputs": [{"filed": [{"id": "flat:FND-48", "ticket": "T-0041"},
                                                {"id": "flat:FND-49", "ticket": "T-0042"}]}],
                     "check inputs": [{"tickets": [
                         {"id": "T-0041", "found": True, "to": "expert@t", "kind": "verify", "refs": ["flat:FND-48", "flat:GEO-3"]},
                         {"id": "T-0042", "found": True, "to": "researcher@flat", "kind": "prove", "refs": ["flat:FND-49"]}]}]})
        res, labels, calls = self.run_wf(plan)
        self.assertEqual(res["outcome"], "verify-filed")
        self.assertEqual(labels[-4:], ["inputs", "file inputs", "check inputs", "close"])
        f = next(c for c in calls if c["label"] == "file inputs")
        self.assertEqual(f["agentType"], "researcher:lead-researcher")
        self.assertIn('kind verify, title "Verify flat:FND-48"', f["prompt"])
        self.assertIn('kind prove, title "Prove flat:FND-49"', f["prompt"])
        self.assertNotIn("FND-50", f["prompt"])
        self.assertNotIn("FND-51", f["prompt"])
        self.assertEqual(sorted((t["id"], t["ticket"]) for t in res["input_tickets"]),
                         [("flat:FND-48", "T-0041"), ("flat:FND-49", "T-0042"), ("flat:FND-50", "T-0040")])
        self.assertIn("inputs: flat:FND-50 by T-0040", calls[-1]["prompt"])
        self.assertNotIn("ANOMALY: the ticket", " ".join(res["notes"]))

    def test_a_wrong_filed_ticket_is_an_anomaly_and_not_counted(self):
        rows = [{"id": "flat:FND-48", "status": "sketch", "action": "verify", "to": "expert@t", "ticket": ""}]
        plan = self.complete_on("flat:FND-48")
        plan.update({"inputs": [{"ok": True, "rows": rows}],
                     "file inputs": [{"filed": [{"id": "flat:FND-48", "ticket": "T-0041"}]}],
                     "check inputs": [{"tickets": [{"id": "T-0041", "found": True, "to": "expert@t",
                                                    "kind": "prove", "refs": ["flat:FND-48"]}]}]})
        res, _labels, _c = self.run_wf(plan)
        self.assertIn("ANOMALY: the ticket T-0041", " ".join(res["notes"]))
        self.assertEqual(res["input_tickets"], [])

    def test_only_links_need_no_filing_stage(self):
        rows = [{"id": "flat:FND-48", "status": "sketch", "action": "link", "ticket": "T-0040", "to": ""}]
        plan = self.complete_on("flat:FND-48")
        plan["inputs"] = [{"ok": True, "rows": rows}]
        res, labels, _c = self.run_wf(plan)
        self.assertNotIn("file inputs", labels)
        self.assertEqual(res["input_tickets"], [{"id": "flat:FND-48", "ticket": "T-0040", "action": "link"}])
