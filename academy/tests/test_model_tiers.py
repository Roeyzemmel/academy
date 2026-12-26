"""Model tiers (T-0350): every agent file declares a tier (base / medium / large / max);
workspace.json ``models.tiers`` maps each tier to a model, over the academy default;
``grading.minTier`` is the graders' tier floor; ``academy/scripts/models.py`` resolves
agent -> tier -> model for a workspace. docs/config.md, "models"."""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
REPO = os.path.dirname(PLUGIN)
SCRIPTS = os.path.join(PLUGIN, "scripts")
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, SCRIPTS)

import academy_common as ac  # noqa: E402
import models  # noqa: E402


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return path


#: the tier each agent had before tiers, read off its model (T-0350): haiku -> base,
#: sonnet -> medium, opus -> large; the four that ran on Fable until f9d490a -> max
FORMER_FABLE = ("expert:rigor-reviewer", "expert:referee", "researcher:experiment-reviewer",
                "researcher:prover")
#: every max-tier agent: the four, and the dependency-settler (#121, added 2026-11-20)
MAX_TIER = FORMER_FABLE + ("expert:dependency-settler",)


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="academy-tiers-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def ws_file(self, **extra):
        ws = {"instances": {
            "expert@a": {"role": "expert", "home": os.path.join(self.tmp, "a"),
                         "domains": ["d"]}},
            "board": os.path.join(self.tmp, "board")}
        ws.update(extra)
        return write(os.path.join(self.tmp, "workspace.json"), json.dumps(ws))

    def workspace(self, **extra):
        return ac.load_workspace(self.ws_file(**extra))


class TestTierMap(Tmp):
    def test_the_academy_default(self):
        self.assertEqual(ac.TIERS, ("base", "medium", "large", "max"))
        self.assertEqual(ac.DEFAULT_MODEL_TIERS,
                         {"base": "haiku", "medium": "sonnet", "large": "opus",
                          "max": "claude-opus-5-6"})
        ws = self.workspace()
        self.assertEqual(ws["models"]["tiers"], ac.DEFAULT_MODEL_TIERS)
        self.assertEqual(ac.model_tiers(ws), ac.DEFAULT_MODEL_TIERS)
        self.assertEqual(ac.model_tiers({}), ac.DEFAULT_MODEL_TIERS)

    def test_a_partial_map_is_merged_over_the_default(self):
        ws = self.workspace(models={"tiers": {"medium": "opus", "max": "fable"}})
        self.assertEqual(ac.model_tiers(ws), {"base": "haiku", "medium": "opus",
                                              "large": "opus", "max": "fable"})
        self.assertEqual(ac.tier_model("medium", ws), "opus")

    def test_bad_maps_are_refused(self):
        bad = [
            {"models": "opus"},
            {"models": {"tiers": ["haiku"]}},
            {"models": {"tiers": {"huge": "opus"}}},                 # unknown tier
            {"models": {"tiers": {"medium": "connect"}}},            # not a model
            {"models": {"tiers": {"medium": ""}}},
            {"models": {"tiers": {"base": "inherit"}}},              # a tier names a model
            {"models": {"tiers": {"base": "opus", "medium": "haiku"}}},  # lighter above
            {"grading": {"minTier": "huge"}},
        ]
        for extra in bad:
            with self.subTest(extra=extra):
                self.assertTrue(ac.model_problems(extra), extra)
                with self.assertRaises(ac.ConfigError):
                    self.workspace(**extra)

    def test_good_maps_have_no_problems(self):
        for extra in ({}, {"models": {"tiers": {"large": "opus", "max": "opus"}}},
                      {"models": {"tiers": {"max": "claude-fable-5-1"}}},
                      {"grading": {"minTier": "none"}}):
            with self.subTest(extra=extra):
                self.assertEqual(ac.model_problems(extra), [])

    def test_launch_model_is_the_agent_tool_alias(self):
        self.assertEqual(ac.launch_model("claude-opus-5-6"), "opus")
        self.assertEqual(ac.launch_model("claude-fable-5-1"), "fable")
        self.assertEqual(ac.launch_model("sonnet"), "sonnet")
        self.assertEqual(ac.launch_model("claude-haiku-4-5"), "haiku")

    def test_tier_order(self):
        self.assertTrue(ac.tier_at_least("max", "large"))
        self.assertTrue(ac.tier_at_least("large", "large"))
        self.assertFalse(ac.tier_at_least("medium", "large"))


class TestGradingFloor(Tmp):
    def test_the_default_primaries_are_an_explicit_list(self):
        ws = self.workspace()
        self.assertEqual(ws["grading"]["minTier"], "large")
        self.assertEqual(ac.PRIMARY_OPUS, ("opus-5.5", "opus-5.6"))
        self.assertEqual(ac.primary_models(ws), ("fable", "opus-5.5", "opus-5.6"))
        self.assertEqual(ac.primary_models(ws), ac.DEFAULT_PRIMARY_MODELS)

    def test_the_floor_follows_the_tier_map(self):
        tiers = {"large": "claude-opus-5-5", "max": "claude-fable-5-1"}
        ws = self.workspace(models={"tiers": tiers}, grading={"primaryModels": []})
        self.assertEqual(ac.primary_models(ws), ("opus-5.5", "fable"))
        ws = self.workspace(models={"tiers": tiers},
                            grading={"minTier": "max", "primaryModels": []})
        self.assertEqual(ac.primary_models(ws), ("fable",))

    ALL = ("fable", "opus-5.5", "opus-5.6")

    def test_moving_max_between_opus_and_fable_loses_no_authority(self):
        """The one-line switch (workspace.json models.tiers.max), in either direction and
        under every floor: the reviews of the other model keep their standing."""
        for grading in ({}, {"minTier": "large"}, {"minTier": "max"}, {"minTier": "none"}):
            for top in ("claude-opus-5-6", "claude-fable-5-2", "claude-fable-6-0", "fable",
                        "opus", "claude-opus-5-5"):
                with self.subTest(max=top, grading=grading):
                    ws = self.workspace(models={"tiers": {"max": top}}, grading=dict(grading))
                    self.assertEqual(set(ac.primary_models(ws)), set(self.ALL))
                    self.assertEqual(ac.model_warnings(ws), [])

    def test_the_unversioned_alias_is_valid_and_its_reviews_count_by_the_recorded_id(self):
        """large: opus warns about nothing; a review counts by the exact id it records, so
        one recorded as a bare "opus" is no primary, nor is an older Opus."""
        for named in (None, ["fable"], []):
            ws = self.workspace(models={"tiers": {"large": "opus", "max": "opus"}},
                                grading={} if named is None else {"primaryModels": named})
            self.assertEqual(ac.model_warnings(ws), [])
            prim = ac.primary_models(ws)
            for name in ("claude-opus-5-5", "claude-opus-5-6[1m]"):
                self.assertIn(ac.model_label(name), prim, named)
            for name in ("opus", "claude-opus-5", "claude-opus-4-8", "claude-opus-4-1-20250805",
                         "claude-sonnet-5-6", "haiku", ""):
                self.assertNotIn(ac.model_label(name), prim, name)

    def test_naming_the_alias_as_a_primary_names_the_versions_never_a_bare_opus(self):
        for named, want in ((["fable", "opus"], self.ALL), (["fable", "claude-opus-5"], ("fable",))):
            grading = {"primaryModels": named, "minTier": "none"}
            for ws in (self.workspace(grading=dict(grading)), {"grading": grading}):
                self.assertEqual(ac.primary_models(ws), want)

    def test_an_older_or_unversioned_id_in_the_map_grants_nothing_and_is_warned(self):
        for model in ("claude-opus-4-8", "claude-opus-5", "claude-3-opus-20240229"):
            with self.subTest(model=model):
                ws = self.workspace(models={"tiers": {"large": model, "max": model}})
                self.assertEqual(ac.primary_models(ws), self.ALL)
                warned = ac.model_warnings(ws)
                self.assertEqual(len(warned), 2)
                self.assertIn(model, warned[0])
                self.assertIn("count for nothing", warned[0])
        # sonnet at the floor: as before
        ws = self.workspace(models={"tiers": {"large": "sonnet"}})
        self.assertEqual(ac.primary_models(ws), self.ALL)
        self.assertEqual(len(ac.model_warnings(ws)), 1)
        # an older Opus the workspace names itself is its own explicit choice
        ws = self.workspace(models={"tiers": {"large": "claude-opus-4-8"}},
                            grading={"primaryModels": ["fable", "opus-4.8"]})
        self.assertIn("opus-4.8", ac.primary_models(ws))
        self.assertEqual(ac.model_warnings(ws), [])
        # the floor switched off: nothing to warn about
        self.assertEqual(ac.model_warnings(dict(ws, grading={"minTier": "none"})), [])

    def test_a_newer_opus_in_the_map_counts_and_is_warned_until_it_is_named(self):
        """max: claude-opus-6-0 needs no code change; but its authority comes from the map
        alone and would go when the tier moves on, so that is said, raw and loaded alike."""
        extra = {"models": {"tiers": {"max": "claude-opus-6-0"}}}
        for ws in (self.workspace(**extra), extra):
            self.assertEqual(ac.primary_models(ws), self.ALL + ("opus-6.0",))
            warned = ac.model_warnings(ws)
            self.assertEqual(len(warned), 1)
            self.assertIn('"primaryModels": ["fable", "opus-5.5", "opus-5.6", "opus-6.0"]', warned[0])
        named = dict(extra, grading={"primaryModels": list(self.ALL) + ["opus-6.0"]})
        for ws in (self.workspace(**named), named):
            self.assertEqual(ac.model_warnings(ws), [])

    def test_raw_and_loaded_dicts_agree(self):
        for grading in ({}, {"primaryModels": ["claude-fable-5-1"]},
                        {"primaryModels": ["fable"], "minTier": "none"}):
            raw = {"grading": dict(grading)}
            self.assertEqual(ac.primary_models(raw),
                             ac.primary_models(self.workspace(grading=dict(grading))), grading)

    def test_the_model_named_first_is_the_model(self):
        """Review of 7b86975: a remark after the id names no model the run had."""
        for name, want in (("claude-sonnet-5-6 (Fable unavailable)", "sonnet"),
                           ("claude-haiku-5-5, not claude-opus-5-6", "haiku"),
                           ("claude-opus-5-5 (equal primary with Fable 5.1)", "opus-5.5"),
                           ("claude-fable-5-1 (a primary; budget says sonnet)", "fable"),
                           ("opus (claude-opus-5-5)", "opus-5.5")):
            self.assertEqual(ac.model_label(name), want, name)

    def test_an_opus_version_in_a_remark_is_not_the_runs(self):
        """Review of 5d0603f: the version is read at the first "opus" only, so a primary named
        in a remark lends an unversioned or older Opus no authority."""
        for name in ("opus (not opus-5.6)", "claude-opus-4-20250514 (claude-opus-5-5 unavailable)",
                     "claude-opus-4 (not claude-opus-5-6)", "claude-opus-5 (opus-5.5 refused)",
                     "opus; Opus 5.5 was unavailable", "claude-3-opus-20240229 (opus-5-5 unavailable)",
                     "claude-3-opus, not claude-opus-5-5", "opus (claude-opus-5-5 unavailable)",
                     "opus (claude-opus-4-20250514)"):
            self.assertEqual(ac.model_label(name), "opus", name)
            self.assertNotIn(ac.model_label(name), ac.primary_models(self.workspace()), name)
        self.assertEqual(ac.model_label("claude-opus-4-8 (fallback from claude-opus-5-6)"), "opus-4.8")

    def test_the_alias_with_its_id_in_brackets_names_the_version(self):
        for name in ("opus (claude-opus-5-5)", "opus(claude-opus-5-5)", "Opus (claude-opus-5-5[1m])",
                     "opus (claude-opus-5-5-20261001)", "opus (claude-opus-5-5, a fallback-model run)"):
            self.assertEqual(ac.model_label(name), "opus-5.5", name)

    def test_model_label(self):
        for name, want in (("claude-opus-5-5[1m]", "opus-5.5"), ("Opus 5.5", "opus-5.5"),
                           ("claude-opus-5-6", "opus-5.6"), ("claude-opus-5-6[1m]", "opus-5.6"),
                           ("Opus 5.6", "opus-5.6"), ("Opus 5.6 (1M context)", "opus-5.6"),
                           ("opus-5.6", "opus-5.6"), ("opus_5_6", "opus-5.6"), ("opus5.6", "opus-5.6"),
                           ("claude-opus-5-6-20261220", "opus-5.6"),
                           ("claude-opus-5-6@20261220", "opus-5.6"),
                           ("us.anthropic.claude-opus-5-6-v1:0", "opus-5.6"),
                           ("claude-opus-6-0", "opus-6.0"), ("claude-opus-10-12", "opus-10.12"),
                           ("claude-opus-4-1-20250805", "opus-4.1"),
                           # a major alone, and a date or a context size after it, is no version
                           ("claude-opus-5", "opus"), ("claude-opus-5[1m]", "opus"),
                           ("claude-opus-4-20250514", "opus"), ("claude-3-opus-20240229", "opus"),
                           ("Opus 5 1M", "opus"), ("claude-fable-5-2[1m]", "fable"),
                           ("claude-fable-5-1", "fable"), ("opus", "opus"),
                           ("claude-sonnet-4-5", "sonnet"), ("", ""), ("x", "x")):
            self.assertEqual(ac.model_label(name), want, name)

    def test_named_primaries_add_to_the_floor_and_none_switches_it_off(self):
        ws = self.workspace(grading={"primaryModels": ["claude-fable-5-1"]})
        self.assertEqual(ac.primary_models(ws), ("fable", "opus-5.5", "opus-5.6"))
        ws = self.workspace(grading={"primaryModels": ["fable"], "minTier": "none"})
        self.assertEqual(ac.primary_models(ws), ("fable",))
        with self.assertRaises(ac.ConfigError):
            self.workspace(grading={"primaryModels": [], "minTier": "none"})


class TestAgentFiles(unittest.TestCase):
    """The shape every academy agent file has: a tier, and a ``model:`` that is the
    academy default of that tier (the model Claude Code uses when no override is passed)."""

    def test_every_agent_declares_a_tier_and_its_default_model(self):
        files = ac.agent_files(REPO)
        self.assertGreater(len(files), 25)
        for agent, path in files.items():
            with self.subTest(agent=agent):
                fm = ac.read_agent_frontmatter(path)
                self.assertIn(fm.get("tier"), ac.TIERS, agent)
                self.assertEqual(fm.get("model"),
                                 ac.launch_model(ac.DEFAULT_MODEL_TIERS[fm["tier"]]), agent)

    def test_tiers_carry_the_former_models(self):
        files = ac.agent_files(REPO)
        for agent in FORMER_FABLE:
            self.assertEqual(ac.read_agent_frontmatter(files[agent])["tier"], "max", agent)
        want = {"academy:usage-analyst": "base", "expert:clerk": "base",
                "academy:concierge": "medium", "expert:review-chair": "medium",
                "academy:explainer": "large", "author:math-writer": "large",
                "scientist:developer": "large"}
        for agent, tier in want.items():
            self.assertEqual(ac.read_agent_frontmatter(files[agent])["tier"], tier, agent)


class TestResolver(Tmp):
    def test_resolve_an_agent(self):
        ws = self.workspace()
        r = ac.resolve_agent("expert:rigor-reviewer", ws, REPO)
        self.assertEqual((r["agent"], r["tier"], r["model"], r["launch"], r["override"]),
                         ("expert:rigor-reviewer", "max", "claude-opus-5-6", "opus", False))
        self.assertEqual(ac.resolve_agent("rigor-reviewer", ws, REPO)["agent"],
                         "expert:rigor-reviewer")
        with self.assertRaises(ac.ConfigError):
            ac.resolve_agent("no-such-agent", ws, REPO)

    def test_a_workspace_that_differs_needs_the_override(self):
        ws = self.workspace(models={"tiers": {"medium": "opus"}})
        r = ac.resolve_agent("academy:concierge", ws, REPO)
        self.assertEqual((r["tier"], r["frontmatter"], r["launch"], r["override"]),
                         ("medium", "sonnet", "opus", True))

    def test_cli(self):
        path = self.ws_file(models={"tiers": {"base": "sonnet"}})
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(models.main(["agent", "expert:clerk", "--launch",
                                          "--workspace", path]), 0)
        self.assertEqual(out.getvalue().strip(), "sonnet")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(models.main(["list", "--json", "--workspace", path]), 0)
        rows = json.loads(out.getvalue())
        clerk = [r for r in rows["agents"] if r["agent"] == "expert:clerk"][0]
        self.assertTrue(clerk["override"])
        self.assertEqual(rows["tiers"]["base"], "sonnet")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(models.main(["check", "--workspace", path]), 0)
        self.assertIn("expert:clerk", out.getvalue())          # named as an override
        # a tier the grading floor reaches whose model gives no grading authority
        path = self.ws_file(models={"tiers": {"large": "claude-opus-4-8"}})
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(models.main(["check", "--workspace", path]), 0)
        self.assertIn("claude-opus-4-8", out.getvalue())
        self.assertIn("count for nothing", out.getvalue())

    def test_launches_is_the_workflow_models_argument(self):
        """``launches`` prints the JSON object a skill passes as a workflow's
        ``args.models``: only the agents this workspace maps away from their file."""
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(models.main(["launches", "--workspace", self.ws_file()]), 0)
        self.assertEqual(json.loads(out.getvalue()), {})        # the default map
        path = self.ws_file(models={"tiers": {"max": "claude-fable-5-2"}})
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(models.main(["launches", "--workspace", path]), 0)
        got = json.loads(out.getvalue())
        # the agents whose file the map overrides, and the tier itself, for an agent with
        # no academy file that a workflow launches by tier (docs/workflows.md, "Models")
        self.assertEqual(sorted(got), sorted(MAX_TIER + ("tier:max",)))
        self.assertEqual(set(got.values()), {"fable"})
        self.assertEqual({k: v for k, v in got.items() if not k.startswith("tier:")},
                         {r["agent"]: r["launch"]
                          for r in models.rows(ac.load_workspace(path))[0] if r["override"]})
        # a tier named by a full id of its default family launches as the same alias: no key
        path = self.ws_file(models={"tiers": {"medium": "claude-sonnet-4-5"}})
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(models.main(["launches", "--workspace", path]), 0)
        self.assertEqual(json.loads(out.getvalue()), {})

    def test_the_max_tier_agents_launch_on_the_workspace_max(self):
        """T-1682: with tiers.max = Fable the four max-tier agents launch as fable; with the
        academy default they launch as opus (the files' own model)."""
        fable = self.ws_file(models={"tiers": {"max": "claude-fable-5-2"}})
        for agent in FORMER_FABLE:
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(models.main(["agent", agent, "--launch", "--workspace", fable]), 0)
            self.assertEqual(out.getvalue().strip(), "fable", agent)
        default = self.ws_file()
        for agent in FORMER_FABLE:
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(models.main(["agent", agent, "--launch", "--workspace", default]), 0)
            self.assertEqual(out.getvalue().strip(), "opus", agent)

    def test_cli_launch_map(self):
        """``launch``: the launch values as one JSON object, for named agents or a whole tier
        (the inbox workflow resolves the max tier once and passes it to its children)."""
        fable = self.ws_file(models={"tiers": {"max": "claude-fable-5-2"}})
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(models.main(["launch", "--tier", "max", "--workspace", fable]), 0)
        self.assertEqual(json.loads(out.getvalue()), {a: "fable" for a in MAX_TIER})
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(models.main(["launch", "expert:rigor-reviewer", "rigor-reviewer",
                                          "expert:clerk", "--workspace", self.ws_file()]), 0)
        self.assertEqual(json.loads(out.getvalue()),
                         {"expert:rigor-reviewer": "opus", "expert:clerk": "haiku"})
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), mock.patch("sys.stderr", err):
            self.assertEqual(models.main(["launch", "no-such-agent", "--workspace", fable]), 2)
            self.assertEqual(models.main(["launch", "--workspace", fable]), 2)
            self.assertEqual(models.main(["launch", "--tier", "huge", "--workspace", fable]), 2)
        self.assertIn("no-such-agent", err.getvalue())

    def test_cli_as_a_process(self):
        path = self.ws_file()
        proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, "models.py"), "agent",
                               "researcher:prover", "--workspace", path],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("max", proc.stdout)
        self.assertIn("claude-opus-5-6", proc.stdout)


if __name__ == "__main__":
    unittest.main()
