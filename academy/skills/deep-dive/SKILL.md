---
name: deep-dive
description: 'Build an explainer page for any subject (concept, claim and proof, paper, experiment, direction) showing every statement''s status, published as a private artifact updated in place. Use for "explain X", "walk me through", "deep dive on".'
---

# Deep-dive

`$ARGUMENTS` is the subject: `<ns>:<id>` (a registry object), `bib:<key>[#pinpoint]`
(a paper), a result path or `file:<instance>/<path>` (an experiment),
`concept:<term>`, optionally followed by `--kind concept|claim|paper|experiment|direction`.
Scripts: `$S` as in `${CLAUDE_PLUGIN_ROOT}/references/scripts.md`. One subject per run
(`references/budget.md`).

1. **Id.** `ID=$(py $S/deep_dive_index.py id "<subject>")`. Board: `workspace.json`
   `board`.
2. **Gather** (read-only): `py $S/gather_deep_dive.py "<subject>" [--kind K] --out
   <board>/.render/$ID.bundle.json`. If its `notes` say the subject was not found,
   report that and stop. Then `py $S/render_packets.py --deep-dive
   <board>/.render/$ID.bundle.json --check`: exit 2 means that the bundle itself is refused
   (a record or an open input with no status), before anything is written for it. No page can
   repair that: report the refusals and stop, with no `explainer` run. The other `notes` (no
   paper home, no build, no library) go into the last line for the human.
3. **Explain.** Dispatch one `explainer` subagent with only: the bundle path, the
   output path `<board>/deep-dives/$ID.json`, the human's question or remarks if there are
   any, and on a re-run the path of the page as it stands (`<board>/deep-dives/$ID.html`),
   to keep what the human liked. It writes an interactive paper in the format of
   `${CLAUDE_PLUGIN_ROOT}/references/deep-dive-page.md` and returns a short report. On a
   limit error or an empty result, stop and report (no relaunch).
4. **Render.** `py $S/render_packets.py --deep-dive <board>/deep-dives/$ID.json --bundle
   <board>/.render/$ID.bundle.json --out <board>/deep-dives/$ID.html`. Exit 2 is a refusal:
   a statement with no status, a forward reference, a missing figure (the reference lists
   them all). `gather the bundle again` is not the writer's: repeat step 2 and render again.
   Send the refusals, word for word, with any `note:` lines, to one more
   `explainer` run on the same file. A second refusal is reported as it is; do not publish.
5. **Look at the page**, before anyone else does.
   - *In a browser*, when the machine has one (Chromium or Chrome, headless), at 1280 and
     at 390 pixels: every figure is drawn (none has `data-error`; `--dump-dom` with
     `--virtual-time-budget=20000` shows it),
     says what its caption says at both ends of its controls, and nothing runs off the
     side. Without a browser, say in the last line that the page was not looked at.
   - *As its reader*: the idea comes before the machinery, each step has its picture, and
     the argument can be followed without the record. A list of statuses is not a page.
   - *Against the record*: no statement stands above its registry status, in its label or
     in the prose; what the explainer reported as not reviewed is marked so.

   A defect goes to the explainer as in step 4, within the same one repair. What is still
   wrong after it is reported; a statement above its status is never published.
6. **Publish** `<board>/deep-dives/$ID.html` with the `Artifact` tool, private. If
   `py $S/deep_dive_index.py get $ID` prints a URL, publish to that URL (read it
   first when this conversation has not published it), so a re-run updates the same
   artifact. Otherwise publish new, with a short title and icon `book`.
7. **Record** `py $S/deep_dive_index.py set $ID --url <url> --kind <kind> --title
   "<title>" --subject "<subject>"`, then give the human the link and the explainer's
   one-line summary, including anything it could not find.

The explainer grades nothing and edits no home. A deep-dive is never evidence for a
status (`references/roster-rules.md`).
