# Structured proofs: the optional step tree (#127, phase 3)

Status: **decided by the human, 2026-12-02** (section "Decisions" below). No code yet. #127's phases 0-2
(reword chains, mechanical modulo discharge, structured claim records with `hypotheses:`
and per-item `items:`) are merged; phase 2 left `steps:` out of scope. This file proposes
the proof format that completes the issue's third bullet ("`steps:` (optional) a
sub-claim tree for long proofs, Lamport style"), states its costs, and ends with the
decisions it needs (section 8).

## Decisions (the human, 2026-12-02)

The human ruled on the eight decisions of section 8. All follow the recommendation except
D6.

- **D1 (a).** The steps live in the attempt's `## Proof` only, with an optional
  `form: steps` frontmatter flag; nothing in the claim record.
- **D2 (a).** Lamport's `<1>2` numbers with ASSUME/PROVE/CASE/QED and `BY … DEF …`.
- **D3 (a).** Two levels, a third only with a stated reason; the flat form is the default.
- **D4 (b).** The form is required for a composite proof kept together and for a repair
  after an unpinned GAP; optional otherwise.
- **D5 (B).** The VERDICT gives one word per level-1 step, checked for consistency against
  the items; decisions stay per item.
- **D6 (b), not the recommendation.** The review after a step repair is an informed run
  now, like a reword (#147): changed steps reviewed in full, unchanged steps read against
  the base pass's reports, the QED chain always re-checked. Phase 3e carries it (section 9).
- **D7 (P2).** A `% step <1>2` comment per paragraph in the tex; the step skeleton as a map
  in the paper's verify brief.
- **D8 (b).** The item closure proposes inputs, modulo and `hypotheses_used`; the run's word
  decides; a mismatch is an anomaly.

Models: L. Lamport, *How to Write a 21st Century Proof* (2012): numbered hierarchical
steps `<1>1`, `<2>3`, each an ASSUME/PROVE assertion with a `BY` line of the facts it
uses, every level closed by a `QED` step. Isabelle/Isar (`assume … have … using … by …
show …`): the same structure as a checked language. Naproche/ForTheL: a controlled natural
language. We take Lamport's structure and naming, and nothing of the formal languages.

## 1. Goal and non-goals

**What the step tree buys.** Today the rigor-reviewer rebuilds an obligation ledger by hand
on every run ("every step as a one-line claim with its justification", procedure step 2),
and the prover's attempt hides that ledger in prose. A step tree written by the prover is
that ledger, made once and checked by everyone:

1. **A check per step.** The reviewer confirms or rejects each step against its `BY` line;
   "nothing" as a justification becomes visible before review (an empty `BY` on a
   non-trivial step).
2. **A GAP pinned to a step.** `blocking: <1>4` names one assertion with its local
   hypotheses. The repair rewrites that subtree; the falsifier attacks that assertion; the
   next review knows which steps changed (by hash).
3. **Per-item inputs by closure.** For a structured record (phase 2), the inputs of item
   C2 are the `BY` references of the steps C2's proof uses, transitively. Per-item modulo,
   `hypotheses_used` and the unused-hypothesis finding (the issue's "unused X conical"
   case) become mechanical proposals instead of a reviewer's reading.
4. **Reuse made explicit.** A step whose assertion is used elsewhere is the writing
   guide's extraction signal (rule 3): the tree shows it, and promoting a step to a claim
   object is a defined operation (section 5).
5. **The definition rule per step.** Lamport's `BY … DEF …` separates facts used from
   definitions merely unfolded: exactly the "notation-only definition is never a modulo
   input" rule (#103), now written where the definition is used.

**What it must not do.**

- **Not formal logic.** Steps are mathematical prose with a header line. No quantifier
  syntax, no machine checking, no proof assistant.
- **Not bloat.** The writing guide wants proofs of 1-10 lines and treats labels as a
  warning sign (rule 3: "a proof that needs parts, steps or cases is often proving a
  composite statement"); "no lists of reasoning inside a proof" (rule 5). A step tree is
  **never a license for a long proof**: a proof that needs a third level, or a level-1
  step over about five lines, is a chain of lemmas that was missed. Short proofs keep
  prose; the form is opt-in (section 7).
- **Not cited from outside.** A step is local to its attempt (rule 3: "never cite a
  paragraph or step inside another proof"). Anything another proof wants is a claim
  object first.
- **Not a status carrier.** Statuses stay on statements and items. A step has a review
  word inside one pass, never a registry status.
- **Not shown in the paper** as numbered steps (section 6).

## 2. The format

### 2.1 In a notebook attempt (markdown)

The stepped form replaces the prose of `## Proof`; every other section of `attempt.md`
stays. One step is a paragraph opening with a bold number, its assertion, a `BY` line,
and its own argument (or its sub-steps):

```
**<1>3.** ASSUME $x \in \Sigma$. PROVE $u(x) \in F$.
BY H2, <1>1, <1>2, nb:LEM-7#C4. DEF nb:DEF-2.
<the step's argument: a few lines of prose, or its sub-steps <2>1, <2>2, ...>
```

- **Numbering.** Lamport's `<level>index`: `<1>1, <1>2, …` at the top, `<2>1, …` inside a
  level-1 step (the level number restarts under each parent, as Lamport's does; the full
  name of a sub-step is its parent plus itself, `<1>4.<2>2`, used only in reviews and
  hashes). `<1>0` is allowed for a setting step ("the objects exist and have these
  properties").
- **Assertion.** A bare assertion means PROVE it. `ASSUME A. PROVE P.` introduces local
  hypotheses (a fixed object, a case); `CASE A.` is `ASSUME A. PROVE` the parent's goal
  (Lamport's case split). The assertion is one sentence, as the writing guide wants a
  statement's claim to be (rule 4).
- **QED.** Each level that has sub-steps ends with `**<n>k.** QED. BY …`, the deduction of
  the parent's goal from its siblings; in the paper it becomes the closing plain text
  (rule 5: no "Conclusion" label). A flat proof's last step is its QED.
- **Items.** For a statement with items (phase 2), a level-1 step may say `PROVE C2` (in
  the paper's registry, the item key: `PROVE compact`). Every item has exactly one such
  step, or the top-level QED proves all items at once. This is the step that the item's
  closure starts from (section 3).
- **`BY` references.** Comma-separated, each one of:
  - `H2`: a named hypothesis of the statement (phase 2); a step's own ASSUME is cited as
    the step number;
  - `C1`: another item of the same statement, only when the step proving it comes earlier
    (the guide's "an item another item implies");
  - `<1>2`: an earlier step in scope (Lamport's rule): an earlier sibling, or an earlier
    sibling of an ancestor. Never a later step, never a sub-step of another step, never a
    step of another attempt;
  - `ns:id`, or `ns:id#C3` for one item of a structured record (a paper item:
    `paper:lem:strip-bound#it:key`): a registry statement;
  - `bib:key#pinpoint`: a published result with its card;
  - `standard: <name>` for folklore by the human's word (rule 1), e.g. `standard:
    crystallographic restriction`.
- **`DEF` references.** Definitions only unfolded (notation): never inputs, never modulo.
  A definition whose content the step uses goes in `BY`, and that is the review's cue to
  ask which part of its content (the definition rule).
- **The step's argument.** Prose, every inference with its reason (rule 8). A step that a
  graduate reader supplies at once has an empty body: its `BY` line is the proof (rule 7).
  A body past about five lines is split into sub-steps or extracted.
- **A missing argument** is written `GAP.` in place of the body, and listed under `## Gaps`
  with its step: `- [fix-unclear] <1>4: no bound on …`. The `[fix-known]`,
  `[fix-unclear]`, `[needs-assumption]` classes of #126 are unchanged; they gain the
  anchor.
- **Depth.** Two levels. A third only with a one-line reason in the step; never four. A
  deeper need is a lemma (rule 3).
- **Remarks.** Asides "not used in the proof" leave the tree (under the attempt's notes),
  so that the tree is exactly what is claimed.

### 2.2 The flat form

Most proofs that take the form at all need only level 1: numbered step paragraphs, each
with an assertion and a `BY` line, ending in a QED step. That is the writing guide's rule-5
composite proof ("**Step 1:** *p* lies in a cylinder of *C*.") with the reasons pulled into
one line. The flat form is the default; level 2 is for a step that is itself composite but
too specific to extract.

### 2.3 What is checked mechanically (no reading needed)

A parser (section 3) refuses, with file:line: a number out of sequence; a reference out of
scope or forward; a `PROVE Cn` for an item the statement lacks, or an item with no proving
step; depth over the limit; a `BY` registry id or bib pinpoint that is not in the
frontmatter's `dependencies:` (and the reverse: a dependency no step cites); a `GAP` step
not listed under Gaps. It warns on: a hypothesis no step cites (the unused-hypothesis
finding, before any review), a step with an empty `BY` and a body, a definition in `BY`
that is tagged `notation-only` (it belongs in `DEF`).

## 3. Registry representation

**Options.**

- **(a) The attempt body only** (recommended). The steps are the text of `## Proof`; a
  parser in the registry core (`registry/core/steps.py`, beside `structure.py`) reads
  them on demand. `registry.py steps <ns:id> [--attempt n] [--json]` prints the tree, each
  step's `BY`/`DEF`, its hash, each item's closure (its steps and inputs), and the
  problems of 2.3. Nothing new in the claim record; nothing new in the attempt's
  frontmatter except an optional `form: steps` that turns the 2.3 checks from warnings
  into refusals.
- **(b) Also an attempt-frontmatter map** `steps:` (one level: `"<1>3": [H2, <1>1,
  nb:LEM-7#C4]`). It fits `fm.py`'s one-level-map limit, but it duplicates the body (rule
  2, "say everything once") and drifts from it; its only gain is reading without a parser.
- **(c) A `steps:` field in the claim record.** Rejected: the record is the statement, a
  proof attempt is replaceable (a repair renumbers), and a status per step would invent a
  status for something that is not a statement. `fm.py` has no list of maps either, so the
  tree could not be stored without flattening.

**Hashing.** The statement hash and the per-item hashes (phase 2) stay the units for
statuses and stale checks. Steps get a **content hash, computed, never stored in a record**:
the hash of the step's assertion, its `BY`/`DEF` set and its body, with step numbers masked
(`<n>k` read as `<*>`) so that renumbering alone changes nothing; the citation graph is
compared separately (a changed `BY` edge is a change of the step that has it). Step hashes
are written once per review pass, beside the pass's records (`steps.json`: step name,
assertion, hash), by the verify workflow when it builds the brief. A later pass then
diffs by hash: unchanged, changed, added, removed. This is what the reword brief of #147
needs ("review every step of the proof now that differs from the one reviewed"): today the
reviewer finds the differences by reading two proofs; with steps the brief lists them.

**Item closure.** For item Cn: the step `PROVE Cn`, then every step its `BY` cites, and
their sub-steps, transitively, including an earlier item's proving step when `BY Cm`
cites it. The item's **proposed inputs** are the registry ids and bib pinpoints in that
closure; its **proposed hypotheses** the H's. These feed the review (section 4) and the
per-item modulo, never the status directly.

## 4. Reviews

**What the reviewer does per step.** The brief hands the step tree as the starting ledger
(procedure step 2), after the reviewer has pinned the statement down and tried to break it
(steps 1 and 3 stay first, so the decomposition does not anchor the reviewer). Per step:
does the assertion follow from its `BY` within their real hypotheses (a card for a bib
input, a status for a registry id, the step's ASSUME in scope)? Is a `DEF` entry really
notation only? Does each QED follow from its siblings, and does the top level prove the
statement as stated (the decomposition itself is an obligation: a tree of true steps
whose QED proves a different statement is a `global OVERSTATED` finding)? An unlisted
input a step uses is the existing `add_dependency` suggestion, with the step named.

**The VERDICT block** gains one optional line after `items:`:

```
steps: <1>0 CONFIRMED; <1>1 CONFIRMED; <1>2 CONFIRMED; <1>3 CONFIRMED;
       <1>4 GAP; <1>5 CONFIRMED; <1>6 CONFIRMED modulo nb:DEF-3; <1>7 CONFIRMED
blocking: <1>4.<2>2: the torsion of u(x) needs G finite, which <2>1 shows only for ...
```

One word per level-1 step (the four verdict words, PLAUSIBLE for a step the run could not
check); a level-2 step is named only when it carries a finding, and then its parent's word
is the weaker of the two. `blocking` names a step whenever the attempt has steps. Without
steps in the attempt the line is left out, as today.

**Options for what the decision table does with it.**

- **(A) Evidence only.** `steps:` is landed and shown; `blocking` names a step; the
  decision stays per item exactly as now. Cheapest; the gain is the pinned GAP.
- **(B) Consistency, decided per item** (recommended). As (A), plus mechanical checks: every
  level-1 step has a word (else the anomaly `steps-incomplete`, and the run is read by its
  items as today); an item CONFIRMED by the run must have every step of its closure
  CONFIRMED, and its modulo must contain the modulo of those steps (else an anomaly, and the
  item is read at the weaker word); a run's `blocking` step must be one it calls GAP. When A
  and B disagree, the disagreement names the steps where their words differ, so the
  follow-up ticket targets one step instead of "the proof".
- **(C) Steps decided on their own.** A step CONFIRMED by both runs is "settled" and a
  repair is reviewed only on its changed steps. Most powerful and most dangerous: errors
  of composition (a QED that does not follow, a step proving a shade of what the next one
  uses) fall between steps, and a blind pass would no longer be blind to the previous
  one. Not recommended as a blind route; its safe form is the informed re-review of
  section 5.

Per-item modulo then has three possible sources: the reviewer's word (today), the closure's
proposal checked against the word (B), or the closure alone (mechanical). Recommended: the
closure proposes and the run's word decides; a mismatch is an anomaly, never silently
resolved (decision D8).

## 5. The prove workflow

- **The prover** writes the stepped form when the attempt must use it or the prover chooses
  it (section 7); `attempt.md` gains a comment with the grammar of 2.1, and `prover.md` one
  paragraph. The `dependencies:` list stays required; the parser checks it against the
  union of the `BY` lines, which replaces part of the clerk's reading in `prove.js`
  (`depCheck`: the Inputs section against the frontmatter) by a script check when the form
  is used.
- **Outcome stage.** `prove.js` reads the outcome from `registry.py steps --json` when the
  attempt has `form: steps`: the `GAP` steps with their classes, each gap's step, the item
  closures. The gap schema gains `step`. `outcome: complete` is refused with a `GAP` step
  left that is not a dependency on a declared input.
- **A failed step → the falsifier targets it.** The falsifier ticket's ask states the step
  as a conjecture: the statement's hypotheses, the step's ASSUME and the assertions of the
  steps it cites, then its PROVE. That is a sharper target than "where the attempt failed",
  and it is often a statement about one named object that a test settles.
- **A step citing an unreviewed input.** The input rows of `prove_inputs.py` (#126: action
  `verify` or `prove` per input) gain the steps and items that use the input; the ticket
  filed for the input names them, and the item closure says which items stay
  proved-modulo it, so the discharge (phase 1) is per item from the start.
- **Promoting a step.** A step that the prover, a reviewer or the Author finds used
  elsewhere, or more general than its proof (rule 3's tests), becomes a claim object
  (`claims_new`, `sketch`, its proof the step's body as `attempt-1.md`), and the step's
  body becomes `BY ns:NEW-1`. The tree records the extraction; the guide's rule decides
  whether to do it.
- **A repair after a GAP pinned to a step** is a new attempt that rewrites that step's
  subtree and keeps the rest byte for byte where it can; the attempt's opening note lists
  the changed steps, and the step-hash diff checks the list. Its review is an informed run,
  as a reword is given (#147), decided as D6 (b): the brief lists the changed, added and
  removed steps from the diff of the repair's step hashes against the base pass's
  `steps.json`; the changed and added steps are reviewed in full, the unchanged ones are
  read against the base pass's reports (their words and findings), and the QED chain (every
  QED, and the top level against the statement as stated) is always re-checked, changed or
  not. A run that finds a changed step reaching into an unchanged one (a changed assertion
  that a cited step relied on in a different shade) reviews that step in full too and says
  so. A repair of a proof without steps, or one whose diff cannot be computed (no
  `steps.json` on the base pass), gets a fresh blind pass, as today.

## 6. Paper landing

The paper shows no Lamport numbers: the guide wants deduction in prose, items in
"For \cref{it:…}, …" paragraphs (rules 4 and 14), and step paragraphs only for a composite
proof kept together (rule 5). The math-writer therefore lands a stepped attempt as:

- **A flat proof** of at most a few steps → plain prose; each `BY` becomes the inference's
  reason ("by \cref{lem:strip-bound}", "since $P$ is rational" for `H1`); `DEF` entries
  vanish; the QED is the last sentence.
- **Item steps** (`PROVE Cn`) → one paragraph per item, "For \cref{it:key}, …", in item
  order.
- **A composite proof kept together** → level-1 steps become rule-5 paragraphs with run-in
  labels ("\textbf{Step 1: $L(Y) \subseteq \Lambda(X)$.}"), after a one-sentence plan;
  level-2 steps become sentences inside their paragraph, never labels; the QED is plain
  text after the last step.
- **A step the guide says to extract** (used elsewhere, more general) → a `research`
  ticket, as any new statement is today; the math-writer never extracts on its own.

**Whether the tex keeps a trace** of the steps is an option (decision D7):

- **(P1) none**: the attempt is the stepped record, the paper is prose;
- **(P2) a comment per paragraph** (`% step <1>2`), invisible in the PDF and harmless on
  Overleaf, so a reviewer or a repair can map a paper paragraph to its step and the paper's
  verify brief can include the attempt's step skeleton (assertions and `BY` only) as a map;
- **(P3) an invisible macro** `\step{<1>2}`: checkable by the paper checker, but a preamble
  change (proposed separately, by the paper's rules) and one more macro for the coauthors
  to ignore.

A paper statement is reviewed on its tex, as now; the step tree reaches its review only as
a map (P2), never as the text under review.

## 7. Migration and when the form is required

Opt-in and lazy, as phase 2: no existing attempt is rewritten; a proof takes the form when a
new attempt is written under the rule below. Options for the rule (decision D4):

- **never required**: the prover chooses; the gain depends on its habits;
- **required for a composite proof kept together** (the guide's rule 5, which already asks
  for step paragraphs) **and for a repair attempt after a GAP** whose `blocking` named no
  single step (recommended): the two places where the tree pays most and costs least;
- **required past N steps or lines**: easy to check, but it rewards exactly the long proofs
  rule 3 tells the prover to split.

In every case a proof of a few inferences stays prose, and the form never makes a proof
over the length limit acceptable.

## 8. Decisions for the human

**Decided 2026-12-02** (section "Decisions" at the top): D1 (a), D2 (a), D3 (a), D4 (b),
D5 (B), D6 (b), D7 (P2), D8 (b). Each follows the recommendation below except D6, where the
human chose (b) over the recommended (a). The options are kept for the record.

1. **D1. Where the steps live.** (a) In the attempt's `## Proof` only, parsed on demand,
   with an optional `form: steps` frontmatter flag; (b) also a `steps:` map in the
   attempt's frontmatter; (c) a `steps:` field in the claim record. *Recommendation: (a).*
2. **D2. Notation.** (a) Lamport's `<1>2` numbers with ASSUME/PROVE/CASE/QED and `BY …
   DEF …`; (b) dotted numbers `1.2` with the same keywords; (c) bold "Step 1" paragraphs
   with a `BY` line only, no ASSUME/PROVE. *Recommendation: (a) (it is the public model the
   issue cites, and `<n>` cannot be mistaken for an equation or item number).*
3. **D3. Depth.** (a) Two levels, a third only with a stated reason; (b) three levels
   freely; (c) one level only. *Recommendation: (a), with the flat form as the default.*
4. **D4. When a proof must use the form.** (a) Never; (b) a composite proof kept together
   and a repair after an unpinned GAP; (c) any proof past N steps or lines.
   *Recommendation: (b).*
5. **D5. What reviews do with steps.** (A) Evidence only (`blocking` names a step); (B) a
   word per level-1 step in the VERDICT, checked for consistency against the items,
   decisions still per item; (C) steps decided on their own and repairs reviewed per step.
   *Recommendation: (B).*
6. **D6. The review after a step repair.** (a) A fresh blind pass, as today; (b) an
   informed run like a reword (#147): changed steps in full, unchanged steps against the
   base reports, the QED chain always. *Recommendation: (a) now; revisit (b) after a few
   stepped repairs have been reviewed blind and the step-hash diff has been seen to work.*
   **Decided: (b)**, now, against the recommendation; section 9 sizes it in phase 3e.
7. **D7. The paper's trace of the steps.** (P1) none; (P2) a `% step <1>2` comment per
   paragraph and the skeleton as a map in the paper's verify brief; (P3) an invisible
   `\step{}` macro (a preamble change). *Recommendation: (P2).*
8. **D8. Per-item modulo and `hypotheses_used`.** (a) The reviewer's word only, as today;
   (b) the item closure proposes, the run's word decides, a mismatch is an anomaly; (c)
   the closure decides alone. *Recommendation: (b).*

## 9. Cost

| Phase | What | Size (rough) |
|---|---|---|
| 3a | The format in words: `attempt.md` comment, a paragraph in `prover.md`, the guide's "In a notebook attempt" section, this file's grammar in the Researcher's `notebook-editing.md` | docs only, ~80 lines |
| 3b | `registry/core/steps.py` (parser, scope and dependency checks, step hashes, item closures), `registry.py steps`, `check` warnings for `form: steps` attempts; tests on fixtures | ~350 lines + ~300 of tests |
| 3c | Reviews: the rigor-reviewer brief (the tree as the starting ledger, the `steps:` line), `land_verdict.py` (the line), `decision_table.py` (option B checks, step-named disagreement), `steps.json` written per pass by `verify.js` | ~250 lines + ~250 of tests |
| 3d | Prove: `prove.js` outcome from the parser, gap `step`, the falsifier ask per step, `prove_inputs.py` rows with steps and items, the promotion operation | ~200 lines + tests |
| 3e | Paper: math-writer landing rules, (P2) comment convention, the skeleton in the paper's verify brief. The informed repair review (D6 (b)): `reviews.py new-pass --repair-of <base pass>` and `reword-brief` in a step-repair mode (the statement unchanged, the changed/added/removed steps from the hash diff of the two `steps.json`, both proofs inlined as `--proof-file` / `--base-proof-file` already do), the rigor-reviewer's informed procedure for steps, `decide_reword` with a step-repair scope (R's `steps:` line must word every changed step and every QED, else the anomaly `steps-incomplete`), a `base_steps` link in the grounds so that `reword_chain` can chain a pass on an unchanged statement hash, and `prove.js` filing the informed review after a stepped repair | ~120 lines (paper) + ~250 (repair review) + ~300 of tests |

3a alone is usable (a prover can write the form and a reviewer can read it); 3b is the
first code and the prerequisite of the rest; 3c and 3d are independent of each other; 3e
last. With D6 (b) decided, 3e depends on the per-step hash diff being in place from 3b
(the step hashes) and 3c (`steps.json` written per pass), since the repair review's brief
is that diff; a base pass reviewed before 3c has no `steps.json`, so its repairs still get
a blind pass. The repair review roughly triples 3e (from ~120 lines to ~370, tests from a
few to ~300): it is about half the size of #147 (~730 lines changed with tests), because
it reuses that machinery rather than building it: `reviews.py reword-brief` (the bundle,
already carrying both proofs since #147), `decision_table.decide_reword` (the table, with
its reword-gap route back to the producer and the recursive base check) and
`grounds.reword_chain` (the chain of informed passes back to the blind root), each
extended for a pass whose statement did not change. The whole of phase 3 grows from about
1000 lines of code to about 1250, plus tests.

## 10. Worked examples on real proofs

The examples are anonymised (`nb:` ids, neutral labels); the mathematics is that of real
proofs in a notebook and in a paper, shortened.

### 10.1 A notebook lemma: cyclic deck group, bounds on the relative lattice

The attempt (its second, complete) already writes seven bold
"Step 0-6" paragraphs, an Inputs table and three "Remark (not used)" asides. The statement
was restructured in phase 2 style: **H1** $S$ compact rational conical with $K_S$ cyclic of
order $k$; **H2** every marked point of $M$ has a non-trivial stabiliser; **C1**
$k \in \{2,3,4,6\}$; **C2** a translate $u_a$ of the period map sends the marked set into
$F_k$, and $\Lambda/L \le G_k$; **C3** the bounds on $c$ and $e$. In stepped form:

```
**<1>0.** M is a compact connected torus cover; each δ ∈ Δ is an isometry of M with
linear part D(δ), and D is an isomorphism onto K_S.
BY H1, nb:FND-15#C3, nb:FND-9#C1, nb:FND-19, standard: compactness. DEF nb:DEF-1.
<the lattice argument: L spans R^2, else a linear function has a maximum on M>

**<1>1.** PROVE C1.  BY H1, H2, <1>0, nb:LEM-7#C1, standard: crystallographic restriction.

**<1>2.** There is a ∈ A with u_a ∘ φ^j = r^j u_a on M for every j.
BY <1>0, <1>1, nb:LEM-7#C2, nb:LEM-7#C3.

**<1>3.** ASSUME x a marked point. PROVE u_a(x) ∈ F_k.  BY H2, <1>1, <1>2, nb:LEM-7#C4.

**<1>4.** PROVE C2.
  **<2>1.** G_k is finite.  BY nb:LEM-7#C4.
  **<2>2.** u(x) is torsion for every marked x.  BY <1>3, <2>1.
  **<2>3.** QED.  BY <2>2, nb:LEM-8, <1>0.

**<1>5.** G_k ≅ (Z/2)^2, Z/3, (Z/2)^2, Z/2 × Z/6 for k = 2, 3, 4, 6.  BY <1>1, nb:LEM-7#C4.
  <the two kernel identities as <2>1, <2>2, then CASE k = 2, 3, 4, 6 as <2>3 ... <2>6>

**<1>6.** PROVE C3.  BY <1>4, <1>5, <1>0. DEF nb:DEF-3, nb:DEF-4.
  <A[N] ≤ Λ/L iff L ⊆ NΛ, proved inline>

**<1>7.** QED.  BY <1>1, <1>4, <1>6.
```

What the tree shows that the prose did not: C1's closure is `<1>0, <1>1` and its inputs
are three proved lemmas and `nb:LEM-7#C1`; C3 alone uses the two definitions, as `DEF`, so
they can never become its modulo (the definition rule); H2 is used by C1 and C2, and every
hypothesis is cited. One finding of the review that preceded this attempt (Step 6 took a
fact from a definition's notes, which no record proves) would have read `<1>6: BY cites
nb:DEF-3 for content its record does not prove`, and the repair (prove it inline) changed
`<1>6` only, which a step-hash diff would have confirmed instead of the prover's note
"no step, input or conclusion changed". The three remarks leave the tree. Length:
the stepped `## Proof` is shorter than the prose one, because the `BY` lines replace the
"by X (item 3, `proved`; hypothesis: …)" parentheticals.

### 10.2 A paper proposition with a composite proof: two relative lattices are equal

Statement: **H1** $X$ a torus cover; **H2** $\pi \colon X \to Y$ a translation covering with
$g(Y) > 1$; conclusion $\Lambda(X) = \Lambda(Y)$, and "in particular" $\rho_X = \rho_Y
\circ \pi$ for suitable base points. The tex already has a plan sentence, "Step 1", "Step
2" and a closing paragraph. As a stepped attempt (two items: **C1** the equality, **C2**
the relative coverings):

```
**<1>1.** Λ(X) ⊆ Λ(Y), and Q·L(X) = Q·L(Y).  BY H1, H2, paper:fact:covering, paper:lem:inclusion.
**<1>2.** L(Y) ⊆ Λ(X).  BY H2, <1>1.
  <a zero σ of ω_Y exists as g(Y) > 1; a loop at σ lifts to a path between points of Σ_X>
**<1>3.** Λ(Y) ⊆ Λ(X).  BY <1>2, paper:lem:periods.
**<1>4.** PROVE C1.  BY <1>1, <1>3.
**<1>5.** PROVE C2.  BY C1, <1>4. DEF paper:defn:torus.
  <both maps send a point to the holonomy of a path from the base point, modulo Λ>
```

Mechanical findings before review: H2's genus clause is used only in `<1>2` (the reviewer
is told where to look for "is $g(Y) > 1$ needed?"); C2's closure contains C1's, so C2 is
proved-modulo whatever C1 is. Landed (option P2), the tex is what it is today plus the
comments:

```
    The converse inclusion takes two steps: first ..., then ...; the last paragraph is the
    statement on $\rho_X$.
    % step <1>2
    \textbf{Step 1: $L(Y) \subseteq \Lambda(X)$.} As $g(Y) > 1$, ...
    % step <1>3
    \textbf{Step 2: $\Lambda(Y) \subseteq \Lambda(X)$.} ... by \cref{lem:periods} ...
    % step <1>5
    \textbf{The relative coverings.} Fix $\sigma_0 \in \Sigma_X$ ...
```

`<1>1` and `<1>4` are sentences, not labels (the plan sentence and the closing deduction),
as rule 5 wants.

### 10.3 A paper proposition with four items, held back by one

The issue's first piece of evidence: a proposition with four items (the unfolding's
structure group; finiteness of the cone set; the cone points of the unfolding; compactness)
went from proved to proved-modulo because three items' inputs were unreviewed. Its proof is
already four "For the n-th item, …" paragraphs. Stepped, it is four level-1 steps, `PROVE
group`, `PROVE finite`, `PROVE cones`, `PROVE compact`, with `BY` lines; `<1>4 PROVE
compact` cites `group`, `finite` and `cones`. The closures then give, without anyone's
reading: item `finite` uses no registry input at all (it is proved as soon as its own step
is confirmed); `group` rests on one proposition; `cones` on two lemmas and `group`;
`compact` on all of these plus two more lemmas. Per-item modulo
(phase 2) and its discharge (phase 1) then follow the closure, and the one unreviewed input
holds back exactly the items whose closure contains it. The paper's proof keeps its four
paragraphs; with P2 each carries `% step <1>n`.
