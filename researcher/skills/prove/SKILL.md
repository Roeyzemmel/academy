---
name: prove
description: 'Take one notebook claim to a reviewable proof: prover writes the next attempt (related statements cited, dependencies declared); a complete one becomes a verify ticket to the Expert. Never sets a status. Use for "/researcher:prove <claim>", prove and research tickets.'
---

# Prove a claim

`$ARGUMENTS` is a claim id (`<ns>:<id>`) or a `prove` ticket. Run from the Researcher home.
Independence: `academy/references/roster-rules.md` (the producer never grades its own work).

The order is code (2026-10-31; docs/workflows.md). Call the **Workflow** tool with
`scriptPath: ${CLAUDE_PLUGIN_ROOT}/workflows/prove.js` and
`args: {models: <the JSON object that py "${CLAUDE_PLUGIN_ROOT}/../academy/scripts/models.py" launches prints>, claim: "<ns:id>", ticket: "T-NNNN" or omitted, mode: "repair" when the human or a hand-back asks for a repair, home: "<this home, absolute>", instance: "<this instance>", root: "<the absolute path of ${CLAUDE_PLUGIN_ROOT}/..>"}`.
The inbox runs the same script for a `prove` ticket. The script:

1. **State.** On a ticket the clerk first checks that it asks for this claim (`prove_inputs.py
   subject`, #189): one with `new:<ns>` in refs wants a **new** claim: register it first
   (`claims_new`; the inbox has `lead-researcher` do it) and pass its id, never another ref, an
   input; a claim that is not its subject is `not-started`. Then it takes the ticket and reports
   the claim's status, its unsettled inputs, earlier attempts, whether a falsifier is on record or
   pending, whether an attack exists, and whether the ticket asks for a **repair** (repair,
   polish, restyle or record an argument, or answer a negative review) rather than a first proof
   (`mode: "repair"` forces it). A `proved` claim with no repair asked is handed back
   (`already_proved`; the inbox returns it to the main session with `mode: "repair"` to rerun),
   never delivered with nothing done (#85); called directly with a ticket, read it and rerun with
   `mode: "repair"`, or deliver or cancel the ticket (it is left `in-progress`). A claim resting
   on an unsettled input can be proved at most `proved-modulo` it; the brief says so.
2. **No falsifier wait** (2026-11-20). The attempt goes ahead whether or not a falsifier is on
   record: a falsifier is triggered by a failed attempt (step 5) or a GAP verdict of the Expert's
   review, never a gate before an attempt or between A and B. A falsifier counts as on record when
   it attacked this claim, or is recorded on a declared input (`depends_on`) or the parent lead
   whose class covers it, or the human waived it on the ticket (#117: a `- YYYY-MM-DD human: ...`
   line; a session recording the human's waiver through the MCP tools passes `via: "human"` with
   the human's quote, since a `human (via main session):` line is bookkeeping and does not count);
   the script checks an input's id against the declared inputs and a waiver for the human's line,
   and the result (`falsifier_on_record`, `falsifier_source`, `falsifier`) and the verify ticket's
   ask say which, or that none is on record. A statement nobody attacked on paper first gets one
   attack-only `prover` run (`academy/skills/rigor/references/attack-brief.md`, writing
   `proofs/<id>/attack.md`); that attack is the prover's own step, not a falsifier, so a failed
   attempt after it still files one.
3. **Related statements.** A clerk stage searches the registries (the paper's and the notebooks',
   `registry.py find` / `grep`) for statements related to the claim; a second clerk stage confirms
   each listed id with `claims_show` (one it cannot confirm is dropped, noted), and the script
   drops the claim itself and duplicates by the id with its namespace, keeping at most twelve,
   proved and proved-modulo first (`related` in the result). They go into the prover's brief: cite
   each one that does the work, never reprove a proved statement, and say in the attempt for each
   one "used as input" or why not.
4. **One `prover` attempt** in the path from `notebook.py attempt <id> --create`: prior art
   first (cite before reproving), then the statement as attempted, the strategy, the
   proof, the inputs with their statuses, the gaps, and the frontmatter's `dependencies:`
   (every id and `bib:<key>#<pinpoint>` it relies on, the same items as its inputs). A
   repair is a new attempt.
5. **The outcome is read from the attempt's frontmatter** by the clerk, never from the
   prover's summary:
   - `complete` with no gaps and its dependencies declared: the prover files one `verify` ticket
     to the Expert, naming the dependencies in its refs and ask, and whether a falsifier is on
     record (the script checks it); if the claim was `open`, it also proposes `sketch`. Declared
     means: in prose, the list holds every input *Inputs and their status* names as used (empty
     only when it names none); in the step form (#188), the list equals the `BY` lines' ids and an
     id a step cites is in a `BY` or `DEF`; an id only the Inputs section names (what an input
     itself rests on) is noted and stops nothing.
   - `complete` with no gaps but the dependencies not declared: one fix round, the prover fixes
     the frontmatter of the same file (and, in the step form, the step's `BY` or `DEF`) and the
     clerk reads it again; still undeclared, it is incomplete.
   - otherwise (`attempt-incomplete`): nothing goes to review. The prover's attempt records the
     gaps; a gap that is a separate lemma becomes its own object with a `prove` ticket. The clerk
     reads each gap with its class (#126, the human, 2026-11-21): the item's tag `[fix-known]`,
     `[fix-unclear]` or `[needs-assumption]`, else its own reading, or `not-a-gap` ("None"). A
     `fix-known` gap resting only on declared dependencies is no gap (a `complete` attempt with
     only those goes to review above, its verify ask naming the unreviewed inputs,
     `inputs_to_settle`; after its verify ticket, `prove_inputs.py inputs` names for each one the
     open verify or prove ticket that settles it, or `lead-researcher` files one, a verify to the
     Expert for a sketch, a prove to the Researcher owning its namespace otherwise, checked by the
     clerk: `input_tickets`, #126 point 2). **A falsifier is filed only for a `failed` attempt or
     a `fix-unclear` / `needs-assumption` gap** (an unclassed legacy item counts as one);
     `fix-known` gaps and undeclared dependencies alone file none (`falsifier_skipped` says why).
     An attempt the prover left as the template is `lost`: no falsifier, not delivered. A **scoped
     waiver** of the human's stops it too (#126, point 4): `prove_inputs.py waiver` finds a line
     `- YYYY-MM-DD human: ...` saying there are to be no falsifiers in the plan of the ticket's
     cowork (lifted by a later line of theirs asking for them again), or a
     `researcher.falsifierWaivers` entry of the home's `.claude/academy.json` (`{"scope": "<id or
     id prefix>", "line": "- YYYY-MM-DD human: ..."}`) covering the claim; the result names it
     (`falsifier_waiver`). Then, with no falsifier on record, none pending and no scoped waiver,
     `lead-researcher` (a researcher->scientist liaison in `permissions.json`; the prover is none)
     files one `experiment` or `test` ticket to the Scientist that tries to break the claim where
     the attempt failed (those gaps), checked by the clerk; the delivery is unchanged and names it
     (`falsifier_ticket`). An incomplete repair for a verify pass is blocked on the human and
     files one too. A run lost to a limit files nothing.
   - **A repair that changed the record** (#85; not the dependency amendment). Before the attempt
     a clerk stage records what the status rests on: the last confirmed pass (`reviews.py list`),
     the proof it reviewed (else the record's `proof:` field) and that proof's `reviews.py hash
     --file`. After an incomplete repair attempt a second clerk stage hashes the statement
     (`reviews.py hash --claim`) and that proof again. Changed, with a review standing on the old
     text (status `proved` / `proved-modulo`, or a confirmed pass): `lead-researcher` files a
     verify ticket to the Expert, checked by the clerk: **reword** mode, titled `Verify <claim>
     (reword of <pass>)` (the inbox reads that title), when only the statement moved over a
     confirmed pass; a blind one, saying why, when the statement moved with no confirmed pass or
     with the proof not comparable (a confirmed pass naming no reviewed proof is not comparable).
     A changed proof files nothing (a blind pass on an attempt reported incomplete adds nothing):
     the result and a thread note say the status no longer stands on the reviewed text and that a
     verify follows the next complete attempt (`record_stale`). Unchanged, the result says why no
     ticket is needed; a comparison that could not be made files nothing and says how to check.
     The result line says "nothing filed for review" only when nothing was. A complete repair's
     own verify ticket reviews the new text: no second ticket.
     **After a reword GAP** (#147; newest decided pass `reword-gap` in `reviews.py list`): a reword
     on the confirmed pass, `Verify <claim> (reword of <pass>)`, even for a rewritten proof.
     The result: `record_change`, `record_verify`, `record_verify_why`.
   - **Step form** (#127 3d): outcome, GAP-step falsifiers and D4 (b) from `registry.py steps --json --prove` (docs/workflows.md); `notebook.py promote-step`.

   On a ticket, the result line names the verify ticket and the dependencies, or the gaps
   and the falsifier ticket filed.

Nothing goes above `sketch`: `proved` and `proved-modulo` come only from two agreeing
Expert reviews, through claim-keeper. **Report** the attempt path and outcome, each gap,
the inputs and their statuses (the declared `dependencies`), the related statements and
what the attempt did with each, whether a falsifier is on record, the ticket filed, the status proposed, the script's
`notes`, and `ship` (the ticket's checkpoint, run once; without a ticket `not-run` with
the command to run from the workspace root; a refusal is reported, never retried).
