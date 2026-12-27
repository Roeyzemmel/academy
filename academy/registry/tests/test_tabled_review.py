"""Independent review of #194/#196: the routes the decision-table check must keep open, and
the ones it must keep shut. Expected values come from the rules, not from the code:
``docs/protocol.md`` 6.3 (a ruling is the human's answer, filed for the claim-keeper with
the two verdict files as ``Grounds (JSON):``, built by ``rulings.grounds``), the decision
table's own rows (a disagreement is "no status change; the ruling is union or
intersection") and #196 (one theorem's card does not establish another)."""

import sys
import unittest
from pathlib import Path
from unittest import mock

import test_items_keeper as K
from _util import write
from registry.core import stale
from registry.core.common import ac
from registry.profiles import fsl

sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
import rulings  # noqa: E402


class Rulings(K.KeeperFixture):
    def pass_of(self, a, b, blocking=""):
        """The claim ``lab:s`` and the grounds rows of a pass with A modulo ``a``, B ``b``."""
        self.plain("in-c", "open")
        self.lab_claim(c1="sketch", c2="sketch", status="sketch", modulo=())
        g = self.grounds("s", "C1")
        for run, mod in (("A", a), ("B", b)):
            p = self.lab / "reviews" / "s" / (run + ".md")
            add = "modulo: %s\n" % (", ".join(mod) or "none")
            if blocking and run == "B":
                add += "blocking: %s\n" % blocking
            p.write_text(p.read_text(encoding="utf-8").replace("agent:", add + "agent:"),
                         encoding="utf-8")
        return {"id": "T-0001", "verdicts": g["verdicts"], "producer_role": "researcher",
                "statement_hash": g["statement_hash"], "union": sorted(set(a) | set(b)),
                "intersection": sorted(set(a) & set(b))}

    def apply(self, r, which):
        g = rulings.grounds(r, which, "as ruled")
        fsl.set_status(self.lab, "lab:s", "proved-modulo" if g.get("modulo") else "proved", g)
        return self.store().records["s"].status

    def settler_stop(self):
        write(self.lab / "reviews" / "s" / "S.json",
              '{"readings": {"differ": false, "evidence": ""}, "inputs": [{"input": "lab:in-b", '
              '"case": 9, "chosen": "", "sources": [], "line": "step 2", "remark": "", '
              '"evidence": "H2 is not verified"}]}')

    @unittest.expectedFailure       # finding: the human's intersection ruling is refused
    def test_a_ruling_on_the_intersection_can_be_applied(self):
        r = self.pass_of(["lab:in-b", "lab:in-c"], ["lab:in-b"], blocking="step 3")
        self.assertEqual(self.apply(r, "intersection"), "proved-modulo")

    @unittest.expectedFailure       # finding: after a settler stop no ruling can be applied
    def test_a_ruling_after_a_settler_stop_can_be_applied(self):
        r = self.pass_of(["lab:in-b"], [])
        self.settler_stop()
        self.assertEqual(self.apply(r, "union"), "proved-modulo")

    @unittest.expectedFailure       # finding: the union is taken with no ruling at all
    def test_a_disagreement_with_no_ruling_sets_nothing(self):
        r = self.pass_of(["lab:in-b"], [], blocking="step 3")
        g = {"basis": "proof", "producer_role": "researcher", "verdicts": r["verdicts"],
             "statement_hash": r["statement_hash"], "modulo": ["lab:in-b"]}
        with self.assertRaises(fsl.Refused):
            fsl.set_status(self.lab, "lab:s", "proved-modulo", g)


class ListedPasses(K.KeeperFixture):
    """#182 / ``core.stale.TABLED_PER_ITEM``: the passes the table confirmed when they were
    concluded and gives ``invalid-amend`` today still count as reviews ("the repaired table
    does not un-review those claims"), so their status can be grounded again."""

    def listed_pass(self):
        self.plain("in-c", "proved")
        self.lab_claim(c1="sketch", c2="sketch", status="sketch", modulo=())
        g = self.grounds("s", "C1")
        g.pop("item"), g.pop("item_hash", None)
        for run in "AB":
            p = self.lab / "reviews" / "s" / (run + ".md")
            add = "items: C1 CONFIRMED; C2 CONFIRMED\n"
            if run == "A":
                add += "add_dependency: [lab:in-c]\n"
            text = p.read_text(encoding="utf-8").replace("agent:", add + "agent:")
            write(self.lab / "reviews" / "s" / "p1" / (run + ".md"), text)
        write(self.lab / "reviews" / "s" / "p1" / "decision.md", "- outcome: `confirmed`\n")
        for r in g["verdicts"]:
            r["ref"] = r["ref"].replace("reviews/s/", "reviews/s/p1/")
        d = self.lab / "reviews" / "s" / "p1"
        patch = mock.patch.object(stale, "TABLED_PER_ITEM",
                                  frozenset(["/".join(d.parts[-3:])]))
        patch.start()
        self.addCleanup(patch.stop)
        dt = stale.decision_table()
        a, b = (dt.read_record(str(d / (r + ".md"))) for r in "AB")
        self.assertTrue(stale.tabled_per_item(d, a, b))     # the staleness reader counts it
        return g

    @unittest.expectedFailure       # finding: the keeper does not consult the list
    def test_a_listed_pass_grounds_its_status_again(self):
        fsl.set_status(self.lab, "lab:s", "proved", self.listed_pass())
        self.assertEqual(self.store().records["s"].status, "proved")


class Cards(unittest.TestCase):
    def test_a_long_card_pinpoint_of_the_same_result_still_matches(self):
        self.assertTrue(ac.card_at("Theorem 1.2", "theorem-1-2", "Theorem 1.2 (Masur): a bound"))

    @unittest.expectedFailure       # finding: the card of Theorem 1.2 establishes item 1(2)
    def test_an_item_of_theorem_1_is_not_theorem_1_2(self):
        self.assertFalse(ac.card_at("Theorem 1(2)", "theorem-1-2",
                                    "Theorem 1.2 (Masur): a bound"))


if __name__ == "__main__":
    unittest.main()
