"""#127 phase 3b: the step tree of a proof attempt (``core/steps.py``; the design
``academy/docs/superpowers/specs/2026-12-02-proof-steps-design.md``, sections 2, 3 and
10, and the human's decisions of 2026-12-02). The three worked examples of section 10 are
the main fixtures (anonymised as in the design), then each check's positive and negative
case, the hashes, the closure, the CLI and ``registry.py check``."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from _util import notebook_config, write

import registry
from registry import cli
from registry.core import steps
from registry.profiles import s1kb

from test_structure import quiet


def attempt(proof, deps="[]", form="steps", gaps="None.", outcome="complete",
            statement="", date="2026-12-02", extra=""):
    fm = ["---", "object: nb:LEM-20", "attempt: 2", "by: prover", "date: " + date,
          "outcome: " + outcome]
    if form:
        fm.append("form: " + form)
    if deps is not None:
        fm.append("dependencies: " + deps)
    fm += [extra] if extra else []
    return ("\n".join(fm) + "\n---\n\n## Statement as attempted\n\n" + statement +
            "\n\n## Strategy\n\nThe plan.\n\n## Proof\n\n" + proof.strip("\n") +
            "\n\n## Inputs and their status\n\nAs in BY.\n\n## Gaps\n\n" + gaps + "\n")


# -- design 10.1: a notebook lemma, two levels, items C1-C3, setting step <1>0 ----------
S_10_1 = """**H1.** $S$ compact rational conical with $K_S$ cyclic of order $k$.
**H2.** every marked point of $M$ has a non-trivial stabiliser.
**C1.** $k \\in \\{2,3,4,6\\}$.
**C2.** a translate $u_a$ sends the marked set into $F_k$, and $\\Lambda/L \\le G_k$.
**C3.** the bounds on $c$ and $e$."""

P_10_1 = """
**<1>0.** M is a compact connected torus cover; each δ ∈ Δ is an isometry of M with
linear part D(δ), and D is an isomorphism onto K_S.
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
  **<2>2.** ker(1 + r) is the fixed set of -1.  BY nb:LEM-7#C4.
  **<2>3.** CASE k = 2.  BY <2>1.
  **<2>4.** CASE k = 3.  BY <2>1, <2>2.
  **<2>5.** CASE k = 4.  BY <2>2.
  **<2>6.** CASE k = 6.  BY <2>1, <2>2.
  **<2>7.** QED.  BY <1>1, <2>3, <2>4, <2>5, <2>6.

**<1>6.** PROVE C3.  BY <1>4, <1>5, <1>0. DEF nb:DEF-3, nb:DEF-4.
A[N] ≤ Λ/L iff L ⊆ NΛ, proved inline.

**<1>7.** QED.  BY <1>1, <1>4, <1>6.
"""
D_10_1 = "[nb:FND-15#C3, nb:FND-9#C1, nb:FND-19, nb:LEM-7, nb:LEM-8]"

# -- design 10.2: a paper proposition, composite proof, items C1 and C2, no QED -------
S_10_2 = """**H1.** $X$ a torus cover.
**H2.** $\\pi \\colon X \\to Y$ a translation covering with $g(Y) > 1$.
**C1.** $\\Lambda(X) = \\Lambda(Y)$.
**C2.** $\\rho_X = \\rho_Y \\circ \\pi$ for suitable base points."""

P_10_2 = """
**<1>1.** Λ(X) ⊆ Λ(Y), and Q·L(X) = Q·L(Y).  BY H1, H2, paper:fact:covering, paper:lem:inclusion.
**<1>2.** L(Y) ⊆ Λ(X).  BY H2, <1>1.
A zero σ of ω_Y exists as g(Y) > 1; a loop at σ lifts to a path between points of Σ_X.
**<1>3.** Λ(Y) ⊆ Λ(X).  BY <1>2, paper:lem:periods.
**<1>4.** PROVE C1.  BY <1>1, <1>3.
**<1>5.** PROVE C2.  BY C1, <1>4. DEF paper:defn:torus.
Both maps send a point to the holonomy of a path from the base point, modulo Λ.
"""
D_10_2 = "[paper:fact:covering, paper:lem:inclusion, paper:lem:periods]"

# -- design 10.3: four paper items held back by one -----------------------------------
P_10_3 = """
**<1>1.** PROVE group.  BY H1, paper:prop:structure-group.
**<1>2.** PROVE finite.  BY H1.
**<1>3.** PROVE cones.  BY H1, group, paper:lem:cone-a, paper:lem:cone-b.
**<1>4.** PROVE compact.  BY group, finite, cones, paper:lem:thick-a, paper:lem:thick-b.
"""
D_10_3 = ("[paper:prop:structure-group, paper:lem:cone-a, paper:lem:cone-b, "
          "paper:lem:thick-a, paper:lem:thick-b]")
ITEMS_10_3 = ["group", "finite", "cones", "compact"]


def V(a):
    return [f.message for f in a.violations]


def Wn(a):
    return [f.message for f in a.warnings]


class WorkedExamples(unittest.TestCase):
    def test_10_1_parses_two_levels_and_is_clean(self):
        a = steps.analyse(attempt(P_10_1, D_10_1, statement=S_10_1))
        self.assertEqual(V(a), [])
        self.assertEqual(Wn(a), [])
        names = [s.name for s in a.steps]
        self.assertEqual(names[:5], ["<1>0", "<1>1", "<1>2", "<1>3", "<1>4"])
        self.assertIn("<1>4.<2>3", names)
        self.assertIn("<1>5.<2>7", names)
        self.assertEqual(a.hyps, ["H1", "H2"])
        self.assertEqual(a.items, ["C1", "C2", "C3"])
        self.assertEqual(a.item_steps, {"C1": "<1>1", "C2": "<1>4", "C3": "<1>6"})
        bn = a.by_name()
        s0 = bn["<1>0"]
        self.assertTrue(s0.assertion.startswith("M is a compact connected torus cover"))
        self.assertIn("onto K_S", s0.assertion)          # the assertion wraps to its BY
        self.assertEqual(s0.defs, ["nb:DEF-1"])
        self.assertEqual([r.kind for r in s0.by],
                         ["hyp", "registry", "registry", "registry", "standard"])
        self.assertEqual(s0.body, "L spans R^2, else a linear function has a maximum on M.")
        s3 = bn["<1>3"]
        self.assertEqual((s3.kind, s3.assume, s3.prove),
                         ("assume", "x a marked point", "u_a(x) ∈ F_k."))
        self.assertEqual(bn["<1>5.<2>3"].kind, "case")
        self.assertEqual(bn["<1>7"].kind, "qed")
        # <1>0 cited from a level-2 QED: an earlier sibling of its ancestor
        self.assertEqual([r.target for r in bn["<1>4.<2>3"].by if r.kind == "step"],
                         ["<1>4.<2>2", "<1>0"])

    def test_10_1_closures(self):
        a = steps.analyse(attempt(P_10_1, D_10_1, statement=S_10_1))
        c = steps.closures(a)
        # "C1's closure is <1>0, <1>1 and its inputs are three proved lemmas and nb:LEM-7#C1"
        self.assertEqual(c["C1"]["closure"], ["<1>0", "<1>1"])
        self.assertEqual(c["C1"]["inputs"], ["nb:FND-15#C3", "nb:FND-9#C1", "nb:FND-19",
                                             "nb:LEM-7#C1"])
        self.assertEqual(c["C1"]["hypotheses"], ["H1", "H2"])
        self.assertEqual(c["C1"]["standard"], ["compactness", "crystallographic restriction"])
        # H2 reaches C2 through <1>3
        self.assertIn("<1>3", c["C2"]["closure"])
        self.assertEqual(c["C2"]["hypotheses"], ["H1", "H2"])
        self.assertIn("nb:LEM-8", c["C2"]["inputs"])
        self.assertNotIn("<1>5", c["C2"]["closure"])
        # C3 alone uses the two definitions, and only as DEF: never inputs
        self.assertIn("<1>5.<2>7", c["C3"]["closure"])
        for k in c:
            self.assertFalse([x for x in c[k]["inputs"] if x.startswith("nb:DEF")], k)
        # the modulo proposal: what an assessor does not call established
        c2 = steps.closures(a, assess=lambda x: {"established": x != "nb:LEM-8"})
        self.assertEqual(c2["C1"]["modulo"], [])
        self.assertEqual(c2["C2"]["modulo"], ["nb:LEM-8"])
        self.assertEqual(c2["C3"]["modulo"], ["nb:LEM-8"])

    def test_10_2_no_qed_when_every_item_has_its_step(self):
        a = steps.analyse(attempt(P_10_2, D_10_2, statement=S_10_2))
        self.assertEqual(V(a), [])
        self.assertEqual(Wn(a), [])
        c = steps.closures(a)
        # C2's closure contains C1's
        self.assertTrue(set(c["C1"]["closure"]) <= set(c["C2"]["closure"]))
        self.assertEqual(c["C2"]["items"], ["C1"])
        self.assertEqual(c["C1"]["inputs"], ["paper:fact:covering", "paper:lem:inclusion",
                                             "paper:lem:periods"])
        # paper:defn:torus is DEF only: no input, no dependency
        self.assertNotIn("paper:defn:torus", c["C2"]["inputs"])

    def test_10_3_paper_item_keys(self):
        a = steps.analyse(attempt(P_10_3, D_10_3), hyps=["H1"], items=ITEMS_10_3)
        self.assertEqual(V(a), [])
        c = steps.closures(a)
        self.assertEqual(c["finite"]["inputs"], [])            # proved by its own step
        self.assertEqual(c["group"]["inputs"], ["paper:prop:structure-group"])
        self.assertEqual(c["cones"]["inputs"], ["paper:prop:structure-group",
                                                "paper:lem:cone-a", "paper:lem:cone-b"])
        self.assertEqual(set(c["compact"]["inputs"]), set(D_10_3[1:-1].split(", ")))
        self.assertEqual(c["compact"]["items"], ["group", "finite", "cones"])
        # the one unreviewed input holds back exactly the items whose closure has it
        held = [k for k, v in steps.closures(
            a, assess=lambda x: {"established": x != "paper:lem:cone-a"}).items() if v["modulo"]]
        self.assertEqual(held, ["cones", "compact"])

    def test_hashes_stable_under_renumbering(self):
        a = steps.analyse(attempt(P_10_2, D_10_2, statement=S_10_2))
        # insert a step at the top: every number shifts by one
        shifted = P_10_2.replace("<1>5", "<1>6").replace("<1>4", "<1>5").replace(
            "<1>3", "<1>4").replace("<1>2", "<1>3").replace("<1>1", "<1>2")
        shifted = "\n**<1>1.** X is connected.  BY H1.\n" + shifted
        b = steps.analyse(attempt(shifted, D_10_2, statement=S_10_2))
        self.assertEqual(V(b), [])
        ja, jb = steps.steps_json(a), steps.steps_json(b)
        self.assertEqual([s["hash"] for s in ja["steps"]], [s["hash"] for s in jb["steps"]][1:])
        self.assertEqual([s["edges"] for s in ja["steps"]], [s["edges"] for s in jb["steps"]][1:])
        d = steps.diff(ja, jb)
        self.assertEqual(d["added"], ["<1>1"])
        self.assertEqual(d["changed"], [])
        self.assertEqual(d["removed"], [])
        self.assertEqual(d["renumbered"][0], ["<1>1", "<1>2"])
        self.assertEqual(steps.diff(ja, ja)["unchanged"], [s["name"] for s in ja["steps"]])

    def test_hashes_see_content_and_citations(self):
        a = steps.analyse(attempt(P_10_2, D_10_2, statement=S_10_2))
        # whitespace alone changes nothing
        b = steps.analyse(attempt(P_10_2.replace("L(Y) ⊆ Λ(X).  BY", "L(Y)   ⊆ Λ(X). BY"),
                                  D_10_2, statement=S_10_2))
        self.assertEqual(steps.diff(steps.steps_json(a), steps.steps_json(b))["changed"], [])
        # a changed body is a change of that step; its citers' edges change too
        c = steps.analyse(attempt(P_10_2.replace("lifts to a path", "lifts to a loop"),
                                  D_10_2, statement=S_10_2))
        d = steps.diff(steps.steps_json(a), steps.steps_json(c))
        self.assertEqual(d["changed"], ["<1>2", "<1>3"])
        self.assertNotIn("<1>2", d["unchanged"])
        # a changed BY edge (cite <1>1 instead of <1>2) is a change of the citing step
        e = steps.analyse(attempt(P_10_2.replace("BY <1>2, paper:lem:periods",
                                                 "BY <1>1, paper:lem:periods"),
                                  D_10_2, statement=S_10_2))
        self.assertEqual(steps.diff(steps.steps_json(a), steps.steps_json(e))["changed"],
                         ["<1>3"])

    def test_steps_json_file(self):
        a = steps.analyse(attempt(P_10_1, D_10_1, statement=S_10_1))
        data = steps.steps_json(a, subject="nb:LEM-20", attempt="proofs/LEM-20/attempt-2.md")
        tmp = Path(tempfile.mkdtemp(prefix="steps-"))
        self.addCleanup(shutil.rmtree, str(tmp), True)
        p = steps.write_steps_json(tmp / "pass" / "steps.json", data)
        back = json.loads(Path(p).read_text(encoding="utf-8"))
        self.assertEqual(back["schema"], 1)
        self.assertEqual(back["subject"], "nb:LEM-20")
        self.assertEqual(back["steps"][0]["name"], "<1>0")
        self.assertEqual(set(back["steps"][0]) >= {"name", "assertion", "hash", "edges"}, True)
        self.assertEqual(back["items"]["C1"]["closure"], ["<1>0", "<1>1"])
        self.assertEqual(back, data)


FLAT = """
**<1>1.** P lies in a cylinder of C.  BY H1, nb:LEM-2#C1.
**<1>2.** The cylinder is horizontal.  BY <1>1, bib:KEY#Theorem 3.
**<1>3.** QED.  BY <1>2.
"""
FLAT_DEPS = "[nb:LEM-2, bib:KEY#Theorem 3]"


def flat(proof=FLAT, deps=FLAT_DEPS, hyps=("H1",), **kw):
    return steps.analyse(attempt(proof, deps, **kw), hyps=list(hyps), items=[])


class Checks(unittest.TestCase):
    def test_flat_proof_is_clean(self):
        a = flat()
        self.assertEqual((V(a), Wn(a)), ([], []))
        self.assertEqual([s.level for s in a.steps], [1, 1, 1])

    def test_numbering(self):
        self.assertIn("out of sequence: <1>3 follows <1>1", V(flat(
            "**<1>1.** a.  BY H1.\n**<1>3.** QED.  BY <1>1.\n", "[]")))
        self.assertTrue(any("numbering starts at 2" in m for m in V(flat(
            FLAT.replace("<1>3", "<1>4").replace("<1>2", "<1>3").replace("<1>1", "<1>2")))))
        self.assertTrue(any("written twice" in m for m in V(flat(
            FLAT + "**<1>3.** QED.  BY <1>2.\n"))))
        self.assertTrue(any("level 3 after a level-1" in m for m in V(flat(
            FLAT.replace("**<1>2.**", "**<3>1.** x.  BY H1.\n**<1>2.**")))))
        # <1>0 is a setting step
        self.assertEqual(V(flat("**<1>0.** Fix C.  BY H1.\n" + FLAT)), [])

    def test_qed_rules(self):
        no_qed = FLAT.replace("**<1>3.** QED.  BY <1>2.\n", "")
        self.assertTrue(any("top level ends without a QED" in m for m in V(flat(no_qed))))
        early = "**<1>1.** QED.  BY H1.\n**<1>2.** x.  BY H1.\n"
        self.assertTrue(any("QED step is the last" in m for m in V(flat(early, "[]"))))
        sub = ("**<1>1.** x.\n  **<2>1.** y.  BY H1.\n  **<2>2.** z.  BY <2>1.\n"
               "**<1>2.** QED.  BY <1>1.\n")
        self.assertTrue(any("sub-steps of <1>1 end without a QED" in m
                            for m in V(flat(sub, "[]"))))
        self.assertEqual(V(flat(sub.replace("**<2>2.** z.", "**<2>2.** QED."), "[]")), [])

    def test_scope(self):
        fwd = FLAT.replace("BY H1, nb:LEM-2#C1", "BY H1, nb:LEM-2#C1, <1>2")
        self.assertTrue(any("forward reference" in m for m in V(flat(fwd))))
        missing = FLAT.replace("BY <1>2.", "BY <1>2, <1>9.")
        self.assertTrue(any("no step <1>9" in m for m in V(flat(missing))))
        nest = ("**<1>1.** x.\n  **<2>1.** y.  BY H1.\n  **<2>2.** QED.  BY <2>1.\n"
                "**<1>2.** w.  BY <2>1.\n**<1>3.** QED.  BY <1>1, <1>2.\n")
        self.assertTrue(any("sub-step of another step" in m for m in V(flat(nest, "[]"))))
        selfcite = FLAT.replace("BY <1>1, bib", "BY <1>2, <1>1, bib")
        self.assertTrue(any("<1>2 cites itself" in m for m in V(flat(selfcite))))
        # an ASSUME step's sub-steps cite it for its assumption
        assume = ("**<1>1.** ASSUME x in S. PROVE f(x) = 0.\n"
                  "  **<2>1.** g(x) = 0.  BY <1>1, H1.\n  **<2>2.** QED.  BY <2>1.\n"
                  "**<1>2.** QED.  BY <1>1.\n")
        self.assertEqual(V(flat(assume, "[]")), [])
        noassume = assume.replace("ASSUME x in S. PROVE f(x) = 0.", "f vanishes on S.")
        self.assertTrue(any("ancestor without ASSUME" in m for m in V(flat(noassume, "[]"))))

    def test_references(self):
        bad = FLAT.replace("BY <1>2.", "BY <1>2, LEM-9, bib:KEY.")
        msgs = " ".join(V(flat(bad)))
        self.assertIn("BY LEM-9", msgs)
        self.assertIn("needs its pinpoint", msgs)
        self.assertTrue(any("no hypothesis H3" in m for m in V(flat(
            FLAT.replace("BY H1, nb", "BY H1, H3, nb")))))
        self.assertTrue(any("DEF H1" in m for m in V(flat(
            FLAT.replace("BY <1>2.", "BY <1>2. DEF H1.")))))

    def test_items(self):
        stmt = "**H1.** h.\n**C1.** a.\n**C2.** b."
        good = "**<1>1.** PROVE C1.  BY H1.\n**<1>2.** PROVE C2.  BY C1.\n"
        self.assertEqual(V(steps.analyse(attempt(good, "[]", statement=stmt))), [])
        one = "**<1>1.** PROVE C1.  BY H1.\n**<1>2.** QED.  BY <1>1.\n"
        self.assertTrue(any("C2 have no level-1 PROVE" in m for m in V(
            steps.analyse(attempt(one, "[]", statement=stmt)))))
        none = "**<1>1.** x.  BY H1.\n**<1>2.** QED.  BY <1>1.\n"
        self.assertEqual(V(steps.analyse(attempt(none, "[]", statement=stmt))), [])
        extra = good + "**<1>3.** PROVE C5.  BY H1.\n"
        self.assertTrue(any("no item C5" in m for m in V(
            steps.analyse(attempt(extra, "[]", statement=stmt)))))
        twice = good + "**<1>3.** PROVE C2.  BY H1.\n"
        self.assertTrue(any("two proving steps" in m for m in V(
            steps.analyse(attempt(twice, "[]", statement=stmt)))))
        fwd = "**<1>1.** PROVE C1.  BY C2.\n**<1>2.** PROVE C2.  BY H1.\n"
        self.assertTrue(any("does not come earlier" in m for m in V(
            steps.analyse(attempt(fwd, "[]", statement=stmt)))))
        deep = ("**<1>1.** PROVE C1.  BY H1.\n**<1>2.** y.\n  **<2>1.** PROVE C2.  BY H1.\n"
                "  **<2>2.** QED.  BY <2>1.\n**<1>3.** QED.  BY <1>2.\n")
        self.assertTrue(any("is a level-1 step" in m for m in V(
            steps.analyse(attempt(deep, "[]", statement=stmt)))))

    def test_depth(self):
        third = ("**<1>1.** x.\n  **<2>1.** y.\n    **<3>1.** z.  BY H1.\n"
                 "    **<3>2.** QED.  BY <3>1.\n  **<2>2.** QED.  BY <2>1.\n"
                 "**<1>2.** QED.  BY <1>1.\n")
        self.assertTrue(any("third level needs its reason" in m for m in V(flat(third, "[]"))))
        reasoned = third.replace("  **<2>1.** y.\n",
                                 "  **<2>1.** y.\n  DEPTH: the case split is local to y.\n")
        self.assertEqual(V(flat(reasoned, "[]")), [])
        fourth = reasoned.replace("    **<3>1.** z.  BY H1.\n",
                                  "    **<3>1.** z.\n    DEPTH: still local.\n"
                                  "      **<4>1.** w.  BY H1.\n      **<4>2.** QED.  BY <4>1.\n")
        self.assertTrue(any("never more than three levels" in m for m in V(flat(fourth, "[]"))))

    def test_dependencies(self):
        self.assertTrue(any("bib:KEY#Theorem 3 is cited in BY" in m
                            for m in V(flat(deps="[nb:LEM-2]"))))
        self.assertTrue(any("nb:LEM-5 is cited in no BY" in m
                            for m in V(flat(deps="[nb:LEM-2, nb:LEM-5, bib:KEY#Theorem 3]"))))
        self.assertTrue(any("declares no `dependencies:`" in m for m in V(flat(deps=None))))
        # the finding points at the frontmatter's dependencies: line
        self.assertEqual([f.line for f in flat(deps="[nb:LEM-2]").violations], [8])
        # an item fragment counts as its record; a block list works too
        self.assertEqual(V(flat(deps="[nb:LEM-2#C1, bib:KEY#Theorem 3]")), [])

    def test_def_is_not_a_dependency(self):
        withdef = FLAT.replace("BY <1>2.", "BY <1>2. DEF nb:DEF-4.")
        self.assertEqual(V(flat(withdef)), [])
        bad = flat(withdef, deps="[nb:LEM-2, nb:DEF-4, bib:KEY#Theorem 3]")
        self.assertTrue(any("only in DEF" in m for m in V(bad)))

    def test_gap_step(self):
        gap = FLAT.replace("**<1>2.** The cylinder is horizontal.  BY <1>1, bib:KEY#Theorem 3.",
                           "**<1>2.** The cylinder is horizontal.  BY <1>1.\nGAP.")
        a = flat(gap, "[nb:LEM-2]", outcome="in-progress")
        self.assertTrue(a.by_name()["<1>2"].gap)
        self.assertTrue(any("GAP step not listed" in m for m in V(a)))
        ok = flat(gap, "[nb:LEM-2]", outcome="in-progress",
                  gaps="- [fix-unclear] <1>2: no bound on the height.")
        self.assertEqual(V(ok), [])
        self.assertTrue(any("outcome: complete with a fix-unclear GAP" in m for m in V(flat(
            gap, "[nb:LEM-2]", gaps="- [fix-unclear] <1>2: no bound."))))
        self.assertTrue(any("class [unclear]" in m for m in V(flat(
            gap, "[nb:LEM-2]", outcome="in-progress", gaps="- [unclear] <1>2: no bound."))))
        self.assertTrue(any("names <1>7, which is no step" in m for m in V(flat(
            gap, "[nb:LEM-2]", outcome="in-progress",
            gaps="- [fix-unclear] <1>2: x.\n- [fix-known] <1>7: y."))))

    def test_warnings(self):
        w = flat(FLAT.replace(" BY H1, nb:LEM-2#C1.", "\nBecause of the cylinder.")
                 .replace("<1>1, bib", "<1>1, nb:LEM-2, bib"), hyps=["H1"])
        self.assertTrue(any("an empty BY with a body" in m for m in Wn(w)))
        self.assertTrue(any("hypothesis H1 is cited by no step" in m for m in Wn(w)))
        long = FLAT.replace("BY <1>2.", "BY <1>2.\n" + "line\n" * 7)
        self.assertTrue(any("a body of 7 lines" in m for m in Wn(flat(long))))
        nonform = flat(form="")
        self.assertTrue(any("without `form: steps`" in m for m in Wn(nonform)))
        nb = steps.analyse(attempt(FLAT, FLAT_DEPS), hyps=["H1"], items=[],
                           assess=lambda x: {"status": "notation-only"}
                           if x.startswith("nb:LEM-2") else {})
        self.assertTrue(any("notation-only definition belongs in DEF" in m for m in Wn(nb)))

    def test_form_without_steps(self):
        a = steps.analyse(attempt("Prose only.", "[]"), hyps=[], items=[])
        self.assertTrue(any("has no step" in m for m in V(a)))

    def test_d4_composite_prose(self):
        prose = ("The proof proceeds in two steps.\n\n**Step 1: a.** x.\n\n**Step 2: b.** y.\n")
        self.assertTrue(steps.composite_without_steps(attempt(prose, "[]", form="")))
        self.assertFalse(steps.composite_without_steps(attempt(prose, "[]", form="",
                                                               date="2026-11-30")))
        self.assertFalse(steps.composite_without_steps(attempt("One line.", "[]", form="")))


NB_RECORD = """---
id: LEM-20
kind: claim
form: lemma
title: "the deck group"
status: sketch
lifecycle: active
summary: s
depends_on: []
aliases: []
domain: d
tags: []
proof: proofs/LEM-20/attempt-2.md
hypotheses:
  H1: "S compact"
  H2: "stabilisers non-trivial"
items:
  C1: [sketch]
  C2: [sketch]
  C3: [sketch]
evidence: []
history:
  - "2026-12-02 | sketch | created"
---

## Statement

""" + S_10_1.replace("nb:", "s1:") + """

## Proof

See the attempt.
"""


class Homes(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="steps-"))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.nb = self.tmp / "NotebookHome"
        ws = {"instances": {
            "researcher@t": {"role": "researcher", "home": str(self.nb), "ns": "s1"}},
            "board": str(self.tmp / "board"), "human": {"name": "the human"}}
        wsp = write(self.tmp / "workspace.json", json.dumps(ws))
        old = os.environ.get("ACADEMY_WORKSPACE")
        os.environ["ACADEMY_WORKSPACE"] = str(wsp)
        self.addCleanup(lambda: os.environ.__setitem__("ACADEMY_WORKSPACE", old)
                        if old is not None else os.environ.pop("ACADEMY_WORKSPACE", None))
        self.addCleanup(registry.clear_cache)
        notebook_config(self.nb, ns="s1", rules={})
        write(self.nb / "objects" / "claim" / "LEM-20.md", NB_RECORD)
        self.att = write(self.nb / "proofs" / "LEM-20" / "attempt-2.md",
                         attempt(P_10_1.replace("nb:", "s1:"), D_10_1.replace("nb:", "s1:"),
                                 statement=""))
        registry.clear_cache()

    def run_cli(self, *args):
        registry.clear_cache()
        return quiet(cli.main, ["--repo", str(self.nb), "steps"] + list(args))

    def test_cli_reads_the_records_items_and_the_proof_field(self):
        rc, out, err = self.run_cli("s1:LEM-20")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("<1>4.<2>3", out)
        self.assertIn("0 violations", out)
        rc, out, err = self.run_cli("s1:LEM-20", "--json", "--closure", "--hashes")
        data = json.loads(out)
        self.assertEqual(data["items"]["C1"]["closure"], ["<1>0", "<1>1"])
        self.assertEqual(data["subject"], "s1:LEM-20")
        self.assertTrue(all(len(s["hash"]) == 16 for s in data["steps"]))
        # the inputs do not resolve in this home: every one is a modulo candidate
        self.assertIn("s1:LEM-8", data["items"]["C2"]["modulo"])

    def test_cli_exits_non_zero_on_a_violation(self):
        bad = self.nb / "proofs" / "LEM-20" / "attempt-3.md"
        write(bad, attempt(P_10_1.replace("nb:", "s1:"), "[s1:LEM-8]"))
        rc, out, err = self.run_cli("s1:LEM-20", "--attempt", str(bad))
        self.assertEqual(rc, 1)
        self.assertIn("is cited in BY", out)
        rc, out, err = self.run_cli("s1:NOPE-1")
        self.assertEqual(rc, 2)

    def test_check_reports_step_findings_as_warnings(self):
        kb = s1kb.load_kb(self.nb)
        s1kb.run_check(kb)
        self.assertEqual([w for w in kb.warnings if "attempt-2" in w], [])
        write(self.att, attempt(P_10_1.replace("nb:", "s1:"), "[s1:LEM-8]"))
        registry.clear_cache()
        kb = s1kb.load_kb(self.nb)
        s1kb.run_check(kb)
        hits = [w for w in kb.warnings if "attempt-2.md" in w and "steps" in w]
        self.assertTrue(hits, kb.warnings)
        self.assertEqual([e for e in kb.errors if "attempt-2" in e], [])
        # D4 (b): a prose composite proof dated from the ruling on is flagged
        write(self.nb / "proofs" / "LEM-20" / "attempt-3.md", attempt(
            "Two steps.\n\n**Step 1.** x.\n\n**Step 2.** y.", "[]", form=""))
        registry.clear_cache()
        kb = s1kb.load_kb(self.nb)
        s1kb.run_check(kb)
        self.assertTrue([w for w in kb.warnings if "attempt-3.md" in w and "D4" in w],
                        kb.warnings)


if __name__ == "__main__":
    unittest.main()
