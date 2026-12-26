# Budget: the rules every run obeys

Stated once, here. Every academy skill and agent that launches work reads this file;
a role plugin's skills point at it rather than restating it. The numbers come from
`.claude/academy.json` `budget` (docs/config.md section 2); the defaults are below.

Origin: one pass once launched 35 subagents, 14 heavyweight verifier runs and three
open-ended source hunts, and 18 agents were killed by the session limit, several of
them relaunches into a quota that was already gone. These rules exist so that cannot
happen again.

## The rules

1. **At most `budget.itemsPerRun` items per run (default 3, never more than 3).** An
   item is a ticket, an agenda item, a packet decision batch or a deep-dive subject.
   The rest waits for the next invocation. Say how many remain.
2. **Serially.** One item finishes and is checkpointed in its file (ticket thread,
   packet, agenda) before the next starts. No parallel fan-out of items.
3. **Nothing starts itself, and a decision holds nothing back.** Writing a decision,
   closing a ticket or landing a packet starts no work. A pending decision parks only
   its own ticket; work that depends on it goes on under the packet's recommended
   option, marked provisional (`decisions.py proceed`, docs/packet-template.md section
   4), and the decision is collected when the human comes to it (`/academy:decide`). Work starts only when the human invokes a skill (or a scheduled job they
   set up, such as the weekly usage report).
4. **No relaunch after a limit error.** If an agent returns a usage-limit, rate-limit
   or session-limit error, or an empty result: do not relaunch it, launch nothing
   further, record what was and was not done (the ticket thread, or
   `board/human/RESUME.md` in an unattended run), and report. No retry loops, no sleep
   and retry. One exception (T-1682), made by the workflow's code and never by hand: a
   max-tier run launched on Fable that hit Fable's own usage limit is relaunched once on
   `opus`, and the fallback named (roster-rules.md, "Model fallback").
5. **Never ask questions from a subagent.** A subagent makes the routine call, states
   the assumption in its report, and returns. Only the main session asks the human, with
   `AskUserQuestion`, at a decision point.
6. **The lightest agent that can do the work.** Orchestration runs on
   `budget.orchestratorModel` (sonnet). An agent runs on the model the workspace maps
   its tier to (`tier:` in its frontmatter, workspace.json `models.tiers`; its `model:`
   line where the map is the default, else the launcher passes the Agent tool's `model`
   from `models.py agent <name> --launch`, roster-rules.md "Model fallback"), never
   heavier than the home's `budget.maxModel`. The
   model is not the issuer's to set: a ticket's `budget.max_model`, if present, is an
   advisory note and never blocks a route. Graders run on one of the grading
   primaries (the tier floor `grading.minTier` and `grading.primaryModels`), which count equally (roster-rules.md, "Model
   fallback"); a grader run on a lighter model spends a run for a verdict that cannot
   count.
7. **The budget is the run's, counted as it goes** (since 2026-11-14). Each route's cost
   in agent runs is declared where it is launched (`workflows/inbox.js`, `costOf`: a
   look-up 2, a verify 3, a code ticket 4, a clerk move 0, ...). A run has `runs` agent
   runs (default 12; 36 for the loop; the human may give another number) and counts what
   its tickets take; a route gives back what it did not use. A ticket whose route does
   not fit what is left **waits for the next run** and is reported as deferred: it is
   not started, and it is never blocked "for budget". One threshold stays: a ticket
   whose route costs more than `big` (8) agent runs needs the human's word once
   (`approve: [id]`); it holds nothing else back. When the human set a token target for
   the session, the workflow stops taking tickets as it runs out. A ticket's own
   `budget.runs` is a note from its sender and gates nothing. (Before, the limit was a
   number guessed on each ticket when it was filed, 1 on 916 of 1201 tickets, and a route
   that needed more blocked its ticket on the human.)
8. **No turn caps** (the human, 2026-11-27, #129). No agent carries `maxTurns`; an
   agent is bounded by its effort level, and a workflow by its stage count and its
   lost-run handling. A run that still ends without a report (a usage limit, an API
   error) is recorded as such: the inbox continues an empty writer result once and then
   reports it unfinished.
9. **Short briefs.** Point the agent at the ticket, packet or object id; it reads the
   files. Text pasted into a brief is paid again on every turn of the agent.

## Campaigns

The one place the campaign rules are stated (`/researcher:campaign` and its dispatch
reference point here). A campaign is autonomous and led by the Researcher; it reaches
other roles only by tickets tagged `campaign: <target>` and waits for their next actor
(roster-rules.md, "Role cut"). It runs under caps the human sets per invocation:

- `--rounds N` (required): the campaign ends after N rounds.
- `--agents M` (required): subagent runs per round, provers and the Researcher's own
  ticket runs together. Reaching M **ends the round, not the campaign**: what is left
  waits for the next round. Tickets filed are reported, not counted; a ticket out with
  another role costs the campaign nothing while it waits.
- `--runs K` (default 0): lab runs preapproved on `--profile`. **K is 0 unless given, and
  forced to 0 in a cloud session** (the workspace rule against heavy environments).

Without the two required caps it does not start. Inside the caps, and for nothing else:

- **Rule 3 is suspended** for the Researcher's own work on the campaign's tickets
  (`/researcher:inbox --campaign`) and for lab runs up to `--runs`, preapproved in the
  experiment tickets; rule 1 is replaced by the caps (`inbox.py --campaign` lists
  without the cut of three). Another role's tickets start only when that role's inbox
  runs (its session, or `/academy:inbox --campaign` run by the human).
- **Rule 2 is never suspended.** Dispatch is one subagent at a time, each checkpointed
  before the next; there is no fan-out, so a limit error loses at most the ticket in hand.
- **Rule 4 holds**: a limit error ends the campaign with a report. Rules 5 to 9 hold for
  every dispatched subagent.

**Who enforces the caps.** The driver (the main session), not code: nothing counts
`--agents`, `--rounds` or `--runs`, or detects a cloud session. `notebook.py
campaign-check` only validates that the caps are present and normalizes them (forcing
K to 0 when `--cloud` or the cloud environment variable says so; the shared validation
is `academy/lib/workplan.py` `caps`); the driver then keeps count.

## Cowork

`/academy:cowork` is interactive: the human leads, and the main session runs as the
orchestrator (`academy/references/orchestrator.md`). Its caps:

- `--agents A` (default 1) **binds**: at most A tickets in flight at once, independent
  ones only, each released in dependency order. With A = 1 the cowork is serial.
- Everything else is **advisory**: the cost estimate of the seeding step (tasks x runs
  x average tokens from `usage_report.py`) is shown to the human before any dispatch,
  and the human decides how far to go. There is no round cap.

Inside a cowork, for the tickets carrying its tag and nothing else:

- **Rule 1 is replaced** by the human's go-ahead on each batch (`inbox.py --cowork`
  lists without the cut of three), and **rule 3 is suspended** only for running the
  next actor of a released ticket, which the human approved with the plan.
- **Rule 2 holds per ticket**: each ticket is checkpointed (`--check`, `ship.py
  checkpoint`) before its dependants are released; with `--agents` above 1, independent
  tickets may be in flight together.
- **Rules 4 to 9 hold**: a limit error stops the cowork with a note in the plan file;
  only the main session asks the human (rule 5), and that is its job here.

## Measuring

`/academy:usage` reports turns and cache volume by instance, role and agent, with
limit failures. Compare a run against it before and after changing a pass.
