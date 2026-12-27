# Configuration: `workspace.json` and `.claude/academy.json`

Plan sections 2, 3.5 and 3.6. There are two files:

- **`workspace.json`**, one per academy, at the repo root. It is the instance map.
- **`.claude/academy.json`**, one per home. It holds what is local to that instance.
  It replaces `.claude/flatsurf.json` and the never-created `.claude/paper-gate.json`.

The loader is `academy_common`:

- `load_workspace()`;
- `find_home(path)` then `load_config(home)`, which merges `CONFIG_DEFAULTS`,
  validates with `validate_config` and adds `_home`;
- `path_in_role(path, config, key)`;
- `gate_mode(config, branch)`.

The tests validate the four examples below, taken directly from this file, so keep
them valid.

**Conventions:**
- All JSON is UTF-8, LF, 2-space indented.
- Paths inside a home are relative to the home and use `/`.
- Absolute paths use `C:/...` forward slashes.
- A plugin script is referred to as `${CLAUDE_PLUGIN_ROOT}/scripts/<name>`.
- Model names are `fable | opus | sonnet | haiku`.

## 1. `workspace.json`

```json
{
  "instances": {
    "<role>@<name>": {
      "role": "author | researcher | expert | scientist (must equal the name's prefix)",
      "home": "C:/absolute/path/of/the/home",
      "domains": ["<pack name>", "..."],
      "ns": "<registry namespace, omitted when the instance has no registry>"
    }
  },
  "board": "C:/absolute/path/of/the/board",
  "human": {"name": "Ada", "noteMacro": "\\ada"},
  "compute": {
    "workers": {"<worker>": {"transport": "ssh", "host": "...", "gateway": "<gateway>", "...": "..."}},
    "gateways": {"<gateway>": {"kind": "vpn", "check": "...", "...": "..."}}
  }
}
```

| Key | Type | Req. | Meaning |
|---|---|---|---|
| `instances` | map name → instance | yes | Name matches `^(author\|researcher\|expert\|scientist)@[a-z0-9][a-z0-9-]*$` |
| `instances.*.role` | enum | yes | Equals the name's prefix |
| `instances.*.home` | abs path | yes | Contains `.claude/academy.json` once the instance is switched over |
| `instances.*.domains` | non-empty list | yes | Pack names under `domains/`; used for routing |
| `instances.*.ns` | str | iff the instance has a registry | Claim-id prefix (`paper`, `nb`, `lab`) |
| `board` | abs path | yes | The board directory, normally the workspace's `board/` (protocol.md section 2) |
| `human` | map | no | `name` for display (default `human`; prompts and scripts say "the human" then), `noteMacro` for the human's margin-note macro, `login` the human's GitHub login (default: `board.assignee`; the GitHub board's ticket form and `board-migrate` use it) |
| `compute` | map | no | The workspace's remote workers and the gateways in front of them (below) |
| `errors` | map | no | Where the error classes live (academy#95). `repo`: `OWNER/NAME` whose GitHub issues (label `error-family`, one per error family) hold them; the PostToolUseFailure hook then appends to a local, never committed spool and `error_ledger.py sync` posts it. The repo may be public: an issue carries only the allowlisted family, counts, days, roles, shell causes and code versions; the messages stay local. `posters`: further GitHub logins whose comments on those issues are read (owners, members and collaborators of the repo always are; anyone else is ignored). `spool`: the spool directory (relative to workspace.json; default `$ACADEMY_ERRORS_SPOOL`, else `<user cache>/academy/errors/<key of this workspace.json>`). Without `repo`, or without `gh`, the git ledger `<board>/.errors/` is used as before |
| `models` | map | no | `tiers`: the model of each agent tier (`base`, `medium`, `large`, `max`) in this workspace, over the academy default (below, "`models`: agent tiers") |
| `grading` | map | no | `minTier`: the graders' tier floor (default `large`; `none` switches it off): the models the workspace maps to that tier or above are grading primaries. `primaryModels`: the named primaries (default `["fable", "opus-5.5", "opus-5.6"]`; a list given here replaces that one), to which the floor's are added. All are equal in authority, and a review counts by the exact model id it records ("Grading primaries" below). A positive verdict on any other model is capped (`roster-rules.md`, "Graders degrade"); read by the Expert's `decision_table.py` and `land_referee.py` and the Researcher's experiment reviews |
| `decisions` | map | no | `routine`: the categories `/academy:decide` accepts without asking, under the human's standing policy (`decisions.py policy`; #86): ticket kinds (`verify`, `cite`, `notation`, `note`, `code`, `apply`, ...) and `claim-status` (a `decision` ticket titled "Status of <id> -> <status>") or `repair` (a `prove`/`research` ticket asking a repair). Default `[]`: everything is asked. `review-experiment` and a plain `decision` are refused (always asked); a ticket that names alternatives, is a ruling or edits a pinned statement is asked whatever its kind. Each acceptance is listed in one digest line per kind and can be undone (`decisions.py undo <id>`) until an inbox run touches the ticket |
| `plugins` | list of str | no | The plugins the workspace needs (the bootstrap installs them). Default: `academy`, the role plugins of its instances, and the plugin of every domain pack an instance names (the marketplace's name for `domains/<pack>`) |

`load_workspace` finds it at `$ACADEMY_WORKSPACE`, then `<academy repo>/workspace.json`,
then `<academy repo>/../workspace.json` (the academy checked out inside the workspace). It
adds `_path` and fills the defaults of `human` (`name`, `login`), `models.tiers` (merged over
the academy default), `grading.minTier`, `grading.primaryModels` (the loaded list is the
effective one: the named primaries, then the floor's) and `plugins`; read them through
`human_name()`, `human_login()`, `model_tiers()`, `primary_models()`. The workspace repo generates the file (`scripts/bootstrap.py`, from its
`workspace.template.json`, with this machine's absolute paths) and exports where everything is
as environment variables, so no code or document needs a literal path:

| Variable | Meaning |
|---|---|
| `ACADEMY_ROOT` | the academy repo (plugins, scripts) |
| `ACADEMY_WORKSPACE` | the `workspace.json` above |
| `ACADEMY_BOARD` | the board directory (overrides `board`) |
| `ACADEMY_HOME_<ROLE>_<NAME>` | the home of instance `<role>@<name>` (overrides its `home`) |
| `ACADEMY_LIBRARY` | the home of the first Expert instance |
| `ACADEMY_ENV_WORKSPACE` | the file the variables were derived from; the overrides apply to that file only |
| `ACADEMY_PYTHON` | the Python the plugins' hooks and MCP server run with. Unset: the hooks run `py`, else `python3` (they run in bash, Git Bash on Windows); the MCP server (`.mcp.json`, no shell) runs `py`, so a machine without `py` (Linux, macOS) needs it: the workspace bootstrap renders it there (the `python3` on PATH, into every `settings.local.json`, `workspace.env` and, unprefixed, the machine-wide places), and keeps a value already set that resolves (in the environment, `~/.claude/settings.json` or the workspace's `settings.local.json`; the Windows Store alias is skipped, so a real `python` behind it is used). Once `py` is there nothing is rendered and nothing removed: a value set earlier stays until removed by hand |

They are set in `.claude/settings.local.json` of the workspace and of every home, and in the
workspace's `workspace.env` for plain shells (`set -a; . ./workspace.env`). To move a home,
change the variable (or `home`) and nothing else.

### `models`: agent tiers

Every academy agent file declares a **tier** in its frontmatter (`tier: base | medium |
large | max`) and keeps a `model:` line: the Agent-tool alias of its tier in the academy's
default map. The workspace decides which model each tier is:

```json
"models": {"tiers": {"base": "haiku", "medium": "sonnet",
                     "large": "opus", "max": "claude-opus-5-6"}}
```

That is the academy default (`DEFAULT_MODEL_TIERS`): Haiku as base, Sonnet as medium,
Opus as large and max. `base`, `medium` and `large` are unversioned aliases, which follow
the latest release with no edit; `max` alone names a version, because it changes (Opus or
Fable, whichever is stronger at the time). **Moving `max`** is one line of the workspace's
map, `"max": "claude-opus-5-6"` or `"max": "claude-fable-5-2"`, then the bootstrap; no code
changes, and no review on record loses its authority in either direction ("Grading
primaries" below). A partial map
is merged over the default. A value is an alias (`haiku`, `sonnet`, `opus`, `fable`) or a full
`claude-...` id; no tier may name a lighter family than the one below it; `inherit` is not
a tier's model. `load_workspace` rejects anything else, and the workspace bootstrap reports
it (`--strict` then exits 1).

The tiers of the agents: `base` for the clerical agents (clerk, paper-liaison, claim-keeper,
lit-request, review-clerk, inbox-clerk, usage-analyst), `max` for the graders and the prover (rigor-reviewer, referee,
experiment-reviewer, prover: the four that ran on Fable before) and the dependency-settler
(#121: it reads the proof as closely as a grader, though it grades nothing), `large` for explainer,
math-writer and developer, `medium` for the rest. `py academy/scripts/models.py list` shows
them all.

**How the map takes effect.** Claude Code reads only `model:` from an agent file (`tier:`
is the academy's key and is ignored by it). It accepts an alias (`sonnet`, `opus`,
`haiku`), a full model id or `inherit` there, and resolves a subagent's model in this
order: the `CLAUDE_CODE_SUBAGENT_MODEL` environment variable, the Agent tool's per-call
`model` parameter, the agent file's `model:`, the main session's model. The options for a
per-workspace map, and the choice:

- *Rewriting `model:` per workspace* (bootstrap editing the plugin's agent files, or
  copying them to the project's `.claude/agents/`): rejected. The plugin is a shared
  checkout, so an edit dirties it; a project agent is a separate agent (plugin agents are
  namespaced, `expert:rigor-reviewer`), so a copy would not override the plugin's and its
  prompt would drift from it.
- *`CLAUDE_CODE_SUBAGENT_MODEL`*: rejected; it sets one model for every subagent, which
  removes the tiers.
- *`ANTHROPIC_DEFAULT_OPUS_MODEL` (and `_SONNET_`, `_HAIKU_`)* in a settings `env` block:
  pins what an alias means for every session in that directory, main session included.
  Not used by the academy; a workspace may set it to pin `opus` to a version.
- **Chosen: the Agent tool's `model` parameter, from the resolver.** An agent file's
  `model:` is its tier's default alias, so where the workspace's map gives the same alias
  (this workspace) nothing is passed. Where it differs, the launching skill or session
  passes `model: <launch>` in the Agent call, the value of
  `py academy/scripts/models.py agent <plugin:name> --launch` (or `config_get`'s
  `models.agents`). The per-call parameter takes an alias, so a tier named by a full id
  launches as its family's alias (`claude-opus-5-6` -> `opus`); the id still decides the
  grading floor. **So the version in the map is not enforced at launch:** which Opus `opus`
  runs is Claude Code's choice (its version, the session, `ANTHROPIC_DEFAULT_OPUS_MODEL`
  above, which is the way to pin it). What is certain is afterwards: every review records
  the exact id it ran on, and counts by that.
- **In a workflow** (the Workflow tool's scripts, which cannot read workspace.json) the
  calling skill passes `args.models`, the JSON object
  `py academy/scripts/models.py launches` prints (the agents the map overrides, and those
  tiers as `tier:<tier>`), and the script's `launch()` sets each such agent's `model`; an agent with no academy file is
  launched by tier, and no script names a model (docs/workflows.md, "Models").
- **Max-tier launches** (T-1682): every launch of a max-tier agent (the prover, the three
  graders) goes through one block shared by the workflows that make them (`launchMax`;
  a test pins it identical): the value is the Models block's map entry for
  `"<plugin:agent>"`, the map `args.models` gave or, when none was given, the one that
  block resolved once for the run by `models.py launches` (#83; docs/workflows.md,
  "Models"); an agent the map leaves out runs on its file's model (which is then the
  workspace's), and a value that is no launch alias is resolved by one clerk stage
  running `models.py agent <name> --launch`. It launches through
  `launch()` with `exactModel`, which wins over the map (so a value resolved here, or the
  fallback below, is the model the run gets), and nested workflows get the same
  `args.models` as every other agent.
  **The retry** (the human, 2026-12-26: automatic, "only if the model was Fable to begin with and
  the code specified model usage limit"). A max-tier run that returns nothing is relaunched
  **once** on `opus` (`FALLBACK_MODEL`, a fixed alias in the block, not read from the tier
  map) only when both hold on the record Claude Code kept of it: it was launched on Fable
  (`RETRY_FROM`), and it ended on **Fable's own usage limit**. `agent()` returns `null` with
  no reason, so one clerk stage, `cause of <label>`, runs
  `academy/scripts/lost_run.py --label <label> --agent <plugin:agent> --token <t>`, which finds the lost
  run in the workflow's journal and reads the last entry of its transcript. It answers
  `usage-limit` (Claude Code's error entry says "You've hit your Fable limit"), `other` (the
  account's 5-hour or weekly limit, which stops Opus too; another API error; a skip by the
  user) or `unknown` (nothing on record, or several workflows asking about the label whose
  runs ended differently). `other`, `unknown`, an answer that is no verdict, and a run on any
  other model are not relaunched: the run is the non-result it was, and the notes say the cause. A run the map puts on `opus` spends no stage. A run on its agent
  file's model (the map leaves the agent out) is judged by the model on record. The
  relaunch's prompt starts by telling the agent to check what the lost run already did; if
  it returns nothing too, nothing more is launched. The fallback is noted in the run's
  notes, the pass record and the ticket result (`model_fallbacks` in the workflow's result).

The resolver, `academy/scripts/models.py` (read-only): `tiers` (the map), `agent <name>
[--launch]` (tier, model, launch value, whether an override is needed), `launch [names]
[--tier T]` (the launch values as one JSON object), `list`, `launches` (a workflow's
`args.models`, above), and
`check` (exit 1 when an agent file has no valid tier or its `model:` is not its tier's
default alias; it names the agents that need the override in this workspace and warns
about floor tiers that give no grading authority). The MCP `config_get` returns `models`:
the tier map and the instance's role's and the academy plugin's agents resolved.

**Grading primaries.** A model is named by its roster label (`model_label`: `fable`;
`opus-<major>.<minor>` for a versioned Opus, `claude-opus-5-6[1m]` and `Opus 5.6` alike;
else the bare family). A review counts at full strength when the label of **the exact model
id it records** is a primary. One recorded as a bare `opus`, or as a major alone
(`claude-opus-5`), names no version and counts for nothing (`roster-rules.md`, "Graders
degrade"), whatever the tier map says. The primaries are:

- **The named ones**, `grading.primaryModels`. The default is an explicit choice:
  `fable`, `opus-5.5` and `opus-5.6` (`DEFAULT_NAMED_PRIMARIES`, `PRIMARY_OPUS` in the
  library). An older Opus (4.8, 4.1, ...) is not one. They do not depend on the tier map,
  so Fable stays a primary while max is Opus, and both Opus versions while it is Fable.
  A version is never dropped from the list: the reviews it wrote would lose their standing.
  **A new Opus release is not a primary until it is added** to `PRIMARY_OPUS` (or to the
  workspace's `grading.primaryModels`). The alias `opus` (the large tier, a max launch, the
  retry) follows Claude Code to the new version with no edit here, and nothing warns, since
  the map still says `opus`: until the version is added, the graders that ran on it count as
  a fallback model (at most PLAUSIBLE or GAP). Add it when a review first records it.
- **The floor's**: what the tiers from `grading.minTier` (default `large`) up are mapped
  to. The alias `opus` stands for the Opus versions the academy names, so an unversioned
  `large` is valid and warns about nothing. A versioned id stands for itself, so a newer
  Opus at max (`claude-opus-6-0`) grades at once, with no code change. An older Opus, an id
  with no minor version or a Sonnet gives nothing.

`academy_common.model_warnings`, printed by the bootstrap, the session start and `models.py
check`, says when a floor tier gives no authority, and when a primary comes from the map
alone (that newer Opus): its reviews would stop counting once the tier moves on, so it names
the `grading.primaryModels` line to add. (For every workspace: add the version to
`PRIMARY_OPUS`.) Named primaries are reduced to their labels, and `primary_models()` gives
the same answer for a loaded and a raw workspace dict.

**Usage.** The usage report's "heavier than declared" check compares the models an agent
ran on with the workspace's model for its tier (`usage_report.py`, `declared_models`).

### `compute`: remote workers and gateways

The machines experiments run on belong to the workspace, not to the academy: the plugins
ship the mechanism (an ssh transport, the `fsq` queue runner deployed from the Scientist
plugin, pluggable gateway checks; `scientist/scripts/workers.py`) and no machine of their
own. A Scientist home names a worker; the worker's values live here, once:

```json
"compute": {
  "workers": {
    "remote-a": {"transport": "ssh", "host": "remote-a", "user": "ada",
                 "remoteRoot": "~", "maxJobs": 1,
                 "conda": {"prefix": "/data/ada/miniforge3", "env": "sci"},
                 "gateway": "site-vpn"}
  },
  "gateways": {
    "site-vpn": {"kind": "vpn", "client": "globalprotect", "check": "globalprotect",
                 "portal": "vpn.example.org", "probeHost": "remote-a.example.org:22",
                 "owner": "Ada", "onDown": "ask {owner} to connect {gateway}"}
  }
}
```

| Key | Req. | Meaning |
|---|---|---|
| `workers.<w>.transport` | no | `ssh` (the only transport; default) |
| `workers.<w>.host` | yes | ssh host or alias (an `~/.ssh/config` alias may carry user and key) |
| `workers.<w>.user` | no | ssh user; the destination becomes `user@host` |
| `workers.<w>.remoteRoot` | no | Where homes are cloned on the worker: a home's remote repo is `<remoteRoot>/<home folder name>` (default `~/<home folder name>`); a profile's `repo` overrides (set it when the home is also used from a worktree with another folder name) |
| `workers.<w>.conda` | no | `{prefix, env}`: the Miniforge prefix and the conda env jobs run in (`env.py setup` creates it, the runner activates it) |
| `workers.<w>.maxJobs` | no | Runner concurrency cap, 1..3 |
| `workers.<w>.gateway` | no | A key of `gateways`; none means the worker is reached directly |
| `gateways.<g>.kind` | yes | `vpn` or `none` |
| `gateways.<g>.check` | vpn | How "up" is decided, locally, before anything is sent: `globalprotect` (the adapter's status on Windows via `vpn.ps1`, else the `globalprotect` CLI), `openconnect` (an `openconnect` process runs), `tcp-reachable` (a TCP connection to `probeHost` opens within `timeoutMs`, default 4000), `command` (`command`, a shell line, exits 0 up / 1 down). Default: `client` |
| `gateways.<g>.client`, `portal` | no | The VPN client and the portal the human connects to (for the human; `client` is the default `check`) |
| `gateways.<g>.probeHost` | tcp-reachable | `host:port`; also what `env.py gateway --probe` connects to after a local check says up |
| `gateways.<g>.adapter` | no | `globalprotect` on Windows: the adapter match (default `PANGP\|GlobalProtect`) |
| `gateways.<g>.owner` | no | Who can bring the gateway up (default `human.name`) |
| `gateways.<g>.onDown` | no | What the agent tells the human when the gateway is down; `{owner}`, `{human}`, `{gateway}`, `{worker}` are filled in (default "ask {owner} to bring up {gateway}; jobs for {worker} wait in the queue") |

A gateway that is down means "queued, not failed": jobs wait in the home's queue, the
agent repeats the `onDown` and stops. `env.py list` shows the resolved profiles and any
problem of the block; `env.py gateway` runs the check alone. The workspace bootstrap
copies `compute` from `workspace.template.json` into `workspace.json` unchanged (it holds
no paths of the local machine).

Adding an instance means one row here plus one `academy.json` in its home
(`/academy:init`). The two must agree on `role`, `instance`, `domains` and `ns`;
`session_start` reports any disagreement.

## 2. `.claude/academy.json`: common keys

| Key | Type | Req. | Default | Meaning |
|---|---|---|---|---|
| `schema` | int | yes | | `1` |
| `role` | enum | yes | | `author` \| `researcher` \| `expert` \| `scientist` |
| `instance` | str | yes | | `<role>@<name>`; its prefix equals `role` |
| `domains` | list of str | yes | | Pack names; the same as in workspace.json |
| `ns` | str | iff `registry.profile != "none"` | | This home's claim namespace |
| `workspace` | abs path | no | lookup order above | Override for `workspace.json` |
| `paths` | map key → pattern(s) | yes | `{}` | Named path sets; per-role required keys below. `paths.verifyChecklist` (any role with a registry, default `.claude/rules/verification-checklist.md`): the home's own checklist the rigor review and `/researcher:settle` read, when it has one |
| `registry` | map | yes | | See below |
| `budget` | map | no | see below | Per-run limits |
| `gate` | map | no | see below | Commit and build gates |
| `<role>` | map | yes | | The role block (`author`, `researcher`, `expert` or `scientist`) |

**`paths`.** Each value is a pattern or a list of patterns.
- A pattern without `*`/`?` matches that file, or everything under it if it is a
  directory.
- `*` matches within one segment, and `**` matches any number of segments.
- Matching is case-insensitive on Windows.
- `path_in_role(p, cfg, "tex")` answers "is `p` one of this home's tex files";
  `path_in_role(p, cfg, cfg["role"])` answers "is `p` in this home at all".
- `views` lists the generated files, which `generated_view_guard` protects.

**`registry`:**

| Key | Type | Req. | Meaning |
|---|---|---|---|
| `profile` | `paper` \| `notebook` \| `lab` \| `none` | yes | The engine's per-home rule set (plan section 6). `s1` and `s1-kb`, the older names of `notebook`, are still accepted |
| `prefixes` | map prefix → name | no, default none | `notebook` rule set: the id prefixes, in display order (ids are `PREFIX-<number or token>`; `Q` also admits `Q<n>`; `EX` is reserved for examples and `DIR` for directions when listed). Without it any slug id is allowed |
| `assumptionGroups` | map prefix → name | no, default none | `notebook` rule set: the prefixes of assumption records and the heading of each group in `views/assumptions.md`. Without it assumptions are one ungrouped list |
| `root` | path | iff profile != none | Directory of the object files |
| `db` | path | no, default `.claude/academy.sqlite` | Derived SQLite + FTS index (gitignored) |
| `statusKeeper` | bare agent | no, default `claim-keeper` | The only agent that sets a status |
| `legacy` | map | no | Old command lines kept alive by shims during migration |
| `check` | command | no | Replaces the engine's `check <file>` in the record hook (`{file}` is the record); for tests |
| `build` | bool | no, default from the profile (`notebook`: true) | Whether the record hook follows an edit with a blocking `build` |

The engine is `academy/registry` (`py -m registry --repo <home> <command>`, cwd
`academy/academy`); `profile` picks its rule set (`lab`, `paper`: engine profile
fsl-claims; `notebook`: s1-kb). A home without academy.json gets the rule set named like
its workspace `ns` (an old alias included), else `lab`. `db` is not used yet: the engine builds its SQLite in memory for every
query, and s1-kb's `build` still writes `kb/kb.sqlite`.

*R6 (Group D, 2026-09-28):* the s1-kb profile reads a home in the notebook layout when it
has an `objects/` folder: records under `objects/<kind>/` (the record's `kind` must match
its folder), directions with prefix `DIR`, experiment audits under `audits/<subject>/`
beside `computation/verdicts/` (both accepted by `set-status --verdict`), and `build`
writes `views/` (`assumptions.md`, `INDEX.md`, `directions.md`, `graph.md`,
`rests-on.md`). Without `objects/` it reads the old layout (`claims/`, `assumptions/`,
`examples/`). The lab and paper homes keep `claims/<ns>/`.

*Phase 7 (2026-09-28, P-0004 D9 / P-0005 D8):* the 19 s1 claim verdicts are in the
Expert's library, `<library>/reviews/s1/<claim>/`, and s1 records cite them as
`file:expert@main/reviews/s1/<claim>/<file>.md`. `set-status --verdict` (and MCP
`claims_set_status`, `grounds.verdict_file`) accepts such a ref, or a path into the
library's `reviews/`, as the verdict anchor; the instance's home comes from
workspace.json (`registry/core/workspace.instance_home`, a worktree sibling first).
`check` reports a review ref whose file is missing. The old copies in the notebook's
`computation/verdicts/` were deleted in phase 8.

**`budget`:**

| Key | Type | Default | Meaning |
|---|---|---|---|
| `itemsPerRun` | int 1..3 | 3 | Most tickets one inbox run takes (a campaign lifts the cap) |
| `serial` | bool | true | Items run one after another |
| `orchestratorModel` | model | `sonnet` | Model for skill orchestrators |
| `maxModel` | model | `fable` | Heaviest model any agent in this home may use |
| `ticketDefault` | `{runs}` | `{1}` | Budget written into new tickets when the sender gives none. A `max_model` here is ignored: an agent runs on its agent file's model (T-0071) |

**`gate`:**

| Key | Type | Default | Meaning |
|---|---|---|---|
| `commit` | `strict` \| `normal` \| `warn` \| `off` | `normal` | `commit_gate` mode: strict fails on warnings, warn reports what would block without blocking (Author and Scientist gates), off disables |
| `build` | bool | true | `build_gate` runs on SubagentStop of a writer agent (author) |
| `baseline` | path \| null | null | Accepted open findings; a finding outside it blocks a commit |
| `branches` | map branch or glob → `{commit}` | `{}` | Per-branch override; `academy-migration` sets `off` (plan 9b). An exact name wins, else the first matching glob in map order (`fnmatch`, case-sensitive, `*` also matches `/`), e.g. `"????-??-??/*/*": {"commit": "warn"}` for work branches |

## 3. Role blocks

### `author`

| Key | Type | Meaning |
|---|---|---|
| `main` | path | The root `.tex` file |
| `build` | `{dir, cmd, lock}` | Output dir, build argv, and the lock file `build_gate` holds against LaTeX Workshop |
| `checker` | `{script, args, strictArgs, statements}` | `check_paper.py` in the plugin and its arguments; `statements` is its generated registry view |
| `theorems` | `{all, provable, commentary, definitions}` | Replaces `THEOREM_ENVS`, `PROVABLE_ENVS`, `COMMENTARY_ENVS`; `definitions` (default `["defn"]`) are the definition environments of the checker's W1 |
| `statusLevels` | list of `{name, env, command, colour, kind, statuses}` | The draft levels. `kind` is `established` (exactly one, the uncoloured level: no `env`, no `command`), `unestablished` (R1: nothing established rests on it; a sketched proof) or `commentary` (not a claim); `statuses` are the registry statuses a statement at that level may carry (a level carrying `sketch` is listed in the registry's "Sketches with nothing depending on them"); `colour` names the legend and mermaid colour. Default: established (black, `proved`), sketch (`sketch` / `\Sketch`, blue, unestablished, `sketch` `proved-modulo`), conjectural (`conjectural` / `\Conjectural`, red, unestablished, `open` `conjectured` `supported`), meta (`meta` / `\Meta`, brown, commentary). Absent: derived from `envs`, `colourCommands` and `colours` with the default meanings (a level named like a default one takes its kind; any other name is commentary). Read by `academy_common.author_status_levels`. **A level of kind `mark`** (opt-in, at most one; #137) is the reword level: `{"name": "reworded", "kind": "mark", "command": "\\Reworded", "strike": "\\Struck", "colour": "violet", "requires": "stale", "generated": true}`. It colours no statement (the statement keeps its status colour, and R1 never reads it): `\Reworded{…}` marks the words changed since the reviewed text, `\Struck{…}` the words removed, on a `proved` / `proved-modulo` claim `registry.py stale` lists. `requires` must be `stale`, `generated` must be `true` (the marks are written and removed by `author/scripts/reword_marks.py`, never typed), there is no `env`, and the macros are exactly `\Reworded` and `\Struck` (every statement hash ignores them: `\Reworded{x}` hashes as `x`, `\Struck{x}` as nothing). With it, `check_paper.py` warns on a stale settled claim without marks (W5) and fails marks on a claim that is not stale (R8). Read by `academy_common.author_mark_level` |
| `envs` | map env → status | Older form of the levels' environments (used only without `statusLevels`) |
| `colourCommands` | map macro → status | Older form of the levels' commands (used only without `statusLevels`) |
| `colours` | map status → colour name | Older form of the levels' colours (used only without `statusLevels`) |
| `preamble` | `{file, end, extraFiles, policy}` | The preamble: `file` (default `main`) up to `end` (default `\begin{document}`), plus `extraFiles` (default none). `policy`: `propose` (default: changes are filed as a proposal for the human), `locked` (the human's alone) or `free`; under `propose` and `locked` `preamble_guard` refuses tool edits of the region, and the human releases a file by hand in `.claude/preamble-release.txt` |
| `labels` | `{prefixes, refCommand}` | Typed label prefixes (default `thm lem prop cor defn eq sec fig`) and the reference command (default `cref`, `Cref` implied; the checker also reads `\ref` and `\eqref`) |
| `notes` | `{maxLines, lineChars, enforce, typed, maxAge}` | The machine-note cap in margin lines (`maxLines`, default 3), quoted by the writers, the sweep and R7, and, when `enforce` is `true` (opt-in; default false), enforced at write time by `note_length_guard` (an edit adding a longer machine note is refused; narrowing passes, and so does a note already in the paper's tex, moved or copied: insert the new copy before deleting the old); `lineChars` (default 30) is the plain-text characters per margin line of that estimate. `typed` (default false): the paper's machine-note macro takes an optional kind, `\Claude[kind]{...}` with kind `prov`, `await`, `human` or `check` (#110), so the writers may write it; the sweep (`sweep.py`) and the checker read typed notes either way. `maxAge` (days, default 14; 0: forever): how long the sweep's cached "checked, still open" verdict holds before the note is judged again |
| `figures` | `{dir, include}` | Standalone figure directory (default `tikz`) and include command (default `\includestandalone`) |
| `bib` | `{acceptedWarnings}` | Bib keys whose BibTeX `Warning--` lines are accepted (default none); the checker's BUILD line counts them apart |
| `mainResults` | `{file, labels}` | The registry's "blocking" section: the `thm:` statements of `file` (default `sections/introduction.tex`) and the `labels` listed (default none) |
| `noteMacros` | `{human: [..], coauthors: [..], machine: [..]}` | Margin-note macros; machine notes are the `\Claude` family. The statement hash ignores every group's calls (2026-12-02; `registry.core.model.note_macros`: the union over the workspace's Author homes, plus `\Claude` and `\cl`): it assumes the workspace is found (`$ACADEMY_WORKSPACE`); without it only `\Claude` and `\cl` are stripped |
| `crlf` | list of patterns | Files written with `newline="\r\n"`; everything else is LF |
| `writers` | list of bare agents | Agents whose SubagentStop triggers `build_gate` |
| `bibWriters` | list of bare agents | Agents allowed to edit `paths.bib` (`bib_gate`) |
| `diff` | `{base, tags, args}` | The coloured-diff PDF of presync (`scripts/paper_diff.py`): `base` a git ref to diff against (default none: the newest tag matching `tags`, default `["shared-*", "round-*", "submitted-*"]`; `--base` overrides); `args` the latexdiff options, replacing the defaults (formula markup off, `tikzcd` / `tikzpicture` replaced whole: what builds on a paper with diagrams; `["--math-markup=whole", "--allow-spaces"]` marks changed formulas where they are plain). Output in `<build.dir>/diff/` |
| `provenance` | map, optional | The provenance marker for what the authors added since the last accepted round (a new claim, an added assumption, a proof following a lead), layered on the status colour: `env` (block environment, default `added`), `command` (short-span macro, default `\Added`), `kinds` (the `%% added: <kind>` tags, default `claim`, `assumption`, `lead-proof`), `removedBy` (default `human`: writers never remove it). Absent, or `"enabled": false`: no marker. Read by `academy_common.author_provenance` |

The tex-convention keys (`statusLevels`, `preamble`, `labels`, `notes`, `figures`, `bib`,
`mainResults`) have the defaults above, which reproduce the conventions before they were
configurable (`academy_common.author_tex`); `academy:init` writes them into a new home.

**Required paths:** `tex`, `bib`, `drafts`, `agenda`, `records`, `views`. (`paths.roadmap`
was required until 2026-09-30, when the roadmap was dropped and the board became the
Author's only queue; a config that still has the key validates and the key is ignored.)

### `researcher`

| Key | Type | Meaning |
|---|---|---|
| `objectKinds` | list | `definition claim conjecture question example assumption direction` (`approach` too, for campaigns) |
| `statusField` | str | The frontmatter key guarded by `status_guard` (`status`) |
| `reviewsHome` | instance | Where proof reviews live (`expert@main`) |
| `lab` | instance | The Scientist instance experiments go to |
| `generalize` | `{maxPerRun, raiseAbove}` | Most generalizations per `/researcher:generalize` run, and the highest status it may set (`conjectured`) |

**Required paths:** `objects`, `proofs`, `journal`, `audits`, `records`, `views`.

### `expert`

| Key | Type | Meaning |
|---|---|---|
| `bibs` | list of `<instance>:<path>` | The bibliographies the librarian keeps |
| `accessLog` | path | Clerk access log feeding `hot.md`: the MCP server appends one line per `library_*` call there, and `hot.py` reads it. Default `.academy/access.log` (derived state, ignored by git); keep it under `.academy/` |
| `hotSize` | int | Entries kept in `hot.md` |
| `web` | `{clerk, librarian}` | Whether each agent may fetch from the web (the clerk never does) |
| `sources` | `{allow: [host...], only: bool}` | The Expert's allowlist of source hosts (2026-10-31): the plugin's default `expert/references/sources.json` plus `allow` (or `allow` alone with `only: true`); a host matches its subdomains. `source_guard.py` (PreToolUse `WebFetch`) refuses the librarian's and the scout's fetches elsewhere; `py source_guard.py --list` prints the list a cloud environment's Allowed domains needs |
| `shards` | map domain → path | `<library>/<domain>/cards` sharding when the library serves several packs |

**Required paths:** `index`, `cards`, `ledgers`, `reviews`, `hot`, `cache`, `views`.

### `scientist`

| Key | Type | Meaning |
|---|---|---|
| `envs` | map profile → profile | Environment profiles, see below |
| `policy` | `{probe, test, run}` → profile | Which profile each kind of work uses; "no laptop compute" is `run` pointing at a remote profile |
| `queue` | `{dir, fsqHome, maxJobs, mcpAdd}` | Local queue state and runner settings; `mcpAdd` is `dry-run` (default: the MCP tool `queue_add` returns the job file it would write) or `on` (it writes it). Filing from the shell is unaffected |
| `checker` | path | The experiment-header checker the hooks run (default: the home's `scripts/check_experiments.py`; the plugin's is `${CLAUDE_PLUGIN_ROOT}/scripts/check_experiments.py`) |
| `experimentTypes` | list | `search measure verify probe` |
| `reportTemplates` | path | Report templates by type (plugin-relative) |
| `knownCases` | str | Validation cases in words, and where they live |

**Environment profile** (`envs.<name>`):

| Key | Kinds | Req. | Meaning |
|---|---|---|---|
| `worker` | (ssh) | — | A worker of the workspace's `compute.workers` (section 1): the profile is that worker's ssh profile (host, user, conda prefix and env, remote repo, maxJobs, gateway); any other key given here overrides the worker's value for this home. `kind` may then be omitted |
| `kind` | all | yes, unless `worker` | `wsl` \| `local` \| `ssh` |
| `distro` | wsl | yes | The WSL distro |
| `conda` | wsl, local | no | The conda env to activate |
| `host` | ssh | yes | ssh host alias |
| `user` | ssh | no | ssh user (`user@host`) |
| `prefix` | all | no | Conda (Miniforge) prefix on that machine; default `~/miniforge3` |
| `env` | ssh | no | Remote conda env name |
| `repo` | ssh | no | Remote clone of the home |
| `maxJobs` | ssh, local | no | Runner concurrency cap, 1..3 |
| `gateway` | ssh | no | A key of the workspace's `compute.gateways`, checked before anything is sent; down means "queued", not an error |
| `preflight` | all | no | The older inline form of a gateway, `vpn:<check>` (e.g. `vpn:globalprotect`) |
| `pushUrl`, `remoteEnv` | ssh, wsl | no | Test stand-ins only (as in the legacy `queue/config.json`): the git URL the job commit is pushed to, and assignments prefixed to every runner call |

The runner is `scientist/scripts/env.py` (`list`, `check <profile> [--live]`,
`run <profile> ...`, `setup`, `gateway` (alias `vpn`), `queue ...`). Wherever it takes a
profile it also takes a `policy` key (`probe`, `test`, `run`) or a legacy target (`wsl`,
`wsl:<distro>`, `ssh:<host or worker>`). It has no built-in profile: a name the home does
not define is refused, with a pointer at `compute`. `setup` installs the packages the
home's domain packs list in `domains/<pack>/computation/env.txt` (and runs the pack's
`env-check.py`). A home with no academy.json yet gets its queue target from
`queue/config.json` (profile `queue`, which must name a `target`) and a `laptop-wsl`
profile.

*Extensions (Group C, 2026-09-28):* `prefix` on every kind (was ssh only),
`pushUrl` / `remoteEnv`, `queue.mcpAdd`, and the `checker` row above (read by
`scientist/scripts/_common.py` since Group B, undocumented until now).

**Required paths:** `package`, `experiments`, `results`, `queue`, `records`, `views`.

## 4. Examples (the four homes)

One config per role, for a workspace whose human is "Ada", with a paper (`paper`), a
notebook (`nb`) and a lab (`lab`). The tests read these blocks, so they stay valid.

### Example: author@main

```json
{
  "schema": 1,
  "role": "author",
  "instance": "author@main",
  "domains": ["translation-surfaces"],
  "ns": "paper",
  "paths": {
    "tex": ["main.tex", "sections/*.tex", "tikz/*.tex"],
    "bib": "references.bib",
    "drafts": "Drafts",
    "agenda": "Drafts/agenda.md",
    "records": "claims",
    "figures": "figures",
    "views": ["Drafts/statements.md", "Drafts/experiments.md", "Drafts/verdicts.md",
              "Drafts/sources.md", "Drafts/related_work.md", "claims/INDEX.md",
              "claims/index.html"]
  },
  "registry": {"profile": "paper", "root": "claims", "db": ".claude/academy.sqlite",
               "statusKeeper": "claim-keeper"},
  "budget": {"itemsPerRun": 3, "serial": true, "orchestratorModel": "sonnet",
             "maxModel": "fable", "ticketDefault": {"runs": 1}},
  "gate": {"commit": "normal", "build": true,
           "baseline": ".claude/paper-gate-baseline.txt",
           "branches": {"academy-migration": {"commit": "off"}}},
  "author": {
    "main": "main.tex",
    "build": {"dir": ".build", "cmd": ["latexmk", "-pdf", "main.tex"], "lock": ".build/.lock"},
    "checker": {"script": "${CLAUDE_PLUGIN_ROOT}/scripts/check_paper.py", "args": [],
                "strictArgs": ["--strict"], "statements": "Drafts/statements.md"},
    "theorems": {
      "all": ["thm", "prop", "lem", "fact", "cor", "conj", "defn", "exc", "rmk", "ex",
              "exer", "quest", "claim", "case", "claim*", "problem"],
      "provable": ["thm", "prop", "lem", "cor", "claim", "claim*"],
      "commentary": ["rmk", "quest"]
    },
    "envs": {"sketch": "sketch", "conjectural": "conjectural", "meta": "meta"},
    "colourCommands": {"\\Sketch": "sketch", "\\Conjectural": "conjectural", "\\Meta": "meta"},
    "colours": {"established": "black", "sketch": "blue", "conjectural": "red", "meta": "brown"},
    "noteMacros": {"human": ["\\ada"],
                   "coauthors": ["\\Bo", "\\Cy"],
                   "machine": ["\\Claude", "\\cl"]},
    "crlf": ["sections/*.tex", "tikz/*.tex"],
    "writers": ["math-writer", "math-editor", "tex-engineer", "figure-maker", "note-sweeper"],
    "bibWriters": ["librarian"],
    "preamble": {"policy": "propose", "extraFiles": []},
    "labels": {"prefixes": ["thm", "lem", "prop", "cor", "defn", "eq", "sec", "fig"],
               "refCommand": "cref"},
    "notes": {"maxLines": 3},
    "figures": {"dir": "tikz", "include": "\\includestandalone"},
    "bib": {"acceptedWarnings": []},
    "mainResults": {"file": "sections/introduction.tex", "labels": ["thm:main"]}
  }
}
```

### Example: researcher@alpha

```json
{
  "schema": 1,
  "role": "researcher",
  "instance": "researcher@alpha",
  "domains": ["translation-surfaces"],
  "ns": "nb",
  "paths": {
    "objects": "objects",
    "proofs": "proofs",
    "journal": "journal",
    "audits": "audits",
    "records": "objects",
    "library": "literature",
    "views": ["views", "INDEX.md", "OPEN.md", "STATUS.md", "site/index.html",
              "kb/claims.json", "computation/verdicts.md", "computation/runs.md"]
  },
  "registry": {"profile": "notebook", "root": "objects", "db": ".claude/academy.sqlite",
               "statusKeeper": "claim-keeper"},
  "budget": {"itemsPerRun": 3, "serial": true, "orchestratorModel": "sonnet",
             "maxModel": "fable", "ticketDefault": {"runs": 1}},
  "gate": {"commit": "normal", "build": false, "baseline": null,
           "branches": {"academy-migration": {"commit": "off"}}},
  "researcher": {
    "objectKinds": ["definition", "claim", "conjecture", "question", "example",
                    "assumption", "direction"],
    "statusField": "status",
    "reviewsHome": "expert@main",
    "lab": "scientist@main",
    "generalize": {"maxPerRun": 3, "raiseAbove": "conjectured"}
  }
}
```

### Example: expert@main

```json
{
  "schema": 1,
  "role": "expert",
  "instance": "expert@main",
  "domains": ["translation-surfaces"],
  "paths": {
    "index": "index.md",
    "cards": "cards",
    "ledgers": "ledgers",
    "reviews": "reviews",
    "hot": "hot.md",
    "cache": ["*.pdf", "*.txt", "*.meta", "*.src/**", "*_eprint.tar.gz"],
    "views": ["hot.md"]
  },
  "registry": {"profile": "none", "db": ".claude/academy.sqlite"},
  "budget": {"itemsPerRun": 3, "serial": true, "orchestratorModel": "sonnet",
             "maxModel": "fable", "ticketDefault": {"runs": 1}},
  "gate": {"commit": "off", "build": false, "baseline": null, "branches": {}},
  "expert": {
    "bibs": ["author@main:references.bib"],
    "accessLog": ".academy/access.log",
    "hotSize": 50,
    "web": {"clerk": false, "librarian": true},
    "shards": {}
  }
}
```

### Example: scientist@main

```json
{
  "schema": 1,
  "role": "scientist",
  "instance": "scientist@main",
  "domains": ["translation-surfaces"],
  "ns": "lab",
  "paths": {
    "package": "labpkg",
    "experiments": "experiments/*.py",
    "results": "results",
    "queue": "queue",
    "records": "claims",
    "tests": "tests",
    "docs": "docs",
    "views": ["claims/INDEX.md", "claims/index.html"]
  },
  "registry": {"profile": "lab", "root": "claims", "db": ".claude/academy.sqlite",
               "statusKeeper": "claim-keeper"},
  "budget": {"itemsPerRun": 3, "serial": true, "orchestratorModel": "sonnet",
             "maxModel": "fable", "ticketDefault": {"runs": 1}},
  "gate": {"commit": "normal", "build": false, "baseline": null,
           "branches": {"academy-migration": {"commit": "off"}}},
  "scientist": {
    "envs": {
      "laptop-wsl": {"kind": "wsl", "distro": "Ubuntu", "conda": "flatsurf"},
      "local": {"kind": "local", "conda": "flatsurf"},
      "remote-a": {"worker": "remote-a"}
    },
    "policy": {"probe": "laptop-wsl", "test": "laptop-wsl", "run": "remote-a"},
    "queue": {"dir": "queue", "fsqHome": "~/fsq", "maxJobs": 1},
    "experimentTypes": ["search", "measure", "verify", "probe"],
    "reportTemplates": "${CLAUDE_PLUGIN_ROOT}/templates",
    "knownCases": "the square torus, the 3-square L in H(2), the Eierlegende Wollmilchsau, the double pentagon, and the worked cases in tests/"
  }
}
```

## 5. Validation summary

`validate_config` rejects a config when any of the following holds:

- `schema` is not 1, or `role` / `instance` is bad or they disagree;
- `domains` is empty;
- `registry.profile` is unknown, or `ns` is missing when a registry is used, or
  `registry.prefixes` / `registry.assumptionGroups` is neither a map nor a list;
- a required path key for the role is missing, or the role block is missing;
- `budget.itemsPerRun` is outside 1..3, or a model name is unknown;
- `gate.commit` (or a branch override) is outside `strict | normal | warn | off`;
- for an author: `statusLevels` is not a list of levels with word names, kinds among
  `established | unestablished | commentary | mark`, exactly one `established` level (with no
  env or command), an env or a command on every unestablished or commentary level, and at
  most one `mark` level (no env, `command` `\Reworded`, `strike` `\Struck` if given,
  `requires: "stale"`, `generated: true`); or `preamble`, `labels`,
  `notes`, `figures`, `bib`, `mainResults` is not an object, `preamble.policy` is outside
  `propose | locked | free`, a list key is not a list of strings, `notes.maxLines` or `notes.lineChars`
  is not a positive integer, `notes.maxAge` is not a non-negative integer, or `notes.enforce` or
  `notes.typed` is not a boolean
  (`academy_common.validate_author`);
- for a scientist: any profile `kind` is outside `wsl | local | ssh` (a profile with
  `worker` may omit it), an ssh profile has no `host`, a wsl profile has no `distro`,
  a `worker` is empty, or a `policy` entry names no existing profile. Whether the
  worker exists in the workspace's `compute` is checked by `env.py` (`list`, `check`)
  and `env_check`, not here.

`load_workspace` rejects a workspace whose `models.tiers` names an unknown tier, a value
that is not an alias or a `claude-...` id, or a tier lighter than the one below it; whose
`grading.minTier` is not a tier or `none`; whose `grading.primaryModels` is not a list of
names; or whose effective primaries are empty (`academy_common.model_problems`).

Unknown extra keys are allowed, for forward compatibility. `session_start` prints the
problems and stays silent otherwise.
