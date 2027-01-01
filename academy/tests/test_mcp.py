"""Tests for the academy MCP server (academy/mcp).

The server is spawned as a subprocess and spoken to in newline-delimited
JSON-RPC 2.0, against a temporary workspace (board, homes, library, queue,
domain pack) so nothing outside the temp dir is written. The grounds checker is
also tested directly as a pure function.

Run from the repo root:  py -m unittest discover academy/tests
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
SERVER = os.path.join(PLUGIN, "mcp", "server.py")
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "mcp"))

sys.path.insert(0, HERE)
import _env  # noqa: E402
import academy_common as ac  # noqa: E402
from tools.claims import check_grounds  # noqa: E402
from tools import claims as claims_tool  # noqa: E402
from tools import library as lib  # noqa: E402
from tools import ToolError  # noqa: E402

EXTRACTION = (
    "LEMMA 6. Let M be a translation surface. The boundary of a maxi-\n"
    "     mal cylinder consists of finitely many saddle connec-\n"
    "tions, and every non-Veech surface is\n"
    "treated separately.\n"
    "\f"
    "Page two says something about the ﬁnite blocking property\n"
    "of non-\n"
    "Veech surfaces.\n"
)
INDEX = (
    "# Index\n\nSome prose.\n\n"
    "| key | authors, short title | version |\n"
    "|---|---|---|\n"
    "| K1 | Someone, \"A paper on cylinders\" | arXiv v2 |\n"
    "| K2 | Other, \"Uncached\" | published |\n"
)


class Server(object):
    """A running server subprocess with a tiny JSON-RPC client."""

    def __init__(self, cwd, env):
        self.caller_dir = env.get("ACADEMY_CALLER_DIR")
        self.p = subprocess.Popen([sys.executable, SERVER], cwd=cwd, env=env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE)
        self.n = 0

    def request(self, method, params=None, notify=False):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notify:
            self.n += 1
            msg["id"] = self.n
        self.p.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
        self.p.stdin.flush()
        if notify:
            return None
        line = self.p.stdout.readline()
        if not line:
            raise RuntimeError("server died: %s" % self.p.stderr.read().decode())
        resp = json.loads(line.decode("utf-8"))
        assert resp["id"] == self.n, resp
        return resp

    def call(self, _tool, caller=None, _hook=True, **args):
        """Call a tool as the hook would have it: record ``caller`` ('human' if None)
        in the handshake directory first, unless ``_hook`` is False."""
        if _hook:
            ac.record_caller(_tool, args, caller or "human", folder=self.caller_dir)
        resp = self.request("tools/call", {"name": _tool, "arguments": args})
        res = resp["result"]
        text = res["content"][0]["text"]
        try:
            data = json.loads(text)
        except ValueError:
            data = text
        return res["isError"], data

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=10)
        finally:
            self.p.stdout.close()
            self.p.stderr.close()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


class McpTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="academy-mcp-")
        t = cls.tmp.replace("\\", "/")
        cls.board = t + "/board"
        cls.homes = {"author@t": t + "/paper", "expert@t": t + "/library",
                     "scientist@t": t + "/lab", "researcher@t": t + "/notebook"}
        for h in cls.homes.values():
            os.makedirs(h)
        os.makedirs(cls.board)
        ws = {"instances": {
            "author@t": {"role": "author", "home": cls.homes["author@t"],
                         "domains": ["test-pack"], "ns": "paper"},
            "expert@t": {"role": "expert", "home": cls.homes["expert@t"],
                         "domains": ["test-pack"]},
            "scientist@t": {"role": "scientist", "home": cls.homes["scientist@t"],
                            "domains": ["test-pack"], "ns": "lab"},
            "researcher@t": {"role": "researcher", "home": cls.homes["researcher@t"],
                             "domains": ["test-pack"], "ns": "s1"}},
            "board": cls.board, "human": {"name": "Ada"}}
        cls.ws_path = os.path.join(cls.tmp, "workspace.json")
        write(cls.ws_path, json.dumps(ws, indent=2))
        write(os.path.join(cls.tmp, "domains", "test-pack", "notation.md"), "# Notation\n")
        lib_home = cls.homes["expert@t"]
        write(os.path.join(lib_home, "index.md"), INDEX)
        write(os.path.join(lib_home, "K1.txt"), EXTRACTION)
        write(os.path.join(lib_home, "K1.meta"), "key: K1\n")
        q = os.path.join(cls.homes["scientist@t"], "queue")
        write(os.path.join(q, "config.json"), '{"target": "ssh:somewhere", "maxJobs": 1}')
        write(os.path.join(q, "done", "20260901-000000_exp.json"),
              "﻿" + json.dumps({"id": "20260901-000000_exp", "label": "lab:x",
                                     "status": "ok", "log": "~/fsq/collected/x/log"}))
        os.makedirs(os.path.join(q, "pending"))
        cls.env = dict(os.environ, ACADEMY_WORKSPACE=cls.ws_path, PYTHONUTF8="1",
                       ACADEMY_CALLER_DIR=os.path.join(cls.tmp, "callers"),
                       ACADEMY_TOUCHED_DIR=os.path.join(cls.tmp, "touched"))
        cls.env.pop("ACADEMY_CWD", None)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def server(self, instance=None):
        cwd = self.homes[instance] if instance else self.tmp
        s = Server(cwd, self.env)
        self.addCleanup(s.close)
        s.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                 "clientInfo": {"name": "test", "version": "0"}})
        s.request("notifications/initialized", notify=True)
        return s


class TestProtocol(McpTestBase):
    def test_initialize_and_list(self):
        s = Server(self.tmp, self.env)
        self.addCleanup(s.close)
        init = s.request("initialize", {"protocolVersion": "2025-06-18"})["result"]
        self.assertEqual(init["serverInfo"]["name"], "academy")
        self.assertIn("tools", init["capabilities"])
        s.request("notifications/initialized", notify=True)
        tools = s.request("tools/list")["result"]["tools"]
        names = {t["name"] for t in tools}
        for want in ("claims_show", "claims_list", "claims_query", "claims_deps",
                     "claims_new", "claims_set_status", "claims_propose_status",
                     "library_lookup", "library_search", "library_verify_quote",
                     "library_missing", "queue_status", "queue_log", "queue_add",
                     "env_list", "env_check", "tickets_list",
                     "tickets_get", "tickets_create", "tickets_update", "packets_list",
                     "packets_get", "packets_create", "packets_decide", "domain_get",
                     "config_get", "workspace_get"):
            self.assertIn(want, names)
        for t in tools:
            self.assertEqual(t["inputSchema"]["type"], "object")
            self.assertTrue(t["description"])

    def test_unknown_method_and_tool(self):
        s = self.server()
        self.assertEqual(s.request("no/such")["error"]["code"], -32601)
        err, text = s.call("no_such_tool")
        self.assertTrue(err)

    def test_permissions_gate_write_tools(self):
        s = self.server("author@t")
        err, text = s.call("tickets_create", caller="expert:rigor-reviewer", title="x",
                           kind="question", to="expert@t", ask="a", deliverable="d")
        self.assertTrue(err)
        self.assertIn("denied", text)


class TestTickets(McpTestBase):
    def test_dead_route_block_and_reopen(self):
        author = self.server("author@t")
        expert = self.server("expert@t")
        w, r = "author:math-writer", "expert:review-chair"
        err, t = author.call("tickets_create", caller=w, title="Check Lemma 4.2",
                             kind="verify", to="expert@t", ask="Verify paper:lem:x.",
                             deliverable="A packet.")
        tid = t["id"]
        err, res = expert.call("tickets_update", caller=r, id=tid, status="accepted")
        self.assertFalse(err, res)
        err, msg = expert.call("tickets_update", caller=r, id=tid, status="blocked")
        self.assertTrue(err)                                   # neither kind
        dead = {"blocked_by": "paper:lem:x", "reopen_if": "a new invariant"}
        err, msg = expert.call("tickets_update", caller=r, id=tid, status="blocked",
                               fields=dead)
        self.assertTrue(err)                                   # no thread line of what was tried
        err, res = expert.call("tickets_update", caller=r, id=tid, status="blocked",
                               fields=dead, reason="tried the strip bound; circular")
        self.assertFalse(err, res)
        err, msg = expert.call("tickets_update", caller=r, id=tid, status="accepted")
        self.assertTrue(err)                                   # reopen needs the mechanism
        err, res = expert.call("tickets_update", caller=r, id=tid, status="accepted",
                               reopen="a Prym construction")
        self.assertFalse(err, res)
        err, got = expert.call("tickets_get", caller=r, id=tid)
        self.assertNotIn("blocked_by", got["meta"])
        self.assertEqual(got["problems"], [])
        self.assertIn("reopened: a Prym construction", got["body"])

    def test_create_refuses_a_prove_ticket_with_an_unclear_subject(self):
        """#189: T-2772 asked for a new claim, and its first ref was repaired instead."""
        s, w = self.server("expert@t"), "expert:review-chair"
        args = dict(title="Register and prove: finitely many families", kind="prove",
                    to="researcher@t", ask="Register one s1 claim and prove it.",
                    deliverable="A new s1 claim with a complete attempt")
        err, msg = s.call("tickets_create", caller=w, refs=["s1:GEO-143", "s1:GEO-135"], **args)
        self.assertTrue(err)
        self.assertIn("new:s1", str(msg))
        err, t = s.call("tickets_create", caller=w, refs=["new:s1", "s1:GEO-143"], **args)
        self.assertFalse(err, t)
        err, msg = s.call("tickets_create", caller=w, refs=["new:paper"], **args)
        self.assertTrue(err)                                   # another registry's namespace

    def test_create_campaign_field(self):
        author = self.server("author@t")
        w = "author:math-writer"
        args = dict(title="Prior art", kind="lookup", to="expert@t", ask="Is it known?",
                    deliverable="A note.")
        err, tagged = author.call("tickets_create", caller=w, campaign="paper:thm:x", **args)
        self.assertFalse(err, tagged)
        err, plain = author.call("tickets_create", caller=w, **args)
        self.assertFalse(err, plain)
        err, got = author.call("tickets_get", caller=w, id=tagged["id"])
        self.assertEqual("paper:thm:x", got["meta"]["campaign"])
        self.assertEqual([], got["problems"])
        err, got = author.call("tickets_get", caller=w, id=plain["id"])
        self.assertNotIn("campaign", got["meta"])
        # a campaign is one line: a multi-line value is refused before anything is written
        err, msg = author.call("tickets_create", caller=w, campaign="a\nb", **args)
        self.assertTrue(err)
        self.assertIn("one line", msg)
        # and the inbox core selects exactly the tagged ticket for that campaign
        rows, _t = ac.inbox_core.select(self.board, "expert@t", 3, campaign="paper:thm:x",
                                        route=lambda m: {"how": "skill", "target": "x",
                                                         "why": "y"})
        self.assertEqual([tagged["id"]], [r["id"] for r in rows])
        self.assertEqual("paper:thm:x", rows[0]["campaign"])

    def test_create_cowork_field_end_to_end(self):
        """The cowork tag: tickets_create -> the ticket -> inbox --cowork -> workplan state."""
        author = self.server("author@t")
        w = "author:math-writer"
        args = dict(title="Verify lem:x", kind="verify", to="expert@t", ask="Verify it.",
                    deliverable="A packet.")
        err, tagged = author.call("tickets_create", caller=w, cowork="flat-section", **args)
        self.assertFalse(err, tagged)
        err, plain = author.call("tickets_create", caller=w, **args)
        self.assertFalse(err, plain)
        err, got = author.call("tickets_get", caller=w, id=tagged["id"])
        self.assertEqual("flat-section", got["meta"]["cowork"])
        self.assertEqual([], got["problems"])
        # a slug only, and never both workplans at once
        err, msg = author.call("tickets_create", caller=w, cowork="Flat Section", **args)
        self.assertTrue(err)
        self.assertIn("slug", msg)
        err, msg = author.call("tickets_create", caller=w, cowork="c", campaign="paper:x",
                               **args)
        self.assertTrue(err)
        self.assertIn("one workplan", msg)
        rows, _t = ac.inbox_core.select(self.board, "expert@t", 3, cowork="flat-section",
                                        route=lambda m: {"how": "skill", "target": "x",
                                                         "why": "y"})
        self.assertEqual([tagged["id"]], [r["id"] for r in rows])
        self.assertEqual("flat-section", rows[0]["cowork"])
        import workplan
        st = workplan.state([m for _p, m in ac.as_store(self.board).iter_meta()],
                            "cowork", "flat-section")
        self.assertEqual(("WAITING", [tagged["id"]]), (st["state"], st["out"]))

    def test_a_child_keeps_its_parent_s_workplan_tag(self):
        """#163: a relay's child carries the cowork (or campaign) of the ticket it relays, or no
        run of that workplan ever takes it while the parent waits on it."""
        author, expert = self.server("author@t"), self.server("expert@t")
        w = "author:math-writer"
        args = dict(title="Verify lem:x", kind="verify", to="expert@t", ask="Verify it.",
                    deliverable="A packet.")
        child = dict(title="Check a value", kind="question", to="researcher@t", ask="Check it.",
                     deliverable="An answer.")
        for tag, other in (({"cowork": "sec-2"}, {"campaign": "paper:x"}),
                           ({"campaign": "paper:x"}, {"cowork": "sec-3"}), ({}, {"cowork": "sec-3"})):
            err, up = author.call("tickets_create", caller=w, **tag, **args)
            self.assertFalse(err, up)
            for given, want in (({}, tag), (other, other)):       # its own tag wins, never both
                err, t = expert.call("tickets_create", caller="expert:research-intake",
                                     parent=up["id"], **given, **child)
                self.assertFalse(err, t)
                _p, meta, _b = ac.as_store(self.board).get(t["id"])
                self.assertEqual({k: meta[k] for k in ("cowork", "campaign") if meta.get(k)}, want)

    def test_the_human_tags_a_ticket_that_has_no_tag(self):
        """#163: tickets_update takes the tag as a field, from the human or the sender."""
        author = self.server("author@t")
        err, t = author.call("tickets_create", caller="author:math-writer", title="Verify lem:x",
                             kind="verify", to="expert@t", ask="Verify it.", deliverable="A packet.")
        human = self.server(None)
        for fields in ({"cowork": "sec-2"}, {"cowork": None, "campaign": "paper:x"}):
            err, out = human.call("tickets_update", id=t["id"], fields=fields)
            self.assertFalse(err, out)
            _p, meta, _b = ac.as_store(self.board).get(t["id"])
            self.assertEqual((meta.get("cowork"), meta.get("campaign")),
                             (fields.get("cowork"), fields.get("campaign")))
        err, msg = human.call("tickets_update", id=t["id"], fields={"cowork": "Sec 2", "campaign": None})
        self.assertTrue(err)
        self.assertIn("slug", msg)

    def test_round_trip(self):
        author = self.server("author@t")
        expert = self.server("expert@t")
        w = "author:math-writer"
        r = "expert:review-chair"
        err, t = author.call("tickets_create", caller=w, title="Check Lemma 4.2",
                             kind="verify", to="expert@t", ask="Verify paper:lem:x.",
                             deliverable="A packet with two verdicts.",
                             refs=["paper:lem:x"], note="uses the strip bound twice")
        self.assertFalse(err, t)
        tid = t["id"]
        self.assertRegex(tid, r"^T-\d{4}$")
        self.assertTrue(t["path"].endswith("/expert@t/%s-check-lemma-4-2.md" % tid))
        self.assertEqual(t["from"], "author@t")

        # the sender may not accept its own outgoing ticket
        err, msg = author.call("tickets_update", caller=w, id=tid, status="accepted")
        self.assertTrue(err)
        self.assertIn("receiver", msg)
        # rejecting needs a reason
        err, msg = expert.call("tickets_update", caller=r, id=tid, status="rejected")
        self.assertTrue(err)
        # the receiver may not edit the ask
        err, msg = expert.call("tickets_update", caller=r, id=tid,
                               fields={"ask": "something else"})
        self.assertTrue(err)

        for st in ("accepted", "in-progress"):
            err, res = expert.call("tickets_update", caller=r, id=tid, status=st)
            self.assertFalse(err, res)
        err, msg = expert.call("tickets_update", caller=r, id=tid, status="delivered")
        self.assertTrue(err)                       # no result yet
        err, p = expert.call("packets_create", caller=r, title="Verification of lem:x",
                             kind="verification", ticket=tid, subject=["paper:lem:x"],
                             status_before="sketch", status_proposed="proved",
                             sections={"summary": "Two runs confirmed.",
                                       "produced": "- Verdicts: `file:expert@t/reviews/x`",
                                       "established_vs_assumed":
                                           "- **Established:** paper:lem:x (proposed proved)",
                                       "evidence": "- Runs A and B.",
                                       "decisions_needed":
                                           "### D1. Recolour now?\n\n- (a) Yes.\n- (b) No.\n"
                                           "- Recommendation: (a), both agree.",
                                       "machine_notes": "None."})
        self.assertFalse(err, p)
        self.assertTrue(p["linked_to_ticket"])
        err, res = expert.call("tickets_update", caller=r, id=tid, status="delivered",
                               fields={"result": "CONFIRMED x2; recolour proposed"},
                               result_detail="See the packet.")
        self.assertFalse(err, res)
        # the receiver may not close; the sender does
        err, msg = expert.call("tickets_update", caller=r, id=tid, status="closed")
        self.assertTrue(err)
        err, res = author.call("tickets_update", caller=w, id=tid, status="closed",
                               note="recolour landed")
        self.assertFalse(err, res)

        # the human decides the packet; the answer is echoed into the ticket
        human = self.server()
        err, msg = expert.call("packets_decide", caller=r, id=p["packet"], decision=1,
                               choice="a")
        self.assertTrue(err)
        err, d = human.call("packets_decide", id=p["packet"], decision=1, choice="a",
                            note="go")
        self.assertFalse(err, d)
        self.assertEqual(d["state"], "decided")

        err, got = human.call("tickets_get", id=tid)
        self.assertFalse(err)
        self.assertEqual(got["problems"], [])
        self.assertEqual(got["meta"]["status"], "closed")
        self.assertEqual(got["meta"]["packets"], [p["packet"]])
        thread = [x[2] for x in ac.thread_lines(got["body"])]
        self.assertEqual(thread[0], "opened: uses the strip bound twice")
        self.assertIn("status open -> accepted", thread)
        self.assertIn("status in-progress -> delivered", thread)
        self.assertIn("status delivered -> closed", thread)
        self.assertTrue(thread[-1].startswith("decision on %s D1: (a) Yes." % p["packet"]))
        speakers = {x[1] for x in ac.thread_lines(got["body"])}
        self.assertIn("author@t/math-writer", speakers)
        self.assertIn("expert@t/review-chair", speakers)
        self.assertIn("See the packet.", got["body"])

        err, pk = human.call("packets_get", id=p["packet"])
        self.assertEqual(pk["problems"], [])
        self.assertEqual(pk["answers"]["1"][0], "(a)")

        err, ls = human.call("tickets_list", to="expert@t")
        self.assertIn(tid, [x["id"] for x in ls["tickets"]])
        err, pl = human.call("packets_list", instance="expert@t")
        self.assertEqual(pl["packets"][0]["pending_decisions"], [])

    # -- tickets_update deliver: true (E5) ----------------------------------------
    def _deliver_ticket(self, upto=None):
        author, expert = self.server("author@t"), self.server("expert@t")
        err, t = author.call("tickets_create", caller="author:math-writer", title="Check x",
                             kind="verify", to="expert@t", ask="Verify paper:lem:x.",
                             deliverable="A verdict.")
        self.assertFalse(err, t)
        for st in {None: [], "accepted": ["accepted"],
                   "in-progress": ["accepted", "in-progress"]}[upto]:
            err, res = expert.call("tickets_update", caller="expert:review-chair",
                                   id=t["id"], status=st)
            self.assertFalse(err, res)
        return author, expert, t["id"]

    def _ticket_file(self, tid):
        path, _m, _b = ac.as_store(self.board).get(tid)
        with open(path, encoding="utf-8") as fh:
            return fh.read()

    def test_deliver_from_open_writes_the_chain_once(self):
        _a, expert, tid = self._deliver_ticket()
        err, res = expert.call("tickets_update", caller="expert:review-chair", id=tid,
                               deliver=True, fields={"result": "CONFIRMED"})
        self.assertFalse(err, res)
        self.assertEqual("delivered", res["status"])
        self.assertEqual(["set result: CONFIRMED", "status open -> accepted",
                          "status accepted -> in-progress",
                          "status in-progress -> delivered"], res["thread"])
        text = self._ticket_file(tid)
        for ln in res["thread"]:
            self.assertIn(": " + ln + "\n", text + "\n")
        _p, meta, _b = ac.as_store(self.board).get(tid)
        self.assertEqual(("delivered", "CONFIRMED"), (meta["status"], meta["result"]))

    def test_deliver_from_blocked_once_what_it_waited_on_is_back(self):
        author, expert, tid = self._deliver_ticket("in-progress")
        # a child the Expert asked of the Author, which the parent waits on
        err, c = expert.call("tickets_create", caller="expert:paper-liaison", title="Say which",
                             kind="question", to="author@t", ask="Which reading?",
                             deliverable="The reading.", parent=tid)
        self.assertFalse(err, c)
        err, res = expert.call("tickets_update", caller="expert:review-chair", id=tid,
                               status="blocked", fields={"waiting_on": [c["id"]]})
        self.assertFalse(err, res)
        before = self._ticket_file(tid)
        err, msg = expert.call("tickets_update", caller="expert:review-chair", id=tid,
                               deliver=True, fields={"result": "CONFIRMED"})
        self.assertTrue(err)                                      # the child is not back
        self.assertIn("still waits (waiting_on %s" % c["id"], msg)
        self.assertEqual(before, self._ticket_file(tid))
        err, res = author.call("tickets_update", caller="author:math-writer", id=c["id"],
                               deliver=True, fields={"result": "the first"})
        self.assertFalse(err, res)
        err, res = expert.call("tickets_update", caller="expert:review-chair", id=tid,
                               deliver=True, fields={"result": "CONFIRMED"})
        self.assertFalse(err, res)
        self.assertEqual("delivered", res["status"])
        self.assertEqual(["status blocked -> in-progress", "status in-progress -> delivered"],
                         [ln for ln in res["thread"] if ln.startswith("status ")])

    def test_a_started_ticket_can_be_rejected_with_a_reason(self):
        # the human's decision, 2026-11-14 (before: in-progress -> blocked -> accepted -> rejected)
        author, expert, tid = self._deliver_ticket("in-progress")
        err, msg = expert.call("tickets_update", caller="expert:review-chair", id=tid,
                               status="rejected")
        self.assertTrue(err)
        self.assertIn("reason", msg)
        err, msg = author.call("tickets_update", caller="author:math-writer", id=tid,
                               status="rejected", reason="not ours")
        self.assertTrue(err)                                      # the receiver's move, not the sender's
        err, res = expert.call("tickets_update", caller="expert:review-chair", id=tid,
                               status="rejected", reason="the statement is not in the paper any more")
        self.assertFalse(err, res)
        self.assertEqual("rejected", res["status"])
        self.assertTrue(any("in-progress -> rejected" in ln for ln in res["thread"]), res["thread"])

    def test_a_started_ticket_can_be_released_by_its_receiver(self):
        # #123: inbox-clerk and review-clerk put back a ticket they started (20 refusals
        # since 2026-11-14, "go one step at a time: in-progress -> blocked -> accepted")
        author, expert, tid = self._deliver_ticket("in-progress")
        before = self._ticket_file(tid)
        err, msg = author.call("tickets_update", caller="author:math-writer", id=tid,
                               status="accepted")
        self.assertTrue(err)                                      # the receiver's move
        self.assertIn("in-progress -> accepted is made by the receiver", msg)
        self.assertIn("from in-progress you may move it to: cancelled", msg)
        self.assertEqual(before, self._ticket_file(tid))
        err, res = expert.call("tickets_update", caller="expert:review-chair", id=tid,
                               status="accepted")
        self.assertFalse(err, res)
        self.assertEqual("accepted", res["status"])
        self.assertEqual(["status in-progress -> accepted"],
                         [ln for ln in res["thread"] if ln.startswith("status ")])
        # and it can be taken again as before
        err, res = expert.call("tickets_update", caller="expert:review-chair", id=tid,
                               status="in-progress")
        self.assertFalse(err, res)

    def test_deliver_from_accepted_and_in_progress(self):
        for upto, lines in (("accepted", ["status accepted -> in-progress",
                                          "status in-progress -> delivered"]),
                            ("in-progress", ["status in-progress -> delivered"])):
            _a, expert, tid = self._deliver_ticket(upto)
            err, res = expert.call("tickets_update", caller="expert:review-chair", id=tid,
                                   deliver=True, status="delivered",
                                   fields={"result": "ok"})
            self.assertFalse(err, res)
            self.assertEqual(["set result: ok"] + lines, res["thread"])

    def test_deliver_refusals_change_nothing(self):
        author, expert, tid = self._deliver_ticket()
        r, w = "expert:review-chair", "author:math-writer"
        before = self._ticket_file(tid)
        err, msg = expert.call("tickets_update", caller=r, id=tid, deliver=True)
        self.assertTrue(err)
        self.assertIn("delivered needs result: pass fields.result", msg)
        err, msg = expert.call("tickets_update", caller=r, id=tid, deliver=True,
                               status="closed", fields={"result": "x"})
        self.assertTrue(err)
        self.assertIn("status closed", msg)
        err, msg = author.call("tickets_update", caller=w, id=tid, deliver=True,
                               fields={"result": "x"})
        self.assertTrue(err)
        self.assertIn("receiver", msg)
        self.assertEqual(before, self._ticket_file(tid))
        # a jump that passes through delivered is still refused, naming the route
        err, msg = expert.call("tickets_update", caller=r, id=tid, status="closed",
                               fields={"result": "x"})
        self.assertTrue(err)
        self.assertIn("open -> accepted -> in-progress -> delivered -> closed", msg)
        self.assertEqual(before, self._ticket_file(tid))
        # a blocked ticket is refused, naming its state
        err, res = expert.call("tickets_update", caller=r, id=tid, status="blocked",
                               fields={"waiting_on": ["T-9999"]})
        self.assertFalse(err, res)
        before = self._ticket_file(tid)
        err, msg = expert.call("tickets_update", caller=r, id=tid, deliver=True,
                               fields={"result": "x"})
        self.assertTrue(err)
        self.assertIn("blocked", msg)
        self.assertEqual(before, self._ticket_file(tid))

    def test_deliver_refuses_a_disallowed_hop_atomically(self):
        # the server process cannot be given a different table, so call the tool in-process
        _a, _e, tid = self._deliver_ticket()
        before = self._ticket_file(tid)
        import tools.tickets as tk

        class Ctx(object):
            is_human, instance, speaker = False, "expert@t", "expert@t/review-chair"
            ticket_hint, board = None, self.board
            store = ac.as_store(self.board)

            def instances(self_):
                return {"expert@t": {}, "author@t": {}}

        orig = dict(ac.TRANSITIONS)
        ac.TRANSITIONS[("accepted", "in-progress")] = ("sender",)
        try:
            with self.assertRaises(tk.ToolError) as cm:
                tk.update_ticket(Ctx(), {"id": tid, "deliver": True,
                                         "fields": {"result": "x"}})
        finally:
            ac.TRANSITIONS.clear()
            ac.TRANSITIONS.update(orig)
        self.assertIn("accepted -> in-progress is made by the sender", str(cm.exception))
        self.assertEqual(before, self._ticket_file(tid))

    def test_result_alias_and_one_call_hint(self):
        # ledger 2026-10-21..31: agents jumped open -> delivered and forgot fields.result
        _a, expert, tid = self._deliver_ticket()
        r = "expert:review-chair"
        err, msg = expert.call("tickets_update", caller=r, id=tid, status="delivered")
        self.assertTrue(err)
        self.assertIn("delivered needs result", msg)
        err, res = expert.call("tickets_update", caller=r, id=tid, deliver=True,
                               result="CONFIRMED")
        self.assertFalse(err, res)
        _p, meta, _b = ac.as_store(self.board).get(tid)
        self.assertEqual(("delivered", "CONFIRMED"), (meta["status"], meta["result"]))

    # -- the 2026-11-13 ledger round: the tool does what was plainly meant -------
    def test_a_status_move_walks_through_accepted_and_in_progress(self):
        _a, expert, tid = self._deliver_ticket()
        r = "expert:review-chair"
        err, res = expert.call("tickets_update", caller=r, id=tid, status="in-progress")
        self.assertFalse(err, res)
        self.assertEqual(["status open -> accepted", "status accepted -> in-progress"],
                         res["thread"])
        _a, expert, tid = self._deliver_ticket()
        err, res = expert.call("tickets_update", caller=r, id=tid, status="delivered",
                               result="x")
        self.assertFalse(err, res)
        self.assertEqual("delivered", res["status"])
        self.assertEqual(3, len([t for t in res["thread"] if t.startswith("status ")]))

    def test_a_walk_is_only_for_the_party_of_every_hop_and_never_through_delivered(self):
        author, expert, tid = self._deliver_ticket()
        before = self._ticket_file(tid)
        err, msg = author.call("tickets_update", caller="author:math-writer", id=tid,
                               status="in-progress")
        self.assertTrue(err)
        self.assertIn("is made by the receiver", msg)
        self.assertEqual(before, self._ticket_file(tid))
        _a, expert, tid = self._deliver_ticket("in-progress")
        before = self._ticket_file(tid)
        err, msg = expert.call("tickets_update", caller="expert:review-chair", id=tid,
                               status="closed", result="x")
        self.assertTrue(err)
        self.assertIn("in-progress -> delivered -> closed", msg)
        self.assertIn("from in-progress you may move it to: accepted, blocked, delivered, "
                      "partial, rejected", msg)
        self.assertEqual(before, self._ticket_file(tid))

    def test_a_multi_line_result_keeps_its_first_line_and_fills_the_body(self):
        _a, expert, tid = self._deliver_ticket()
        r = "expert:review-chair"
        err, res = expert.call("tickets_update", caller=r, id=tid, deliver=True,
                               result="CONFIRMED.\n\nThe proof holds as written.")
        self.assertFalse(err, res)
        _p, meta, body = ac.as_store(self.board).get(tid)
        self.assertEqual("CONFIRMED.", meta["result"])
        self.assertIn("The proof holds as written.", body)
        # a result given only as detail: its first line is the field
        _a, expert, tid = self._deliver_ticket()
        err, res = expert.call("tickets_update", caller=r, id=tid, deliver=True,
                               result_detail="REFUTED: the case n = 2 fails.\nDetails.")
        self.assertFalse(err, res)
        self.assertEqual("REFUTED: the case n = 2 fails.",
                         ac.as_store(self.board).get(tid)[1]["result"])

    def test_delivering_a_delivered_ticket_amends_the_result_or_changes_nothing(self):
        _a, expert, tid = self._deliver_ticket()
        r = "expert:review-chair"
        expert.call("tickets_update", caller=r, id=tid, deliver=True, result="first")
        before = self._ticket_file(tid)
        err, res = expert.call("tickets_update", caller=r, id=tid, deliver=True,
                               result="first")
        self.assertFalse(err, res)
        self.assertIs(False, res["changed"])
        self.assertEqual(before, self._ticket_file(tid))
        err, res = expert.call("tickets_update", caller=r, id=tid, deliver=True,
                               result="second")
        self.assertFalse(err, res)
        self.assertEqual(["set result: second"], res["thread"])

    def test_block_aliases_and_the_hint_of_a_bare_blocked(self):
        _a, expert, tid = self._deliver_ticket()
        r = "expert:review-chair"
        err, msg = expert.call("tickets_update", caller=r, id=tid, status="blocked",
                               reason="needs the source")
        self.assertTrue(err)
        self.assertIn("waiting_on: ['T-0123']", msg)
        err, res = expert.call("tickets_update", caller=r, id=tid, status="blocked",
                               waiting_on="human")
        self.assertFalse(err, res)
        self.assertEqual(["human"], ac.as_store(self.board).get(tid)[1]["waiting_on"])

    def test_arguments_put_inside_fields_are_taken_as_arguments(self):
        _a, expert, tid = self._deliver_ticket()
        err, res = expert.call("tickets_update", caller="expert:review-chair", id=tid,
                               deliver=True, fields={"result": "ok",
                                                     "result_detail": "the long story"})
        self.assertFalse(err, res)
        self.assertIn("the long story", ac.as_store(self.board).get(tid)[2])

    def test_a_multi_line_ask_keeps_its_first_line(self):
        author = self.server("author@t")
        err, res = author.call("tickets_create", caller="author:math-writer",
                               title="Prior\nart", kind="lookup", to="expert@t",
                               ask="Is it known?\n\nSee Section 3 of the draft.",
                               deliverable="A note.")
        self.assertFalse(err, res)
        _p, meta, body = ac.as_store(self.board).get(res["id"])
        self.assertEqual(("Prior art", "Is it known?"), (meta["title"], meta["ask"]))
        self.assertIn("See Section 3 of the draft.", body)

    def test_a_ticket_id_given_to_packets_get_says_so(self):
        err, msg = self.server().call("packets_get", id="T-0001")
        self.assertTrue(err)
        self.assertIn("tickets_get", msg)
        err, msg = self.server().call("tickets_get", id="P-0001")
        self.assertTrue(err)
        self.assertIn("packets_get", msg)

    def test_the_human_may_deliver_in_one_call(self):
        _a, _e, tid = self._deliver_ticket()
        err, res = self.server().call("tickets_update", id=tid, deliver=True,
                                      result="answered by the human")
        self.assertFalse(err, res)
        self.assertEqual("delivered", res["status"])

    def test_refusal_names_parties_and_who_moves(self):
        author, expert, tid = self._deliver_ticket()
        err, msg = author.call("tickets_update", caller="author:math-writer", id=tid,
                               status="accepted")
        self.assertTrue(err)
        self.assertIn("is made by the receiver (expert@t)", msg)
        self.assertIn("is sender on %s" % tid, msg)
        self.assertIn("from open you may move it to: cancelled", msg)
        err, msg = author.call("tickets_update", caller="author:math-writer", id=tid,
                               deliver=True, result="x")
        self.assertTrue(err)
        self.assertIn("only the receiver expert@t delivers it", msg)

    def test_budget_max_model_is_optional_and_not_stamped(self):
        # budget.md rule 6: the model comes from the agent file. A new ticket's default budget
        # is runs only; a sender may give runs alone, or add max_model as a note.
        human = self.server()
        err, t = human.call("tickets_create", title="Default budget", kind="question",
                            to="expert@t", ask="q", deliverable="d")
        self.assertFalse(err, t)
        err, g = human.call("tickets_get", id=t["id"])
        self.assertEqual(g["meta"]["budget"], {"runs": 1})
        err, t = human.call("tickets_create", title="Runs only", kind="question",
                            to="expert@t", ask="q", deliverable="d", budget={"runs": 2})
        self.assertFalse(err, t)
        err, g = human.call("tickets_get", id=t["id"])
        self.assertEqual(g["meta"]["budget"], {"runs": 2})
        err, t = human.call("tickets_create", title="Advisory note", kind="question",
                            to="expert@t", ask="q", deliverable="d",
                            budget={"runs": 1, "max_model": "haiku"})
        self.assertFalse(err, t)
        err, g = human.call("tickets_get", id=t["id"])
        self.assertEqual(g["meta"]["budget"], {"runs": 1, "max_model": "haiku"})
        self.assertEqual(g["problems"], [])

    def test_human_reroutes_and_blocking(self):
        human = self.server()
        err, a = human.call("tickets_create", title="First", kind="question",
                            to="researcher@t", ask="q", deliverable="d")
        self.assertFalse(err, a)
        err, b = human.call("tickets_create", title="Second", kind="question",
                            to="expert@t", ask="q", deliverable="d")
        self.assertFalse(err, b)
        # blocked needs waiting_on; the awaited ticket's blocks is mirrored
        err, msg = human.call("tickets_update", id=b["id"], status="blocked")
        self.assertTrue(err)
        err, res = human.call("tickets_update", id=b["id"], status="blocked",
                              fields={"waiting_on": [a["id"]]})
        self.assertFalse(err, res)
        err, ga = human.call("tickets_get", id=a["id"])
        self.assertEqual(ga["meta"]["blocks"], [b["id"]])
        # re-route: the file moves to the new receiver's folder
        err, res = human.call("tickets_update", id=a["id"], fields={"to": "scientist@t"})
        self.assertFalse(err, res)
        self.assertIn("/scientist@t/", res["path"])
        self.assertFalse(os.path.exists(ga["path"]))
        # an agent may not re-route
        lab = self.server("scientist@t")
        err, msg = lab.call("tickets_update", caller="scientist:experimenter", id=a["id"],
                            fields={"to": "expert@t"})
        self.assertTrue(err)


class TestLibrary(McpTestBase):
    def test_verify_quote(self):
        s = self.server("author@t")
        cases = [
            ("The boundary of a maximal cylinder consists of finitely many saddle "
             "connections", True),                                  # broken words
            ("every non-Veech surface is treated separately.", True),
            ("the finite blocking property of non-Veech surfaces", True),  # ligature+hyphen
            ("The boundary of a minimal cylinder consists of finitely many", False),
            ("the boundary of a maximal cylinder", False),               # case-sensitive
        ]
        for quote, want in cases:
            err, res = s.call("library_verify_quote", key="K1", quote=quote)
            self.assertFalse(err, res)
            self.assertEqual(res["match"], want, quote)
        err, res = s.call("library_verify_quote", key="K1",
                          quote="finite blocking property")
        self.assertEqual(res["page"], 2)
        err, msg = s.call("library_verify_quote", key="K2", quote="anything")
        self.assertTrue(err)
        log = os.path.join(self.homes["expert@t"], ".academy", "access.log")
        with open(log, encoding="utf-8") as fh:
            self.assertIn("library_verify_quote", fh.read())
        with open(os.path.join(self.homes["expert@t"], ".academy", ".gitignore")) as fh:
            self.assertIn("*", fh.read())

    def test_verify_quote_against_what_a_human_supplied(self):
        # #108: a source no session could read is handed back by a human: a pasted text (an
        # entry of <key>.human.md, with its digest) or a file (in <key>.human/, recorded in the
        # register with the digest of its bytes and of its extracted text); a quote is checked
        # against each sound record on its own
        home = self.homes["expert@t"]
        t1 = "Lemma 4.1. Every saddle con-\nnection is the boundary of a cylinder."
        t2 = "On page nine the surface is a torus with n² squares."
        write(os.path.join(home, "K4.human", "2026-11-21-t-0003-scan.txt"),
              "Theorem 2. Any two points are finitely blocked.\n")
        write(os.path.join(home, "K4.human", "2026-11-21-t-0003-scan.pdf"), "%PDF")
        write(os.path.join(home, "K4.human", "stray.txt"), "A stray text nobody recorded here.\n")
        d = os.path.join(home, "K4.human")
        write(os.path.join(home, "K3.human.md"),
              "---\nkey: K3\n---\n\n# K3\n\n"
              '<!-- hand-back begin ticket="T-0001" date="2026-11-21" pinpoint="Lemma 4.1" hash="%s" -->\n'
              "%s\n<!-- hand-back end -->\n\n"
              '<!-- hand-back begin ticket="T-0002" date="2026-11-21" pinpoint="p. 9" hash="%s" -->\n'
              "%s\n<!-- hand-back end -->\n\n"
              '<!-- hand-back begin ticket="T-0005" pinpoint="p. 10" hash="%s" -->\n'
              "Tampered: every surface is a torus.\n<!-- hand-back end -->\n"
              % (lib.text_digest(t1), t1, lib.text_digest(t2), t2, lib.text_digest("Every surface is a sphere.")))
        write(os.path.join(home, "K4.human.md"),
              '<!-- hand-back file ticket="T-0003" path="K4.human/2026-11-21-t-0003-scan.pdf" sha256="%s" '
              'text="K4.human/2026-11-21-t-0003-scan.txt" text_sha256="%s" -->\n'
              % (lib.file_digest(os.path.join(d, "2026-11-21-t-0003-scan.pdf")),
                 lib.file_digest(os.path.join(d, "2026-11-21-t-0003-scan.txt"))))
        s = self.server("author@t")
        err, res = s.call("library_verify_quote", key="K3",
                          quote="Every saddle connection is the boundary of a cylinder.")
        self.assertFalse(err, res)
        self.assertTrue(res["match"], res)
        self.assertIn("K3.human.md entry 1", res["source"])
        self.assertIn("T-0001", res["source"])
        err, res = s.call("library_verify_quote", key="K3", quote="Every saddle connection is a torus")
        self.assertFalse(res["match"])
        # one quote is from one hand-back
        err, res = s.call("library_verify_quote", key="K3",
                          quote="the boundary of a cylinder. On page nine the surface")
        self.assertFalse(res["match"])
        # the markers are not the human's text; an entry edited after it was recorded is not used
        err, res = s.call("library_verify_quote", key="K3", quote='hand-back begin ticket="T-0001"')
        self.assertFalse(res["match"])
        err, res = s.call("library_verify_quote", key="K3", quote="every surface is a torus")
        self.assertFalse(res["match"], res)
        # the narrow fold: n² is not n2 in a human's text
        err, res = s.call("library_verify_quote", key="K3", quote="a torus with n2 squares")
        self.assertFalse(res["match"], res)
        err, res = s.call("library_verify_quote", key="K3", quote="a torus with n² squares")
        self.assertTrue(res["match"], res)
        err, res = s.call("library_verify_quote", key="K4", quote="Any two points are finitely blocked.")
        self.assertTrue(res["match"], res)
        self.assertIn("K4.human/2026-11-21-t-0003-scan.txt", res["source"])
        err, res = s.call("library_verify_quote", key="K4", quote="A stray text nobody recorded")
        self.assertFalse(res["match"], res)                         # a file no record names
        err, lk = s.call("library_lookup", key="K4")
        self.assertEqual(lk["human"], ["K4.human.md", "K4.human/2026-11-21-t-0003-scan.pdf",
                                       "K4.human/2026-11-21-t-0003-scan.txt"])
        self.assertNotIn("note", lk)
        recs = lib.handback_records(home, "K3")
        self.assertEqual([r["ok"] for r in recs], [True, True, False])
        self.assertIn("does not match its hash", recs[2]["problem"])
        # a recorded file replaced afterwards is not used
        write(os.path.join(d, "2026-11-21-t-0003-scan.txt"), "Theorem 2. Any two points are finitely blocked, forged.\n")
        err, res = s.call("library_verify_quote", key="K4", quote="Any two points are finitely blocked")
        self.assertTrue(err, res)               # no sound record with a text is left: nothing to verify against

    def test_handbacks_parsed_verbatim(self):
        text = ('<!-- hand-back begin ticket="T-0001" pinpoint="Lemma \\"4.1\\"" -->\n'
                "  two\n\nparagraphs  \n<!-- hand-back end -->\n"
                '<!-- hand-back file ticket="T-0002" path="K.human/a.png" sha256="sha256:00" -->\n')
        got = lib.parse_handbacks(text)
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0]["text"], "  two\n\nparagraphs  ")
        self.assertEqual(got[0]["attrs"], {"ticket": "T-0001", "pinpoint": 'Lemma "4.1"'})
        self.assertEqual((got[1]["kind"], got[1]["attrs"]["path"]), ("file", "K.human/a.png"))

    def test_the_narrow_fold(self):
        self.assertIsNone(lib.find_quote("x₁ in ℝ", "x1 in R", narrow=True))
        self.assertIsNotNone(lib.find_quote("x₁ in ℝ", "x1 in R"))          # extractions: NFKC, as before
        self.assertIsNotNone(lib.find_quote("the ﬁnite “nice” set", 'the finite "nice" set', narrow=True))
        self.assertEqual(lib.text_digest("a\r\n"), "sha256:" + __import__("hashlib").sha256(b"a").hexdigest())

    def test_search_lookup_missing(self):
        s = self.server("author@t")
        err, res = s.call("library_search", query="saddle connections of a cylinder")
        self.assertFalse(err, res)
        self.assertEqual(res["hits"][0]["key"], "K1")
        err, res2 = s.call("library_search", query="cylinders", kind="index")
        self.assertEqual([h["key"] for h in res2["hits"]], ["K1"])
        # incremental: a second search re-indexes nothing
        err, res3 = s.call("library_search", query="saddle")
        self.assertEqual(res3["reindexed_files"], 0)
        err, lk = s.call("library_lookup", key="K1")
        self.assertTrue(lk["files"][".txt"])
        self.assertEqual(lk["index_row"]["version"], "arXiv v2")
        err, miss = s.call("library_missing", bib=False)
        self.assertEqual(miss["indexed_without_txt"], ["K2"])
        self.assertEqual(miss["cached_without_index_row"], [])

    def test_search_hyphenated_raw_query(self):
        # 2026-10-08: bad FTS query 'cone-manifold OR "cone manifold"': no such column
        s = self.server("author@t")
        err, res = s.call("library_search", raw=True,
                          query='saddle-connections OR "maximal cylinder" OR manifold')
        self.assertFalse(err, res)
        self.assertIn('"saddle-connections"', res["fts"])
        err, res = s.call("library_search", query="cone-manifold saddle")
        self.assertFalse(err, res)
        err, res = s.call("library_search", raw=True, query="manifold:x OR saddle*")
        self.assertFalse(err, res)
        self.assertEqual(lib.escape_fts('a-b OR (c AND "d e") NOT f.g'),
                         '"a-b" OR ( c AND "d e" ) NOT "f.g"')

    def test_parse_index(self):
        rows = lib.parse_index(INDEX)
        self.assertEqual([r["key"] for r in rows], ["K1", "K2"])
        self.assertEqual(rows[1]["version"], "published")


class TestOtherTools(McpTestBase):
    def test_domain_get(self):
        s = self.server()
        err, res = s.call("domain_get", name="test-pack")
        self.assertEqual(res["files"], ["notation.md"])
        err, res = s.call("domain_get", name="test-pack", file="notation.md")
        self.assertEqual(res["text"], "# Notation\n")
        err, msg = s.call("domain_get", name="test-pack", file="../../workspace.json")
        self.assertTrue(err)
        err, msg = s.call("domain_get", name="nope")
        self.assertTrue(err)

    def test_queue(self):
        s = self.server("scientist@t")
        err, res = s.call("queue_status")
        self.assertFalse(err, res)
        self.assertEqual(res["counts"], {"done": 1})
        self.assertEqual(res["jobs"][0]["label"], "lab:x")
        err, lg = s.call("queue_log", id="20260901")
        self.assertFalse(err, lg)
        self.assertIn("never uses ssh", lg["note"])

    def test_queue_add_and_envs(self):
        s = self.server("scientist@t")
        lab = self.homes["scientist@t"]
        err, envs = s.call("env_list")
        self.assertFalse(err, envs)
        self.assertEqual(envs["envs"], {})
        self.assertIn("not switched over", envs["problems"][0])
        err, msg = s.call("env_check")
        self.assertTrue(err)
        err, msg = s.call("queue_add", caller="scientist:experimenter",
                          script="experiments/none.py")
        self.assertTrue(err)
        self.assertIn("no script", msg)
        write(os.path.join(lab, "experiments", "e.py"), "print(1)\n")
        err, msg = s.call("queue_add", caller="scientist:experimenter",
                          script="experiments/e.py")
        self.assertTrue(err)
        self.assertIn("not committed", msg)      # the temp lab is not a git repo
        err, msg = s.call("queue_add", caller="scientist:experimenter",
                          script="../outside.py")
        self.assertIn("inside the lab home", msg)
        err, msg = s.call("queue_add", caller="author:math-writer", script="experiments/e.py")
        self.assertTrue(err)
        self.assertIn("refused", msg)
        # with an academy.json: profiles, policy, a static check
        with open(os.path.join(PLUGIN, "templates", "academy-json", "scientist.json"),
                  encoding="utf-8") as fh:
            cfg = json.loads(fh.read().replace("{{instance}}", "scientist@t")
                             .replace("{{domain}}", "test-pack").replace("{{ns}}", "lab"))
        cfg["scientist"]["envs"]["far"] = {"kind": "ssh", "host": "far.example.invalid"}
        path = os.path.join(lab, ".claude", "academy.json")
        write(path, json.dumps(cfg))
        self.addCleanup(os.remove, path)
        err, envs = s.call("env_list")
        self.assertEqual(envs["policy"]["run"], "local")
        err, chk = s.call("env_check")
        self.assertFalse(err, chk)
        self.assertTrue(chk["ok"])
        self.assertEqual(chk["policy_uses"], ["probe", "run", "test"])
        err, chk = s.call("env_check", env="far")
        self.assertTrue(chk["ok"], chk)
        self.assertEqual(chk["checked"], "static")
        from tools import queue as qtools
        self.assertIn("needs host", qtools.check_profile("x", {"kind": "ssh"})[0])
        self.assertIn("kind must be", qtools.check_profile("x", {"kind": "vm"})[0])
        # check_profile delegates to env.py's own static_problems, so env_check can
        # never call a profile ok that `env.py check` would reject: maxJobs above 3
        # and a malformed preflight are both real env.py rules the old looser copy
        # here never enforced.
        self.assertTrue(any("maxJobs" in p for p in
                            qtools.check_profile("x", {"kind": "ssh", "host": "h",
                                                        "maxJobs": 9})))
        self.assertTrue(any("preflight" in p for p in
                            qtools.check_profile("x", {"kind": "ssh", "host": "h",
                                                        "preflight": "nope"})))
        err, msg = s.call("env_check", env="nope")
        self.assertTrue(err)
        # a worker reference resolves against the workspace's compute block
        ws = {"human": {"name": "Ada"}, "compute": {
            "workers": {"remote-a": {"host": "remote-a", "gateway": "gw-a"}},
            "gateways": {"gw-a": {"kind": "vpn", "check": "tcp-reachable",
                                  "probeHost": "remote-a:22"}}}}
        self.assertEqual(qtools.check_profile("x", {"worker": "remote-a"}, workspace=ws), [])
        self.assertIn("compute.workers",
                      qtools.check_profile("x", {"worker": "nowhere"}, workspace=ws)[0])

    def test_queue_add_dry_run(self):
        """queue_add builds the job with the Scientist's env.py; by default (and in the
        migration run) it is a dry run that writes nothing and returns the job file."""
        lab = self.homes["scientist@t"]

        def git(*a):
            subprocess.run(["git", "-C", lab] + list(a), capture_output=True, check=True)
        git("init", "-q")
        self.addCleanup(shutil.rmtree, os.path.join(lab, ".git"), True)
        git("config", "user.email", "t@example.invalid")
        git("config", "user.name", "T")
        write(os.path.join(lab, "experiments", "2026-09-30_e2.py"), "print(2)\n")
        git("add", "experiments/2026-09-30_e2.py")
        git("commit", "-q", "-m", "e2")
        s = self.server("scientist@t")
        pending = os.path.join(lab, "queue", "pending")
        before = sorted(os.listdir(pending))
        err, res = s.call("queue_add", caller="scientist:experimenter",
                          script="experiments/2026-09-30_e2.py", label="lab:x",
                          script_args="--bound 4")
        self.assertFalse(err, res)
        self.assertTrue(res["dry_run"])
        self.assertFalse(res["written"])
        self.assertEqual(res["job"]["args"], ["--bound", "4"])
        self.assertEqual(res["job"]["label"], "lab:x")
        self.assertEqual(res["job"]["script"], "experiments/2026-09-30_e2.py")
        self.assertTrue(res["path"].endswith("queue/pending/%s.json" % res["job"]["id"]))
        self.assertEqual(res["env"], "queue")          # pre-switch: queue/config.json
        self.assertIn("dry-run", res["note"])
        self.assertEqual(sorted(os.listdir(pending)), before)
        # enabled in the home's academy.json: the job file is written
        with open(os.path.join(PLUGIN, "templates", "academy-json", "scientist.json"),
                  encoding="utf-8") as fh:
            cfg = json.loads(fh.read().replace("{{instance}}", "scientist@t")
                             .replace("{{domain}}", "test-pack").replace("{{ns}}", "lab"))
        cfg["scientist"]["queue"]["mcpAdd"] = "on"
        path = os.path.join(lab, ".claude", "academy.json")
        write(path, json.dumps(cfg))
        self.addCleanup(os.remove, path)
        err, res = s.call("queue_add", caller="scientist:experimenter",
                          script="experiments/2026-09-30_e2.py", note="n")
        self.assertFalse(err, res)
        self.assertTrue(res["written"])
        self.assertTrue(os.path.isfile(res["path"]))
        self.addCleanup(os.remove, res["path"])
        self.assertEqual(res["env"], "local")

    def test_workspace_and_config(self):
        s = self.server("author@t")
        err, ws = s.call("workspace_get", caller="author:math-writer")
        self.assertEqual(ws["caller"]["instance"], "author@t")
        err, cfg = s.call("config_get")
        self.assertIsNone(cfg["config"])
        # T-0350: the workspace's tier map and this role's agents resolved through it
        self.assertEqual(cfg["models"]["tiers"]["large"], "opus")
        mw = cfg["models"]["agents"]["author:math-writer"]
        self.assertEqual((mw["tier"], mw["launch"], mw["override"]), ("large", "opus", False))
        self.assertIn("academy:concierge", cfg["models"]["agents"])
        self.assertNotIn("expert:clerk", cfg["models"]["agents"])
        self.assertEqual(ws["models"]["tiers"]["base"], "haiku")

    def test_set_status_refused_without_grounds(self):
        s = self.server("researcher@t")
        err, msg = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="s1:X-1", status="proved")
        self.assertTrue(err)
        self.assertIn("no grounds", msg)
        err, msg = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="lab:x", status="proved",
                          grounds={"basis": "computation", "commit": "abc",
                                   "validation_passed": True, "outcome": "supports",
                                   "verdicts": [{"verdict": "SOUND", "run_id": "a"},
                                                {"verdict": "SOUND", "run_id": "b"}]})
        self.assertTrue(err)
        self.assertIn("computation never establishes", msg)
        err, msg = s.call("claims_set_status", caller="expert:rigor-reviewer",
                          id="lab:x", status="supported")
        self.assertTrue(err)
        # grounds that pass reach the registry engine, which has no lab:x here
        err, msg = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="lab:x", status="supported", grounds=comp())
        self.assertTrue(err)
        self.assertIn("no claim `lab:x`", msg)

    def test_claim_keeper_cannot_prove_without_grounds(self):
        # the review finding: claim-keeper used to reach the server as the human
        s = self.server("researcher@t")
        err, msg = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="lab:x", status="proved")
        self.assertTrue(err)
        self.assertIn("no grounds", msg)


class TestKeeperRouting(unittest.TestCase):
    """claims_propose_status must file the decision to the namespace's OWN researcher.

    The bug: _keeper_instance looked up the owning instance, then used only its
    domains to build a candidate list and returned cands[0]. With two researcher
    instances sharing a domain, a proposal about the second one's namespace was
    filed to the first -- researcher@beta's `flat:` decisions went to
    researcher@alpha, whose notebook does not hold those objects.
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="academy-keeper-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        t = self.tmp.replace("\\", "/")
        self.board = t + "/board"
        os.makedirs(self.board)
        # two researchers sharing one domain, registered first-to-last as in the
        # real workspace: the s1 notebook predates the flat one.
        self.homes = {"researcher@s1": t + "/s1", "researcher@beta": t + "/flat",
                      "author@t": t + "/paper"}
        for h in self.homes.values():
            os.makedirs(h)
        ws = {"instances": {
            "researcher@s1": {"role": "researcher", "home": self.homes["researcher@s1"],
                              "domains": ["test-pack"], "ns": "s1"},
            "researcher@beta": {"role": "researcher", "home": self.homes["researcher@beta"],
                                "domains": ["test-pack"], "ns": "flat"},
            "author@t": {"role": "author", "home": self.homes["author@t"],
                         "domains": ["test-pack"], "ns": "paper"}},
            "board": self.board, "human": {"name": "Ada"}}
        self.ws_path = os.path.join(self.tmp, "workspace.json")
        write(self.ws_path, json.dumps(ws, indent=2))
        self.env = dict(os.environ, ACADEMY_WORKSPACE=self.ws_path, PYTHONUTF8="1",
                        ACADEMY_CALLER_DIR=os.path.join(self.tmp, "callers"))
        self.env.pop("ACADEMY_CWD", None)

    def server(self, instance=None):
        cwd = self.homes[instance] if instance else self.tmp
        s = Server(cwd, self.env)
        self.addCleanup(s.close)
        s.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                 "clientInfo": {"name": "test", "version": "0"}})
        s.request("notifications/initialized", notify=True)
        return s

    def test_proposal_goes_to_the_namespace_owner(self):
        s = self.server()
        err, res = s.call("claims_propose_status", id="flat:some-claim", status="sketch",
                          reason="complete attempt")
        self.assertFalse(err, res)
        self.assertEqual(res["to"], "researcher@beta")

    def test_a_proposal_from_outside_every_home_is_not_from_human(self):
        # the main session outside a home is the human for tickets in general, but a
        # status proposal is the owning notebook's work: such tickets were stamped
        # 'from: human' although researcher@flat filed them
        s = self.server()
        err, res = s.call("claims_propose_status", id="flat:some-claim", status="sketch",
                          reason="complete attempt")
        self.assertFalse(err, res)
        self.assertEqual(res["from"], "researcher@beta")

    def test_the_other_researcher_still_gets_its_own(self):
        s = self.server()
        err, res = s.call("claims_propose_status", id="s1:OBS-22", status="sketch",
                          reason="complete attempt")
        self.assertFalse(err, res)
        self.assertEqual(res["to"], "researcher@s1")

    def test_a_namespace_owned_by_a_non_researcher_still_falls_back(self):
        # paper: belongs to an author; its keeper is a researcher sharing the domain.
        s = self.server()
        err, res = s.call("claims_propose_status", id="paper:lem:x", status="sketch",
                          reason="complete attempt")
        self.assertFalse(err, res)
        self.assertIn(res["to"], ("researcher@s1", "researcher@beta"))


class TestInstanceInference(unittest.TestCase):
    """E4 (2026-10-17): an agent of a role with several instances is resolved without
    ``instance=`` only when exactly one candidate is provable -- from the ticket's
    parties, or from the namespace of the claim id. Otherwise the refusal stays."""

    setUp = TestKeeperRouting.setUp
    server = TestKeeperRouting.server

    def setUp(self):  # noqa: F811
        TestKeeperRouting.setUp(self)
        t = self.tmp.replace("\\", "/")
        self.homes["expert@x"] = t + "/lib"
        os.makedirs(self.homes["expert@x"])
        with open(self.ws_path, encoding="utf-8") as fh:
            ws = json.load(fh)
        ws["instances"]["expert@x"] = {"role": "expert", "home": self.homes["expert@x"],
                                       "domains": ["test-pack"]}
        write(self.ws_path, json.dumps(ws, indent=2))

    def ticket(self, to, **kw):
        args = dict(title="t", kind="question", to=to, ask="a", deliverable="d")
        args.update(kw)
        err, t = self.server().call("tickets_create", **args)
        self.assertFalse(err, t)
        return t["id"]

    # -- (a) a ticket id ---------------------------------------------------
    def test_ticket_with_one_candidate_party_is_inferred(self):
        tid = self.ticket("researcher@beta")
        err, res = self.server().call("tickets_update", caller="researcher:claim-keeper",
                                      id=tid, status="accepted")
        self.assertFalse(err, res)
        err, g = self.server().call("tickets_get", id=tid)
        self.assertIn("researcher@beta/claim-keeper: status open -> accepted", g["body"])

    def test_ticket_with_no_candidate_party_keeps_the_refusal_and_names_the_ticket(self):
        tid = self.ticket("expert@x")
        err, msg = self.server().call("tickets_update", caller="researcher:claim-keeper",
                                      id=tid, status="accepted")
        self.assertTrue(err)
        self.assertIn("could act for researcher@beta or researcher@s1", msg)
        self.assertIn("pass instance=<one of them>", msg)
        self.assertIn(tid, msg)
        self.assertIn("expert@x", msg)

    def test_permission_still_enforced_after_inference(self):
        # inferred as the sender (from: researcher@beta), who may not accept
        err, t = self.server("researcher@beta").call(
            "tickets_create", caller="researcher:prover", title="t", kind="question",
            to="expert@x", ask="a", deliverable="d")
        self.assertFalse(err, t)
        err, msg = self.server().call("tickets_update", caller="researcher:prover",
                                      id=t["id"], status="accepted")
        self.assertTrue(err)
        self.assertIn("refused", msg)

    # -- (b) a claim namespace ---------------------------------------------
    def test_claim_namespace_with_one_candidate_owner_is_inferred(self):
        err, res = self.server().call("claims_propose_status", caller="researcher:prover",
                                      id="flat:some-claim", status="sketch",
                                      reason="complete attempt")
        self.assertFalse(err, res)
        self.assertEqual(res["from"], "researcher@beta")

    def test_claim_namespace_owned_by_no_candidate_keeps_the_refusal(self):
        err, msg = self.server().call("claims_propose_status", caller="researcher:prover",
                                      id="paper:lem:x", status="sketch", reason="r")
        self.assertTrue(err)
        self.assertIn("could act for researcher@beta or researcher@s1", msg)

    def test_claim_namespace_cannot_widen_to_another_role(self):
        # an expert agent about flat: -- researcher@beta is no candidate of the expert role
        err, res = self.server().call("claims_propose_status", caller="expert:review-chair",
                                      id="flat:some-claim", status="sketch", reason="r")
        if err:
            self.assertNotIn("researcher@beta/", str(res))
        else:
            self.assertEqual(res["from"], "expert@x")

    def test_claims_new_in_a_foreign_namespace_still_needs_a_ticket(self):
        err, msg = self.server().call("claims_new", caller="researcher:prover",
                                      id="paper:lem:x", title="x")
        self.assertTrue(err)
        self.assertIn("own instance's namespace", msg)


class TestPacketValidation(McpTestBase):
    def test_every_problem_at_once(self):
        # 2026-10-08: one refusal per retry; now one refusal names them all, with the shape
        s = self.server("expert@t")
        bad = ("### D1. Which?\n- (a) only one\n\n### D3. And?\n- Recommendation: a")
        err, msg = s.call("packets_create", caller="expert:review-chair", title="x\ny",
                          kind="verification",
                          sections={"summary": "s", "decisions_needed": bad})
        self.assertTrue(err)
        for want in ("title must be one line", "D1 needs 2-4 options",
                     "D1 needs a Recommendation line", "numbered D1..Dn",
                     "packets_create needs: title"):
            self.assertIn(want, msg)
        err, msg = s.call("packets_create", caller="expert:review-chair", title="x",
                          kind="verification", sections={"summary": "s"}, body="b")
        self.assertTrue(err)
        self.assertIn("give body or sections, not both", msg)
        self.assertIn("missing section", msg)


    def test_extra_must_be_an_object(self):
        # 2026-10-10: internal error AttributeError: 'str' object has no attribute 'items'
        s = self.server("expert@t")
        err, msg = s.call("packets_create", caller="expert:review-chair", title="x",
                          kind="verification",
                          sections={"summary": "s", "extra": "just a string"})
        self.assertTrue(err)
        self.assertNotIn("internal error", msg)
        self.assertIn("extra", msg)


class TestCallerHandshake(McpTestBase):
    def test_write_without_hook_record_refused(self):
        s = self.server("author@t")
        err, msg = s.call("tickets_create", _hook=False, title="x", kind="question",
                          to="expert@t", ask="a", deliverable="d")
        self.assertTrue(err)
        self.assertIn("could not be identified", msg)

    def test_read_without_hook_record_is_unverified(self):
        s = self.server("author@t")
        err, ws = s.call("workspace_get", _hook=False)
        self.assertFalse(err, ws)
        self.assertEqual(ws["caller"]["agent"], "human")
        self.assertFalse(ws["caller"]["verified"])

    def test_caller_argument_refused(self):
        s = self.server("author@t")
        # Server.call takes caller as the hook's record; send it as a raw argument
        resp = s.request("tools/call", {"name": "workspace_get",
                                        "arguments": {"caller": "human"}})
        self.assertTrue(resp["result"]["isError"])
        self.assertIn("reserved", resp["result"]["content"][0]["text"])

    def test_record_is_consumed_once(self):
        s = self.server("author@t")
        args = dict(title="Once", kind="question", to="expert@t", ask="a", deliverable="d")
        err, t = s.call("tickets_create", caller="author:math-writer", **args)
        self.assertFalse(err, t)
        err, msg = s.call("tickets_create", _hook=False, **args)
        self.assertTrue(err)
        self.assertIn("could not be identified", msg)

    def test_record_names_the_agent(self):
        s = self.server("author@t")
        err, ws = s.call("workspace_get", caller="author:math-writer")
        self.assertEqual(ws["caller"]["agent"], "author:math-writer")
        self.assertTrue(ws["caller"]["verified"])

    def test_ambiguous_records_refuse_writes(self):
        s = self.server("author@t")
        args = dict(title="Twin", kind="question", to="expert@t", ask="a", deliverable="d")
        ac.record_caller("tickets_create", args, "human", folder=s.caller_dir)
        ac.record_caller("tickets_create", args, "author:math-writer", folder=s.caller_dir)
        err, msg = s.call("tickets_create", _hook=False, **args)
        self.assertTrue(err)
        self.assertIn("in flight", msg)
        for n in os.listdir(s.caller_dir):          # leave no records for other tests
            os.remove(os.path.join(s.caller_dir, n))

    def test_role_agent_outside_its_role_home_refused(self):
        # the server's home is not the agent's (2026-10-09, fix 1): an expert agent
        # acts for the only expert instance, never for the author home it runs in
        s = self.server("author@t")
        err, t = s.call("tickets_create", caller="expert:librarian", title="x",
                        kind="question", to="author@t", ask="a", deliverable="d")
        self.assertFalse(err, t)
        self.assertEqual(t["from"], "expert@t")
        err, msg = s.call("tickets_create", caller="expert:librarian", title="x",
                          instance="author@t", kind="question", to="expert@t", ask="a",
                          deliverable="d")
        self.assertTrue(err)
        self.assertIn("belongs to the expert role", msg)
        err, t = s.call("tickets_create", caller="academy:concierge", title="Desk",
                        kind="question", to="expert@t", ask="a", deliverable="d")
        self.assertFalse(err, t)

    def test_claims_new_guards(self):
        s = self.server("author@t")
        err, msg = s.call("claims_new", caller="author:math-writer", id="paper:lem:y",
                          title="t", status="proved")
        self.assertTrue(err)
        err, msg = s.call("claims_new", caller="author:math-writer", id="lab:y",
                          title="t")
        self.assertTrue(err)
        self.assertIn("own instance's namespace", msg)


def proof_rows(*verdicts, h="H1", grader="rigor-reviewer"):
    return [{"verdict": v, "run_id": "r%d" % i, "statement_hash": h, "grader_role": grader,
             "ref": "reviews/r%d.md" % i}
            for i, v in enumerate(verdicts)]


def proof(*verdicts, **kw):
    g = {"basis": "proof", "producer_role": "prover", "verdicts": proof_rows(*verdicts)}
    g.update(kw)
    return g


def rows_of(g, **kw):
    """``g`` with every verdict row updated by ``kw`` (a key set to None is removed)."""
    g = dict(g)
    g["verdicts"] = [{k: v for k, v in dict(r, **kw).items() if v is not None}
                     for r in g["verdicts"]]
    return g


def comp(verdicts=("SOUND", "SOUND"), **kw):
    g = {"basis": "computation", "commit": "c0ffee", "validation_passed": True,
         "outcome": "supports", "producer_role": "experimenter",
         "verdicts": [{"verdict": v, "run_id": "e%d" % i,
                       "grader_role": "researcher:experiment-reviewer",
                       "ref": "audits/ew/2026-09-28-%s.md" % "AB"[i % 2]}
                      for i, v in enumerate(verdicts)]}
    g.update(kw)
    return g


class TestAccessLogPath(unittest.TestCase):
    """The server writes where ``expert.accessLog`` says, and hot.py reads (Group F)."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="acad-log-")

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def _config(self, access_log):
        with open(os.path.join(PLUGIN, "templates", "academy-json", "expert.json"),
                  encoding="utf-8") as fh:
            cfg = json.loads(fh.read().replace("{{instance}}", "expert@t")
                             .replace("{{domain}}", "translation-surfaces"))
        if access_log is None:
            cfg["expert"].pop("accessLog", None)
        else:
            cfg["expert"]["accessLog"] = access_log
        os.makedirs(os.path.join(self.home, ".claude"))
        with open(os.path.join(self.home, ".claude", "academy.json"), "w",
                  encoding="utf-8") as fh:
            json.dump(cfg, fh)

    def test_default_without_config(self):
        self.assertEqual(os.path.normpath(lib.access_log_path(self.home)),
                         os.path.join(self.home, ".academy", "access.log"))

    def test_template_default_is_the_derived_dir(self):
        self._config(".academy/access.log")
        self.assertEqual(os.path.normpath(lib.access_log_path(self.home)),
                         os.path.join(self.home, ".academy", "access.log"))

    def test_configured_path_is_honoured(self):
        self._config("logs/clerk.log")
        self.assertEqual(os.path.normpath(lib.access_log_path(self.home)),
                         os.path.join(self.home, "logs", "clerk.log"))


class TestGrounds(unittest.TestCase):
    def ok(self, *a, **k):
        res, why = check_grounds(*a, **k)
        self.assertTrue(res, why)

    def no(self, *a, **k):
        res, why = check_grounds(*a, **k)
        self.assertFalse(res, why)
        return why

    def test_no_grounds(self):
        self.no("proved", None)
        self.no("supported", {})
        self.ok("proved", None, human=True)          # the human's word

    def test_unknown_status(self):
        self.no("Disproved", {"basis": "proof"})

    def test_proof(self):
        g = proof("CONFIRMED", "CONFIRMED")
        self.ok("proved", g)
        self.ok("proved", g, statement_hash="H1")
        why = self.no("proved", g, statement_hash="H2")    # statement changed since
        self.assertIn("re-verify", " ".join(why))          # and the refusal says what to do
        self.no("proved", proof("CONFIRMED"))
        self.no("proved", proof("CONFIRMED", "PLAUSIBLE"))
        dup = proof("CONFIRMED", "CONFIRMED")
        dup["verdicts"][1]["run_id"] = dup["verdicts"][0]["run_id"]
        self.no("proved", dup)
        mixed = proof("CONFIRMED", "CONFIRMED")
        mixed["verdicts"][1]["statement_hash"] = "H9"
        self.no("proved", mixed)
        nohash = [{"verdict": "CONFIRMED", "run_id": "a", "grader_role": "rigor-reviewer",
                   "ref": "a.md"},
                  {"verdict": "CONFIRMED", "run_id": "b", "grader_role": "rigor-reviewer",
                   "ref": "b.md"}]
        self.no("proved", {"basis": "proof", "producer_role": "prover", "verdicts": nohash})
        self.ok("proved", {"basis": "proof", "producer_role": "prover", "verdicts": nohash,
                           "statement_hash": "H"})
        self.no("proved-modulo", g)                  # needs modulo
        self.ok("proved-modulo", dict(g, modulo=["s1:Q2"]))
        self.no("proved", dict(g, modulo=["s1:Q2"]))
        self.no("supported", g)                      # a proof review never "supports"
        self.ok("refuted", proof("DISPROVED", "disproved"))
        self.no("refuted", g)

    def test_grader_is_never_the_producer(self):
        why = self.no("proved", proof("CONFIRMED", "CONFIRMED", producer_role="rigor-reviewer"))
        self.assertIn("grades their own work", " ".join(why))
        self.no("proved", dict(proof("CONFIRMED", "CONFIRMED"), producer_role=""))
        g = proof("CONFIRMED", "CONFIRMED")
        del g["verdicts"][1]["grader_role"]
        self.no("proved", g)
        # namespaced names are compared bare
        self.no("supported", comp(producer_role="researcher:experiment-reviewer"))

    def test_human_quote(self):
        self.ok("proved", {"basis": "human", "quote": "Lemma 4.2 is fine, I checked it",
                           "where": "chat 2026-09-28"}, human=True)
        self.no("proved", {"basis": "human", "quote": "  "}, human=True)
        self.ok("refuted", {"basis": "human", "quote": "that's false"}, human=True)
        # from an agent, the quote must be pinned to a ticket or packet
        self.no("proved", {"basis": "human", "quote": "fine", "where": "chat"})
        self.ok("proved", {"basis": "human", "quote": "fine", "where": "T-0003 thread"})

    def test_roles_fit_the_basis(self):
        self.no("proved", proof("CONFIRMED", "CONFIRMED", producer_role="claim-keeper",
                                verdicts=proof_rows("CONFIRMED", "CONFIRMED",
                                                    grader="experimenter")))
        why = self.no("supported", rows_of(comp(), grader_role="prover"))
        self.assertIn("graded by experiment-reviewer", " ".join(why))
        why = self.no("supported", rows_of(comp(producer_role="experiment-reviewer"),
                                           grader_role="experimenter"))
        self.assertIn("graded by experiment-reviewer", " ".join(why))
        self.ok("proved", proof("CONFIRMED", "CONFIRMED", producer_role="researcher",
                                verdicts=proof_rows("CONFIRMED", "CONFIRMED",
                                                    grader="expert")))
        g = proof("CONFIRMED", "CONFIRMED")
        del g["verdicts"][0]["ref"]
        self.no("proved", g)

    def test_lifecycle_targets(self):
        self.ok("dropped", {"basis": "human", "quote": "drop it"}, human=True)
        self.ok("dropped", {"basis": "proof", "note": "out of scope"})
        self.no("superseded", {"basis": "proof", "note": "restated"})
        self.ok("superseded", {"basis": "proof", "note": "restated",
                               "superseded_by": "lab:new"})

    def test_computation(self):
        self.ok("supported", comp())
        self.ok("supported", comp(("SOUND MODULO", "sound_modulo")))
        self.ok("refuted", comp(outcome="refutes"))
        why = self.no("proved", comp())
        self.assertIn("computation never establishes", why[0])
        self.no("proved-modulo", comp())
        self.no("supported", comp(("SOUND", "GAP")))
        self.no("supported", comp(("SOUND", "SOUND MODULO")))
        self.no("supported", comp(("SOUND",)))
        self.no("supported", comp(validation_passed=False))
        self.no("supported", comp(commit=""))
        self.no("supported", comp(outcome="refutes"))
        g = comp()
        g["verdicts"][1]["commit"] = "other"
        g["verdicts"][0]["commit"] = "c0ffee"
        self.no("supported", g)

    def test_human_grounds_still_checked(self):
        self.no("proved", comp(), human=True)

    def test_unsettled_needs_reason(self):
        self.no("sketch", {"basis": "proof"})
        self.ok("sketch", {"basis": "proof", "note": "run A found a gap"})
        self.no("open", {"basis": "whim", "note": "x"})


LAB_CLAIM = """---
id: lab:ew
title: EW check
status: open
where: experiments/x.py
evidence: []
history:
  - 2026-09-20 | open | created
---
Body.
"""

S1_CLAIM = """---
id: GEO-1
aliases: [N1]
title: Corners
summary: Corners of P are cycles
kind: prop
status: Not settled
---
## Statement
Corners of $P$ are cycles.

## History
- 2026-09-20: created
"""


class TestNotebookArguments(unittest.TestCase):
    def test_the_ruling_and_the_checked_citations_reach_set_status(self):
        cls = next(c for c in vars(claims_tool).values() if hasattr(c, "_s1_set_status"))
        me = mock.MagicMock()
        me._s1_verdict_refs.return_value = ["audits/GEO-1/p/A.md"]
        me.s1kb.lookup.return_value = ("GEO-1", True)
        me.s1kb._verdict_relpath.return_value = "audits/GEO-1/p/A.md"
        me.s1kb.verdict_file_problems.return_value = []
        me._cli.return_value = {"exit": 0}
        g = {"basis": "proof", "ruling": "T-0009", "established": ["bib:K#1", "bib:K#2"]}
        cls._s1_set_status(me, "s1", tempfile.gettempdir(), "GEO-1", "proved", "proved", g, None)
        argv = me._cli.call_args[0][1]
        i = argv.index("--ruling")
        self.assertEqual(argv[i:], ["--ruling", "T-0009", "--established", "bib:K#1",
                                    "--established", "bib:K#2"])
        cls._s1_set_status(me, "s1", tempfile.gettempdir(), "GEO-1", "sketch", "sketch", g, "why")
        self.assertNotIn("--ruling", me._cli.call_args[0][1])


class TestServerSaysWhereThingsAre(McpTestBase):
    def test_instructions_and_workspace_get_name_the_conventions(self):
        res = self.server().request("initialize", {"protocolVersion": "2025-06-18"})["result"]
        for want in ("instance", "deliver: true", "waiting_on", "<plugin>/scripts", "docs"):
            self.assertIn(want, res["instructions"])
        self.assertLess(len(res["instructions"]), 1500)
        err, ws = self.server().call("workspace_get")
        self.assertFalse(err, ws)
        self.assertTrue(os.path.isfile(os.path.join(ws["academy"]["scripts"]["academy"],
                                                    "cowork.py")))
        self.assertTrue(os.path.isfile(os.path.join(ws["academy"]["docs"], "protocol.md")))


class TestEvidenceRowAndVerdictFile(unittest.TestCase):
    """The 2026-11-13 ledger round: a bar in free text, and a verdict_file naming the pass."""

    def test_a_bar_in_the_note_or_verdict_is_rewritten_not_refused(self):
        from tools.claims import RegistryBackend
        row = RegistryBackend.row_text({"type": "hand", "ref": "T-0001", "verdict": "ok",
                                        "note": "|x| < 1 | checked"})
        self.assertEqual(5, len(row.split(" | ")))
        self.assertIn("\u2223x\u2223 < 1", row)
        with self.assertRaises(ToolError):
            RegistryBackend.row_text({"type": "hand", "ref": "a|b", "verdict": "ok"})

    def test_a_verdict_file_naming_the_pass_means_its_first_verdict(self):
        from tools.claims import RegistryBackend
        refs = ["file:expert@l/reviews/s1/CEX-8/p1/A.md", "file:expert@l/reviews/s1/CEX-8/p1/B.md"]
        f = RegistryBackend._pass_verdict
        self.assertEqual(refs[0], f("file:expert@l/reviews/s1/CEX-8/p1/decision.md", refs))
        self.assertEqual(refs[0], f("file:expert@l/reviews/s1/CEX-8/p1/", refs))
        self.assertIsNone(f("file:expert@l/reviews/s1/CEX-8/p2/decision.md", refs))
        self.assertIsNone(f("file:expert@l/reviews/s1/CEX-8/p1/C.md", refs))


class TestRegistryBackend(McpTestBase):
    """claims_* on the registry engine, against the temp homes (lab, notebook as s1)."""

    def setUp(self):
        lab, s1 = self.homes["scientist@t"], self.homes["researcher@t"]
        write(os.path.join(lab, "claims", "lab", "ew.md"), LAB_CLAIM)
        write(os.path.join(lab, "results", "ew.json"), "{}")
        write(os.path.join(lab, "experiments", "x.py"), '"""h\n\nClaims: lab:ew\n"""\n')
        write(os.path.join(lab, "audits", "ew-A.md"), "A\n")
        for i, r in enumerate("AB"):
            write(os.path.join(lab, "audits", "ew", "2026-09-28-%s.md" % r),
                  "---\nsubject: lab:ew\nrun: %s\nrun_id: e%d\nverdict: SOUND\n"
                  "landed_by: researcher/land_review\n---\nreport\n" % (r, i))
        write(os.path.join(s1, "tools", "kb.py"), "# layout marker\n")
        write(os.path.join(s1, "claims", "GEO-1.md"), S1_CLAIM)
        write(os.path.join(s1, "computation", "verdicts", "2026-09-28_GEO-1.md"),
              "---\nid: 2026-09-28_GEO-1\nsubjects: [GEO-1]\nclears: [GEO-1]\n---\n"
              "Run A: VERDICT — label: Proved; confidence: CONFIRMED\n"
              "Run B: VERDICT — label: Proved; confidence: CONFIRMED\n")
        # the review finding: a file about nothing, whose body says GAP
        write(os.path.join(s1, "computation", "verdicts", "2026-09-28_empty.md"),
              "---\nid: 2026-09-28_empty\nsubjects: []\n---\nRun A: GAP\nRun B: GAP\n")

    def tearDown(self):
        for h in (self.homes["scientist@t"], self.homes["researcher@t"]):
            for d in ("claims", "results", "experiments", "audits", "tools", "computation",
                      "kb", "site", "STATUS.md", "INDEX.md", "OPEN.md", "notes"):
                p = os.path.join(h, d)
                if os.path.isdir(p):
                    shutil.rmtree(p)
                elif os.path.isfile(p):
                    os.remove(p)

    def lab_text(self):
        with open(os.path.join(self.homes["scientist@t"], "claims", "lab", "ew.md"),
                  encoding="utf-8") as fh:
            return fh.read()

    def test_reads(self):
        s = self.server("scientist@t")
        err, res = s.call("claims_show", id="lab:ew")
        self.assertFalse(err, res)
        self.assertIn("id: lab:ew", res["stdout"])
        self.assertIn("experiment experiments/x.py", res["stdout"])
        err, res = s.call("claims_list", ns="lab")
        self.assertIn("lab:ew", res["stdout"])
        err, res = s.call("claims_query", ns="lab", sql="select status from claims")
        self.assertIn("open", res["stdout"])
        err, res = s.call("claims_check", ns="lab")
        self.assertEqual(res["exit"], 0, res)
        err, res = s.call("claims_show", id="s1:N1")          # an alias, through s1-kb
        self.assertFalse(err, res)
        self.assertIn("(resolved from alias 'N1')", res["stdout"])
        err, res = s.call("claims_query", ns="s1", sql="select id from entities")
        self.assertIn("GEO-1", res["stdout"])
        err, res = s.call("claims_list", ns="nope")
        self.assertTrue(err)

    def test_set_status_with_grounds_edits_the_record(self):
        s = self.server("researcher@t")
        g = comp()
        err, res = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="lab:ew", status="supported", grounds=g, note="two audits")
        self.assertFalse(err, res)
        text = self.lab_text()
        self.assertIn("status: supported", text)
        self.assertIn("| supported | two audits; computation review (SOUND e0, SOUND e1)",
                      text)
        self.assertIn("audit | audits/ew/2026-09-28-A.md | SOUND | run e0; grader "
                      "researcher:experiment-reviewer", text)
        self.assertIn("audit | audits/ew/2026-09-28-B.md | SOUND | run e1", text)
        self.assertEqual(res["check"]["exit"], 0, res)
        # computation never proves, whatever the file says
        err, msg = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="lab:ew", status="proved", grounds=comp())
        self.assertTrue(err)
        self.assertIn("computation never establishes", msg)
        self.assertIn("status: supported", self.lab_text())

    def test_set_one_item_of_a_structured_record(self):
        """#127: claims_set_status with item sets that item; the record's status is
        derived; claims_show gives the items with their hashes."""
        lab = self.homes["scientist@t"]
        write(os.path.join(lab, "notes", "st.md"), "n\n")
        path = os.path.join(lab, "claims", "lab", "st.md")
        write(path, "---\nid: lab:st\nkind: claim\ntitle: two parts\nstatus: sketch\n"
                    "lifecycle: active\nhypotheses:\n  H1: compact\nitems:\n"
                    "  C1: [proved]\n  C2: [sketch]\nevidence:\n"
                    "  - hand | notes/st.md | - | - | seed\nhistory:\n"
                    "  - 2026-11-20 | sketch | created\n---\n**H1.** compact.\n\n"
                    "**C1.** one.\n**C2.** two.\n")
        s = self.server("researcher@t")
        err, res = s.call("claims_show", id="lab:st")
        self.assertFalse(err, res)
        self.assertEqual(res["structure"]["items"]["C2"]["status"], "sketch")
        self.assertEqual(len(res["structure"]["items"]["C2"]["hash"]), 16)
        err, msg = s.call("claims_set_status", id="lab:st", status="proved", item="C9",
                          grounds={"basis": "human", "quote": "it holds"})
        self.assertTrue(err)
        self.assertIn("no item C9", msg)
        err, res = s.call("claims_set_status", id="lab:st", status="proved", item="C2",
                          grounds={"basis": "human", "quote": "C2 holds"})
        self.assertFalse(err, res)
        self.assertEqual((res["old"], res["record"]), ("sketch", "proved"))
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("status: proved\n", text)
        self.assertIn("  C2: [proved]", text)
        self.assertEqual(res["check"]["exit"], 0, res)

    def test_set_status_refused_by_the_record_check(self):
        # the human's word passes, but `refuted-as-stated` without `superseded_by` fails
        # the record's check
        s = self.server("researcher@t")
        before = self.lab_text()
        err, msg = s.call("claims_set_status", id="lab:ew", status="refuted-as-stated",
                          grounds={"basis": "human", "quote": "false as written"})
        self.assertTrue(err)
        self.assertIn("inconsistent", msg)
        self.assertEqual(self.lab_text(), before)

    def test_made_up_verdicts_are_refused(self):
        # the review finding: two SOUND verdicts with invented run ids and no records
        s = self.server("researcher@t")
        before = self.lab_text()
        swapped = comp()
        swapped["verdicts"] = [dict(r, run_id=o["run_id"]) for r, o in
                               zip(swapped["verdicts"], reversed(swapped["verdicts"]))]
        for g, why in (
                (rows_of(comp(), ref=None), "ref of its review record"),
                (rows_of(comp(), ref="audits/none.md"), "not found"),
                (swapped, "is run e")):
            err, msg = s.call("claims_set_status", caller="researcher:claim-keeper",
                              id="lab:ew", status="supported", grounds=g)
            self.assertTrue(err, g)
            self.assertIn(why, msg)
            self.assertEqual(self.lab_text(), before)

    def test_human_quote_by_claim_keeper(self):
        s = self.server("researcher@t")
        word = {"basis": "human", "quote": "drop it", "where": "chat"}
        err, msg = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="lab:ew", status="refuted", grounds=word)
        self.assertTrue(err)                               # not pinned to the board
        self.assertIn("ticket or packet", msg)
        err, t = self.server().call("tickets_create", title="lab:ew", kind="decision",
                                    to="researcher@t", ask="Ada: drop it, it is false.",
                                    deliverable="d")
        self.assertFalse(err, t)
        err, msg = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="lab:ew", status="refuted",
                          grounds=dict(word, quote="it is true", where=t["id"]))
        self.assertTrue(err)                               # the ticket does not say so
        self.assertIn("does not contain the quote", msg)
        err, res = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="lab:ew", status="refuted", grounds=dict(word, where=t["id"]))
        self.assertFalse(err, res)
        text = self.lab_text()
        self.assertIn("status: refuted", text)
        self.assertIn('Ada\'s word "drop it" (%s)' % t["id"], text)
        self.assertIn("hand | %s | Ada's word" % t["id"], text)

    def test_lifecycle_move(self):
        write(os.path.join(self.homes["scientist@t"], "claims", "lab", "ew2.md"),
              LAB_CLAIM.replace("lab:ew", "lab:ew2"))
        s = self.server("researcher@t")
        err, msg = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="lab:ew", status="superseded",
                          grounds={"basis": "proof", "note": "restated"})
        self.assertTrue(err)
        self.assertIn("superseded_by", msg)
        err, res = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="lab:ew", status="superseded",
                          grounds={"basis": "proof", "note": "restated",
                                   "superseded_by": "lab:ew2"})
        self.assertFalse(err, res)
        text = self.lab_text()
        self.assertIn("status: superseded", text)          # a v1 record: the old words
        self.assertIn("superseded_by: lab:ew2", text)
        self.assertIn("superseded by lab:ew2", text)

    def test_attach_evidence_is_append_only(self):
        s = self.server("researcher@t")
        row = {"type": "audit", "ref": "audits/ew-A.md", "verdict": "SOUND", "run_id": "A"}
        err, res = s.call("claims_attach_evidence", caller="researcher:claim-keeper",
                          id="lab:ew", row=row)
        self.assertFalse(err, res)
        self.assertIn("audit | audits/ew-A.md | SOUND | run A", self.lab_text())
        err, msg = s.call("claims_attach_evidence", caller="researcher:claim-keeper",
                          id="lab:ew", row=row)
        self.assertTrue(err)
        self.assertIn("already recorded", msg)
        err, msg = s.call("claims_attach_evidence", caller="researcher:claim-keeper",
                          id="lab:ew", row=dict(row, ref="audits/none.md"))
        self.assertTrue(err)
        self.assertIn("does not exist", msg)

    def git_home(self, home):
        for args in (["init", "-q", "-b", "main"], ["config", "user.name", "T"],
                     ["config", "user.email", "t@example.com"], ["add", "-A"],
                     ["commit", "-q", "-m", "init"]):
            subprocess.run(["git", "-C", home] + args, check=True, capture_output=True)
        self.addCleanup(shutil.rmtree, os.path.join(home, ".git"), True)

    def touched(self):
        os.environ["ACADEMY_TOUCHED_DIR"] = self.env["ACADEMY_TOUCHED_DIR"]
        try:
            return [(os.path.relpath(r["path"], self.tmp).replace(os.sep, "/"), r["role"],
                     r["via"]) for _, r in ac.touch_entries(self.tmp)]
        finally:
            os.environ.pop("ACADEMY_TOUCHED_DIR", None)

    def test_a_write_in_another_roles_home_is_recorded_for_the_checkpoint(self):
        # the claim-keeper (researcher) writes evidence into the lab's (scientist) registry
        self.git_home(self.homes["scientist@t"])
        self.addCleanup(shutil.rmtree, self.env["ACADEMY_TOUCHED_DIR"], True)
        s = self.server("researcher@t")
        row = {"type": "audit", "ref": "audits/ew-A.md", "verdict": "SOUND", "run_id": "A"}
        err, res = s.call("claims_attach_evidence", caller="researcher:claim-keeper",
                          id="lab:ew", row=row)
        self.assertFalse(err, res)
        self.assertEqual(self.touched(),
                         [("lab/claims/lab/ew.md", "researcher", "claims_attach_evidence")])
        # the caller's own role's home, or the human: nothing recorded
        shutil.rmtree(self.env["ACADEMY_TOUCHED_DIR"])
        err, res = s.call("claims_attach_evidence", caller="scientist:experimenter",
                          id="lab:ew", row=dict(row, ref="audits/ew/2026-09-28-B.md", run_id="B"))
        self.assertFalse(err, res)
        self.assertEqual(self.touched(), [])

    def test_attach_evidence_note_with_colon_is_quoted(self):
        # 2026-10-12: "internal error ... a bare value may not contain ': '"
        s = self.server("researcher@t")
        row = {"type": "hand", "ref": "notes: ew", "verdict": "SOUND",
               "note": "checked: L-shape; ends with:"}
        err, res = s.call("claims_attach_evidence", caller="researcher:claim-keeper",
                          id="lab:ew", row=row)
        self.assertFalse(err, res)
        self.assertIn("checked: L-shape", self.lab_text())

    def test_attach_evidence_on_unparsable_record_is_a_refusal(self):
        lab = self.homes["scientist@t"]
        write(os.path.join(lab, "claims", "lab", "bad.md"),
              "---\nid: lab:bad\nkind: claim\ntitle: Bad: title here\nstatus: sketch\n"
              "lifecycle: active\nevidence: []\n---\nBody.\n")
        s = self.server("researcher@t")
        err, msg = s.call("claims_attach_evidence", caller="researcher:claim-keeper",
                          id="lab:bad", row={"type": "hand", "ref": "x", "verdict": "-"})
        self.assertTrue(err)
        self.assertNotIn("internal error", msg)
        self.assertIn("lab:bad", msg)

    def test_proof_review_is_an_alias_of_verdict(self):
        # expert verify's conclude.md said type "proof-review" (5 refusals, 2026-10-08)
        lab = self.homes["scientist@t"]
        write(os.path.join(lab, "reviews", "ew", "A.md"), "review\n")
        s = self.server("researcher@t")
        err, res = s.call("claims_attach_evidence", caller="researcher:claim-keeper",
                          id="lab:ew", row={"type": "proof-review", "ref": "reviews/ew/A.md",
                                            "verdict": "CONFIRMED", "run_id": "A"})
        self.assertFalse(err, res)
        self.assertIn("verdict | reviews/ew/A.md | CONFIRMED | run A", self.lab_text())
        self.assertNotIn("proof-review", self.lab_text())
        shutil.rmtree(os.path.join(lab, "reviews"))

    def test_proved_modulo_end_to_end(self):
        # 2026-10-08: every proved-modulo change was refused ("the edit would leave the
        # record inconsistent") because the record's `modulo` was never written
        lab = self.homes["scientist@t"]
        write(os.path.join(lab, "claims", "lab", "pm.md"),
              "---\nid: lab:pm\nkind: claim\ntitle: PM\nstatus: sketch\n"
              "lifecycle: active\nevidence: []\nhistory:\n"
              "  - 2026-09-28 | sketch | created\n---\nBody.\n")
        path = os.path.join(lab, "claims", "lab", "pm.md")
        s = self.server("researcher@t")
        err, msg = s.call("claims_set_status", id="lab:pm", status="proved-modulo",
                          grounds={"basis": "human", "quote": "fine modulo Q"})
        self.assertTrue(err)                       # no inputs: the record check refuses
        self.assertIn("modulo", msg)
        err, res = s.call("claims_set_status", id="lab:pm", status="proved-modulo",
                          grounds={"basis": "human", "quote": "fine modulo Q",
                                   "modulo": ["lab:ew"]})
        self.assertFalse(err, res)
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("status: proved-modulo", text)
        self.assertIn("modulo:\n  - lab:ew", text)
        # academy #181: a cited input was refused here unless its pinpoint had a space
        err, res = s.call("claims_set_status", id="lab:pm", status="proved-modulo",
                          grounds={"basis": "human", "quote": "fine modulo Q",
                                   "modulo": ["bib:AB12#Prop6.2", "lab:ew",
                                              "bib:AB12#Theorem 2.1"]})
        self.assertFalse(err, res)
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("modulo:\n  - bib:AB12#Prop6.2\n  - lab:ew\n"
                      "  - bib:AB12#Theorem 2.1\n", text)
        err, res = s.call("claims_set_status", id="lab:pm", status="proved",
                          grounds={"basis": "human", "quote": "Q is in"})
        self.assertFalse(err, res)
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("status: proved", text)
        self.assertNotIn("modulo:", text)

    def lab_statement_hash(self, cid):
        """``cid``'s current statement hash, as the server's grounds check reads it."""
        from tools import Context
        from tools.claims import RegistryBackend
        with open(self.ws_path, encoding="utf-8") as fh:
            ws = dict(json.load(fh), _path=self.ws_path)
        ctx = Context(cwd=self.homes["researcher@t"], workspace=ws)
        h = RegistryBackend(ctx).statement_hash(cid)
        self.assertTrue(h, "no statement hash for %s" % cid)
        return h

    def test_proved_modulo_on_two_reviewer_verdicts(self):
        # T-0182 (2): proved-modulo through claims_set_status on basis proof -- two
        # agreeing rigor-reviewer verdicts with distinct run ids on the current
        # statement -- not only on the human's word (test_proved_modulo_end_to_end)
        lab = self.homes["scientist@t"]
        path = os.path.join(lab, "claims", "lab", "pm.md")
        write(path, "---\nid: lab:pm\nkind: claim\ntitle: PM\nstatus: sketch\n"
                    "lifecycle: active\nevidence: []\nhistory:\n"
                    "  - 2026-09-28 | sketch | created\n---\nBody.\n")
        # the lab is the class's shared one; tearDown removes claims/ (pm.md with it) but
        # not reviews/: remove only this test's reviews/pm, then reviews/ only if this
        # test created it (cleanups run last-in first-out)
        reviews = os.path.join(lab, "reviews")
        if not os.path.isdir(reviews):
            self.addCleanup(lambda: os.path.isdir(reviews) and not os.listdir(reviews)
                            and os.rmdir(reviews))
        self.addCleanup(shutil.rmtree, os.path.join(reviews, "pm"), True)
        h = self.lab_statement_hash("lab:pm")
        rows = []
        for r in "AB":
            ref = "reviews/pm/%s.md" % r
            write(os.path.join(lab, *ref.split("/")),
                  "---\nsubject: lab:pm\nrun: %s\nrun_id: r%s\nverdict: CONFIRMED\n"
                  "model: claude-opus-5-5\nstatement_hash: %s\nagent: expert:rigor-reviewer\n---\nreview\n"
                  % (r, r, h))
            rows.append({"verdict": "CONFIRMED", "run_id": "r" + r, "statement_hash": h,
                         "grader_role": "rigor-reviewer", "ref": ref})
        g = {"basis": "proof", "producer_role": "prover", "verdicts": rows}
        s = self.server("researcher@t")

        def set_to(status, grounds):
            return s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="lab:pm", status=status, grounds=grounds)

        def text():
            with open(path, encoding="utf-8") as fh:
                return fh.read()

        before = text()
        for grounds, why in ((g, "modulo"),                        # no missing inputs
                             (dict(g, verdicts=rows[:1], modulo=["lab:ew"]), "two"),
                             (dict(g, verdicts=[rows[0], dict(rows[1], run_id="rA")],
                                   modulo=["lab:ew"]), "run")):
            err, msg = set_to("proved-modulo", grounds)
            self.assertTrue(err, grounds)
            self.assertIn(why, msg)
            self.assertEqual(text(), before)
        err, res = set_to("proved-modulo", dict(g, modulo=["lab:ew"]))
        self.assertFalse(err, res)
        self.assertEqual(res["old"], "sketch")
        self.assertEqual(res["check"]["exit"], 0, res)
        got = text()
        self.assertIn("status: proved-modulo", got)
        self.assertIn("modulo:\n  - lab:ew", got)
        for r in "AB":
            self.assertIn("verdict | reviews/pm/%s.md | CONFIRMED | r%s | grader "
                          "rigor-reviewer" % (r, r), got)        # a v2 record's rows
        self.assertIn("| proved-modulo | proof review (CONFIRMED rA, CONFIRMED rB)", got)
        # the same verdicts do not carry it on to proved by themselves: that is a
        # discharge (#127), applied by the server once every input is proved
        err, msg = set_to("proved", dict(g, modulo=["lab:ew"]))
        self.assertTrue(err)
        err, msg = set_to("proved", g)
        self.assertTrue(err)
        self.assertIn("is a discharge", msg)
        err, msg = set_to("proved", {"basis": "discharge"})
        self.assertTrue(err)
        self.assertIn("lab:ew is open", msg)                 # the input is still open
        self.assertIn("status: proved-modulo", text())
        # an input that is proved: the discharge writes proved, drops modulo, and adds
        # one discharge row and a history row; the reviews stay
        write(os.path.join(lab, "claims", "lab", "pmin.md"),
              "---\nid: lab:pmin\nkind: claim\ntitle: PM input\nstatus: proved\n"
              "lifecycle: active\nevidence:\n  - verdict | reviews/pm/A.md | CONFIRMED "
              "| rA | grader rigor-reviewer\nhistory:\n  - 2026-09-28 | proved | the "
              "human's word\n---\nBody.\n")
        write(path, text().replace("  - lab:ew\n", "  - lab:pmin\n"))
        # the keeper finds it as a `modulo` dependant of the input
        err, res = s.call("claims_deps", id="lab:pmin", reverse=True)
        self.assertFalse(err, res)
        self.assertIn(("lab:pm", "modulo"), [(e["from"], e["rel"]) for e in res["edges"]])
        err, res = set_to("proved", {"basis": "discharge"})
        self.assertFalse(err, res)
        self.assertEqual((res["old"], res["new"]), ("proved-modulo", "proved"))
        got = text()
        self.assertIn("status: proved\n", got)
        self.assertNotIn("modulo:", got)
        self.assertIn("discharge | lab:pmin | proved | - | inputs established", got)
        self.assertIn("| proved | discharged: inputs lab:pmin proved", got)
        self.assertEqual(got.count("verdict | reviews/pm/A.md"), 1, got)
        # only claim-keeper (or the human) discharges
        err, msg = s.call("claims_set_status", caller="researcher:prover", id="lab:pm",
                          status="proved", grounds={"basis": "discharge"})
        self.assertTrue(err)
        self.assertIn("not granted to prover", msg)

    def test_s1_set_status(self):
        s = self.server("researcher@t")
        vfile = "computation/verdicts/2026-09-28_GEO-1.md"
        # proof verdicts given on another statement than GEO-1's current one
        err, msg = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="s1:GEO-1", status="proved",
                          grounds=proof("CONFIRMED", "CONFIRMED", verdict_file=vfile))
        self.assertTrue(err)
        self.assertIn("statement hash", msg)
        err, t = self.server().call("tickets_create", title="GEO-1", kind="decision",
                                    to="researcher@t", ask="GEO-1 is proved, see the verdict",
                                    deliverable="d")
        word = {"basis": "human", "quote": "GEO-1 is proved, see the verdict",
                "where": t["id"]}
        err, msg = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="s1:GEO-1", status="proved", grounds=word)
        self.assertTrue(err)
        self.assertIn("verdict_file", msg)
        err, msg = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="s1:GEO-1", status="supported", grounds=comp())
        self.assertTrue(err)
        self.assertIn("has no word in a v1 notebook record", msg)
        # the review finding: a verdict file with no subject, whose runs say GAP
        path = os.path.join(self.homes["researcher@t"], "claims", "GEO-1.md")
        with open(path, "rb") as fh:
            before = fh.read()
        err, msg = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="s1:GEO-1", status="proved", grounds=dict(
                              word, verdict_file="computation/verdicts/2026-09-28_empty.md"))
        self.assertTrue(err)
        self.assertIn("does not clear GEO-1", msg)
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), before)
        err, res = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="s1:GEO-1", status="proved", grounds=dict(word, verdict_file=vfile))
        self.assertFalse(err, res)
        with open(os.path.join(self.homes["researcher@t"], "claims", "GEO-1.md"),
                  encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("status: Proved", text)
        self.assertIn("cleared_by: [%s]" % vfile, text)
        self.assertIn("status Not settled → Proved (verdict %s)" % vfile, text)

    def test_s1_v2_proved_modulo_end_to_end(self):
        # T-0361: on the s1 profile, proved-modulo writes the grounds' modulo and proved
        # drops it (flat:FND-15 could not go proved-modulo -> proved)
        s1 = self.homes["researcher@t"]
        path = os.path.join(s1, "claims", "GEO-2.md")
        write(path, "---\nid: GEO-2\nkind: claim\nform: prop\ntitle: t\nstatus: sketch\n"
                    "depends_on: [GEO-1]\nlifecycle: active\naliases: []\n"
                    "domain: translation-surfaces\ntags: []\nsummary: s\nevidence: []\n"
                    "history:\n  - 2026-10-12 | sketch | created\n---\n\n"
                    "## Statement\n\nX.\n\n## Proof\n\nBecause.\n")
        vfile = "computation/verdicts/2026-10-12_GEO-2.md"
        write(os.path.join(s1, *vfile.split("/")),
              "---\nid: 2026-10-12_GEO-2\nsubjects: [GEO-2]\nclears: [GEO-2]\n---\n"
              "Run A: CONFIRMED\nRun B: CONFIRMED\n")
        err, t = self.server().call("tickets_create", title="GEO-2", kind="decision",
                                    to="researcher@t", ask="GEO-2 holds modulo GEO-1",
                                    deliverable="d")
        word = {"basis": "human", "quote": "GEO-2 holds modulo GEO-1", "where": t["id"],
                "verdict_file": vfile}
        s = self.server("researcher@t")
        # a list, or (review finding 3) one string, not read character by character
        for mods in (["s1:GEO-1"], "s1:GEO-1"):
            err, res = s.call("claims_set_status", caller="researcher:claim-keeper",
                              id="s1:GEO-2", status="proved-modulo",
                              grounds=dict(word, modulo=mods))
            self.assertFalse(err, res)
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn("status: proved-modulo", text)
            self.assertIn("modulo:\n  - GEO-1\n", text)
            self.assertNotIn("modulo:\n  - GEO-1\n  - ", text)
        err, res = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="s1:GEO-2", status="proved", grounds=word)
        self.assertFalse(err, res)
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("status: proved\n", text)
        self.assertNotIn("modulo:", text)

    def test_s1_proved_on_reviews_hashed_without_the_statement_heading(self):
        # #207: two CONFIRMED runs of before T-0464 / T-1179, whose hash leaves out the
        # `## Statement` line, were refused as given on another statement
        s1, lib = self.homes["researcher@t"], self.homes["expert@t"]
        self.addCleanup(shutil.rmtree, os.path.join(lib, "reviews"), True)
        path = os.path.join(s1, "claims", "GEO-2.md")
        body = "Every $x$ lifts.\n\n### When $x = 0$\n\nIt is zero."
        text = ("---\nid: GEO-2\nkind: claim\nform: prop\ntitle: t\nstatus: sketch\n"
                "depends_on: []\nlifecycle: active\naliases: []\n"
                "domain: translation-surfaces\ntags: []\nsummary: s\nevidence: []\n"
                "history:\n  - 2026-10-12 | sketch | created\n---\n\n"
                "## Statement\n\n" + body + "\n\n## Proof\n\nBecause.\n")
        h = hashlib.sha256(" ".join(body.split()).encode("utf-8")).hexdigest()[:16]
        folder, rows = "reviews/s1/GEO-2/2026-10-18-T-0578", []
        for n, run in enumerate("AB"):
            rid = "rv-20261018-00000%d-%s" % (n, run.lower())
            write(os.path.join(lib, *folder.split("/"), run + ".md"),
                  "---\nsubject: s1:GEO-2\npass: 2026-10-18-T-0578\nrun: %s\nrun_id: %s\n"
                  "verdict: CONFIRMED\nmodulo: []\nmodel: claude-opus-5-5\nstatement_hash: %s\n"
                  "agent: expert:rigor-reviewer\n---\nreview\n" % (run, rid, h))
            rows.append({"verdict": "CONFIRMED", "run_id": rid, "statement_hash": h,
                         "grader_role": "expert:rigor-reviewer",
                         "ref": "file:expert@t/%s/%s.md" % (folder, run)})
        write(os.path.join(lib, *folder.split("/"), "decision.md"), "- outcome: `confirmed`\n")
        grounds = {"basis": "proof", "producer_role": "researcher", "verdicts": rows}
        s = self.server("researcher@t")
        for changed in (text.replace("lifts", "descends"), text.replace("### When $x = 0$\n\n", "")):
            write(path, changed)
            err, msg = s.call("claims_set_status", caller="researcher:claim-keeper",
                              id="s1:GEO-2", status="proved", grounds=grounds)
            self.assertTrue(err)
            self.assertIn("is not the claim's current", msg)
            with open(path, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), changed)
        write(path, text)
        err, res = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="s1:GEO-2", status="proved", grounds=grounds)
        self.assertFalse(err, res)
        with open(path, encoding="utf-8") as fh:
            self.assertIn("status: proved\n", fh.read())

    def test_s1_set_status_on_an_expert_review(self):
        # phase 7 (P-0004 D9, P-0005 D8): the claim verdicts live in the Expert's library
        # and the grounds name them by the protocol ref file:expert@<name>/reviews/...
        lib = self.homes["expert@t"]
        self.addCleanup(shutil.rmtree, os.path.join(lib, "reviews"), True)
        src = os.path.join(self.homes["researcher@t"], "computation", "verdicts",
                           "2026-09-28_GEO-1.md")
        with open(src, encoding="utf-8") as fh:
            write(os.path.join(lib, "reviews", "s1", "GEO-1", "2026-09-28_GEO-1.md"), fh.read())
        os.remove(src)                                     # only the library copy is left
        ref = "file:expert@t/reviews/s1/GEO-1/2026-09-28_GEO-1.md"
        s = self.server("researcher@t")
        err, t = self.server().call("tickets_create", title="GEO-1", kind="decision",
                                    to="researcher@t", ask="GEO-1 is proved, see the review",
                                    deliverable="d")
        word = {"basis": "human", "quote": "GEO-1 is proved, see the review", "where": t["id"]}
        err, msg = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="s1:GEO-1", status="proved",
                          grounds=dict(word, verdict_file=ref.replace("GEO-1.md", "GEO-2.md")))
        self.assertTrue(err)
        self.assertIn("2026-09-28_GEO-2.md does not exist (tried", msg)
        err, res = s.call("claims_set_status", caller="researcher:claim-keeper",
                          id="s1:GEO-1", status="proved", grounds=dict(word, verdict_file=ref))
        self.assertFalse(err, res)
        with open(os.path.join(self.homes["researcher@t"], "claims", "GEO-1.md"),
                  encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("status: Proved", text)
        self.assertIn("cleared_by: [%s]" % ref, text)

    def test_deps_across_namespaces(self):
        lab = self.homes["scientist@t"]
        write(os.path.join(lab, "claims", "lab", "ew.md"),
              LAB_CLAIM.replace("evidence: []", "depends_on:\n  - s1:N1\nevidence: []"))
        s = self.server("scientist@t")
        err, res = s.call("claims_deps", id="lab:ew")
        self.assertFalse(err, res)
        self.assertEqual([(e["from"], e["to"]) for e in res["edges"]], [("lab:ew", "s1:GEO-1")])
        err, res = s.call("claims_deps", id="s1:GEO-1", reverse=True, transitive=True)
        self.assertEqual([e["from"] for e in res["edges"]], ["lab:ew"])
        self.assertEqual(res["edges"][0]["status"], "open")



REAL_LAB = _env.real_home(ns="lab")
REAL_S1 = _env.real_home(ns="s1")
REAL_PAPER = _env.real_home(ns="paper")


REGISTRY_PY = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "scripts", "registry.py")


@unittest.skipUnless(REAL_LAB and REAL_S1 and REAL_PAPER and os.path.isdir(REAL_LAB + "/claims")
                     and os.path.isdir(REAL_S1 + "/objects"),
                     _env.SKIP_REASON + " (and the real registries must be on this machine)")
class TestRealRegistries(unittest.TestCase):
    """claims_show equals the legacy command line (read-only on the homes)."""

    def run_cli(self, argv, cwd):
        p = subprocess.run([sys.executable] + argv, cwd=cwd, capture_output=True,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"))
        return p.stdout.decode("utf-8").replace("\r\n", "\n")

    def test_show_matches_cli(self):
        callers = tempfile.mkdtemp(prefix="academy-callers-")
        self.addCleanup(shutil.rmtree, callers, True)
        env = dict(os.environ, PYTHONUTF8="1", ACADEMY_CALLER_DIR=callers)
        env.pop("ACADEMY_WORKSPACE", None)
        s = Server(REAL_LAB, env)
        self.addCleanup(s.close)
        s.request("initialize", {"protocolVersion": "2025-06-18"})
        cases = [
            ("lab:descent-family-n-le-7", [REGISTRY_PY, "--repo", REAL_LAB, "show",
                                           "lab:descent-family-n-le-7"], REAL_LAB),
            ("paper:conj:origami-slope",
             [REGISTRY_PY, "--repo", REAL_PAPER,
              "show", "paper:conj:origami-slope"], REAL_LAB),
            ("s1:BOUND-1", [REGISTRY_PY, "--repo", REAL_S1, "show", "BOUND-1"], REAL_S1),
        ]
        for cid, argv, cwd in cases:
            err, res = s.call("claims_show", id=cid)
            self.assertFalse(err, res)
            self.assertEqual(res["exit"], 0, res)
            self.assertEqual(res["stdout"], self.run_cli(argv, cwd), cid)


class TestChainGate(McpTestBase):
    def create(self, s, caller=None, **kw):
        args = dict(title="t", kind="question", ask="a", deliverable="d")
        args.update(kw)
        return s.call("tickets_create", caller=caller, **args)

    def test_main_session_in_a_home_files_as_the_home(self):
        err, t = self.create(self.server("author@t"), to="expert@t")
        self.assertFalse(err, t)
        self.assertEqual(t["from"], "author@t")
        err, g = self.server().call("tickets_get", id=t["id"])
        self.assertIn("author@t/main: opened", g["body"])

    def test_main_session_outside_homes_is_human(self):
        err, t = self.create(self.server(), to="scientist@t")
        self.assertFalse(err, t)
        self.assertEqual(t["from"], "human")

    def test_as_human_from_a_home(self):
        err, t = self.create(self.server("author@t"), to="scientist@t", as_human=True)
        self.assertFalse(err, t)
        self.assertEqual(t["from"], "human")

    def test_as_human_refused_to_agents(self):
        err, msg = self.create(self.server("author@t"), caller="author:math-writer",
                               to="expert@t", as_human=True)
        self.assertTrue(err)
        self.assertIn("as_human", msg)

    def test_non_neighbour_refused(self):
        err, msg = self.create(self.server("author@t"), to="researcher@t", kind="prove")
        self.assertTrue(err)
        self.assertIn("final_to researcher", msg)

    def test_non_liaison_refused(self):
        err, msg = self.create(self.server("author@t"), caller="author:tex-engineer",
                               to="expert@t")
        self.assertTrue(err)
        self.assertIn("liaison", msg)

    def test_research_with_final_to(self):
        err, t = self.create(self.server("author@t"), to="expert@t", kind="research",
                             final_to="researcher")
        self.assertFalse(err, t)
        err, g = self.server().call("tickets_get", id=t["id"])
        self.assertEqual(g["meta"]["final_to"], "researcher")

    def test_a_reply_back_toward_the_origin_starts_a_fresh_hop_count(self):
        # the T-1722 shape: out author -> expert -> researcher, back researcher ->
        # expert -> author; the last child was refused as a 4th hop
        steps = [("author@t", None, "expert@t", "researcher"),
                 ("expert@t", "expert:research-intake", "researcher@t", "researcher"),
                 ("researcher@t", "researcher:lead-researcher", "expert@t", "author"),
                 ("expert@t", "expert:paper-liaison", "author@t", "author")]
        parent = None
        for home, caller, to, final_to in steps:
            kw = {"parent": parent} if parent else {}
            err, t = self.create(self.server(home), caller=caller, to=to, kind="research",
                                 final_to=final_to, **kw)
            self.assertFalse(err, (caller, t))
            parent = t["id"]

    def test_propose_status_is_clerical(self):
        # author@t -> researcher@t is not a neighbour edge; a proposal is clerical
        err, res = self.server("author@t").call(
            "claims_propose_status", caller="author:math-editor", id="paper:lem:x",
            status="proved", reason="r")
        self.assertFalse(err, res)
        self.assertEqual(res["from"], "author@t")
        self.assertEqual(res["to"], "researcher@t")
        err, g = self.server().call("tickets_get", id=res["id"])
        self.assertEqual(g["meta"]["kind"], "decision")

    def test_main_session_updates_stay_human(self):
        err, t = self.create(self.server("author@t"), to="expert@t")
        self.assertFalse(err, t)
        err, res = self.server("author@t").call("tickets_update", id=t["id"],
                                                fields={"to": "researcher@t"})
        self.assertFalse(err, res)            # only the human re-routes; still allowed


if __name__ == "__main__":
    unittest.main()
