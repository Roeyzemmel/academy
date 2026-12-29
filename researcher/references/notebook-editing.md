# Editing a notebook

The editing contract of every Researcher notebook (the layout is the scaffold's
`templates/notebook/README.md`). Who may write what is the role cut
(`academy/references/roster-rules.md`): `prover` writes objects and proof attempts,
`lead-researcher` the directions and the journal, `claim-keeper` the statuses; hooks
enforce it. A home's `.claude/rules/` adds only what is its own (its assumption names,
frozen folders, old-label maps).

## What is the source of truth

| path | role |
|---|---|
| `objects/<kind>/<ID>.md` | **source of truth**, one object per file, in the folder of its `kind` (a record's `kind` must match its folder) |
| `proofs/<ID>/attempt-<n>.md` | proof attempts, named by the object's `proof:` field; a failed one is kept |
| `journal/*.md` | working memory; never graded |
| `audits/<subject>/*.md` | ledger entries, one per file, landed by the `land_review` hook; a new verdict is a new file, an entry is never rewritten |
| `views/` and any other file the home's registry profile generates | **generated** by `registry.py build`; never edit them, the record hook rebuilds after every edit to an object |

Ask the registry, don't read files whole: `registry.py find`, `show ID --deps`,
`show ID --full`, `usedby ID --transitive`, `resolve "old label"`.

## Object files

The frontmatter schema is the scaffold's `_templates/object.md` and the registry's
schema v2. The frontmatter is the registry's strict YAML subset
(`academy/registry/core/fm.py`): `registry.py check` rejects anything else. Fields worth
knowing beyond the obvious:

- `modulo`: the missing inputs of a `proved-modulo` object: ids, one item of a structured
  record as `GEO-140#C1` (`ns:id#C1` in another home; #180), a card pinpoint
  `bib:KEY#PIN`, or plain text (which no discharge can follow). An item input is
  established by that item's own status, in a record that is not itself `proved` only when
  a review pass (or a cited version) of the current statement confirms the item and no newer
  run on it gives the item a weaker word: a reworded item waits for its new pass. Rewording
  only its siblings leaves it standing when the pass has an `items.json` whose hash of the item
  and `shared` hash (hypotheses, notation: all the items share) are still the current ones,
  and no later run speaks against it, a reword run or a whole verdict without a word on the
  item included (#200). `GEO-140` alone needs the whole record proved.
  `check` refuses an item its record does not have, and a record without `items`.
  Nothing is set `proved-modulo` an input that is refuted (#203); a record that rests on an
  input refuted since keeps its status, and `check` and `stale` report it.
  `depends_on` names records only: put `GEO-140` there.
- `depends_on` (ids the statement or proof uses), `bears_on` (ids it is evidence for, any
  namespace), `supersedes` (one-way; `superseded_by` is derived).
- `lifecycle`: active · superseded · dropped (not a status).
- `aliases`: every old label that has meant this item; `resolve` maps them.
- `tags`: free labels. `notation-only` on a definition marks it as used only as notation:
  the Expert's decision table then drops it from a verdict's `modulo` list; any other
  definition listed there stays an input (`proved-modulo`, #103). The tag is the
  human's call; a reviewer's own mark never counts.
- `evidence` rows `type | ref | verdict | run_id | note`; `history` rows
  `date | status | note`, newest first.
- `body_status_ack: "why"` silences a reviewed mismatch between the body's first status
  word and the `status`.

Body: `## Statement`, `## Proof` (a one-line pointer to the `proof:` attempt), `## Notes`.

**Structured records (optional, #127).** A statement with several conclusions may name
its hypotheses and its items, so that each conclusion carries its own status, modulo
and hash (a whole proposition is no longer held back by one item's inputs, and a
reworded item invalidates only its own reviews). Two map fields:

```
hypotheses:
  H1: "P is a rational polygon"        # its text, or the definition it uses
  H2: DEF-4
items:
  C1: [proved]                         # [status, modulo input, ...]
  C2: [proved-modulo, GEO-9]
```

and in `## Statement` one line per part, `**H1.** ...` / `**C1.** ...` (a `- ` bullet
before it is allowed); a part runs to the next part's marker, a blank line or a heading.
Every `items` key has its `**C<n>.**` line and every such line a key; the same for the
hypotheses. The record's `status` is the one its items derive (every item `proved` ->
`proved`; every item `proved` or `proved-modulo` -> `proved-modulo`, `modulo` the union
of the items'; otherwise the weakest item status), and `registry.py check` refuses a
mismatch. Each item's hash covers the hypotheses' texts and its own text:
`registry.py statement ID --items` lists them (the whole-statement hash is unchanged).
An item's status is set on two independent runs that agree **on that item**: with grounds
naming the `item` and its current `item_hash`, the keeper reads each run's `items:` entry
for it, not the run's verdict on the whole (#180), and never stronger than the steps under
it (`steps:` against the pass's `steps.json`); a run without such an entry counts by its
verdict. An item is read past its run's own verdict only when that verdict is GAP or
DISPROVED and another item is that weak, the model is a primary, the two runs are the
latest A and B of one pass not abandoned, and the decision table proposes that status for
the item on them; then every input the runs name for it
(with its steps' inputs) must be in the grounds' `modulo` or be established already. An
`items:` line that speaks of the item in any form but `KEY VERDICT [modulo a, b]`, entries
separated by `;`, is refused.
On every route to `proved` or `proved-modulo` on a proof review (one item, or the whole
record) the keeper also asks the decision table about the same runs (#194): the status is
no stronger than the table's, and an input it leaves open is in the grounds' `modulo`.
In the paper an item key is its `\label{it:KEY}` without the `it:` prefix, its text is
the `\item` that carries the label, and the hypotheses' texts are the frontmatter's.
The migration is lazy: a new or reworded claim takes the form; an old record keeps its
own until it is next touched, when `registry.py structure ID` proposes the fields from
its body (each item at the record's status) and `--write` adds them. It also reads the
older forms: `(H1) ...` lines or bullets (usually under `**Hypotheses.**`) and the
enumerated list (`1.`, `(1)`, `(a)`, `(i)`) of a `**Claim.**` block, whose items become
C1, C2, ... in order (the proposal prints the original numbering to check); the item
texts, and so their hashes, are the lines as written. A mix of forms, a hypothesis
labelled like `(H3')`, a list out of order, or an equivalence ("the following are
equivalent") is refused: restructure such a statement by hand. Never bulk-migrate.
The record carries no `steps:`: a step tree lives in a proof attempt (below).

**Verbatim bodies.** Text migrated from an older source keeps its old labels, its old
status words, its old paths and its original numbering; inside such a block a bare
"Prop. 1.6" means that block's own document, as named in `source`. Never reword it.

**Cleared statements are frozen.** After a claim is cleared, never edit its Statement or
Proof: a repair is a new object that `supersedes` it, or a new proof attempt, and a fresh
review.

**New material.** `registry.py new PREFIX --title "…"` (or `claims_new`) creates the next
free id, unsettled, in the folder of its kind. A number is never reused and an id never
renamed. A direction comes from `notebook.py new direction DIR-<n>`.

**Superseding.** Never delete an object. Set `supersedes: [OLD]` on the new one; the old
one's `lifecycle` becomes `superseded` through claim-keeper, and each gets a history row.

## Proof attempts in the step form (#127)

An attempt's `## Proof` may be a tree of numbered steps (Lamport's structured proof) instead
of prose; every other section of the attempt stays. The attempt's frontmatter then says
`form: steps`, and nothing about the steps goes into the claim record. The grammar
(`academy/registry/core/steps.py` is the parser; `registry.py steps ID` prints the tree, its
findings, the item closures and the step hashes, and exits non-zero on a violation;
`registry.py check` reports the same findings as warnings):

```
**<1>3.** ASSUME $x$ a marked point. PROVE $u(x) \in F$.
BY H2, <1>1, <1>2, nb:LEM-7#C4. DEF nb:DEF-2.
<the step's argument: a few lines, or its sub-steps **<2>1.**, **<2>2.**, ...>
```

- **A step** opens a line with `**<level>index.**`: `<1>1, <1>2, ...` at the top (`<1>0` for
  a setting step), `<2>1, ...` under a level-1 step, the index restarting under each parent.
  Its assertion is one sentence: bare (PROVE it), `ASSUME A. PROVE P.`, `CASE A.` (the
  parent's goal under A), `PROVE C2` (the step proving item C2; in the paper's registry the
  item key, `PROVE compact`), or `QED.` (the parent's goal from its siblings).
- **Each level ends in a QED step.** The top level may end without one when every item of
  the statement has its own level-1 `PROVE` step; otherwise either every item has exactly one
  such step or none has, and the top-level QED proves them all.
- **`BY`** (on the assertion's line or the next) lists, comma-separated: hypotheses `H2`;
  items `C1` (only once a step proving C1 came earlier); earlier steps in scope (an earlier
  sibling, or an earlier sibling of an ancestor; an ancestor's own number cites its ASSUME
  or CASE); registry statements `ns:id` or one item `ns:id#C3`; published results
  `bib:key#pinpoint` (a pinpoint without commas); folklore by the human's word
  `standard: <name>`. **`DEF`** lists definitions only unfolded (notation): never an input,
  never a modulo, never in `dependencies:` (#103). A definition whose content a step uses
  goes in `BY`.
- **`dependencies:`** equals the union of the `BY` lines' registry ids (an item `ns:id#C3`
  counts as its record `ns:id`) and bib pinpoints; a hypothesis no step cites is a warning.
  `BY`, `DEF` and this list are the only declarations: an id a step's assertion or body cites
  and none of them holds is reported by `registry.py steps --json --prove` (what the prove
  workflow reads: the attempt is not complete), and an id only `## Inputs and their status`
  names, such as what an input itself rests on, is no dependency (#188).
- **A missing argument** is the body `GAP.`, listed under `## Gaps` with its step and class:
  `- [fix-unclear] <1>4: no bound on ...`.
- **Depth.** Flat (level 1) by default; level 2 for a composite step too specific to
  extract; a level-2 step with level-3 sub-steps writes its reason on a line
  `DEPTH: <why>` before them; never level 4. A body past about five lines is split or
  extracted.
- **Never cite a step from outside its attempt**: what another proof needs is a claim
  object first (a promoted step, below). Asides "not used in the proof" go under the
  attempt's notes.

**Promoting a step** (#127, phase 3d). A step used elsewhere, or more general than its
proof (writing-style rule 3), becomes its own claim object with
`notebook.py promote-step <claim> <step> [--id NEW] [--attempt PATH]`: a dry run that prints
the new statement and the files it would write; `--apply` writes them. Without `--id` the new
id is the next free number of the claim's prefix. The new statement (one `**H<n>.**` line per
hypothesis, then `Then ...`) takes as hypotheses, in order, the statement's hypotheses that a
step of the promoted subtree cites (with the record's text when it is structured), the
ASSUME / CASE of the step and of its ancestors, and the assertion of each step or item outside
the subtree that a step inside it cites; its conclusion is what the step proves (a CASE: its
parent's goal). The object is `sketch`, its `proof:` its `attempt-1.md`: the step's argument,
its sub-steps moved up to level 1 and every reference to one of those hypotheses renamed to
its `H` (`outcome: in-progress`, reviewed as a proof of its own). In the attempt the step keeps
its assertion; its body and sub-steps give way to `BY <new id>` and the references that
supply the new hypotheses (with a comment recording the promotion), and `dependencies:` gains
the new id and drops what only the removed lines cited. An attempt still `in-progress` is
edited in place; any other is never overwritten: the change is the next attempt, and moving
the record's `proof:` to it is the prover's. A GAP leaf is promoted as an `open` object with
no attempt, and its *Gaps* entry becomes `- [fix-known] <step>: rests on <new id>` (a
dependency, settled by its own ticket). A QED step is never promoted, nor a step whose
subtree holds another GAP step.

**When the form is required** (the human, 2026-12-02, D4 (b)): a composite proof kept
together (writing-style rule 5), and a repair after a GAP whose `blocking` named no single
step. Otherwise it is optional, and a proof of a few inferences stays prose.

## Statuses

A status moves only through claim-keeper, on two agreeing reviews or the human's word
(`claims_set_status`; from a shell `registry.py set-status ID STATUS --verdict <file>`).
The human's word is an attestation, recorded as `academy:status-vocabulary` says (a
verdict file of `kind: attestation`; never inferred). After a change,
`registry.py usedby ID --transitive` lists every dependant whose status now rests on a
weaker input; `registry.py check` warns on a proved claim that depends on an unproved one.

When a cleared verdict carries an *Allowed wording* for a draft, that wording becomes the
object's Statement (prover), and nothing beyond it. Earn an `open` flag: say what a
counterexample would have to look like, try to build one, and record the class searched.

## Assumptions

`objects/assumption/` holds the hypothesis hierarchy, grouped by prefix
(`registry.assumptionGroups`, rendered in `views/assumptions.md`). `implies:` holds only
proved edges; an edge awaiting verification goes in `implies_pending:` (the claim id in a
comment) and moves into `implies` once that claim is proved. `incomparable_with:` must be
symmetric, and `check` enforces it.

## Directions

`objects/direction/DIR-<n>.md`, from the direction template: `## Program`, then bullet
lists `- <ns>:<id> — one line` under `## Questions`, `## Candidate claims` and
`## Falsifiers` (the smallest case where each candidate could fail), and a numbered
`## Next steps` (at most three). `views/directions.md` shows each item's status.
