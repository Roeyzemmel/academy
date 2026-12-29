# Concluding a proof review

The procedure for the concluder: the `review-chair` agent in the stages of the
`academy-verify` workflow (`workflows/verify.js`), or the main session when
`/expert:verify` runs by hand. In the workflow, **the script launches the runs and holds
sections 1, 1a, 1b and 7.5** (A, B only on `launch_b` with an unchanged hash, the
identical brief, or in amend mode once a suggested dependency is in, one relaunch, a lost
run stops the pass; a GAP verdict files a falsifier request); the chair's stages
are *prepare* (section 0, or 7.1-7.4), *table* (the `decision_table.py <run>.md --json`
check of section 1), *falsifier* (section 1a), *amendment* and *amend-brief* (section 1b) and
*conclude* (sections 2-6, or 7.6-7.7). Section 1 below is the by-hand
route. A review fails loudly, in a verdict; a conclusion fails
silently, by leaving a finding in a transcript nothing will read again. This file is
about the second.

`$E` = `${CLAUDE_PLUGIN_ROOT}/scripts` (fallback `~/.claude/skills/expert/scripts`).
The concluder never grades: it applies `decision_table.py` and records. Its own
opinion of the mathematics never breaks a tie (`academy/references/roster-rules.md`).

## 0. Before run A

- **Take the ticket.** With a ticket: `tickets_update` it `open -> accepted ->
  in-progress` (receiver transitions). The review costs two reviewer runs plus you;
  that cost is the route's, counted by the run that launched you (`budget.md` rule 7).
  The ticket's own `budget` field gates nothing: never block a ticket to ask for budget.
- **Resolve the id.** `py $E/reviews.py resolve <id>` prints the registry id a name stands
  for: itself, or the record whose old label (in a paper, a second `\label` on the same
  environment) it is. Use the printed id everywhere below; the brief's `subject` decides
  where a run lands, so an old label there strands it beside the pass (#166, T-2316).
  `hash`, `new-pass`, `snapshot` and `steps-json` refuse an old label, naming the id. A
  re-hash that prints no hash says nothing of the statement: never read it as "moved".
- **Pin the statement.** `claims_show {id}` gives the statement and where it lives. For
  a statement of a tex file, `py <academy repo>/author/scripts/statement.py <label>
  --where --home <the Author home>` prints its file and the line ranges of the statement
  and its proof; that line is the brief's location (2026-11-13: a brief that named only
  the file sent the reviewer, who has no shell, to a 160 000-character section it
  cannot read whole).
  Hash it through the registry engine: `py $E/reviews.py hash --claim <id>`. That is
  the hash `claims_set_status` checks the verdicts against: for a notebook record the
  `## Statement` section *with* its heading line, for a paper label the whole
  environment, `\begin`/`\label`/`\end` included. Never hash a hand-copied extract
  (`hash --file`): the section body without its heading, or an environment's body,
  hashes differently, and a pass pinned on it cannot ground a status (T-0464, T-1179;
  T-0463 and T-0568 were refused on exactly that).
- **Passes pinned on a hand-copied extract** (before 2026-11-16, T-0464). Older run
  records may carry the hash of the section body without its heading, or of an
  environment's body. To tell: the run's `statement_hash` differs from
  `reviews.py hash --claim <id>` but equals `reviews.py hash --file` of the current
  statement with the heading line (or `\begin`/`\label`/`\end`) removed. Then the text
  did not change, but `claims_set_status` refuses those verdicts. A landed run record is
  never rewritten or re-pinned. A pass of that kind needs nothing until a status
  rests on it; then either a fresh blind pass (as for T-0568), or the human sets the
  status on his word citing the pass (as for T-1179). A hash that matches neither
  means the statement changed: section 7 or a fresh pass, as always.
- **Open the pass.** `py $E/reviews.py new-pass <id> --ticket T-NNNN` gives the pass
  name; `py $E/reviews.py dir <id> <pass>` the folder the hook will land into. Never
  two concurrent passes on one statement: `new-pass` refuses while another pass on
  `<id>` is open (no `decision.md`), except the one open pass of this same ticket, which
  it returns (a rerun on another day resumes it, #89: list the runs already landed there
  with their statement_hash, so the workflow tables them instead of relaunching). Conclude
  another ticket's pass first, or, if it is dead (a
  stalled run, a changed statement), close it with
  `py $E/reviews.py abandon <id> <pass> --reason "..."` and say so in the thread. A rerun
  of the same ticket then opens a fresh pass, on the same day too (its name ends `-2`, #171).
- **Report the falsifier on record** (a blind pass; section 1a uses it on a GAP verdict,
  and a counterexample on record stops B). The
  sources are the ones `researcher/workflows/prove.js` accepts (#117): a falsifier that
  attacked this claim (an experiment or test ticket to the Scientist that tried to break
  it; the prover's own `proofs/<id>/attack.md` is the attack step, not a falsifier); one recorded on a declared input, or on the parent lead or
  direction item, whose class or statement covers the claim (say how, and name the id);
  the ticket's thread (a falsifier request on this claim, once it is back, with its
  result); or the human's waiver on the ticket or the claim (quote the thread line
  `- YYYY-MM-DD human: ...` verbatim; a `human (via main session):` line is the session's
  bookkeeping and does not count, so a session recording the human's waiver through the MCP
  tools passes `via: "human"` with the human's quote). Say what it found (nothing, or a counterexample),
  the statement hash it attacked when its record says it: first the structured fields (a
  lab claim's frontmatter `falsifies: ["<ns:id>@<16-hex hash>", ...]`, one entry per
  target it attacked, the target's hash when the experiment ran), then, for a request this
  workflow filed, the `statement hash <h>` its ask names, any falsifier request on this claim that is filed and not back
  (a ticket titled `Falsifier for <id>`) with its status, and the claim's declared inputs.
- **The brief** (identical for A and B except `run`; paste nothing else — the
  reviewer reads the files, `budget.md` rule 9):

  > Review `<id>`: its statement and proof are at `<for a tex file: the line of
  > statement.py --where, i.e. file, statement lines A-B, proof lines C-D; else the
  > object + proofs/ attempt>`. The question: may it be raised to `proved`? Work through your
  > obligation ledger before reading the proof.
  > subject: `<id>` · pass: `<pass>` · run: `A` · statement_hash: `<hash>` ·
  > ticket: `<T-NNNN or none>`

  For a proof in the step form, the step skeleton that `reviews.py steps-json` printed
  goes before the ids line, with the ask for the `steps:` line (section 1-steps).

- Write nothing in the pass folder (but the `items.json` that `reviews.py new-pass` writes
  for a structured record, #200, and the `steps.json` of `reviews.py steps-json`
  and the `attempt.json` of `reviews.py snapshot`, written before run A), the registry or the board about this review while
  a run is in flight. A reviewer that could read a verdict mid-flight is no longer
  blind (the `review_blind_guard` hook enforces the reviews/ side of this).

## 1. Run A, then the table (by hand; in the workflow the script does this)

Launch `rigor-reviewer` run A (`subagent_type: expert:rigor-reviewer`). When it
returns, the `land_verdict` hook has written `<pass dir>/A.md`. Then

    py $E/decision_table.py "<pass dir>/A.md" --json

- `launch_b: true` (A CONFIRMED on one of the grading primaries (`grading.primaryModels`)): re-hash the
  statement (`py $E/reviews.py hash --claim <id>`, as in section 0); if the hash changed, stop — the statement moved under the review; record
  that and conclude nothing. Otherwise launch run B at once with the identical brief and
  `run: B`, telling it nothing of A (a counterexample already on record stops it: section
  1a). No falsifier is waited for.
- `awaiting-amendment` (A CONFIRMED with `add_dependency`): the amendment (section 1b);
  B runs in amend mode. `awaiting-b` never comes with an `add_dependency` in the table's
  output: if it does, stop, launch no B (#182; the workflow returns `table-anomaly`).
- Otherwise conclude on A alone (`single-negative`, `degraded`, `disproved`,
  `incomplete`) and say in the record that B was **skipped by design**, not lost.

**A lost run** (the workflow decides it in code). A run that returned nothing: launch
nothing further, record which run was lost, with the cause the notes give, in the ticket
thread, stop (`budget.md` rule 4). The one exception is the workflow's own: a run on Fable
that hit Fable's usage limit was relaunched once on `opus`, and the notes say so. A run that
reported but did not land is relaunched once from the same brief; the record says the kept
run is the relaunch. A second failure: conclude on what you have — the protocol needs two.

**A fallback.** Pass no `model` override while the agent's own model is available. If
it is genuinely unavailable, relaunch with the agent's frontmatter `fallback`, and name
the substitution in the ticket thread and the record. A run on any of the grading
primaries (`grading.primaryModels`, roster-rules.md) counts in full; a run on any other
model the table reads as PLAUSIBLE, so nothing is proposed on it.

## 1-items. A structured record: the decision per item (#127)

A record with `items` (`registry.py statement <id> --items` lists them with their
hashes) is reviewed per item: the brief lists its hypotheses H1, H2, ... and its items,
and each run's verdict block carries `items: C1 CONFIRMED; C2 CONFIRMED modulo X; C3
GAP` and `hypotheses_used:` (the reviewer's brief says how). The script decides each
item from the two runs' entries by the same table (`items.<key>` in its JSON) and
derives the whole outcome: every item `confirmed` -> `confirmed`; every item
`confirmed` or `confirmed-modulo` -> `confirmed-modulo`, modulo the union; an item still
awaiting B -> `awaiting-b` (`launch_b`: A CONFIRMED on at least one item launches B,
which reviews every item); otherwise `per-item`: no whole status, and
`proposed_items` gives the status of each item that has one. So a GAP on one item holds
only that item: its repair is filed from `file_items` (each names its `item`), and the
other items are proposed as decided. A suggested dependency is not decided per item (#182):
once A, CONFIRMED as a whole, names an `add_dependency`, the amend table (section 1b)
decides on the whole statement, each run read no stronger than its weakest item and modulo
its items' inputs; so A alone is `awaiting-amendment`, never `awaiting-b`. An A whose
whole verdict says CONFIRMED over a weaker item is tabled on that weaker word alone, its
suggestion ignored (an anomaly), and launches no B. A run without `items:` on a structured record:
the table decides on the whole statement and says so (`items_note`). There, in a reword run
and in a reword's base, a run is read no stronger than its weakest item and modulo its items'
inputs too: CONFIRMED over a GAP item reads as GAP, with an anomaly (`it says CONFIRMED but
item C2 is GAP`), and the pair gives no status. An item weaker than CONFIRMED that only one
run names is not dropped either. An `items:` line that is not in its shape
(`KEY VERDICT [modulo ids]` entries separated by `;`, #195: the landing hook asks the reviewer
once) gives no item a status: the run is read on the whole statement, no stronger than any
verdict word in the line, and one still CONFIRMED is `incomplete` (relaunch it). The other way round (#190), a run whose whole verdict is
weaker than every item it gives (all items CONFIRMED, the whole GAP) names a doubt no item
carries: the whole verdict decides, with an anomaly and `items_note`, no item gets a status,
and B is not launched after such an A. An input of a run's `modulo` line that none of its
items lists is read on every item it CONFIRMED, with an anomaly. Such an anomaly means the
run's block contradicts itself: say so in `decision.md`; nobody edits the landed run.

Each item's grounds (`items.<key>.grounds`) carry `item` and `item_hash` (the item's
hash now; absent, with an anomaly, when the item, or the text the items share, moved since the
runs: re-verify. A reworded sibling alone does not take it away when the pass has its
`items.json`, #200).
Propose per item: one `claims_propose_status {id, item: <key>, status, grounds:
<that item's grounds>}` per entry of `proposed_items`; the keeper sets each item and the
record's status follows from them. With a `confirmed` / `confirmed-modulo` whole
outcome the whole grounds still serve (`claims_propose_status` without `item` sets every
item at once). An unused hypothesis (`hypotheses_used` missing one) is a finding for the
record's `decision.md` and a `prove` ticket (class `hypothesis`) to the Researcher.

## 1-steps. A stepped proof: one word per level-1 step (#127)

An attempt in the step form (`form: steps`; its `## Proof` a tree `<1>1`, `<1>2`, ...)
gets a `steps.json` in the pass folder at the pass's start: `py $E/reviews.py steps-json
<id> <pass>` (the workflow's prepare stage runs it after `new-pass`) writes the
attempt's `registry.py steps --json` there (the steps with their hashes, the item
closures, the grammar's findings), keeps one already there, and writes nothing for a
prose proof or a tex statement. It prints the step skeleton, which goes into both blind
briefs, identical, after the obligation-ledger line; a later repair diffs its step hashes
against it. Each run's verdict block then carries `steps: <1>1 CONFIRMED; <1>4 GAP; ...`,
one word per level-1 step (a sub-step by its full name only with a finding), and
`blocking` names a step.

`decision_table.py` reads the `steps.json` beside A.md (`--steps` names another, `-`
none). The decisions stay per item (or on the whole statement, section 1-items); it adds
the consistency checks of the human's decision D5 (B), each an `anomaly` line:

- `steps-incomplete`: a level-1 step the run gave no word; the run is read by its items
  as today.
- An item (or the whole verdict) CONFIRMED while a step of its closure (the step proving
  it, the steps its `BY` lines reach) is weaker: the item is read at the weaker word, so
  a GAP step holds exactly the items whose closure contains it and is routed as their
  GAP. A CONFIRMED item lacking the modulo of its steps is read modulo it too.
- A step outside every item's closure (a QED, a step no item's proof reaches; #202): an
  input it is CONFIRMED modulo, that no item and not the run's `modulo` names, is read on
  every CONFIRMED item (the record's status is derived from the items'); a weaker word
  holds no item and is said in `steps_note`: put it in `decision.md`.
- A sub-step word stronger than its parent's, a step name that is not in the tree, a
  `blocking` that names no step or a step the run does not call GAP.
- The closure check (decision D8 (b)): each item's closure proposes its modulo (its
  inputs not established at the pass's start) and the hypotheses it cites; a run whose
  item modulo or `hypotheses_used` differs gets an anomaly `closure (D8): ...`. The
  run's word decides: nothing is re-read.

When A and B disagree, `steps.differ` names each step where their words differ, the
summary says it, and every item to file carries `steps` and the same text, so the
follow-up targets a step instead of "the proof". Put the step words of both runs and
the anomalies in `decision.md`. A run without `steps:` on a stepped proof is read as
today, with `steps_note`; a pass without `steps.json` (a prose proof, a pass opened
before phase 3c) is decided exactly as before; a reword or amend pass is not checked.

## 1a. The falsifier, on a GAP verdict

The human's design (2026-11-20, as revised the same day): a falsifier (an experiment or
test that tries to break the claim) is **triggered by a failure**: a GAP verdict of run A
(`single-negative`), or of run B after a CONFIRMED A (a disagreement). It is never a
gate between A and B: a CONFIRMED A with `launch_b` launches B at once, and nothing waits
for a falsifier. (A prover's failed attempt triggers one too, on the Researcher's side:
`researcher/workflows/prove.js`.) A DISPROVED run is routed with its counterexample as
always (section 4.3); a reword pass files no falsifier.

- **What is on record** (section 0's sources, checked in code as prove.js checks them:
  evidence given, an input that is a declared input, a waiver quoting the human's thread
  line `human:`, never `human (via main session):`). A falsifier counts only when it found `nothing` or a `counterexample` (an empty or
  other answer does not count), a falsifier request only once it is `delivered` or
  `closed`, and only on the statement hash the pass reviews: one recorded on another hash
  never counts, one whose hash is unknown counts only as the human's waiver (with a note).
  Most falsifiers recorded before 2026-11-20 name no hash, so they do not count.
- **Pending**: a falsifier request on this claim filed and not back (open, accepted, in
  progress or blocked), on this statement hash or one its record does not say.
- **The request** (stage *falsifier*), on a GAP verdict when none counts on record and none
  is pending: `tickets_create` kind `research` to the Researcher that
  `py $E/reviews.py researcher-for <id> --party <instance>...` names (the prepare stage
  runs it, a `--party` for the `from` and `to` of the ticket and of each ticket up its parent
  chain). The rule, in code (`decision_table.researcher_for`): the Researcher owning the
  claim's namespace; else (a `paper:` or `lab:` claim) the one Researcher owning a namespace
  of the claim's `bears_on`; else the one Researcher in the ticket's parent chain; none, or
  several at one step, is the human's call: file nothing, and the record's process notes
  say so. `final_to: scientist` (the Expert is no neighbour of the Scientist; the
  Researcher's `experiment-spec` relays it; review-chair is an expert->researcher liaison),
  `parent` and `refs` the verify ticket (when there is one) and the claim; title
  `Falsifier for <id>`. It asks for an experiment or test that tries to break the claim
  **where the proof has a gap**, naming the blocking step the run gave (the table reports
  it), names the statement as `statement hash <h>`, and asks for what it found.
- **It blocks nothing.** It is filed **alongside** the follow-up repair the decision table
  routes (section 4.3): the pass concludes as it does without it, the record and the ticket
  result name the request, and the verify ticket is delivered. A refused `tickets_create`
  is noted in the record; nothing is blocked on it.
- **When it comes back**, its result is a falsifier on record (source `ticket`) for the
  next pass on that statement; a counterexample is routed as below.
- **A counterexample on record** (a falsifier that broke the claim, e.g. one filed on an
  earlier GAP). After a CONFIRMED A, B is not launched and no status changes: never
  `claims_propose_status`. Write the record (A's table, the falsifier and its evidence,
  the process notes), the evidence row for A, and route the counterexample as every
  counterexample is routed (section 4.3; `decision_table.follow_up`, kind
  `counterexample`): one `decision` ticket to the human, at once, with the counterexample
  and where it is recorded. What becomes of the claim (a weaker statement, a repair through
  the Researcher) is the human's call. The packet puts the counterexample in
  `## Decisions needed`; the ticket is delivered. The outcome is
  `falsifier-counterexample`.

## 1b. A suggested dependency: the amend pass

The human's design (2026-11-20). A reviewer whose only objection is an input the proof
relies on but does not list says CONFIRMED with `add_dependency: <ids or
bib:key#pinpoint>` (a missing argument is still GAP). On run A alone the table then gives
`awaiting-amendment` (no `launch_b`), with an `add-dependency` item routed as a `prove`
ticket in mode `repair` (for a paper statement, an `apply` ticket to its Author, #179). A counterexample already on record (section 1a) spends no
amendment; no falsifier is waited for. Each suggested dependency must be an existing result (a registry id
`ns:id` the registry knows or one item of it, `ns:id#C1`, or `bib:key[#pinpoint]`, the pinpoint with its items where
it names some: `#Prop1.40(a)-(c)`, however it is spaced, #168); anything else (a lemma still to be
proved, a statement in words) makes the run GAP for this route, with an anomaly, and no
amendment is asked for.

- **The amendment** (stage *amendment*): launch no B. File one repair: `tickets_create`
  kind `prove` to the Researcher that owns the claim's namespace (a `lab:` claim: the
  Researcher of the claim's domain, as in section 4.3, with `final_to: scientist`; a
  statement whose proof is a paper's tex: the next item), `parent` and `refs` the verify ticket and the claim, asking (mode
  repair) to add **exactly** those dependencies to the proof and to the claim's
  `depends_on` (a `bib:` key to its `cites`, cited at its pinpoint; an item by its record, since
  `depends_on` names records only, #180), and nothing else, as a
  new attempt. It names the dependencies only, never A's verdict or report. Its ask ends
  with the marker `amendment for verify <T> pass <pass>` and says `run A reviewed
  <attempt>`: the Researcher's prove workflow then files **no verify ticket** (this pass's
  amend B is the second verdict) and delivers with the new attempt's path (an incomplete
  attempt is blocked on the human, not delivered, and files a falsifier as any failed
  attempt does). Block the verify ticket `waiting_on` it; a refusal
  blocks it on the human. The pass stays open; the workflow returns `awaiting-amendment`.
  The block note also says `run A reviewed <attempt>`. A repair already filed and still
  out: file nothing, block on it again; one that ended without the amendment: block on
  the human.
- **A paper statement's attempt** (#176). A `paper:` label has no attempt file: its proof
  is the tex. At a blind pass's start, `py $E/reviews.py snapshot <id> <pass>` records the
  statement and the proof that follows it, with the proof's hash, as `<pass>/attempt.json`
  (kept on a resumed pass); its `reviewed` pointer is the attempt the repair ask and the
  block note name, and on the rerun its `changed` says whether the tex proof was amended.
  The snapshot is rewritten on a rerun until a run lands, then kept; only an open pass
  takes one. A `paper:` claim whose prepare stage returns no snapshot stops before run A
  (an anomaly). Its repair, the amendment and the declaration repair of a settled pass alike,
  is kind `apply` to the Author instance that owns the namespace (#179), with the same marker
  and the same `run A reviewed` line: only that Author edits the tex, its inbox rejects a
  `prove` ticket, and citing an existing input argues nothing new. It asks for the tex proof
  amended and the record's `depends_on`, and for a word instead of a citation where the
  argument does not use an input (the dependency is then missing, and the human decides). A
  gap found in a paper's proof is still the Researcher's (section 4.3). A repair delivered
  before the tex proof is amended leaves the human to wait
  for the Author to land it and rerun (the pass resumes), or another repair, or a fresh pass.
  A statement with no proof environment (a definition whose check lives in its text, #164)
  has no proof to amend: citing the inputs in it rewords the statement, and declaring them in
  `depends_on` alone is no amendment (below). No repair is filed; the ticket is blocked on
  the human, who is offered a fresh pass once the dependencies are in.
  A pass where a run landed before any snapshot (opened before #176) has nothing on
  record: the human is offered only what can succeed, never a repair that no rerun could
  recognise: if the proof is unchanged since run A, the human's word recorded with
  `reviews.py snapshot <id> <pass> --attest <their words>` and a rerun; else (and once a
  repair has touched the proof) a fresh pass, after `reviews.py abandon`, on the proof with
  the dependencies added.
- **The rerun.** The pass resumes (A tabled, not relaunched). The amendment counts only
  when all three hold: a repair **this pass filed** has ended `delivered` or `closed`; the
  claim's current attempt is **not the one run A reviewed** (as the pass recorded it; for a
  paper statement, the snapshot's proof hash changed); and
  every suggested dependency is among the claim's declared inputs as the registry reads
  them now, **namespace and pinpoint included**, compared in canonical spelling
  (`decision_table.py canon --subject <id> <input>...`). Inputs that were declared all
  along are not an amendment. Otherwise B does not launch. Then (stage *amend-brief*) write run B's bundle,
  outside `reviews/`:

      py $E/reviews.py amend-brief <id> <pass> --attempt <the amended attempt> --ticket <T> --out-dir <scratch>

  It writes `<scratch>/<subject slug>-<pass>/amend-bundle.md` and prints the path (#146);
  the workflow launches B only on a bundle at that path.

  It refuses unless A is CONFIRMED with a suggestion, B has not landed and the statement
  has not moved (an amendment never rewords the statement). B reads the bundle: the
  suggestion and the amended proof, never A's report.
- **The table.** B's record says `mode: amend`, `base_pass` (this pass), `base_hash` (A's
  statement hash) and `amended_with` (exactly A's suggestion). Decide the pair with
  `decision_table.py "<pass dir>/A.md" "<pass dir>/B.md" --established ... --json`:
  B CONFIRMED gives `confirmed-modulo` on the union of both modulo lists and the added
  dependencies (`confirmed`, propose proved, when every one is established), grounds
  naming both runs (`mode: amend`); B GAP is a `disagreement` (no status; B's blocking
  step is filed); a B on another pass, hash, statement or set of dependencies, a blind B
  on the unamended proof after an A that suggested one, or an amend B
  whose A suggested nothing, is `invalid-amend` (no status), with or without `items:`
  (section 1-items). A blind B (no amend mode,
  A suggested nothing) that is CONFIRMED with its own `add_dependency` is
  `new-pass-after-amendment`: no status, and no item's status either when A was GAP on some
  items and CONFIRMED on others (A's repair is filed too); file the `add-dependency` item to the producer as
  a repair (no marker: it files its own verify ticket; an `apply` ticket to an Author files
  none, so file the new pass's one `verify` ticket to this Expert instance yourself, after the
  repairs, and block it `waiting_on` **every** repair of the pass, A's `prove` for a gap as
  well as the `apply`, #179), and say that run B, not A,
  suggested it and that a new pass is needed after the repair. The added dependencies enter
  `depends_on`, so an unestablished one is a pending input (section 2).
- **A blind B landed after A's suggestion** (a pass opened before #182, resumed). Nothing
  was amended, and B is no second verdict: no status, and never call B an amend run. A
  repair of this pass for A's suggestion that is still out is named, not filed again. Else
  it depends on what the table gives:
  - `invalid-amend` (B CONFIRMED or GAP): file the table's `add-dependency` item (A's
    suggestion) to the producer as a repair without the marker (to an Author, with the new
    pass's `verify` ticket blocked on every repair of the pass, as above: the `prove` for B's
    gap, the `apply`, and a repair of A's suggestion already out); a refused `tickets_create`
    puts the suggestion in the packet's `## Decisions needed` for the human. A new pass is
    needed after the repair.
  - `disproved` (B DISPROVED): the counterexample goes to the human at once (section 4.3).
    The table files no `add-dependency` item: name A's suggestion in `## Decisions needed`;
    what becomes of the claim is the human's call. File no new `verify` ticket, whatever
    repair is still out: no repair answers a counterexample.
  - `degraded` (a PLAUSIBLE run, or CONFIRMED off a primary): no `add-dependency` item
    either: name A's suggestion in `## Decisions needed`. Do not relaunch B blind; a new
    pass follows the repair.

## 2. The table, input by input

After B (or instead of it):

    py $E/decision_table.py "<pass dir>/A.md" "<pass dir>/B.md" --established <ids> --json

`--established` lists the `modulo` inputs that are already established: a registry
claim whose status is `proved` (`claims_show`), or `bib:<key>#<pinpoint>` with a
card whose verdict is `match` and whose hypotheses cover the use. So first list the
inputs both runs name and mark each one: `proved`, `verified citation`, `sketch` /
`conjectured` / `open` (its status), `uncited folklore`, `cached but no card`,
`uncitable`. The script then decides whether the recolour is earned; you do not.
The script also reads the registry itself at conclude time (#133): every input the runs,
a reword's base chain or an amend suggestion name that is established **now** (a
`proved` record on its current statement, a `match` card with no unresolved `[CHECK]`
(#191; however the source was read), a notation-only definition:
the discharge's rule) counts as if you had listed it, and is reported in
`established_inputs`. `--established` adds what the registry cannot show; never pass
`--no-registry` in a conclude. A citation you add so (its card is filed under a longer
pinpoint, `bib:LMW16#§2.1` for "NEW pinpoint, §2.1 ...") goes into the grounds'
`established`; the claim-keeper counts it only when a card of that key names the pinpoint
first in its pinpoint field with verdict `match` (a card of its proof, or of a remark after
it, is not one). For any other, file the `cite` ticket.

**The definition rule** (the human's ruling of 2026-11-20 on #103, replacing T-0148): a
definition in a CONFIRMED run's modulo list **is an input**, giving `proved-modulo`,
unless its registry record is tagged `notation-only`; a reviewer's own mark is not
trusted. The script drops only the tagged ones (in `dropped_definitions`) and keeps every
other definition either run lists as an input of both (in `kept_definitions`), so a
definition never reaches the dependency-settler (unless it carries an open `[CHECK]`,
case 9): copy both lists into the record, and do not list a dropped definition among the
inputs. A pending kept definition is a `definition-input` item (section 3), never a
`verify`.

**Differing inputs** (#121; the human's design of 2026-11-20). When both runs are
CONFIRMED, neither names a blocking step, and their modulo lists (in canonical spelling,
#103) differ, the script first reduces them mechanically (stage 1 below) and, if they
still differ, gives `settle-dependencies`: no status yet. `modulo` is what both runs
agree on; `differing_inputs` each input still differing with its admissibility facts
(`input`, `run`, `shape`, `result`, `pointer`, `open_check`, `exists`, `cycle`);
`modulo_lists` both lists as written; `dropped_inputs` the mechanical drops;
`grounds_template` both verdict rows. Then one `expert:dependency-settler` run (read-only,
blind to everything but the pass's `A.md`, `B.md` and `S-table.json`, the proof, the
registry and the library; it grades neither verdict) classifies each differing input by
the **first case that applies, in this fixed order**:

| stage | cases |
|---|---|
| 0, the statement | 12 different readings of the statement: stop (reword, then a new pass) |
| 1, mechanical (`decision_table.py`, never the settler) | 13 a shared input that is proved-modulo carries its modulo; 4 granularity (reached through another listed input's `depends_on` / `cites`); the definition rule |
| 2, admissibility | 11 circular (the table's cycle): stop, a gap; 9 hypotheses not verified or an open `[CHECK]`: stop; 10 missing source: a `cite` ticket, the input stays a pending modulo input |
| 3, is it used | 14 formal input: dropped; 6 spurious: dropped; 5 different internal routes: keep the route the proof writes |
| 4, what kind | 7 hidden non-routine step: declared (no existing result: stop, a gap); 1 folklore (one run named nothing for a step it took as folklore, the other named the dependency): keep the named one, declared |
| 5, among valid sources | 2 multi-source, same statement: "routine", every source named in the proof, one modulo input; 3 different settings: the best fit, a remark names the rest; 8 stronger than needed: the weakest sufficient result, declared |

The settler's record is the fenced `json` block of its report (format:
`expert/scripts/settle_deps.py`'s docstring). The workflow does the rest in code:

1. stage *settle-table*: `decision_table.py A.md B.md --json` written verbatim to
   `<pass dir>/S-table.json`;
2. the settler run; stage *settle*: its report to `<pass dir>/S.md`, its record to
   `<pass dir>/S.json`, then

       py $E/settle_deps.py check "<pass dir>/S.json" --table "<pass dir>/S-table.json"
       py $E/settle_deps.py apply "<pass dir>/S.json" --table "<pass dir>/S-table.json"

   An invalid record (or none) relaunches the settler once with the problems; invalid
   twice is a `disagreement` with an anomaly.
3. `confirmed-settled`: stage *settle-file* files one declaration repair for the
   `declarations` (section 1b's repair: kind `prove` to the Researcher `reviews.py
   researcher-for` names, or `apply` to the Author for a paper's tex proof, #179; marked
   `amendment for verify T-NNNN pass P`, so it files no verify ticket), carrying the `routine` notes (and, outside a paper, the `remark`
   ones); a `cite` ticket per `cite` entry; for a `paper:` claim with a remark (case 3), a
   `write` ticket to the Author. **Nothing waits on them**: the verify ticket is not
   blocked and nothing is parked on the human. One that `tickets_create` refuses is handled
   as section 4.3, "A refusal", says, and reported with the others. The concluder proposes apply's
   `proposed_status` (`proved-modulo` its `modulo`, or `proved`) with apply's `grounds`
   to the keeper (section 4.2), as for `confirmed-modulo`, files the `verify-input` items
   of the unestablished modulo inputs (a kept definition, in the table's
   `kept_definitions`, gets the `definition-input` decision of section 3 instead, once),
   and returns `confirmed-settled`. With no
   Researcher to ask, no repair is filed and the record and the packet name the
   declarations as an open item.
4. A stop (`disagreement`): no status; the decision ticket to the human (section 4.3)
   with the union and intersection as options, the settler's classification (`S.md`,
   `S.json`, the stops and their evidence) attached for the human.

Copy `modulo_lists`, `differing_inputs`, `dropped_inputs` and what apply returned into
the record. By hand (no workflow), launch nothing yourself: rerun the ticket through the
workflow.

**Check by hand only what one grep or one definition settles**, and say in the record
which lines you checked. Where the runs differ, do not average them: say which is
sharper and why. A disagreement is reported as a finding.

## 3. The record: `<pass dir>/decision.md`

LF, Markdown, written by you:

- a heading naming the statement and **which proof** was reviewed (the file and label,
  or the proof attempt); if an older pass exists (`py $E/reviews.py list <id>`), a
  line saying which pass this one supersedes;
- the outcome, verbatim from the script (`outcome`, `summary`, `proposed_status`,
  `recolour`, `modulo`, `pending_inputs`, `dropped_definitions`, `kept_definitions`, `anomalies`; for a
  `settle-dependencies` pass, also `modulo_lists`, `differing_inputs`, `dropped_inputs`,
  the settler's classification (`S.md`) and settle_deps.py's outcome with the tickets
  filed for it);
- both verdicts side by side: verdict, model, run id, blocking step;
- the findings **both** runs reached independently, numbered, then what they
  disagreed about and which was right;
- the input-by-input status from step 2;
- a **process note**: whether a run stalled or was relaunched, whether B was skipped
  after a negative A, whether either ran on a fallback, whether the pair was blind.

## 4. The registry and the board (MCP tools only)

1. **Evidence**, one row per landed run, append-only:
   `claims_attach_evidence {id, row: {type: "verdict", ref: "file:<expert
   instance>/reviews/<ns>/<id-slug>/<pass>/<run>.md", verdict, run_id,
   statement_hash, note: <blocking or "">}}`.
2. **Status**, only when the script gives `proposed_status`:
   `claims_propose_status {id, status: <proposed_status>, reason: <summary>,
   grounds: <the script's grounds object>, refs: [<ticket>, <packet>]}`. This files a
   decision ticket to the claim-keeper; it sets nothing. Never call
   `claims_set_status`.
3. **Follow-ups**, from the script's `file_items`: every item carries its `route`
   (`kind`, `to_role`, `final_to`, `gap_class`), computed by the role cut
   (`academy/references/roster-rules.md`, rule 3). File one ticket (`tickets_create`)
   per item, as routed; never re-route one by your own reading:
   - a `hypothesis`, `statement` or `proof` finding, on any claim (a `paper:` claim
     included): kind `prove`, to the Researcher of the claim's domain, with the
     falsifier the run gave. **Never an Author `apply` or `write` ticket**: the
     Researcher proves, the Author only lands what comes back;
   - an `add-dependency` item (section 1b): as routed, `prove` in mode repair, or `apply` to
     the Author when the proof is a paper's tex (#179: an input that exists, no argument);
   - a `wording` finding alone: kind `question`, to the statement's owner (the
     Author for a `paper:` claim). A pinned statement (`author/scripts/pinned.py`)
     is not edited for wording: the ticket says it waits for the human's batch;
   - a `lab:` claim: to the Researcher with `final_to: scientist`, since the
     Scientist is not a neighbour of the Expert;
   - an input that is itself a proof to review: kind `verify`, back to the Expert; an input
     that is a library card (`bib:`) has no proof to review: kind `cite` (#172). Both carry
     the route's `title`, which names the input alone (the inbox reads the claim to verify
     from the title), and its `ask`, which names the citing claim; put the input first in
     `refs`;
   - a kept definition (`definition-input`, the definition rule, #103): a `decision`
     ticket to the human with the route's `title` and `ask` (tag it notation-only, or
     keep it as an input), **at most once per definition id** (`route.once`): first
     `tickets_list {text: <route.title>, include_terminal: true}`, and when a ticket with
     exactly that title exists, open or closed, file nothing and name it in the record
     and the packet. Never a `verify` ticket on a definition. A `definition-check` item
     (a definition with an open `[CHECK]` both runs list) is filed the same way, once
     per its `route.title`: the human resolves the check;
   - a counterexample, from a DISPROVED run or from the falsifier of section 1a, or runs
     that still disagree on the inputs (a `disagreement`, never a `confirmed-settled`): a
     `decision` ticket to the human (the one rule for a counterexample; never a `prove`
     ticket). For runs that disagree on the inputs (a **ruling**), set `parent` to the
     verify ticket and name the pass record in `refs`
     (`file:<expert instance>/reviews/<ns>/<id-slug>/<pass>/decision.md`): the human's
     answer is recorded by `decisions.py record`, which reads the pass from there, offers
     (a) union, (b) intersection, (c) re-run, (d) decline (or the ruling's own lettered
     options when its ask names them, #125: name each option's action plainly, e.g.
     "re-run", "wait until X is proved"), and files the keeper's
     `decision` ticket (or the re-run's `verify` ticket) itself (#121 item 4). Do not
     file the keeper ticket for a ruling yourself: its grounds name the ruling (`ruling`),
     and without a ruling on the board the claim-keeper sets nothing on such a pass, the
     union included;
   - a missing card: kind `cite`.

   **A claim's repair names the claim first in `refs`** (every `prove` ticket: a blind GAP's,
   blind B's, a `new-pass-after-amendment`'s, an amendment's), the ticket and the pass record
   after it, and its title opens with it ("Repair <id>: ..."). Its ask's first line is your own
   sentence on what is to be repaired; a run's words go below it (`ask_detail`).
   **A refusal** (`tickets_create` reads the ticket as asking for a new claim, or cannot tell its
   subject, #189): the refusal says what it read. Put the claim first in `refs`, reword that, and
   file once more (#201). One still refused is reported: `refusals` of the stage's result, the
   record's process note, and the packet's Decisions needed.

   Each ticket says where the defect lives, what exactly is missing, the repair both
   runs propose, and whether a citation must come first.
4. **The packet**: `packets_create` kind `verification`, subject `[<id>]`,
   `status_before` from `claims_show`, `status_proposed` from the script, ticket set
   (required: `title`, `kind`, and `body` or `sections`; each decision is
   `### Dk. question`, 2-4 `- (a) option` lines and a `- Recommendation:` line;
   docs/packet-template.md section 3).
   `## Established vs assumed` names every input with its status; `## Evidence` the
   two records, run ids and the statement hash; `## Decisions needed` asks the human only
   what the table leaves to them (a DISPROVED counterexample; a disagreement's next
   step; a modulo input nobody owns) — otherwise `None.` (a `confirmed-settled` asks
   nothing: the settled record is the ruling).
5. **The ticket**: `result` one line (e.g. `CONFIRMED x2; proved proposed; recolour
   earned`), `packets` set, then `in-progress -> delivered`.

## 5. The blast radius — the step most easily missed

A reviewer is briefed on one statement; its findings are not confined to one. Before
closing, for every input found defective:

- `claims_deps {id: <input>, reverse: true, transitive: true}`: what else rests on it.
- In an Author home, grep the label across the section files and count the other
  statements using it; check the home's generated statement registry for established
  statements resting on it.
- Say plainly, in the record, the packet and the report, when a repair is **not** a
  one-lemma repair. That sentence stops someone fixing one file and believing the
  matter closed.

## 6. Report

Both verdicts in the reviewers' own words; the outcome and the input-by-input status;
the blast radius first when there is one; every path, evidence row, ticket and packet
written. State plainly when the statement stays unsettled.

## 7. A reword pass (one informed run, T-0347)

The human's rule (2026-10-12, T-0347, verbatim): "A statement that was re-worded should get a
verifier with some access to the rewording recommending'a chain of thought, as the proof
does not require a new proof from scratch". The design chosen: one informed run.

**When.** The statement's text changed (its hash differs) after a pass whose
`decision.md` records `confirmed` or `confirmed-modulo` on the old hash, and the proof is
unchanged or changed only in wording. Typically: a wording finding, a notation pass, a
restatement that drops a redundant hypothesis. **Not** when the proof changed in
substance, when the base pass was anything but confirmed, or when the rewording
answers a hypothesis / statement / proof finding: those take a full blind pass
(sections 0-6). **The one exception is the repair of a reword GAP** (`reword-gap`,
step 6; #147, the human's ruling of 2026-11-28, "Reword question- I choose (a)": "after a reword GAP, the
next review is always a reword against the last confirmed statement, even if the proof
was rewritten"): after it, the next pass is a reword against the claim's last confirmed
pass, whether the repair changed the statement, the proof or both. It is the one
exception to "a changed proof takes the blind pass".

**The base is the last confirmed pass** (#127, the human's ruling of 2026-11-27, verbatim:
"Rewording in general should have the previous confirmed statement as reference"): a
blind CONFIRMED x2 pass, or a reword pass whose run R the table confirms. A reword on a
reword compares the wording that last pass confirmed (its R's `statement_hash`) with the
statement now, so the diff is the last step only; the chain of reword passes must end in
a blind CONFIRMED x2 pass (`reviews.py` and the table follow it back; a broken link, a
GAP or `exceeds` link, or a hash that does not match refuses).

**Steps** (`$E` as above; scratch files in the session scratchpad, never under
`reviews/`):

1. Take the ticket as in section 0. The cost is one reviewer run plus you.
2. Recover the statement **as the base pass reviewed it** (its `decision.md` names
   which file and label; `git show <commit>:<file>` from the commit before the
   rewording; for a reword base, the wording its R confirmed, not the first one) into `old.txt`, in the form the base pass hashed (the engine's text: a
   notebook record's `## Statement` section with its heading line, a paper label's
   whole environment; a base pass pinned before T-0464 may have hashed the body alone,
   see "Passes pinned on a hand-copied extract" in section 0). `py $E/reviews.py hash --file old.txt` must equal the base runs'
   `statement_hash` (a reword base's: its R's). The current statement needs no file: `reword-brief` takes it from
   the registry, and its hash is `py $E/reviews.py hash --claim <id>`.
3. Open the pass: `py $E/reviews.py new-pass <id> --reword-of <base pass> --ticket
   T-NNNN`. It refuses unless the base pass is CONFIRMED x2 (by its own table) and not
   abandoned, or a reword pass the table confirms on its chain back to one; the name
   ends in `-reword`. Its `.open` note records `reword_of`, `base_hash` (the hash the
   base confirmed), the chain's blind `root_pass` / `root_hash` and `chain`; for a
   reword base the bundle gives `root_pass` and `root_hash` too, which R copies.
4. Write the bundle: `py $E/reviews.py reword-brief <id> <pass> --old-file old.txt
   --findings <file or "T-NNNN: one line"> ... --out-dir
   <scratch>`: it writes the bundle to this claim's and pass's own file,
   `<scratch>/<subject slug>-<pass>/reword-bundle.md`, and prints that path (#146: the
   session's scratch folder is shared by every pass it runs, so a fixed
   `<scratch>/bundle.md` was overwritten by a parallel pass). It refuses when `old.txt` is not the reviewed statement or the
   statement did not change. A `--new-file`/`--new-text` is still accepted (when the
   registry cannot read the record), but refused when it does not hash like the
   registry's statement. When the ticket says the proof changed since the base pass (a
   repair after a reword GAP, #147), add `--proof-file <the proof now>` and, when it
   exists, `--base-proof-file <the proof the base pass reviewed>`: the bundle inlines
   both and tells R the proof changed, and R reviews every changed step in full.
5. Launch `rigor-reviewer` once, with the brief:

   > Reword review of `<id>` (reword mode, run R): read the bundle `<the path reword-brief printed>`
   > first; the proof is at `<file:label or object + proofs/attempt>`. The question: does
   > the proof as reviewed still prove the new wording?

   The `land_verdict` hook lands it as `<pass dir>/R.md`.

   **A renamed label** (T-0476, the human's decision of 2026-10-17: a rename is a
   rewording). The new record (`paper:<new label>`) `supersedes` the old id, and the
   CONFIRMED x2 base pass stays in the old id's folder. In step 3 add
   `--base-subject <old id>`: `py $E/reviews.py new-pass <new id> --reword-of <base
   pass> --base-subject <old id> --ticket T-NNNN`. It refuses unless the new record
   supersedes `<old id>`, directly or through the records it supersedes (a chain of
   renames, #127); the pass opens under the new id and notes
   `base_subject`. `reword-brief <new id> <pass> ...` then reads the base from the old
   id's folder and puts `base_subject: <old id>` into the lines R copies; the table
   (step 6) reads the base there, and its grounds carry `base_subject`, which
   `set-status` accepts only for a record that supersedes that id.
6. The table: `py $E/decision_table.py "<pass dir>/R.md" --established <ids> --json`.
   It finds the base pass beside the reword pass (`--base-dir` overrides) and recomputes
   the base's table; for a reword base, that link's table on its own base, back to the
   blind root. Outcomes:
   - `confirmed` / `confirmed-modulo`: propose `proved` / `proved-modulo` with the
     script's grounds (`mode: reword`, the reword row first, then the base rows: on a
     chain, every link's row newest first, then the root's two, with `root_pass`,
     `root_hash` and `chain`); the recolour is earned as in the normal table. The base
     pass's modulo is carried over (a reword base's includes its own base's), plus any
     input R adds, **less every input established now** (#133, `established_dropped`):
     a carried input the registry shows proved on its current statement is dropped, and
     with none left the proposal is `proved` with no modulo. Never re-add a dropped
     input by hand, and never propose `proved-modulo` on a claim that is already
     `proved` when the script proposes `proved`. The keeper refuses a `modulo` input that has
     since been refuted (#203): say so in `decision.md` and propose nothing.
   - `reword-gap` (R is GAP, whatever its `reword_scope`, `exceeds` included; #147, the
     human's ruling of 2026-11-28, verbatim: "As for gaps in reword reviews - this counts
     as a reword as well, compared to the last verified statement. The following should
     apply in general."): no status, no recolour. Write the record, then file the
     script's one `repair` item (R's blocking step) **exactly as the script routes it**
     (`file_items[0].route`, as a blind GAP's repair, section 4.3: to the producer,
     `producer_role_for`), naming this pass. The ask says the next pass is a **reword
     against the claim's last confirmed pass**, filed once the repair lands as
     `Verify <id> (reword of <base pass>)`, whether the repair changes the statement, the
     proof or both (#147, the human's ruling of 2026-11-28; the producer's prove run files it, reading
     this pass's recorded `reword-gap`). Take that base from `registry.py stale` (its
     `base_pass` for the claim; for a claim it does not list, the newest pass whose
     decision.md records `confirmed` / `confirmed-modulo`: `reviews.py list <id>` prints
     each pass's recorded outcome), **not** from the table's `next:` line or R's
     `base_pass`: R may name an older base than the last confirmed pass, and the table
     sees no later pass. The GAP'd pass confirms nothing, so it is never that base. An
     anomaly saying R's base cannot be confirmed goes into the record and the packet.
     Never open a fresh blind pass for a reword GAP, and file no falsifier (section 1a: a
     reword pass files none).
   - `full-pass-needed` (R is CONFIRMED with `reword_scope: exceeds`, no GAP; the ruling
     of #147 names gaps only; a defensive route, since rigor-reviewer.md makes `exceeds`
     a GAP): no status. Write the record, then open a **fresh blind
     pass** on the new statement (section 0, a new `new-pass` without `--reword-of`); its
     brief says nothing of R.
   - `disproved`: the counterexample to the human at once, as in section 4.
   - `degraded`: re-run R on a primary. `incomplete`: relaunch R once.
   - `invalid-base`: no status; the anomalies say why (base missing or not confirmed, a
     broken link of the chain, `base_hash` not the base runs' hash (a reword base's: its
     R's), an unchanged statement, a shared run id, base
     runs about another id than the reword run's subject or its `base_subject`).
7. The record `<pass dir>/decision.md` (section 3), naming the base pass, both hashes,
   the word diff and `reword_scope`. Evidence: one row for R.md (section 4.1); the base
   rows are already on the claim. Packet and ticket as in section 4.
