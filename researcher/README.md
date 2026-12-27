# researcher — the research-notebook role

Role cut: what each role writes, never writes and hands off, and to whom, is one table, `academy/references/roster-rules.md` ("Role cut").
Notebook editing contract: `references/notebook-editing.md`.

One Researcher instance per research domain (plan section 3.3; the instances are in
`workspace.json`). The instance's home is a notebook: typed objects under
`objects/<kind>/`, proof attempts under `proofs/`, the journal, the experiment reviews
under `audits/`, and generated `views/` (the layout is `templates/notebook/README.md`).
The Researcher owns directions end to end: prior art first, then a proof attempt, and a
falsifier only after an attempt fails or a proof gets a GAP verdict (2026-11-20). It turns ideas into exact experiment specs for the Scientist, reviews the
Scientist's results, and sends finished proofs to the Expert for review. Its
`claim-keeper` is the one agent that changes a claim status, in any namespace. It
carries no domain mathematics: the subject comes from the domain pack through
`domain_get`. The contracts it codes against are `docs/protocol.md`, `docs/config.md`
and `docs/packet-template.md`, and its standing rules are
`academy/references/budget.md` and `roster-rules.md`.

## Agents

Each agent's model, effort and fallback are in its file's frontmatter. The fallback
rule is `academy/references/roster-rules.md`, "Model fallback".

| Agent | Job |
|---|---|
| `lead-researcher` | Owns one direction or one ticket; commissions prover and files the experiment, test, lookup and cite tickets; writes no mathematics, grades nothing |
| `prover` | Writes the mathematics: definitions, statements, proof attempts, corollaries, generalizations, prior-art scouts; never computes, never sets a status above `sketch` |
| `experiment-reviewer` | One blind, adversarial review of a computed result (SOUND / SOUND MODULO / GAP / BROKEN); read-only, landed by a hook |
| `claim-keeper` | The only agent that changes a status, through `claims_set_status`, and only on grounds on disk |
| `review-clerk` | The clerical stages of `workflows/review-experiment.js` (which launches the experiment-reviewer runs): the ticket, `reviews.py decide`, the settle plan and record, the packet; grades, launches and files nothing |
| `experiment-spec` | Relay, expert -> (researcher) -> scientist: fails fast, or writes the experiment spec and forwards it |
| `lit-request` | Relay, scientist -> (researcher) -> expert / author: answers from the library, or states the cite or literature ask and forwards it |

## Skills

- Entry points: `/researcher:status` and `/researcher:inbox` (at most three tickets,
  each routed by kind or by `final_to`).
- `/researcher:campaign <target> --rounds N --agents M` (opt-in, capped, autonomous and
  led by `lead-researcher`: independent approaches, blocked routes; other roles only by
  tickets tagged `campaign: <target>`, waiting for their next actor, `WAITING` vs
  `PAUSE` in `notebook.py approach status`; `--runs K` lab runs, default 0). The
  interactive, human-led counterpart is `/academy:cowork`.
- `/researcher:explore <direction>`, `/researcher:prove <claim>`,
  `/researcher:corollaries`, `/researcher:generalize`, `/researcher:review-experiment`
  (with its `checklist.md`), `/researcher:settle`, `/researcher:claims`.

## Scripts (`scripts/`, stdlib Python, `py`)

The command lines are in `references/scripts.md`, and each script's docstring says the
rest.

| Script | Does |
|---|---|
| `notebook.py` | Notebook bookkeeping: objects, directions, the next items, proof attempts, the journal, the scaffold |
| `reviews.py` | The experiment-review pair: landed runs, the decision table, the grounds; writes nothing |
| `settle.py` | Settles a result with candidate counterexamples: plan, decide, record |
| `generalize.py` | From a reviewed Conclusion to conjectures with falsifiers, their `test` tickets and the packet body |
| `inbox.py` | The tickets to take and each one's route, including relay return legs |
| `status_guard.py`, `claims_edit_check.py`, `audit_blind_guard.py`, `land_review.py` | Hooks (below) |
| `_researcher.py` | Shared helpers: homes, record roots, tolerant frontmatter |
| `_academy/` | Vendored `academy/lib/academy_common/` (a package); never edit |

Tests: `py -m unittest discover researcher/tests` from the academy repo.

## Hooks and scoping

`hooks/hooks.json`:

- `status_guard` (PreToolUse edits) denies a change to a registry record's status
  line unless the caller is the status keeper (`claim-keeper`) or the human. It covers the
  records of every home with a claim namespace, not only the Researcher's.
- `claims_edit_check` (PostToolUse edits) runs the registry engine's `check` on an
  edited record, plus a blocking `build` where the home's profile asks for one. It is
  silent in a home whose legacy hook is still registered.
- `audit_blind_guard` (PreToolUse `Read|Grep|Glob`) denies an `experiment-reviewer`
  the audits folders, so run B never sees run A.
- `land_review` (SubagentStop) fires only for `experiment-reviewer`. It writes the
  verdict as `audits/<lab-id>/<date>-<A|B>.md` in the listed home of the Researcher the
  record's `Ticket` is addressed to (read from the board, 20 s at most; an unlisted checkout
  or worktree is never chosen over it). With no ticket, or none the board answers for (said in
  the record's `home_note` and the hook's message), it is the home the session's cwd lies in,
  else the workspace's only Researcher instance; with none it says so in a `systemMessage` and lands nothing (#93: from the workspace root,
  where the inbox runs, reviews were silently lost). The ticket of the run's brief wins over the
  record's; an empty folder is no home; a home that cannot be written gives way to the cwd's, then
  to this workspace's kept folder in the system's temp folder, which `reviews.py` reads too (#193). It fires for the runs a workflow
  launches too.
- `review_launch_guard` (PreToolUse `Agent|Task`) refuses a hand-launched
  `experiment-reviewer`: the runs are launched by `workflows/review-experiment.js`
  (docs/workflows.md). The human's opt-out is `ACADEMY_ALLOW_MANUAL_REVIEW=1`.

## The ticket chain

The Researcher sits between the Expert and the Scientist and files tickets only to
those two neighbours (and to other Researcher instances). Its relays are
`experiment-spec` (Expert toward the Scientist) and `lit-request` (Scientist toward
the Expert and the Author); `/researcher:inbox` hands them every ticket whose
`final_to` lies beyond the Researcher. `prover` files no ticket to the Scientist: a
number it needs is a request to `lead-researcher`. Which agents may file in each
direction is `academy/permissions.json` `tickets.edges`, described in
`docs/protocol.md` section 5.1.

## Skills

<!-- skills:begin (generated by academy/scripts/skill_index.py; edit the skill's description instead) -->

| Skill | What it does |
|---|---|
| /researcher:campaign | Run an opt-in, capped, autonomous research campaign on one target claim, led by lead-researcher: independent approaches, an artifact per round; other roles only by tagged tickets. Use for "/researcher:campaign <target> --rounds N --agents M". |
| /researcher:claims | Answer "what is known about X" from the claim registry: show, list, search and query objects with status and evidence, follow dependents, route status changes to claim-keeper. Use whenever a statement's status is asked or before relying on a result. |
| /researcher:corollaries | Derive corollaries of one claim (any non-refuted status; conditional if unsettled): prover writes each as a new unsettled object (sketch at most) with a short proof attempt. Use for "/researcher:corollaries <claim>" and after a claim turns proved. |
| /researcher:explore | Work one research direction forward, at most three unsettled items per run: prior art, prove (handed back), falsify only after a failed attempt or GAP. Use for "/researcher:explore <direction>", "what should we try next on X", question tickets. |
| /researcher:generalize | Turn a reviewed experiment's Conclusion into conjectures: prover proposes generalizations, each with a falsifier and a test ticket to the Scientist, never above conjectured. Use for "/researcher:generalize <report>", generalize tickets. |
| /researcher:inbox | Work this Researcher's board inbox: take at most three open or accepted tickets, route each by kind (prove, review-experiment, settle, generalize, decision, question; relays; else lead-researcher). Use for "/researcher:inbox". |
| /researcher:prove | Take one notebook claim to a reviewable proof: prover writes the next attempt (related statements cited, dependencies declared); a complete one becomes a verify ticket to the Expert. Never sets a status. Use for "/researcher:prove <claim>", prove and research tickets. |
| /researcher:review-experiment | Review a computed result before it counts: two fresh experiment-reviewer runs (B only after a positive A), decision table by script. Use on review-experiment tickets and before a result is cited. Counterexample candidates: /researcher:settle. |
| /researcher:settle | Settle a returned result reporting candidate counterexamples: review the script, independently re-derive each candidate (at most three) via Scientist and Expert verify, apply the decision table. Use on every search result that reports a counterexample. |
| /researcher:status | State of this Researcher instance at a glance: notebook objects by kind and status, proof attempts, experiment reviews awaiting run B, inbox, registry check. Read-only. Use for "/researcher:status", "where is the notebook". Academy-wide: /academy:status. |

<!-- skills:end -->
