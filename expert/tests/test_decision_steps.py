"""#127 phase 3c: the decision table on a stepped proof (the design
``academy/docs/superpowers/specs/2026-12-02-proof-steps-design.md``, section 4 option B, and
the human's decisions D5 (B) and D8 (b) of 2026-12-02). The pass's ``steps.json`` is built
from the design's worked examples (section 10) by the registry's step module, as the
verify workflow writes it; the runs give one word per level-1 step (``steps:``)."""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

import fixtures
import decision_table as dt

sys.path.insert(0, os.path.join(fixtures.REPO, "academy"))
from registry.core import steps as rsteps  # noqa: E402

_WS = {}


def setUpModule():
    _WS["dir"] = tempfile.TemporaryDirectory()
    path = os.path.join(_WS["dir"].name, "workspace.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"board": os.path.join(_WS["dir"].name, "board"),
                   "instances": {"researcher@nb": {"role": "researcher", "ns": "nb",
                                                   "home": os.path.join(_WS["dir"].name, "nb")},
                                 "author@x": {"role": "author", "ns": "paper",
                                              "home": os.path.join(_WS["dir"].name, "bi")}}},
                  fh)
    _WS["old"] = os.environ.get("ACADEMY_WORKSPACE")
    os.environ["ACADEMY_WORKSPACE"] = path


def tearDownModule():
    if _WS["old"] is None:
        os.environ.pop("ACADEMY_WORKSPACE", None)
    else:
        os.environ["ACADEMY_WORKSPACE"] = _WS["old"]
    _WS["dir"].cleanup()


def attempt(proof, deps, statement=""):
    return ("---\nobject: nb:LEM-20\nattempt: 2\nby: prover\ndate: 2026-12-02\n"
            "outcome: complete\nform: steps\ndependencies: %s\n---\n\n"
            "## Statement as attempted\n\n%s\n\n## Proof\n\n%s\n\n## Gaps\n\nNone.\n"
            % (deps, statement, proof.strip("\n")))


# design 10.1 (anonymised as there): items C1-C3, two levels, a setting step <1>0
S_10_1 = """**H1.** $S$ compact rational conical with $K_S$ cyclic of order $k$.
**H2.** every marked point of $M$ has a non-trivial stabiliser.
**C1.** $k \\in \\{2,3,4,6\\}$.
**C2.** a translate $u_a$ sends the marked set into $F_k$, and $\\Lambda/L \\le G_k$.
**C3.** the bounds on $c$ and $e$."""

P_10_1 = """
**<1>0.** M is a compact connected torus cover; D is an isomorphism onto K_S.
BY H1, nb:FND-15#C3, nb:FND-9#C1, nb:FND-19, standard: compactness. DEF nb:DEF-1.
L spans R^2, else a linear function has a maximum on M.

**<1>1.** PROVE C1.  BY H1, H2, <1>0, nb:LEM-7#C1, standard: crystallographic restriction.

**<1>2.** There is a ∈ A with u_a ∘ φ^j = r^j u_a on M for every j.
BY <1>0, <1>1, nb:LEM-7#C2, nb:LEM-7#C3.

**<1>3.** ASSUME x a marked point. PROVE u_a(x) ∈ F_k.  BY H2, <1>1, <1>2, nb:LEM-7#C4.

**<1>4.** PROVE C2.
  **<2>1.** G_k is finite.  BY nb:LEM-7#C4.
  **<2>2.** u(x) is torsion for every marked x.  BY <1>3, <2>1.
  **<2>3.** QED.  BY <2>2, nb:LEM-8, <1>0.

**<1>5.** G_k ≅ (Z/2)^2, Z/3, (Z/2)^2, Z/2 × Z/6 for k = 2, 3, 4, 6.  BY <1>1, nb:LEM-7#C4.
  **<2>1.** ker(1 - r) is the 2-torsion.  BY nb:LEM-7#C4.
  **<2>2.** QED.  BY <1>1, <2>1.

**<1>6.** PROVE C3.  BY <1>4, <1>5, <1>0. DEF nb:DEF-3, nb:DEF-4.
A[N] ≤ Λ/L iff L ⊆ NΛ, proved inline.

**<1>7.** QED.  BY <1>1, <1>4, <1>6.
"""
D_10_1 = "[nb:FND-15#C3, nb:FND-9#C1, nb:FND-19, nb:LEM-7, nb:LEM-8]"

# design 10.3: the paper's item keys, no QED (every item has its step)
P_10_3 = """
**<1>1.** PROVE group.  BY H1, paper:prop:structure-group.
**<1>2.** PROVE finite.  BY H1.
**<1>3.** PROVE cones.  BY H1, group, paper:lem:cone-a, paper:lem:cone-b.
**<1>4.** PROVE compact.  BY group, finite, cones, paper:lem:thick-a, paper:lem:thick-b.
"""
D_10_3 = ("[paper:prop:structure-group, paper:lem:cone-a, paper:lem:cone-b, "
          "paper:lem:thick-a, paper:lem:thick-b]")

# a flat proof of a statement without items: decided on the whole statement
P_FLAT = """
**<1>1.** u is bounded on M.  BY H1, nb:LEM-7.
**<1>2.** u is constant.  BY <1>1, nb:LEM-8.
**<1>3.** QED.  BY <1>2.
"""


def steps_json(proof=P_10_1, deps=D_10_1, statement=S_10_1, hyps=None, items=None,
               established=("nb:LEM-8",)):
    """The pass's steps.json, as ``registry.py steps --json`` gives it: the closure's
    modulo proposal from an assessor that calls everything but ``nb:LEM-8`` (and the
    paper's ``paper:lem:cone-a``) established."""
    a = rsteps.analyse(attempt(proof, deps, statement), "proofs/LEM-20/attempt-2.md",
                       hyps, items)
    assert not a.violations, [f.text() for f in a.violations]
    return rsteps.steps_json(a, "nb:LEM-20", "proofs/LEM-20/attempt-2.md",
                             assess=lambda x: {"established": x not in established})


ALL_10_1 = "<1>0 CONFIRMED; <1>1 CONFIRMED; <1>2 CONFIRMED; <1>3 CONFIRMED; " \
           "<1>4 CONFIRMED; <1>5 CONFIRMED; <1>6 CONFIRMED; <1>7 CONFIRMED"
ITEMS_OK = "C1 CONFIRMED; C2 CONFIRMED modulo nb:LEM-8; C3 CONFIRMED modulo nb:LEM-8"
REG_10_1 = {"hash": "abc123", "items": {k: {"hash": k.lower() * 8, "status": "sketch"}
                                        for k in ("C1", "C2", "C3")}}


def run(verdict="CONFIRMED", run_="A", steps=ALL_10_1, items=ITEMS_OK, modulo="nb:LEM-8",
        blocking="none", hyps="H1, H2", subject="nb:LEM-20"):
    text = ("Report.\n\nVERDICT\nsubject: %s\npass: 2026-12-02-T-0009\nrun: %s\n"
            "verdict: %s\nmodulo: %s\nmodel: claude-fable-5-1\nstatement_hash: abc123\n"
            "blocking: %s\nticket: T-0009\n" % (subject, run_, verdict, modulo, blocking))
    if items is not None:
        text += "items: %s\nhypotheses_used: %s\n" % (items, hyps)
    if steps is not None:
        text += "steps: %s\n" % steps
    r = dt.parse_record(text)
    r["run_id"] = "rv-" + run_
    r["file"] = "reviews/nb/LEM-20/2026-12-02-T-0009/%s.md" % run_
    return r


def decide(a, b=None, steps=None, reg=REG_10_1, **kw):
    return dt.decide(a, b, items_of=lambda _q: reg, canon=lambda _q: None,
                     steps=steps if steps is not None else steps_json(), **kw)


def anomalies(res, text):
    return [x for x in res["anomalies"] if text in x]


class ParseSteps(unittest.TestCase):
    def test_the_steps_line(self):
        r = run(steps="<1>0 CONFIRMED; <1>4 GAP; <1>4.<2>2 GAP; "
                      "<1>6 CONFIRMED modulo nb:DEF-3, bib:AW21#Thm1.3")
        self.assertEqual(r["steps"]["<1>4"], {"verdict": "GAP", "modulo": []})
        self.assertEqual(r["steps"]["<1>6"]["modulo"], ["nb:DEF-3", "bib:AW21#Thm1.3"])
        self.assertIn("<1>4.<2>2", r["steps"])
        self.assertEqual(r["step_problems"], [])

    def test_a_wrapped_steps_line_as_in_the_design(self):
        """Design section 4 wraps the line onto an indented continuation."""
        text = ("VERDICT\nsubject: nb:LEM-20\nverdict: GAP\n"
                "steps: <1>0 CONFIRMED; <1>1 CONFIRMED; <1>2 CONFIRMED; <1>3 CONFIRMED;\n"
                "       <1>4 GAP; <1>5 CONFIRMED; <1>6 CONFIRMED modulo nb:DEF-3; <1>7 CONFIRMED\n"
                "blocking: <1>4.<2>2: the torsion of u(x) needs G finite\nmodel: x\n")
        r = dt.parse_record(text)
        self.assertEqual(len(r["steps"]), 8)
        self.assertEqual(r["steps"]["<1>4"]["verdict"], "GAP")
        self.assertTrue(r["blocking"].startswith("<1>4.<2>2"))
        self.assertEqual(r["model"], "x")

    def test_bad_entries_are_problems_not_a_failed_record(self):
        r = run(steps="<1>0 CONFIRMED; step 4 GAP; <1>5 maybe; <1>0 GAP")
        self.assertEqual(len(r["step_problems"]), 3)
        self.assertFalse(r["problems"])
        self.assertEqual(r["verdict"], "CONFIRMED")


class StepsConsistency(unittest.TestCase):
    def test_every_step_and_item_confirmed_changes_nothing(self):
        res = decide(run(), run(run_="B"))
        self.assertEqual(res["outcome"], "confirmed-modulo")
        self.assertEqual(res["proposed_items"]["C1"], ["proved"])
        self.assertEqual(res["proposed_items"]["C2"], ["proved-modulo", "nb:LEM-8"])
        self.assertEqual(res["anomalies"], [])
        self.assertEqual(res["steps"]["level1"], ["<1>%d" % i for i in range(8)])
        self.assertEqual(res["steps"]["differ"], [])
        self.assertEqual(res["steps"]["words"]["A"]["<1>4"], "CONFIRMED")

    def test_a_missing_level1_word_is_steps_incomplete(self):
        res = decide(run(steps=ALL_10_1.replace("<1>5 CONFIRMED; ", "")))
        self.assertEqual(res["outcome"], "awaiting-b")      # read by its items, as today
        self.assertEqual(len(anomalies(res, "steps-incomplete: run A gave no word for <1>5")), 1)

    def test_an_item_confirmed_over_a_gap_in_its_closure(self):
        """<1>3 is in C2's closure (BY <1>3 in <1>4.<2>2) and C3's (through <1>4), not
        C1's: C2 and C3 are read at GAP, C1 stays CONFIRMED."""
        a = run(steps=ALL_10_1.replace("<1>3 CONFIRMED", "<1>3 GAP"),
                blocking="<1>3: F_k is not shown to contain u_a(x)")
        res = decide(a)
        self.assertEqual(len(anomalies(res, "item C2 is CONFIRMED but <1>3 in its closure "
                                            "is GAP")), 1)
        self.assertEqual(len(anomalies(res, "item C3 is CONFIRMED but <1>3")), 1)
        self.assertFalse(anomalies(res, "item C1"))
        self.assertEqual(res["outcome"], "awaiting-b")      # C1 still CONFIRMED in A
        rb = run(run_="B", steps=ALL_10_1.replace("<1>3 CONFIRMED", "<1>3 GAP"),
                 blocking="<1>3: same")
        res = decide(a, rb)
        self.assertEqual(res["items"]["C1"]["outcome"], "confirmed")
        self.assertEqual(res["items"]["C2"]["outcome"], "single-negative")
        self.assertEqual(res["proposed_items"], {"C1": ["proved"]})

    def test_a_proving_step_gap_and_its_item_confirmed(self):
        a = run(steps=ALL_10_1.replace("<1>4 CONFIRMED", "<1>4 GAP"),
                blocking="<1>4.<2>2: the torsion needs G finite")
        res = decide(a)
        self.assertEqual(len(anomalies(res, "step <1>4 (PROVE C2) is GAP but item C2 "
                                            "is CONFIRMED")), 1)

    def test_the_whole_statement_read_at_the_weaker_step(self):
        """A statement without items: a CONFIRMED run with a GAP step is read at GAP, so
        no B is launched; its blocking names the step."""
        sj = steps_json(P_FLAT, "[nb:LEM-7, nb:LEM-8]", "", hyps=["H1"], items=[])
        a = run(steps="<1>1 CONFIRMED; <1>2 GAP; <1>3 CONFIRMED", items=None,
                modulo="none")
        res = decide(a, steps=sj, reg=None)
        self.assertEqual(res["outcome"], "single-negative")
        self.assertFalse(res["launch_b"])
        self.assertIn("<1>2", res["file_items"][0]["text"])
        self.assertEqual(len(anomalies(res, "the statement is CONFIRMED but <1>2")), 1)

    def test_a_step_modulo_missing_from_its_item(self):
        """Design 10.3: <1>3's word carries a modulo its item cones does not list."""
        sj = steps_json(P_10_3, D_10_3, "", hyps=["H1"],
                        items=["group", "finite", "cones", "compact"],
                        established=("paper:lem:cone-a",))
        reg = {"hash": "abc123", "items": {k: {"hash": None, "status": "sketch"}
                                           for k in ("group", "finite", "cones", "compact")}}
        words = ("<1>1 CONFIRMED; <1>2 CONFIRMED; <1>3 CONFIRMED modulo paper:lem:cone-a; "
                 "<1>4 CONFIRMED modulo paper:lem:cone-a")
        it = "group CONFIRMED; finite CONFIRMED; cones CONFIRMED; " \
             "compact CONFIRMED modulo paper:lem:cone-a"
        mk = lambda r: run(run_=r, steps=words, items=it, modulo="paper:lem:cone-a",  # noqa: E731
                           hyps="H1", subject="paper:prop:x")
        res = decide(mk("A"), mk("B"), steps=sj, reg=reg)
        self.assertEqual(len(anomalies(res, "run A: item cones is CONFIRMED without the "
                                            "modulo of steps in its closure "
                                            "(paper:lem:cone-a)")), 1)
        # read modulo it too: the item is proved-modulo cone-a, the others as given
        self.assertEqual(res["proposed_items"]["cones"], ["proved-modulo", "paper:lem:cone-a"])
        self.assertEqual(res["proposed_items"]["finite"], ["proved"])

    def test_blocking_must_name_a_step_the_run_calls_gap(self):
        res = decide(run(verdict="GAP", items="C1 CONFIRMED; C2 GAP; C3 GAP",
                         steps=ALL_10_1.replace("<1>4 CONFIRMED", "<1>4 GAP"),
                         blocking="the torsion argument"))
        self.assertEqual(len(anomalies(res, "run A: its blocking names no step")), 1)
        res = decide(run(verdict="GAP", items="C1 CONFIRMED; C2 GAP; C3 GAP",
                         steps=ALL_10_1.replace("<1>4 CONFIRMED", "<1>4 GAP"),
                         blocking="<1>2: no a is exhibited"))
        self.assertEqual(len(anomalies(res, "its blocking step <1>2 is not one it calls GAP "
                                            "(it says CONFIRMED)")), 1)
        # the design's own example: a sub-step named, its level-1 step GAP
        res = decide(run(verdict="GAP", items="C1 CONFIRMED; C2 GAP; C3 GAP",
                         steps=ALL_10_1.replace("<1>4 CONFIRMED", "<1>4 GAP"),
                         blocking="<1>4.<2>2: the torsion of u(x) needs G finite"))
        self.assertFalse(anomalies(res, "blocking"))

    def test_a_sub_step_weaker_than_its_parent(self):
        res = decide(run(verdict="GAP", items="C1 CONFIRMED; C2 GAP; C3 GAP",
                         steps=ALL_10_1 + "; <1>4.<2>2 GAP", blocking="<1>4.<2>2: x"))
        self.assertEqual(len(anomalies(res, "<1>4 is CONFIRMED but its sub-step <1>4.<2>2 "
                                            "is GAP")), 1)
        self.assertEqual(res["steps"]["words"]["A"]["<1>4"], "GAP")

    def test_an_unknown_step_is_an_anomaly(self):
        res = decide(run(steps=ALL_10_1 + "; <1>9 CONFIRMED"))
        self.assertEqual(len(anomalies(res, "<1>9 is not a step of the attempt")), 1)

    def test_a_bad_steps_line_is_reported(self):
        res = decide(run(steps=ALL_10_1 + "; step 9 GAP"))
        self.assertEqual(len(anomalies(res, "run A steps: steps entry 'step 9 GAP'")), 1)


    def test_a_modulo_taken_from_a_step_is_in_canonical_spelling(self):
        """#191: the modulo an item lacks and its closure's steps carry is added as the
        table spells it, so an established card leaves nothing pending."""
        m, c = "bib:AW21#Remark 3.4", "bib:AW21#Remark3.4"
        steps = ALL_10_1.replace("<1>5 CONFIRMED", "<1>5 CONFIRMED modulo " + m)
        kw = {"items": "C1 CONFIRMED; C2 CONFIRMED; C3 CONFIRMED", "modulo": "none"}
        r = decide(run(steps=steps, **kw), run(run_="B", steps=steps, **kw),
                   steps_json(established=()), established_of=lambda items, _s: {
                       i: {"status": "cited"} for i in items if i == c})
        self.assertEqual(r["items"]["C3"]["modulo"], [c], r["items"]["C3"])
        self.assertEqual(r["items"]["C3"]["pending_inputs"], [])
        self.assertEqual((r["modulo"], r["pending_inputs"]), ([c], []))


class OutsideEveryClosure(unittest.TestCase):
    """#202: <1>7 (QED) is in no item's closure. Its inputs were dropped, and the items, so
    the record, came out without them; its GAP was not said anywhere."""

    QED_MOD = ALL_10_1.replace("<1>7 CONFIRMED", "<1>7 CONFIRMED modulo nb:OPEN-1")

    def test_its_inputs_are_read_on_the_whole(self):
        kw = {"items": "C1 CONFIRMED; C2 CONFIRMED; C3 CONFIRMED", "modulo": "none"}
        res = decide(run(steps=self.QED_MOD, **kw), run(run_="B", steps=self.QED_MOD, **kw),
                     steps_json(established=()))
        self.assertEqual(res["outcome"], "confirmed-modulo")
        self.assertEqual((res["modulo"], res["proposed_status"]),
                         (["nb:OPEN-1"], "proved-modulo"))
        self.assertEqual(res["proposed_items"]["C1"], ["proved-modulo", "nb:OPEN-1"])
        self.assertEqual(len(anomalies(res, "run A: <1>7, outside every item's closure")), 1)

    def test_an_input_an_item_names_already_adds_nothing(self):
        steps = ALL_10_1.replace("<1>7 CONFIRMED", "<1>7 CONFIRMED modulo nb:LEM-8")
        res = decide(run(steps=steps), run(run_="B", steps=steps))
        self.assertEqual(res["proposed_items"]["C1"], ["proved"])
        self.assertFalse(anomalies(res, "outside every"))

    def test_an_established_input_leaves_nothing_pending(self):
        kw = {"items": "C1 CONFIRMED; C2 CONFIRMED; C3 CONFIRMED", "modulo": "none"}
        res = decide(run(steps=self.QED_MOD, **kw), run(run_="B", steps=self.QED_MOD, **kw),
                     steps_json(established=()), established_of=lambda i, _s: {
                         x: {"status": "proved"} for x in i})
        self.assertEqual(res["pending_inputs"], [])

    def test_one_run_alone_naming_it_is_settled(self):
        kw = {"items": "C1 CONFIRMED; C2 CONFIRMED; C3 CONFIRMED", "modulo": "none"}
        res = decide(run(steps=self.QED_MOD, **kw), run(run_="B", **kw), steps_json(established=()))
        self.assertIsNone(res["proposed_status"])
        self.assertFalse(res.get("proposed_items"))

    def test_its_gap_is_said_and_holds_no_item(self):
        steps = ALL_10_1.replace("<1>7 CONFIRMED", "<1>7 GAP")
        res = decide(run(steps=steps), run(run_="B"))
        self.assertEqual(res["outcome"], "confirmed-modulo")
        self.assertEqual(res["proposed_items"]["C1"], ["proved"])
        self.assertIn("<1>7 GAP, outside every item's closure", res["steps_note"])
        self.assertEqual(len(anomalies(res, "<1>7 GAP, outside")), 1)

    def test_a_pass_whose_items_reach_every_step(self):
        res = decide(run(), run(run_="B"))
        self.assertNotIn("steps_note", res)


class StepsDisagreement(unittest.TestCase):
    def test_a_disagreement_names_the_steps(self):
        a = run()
        b = run(run_="B", verdict="GAP", items="C1 CONFIRMED; C2 GAP; C3 GAP",
                steps=ALL_10_1.replace("<1>4 CONFIRMED", "<1>4 GAP") + "; <1>4.<2>2 GAP",
                blocking="<1>4.<2>2: the torsion of u(x) needs G finite")
        res = decide(a, b)
        self.assertEqual(res["outcome"], "per-item")
        self.assertEqual(res["items"]["C2"]["outcome"], "disagreement")
        self.assertEqual(res["steps"]["differ"], [
            {"step": "<1>4", "A": "CONFIRMED", "B": "GAP"},
            {"step": "<1>4.<2>2", "A": "none", "B": "GAP"}])
        self.assertIn("the runs differ on steps <1>4 (A CONFIRMED, B GAP)", res["summary"])
        for it in res["file_items"]:
            self.assertEqual(it["steps"], ["<1>4", "<1>4.<2>2"])
            self.assertIn("steps where A and B differ", it["text"])
        self.assertIn("steps where A and B differ: <1>4", dt._text(res))

    def test_agreeing_runs_name_no_steps(self):
        res = decide(run(), run(run_="B", steps=ALL_10_1.replace(
            "<1>6 CONFIRMED", "<1>6 CONFIRMED modulo nb:LEM-8")))
        self.assertEqual(res["outcome"], "confirmed-modulo")
        self.assertEqual(res["steps"]["differ"],
                         [{"step": "<1>6", "A": "CONFIRMED", "B": "CONFIRMED modulo nb:LEM-8"}])
        self.assertNotIn("differ on steps", res["summary"])


class ClosureCheck(unittest.TestCase):
    """D8 (b): the closure proposes, the run's word decides, a mismatch is an anomaly."""

    def test_a_modulo_the_closure_proposes_is_missing(self):
        it = "C1 CONFIRMED; C2 CONFIRMED; C3 CONFIRMED modulo nb:LEM-8"
        res = decide(run(items=it), run(run_="B", items=it))
        got = anomalies(res, "closure (D8): item C2:")
        self.assertEqual(len(got), 2)                        # one per run
        self.assertIn("cites nb:LEM-8", got[0])
        self.assertIn("the run's word decides", got[0])
        self.assertEqual(res["proposed_items"]["C2"], ["proved"])   # the run's word

    def test_an_established_input_is_not_a_mismatch(self):
        it = "C1 CONFIRMED; C2 CONFIRMED; C3 CONFIRMED"
        res = decide(run(items=it), established=["nb:LEM-8"])
        self.assertFalse(anomalies(res, "closure (D8)"))

    def test_a_modulo_no_step_cites(self):
        it = "C1 CONFIRMED modulo nb:LEM-99; C2 CONFIRMED modulo nb:LEM-8; " \
             "C3 CONFIRMED modulo nb:LEM-8"
        res = decide(run(items=it))
        self.assertEqual(len(anomalies(res, "closure (D8): item C1: run A lists modulo "
                                            "nb:LEM-99, which no step of its closure cites")), 1)
        # a definition only unfolded (DEF) is never a closure input: listing it is a mismatch
        it = ITEMS_OK.replace("C3 CONFIRMED modulo nb:LEM-8",
                              "C3 CONFIRMED modulo nb:LEM-8, nb:DEF-3")
        res = decide(run(items=it))
        self.assertEqual(len(anomalies(res, "item C3: run A lists modulo nb:DEF-3")), 1)

    def test_hypotheses_used_against_the_closure(self):
        res = decide(run(hyps="H1"))
        got = anomalies(res, "closure (D8): run A's hypotheses_used (H1)")
        self.assertEqual(len(got), 1)
        self.assertIn("not used by the run: H2", got[0])
        res = decide(run(hyps="H1, H2, H3"))
        self.assertIn("cited by no step: H3", anomalies(res, "hypotheses_used")[0])
        self.assertFalse(anomalies(decide(run()), "hypotheses_used"))


class WithoutSteps(unittest.TestCase):
    def test_a_run_without_a_steps_line_is_read_as_today_with_a_note(self):
        a, b = run(steps=None), run(run_="B", steps=None)
        res = decide(a, b)
        plain = dt.decide(run(steps=None), run(run_="B", steps=None),
                          items_of=lambda _q: REG_10_1, canon=lambda _q: None)
        self.assertEqual(res["outcome"], plain["outcome"])
        self.assertEqual(res["proposed_items"], plain["proposed_items"])
        self.assertEqual(res["anomalies"], plain["anomalies"])
        self.assertIn("run A gave no `steps:` line on a stepped proof (8 level-1 steps)",
                      res["steps_note"])

    def test_a_proof_without_steps_is_unchanged(self):
        """No steps.json (a prose proof, a pass opened before 3c): byte for byte today's
        result, whatever the runs say."""
        for st in (None, {}, {"steps": []}):
            res = dt.decide(run(), run(run_="B"), items_of=lambda _q: REG_10_1,
                            canon=lambda _q: None, steps=st)
            plain = dt.decide(run(), run(run_="B"), items_of=lambda _q: REG_10_1,
                              canon=lambda _q: None)
            self.assertEqual(res, plain)
            self.assertNotIn("steps", res)

    def test_an_unreadable_steps_json_is_named(self):
        res = decide(run(), steps={"_error": "steps.json is not readable JSON"})
        self.assertEqual(res["outcome"], "awaiting-b")
        self.assertEqual(len(anomalies(res, "decided as a proof without steps")), 1)

    def test_a_reword_run_is_not_checked(self):
        r = run(steps=ALL_10_1.replace("<1>3 CONFIRMED", "<1>3 GAP"))
        r["mode"] = "reword"
        self.assertEqual(dt.check_steps(r, None, steps_json())[2]["anomalies"], [])


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="acad-steps-")
        self.addCleanup(shutil.rmtree, self.d, True)

    def write(self, name, text):
        p = os.path.join(self.d, name)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
        return p

    def cli(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = dt.main(list(argv) + ["--no-registry", "--json"])
        return code, json.loads(buf.getvalue())

    def report(self, r, steps):
        return ("Report.\n\nVERDICT\nsubject: nb:LEM-20\npass: 2026-12-02-T-0009\nrun: %s\n"
                "verdict: GAP\nmodulo: none\nmodel: claude-fable-5-1\nstatement_hash: abc123\n"
                "blocking: <1>4.<2>2: x\nticket: T-0009\nsteps: %s\n" % (r, steps))

    def test_the_steps_json_beside_run_a_is_read(self):
        a = self.write("A.md", self.report("A", ALL_10_1.replace("<1>4 CONFIRMED",
                                                                 "<1>4 GAP")))
        code, res = self.cli(a)
        self.assertEqual(code, 0)
        self.assertNotIn("steps", res)                         # no steps.json yet
        rsteps.write_steps_json(os.path.join(self.d, "steps.json"), steps_json())
        code, res = self.cli(a)
        self.assertEqual(res["steps"]["file"], os.path.join(self.d, "steps.json")
                         .replace("\\", "/"))
        self.assertEqual(res["steps"]["words"]["A"]["<1>4"], "GAP")
        code, res = self.cli(a, "--steps", "-")
        self.assertNotIn("steps", res)


if __name__ == "__main__":
    unittest.main()
