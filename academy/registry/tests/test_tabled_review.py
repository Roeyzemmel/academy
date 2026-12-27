"""Independent review of #194/#196: the routes the decision-table check must keep open, and
the ones it must keep shut. Expected values come from the rules, not from the code:
``docs/protocol.md`` 6.3 (a ruling is the human's answer, filed for the claim-keeper with
the two verdict files as ``Grounds (JSON):``, built by ``rulings.grounds``), the decision
table's own rows (a disagreement is "no status change; the ruling is union or
intersection") and #196 (one theorem's card does not establish another)."""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

import test_items_keeper as K
from _util import write
from registry.core import discharge, itemedit, stale, tabled
from registry.core.common import ac
from registry.profiles import fsl

sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
import rulings  # noqa: E402


PASS = "2026-12-20-T-0900"


class RulingFixture(K.KeeperFixture):
    """A pass of ``lab:s`` in an Expert's library, and the Expert's decision ticket on it on a
    real (file) board: a ruling counts only as the human's recorded answer there."""

    def setUp(self):
        super().setUp()
        self.lib = self.tmp / "LibraryHome"
        self.board = str(self.tmp / "board")
        p = self.tmp / "workspace.json"
        ws = json.loads(p.read_text(encoding="utf-8"))
        ws["instances"]["expert@t"] = {"role": "expert", "home": str(self.lib)}
        for inst in ws["instances"].values():
            inst["domains"] = ["d"]
        write(p, json.dumps(ws))
        self.ws = ac.load_workspace(str(p))
        self.passdir = self.lib / "reviews" / "lab" / "s" / PASS

    def pass_of(self, a, b, blocking="", extra=""):
        """The claim ``lab:s``, a pass with A modulo ``a``, B ``b``, and its ruling ticket."""
        self.plain("in-c", "open")
        self.lab_claim(c1="sketch", c2="sketch", status="sketch", modulo=())
        h = self.store().statement_hash("s")
        for run, mod in (("A", a), ("B", b)):
            add = extra + "modulo: %s\n" % (", ".join(mod) or "none")
            if blocking and run == "B":
                add += "blocking: %s\n" % blocking
            write(self.passdir / (run + ".md"),
                  K.REVIEW.format(id="s", run=run, h=h).replace("agent:", add + "agent:"))
        return self.ruling()

    def ruling(self, ask="Rule on the inputs of the pass."):
        import board as bd
        t = bd.create_ticket(self.board, "human", "Inputs of lab:s", ask, "a ruling",
                             kind="decision", refs=["lab:s", "file:expert@t/reviews/lab/s/%s/A.md" % PASS],
                             as_instance="expert@t", workspace=self.ws, return_meta=True)
        self.tid = (t[1] if isinstance(t, tuple) else t)["id"]
        return rulings.find_ruling(self.board, self.tid, self.ws)

    def answer(self, r, letter, **kw):
        out = rulings.record(self.board, r, letter, workspace=self.ws, **kw)
        import board as bd
        return rulings.grounds_in(bd.get_ticket(self.board, out["follow_up"])[2])


class Rulings(RulingFixture):
    def apply(self, r, which):
        self.answer(r, rulings.LETTER[which])
        g = rulings.grounds(r, which, "as ruled")
        fsl.set_status(self.lab, "lab:s", "proved-modulo" if g.get("modulo") else "proved", g)
        return self.store().records["s"].status

    def settler_stop(self):
        write(self.passdir / "S.json",
              '{"readings": {"differ": false, "evidence": ""}, "inputs": [{"input": "lab:in-b", '
              '"case": 9, "chosen": "", "sources": [], "line": "step 2", "remark": "", '
              '"evidence": "H2 is not verified"}]}')

    def test_a_ruling_on_the_intersection_can_be_applied(self):
        r = self.pass_of(["lab:in-b", "lab:in-c"], ["lab:in-b"], blocking="step 3")
        self.assertEqual(self.apply(r, "intersection"), "proved-modulo")

    def test_a_ruling_after_a_settler_stop_can_be_applied(self):
        r = self.pass_of(["lab:in-b"], [])
        self.settler_stop()
        self.assertEqual(self.apply(r, "union"), "proved-modulo")

    def test_a_disagreement_with_no_ruling_sets_nothing(self):
        r = self.pass_of(["lab:in-b"], [], blocking="step 3")
        g = {"basis": "proof", "producer_role": "researcher", "verdicts": r["verdicts"],
             "statement_hash": r["statement_hash"], "modulo": ["lab:in-b"]}
        with self.assertRaises(fsl.Refused):
            fsl.set_status(self.lab, "lab:s", "proved-modulo", g)

    def refused(self, g, *words, status="proved-modulo"):
        p = self.lab / "claims" / "lab" / "s.md"
        before = p.read_bytes()
        with self.assertRaises(fsl.Refused) as cm:
            fsl.set_status(self.lab, "lab:s", status, g)
        self.assertEqual(p.read_bytes(), before)
        for w in words:
            self.assertIn(w, str(cm.exception))

    def test_the_follow_up_carries_the_ruling_and_is_what_the_keeper_applies(self):
        r = self.pass_of(["lab:in-b", "lab:in-c"], ["lab:in-b"], blocking="step 3")
        g = self.answer(r, "b")
        self.assertEqual((g["ruling"], g["modulo"]), (self.tid, ["lab:in-b"]))
        fsl.set_status(self.lab, "lab:s", "proved-modulo", g)
        self.assertEqual(self.store().records["s"].status, "proved-modulo")

    def test_an_empty_intersection_is_proved(self):
        r = self.pass_of(["lab:in-b"], [], blocking="step 3")
        fsl.set_status(self.lab, "lab:s", "proved", self.answer(r, "b"))
        self.assertEqual(self.store().records["s"].status, "proved")

    def test_only_the_ruled_list_is_applied(self):
        r = self.pass_of(["lab:in-b", "lab:in-c"], ["lab:in-b"], blocking="step 3")
        g = self.answer(r, "a")                                      # the union
        self.refused(dict(g, modulo=["lab:in-b"]), "(as ruled) confirm the claim modulo lab:in-c")

    def test_a_ruling_that_does_not_stand_applies_nothing(self):
        r = self.pass_of(["lab:in-b"], [], blocking="step 3")
        g = rulings.grounds(r, "union")
        self.refused(g, self.tid, "not answered by the human")       # never answered
        self.refused(dict(g, ruling="T-0777"), "T-0777 cannot be applied")
        import board as bd
        bd.append_to_ticket(self.board, self.tid, "human decision: (b) intersection",
                            as_instance="researcher@t", agent="claim-keeper")
        self.refused(g, "not answered by the human")                 # an agent's line is no answer
        rulings.record(self.board, r, "c", workspace=self.ws)
        self.refused(g, "takes no modulo list", "rerun")
        g.pop("ruling")
        self.refused(g, "disagreement", "lab:in-b", "grounds.ruling")

    def test_a_ruling_on_another_pass_or_claim_applies_nothing(self):
        r = self.pass_of(["lab:in-b"], [], blocking="step 3")
        g = self.answer(r, "a")
        other = self.passdir.parent / "2026-12-21-T-0901"
        for run in "AB":
            t = (self.passdir / (run + ".md")).read_text(encoding="utf-8")
            write(other / (run + ".md"), t.replace("rv-%s-s" % run, "rv-%s-2" % run))
        g2 = json.loads(json.dumps(g).replace(PASS, other.name).replace("-s\"", "-2\""))
        self.refused(g2, "is on the pass reviews/lab/s/%s, not on these runs" % PASS)
        self.assertEqual(tabled._ruled(self.store(), "in-b", self.passdir / "A.md",
                                       self.passdir / "B.md", {}, None, self.tid)["why"],
                         "the ruling %s is about lab:s" % self.tid)

    def test_a_stop_that_leaves_no_status(self):
        r = self.pass_of(["lab:in-b"], [])
        g = self.answer(r, "a")
        self.settler_stop()
        text = (self.passdir / "S.json").read_text(encoding="utf-8").replace(
            '"differ": false, "evidence": ""', '"differ": true, "evidence": "A reads it open"')
        write(self.passdir / "S.json", text)
        self.refused(g, "no list gives a status")
        g.pop("ruling")
        self.refused(g, "no ruling on the lists gives a status", "a new pass")

    def test_the_list_of_the_ticket_s_own_option(self):
        self.pass_of(["lab:in-b", "lab:in-c"], ["lab:in-b"], blocking="step 3")
        r = self.ruling("Choose: (a) accept proved-modulo [lab:in-c]; (b) re-run the pass.")
        g = self.answer(r, "a")
        self.assertEqual(g["modulo"], ["lab:in-c"])
        self.refused(dict(g, modulo=["lab:in-b"]), "modulo lab:in-c")
        fsl.set_status(self.lab, "lab:s", "proved-modulo", g)

    def test_one_item(self):
        extra = "items: C1 CONFIRMED; C2 CONFIRMED modulo lab:in-b\n"
        r = self.pass_of(["lab:in-b"], [], blocking="step 3", extra=extra)
        t = self.passdir / "B.md"
        write(t, t.read_text(encoding="utf-8").replace("C2 CONFIRMED modulo lab:in-b", "C2 CONFIRMED"))
        g = dict(self.answer(r, "b"), item="C2", item_hash=self.store().item_hash("s", "C2"))
        with self.assertRaises(itemedit.Refused) as cm:
            itemedit.set_item("lab:s", self.lab, "C2", "proved", {k: v for k, v in g.items() if k != "ruling"})
        self.assertIn("lab:in-b", str(cm.exception))
        itemedit.set_item("lab:s", self.lab, "C2", "proved", g)
        self.assertEqual(self.store().records["s"].fields["items"]["C2"], ["proved"])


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

    def test_a_listed_pass_grounds_its_status_again(self):
        fsl.set_status(self.lab, "lab:s", "proved", self.listed_pass())
        self.assertEqual(self.store().records["s"].status, "proved")


    def test_each_item_only_as_high_as_its_runs(self):
        """Run A's suggestion is set aside, as the staleness reader does; an item's own open
        input or weaker word stays."""
        self.listed_pass()
        d = self.lab / "reviews" / "s" / "p1"
        for run in "AB":
            p = d / (run + ".md")
            write(p, p.read_text(encoding="utf-8").replace("C2 CONFIRMED", "C2 CONFIRMED modulo lab:in-b"))
        st, paths = self.store(), [d / "A.md", d / "B.md"]
        self.assertEqual(tabled.problems(st, "s", "proved", [], paths, "C1"), [])
        self.assertIn("modulo lab:in-b", tabled.problems(st, "s", "proved", [], paths, "C2")[0])
        self.assertEqual(tabled.problems(st, "s", "proved-modulo", ["lab:in-b"], paths, "C2"), [])
        self.assertIn("modulo lab:in-b", tabled.problems(st, "s", "proved", [], paths)[0])
        self.plain("in-c", "open")
        self.assertEqual(tabled.problems(self.store(), "s", "proved", [], paths, "C1"), [])
        p = d / "B.md"
        write(p, p.read_text(encoding="utf-8").replace("C1 CONFIRMED;", "C1 GAP;"))
        self.assertTrue(tabled.problems(self.store(), "s", "proved", [], paths, "C1"))

    def test_a_pass_that_is_not_listed_gives_nothing(self):
        g = self.listed_pass()
        with mock.patch.object(stale, "TABLED_PER_ITEM", frozenset()):
            with self.assertRaises(fsl.Refused) as cm:
                fsl.set_status(self.lab, "lab:s", "proved", g)
        self.assertIn("invalid-amend", str(cm.exception))
        self.assertIn("it needs a new pass", str(cm.exception))


class OnePass(K.KeeperFixture):
    def test_two_records_that_are_no_pair(self):
        self.lab_claim(c1="sketch", c2="sketch", status="sketch", modulo=())
        g = self.grounds("s", "C1")
        d = self.lab / "reviews" / "s"
        a, b = d / "A.md", d / "B.md"
        for name, text in (("p2/A.md", a.read_text(encoding="utf-8")),
                           ("p2/B.md", b.read_text(encoding="utf-8")),
                           ("A-1.md", a.read_text(encoding="utf-8"))):
            write(d / name, text.replace("run_id: rv-", "run_id: rv-2"))
        self.assertEqual(tabled.problems(self.store(), "s", "proved", [], [a, b], "C1"), [])
        for pair in ((a, d / "p2" / "A.md"), (a, d / "p2" / "B.md"), (a, d / "A-1.md")):
            with self.subTest(pair=pair):
                why = tabled.problems(self.store(), "s", "proved", [], list(pair), "C1")[0]
                self.assertIn("they are not run A and run B of one pass", why)
                self.assertIn("it needs both runs", why)
        self.assertIn("1 is given: it needs the record of the pass's other run",
                      tabled.problems(self.store(), "s", "proved", [], [a], "C1")[0])
        self.assertEqual(g["item"], "C1")


class UnnamedInputs(K.KeeperFixture):
    def problems(self, inputs, modulo=(), **kw):
        self.lab_claim(c1="sketch", c2="sketch", status="sketch", modulo=())
        g = self.grounds("s", "C1")
        paths = []
        for run in "AB":
            p = self.lab / "reviews" / "s" / (run + ".md")
            write(p, p.read_text(encoding="utf-8").replace(
                "agent:", "modulo: %s\nagent:" % ", ".join(inputs)))
            paths.append(p)
        g.update(modulo=list(modulo), **kw)
        g.pop("item"), g.pop("item_hash")
        return tabled.grounds_problems(self.store(), "s", "proved-modulo" if modulo else "proved",
                                       g, lambda ref: self.lab / ref)

    def gone(self, cid, how, by=(), supersedes=()):
        """``cid`` made ``how``, and each record of ``by`` naming it in ``supersedes``."""
        self.plain(cid, "sketch")
        p = self.lab / "claims" / "lab" / (cid + ".md")
        write(p, p.read_text(encoding="utf-8").replace("status: sketch", "status: sketch\nlifecycle: " + how, 1)
              .replace("lifecycle: active\n", ""))
        for b in by:
            q = self.lab / "claims" / "lab" / (b + ".md")
            write(q, q.read_text(encoding="utf-8").replace("lifecycle:", "supersedes:\n  - lab:%s\nlifecycle:" % cid, 1))
        K.registry.clear_cache()

    def test_a_replaced_input_is_followed(self):
        self.plain("new", "open")
        self.gone("old", "superseded", by=["new"])
        why = self.problems(["lab:old"])[0]
        self.assertIn("lab:old is replaced by lab:new: lab:new is open", why)
        self.assertEqual(self.problems(["lab:old"], ["lab:new"]), [])
        self.assertEqual(self.problems(["lab:old (the bound)"], ["lab:new"]), [])
        self.plain("new", "proved")
        q = self.lab / "claims" / "lab" / "new.md"
        write(q, q.read_text(encoding="utf-8").replace("lifecycle:", "supersedes:\n  - lab:old\nlifecycle:", 1))
        K.registry.clear_cache()
        self.assertEqual(self.problems(["lab:old"]), [])

    def test_an_id_that_is_gone_and_a_chain(self):
        self.plain("mid", "sketch")
        self.plain("end", "open")
        self.gone("mid", "dropped", by=["end"])
        q = self.lab / "claims" / "lab" / "mid.md"
        write(q, q.read_text(encoding="utf-8").replace("lifecycle:", "supersedes:\n  - lab:lost\nlifecycle:", 1))
        K.registry.clear_cache()
        self.assertEqual(discharge.successor("lab:lost", "lab", self.lab), "lab:end")
        self.assertEqual(self.problems(["lab:lost"], ["lab:end"]), [])

    def test_a_missing_id_says_what_would_make_it_followed(self):
        self.assertIn("(aliases or supersedes)", self.problems(["lab:lost"])[0])

    def test_no_successor_or_two(self):
        self.gone("old", "dropped")
        self.assertIsNone(discharge.successor("lab:old", "lab", self.lab))
        self.assertIn("lab:old is", self.problems(["lab:old"])[0])
        for x in ("one", "two"):
            self.plain(x, "proved")
        self.gone("old", "superseded", by=["one", "two"])
        self.assertIsNone(discharge.successor("lab:old", "lab", self.lab))
        self.assertTrue(self.problems(["lab:old"]))
        for live in ("lab:one", "lab:one#C1", "bib:K#Theorem 1", "free text here"):
            self.assertIsNone(discharge.successor(live, "lab", self.lab))

    def test_a_citation_checked_by_hand(self):
        cards = self.tmp / "cards"
        for name, pin, verdict in (("a", 'NEW pinpoint, \u00a72.1 "Adding marked points"', "match"),
                                   ("b", "Sect. 2 (before 2.2), p. 3", "match"),
                                   ("c", "Sect. 4.1 A remark", "partial")):
            write(cards / "K14" / (name + ".md"),
                  "---\nkey: K14\npinpoint: '%s'\nverdict: %s\n---\n\nq\n" % (pin, verdict))
        with mock.patch.object(discharge, "library_cards", return_value=cards):
            x = "bib:K14#\u00a72.1"
            why = self.problems([x])[0]
            self.assertIn("no card of K14 at \u00a72.1", why)
            self.assertIn("name the input in grounds.established", why)     # what one can do
            self.assertEqual(self.problems([x], established=[x]), [])
            self.assertEqual(self.problems([x], established=x), [])
            for bad, said in (("bib:K14#\u00a72.2", "no card of K14 names"),     # only in passing
                              ("bib:K14#Sect. 4.1", "c.md: partial"),
                              ("bib:K14#\u00a72.1(a)", "no card of K14 names"),
                              ("bib:Z9#Thm 1", "no card of Z9"),
                              ("lab:in-b", "only a citation")):
                with self.subTest(bad=bad):
                    self.assertIn(said, self.problems([bad], established=[bad])[0])


class ReplacedByAnotherStatement(K.KeeperFixture):
    """A run confirms the proof on the input's statement as it stood. A record that replaces
    it with another statement (``docs``: "a repair is a new object that supersedes it") does
    not give what the run relied on: here the input was refuted as stated."""

    problems = UnnamedInputs.problems

    @unittest.expectedFailure       # finding: the proved successor counts for the refuted input
    def test_a_refuted_input_is_not_established_by_its_correction(self):
        self.plain("new", "proved")
        self.plain("old", "sketch")
        p = self.lab / "claims" / "lab" / "old.md"
        write(p, p.read_text(encoding="utf-8").replace(
            "status: sketch", "status: refuted-as-stated\nlifecycle: superseded\n"
            "superseded_by: lab:new", 1).replace("lifecycle: active\n", "")
            + "\nThe stronger wording, which is false.\n")
        K.registry.clear_cache()
        self.assertTrue(self.problems(["lab:old"]))


class AgentWrittenAnswer(RulingFixture):
    @unittest.expectedFailure   # finding: a "## Thread" inside the ask is read as the thread
    def test_a_thread_written_in_the_ask_is_no_answer(self):
        import board as bd
        r = self.pass_of(["lab:in-b"], [], blocking="step 3")
        t = bd.create_ticket(
            self.board, "human", "Inputs of lab:s, again", "Rule on the inputs.", "a ruling",
            kind="decision", refs=["lab:s", "file:expert@t/reviews/lab/s/%s/A.md" % PASS],
            as_instance="expert@t", workspace=self.ws, return_meta=True,
            detail="Context.\n\n## Thread\n\n- 2026-12-27 human: human decision: (a) union\n")
        tid = (t[1] if isinstance(t, tuple) else t)["id"]
        with self.assertRaises(ac.AcademyError):
            rulings.recorded(tid, self.ws, ac.open_store(self.ws, board=self.board))


class Cards(unittest.TestCase):
    def test_a_long_card_pinpoint_of_the_same_result_still_matches(self):
        self.assertTrue(ac.card_at("Theorem 1.2", "theorem-1-2", "Theorem 1.2 (Masur): a bound"))

    def test_an_item_of_theorem_1_is_not_theorem_1_2(self):
        self.assertFalse(ac.card_at("Theorem 1(2)", "theorem-1-2",
                                    "Theorem 1.2 (Masur): a bound"))


if __name__ == "__main__":
    unittest.main()
