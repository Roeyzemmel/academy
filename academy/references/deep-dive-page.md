# The deep-dive page: an interactive paper

What the `explainer` writes and `render_packets.py --deep-dive` renders (academy #186).
The human, 2026-12-26, on the page this format was drawn from ("Slopes of
non-illumination", `paper:thm:torus-cover-slopes`): "The interactive deep dive seems very
good! Let's stick to it […] I wish for it to have a math paper structure with figures and
interactivity […] extract some of the claims to an appendix, use more claims from our own
paper (cited only), and explicitly state dependecies and avoid forward dependencies as in
the style rules." On the page before it: "have more figures and intuition […] rather then
a dump of statuses full of metadata that I cannot comprehand".

## What makes a page good

1. **A reader can follow the argument from the page alone.** This is the test before
   publishing. The proofs are there, folded, at the level of a graduate reader.
2. **A picture first.** The page opens with one figure that shows the result in its
   simplest case, and moves. Every step then opens with *The idea* (two to four sentences,
   no symbols that are not needed) and a figure; the statement and its proof come after.
3. **The order of a paper.** The introduction states the question, the main result, where
   it stands (what is new, what is known), and how the proof goes. Then the setting, then
   one idea per section, definitions before use, each statement after what it uses. Routine
   proofs and side results go to an appendix.
4. **What is known is cited.** A statement of our own paper or notebook, or of the
   literature, is quoted with its number and no proof. Prove on the page only what the
   subject's own proof proves.
5. **Dependencies are stated once**, in `uses`. The line "Uses" under each statement and
   the diagram "What rests on what" are drawn from it.
6. **Statuses are small and honest.** No page shows a statement as better established than
   the registry says, whatever this file contains. One mark next to each statement, in plain
   words; a tap leads to its row in the provenance. Ids, tickets, passes, hashes, paths and the
   history of reviews appear only there, in the fold at the end.
7. **Examples run through it.** One small surface, group or number that the reader meets
   in the first sections and sees again in the figures.

**Style.** The files the bundle lists in `style`, in that order: `writing-style.md` (all
of it applies; the rules that bite here are 4, 6, 7, 8, 12, 13, 15 and 17), then the
paper's own `style.md`, whose notation wins. A notebook's symbols are translated into the
paper's; the provenance says which. Short declarative sentences, no sentence that begins
with a symbol, no spoiler, nothing said twice.

## The file

One JSON object, with these fields and no others. A text field is a string or a list of
lines (joined with newlines). Prose is Markdown with `$...$` and `$$...$$`; `###` is a
heading inside a section. HTML is shown as text. A key is a word of letters, digits, `-`
and `_`.

| key | what |
|---|---|
| `title`, `lead` | a short title (not the record's); one paragraph that says the result in words |
| `hero` | the opening figure (a `figure` block) |
| `sections` | `{"heading", "key", "outline", "appendix", "blocks"}`; the first is the introduction; `outline` is one sentence that continues "Section 3 …"; appendices (`"appendix": true`) stand last |
| `glossary` | `{"key", "term", "text"}`: shown on hover wherever the prose says `[[?key]]` |
| `references` | `{"key", "text"}`; our own paper is one of them, with the date of the build its numbers come from (`numbers_from` in the bundle) |
| `provenance` | Markdown: how the page differs from the record (notation, shortened or rearranged proofs), what was reviewed |
| `macros` | KaTeX macros, `{"\\name": "TeX"}`; where the bundle has the same name, the bundle's counts |
| `statements` | the `bib:` ids the page shows: `{"id", "title", "status"}`. The status is read from the bundle's card; yours can only lower it |

**Blocks**, in reading order:

| block | fields |
|---|---|
| `{"text": …}`, `{"idea": …}` | prose; an idea gets the heading *The idea* |
| `{"figure": key, …}` | `caption`, `alt`, `draw`, `controls` (below) |
| `{"statement": key, …}` | `type` (Theorem, Proposition, Lemma, Corollary, Claim, Conjecture, Fact, Observation, Statement; Remark, Example, Construction; Definition, Notation, Setting, Convention, Question, Problem), `title`, `text`, `uses` (keys, and `"@P\|Lemma 4.28"` for a citation), `standard` (textbook facts used), `proof`; `main: true` for a main result; `quoted: "[[@P\|Lemma 4.16]]"` for a cited one; `short` for the diagram when the title has mathematics; `shown` (one line: how the proof shown differs) and `note` (for the provenance) |
| `{"proof_of": key, "text": …}` | a proof away from its statement: in the text (a main theorem) or in an appendix |

**Where a statement's status comes from** (never from the writer):

- `"id": "s1:GEO-1"`: its record. On a claim's page `main` is the subject and nothing else;
  it is stated once with its `id`, or, when its record has `items`, by all of them
  (`"id": "s1:GEO-1#C2"`), each with its own status.
- `"part_of": "s1:GEO-1", "step": "step 3"`: a step of that record's recorded proof, named as
  the proof names it and stated no more strongly than there. It inherits the record's status
  and its open inputs.
- neither: the page's own; it says `"status": "not reviewed"`. A remark, an example or a
  construction without a record is marked so whether it says it or not. Only a definition, a
  notation or a question goes without a mark, so it must assert nothing.

The mark shows whenever the registry's word is not `proved`, whatever the `type`. The name
follows it: what is not proved is a "Claimed lemma", a "Conjecture" or a "Refuted claim",
also where the prose refers to it, and the text under it is a "Sketch", an "Attempt" or an
"Argument, not reviewed", without an end mark. A record reworded after its review
(`proved (stale)`) reads "proved, reworded since", and is no theorem. Under a refuted
statement stands no proof; the counterexample is a statement of its own.

**References in prose**: `[[#key]]` a statement, figure or section of the page ("Lemma
2.1"), `[[#key:2]]` its item 2, `[[@P|Lemma 4.16]]` a citation, `[[?key|words]]` a word with
its definition on hover, `[[ns:id|words]]` a record that is not on the page, with its mark.
Never type a number; the number of a cited statement stands inside its `[[@P|…]]`.

## Figures

A figure is code that draws it from its data: `"draw"` is the body of a function of `D`
and `v`, called when the page opens and again at every change of a control. **Compute
every position from the mathematics** (a lattice, a gluing, a formula); never place by
eye, and say in the caption when a picture is a schema. What it returns is the line under
the picture: one sentence on what is seen now, with `$...$`.

The code runs in a sandboxed frame of its own (`templates/deep-dive/figure.js`): it has `D`,
`v` and JavaScript, no page, no network, no libraries. What it draws is sent to the page as
shapes. Code that fails, or does not parse, leaves "This figure could not be drawn."

`controls`, each a value `v.name`: `{"name", "label", "range": [lo, hi], "step", "value"}`
(a slider; with `"over": 10` it shows `v.name/10`, the number the reader sees in the picture) · `{"name", "label", "choice": [...], "labels": [...]}` (buttons) · `{"name",
"steps": n}` (Back and Next, `v.name` from 0 to n−1: for stepping through a construction).

| call | draws |
|---|---|
| `D.plane(x0, x1, y0, y1, {pad})` | nothing: sets coordinates, y up, one scale. For panels: `D.size(w, h)` first, then `{left, top, width}` |
| `D.line(p, q, o)` `D.path(points, o)` `D.poly(points, o)` `D.arrow(p, q, o)` `D.circle(c, r, o)` | `o`: `color`, `fill`, `width`, `dash`, `opacity` |
| `D.dot(p, {color, r})` `D.ring(p, {color, r})` | a point, a ring about it (`r` in pixels) |
| `D.wrap(p, h, o)` | the segment from `p` with holonomy `h` on the unit torus, cut at the sides |
| `D.text(p, "*x*_{1}", {dx, dy, anchor, size, color, bold})` | a label; no `$` here |
| `D.frac(x)` `D.mod(a, n)` `D.gcd(a, b)` `D.tex(p, q)` | numbers; `tex` is the reduced fraction for `$...$` |

Colours: `1`, `2`, `3` for the objects followed through the page (the same object keeps
its colour), `'a'`, `'b'`, `'c'` for fills, `'muted'`, and nothing for ink. The width is
340 units and a phone shows it whole: few labels, no table, no running text. In JSON a
backslash of the code is `\\`, and of TeX inside a JavaScript string `\\\\`.

## What the renderer refuses

- **The form**: a field that is unknown, missing or of the wrong kind, named by its place
  (`sections[1].blocks[3].controls[0].range`); a key unknown or used twice; a figure without
  `draw`, `alt` or `caption`; a ticket or packet id outside `provenance`.
- **Status**: a statement with no status, or with one of the writer's own; a `main` that is not
  the subject; a subject not stated, or stated by some of its items only; a `part_of` whose
  record has no recorded proof, or whose step the proof does not have; a proof under a refuted
  statement; a theorem whose record is a definition; a record that changed since the bundle was
  gathered.
- **Order**: a use, or a reference outside the introduction, of what is stated later; a proof
  that cites what `uses` does not list; a statement with neither a proof nor a source, or with
  both; a claim's page with no main result in the first section; an appendix before a section
  of the text; a text that speaks of "the figure" in a section with none.
- **Prose**: a bold **Theorem** or **Lemma** outside a statement block; a number typed by hand
  ("Theorem 3.2", "Section 4"); "we prove", "is proved" when the subject is not (allowed in a
  sentence that cites whose proof it is, or that says "given" when the subject is proved but
  for its open inputs); a status word in a statement's title; `\def` and its like.

It notes, and does not refuse, a section that proves something before it gives an idea and a
figure, and a statement nothing uses. **What it cannot see is yours to keep**: whether a step
is stated as in the record, whether a definition asserts something, whether the prose says
more than the marks ("it follows", "hence always", "it is known").

## By kind

- **claim**: as above. A claim that is `open`, `sketch` or `conjectured` has the same page;
  the introduction says at once what is missing.
- **concept / definition**: the definition (quoted) as the first statement of section 2, the
  smallest example and the smallest non-example each with a figure, then what it is for.
- **paper**: its main results quoted from the cards, the idea of its proof, and what our
  statements take from it.
- **experiment**: the question, the class searched and what it cannot contain, the method on
  the validation case (a figure), the outcome as a figure from the result's data, what it
  does and does not show.
- **direction**: the questions as statements, what is known towards each, what was tried.

## A small example

```json
{"title": "Half of a square",
 "lead": "A segment that joins opposite sides of a square and passes through its centre cuts it into two equal halves.",
 "hero": {"figure": "cut", "alt": "A square cut by a segment through its centre",
  "caption": "The unit square and a segment through its centre $c$.",
  "controls": [{"name": "t", "label": "tilt", "range": [0, 10], "value": 3, "over": 10}],
  "draw": ["const t = v.t/10;", "D.plane(0, 1, 0, 1);",
   "D.poly([[0,0],[t,0],[1-t,1],[0,1]], {fill: 'b', color: 'none'});",
   "D.poly([[0,0],[1,0],[1,1],[0,1]]);", "D.line([t,0], [1-t,1], {color: 1, width: 3});",
   "D.dot([0.5,0.5]); D.text([0.5,0.5], '*c*', {dx: 14});",
   "return `The shaded half has area $\\\\tfrac12(${D.tex(v.t, 10)}+${D.tex(10-v.t, 10)})=\\\\tfrac12$.`;"]},
 "sections": [
  {"heading": "Introduction", "blocks": [
   {"text": "Which segments cut a square in half? We answer it for those through the centre."},
   {"statement": "half", "main": true, "id": "nb:SQ-1", "type": "Theorem", "title": "halves",
    "text": "A segment through the centre of a square that joins two opposite sides cuts it into two parts of equal area.",
    "uses": ["turn"]}]},
  {"key": "turn-section", "heading": "The half-turn", "outline": "turns one part onto the other.", "blocks": [
   {"idea": "The square looks the same after a half-turn about its centre, and so does the segment."},
   {"figure": "half-turn", "alt": "A point of the square and its image", "caption": "A point $p$ and its image $p'$.",
    "controls": [{"name": "x", "label": "$p$", "range": [1, 9], "value": 2, "over": 10}],
    "draw": ["const p = [v.x/10, 0.2], q = [1-p[0], 1-p[1]];", "D.plane(0, 1, 0, 1);",
     "D.poly([[0,0],[1,0],[1,1],[0,1]]);", "D.line(p, q, {color: 'muted', dash: true});",
     "D.dot([0.5,0.5]); D.dot(p, {color: 1}); D.dot(q, {color: 2});",
     "D.text(p, '*p*', {dy: -9, color: 1}); D.text(q, \"*p*'\", {dy: -9, color: 2});"]},
   {"statement": "turn", "part_of": "nb:SQ-1", "step": "step 1", "type": "Lemma", "title": "the half-turn",
    "text": "The half-turn about the centre exchanges the two parts.",
    "standard": ["a half-turn maps a line through its centre onto itself"],
    "proof": "The half-turn preserves the square and the line of the segment. It exchanges the two sides of this line, hence the two parts."},
   {"proof_of": "half", "text": "By [[#turn]] the parts are congruent, so they have the same area."}]}],
 "provenance": "The recorded proof is by coordinates; this one is its remark."}
```
