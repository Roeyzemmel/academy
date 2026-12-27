"""The plugin's shape: agent frontmatter (models per plan section 3.4, read-only
graders), skills, hooks, the vendored lib, and the inbox router."""

import json
import os
import re
import unittest

import fixtures
import _academy as ac
import inbox
import routes

PLUGIN = fixtures.PLUGIN
LIB = os.path.join(fixtures.REPO, "academy", "lib", "academy_common")


def _package_files(directory):
    """{name: bytes} of the ``*.py`` files of the library package in ``directory``."""
    out = {}
    for name in sorted(os.listdir(directory)):
        if name.endswith(".py"):
            with open(os.path.join(directory, name), "rb") as fh:
                out[name] = fh.read()
    return out

# plan section 3.4: model, effort, fallback
PLAN = {
    "clerk": ("haiku", None),
    "librarian": ("sonnet", "opus"),
    "related-work-scout": ("sonnet", "opus"),
    "review-chair": ("sonnet", "opus"),
    "rigor-reviewer": ("opus", "opus"),
    "dependency-settler": ("opus", "opus"),
    "referee": ("opus", "opus"),
    "research-intake": ("sonnet", "opus"),
    "paper-liaison": ("haiku", "sonnet"),
}
EFFORT = {"rigor-reviewer": "xhigh", "dependency-settler": "high", "referee": "high", "research-intake": "medium",
          "paper-liaison": "low"}
READ_ONLY = ("clerk", "rigor-reviewer", "dependency-settler", "referee")
FORBIDDEN = ("Bash", "PowerShell", "Write", "Edit", "MultiEdit", "NotebookEdit")
MCP_WRITES = ("claims_new", "claims_attach_evidence", "claims_propose_status",
              "claims_set_status", "queue_add", "tickets_create", "tickets_update",
              "packets_create", "packets_decide")
SKILLS = ("lookup", "cite", "verify", "litwatch", "referee", "library-index", "domain",
          "inbox", "status")


def frontmatter(path):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, path
    out = {}
    for ln in m.group(1).split("\n"):
        k, _, v = ln.partition(":")
        out[k.strip()] = v.strip()
    return out, text


class AgentTests(unittest.TestCase):
    def agents(self):
        d = os.path.join(PLUGIN, "agents")
        return {f[:-3]: frontmatter(os.path.join(d, f)) for f in os.listdir(d)
                if f.endswith(".md")}

    def test_roster_matches_permissions(self):
        with open(os.path.join(fixtures.REPO, "academy", "permissions.json"),
                  encoding="utf-8") as fh:
            perms = json.load(fh)
        self.assertEqual(sorted(self.agents()), sorted(perms["roster"]["expert"]))
        self.assertEqual(sorted(PLAN), sorted(perms["roster"]["expert"]))

    def test_models_per_plan(self):
        for name, (fm, _text) in self.agents().items():
            model, fallback = PLAN[name]
            self.assertEqual(fm["name"], name)
            self.assertEqual(fm["model"], model, name)
            if fallback:
                self.assertEqual(fm["fallback"], fallback, name)
            if name in EFFORT:
                self.assertEqual(fm["effort"], EFFORT[name], name)
            for key in ("description", "tools", "effort", "fallback", "skills"):
                self.assertTrue(fm.get(key), "%s lacks %s" % (name, key))

    def test_read_only_agents_have_no_shell_or_writes(self):
        agents = self.agents()
        for name in READ_ONLY:
            tools = [t.strip() for t in agents[name][0]["tools"].split(",")]
            for bad in FORBIDDEN:
                self.assertNotIn(bad, tools, "%s must not have %s" % (name, bad))
            for t in tools:
                for w in MCP_WRITES:
                    self.assertFalse(t.endswith("__" + w), "%s has %s" % (name, t))

    def test_clerk_has_no_web(self):
        tools = self.agents()["clerk"][0]["tools"]
        self.assertNotIn("WebFetch", tools)
        self.assertNotIn("WebSearch", tools)

    def test_mcp_tool_names_exist_on_the_server(self):
        import _expert as ex
        names = set()
        for mod in ("claims", "library", "tickets", "packets", "domain", "config", "queue"):
            names |= {t.name for t in ex.mcp_module(mod).TOOLS}
        for name, (fm, _t) in self.agents().items():
            for t in fm["tools"].split(","):
                t = t.strip()
                m = re.match(r"^mcp__(?:plugin_academy_)?academy__(\w+)$", t)
                if t.startswith("mcp__"):
                    self.assertTrue(m, t)
                    self.assertIn(m.group(1), names, "%s: %s" % (name, t))

    def test_verdict_block_documented_in_reviewer(self):
        text = self.agents()["rigor-reviewer"][1]
        for key in ("subject:", "pass:", "run:", "verdict:", "modulo:", "model:",
                    "statement_hash:", "blocking:", "ticket:"):
            self.assertIn(key, text.split("VERDICT")[-1])

    def test_only_skills_that_exist_are_preloaded(self):
        base = os.path.join(fixtures.REPO, "academy", "skills")
        for name, (fm, _t) in self.agents().items():
            for s in re.findall(r"[\w-]+:[\w-]+", fm["skills"]):
                plugin, skill = s.split(":")
                root = base if plugin == "academy" else os.path.join(PLUGIN, "skills")
                self.assertTrue(os.path.isfile(os.path.join(root, skill, "SKILL.md")),
                                "%s preloads missing %s" % (name, s))


class SkillTests(unittest.TestCase):
    def test_skills_present_with_frontmatter(self):
        for s in SKILLS:
            fm, text = frontmatter(os.path.join(PLUGIN, "skills", s, "SKILL.md"))
            self.assertEqual(fm["name"], s)
            self.assertTrue(fm["description"])
        self.assertTrue(os.path.isfile(os.path.join(PLUGIN, "skills", "verify",
                                                    "references", "conclude.md")))

    def test_the_statement_is_pinned_through_the_engine(self):
        # T-0464: a by-hand chair pins and re-hashes through the registry engine
        # (`hash --claim`), never on a hand-copied extract (`hash --file <scratch>`)
        with open(os.path.join(PLUGIN, "skills", "verify", "references", "conclude.md"),
                  encoding="utf-8") as fh:
            text = fh.read()
        sec0 = text.split("## 0.", 1)[1].split("## 1.", 1)[0]
        sec1 = text.split("## 1.", 1)[1].split("## 2.", 1)[0]
        self.assertIn("reviews.py hash --claim <id>", sec0)
        self.assertNotIn("hash --file <scratch>", sec0)
        self.assertIn("reviews.py hash --claim <id>", sec1)
        self.assertNotIn("--new-file new.txt", text.split("## 7.", 1)[1])
        with open(os.path.join(PLUGIN, "agents", "review-chair.md"), encoding="utf-8") as fh:
            chair = fh.read()
        self.assertEqual(chair.count("reviews.py hash --claim <id>"), 2)

    def test_no_domain_mathematics(self):
        """Role plugins name the pack only through its contract file names."""
        banned = re.compile(r"translation surface|Veech|saddle connection|billiard|"
                            r"illuminat|origami|stratum", re.I)
        for dp, dn, fn in os.walk(PLUGIN):
            if "tests" in dp or "__pycache__" in dp:
                continue
            for f in fn:
                if f.endswith(".md"):
                    with open(os.path.join(dp, f), encoding="utf-8") as fh:
                        hits = banned.findall(fh.read())
                    self.assertEqual(hits, [], os.path.join(dp, f))


class HookConfigTests(unittest.TestCase):
    def test_hooks_reference_existing_scripts(self):
        with open(os.path.join(PLUGIN, "hooks", "hooks.json"), encoding="utf-8") as fh:
            cfg = json.load(fh)
        seen = set()
        for event, groups in cfg["hooks"].items():
            for g in groups:
                for h in g["hooks"]:
                    m = re.match(r'^"\$\{ACADEMY_PYTHON:-\$\(command -v py \|\| command -v python3\)\}" '
                                 r'"\$\{CLAUDE_PLUGIN_ROOT\}/scripts/(\w+\.py)"$',
                                 h["command"])
                    self.assertTrue(m, h["command"])
                    self.assertTrue(os.path.isfile(os.path.join(PLUGIN, "scripts",
                                                                m.group(1))))
                    seen.add((event, m.group(1)))
        self.assertIn(("SubagentStop", "land_verdict.py"), seen)
        self.assertIn(("SubagentStop", "land_referee.py"), seen)
        self.assertIn(("PostToolUse", "library_edit_check.py"), seen)

    def test_vendored_lib_is_current(self):
        lib = _package_files(LIB)
        self.assertIn("__init__.py", lib)
        self.assertEqual(_package_files(os.path.join(PLUGIN, "scripts", "_academy")), lib,
                         "run py academy/scripts/sync_common.py")

    def test_new_files_are_lf(self):
        for dp, dn, fn in os.walk(PLUGIN):
            if "__pycache__" in dp:
                continue
            for f in fn:
                if f.endswith((".py", ".md", ".json")):
                    with open(os.path.join(dp, f), "rb") as fh:
                        self.assertNotIn(b"\r\n", fh.read(), os.path.join(dp, f))


class InboxTests(unittest.TestCase):
    def setUp(self):
        self.sb = fixtures.Sandbox()
        for i, (kind, status, prio) in enumerate([
                ("verify", "open", "normal"), ("cite", "accepted", "high"),
                ("lookup", "open", "low"), ("prove", "open", "normal"),
                ("referee", "closed", "high"), ("notation", "open", "normal")], 1):
            meta = {"id": "T-%04d" % i, "title": "t%d" % i, "kind": kind,
                    "from": "author@main", "to": "expert@main", "status": status,
                    "priority": prio, "ask": "a", "deliverable": "d", "refs": [],
                    "blocks": [], "waiting_on": [],
                    "budget": {"runs": 2, "max_model": "fable"}, "packets": [],
                    "created": "2026-09-28", "updated": "2026-09-28"}
            if status == "closed":
                meta["result"] = "done"
            ac.atomic_write(os.path.join(self.sb.board, "expert@main", "T-%04d-t.md" % i),
                            ac.new_ticket(meta))

    def tearDown(self):
        self.sb.close()

    def test_plan_orders_limits_and_routes(self):
        res = inbox.plan(self.sb.board, "expert@main", 3)
        self.assertEqual(res["waiting"], 5)
        self.assertEqual([t["id"] for t in res["take"]], ["T-0002", "T-0001", "T-0004"])
        self.assertEqual(res["take"][0]["route"]["target"], "expert:cite")
        self.assertEqual(res["take"][1]["route"]["target"], "expert:verify")
        self.assertEqual(res["take"][2]["route"]["how"], "reject")
        self.assertIn("researcher", res["take"][2]["route"]["why"])
        self.assertEqual(res["remaining"], 2)

    def test_final_to_beats_kind(self):
        r = inbox.route({"kind": "cite", "final_to": "researcher"})
        self.assertEqual((r["how"], r["target"]), ("agent", "research-intake"))
        r = inbox.route({"kind": "research", "final_to": "scientist"})
        self.assertEqual(r["target"], "research-intake")
        r = inbox.route({"kind": "question", "final_to": "author"})
        self.assertEqual(r["target"], "paper-liaison")
        r = inbox.route({"kind": "cite", "final_to": "expert"})
        self.assertEqual(r["target"], "expert:cite")          # final_to is the receiver

    def test_a_verify_ticket_on_a_card_goes_to_cite(self):
        """#172, T-2425 and T-2426: the input is a bib: card; the verify pass it got reviewed
        the claim that cites it."""
        card, claim = "bib:AC24#Proposition 6.1", "paper:prop:orthogonal-pillowcase"
        base = {"kind": "verify", "refs": [card, claim, "T-2419"]}
        for title in ("Verify input %s (modulo input of %s)" % (card, claim),
                      "Verify input %s" % card, "Establish the Riemann-Hurwitz pinpoint"):
            r = inbox.route(dict(base, title=title))
            self.assertEqual((r["how"], r["target"]), ("skill", "expert:cite"), title)
            self.assertIn(card, r["why"])
        for title, refs in (("Verify %s" % claim, base["refs"]),
                            ("Verify prop:orthogonal-pillowcase after the repair", base["refs"]),
                            ("Verify s1:GEO-3 (cites %s)" % card, [card]),
                            ("Verify the lemma", [claim, card])):
            r = inbox.route({"kind": "verify", "title": title, "refs": refs})
            self.assertEqual(r["target"], "expert:verify", title)

    def test_research_without_final_to_goes_to_intake(self):
        for meta in ({"kind": "research"}, {"kind": "research", "final_to": "expert"},
                     {"kind": "research", "final_to": "expert@main"}):
            r = inbox.route(meta)
            self.assertEqual((r["how"], r["target"]), ("agent", "research-intake"), meta)

    def test_misrouted_kinds_are_told_to_ask_through_research(self):
        for kind, final in (("prove", "researcher"), ("generalize", "researcher"),
                            ("review-experiment", "researcher"),
                            ("experiment", "scientist"), ("test", "scientist"),
                            ("code", "scientist")):
            r = inbox.route({"kind": kind})
            self.assertEqual(r["how"], "reject", kind)
            self.assertIn("research ticket to the Expert", r["why"], kind)
            self.assertIn("final_to %s" % final, r["why"], kind)
        r = inbox.route({"kind": "figure"})                  # the Author is a neighbour
        self.assertEqual(r["how"], "reject")
        self.assertIn("author", r["why"])
        self.assertNotIn("final_to", r["why"])

    def test_author_kinds_are_told_to_file_as_the_author(self):
        # #131: T-2007, an apply after a verify pass, rejected with "another role work"
        for kind in ("apply", "write", "copy", "figure", "build", "sweep"):
            r = inbox.route({"kind": kind})
            self.assertEqual(r["how"], "reject", kind)
            self.assertIn("is author work", r["why"], kind)
            self.assertIn("filed as the Author", r["why"], kind)

    def test_cli_all_lists_without_the_cut_and_n_is_the_limit_alias(self):
        code, out, err = fixtures.run_script("inbox.py", None, ["--instance", "expert@main",
                                                                "--all", "--json"])
        self.assertEqual(code, 0, err)
        self.assertEqual((len(out["take"]), out["remaining"]), (5, 0))
        code, out, err = fixtures.run_script("inbox.py", None, ["--instance", "expert@main",
                                                                "--n", "2", "--json"])
        self.assertEqual((code, len(out["take"]), out["limit"]), (0, 2, 2))

    def test_cli_caps_at_three(self):
        code, out, err = fixtures.run_script("inbox.py", None, ["--instance", "expert@main",
                                                                "--limit", "9", "--json"])
        self.assertEqual(code, 0, err)
        self.assertEqual(out["limit"], 3)
        self.assertEqual(len(out["take"]), 3)



class ReturnLegTests(unittest.TestCase):
    """F1: a blocked relay parent is planned back to its relay once its child is done."""

    def put(self, tid, frm, to, status, **extra):
        meta = {"id": tid, "title": "t" + tid, "kind": "research", "from": frm, "to": to,
                "status": status, "priority": "normal", "ask": "a", "deliverable": "d",
                "refs": [], "blocks": [], "waiting_on": [],
                "budget": {"runs": 2, "max_model": "sonnet"}, "packets": [],
                "created": "2026-09-28", "updated": "2026-09-28"}
        meta.update(extra)
        if status in ("delivered", "closed"):
            meta["result"] = "done"
        folder = os.path.join(self.sb.board, to)
        os.makedirs(folder, exist_ok=True)
        ac.atomic_write(os.path.join(folder, "%s-t.md" % tid), ac.new_ticket(meta))

    def setUp(self):
        self.sb = fixtures.Sandbox()

    def tearDown(self):
        self.sb.close()

    def parent(self, tid, child, child_status, waiting=None, final_to="researcher"):
        self.put(child, "expert@main", "researcher@s1", child_status, final_to=final_to,
                 parent=tid)
        self.put(tid, "author@main", "expert@main", "blocked", final_to=final_to,
                 waiting_on=waiting or [child])

    def test_parent_with_delivered_child_goes_back_to_the_relay(self):
        self.parent("T-0001", "T-0002", "delivered")
        res = inbox.plan(self.sb.board, "expert@main", 3)
        self.assertEqual([t["id"] for t in res["take"]], ["T-0001"])
        r = res["take"][0]["route"]
        self.assertEqual((r["how"], r["target"]), ("agent", "research-intake"))
        self.assertTrue(res["take"][0]["return"])
        self.assertIn("return leg", r["why"])

    def test_parent_toward_the_author_goes_back_to_paper_liaison(self):
        self.put("T-0002", "expert@main", "author@main", "closed", final_to="author",
                 parent="T-0001")
        self.put("T-0001", "researcher@s1", "expert@main", "blocked", final_to="author",
                 waiting_on=["T-0002"])
        row = inbox.plan(self.sb.board, "expert@main", 3)["take"][0]
        self.assertEqual((row["route"]["target"], row["return"]), ("paper-liaison", True))

    def test_research_parent_without_final_to_takes_its_return_leg(self):
        self.put("T-0002", "expert@main", "researcher@s1", "delivered",
                 final_to="researcher", parent="T-0001")
        self.put("T-0001", "author@main", "expert@main", "blocked", waiting_on=["T-0002"])
        row = inbox.plan(self.sb.board, "expert@main", 3)["take"][0]
        self.assertEqual((row["route"]["target"], row["return"]), ("research-intake", True))

    # ---- #177: record fields no keeper tool writes ------------------------------------------
    ALIAS = ("Keeper: alias rows for the retyped full-preimage statements (markings 3.4.2, B-g)",
             "Add alias rows (no status change) for two labels added in B-g (T-2523): "
             "lem:full-preimage-locus on paper:cor:full-preimage-locus; record the reword "
             "reviews owed listed in the detail.")                                 # T-2578
    WHERE = ("Keeper: alias prop:orbit-closures on paper:rmk:orbit-closures; where/alias of "
             "defn:saddle-connection; fact:positive-systole reworded (Appendix C, B-l2)",
             "Add alias rows (no status change): prop:orbit-closures on paper:rmk:orbit-closures, "
             "defn:systole on paper:defn:saddle-connection (and its where to "
             "sections/appendix_thick_part.tex)")                                  # T-2605

    @staticmethod
    def ask(text, **kw):
        return dict({"id": "T-0001", "kind": "decision", "status": "open", "from": "author@main",
                     "to": "expert@main", "final_to": "researcher", "title": text[0],
                     "ask": text[1]}, **kw)

    def test_an_alias_or_where_ask_is_not_relayed(self):
        for text in (self.ALIAS, self.WHERE):
            for st in ("open", "accepted"):
                r = routes.route(self.ask(text, status=st))
                self.assertEqual((r["how"], r["target"]), ("reject", None), text[0])
                for want in ("#177", "apply", "its own", "no status", "registry.py stale"):
                    self.assertIn(want, r["why"])

    def test_every_other_keeper_ask_is_relayed(self):
        texts = [
            ("Keeper: retire fact:compatible and rmk:orbifold-vs-marked; alias rows for the G4 merge",
             "Retire paper:fact:compatible (labels kept as aliases), and add alias rows; no other "
             "status change."),                                                    # T-2609
            ("Keeper: retire paper:lem:covering-moduli-proper; repoint modulo and deps",
             "Retire the records, repoint the inputs, and add the alias rows."),   # T-2572
            ("Keeper: alias row of lem:x", "Add the alias lem:x and set the status to proved."),
            ("Keeper: alias row of lem:x", "Add the alias lem:x; paper:lem:x -> proved."),
            ("Keeper: modulo of lem:x", "Drop lem:y from the modulo; alias lem:z."),
            ("Prove lem:x (alias lem:y)", "Prove the lemma whose alias is lem:y."),
            ("Where does lem:x fail?", "Find the surfaces where the lemma fails."),
        ]
        for text in texts:
            self.assertEqual(routes.route(self.ask(text))["target"], "research-intake", text[0])
        # from a Researcher the record is its own notebook's
        r = routes.route(self.ask(self.ALIAS, **{"from": "researcher@s1", "final_to": "author"}))
        self.assertEqual(r["target"], "paper-liaison")

    @unittest.expectedFailure
    def test_work_beside_an_alias_is_not_rejected(self):
        """Review of e7a319d: each ask names an alias and a record, and also asks for work
        that is not a naming edit. ``reject`` is terminal, so the work is lost."""
        texts = [
            ("research", "Generalise lem:x (registry alias of GEO-3)",
             "Generalise lem:x (registry alias of GEO-3) to half-translation surfaces."),
            ("question", "Does lem:x follow from GEO-3?",
             "Does lem:x follow from GEO-3? The registry lists it as an alias."),
            ("decision", "Keeper: split the record paper:lem:x",
             "Split the record paper:lem:x into two, with alias rows."),
            ("decision", "Keeper: register a record for the new lemma",
             "Register a record for the new lemma and add alias rows."),
            ("decision", "Keeper: reword the record paper:lem:x",
             "Reword the record paper:lem:x and add its alias."),
            ("decision", "Keeper: the two verdicts of lem:x",
             "Attach the two verdicts to the record under the alias lem:x."),
            ("decision", "Keeper: bears_on rows on paper:lem:x",
             "Add bears_on rows to the record paper:lem:x; its alias is unchanged."),
            ("decision", "Keeper: rename the registry record paper:lem:x",
             "Rename the registry record to paper:lem:y, keeping the old label as alias."),
        ]
        rejected = [t for k, t, a in texts
                    if routes.route(self.ask((t, a), kind=k))["how"] == "reject"]
        self.assertEqual(rejected, [])

    def test_an_alias_ask_already_relayed_keeps_its_return_leg(self):
        self.put("T-0002", "expert@main", "researcher@s1", "delivered", final_to="researcher",
                 parent="T-0001")
        for st, wait in (("blocked", ["T-0002"]), ("accepted", [])):
            self.put("T-0001", "author@main", "expert@main", st, final_to="researcher",
                     waiting_on=wait, title=self.ALIAS[0], ask=self.ALIAS[1])
            row = inbox.plan(self.sb.board, "expert@main", 3)["take"][0]
            self.assertEqual((row["route"]["target"], row["return"]), ("research-intake", True), st)

    def test_parent_with_open_child_is_not_taken(self):
        self.parent("T-0001", "T-0002", "in-progress")
        self.assertEqual(inbox.plan(self.sb.board, "expert@main", 3)["take"], [])

    def test_parent_waiting_on_human_is_not_taken(self):
        self.parent("T-0001", "T-0002", "delivered", waiting=["T-0002", "human"])
        self.assertEqual(inbox.plan(self.sb.board, "expert@main", 3)["take"], [])

    def test_ordinary_tickets_carry_no_return_mark(self):
        self.put("T-0003", "author@main", "expert@main", "open", kind="verify")
        row = inbox.plan(self.sb.board, "expert@main", 3)["take"][0]
        self.assertFalse(row["return"])


class ReleaseTests(unittest.TestCase):
    """Review V1 #1: a blocked ticket of the Expert with no relay (a verify ticket waiting on
    its falsifier request) is released once everything it waits on is back, as the Author's
    inbox releases its own (``released: true``; inbox.js moves it blocked -> accepted). A wait
    that was rejected or cancelled releases it to the human, never silently into run B."""
    put = ReturnLegTests.put

    def setUp(self):
        self.sb = fixtures.Sandbox()
        self.addCleanup(self.sb.close)

    def verify_waiting(self, child_status, waiting=None):
        self.put("T-0002", "expert@main", "researcher@s1", child_status, final_to="scientist",
                 parent="T-0001")
        self.put("T-0001", "researcher@s1", "expert@main", "blocked", kind="verify",
                 waiting_on=waiting or ["T-0002"])

    def take(self, *extra):
        code, out, err = fixtures.run_script("inbox.py", None, ["--instance", "expert@main",
                                                                "--json"] + list(extra))
        self.assertIn(code, (0, 1), err)
        return out["take"]

    def test_a_verify_ticket_whose_falsifier_is_back_is_released(self):
        for st in ("delivered", "closed"):
            self.verify_waiting(st)
            rows = self.take()
            self.assertEqual([r["id"] for r in rows], ["T-0001"], st)
            r = rows[0]
            self.assertTrue(r["released"])
            self.assertFalse(r["return"])
            self.assertEqual(r["route"]["target"], "expert:verify")
            self.assertIn("released", r["route"]["why"])
            self.assertEqual([x["id"] for x in inbox.plan(self.sb.board, "expert@main", 3)["take"]],
                             ["T-0001"])

    def test_a_wait_still_out_or_on_the_human_is_not_released(self):
        self.verify_waiting("in-progress")
        self.assertEqual(self.take(), [])
        self.verify_waiting("delivered", waiting=["T-0002", "human"])
        self.assertEqual(self.take(), [])

    def test_a_rejected_or_cancelled_wait_releases_to_the_human(self):
        for st in ("rejected", "cancelled"):
            self.verify_waiting(st)
            rows = self.take()
            self.assertEqual([r["id"] for r in rows], ["T-0001"], st)
            r = rows[0]
            self.assertTrue(r["released"])
            self.assertEqual((r["route"]["how"], r["route"]["target"]), ("human", "human"))
            self.assertIn("T-0002 was %s" % st, r["route"]["why"])
            self.assertEqual(r["dead_waits"], ["T-0002"])

    def test_ids_takes_it_once_and_all_lists_it_once(self):
        self.verify_waiting("delivered")
        rows = self.take("--ids", "T-0001")
        self.assertEqual([(r["id"], r.get("released")) for r in rows], [("T-0001", True)])
        rows = self.take("--all")
        self.assertEqual([r["id"] for r in rows].count("T-0001"), 1)

    def test_a_relay_parent_stays_a_return_leg(self):
        self.put("T-0002", "expert@main", "researcher@s1", "delivered", final_to="researcher",
                 parent="T-0001")
        self.put("T-0001", "author@main", "expert@main", "blocked", final_to="researcher",
                 waiting_on=["T-0002"])
        rows = self.take()
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["return"])
        self.assertFalse(rows[0].get("released", False))


if __name__ == "__main__":
    unittest.main()
