---
object: {{ref}}
attempt: {{n}}
by: {{by}}
date: {{date}}
outcome: in-progress
---

<!-- outcome: in-progress | complete | failed | superseded. A failed attempt is kept:
why it fails is knowledge. The object's `proof:` field points at the current attempt.
Add the frontmatter key `dependencies`: every registry id and bib:<key>#<pinpoint> the proof
relies on, the same items as "Inputs and their status", e.g.
  `[paper:lem:unfold, flat:GEO-2, bib:LMW16#Theorem 11]`; an empty list only for a
proof that uses no input (required: a complete attempt without the key, or with an input left
out of it, is not filed for review).
Add `form: steps` when ## Proof is written as a step tree (below); required for a composite
proof kept together and for a repair after a GAP whose blocking named no single step. -->

## Statement as attempted

## Strategy

<!-- the plan and the intuition: a few sentences; a fuller paragraph, with a sketch of the
figure, for a composite proof kept together (academy/references/writing-style.md, rules 8 and 10) -->

## Proof

<!-- as it would appear in the paper: deduction only, every inference with its reason,
intermediate results split out as their own claim objects (writing-style.md, rule 8).
Or, with `form: steps`, a step tree (the Researcher's references/notebook-editing.md, "Proof
attempts in the step form"; `registry.py steps <id>` checks it):
  **<1>1.** <one-sentence assertion>.  BY H1, nb:LEM-2#C1, bib:key#Theorem 3.
  **<1>2.** ASSUME <A>. PROVE <P>.
  BY <1>1. DEF nb:DEF-4.
  <a few lines; or sub-steps **<2>1.** ... ending in **<2>k.** QED.>
  **<1>3.** PROVE C2.  BY <1>2.
  **<1>4.** QED.  BY <1>1, <1>3.
BY cites hypotheses H<n>, earlier items C<n>, earlier steps in scope, ns:id[#C<n>],
bib:key#pinpoint, standard: <name>; DEF lists definitions only unfolded (never inputs).
A missing argument is the body GAP., listed under Gaps as "- [class] <1>4: ...".
Flat by default; a third level only after a line DEPTH: <why>. -->

## Inputs and their status

<!-- every result used, with its id and registry status, or its citation (bib:<key>#<pinpoint>);
each one also in the frontmatter's dependencies: -->

## Related statements

<!-- each related statement the brief listed: "used as input", or why not (a proved
statement that does the work is cited, never reproved) -->

## Gaps

<!-- each unproved step, marked, one item each, tagged with its class (#126):
  - [fix-known] a routine step, a missing citation, or the proof resting on an existing
    registry statement (open, sketch or proved-modulo: a dependency; name its id)
  - [fix-unclear] no route to close it is known
  - [needs-assumption] closing it needs a hypothesis the statement does not carry now
Only the last two call for a falsifier. In the step form each entry names its GAP step:
"- [fix-unclear] <1>4: ...". "None." when the proof is complete; a proof that is
complete modulo unreviewed inputs says so under Inputs, not here. -->

## Why it fails

<!-- failed attempts only -->
