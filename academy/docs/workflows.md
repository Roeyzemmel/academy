# Workflows: the academy's sequencing rules in code

The harness's **Workflow** tool runs a JavaScript script that launches subagents
deterministically (`agent()`, `pipeline()`, `parallel()`, structured results by schema).
Since 2026-10-31 (the human's decision) the academy moves its sequencing rules out of skill and agent
prose and into such scripts. A rule that a model had to remember ("B only if A is
CONFIRMED") becomes a branch the model cannot take, and the prose loaded into every
session gets shorter. Prose keeps what still needs judgement (how to write a record,
how to route a finding). Hooks keep doing what they did: landing verdicts and keeping
reviewers blind.

## What the 2026-10-31 pilot established (B0)

- **Where the scripts live.** Named workflows come from `.claude/workflows/` and from
  each plugin's `workflows/` folder, registered as `<plugin>:<meta.name>`. A few turns
  after `expert/workflows/verify.js` was committed, the same session listed it as
  `expert:academy-verify`, but a pilot copy written into `.claude/workflows/` mid-session
  was not found by name. When the registry refreshes is not documented, so the skills
  invoke each workflow by **`scriptPath`**
  (`${CLAUDE_PLUGIN_ROOT}/workflows/<name>.js`), which works in every session and
  checkout. The registered name is an alias.
- **Plugin hooks fire for workflow agents.** An `agent(..., {agentType:
  'expert:rigor-reviewer'})` keeps that agent's `agent_type`, so the expert plugin's
  `SubagentStop` hook (`land_verdict.py`) landed its VERDICT block as `A.md`, with run
  id and model, exactly as for an `Agent` launch.
- **Workflow agents keep their definition.** The agent ran with its declared tools only
  (Read, Grep, Glob and its MCP read tools; no shell, Write or Edit) and under its own
  instructions. The pilot did not exercise the PreToolUse blind guard, because the
  reviewer itself refused to read `reviews/`. The guard is the same plugin hook
  mechanism.
- **The MCP server sees a workflow agent as itself.** A workflow agent of type
  `expert:clerk` called `workspace_get`, and the server reported the caller
  `expert:clerk`, verified, acting for the workspace's Expert instance. So `mcp_write_gate`'s caller record,
  `permissions.json` and the ticket chain apply to workflow agents unchanged. A relay
  launched by a workflow files its child as itself, a liaison.
- **Plugin agents and workflows refresh during a session, with a delay.** An agent file
  added mid-session was not a valid `agentType` a few minutes later; the workflow then
  failed at once, before any agent ran. Later in the same session both new clerks, and the
  plugins' workflows (as skills `<plugin>:academy-<name>`), were listed. So a fresh agent
  may need a later turn, or a new session.
- **A workflow agent is not launched through the `Agent` tool.** So a PreToolUse hook
  on `Agent|Task` sees only hand launches. That is what `review_launch_guard.py` uses.
- No filesystem in the script: every file operation is an agent stage, and the script
  checks the structured results it gets back (pass names, hashes, run files).

## The pattern

1. A clerical **prepare** stage (the role's chair or relay agent, `effort: 'low'`)
   returns the ids the run needs. The script validates them (the same regexes as the
   hooks).
2. The graders are launched by the script with `agentType` (their own model, tools and
   hooks) from a **brief built in code**, so run B's brief is A's byte for byte.
3. A **table** stage runs the decision-table script and returns its JSON. The script
   branches on it: it never branches on a model's reading.
4. A **conclude** stage writes the record, the evidence, the proposal, the tickets and the
   packet. It cannot launch agents (no `Agent` tool), and the script checks afterwards
   that no run it did not launch appeared.
5. A **PreToolUse guard** refuses the hand launch of the graders, with an opt-out the
   human sets (`ACADEMY_ALLOW_MANUAL_REVIEW=1`).
6. Tests run the script under node with a fake `agent()` (`expert/tests/test_verify_workflow.py`).

## The workflows

| workflow | script | state |
|---|---|---|
| proof review (`/expert:verify`) | `expert/workflows/verify.js` | done 2026-10-31, with `review_launch_guard.py`. A CONFIRMED A with `launch_b` launches B at once; a falsifier is triggered by a GAP verdict (A, or B after a CONFIRMED A), never a gate between A and B: with no clean falsifier on record for the statement hash and none pending, the chair files the request (to the Researcher `decision_table.researcher_for` names, naming the blocking step and the hash) alongside the follow-up repair, blocking nothing (2026-11-20). An A CONFIRMED with `add_dependency` (an existing result: `ns:id` or `bib:key#pinpoint`) pauses the pass: a repair to the producer (`prove` to the Researcher, `apply` to the Author for a paper's tex proof, #179), marked `amendment for verify T-NNNN pass P`, the verify ticket blocked on it; on the rerun B runs in amend mode (told the suggestion only, `reviews.py amend-brief`) only once that repair ended delivered or closed, the attempt differs from the one A reviewed, and each dependency is declared with its pinpoint; A + B are the two verdicts (`decision_table.py` mode amend), on a structured record too (decided whole, not per item, #182); a table that says `awaiting-b` and still names a suggestion launches no B (`table-anomaly`). Two CONFIRMED runs on differing inputs (#121, the table's `settle-dependencies`; the retired `confirmed-union` wiring of 93e5325 is gone): a stage writes `S-table.json`, one `expert:dependency-settler` run (through `launchMax`) classifies each differing input in the fixed order, a stage writes its report and record (`S.md`, `S.json`) and runs `settle_deps.py check` then `apply` (one retry of the settler with the problems; invalid twice is a `disagreement` with an anomaly). `confirmed-settled` files the declaration repair (the amendment's marker, so prove.js files no verify ticket; it carries the routine and remark notes), a `cite` ticket per missing source and, for a paper remark, a `write` ticket to the Author, none blocking anything, and the concluder proposes apply's status with apply's grounds; a stop is a `disagreement` with the settler's classification for the human. The new stages' schemas require no field (code defaults). A stepped proof (#127, phase 3c): the prepare stage runs `reviews.py steps-json` after opening the pass, which writes the attempt's `steps.json` (from `registry.py steps --json`) into the pass folder once and prints the step skeleton; the blind briefs (A and B, identical) carry the skeleton and ask for the `steps:` line, one word per level-1 step; `decision_table.py` reads `steps.json` beside the runs and checks the words against the items (D5 (B): `steps-incomplete`, an item read at the weaker word of its closure, a `blocking` that names no GAP step, the closure's modulo and hypotheses against the run's (D8 (b)), each an anomaly; a disagreement names the steps where A and B differ); a prose proof is unchanged. A paper statement's attempt (#176): its proof is the tex, so in a blind pass the prepare stage also runs `reviews.py snapshot`, which records the statement and proof (`attempt.json`, rewritten until a run lands, then kept) and says whether the proof hash changed since; the amendment counts only when it did, the repair, an `apply` ticket to the Author, asks for the tex proof amended (#179), a `paper:` claim with no snapshot stops before run A with an anomaly, and with nothing on record the human is offered only what can succeed (the attestation `--attest`, or a fresh pass) |
| experiment review / settle (`/researcher:review-experiment`, `/researcher:settle`) | `researcher/workflows/review-experiment.js` | done 2026-10-31, with the researcher's `review_launch_guard.py` and the clerk agent `review-clerk`. Modes `review`, `settle-audit` (at most three re-derivation tickets, filed by lead-researcher and read back), `settle-review` (a verify ticket only for a candidate whose re-derivation came back) and `settle-conclude`; the brief is `reviews.py brief`'s text, pinned by a test |
| all inboxes (`/academy:inbox` and the four role inboxes, `only: [instance]`) | `academy/workflows/inbox.js` | done 2026-10-31, with the clerk `academy:inbox-clerk`. A listing with no instance, or with an instance whose `waiting` is above 0 and no rows (without `ids`), is a failed stage: listed once more; no instance twice ends the run with `list_failed` and says so, never "nothing to do" (#94, 2026-11-20). The test-engineer's verdict on a `code` ticket is the structured field `verdict` (`approved` or `findings`), never read from its prose (#94). It holds the instance order, the cap over the run, one ticket at a time with its `--check` (which runs `ship.py checkpoint`; since #101 a `snapshot` stage before each ticket that launches an agent lets the check ship the ticket's manifest in every home it changed, as WIP when unfinished or lost: `docs/branching.md`, "The manifest"; since #96 a `lease` stage after the listing names the run, unique, and leases its instances' homes, an instance another live run holds is skipped, and the leases are released at the end: "Parallel runs" there), the stop on a lost agent and every route of `routes.py`. Relays: the forward leg is the relay's decision and child, then the script's chain check and conclusion; the return leg is made without the relay. verify, review-experiment (and settle's first leg), prove, cite, explore, generalize, referee, domain, notes and the experiment's design leg run nested, each given the ticket's home and instance ("The home a nested workflow works in", below). With `loop: true` the inbox passes over every instance until nothing moves; a ticket that needs the human is set aside as a gate and the others go on, and the gates come back together as `for_main`. What comes back is only a human gate: an experiment header to approve, a script to commit, a rendered report to see, a ticket with no route, a campaign's decisions; and one hand-off (T-1271, 2026-11-16): a Researcher ticket whose lead-researcher needs a proof attempt (an agent inside the run has no Agent or Workflow tool) comes back as `/researcher:prove` with its `args` (`handback: lead-researcher`), the claim checked by `registry.py statement` (a ticket with no registry claim: the lead registers it with `claims_new` first), the falsifier the lead reports noted on the ticket's thread for prove.js, the ticket left `in-progress`, never blocked on the human. No falsifier is needed before the hand-back (2026-11-20, the human's design): with none on record the hand-back is the same, its `why` says so and `pending` names falsifier tickets still open; a failed attempt or a GAP verdict triggers it |
| prove (`/researcher:prove`, and nested from the inbox for a `prove` ticket) | `researcher/workflows/prove.js` | done 2026-10-31: an attack-only run first, the outcome read from the attempt file by the clerk, a verify ticket filed by the prover (a liaison) only for a complete attempt and checked by the script, nothing above `sketch`. Since 2026-11-20 (the human's design): the attempt never waits for a falsifier; a falsifier is triggered by a failed attempt or a GAP verdict. With a ticket the state stage first runs `prove_inputs.py subject` (#189): a claim that is not what the ticket asks to have proved (a `new:<ns>` ticket's inputs, any ref of an ambiguous one) is `not-started` (`subject_refused`) and the ticket is left untouched. The state stage says whether one is on record (on the claim, a declared input or the parent lead, or waived by the human on the ticket, #117) and whether one is pending; an attempt that is not complete (failed, or with gaps or undeclared dependencies after the fix round, an incomplete amendment included) on a claim with neither gets one only when it is failed or has a gap classed `fix-unclear` or `needs-assumption` (#126, the human, 2026-11-21: each gap is read with its class, the prover's tag or the clerk's reading; `fix-known` gaps, undeclared dependencies and a dependency on unreviewed declared inputs file none, `falsifier_skipped`; a `fix-known` gap resting only on declared inputs is no gap, so a complete attempt modulo them goes to verify naming them, `inputs_to_settle`, and after the verify ticket each such input is linked to the open verify or prove ticket that settles it or gets one, filed by `lead-researcher` from `prove_inputs.py inputs` and checked by the clerk, `input_tickets`; a template-only attempt is `lost`; a scoped waiver of the human's, a dated line in the ticket's cowork plan or a `researcher.falsifierWaivers` entry of the home, read by `prove_inputs.py waiver` only when one would be filed, files none, `falsifier_waiver`: 2026-11-27): `lead-researcher` (a researcher->scientist liaison; the prover is none) files an `experiment` or `test` ticket to the Scientist targeting the failed step, checked by the clerk; the delivery is unchanged and names it (`falsifier_ticket`). A lost run files nothing. The result (`falsifier_on_record`, `falsifier_source`) and the verify ask say whether one is on record. A clerk stage lists the related registry statements (paper and notebooks) and a second one confirms each id with `claims_show` (an unconfirmed one is dropped and noted; duplicates and the claim itself are dropped by the id with its namespace); at most twelve, proved and proved-modulo first (`related`), go into the prover's brief: cite each that does the work, never reprove a proved one, say for each "used as input" or why not. The attempt declares its `dependencies:` in its frontmatter (ids and `bib:<key>#<pinpoint>`, the same items as its inputs); a complete attempt without the list, with an input it uses left out of it, or with an empty list next to inputs it uses, gets one fix round (the prover fixes the frontmatter of the same file, the clerk reads it again) and, still undeclared, is incomplete and filed for no review; the verify ticket names the dependencies in its refs and ask (`dependencies` in the result). A repair (`mode: repair`, or a ticket the state stage reads as one) is attempted whatever the status; a `proved` claim with no repair asked is never delivered (#85): it returns `already_proved`, which the inbox hands back with `args` (`mode: repair`, `handback: prove`). A repair a verify pass asked for (the marker `amendment for verify T-NNNN pass P`, or `args.for_verify`) files no verify ticket and delivers with the attempt's path (`amendment-delivered`); an incomplete one is blocked on the human (`amendment-incomplete`). Any other repair records, before its attempt, what its status rests on (a `repair before` clerk stage: the last confirmed pass, the proof it reviewed and that proof's hash); after an incomplete attempt a `repair after` stage hashes the statement and that proof again, and a changed record with a review standing on the old text (proved, proved-modulo or a confirmed pass) gets a verify ticket from `lead-researcher`, checked by the clerk: reword mode (`Verify <claim> (reword of <pass>)`, which the inbox passes to `verify.js` as `mode: reword`, `base_pass`) when only the statement moved over a confirmed pass, else blind with the reason (no confirmed pass, or a proof not comparable); a changed proof files nothing and says, in the result and a thread note, that the status no longer stands on the reviewed text and a verify follows the next complete attempt (`record_stale`); unchanged, the result names why none is needed (`record_verify_why`); a complete repair's own verify ticket covers the new text (#85). The step form (#127 phase 3d, the human's decisions of 2026-12-02): for an attempt that declares `form: steps` or writes steps, or that may owe the form, a clerk stage runs `registry.py steps <claim> --attempt <path> --json --prove` and returns its `prove` object and exit code (checked against each other; unreadable, a stepped attempt is incomplete); its violations are `fix-known` gaps, except those of kind `dependencies` (the declared list against the `BY` lines, an id a step cites and declares nowhere), which get the one fix round and are then `dependency_gaps`: in the step form `BY`, `DEF` and `dependencies:` declare, never the Inputs prose (#188); its `## Gaps` entries replace the clerk's reading of the items naming a step (the gap schema gains `step`), and `complete` stands only on a clean parse; a `fix-unclear` / `needs-assumption` GAP step's falsifier states the step as the conjecture to attack, several in one falsifier, each named (`falsifier_steps`); D4 (b): a repair answering a GAP verdict whose `blocking` names no step (`gap_verdict`, `gap_blocking` from the state stage) is briefed to write the step form, and it or a composite proof kept together that comes back in prose is incomplete ("the step form is required (D4)"); the inputs stage passes `--attempt` so each input's ticket names the steps and items using it (`steps` in the result) |
| campaign and cowork (`/researcher:campaign`, `/academy:cowork` step 3) | `academy/workflows/workplan.js` | done 2026-10-31, one script with shared components (caps, state, next actor, stop rules, report) over `academy/lib/workplan.py`. Campaign: the seeding, then rounds of blind provers, `--agents` per round, the artifact check, the lead's update, cross-pollination after two rounds per survivor, reseeding after a failed wave. Cowork: one pass per call (the next actors of its released tickets within `--agents`); the human is asked between passes. The inbox runs nested (`nested: true`: its own nested routes come back as `for_main`); a campaign's rounds end at a lead-researcher hand-back (`for_main.handback`, T-1271), which the session runs before calling again; any other `for_main` (the cost gate, a route that cannot nest) is reported and the rounds go on |
| citation (`/expert:cite`, and nested for a `cite` ticket) | `expert/workflows/cite.js` | done 2026-10-31: one librarian run briefed by the script (one retry when it returns no result or throws, then `lost` with a thread note, never an error that ends a nesting inbox: #94, 2026-11-20; after a retry `cards.py dups` counts the bib entries and cards, and a duplicate is `lost` too); the card checked by `cards.py validate` with one fix; the packet and the delivery only after the check; a mismatch reported first as a mathematical finding, an unreachable source as an unverified input, parked on the human; `from_human` (#108, 2026-11-21) resumes a parked ticket with what the human read: the material recorded by `handback.py` in the register `<key>.human.md` (a sha256 per record; a text checked against the human's words), the card `read_from: human-supplied` naming its records (`handback:`) and validated with `--expect-read-from` (every fragment, narrow fold), the ticket unparked and delivered in two stages, or left parked with what is still missing |
| explore (`/researcher:explore`, and nested for a `question` ticket) | `researcher/workflows/explore.js` | done 2026-10-31; order 2026-11-20 (the human's ruling, #87): the items from `notebook.py next` (at most three), one lead-researcher briefed with ids only, one step per item in prove's order: prior art, then prove (the claim checked by `registry.py statement` and handed back as `for_main` `/researcher:prove` with `args`, `handback: lead-researcher`, `runs` for several; the ticket stays in-progress and prove.js delivers it; nested from the inbox, the hand-back is passed on to the main session), and a falsifier only after a failed attempt, an attempt with a gap classed `fix-unclear` or `needs-assumption` (#126; the clerk counts them, `falsifying_gaps`), or a GAP verdict (the trigger read by a clerk; one on any other trigger is an anomaly); the script checks the falsifier's ticket and today's journal, and delivers a ticket only on an artefact the clerk found (a ticket, an object, a notebook file), named in its result; with none it stays in-progress with a thread note (`no-artefact`) |
| generalize (`/researcher:generalize`, and nested for a `generalize` ticket) | `researcher/workflows/generalize.js` | done 2026-10-31: `generalize.py source` refuses an uncleared review; one prover writes only the proposals file; `validate` with one retry, then the failing proposal is dropped; `create --apply` and the packet by the clerk; lead-researcher (the researcher -> scientist liaison) files the falsifier tests `generalize.py tickets` prints, the script checks a test names each conjecture and delivers |
| referee (`/expert:referee`, and nested for a `referee` ticket) | `expert/workflows/referee.js` | done 2026-10-31: the PDF checked fresh by the clerk (rebuilt when stale, never under `author.build.lock`); the cold brief built in code from facts only; a hand launch refused by `review_launch_guard`; the packet landed by `land_referee`, found and linked by the script |
| domain pack (`/expert:domain`, and nested for a `notation` ticket) | `expert/workflows/domain.js` | done 2026-10-31: one change per ticket (a second is split off, noted in the thread); one librarian run; the `git diff` of the pack checked against the change's files and the new `CHANGELOG.md` line, a mismatch parking the ticket on the human; a `notation` packet when other instances rely on the change |
| notes (`/author:notes`, and nested for a returned referee ticket) | `author/workflows/notes.js` | done 2026-10-31: the inventory from git; one classifier that files nothing; every proposed ticket through `routes.check_filed` (`routes.py --check-filed`) and the kind rules, one retry; exactly the checked tickets filed and read back; the four lists computed in code |
| experiment (`/scientist:experiment`; its design leg nested for an experiment ticket) | `scientist/workflows/experiment.js` | done 2026-10-31: modes design, build, queue, report, file, with the human gates unskippable: no body before the header is approved, nothing queued before the human commits, nothing filed before the human saw the rendered packet; `lab.py check --strict` and `report.py check` each with one fix round |
| literature watch (`/expert:litwatch`) | `expert/workflows/litwatch.js` | done 2026-10-31: return-only scouts in parallel (`parallel()`), hits deduplicated in code, one writer, a file written elsewhere is an anomaly. The first fan-out of read-only work |
| weekly usage and error settle (`/academy:usage --weekly`) | `academy/workflows/weekly.js` | done 2026-10-31: usage-analyst stages data / write / settle; the script drops a grader's downgrade and a downgrade that is not a lower tier, keeps at most three decisions (regressions first), and settles only after `packets.py show` finds the filed packet |
| maintenance round on the plugins (`/academy:maintain --workflow`; without it the session does the round itself) | `academy/workflows/maintain.js` | done 2026-11-14: `maintain.py survey` gives the candidates (ledger families, commands over budget, unreadable definitions); the script applies the plan's rules (a usable topic, a file, a measure, the cap), puts tasks that share a file in one stacked lane and runs the lanes side by side, each task developed in its own worktree, reviewed by another agent, one fix round, pushed through the gate; `maintain.py union` gates the lanes together. Returns the pull requests for the session to open |

## What the first live loop taught (2026-10-31)

- `inbox.py --json` cuts the list at `itemsPerRun`, and `--all` (304 rows) is too long for the list clerk to transcribe (it returned one instance of five). So a run with `ids` lists with `--ids` (the ids, the tickets handled and their children, filtered in the script, no cut) and skips pending blocked rows.
- A row carries `to`, `parent` and `final_to` (`academy_common._row`): `follow` needs the parent, and a row the list clerk put under an instance it is not addressed to is dropped with an anomaly, never run with the wrong role. A relay's child id is followed directly, so the child moves even if the parent field is lost.
- A ticket the route parks on its child (a relay's forward, a research ask) ends blocked by design: its `--check` exit 3 does not close the instance.
- A `cite` whose source cannot be read is parked on the human with the exact ask (project rule "inaccessible sources") and comes back as a gate, not delivered; there is no card to validate.
- `ship.py checkpoint` refuses a repo on a branch that is neither `main` nor `<date>/<topic>/<role>` (a cloud session's own branch): it reports, and the session commits by hand.

## Models

A workflow launches every agent on the workspace's model for its tier (T-0350; the tiers
and the map are docs/config.md, "`models`: agent tiers"). An agent file's `model:` line is
its tier's default alias, so under the academy default map nothing needs passing; where the
workspace maps a tier elsewhere, the launch must carry the Agent tool's `model`. A workflow
script cannot read workspace.json, so the map comes in its arguments:

- **`args.models`.** The skill that calls the Workflow tool passes, as the first key of its
  `args`, the JSON object `py <academy repo>/academy/scripts/models.py launches` prints:
  `{"<plugin:name>": <launch>}` for every agent whose tier the workspace maps away from its
  file's `model:`, and `{"tier:<tier>": <launch>}` for every such tier (`{}` with the
  default map).
- **Given or not given (#83).** A map that is given stands, `{}` included: `{}` is what
  `models.py launches` prints when the workspace maps nothing away, so it means
  *no override* (every agent on its file's model), never *not given*. The map may also be
  passed as its JSON text. Not given (`args.models` absent or `null`), the run's first
  `launch()` resolves it first: one `general-purpose` stage at tier `base` runs
  `models.py launches` (from `args.root`, else the academy repo `workspace_get` names), once
  per run, and its JSON object is the map (`MODELS.source` is then `resolved`, else
  `args`). Anything else given (an array, a number, text that is no JSON object), or a
  stage that returns no JSON object, **throws** before any agent is launched, naming the
  command to rerun with. (Until 2026-11-20 a missing map was read as `{}` and passed down
  as given: an inbox started without it launched the max-tier graders on their file's
  `opus`.)
  A lookup that returns nothing (a usage limit at the start) stops the run as three null launches do, never a throw; its output must be the JSON object alone (a code fence allowed), never a map read out of prose. The lookup runs `py <academy>/academy/scripts/models.py launches` (python3 where there is no py), which no permission template allowlists today: a scheduled or unattended run passes `args.models` itself, or the human allowlists that command.
- **`launch()`.** Every workflow carries the same block, between `// ---- Models` and
  `// ---- end Models` (pinned identical by `academy/tests/test_workflow_models.py`), and
  launches every agent through its `launch(prompt, opts)`, never `agent()` directly. An
  agent the map names gets `model: <launch>`; any other agent's options are passed
  unchanged.
- **Scripts name no model.** An academy agent's model is its tier's, so a script never
  passes `model:`. An agent with no academy file (`general-purpose`, the notes filer) is
  given a tier instead: `launch(p, {agentType: 'general-purpose', tier: 'medium'})` runs it
  on the map's `tier:medium`, else on the default alias of that tier (the block's
  `TIER_DEFAULTS`, pinned to `DEFAULT_MODEL_TIERS`); an unknown tier throws before anything
  is launched. Both rules are tests.
- **Nested workflows** get the same map: every `workflow(...)` call passes
  `models: await modelsMap()` (the inbox to its routes, the workplan to the inbox), the
  map given or resolved once for the run, so a nested run never resolves it again and
  never receives a stand-in `{}`.

The launch value is an alias (`claude-opus-5-6` launches as `opus`): the academy passes the
per-call `model` no full id, so which version runs is Claude Code's choice (docs/config.md,
"How the map takes effect"). The id still decides the grading floor, read by the graders' own report
of the model they ran on (roster-rules.md, "Model fallback").

**A usage limit (#115).** `launch()` counts launches that return nothing: after three in a
row (under a usage limit every launch fails until it resets; two can be one lost run and
the stage that asks for its cause, and the stage that records them still runs) it launches nothing more and
returns `null` at once, so each caller's "returned nothing" path ends the run quickly;
`LAUNCH_LIMIT.stopped` says so, and the inbox reports `usage_limit: true` with
`stopped` naming it. A script cannot read the reset time (the agent's error is not
passed to it): the session's own error names it, and a scheduled run resumes after it.

**The max-tier retry (2026-12-26).** `launchMax` relaunches a lost run once on `opus`,
automatically, only when it ran on Fable and hit Fable's own usage limit. The reason of a
`null` is on disk, not in the script: a clerk stage labelled `cause of <label>` runs
`academy/scripts/lost_run.py`, which reads the workflow's `journal.jsonl` and the lost run's
transcript under `~/.claude/projects/<project>/$CLAUDE_CODE_SESSION_ID/subagents/workflows/`
and answers `usage-limit`, `other` or `unknown`. Only the first, on Fable, relaunches; under
the account's own limit (`other`) Opus is stopped too. The workflow it reads is the one whose
cause stage is running the script at that moment (its transcript holds the unanswered call),
so an earlier workflow whose cause stage was itself lost does not get in the way. The command
carries a token, a hash of the run's arguments and prompt, and only the stage whose call carries it
is the caller; none is `unknown` (#187). When several
stages of the label hold an unanswered call and their lost runs ended differently, the answer is
`unknown`, whatever the age of each: one killed during its call cannot be told from a caller held
by a permission prompt. The rule is docs/config.md, "Max-tier launches"; the branches are pinned
by `tests/test_workflow_max_tier.py` and `tests/test_lost_run.py`. The stage's command is on no permission template's allowlist (a
workspace may add it to its `workspace.permissions.json`; a pinned run, below, calls it by the
main checkout's path too, so one rule for that path serves both, #187): where it is refused, the
cause is `unknown` and nothing is relaunched.

## Pinned code

A run of `inbox.js` or `workplan.js` reads its code from a pin (#97, 2026-11-21): until
then a merge, a branch switch or a `ship.py publish` in the academy checkout during a run
changed the scripts and nested workflows it read half-way, and merges waited for runs to
end. Both scripts carry the same `Code pin` block (pinned identical by
`academy/tests/test_workflow_code_pin.py`):

- **The pin stage**, the run's first (after the models lookup when `args.models` is not
  given): one `general-purpose` stage at tier `base` runs `py <args.root>/academy/scripts/run_pin.py
  start --label <run> --json`. It takes a detached `git worktree` of the checkout's HEAD at
  `<main checkout>/.worktrees/run-<sha12>` (reused for the same commit; the folder ignores
  itself) and writes a live marker `.worktrees/live/<run>.json`. Every script command of the
  run and every nested workflow (`scriptPath` and `args.root`) then uses that root, and so
  do the `for_main` hand-backs (their `args.root`). The result says what ran: `out.code =
  {sha, root, pinned, run, why, ended, expires}` (`end_error` when the end failed).
  `start` pins only the top of a git checkout that holds `academy/scripts/run_pin.py` at
  HEAD (a plugin copy inside another repository is run as it is). Creating, reusing and
  cleaning pins take `.worktrees/pin.lock`, so concurrent starts on one commit share one
  pin; a reused pin whose tracked files changed is reset to its commit in place.
- **The end**: an `unpin` stage (`run_pin.py end --run <run>`) on every way out of the run,
  a return or a throw (the run's body sits in a `try`, its `finally` ends the pin), tried
  even after a usage limit stopped the launches. The end never throws: an unpin stage that
  throws (a budget exhausted, an abort) leaves the run's result as it was, with `ended:
  false` and `end_error`. A run that ended with a hand-back (a `for_main` or a gate) ends
  with `--hold`, which keeps its pin `HOLD_DAYS` (7) for the main session; `expires` says
  until when. A run that died leaves its marker: it is stale after `RUN_MAX_HOURS` (12)
  or, on Linux, as soon as the session process that ran the pin stage is gone (judged
  only in the pid namespace the marker was written in, and by its start time). A resumed
  run does not write its marker again: after 12 hours `ship.py` no longer sees it.
- **Clean-up** at each `start`: a pin no live marker uses whose last use is older than
  `KEEP_DAYS` (2) and whose hold is over is removed (`git worktree remove`). The pin of the
  commit being started is never removed, nor a directory with no stamp made in the last
  five minutes (a start building it).
- **Given, nested, off.** `args.code` (the object `start --json` printed) is a pin the
  caller made and ends: the run uses it and runs no stage (workplan.js passes its pin to the
  inbox it nests this way). A nested run (`nested: true`) never pins: it runs on the root it
  was given. `pin: false` runs on the live checkout. A pin stage that returns no pin is a
  note (`code not pinned: ...`), never a failed run.
- **What is not pinned.** The top-level script is the file the skill's `scriptPath` names,
  read by the Workflow tool when the run starts. The agent definitions, hooks, skills and
  the MCP server come from where the plugins are installed: the plugin cache is already a
  copy at a version, but a plugin loaded from the checkout itself changes with it. An
  agent that runs a script by its plugin path (not a path the stage prompt gives) reads the
  installed copy. Uncommitted changes of the checkout are not in the pin (`start` counts
  them, and the run notes them). A checkout that is no git repository (the plugin cache)
  is run as it is (`pinned: false`).
- **Scripts in a pin read the pin.** The library's `repo_root()` answers the pin for a
  package inside one, whatever `ACADEMY_ROOT` says, and `load_workspace` also looks for
  `workspace.json` beside the checkout the pin was taken from.
- `ship.py merge` and `publish` warn when a run is live on the repo (`run_pin.py live`),
  naming the run, its age and its commit; they refuse nothing. `ship.py status` never lists
  a pin as work (`--all` marks it `run pin`).

## The home a nested workflow works in

A workspace can have several instances of a role, and a script run with no `--home` answers
for the home it happens to be started in. So the home is passed, never found (#184, #174: two
Researchers; the review pass named no home, its clerk read `reviews.py decide` in the other
Researcher's home, got `need-A` although run A had landed, and run A was launched again).

- **The inbox gives every child** `home` and `instance`, those the ticket is worked for (one
  helper, `nestArgs`). The exception is `referee.js`, whose `instance` is the Author it
  referees: it is given the home only. The `for_main` entries that name a skill carry both.
- **A child that needs its home** puts it into every command as `--home`: `prove.js`,
  `explore.js`, `generalize.js` and `notes.js` refuse to run without one. `review-experiment.js`
  without one asks `reviews.py home` for the home of the instance the ticket is addressed to,
  and returns `not-started` when that settles nothing. A home written with `..` is tidied
  before it is compared; a relative one is settled by the ticket too, and must be its home. The Expert's and the lab's scripts
  resolve their home from `workspace.json` when none is given (the lab's: from the cwd first);
  `cite.js`, `domain.js`, `referee.js` and `experiment.js` pass on the one they are given.
  `verify.js` is given it and does not use it yet: the Expert's scripts take the workspace's
  first Expert whatever the cwd, so this matters only with a second one.
- **The review pass checks what it read.** `decide --json` prints the home it looked in: a
  reading of another home is asked for once more, then the pass stops (`unread`). It never
  relaunches run X on the table's word alone: `reviews.py landed` looks for a new file of
  that run (its `run_id`) in every Researcher home first: those of `workspace.json` and
  the cwd's. One in the pass's home: the table is
  read once more, or the pass stops (`unread`). One in another home (below): `landed-elsewhere`. A report kept unparsed in another home:
  `unlanded`. Both block the ticket on the human, with the file and what to do in the reason
  (`/academy:decide` shows it: "proceed" once the file is moved, decline cancels the ticket),
  so the next inbox run does not launch the run again. None: one relaunch.
- **The hook lands a run where its pass decides**: `land_review` takes the listed home of the
  ticket's receiver, wherever the session sits. Only when there is no ticket, or the board does
  not answer for it, does the session's cwd choose; the second case is said in the record
  (`home_note`) and the hook's message, and is how a run still lands in another home. #193: the
  ticket is the brief's, else the record's; a home that cannot be written gives way to the cwd's,
  then to the workspace's kept folder (under `academy-kept-reviews` in the system's temp folder), where a run
  landed in an unlisted checkout is copied too; `reviews.py landed` and `decide` look there. A
  pass with a ticket whose `home` is an unlisted checkout does not start (`listed_home`).
- **A resumed pass looks before it launches**: `decide --json` lists the runs landed outside
  this home (`elsewhere`); one of this ticket stops the pass with the same block. A run of
  another ticket is only noted: it is another review of the subject.
- **A stage that returned nothing decides nothing**: a lost `decide` ends the pass `unread`,
  and the ticket is delivered only on a decision of the table.
- **A run that landed twice** changes nothing by itself: the table still reads one A and one B,
  and says which landed runs of the round it leaves out (`uncounted`). The pass goes on, and
  they are named in its notes, in the decision packet and in the ticket's result.

## Shipping is a step of the workflow, not a habit of the session

A workflow that changes files ends by shipping them, in code: the inbox's `--check` runs
`ship.py checkpoint --only <the ticket's repos>`, and any new workflow that writes to a
home, the library or the board does the same as its last stage (a clerk stage that runs
the scoped `checkpoint`, or `ship ... --paths` for work that belongs to no ticket). The
stage's result is part of the workflow's return (`pushed`, or the refusal: a branch off
the template, a commit gate, a push gate), so a refused push is reported and never
retried in a loop. Outside a workflow the same default is held by the `ship_guard` hook
(`docs/branching.md`): raw `git commit` / `git push` / a new branch in a workspace repo is
denied with the `ship.py` command.

**The ship stage** (2026-11-13). The workflow runtime cannot import across files, so each
workflow that ships carries the same block (`SHIP` and `ship()`; `tests/test_workflow_ship_stage.py`
pins that it is identical). It returns `ship: {status: pushed | nothing | refused | not-run,
detail, branches?, command?}`:

- It runs only standalone. The inbox calls every child with `nested: true`, and a nested
  run has no `ship` field: the inbox's own `--check` ships the ticket.
- With a finished ticket, one clerk stage (the workflow's clerical agent type) runs the
  inbox's exact command, `<role>/scripts/inbox.py [--instance I] --check T-NNNN`, once. Its
  output is read in code like the inbox's check: the ticket's state from its first line,
  each repo from ship.py's lines. `inbox.py` does the scoping (home, `board`, `library` for
  the Expert, and `--touched` for what the role wrote in another role's home), refuses a session outside the workspace or in a worktree, and runs nothing
  under `"shipCheckpoint": false`, which comes back `not-run`.
- A ticket the run left unfinished (parked on the human, tests still to file) is `not-run`
  without a stage, with the `--check` command: the inbox would not ship it either.
- A refusal (off-template branch, commit gate, push gate, timeout) is returned with the
  command, and one sentence goes into the workflow's `notes`. Nothing retries it.
- Without a ticket (#136 item 4, 2026-11-27: nine ticket-free verify runs each needed the
  checkpoint by hand) the one clerk stage runs `<role>/scripts/inbox.py [--instance I]
  --ship-slug <slug>` instead: `ship.py checkpoint --ticket <slug>` under exactly `--check`'s
  guards and scope (the workspace's board, `"shipCheckpoint": false`, the session inside the
  workspace and not in a worktree), never a direct `ship.py checkpoint`, which would bypass
  them. It prints `<slug>: delivered (no ticket)`, read like a check's first line; a guard
  that stops it comes back `not-run` with the command. The slug is one the run already has (`cite-<key>`, `verify-<claim>`,
  `prove-<claim>`, `explore-<direction>`, `review-<subject>`, `referee-<instance>`,
  `report-<stem>`, `litwatch-<instance>`, `campaign-<target>`, the usage packet's id), so the
  branch is `<date>/<slug>/<role>`.

| Workflow | Writes | Standalone `ship` |
|---|---|---|
| `cite` | library (card, index), the Author home's `references.bib`, board | ticket: the check, which ships the bib too (`--touched`); else `--ship-slug`, with a note to add `--touched` for the bib |
| `verify` | library (`reviews/`), registry evidence (in the home owning the claim), board | ticket: the check (the evidence through `--touched`); else `--ship-slug` |
| `referee` | library (`reviews/referee/`), board | ticket: the check; else `--ship-slug` |
| `domain` | the academy repo's pack, board | the check (ships the board; the pack is the human's commit) |
| `prove`, `explore` | the notebook, board | ticket: the check; else `--ship-slug` |
| `review-experiment` | the notebook, the claim-keeper's status and evidence (in the lab's registry), board | ticket: the check (the registry through `--touched`); else `--ship-slug` |
| `generalize` | the notebook, board | the check once the ticket is delivered (`mode: deliver` too) |
| `experiment` | the lab | `file` leg only (the check); the other legs end at a human gate |
| `notes` | tickets (board files on a file board) | `not-run` (no ticket) |
| `litwatch` | library ledger | `not-run` (no ticket) |
| `weekly` | board (packet, error ledger) | `not-run` (no ticket) |
| `maintain` | the academy repo (one branch per task) | its own: `ship.py commit` by the developer, `ship.py push` after the review; no checkpoint (no ticket) |
| `workplan` campaign | the notebook (approaches, artifacts) | `not-run`; its tickets ship by the nested inbox's `--check` |
| `workplan` cowork, `inbox` | only through the inbox | no stage: the `--check` ships each ticket |

### Known gaps

- **Writes in another role's home** are shipped from the touch ledger (`docs/branching.md`,
  "Writes in another role's home"), closed 2026-11-13; until then the Author home's
  `references.bib` (cite) and evidence or statuses in another home's registry (verify,
  review-experiment, claim-keeper) were left uncommitted. What remains open:
  - A cross-home repo with other uncommitted work is refused, not shipped (the ticket's
    entries wait for its next `--check`): the human commits or stashes that work first.
  - The ticket is told by sequence: the role's unclaimed entries go to the next ticket of
    that role whose `--check` runs. A write made with no ticket (a standalone `/expert:cite`)
    is carried by the next Expert ticket's checkpoint unless shipped by hand first with
    `--touched`.
  - A write through a shell (a script an agent runs that writes another role's home) is not
    recorded; the audit found none (the claim-keeper has no shell; the review and settle
    scripts write the acting role's own home or the library).
  - The domain pack (`domain`) is in the academy repo: the human's commit, not shipped.

## Around the workflows

- **Plugin versions and updates** (2026-11-07): Claude Code caches a plugin per version, and the
  bootstrap used to install only missing plugins, so an installed one kept its old skills (a session
  ran 0.1.0 skills, which call no workflow). The bootstrap now runs `claude plugin marketplace update
  academy` and `claude plugin update <name>@academy` for every installed plugin (`--no-plugin-update`
  skips it; restart Claude Code after an update), and the plugins carry one version, pinned with the MCP
  server's by `academy/tests/test_bootstrap_plugins.py`. Raise it with any change to skills, agents,
  hooks or workflows.
- **Scheduled tasks** (cloud, a fresh session each run, push notification): the weekly
  usage packet and settle (Sundays 20:40 Asia/Jerusalem) and the weekly Expert sources run
  (litwatch and at most three `cite`/`lookup` tickets, Sundays 19:47).
- **Source allowlist**: the Expert's web fetches stay on `expert/references/sources.json`
  plus the library's `expert.sources.allow` (`source_guard.py`). The same hosts belong in
  the cloud environment's Allowed domains.
- **Eval suites** (`evals/`, `claude plugin eval . --eval-dir evals`): the decisions the
  scripts leave to a model (a relay's fail-fast or forward, the clerk's escalation, the
  analyst's proposals), each pinned by a case.
- **Review dashboard**: `/academy:review` publishes the dashboard with a shared store, so
  decisions recorded on the page are applied (the human's) or recorded as input (a
  coauthor's) by the next run.
