"""prove_inputs.py (#126, points 2 and 4): the scoped falsifier waiver and the inputs plan."""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _fixtures  # noqa: E402,F401  (puts the plugin's scripts on sys.path)
import prove_inputs as pi  # noqa: E402

LINE = "- 2026-11-19 human: none of the flat-structure falsifiers for now"


class WaiverTests(unittest.TestCase):
    def test_a_plan_line_of_the_human_waives(self):
        for words in ("none of the flat-structure falsifiers for now", "no falsifiers here",
                      "falsifiers waived", "skip the falsifiers"):
            self.assertTrue(pi.plan_waiver("# plan\n- 2026-11-19 human: %s\n" % words), words)

    def test_only_the_humans_dated_line_counts(self):
        for text in ("no falsifiers", "- 2026-11-19 main: no falsifiers",
                     "- 2026-11-19 human (via main session): no falsifiers",
                     "- human: no falsifiers", "- 2026-11-19 human: run more experiments"):
            self.assertEqual(pi.plan_waiver(text), "", text)

    def test_a_later_line_lifts_it(self):
        text = LINE + "\n- 2026-11-25 human: run the falsifiers again\n"
        self.assertEqual(pi.plan_waiver(text), "")
        self.assertEqual(pi.plan_waiver(text + "- 2026-11-26 human: no falsifiers after all\n"),
                         "- 2026-11-26 human: no falsifiers after all")

    def test_config_scope_by_id_or_prefix(self):
        cfg = {"researcher": {"falsifierWaivers": [
            {"scope": "flat:FND-", "line": LINE}, {"scope": "GEO-7", "line": LINE},
            {"scope": "flat:", "line": "no falsifiers"}]}}
        self.assertEqual(pi.config_waiver(cfg, "flat:FND-38"), ("flat:FND-", LINE))
        self.assertEqual(pi.config_waiver(cfg, "flat:GEO-7"), ("GEO-7", LINE))
        self.assertEqual(pi.config_waiver(cfg, "flat:GEO-70"), ("", ""))   # not a prefix scope
        self.assertEqual(pi.config_waiver(cfg, "flat:PER-2"), ("", ""))    # an entry without the line
        self.assertEqual(pi.config_waiver({}, "flat:FND-38"), ("", ""))

    def test_waiver_reads_the_tickets_cowork_plan_and_the_home(self):
        with tempfile.TemporaryDirectory() as d:
            board, home = os.path.join(d, "board"), os.path.join(d, "home")
            os.makedirs(os.path.join(board, "cowork"))
            os.makedirs(os.path.join(home, ".claude"))
            with open(os.path.join(board, "cowork", "2026-11-19-flat-structures.md"), "w") as fh:
                fh.write("# flat-structures\n" + LINE + "\n")
            r = pi.waiver("flat:FND-38", {"cowork": "flat-structures"}, None, home, board)
            self.assertEqual((r["waived"], r["source"], r["scope"], r["line"]),
                             (True, "cowork", "flat-structures", LINE))
            self.assertFalse(pi.waiver("flat:FND-38", {}, None, home, board)["waived"])
            self.assertFalse(pi.waiver("flat:FND-38", {"cowork": "other"}, None, home, board)["waived"])
            with open(os.path.join(home, ".claude", "academy.json"), "w") as fh:
                json.dump({"researcher": {"falsifierWaivers": [{"scope": "flat:FND-", "line": LINE}]}}, fh)
            r = pi.waiver("flat:FND-38", {}, None, home, board)
            self.assertEqual((r["waived"], r["source"]), (True, "config"))


class InputsTests(unittest.TestCase):
    INSTANCES = {"expert@t": {"role": "expert"}, "researcher@flat": {"role": "researcher", "ns": "flat"},
                 "author@t": {"role": "author", "ns": "paper"}}

    def plan(self, ids, statuses, metas=()):
        return pi.plan_inputs("flat:FND-38", ids, list(metas), statuses.get, self.INSTANCES)

    def test_each_action(self):
        statuses = {"flat:FND-1": "proved", "flat:FND-2": "sketch", "flat:FND-3": "open",
                    "flat:FND-4": "sketch", "paper:lem:x": "open"}
        metas = [{"id": "T-0007", "kind": "verify", "status": "blocked", "refs": ["flat:FND-4"]},
                 {"id": "T-0008", "kind": "verify", "status": "delivered", "refs": ["flat:FND-2"]}]
        rows = {r["id"]: r for r in self.plan(
            ["flat:FND-1", "FND-2", "flat:FND-3", "flat:FND-4", "paper:lem:x", "flat:FND-38"],
            statuses, metas)}
        self.assertNotIn("flat:FND-38", rows)                         # the claim itself
        self.assertEqual(rows["flat:FND-1"]["action"], "none")
        self.assertEqual((rows["flat:FND-2"]["action"], rows["flat:FND-2"]["to"]), ("verify", "expert@t"))
        self.assertEqual((rows["flat:FND-3"]["action"], rows["flat:FND-3"]["to"]), ("prove", "researcher@flat"))
        self.assertEqual((rows["flat:FND-4"]["action"], rows["flat:FND-4"]["ticket"]), ("link", "T-0007"))
        self.assertEqual(rows["paper:lem:x"]["action"], "none")       # no Researcher owns paper:
        self.assertIn("namespace 'paper'", rows["paper:lem:x"]["why"])

    def test_a_ticket_for_a_new_claim_settles_none_of_its_other_refs(self):
        """#189: beside new:<ns> the refs are inputs (T-2772 named s1:GEO-135 as one)."""
        t = {"id": "T-0009", "kind": "prove", "status": "open", "refs": ["new:flat", "flat:FND-3"]}
        self.assertEqual(self.plan(["flat:FND-3"], {"flat:FND-3": "open"}, [t])[0]["action"], "prove")
        t["refs"] = ["flat:FND-3"]
        self.assertEqual(self.plan(["flat:FND-3"], {"flat:FND-3": "open"}, [t])[0]["ticket"], "T-0009")

    def test_an_unreadable_registry_reads_as_unknown(self):
        def boom(_q):
            raise RuntimeError("no registry")
        rows = pi.plan_inputs("flat:FND-38", ["flat:FND-3"], [], boom, self.INSTANCES)
        self.assertEqual((rows[0]["status"], rows[0]["action"]), ("unknown", "prove"))


#: T-2772 as filed (2026-12-26): a new claim; it was worked as a repair of s1:GEO-143
T2772 = {"id": "T-2772", "kind": "prove", "to": "researcher@t",
         "title": "Register and prove: finitely many families of dark pairs, the corrected "
                  "LMW16 Theorem 10(ii)",
         "ask": "Register one s1 claim stating the finiteness of families, and prove it.",
         "deliverable": "New s1 claim with a complete proof attempt and a verify ticket",
         "refs": ["s1:GEO-143", "s1:GEO-135", "bib:LMW16", "bib:EMM15"]}


class SubjectTests(unittest.TestCase):
    """prove_inputs.py subject (#189): the claim prove.js was given against the ticket's own
    words, before the ticket is taken."""

    def check(self, claim, **kw):
        return pi.subject(claim, dict(T2772, **kw), "s1")

    def test_the_recorded_ticket_is_refused_for_each_of_its_refs(self):
        r = self.check("s1:GEO-143")
        self.assertFalse(r["ok"])
        self.assertIn("new:s1", r["why"])

    def test_a_new_claim_is_proved_only_as_itself(self):
        refs = ["new:s1"] + T2772["refs"]
        self.assertEqual(self.check("s1:GEO-145", refs=refs), {"ok": True, "mode": "new", "why": ""})
        for c in ("s1:GEO-143", "GEO-143", "s1:GEO-135"):          # the inputs
            r = self.check(c, refs=refs)
            self.assertFalse(r["ok"], c)
            self.assertIn("claims_new", r["why"])
        self.assertFalse(self.check("flat:FND-3", refs=refs)["ok"])   # another namespace
        self.assertFalse(self.check("bib:LMW16", refs=refs)["ok"])

    def test_an_item_ref_is_a_ref_of_its_claim(self):
        refs = ["new:s1", "s1:GEO-143#C2"]
        self.assertFalse(self.check("s1:GEO-143", refs=refs)["ok"])          # an input
        kw = {"ask": "Take it to a proof.", "deliverable": "An attempt", "title": "Repair s1:GEO-143",
              "refs": ["s1:GEO-143#C2", "s1:GEO-135"]}
        self.assertTrue(self.check("s1:GEO-143", **kw)["ok"])
        self.assertFalse(self.check("s1:GEO-135", **kw)["ok"])

    def test_an_existing_claim_and_other_kinds(self):
        def check(claim, **kw):
            return self.check(claim, **dict(dict(ask="Take it to a proof.", deliverable="An attempt"), **kw))
        self.assertTrue(check("s1:GEO-3", title="Prove s1:GEO-3", refs=["s1:GEO-3", "s1:GEO-9"])["ok"])
        self.assertTrue(check("GEO-3", title="Prove s1:GEO-3", refs=["s1:GEO-3"])["ok"])
        # a ref that is only an input is not the subject; the title may name two subjects
        r = check("s1:GEO-9", title="Prove s1:GEO-3", refs=["s1:GEO-3", "s1:GEO-9"])
        self.assertFalse(r["ok"])
        self.assertIn("s1:GEO-3", r["why"])
        self.assertTrue(check("s1:GEO-9", title="Repair s1:GEO-3 and s1:GEO-9",
                                   refs=["s1:GEO-3", "s1:GEO-9"])["ok"])
        # a claim split off and registered while working the ticket: the caller named it
        self.assertTrue(check("s1:GEO-77", title="Prove s1:GEO-3", refs=["s1:GEO-3"])["ok"])
        self.assertTrue(self.check("s1:GEO-145")["ok"])     # T-2772's own new claim
        self.assertTrue(check("s1:GEO-3", kind="research")["ok"])
        self.assertTrue(check("s1:GEO-3", title="Close the gap", refs=[])["ok"])   # the caller named it


class RouteTests(unittest.TestCase):
    """routes.route on a prove ticket (#189)."""

    def test_new_goes_to_the_lead_ambiguous_to_the_human(self):
        import routes
        r = routes.route(dict(T2772, refs=["new:s1"] + T2772["refs"]))
        self.assertEqual((r["how"], r["target"]), ("agent", "lead-researcher"))
        self.assertIn("claims_new", r["why"])
        r = routes.route(T2772)
        self.assertEqual(r["how"], "human")
        self.assertIn("new:", r["why"])
        r = routes.route(dict(T2772, title="Prove s1:GEO-143", ask="Repair step 2.", deliverable="An attempt"))
        self.assertEqual(r["target"], "researcher:prove")
        self.assertEqual(routes.route({"kind": "prove", "refs": []})["target"], "researcher:prove")


STEPPED = """---
object: flat:FND-38
attempt: 2
by: prover
date: 2026-12-02
outcome: complete
form: steps
dependencies: [flat:FND-48, flat:FND-49]
---

## Statement as attempted

**H1.** S compact.
**C1.** the first.
**C2.** the second.

## Proof

**<1>1.** PROVE C1.  BY H1, flat:FND-48#C2.
**<1>2.** A middle fact.  BY <1>1, flat:FND-49.
**<1>3.** PROVE C2.  BY <1>2.

## Gaps

None.
"""


class StepColumnsTests(unittest.TestCase):
    """#127 phase 3d: for a stepped attempt each row names the steps citing the input and
    the items whose closure holds it."""
    INSTANCES = InputsTests.INSTANCES

    def test_rows_name_steps_and_items(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "attempt-2.md")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(STEPPED)
            uses = pi.step_uses("flat:FND-38", path)
        self.assertEqual(uses["flat:FND-48"], {"steps": ["<1>1"], "items": ["C1", "C2"]})
        rows = {r["id"]: r for r in pi.plan_inputs(
            "flat:FND-38", ["flat:FND-48", "FND-49", "flat:FND-50"], [],
            {"flat:FND-48": "sketch", "flat:FND-49": "open", "flat:FND-50": "open"}.get,
            self.INSTANCES, uses=uses)}
        self.assertEqual((rows["flat:FND-48"]["steps"], rows["flat:FND-48"]["items"]),
                         (["<1>1"], ["C1", "C2"]))
        self.assertEqual((rows["flat:FND-49"]["steps"], rows["flat:FND-49"]["items"]),
                         (["<1>2"], ["C2"]))
        self.assertEqual((rows["flat:FND-50"]["steps"], rows["flat:FND-50"]["items"]), ([], []))

    def test_a_prose_attempt_has_no_step_columns(self):
        prose = STEPPED.replace("form: steps\n", "").split("## Proof")[0] + "## Proof\n\nBy FND-48.\n"
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "attempt-2.md")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(prose)
            self.assertIsNone(pi.step_uses("flat:FND-38", path))
        rows = pi.plan_inputs("flat:FND-38", ["flat:FND-48"], [], {}.get, self.INSTANCES)
        self.assertNotIn("steps", rows[0])                 # no --attempt: the rows as before


if __name__ == "__main__":
    unittest.main()
