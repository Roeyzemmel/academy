# author: the Author role plugin

One Author instance per paper (plan section 3.2); the first is `author@main`
(the paper home). The instance's home holds the paper, `Drafts/agenda.md` and `.claude/academy.json`; this plugin holds the logic. The board is
the Author's only queue: every work item is a ticket (there is no roadmap). The
contracts it codes against are the academy repo's `docs/protocol.md`,
`docs/config.md` and `docs/packet-template.md`; the standing rules are
`academy/references/budget.md` and `roster-rules.md`.

**The Author owns the paper's form and taste**, not only the typing of settled results:
the arc, economy of statements, notation that earns its place, proofs at the right
level, examples and figures where they carry the idea, the introduction's promise kept,
one voice (the academy's `academy/references/writing-style.md`; the role cut and the
aesthetic pass are `references/aesthetic-vision.md`). Each paper home keeps its own
`.claude/rules/style.md` (the paper's notation, decisions, macros and margin-note rules,
refining the guide; scaffolded from `templates/style.md`) and `Drafts/vision.md` (the
arc and the decisions log, scaffolded from `templates/vision.md` by `/academy:init`; the
human's stated taste, dated, with pending decisions marked). The writers read it first
and apply it within their remit; `/author:agenda vision` and `/author:presync` run an
aesthetic pass (a read-only `math-editor` in vision mode) whose proposals become Author
tickets or `research` tickets (`final_to: researcher`), never a rewrite of a pinned statement;
the Expert's referee checks the built paper against it.

Each agent's model, effort and fallback are in its file's frontmatter (the fallback
rule: `academy/references/roster-rules.md`, "Model fallback").

| Agent | Job |
|---|---|
| `math-writer` | Exposition from established results; a new argument becomes a `research` ticket to the Expert (`final_to: researcher`) |
| `math-editor` | Decided edits, `[copy]` mode (was copy-editor), landing verdicts and the recolour, vision mode (the read-only aesthetic pass) |
| `tex-engineer` | The LaTeX toolchain, the build, `check_paper.py` and its tests (was latex-fixer) |
| `figure-maker` | Figures, after the pack's `figures.md` |
| `note-sweeper` | The machine-note sweep |
| `notation-auditor` | The home's notation decisions; domain notation goes to the Expert as a ticket |

Skills: `/author:inbox` (replaces `next`, and before it `tier`; `/author:next` stays as a redirect), `/author:agenda`, `/author:notes`, `/author:sweep`, `/author:audit-notation`, `/author:presync`,
`/author:status`, and `paper-method` (preloaded by the writing agents).

Hooks (`hooks/hooks.json`), each a silent no-op outside an Author home. The five edit
guards (`bib_gate`, `pinned_guard`, `preamble_guard`, `notation_scope_guard`,
`note_length_guard`) are registered
once, as `pre_tool_use.py`, which calls each guard's `decide(event)` in that order in one
process (the first denial wins, a guard that raises is skipped); each still runs standalone:
`tex_edit_check` (PostToolUse edits: checker + dirty marker), `bib_gate` (only
`expert:librarian` edits the bibliography), `notation_scope_guard` (PreToolUse edits:
the notation-auditor edits only the home's `.claude/rules/style.md`, or a home's old
`notation-decisions.md`; scoped by agent),
`note_length_guard` (PreToolUse edits, the fifth guard, opt-in with `author.notes.enforce`:
an edit that adds a machine note longer than `author.notes.maxLines`, and not already in the
paper, is refused), `pinned_guard` (PreToolUse edits: nobody, the main session included, changes the
environment of a statement a CONFIRMED review pinned, `scripts/pinned.py`; the proof is
free; only the human releases a pin in `.claude/pinned-release.txt`, by hand or by "accept and release" on `/academy:decide`), `preamble_guard`
(PreToolUse edits: under `author.preamble.policy` `propose` or `locked`, no tool edit of
the preamble; the human releases a file in `.claude/preamble-release.txt`),
`commit_gate` (Bash|PowerShell, scoped by
the repo actually committed), `build_gate` (SubagentStop of a writer, namespace-stripped,
under `.build/.lock`).

Role cut (`academy/references/roster-rules.md`, "Role cut"): the Researcher proves, the
Author only lands; a missing argument, a hypothesis question or a cleaner formulation is a
`research` ticket (`final_to: researcher`, checked by `routes.check_filed`), and an
Author agent writes nothing in a Researcher home (`academy:role_write_guard`).

Ticket chain: the Author's only neighbour is the Expert. A request for the Researcher or
the Scientist is a `research` ticket to the Expert with `final_to`, which the Expert's
`research-intake` relays. Which agents may file to the Expert is `academy/permissions.json`
`tickets.edges`, described in `docs/protocol.md` section 5.1.

A settled statement reworded after its review is at the draft level **reworded** (#137):
it keeps its status colour, and `scripts/reword_marks.py` writes violet `\Reworded{...}` marks
on the words changed since the reviewed text and `\Struck{...}` on the removed ones, from
`registry.py stale` and the paper's git history, and removes them when the reword pass
confirms; every statement hash ignores the marks (`draft-colours.md`).

`/author:presync` also builds a coloured-diff PDF against the last shared version (`scripts/paper_diff.py`, latexdiff; needs `latexdiff` and `latexmk`, base: `author.diff.base` or the newest `shared-*` / `round-*` / `submitted-*` tag).

The checker, `scripts/check_paper.py`, is the paper's mechanical gate. Its rules: R1
(nothing established rests on an unestablished level; W1 for a definition on a sketched
one), R2/W2 (an established result without proof or citation), R3/W3 (an unlabelled
statement), R4 (a duplicate label), W4 (a label prefix outside `author.labels.prefixes`,
opt-in), R5 (a dependency cycle), R6 (an undefined reference), R7 (a clipped margin note in
the built PDF), W5/R8 (reword marks, #137) and **W6** (#141): the style pattern table
`references/style-patterns.md` (the mechanical rows of `writing-style.md`: SymbolStart,
LongSentence, TwoInferences, WeTense, FutureTense, ImpersonalVoice, OffListConnective,
ItFollows, NoObviousReason, JustifyByIndeed, IndeedComma), plus a paper's own rows under
`## Style patterns` in its `.claude/rules/style.md`, run over each section's prose
(`scripts/tex2prose.py`). W6 findings are warnings only: they enter the gate's baseline,
and neither `--strict` nor a gate fails on them; one in the text of a reviewed claim
(proved, proved-modulo, or a sketch with a positive library review) is listed for the
human, every other one is prose; none is fixed by a script. `check_paper.py --style` prints only them. The trial that chose the rows
is `docs/style-table-trial.md`.

Scripts and formats: `references/scripts.md`, `references/formats.md`; what the Author
delegates to the Expert and the Scientist: `references/delegation.md`; tex mechanics and
colours: `skills/paper-method/references/editing-tex.md`, `draft-colours.md`. Tests:
`py -m unittest discover -s author/tests -t author/tests` from the academy repo.

## Skills

<!-- skills:begin (generated by academy/scripts/skill_index.py; edit the skill's description instead) -->

| Skill | What it does |
|---|---|
| /author:agenda | Maintain the paper's agenda (Drafts/agenda.md): results in paper order with claim id, required status, dependencies, owner; refresh statuses, show milestones, turn gaps into tickets. Use for "update the agenda", "what does the paper need". |
| /author:audit-notation | Audit the paper's notation against its style.md and the domain pack, report clashes, record the draft's notation in style.md where no decision exists, ticket domain changes to the Expert. Use after new notation or before a coauthor round. |
| /author:inbox | Work the paper's inbox (replaces /author:next): sweep the machine notes, then take at most three tickets from the board, routed by kind, landed if returned, or released if unblocked. Use for "next", "run the agenda", "work the inbox". |
| /author:next | Retired: /author:next is now /author:inbox. Use only to be redirected; for "next" or "run the agenda" use /author:inbox. |
| /author:notes | File the human's new margin notes as tickets on their agenda entry (to the Author, or to the role owning the work), and referee-packet points. Use when the human left notes in the PDF, after an Overleaf sync, or when a referee packet returns. |
| /author:paper-method | Writing a math paper in LaTeX: the two style sources (writing-style.md, the paper's style.md), the paper's mechanics, handing back a section, the pre-send checklist. Use whenever writing, restructuring or cleaning up a paper. |
| /author:presync | The bundle to run at a milestone: checker, note sweep, notation audit, literature-watch and referee tickets. Use when the author is about to share, sync (Overleaf) or send the paper, or reaches an agenda milestone. |
| /author:slideshow-maker | Build a research talk as a beamer deck plus lecture notes from one TeX source set: verified statements, definitions before use, figures that show the mechanism, no status tags, a review loop. Use for "make slides", "a 25-minute talk". |
| /author:status | The paper's state at a glance: agenda progress, what /author:inbox would run, what waits on which ticket, tickets to this Author, checker summary. Read-only. Use for "where is the paper", "author status", "how far is the milestone". |
| /author:sweep | The machine-note sweep: a script plans it (changed files, cached verdicts, notes by kind); retire ended await notes, fold answered ones into their ticket's thread and delete them, report counts. Use after /author:inbox runs, before /author:presync, or when margins are full. |

<!-- skills:end -->
