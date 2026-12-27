"""render_packets.py -- the review dashboard and the deep-dive pages.

Usage:

    py render_packets.py [--board DIR] [--out FILE] [--all]
        Render every open packet on the board into ONE self-contained HTML file,
        grouped by instance, with the status legend (default out:
        <board>/.render/review.html). ``--all`` also shows decided packets.

    py render_packets.py --deep-dive BUNDLE.json [--kind K] [--templates DIR] [--out FILE]
        Render a deep-dive bundle (from gather_deep_dive.py, plus the explainer's
        prose ``sections``) through academy/templates/deep-dive/<kind>.html
        (default out: <board>/deep-dives/<slug of the subject>.html).
        Refused (exit 2, nothing written) when a statement has no status, a
        [[ns:id]] chip names an id the bundle gives no status, or a page in the paper
        form has a forward reference, a figure promised and not drawn, ...
        (check_deep_dive; the paper form is references/deep-dive-page.md, its code
        deep_dive_page.py). ``note:`` lines on stderr are for the writer; they refuse nothing.
        A page in the paper form needs ``--bundle GATHERED.json``, and is refused when the
        registry has changed since that was gathered. ``--check`` writes nothing: on a
        gathered bundle it says what would be refused whatever the explainer writes.

The pages follow the artifact page contract: no <html>/<head>/<body> of their own
(the publish skeleton adds them), a <title> first, colour tokens on :root with the
dark palette under prefers-color-scheme and [data-theme], a body background, a 16px
gutter and no horizontal page scroll. Mathematics in $...$ / $$...$$ is typeset by
KaTeX from cdn.jsdelivr.net/npm in MathML output mode, so no KaTeX stylesheet is
needed. A deep-dive page asks for that stylesheet (KATEX_CSS) and sets its mathematics in
HTML when it came, since Chromium's MathML draws no blackboard bold and no long overline.

Markdown is rendered by a small stdlib converter (headings, lists, paragraphs,
quotes, fenced code, simple tables, **bold**, *em*, `code`, links). In prose,
``[[ns:id]]`` becomes a chip carrying that statement's status, and ``T-NNNN`` /
``P-NNNN`` link to the packet on the same page when it is there.

Bundle format (all keys optional except ``subject``)::

    {"schema": 1, "kind": "claim|concept|paper|experiment|direction",
     "subject": "paper:lem:x", "title": "...", "generated": "YYYY-MM-DD",
     "object": {"id", "title", "status", "kind", "statement", "where", ...},
     "statements": [{"id", "title", "status", "statement", "where", "role", "depth"}],
     "sections": [{"heading": "...", "blocks": [...]}],        # the explainer's page
                 (or the older form {"heading", "markdown"}: prose with no numbering)
     "title", "lead", "hero", "glossary", "references", "provenance":  # the page's own
     "cards": [{"key", "pinpoint", "path", "text"}],
     "reviews": [{"path", "text"}],
     "reports": [{"packet", "title", "state", "status_proposed", "path", "text"}],
     "results": [{"path", "text"}],
     "notes": ["what the gatherer could not find"],
     "macros": {"\\\\R": "\\\\mathbb{R}"}}
"""

import argparse
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, HERE)

import academy_common as ac  # noqa: E402
import deep_dive_page as ddp  # noqa: E402

TEMPLATE_DIR = os.path.join(PLUGIN, "templates", "deep-dive")
DEEP_DIVE_KINDS = ("concept", "claim", "paper", "experiment", "direction")
KATEX_VERSION = "0.16.11"
KATEX_BASE = "https://cdn.jsdelivr.net/npm/katex@%s/dist" % KATEX_VERSION
#: the stylesheet the published page of 2026-12-26 (#186) loaded, same host and version
KATEX_CSS = "https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9/katex.min.css"

# ----------------------------------------------------------------------------
# Status vocabulary for badges
# ----------------------------------------------------------------------------

#: (status, css class, meaning) in legend order; one registry vocabulary
STATUS_LEGEND = (
    ("proved", "proved", "Established: two agreeing verdicts or {human}'s word (black in the draft)"),
    ("proved-modulo", "modulo", "Proved from inputs that are still open (see modulo)"),
    ("sketch", "sketch", "An argument exists but is not verified (blue in the draft)"),
    ("conjectured", "conj", "Believed, no proof (red in the draft)"),
    ("supported", "supported", "Computation supports it; never a proof"),
    ("open", "open", "Unsettled"),
    ("refuted", "refuted", "Shown false"),
    ("refuted-as-stated", "refuted", "False as stated; a variant may hold"),
)
STATUS_CLASS = {s: c for s, c, _ in STATUS_LEGEND}
#: older vocabularies still found in records, mapped for colour only (text kept)
LEGACY_STATUS = {"established": "proved", "disproved": "refuted",
                 "reduced": "proved-modulo", "not settled": "open", "partial": "open",
                 "conjectural": "conjectured", "cited": "cited"}


def status_class(status):
    if status is None or str(status).strip() == "":
        return "unknown"
    s = str(status).strip().lower()
    s = LEGACY_STATUS.get(s, s)
    if s == "cited":
        return "cited"
    if s.startswith("n/a"):
        return "na"
    return STATUS_CLASS.get(s, "other")


def badge(status, extra=""):
    """A status pill. A missing status is shown as such, never omitted."""
    text = "no status recorded" if status_class(status) == "unknown" else str(status)
    return '<span class="badge st-%s%s">%s</span>' % (
        status_class(status), (" " + extra) if extra else "", html.escape(text))


# ----------------------------------------------------------------------------
# A small Markdown renderer
# ----------------------------------------------------------------------------

class Ctx(object):
    """What inline rendering needs to know: statuses by id, anchors on the page."""

    def __init__(self, statuses=None, anchors=None, titles=None):
        self.statuses = dict(statuses or {})
        self.anchors = set(anchors or ())
        self.titles = dict(titles or {})
        self.page = None                    # a deep_dive_page.Page: its [[#key]] references
        self.heading = 0                    # the one level of every heading in a text


RE_MATH = re.compile(r"\$\$.+?\$\$|(?<![\\$])\$(?!\s)[^$\n]+?(?<![\s\\])\$", re.S)
RE_CODE = re.compile(r"`([^`\n]+)`")
RE_CHIP = re.compile(r"\[\[([^\]\s]+)\]\]")
RE_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
RE_BOLD = re.compile(r"\*\*(.+?)\*\*")
RE_EM = re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])")
RE_IDREF = re.compile(r"\b([TP]-\d{4,})\b")


def chip(ref, ctx):
    st = ctx.statuses.get(ref)
    title = ctx.titles.get(ref, "")
    return '<span class="chip" title="%s"><code class="nomath">%s</code>%s</span>' % (
        html.escape(title, quote=True), html.escape(ref), badge(st))


def inline(text, ctx=None):
    """Render one run of inline Markdown to HTML, leaving $...$ math intact."""
    ctx = ctx or Ctx()
    stash = []

    def keep(s):
        stash.append(s)
        return "\x00%d\x00" % (len(stash) - 1)

    text = RE_CODE.sub(lambda m: keep('<code>%s</code>' % html.escape(m.group(1))), text)
    if ctx.page:
        text = ctx.page.expand(text, keep, lambda t: inline(t, ctx))
    text = RE_CHIP.sub(lambda m: keep(chip(m.group(1), ctx)), text)
    text = RE_MATH.sub(lambda m: keep(html.escape(m.group(0), quote=False)), text)
    text = html.escape(text, quote=False)
    text = RE_LINK.sub(lambda m: keep('<a href="%s" target="_blank" rel="noopener">%s</a>'
                                      % (html.escape(m.group(2), quote=True), m.group(1))),
                       text)
    text = RE_BOLD.sub(r"<strong>\1</strong>", text)
    text = RE_EM.sub(r"<em>\1</em>", text)

    def idref(m):
        x = m.group(1)
        if x in ctx.anchors:
            return keep('<a class="ref" href="#%s">%s</a>' % (x, x))
        return keep('<span class="ref">%s</span>' % x)

    text = RE_IDREF.sub(idref, text)
    while "\x00" in text:
        text = re.sub(r"\x00(\d+)\x00", lambda m: stash[int(m.group(1))], text)
    return text


RE_ITEM = re.compile(r"^(\s*)(?:[-*]|\d+[.)])\s+(.*)$")
RE_HEAD = re.compile(r"^(#{1,6})\s+(.*)$")


def markdown(text, ctx=None, base_level=3):
    """Render a Markdown fragment. ``#`` maps to <h{base_level}>."""
    ctx = ctx or Ctx()
    lines = str(text or "").replace("\r\n", "\n").split("\n")
    out, i, n = [], 0, len(lines)
    while i < n:
        ln = lines[i]
        if not ln.strip():
            i += 1
            continue
        if ln.lstrip().startswith("```"):
            j = i + 1
            buf = []
            while j < n and not lines[j].lstrip().startswith("```"):
                buf.append(lines[j])
                j += 1
            out.append('<div class="scroll"><pre><code>%s</code></pre></div>'
                       % html.escape("\n".join(buf)))
            i = j + 1
            continue
        m = RE_HEAD.match(ln)
        if m:
            lvl = ctx.heading or min(6, base_level + len(m.group(1)) - 1)
            out.append("<h%d>%s</h%d>" % (lvl, inline(m.group(2).strip(), ctx), lvl))
            i += 1
            continue
        if ln.lstrip().startswith("|"):
            rows = []
            while i < n and lines[i].lstrip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.match(r"^:?-{2,}:?$", c) for c in cells if c):
                    rows.append(cells)
                i += 1
            if rows:
                head = "".join("<th>%s</th>" % inline(c, ctx) for c in rows[0])
                body = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % inline(c, ctx)
                                                        for c in r) for r in rows[1:])
                out.append('<div class="scroll"><table><thead><tr>%s</tr></thead>'
                           '<tbody>%s</tbody></table></div>' % (head, body))
            continue
        if ln.startswith(">"):
            buf = []
            while i < n and lines[i].startswith(">"):
                buf.append(lines[i][1:].lstrip())
                i += 1
            out.append("<blockquote>%s</blockquote>" % markdown("\n".join(buf), ctx,
                                                                base_level))
            continue
        m = RE_ITEM.match(ln)
        if m and len(m.group(1)) == 0:
            ordered = bool(re.match(r"^\s*\d", ln))
            items = []
            while i < n:
                cur = lines[i]
                mi = RE_ITEM.match(cur)
                if mi and len(mi.group(1)) == 0:
                    if bool(re.match(r"^\d", cur)) != ordered:
                        break                   # a list of the other type starts
                    items.append([mi.group(2)])
                elif cur.startswith("  ") and items:
                    items[-1].append(cur[2:])
                elif not cur.strip() and i + 1 < n and (lines[i + 1].startswith("  ")
                                                        or RE_ITEM.match(lines[i + 1])):
                    if RE_ITEM.match(lines[i + 1]) and not lines[i + 1].startswith(" "):
                        pass
                    elif items:
                        items[-1].append("")
                else:
                    break
                i += 1
            tag = "ol" if ordered else "ul"
            lis = []
            for it in items:
                first, rest = it[0], it[1:]
                if any(RE_ITEM.match(r) for r in rest) or any(not r.strip() for r in rest):
                    lis.append("<li>%s%s</li>" % (inline(first, ctx),
                                                  markdown("\n".join(rest), ctx, base_level)))
                else:
                    lis.append("<li>%s</li>" % inline(" ".join([first] + rest), ctx))
            out.append("<%s>%s</%s>" % (tag, "".join(lis), tag))
            continue
        buf = []
        while i < n and lines[i].strip() and not RE_HEAD.match(lines[i]) and \
                not (RE_ITEM.match(lines[i]) and not RE_ITEM.match(lines[i]).group(1)) and \
                not lines[i].lstrip().startswith(("```", "|")) and not lines[i].startswith(">"):
            buf.append(lines[i].strip())
            i += 1
        if not buf:            # an indented list item with nothing before it
            buf.append(lines[i].strip())
            i += 1
        out.append("<p>%s</p>" % inline(" ".join(buf), ctx))
    return "\n".join(out)


# ----------------------------------------------------------------------------
# Page chrome shared by the dashboard and the deep dives
# ----------------------------------------------------------------------------

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">\n'
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
         'family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:ital,wght@0,400;0,500;'
         '0,600;1,400&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;'
         '1,8..60,400&display=swap">')

CSS = r"""
:root {
  --bg: #f4f6f8; --surface: #ffffff; --surface-2: #eef1f5; --ink: #18202b;
  --muted: #5b6676; --line: #d8dde5; --accent: #255d80; --accent-weak: #e2ecf3;
  --warn: #9a5b00; --warn-weak: #fbf0dc;
  --st-proved: #18202b; --st-modulo: #475669; --st-sketch: #1f56c4;
  --st-conj: #b3261e; --st-supported: #23784a; --st-open: #69727f;
  --st-refuted: #74399a; --st-cited: #255d80; --st-unknown: #9a5b00; --st-other: #5b6676;
  --fig-1: #c2410c; --fig-2: #1d5fd1; --fig-3: #23784a;
  --fig-a: #e9ecf3; --fig-b: #c9cfdc; --fig-c: #a9b2c4;
  --sans: "IBM Plex Sans", "Segoe UI", system-ui, -apple-system, sans-serif;
  --serif: "Source Serif 4", "Cambria", Georgia, serif;
  --mono: "IBM Plex Mono", ui-monospace, "Cascadia Mono", Consolas, monospace;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    color-scheme: dark;
    --bg: #10151c; --surface: #18202a; --surface-2: #1e2733; --ink: #e5e9ef;
    --muted: #9aa5b4; --line: #2d3744; --accent: #86b8d6; --accent-weak: #1d2f3c;
    --warn: #e4b35a; --warn-weak: #33291a;
    --st-proved: #e5e9ef; --st-modulo: #b3c0d0; --st-sketch: #8db2ff;
    --st-conj: #ff8f85; --st-supported: #7fd3a1; --st-open: #a3abb7;
    --st-refuted: #cfa6ec; --st-cited: #86b8d6; --st-unknown: #e4b35a; --st-other: #9aa5b4;
    --fig-1: #ff8f52; --fig-2: #6ea8ff; --fig-3: #7fd3a1;
    --fig-a: #232c3a; --fig-b: #3a475b; --fig-c: #556379;
  }
}
:root[data-theme="dark"] {
  color-scheme: dark;
  --bg: #10151c; --surface: #18202a; --surface-2: #1e2733; --ink: #e5e9ef;
  --muted: #9aa5b4; --line: #2d3744; --accent: #86b8d6; --accent-weak: #1d2f3c;
  --warn: #e4b35a; --warn-weak: #33291a;
  --st-proved: #e5e9ef; --st-modulo: #b3c0d0; --st-sketch: #8db2ff;
  --st-conj: #ff8f85; --st-supported: #7fd3a1; --st-open: #a3abb7;
  --st-refuted: #cfa6ec; --st-cited: #86b8d6; --st-unknown: #e4b35a; --st-other: #9aa5b4;
  --fig-1: #ff8f52; --fig-2: #6ea8ff; --fig-3: #7fd3a1;
  --fig-a: #232c3a; --fig-b: #3a475b; --fig-c: #556379;
}
* { box-sizing: border-box; }
.page, .group, .packet, .decisions, .decision, .stmts, .stmt, .subject, .dd-section, .card,
.prose, .masthead { grid-template-columns: minmax(0, 1fr); }
.page *, .page { min-width: 0; }
body {
  margin: 0; background: var(--bg); color: var(--ink); font: 15px/1.55 var(--sans);
  padding-inline: 16px; padding-block: 24px 48px; overflow-wrap: anywhere;
}
.page { max-width: 58rem; margin-inline: auto; display: grid; gap: 28px; }
h1, h2, h3, h4, h5 { text-wrap: balance; line-height: 1.25; margin: 0; }
h1 { font-size: 1.75rem; font-weight: 600; letter-spacing: -0.01em; }
h2 { font-size: 1.2rem; font-weight: 600; }
h3 { font-size: 1.05rem; font-weight: 600; }
h4, h5 { font-size: 0.95rem; font-weight: 600; }
p, ul, ol, blockquote { margin: 0; }
.prose { display: grid; gap: 10px; max-width: 68ch; }
.prose ul, .prose ol { padding-left: 1.3em; display: grid; gap: 4px; }
.serif, .statement { font-family: var(--serif); font-size: 1.02rem; }
a { color: var(--accent); }
a:focus-visible, summary:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
code, .mono { font-family: var(--mono); font-size: 0.86em; }
.scroll { overflow-x: auto; max-width: 100%; }
pre { margin: 0; padding: 10px 12px; background: var(--surface-2); border-radius: 6px;
      font: 0.82rem/1.5 var(--mono); }
table { border-collapse: collapse; font-size: 0.9rem; }
th, td { border: 1px solid var(--line); padding: 4px 8px; text-align: left; vertical-align: top; }
blockquote { border-left: 3px solid var(--line); padding-left: 12px; color: var(--muted); }
.eyebrow { font: 500 0.72rem/1.2 var(--mono); letter-spacing: 0.08em; text-transform: uppercase;
           color: var(--muted); }
.muted { color: var(--muted); }
.masthead { display: grid; gap: 8px; }
.counts { display: flex; flex-wrap: wrap; gap: 8px 20px; font-variant-numeric: tabular-nums;
          color: var(--muted); }
.counts strong { color: var(--ink); font-size: 1.1rem; }
.badge { display: inline-block; font: 500 0.72rem/1.3 var(--mono); padding: 1px 7px;
         border-radius: 999px; border: 1px solid currentColor; white-space: nowrap;
         background: color-mix(in srgb, currentColor 9%, transparent); vertical-align: 0.1em; }
.st-proved { color: var(--st-proved); } .st-modulo { color: var(--st-modulo); border-style: dashed; }
.st-sketch { color: var(--st-sketch); } .st-conj { color: var(--st-conj); }
.st-supported { color: var(--st-supported); } .st-open { color: var(--st-open); }
.st-refuted { color: var(--st-refuted); } .st-cited { color: var(--st-cited); }
.st-unknown { color: var(--st-unknown); border-style: dotted; } .st-other { color: var(--st-other); }
.st-na { color: var(--st-other); border-style: dashed; }
.pill { display: inline-block; font: 500 0.72rem/1.3 var(--mono); padding: 1px 7px;
        border-radius: 4px; background: var(--surface-2); color: var(--muted); }
.pill.warn { background: var(--warn-weak); color: var(--warn); }
.pill.accent { background: var(--accent-weak); color: var(--accent); }
.chip { display: inline-flex; gap: 5px; align-items: baseline; flex-wrap: wrap; }
.ref { font-family: var(--mono); font-size: 0.86em; }
.legend { background: var(--surface); border: 1px solid var(--line); border-radius: 8px;
          padding: 12px 14px; }
.legend summary { cursor: pointer; font-weight: 600; }
.legend dl { display: grid; grid-template-columns: max-content 1fr; gap: 6px 12px;
             margin: 10px 0 0; font-size: 0.88rem; }
.legend dd { margin: 0; color: var(--muted); }
.group { display: grid; gap: 14px; }
.group-head { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap;
              border-bottom: 1px solid var(--line); padding-bottom: 6px; }
.packet { background: var(--surface); border: 1px solid var(--line); border-radius: 8px;
          padding: 16px; display: grid; gap: 12px; scroll-margin-top: 16px; }
.packet:target { border-color: var(--accent); }
.packet-top { display: flex; flex-wrap: wrap; gap: 6px 8px; align-items: center; }
.packet-top .id { font: 600 0.85rem var(--mono); margin-right: 4px; }
.meta { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 0.84rem; color: var(--muted); }
.meta b { font-weight: 500; color: var(--ink); }
.transition { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; font-size: 0.85rem; }
.decisions { display: grid; gap: 10px; }
.decision { border: 1px solid var(--line); border-radius: 6px; padding: 10px 12px;
            display: grid; gap: 6px; background: var(--bg); }
.decision.pending { border-left: 3px solid var(--warn); }
.decision ol { list-style: none; padding: 0; margin: 0; display: grid; gap: 3px; }
.decision li.rec { font-weight: 500; }
.decision .letter { font-family: var(--mono); color: var(--muted); margin-right: 6px; }
.decision .reco { font-size: 0.88rem; color: var(--muted); }
.pick { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-top: 6px; }
.pick button { font: inherit; padding: 2px 10px; border: 1px solid var(--line); border-radius: 4px;
  background: transparent; color: inherit; cursor: pointer; }
.pick button:disabled { opacity: 0.5; cursor: default; }
.pick .note { font: inherit; flex: 1 1 12em; min-width: 0; padding: 2px 6px; border: 1px solid var(--line);
  border-radius: 4px; background: transparent; color: inherit; }
.pick .mine { font-size: 0.88rem; color: var(--muted); }
.pick .inputs { flex-basis: 100%; margin: 0; padding-left: 1.2em; font-size: 0.88rem; }
.live { font-size: 0.9rem; color: var(--muted); }
.answer { font-size: 0.88rem; }
details.more > summary { cursor: pointer; font-size: 0.88rem; color: var(--muted); }
details.more[open] > summary { margin-bottom: 8px; }
.problems { background: var(--warn-weak); color: var(--warn); border-radius: 6px;
            padding: 8px 10px; font-size: 0.85rem; }
.source { font: 0.75rem var(--mono); color: var(--muted); }
.empty { color: var(--muted); font-style: italic; }
.stmts { display: grid; gap: 10px; }
.stmt { background: var(--surface); border: 1px solid var(--line); border-radius: 8px;
        padding: 12px 14px; display: grid; gap: 6px; }
.stmt-head { display: flex; flex-wrap: wrap; gap: 6px 10px; align-items: baseline; }
.stmt-head .id { font: 500 0.82rem var(--mono); }
.stmt[data-depth="2"] { margin-left: 16px; } .stmt[data-depth="3"] { margin-left: 32px; }
.stmt[data-depth="4"], .stmt[data-depth="5"], .stmt[data-depth="6"] { margin-left: 48px; }
.subject { background: var(--surface); border: 1px solid var(--line); border-radius: 10px;
           padding: 18px; display: grid; gap: 10px; }
.subject > .stmt { border: 0; padding: 0; background: none; }
.dd-section { display: grid; gap: 12px; }
.card { border-left: 3px solid var(--accent); padding: 6px 12px; display: grid; gap: 6px;
        background: var(--surface); border-radius: 0 6px 6px 0; }
.card pre { white-space: pre-wrap; }
@media (max-width: 480px) {
  body { font-size: 14px; }
  h1 { font-size: 1.4rem; }
  .packet, .stmt, .subject { padding: 12px; }
  .stmt[data-depth] { margin-left: 0; }
}
@media (prefers-reduced-motion: reduce) { * { scroll-behavior: auto !important; } }
"""


#: with KATEX_CSS in force (probed, not assumed) use KaTeX's HTML; a comma or a full stop
#: moves into the last box of its formula, so no line begins with it
KATEX_HTML_JS = (
    '    var probe = document.createElement("span");\n'
    '    probe.className = "katex-mathml"; probe.textContent = "x";\n'
    '    var box = document.createElement("span"); box.className = "katex"; box.appendChild(probe);\n'
    '    document.body.appendChild(box);\n'
    '    if (getComputedStyle(probe).position === "absolute") opts.output = "htmlAndMathml";\n'
    '    document.body.removeChild(box);\n')
KATEX_JOIN_JS = (
    '    Array.prototype.forEach.call(el.querySelectorAll(".katex"), function (k) {\n'
    '      var n = k.parentNode.nextSibling, b = k.querySelectorAll(".base"), m, s;\n'
    '      m = b.length && n && n.nodeType === 3 && /^[,.;:?!)]+/.exec(n.data);\n'
    '      if (!m || k.parentNode.className === "katex-display") return;\n'
    '      s = document.createElement("span"); s.className = "punct"; s.textContent = m[0];\n'
    '      b[b.length - 1].appendChild(s); n.data = n.data.slice(m[0].length);\n'
    '    });\n')


def katex_block(macros=None, css=False):
    opts = {
        "delimiters": [{"left": "$$", "right": "$$", "display": True},
                       {"left": "$", "right": "$", "display": False},
                       {"left": "\\(", "right": "\\)", "display": False},
                       {"left": "\\[", "right": "\\]", "display": True}],
        "output": "mathml", "throwOnError": False, "ignoredClasses": ["nomath"],
        "macros": dict(macros or {}),
    }
    if css:
        opts["maxSize"] = 20                # em: no \\rule over the page
    return (
        ('<link rel="stylesheet" href="%s">\n' % KATEX_CSS if css else "") +
        '<script defer src="%s/katex.min.js"></script>\n'
        '<script defer src="%s/contrib/auto-render.min.js"></script>\n'
        '<script>(function () {\n'
        '  var done = false;\n'
        '  window.__typeset = function (el) {\n'
        '    if (!window.renderMathInElement) return;\n'
        '    var opts = %s;\n'
        '%s'
        '    try { renderMathInElement(el, opts); }\n'
        '    catch (e) { window.__katexError = String(e); }\n'
        '%s'
        '  };\n'
        '  function typeset() {\n'
        '    if (done || !window.renderMathInElement) return;\n'
        '    done = true;\n'
        '    window.__typeset(document.body);\n'
        '  }\n'
        '  document.addEventListener("DOMContentLoaded", typeset);\n'
        '  window.addEventListener("load", typeset);\n'
        '})();</script>' % (KATEX_BASE, KATEX_BASE, ddp.script_json(opts),
                           KATEX_HTML_JS if css else "", KATEX_JOIN_JS if css else "")
    )


#: KaTeX refuses to typeset in quirks mode, so the local file needs a doctype. When the
#: page is published as an artifact the skeleton supplies its own; this stray doctype
#: and these metas then land in <body>, where the HTML parser ignores them.
PREAMBLE = ('<!doctype html>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, '
            'viewport-fit=cover">\n')


def head(title, macros=None, css=""):
    return "%s<title>%s</title>\n%s\n<style>%s%s</style>\n%s\n" % (
        PREAMBLE, html.escape(title), FONTS, CSS, css, katex_block(macros, bool(css)))


def legend_html(open_=False):
    who = ac.human_name()
    rows = "".join("<dt>%s</dt><dd>%s</dd>" % (badge(s), html.escape(m.replace("{human}", who)))
                   for s, _c, m in STATUS_LEGEND)
    rows += "<dt>%s</dt><dd>%s</dd>" % (badge("cited"), "A published result, quoted from "
                                        "its source")
    rows += "<dt>%s</dt><dd>%s</dd>" % (badge("n/a — definition"), "A definition (or an "
                                        "example, a direction): a kind with no status")
    rows += "<dt>%s</dt><dd>%s</dd>" % (badge(None), "The record carries no status; treat "
                                        "it as unsettled")
    return ('<details class="legend"%s><summary>Status legend</summary><dl>%s</dl>'
            '</details>' % (" open" if open_ else "", rows))


# ----------------------------------------------------------------------------
# The dashboard
# ----------------------------------------------------------------------------

def _sections(body):
    out, cur, order = {}, None, []
    for ln in body.replace("\r\n", "\n").split("\n"):
        if ln.startswith("## "):
            cur = ln[3:].strip()
            out.setdefault(cur, [])
            order.append(cur)
        elif cur is not None:
            out[cur].append(ln)
    return order, {k: "\n".join(v).strip() for k, v in out.items()}


STANDARD = ("Summary", "Produced", "Established vs assumed", "Evidence",
            "Decisions needed", "Machine notes", "Decision")


def _decisions_html(body, ctx, pid=None, interactive=False):
    asked, answers = ac.packet_decisions(body), ac.packet_answers(body)
    if not asked:
        if 0 in answers:
            return '<p class="answer">Acknowledged %s.</p>' % html.escape(answers[0][1])
        return ('<div class="decision pending"><p>Informational; nothing to decide. '
                'Acknowledge with <code>D0: ack</code>.</p></div>')
    parts = []
    for k in sorted(asked):
        d = asked[k]
        rec = (d["recommendation"] or "")
        rec_letter = re.match(r"^\(([a-d])\)", rec)
        rec_letter = rec_letter.group(1) if rec_letter else None
        opts = "".join('<li class="%s"><span class="letter">(%s)</span>%s</li>' % (
            "rec" if L == rec_letter else "", L, inline(t, ctx))
            for L, t in sorted(d["options"].items()))
        ans = answers.get(k)
        if ans:
            choice, date, who, note = ans
            text = choice
            m = re.match(r"^\(([a-d])\)$", choice)
            if m and m.group(1) in d["options"]:
                text = "%s %s" % (choice, d["options"][m.group(1)])
            ans_html = '<p class="answer"><span class="pill accent">answered %s</span> %s%s</p>' % (
                html.escape(date), inline(text, ctx),
                (" &middot; " + inline(note, ctx)) if note else "")
        else:
            ans_html = '<p class="answer"><span class="pill warn">awaiting your answer</span></p>'
            if interactive and pid:
                ans_html += pick_html(pid, k, sorted(d["options"]))
        parts.append(
            '<div class="decision%s"><h4>D%d. %s</h4><ol>%s</ol>'
            '<p class="reco">Recommendation: %s</p>%s</div>' % (
                "" if ans else " pending", k, inline(d["question"], ctx), opts,
                inline(rec, ctx), ans_html))
    return '<div class="decisions">%s</div>' % "".join(parts)


def decision_key(pid, k):
    """The shared-store field of decision ``k`` of packet ``pid`` (``P-0123_D1``)."""
    return "%s_D%d" % (pid, k)


def pick_html(pid, k, letters):
    """The recording controls of one pending decision (interactive dashboard): an option
    button per letter, a note, and the place where the coauthors' input is listed. They
    stay disabled until the page's shared store answers (``LIVE_SCRIPT``)."""
    key = html.escape(decision_key(pid, k), quote=True)
    buttons = "".join('<button type="button" data-option="%s" disabled>(%s)</button>'
                      % (L, L) for L in letters)
    return ('<div class="pick" data-key="%s">%s'
            '<input type="text" class="note" placeholder="note (optional)" disabled>'
            '<span class="mine" aria-live="polite"></span>'
            '<ul class="inputs"></ul></div>' % (key, buttons))


#: the interactive dashboard's script (/academy:review, 2026-10-31): the owner's choice is
#: written to owner-decisions/main (only the owner may write it, so it is the one the next
#: /academy:review applies through packets_decide); anyone else's to input/<their id>
#: (written only by them; shown here with their name, recorded as input, never applied).
#: Without the store (a plain browser, a viewer who is signed out) the page stays the
#: read-only dashboard and says to answer in /academy:review.
LIVE_SCRIPT = r"""<script>(function () {
  var picks = Array.prototype.slice.call(document.querySelectorAll('.pick'));
  var line = document.getElementById('live-status');
  function say(t) { if (line) line.textContent = t; }
  if (!picks.length) return;
  if (!window.claude || !window.claude.use) { say('Recording is not available in this view: answer in /academy:review.'); return; }
  var timer = setTimeout(function () { say('Recording is not available in this view: answer in /academy:review.'); }, 10000);
  Promise.all([window.claude.use('db'), window.claude.use('user')]).then(function (r) {
    clearTimeout(timer);
    var db = r[0], user = r[1];
    if (!db || !user) { say('Recording is not available in this view: answer in /academy:review.'); return; }
    Promise.all([user.isOwner(), user.id()]).then(function (who) {
      var owner = who[0], me = who[1];
      if (!owner && !me) { say('Sign in to record input.'); return; }
      var mine = owner ? db.doc('owner-decisions/main') : db.doc('input/' + me);
      say(owner ? 'Your choices are recorded here and applied by the next /academy:review.'
                : 'Your input is recorded here for the author; it is shown to them, not applied.');
      var busy = false, current = {};
      mine.onSnapshot(function (snap) {
        current = (snap.exists && snap.data()) || {};
        picks.forEach(function (p) {
          var v = current[p.dataset.key];
          p.querySelector('.mine').textContent = v ? ('recorded: (' + v.option + ')' + (v.note ? ' ' + v.note : '') + (v.applied ? ' - applied' : '')) : '';
        });
      }, function () { say('The shared store stopped answering; reload the page.'); });
      picks.forEach(function (p) {
        var note = p.querySelector('.note');
        note.disabled = false;
        Array.prototype.forEach.call(p.querySelectorAll('button'), function (b) {
          b.disabled = false;
          b.addEventListener('click', function () {
            if (busy) return;
            busy = true;
            var patch = {};
            patch[p.dataset.key] = { option: b.dataset.option, note: note.value.trim().slice(0, 500),
                                     at: new Date().toISOString() };
            mine.get().then(function (snap) { return snap.exists ? mine.update(patch) : mine.set(patch); })
              .catch(function (e) { say('Not recorded (' + ((e && e.code) || 'error') + '): answer in /academy:review.'); })
              .then(function () { busy = false; });
          });
        });
      });
      if (!owner) return;
      db.collection('input').onSnapshot(function (qs) {
        var rows = (qs && qs.docs) || [];
        var ids = rows.map(function (d) { return d.id; });
        user.profiles(ids).then(function (ps) {
          picks.forEach(function (p) {
            var ul = p.querySelector('.inputs');
            ul.textContent = '';
            rows.forEach(function (d) {
              var v = (d.data() || {})[p.dataset.key];
              if (!v) return;
              var li = document.createElement('li');
              var nm = (ps && ps[d.id] && ps[d.id].name) || 'A coauthor';
              li.textContent = nm + ': (' + v.option + ')' + (v.note ? ' ' + v.note : '');
              ul.appendChild(li);
            });
          });
        });
      }, function () {});
    });
  });
})();</script>"""

#: the declaration /academy:review publishes the interactive dashboard with
LIVE_CAPABILITIES = {
    "db": {"rules": [
        {"path": "owner-decisions", "read": "view", "write": "owner"},
        {"path": "input", "read": "view", "write": "owner"},
        {"path": "input/{self}", "read": "view", "write": "interact"}]},
    "user": {"scopes": ["profile"]},
}


def packet_html(path, meta, body, ctx, board=None, interactive=False):
    order, secs = _sections(body)
    pid = str(meta.get("packet", "P-????"))
    asked, answers = ac.packet_decisions(body), ac.packet_answers(body)
    pending = [k for k in asked if k not in answers]
    top = ['<span class="id">%s</span>' % html.escape(pid),
           '<span class="pill">%s</span>' % html.escape(str(meta.get("kind", "other"))),
           '<span class="pill%s">%s</span>' % (" accent" if meta.get("state") == "open" else "",
                                               html.escape(str(meta.get("state", "?"))))]
    if pending:
        top.append('<span class="pill warn">%d decision%s pending</span>' % (
            len(pending), "" if len(pending) == 1 else "s"))
    metas = []
    for key, label in (("by", "by"), ("ticket", "ticket"), ("agenda", "agenda"),
                       ("created", "created")):
        if meta.get(key):
            metas.append("<span>%s <b>%s</b></span>" % (label, inline(str(meta[key]), ctx)))
    subj = meta.get("subject") or []
    if subj:
        metas.append("<span>subject %s</span>" % " ".join(
            '<code class="nomath">%s</code>' % html.escape(str(s)) for s in subj))
    trans = ""
    if meta.get("status_before") or meta.get("status_proposed"):
        trans = ('<div class="transition"><span class="muted">status</span> %s '
                 '<span aria-hidden="true">&rarr;</span><span class="muted">proposed</span> %s'
                 '</div>' % (badge(meta.get("status_before")), badge(meta.get("status_proposed"))))
    probs = ac.validate_packet(meta, body)
    parts = [
        '<article class="packet" id="%s">' % html.escape(pid, quote=True),
        '<div class="packet-top">%s</div>' % "".join(top),
        "<h3>%s</h3>" % inline(str(meta.get("title", "")), ctx),
        '<div class="meta">%s</div>' % "".join(metas), trans,
    ]
    if secs.get("Summary"):
        parts.append('<div class="prose">%s</div>' % markdown(secs["Summary"], ctx, 4))
    if secs.get("Established vs assumed"):
        parts.append('<div class="prose"><h4>Established vs assumed</h4>%s</div>'
                     % markdown(secs["Established vs assumed"], ctx, 5))
    parts.append(_decisions_html(body, ctx, pid, interactive))
    for name in ["Produced", "Evidence"] + [s for s in order if s not in STANDARD] + \
            ["Machine notes"]:
        if secs.get(name):
            parts.append('<details class="more"><summary>%s</summary><div class="prose">%s'
                         '</div></details>' % (html.escape(name),
                                               markdown(secs[name], ctx, 5)))
    if probs:
        parts.append('<div class="problems">Packet format: %s</div>'
                     % html.escape("; ".join(probs)))
    rel = path
    if board:
        try:
            rel = os.path.relpath(path, board).replace("\\", "/")
        except ValueError:
            pass
    parts.append('<div class="source">board/%s</div>' % html.escape(rel))
    parts.append("</article>")
    return "\n".join(p for p in parts if p)


def _read(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def collect_packets(board, include_decided=False):
    """[(path, meta, body)] of the packets to show, open ones only by default."""
    root = os.path.join(board, "packets")
    out = []
    if not os.path.isdir(root):
        return out
    rx = re.compile(r"^P-\d{4,}(?:-.*)?\.md$")
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for f in sorted(filenames):
            if not rx.match(f):
                continue
            p = os.path.join(dirpath, f)
            try:
                meta, body = ac.read_frontmatter(_read(p))
            except (ac.FrontmatterError, OSError, UnicodeDecodeError) as e:
                meta, body = {"packet": f[:6], "title": f, "state": "open",
                              "instance": os.path.basename(dirpath)}, \
                    "## Summary\n\nUnreadable packet: %s\n" % e
            if meta.get("state", "open") != "open" and not include_decided:
                continue
            out.append((p, meta, body))
    return out


def registry_statuses(workspace):
    """({id: status}, {id: title}) over the workspace's registries, for [[id]] chips.

    Read-only; returns empty maps when there is no workspace or a registry is absent.
    """
    if not workspace:
        return {}, {}
    try:
        import gather_deep_dive as gd
        index = gd.load_index(workspace)
    except Exception:           # a broken record must not stop the dashboard
        return {}, {}
    st, ti = {}, {}
    for rid, rec in index.items():
        if rid.startswith("alias:"):
            continue
        st[rid] = rec["meta"].get("status")
        ti[rid] = str(rec["meta"].get("title") or "")
    return st, ti


def _instance_order(workspace):
    return list((workspace or {}).get("instances", {}).keys())


def render_dashboard(board, workspace=None, include_decided=False, date=None,
                     interactive=False):
    """The whole dashboard as one HTML string."""
    items = collect_packets(board, include_decided)
    statuses, titles = registry_statuses(workspace)
    ctx = Ctx(statuses, anchors=[str(m.get("packet")) for _p, m, _b in items], titles=titles)
    groups = {}
    for p, m, b in items:
        inst = str(m.get("instance") or os.path.basename(os.path.dirname(p)))
        groups.setdefault(inst, []).append((p, m, b))
    order = [i for i in _instance_order(workspace) if i in groups] + \
        sorted(i for i in groups if i not in _instance_order(workspace))
    n_pending = sum(len([k for k in ac.packet_decisions(b) if k not in ac.packet_answers(b)])
                    for _p, _m, b in items)
    counts = ['<span><strong>%d</strong> open packet%s</span>' % (
        len(items), "" if len(items) == 1 else "s"),
        '<span><strong>%d</strong> decision%s awaiting you</span>' % (
            n_pending, "" if n_pending == 1 else "s")]
    counts += ['<span>%s <strong>%d</strong></span>' % (html.escape(i), len(groups[i]))
               for i in order]
    body = ['<main class="page">',
            '<header class="masthead"><div class="eyebrow">Academy board &middot; %s</div>'
            '<h1>Review desk</h1><div class="counts">%s</div></header>' % (
                html.escape(date or ac.today()), "".join(counts)),
            legend_html()]
    if interactive:
        body.append('<p class="live" id="live-status" aria-live="polite">Connecting to the '
                    'decision store&hellip;</p>')
    if not items:
        body.append('<p class="empty">No open packets. Nothing needs a decision.</p>')
    for inst in order:
        body.append('<section class="group" id="%s"><div class="group-head"><h2>%s</h2>'
                    '<span class="muted">%d packet%s</span></div>' % (
                        html.escape(inst, quote=True), html.escape(inst), len(groups[inst]),
                        "" if len(groups[inst]) == 1 else "s"))
        for p, m, b in groups[inst]:
            body.append(packet_html(p, m, b, ctx, board, interactive))
        body.append("</section>")
    body.append('<footer class="source">Generated by academy/scripts/render_packets.py from '
                '%s. Answer in /academy:review or under ## Decision in the packet file.'
                '</footer></main>' % html.escape(board.replace("\\", "/")))
    if interactive:
        body.append(LIVE_SCRIPT)
    return head("Academy Review Desk") + "\n".join(body) + "\n"


# ----------------------------------------------------------------------------
# Deep dives
# ----------------------------------------------------------------------------

ROLE_HEADINGS = {
    "dependency": "What it rests on",
    "modulo": "Open inputs (modulo)",
    "rests_on": "What rests on it",
    "bears_on": "Claims this bears on",
    "evidence_for": "Evidence from computation",
    "member": "Questions and claims in this direction",
    "example": "Examples",
    "related": "Related statements",
    "cites": "Our statements citing it",
    "bears_on_subject": "Statements that bear on it",
    "definition": "Definitions",
    "named": "Named in the record or in its proof",
}


def statement_html(s, ctx):
    sid = str(s.get("id", ""))
    head_ = ['<span class="id">%s</span>' % html.escape(sid), badge(s.get("status"))]
    if s.get("kind"):
        head_.append('<span class="pill">%s</span>' % html.escape(str(s["kind"])))
    if s.get("title") and s.get("title") != sid:
        head_.append('<span>%s</span>' % inline(str(s["title"]), ctx))
    parts = ['<div class="stmt" data-depth="%d" id="%s">' % (
        int(s.get("depth") or 1), html.escape("s-" + re.sub(r"[^A-Za-z0-9_-]", "-", sid),
                                              quote=True)),
        '<div class="stmt-head">%s</div>' % "".join(head_)]
    if s.get("statement"):
        parts.append('<div class="statement prose">%s</div>' % markdown(s["statement"], ctx, 5))
    if s.get("modulo"):
        parts.append('<div class="meta">modulo %s</div>' % " ".join(
            chip(m, ctx) for m in s["modulo"]))
    if s.get("items_used"):                 # an input names one item of this record (#180)
        parts.append('<div class="meta">used here: %s</div>' % " ".join(
            chip("%s#%s" % (sid, k), ctx) for k in s["items_used"]))
    if s.get("where"):
        parts.append('<div class="source">%s</div>' % html.escape(str(s["where"])))
    parts.append("</div>")
    return "".join(parts)


def _section(heading, inner, cls="dd-section", level=2):
    if not inner:
        return ""
    return '<section class="%s"><h%d>%s</h%d>%s</section>' % (cls, level, html.escape(heading),
                                                              level, inner)


def _text_block(items, ctx, kind):
    out = []
    for it in items or []:
        label = it.get("packet") or it.get("key") or it.get("path") or ""
        extra = ""
        if kind == "card":
            extra = badge("cited")
            if it.get("pinpoint"):
                label = "%s#%s" % (label, it["pinpoint"])
        elif kind == "report":
            # a report proposes a status only sometimes; otherwise say what it is (its
            # packet kind), not "no status recorded"
            if it.get("status_proposed"):
                extra = badge(it["status_proposed"])
            elif it.get("kind"):
                extra = '<span class="pill">%s</span>' % html.escape(str(it["kind"]))
            if it.get("title"):
                label = "%s %s" % (label, it["title"])
        text = str(it.get("text") or "")
        if kind in ("result",) or it.get("raw"):
            content = '<div class="scroll"><pre><code class="nomath">%s</code></pre></div>' % \
                html.escape(text)
        else:
            content = '<div class="prose">%s</div>' % markdown(text, ctx, 4)
        src = it.get("path") if it.get("path") and it.get("path") != label else ""
        out.append('<div class="card"><div class="stmt-head"><span class="id">%s</span>%s</div>'
                   '%s%s</div>' % (html.escape(str(label)), extra, content,
                                   ('<div class="source">%s</div>' % html.escape(src))
                                   if src else ""))
    return "".join(out)


def deep_dive_blocks(bundle):
    """The placeholder values for a deep-dive template."""
    stmts = list(bundle.get("statements") or [])
    obj = dict(bundle.get("object") or {})
    subject = str(bundle.get("subject") or obj.get("id") or "")
    if obj and not any(s.get("id") == obj.get("id") for s in stmts):
        stmts.insert(0, dict(obj, role="subject"))
    statuses = dict(_input_statuses(bundle), **{
        str(s.get("id")): s.get("status") for s in stmts if s.get("id")})
    for s in stmts:
        statuses.update(_item_statuses(s))
    titles = {str(s.get("id")): str(s.get("title") or "") for s in stmts if s.get("id")}
    ctx = Ctx(statuses, titles=titles)
    title = str(bundle.get("title") or obj.get("title") or subject)
    kind = str(bundle.get("kind") or "claim")
    if ddp.is_page(bundle):
        ctx.heading = 5                     # the records' texts stand deep in the provenance
    blocks = {
        "title": html.escape(title),
        "title_inline": inline(title, ctx),
        "subject_id": html.escape(subject),
        "kind": html.escape(kind),
        "generated": html.escape(str(bundle.get("generated") or ac.today())),
        "head": head(title, bundle.get("macros")),
        "legend": legend_html(),
    }
    subj = next((s for s in stmts if s.get("role") == "subject"), obj or None)
    blocks["subject_status"] = badge((subj or {}).get("status")) if subj is not None else \
        badge("cited") if kind == "paper" else badge(None)
    blocks["subject"] = ('<div class="subject">%s</div>' % statement_html(subj, ctx)) \
        if subj else ""
    blocks["sections"] = "".join(
        '<section class="dd-section"><h2>%s</h2><div class="prose serif">%s</div></section>'
        % (inline(str(s.get("heading", "")), ctx), markdown(s.get("markdown", ""), ctx, 3))
        for s in bundle.get("sections") or [])
    by_role = {}
    for s in stmts:
        if s.get("role") == "subject":
            continue
        by_role.setdefault(s.get("role") or "related", []).append(s)
    for role, items in by_role.items():
        blocks["statements:" + role] = '<div class="stmts">%s</div>' % "".join(
            statement_html(s, ctx) for s in items)
    blocks["cards"] = _text_block(bundle.get("cards"), ctx, "card")
    blocks["reviews"] = _text_block(bundle.get("reviews"), ctx, "review")
    blocks["reports"] = _text_block(bundle.get("reports"), ctx, "report")
    blocks["results"] = _text_block(bundle.get("results"), ctx, "result")
    notes = bundle.get("notes") or []
    blocks["notes"] = ('<div class="prose"><ul>%s</ul></div>' % "".join(
        "<li>%s</li>" % inline(str(n), ctx) for n in notes)) if notes else ""
    blocks["_roles"] = sorted(by_role)
    if ddp.is_page(bundle):
        _paper_blocks(blocks, bundle, kind, statuses, titles, ctx)
    return blocks


def _paper_blocks(blocks, bundle, kind, statuses, titles, ctx):
    """The values of the paper form (templates/deep-dive/page.html)."""
    def asset(name):
        return _read(os.path.join(TEMPLATE_DIR, name))

    page = ddp.Page(dict(bundle, kind=kind), statuses, titles)
    pctx = Ctx(statuses, titles=titles)
    pctx.page, pctx.heading = page, 3
    blocks["head"] = head(str(bundle.get("title") or blocks["subject_id"]), bundle.get("macros"),
                          asset("page.css"))
    blocks.update(page.blocks(lambda t: inline(t, pctx), lambda t: markdown(t, pctx, 3),
                              asset("figure.js")))
    blocks["script"] = '<div id="tip" role="tooltip" hidden></div>\n%s\n<script>%s</script>' % (
        blocks["script"], asset("page.js"))
    # the paper states the subject itself; its record, verbatim, is provenance
    blocks["record_subject"] = blocks.pop("subject")
    # a claim's inputs bring the cards of a dozen sources: show those the page cites
    cards = list(bundle.get("cards") or [])
    left = [c for c in cards if kind != "paper" and not page.cites(c.get("key"))]
    blocks["cards"] = _text_block([c for c in cards if c not in left], ctx, "card") + (
        "<p>Gathered and not cited here: %s.</p>" % html.escape(", ".join(
            sorted({str(c.get("key")) for c in left}))) if left else "")


RE_PLACEHOLDER = re.compile(r"\{\{\s*([a-z_]+)(?::([a-z_]+))?(?:\|([^}]*))?\s*\}\}")


def fill_template(template, blocks, level=2):
    """Substitute ``{{name}}``, ``{{name|Heading}}`` and ``{{statements:role|Heading}}``.

    With a heading, a non-empty value is wrapped in a titled <section> and an empty
    one disappears. ``{{statements:rest|Heading}}`` collects every role the template
    did not name explicitly. ``level`` is the level of those headings.
    """
    named = set(m.group(2) for m in RE_PLACEHOLDER.finditer(template)
                if m.group(1) == "statements" and m.group(2) and m.group(2) != "rest")

    def sub(m):
        name, arg, heading = m.group(1), m.group(2), m.group(3)
        if name == "statements":
            if arg == "rest":
                parts = []
                for role in blocks.get("_roles", []):
                    if role not in named:
                        parts.append(_section(ROLE_HEADINGS.get(role, role.replace("_", " ")
                                                                .capitalize()),
                                              blocks.get("statements:" + role, ""),
                                              level=level))
                return "".join(parts)
            val = blocks.get("statements:%s" % arg, "")
            heading = heading or ROLE_HEADINGS.get(arg, arg)
        else:
            val = blocks.get(name, "")
        if heading is not None and heading != "":
            return _section(heading, val, level=3 if name == "notes" and level > 3 else level)
        return val

    return RE_PLACEHOLDER.sub(sub, template)


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            for s in _strings(v):
                yield s
    elif isinstance(value, (list, tuple)):
        for v in value:
            for s in _strings(v):
                yield s


def merge_sections(written, gathered_path=None):
    """The bundle to render: the gathered bundle at ``gathered_path`` with the explainer's
    page (and nothing else of ``written``) laid over it; ``written`` as it is when no
    gathered bundle is given (the older form, a file holding the whole bundle).

    The explainer used to write the gathered bundle back with its sections added; a
    bundle of a large statement is over the Read tool's limit (266 KB, 26k tokens: 3
    failures 2026-11-07), and copying it out by hand could change it. It now writes
    only its page: ``sections``, ``deep_dive_page.PAGE_KEYS`` and ``macros`` (the gathered
    macros win: the paper's notation). Statuses are never the writer's (#186): a
    ``subject``, an ``object`` or a registry statement of the file is not read. With
    ``"statements"`` it names the citations it shows (``{"id": "bib:KEY#Thm2.1", "title":
    ...}``, for ``bib:`` ids the bundle gives no status); the status is what the bundle's
    card says (``deep_dive_page.cite_status``). A ``status`` in the entry can only lower
    that; one that is no citation status, or an entry for any other id, is refused."""
    if not isinstance(written, dict):
        raise ac.AcademyError("the deep-dive file must hold a JSON object")
    if not isinstance(written.get("sections") or [], list):
        raise ac.AcademyError("sections must be a list")
    if not gathered_path:
        return written
    with open(gathered_path, "r", encoding="utf-8") as fh:
        gathered = json.load(fh)
    if not isinstance(gathered, dict):
        raise ac.AcademyError("%s is not a gathered bundle" % gathered_path)
    out = dict(gathered, sections=written.get("sections") or [])
    out.update((k, written[k]) for k in ddp.PAGE_KEYS if written.get(k))
    if written.get("macros"):
        if not isinstance(written["macros"], dict):
            raise ac.AcademyError("macros must be an object: {\"\\\\name\": \"its TeX\"}")
        out["macros"] = dict(written["macros"], **(gathered.get("macros") or {}))
    extra = written.get("statements") or []
    if not isinstance(extra, list):
        raise ac.AcademyError("statements must be a list of {\"id\": \"bib:KEY#Thm2.1\", ...}")
    if extra:
        have = {str(s.get("id")) for s in (gathered.get("statements") or []) if s.get("status")}
        stmts, bad = list(gathered.get("statements") or []), []
        for s in extra:
            sid = str((s or {}).get("id") or "") if isinstance(s, dict) else ""
            if written.get("subject") and (not sid.startswith("bib:") or sid in have):
                continue                    # a whole bundle written back: the gathered one wins
            if not sid.startswith("bib:") or sid in have or not s.get("status") \
                    or not ddp.RE_CITED.match(str(s["status"])):
                bad.append(sid or "(no id)")
                continue
            read = min([ddp.cite_status(sid, gathered.get("cards"))]
                       + [v for k, v in _input_statuses(gathered).items() if k == sid],
                       key=ddp.cite_rank)
            status = str(s["status"])
            if ddp.cite_rank(status) > ddp.cite_rank(read):
                status = read
            stmts = [x for x in stmts if str(x.get("id")) != sid]
            stmts.append({"id": sid, "title": str(s.get("title") or sid), "status": status,
                          "role": "input"})
        if bad:
            raise ac.AcademyError(
                "the deep-dive file may name only citations (a bib: id with a status such as "
                "\"cited (card verified, match)\") the gathered bundle gives no status; "
                "refused: %s" % ", ".join(bad))
        out["statements"] = stmts
    return out


def _input_statuses(bundle):
    """``{input: status}`` the gatherer read of the ``bib:`` inputs and of the items whose
    record is not on the page (``gather_deep_dive.mark_inputs``, #197)."""
    got = bundle.get("inputs")
    return {str(k): v["status"] for k, v in got.items() if isinstance(v, dict) and v.get("status")} \
        if isinstance(got, dict) else {}


def _item_statuses(s):
    """``{id#key: status}`` of a statement's ``items`` (a structured record): an input may
    name one of them (``modulo: [GEO-140#C1]``, #180)."""
    items = s.get("items")
    return {"%s#%s" % (s.get("id"), k): st for k, st in items.items() if st} \
        if isinstance(items, dict) else {}


def check_deep_dive(bundle, kind=None):
    """Problems that forbid publishing a deep-dive: [] when every status is shown.

    Every statement (and the subject, unless the subject is a paper, which is shown
    as cited) must carry a status, and every ``[[ns:id]]`` chip anywhere in the
    prose, statements, notes, cards, reviews and reports, and every ``modulo`` id,
    must name an id the bundle gives a status. Raw results are not scanned.
    """
    kind = kind or bundle.get("kind") or "claim"
    stmts = list(bundle.get("statements") or [])
    obj = dict(bundle.get("object") or {})
    probs = []
    statuses = _input_statuses(bundle)
    for s in stmts + ([obj] if obj else []):
        sid = str(s.get("id") or "")
        st = s.get("status")
        if sid and st:
            statuses[sid] = st
        statuses.update(_item_statuses(s))
    for s in stmts:
        if not s.get("status"):
            probs.append("statement %s has no status" % (s.get("id") or "(no id)"))
    if obj and not obj.get("status") and kind != "paper" \
            and str(obj.get("id")) not in statuses:
        probs.append("the subject %s has no status" % (obj.get("id") or "(no id)"))
    if not isinstance(bundle.get("sections") or [], list):
        return ["sections must be a list"]
    paper = ddp.is_page(bundle)             # its own references are checked by Page
    if not paper and not all(isinstance(s, dict) for s in bundle.get("sections") or []):
        return ["each section must be an object with a heading and markdown, or blocks"]
    scanned = [None if paper else bundle.get("sections"), bundle.get("notes"), bundle.get("cards"),
               bundle.get("reviews"), bundle.get("reports"),
               [{k: v for k, v in s.items() if k in ("title", "statement")}
                for s in stmts + ([obj] if obj else [])]]
    refs = set()
    for text in _strings(scanned):
        refs.update(RE_CHIP.findall(text))
    for s in stmts + ([obj] if obj else []):
        refs.update(str(m) for m in s.get("modulo") or [])
    for ref in sorted(refs):
        if not statuses.get(ref):
            probs.append("[[%s]] is shown without a status (add it to the bundle's "
                         "statements with its registry status)" % ref)
    if paper:
        probs += ddp.malformed(bundle) or ddp.Page(dict(bundle, kind=kind), statuses).problems()
    return probs


def deep_dive_notes(bundle):
    """What the writer should look at again (deep_dive_page.Page.notes); refuses nothing."""
    if not ddp.is_page(bundle) or ddp.malformed(bundle):
        return []
    stmts = list(bundle.get("statements") or []) + [bundle.get("object") or {}]
    return ddp.Page(bundle, {str(s.get("id")): s.get("status") for s in stmts}).notes()


def render_deep_dive(bundle, kind=None, template_dir=TEMPLATE_DIR):
    kind = kind or bundle.get("kind") or "claim"
    if kind not in DEEP_DIVE_KINDS:
        raise ac.AcademyError("deep-dive kind must be one of %s" % ", ".join(DEEP_DIVE_KINDS))
    paper = ddp.is_page(bundle)
    template = _read(os.path.join(template_dir, "%s.html" % ("page" if paper else kind)))
    return fill_template(template, deep_dive_blocks(dict(bundle, kind=kind)), 4 if paper else 2)


def _page_source_problems(bundle, args, ws):
    """A page in the paper form takes its statuses from a gathered bundle, and from one that
    still says what the registry says."""
    if not args.bundle:
        return ["a page in the paper form needs --bundle, the gathered bundle: its statuses "
                "come from there"]
    if not ws:
        sys.stderr.write("note: no workspace.json: the bundle's statuses were not compared with "
                         "the registry's of today\n")
        return []
    import gather_deep_dive as gd
    ids = ddp.Page(bundle, {}).record_ids() | {str((bundle.get("object") or {}).get("id"))}
    return gd.changed_since(bundle, ws, ids)


def deep_dive_slug(subject):
    return ac.slugify(str(subject).replace(":", "-"), maxlen=80, default="deep-dive")


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(prog="render_packets.py", description=__doc__.split("\n")[0])
    ap.add_argument("--board"); ap.add_argument("--workspace")
    ap.add_argument("--out"); ap.add_argument("--all", action="store_true",
                                              help="include decided packets")
    ap.add_argument("--deep-dive", metavar="BUNDLE", help="render a deep-dive bundle JSON")
    ap.add_argument("--bundle", metavar="GATHERED",
                    help="with --deep-dive: the gathered bundle the file's sections "
                         "belong to, when the file holds only the explainer's page")
    ap.add_argument("--check", action="store_true",
                    help="with --deep-dive: only say what would be refused (exit 2), write "
                         "nothing; on a gathered bundle, before anything is written for it")
    ap.add_argument("--kind", choices=DEEP_DIVE_KINDS)
    ap.add_argument("--templates", default=TEMPLATE_DIR)
    ap.add_argument("--interactive", action="store_true",
                    help="the dashboard records decisions on the page (publish it with "
                         "LIVE_CAPABILITIES; print them with --capabilities)")
    ap.add_argument("--capabilities", action="store_true",
                    help="print the capabilities the interactive dashboard is published with")
    a = ap.parse_args(argv)
    if a.capabilities:
        print(json.dumps(LIVE_CAPABILITIES))
        return 0
    try:
        ws = None
        try:
            ws = ac.load_workspace(a.workspace)
        except ac.ConfigError:
            pass
        board = os.path.abspath(a.board) if a.board else (ws or {}).get("board")
        if a.deep_dive:
            try:
                with open(a.deep_dive, "r", encoding="utf-8") as fh:
                    written = json.load(fh)
                bundle = merge_sections(written, a.bundle)
                problems = check_deep_dive(bundle, a.kind)
            except (ac.AcademyError, ValueError) as e:
                bundle, problems = {}, ["%s: %s" % (a.deep_dive, e)]
            if not problems and ddp.is_page(bundle):
                problems = _page_source_problems(bundle, a, ws)
            if a.check and not problems:
                print("nothing to refuse")
                return 0
            if problems:
                sys.stderr.write("render_packets: refused, the deep-dive page is not fit to "
                                 "publish:\n- %s\n" % "\n- ".join(problems))
            for note in deep_dive_notes(bundle):
                sys.stderr.write("note: %s\n" % note)
            if problems:
                return 2
            page = render_deep_dive(bundle, a.kind, a.templates)
            out = a.out
            if not out:
                if not board:
                    raise ac.AcademyError("no --out and no board to write deep-dives/ into")
                out = os.path.join(board, "deep-dives",
                                   deep_dive_slug(bundle.get("subject", "")) + ".html")
        else:
            if not board:
                raise ac.AcademyError("no board: pass --board or provide workspace.json")
            page = render_dashboard(board, ws, a.all, interactive=a.interactive)
            out = a.out or os.path.join(board, ".render", "review.html")
        ac.atomic_write(out, page)
        print(os.path.abspath(out))
    except (ac.AcademyError, OSError, ValueError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
