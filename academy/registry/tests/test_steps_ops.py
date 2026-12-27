"""#127 phase 3d: what the prove workflow does with a step tree (``core/steps_ops.py``):
the prove view (violations, GAP steps with their class and conjecture, D4 (b)), the
conjecture of a step, the steps and items that use each input, and step promotion; and
``registry.py steps --json --prove``."""
import json
import unittest

import _util  # noqa: F401  (puts the registry package on sys.path)
from registry.core import steps
from registry.core import steps_ops as O

import test_steps as TS
from test_steps import D_10_1, FLAT, FLAT_DEPS, P_10_1, S_10_1, attempt


def flat(proof=FLAT, deps=FLAT_DEPS, **kw):
    t = attempt(proof, deps, **kw)
    return steps.analyse(t, hyps=["H1"], items=[]), t


GAP = FLAT.replace("**<1>2.** The cylinder is horizontal.  BY <1>1, bib:KEY#Theorem 3.",
                   "**<1>2.** The cylinder is horizontal.  BY <1>1.\nGAP.")


class ProveView(unittest.TestCase):
    def test_a_clean_attempt(self):
        a, t = flat()
        v = O.prove_view(a, t)
        self.assertEqual((v["form"], v["stepped"], v["composite"]), ("steps", True, False))
        self.assertEqual((v["violations"], v["gap_steps"], v["gaps"]), ([], [], []))

    def test_gap_steps_with_their_class_text_and_conjecture(self):
        a, t = flat(GAP, "[nb:LEM-2]", outcome="in-progress",
                    gaps="- [fix-unclear] <1>2: no bound on the height; see nb:LEM-9.")
        v = O.prove_view(a, t)
        self.assertEqual(v["violations"], [])
        self.assertEqual(v["gap_steps"], ["<1>2"])
        g = v["gaps"][0]
        self.assertEqual((g["step"], g["class"], g["gap"]), ("<1>2", "fix-unclear", True))
        self.assertEqual(g["text"], "no bound on the height; see nb:LEM-9.")
        self.assertEqual(g["rests_on"], ["nb:LEM-9"])
        self.assertIn("<1>2:", g["conjecture"])
        self.assertIn("The cylinder is horizontal", g["conjecture"])
        self.assertIn("given <1>1:", g["conjecture"])               # the steps it cites

    def test_violations_are_listed(self):
        a, t = flat(GAP, "[nb:LEM-2]", outcome="in-progress")    # the GAP not under ## Gaps
        v = O.prove_view(a, t)
        self.assertTrue(any("GAP step not listed" in x["message"] for x in v["violations"]))
        self.assertEqual(v["violations"][0]["step"], "<1>2")

    def test_composite_prose(self):
        t = attempt("Two steps.\n\n**Step 1.** x.\n\n**Step 2.** y.", "[]", form="")
        v = O.prove_view(steps.analyse(t, hyps=[], items=[]), t)
        self.assertEqual((v["stepped"], v["composite"]), (False, True))

    # -- #188: what declares a dependency
    CHAIN = ("| Input | Status |\n|---|---|\n| nb:LEM-2 | proved |\n| bib:KEY#Theorem 3 | card |\n\n"
             "**The chain below.** nb:LEM-2 is modulo nb:GEO-135 and bib:LMW16#Theorem11; "
             "DEF only: paper:defn:arithmetic.")

    def test_ids_named_only_in_the_inputs_section_declare_nothing(self):
        """T-2766 (s1:GEO-140, attempt-3): the Inputs section also named what the inputs
        themselves rest on; the BY lines and dependencies: agreed."""
        a, t = flat()
        old = t[t.index("## Inputs and their status"):].split("\n## ", 1)[0]
        t = t.replace(old, "## Inputs and their status\n\n" + self.CHAIN + "\n\n")
        self.assertIn("nb:GEO-135", t)
        v = O.prove_view(steps.analyse(t, hyps=["H1"], items=[]), t, subject="nb:LEM-9")
        self.assertEqual(v["violations"], [])
        self.assertEqual(v["inputs"], ["nb:LEM-2", "bib:KEY#Theorem 3"])
        self.assertEqual(v["dependencies"], ["nb:LEM-2", "bib:KEY#Theorem 3"])

    def undeclared(self, words, by="", subject="nb:LEM-9", ns=None, defs=""):
        proof = FLAT.replace("**<1>2.** The cylinder is horizontal.  BY <1>1, bib:KEY#Theorem 3.",
                             "**<1>2.** The cylinder is horizontal.  BY <1>1, bib:KEY#Theorem 3%s.%s\n%s"
                             % (by, defs, words))
        self.assertIn(words, proof)
        a, t = flat(proof)
        return [(x["step"], x["message"].split(" ")[0], x["kind"])
                for x in O.prove_view(a, t, subject=subject, namespaces=ns)["violations"]]

    def test_an_id_cited_in_a_step_and_declared_nowhere_is_a_violation(self):
        self.assertEqual(self.undeclared("By nb:GEO-7, it is a cylinder."),
                         [("<1>2", "nb:GEO-7", "dependencies")])
        self.assertEqual(self.undeclared("By paper:lem:a-b#C2 and [bib:OTHER#Prop4]."),
                         [("<1>2", "paper:lem:a-b", "dependencies"),
                          ("<1>2", "bib:OTHER#Prop4", "dependencies")])
        # another pinpoint of a source declared with one
        self.assertEqual(self.undeclared("See bib:KEY#Theorem 4."), [("<1>2", "bib:KEY#Theorem", "dependencies")])

    def test_what_a_step_may_name_without_declaring_it(self):
        for words in ("By nb:LEM-2 again.", "By nb:LEM-2#C1.",                  # declared, in another BY
                      "By bib:KEY#Theorem 3, and bib:KEY as a whole.",
                      "This is nb:LEM-9 itself.",                              # the claim
                      "In Q: the point x, see fig:one and https://x.y."):      # no registry ids
            self.assertEqual(self.undeclared(words), [], words)
        self.assertEqual(self.undeclared("A nb:DEF-4 is flat.", defs="  DEF nb:DEF-4."), [])
        # with the workspace's namespaces known, another prefix is no id
        self.assertEqual(self.undeclared("The map f:X of zz:GEO-7.", ns={"nb"}), [])

    @unittest.expectedFailure
    def test_a_longer_pinpoint_is_not_the_declared_shorter_one(self):
        """Review of 9bb6636: a declared pinpoint is matched as a bare prefix of the step's
        words, so Theorem 30 and Theorem 3.1 pass as the declared Theorem 3."""
        for words in ("See bib:KEY#Theorem 30.", "See bib:KEY#Theorem 3.1 for this."):
            self.assertEqual([x[2] for x in self.undeclared(words)], ["dependencies"], words)

    def test_a_wrong_declared_list_is_marked_as_such(self):
        for deps in ("[nb:LEM-2]", "[nb:LEM-2, bib:KEY#Theorem 3, nb:GEO-9]"):
            a, t = flat(deps=deps)
            v = O.prove_view(a, t)["violations"]
            self.assertEqual([x["kind"] for x in v], ["dependencies"], deps)
        a, t = flat(GAP, "[nb:LEM-2]", outcome="in-progress")
        self.assertEqual([x["kind"] for x in O.prove_view(a, t)["violations"]], [""])


class Conjecture(unittest.TestCase):
    def setUp(self):
        self.t = attempt(P_10_1, D_10_1, statement=S_10_1)
        self.a = steps.analyse(self.t)

    def test_hypotheses_assume_given_prove(self):
        c = O.conjecture(self.a, "<1>3", {"H1": "S compact"})
        self.assertEqual(c["hypotheses"], ["H1", "H2"])
        self.assertEqual(c["assume"], ["x a marked point"])
        self.assertEqual([g["step"] for g in c["given"]], ["<1>1", "<1>2"])
        self.assertEqual(c["prove"], "u_a(x) ∈ F_k")
        self.assertIn("H1: S compact", c["text"])
        self.assertIn("assuming x a marked point", c["text"])

    def test_a_case_proves_its_parents_goal(self):
        c = O.conjecture(self.a, "<1>5.<2>3")
        self.assertEqual(c["assume"], ["k = 2"])
        self.assertIn("G_k ≅", c["prove"])

    def test_a_cited_assume_step_keeps_its_hypothesis(self):
        c = O.conjecture(self.a, "<1>4.<2>2")
        self.assertIn("assuming x a marked point, u_a(x) ∈ F_k", c["text"])


class InputUses(unittest.TestCase):
    def test_steps_and_items(self):
        a = steps.analyse(attempt(P_10_1, D_10_1, statement=S_10_1))
        u = O.input_uses(a)
        self.assertEqual(u["nb:LEM-8"], {"steps": ["<1>4.<2>3"], "items": ["C2", "C3"]})
        self.assertEqual(u["nb:FND-19"]["steps"], ["<1>0"])
        self.assertEqual(u["nb:FND-19"]["items"], ["C1", "C2", "C3"])
        self.assertNotIn("nb:DEF-3", u)                              # DEF is no input


class Promote(unittest.TestCase):
    def setUp(self):
        self.t = attempt(P_10_1, D_10_1, statement=S_10_1)
        self.a = steps.analyse(self.t)

    def test_a_composite_step_becomes_a_claim(self):
        r = O.promote(self.a, self.t, "<1>4", "nb:LEM-21",
                      item_texts={"C2": "a translate sends the marked set into F_k"})
        self.assertEqual(r["status"], "sketch")
        self.assertEqual([(h["key"], h["from"]) for h in r["hypotheses"]],
                         [("H1", "<1>3"), ("H2", "<1>0")])
        self.assertEqual(r["conclusion"], "a translate sends the marked set into F_k")
        self.assertEqual(r["statement_lines"][-1], "Then a translate sends the marked set into F_k.")
        self.assertEqual(r["dependencies"], ["nb:LEM-7", "nb:LEM-8"])
        # its proof: the sub-steps one level up, references to outside steps renamed
        self.assertIn("**<1>1.** G_k is finite.  BY nb:LEM-7#C4.", r["attempt"])
        self.assertIn("**<1>2.** u(x) is torsion for every marked x.  BY H1, <1>1.", r["attempt"])
        self.assertIn("**<1>3.** QED.  BY <1>2, nb:LEM-8, H2.", r["attempt"])
        new = attempt(r["attempt"], "[nb:LEM-7, nb:LEM-8]",
                      statement="\n".join(r["statement_lines"]), outcome="in-progress")
        self.assertEqual([f.text() for f in steps.analyse(new).violations], [])
        # the parent: BY the new id and the hypotheses where they live, sub-steps gone
        p = r["parent"]
        self.assertIn("**<1>4.** PROVE C2.  BY nb:LEM-21, <1>3, <1>0.", p)
        self.assertIn("<!-- promoted to nb:LEM-21 -->", p)
        self.assertNotIn("u(x) is torsion", p)
        self.assertIn("dependencies: [nb:FND-15#C3, nb:FND-9#C1, nb:FND-19, nb:LEM-7, nb:LEM-21]", p)
        a2 = steps.analyse(p)
        self.assertEqual([f.text() for f in a2.findings], [])
        self.assertEqual(O.input_uses(a2)["nb:LEM-21"], {"steps": ["<1>4"], "items": ["C2", "C3"]})

    def test_an_assume_step_and_a_case(self):
        r = O.promote(self.a, self.t, "<1>3", "nb:LEM-21", {"H2": "stabilisers non-trivial"})
        self.assertEqual([h["text"] for h in r["hypotheses"]][:2],
                         ["stabilisers non-trivial", "x a marked point"])
        self.assertIn("**<1>1.** QED.  BY H1, H3, H4, nb:LEM-7#C4.", r["attempt"])
        self.assertEqual(steps.analyse(r["parent"]).violations, [])
        r = O.promote(self.a, self.t, "<1>5.<2>3", "nb:LEM-21")
        self.assertEqual(r["hypotheses"][0]["text"], "k = 2")
        self.assertIn("G_k ≅", r["conclusion"])
        self.assertIn("  **<2>3.** CASE k = 2.  BY nb:LEM-21, <2>3, <2>1.", r["parent"])
        self.assertEqual(steps.analyse(r["parent"]).violations, [])

    def test_refusals(self):
        with self.assertRaises(O.PromoteError):
            O.promote(self.a, self.t, "<1>7", "nb:X-1")              # a QED
        with self.assertRaises(O.PromoteError):
            O.promote(self.a, self.t, "<1>9", "nb:X-1")              # no such step

    def test_a_gap_leaf_becomes_an_open_dependency(self):
        a, t = flat(GAP, "[nb:LEM-2]", outcome="in-progress",
                    gaps="- [fix-unclear] <1>2: no bound on the height.")
        r = O.promote(a, t, "<1>2", "nb:LEM-30")
        self.assertEqual((r["status"], r["attempt"]), ("open", None))
        self.assertIn("- [fix-known] <1>2: rests on nb:LEM-30", r["parent"])
        a2 = steps.analyse(r["parent"], hyps=["H1"], items=[])
        self.assertEqual(a2.violations, [])
        self.assertFalse(a2.by_name()["<1>2"].gap)
        g = O.gap_items(a2, r["parent"])[0]
        self.assertEqual((g["class"], g["rests_on"]), ("fix-known", ["nb:LEM-30"]))
        # a GAP inside a promoted subtree is refused
        inner = P_10_1.replace("  **<2>1.** G_k is finite.  BY nb:LEM-7#C4.",
                               "  **<2>1.** G_k is finite.  BY nb:LEM-7#C4.\n  GAP.")
        t2 = attempt(inner, D_10_1, statement=S_10_1, outcome="in-progress",
                     gaps="- [fix-known] <1>4.<2>1: cite it.")
        with self.assertRaises(O.PromoteError):
            O.promote(steps.analyse(t2), t2, "<1>4", "nb:X-1")


class Cli(unittest.TestCase):
    setUp = TS.Homes.setUp
    run_cli = TS.Homes.run_cli

    def test_prove_view_in_the_json(self):
        rc, out, err = self.run_cli("s1:LEM-20", "--json", "--prove")
        self.assertEqual(rc, 0, out + err)
        data = json.loads(out)
        self.assertEqual(data["prove"]["violations"], [])
        self.assertTrue(data["prove"]["stepped"])
        rc, out, err = self.run_cli("s1:LEM-20", "--json")
        self.assertNotIn("prove", json.loads(out))                 # only when asked

    def test_an_undeclared_citation_in_a_step_exits_1_with_prove_only(self):
        """The workflow checks the exit code against the listed violations, so a clerk that
        drops one is seen; the plain check and its findings do not change."""
        t = self.att.read_text(encoding="utf-8")
        i = t.index("**<1>2.**")
        j = t.index("\n", i) + 1
        TS.write(self.att, t[:j] + "By s1:LEM-21, done.\n" + t[j:])
        rc, out, err = self.run_cli("s1:LEM-20", "--json", "--prove")
        data = json.loads(out)
        self.assertEqual([(v["step"], v["kind"]) for v in data["prove"]["violations"]],
                         [("<1>2", "dependencies")], out + err)
        self.assertEqual(rc, 1)
        self.assertEqual([f for f in data["findings"] if f["level"] == "V"], [])
        rc, out, err = self.run_cli("s1:LEM-20", "--json")
        self.assertEqual(rc, 0, out + err)


if __name__ == "__main__":
    unittest.main()
