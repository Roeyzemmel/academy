"""Structured proofs: the step tree of a proof attempt (#127, phase 3b; the design
``academy/docs/superpowers/specs/2026-12-02-proof-steps-design.md``, the human's decisions
D1 (a), D2 (a), D3 (a), D4 (b), D8 (b) of 2026-12-02).

The steps live in an attempt's ``## Proof`` only (D1 (a)); an attempt that writes them
says ``form: steps`` in its frontmatter. Nothing is stored in a claim record: this module
reads the attempt on demand, checks it, and computes the step hashes and the item
closures. ``registry.py steps ID`` is its command line.

**The grammar** (design section 2.1; the choices where the design leaves room are marked
*choice*):

* The proof is the text of the ``## Proof`` section (to the next ``#``/``##`` heading),
  HTML comments removed.
* **A step** opens a line with ``**<L>k.**`` (leading spaces allowed: indentation is
  presentation only; the level is ``L``). ``<1>1, <1>2, ...`` at the top, ``<2>1, ...``
  under the last level-1 step before it, and so on; the index restarts under each parent
  and runs consecutively from 0 or 1 (``<n>0`` is a setting step). The full name of a
  sub-step is its parent's plus its own, ``<1>4.<2>2``. A step's level is at most one more
  than the previous step's (*choice*: a jump is a violation, never guessed).
* **The head** of a step is the rest of its opening line and the lines after it, up to
  and including the line with its ``BY`` (or ``DEF``) clause, or up to the first blank line
  or the next step when there is none (*choice*: an assertion may wrap; a ``BY`` after a
  blank line belongs to the body). Its assertion is the head before ``BY``:
    - ``QED.``: the parent's goal (for the top level, the statement's) from the siblings;
    - ``ASSUME A. PROVE P.``: local hypotheses (``ASSUME`` without ``PROVE`` is a
      violation);
    - ``CASE A.``: ``ASSUME A. PROVE`` the parent's goal;
    - ``PROVE K.`` with ``K`` one token naming an item of the statement (``C2``; in the
      paper's registry the item key, ``compact``): the step proving that item (also after
      an ``ASSUME``); ``PROVE`` followed by anything else is an assertion;
    - anything else: a bare assertion, PROVE it.
* **``BY``** (the uppercase word, on the assertion's line or a line of the head) runs to a
  ``DEF`` or the end of its line; a line ending in a comma continues it. ``DEF`` runs to
  the end of its line. Both are comma-separated (*choice*: so a pinpoint holds no comma),
  one trailing period dropped. A ``BY`` reference is one of
    - ``H<n>``: a hypothesis of the statement;
    - ``C<n>``, or in the paper an item key (a bare token that is one of the statement's
      items): an item, only when the level-1 step proving it comes earlier;
    - ``<L>k``: a step in scope: an earlier sibling, an earlier sibling of an ancestor,
      or (*choice*, Lamport's use) the step itself or an ancestor, citing its own
      ``ASSUME`` / ``CASE`` (a violation when that step has neither);
    - ``ns:id`` or ``ns:id#frag`` (``nb:LEM-7#C4``, ``paper:lem:x#key``): a registry
      statement or one of its items;
    - ``bib:key#pinpoint`` (the pinpoint is required);
    - ``standard: <name>``: folklore by the human's word.
  Anything else (a bare id, an unknown token) is a violation. ``DEF`` lists definitions,
  registry ids only.
* **The body** is everything after the head up to the next step; a body whose first line
  starts ``GAP.`` marks a missing argument. A line ``DEPTH: <reason>`` in a level-2
  step's body, before its first sub-step, is the stated reason for a third level
  (*choice*: the design asks for "a one-line reason in the step"; level 4 is never
  allowed).
* **``## Gaps``** entries name a GAP step as ``- [class] <1>4: ...`` (or the full name
  ``<1>4.<2>2``; a level-2 number alone when no other step has it), the class one of
  ``fix-known``, ``fix-unclear``, ``needs-assumption`` (#126).
* **QED rule** (*choice*, reconciling 2.1 with the worked examples 10.2 and 10.3, whose
  top levels end in item steps): every level with sub-steps ends in a QED step and has
  no step after its QED; the top level ends in a QED step unless every item of the
  statement has its own level-1 ``PROVE`` step.
* **Item rule** (*choice*: "every item has exactly one such step, or the top-level QED
  proves all items at once", read as all or none): either every item has exactly one
  level-1 proving step, or none has one and the top-level QED proves them all.

**Checks** (:func:`check`): violations ``V`` and warnings ``W``, each with its file line
and step (design 2.3). Violations: numbering, level jumps, duplicate names, QED
placement, scope (forward, out of scope, a sub-step of another step, unknown), the item
rule, depth, unknown references, ``DEF`` entries that are not registry ids,
``dependencies:`` missing or not equal to the union of the ``BY`` lines' registry ids and
bib pinpoints (an item ``ns:id#C3`` counts as its record ``ns:id``; ``DEF`` entries and
``standard:`` are not dependencies, #103), a GAP step not listed under ``## Gaps`` (or
listed without a known class), a Gaps entry naming no step, a complete outcome with a
GAP step of class fix-unclear or needs-assumption, ``form: steps`` without a step.
Warnings: a hypothesis no step cites, a leaf step with an empty ``BY`` (with or without a
body), a body past :data:`BODY_LINES` lines, a ``notation-only`` definition in ``BY``
(it belongs in ``DEF``), steps written without ``form: steps``. ``registry.py steps``
exits non-zero on a violation; ``registry.py check`` reports the findings of every
``form: steps`` attempt as warnings (the commit gate is not raised by them yet).

**D4 (b)** (the form is required for a composite proof kept together and for a repair
after a GAP whose ``blocking`` named no step): :func:`composite_without_steps` flags an
attempt dated on or after :data:`D4_DATE` whose prose ``## Proof`` has two or more run-in
``**Step n``/``**Case n`` labels (``check`` warns). A repair after an unpinned GAP is
known only to the prove workflow (the verify pass's ``blocking``): phase 3d.

**Hashes** (design 3): each step's ``hash`` covers its assertion, its ``BY`` and ``DEF``
lists and its body, with every step number masked (``<n>k`` read as ``<*>``) and the
whitespace collapsed (``model.statement_hash_of``), so renumbering alone changes nothing;
its ``edges`` are the hashes of the steps it cites, so a changed citation is a change of
the step that has it. :func:`steps_json` is the per-pass file (``steps.json``) and
:func:`diff` compares two of them (unchanged, renumbered, changed, added, removed).

**Item closure** (D8 (b), the proposal side): for an item, its proving step and its
sub-steps, then every step their ``BY`` lines cite (with its sub-steps), and the proving
step of every item cited, transitively. Its proposed ``inputs`` are the registry ids and
bib pinpoints in the closure, its ``hypotheses`` the H's, its ``modulo`` the inputs an
``assess`` callback does not call established. The run's word decides (phase 3c).
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

from . import fm
from .model import statement_hash_of

SCHEMA = 1
GAP_CLASSES = ("fix-known", "fix-unclear", "needs-assumption")
#: a level-1 step body past this many non-blank lines is a warning (design 2.1: "about five")
BODY_LINES = 5
MAX_LEVEL = 3
#: the date of D4 (b): a prose attempt dated from it on with run-in step labels is flagged
D4_DATE = "2026-12-02"

RE_HEAD = re.compile(r"^\s*\*\*<([0-9]+)>([0-9]+)\.\*\*\s*(.*)$")
RE_STEPNO = re.compile(r"<([0-9]+)>([0-9]+)")
RE_FULLNAME = re.compile(r"^<[0-9]+>[0-9]+(?:\.<[0-9]+>[0-9]+)*$")
RE_BY = re.compile(r"(?<![A-Za-z])BY(?=\s|$)")
RE_DEF = re.compile(r"(?<![A-Za-z])DEF(?=\s|$)")
#: a head line that ends in the word itself: its list is on the next line
RE_OPEN_LIST = re.compile(r"(?<![A-Za-z])(?:BY|DEF)\s*$")
RE_DEF_LINE = re.compile(r"^\s*DEF(?=\s|$)")
RE_PROVE = re.compile(r"(?<![A-Za-z])PROVE(?=\s|$)")
RE_HYP = re.compile(r"^H[1-9][0-9]*$")
RE_ITEM = re.compile(r"^C[1-9][0-9]*$")
RE_NSID = re.compile(r"^([a-z][a-z0-9]*):(\S+)$")
RE_GAP_ENTRY = re.compile(r"^\s*[-*]\s*\[([^\]]*)\]\s*(<[0-9]+>[0-9]+(?:\.<[0-9]+>[0-9]+)*)"
                          r"\s*[:.]")
RE_COMMENT = re.compile(r"<!--.*?-->", re.S)
RE_RUNIN = re.compile(r"^\s*\*\*(?:Step|Case)\s*[0-9]+", re.I)
RE_SECTION = re.compile(r"^#{1,2}\s+(.*?)\s*$")


@dataclass
class Ref:
    raw: str
    kind: str            # hyp, item, step, registry, bib, standard, unknown
    target: str = ""     # hyp/item key, a step's full name, ns:id[#frag], bib:..., name
    why: str = ""        # why it is unknown / out of scope (set by the checks)


@dataclass
class Step:
    number: str          # "<2>2"
    level: int
    index: int
    name: str            # "<1>4.<2>2"
    parent: str | None
    line: int            # the opening line, 1-based in the file
    kind: str = "assert"  # assert, assume, case, qed
    assertion: str = ""   # the head before BY, as written (one line)
    assume: str = ""
    prove: str = ""
    item: str | None = None
    by: list = field(default_factory=list)
    defs: list = field(default_factory=list)
    by_given: bool = False
    body: str = ""
    gap: bool = False
    depth_reason: str = ""
    children: list = field(default_factory=list)


@dataclass
class Finding:
    level: str           # "V" (violation) or "W" (warning)
    line: int
    step: str            # the step's full name, or ""
    message: str
    kind: str = ""       # "dependencies": the declared list against what the steps cite

    def as_dict(self):
        return {"level": self.level, "line": self.line, "step": self.step,
                "message": self.message}

    def text(self, path=""):
        where = f"{path}:{self.line}" if path else f"line {self.line}"
        return f"{self.level} {where}: {(self.step + ': ') if self.step else ''}{self.message}"


# --------------------------------------------------------------------------- sections

def _blank_comments(text):
    """``text`` with HTML comments replaced by as many newlines (lines keep their numbers)."""
    return RE_COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), text)


def sections(body, first_line=1):
    """``{title: (text, first line)}`` of a markdown body's ``#``/``##`` sections."""
    out, cur, buf, start = {}, None, [], first_line
    for i, line in enumerate(body.split("\n")):
        m = RE_SECTION.match(line)
        if m and not line.startswith("###"):
            if cur is not None:
                out.setdefault(cur, ("\n".join(buf), start))
            cur, buf, start = m.group(1).strip(), [], first_line + i + 1
            continue
        if cur is not None:
            buf.append(line)
    if cur is not None:
        out.setdefault(cur, ("\n".join(buf), start))
    return out


def split_attempt(text, path="<attempt>"):
    """``(frontmatter, body, body's first line, problem)`` of an attempt file; the
    frontmatter is ``{}`` with a problem when it cannot be read."""
    text = text.replace("\r\n", "\n").lstrip("﻿")
    lines = text.split("\n")
    close = None
    if lines and lines[0] == "---":
        for i in range(1, len(lines)):
            if lines[i] == "---":
                close = i
                break
    if close is None:
        return {}, text, 1, "no frontmatter"
    body = "\n".join(lines[close + 1:])
    try:
        meta = fm.parse_frontmatter(lines[1:close], path, 2)
    except fm.FrontmatterError as exc:
        return {}, body, close + 2, f"frontmatter: {exc.msg} (line {exc.lineno})"
    return meta, body, close + 2, ""


# --------------------------------------------------------------------------- parsing

def _split_list(s):
    s = s.strip()
    if s.endswith("."):
        s = s[:-1]
    return [x.strip().strip("`") for x in s.split(",") if x.strip().strip("`")]


def classify(raw, items=None):
    """A ``BY`` entry as a :class:`Ref` (scope is checked later)."""
    r = " ".join(raw.split())
    if r.startswith("standard:"):
        name = r[len("standard:"):].strip()
        return Ref(r, "standard", name) if name else Ref(r, "unknown", why="standard: names nothing")
    if RE_HYP.match(r):
        return Ref(r, "hyp", r)
    if RE_STEPNO.fullmatch(r):
        return Ref(r, "step", r)
    if RE_ITEM.match(r) or (items and r in items):
        return Ref(r, "item", r)
    if r.startswith("bib:"):
        key, _, pin = r[4:].partition("#")
        if not key.strip() or not pin.strip():
            return Ref(r, "unknown", why="a bib reference needs its pinpoint: bib:key#pinpoint")
        return Ref(r, "bib", r)
    m = RE_NSID.match(r)
    if m and " " not in r:
        return Ref(r, "registry", r)
    return Ref(r, "unknown", why="not a hypothesis, item, step, ns:id, bib:key#pinpoint or "
                                 "standard: name (a registry id needs its namespace)")


def _head_parts(head):
    """``(assertion, by text or None, def text or None)`` of a step's joined head."""
    by = df = None
    mb = RE_BY.search(head)
    md = RE_DEF.search(head)
    cut = min([m.start() for m in (mb, md) if m] or [len(head)])
    assertion = head[:cut].strip()
    if mb:
        end = md.start() if md and md.start() > mb.start() else len(head)
        by = head[mb.end():end]
    if md:
        end = mb.start() if mb and mb.start() > md.start() else len(head)
        df = head[md.end():end]
    return assertion, by, df


def _assertion(step, text, items):
    t = " ".join(text.split())
    if re.match(r"^QED\b\.?$", t) or t == "QED":
        step.kind = "qed"
        return
    step.assertion = t
    m = re.match(r"^ASSUME\s+(.*)$", t)
    if m:
        step.kind = "assume"
        rest = m.group(1)
        mp = RE_PROVE.search(rest)
        if mp:
            step.assume = rest[:mp.start()].strip().rstrip(".").strip()
            step.prove = rest[mp.end():].strip()
        else:
            step.assume = rest.strip()
    elif re.match(r"^CASE\b", t):
        step.kind = "case"
        step.assume = t[4:].strip().rstrip(".").strip()
    else:
        m = re.match(r"^PROVE\s+(.*)$", t)
        if m:
            step.prove = m.group(1).strip()
    if step.prove:
        tok = step.prove.rstrip(".").strip()
        if " " not in tok and (RE_ITEM.match(tok) or (items and tok in items)):
            step.item = tok


def parse(proof, first_line=1, items=None):
    """``(steps, findings)`` of a ``## Proof`` text: the steps in document order (each
    with its full name, parent, head, references and body) and the structural
    violations found while reading (numbering, level jumps, duplicate names)."""
    proof = _blank_comments(proof)
    lines = proof.split("\n")
    steps, findings = [], []
    stack = []                         # the open ancestors, by level
    names = {}
    heads = [i for i, ln in enumerate(lines) if RE_HEAD.match(ln)]
    for n, i in enumerate(heads):
        m = RE_HEAD.match(lines[i])
        level, index = int(m.group(1)), int(m.group(2))
        lineno = first_line + i
        prev_level = stack[-1].level if stack else 0
        if level < 1 or level > prev_level + 1:
            findings.append(Finding("V", lineno, "<%d>%d" % (level, index),
                                    "level %d after a level-%d step (a step opens at most "
                                    "one level below the step before it)" % (level, prev_level)))
            continue
        while stack and stack[-1].level >= level:
            stack.pop()
        parent = stack[-1] if stack else None
        number = "<%d>%d" % (level, index)
        name = (parent.name + "." + number) if parent else number
        st = Step(number, level, index, name, parent.name if parent else None, lineno)
        if name in names:
            findings.append(Finding("V", lineno, name, "step written twice (also line %d)"
                                    % names[name].line))
        names[name] = st
        if parent:
            parent.children.append(name)
        stack.append(st)
        steps.append(st)
        # the head: the opening line's rest, then lines up to the BY/DEF line
        end = heads[n + 1] if n + 1 < len(heads) else len(lines)
        head, j = [m.group(3)], i + 1
        if not (RE_BY.search(m.group(3)) or RE_DEF.search(m.group(3))):
            # an assertion may wrap up to its BY/DEF line; without one in the paragraph
            # the head is the opening line, and the lines after it are the body
            k = i + 1
            while k < end and lines[k].strip():
                if RE_BY.search(lines[k]) or RE_DEF.search(lines[k]):
                    head += [x.strip() for x in lines[i + 1:k + 1]]
                    j = k + 1
                    break
                k += 1
        # a BY / DEF list continued after a trailing comma or a wrap right after the word,
        # and a DEF on a line of its own after the BY line
        while j < end and lines[j].strip() and (
                head[-1].rstrip().endswith(",") or RE_OPEN_LIST.search(head[-1])
                or (RE_DEF_LINE.match(lines[j]) and not any(RE_DEF.search(x) for x in head))):
            head.append(lines[j].strip())
            j += 1
        assertion, by, df = _head_parts(" ".join(head))
        _assertion(st, assertion, items)
        if by is not None:
            st.by_given = True
            st.by = [classify(x, items) for x in _split_list(by)]
        if df is not None:
            st.defs = _split_list(df)
        body = [ln for ln in lines[j:end]]
        while body and not body[-1].strip():
            body.pop()
        while body and not body[0].strip():
            body.pop(0)
        st.body = "\n".join(x.strip() for x in body)
        first = next((x.strip() for x in body if x.strip()), "")
        st.gap = first.startswith("GAP.") or first == "GAP"
        for x in body:
            md = re.match(r"^\s*DEPTH:\s*(.*)$", x)
            if md and md.group(1).strip():
                st.depth_reason = md.group(1).strip()
                break
    # numbering per sibling group
    groups = {}
    for st in steps:
        groups.setdefault(st.parent, []).append(st)
    for parent, sibs in groups.items():
        idx = [s.index for s in sibs]
        start = idx[0]
        if start not in (0, 1):
            findings.append(Finding("V", sibs[0].line, sibs[0].name,
                                    "numbering starts at %d (start at 1, or 0 for a setting "
                                    "step)" % start))
        for a, b in zip(sibs, sibs[1:]):
            if b.index != a.index + 1:
                findings.append(Finding("V", b.line, b.name, "out of sequence: %s follows %s"
                                        % (b.number, a.number)))
    return steps, findings


# --------------------------------------------------------------------------- gaps

def gap_entries(text, first_line=1):
    """``[(line, class, step name)]`` of the ``## Gaps`` entries that name a step."""
    out = []
    for i, line in enumerate(_blank_comments(text or "").split("\n")):
        m = RE_GAP_ENTRY.match(line)
        if m:
            out.append((first_line + i, m.group(1).strip(), m.group(2)))
    return out


# --------------------------------------------------------------------------- scope

def _ancestors(by_name, st):
    """``[level-1 ancestor, ..., st]``."""
    chain = [st]
    while chain[0].parent:
        chain.insert(0, by_name[chain[0].parent])
    return chain


def resolve_step_ref(by_name, st, number):
    """``(full name or None, why)`` of a step reference ``<L>k`` cited by ``st``."""
    m = RE_STEPNO.fullmatch(number)
    level, index = int(m.group(1)), int(m.group(2))
    chain = _ancestors(by_name, st)
    if level > st.level:
        return None, "a sub-step of another step is never cited (only earlier steps in scope)"
    anc = chain[level - 1]                 # the ancestor (or st) at that level
    if index == anc.index:
        if anc.kind in ("assume", "case"):
            return anc.name, ""
        return None, ("%s cites itself" % number if anc is st else
                      "%s is an ancestor without ASSUME or CASE (a step cites only earlier "
                      "steps in scope)" % number)
    parent = anc.parent
    name = (parent + "." + number) if parent else number
    if name not in by_name:
        return None, "no step %s in scope" % number
    if index > anc.index:
        return None, "a forward reference (%s comes after)" % number
    return name, ""


# --------------------------------------------------------------------------- analysis

@dataclass
class Analysis:
    path: str
    meta: dict
    form: str
    steps: list
    findings: list
    hyps: list
    items: list
    item_steps: dict          # item -> step name
    deps_declared: bool
    dependencies: list
    gaps: list                # (line, class, step)
    deps_line: int = 1        # the frontmatter's dependencies: line

    @property
    def violations(self):
        return [f for f in self.findings if f.level == "V"]

    @property
    def warnings(self):
        return [f for f in self.findings if f.level == "W"]

    def by_name(self):
        return {s.name: s for s in self.steps}


def _dep_key(ref):
    """The dependency a ``BY`` / ``dependencies:`` entry stands for: a registry id
    without its item fragment, a bib pinpoint with its whitespace collapsed."""
    r = " ".join(str(ref or "").split()).strip("`'\"")
    if r.startswith("bib:"):
        return r
    return r.split("#", 1)[0]


def statement_parts(meta, body, first_line=1):
    """``(hypotheses, items)`` the attempt's own ``## Statement as attempted`` names (its
    ``**H<n>.**`` / ``**C<n>.**`` lines, or the older forms ``structure.nb_parse``
    reads): the fallback when the record is not at hand."""
    from . import structure
    sec = sections(body, first_line).get("Statement as attempted")
    if not sec:
        return [], []
    h, i = structure.nb_parts(sec[0])
    return list(h), list(i)


def analyse(text, path="<attempt>", hyps=None, items=None, assess=None):
    """Parse and check one attempt file's text. ``hyps`` / ``items``: the statement's
    hypothesis keys and item keys, in order (None: read the attempt's ``## Statement as
    attempted``; when neither names any, the hypothesis and item checks are skipped).
    ``assess(input) -> dict`` (optional): ``{"established", "status"}`` of a registry or
    bib input, for the notation-only warning and the closure's modulo."""
    meta, body, first, problem = split_attempt(text, path)
    secs = sections(body, first)
    findings = []
    if problem and problem != "no frontmatter":
        findings.append(Finding("V", 1, "", problem))
    if hyps is None or items is None:
        h2, i2 = statement_parts(meta, body, first)
        hyps = list(h2) if hyps is None else list(hyps)
        items = list(i2) if items is None else list(items)
    hyps, items = list(hyps or []), list(items or [])
    proof, pline = secs.get("Proof", ("", first))
    steps, f2 = parse(proof, pline, items)
    findings += f2
    form = str(meta.get("form") or "").strip()
    deps_raw = meta.get("dependencies")
    deps_declared = "dependencies" in meta
    deps = [str(x) for x in deps_raw] if isinstance(deps_raw, list) else \
        ([str(deps_raw)] if deps_raw not in (None, "") else [])
    gaps_text, gline = secs.get("Gaps", ("", first))
    gaps = gap_entries(gaps_text, gline)
    a = Analysis(path, meta, form, steps, findings, hyps, items, {}, deps_declared, deps,
                 gaps)
    lines = text.replace("\r\n", "\n").lstrip("\ufeff").split("\n")
    a.deps_line = next((i + 1 for i, ln in enumerate(lines[:first])
                        if ln.startswith("dependencies:")), 1)
    if form and form != "steps":
        findings.append(Finding("V", 1, "", f"form `{form}`: the only form is `steps`"))
    if form == "steps" and not steps:
        findings.append(Finding("V", pline, "", "form: steps, but ## Proof has no step "
                                                "(`**<1>1.** ...`)"))
    if steps and form != "steps":
        findings.append(Finding("W", steps[0].line, "", "steps written without `form: steps` "
                                                        "in the frontmatter"))
    if steps:
        _check(a, assess)
    a.findings.sort(key=lambda f: (f.line, f.level != "V"))
    return a


def _check(a, assess):
    V = lambda st, line, msg: a.findings.append(Finding("V", line, st, msg))  # noqa: E731
    W = lambda st, line, msg: a.findings.append(Finding("W", line, st, msg))  # noqa: E731
    D = lambda msg: a.findings.append(Finding("V", a.deps_line, "", msg, "dependencies"))  # noqa: E731
    by_name = a.by_name()
    top = [s for s in a.steps if s.parent is None]
    # -- items
    for s in a.steps:
        if s.item is None:
            continue
        if a.items and s.item not in a.items:
            V(s.name, s.line, "PROVE %s: the statement has no item %s" % (s.item, s.item))
            continue
        if s.level != 1:
            V(s.name, s.line, "PROVE %s is a level-1 step (an item's proof starts at the top)"
              % s.item)
            continue
        if s.item in a.item_steps:
            V(s.name, s.line, "item %s has two proving steps (%s and %s)"
              % (s.item, a.item_steps[s.item], s.name))
            continue
        a.item_steps[s.item] = s.name
    all_items = bool(a.items) and all(k in a.item_steps for k in a.items)
    if a.item_steps and a.items and not all_items:
        missing = [k for k in a.items if k not in a.item_steps]
        V("", top[0].line, "item(s) %s have no level-1 PROVE step (either every item has its "
          "own, or none has and the top-level QED proves them all)" % ", ".join(missing))
    # -- QED placement and depth
    groups = {}
    for s in a.steps:
        groups.setdefault(s.parent, []).append(s)
    for parent, sibs in groups.items():
        for s in sibs[:-1]:
            if s.kind == "qed":
                V(s.name, s.line, "a QED step is the last of its level")
        if sibs[-1].kind != "qed":
            if parent is None:
                if not (all_items or (not a.items and a.item_steps)):
                    V("", sibs[-1].line, "the top level ends without a QED step (only a proof "
                      "whose every item has its own PROVE step may)")
            else:
                V(parent, sibs[-1].line, "the sub-steps of %s end without a QED step" % parent)
    for s in a.steps:
        if s.level > MAX_LEVEL:
            V(s.name, s.line, "level %d: never more than three levels (a deeper need is a "
              "lemma)" % s.level)
        elif s.level == MAX_LEVEL:
            p = by_name[s.parent]
            if not p.depth_reason and s.name == p.children[0]:
                V(p.name, p.line, "a third level needs its reason: a line `DEPTH: <why>` in "
                  "%s before its sub-steps" % p.name)
    # -- references
    cited_h, by_deps = set(), {}
    for s in a.steps:
        line = s.line
        for r in s.by:
            if r.kind == "unknown":
                V(s.name, line, "BY %s: %s" % (r.raw, r.why))
            elif r.kind == "hyp":
                cited_h.add(r.target)
                if a.hyps and r.target not in a.hyps:
                    V(s.name, line, "BY %s: the statement has no hypothesis %s"
                      % (r.raw, r.target))
            elif r.kind == "step":
                full, why = resolve_step_ref(by_name, s, r.raw)
                r.target, r.why = full or "", why
                if full is None:
                    V(s.name, line, "BY %s: %s" % (r.raw, why))
            elif r.kind == "item":
                if a.items and r.target not in a.items:
                    V(s.name, line, "BY %s: the statement has no item %s" % (r.raw, r.raw))
                    continue
                prover = a.item_steps.get(r.target)
                anc = _ancestors(by_name, s)[0]
                if prover is None:
                    V(s.name, line, "BY %s: no level-1 step proves %s, so it cannot be cited"
                      % (r.raw, r.raw))
                elif by_name[prover].index >= anc.index:
                    V(s.name, line, "BY %s: the step proving it (%s) does not come earlier"
                      % (r.raw, prover))
            elif r.kind in ("registry", "bib"):
                by_deps.setdefault(_dep_key(r.target), []).append(s.name)
                if assess and r.kind == "registry":
                    info = assess(r.target) or {}
                    if info.get("status") == "notation-only":
                        W(s.name, line, "BY %s: a notation-only definition belongs in DEF"
                          % r.raw)
        for d in s.defs:
            if not RE_NSID.match(d) or d.startswith(("bib:", "standard:")):
                V(s.name, line, "DEF %s: DEF lists definitions (registry ids) only" % d)
        if not s.children and s.kind != "qed" and not s.by_given and not s.gap:
            W(s.name, line, "an empty BY%s: name what the step uses"
              % (" with a body" if s.body.strip() else " and no body (no justification)"))
        if not s.children and s.kind == "qed" and not s.by_given:
            W(s.name, line, "a QED without BY: name the steps it follows from")
        n = len([x for x in s.body.split("\n") if x.strip() and not x.startswith("DEPTH:")])
        if n > BODY_LINES:
            W(s.name, line, "a body of %d lines (past about %d: split it into sub-steps or "
              "extract a lemma)" % (n, BODY_LINES))
    # -- hypotheses unused
    for h in a.hyps:
        if h not in cited_h:
            W("", a.steps[0].line, "hypothesis %s is cited by no step (unused?)" % h)
    # -- dependencies
    if not a.deps_declared:
        D("the frontmatter declares no `dependencies:` (the union of the BY lines' "
          "registry ids and bib pinpoints)")
    else:
        declared = {}
        for d in a.dependencies:
            declared.setdefault(_dep_key(d), d)
        defs = {_dep_key(d) for s in a.steps for d in s.defs}
        for k in by_deps:
            if k not in declared:
                D("dependencies: %s is cited in BY (%s) but not declared"
                  % (k, ", ".join(by_deps[k])))
        for k, d in declared.items():
            if k not in by_deps:
                D("dependencies: %s is cited in no BY line%s" % (d, (
                    " (only in DEF: a definition only unfolded is no dependency, #103)"
                    if k in defs else "")))
    # -- gaps
    listed = {}
    for line, cls, name in a.gaps:
        full = name if name in by_name else None
        if full is None and "." not in name:
            same = [s.name for s in a.steps if s.number == name]
            full = same[0] if len(same) == 1 else None
        if full is None:
            V("", line, "## Gaps names %s, which is no step%s" % (
                name, " (ambiguous: write its full name)" if "." not in name and
                [s for s in a.steps if s.number == name] else ""))
            continue
        if cls not in GAP_CLASSES:
            V(full, line, "## Gaps: class [%s] is not one of %s" % (cls, ", ".join(GAP_CLASSES)))
        listed.setdefault(full, []).append(cls)
    outcome = str(a.meta.get("outcome") or "").strip()
    for s in a.steps:
        if not s.gap:
            continue
        if s.name not in listed:
            V(s.name, s.line, "a GAP step not listed under ## Gaps (`- [class] %s: ...`)"
              % s.name)
        elif outcome == "complete" and any(c in ("fix-unclear", "needs-assumption")
                                           for c in listed[s.name]):
            V(s.name, s.line, "outcome: complete with a %s GAP step left"
              % "/".join(listed[s.name]))


def composite_without_steps(text):
    """Whether a prose attempt (no ``form: steps``) dated on or after :data:`D4_DATE` is
    a composite proof kept together (two or more run-in ``**Step n`` / ``**Case n``
    labels in its ``## Proof``), which D4 (b) says must use the step form."""
    meta, body, first, _p = split_attempt(text)
    if str(meta.get("form") or "") == "steps":
        return False
    if str(meta.get("date") or "") < D4_DATE:
        return False
    proof = _blank_comments(sections(body, first).get("Proof", ("", 0))[0])
    return sum(1 for ln in proof.split("\n") if RE_RUNIN.match(ln)) >= 2


# --------------------------------------------------------------------------- closure

def _subtree(by_name, name):
    out = [name]
    for c in by_name[name].children:
        out += _subtree(by_name, c)
    return out


def closure_of(a, start):
    """The step names reached from step ``start`` (with its sub-steps): every step a
    ``BY`` cites (with its sub-steps) and, for a cited item, its proving step;
    transitively, in document order."""
    by_name = a.by_name()
    seen, todo = set(), [start]
    while todo:
        n = todo.pop()
        if n in seen or n not in by_name:
            continue
        for x in _subtree(by_name, n):
            if x in seen:
                continue
            seen.add(x)
            for r in by_name[x].by:
                if r.kind == "step" and r.target in by_name:
                    anc = [y.name for y in _ancestors(by_name, by_name[x])]
                    if r.target not in anc:          # an ASSUME cite adds nothing
                        todo.append(r.target)
                elif r.kind == "item" and r.target in a.item_steps:
                    todo.append(a.item_steps[r.target])
    return [s.name for s in a.steps if s.name in seen]


def closures(a, assess=None):
    """``{item: {"step", "closure", "inputs", "hypotheses", "items", "modulo",
    "standard"}}``: each item's proposal (D8 (b)). When no item has its own step, every
    item's closure is the top-level QED's. ``modulo`` lists the inputs ``assess`` does not
    call established (every input when ``assess`` is None is not given: then None)."""
    by_name = a.by_name()
    out = {}
    qed = [s.name for s in a.steps if s.parent is None and s.kind == "qed"]
    for k in a.items or list(a.item_steps):
        start = a.item_steps.get(k) or (qed[-1] if qed and not a.item_steps else None)
        if start is None:
            out[k] = {"step": None, "closure": [], "inputs": [], "hypotheses": [],
                      "items": [], "standard": [], "modulo": None if assess is None else []}
            continue
        names = closure_of(a, start)
        inputs, hyps, items, std = [], [], [], []
        for n in names:
            for r in by_name[n].by:
                bucket = {"registry": inputs, "bib": inputs, "hyp": hyps, "item": items,
                          "standard": std}.get(r.kind)
                if bucket is not None and r.target not in bucket:
                    bucket.append(r.target)
        hyps.sort(key=lambda h: int(h[1:]))
        modulo = None
        if assess is not None:
            modulo = [x for x in inputs if not (assess(x) or {}).get("established")]
        out[k] = {"step": start, "closure": names, "inputs": inputs, "hypotheses": hyps,
                  "items": [i for i in items if i != k], "standard": std, "modulo": modulo}
    return out


# --------------------------------------------------------------------------- hashes

def _mask(s):
    return RE_STEPNO.sub("<*>", s or "")


def content_hash(st):
    """The hash of a step's assertion, ``BY`` and ``DEF`` lists and body, every step
    number masked, the whitespace collapsed."""
    parts = [st.kind.upper(), _mask(st.assertion),
             "BY " + ", ".join(_mask(r.raw) for r in st.by) if st.by_given else "",
             "DEF " + ", ".join(st.defs) if st.defs else "", _mask(st.body)]
    return statement_hash_of("\n".join(parts))


def hashes(a):
    """``{step name: {"hash", "edges"}}``: ``edges`` the content hashes of the steps it
    cites, in citing order (a changed citation is a change of the step that has it)."""
    ch = {s.name: content_hash(s) for s in a.steps}
    out = {}
    for s in a.steps:
        edges = [ch[r.target] for r in s.by if r.kind == "step" and r.target in ch]
        out[s.name] = {"hash": ch[s.name], "edges": edges}
    return out


def steps_json(a, subject="", attempt="", assess=None):
    """The per-pass ``steps.json`` (design 3): the steps (name, assertion, hash, edges,
    BY, DEF, gap), the findings and the item closures."""
    hs = hashes(a)
    return {
        "schema": SCHEMA,
        "subject": subject,
        "attempt": attempt or a.path,
        "form": a.form,
        "proof_hash": statement_hash_of("\n".join(hs[s.name]["hash"] for s in a.steps)),
        "steps": [{
            "name": s.name, "number": s.number, "level": s.level, "parent": s.parent,
            "line": s.line, "kind": s.kind, "item": s.item, "assertion": s.assertion,
            "by": [r.raw for r in s.by], "def": list(s.defs), "gap": s.gap,
            "hash": hs[s.name]["hash"], "edges": hs[s.name]["edges"]} for s in a.steps],
        "items": closures(a, assess),
        "findings": [f.as_dict() for f in a.findings],
    }


def write_steps_json(path, data):
    """Write ``data`` (:func:`steps_json`) to ``path``, sorted keys, LF, atomically."""
    tmp = str(path) + ".tmp"
    os.makedirs(os.path.dirname(os.path.abspath(str(path))), exist_ok=True)
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, str(path))
    return path


def diff(old, new):
    """Compare two ``steps.json`` (dicts): ``{"unchanged", "renumbered", "changed",
    "added", "removed"}``, lists of names (``renumbered``: ``[old, new]`` pairs). A step
    is matched by its content hash first (renumbering changes no hash), then by its name;
    a matched step whose cited steps' hashes differ is ``changed`` too."""
    olds = {s["name"]: s for s in old.get("steps", [])}
    by_hash = {}
    for s in old.get("steps", []):
        by_hash.setdefault(s["hash"], []).append(s["name"])
    used = set()
    out = {"unchanged": [], "renumbered": [], "changed": [], "added": [], "removed": []}
    pending = []
    for s in new.get("steps", []):
        cands = [n for n in by_hash.get(s["hash"], []) if n not in used]
        if s["name"] in cands:
            cands = [s["name"]]
        if cands:
            o = olds[cands[0]]
            used.add(o["name"])
            if o.get("edges") != s.get("edges"):
                out["changed"].append(s["name"])
            elif o["name"] == s["name"]:
                out["unchanged"].append(s["name"])
            else:
                out["renumbered"].append([o["name"], s["name"]])
            continue
        pending.append(s)
    for s in pending:
        if s["name"] in olds and s["name"] not in used:
            used.add(s["name"])
            out["changed"].append(s["name"])
        else:
            out["added"].append(s["name"])
    out["removed"] = [n for n in olds if n not in used]
    order = {s["name"]: i for i, s in enumerate(new.get("steps", []))}
    for k in ("changed", "added"):
        out[k].sort(key=order.get)
    return out
