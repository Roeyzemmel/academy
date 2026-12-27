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
6. **Statuses are small and honest.** One mark next to each statement, in plain words; a
   tap leads to its row in the provenance. Ids, tickets, passes, hashes, paths and the
   history of reviews appear only there, in the fold at the end.
7. **Examples run through it.** One small surface, group or number that the reader meets
   in the first sections and sees again in the figures.

**Style.** The files the bundle lists in `style`, in that order: `writing-style.md` (all
of it applies; the rules that bite here are 4, 6, 7, 8, 12, 13, 15 and 17), then the
paper's own `style.md`, whose notation wins. A notebook's symbols are translated into the
paper's; the provenance says which. Short declarative sentences, no sentence that begins
with a symbol, no spoiler, nothing said twice.

## The file

One JSON object. A text field is a string or a list of lines (joined with newlines).
Prose is Markdown with `$...$` and `$$...$$`; `###` is a heading inside a section.

| key | what |
|---|---|
| `title`, `lead` | a short title (not the record's); one paragraph that says the result in words |
| `hero` | the opening figure (a `figure` block) |
| `sections` | `{"heading", "key", "outline", "appendix", "blocks"}`; the first is the introduction; `outline` is one sentence that continues "Section 3 …"; appendices (`"appendix": true`) stand last |
| `glossary` | `{"key", "term", "text"}`: shown on hover wherever the prose says `[[?key]]` |
| `references` | `{"key", "text"}`; our own paper is one of them, with the date of the build its numbers come from (`numbers_from` in the bundle) |
| `provenance` | Markdown: how the page differs from the record (notation, shortened or rearranged proofs), what was reviewed |
| `macros` | KaTeX macros, added to the bundle's |
| `statements` | the statuses of the `bib:` ids the page shows, as before |

**Blocks**, in reading order:

| block | fields |
|---|---|
| `{"text": …}`, `{"idea": …}` | prose; an idea gets the heading *The idea* |
| `{"figure": key, …}` | `caption`, `alt`, `draw`, `controls` (below) |
| `{"statement": key, …}` | `type` (Theorem, Lemma, Definition, Example, …), `title`, `text`, `uses` (keys, and `"@P\|Lemma 4.28"` for a citation), `standard` (textbook facts used), `proof`; `main: true` for a main result; `quoted: "[[@P\|Lemma 4.16]]"` for a cited one; `short` for the diagram when the title has mathematics; `shown` (one line: how the proof shown differs) and `note` (for the provenance) |
| `{"proof_of": key, "text": …}` | a proof away from its statement: in the text (a main theorem) or in an appendix |

**Where a statement's status comes from** (never from the writer):

- `"id": "s1:GEO-1"`: its record. The subject itself is stated once with its `id`.
- `"part_of": "s1:GEO-1", "step": "step 3"`: a step of that record's proof, stated as the
  recorded proof states it. It inherits the record's status.
- neither: the page's own; it says `"status": "not reviewed"`.

A definition, an example or a question needs none. The renderer names a statement by its
status: what is not `proved` is a "Claimed lemma", a "Conjecture" or a "Refuted claim",
also where the prose refers to it. In prose of your own keep to the same: no "we prove",
no "it follows", of what is not proved.

**References in prose**: `[[#key]]` a statement, figure or section of the page ("Lemma
2.1"), `[[#key:2]]` its item 2, `[[@P|Lemma 4.16]]` a citation, `[[?key|words]]` a word with
its definition on hover, `[[ns:id|words]]` a record that is not on the page, with its mark.
Never type a number.

## Figures

A figure is code that draws it from its data: `"draw"` is the body of a function of `D`
and `v`, called when the page opens and again at every change of a control. **Compute
every position from the mathematics** (a lattice, a gluing, a formula); never place by
eye, and say in the caption when a picture is a schema. What it returns is the line under
the picture: one sentence on what is seen now, with `$...$`.

`controls`, each a value `v.name`: `{"name", "label", "range": [lo, hi], "step", "value"}`
(a slider) · `{"name", "label", "choice": [...], "labels": [...]}` (buttons) · `{"name",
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

A statement with no status, or with one of the writer's own; a statement with neither a
proof nor a source, or quoted and proved; a use, or a reference outside the introduction,
of what is stated later; a proof that cites what `uses` does not list; a claim's page whose
first section has no main result, or that never states its subject; an appendix before a
section of the text; a text that speaks of "the figure" in a section with none; a figure
without `draw`, `alt` or `caption`; a key that is unknown or used twice; a ticket or packet
id outside `provenance`. It notes, and does not refuse, a section that proves something
before it gives an idea and a figure, and a statement nothing uses.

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
  "controls": [{"name": "t", "label": "tilt", "range": [0, 10], "value": 3}],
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
    "controls": [{"name": "x", "label": "$p$", "range": [1, 9], "value": 2}],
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
