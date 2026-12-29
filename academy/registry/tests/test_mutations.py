"""The mutation path: set-status and evidence (fsl-claims), line-preserving; new."""
import unittest

from _util import Homes, write, LAB_GOOD

from registry.core import federation
from registry.profiles import fsl, s1kb

OPEN = LAB_GOOD.replace("status: supported", "status: open").replace(
    "  - 2026-09-24 | supported | ran\n", "")

COMP = {"basis": "computation", "commit": "c0", "validation_passed": True,
        "outcome": "supports", "producer_role": "experimenter",
        "verdicts": [{"verdict": "SOUND", "run_id": "A", "grader_role": "experiment-reviewer",
                      "ref": "audits/foo/2026-09-28-A.md"},
                     {"verdict": "SOUND", "run_id": "B", "grader_role": "experiment-reviewer",
                      "ref": "audits/foo/2026-09-28-B.md"}]}


def landed(subject, verdict, run_id, by="landed_by: researcher/land_review"):
    """A review record as the SubagentStop hooks land it (the fields the grounds read)."""
    return ("---\nsubject: %s\nrun: A\nrun_id: %s\nmodel: claude-opus-5-5\nverdict: %s\n%s\n---\nreport\n"
            % (subject, run_id, verdict, by))


class TestSetStatus(Homes):
    def setUp(self):
        super().setUp()
        self.p = write(self.lab / "claims" / "lab" / "foo.md", OPEN, newline="\r\n")
        for run in ("A", "B"):
            write(self.lab / "audits" / "foo" / ("2026-09-28-%s.md" % run),
                  landed("lab:foo", "SOUND", run))

    def test_only_the_intended_lines_change_and_crlf_is_kept(self):
        before = self.p.read_bytes()
        fsl.set_status(self.lab, "lab:foo", "supported", COMP, note="two audits", date="2026-09-28")
        after = self.p.read_bytes()
        self.assertNotIn(b"\n", after.replace(b"\r\n", b""))        # every line still CRLF
        b, a = before.decode().split("\r\n"), after.decode().split("\r\n")
        removed = [x for x in b if x not in a]
        added = [x for x in a if x not in b]
        self.assertEqual(removed, ["status: open"])
        # the review records the change rests on are written as evidence rows
        self.assertEqual(added, ["status: supported",
                                 "  - audit | audits/foo/2026-09-28-A.md | SOUND | run A; "
                                 "grader experiment-reviewer",
                                 "  - audit | audits/foo/2026-09-28-B.md | SOUND | run B; "
                                 "grader experiment-reviewer",
                                 "  - 2026-09-28 | supported | two audits; computation review "
                                 "(SOUND A, SOUND B)"])
        self.assertLess(a.index(added[3]), a.index("  - 2026-09-20 | open | created"))

    def test_verdicts_must_match_their_review_records(self):
        before = self.p.read_bytes()

        def refs(**kw):
            g = {k: v for k, v in COMP.items() if k != "verdicts"}
            g["verdicts"] = [dict(v, **kw) for v in COMP["verdicts"]]
            return g
        write(self.lab / "audits" / "other" / "x.md", landed("lab:other", "SOUND", "A"))
        write(self.lab / "audits" / "bad" / "gap.md", landed("lab:foo", "GAP", "A"))
        write(self.lab / "audits" / "bad" / "prover.md",
              landed("lab:foo", "SOUND", "A", by="agent: expert:rigor-reviewer"))
        cases = (
            (refs(ref="audits/none.md"), "not found"),                       # made-up ref
            ({**COMP, "verdicts": [{k: v for k, v in r.items() if k != "ref"}
                                   for r in COMP["verdicts"]]}, "ref of its review record"),
            (refs(ref="audits/other/x.md"), "is about lab:other"),
            (refs(ref="audits/bad/gap.md"), "says GAP"),
            (refs(ref="audits/bad/prover.md"), "written by rigor-reviewer"),
            (refs(grader_role="prover"), "graded by experiment-reviewer"),  # wrong reviewer
            (dict(COMP, producer_role="experiment-reviewer",
                  verdicts=[dict(r, grader_role="experimenter") for r in COMP["verdicts"]]),
             "graded by experiment-reviewer"),                               # swapped roles
        )
        for g, why in cases:
            with self.subTest(why=why):
                with self.assertRaises(fsl.Refused) as cm:
                    fsl.set_status(self.lab, "lab:foo", "supported", g)
                self.assertIn(why, str(cm.exception))
                self.assertEqual(self.p.read_bytes(), before)

    def test_refusals_leave_the_file_untouched(self):
        before = self.p.read_bytes()
        for status, g in (("supported", None),                       # no grounds
                          ("proved", COMP),                          # computation never proves
                          ("supported", dict(COMP, producer_role="experiment-reviewer"))):
            with self.subTest(status=status):
                with self.assertRaises(fsl.Refused):
                    fsl.set_status(self.lab, "lab:foo", status, g)
                self.assertEqual(self.p.read_bytes(), before)

    def test_refused_when_the_result_fails_the_check(self):
        write(self.p, OPEN.replace("  - experiment | results/x.json | not audited | "
                                   "0 counterexamples below 10\n", "").replace(
                                       "evidence:\n", "evidence: []\n"))
        before = self.p.read_bytes()
        word = {"basis": "human", "quote": "it is supported"}
        with self.assertRaises(fsl.Refused) as cm:
            fsl.set_status(self.lab, "lab:foo", "supported", word, human=True)
        self.assertIn("no evidence", str(cm.exception))
        self.assertEqual(self.p.read_bytes(), before)
        fsl.set_status(self.lab, "lab:foo", "supported", word, human=True,
                       evidence=["audit | results/x.json | SOUND | runs A, B"])
        c = fsl.parse_text(self.p.read_text(encoding="utf-8"))
        self.assertEqual(c.status, "supported")
        self.assertEqual(c.evidence, ["audit | results/x.json | SOUND | runs A, B"])

    def test_a_resettle_on_the_same_review_records_repeats_no_row(self):
        # T-0182: the MCP backend passes the grounds' verdicts as `evidence` rows (its
        # five-cell form); a second change on the same records must not write them again
        given = ["audit | %s | SOUND | %s | grader experiment-reviewer" % (v["ref"],
                                                                            v["run_id"])
                 for v in COMP["verdicts"]]
        fsl.set_status(self.lab, "lab:foo", "supported", COMP, evidence=given,
                       date="2026-09-28")
        fsl.set_status(self.lab, "lab:foo", "supported", COMP, evidence=given + given[:1],
                       date="2026-09-29")
        c = fsl.parse_text(self.p.read_text(encoding="utf-8"), fallback=False)
        for v in COMP["verdicts"]:
            self.assertEqual(sum(v["ref"] in r for r in c.evidence), 1, c.evidence)
        self.assertEqual([h.split(" | ")[:2] for h in c.history[:2]],
                         [["2026-09-29", "supported"], ["2026-09-28", "supported"]])
        # a row the record does not hold yet is still appended
        fsl.set_status(self.lab, "lab:foo", "supported", COMP,
                       evidence=["audit | results/x.json | SOUND | runs A, B"])
        c = fsl.parse_text(self.p.read_text(encoding="utf-8"), fallback=False)
        self.assertIn("audit | results/x.json | SOUND | runs A, B", c.evidence)

    def test_human_quote(self):
        fsl.set_status(self.lab, "lab:foo", "dropped",
                       {"basis": "human", "quote": "stop: out of scope"}, human=True)
        c = fsl.parse_text(self.p.read_text(encoding="utf-8"), fallback=False)
        self.assertEqual(c.status, "dropped")
        self.assertIn('Ada\'s word "stop: out of scope"', c.history[0])

    def test_human_quote_from_an_agent_names_its_ticket(self):
        before = self.p.read_bytes()
        with self.assertRaises(fsl.Refused) as cm:
            fsl.set_status(self.lab, "lab:foo", "dropped", {"basis": "human", "quote": "stop"})
        self.assertIn("ticket or packet", str(cm.exception))
        self.assertEqual(self.p.read_bytes(), before)
        fsl.set_status(self.lab, "lab:foo", "dropped",
                       {"basis": "human", "quote": "stop", "where": "T-0007"})
        self.assertIn("(T-0007)", fsl.parse_text(self.p.read_text(encoding="utf-8")).history[0])

    def test_cli_human_writes_the_hand_row(self):
        """#132: `set-status --human Q --where-said W` writes the hand evidence row itself,
        as claims_set_status does, so `supported` on the human's word is not refused."""
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc = fsl.main(["--repo", str(self.lab), "set-status", "lab:foo", "supported",
                           "--human", "foo as stated", "--where-said", "T-0007"])
        self.assertEqual(rc, 0)
        c = fsl.parse_text(self.p.read_text(encoding="utf-8"), fallback=False)
        self.assertEqual(c.status, "supported")
        hand = [r for r in c.evidence if r.startswith("hand | T-0007 | Ada's word |")]
        self.assertEqual(len(hand), 1, c.evidence)     # v1 folds the empty run cell, v2 keeps it
        self.assertTrue(hand[0].endswith('"foo as stated"'), hand)

    def test_attach_evidence(self):
        fsl.attach_evidence(self.lab, "lab:foo", "audit | results/x.json | SOUND | run A")
        c = fsl.parse_text(self.p.read_text(encoding="utf-8"), fallback=False)
        self.assertEqual(c.evidence[-1], "audit | results/x.json | SOUND | run A")
        with self.assertRaises(fsl.Refused):
            fsl.attach_evidence(self.lab, "lab:foo", "audit | results/x.json | SOUND | run A")
        with self.assertRaises(fsl.Refused):
            fsl.attach_evidence(self.lab, "lab:foo", "rumour | x | - | y")

    def test_new_writes_the_dialect(self):
        p = fsl.new_claim(self.lab, "lab:bar", "a: title, with [brackets]")
        text = p.read_text(encoding="utf-8")
        self.assertIn("evidence: []", text)
        self.assertIn('title: "a: title, with [brackets]"', text)
        c = fsl.parse_text(text, fallback=False)
        self.assertEqual(c.title, "a: title, with [brackets]")
        cs, _ = fsl.load(fsl.registry_root(self.lab))
        errs, _ = fsl.check(cs, repo=self.lab)
        self.assertEqual([e for e in errs if "bar" in e], [])


class TestRewordSetStatus(Homes):
    """T-0347: set-status accepts proved on reword grounds (the base pass's two CONFIRMED
    verdicts on the old hash, one reword CONFIRMED on the claim's current hash)."""

    def setUp(self):
        super().setUp()
        self.p = write(self.lab / "claims" / "lab" / "foo.md", OPEN)
        self.new = fsl.statement_hash(self.lab, "lab:foo")
        rec = ("---\nsubject: lab:foo\nrun: {run}\nrun_id: rv-{run}\nmodel: claude-opus-5-5\n"
               "verdict: CONFIRMED\n"
               "statement_hash: {h}\n{extra}agent: expert:rigor-reviewer\n---\nreport\n")
        for run in ("A", "B"):
            write(self.lab / "reviews" / "p1" / ("%s.md" % run),
                  rec.format(run=run, h="0ld0ld0ld0ld0ld0", extra=""))
        write(self.lab / "reviews" / "p2" / "R.md", rec.format(
            run="R", h=self.new, extra="mode: reword\nbase_pass: p1\nbase_hash: "
                                       "0ld0ld0ld0ld0ld0\nreword_scope: weaker\n"))
        row = {"verdict": "CONFIRMED", "grader_role": "expert"}
        self.g = {"basis": "proof", "mode": "reword", "base_pass": "p1",
                  "base_hash": "0ld0ld0ld0ld0ld0", "statement_hash": self.new,
                  "producer_role": "author", "verdicts": [
                      dict(row, run_id="rv-R", statement_hash=self.new, mode="reword",
                           base_hash="0ld0ld0ld0ld0ld0", reword_scope="weaker",
                           ref="reviews/p2/R.md"),
                      dict(row, run_id="rv-A", statement_hash="0ld0ld0ld0ld0ld0",
                           ref="reviews/p1/A.md"),
                      dict(row, run_id="rv-B", statement_hash="0ld0ld0ld0ld0ld0",
                           ref="reviews/p1/B.md")]}

    def test_proved_on_reword_grounds(self):
        fsl.set_status(self.lab, "lab:foo", "proved", self.g, date="2026-10-12")
        c = fsl.parse_text(self.p.read_text(encoding="utf-8"), fallback=False)
        self.assertEqual(c.status, "proved")
        refs = " ".join(c.evidence)
        for r in ("reviews/p2/R.md", "reviews/p1/A.md", "reviews/p1/B.md"):
            self.assertIn(r, refs)

    def test_a_stale_reword_or_a_bad_record_is_refused(self):
        before = self.p.read_bytes()
        stale = dict(self.g, statement_hash="ffffffffffffffff", verdicts=[
            dict(self.g["verdicts"][0], statement_hash="ffffffffffffffff")]
            + self.g["verdicts"][1:])
        with self.assertRaises(fsl.Refused) as cm:
            fsl.set_status(self.lab, "lab:foo", "proved", stale)
        self.assertIn("current", str(cm.exception))
        write(self.lab / "reviews" / "p2" / "R.md",
              (self.lab / "reviews" / "p2" / "R.md").read_text(encoding="utf-8")
              .replace("reword_scope: weaker", "reword_scope: exceeds"))
        with self.assertRaises(fsl.Refused) as cm:
            fsl.set_status(self.lab, "lab:foo", "proved", self.g)
        self.assertIn("reword_scope", str(cm.exception))
        self.assertEqual(self.p.read_bytes(), before)


class TestRewordSetStatusRenamed(Homes):
    """T-0476: set-status on a renamed record (``supersedes: lab:old``) accepts reword
    grounds whose base pass is filed under the old id (``base_subject``), and only then."""

    OLDH = "0ld0ld0ld0ld0ld0"
    OLD_REC = ("---\nid: lab:old\ntitle: the old label\nstatus: superseded\n"
               "superseded_by: lab:foo\nwhere: experiments/x.py\nevidence:\n"
               "  - experiment | results/x.json | not audited | ran\nhistory:\n"
               "  - 2026-10-17 | superseded | renamed to lab:foo\n---\nBody.\n")

    def setUp(self):
        super().setUp()
        self.p = write(self.lab / "claims" / "lab" / "foo.md",
                       OPEN.replace("title: a claim\n", "title: a claim\nsupersedes: lab:old\n"))
        write(self.lab / "claims" / "lab" / "old.md", self.OLD_REC)
        self.new = fsl.statement_hash(self.lab, "lab:foo")
        rec = ("---\nsubject: {s}\nrun: {run}\nrun_id: rv-{run}\nmodel: claude-opus-5-5\nverdict: CONFIRMED\n"
               "statement_hash: {h}\n{extra}agent: expert:rigor-reviewer\n---\nreport\n")
        for run in ("A", "B"):
            write(self.lab / "reviews" / "old" / "p1" / ("%s.md" % run),
                  rec.format(s="lab:old", run=run, h=self.OLDH, extra=""))
        write(self.lab / "reviews" / "foo" / "p2" / "R.md", rec.format(
            s="lab:foo", run="R", h=self.new,
            extra="mode: reword\nbase_pass: p1\nbase_hash: %s\nbase_subject: lab:old\n"
                  "reword_scope: equivalent\n" % self.OLDH))
        row = {"verdict": "CONFIRMED", "grader_role": "expert", "base_subject": "lab:old"}
        self.g = {"basis": "proof", "mode": "reword", "base_pass": "p1",
                  "base_hash": self.OLDH, "base_subject": "lab:old",
                  "statement_hash": self.new, "producer_role": "author", "verdicts": [
                      dict(row, run_id="rv-R", statement_hash=self.new, mode="reword",
                           base_hash=self.OLDH, reword_scope="equivalent",
                           ref="reviews/foo/p2/R.md"),
                      dict(row, run_id="rv-A", statement_hash=self.OLDH,
                           ref="reviews/old/p1/A.md"),
                      dict(row, run_id="rv-B", statement_hash=self.OLDH,
                           ref="reviews/old/p1/B.md")]}

    def test_proved_on_a_base_pass_of_the_superseded_id(self):
        fsl.set_status(self.lab, "lab:foo", "proved", self.g, date="2026-10-17")
        c = fsl.parse_text(self.p.read_text(encoding="utf-8"), fallback=False)
        self.assertEqual(c.status, "proved")
        refs = " ".join(c.evidence)
        for r in ("reviews/foo/p2/R.md", "reviews/old/p1/A.md", "reviews/old/p1/B.md"):
            self.assertIn(r, refs)

    def test_refused_when_the_claim_does_not_supersede_the_base_subject(self):
        write(self.p, OPEN)                    # no supersedes line
        before = self.p.read_bytes()
        with self.assertRaises(fsl.Refused) as cm:
            fsl.set_status(self.lab, "lab:foo", "proved", self.g)
        self.assertIn("supersedes", str(cm.exception))
        self.assertEqual(self.p.read_bytes(), before)

    def test_refused_without_base_subject(self):
        g = dict(self.g, verdicts=[{k: v for k, v in r.items() if k != "base_subject"}
                                   for r in self.g["verdicts"]])
        del g["base_subject"]
        before = self.p.read_bytes()
        with self.assertRaises(fsl.Refused) as cm:
            fsl.set_status(self.lab, "lab:foo", "proved", g)
        self.assertIn("is about lab:old", str(cm.exception))
        self.assertEqual(self.p.read_bytes(), before)


class TestRewordSetStatusRenamedV2(TestRewordSetStatusRenamed):
    """T-0476 on schema-v2 records: ``supersedes`` is a list on the replacing record."""

    NEW_V2 = ("---\nid: lab:foo\nkind: claim\ntitle: a claim\nstatus: open\n"
              "lifecycle: active\ndomain: translation-surfaces\nwhere: experiments/x.py\n"
              "supersedes:\n  - lab:old\nevidence: []\nhistory:\n"
              "  - 2026-10-17 | open | renamed from lab:old\n---\nBody.\n")
    OLD_V2 = ("---\nid: lab:old\nkind: claim\ntitle: the old label\nstatus: open\n"
              "lifecycle: superseded\ndomain: translation-surfaces\n"
              "where: experiments/x.py\nevidence: []\nhistory:\n"
              "  - 2026-10-17 | superseded | renamed to lab:foo\n---\nBody.\n")

    def setUp(self):
        super().setUp()
        write(self.p, self.NEW_V2)
        write(self.lab / "claims" / "lab" / "old.md", self.OLD_V2)
        # the statement hash of the v2 record replaces the v1 one in R and the grounds
        new = fsl.statement_hash(self.lab, "lab:foo")
        r = self.lab / "reviews" / "foo" / "p2" / "R.md"
        write(r, r.read_text(encoding="utf-8").replace(self.new, new))
        self.g["statement_hash"] = new
        self.g["verdicts"][0]["statement_hash"] = new
        self.new = new

    def test_refused_when_the_claim_does_not_supersede_the_base_subject(self):
        write(self.p, self.NEW_V2.replace("supersedes:\n  - lab:old\n", ""))
        write(self.lab / "claims" / "lab" / "old.md",
              self.OLD_V2.replace("lifecycle: superseded", "lifecycle: active"))
        before = self.p.read_bytes()
        with self.assertRaises(fsl.Refused) as cm:
            fsl.set_status(self.lab, "lab:foo", "proved", self.g)
        self.assertIn("supersedes", str(cm.exception))
        self.assertEqual(self.p.read_bytes(), before)

    def test_the_v2_record_lists_its_supersedes(self):
        c = fsl.parse_text(self.p.read_text(encoding="utf-8"), fallback=False)
        self.assertEqual(c.fields.get("supersedes"), ["lab:old"])


class TestModuloWrite(unittest.TestCase):
    """proved-modulo writes the grounds' inputs as the record's `modulo`; proved drops it."""

    def doc(self, text):
        import tempfile, pathlib
        from registry.core.edit import Doc
        d = pathlib.Path(tempfile.mkdtemp()) / "x.md"
        d.write_bytes(text.encode())
        return Doc(d)

    def test_set_list_replaces_and_remove_drops(self):
        doc = self.doc("---\nid: a\nstatus: sketch\ndepends_on: [b]\nevidence:\n  - x\n---\nbody\n")
        after = ("id", "kind", "form", "title", "status", "statement")
        doc.set_list("modulo", ["paper:lem:p", "paper:lem:q"], after=after)
        self.assertEqual(doc.list_items("modulo"), ["paper:lem:p", "paper:lem:q"])
        self.assertLess(doc.find("status"), doc.find("modulo"))
        self.assertLess(doc.find("modulo"), doc.find("depends_on"))
        doc.set_list("modulo", ["paper:lem:r"], after=after)
        self.assertEqual(doc.list_items("modulo"), ["paper:lem:r"])
        doc.remove("modulo")
        self.assertIsNone(doc.find("modulo"))
        self.assertEqual(doc.list_items("depends_on"), ["b"])
        self.assertEqual(doc.list_items("evidence"), ["x"])


class TestS1(Homes):
    def test_sql_is_in_memory_and_writes_nothing(self):
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = s1kb.main(["sql", "SELECT id FROM entities ORDER BY id", "--root", str(self.s1)])
        self.assertEqual(rc, 0)
        self.assertIn("CEX-1", out.getvalue())
        self.assertFalse((self.s1 / "kb").exists())
        self.assertFalse((self.s1 / "STATUS.md").exists())

    def test_check_files_reports_only_those(self):
        write(self.s1 / "claims" / "CEX-1.md", "---\nid: CEX-1\nstatus: Proven\n---\n")
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = s1kb.main(["check", str(self.s1 / "assumptions" / "GA-2T′.md"),
                            "--root", str(self.s1)])
        self.assertEqual(rc, 0, out.getvalue())
        with contextlib.redirect_stdout(out):
            rc = s1kb.main(["check", str(self.s1 / "claims" / "CEX-1.md"), "--root", str(self.s1)])
        self.assertEqual(rc, 1)
        self.assertIn("status 'Proven'", out.getvalue())

    def test_attach_verdict(self):
        eid, vrel = s1kb.attach_verdict(self.s1, "N8", "computation/verdicts/2026-09-24_G8.md")
        self.assertEqual((eid, vrel), ("CEX-1", "computation/verdicts/2026-09-24_G8.md"))
        text = (self.s1 / "claims" / "CEX-1.md").read_text(encoding="utf-8")
        self.assertIn("cleared_by: [computation/verdicts/2026-09-24_G8.md]", text)
        federation.CACHE.clear()
        with self.assertRaises(ValueError):
            s1kb.attach_verdict(self.s1, "CEX-1", "notes/x.md")


    def test_a_missing_review_ref_names_the_path_and_the_worktree(self):
        # ledger 2026-10-26: reviews landed in a library worktree, refs resolved to main
        import tempfile
        from pathlib import Path
        from unittest import mock
        lib = Path(tempfile.mkdtemp(prefix="acad-lib-"))
        rel = "reviews/flat/SYS-1/2026-10-26-T-0654/A.md"
        write(lib / ".claude" / "worktrees" / "wt1" / rel, "x\n")
        ref = "file:expert@x/" + rel
        with mock.patch.object(s1kb._workspace, "instance_home", return_value=lib):
            msg = s1kb.review_ref_miss(self.s1, ref)
            self.assertIn("does not exist (tried", msg)
            self.assertIn("wt1/" + rel, msg)
            with self.assertRaises(ValueError) as cm:
                s1kb.attach_verdict(self.s1, "CEX-1", ref)
            self.assertIn("library worktree", str(cm.exception))
        self.assertIn("nor an Expert review ref", s1kb.review_ref_miss(self.s1, "notes/x.md"))

if __name__ == "__main__":
    unittest.main()
