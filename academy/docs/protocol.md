# The ticket protocol

Plan sections 2, 5 and 7. This is the contract between instances. Every builder
codes against it. `academy/lib/academy_common/` implements it (a package, vendored as
`<plugin>/scripts/_academy/`), and `academy/permissions.json` holds the permission
tables. Where this text and the code disagree, fix one of them in the same commit.

## 1. Parties and names

- An **instance** is a role bound to a home and one or more domains. Its name is
  `<role>@<name>`, where `<role>` is one of `author researcher expert scientist` and
  `<name>` matches `[a-z0-9][a-z0-9-]*`. The name must be a key of `workspace.json`
  `instances`. Examples: `author@main`, `researcher@alpha`, `expert@main`,
  `scientist@main`.
- **`human`** is the person who runs the workspace (`workspace.json` `human.name`). The main session has no `agent_type`.
  The main session inside a role home files tickets as that home's instance, speaker
  `<instance>/main`. Only `/academy:board`, `/academy:desk` and `/academy:decide` file
  as `human` from a home (`--as human` / `as_human`), after the human confirms; and
  `/academy:cowork` files the tasks of a plan the human approved as `human`. Every other
  write by the main session is still the human's.
- **An agent** is named by its bare name, with the plugin namespace stripped:
  `author:math-writer` is read as `math-writer`. `agent_identity(event)` returns
  `(namespace, bare_name)`. Bare names are unique across the five plugins (see the
  roster in `permissions.json`).
- **The caller's instance** is the instance whose home contains the session's `cwd`
  (`find_home` + `instance_for_home`). An agent running in the paper home acts for
  `author@main`. The base plugin's agents (`concierge`, `explainer`, `usage-analyst`,
  `secretary`) act for the instance of the home they run in. From no home at all,
  they act as `human` only when they file something the human has confirmed. An agent of a role
  plugin acts only for an instance of its own role: `expert:librarian` running in
  the paper home is refused by the server rather than filing as `author@main`.
- **The acting instance is resolved per call.** The MCP server is one long-lived
  process whose `cwd` (or `$ACADEMY_CWD`) is fixed when it starts; it never sees the
  `cwd` of the agent that calls it. In a cloud session it starts at the workspace root
  or in the library, outside the agent's home (before 2026-10-09 every ticket write of
  a role agent there was refused with "agent X runs outside every academy home"). So
  the server resolves, for each call, the instance an agent acts for
  (`tools.Context.instance`):
  1. the call's `instance` argument (on `tickets_create`, `tickets_update`,
     `tickets_get`, `claims_new`, `claims_attach_evidence`, `claims_propose_status`,
     `claims_set_status`; `packets_create` and `config_get` already took one), checked
     against `workspace.json` and the agent's role: an `expert:` agent naming an author
     instance is refused. A base `academy:` agent has no role, so its `instance` is
     checked against the call (T-0182): it may name the home the server runs in or a
     party (`to` / `from`) of the call's ticket (the ticket updated, or a new ticket's
     `parent`), which is what `inbox-clerk` does when it moves a ticket for its party;
     any other instance is refused;
  2. for a role agent, the party of the call's ticket (`to`, then `from`; for
     `tickets_create` the `parent`) whose role is the agent's;
  3. the home containing the server's `cwd`, when its role is the agent's (a base
     `academy:` agent acts for whichever home it runs in);
  4. the only instance of the agent's role in `workspace.json`. With several (two
     Researchers) and no hint the call is refused with "pass instance=".

  **Only the main session files as `human`.** The caller handshake records `human`
  exactly when the hook event has no `agent_type`, which is the main thread; a role
  agent always resolves to an instance (or is refused), and `instance: human` from an
  agent is refused. The main session itself files as the home it runs in (agent
  `main`), as `human` outside every home or with `as_human`, and as a named instance
  with `instance` (a cloud session working an instance's inbox from the root).
  `claims_new` in another instance's namespace needs `ticket`: a live ticket addressed
  to that instance, whose role is the agent's; the ticket's thread records the
  creation (`<instance>/<agent>: created <id> ... for <instance>`).

- **How the server learns the caller (the caller handshake).** An MCP server does
  not see which agent called it, and a PreToolUse hook can rewrite a call's
  arguments only by also auto-approving it. So `mcp_write_gate` records, for every
  call it does not deny, the caller (`human`, or the namespaced agent type) under a
  key made of the tool name and the exact arguments, in `~/.claude/academy/callers/`
  (`$ACADEMY_CALLER_DIR` overrides it). The server consumes the matching record
  (`record_caller` / `claim_caller` in `academy_common`). With no live record
  (the hook did not run, or ran more than ten minutes earlier) the server refuses
  every write tool, and reads proceed as unverified. The argument `caller` is
  reserved: the hook denies it and the server refuses it, so no agent can name
  itself. Residual trust: an agent with a shell could forge a record by writing the
  directory directly (Edit and Write to it are denied by `generated_view_guard`), so the read-only agents must be given no shell (a requirement on the role plugins).
- **The hook reads its event as UTF-8, and the key must match byte for byte.**
  Claude Code writes the event as UTF-8; the server reads its stdin as UTF-8 too.
  `read_event` therefore reads `sys.stdin.buffer` and decodes it as UTF-8 (a BOM is
  dropped), bypassing the text layer: on Windows, unless `PYTHONIOENCODING` or
  `PYTHONUTF8` is set, Python decodes a piped stdin with the ANSI codepage (cp1255
  on one Hebrew-locale machine), so a character such as `±` reached the hook mangled (`ֲ\xb1`), the
  hook's key differed from the server's, and the server refused the write with "the
  caller of <tool> could not be identified: no mcp_write_gate record for this call".
  That was seen on 2026-09-28 on `tickets_update` and fixed then (regression test in
  `academy/tests/test_hooks.py`). Non-ASCII arguments are
  therefore fine. If that refusal ever recurs on a call with a non-ASCII argument,
  retry it in plain ASCII (`+/-`, `--`, LaTeX); if the ASCII call passes, the
  encoding fault is back, so file a ticket.
- **A speaker** in a thread is written `human`, `human (via main session)`,
  `<instance>` or `<instance>/<bare-agent>`, for example `researcher@alpha/prover`. It
  contains no colon, and no space except in `human (via main session)`.
- **Who wrote a human line** (#100). `human` is the human's own hand (the CLI's default)
  or the human's own words recorded by a session; `human (via main session)` is the main
  Claude session acting as the human (bookkeeping, a block, a re-kind). The MCP server's
  main-thread writes are the session's by default; a session passes `via: "human"`
  (`tickets_create` / `tickets_update`) only to record the human's quoted answer, with
  the quote in the note or reason. The CLI takes `board.py ... --via session` and the
  board functions `via="session"`. Both forms move with the human's authority
  (`ac.is_human_speaker`). A plugin older than this change refuses the qualified form
  (a bad speaker, a malformed thread line, a GitHub comment it does not decode), so every
  home updates its plugins together before any session writes one.

## 2. The board

`$ACADEMY_BOARD` (`workspace.json` `board`) is a directory, LF only: normally the
`board/` directory of the workspace repository (the board was folded into the workspace
on 2026-10-09); an older workspace may still keep it as a git repository of its own.

```
board/
  .ids/next-ticket        next free ticket number: one integer, then "\n"
  .ids/next-packet        next free packet number
  .ids/lock               exclusive lock; exists only while an id is being allocated
  author@main/              tickets addressed TO author@main
    T-0007-check-lemma-4-2.md
  researcher@alpha/  expert@main/  scientist@main/
  human/                  tickets addressed TO human, plus RESUME.md and SUMMARY.md
  packets/<instance>/     review packets produced BY <instance>, P-NNNN-<slug>.md
  deep-dives/<id>.html    local copies of /academy:deep-dive artifacts
```

- **Folder rule.** A ticket lives in the folder of its `to`. It never moves, even
  when it closes; git keeps the history. The human re-routes a ticket by changing `to`,
  and the server then moves the file in the same write, keeping the filename.
- **Folder names.** An instance folder is named exactly after the instance (`@` is
  legal on Windows and Linux). `human` is literal. `packets`, `deep-dives` and `.ids`
  are reserved.
- **Non-ticket files.** Inside an instance folder or `human/`, files not matching
  `T-\d{4,}-*.md` are ignored by every tool. `human/RESUME.md` and
  `human/SUMMARY.md` are free Markdown.
- **Committing.** Tool writes do not commit. When the board is a directory of the
  workspace, its changes are committed with the ticket's work, on the checkpoint's branch
  (the inbox run's `<date>/run-<run>/<role>`, else the ticket's own; each ticket's commit
  tagged `ticket/T-NNNN/<n>`, #102),
  by `ship.py checkpoint --ticket T-NNNN --role <role> --only board` (section 5, the
  inbox checkpoint; `docs/branching.md`); `session_start` never commits the workspace.
  Only a board that is a git repository of its own is committed by `session_start` and
  `/academy:board sync`, all pending changes in one commit, with the message
  `board: <n> change(s)` and the attribution line. No push, no stash.

### File names

- A ticket file is `T-NNNN-<slug>.md` and a packet file is `P-NNNN-<slug>.md`.
- `NNNN` is at least four digits, zero-padded, and grows past 9999 unchanged
  (`T-10000`).
- `<slug>` is `slugify(title)`: lower-case, runs of anything outside `[a-z0-9]`
  collapsed to `-`, trimmed, at most 40 characters, `ticket` / `packet` if empty.
- The name is fixed at creation. Retitling never renames the file.
- Lookups go by id (`find_ticket(board, "T-0007")`), never by slug.

### Id allocation

`allocate_id(board, "ticket" | "packet")` does the following:

1. Create `board/.ids/lock` with `O_CREAT|O_EXCL` and write `"<pid> <unix time>"`
   into it. If the lock exists, retry every 50 ms for up to 10 s, then raise
   `LockTimeout`. A lock file older than 30 s is stale: break it and retry.
2. Read `next-<kind>`; a missing or unreadable counter reads as 1.
3. Take `n = max(counter, 1 + highest id of that kind anywhere on the board)`. A lost
   counter can therefore never reissue an id.
4. Write `n + 1` back atomically, release the lock and return `T-%04d` / `P-%04d`.

One lock covers both counters. Nothing else takes the lock. After allocating, write
the ticket or packet file with `atomic_write`, outside the lock.

**Across branches and clones.** The counter and the files are those of one checkout,
so two branches (or two clones, or a cloud session and the laptop) that diverged from
one board each issue the same next number: on 2026-11-20 the live board had 32 packet
ids naming two files each (P-0354 to P-0385, academy#90). No scan of the checkout can
prevent that, and scanning `origin/main` only narrows it (two unpushed branches still
collide). What prevents it is an authority every branch shares, consulted at allocation:

5. `allocate_id(board, kind, reserve=store.reserve_id)` then calls
   `reserve(prefix, n)` outside the lock. It reserves the smallest number `>= n` that
   nobody holds there and returns it; that number is the id, and the counter is raised
   past it (never lowered).

- **The GitHub board** (`backend` `github`) is that authority. A ticket id already is
  GitHub's issue number. A packet id is reserved as a milestone of the board's
  repository, created closed and titled `id:P-0471`
  (`board_store.GithubBoardStore.reserve_id`; the transport's `list_milestones` /
  `create_milestone`, `POST milestones`). The start is past the highest number reserved
  there (every milestone, open or closed, every page, whose title is exactly `id:P-`
  and digits); GitHub refuses a second milestone of one title (HTTP 422, error code
  `already_exists`), so a number taken in the meantime by another branch is skipped and
  the next tried. Two allocators can therefore never hold one number, whatever their
  branches hold. A failed reservation (network, a token without issues: write) fails
  the packet's creation, with nothing written; a transport without the two methods is
  refused, never skipped. A retried request whose first try reached GitHub only skips a
  number. Closed milestones stay out of GitHub's default milestone views, and their
  `id:` titles keep them apart from any milestone of the paper. They are milestones and
  not git refs because the cloud sessions' GitHub proxy refuses writes to `git/refs`.
- **The file board** has no such authority: `FileBoardStore.reserve_id` returns `n`,
  and its ids are unique within one checkout only. A file board shared by several
  branches must be moved to the GitHub backend for this guarantee.
- Ids allocated before this rule (2026-11-20) were never reserved: the first
  reservation starts past the highest number on the allocating checkout, so a packet
  written earlier on an unmerged branch above that number can still be met once. The
  existing twins are renumbered only by the human's decision (academy#90 (d)).

## 3. The ticket file

```markdown
---
id: T-0007
title: Check whether Lemma 4.2 is needed
kind: verify
from: author@main
to: expert@main
status: open
priority: normal
ask: Verify paper:lem:strip-bound and say whether Theorem 1.3 still needs it.
deliverable: A review packet with two verdicts; the ticket result names the verdict.
refs: [paper:lem:strip-bound, paper:thm:main, file:author@main/sections/billiards.tex]
agenda: paper:thm:main
domain: translation-surfaces
parent:
blocks: []
waiting_on: []
budget:
  runs: 2
result:
packets: []
created: 2026-09-27
updated: 2026-09-27
---

## Ask

Free Markdown detail of the ask (sender-owned). Defaults to the `ask` line.

## Result

Free Markdown detail of the result (receiver-owned). Empty until delivered.

## Thread

- 2026-09-27 author@main/math-writer: opened; the proof of 4.2 uses the strip bound twice.
- 2026-09-27 expert@main/review-chair: status open -> accepted
- 2026-09-28 expert@main/review-chair: status accepted -> in-progress
  Run A dispatched; B follows only if A is positive.
```

### Frontmatter schema

The keys are written in this order (`TICKET_KEY_ORDER`). No other keys are allowed.

| Key | Type | Req. | Owner | Meaning |
|---|---|---|---|---|
| `id` | `T-NNNN` | yes | system | From `allocate_id`; equals the filename prefix |
| `title` | str, one line | yes | sender | Short name; the slug source at creation |
| `kind` | enum, below | yes | sender | What sort of work; the receiver routes by it |
| `from` | instance \| `human` | yes | system | The caller's instance at creation |
| `to` | instance \| `human` | yes | human only after creation | The receiver; also the folder |
| `status` | enum, section 4 | yes | receiver (+ the sender's exits) | Lifecycle state |
| `priority` | `high` \| `normal` \| `low` | yes | sender | Default `normal` |
| `ask` | str, one line | yes | sender | The request in one sentence; detail goes in `## Ask` |
| `deliverable` | str, one line | yes | sender | What "done" looks like, checkable by the sender |
| `refs` | list of refs | no | sender | Objects the ask concerns, in the ref forms below |
| `agenda` | claim id \| `global` \| empty | no | sender | The Author agenda entry this unblocks, which sets precedence |
| `domain` | pack name | no | sender | Routing record; defaults to the receiver's first domain |
| `parent` | ticket id \| empty | no | sender | The ticket this one was spawned from |
| `final_to` | role \| instance \| empty | no | sender | The role (or instance) the request is really for; set on relayed tickets; a receiver whose role is not `final_to` hands the ticket to its relay |
| `campaign` | registry id \| empty | no | sender | The target of the campaign this ticket belongs to; `inbox.py --campaign <target>` lists only such tickets. A child filed with `parent` and no tag takes its parent's (`campaign` or `cowork`; #163); on an existing ticket the sender or the human sets either with `tickets_update` (`fields`). Omitted unless set |
| `cowork` | slug \| empty | no | sender | The cowork this ticket belongs to (`/academy:cowork`, plan `<board>/cowork/<slug>.md`); `inbox.py --cowork <slug>` lists only such tickets. At most one of `campaign` and `cowork`. Omitted unless set |
| `decision_choice` | str, one line \| empty | no | human only | What the human chose on `/academy:decide` (`decisions.py record`, #86): `(b) <the alternative's text>` for a ticket whose ask named alternatives (lettered, or "A, or B"), `proceed` for a plain acceptance, `proceed (routine policy)` for one under `decisions.routine`. The agent that resumes the ticket does that alternative and does not ask it again. Omitted unless set |
| `blocks` | list of ticket ids | no | sender (server mirrors) | Tickets waiting on this one |
| `waiting_on` | list of ticket ids, instances or `human` | iff `blocked` | receiver | What the receiver waits for |
| `budget` | map `{runs: int >= 1}`, optionally `max_model: fable\|opus\|sonnet\|haiku` | yes | sender | A note from the sender on how much the ticket is expected to take; it gates nothing (the run's budget does, `references/budget.md` rule 7). Default `runs` from `academy.json` `budget.ticketDefault`. The model is not the sender's: an agent runs on its agent file's `model:`. `max_model`, if given, is an advisory note and never blocks a route |
| `result` | str, one line | iff `delivered`/`closed`/`partial` | receiver | The answer in one line; detail in `## Result` |
| `packets` | list of packet ids | no | receiver | Packets produced for this ticket |
| `created` | `YYYY-MM-DD` | yes | system | |
| `updated` | `YYYY-MM-DD` | yes | system | Set on every write |

An empty value is written `key:` and reads as null. An empty list is written `[]`.

**`kind`** takes one of these values (`TICKET_KINDS`); anything else is `other`. The
route is required: `to` is the role named. "Filed by" is the sending role, which
section 5.1 restricts to the receiver's neighbours in the chain (or the same role, or
`human`) and, across roles, to the liaisons of that direction:

| kind | Route (required) | Filed by | Asks for |
|---|---|---|---|
| `verify` | → expert | the Author, the Researcher, or the Expert itself (an input that is itself a proof) | a proof review (two rigor-reviewer runs, decision table) |
| `cite` | → expert | the Author, the Researcher (for the Scientist, its `lit-request` relay), or the Expert itself | a bibliography entry plus a card with a verbatim quote |
| `lookup` | → expert | the Author, the Researcher, or the Expert itself | a quick answer from the clerk |
| `referee` | → expert | the Author | a whole-paper referee packet |
| `prove` | → researcher | the Expert (a repair after a review), or the Researcher itself | a proof, or a new argument the Author may not invent (an Author asks through `research`) |
| `research` | → expert, then → researcher, relayed with `final_to` | the Author to the Expert; the Expert's research-intake to the Researcher | a research request (a new argument, an experiment) the Author may not invent; research-intake prepares it and relays it toward `final_to` (5.1) |
| `note` | → author, informational | the Expert | a literature result the Author should know, unsolicited; lands with math-writer |
| `review-experiment` | → researcher | the Scientist | two experiment-reviewer runs on a finished report |
| `generalize` | → researcher | the Researcher itself | conjectured generalizations of a reviewed experiment's `## Conclusion` (see 6.2) |
| `experiment` | → scientist | only the Researcher, from its researcher -> scientist liaisons (5.1); the Scientist also to itself | a new experiment and its report |
| `test` | → scientist | only the Researcher, from its researcher -> scientist liaisons (5.1); the Scientist also to itself | a test of one conjectured generalization, starting from its falsifier |
| `code` | → scientist | only the Researcher, from its researcher -> scientist liaisons (5.1); the Scientist also to itself (an "Upstream:" ticket) | developer or test-engineer work, including academy scripts |
| `notation` | → expert / author | the Author to the Expert (a domain-notation change; the Scientist's goes through the Researcher with `final_to: expert`); the Expert or the Author itself to an Author | a domain-notation change or a project notation decision |
| `build` / `figure` | → author | the Author itself, or the Expert | toolchain or figure work |
| `write` / `apply` / `copy` / `sweep` | → author, the Author's own | the Author itself (filed with `board.py new`, the margin-notes skill or `agenda.py gaps --file`; `refs` carries the claim and `agenda` its entry; the Author has no roadmap, the board is its only queue) | prose, a mechanical edit, a copy-edit, or the note sweep, routed by kind to math-writer, math-editor or note-sweeper |
| `decision` | → human, or → the claim-keeper via `claims_propose_status` | any role (`claims_propose_status` is exempt from the chain) | a choice only the receiver may make |
| `question` | → a neighbour, or the same role | any role, within 5.1 | a question that needs more than a lookup |
| `other` | → a neighbour, or the same role | any role, within 5.1 | anything else |

`human` is outside the chain and may file to any instance (5.1, rule 1).

**Ref forms** (in `refs`, in packets, and in thread text):

- `<ns>:<id>` for a registry object, e.g. `paper:lem:strip-bound`, `lab:ew-check`,
  `nb:Q2`.
- `T-NNNN` for a ticket and `P-NNNN` for a packet.
- `bib:<key>` for a bibliography key, optionally with a pinpoint:
  `bib:LMW16#Thm1.3`.
- `file:<instance>/<path relative to that home>`, with forward slashes.
- A plain `https://` URL.
- `new:<ns>` (`new:s1`), in the refs of a `prove` ticket only: it wants a **new** claim in
  that registry (#189).

**The subject of a `prove` ticket** is read from its refs and title, never guessed
(`academy_common.prove_subject`):

- a new claim: `new:<ns>`, the receiver's namespace, once; every other ref is then an input.
  `lead-researcher` registers the claim (`claims_new`, `open`) and its proof is handed back;
- a claim that exists: it is the first ref (an item as `s1:GEO-143#C2`), and when refs hold
  several claims the title names it.

A `file:`, `bib:`, `arxiv:`, `doi:` or URL ref is no claim, wherever it stands. Anything else is
ambiguous: no claim in refs; several and none named in the title; one named that is not first; a
title that opens with another ref ("Prove GEO-135 ..."), or names the first one only as what uses
it ("(needed by GEO-143)"); a title that names a claim refs do not hold, unless it names the first
ref before it or the other is a definition or an assumption (`DEF-4`, `PA-6`); one ref the ask
gives only as the place of a step ("the step in the proof of ..."); or words in the title, the
ask's first line or the deliverable that ask for a new claim ("register", "a new claim", "add a
claim", "state it as a claim", "state and prove a corollary", "a notebook object") with no
`new:<ns>`. A denial of that very thing ("do not register it"), "if needed" beside it, or an
alternative whose other side is a claim that exists ("an attempt on X or a new object") asks for
none. (The verify route takes the claim
its title names even when refs lack it; a `prove` ticket is refused instead, since its claim is
handed on from the refs.) Such a ticket is refused at filing (`tickets_create`, `board.py new`)
with what to write; one filed before is parked on the human by the inbox. `prove.js` asks the
same of the claim it is given before it takes the ticket (`prove_inputs.py subject`).

### Body

The body has three sections, always in this order. It never has any other `##`
heading.

- `## Ask`, owned by the sender;
- `## Result`, owned by the receiver;
- `## Thread`, always last and append-only. The last `## Thread` heading of the body is the
  ticket's: one inside an ask or a result is text (on GitHub the thread is the marked comments).

### Thread format

- One entry is one line, `- YYYY-MM-DD <speaker>: <text>`, which matches
  `^- (\d{4}-\d{2}-\d{2}) (human \(via [^)]*\)|[^\s:]+): (.*)$`.
- A multi-line entry continues on lines indented by exactly two spaces.
- Entries are only ever appended, at the end of the section. An existing line is
  never edited, reordered or deleted (`thread_is_append_only`).
- The server appends one line for every status change, as
  `status <old> -> <new>`, optionally followed by `: <reason>`. It also appends one
  line for every field change by a party, as `set <field>: <new value>`.
- A `rejected` or `cancelled` transition, and a `delivered -> in-progress` return,
  must carry a reason in the same write.

### Frontmatter subset

Tickets and packets share one YAML subset (`read_frontmatter` / `write_frontmatter`).

- **Scalars.** A bare string, a JSON double-quoted string, a `'single'` string,
  an int, a float, `true`/`false`, or null (empty, `~`, `null`). Dates stay strings.
- **Inline lists** of scalars: `[a, "b, c", 3]`. Block lists (`- a` lines indented
  under the key) are read but never written.
- **One-level maps.** A block map indented by two spaces. Inline `{a: 1}` is read
  but never written.
- Nothing else: no nesting, no multi-line strings, no anchors.
- `#` after a space outside quotes starts a comment, which is dropped on rewrite.
- The writer quotes (as JSON) any string that would not read back unchanged.
  `write_frontmatter(*read_frontmatter(t)) == t` holds for canonical files.

The registry's object files (`evidence[]`, `history[]`) are richer, so they use the
registry engine's own parser, not this one.

## 4. Lifecycle

```
            +-----------> rejected (receiver)
            |
open --> accepted --> in-progress --> delivered --> closed (sender)
  |         |              |              |
  |         +----> blocked <-+            +--> in-progress (sender: "returned")
  +--------------> blocked --> accepted | in-progress (receiver)
in-progress --> accepted | rejected (receiver: "released" | "cannot be done as asked")
any non-terminal state --> cancelled (sender)
```

Here is the full table (`TRANSITIONS` in the lib, `tickets.transitions` in
permissions.json). **The human may make any transition**, including re-opening
`closed` / `rejected` / `cancelled` to `open` and leaving a dead route (below).

| From | To | Who | Also required |
|---|---|---|---|
| open | accepted | receiver | |
| open | rejected | receiver | reason in thread |
| open | blocked | receiver | `waiting_on` non-empty, or a dead route (below) |
| open | cancelled | sender | reason in thread |
| accepted | in-progress | receiver | |
| accepted | blocked | receiver | `waiting_on` non-empty, or a dead route |
| accepted | rejected | receiver | reason in thread |
| accepted | cancelled | sender | reason in thread |
| in-progress | delivered | receiver | `result` non-empty |
| in-progress | blocked | receiver | `waiting_on` non-empty, or a dead route |
| in-progress | accepted | receiver | nothing ("released": started, put back untouched for a later run; since 2026-11-20, #123) |
| in-progress | rejected | receiver | a reason, as for every rejection (it turned out it cannot be done as asked; since 2026-11-14) |
| in-progress | cancelled | sender | reason in thread |
| blocked | accepted | receiver | `waiting_on` cleared; a dead route needs `--reopen` |
| blocked | in-progress | receiver | `waiting_on` cleared (never a dead route, except by the human) |
| blocked | cancelled | sender | reason in thread |
| delivered | closed | sender | |
| delivered | in-progress | sender | reason in thread ("returned") |
| in-progress | partial | receiver | `result` non-empty: what was done and what is missing (#100) |
| delivered | partial | receiver | `result` non-empty (a delivery `--check` refused for want of its artefact, re-marked) |
| partial | in-progress | sender | reason in thread ("finish it") |
| partial | closed | sender | (what was done is taken as it stands) |
| partial | cancelled | sender | reason in thread |
| delivered | partial | `--check`, as the receiver | the artefact missing (below); thread line `no artefact: <why>` |
| partial | blocked | sender | `waiting_on [human]` and the reason: reopened twice (the cap, below) |

Terminal states: `closed`, `rejected`, `cancelled`.

### Delivery artefacts and `partial`

A `delivered` ticket must leave an artefact a script can check (#100 part 1, the human's
ruling of 2026-11-20). `inbox.py --check` checks it after the checkpoint, only for tickets
of the workspace's own board (`ARTEFACTS` in `academy_common/_artefacts.py`):

| Kind | Artefact |
|---|---|
| `prove` | a proof attempt `proofs/<ID>/attempt-<n>.md` (or `<claim>, attempt-<n>`) named in the result, refs or `## Result`, present, its `outcome:` not `incomplete`, `failed` or `in-progress` |
| `verify` | a pass folder `reviews/<ns>/<claim>/<date>-T-NNNN[-...]/` with `decision.md` in an Expert library |
| `cite` | a card `cards/<key>/<slug>.md` named, or a card file in `cards/<key>/` of a key the refs (`bib:<key>`) or the result name |
| `experiment`, `test` | an `experiments/*.py` header or a `results/*.json` named; a report packet `P-NNNN` named that exists; or an `experiments/*.py` whose header names the ticket |
| `code`, `build`, `write`, `apply`, `figure`, `copy` | a commit whose message names the ticket (its checkpoint), or a 7-40 hex hash in the result that is a commit in a workspace repo or a home |
| any other kind | none (the result suffices) |

A ticket to the human and a relay parent (its child carries the artefact) are not checked.

**No artefact on purpose.** A delivery may rest on no artefact only when its result says
why at its very start, as `<marker>: <why>`, with a marker of its kind; `--check` then prints
a `WARN:` line naming it. Never for `cite`, `verify` or `code`:

| Kind | Markers |
|---|---|
| `apply`, `write`, `copy`, `figure` | `declined:`, `no change:`, `superseded:`, `not needed:` |
| `prove` | `already proved:` |
| `experiment`, `test` | `dropped:`, `no search:` |

The wordings the board holds from before the colon form are matched as they are (`Declined,
...`, `Both edits declined, ...`, `No tex change: ...`, `No edits made: ...`, `Nothing
applied, tex untouched`, `Not applied (stale): ...`, `Already in the file (from T-NNNN)` for
a figure, `<id> is already proved: nothing to attempt`, `No search run (`, `No search (`,
`No computation (`). For the edit kinds and experiments the human's quoted decision counts
too: `<name> <date>: <decision word> ...` at the start, or `(<name>, <date>: "...")` with a
decision word (decided, ruled, declined, satisfied, drop, keep, accept, close, cancel,
approve), `<name>` the workspace's `human.name`; a bare mention of the name does not. A
marker never passes a result that says the work failed: `attempt/run/script/... failed`,
`failed to`, `crashed`, `budget`, `error`, `incomplete`, `timed out`, `usage limit`, `hit
a/its/the ... limit` anywhere in it.

**The automatic move.** A delivery without its artefact and without a marker is moved by
`--check` itself, as the ticket's receiver, `delivered -> partial`: a thread line
`<receiver>/inbox-check: no artefact: <what is missing>`, the status line
`T-NNNN: partial (partial); no artefact: ...`, exit 0. If the move fails the line reads
`T-NNNN: unfinished (delivered, no artefact)` and the exit is 3. The inbox workflow puts
the reason in the run's notes and never counts either as the instance's unfinished work.

**Back with the sender.** A `partial` ticket an instance sent, to another instance or to
itself, comes back to that instance's inbox as a return row (`partial: true`): its decider
(`math-writer`, `lead-researcher`, `research-intake`, `experimenter`) reopens it
(`partial -> in-progress` with a reason), closes it or cancels it; a reopened one is the
receiver's in-progress work, not unfinished. **The cap**: the row counts the thread's
`status partial -> in-progress` lines and the decider's `partial: left for the human`
notes (`reopens`). After one, the decider may only close it or leave it partial with that
note, and files nothing; at two the row is parked instead: the sender moves it
`partial -> blocked`, `waiting_on [human]`, with the reason ("reopened twice: close or ask
the human"), and `/academy:decide` lists it. A partial ticket the human sent stays with the human (the desk,
`/academy:decide`; on GitHub the issue is assigned to the human, label `status:partial`,
created at the first partial write).

**Switch-off.** `"artefactCheck": false` in workspace.json turns the check (and the move)
off.

**`partial`** (#100 part 1, the human's ruling of 2026-11-20): the work was done but the
deliverable was not met (a proof attempt that is incomplete or failed, a falsifier after an
incomplete attempt). It is not terminal, but no inbox takes it: the next move is the
sender's (reopen, close or cancel), and the desk and `/academy:decide` show it to the human
when the human sent it (on GitHub such an issue is assigned to the human, label
`status:partial`). A waiter and a relay's return leg treat a partial child as back, like a
delivered one, and the return leg marks the parent partial too, naming the child.

**One call to deliver (MCP `tickets_update` only).** `deliver: true`, by the receiver of an
`open`, `accepted` or `in-progress` ticket with `fields.result` set, walks the legal chain to
`delivered` and writes the ticket once, with the thread lines each single step would write
(`status open -> accepted`, `status accepted -> in-progress`, `status in-progress ->
delivered`, after any `set result:` line). Every hop is checked by the table above for the
caller; if one is refused, nothing changes. It cannot be combined with a `status` other than
`delivered`, and is an error for a sender or a ticket in any other state. `board.py transition`
keeps single steps.

**What `tickets_update` and `tickets_create` take as meant (2026-11-13, from the error
ledger).** The rules above are unchanged; a call that plainly means a legal change is no
longer refused for its form:

- a `status` that is not one transition away is walked like `deliver: true` when every
  status in between is `accepted` or `in-progress` and the caller may make every hop
  (`open -> in-progress`, `open -> delivered` with a result). A route through
  `delivered` (`in-progress -> closed`, `open -> closed`) is still refused, naming the
  route; every transition refusal also names the caller's party on the ticket and the
  statuses it may move the ticket to from where it is;
- **releasing and rejecting a started ticket are direct transitions, not walks**
  (2026-11-20, #123). A walk would have to pass through `blocked`, which needs a
  `waiting_on` or a dead route of its own, so the hint the refusal gave before
  (`in-progress -> blocked -> accepted`) only led to a second refusal: the receiver moves
  `in-progress -> accepted` in one step with nothing else required, and
  `in-progress -> rejected` (since 2026-11-14) in one step with a reason. No shortest
  route between two statuses passes through `blocked` any more (a test keeps it so);
- `deliver: true` (or `status: delivered`) on a ticket that is already `delivered`, by
  its receiver or the human, is an amendment of the result, or nothing; a call that
  changes nothing answers `changed: false` and is not an error;
- `ask` and `result` are still one line on the ticket: of a longer text the first line
  is the field and the whole text goes to `## Ask` / `## Result`. A result given only
  as `result_detail` has its first line as the field. A wrapped `title` or `deliverable`
  is joined into one line;
- `result`, `waiting_on`, `blocked_by` and `reopen_if` may be given as arguments of the
  call or inside `fields`; `result_detail`, `ask_detail`, `note`, `reason` and `reopen`
  put inside `fields` are taken as the arguments they are;
- a role agent that is no party of the ticket (a claim-keeper noting a verify ticket
  between Author and Expert) acts for the instance of its role whose namespace the
  ticket names (`s1:GEO-70` in its title, ask, deliverable, refs or agenda), when exactly
  one does.

Likewise in `claims_set_status` and `claims_attach_evidence`: a `ref` or `verdict_file`
given as an absolute path, a path from the workspace root or a path relative to another
instance's home is recorded in the protocol's form (`file:<instance>/<path>`, or
home-relative) when it names exactly one existing file; a `verdict_file` naming a
review pass (its folder or its `decision.md`) means the first verdict of that pass; a
`|` in an evidence note is written as `∣`.

**Party rules:**
- An instance is the *sender* when it equals `from`, and the *receiver* when it
  equals `to`. It may be both.
- A ticket addressed to `human` is handled only by the human, so every transition
  on it is a human transition.

**Field ownership** (`tickets.fields` in permissions.json):
- The sender edits the sender fields and `## Ask`.
- The receiver edits the receiver fields and `## Result`.
- The system fields are written by the server only.
- `to` is changed only by the human.
- Any non-read-only caller may append to `## Thread`.
- The human may edit anything, in VS Code too. `ticket_edit_check` then validates
  the file (`validate_ticket`) and the append-only thread.

**Two kinds of `blocked`**, told apart by their fields (receiver fields):

| kind | fields | meaning | inbox |
|---|---|---|---|
| pending | `waiting_on` non-empty (ticket ids, instances or `human`) | waiting for a ticket, an instance or the human | not taken; return legs as above |
| dead route | `blocked_by` (a ticket or registry id: `T-0007`, `GEO-31`, `paper:lem:x`) and `reopen_if` (one line) | the route ends at a result as strong as the goal, or at a refutation; reopens only for a materially new mechanism, invariant or construction | never taken |

- `blocked` needs `waiting_on` **or** both `blocked_by` and `reopen_if`; both kinds at
  once is an error. A dead-route block also needs a thread line `tried: <what was
  tried>` (`board.py transition ... blocked --blocked-by ID --reopen-if LINE --reason
  "<what was tried>"` writes it); after a reopening the ticket needs a fresh `tried:` line
  of its own for the next dead-route block. `blocked_by` must be a ticket id or a registry
  id (`GEO-31`, `Q1`, `ns:id`), not free text. `validate_ticket` and the one shared rule
  function (`apply_blocking`, used by `board.py transition` and the MCP `tickets_update`,
  which write the same thread lines in the same order: `tried:`, `set blocked_by ...` or
  `set waiting_on ...`, `reopened:`, then the status line) enforce this; the transitions
  themselves are unchanged.
- **Reopening** a dead-route ticket is `blocked -> accepted` by the receiver with
  `--reopen "<the new mechanism>"` (MCP: `tickets_update` argument `reopen`); it
  appends a `reopened: <mechanism>` thread line and clears both fields. Nothing else
  reopens one (not `blocked -> in-progress`, not the sender). The sender may still
  cancel, with a reason. A pending block reopens as before, with no `--reopen`, and
  `--reopen` / `reopen` on anything but a dead route's `blocked -> accepted` is an error
  (also without a status change).
- **The human** may leave a dead route by any transition (`accepted`, `in-progress`,
  `open`, `cancelled`, ...), giving a `--reason` (or `--reopen`) as the record: it clears
  both fields, and a move to `accepted` writes it as the `reopened:` line. (`board-sync` exempts the human's move when the
  event's sender is a configured human login or the new last thread entry is `human`'s; see
  `docs/github-board.md`.)
- In a campaign, an approach object's `blocked_by` / `reopen_if` are the same fields
  with the same rules.

**Blocking bookkeeping.** When a ticket enters `blocked` with a ticket id in
`waiting_on`, the server adds this ticket's id to that ticket's `blocks`. When the
awaited ticket closes, `session_start` lists the blocked tickets it frees; they are
not auto-resumed.

**Execution.** Nothing runs on its own. `/<role>:inbox` takes, in this order, the
receiver's `in-progress` tickets (unfinished work is resumed before anything new
starts), the relay parents ready for their return leg (5.2; a released one whose child is back
included), then its `open` and
`accepted` tickets, ordered by priority, then agenda position, then id. Blocked
tickets are never taken except a return leg (a ticket carrying both `blocked_by` and
`reopen_if` is a dead route and is never taken, return leg or not). It handles at most `budget.itemsPerRun` (at most 3) of them, serially, and after
each one the ticket must be `delivered`, `blocked` with its reason, or `rejected`
(`inbox.py --check T-NNNN`); an unfinished ticket is reported, not redispatched, and no
other ticket is taken while it is unfinished. When the checkpoint finds the ticket
finished (`delivered` or `closed`, `rejected` or `cancelled`; not `blocked`) on the
workspace's own board, it runs the academy's `academy/scripts/ship.py --workspace
<root> checkpoint --ticket T-NNNN --role <role> --only <repos>` (in the workspace root,
90 s timeout; the workspace's `scripts/ship.py` is a one-line shim onto it, kept for the
allowlist) to commit and push the ticket's work on its branch (`docs/branching.md`).
The repos are the instance's home submodule, `board` (the workspace's `board/`
directory, whose paths alone are committed in the workspace repository), and `library`
for the Expert (`board` alone, said on stderr, when the home is not a submodule); under `--only` no other repo is touched and a dirty repo still on
`main` is refused, not moved. What the role wrote in another role's home while it worked
the ticket (the touch ledger, `docs/branching.md`) is passed as `--touched SUB:PATH`, and
only those paths are committed there. Skipped when that script is absent, when workspace.json
says `"shipCheckpoint": false`, or when the session (`$CLAUDE_PROJECT_DIR`, else the cwd)
is outside the workspace root or in a worktree under it (a `.claude/worktrees` path
segment); one stderr line then gives the command to run by hand, always with the same
`--only` (the unscoped manual run is for the session that owns the checkout). Never
fatal: anything that goes wrong is one warning line on stderr, and the exit code is
`--check`'s, unchanged. **Unpushed work holds delivery back** (#101): after the checkpoint,
`--check` of a `delivered` or `closed` ticket looks in every checked-out submodule and the
superproject for a local branch whose name names the ticket (`t-1673`, `t1673`, `T-1673`
as a word of the name; never `main`) with commits on no remote-tracking branch, or a
linked worktree on such a branch with uncommitted changes. If there is one, the status
line reads `T-NNNN: unfinished (delivered, unpushed); work of T-NNNN is not on a remote`,
one line per branch says how to push it (`py scripts/ship.py push <sub> --repo
<worktree>`), and the exit is 3: the ticket is not reported delivered until that work is
pushed and `--check` is run again. `"unpushedCheck": false` in workspace.json switches
this off. **A delivery needs its artefact**: see "Delivery artefacts and `partial`" in section 4 above. Selection, ordering, return legs and the
checkpoint live once, in the academy library (`inbox_core` in `academy_common`); each
role's `scripts/inbox.py` is a thin wrapper and `scripts/routes.py` its routing table.
`--n N` (alias `--limit`) lowers the count, `--all` lists without taking,
`--campaign <target>` (and `--cowork <slug>`, the same way, for a cowork's tickets;
the shared state mechanics are `academy/lib/workplan.py`) lists only tickets carrying
`campaign: <target>` and lifts the cap of 3 on its own (a campaign has its own caps; `--n` still lowers it). An in-progress ticket
of the instance outside the campaign is not listed but is reported in `unfinished` (and as
`outside_campaign` in `--json`): resume it first. `/academy:inbox` runs every instance in turn
(Author, Expert, Researcher, Scientist) under one cap. The budget
is the run's, not the ticket's (since 2026-11-14): each route's cost in agent runs is
declared in `workflows/inbox.js`, the run counts what it spends against `runs` (default 12;
36 for the loop), and a ticket whose route does not fit what is left waits for the next run
and is reported as deferred. A ticket is never blocked for budget; one whose route costs
more than `big` (8) agent runs needs the human's word once (`approve`). Each agent runs on the model of its
agent file (never above the home's `budget.maxModel`); a ticket's `budget.max_model`
is an advisory note from the sender, not a gate, and so is its `budget.runs`.

## 5. Permissions

`academy/permissions.json` is authoritative. Here is a summary:

- **The human may call everything.** A call with no `agent_type` is the human.
- **An agent** must be in `roster`. For a gated write tool, it must be in the tool's
  expanded `allow` list and not in its `deny` list (deny wins). `@all`, `@producers`,
  `@readonly` and the other groups expand from `groups`. Read tools are open to all.
- **The grader rule.** The `readonly` group holds the graders plus `explainer` and
  `clerk`. It may call no write tool. A grader's verdict reaches the files through a
  SubagentStop hook, which calls the library directly and not the MCP server.
- **Enforcement.** The PreToolUse hook `mcp_write_gate` checks
  `may_call(perms, tool, bare_name)` and records the caller (section 1). The server
  re-checks `may_call` against the recorded caller, then the substance: parties,
  transitions, field ownership, namespace, statuses and grounds.

### 5.1 The ticket chain

`academy/permissions.json` `tickets.edges` is the source of truth (the chain, `maxHops`,
the liaisons per direction, `exempt`); the tables below summarise it.

**The rule.** The chain is `[author, expert, researcher, scientist]`. A ticket from S
to R, filed by agent A, is allowed iff one of:

1. S or R is `human`;
2. S and R have the same role (self-tickets, and researcher to researcher across
   domains);
3. the roles of S and R are adjacent in the chain **and** A is on the liaison list of
   the direction role(S) -> role(R);
4. the ticket is clerical and exempt.

Roles, not instances, are compared. A refusal names the neighbour to file to instead
and its relay for that direction. Replies and deliveries on the same ticket,
`packets_create`, thread appends and re-routing `to` (human-only) create no new edge
and are not checked. A request that must cross a middle plugin carries `final_to`, and
the middle plugin's relay forwards it one hop.

**Liaisons per direction** (agents that may file across it; `main` is the main session
filing as its instance):

| Direction | Liaisons | Carries |
|---|---|---|
| author -> expert | `main`, `math-writer`, `notation-auditor`, `figure-maker` | verify, cite, referee, litwatch, notation, and `research` |
| expert -> author | `librarian`, `review-chair`, `research-intake`, `paper-liaison` | `note`, repair questions on `paper:` claims, forwarded questions and results |
| expert -> researcher | `research-intake`, `review-chair` | the prepared `research` ticket with its research block; prove/repair after a review |
| researcher -> expert | `main`, `lead-researcher`, `prover`, `lit-request` | verify, cite, literature asks; forwarded lab cite asks |
| researcher -> scientist | `main`, `lead-researcher`, `experiment-spec` | exact experiment and test specs |
| scientist -> researcher | `main`, `experimenter` | review-experiment, questions, results bearing on a claim |

**Relays.** The two middle roles each have two crossings, so there are four directional
relays. A relay checks, sharpens and forwards; it writes no mathematics, grades
nothing, uses no web and no shell, and makes one pass.

| Relay | Crossing |
|---|---|
| `expert:research-intake` | author -> (expert) -> researcher |
| `expert:paper-liaison` | researcher side -> (expert) -> author |
| `researcher:experiment-spec` | expert -> (researcher) -> scientist |
| `researcher:lit-request` | scientist -> (researcher) -> expert / author |

Their models are in the agent files' frontmatter.

**Recognising a relay ticket.** The check requires `to` to be a neighbour; `final_to`
may be any role further along the same direction. When a receiver's role is not
`final_to`, its inbox routes the ticket to the relay of the matching crossing, whatever
the kind. The relay fails fast (delivers back with the reason), or sharpens (a research
block or an experiment spec) and forwards a child ticket with `parent` = the received
ticket and `final_to` kept. Since 2026-10-31 the **inbox workflow**
(`academy/workflows/inbox.js`, docs/workflows.md) makes every move around that decision:
it starts the ticket, and after the relay returns it checks the child (its parent, its
sender, a receiver of the next role, the relay's kinds, `final_to`) before it sets the
received ticket `blocked`, `waiting_on` the child; a child that fails the check, or a
refused `tickets_create`, parks the ticket on the human. The relays have no
`tickets_update`. **The return leg**: once every awaited child is `delivered` or terminal
(and the parent waits on no `human`), the receiver's inbox takes the blocked parent again,
and the workflow, without the relay, closes a delivered child (acting as its sender),
moves the parent `blocked` -> `in-progress` -> `delivered` (`blocked -> delivered` is not
a transition), and writes a short result pointing at the child. A relay ticket that is not
blocked but whose child is back (released by hand to `accepted`, or left `in-progress`) is
taken for the same leg, from where it stands, never relayed again (#178): the inbox looks
for the children its instance filed under it toward `final_to` that are `delivered` or
`partial`, with none still out. A child already `closed` was concluded before (the relay
was reopened for more), so it does not count. A relay that answers with a child that is
already back is concluded at once, not blocked on it. A `research`
ticket to the Expert with no `final_to` reads as `final_to: researcher`.

**Hop limit.** A relay chain has at most `maxHops` (3) links. Only consecutive
ancestors that carry `final_to` count; an ordinary `parent` link is not a relay hop.
Only ancestors travelling the same way along the chain as the new ticket count (its
direction is from `from` toward `final_to`): a reply relayed back toward the origin
(T-1722, researcher → expert → author under an author → expert → researcher chain)
starts a fresh count. The cap is per same-direction run: any ancestor going the
other way resets it, so a `parent` chain of mixed directions is not capped in total
(an accepted trade-off). A relay within a relay going the same way can still exceed it:
a Researcher note with `final_to: author` filed with `parent` set to the Expert's
child to the Author of an earlier researcher → author relay (T-0961 under T-0808)
already sits under three relay links, and the check refuses the next hop. A new
request starts a fresh chain: file it with no `parent` and name the earlier ticket in
`refs`.

**Caller identity.** The MCP tool `tickets_create` is the enforced path: the server
knows the calling agent. The CLI identity (`board.py new --as <instance> --agent
<name>`) is self-declared, and without `--agent` it records `main`, so the CLI half of
the gate is advisory: it catches a wrong edge, not a wrong agent.

**Exempt** (clerical, not requests): claim-keeper `decision` tickets from
`claims_propose_status` (still checked to go to the keeper of the claim's namespace),
usage-analyst (files only to `human`), and concierge (files as `human` after the human
confirms).

## 6. Worked flows

### 6.1 Verify

1. `author@main` files a `verify` ticket to `expert@main`.
2. review-chair moves it `accepted`, then `in-progress`, and runs the two
   rigor-reviewer runs.
3. review-chair creates packet `P-NNNN` (kind `verification`), sets `packets`, then
   `result: "CONFIRMED x2; recolour proposed"`, then `delivered`.
4. The author's math-editor closes the ticket after the recolour lands.

### 6.2 Generalize from an experiment conclusion (Researcher)

1. `scientist@main` finishes an experiment. `/scientist:experiment` writes a report
   packet (kind `experiment-report`, with a mandatory `## Conclusion`), then files a
   `review-experiment` ticket to `researcher@alpha`.
2. The two experiment-reviewer runs land. claim-keeper attaches the verdicts, and
   the review ticket is delivered and closed.
3. Researcher opens a `generalize` ticket to itself, or the human asks through the
   desk: `refs: [lab:<claim>, P-<report>]`.
4. `/researcher:generalize` has `prover` read the report's `## Conclusion` and
   propose generalizations: a wider class, a relaxed hypothesis, the pattern behind
   the data, or the governing invariant. Each one is created with `claims_new` as a
   `conjectured` object, with `bears_on: [lab:<claim>]` and a falsifier (the smallest
   case where it could fail).
5. One `test` ticket per generalization goes to `scientist@main`:
   - `parent` is the generalize ticket;
   - `refs` are `[<ns>:<new id>, lab:<claim>]`;
   - `ask` is "test the falsifier first".

   Researcher also creates a packet of kind `generalization` listing them all.
6. A generalization that survives its test is proved through `/researcher:prove`. A
   generalization is never raised above `conjectured` by this flow.

### 6.3 Decision

A packet's decisions are answered by the human in `/academy:review`. The answers are
written into the packet (`docs/packet-template.md`), and one thread line goes into
the packet's ticket: `- <date> human: decision on P-NNNN D<k>: (<letter>) <option>`.

A **ruling** (an Expert's `decision` ticket to the human on the inputs of a review pass
whose two runs are CONFIRMED) is answered with `decisions.py record` (`/academy:decide`):
(a) union or (b) intersection of the two modulo lists, (c) re-run, (d) decline. The
record files the follow-up in the same step: a `decision` ticket from the human to the
claim-keeper's instance (`parent` the ruling; the claim, the chosen modulo, the pass's
two verdict files as `Grounds (JSON):`), or for (c) a `verify` ticket to the Expert;
the ruling gets a `keeper follow-up: T-NNNN` thread line and is delivered with it in its
result. A second record files nothing new and completes an interrupted one
(`academy/scripts/rulings.py`; #121 item 4). The lists are the decision table's reduced
ones when the pass holds `S-table.json`; a dependency-settler stop that leaves no status
(`S.json`: case 12, 11, or 7 with no existing result) offers only (c) and (d).

The follow-up's grounds name the ruling (`ruling: T-NNNN`), and the claim-keeper's server
applies it, after a disagreement and after a settler stop alike, only when the board holds it
as the human's: the ticket is an Expert's decision ticket to the human on this claim and on
the pass of these two runs, its last `human decision:` line is the human's own, and that line
takes a list ((a), (b), or an option of the ticket that accepts one). It must still be the
human's last word on the pass: a later `human decision:` wins, whatever it answers, on this
ticket or on another decision ticket on the same pass (two different ones of one day on two
tickets leave none). Any other line of theirs after the answer, or a cancelled follow-up, makes
it unusable until they answer clearly: asked again, they give the same answer, and
`decisions.py record <id> --choice <letter>` writes it once more on the delivered or closed
ticket (#203). It writes nothing while the first answer stands, and refuses another answer
(that takes a new ruling of the Expert's). When the follow-up was cancelled or rejected the
new answer needs `--force`, takes the ruling up again and files a new follow-up. An answer
given again after another ticket's of the same day says so in its line (`[after T-NNNN #<n>]`:
that ticket, its thread entries then), which is how the two are ordered. A session's or an
agent's line clears nothing, and an answers file run again is no new answer. The
status is `proved-modulo` the ruled list. Without it neither list is taken, the union included. A ruling
is on the pass it names: it does not carry through a later rewording of the statement.
A ruling whose ask carries its own lettered options is read by them (#125): `record
--choice <letter>` takes the ticket's own option, classified by keyword (re-run, accept,
wait, split, decline), and `--action <what>` names the answer by what it does (refused
when it disagrees with the letter). A re-run is filed even over an earlier ruling the
keeper acted on (its status stands until the new pass decides, noted in the thread);
another answer over such an earlier, different one (or over an unlettered `proceed` that
was acted on) needs `--force`; a wait or split files nothing; an own accept option takes
the list it names (`proved-modulo [..]` or plain `proved`), and one naming none is refused;
plain `proved` while both runs list inputs needs `--action intersection` or `--force`. An
own option the keyword reading cannot class is refused on a ruling until `--action` names it.
A decline is always recorded and rejects the ruling; it undoes nothing already done. The
listing reads a ruling's options with its body and a plain ticket's from its ask line,
as `record` does; a plain ticket still takes `proceed` / `decline`, except that a ticket
whose ask names alternatives (lettered, or unlettered: "Decide: drop the note, or a
literature lookup and a one-line remark") takes one of them or `decline`, never a bare
`proceed` (#86). The chosen alternative is stored on the ticket as `decision_choice`
(section 3), which the resuming agent reads.

### 6.4 A research request from the Author

1. The Author's main session (`/author:inbox` files as `main`) or an Author agent
   (math-writer, figure-maker) files a `research` ticket to the Expert with
   `final_to: researcher`.
2. The Expert's inbox sees that `final_to` is not the Expert and hands it to
   research-intake, which either fails fast (delivers back with the reason: not pinned
   down, already answered by the library, settled by a registry claim) or writes the
   research block (cards with pinpoints, related claims with statuses, known results,
   open literature gaps) into a child `research` ticket to the Researcher, and blocks
   the parent on it.
3. The Researcher's inbox routes the `research` child to lead-researcher, which does
   the work.
4. The delivery goes back up hop by hop: the Researcher delivers the child; the
   Expert's inbox takes the blocked parent for its return leg, and research-intake
   closes the child and delivers the parent to the Author; math-writer lands it.
   Literature results the Author should know arrive as `note` tickets.

### 6.5 An experiment for the paper

1. The Author files a `research` ticket to the Expert with `final_to: scientist`.
2. research-intake checks it and forwards a child ticket to the Researcher, keeping
   `final_to`.
3. The Researcher's experiment-spec fails fast (no claim named, or the lab already has
   the result) or writes the experiment spec in the lab's header vocabulary, and files
   it to the Scientist.
4. The result is delivered back the same way: Scientist -> Researcher -> Expert ->
   Author (three links, the `maxHops` limit).

## 7. Hooks of the base plugin

The base plugin's hooks (`academy/hooks/hooks.json`) enforce parts of this protocol
directly. Each script imports the vendored lib `scripts/_academy/`. The PreToolUse
guards on shell and edit calls (`script_path_guard`, `ship_guard`,
`generated_view_guard`, `decide_guard`, `explainer_write_guard`, `role_write_guard`;
`decide_guard` denies a subagent the `decisions.py` verbs that record the human's answer,
#86) are not registered
one by one: `pre_tool_use.py` is registered once per matcher group (`Bash|PowerShell`,
`Edit|Write|MultiEdit|NotebookEdit`) and calls each guard's `decide(event)` in one
process, in that order per tool, the first denial winning and a guard that raises
skipped (`references/scripts.md`). Each guard stays runnable as a script of its own.

### 7.1 Generated views

A generated view is a file written by a script from other records (plan section 6).
It is never edited by hand: the fix is to change the source and rerun the generator.

- **The marker** is the exact text `generated by academy`, matched case-insensitively.
  A file carries it when one of its **first 5 lines** contains it. Every generator
  writes it in the file's own comment syntax, followed by the generator and a
  do-not-edit note:
  - Markdown and HTML: `<!-- generated by academy: <generator>; do not edit -->`
  - Python, shell, YAML, TOML: `# generated by academy: <generator>; do not edit`
  - TeX: `% generated by academy: <generator>; do not edit`
- A format with no comment syntax (JSON) cannot carry the marker. It is protected by
  being listed in the home's `paths.views` (docs/config.md) instead.
- **`generated_view_guard`** (PreToolUse through `pre_tool_use`, `Edit|Write|MultiEdit`) denies the edit,
  for every caller including the human, when the target file carries the marker or
  lies in the session's home and matches that home's `paths.views`.

### 7.2 `session_start`

Silent outside an academy home. Inside one, it validates `academy.json` and its
agreement with `workspace.json`. It raises `.ids/next-ticket` and `.ids/next-packet`
to at least one past the highest id on disk, under the id lock; it never lowers them.
When the board is a git repository of its own it commits pending board changes
(section 2; `ACADEMY_BOARD_COMMIT=0` turns that off); a board that is a directory of
the workspace is never committed here. It then prints one line of additionalContext:

```
academy: <instance> — N open tickets to you, M packets awaiting <human name>[; freed: T-0003, ...][; config: <problems>]
```

- *N* counts the tickets in `board/<instance>/` with status `open`, `accepted` or
  `in-progress`.
- *M* counts the packets in `board/packets/*/` whose `state` is `open`.
- *freed* lists this instance's `blocked` tickets whose `waiting_on` names only
  tickets, all of them terminal. They are not resumed.

### 7.3 `mcp_write_gate` and `ticket_edit_check`

- **`mcp_write_gate`** (PreToolUse, matcher `mcp__.*academy.*`) denies a tool listed
  in permissions.json `tools` when `may_call` refuses the caller, and any call that
  carries the reserved `caller` argument. It stays silent otherwise, so Claude
  Code's own permission prompts still apply, and records the caller for the server
  (section 1). The human, and read tools, always pass. An agent outside the roster
  may read but not write. It reads its event as UTF-8 whatever the console codepage
  (section 1), so non-ASCII arguments get the same key as on the server.
- **`ticket_edit_check`** (PostToolUse, `Edit|Write|MultiEdit`) looks only at files
  under the board.
  - For a ticket, it reports `validate_ticket` problems, an `id` that differs from
    the file name, a `to` that differs from the folder, and a body whose `##`
    sections are not exactly `Ask`, `Result`, `Thread`.
  - For a packet, it reports `validate_packet` problems.
  - It then compares a ticket with its version at the board's git `HEAD`. The thread
    must be append-only, for everyone. For an agent, it also reports every changed
    field or section the caller's party does not own, and every transition the
    caller may not make, including a `rejected`/`cancelled`/returned transition with
    no new thread line. `updated` is not checked.
  - A direct agent edit to the board is always reported, because agents change the
    board only through the MCP tools.
  - Findings are fed back to the model as a PostToolUse `block`.
