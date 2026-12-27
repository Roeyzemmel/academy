"""Unit tests for academy/lib/academy_common/ and the contracts it implements.

Run from the repo root:  py -m unittest discover academy/tests
"""

import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
REPO = os.path.dirname(PLUGIN)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))

import academy_common as ac  # noqa: E402


def read(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def fenced(md_text, lang):
    """All fenced code blocks of language ``lang`` in a Markdown text."""
    return re.findall(r"^```%s\n(.*?)^```" % re.escape(lang), md_text, re.M | re.S)


class TempDir(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="academy-test-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, rel, text):
        path = os.path.join(self.tmp, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        return path

    def fixture_workspace(self):
        """A workspace.json for the five standard instances, homes under the temp dir."""
        spec = {"expert@main": ("library", None), "scientist@main": ("lab", "lab"),
                "researcher@alpha": ("notebook", "nb"), "researcher@beta": ("flat", "flat"),
                "author@main": ("paper", "paper")}
        inst = {}
        for name, (home, ns) in spec.items():
            inst[name] = {"role": name.split("@")[0], "home": os.path.join(self.tmp, home),
                          "domains": ["translation-surfaces"]}
            if ns:
                inst[name]["ns"] = ns
        return self.write("fixture/workspace.json", json.dumps(
            {"instances": inst, "board": os.path.join(self.tmp, "board"),
             "human": {"name": "Ada"}}))


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

def config_examples():
    """{instance: config} for every '### Example: <instance>' block in docs/config.md."""
    text = read(os.path.join(REPO, "academy", "docs", "config.md"))
    out = {}
    for m in re.finditer(r"^### Example: (\S+)\n\n```json\n(.*?)^```", text, re.M | re.S):
        out[m.group(1)] = json.loads(m.group(2))
    return out


class ConfigTests(TempDir):
    def make_home(self, cfg, rel="home"):
        home = os.path.join(self.tmp, rel)
        os.makedirs(os.path.join(home, ".claude"), exist_ok=True)
        with open(os.path.join(home, ".claude", "academy.json"), "w", encoding="utf-8") as fh:
            json.dump(cfg, fh)
        return home

    def test_docs_examples_are_the_four_homes_and_valid(self):
        ex = config_examples()
        self.assertEqual(sorted(ex), ["author@main", "expert@main", "researcher@alpha",
                                      "scientist@main"])
        for name, cfg in ex.items():
            merged = ac._deep_merge(ac.CONFIG_DEFAULTS, cfg)
            self.assertEqual(ac.validate_config(merged), [], name)
            self.assertEqual(cfg["instance"], name)

    def test_docs_examples_agree_with_workspace(self):
        ws = ac.load_workspace(self.fixture_workspace())
        for name, cfg in config_examples().items():
            inst = ws["instances"][name]
            self.assertEqual(inst["role"], cfg["role"])
            self.assertEqual(inst["domains"], cfg["domains"])
            self.assertEqual(inst.get("ns"), cfg.get("ns"))

    def test_load_config_merges_defaults_and_sets_home(self):
        cfg = dict(config_examples()["expert@main"])
        del cfg["budget"]
        del cfg["gate"]
        home = self.make_home(cfg)
        loaded = ac.load_config(home)
        self.assertEqual(loaded["budget"]["itemsPerRun"], 3)
        self.assertEqual(loaded["gate"]["commit"], "normal")
        self.assertEqual(loaded["_home"], os.path.abspath(home).replace("\\", "/"))

    def test_load_config_errors(self):
        with self.assertRaises(ac.ConfigError):
            ac.load_config(os.path.join(self.tmp, "nowhere"))
        bad = dict(config_examples()["scientist@main"])
        bad["scientist"] = dict(bad["scientist"], policy={"probe": "laptop-wsl",
                                                          "test": "laptop-wsl",
                                                          "run": "mars"})
        home = self.make_home(bad)
        with self.assertRaises(ac.ConfigError) as cm:
            ac.load_config(home)
        self.assertIn("policy.run", str(cm.exception))
        home2 = self.make_home({"schema": 1}, "h2")
        with self.assertRaises(ac.ConfigError):
            ac.load_config(home2)
        home3 = os.path.join(self.tmp, "h3")
        self.write("h3/.claude/academy.json", "{not json")
        with self.assertRaises(ac.ConfigError):
            ac.load_config(home3)

    def test_validate_config_catches_each_rule(self):
        base = ac._deep_merge(ac.CONFIG_DEFAULTS, config_examples()["author@main"])
        cases = [
            ({"role": "poet"}, "role"),
            ({"instance": "researcher@other"}, "does not start with role"),
            ({"instance": "Author@BI"}, "instance must look like"),
            ({"domains": []}, "domains"),
            ({"ns": None}, "ns is required"),
            ({"budget": dict(base["budget"], itemsPerRun="many")}, "itemsPerRun"),
            ({"budget": dict(base["budget"], maxModel="gpt")}, "maxModel"),
            ({"gate": dict(base["gate"], commit="sometimes")}, "gate.commit"),
            ({"paths": {"tex": "main.tex"}}, "paths.bib"),
            ({"author": None}, "'author' block"),
            ({"schema": 2}, "schema"),
        ]
        for patch, needle in cases:
            cfg = dict(base)
            cfg.update(patch)
            probs = ac.validate_config(cfg)
            self.assertTrue(any(needle in p for p in probs), (patch, probs))
        # out of range is clamped by the inbox, not refused (2026-11-14)
        for n in (0, 5, 99):
            cfg = dict(base, budget=dict(base["budget"], itemsPerRun=n))
            self.assertFalse(any("itemsPerRun" in p for p in ac.validate_config(cfg)), n)
            self.assertIn(ac.inbox_core.clamp(n), (1, 2, 3))

    def test_scientist_env_kinds(self):
        base = ac._deep_merge(ac.CONFIG_DEFAULTS, config_examples()["scientist@main"])
        sci = dict(base["scientist"])
        sci["envs"] = dict(sci["envs"], cloud={"kind": "k8s"}, bad={"kind": "ssh"},
                           w={"kind": "wsl"})
        cfg = dict(base, scientist=sci)
        probs = " ".join(ac.validate_config(cfg))
        self.assertIn("cloud.kind", probs)
        self.assertIn("bad: kind ssh needs host", probs)
        self.assertIn("w: kind wsl needs distro", probs)

    def test_scientist_env_worker_reference(self):
        base = ac._deep_merge(ac.CONFIG_DEFAULTS, config_examples()["scientist@main"])
        sci = dict(base["scientist"])
        sci["envs"] = dict(sci["envs"], far={"worker": "remote-a"}, empty={"worker": ""})
        cfg = dict(base, scientist=sci)
        probs = " ".join(ac.validate_config(cfg))
        self.assertNotIn("far", probs)
        self.assertIn("empty.worker", probs)

    def test_gate_mode_branch_override(self):
        cfg = config_examples()["author@main"]
        self.assertEqual(ac.gate_mode(cfg, "main"), "normal")
        self.assertEqual(ac.gate_mode(cfg, "academy-migration"), "off")
        self.assertEqual(ac.gate_mode(cfg), "normal")

    def test_gate_mode_glob_matches_template_branch(self):
        cfg = {"gate": {"commit": "normal",
                        "branches": {"????-??-??/*/*": {"commit": "warn"}}}}
        self.assertEqual(ac.gate_mode(cfg, "2026-09-30/t-0059/author"), "warn")
        self.assertEqual(ac.gate_mode(cfg, "main"), "normal")

    def test_gate_mode_exact_beats_glob(self):
        # the exact key comes after the glob in dict order and still wins
        cfg = {"gate": {"commit": "normal",
                        "branches": {"????-??-??/*/*": {"commit": "warn"},
                                     "2026-09-30/release/author": {"commit": "strict"}}}}
        self.assertEqual(ac.gate_mode(cfg, "2026-09-30/release/author"), "strict")
        self.assertEqual(ac.gate_mode(cfg, "2026-09-30/other/author"), "warn")

    def test_gate_mode_no_match_falls_back_to_default(self):
        cfg = {"gate": {"commit": "strict",
                        "branches": {"????-??-??/*/*": {"commit": "warn"},
                                     "academy-migration": {"commit": "off"}}}}
        self.assertEqual(ac.gate_mode(cfg, "feature/x"), "strict")
        self.assertEqual(ac.gate_mode(cfg, None), "strict")
        self.assertEqual(ac.gate_mode({}, "2026-09-30/a/b"), "normal")

    def test_gate_mode_glob_first_match_wins(self):
        cfg = {"gate": {"commit": "normal",
                        "branches": {"*/*/author": {"commit": "off"},
                                     "????-??-??/*/*": {"commit": "warn"}}}}
        self.assertEqual(ac.gate_mode(cfg, "2026-09-30/t/author"), "off")
        self.assertEqual(ac.gate_mode(cfg, "2026-09-30/t/expert"), "warn")

    def test_gate_mode_glob_is_case_sensitive(self):
        cfg = {"gate": {"commit": "normal", "branches": {"WIP/*": {"commit": "off"}}}}
        self.assertEqual(ac.gate_mode(cfg, "wip/x"), "normal")
        self.assertEqual(ac.gate_mode(cfg, "WIP/x"), "off")

    def test_validate_config_accepts_warn(self):
        base = ac._deep_merge(ac.CONFIG_DEFAULTS, config_examples()["author@main"])
        cfg = dict(base, gate=dict(base["gate"], commit="warn",
                                   branches={"????-??-??/*/*": {"commit": "warn"}}))
        self.assertEqual(ac.validate_config(cfg), [])

    def test_find_home(self):
        home = self.make_home(config_examples()["expert@main"])
        deep = os.path.join(home, "a", "b")
        os.makedirs(deep)
        self.assertEqual(ac.find_home(deep), home)
        self.assertEqual(ac.find_home(os.path.join(deep, "file.md")), home)  # file, absent
        self.assertEqual(ac.find_home(home), home)
        other = os.path.join(self.tmp, "other")
        os.makedirs(other)
        self.assertIsNone(ac.find_home(other))
        self.assertIsNone(ac.find_home(""))

    def test_find_home_skips_user_home(self):
        fake_user = self.make_home({"schema": 1}, "user")
        sub = os.path.join(fake_user, "proj")
        os.makedirs(sub)
        saved = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE")}
        try:
            os.environ["HOME"] = fake_user
            os.environ["USERPROFILE"] = fake_user
            self.assertIsNone(ac.find_home(sub))
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_path_in_role(self):
        home = self.make_home(config_examples()["author@main"])
        cfg = ac.load_config(home)
        j = lambda *p: os.path.join(home, *p)  # noqa: E731
        self.assertTrue(ac.path_in_role(j("sections", "billiards.tex"), cfg, "tex"))
        self.assertTrue(ac.path_in_role("main.tex", cfg, "tex"))
        self.assertFalse(ac.path_in_role(j("sections", "sub", "x.tex"), cfg, "tex"))
        self.assertTrue(ac.path_in_role(j("Drafts", "x", "y.md"), cfg, "drafts"))
        self.assertFalse(ac.path_in_role(j("Draftsy", "y.md"), cfg, "drafts"))
        self.assertTrue(ac.path_in_role(j("claims", "INDEX.md"), cfg, "views"))
        self.assertTrue(ac.path_in_role(j("anything.txt"), cfg, "author"))
        self.assertFalse(ac.path_in_role(j("anything.txt"), cfg, "expert"))
        self.assertFalse(ac.path_in_role(os.path.join(self.tmp, "x.tex"), cfg, "author"))
        self.assertFalse(ac.path_in_role(j("main.tex"), cfg, "nosuchkey"))
        if os.name == "nt":
            self.assertTrue(ac.path_in_role(j("SECTIONS", "A.TEX"), cfg, "tex"))

    def test_glob_double_star(self):
        rx = ac._glob_regex("*.src/**")
        self.assertTrue(rx.match("AW21.src/main.tex"))
        self.assertTrue(rx.match("AW21.src/a/b.tex"))
        self.assertFalse(rx.match("sub/AW21.src/a.tex"))
        self.assertTrue(ac._match_path("x/y/z.md", "**/z.md"))
        self.assertTrue(ac._match_path("z.md", "**/z.md"))


class WorkspaceTests(TempDir):
    def test_repo_workspace(self):
        ws = ac.load_workspace(self.fixture_workspace())
        self.assertEqual(set(ws["instances"]), {"expert@main", "scientist@main",
                                                "researcher@alpha", "researcher@beta",
                                                "author@main"})
        self.assertEqual(ac.instance_for_home(ws, os.path.join(self.tmp, "paper")), "author@main")
        self.assertIsNone(ac.instance_for_home(ws, self.tmp))

    def test_env_overrides_homes_and_board(self):
        path = self.fixture_workspace()
        other = os.path.join(self.tmp, "elsewhere")
        env = {"ACADEMY_HOME_AUTHOR_MAIN": other, "ACADEMY_BOARD": os.path.join(self.tmp, "b2")}
        saved = {k: os.environ.get(k) for k in list(env) + ["ACADEMY_ENV_WORKSPACE"]}
        os.environ.update(env)

        def load(env_ws):
            os.environ["ACADEMY_ENV_WORKSPACE"] = env_ws
            return ac.load_workspace(path)
        try:
            ws = load(path)
            unrelated = load(path + ".other")     # the variables belong to another file
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.assertEqual(ws["instances"]["author@main"]["home"], other)
        self.assertEqual(ws["board"], env["ACADEMY_BOARD"])
        self.assertEqual(unrelated["instances"]["author@main"]["home"],
                         os.path.join(self.tmp, "paper"))
        self.assertEqual(ac.env_home_name("researcher@alpha"), "ACADEMY_HOME_RESEARCHER_ALPHA")

    def test_one_instance_per_role_and_home(self):
        ws = json.load(open(self.fixture_workspace(), encoding="utf-8"))
        ws["instances"]["researcher@gamma"] = dict(ws["instances"]["researcher@beta"])
        path = self.write("dup/workspace.json", json.dumps(ws))
        with self.assertRaises(ac.ConfigError) as cm:
            ac.load_workspace(path)
        self.assertIn("same role and home", str(cm.exception))

    def test_validate_ticket_resolves_parties_against_the_workspace(self):
        ws = ac.load_workspace(self.fixture_workspace())
        meta = {"id": "T-0001", "title": "t", "kind": "question", "from": "author@main",
                "to": "researcher@beta", "status": "open", "priority": "normal",
                "ask": "a", "deliverable": "d", "budget": {"runs": 1, "max_model": "sonnet"},
                "created": "2026-09-28", "updated": "2026-09-28"}
        self.assertEqual(ac.validate_ticket(meta, workspace=ws), [])
        meta["to"] = "researcher@bi"            # renamed away: a dead letter
        meta["final_to"] = "expert@gone"
        probs = ac.validate_ticket(meta, workspace=ws)
        self.assertTrue(any("to 'researcher@bi'" in p for p in probs), probs)
        self.assertTrue(any("final_to 'expert@gone'" in p for p in probs), probs)
        self.assertEqual(ac.validate_ticket(meta), [])      # no workspace: unchanged

    def test_default_lookup_is_beside_the_academy(self):
        # the workspace layout: <workspace>/workspace.json and <workspace>/academy
        os.makedirs(os.path.join(self.tmp, "academy"))
        with open(self.fixture_workspace(), encoding="utf-8") as fh:
            self.write("workspace.json", fh.read())
        saved = {k: os.environ.get(k) for k in ("ACADEMY_WORKSPACE", "ACADEMY_ROOT")}
        os.environ.pop("ACADEMY_WORKSPACE", None)
        os.environ["ACADEMY_ROOT"] = os.path.join(self.tmp, "academy")
        try:
            ws = ac.load_workspace()
            self.assertEqual(ws["_path"], os.path.join(self.tmp, "workspace.json").replace("\\", "/"))
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_bad_workspace(self):
        for text in ('{"instances": {}}',
                     '{"instances": {"Bad Name": {}}, "board": "b"}',
                     '{"instances": {"author@x": {"role": "expert", "home": "h", '
                     '"domains": ["d"]}}, "board": "b"}',
                     '{"instances": {"author@x": {"role": "author"}}, "board": "b"}'):
            p = self.write("ws.json", text)
            with self.assertRaises(ac.ConfigError):
                ac.load_workspace(p)


# ---------------------------------------------------------------------------
# Agents and permissions
# ---------------------------------------------------------------------------

class IdentityTests(unittest.TestCase):
    def test_variants(self):
        self.assertEqual(ac.agent_identity({"agent_type": "author:math-writer"}),
                         ("author", "math-writer"))
        self.assertEqual(ac.agent_identity({"subagent_type": "prover"}), ("", "prover"))
        self.assertEqual(ac.agent_identity({"agentType": " Expert:Librarian "}),
                         ("expert", "librarian"))
        self.assertEqual(ac.agent_identity({"subagentType": "a:b:clerk"}), ("a:b", "clerk"))
        self.assertEqual(ac.agent_identity('{"agent_type": "scientist:developer"}'),
                         ("scientist", "developer"))

    def test_precedence_and_human(self):
        ev = {"agent_type": "x:first", "subagent_type": "second"}
        self.assertEqual(ac.agent_identity(ev)[1], "first")
        self.assertEqual(ac.agent_identity({"agent_type": "  ", "agentType": "y"})[1], "y")
        self.assertEqual(ac.agent_identity({}), ("", ""))
        self.assertEqual(ac.agent_identity("not json"), ("", ""))
        self.assertEqual(ac.agent_identity([1, 2]), ("", ""))
        self.assertTrue(ac.is_human({"cwd": "x"}))

    def test_launched_agent_is_not_the_caller(self):
        ev = {"tool_name": "Task", "tool_input": {"subagent_type": "librarian"}}
        self.assertEqual(ac.agent_identity(ev), ("", ""))


class PermissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = ac.load_permissions(os.path.join(PLUGIN, "permissions.json"))

    def test_roster_matches_plan(self):
        ros = ac.roster(self.p)
        self.assertEqual(len(ros), 32)
        count = {}
        for plugin in self.p["roster"]:
            count[plugin] = len(self.p["roster"][plugin])
        self.assertEqual(count, {"academy": 5, "author": 6, "researcher": 7, "expert": 9,
                                 "scientist": 5})
        all_names = [a for v in self.p["roster"].values() for a in v]
        self.assertEqual(len(all_names), len(set(all_names)), "bare names must be unique")
        for g, names in self.p["groups"].items():
            for n in names:
                self.assertIn(n, ros, "group %s names unknown agent %s" % (g, n))

    def test_tools_listed(self):
        self.assertEqual(set(self.p["tools"]), {
            "claims_new", "claims_attach_evidence", "claims_propose_status",
            "claims_set_status", "queue_add", "tickets_create", "tickets_update",
            "packets_create", "packets_decide"})
        ros = ac.roster(self.p)
        for tool, spec in self.p["tools"].items():
            for n in spec.get("allow", []) + spec.get("deny", []):
                if not n.startswith("@"):
                    self.assertIn(n, ros, "%s names unknown agent %s" % (tool, n))

    def test_may_call(self):
        ok = lambda t, a: ac.may_call(self.p, t, a)[0]  # noqa: E731
        for tool in self.p["tools"]:
            self.assertTrue(ok(tool, ""), tool)
        self.assertTrue(ok("claims_set_status", "claim-keeper"))
        for a in ("rigor-reviewer", "prover", "review-chair", "experiment-reviewer"):
            self.assertFalse(ok("claims_set_status", a), a)
        self.assertTrue(ok("queue_add", "experimenter"))
        self.assertTrue(ok("queue_add", "developer"))
        self.assertFalse(ok("queue_add", "math-writer"))
        self.assertTrue(ok("claims_new", "prover"))
        self.assertTrue(ok("tickets_create", "prover"))
        self.assertTrue(ok("tickets_create", "math-writer"))
        for tool in self.p["tools"]:
            for grader in ("rigor-reviewer", "experiment-reviewer", "referee", "explainer",
                           "clerk"):
                self.assertFalse(ok(tool, grader), (tool, grader))
        self.assertFalse(ok("packets_decide", "concierge"))
        self.assertFalse(ok("tickets_create", "stranger"))
        self.assertTrue(ok("claims_show", "clerk"))

    def test_ticket_tables_mirror_the_lib(self):
        t = self.p["tickets"]
        table = {}
        for old, targets in t["transitions"].items():
            for new, who in targets.items():
                table[(old, new)] = tuple(who)
        self.assertEqual(table, ac.TRANSITIONS)
        self.assertEqual(set(t["transitions"]), set(ac.TICKET_STATUSES))
        self.assertEqual({k: tuple(v) for k, v in t["fields"].items()}, ac.TICKET_FIELDS)
        owned = [f for v in ac.TICKET_FIELDS.values() for f in v]
        self.assertEqual(sorted(owned), sorted(ac.TICKET_KEY_ORDER))


# ---------------------------------------------------------------------------
# Frontmatter
# ---------------------------------------------------------------------------

class FrontmatterTests(unittest.TestCase):
    def test_types(self):
        text = ("---\na: plain text\nb: 42\nc: -3\nd: 1.5\ne: true\nf: false\ng:\nh: ~\n"
                "i: null\nj: \"quoted: yes\"\nk: 'it''s'\nl: [x, \"y, z\", 3, null]\n"
                "m: []\nn: 2026-09-27\no: {runs: 2, max_model: opus}\np:\n  runs: 1\n"
                "  max_model: sonnet\nq:\n  - one\n  - 2\nr: a # comment\n"
                "s: \"has # hash\"\n---\nbody\n")
        meta, body = ac.read_frontmatter(text)
        self.assertEqual(meta, {
            "a": "plain text", "b": 42, "c": -3, "d": 1.5, "e": True, "f": False,
            "g": None, "h": None, "i": None, "j": "quoted: yes", "k": "it's",
            "l": ["x", "y, z", 3, None], "m": [], "n": "2026-09-27",
            "o": {"runs": 2, "max_model": "opus"}, "p": {"runs": 1, "max_model": "sonnet"},
            "q": ["one", 2], "r": "a", "s": "has # hash"})
        self.assertEqual(body, "body\n")

    def test_no_frontmatter_and_crlf(self):
        self.assertEqual(ac.read_frontmatter("# Title\n"), ({}, "# Title\n"))
        meta, body = ac.read_frontmatter("---\r\nid: T-0001\r\n---\r\nx\r\n")
        self.assertEqual(meta, {"id": "T-0001"})
        self.assertEqual(body, "x\n")
        meta, _ = ac.read_frontmatter("\ufeff---\nid: 1\n---\n")
        self.assertEqual(meta, {"id": 1})

    def test_errors(self):
        for bad in ("---\na: 1\n",                      # unclosed
                    "---\na: [x, [y]]\n---\n",          # nested
                    "---\na: 1\na: 2\n---\n",           # duplicate
                    "---\njust words\n---\n",           # not key: value
                    "---\n  a: 1\n---\n",               # stray indentation
                    "---\na: [x, y\n---\n",             # unterminated list
                    "---\na: \"open\n---\n",            # bad quote
                    "---\na:\n  b: [1]\n---\n"):        # nested under block map
            with self.assertRaises(ac.FrontmatterError, msg=bad):
                ac.read_frontmatter(bad)

    def test_hand_written_apostrophes(self):
        meta, _ = ac.read_frontmatter("---\na: it's fine # note\nb: [it's, x]\n"
                                      "c: say \"hi\" there\n---\n")
        self.assertEqual(meta, {"a": "it's fine", "b": ["it's", "x"],
                                "c": "say \"hi\" there"})

    def test_write_rejects_nesting(self):
        with self.assertRaises(ac.FrontmatterError):
            ac.write_frontmatter({"a": [[1]]})
        with self.assertRaises(ac.FrontmatterError):
            ac.write_frontmatter({"a": {"b": {"c": 1}}})
        with self.assertRaises(ac.FrontmatterError):
            ac.write_frontmatter({"bad key": 1})
        with self.assertRaises(ac.FrontmatterError):
            ac.write_frontmatter({"a": object()})

    def test_tricky_strings_round_trip(self):
        tricky = ["", " lead", "trail ", "a: b", "ends:", "#x", "a #b", "[x]", "{y}",
                  "-dash", "- item", "true", "False", "null", "~", "12", "-3", "1.5",
                  "it's", "say \"hi\"", "comma, here", "@at", "*star", "!bang", "|pipe",
                  ">gt", "%pct", "`tick`", "?q", "&amp", "π unicode", "back\\slash",
                  "line\nbreak", "tab\there", "paper:lem:x", "file:author@main/a b.tex",
                  "2026-09-27", "T-0001"]
        for s in tricky:
            meta = {"k": s, "l": [s, "x"], "m": {"v": s}}
            text = ac.write_frontmatter(meta, "")
            back, _ = ac.read_frontmatter(text)
            self.assertEqual(back, meta, repr(s))

    def test_canonical_round_trip(self):
        meta = {"id": "T-0003", "title": "A title", "refs": ["paper:lem:x", "T-0001"],
                "parent": None, "blocks": [], "budget": {"runs": 2, "max_model": "opus"},
                "empty": {}, "flag": True, "n": 7}
        text = ac.write_frontmatter(meta, "\n## Thread\n")
        self.assertEqual(ac.write_frontmatter(*ac.read_frontmatter(text)), text)
        self.assertIn("parent:\n", text)
        self.assertIn("refs: [paper:lem:x, T-0001]\n", text)
        self.assertIn("budget:\n  runs: 2\n  max_model: opus\n", text)
        back, _ = ac.read_frontmatter(text)
        self.assertEqual(back, meta)


# ---------------------------------------------------------------------------
# Files and ids
# ---------------------------------------------------------------------------

class FileTests(TempDir):
    def raw(self, path):
        with open(path, "rb") as fh:
            return fh.read()

    def test_atomic_write_lf_and_crlf(self):
        p = os.path.join(self.tmp, "sub", "a.md")
        ac.atomic_write(p, "one\r\ntwo\nthree")
        self.assertEqual(self.raw(p), b"one\ntwo\nthree")
        ac.atomic_write(p, "x\ny\n", newline="\r\n")
        self.assertEqual(self.raw(p), b"x\r\ny\r\n")
        ac.atomic_write(p, "\u03c0\n")
        self.assertEqual(self.raw(p), "\u03c0\n".encode("utf-8"))
        self.assertEqual(sorted(os.listdir(os.path.dirname(p))), ["a.md"])

    def test_allocate_sequential_and_counter(self):
        board = self.tmp
        self.assertEqual(ac.allocate_id(board, "ticket"), "T-0001")
        self.assertEqual(ac.allocate_id(board, "T"), "T-0002")
        self.assertEqual(ac.allocate_id(board, "packet"), "P-0001")
        self.assertEqual(read(os.path.join(board, ".ids", "next-ticket")), "3\n")
        self.assertFalse(os.path.exists(os.path.join(board, ".ids", "lock")))
        with self.assertRaises(ac.AcademyError):
            ac.allocate_id(board, "verdict")

    def test_allocate_never_reissues_ids_on_disk(self):
        self.write("author@main/T-0041-x.md", "")
        self.write("packets/expert@main/P-0009-y.md", "")
        self.write(".ids/next-ticket", "5\n")
        self.assertEqual(ac.allocate_id(self.tmp, "ticket"), "T-0042")
        self.assertEqual(ac.allocate_id(self.tmp, "packet"), "P-0010")
        # a corrupt counter falls back to the disk: P-0010 was allocated but never
        # written, so it may be reissued; nothing on disk ever is
        self.write(".ids/next-packet", "garbage")
        self.assertEqual(ac.allocate_id(self.tmp, "packet"), "P-0010")

    def test_wide_ids(self):
        self.write(".ids/next-ticket", "10000\n")
        self.assertEqual(ac.allocate_id(self.tmp, "ticket"), "T-10000")

    def test_concurrent_allocation_unique(self):
        got, errors = [], []

        def worker():
            try:
                for _ in range(5):
                    got.append(ac.allocate_id(self.tmp, "ticket"))
            except Exception as exc:        # pragma: no cover
                errors.append(exc)
        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(got), 40)
        self.assertEqual(len(set(got)), 40)
        self.assertEqual(sorted(got), ["T-%04d" % i for i in range(1, 41)])

    def test_lock_timeout_and_stale(self):
        lock = self.write(".ids/lock", "999 0\n")
        with self.assertRaises(ac.LockTimeout):
            with ac.IdLock(self.tmp, timeout=0.2):
                pass
        old = time.time() - ac.LOCK_STALE_SECONDS - 5
        os.utime(lock, (old, old))
        self.assertEqual(ac.allocate_id(self.tmp, "ticket"), "T-0001")
        self.assertFalse(os.path.exists(lock))


# ---------------------------------------------------------------------------
# Tickets
# ---------------------------------------------------------------------------

def protocol_example():
    text = read(os.path.join(REPO, "academy", "docs", "protocol.md"))
    blocks = [b for b in fenced(text, "markdown") if b.startswith("---\nid: T-0007")]
    assert len(blocks) == 1
    return blocks[0]


class TicketTests(TempDir):
    def test_budget_max_model_is_optional(self):
        # budget.md rule 6: the model comes from the agent file; budget.max_model is an
        # optional advisory note, and a budget of runs alone is valid.
        meta, body = ac.read_frontmatter(protocol_example())
        for budget in ({"runs": 2}, {"runs": 1, "max_model": "haiku"}):
            m = dict(meta, budget=budget)
            self.assertEqual(ac.validate_ticket(m, body), [], budget)

    def test_default_ticket_budget_is_runs_only(self):
        self.assertEqual(ac.CONFIG_DEFAULTS["budget"]["ticketDefault"], {"runs": 1})
        self.assertEqual(ac.default_ticket_budget(None), {"runs": 1})
        self.assertEqual(ac.default_ticket_budget({}), {"runs": 1})
        # a home's ticketDefault written before budget.md rule 6 dropped it still carries max_model: ignored
        cfg = {"budget": {"ticketDefault": {"runs": 2, "max_model": "opus"}}}
        self.assertEqual(ac.default_ticket_budget(cfg), {"runs": 2})
        self.assertEqual(ac.default_ticket_budget({"budget": {"ticketDefault": None}}),
                         {"runs": 1})

    def test_protocol_example_is_valid(self):
        meta, body = ac.read_frontmatter(protocol_example())
        self.assertEqual(ac.validate_ticket(meta, body), [])
        self.assertEqual(list(meta), [k for k in ac.TICKET_KEY_ORDER if k in meta])
        th = ac.thread_lines(body)
        self.assertEqual(len(th), 3)
        self.assertEqual(th[2][1], "expert@main/review-chair")
        self.assertIn("\nRun A dispatched", th[2][2])

    # -- #189: what a prove ticket asks to have proved
    def subject(self, title, refs, ask="", deliverable="d", ns="s1", kind="prove"):
        return ac.prove_subject({"kind": kind, "title": title, "refs": refs, "ask": ask,
                                 "deliverable": deliverable}, ns)

    def test_a_new_claim_is_asked_for_by_its_ref(self):
        inputs = ["s1:GEO-143", "s1:GEO-135", "bib:LMW16", "bib:EMM15"]
        t = "Register and prove: finitely many families of dark pairs"        # T-2772
        self.assertEqual(self.subject(t, ["new:s1"] + inputs), {"mode": "new", "ns": "s1"})
        self.assertEqual(self.subject(t, inputs + ["new:s1"]), {"mode": "new", "ns": "s1"})
        s = self.subject(t, inputs)
        self.assertEqual(s["mode"], "ambiguous")
        self.assertIn("new:s1", s["why"])                    # the message says what to write
        for refs, word in ((["new:s1", "new:s1"], "one subject"), (["new:flat"], "namespace s1"),
                           (["new:"], "is not new:<ns>"), (["new:s1:GEO-1"], "is not new:<ns>")):
            s = self.subject(t, refs)
            self.assertEqual(s["mode"], "ambiguous", refs)
            self.assertIn(word, s["why"])

    def test_an_existing_claim_comes_first_and_the_title_settles_several(self):
        for title, refs in (("Prove s1:GEO-3", ["s1:GEO-3"]), ("Close the gap", ["s1:GEO-3"]),
                            ("Repair GEO-3 step 2", ["s1:GEO-3", "s1:GEO-9"]),
                            ("Repair defn:double", ["paper:defn:double", "file:e@t/r/A.md"]),
                            ("Repair GEO-3 and GEO-9", ["s1:GEO-3", "s1:GEO-9"]),
                            ("Close the gap", ["GEO-3", "T-0009"])):
            self.assertEqual(self.subject(title, refs), {"mode": "claim", "claim": refs[0]}, title)
        # said of claims that exist
        self.assertEqual(self.subject("Close the gap", ["s1:GEO-3"],
                                      ask="Use the registered statement; add a new statement line")["mode"], "claim")
        self.assertEqual(self.subject("Prove s1:GEO-3", ["s1:GEO-3"],
                                      ask="Split off a new claim if needed")["mode"], "claim")

    def test_a_subject_that_would_be_guessed_is_ambiguous(self):
        for title, refs, ask in (
                ("Unmarked-periodic implies marked-periodic", ["s1:GEO-3", "s1:GEO-9"], ""),      # T-1145
                ("A shorter route for s1:GEO-9", ["s1:GEO-3", "s1:GEO-9"], ""),                   # T-1540
                ("Repair GEO-33", ["s1:GEO-3", "s1:GEO-9"], ""),                                  # no prefix match
                ("Write OPEN-28 Note 5 up as a claim", ["s1:OPEN-28"], "Register it and prove it"),   # T-1200
                ("A corollary", ["s1:GEO-3"], "Register the corollary and prove it"),
                ("A corollary", ["s1:GEO-3"], "Prove it as a new s1 claim")):
            s = self.subject(title, refs, ask)
            self.assertEqual(s["mode"], "ambiguous", title)
            self.assertIn("put it first in refs", s["why"])
        self.assertEqual(self.subject("Prove it", ["bib:K"])["mode"], "none")
        self.assertIsNone(self.subject("Register it", [], kind="research"))

    def test_a_title_naming_another_claim_than_the_one_ref_is_not_guessed(self):
        """Review of 9bb6636: T-0540 ("Repair flat:CHASE-1 step (3)", its one claim ref
        paper:lem:illumination-chase) is read as the ref, the claim the title does not name."""
        for title, refs in (("Repair flat:CHASE-1 step (3)", ["T-0529", "paper:lem:illumination-chase"]),
                            ("Prove s1:GEO-150", ["s1:GEO-143"])):
            self.assertEqual(self.subject(title, refs)["mode"], "ambiguous", title)

    def test_new_claim_in_the_ask_takes_no_subject_from_the_refs(self):
        """Issue #189's words: an ask that says "new claim" takes no subject from the refs,
        also when the title names the context claim."""
        s = self.subject("Corrected LMW16 Theorem 10 (see GEO-143)", ["s1:GEO-143"],
                         ask="State it as a new claim and prove it.")
        self.assertEqual(s["mode"], "ambiguous")

    def test_the_title_wins_over_the_order_of_the_refs(self):
        for title, refs in (("Prove GEO-135 (needed by GEO-143)", ["s1:GEO-143"]),
                            ("Prove GEO-150 from GEO-143", ["s1:GEO-143", "s1:GEO-135"]),
                            ("Repair flat:periodic-x", ["s1:GEO-143"])):
            s = self.subject(title, refs)
            self.assertEqual(s["mode"], "ambiguous", title)
            self.assertIn("refs do not hold", s["why"])
        # what a title may name beside its claim, or is no claim id
        for title in ("Prove GEO-143 (needed by GEO-150)", "Close the T-0493 gap", "The DIR-3 step for bib:LMW16",
                      "Close the gap (lem:unfold)", "The AW-type bound"):
            self.assertEqual(self.subject(title, ["s1:GEO-143"])["mode"], "claim", title)

    def test_asking_for_a_new_claim_in_words(self):
        for ask in ("Registering one claim for the corrected theorem.", "Add a claim for it and prove it.",
                    "State the corrected Theorem 10(ii) as a claim and prove it.",
                    "Deliver as a notebook object bearing on GEO-143.",           # T-0503
                    "Notebook object for the convention lemma.",                    # T-0520
                    "Write the candidate object for the second bullet.",            # T-0497
                    "Not only repair it, register the new form.", "No proof exists, so add a claim."):
            for title in ("Prove GEO-143", "The corrected theorem"):
                for kw in ({"ask": ask}, {"deliverable": ask}):
                    s = self.subject(title, ["s1:GEO-143"], **kw)
                    self.assertEqual(s["mode"], "ambiguous", ask)
                    self.assertIn("asks for a new claim", s["why"])
                    self.assertIn("reword", s["why"])           # and how, when it wants none
            self.assertEqual(self.subject("x", ["new:s1", "s1:GEO-143"], ask=ask)["mode"], "new", ask)
        for ask in ("Repair step 3. Do not register new claims.", "Repair it without a new claim.",
                    "Don't add a claim.", "Use the registered claim.", "A proof, as a proof object.",
                    "If needed, state it as a new claim.", "The G+ piece stated as its own claim-level step."):
            self.assertEqual(self.subject("Repair GEO-143", ["s1:GEO-143"], ask=ask)["mode"], "claim", ask)

    def test_a_ref_that_is_only_where_the_step_stands(self):
        ask = "Justify the step in the proof of s1:GEO-143 that cites Wr14."       # T-0069
        self.assertEqual(self.subject("Rational equations", ["s1:GEO-143"], ask=ask)["mode"], "ambiguous")
        self.assertEqual(self.subject("Repair GEO-143", ["s1:GEO-143"], ask=ask)["mode"], "claim")

    def test_an_item_ref_is_named_by_its_claim(self):
        refs = ["s1:GEO-143#C2", "s1:GEO-135"]
        for title in ("Repair s1:GEO-143", "Repair GEO-143 item C2"):
            self.assertEqual(self.subject(title, refs), {"mode": "claim", "claim": "s1:GEO-143#C2"}, title)
        self.assertEqual(self.subject("Repair GEO-135", refs)["mode"], "ambiguous")

    # -- #198, #201: what is no request, what is one after all
    def test_a_file_or_paper_before_the_claim_is_no_claim(self):
        for other in ("file:e@t/r/A.md", "arxiv:2101.00001", "doi:10.1/x", "bib:LMW16"):
            self.assertEqual(self.subject("Prove GEO-3", [other, "s1:GEO-3"]),
                             {"mode": "claim", "claim": "s1:GEO-3"}, other)

    def test_the_claim_that_uses_the_wanted_one_is_not_the_subject(self):
        for title in ("Prove GEO-135 (needed by GEO-143)", "Prove GEO-135, needed by GEO-143",
                      "Prove GEO-135, an input of GEO-143"):                      # T-1583's shape
            s = self.subject(title, ["s1:GEO-143", "s1:GEO-135"])
            self.assertEqual(s["mode"], "ambiguous", title)
            self.assertIn("the title asks for s1:GEO-135", s["why"])
            self.assertEqual(self.subject(title, ["s1:GEO-135", "s1:GEO-143"])["claim"], "s1:GEO-135")

        title = "Prove flat:FND-33 and write attempt-4 of flat:finite-fibre"      # T-1583
        self.assertEqual(self.subject(title, ["flat:finite-fibre", "flat:FND-33"], ns="flat")["mode"], "ambiguous")
        self.assertEqual(self.subject("Bookkeeping: add GEO-135 to the GEO-143 proof",
                                      ["s1:GEO-143", "s1:GEO-135"])["mode"], "claim")          # T-2698

    def test_a_denial_or_condition_of_something_else_hides_no_request(self):
        for ask in ("Prove the theorem not covered by GEO-143 as a new claim.",
                    "State it as a new claim, and where needed add lemmas.",
                    "Where needed, add lemmas and state it as a new claim.",
                    "State and prove a corollary of GEO-143.", "Prove a corollary of GEO-143.",
                    "Prove it as a separate lemma.", "Return its own claim id.",
                    "State it as a remark or a new claim.",
                    "Either as a new claim or as a separate claim of flat.",
                    "Do not touch GEO-143 but state the bound as a new claim."):
            for title in ("The corrected theorem", "A corollary of GEO-143"):
                s = self.subject(title, ["s1:GEO-143"], ask=ask)
                self.assertEqual(s["mode"], "ambiguous", (title, ask))
                self.assertIn("asks for a new claim", s["why"])

    def test_a_verb_of_use_that_only_says_which_statement(self):
        """#203: "GEO-143 treats as obvious" is the estimate's relative clause, with or without
        its "that": the verb has its own "as", and "as a claim" goes with the asking."""
        for ask in ("Promote the estimate GEO-143 treats as obvious as a claim.",
                    "Promote the estimate that GEO-143 treats as obvious as a claim.",
                    "Write up the bound GEO-143 takes there as known as a claim.",
                    "Promote the estimate GEO-143 uses in step 3 as a claim."):
            s = self.subject("The estimate behind GEO-143", ["s1:GEO-143"], ask=ask)
            self.assertEqual(s["mode"], "ambiguous", ask)
            self.assertIn("asks for a new claim", s["why"])
        for ask in ("Step 3 treats it as obvious, as a claim without proof.",
                    "The bound is treated as obvious as a claim in step 3."):
            self.assertEqual(self.subject("Repair GEO-143", ["s1:GEO-143"], ask=ask)["mode"], "claim", ask)

    def test_words_said_of_a_claim_that_exists(self):
        for ask in ("Give a new proof of claim 2.", "Agree on the new wording of claim 1.",
                    "Add the hypothesis to claim C2.", "Correct the register entry.",
                    "The register says it is open.", "Step 3 uses connectivity as a claim without proof.",
                    "Do not state the bound as a claim.", "Never register it.",
                    "A new attempt on s1:GEO-143 or a new object.",                        # T-1373
                    "Either a proof as a separate claim or a decision to leave it.",       # T-1088
                    "Split the clause off as its own lemma.",                              # T-0513
                    "Close step 2.\nThe run says: register the bound as a new claim."):
            self.assertEqual(self.subject("Repair GEO-143", ["s1:GEO-143"], ask=ask)["mode"], "claim", ask)

    def test_what_a_title_may_name_before_its_claim(self):
        for title in ("The SL-2 orbit in GEO-143", "Under PA-6, prove GEO-143",
                      "Use DEF-4 in s1:GEO-143", "SL-2 orbits"):
            self.assertEqual(self.subject(title, ["s1:GEO-143"])["mode"], "claim", title)
        self.assertEqual(self.subject("Repair DEF-4", ["s1:GEO-143"])["mode"], "ambiguous")
        t = "Repair flat:CHASE-1"
        self.assertEqual(self.subject(t, ["CHASE-1"], ns="flat")["mode"], "claim")
        self.assertEqual(self.subject(t, ["CHASE-1"], ns=None)["mode"], "claim")
        self.assertEqual(self.subject(t, ["CHASE-1"], ns="s1")["mode"], "ambiguous")
        for i in ("s1:GA-2T′", "s1:GA-CT′"):
            self.assertEqual(self.subject("Prove " + i, [i]), {"mode": "claim", "claim": i})
            self.assertEqual(self.subject("Prove " + i, [i[:-1]])["mode"], "ambiguous")

    def test_validate_catches(self):
        meta, body = ac.read_frontmatter(protocol_example())
        cases = [
            ({"status": "blocked"}, "needs waiting_on"),
            ({"waiting_on": ["T-0001"]}, "waiting_on must be empty"),
            ({"status": "delivered"}, "needs result"),
            ({"kind": "chat"}, "kind"),
            ({"to": "bob"}, "to must be"),
            ({"id": "T-7"}, "id must look like"),
            ({"priority": "urgent"}, "priority"),
            ({"budget": {"runs": 0, "max_model": "opus"}}, "budget.runs"),
            ({"budget": {"runs": 1, "max_model": "gpt"}}, "budget.max_model"),
            ({"budget": "lots"}, "budget must be"),
            ({"extra": 1}, "unknown field extra"),
            ({"created": "27/09/2026"}, "created"),
            ({"parent": "P-0001"}, "parent"),
            ({"blocks": ["x"]}, "blocks entry"),
            ({"packets": ["T-0001"]}, "packets entry"),
            ({"refs": "paper:x"}, "refs must be a list"),
            ({"ask": ""}, "missing ask"),
        ]
        for patch, needle in cases:
            m = dict(meta)
            m.update(patch)
            probs = ac.validate_ticket(m, body)
            self.assertTrue(any(needle in p for p in probs), (patch, probs))
        self.assertIn("missing '## Thread' section",
                      ac.validate_ticket(meta, "## Ask\n\nx\n"))
        probs = ac.validate_ticket(meta, body + "- 2026-09-28 Bob Smith: hi\n")
        self.assertTrue(any("malformed thread line" in p for p in probs))
        probs = ac.validate_ticket(meta, body + "- 2026-09-28 bob: hi\n")
        self.assertTrue(any("bad speaker" in p for p in probs))

    def test_transitions(self):
        ok = lambda o, n, p, h=False: ac.can_transition(o, n, p, h)[0]  # noqa: E731
        self.assertTrue(ok("open", "accepted", {"receiver"}))
        self.assertFalse(ok("open", "accepted", {"sender"}))
        self.assertTrue(ok("open", "cancelled", {"sender"}))
        self.assertFalse(ok("open", "cancelled", {"receiver"}))
        self.assertTrue(ok("delivered", "closed", {"sender"}))
        self.assertFalse(ok("delivered", "closed", {"receiver"}))
        self.assertTrue(ok("delivered", "in-progress", {"sender"}))
        self.assertFalse(ok("open", "delivered", {"receiver", "sender"}))
        self.assertFalse(ok("closed", "open", {"sender", "receiver"}))
        self.assertTrue(ok("closed", "open", set(), True))
        self.assertTrue(ok("open", "delivered", set(), True))
        self.assertFalse(ok("open", "done", set(), True))
        self.assertTrue(ok("open", "open", set()))
        for term in ac.TERMINAL:
            self.assertFalse(any(o == term for o, _ in ac.TRANSITIONS))

    def test_the_receiver_releases_or_rejects_a_started_ticket_directly(self):
        # #123: in-progress -> accepted (20 refusals since 2026-11-14, inbox-clerk and
        # review-clerk putting back a ticket they started) and in-progress -> rejected are
        # one direct step each, the receiver's; the sender's rights are unchanged
        ok = lambda o, n, p: ac.can_transition(o, n, p)[0]  # noqa: E731
        for new in ("accepted", "rejected"):
            self.assertTrue(ok("in-progress", new, {"receiver"}), new)
            self.assertFalse(ok("in-progress", new, {"sender"}), new)
            self.assertFalse(ok("in-progress", new, set()), new)
        self.assertEqual(["accepted", "blocked", "delivered", "partial", "rejected"],
                         ac.allowed_moves("in-progress", {"receiver"}))
        self.assertEqual(["cancelled"], ac.allowed_moves("in-progress", {"sender"}))
        self.assertFalse(ac.reason_needed("in-progress", "accepted"))
        self.assertTrue(ac.reason_needed("in-progress", "rejected"))

    def test_no_refusal_routes_through_blocked(self):
        # blocked needs waiting_on or a dead route of its own: a hint "go through blocked"
        # sent the clerks into a second refusal (#123)
        for old in ac.TICKET_STATUSES:
            for new in ac.TICKET_STATUSES:
                route = ac.transition_route(old, new)
                if route:
                    self.assertNotIn("blocked", route[1:-1], (old, new, route))

    def test_transition_refusal_names_the_route(self):
        self.assertEqual(ac.transition_route("open", "delivered"),
                         ["open", "accepted", "in-progress", "delivered"])
        self.assertIsNone(ac.transition_route("closed", "open"))
        ok, why = ac.can_transition("open", "delivered", {"receiver"})
        self.assertFalse(ok)
        self.assertIn("open -> accepted -> in-progress -> delivered", why)

    def test_parties_and_fields(self):
        meta = {"from": "author@main", "to": "expert@main"}
        self.assertEqual(ac.parties(meta, "author@main"), {"sender"})
        self.assertEqual(ac.parties(meta, "expert@main"), {"receiver"})
        self.assertEqual(ac.parties(meta, "scientist@main"), set())
        self.assertEqual(ac.parties({"from": "a@x", "to": "a@x"}, "a@x"),
                         {"sender", "receiver"})
        self.assertIn("ask", ac.editable_fields({"sender"}))
        self.assertNotIn("result", ac.editable_fields({"sender"}))
        self.assertIn("result", ac.editable_fields({"receiver"}))
        self.assertNotIn("to", ac.editable_fields({"sender", "receiver"}))
        self.assertIn("to", ac.editable_fields(set(), human=True))

    def test_slug_and_names(self):
        self.assertEqual(ac.slugify("Check Lemma 4.2 — really?"), "check-lemma-4-2-really")
        self.assertEqual(ac.slugify("!!!"), "ticket")
        self.assertEqual(len(ac.slugify("x" * 100)), 40)
        self.assertFalse(ac.slugify("a" * 39 + " b").endswith("-"))
        self.assertEqual(ac.ticket_filename("T-0007", "Hi there"), "T-0007-hi-there.md")
        self.assertEqual(ac.packet_filename("P-0001", ""), "P-0001-packet.md")
        self.assertEqual(ac.format_who("human", "concierge"), "human")
        self.assertEqual(ac.format_who("author@main", "math-writer"), "author@main/math-writer")
        self.assertEqual(ac.format_who("author@main"), "author@main")

    def test_find(self):
        p = self.write("expert@main/T-0007-check.md", "x")
        self.write("expert@main/T-00070-other.md", "x")
        q = self.write("packets/author@main/P-0003-z.md", "x")
        self.assertEqual(os.path.normcase(ac.find_ticket(self.tmp, "T-0007")),
                         os.path.normcase(p))
        self.assertEqual(os.path.normcase(ac.find_packet(self.tmp, "P-0003")),
                         os.path.normcase(q))
        self.assertIsNone(ac.find_ticket(self.tmp, "T-0008"))

    def test_a_packet_id_naming_two_files_is_refused_not_guessed(self):
        """#90: P-0360 and its twin from a parallel branch; record wrote into the first."""
        p1 = self.write("packets/expert@main/P-0360-verify-lem-x.md", "x")
        p2 = self.write("packets/author@x/P-0360-ruling-lem-y.md", "y")
        with self.assertRaises(ac.AcademyError) as cm:
            ac.find_packet(self.tmp, "P-0360")
        self.assertIn("expert@main/P-0360-verify-lem-x.md", str(cm.exception))
        self.assertIn("P-0360@", str(cm.exception))
        self.assertEqual(os.path.normcase(ac.find_packet(self.tmp, "P-0360@author@x")),
                         os.path.normcase(p2))
        self.assertEqual(os.path.normcase(ac.find_packet(self.tmp, "P-0360@verify-lem-x")),
                         os.path.normcase(p1))
        self.assertIsNone(ac.find_packet(self.tmp, "P-0360@nowhere"))

    def test_new_ticket_and_thread(self):
        meta = {"updated": "2026-09-27", "id": "T-0001", "title": "Test a generalization",
                "kind": "test", "from": "researcher@alpha", "to": "scientist@main",
                "status": "open", "priority": "normal",
                "ask": "Test nb:G-3 on its falsifier first.",
                "deliverable": "An experiment report packet.",
                "refs": ["nb:G-3", "lab:ew-check"], "parent": "T-0000",
                "budget": {"runs": 1, "max_model": "sonnet"}, "created": "2026-09-27"}
        text = ac.new_ticket(meta)
        m, body = ac.read_frontmatter(text)
        self.assertEqual(list(m)[0], "id")
        self.assertEqual(ac.validate_ticket(m, body), [])
        self.assertEqual(ac.thread_lines(body), [])
        b1 = ac.append_thread(body, "researcher@alpha/prover", "opened", "2026-09-27")
        b2 = ac.append_thread(b1, "scientist@main/experimenter", "status open -> accepted\n"
                              "falsifier first", "2026-09-28")
        self.assertEqual(ac.thread_lines(b2), [
            ("2026-09-27", "researcher@alpha/prover", "opened"),
            ("2026-09-28", "scientist@main/experimenter",
             "status open -> accepted\nfalsifier first")])
        self.assertIn("\n  falsifier first\n", b2)
        self.assertTrue(b2.endswith("\n"))
        self.assertEqual(ac.validate_ticket(m, b2), [])
        self.assertTrue(ac.thread_is_append_only(b1, b2))
        self.assertFalse(ac.thread_is_append_only(b2, b1))
        tampered = b2.replace("opened", "edited")
        self.assertFalse(ac.thread_is_append_only(b2, tampered))
        with self.assertRaises(ac.AcademyError):
            ac.append_thread(body, "Bob Smith", "x")

    def test_append_thread_creates_section_and_keeps_later_sections(self):
        b = ac.append_thread("## Ask\n\nx\n", "human", "hello", "2026-09-27")
        self.assertTrue(b.endswith("## Thread\n\n- 2026-09-27 human: hello\n"))
        weird = "## Thread\n\n- 2026-09-27 human: a\n\n## Later\n\ntext\n"
        out = ac.append_thread(weird, "human", "b", "2026-09-28")
        self.assertIn("- 2026-09-27 human: a\n- 2026-09-28 human: b\n\n## Later", out)


# ---------------------------------------------------------------------------
# Packets
# ---------------------------------------------------------------------------

def packet_doc_example():
    text = read(os.path.join(REPO, "academy", "docs", "packet-template.md"))
    blocks = [b for b in fenced(text, "markdown") if b.startswith("---\npacket: P-0012")]
    assert len(blocks) == 1
    return blocks[0]


class PacketTests(unittest.TestCase):
    def test_template_shape(self):
        meta, body = ac.read_frontmatter(read(os.path.join(PLUGIN, "templates", "packet.md")))
        self.assertEqual(tuple(meta), ac.PACKET_KEY_ORDER)
        heads = [ln for ln in body.split("\n") if ln.startswith("## ")]
        self.assertEqual(tuple(heads), ac.PACKET_SECTIONS)
        probs = ac.validate_packet(meta, body)
        # the template's placeholders are the only problems
        self.assertEqual([p for p in probs if "packet must" not in p], [])

    def test_doc_example_valid_and_decided(self):
        meta, body = ac.read_frontmatter(packet_doc_example())
        self.assertEqual(ac.validate_packet(meta, body), [])
        asked = ac.packet_decisions(body)
        self.assertEqual(list(asked), [1])
        self.assertEqual(sorted(asked[1]["options"]), ["a", "b"])
        self.assertTrue(asked[1]["recommendation"].startswith("(a)"))
        self.assertEqual(ac.packet_answers(body)[1][0], "(a)")
        self.assertTrue(ac.packet_is_decided(body))

    def test_record_decision(self):
        meta, body = ac.read_frontmatter(packet_doc_example())
        body = body.split("## Decision\n")[0] + "## Decision\n"
        self.assertFalse(ac.packet_is_decided(body))
        b1 = ac.record_decision(body, 1, "b", "wait for 1.3", date="2026-09-29")
        self.assertIn("- D1: (b) | 2026-09-29 | human | wait for 1.3\n", b1)
        self.assertTrue(ac.packet_is_decided(b1))
        b2 = ac.record_decision(b1, 1, "other", "ask Bo", date="2026-09-30")
        self.assertEqual(ac.packet_answers(b2)[1], ("other", "2026-09-30", "human",
                                                    "ask Bo"))
        self.assertEqual(ac.validate_packet(meta, b2), [])
        for bad in ((1, "e", ""), (1, "other", " "), (1, "ack", ""), (0, "a", "")):
            with self.assertRaises(ac.AcademyError):
                ac.record_decision(body, *bad)

    def test_informational_packet(self):
        meta, body = ac.read_frontmatter(packet_doc_example())
        head, rest = body.split("## Decisions needed\n")
        tail = rest[rest.index("## Machine notes"):]
        info = head + "## Decisions needed\n\nNone.\n\n" + tail.split("## Decision\n")[0] \
            + "## Decision\n"
        self.assertEqual(ac.validate_packet(meta, info), [])
        self.assertFalse(ac.packet_is_decided(info))
        acked = ac.record_decision(info, 0, "ack", date="2026-09-29")
        self.assertIn("- D0: ack | 2026-09-29 | human\n", acked)
        self.assertTrue(ac.packet_is_decided(acked))

    def test_validate_packet_catches(self):
        meta, body = ac.read_frontmatter(packet_doc_example())
        for patch, needle in (({"kind": "memo"}, "kind"), ({"state": "done"}, "state"),
                              ({"status_proposed": "true"}, "status_proposed"),
                              ({"ticket": "P-1"}, "ticket"), ({"by": "Ada"}, "by"),
                              ({"instance": "human"}, "instance"),
                              ({"extra": 1}, "unknown field")):
            m = dict(meta)
            m.update(patch)
            self.assertTrue(any(needle in p for p in ac.validate_packet(m, body)), patch)
        cases = [
            (body.replace("## Evidence", "## Proof"), "missing section '## Evidence'"),
            (body.replace("## Summary\n", "## Summary\n\n1\n2\n3\n"), "more than three"),
            (body.replace("### D1.", "### D2."), "without gaps"),
            (body.replace("- (b) Wait", "- Wait"), "2-4 options"),
            (body.replace("- Recommendation:", "- Rec:"), "Recommendation"),
            (body.replace("- D1: (a) |", "- D1: yes |"), "malformed decision line"),
            (body + "\n## Appendix\n", "extra sections"),
            (body.replace("## Decisions needed\n", "## Decisions needed\n\nmaybe\n", 1)
             .replace("### D1.", "#### D1."), "'None.' or D1"),
        ]
        for text, needle in cases:
            probs = ac.validate_packet(meta, text)
            self.assertTrue(any(needle in p for p in probs), (needle, probs))
        extra = body.replace("## Decisions needed", "## Conclusion\n\nsupports\n\n"
                             "## Decisions needed")
        self.assertEqual(ac.validate_packet(meta, extra), [])

    def test_a_note_line_in_the_decision_section_is_not_a_problem(self):
        meta, body = ac.read_frontmatter(packet_doc_example())
        self.assertEqual([], ac.validate_packet(meta, body))
        note = "\n_Renumbered 2026-11-13 from P-0308 (ID collision with a packet on main)._\n"
        noted = body.rstrip("\n") + "\n" + note
        self.assertEqual([], ac.validate_packet(meta, noted))
        self.assertEqual(ac.packet_answers(body), ac.packet_answers(noted))     # answers nothing
        self.assertEqual(ac.packet_decisions(body), ac.packet_decisions(noted))
        for bad in ("Renumbered from P-0308.", "_half a note", "- _a list item_", "__"):
            probs = ac.validate_packet(meta, body.rstrip("\n") + "\n\n" + bad + "\n")
            self.assertTrue(any("malformed decision line" in p for p in probs), bad)


# ---------------------------------------------------------------------------
# Hook I/O
# ---------------------------------------------------------------------------

class HookIOTests(unittest.TestCase):
    def test_read_event(self):
        self.assertEqual(ac.read_event(io.StringIO('{"cwd": "x"}')), {"cwd": "x"})
        self.assertEqual(ac.read_event(io.StringIO("")), {})
        self.assertEqual(ac.read_event(io.StringIO("[1]")), {})
        self.assertEqual(ac.read_event(io.StringIO("{oops")), {})
        self.assertEqual(ac.read_event(io.BytesIO(b'{"a": 1}')), {"a": 1})

    def test_emitters(self):
        out = io.StringIO()
        self.assertEqual(ac.emit_permission("deny", "no", out), 0)
        self.assertEqual(json.loads(out.getvalue()), {"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": "no"}})
        out = io.StringIO()
        ac.emit_permission("allow", stream=out)
        self.assertNotIn("permissionDecisionReason", out.getvalue())
        with self.assertRaises(ValueError):
            ac.emit_permission("maybe")
        out = io.StringIO()
        ac.emit_context("SessionStart", "3 tickets", out)
        self.assertEqual(json.loads(out.getvalue())["hookSpecificOutput"],
                         {"hookEventName": "SessionStart", "additionalContext": "3 tickets"})
        out = io.StringIO()
        ac.emit_block("build failed", out)
        self.assertEqual(json.loads(out.getvalue()), {"decision": "block",
                                                      "reason": "build failed"})

    def test_event_accessors(self):
        ev = {"tool_name": "mcp__academy__tickets_create",
              "tool_input": {"file_path": "a.tex", "command": "git commit -m x"}}
        self.assertEqual(ac.tool_name(ev), "mcp__academy__tickets_create")
        self.assertEqual(ac.mcp_tool(ev), "tickets_create")
        self.assertEqual(ac.mcp_tool({"tool_name": "mcp__plugin_academy_academy__claims_new"}),
                         "claims_new")
        self.assertEqual(ac.mcp_tool({"tool_name": "mcp__other__claims_new"}), "")
        self.assertEqual(ac.mcp_tool({"tool_name": "Bash"}), "")
        self.assertEqual(ac.edited_path(ev), "a.tex")
        self.assertEqual(ac.edited_path({"tool_input": {"notebook_path": "n.ipynb"}}),
                         "n.ipynb")
        self.assertIsNone(ac.edited_path({"tool_input": "x"}))
        self.assertEqual(ac.shell_command(ev), "git commit -m x")
        self.assertEqual(ac.shell_command({}), "")
        self.assertEqual(ac.event_cwd({"cwd": "/definitely/not/here"}), os.getcwd())

    def test_is_git_commit(self):
        yes = ["git commit -m x", "cd a && git -C . commit", "git.exe commit -m x",
               "& git commit -m 'x'", "Set-Location x; git commit -F msg.txt",
               "git add .\ngit commit -m y", "git log --grep commit"]
        no = ["git status", "echo commit", "git add . ; echo commit", "gitk", ""]
        for c in yes:
            self.assertTrue(ac.is_git_commit(c), c)
        for c in no:
            self.assertFalse(ac.is_git_commit(c), c)



class ShellParserTests(unittest.TestCase):
    """The shared commit-target parser (author and scientist gates vendor it)."""
    base = r"C:\Work\Math\paper" if os.name == "nt" else "/work/paper"

    def t(self, cmd):
        return [os.path.normcase(d) for d in ac.commit_targets_or_cwd(cmd, self.base)]

    def at(self, *parts):
        return os.path.normcase(os.path.normpath(os.path.join(self.base, *parts)))

    def test_cd_git_C_and_work_tree(self):
        self.assertEqual(self.t("cd ../lab && git commit -m x"), [self.at("..", "lab")])
        self.assertEqual(self.t("git -C ../lab commit"), [self.at("..", "lab")])
        self.assertEqual(self.t("git --work-tree=../lab commit"), [self.at("..", "lab")])

    @unittest.skipUnless(os.name == "nt", "Git Bash drive paths are a Windows form")
    def test_git_bash_drive(self):
        self.assertEqual(self.t("cd /c/Work/Math/SciLab && git commit -m x"),
                         [os.path.normcase(r"C:\Work\Math\SciLab")])

    def test_heredoc_and_nested_shell(self):
        self.assertEqual(self.t("git commit -F - <<EOF\ncd x\ngit commit\nEOF"),
                         [self.at()])
        self.assertEqual(self.t('bash -c "cd ../lab && git commit"'), [self.at("..", "lab")])

    def test_parse_failure_falls_back(self):
        with self.assertRaises(ac.ShellParseFailure):
            ac.commit_targets('git commit -m "x', self.base)
        self.assertEqual(self.t('git commit -m "x'), [self.at()])
        self.assertEqual(self.t('echo "x'), [])


EDGE_PERMS = {
    "roster": {}, "tools": {},
    "tickets": {"edges": {
        "chain": ["author", "expert", "researcher", "scientist"],
        "maxHops": 3,
        "liaisons": {
            "author->expert": ["main", "math-writer", "notation-auditor", "figure-maker"],
            "expert->author": ["librarian", "review-chair", "research-intake", "paper-liaison"],
            "expert->researcher": ["research-intake", "review-chair"],
            "researcher->expert": ["main", "lead-researcher", "prover", "lit-request"],
            "researcher->scientist": ["main", "lead-researcher", "experiment-spec"],
            "scientist->researcher": ["main", "experimenter"]},
        "exempt": ["claim-keeper", "usage-analyst", "concierge"]}}}


class RelayTurnaroundTests(unittest.TestCase):
    """The hop limit counts only the ancestors travelling the same way along the chain
    as the ticket being filed: a reply going back toward the origin starts a fresh
    count. The shapes are the real refusals of T-1722 and T-1595 (and T-0961)."""

    CHAIN = EDGE_PERMS["tickets"]["edges"]["chain"]

    def setUp(self):
        self.board = tempfile.mkdtemp(prefix="turnaround-")
        self.addCleanup(shutil.rmtree, self.board, True)

    def put(self, tid, frm, to, parent, final_to):
        meta = {"id": tid, "title": "t", "kind": "research", "from": frm, "to": to,
                "status": "open", "ask": "a", "deliverable": "d", "priority": "normal",
                "budget": {"runs": 1}, "created": "2026-11-20", "updated": "2026-11-20",
                "parent": parent, "final_to": final_to}
        os.makedirs(os.path.join(self.board, to), exist_ok=True)
        ac.atomic_write(os.path.join(self.board, to, ac.ticket_filename(tid, "t")),
                        ac.new_ticket(meta))

    def depth(self, parent, frm, to, final_to):
        return ac.relay_depth(self.board, parent, frm=frm, to=to, final_to=final_to,
                              chain=self.CHAIN)

    def allowed(self, parent, frm, to, agent, final_to):
        return ac.ticket_edge_allowed(frm, to, agent, EDGE_PERMS, final_to=final_to,
                                      depth=self.depth(parent, frm, to, final_to))

    def test_relay_direction(self):
        d = ac.relay_direction
        self.assertEqual(d("author@main", "expert@main", "researcher"), 1)
        self.assertEqual(d("expert@main", "researcher@s1", "researcher"), 1)
        self.assertEqual(d("researcher@s1", "expert@main", "author"), -1)
        self.assertEqual(d("expert@main", "author@main", "author@main"), -1)   # an instance
        self.assertEqual(d("human", "expert@main", "researcher"), 1)       # to -> final_to
        self.assertEqual(d("human", "expert@main", "expert"), 0)           # unknown
        self.assertEqual(d("researcher@s1", "scientist@main", "scientist", self.CHAIN), 1)

    def test_t1722_reply_under_an_outbound_chain_is_a_fresh_count(self):
        # T-1239 author->expert, T-1240 expert->researcher (both final_to researcher),
        # T-1722 researcher->expert final_to author: the Expert's child to the Author
        # was the 4th hop under the old count
        self.put("T-1239", "author@main", "expert@main", None, "researcher")
        self.put("T-1240", "expert@main", "researcher@s1", "T-1239", "researcher")
        self.put("T-1722", "researcher@s1", "expert@main", "T-1240", "author")
        self.assertEqual(self.depth("T-1240", "researcher@s1", "expert@main", "author"), 0)
        self.assertEqual(self.depth("T-1722", "expert@main", "author@main", "author"), 1)
        ok, why = self.allowed("T-1722", "expert@main", "author@main", "paper-liaison", "author")
        self.assertTrue(ok, why)
        # a caller that does not say which way the new ticket goes counts as before
        self.assertEqual(ac.relay_depth(self.board, "T-1722"), 3)

    def test_t1595_shape_with_instance_final_to(self):
        self.put("T-1442", "author@main", "expert@main", None, "researcher@s1")
        self.put("T-1544", "expert@main", "researcher@s1", "T-1442", "researcher@s1")
        self.put("T-1595", "researcher@s1", "expert@main", "T-1544", "author@main")
        self.assertEqual(self.depth("T-1595", "expert@main", "author@main", "author@main"), 1)
        ok, why = self.allowed("T-1595", "expert@main", "author@main", "paper-liaison",
                               "author@main")
        self.assertTrue(ok, why)

    def test_a_forward_chain_is_still_capped_at_three(self):
        self.put("T-0001", "author@main", "expert@main", None, "scientist")
        self.put("T-0002", "expert@main", "researcher@s1", "T-0001", "scientist")
        self.assertEqual(self.depth("T-0002", "researcher@s1", "scientist@main", "scientist"),
                         2)
        self.assertTrue(self.allowed("T-0002", "researcher@s1", "scientist@main",
                                     "experiment-spec", "scientist")[0])
        self.put("T-0003", "researcher@s1", "scientist@main", "T-0002", "scientist")
        self.assertEqual(self.depth("T-0003", "researcher@s1", "scientist@main", "scientist"),
                         3)
        ok, why = self.allowed("T-0003", "researcher@s1", "scientist@main", "experiment-spec",
                               "scientist")
        self.assertFalse(ok)
        self.assertIn("exceed 3 hops", why)

    def test_a_backward_chain_of_four_same_direction_hops_is_refused(self):
        # the T-0961 shape: T-0807 researcher->expert and T-0808 expert->author (both
        # final_to author), T-0961 researcher->expert final_to author under T-0808. All
        # four legs go up the chain, so the turnaround rule does not shorten the count.
        self.put("T-0807", "researcher@s2", "expert@main", None, "author")
        self.put("T-0808", "expert@main", "author@main", "T-0807", "author")
        self.put("T-0961", "researcher@s1", "expert@main", "T-0808", "author")
        self.assertEqual(self.depth("T-0961", "expert@main", "author@main", "author"), 3)
        self.assertFalse(self.allowed("T-0961", "expert@main", "author@main", "paper-liaison",
                                      "author")[0])

    def test_an_ancestor_without_final_to_still_stops_the_count(self):
        self.put("T-0001", "author@main", "expert@main", None, "scientist")
        self.put("T-0002", "expert@main", "researcher@s1", "T-0001", None)
        self.put("T-0003", "researcher@s1", "scientist@main", "T-0002", "scientist")
        self.assertEqual(self.depth("T-0003", "researcher@s1", "scientist@main", "scientist"),
                         1)
        self.put("T-0004", "researcher@s1", "expert@main", "T-0002", "author")
        self.assertEqual(self.depth("T-0004", "expert@main", "author@main", "author"), 1)


class TicketEdgeTests(unittest.TestCase):
    def ok(self, frm, to, agent, **kw):
        return ac.ticket_edge_allowed(frm, to, agent, EDGE_PERMS, **kw)[0]

    def test_human_either_end(self):
        self.assertTrue(self.ok("human", "scientist@main", ""))
        self.assertTrue(self.ok("author@main", "human", "math-writer"))

    def test_same_role(self):
        self.assertTrue(self.ok("researcher@a", "researcher@b", "prover"))
        self.assertTrue(self.ok("expert@main", "expert@main", "clerk"))

    def test_neighbour_needs_liaison(self):
        self.assertTrue(self.ok("author@main", "expert@main", "math-writer"))
        self.assertTrue(self.ok("author@main", "expert@main", "main"))
        self.assertFalse(self.ok("author@main", "expert@main", "tex-engineer"))
        self.assertTrue(self.ok("researcher@s1", "scientist@main", "lead-researcher"))
        self.assertFalse(self.ok("researcher@s1", "scientist@main", "prover"))

    def test_directions_differ(self):
        self.assertTrue(self.ok("expert@main", "researcher@s1", "research-intake"))
        self.assertFalse(self.ok("expert@main", "researcher@s1", "paper-liaison"))
        self.assertTrue(self.ok("expert@main", "author@main", "paper-liaison"))

    def test_non_neighbour_refused_with_next_hop(self):
        ok, why = ac.ticket_edge_allowed("author@main", "researcher@s1", "main", EDGE_PERMS)
        self.assertFalse(ok)
        self.assertIn("expert", why)
        self.assertIn("final_to researcher", why)
        ok, why = ac.ticket_edge_allowed("scientist@main", "author@main", "main", EDGE_PERMS)
        self.assertFalse(ok)
        self.assertIn("researcher", why)

    def test_non_neighbour_refusal_names_the_relay(self):
        cases = {("author@main", "researcher@s1"): "research-intake",
                 ("author@main", "scientist@main"): "research-intake",
                 ("expert@main", "scientist@main"): "experiment-spec",
                 ("scientist@main", "expert@main"): "lit-request",
                 ("scientist@main", "author@main"): "lit-request",
                 ("researcher@s1", "author@main"): "paper-liaison"}
        for (frm, to), relay in cases.items():
            ok, why = ac.ticket_edge_allowed(frm, to, "main", EDGE_PERMS)
            self.assertFalse(ok)
            self.assertIn("%s relays it" % relay, why, (frm, to))

    def test_a_non_liaison_is_told_where_to_file_instead(self):
        # the ledger, 2026-11-13: math-editor tried eight times to file to the Expert
        ok, why = ac.ticket_edge_allowed("author@main", "expert@main", "math-editor", EDGE_PERMS)
        self.assertFalse(ok)
        self.assertIn("math-editor is not a liaison for author->expert", why)
        self.assertIn("file it to your own author instance instead", why)

    def test_an_author_kind_is_told_to_file_as_the_author(self):
        # #131: the advice "file it to your own expert instance" led to T-2007, which the
        # Expert inbox rejects; an Author-side kind is filed as the Author instead
        for kind in ac.AUTHOR_KINDS:
            ok, why = ac.ticket_edge_allowed("expert@main", "author@main", "main",
                                             EDGE_PERMS, kind=kind)
            self.assertFalse(ok)
            self.assertIn("file it as the Author (instance: author@main", why, kind)
            self.assertNotIn("your own expert instance instead", why, kind)
        ok, why = ac.ticket_edge_allowed("expert@main", "author@main", "main", EDGE_PERMS,
                                         kind="question")
        self.assertIn("file it to your own expert instance instead", why)
        self.assertTrue(ac.ticket_edge_allowed("author@main", "author@main", "main",
                                               EDGE_PERMS, kind="apply")[0])

    def test_exempt_and_clerical(self):
        self.assertTrue(self.ok("author@main", "researcher@s1", "claim-keeper"))
        self.assertTrue(self.ok("author@main", "researcher@s1", "math-editor", clerical=True))

    def test_final_to_must_lie_beyond_to(self):
        self.assertTrue(self.ok("author@main", "expert@main", "main", final_to="researcher"))
        self.assertTrue(self.ok("author@main", "expert@main", "main", final_to="scientist"))
        self.assertFalse(self.ok("author@main", "expert@main", "main", final_to="author"))
        self.assertFalse(self.ok("author@main", "expert@main", "main", final_to="nobody"))
        self.assertTrue(self.ok("scientist@main", "researcher@s1", "main", final_to="author"))
        self.assertTrue(self.ok("human", "expert@main", "", final_to="researcher"))

    def test_hop_limit(self):
        self.assertTrue(self.ok("researcher@s1", "scientist@main", "experiment-spec",
                                final_to="scientist", depth=2))
        self.assertFalse(self.ok("researcher@s1", "scientist@main", "experiment-spec",
                                 final_to="scientist", depth=3))

    def test_role_of(self):
        ws = {"instances": {"lab@x": {"role": "scientist"}}}
        self.assertEqual(ac.role_of("author@main"), "author")
        self.assertEqual(ac.role_of("lab@x", ws), "scientist")
        self.assertIsNone(ac.role_of("human"))

    def test_defaults_without_edges_block(self):
        e = ac.ticket_edges({"roster": {}, "tools": {}})
        self.assertEqual(e["chain"], list(ac.CHAIN_DEFAULT))
        self.assertEqual(e["maxHops"], 3)

    def test_final_to_field_validated(self):
        meta = {"id": "T-0001", "title": "t", "kind": "research", "from": "author@main",
                "to": "expert@main", "status": "open", "ask": "a", "deliverable": "d",
                "priority": "normal", "budget": {"runs": 1, "max_model": "sonnet"},
                "created": "2026-09-28", "updated": "2026-09-28", "final_to": "researcher"}
        self.assertEqual(ac.validate_ticket(meta), [])
        meta["final_to"] = "nowhere"
        self.assertTrue(any("final_to" in p for p in ac.validate_ticket(meta)))
        meta["final_to"] = "researcher"
        meta["kind"] = "note"
        self.assertEqual(ac.validate_ticket(meta), [])

    def _blocked(self, **extra):
        meta = {"id": "T-0001", "title": "t", "kind": "prove", "from": "author@main",
                "to": "expert@main", "status": "blocked", "ask": "a", "deliverable": "d",
                "priority": "normal", "budget": {"runs": 1, "max_model": "sonnet"},
                "created": "2026-09-29", "updated": "2026-09-29"}
        meta.update(extra)
        return meta

    def test_blocked_needs_one_of_the_two_kinds(self):
        self.assertTrue(ac.validate_ticket(self._blocked()))                 # neither
        self.assertEqual(ac.validate_ticket(self._blocked(waiting_on=["human"])), [])
        self.assertTrue(ac.validate_ticket(self._blocked(blocked_by="T-0009")))
        self.assertTrue(ac.validate_ticket(self._blocked(reopen_if="new")))  # dead-route half
        self.assertEqual(ac.validate_ticket(
            self._blocked(blocked_by="T-0009", reopen_if="a new construction")), [])

    def test_both_kinds_at_once_is_an_error(self):
        probs = ac.validate_ticket(self._blocked(
            waiting_on=["human"], blocked_by="T-0009", reopen_if="new"))
        self.assertTrue(any("both" in p for p in probs))

    def test_dead_route_needs_a_tried_thread_line(self):
        meta = self._blocked(blocked_by="T-0009", reopen_if="new")
        head = "## Ask\n\nx\n\n## Thread\n\n- 2026-09-29 expert@main: opened\n"
        self.assertTrue(any("tried" in p for p in ac.validate_ticket(meta, head)))
        ok = head + "- 2026-09-29 expert@main: tried: the induction, circular\n"
        self.assertEqual(ac.validate_ticket(meta, ok), [])

    def test_dead_route_fields_only_on_blocked_and_one_line(self):
        meta = self._blocked(blocked_by="T-0009", reopen_if="new")
        meta["status"] = "accepted"
        self.assertTrue(ac.validate_ticket(meta))
        meta = self._blocked(blocked_by="T-0009", reopen_if="two\nlines")
        self.assertTrue(ac.validate_ticket(meta))

    def test_new_fields_are_receiver_writable_and_ordered(self):
        for f in ("blocked_by", "reopen_if"):
            self.assertIn(f, ac.TICKET_FIELDS["receiver"])
            self.assertIn(f, ac.TICKET_KEY_ORDER)

    def test_hop_limit_counts_only_relay_ancestors(self):
        board = tempfile.mkdtemp(prefix="edges-")
        def put(tid, parent, final_to):
            meta = {"id": tid, "title": "t", "kind": "other", "from": "author@main",
                    "to": "expert@main", "status": "open", "ask": "a", "deliverable": "d",
                    "priority": "normal", "budget": {"runs": 1, "max_model": "sonnet"},
                    "created": "2026-09-28", "updated": "2026-09-28",
                    "parent": parent, "final_to": final_to}
            os.makedirs(os.path.join(board, "expert@main"), exist_ok=True)
            ac.atomic_write(os.path.join(board, "expert@main", ac.ticket_filename(tid, "t")),
                            ac.new_ticket(meta))
        put("T-0001", None, "scientist")
        put("T-0002", "T-0001", "scientist")
        put("T-0003", "T-0002", "scientist")
        put("T-0004", "T-0003", None)          # the experiment's own ticket, no final_to
        self.assertEqual(ac.relay_depth(board, "T-0003"), 3)
        self.assertEqual(ac.relay_depth(board, "T-0004"), 0)
        self.assertEqual(ac.relay_depth(board, None), 0)

    def test_relay_return_ready(self):
        parent = {"id": "T-0001", "to": "expert@main", "status": "blocked",
                  "final_to": "researcher", "waiting_on": ["T-0002"]}
        st = {"T-0002": "delivered"}.get
        self.assertTrue(ac.relay_return_ready(parent, st))
        self.assertTrue(ac.relay_return_ready(parent, {"T-0002": "closed"}.get))
        self.assertFalse(ac.relay_return_ready(parent, {"T-0002": "open"}.get))
        self.assertFalse(ac.relay_return_ready(parent, {}.get))         # child not found
        self.assertFalse(ac.relay_return_ready(dict(parent, waiting_on=["T-0002", "human"]),
                                               st))
        self.assertFalse(ac.relay_return_ready(dict(parent, waiting_on=[]), st))
        self.assertFalse(ac.relay_return_ready(dict(parent, status="open"), st))
        self.assertFalse(ac.relay_return_ready(dict(parent, final_to=None), st))
        self.assertFalse(ac.relay_return_ready(dict(parent, final_to="expert"), st))
        self.assertTrue(ac.relay_return_ready(dict(parent, final_to="researcher@s1"), st))
        research = dict(parent, kind="research", final_to=None)   # read as researcher
        self.assertTrue(ac.relay_return_ready(research, st))
        self.assertTrue(ac.relay_return_ready(dict(research, final_to="expert"), st))
        self.assertFalse(ac.relay_return_ready(dict(research, to="researcher@s1"), st))


class Pinpoints(unittest.TestCase):
    """#196: which spellings are one pinpoint, and which card is at it."""

    def test_different_results_have_different_keys(self):
        for a, b in (("Theorem 1.12", "Theorem 11.2"), ("Theorem 1(2)", "Theorem 1.2"),
                     ("Lemmas 14-16", "Lemmas 14.16"), ("Lemmas 14\u201316", "Lemmas 14.16"),
                     ("Lemma 2.3'", "Lemma 2.3"), ("Lemma 2.3\u2032", "Lemma 2.3"),
                     ("Prop. 1.3", "Prop. 13"), ("Theorem 1, 2", "Theorem 1.2")):
            with self.subTest(a=a, b=b):
                self.assertNotEqual(ac.pin_key(a), ac.pin_key(b))
        for a, b in (("Theorem 1.12", "theorem1.12"), ("Theorem 1.12", "theorem-1-12"), ("Lemmas 14-16", "lemmas 14 \u2013 16"),
                     ("Lemma 2.3'", "Lemma 2.3\u2019"), ("Thm. 1.2(a)", "Thm 1.2 (a).")):
            with self.subTest(a=a, b=b):
                self.assertEqual(ac.pin_key(a), ac.pin_key(b))

    def test_the_field_decides_where_the_file_name_cannot(self):
        for stem, field, yes, no in (
                ("theorem-1-2", "Theorem 1.2 (Masur): a bound", "Theorem 1.2", "Theorem 1(2)"),
                ("theorem-1-2", "Theorem 1(2), the bound", "Theorem 1(2)", "Theorem 1.2"),
                ("lemmas-14-16", "Lemmas 14-16 and Cor. 17", "Lemmas 14-16", "Lemmas 14.16"),
                ("lemma-2-3", "Lemma 2.3' (primed)", "Lemma 2.3'", "Lemma 2.3"),
                ("lemma-2-3", "Lemma 2.3 (plain)", "Lemma 2.3", "Lemma 2.3'"),
                ("lemma-6-2", "Lemma 6", "Lemma 6", "Lemma 6.2")):
            with self.subTest(stem=stem, field=field):
                self.assertTrue(ac.card_at(yes, stem, field))
                self.assertFalse(ac.card_at(no, stem, field))
                self.assertIn("pinpoint field says", ac.card_doubt(no, stem, field))

    def test_a_prime_is_no_quote(self):
        for raw, want in (("bib:K#Lemma 2.3'", "bib:K#Lemma 2.3'"), ("'bib:K#Lemma 2.3'", "bib:K#Lemma 2.3"),
                          ("'bib:K#Lemma 2.3''", "bib:K#Lemma 2.3'"), ("`lem:x`", "lem:x"),
                          ('"lem:x"', "lem:x"), ("'lem:x'", "lem:x"), ("lem:x'", "lem:x"), ("", ""), ("'", "")):
            self.assertEqual(ac.unquoted(raw), want)

    def test_neither_tells(self):
        for pin in ("Theorem 1.2", "Theorem 1(2)", "Theorem 1-2"):
            for field in ("", "the main theorem"):
                self.assertFalse(ac.card_at(pin, "theorem-1-2", field))
                self.assertIn("names no number", ac.card_doubt(pin, "theorem-1-2", field))
        self.assertTrue(ac.card_at("Lemma 6", "lemma-6"))       # nothing to confuse it with
        self.assertTrue(ac.card_at("theorem-1-2", "theorem-1-2"))       # the file name itself
        self.assertTrue(ac.card_at("prop1-39-coverings-p71", "prop-1-39-coverings-p-71",
                                   "Prop. 1.39 (coverings), p. 71"))
        self.assertEqual(ac.card_doubt("Lemma 7", "lemma-6", "Lemma 6"), "")


if __name__ == "__main__":
    unittest.main()


class ResolveWorkspaceEnvTests(unittest.TestCase):
    """Several workspaces on one machine: the machine-wide variables are tagged."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.none = os.path.join(self.tmp, "no-such-environment-file")

    def tagged(self, tag, root):
        return {"ACADEMY_WS__%s__WORKSPACE" % tag: root + "/workspace.json",
                "ACADEMY_WS__%s__BOARD" % tag: root + "-board",
                "ACADEMY_WS__%s__HOME_AUTHOR_X" % tag: root + "-paper",
                "ACADEMY_WS__%s__ROOT" % tag: "/opt/academy"}

    def resolve(self, env, cwd, etc=None):
        tag = ac.resolve_workspace_env(env, etc or self.none, cwd)
        return tag, env

    def test_only_workspace_is_used_from_anywhere(self):
        tag, env = self.resolve(self.tagged("A", "/w/a"), "/somewhere/else")
        self.assertEqual(tag, "A")
        self.assertEqual(env["ACADEMY_WORKSPACE"], "/w/a/workspace.json")
        self.assertEqual(env["ACADEMY_HOME_AUTHOR_X"], "/w/a-paper")
        self.assertEqual(env["ACADEMY_ROOT"], "/opt/academy")

    def test_two_workspaces_chosen_by_directory(self):
        base = dict(self.tagged("A", "/w/a"), **self.tagged("B", "/w/b"))
        tag, env = self.resolve(dict(base), "/w/b-paper/sub")
        self.assertEqual((tag, env["ACADEMY_WORKSPACE"]), ("B", "/w/b/workspace.json"))
        tag, env = self.resolve(dict(base), "/w/a")
        self.assertEqual(tag, "A")

    def test_two_workspaces_ambiguous_outside_both(self):
        base = dict(self.tagged("A", "/w/a"), **self.tagged("B", "/w/b"))
        tag, env = self.resolve(base, "/elsewhere")
        self.assertIsNone(tag)
        self.assertNotIn("ACADEMY_WORKSPACE", env)
        self.assertEqual(ac.WORKSPACE_TAGS, ["A", "B"])

    def test_explicit_tag_wins(self):
        base = dict(self.tagged("A", "/w/a"), **self.tagged("B", "/w/b"),
                    ACADEMY_WORKSPACE_TAG="A")
        tag, env = self.resolve(base, "/w/b")
        self.assertEqual(tag, "A")

    def test_unprefixed_set_is_left_alone(self):
        env = dict(self.tagged("A", "/w/a"), ACADEMY_WORKSPACE="/mine/workspace.json")
        tag, env = self.resolve(env, "/w/a")
        self.assertIsNone(tag)
        self.assertEqual(env["ACADEMY_WORKSPACE"], "/mine/workspace.json")
        self.assertNotIn("ACADEMY_BOARD", env)

    def test_reads_etc_environment_and_process_env_wins(self):
        etc = os.path.join(self.tmp, "environment")
        with open(etc, "w") as fh:
            fh.write("".join('%s="%s"\n' % kv for kv in self.tagged("A", "/w/a").items()))
        env = {"ACADEMY_ROOT": "/mine"}
        tag, env = self.resolve(env, "/x", etc)
        self.assertEqual(tag, "A")
        self.assertEqual(env["ACADEMY_ROOT"], "/mine")
        self.assertEqual(env["ACADEMY_BOARD"], "/w/a-board")
