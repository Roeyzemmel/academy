"""What the prove workflow does with a step tree (#127, phase 3d; the design
``academy/docs/superpowers/specs/2026-12-02-proof-steps-design.md``, section 5, and the
human's decisions of 2026-12-02). Built on :mod:`steps` (phase 3b), which it reads and
never changes.

* :func:`prove_view` -- what ``prove.js`` reads from ``registry.py steps ID --attempt P
  --json --prove``: the form, the violations, each GAP step with its class, its ``## Gaps``
  text and the conjecture a falsifier attacks, whether a prose attempt is a composite
  proof kept together (D4 (b)), and the dependencies: the ids of the ``BY`` lines, the
  declared list, and what is wrong between them (#188).
* :func:`undeclared_in_text` -- the ids a step's words cite that the attempt declares
  nowhere (#188).
* :func:`conjecture` -- a step stated as a conjecture (design 5, "A failed step -> the
  falsifier targets it"): the statement's hypotheses, the ASSUME / CASE of the step and of
  its ancestors, the assertions of the steps (and items) it cites, then what it proves.
* :func:`input_uses` -- for each registry id or bib pinpoint an attempt cites, the steps
  whose ``BY`` cites it and the items whose closure holds it (``prove_inputs.py inputs``
  rows, design 5, "A step citing an unreviewed input").
* :func:`promote` -- a step turned into its own claim object (design 2.1 and 5, "Promoting
  a step"): the new statement, the new object's first attempt, and the attempt with the
  step's body replaced by ``BY <new id>``. The text surgery only; ``notebook.py
  promote-step`` writes the files.

**The hypotheses of a promoted step** (the design names the falsifier's conjecture, "the
statement's hypotheses, the step's ASSUME and the assertions of the steps it cites, then
its PROVE", and leaves the promoted statement's open; *choice*: the same recipe, made
exact for a statement that must stand alone): in order, (1) the statement's hypotheses
that a step of the promoted subtree cites (with their text when the record has it),
(2) the ASSUME / CASE of every ancestor and of the step itself, (3) the assertion of every
step or item outside the subtree that a step inside it cites. They become ``H1, H2, ...``
of the new statement; the conclusion is what the step proves (its PROVE, its assertion,
or for a CASE its parent's goal). Inside the new attempt, every ``BY`` reference to one of
them is renamed to its ``H``, and the subtree's own steps move up to level 1. A ``QED``
step is never promoted, nor a step whose subtree holds a GAP step other than itself; a
GAP leaf is promoted as an ``open`` object with no attempt, and its ``## Gaps`` entry
becomes the dependency ``[fix-known] <step>: rests on <new id>``.
"""
from __future__ import annotations

import re

from . import steps as S

RE_GAP_TEXT = re.compile(r"^\s*[-*]\s*\[([^\]]*)\]\s*(<[0-9]+>[0-9]+(?:\.<[0-9]+>[0-9]+)*)"
                         r"\s*[:.]\s*(.*)$")
RE_BIB_IN_TEXT = re.compile(r"(?<![\w:])bib:([A-Za-z0-9][\w+-]*)(#[^\s,;`)\]]*[^\s,;.:`)\]])?")
#: prefixes that look like a namespace in a step's words and are none
NOT_NS = ("bib", "file", "http", "https", "standard", "arxiv", "doi", "fig", "eq", "sec")
#: what continues a pinpoint past a declared one: ``Theorem 3`` is not ``Theorem 30``,
#: ``Theorem 3.1``, ``Theorem 3(ii)`` or ``Theorem 3'``; nor is ``bib:EMM1`` ``bib:EMM15``
RE_PIN_GOES_ON = re.compile(r"[\w\u2032(\[]|'(?![A-Za-z])|[.:\-\u2013]\w")
RE_KEY_GOES_ON = re.compile(r"[\w+]|-\w")
#: a claim id written without its namespace (``GEO-135``)
RE_BARE_IN_TEXT = re.compile(r"(?<![\w:#/.-])([A-Z][A-Z0-9]*-[0-9]+)(?![\w-])")
RE_ID_IN_TEXT = re.compile(r"(?<![\w:])([a-z][a-z0-9]*:[A-Za-z][\w.:-]*[\w])")


# --------------------------------------------------------------------------- reading

def _full(a, name):
    """The full name of a step written ``name`` in a Gaps entry, or None."""
    by = a.by_name()
    if name in by:
        return name
    if "." not in name:
        same = [s.name for s in a.steps if s.number == name]
        if len(same) == 1:
            return same[0]
    return None


def gap_items(a, text):
    """``[{"step", "class", "text", "line", "rests_on"}]``: the ``## Gaps`` entries that
    name a step, with the entry's text after the step and the registry ids it names
    (``rests_on``, for a fix-known gap that is a dependency on a declared input)."""
    _meta, body, first, _p = S.split_attempt(text, a.path)
    sec, line0 = S.sections(body, first).get("Gaps", ("", first))
    out = []
    for i, line in enumerate(S._blank_comments(sec or "").split("\n")):
        m = RE_GAP_TEXT.match(line)
        if not m:
            continue
        full = _full(a, m.group(2)) or m.group(2)
        rest = m.group(3).strip()
        out.append({"step": full, "class": m.group(1).strip(), "text": rest,
                    "line": line0 + i,
                    "rests_on": list(dict.fromkeys(x.rstrip(".,;") for x in
                                                   RE_ID_IN_TEXT.findall(rest)))})
    return out


def _parent(a, st):
    return a.by_name().get(st.parent) if st.parent else None


def goal_of(a, st, statement=""):
    """What step ``st`` proves, in words."""
    if st.kind in ("case", "qed"):
        p = _parent(a, st)
        return goal_of(a, p, statement) if p else (statement or "the statement")
    if st.item:
        return "item %s of the statement" % st.item
    return (st.prove or st.assertion).rstrip(".").strip()


def _chain(a, st):
    """``[level-1 ancestor, ..., st]``."""
    return S._ancestors(a.by_name(), st)


def _cited(a, st):
    """``[(full name, kind)]`` of the steps (and items, by their proving step) that ``st``
    cites, outside its own chain, in citing order."""
    by = a.by_name()
    anc = {x.name for x in _chain(a, st)}
    out = []
    for r in st.by:
        if r.kind == "step" and r.target in by and r.target not in anc:
            out.append((r.target, "step"))
        elif r.kind == "item":
            out.append((r.target, "item"))
    return list(dict.fromkeys(out))


def _assertion_of(a, name, kind, items_text=None):
    if kind == "item":
        t = (items_text or {}).get(name)
        return ("item %s: %s" % (name, " ".join(t.split()))) if t else "item %s" % name
    st = a.by_name()[name]
    if st.item and (items_text or {}).get(st.item):
        return _assertion_of(a, st.item, "item", items_text)
    if st.kind == "assume" and st.assume:
        return "assuming %s, %s" % (st.assume.rstrip("."), goal_of(a, st))
    return goal_of(a, st)


def conjecture(a, name, hyp_texts=None, statement=""):
    """Step ``name`` stated as a conjecture (module docstring): ``{"step", "hypotheses",
    "assume", "given", "prove", "text"}``."""
    st = a.by_name()[name]
    assume = [x.assume for x in _chain(a, st) if x.kind in ("assume", "case") and x.assume]
    given = [{"step": n, "assertion": _assertion_of(a, n, k)} for n, k in _cited(a, st)]
    prove = goal_of(a, st, statement)
    hyps = list(a.hyps)
    parts = []
    if hyps:
        parts.append("under the statement's hypotheses (%s)" % ", ".join(
            "%s: %s" % (h, " ".join(hyp_texts[h].split())) if hyp_texts and hyp_texts.get(h)
            else h for h in hyps))
    else:
        parts.append("under the statement's hypotheses")
    if assume:
        parts.append("assuming " + "; ".join(assume))
    if given:
        parts.append("given " + "; ".join("%s: %s" % (g["step"], g["assertion"]) for g in given))
    text = "%s: %s, %s." % (name, ", ".join(parts), prove)
    return {"step": name, "hypotheses": hyps, "assume": assume, "given": given,
            "prove": prove, "text": text}


def _covers(declared, words, at):
    """Whether the declared ``bib:`` reference stands at ``words[at:]`` as a whole: the same
    pinpoint, or a bare ``bib:KEY``, which covers every pinpoint of that key."""
    if not words.startswith(declared, at):
        return False
    rest = words[at + len(declared):]
    if "#" not in declared:
        return not RE_KEY_GOES_ON.match(rest)
    if rest[:1] == "'" and words[at - 1:at] == "'":      # the reference stands in quotes
        return True
    return not RE_PIN_GOES_ON.match(rest)


def undeclared_in_text(a, subject="", namespaces=None, own_id=None):
    """``[{"id", "step", "line"}]``: the registry ids and ``bib:`` references a step's
    assertion or body cites that are declared nowhere: in no ``BY``, no ``DEF`` and not in
    ``dependencies:`` (#188: these three declare a dependency; the prose of ``## Inputs and
    their status`` declares none and is not read). The claim itself (``subject``) is no
    input of its own proof. ``namespaces``: the workspace's, when known; an id of another
    prefix is then no registry id. ``own_id`` (a bare id -> its qualified id in the home of
    the claim, or None): an id written without its namespace (``GEO-135``) is one too when
    that home has it. A literature citation without ``bib:`` (``[EMM15] Theorem 2.1``) is not
    looked for. One row per id, at the first step citing it."""
    norm = lambda x: S._dep_key(x)  # noqa: E731
    known = {norm(d) for d in a.dependencies}
    for s in a.steps:
        known.update(norm(r.target) for r in s.by if r.kind in ("registry", "bib"))
        known.update(norm(d) for d in s.defs)
    bibs = [k for k in known if k.startswith("bib:")]
    own = norm(subject) if subject else ""
    out, seen = [], set()

    def add(ref, st):
        if ref not in seen:
            seen.add(ref)
            out.append({"id": ref, "step": st.name, "line": st.line})
    for s in a.steps:
        words = " ".join((s.assertion + " " + s.body).split())
        for m in RE_ID_IN_TEXT.finditer(words):
            ref, ns = m.group(1), m.group(1).split(":", 1)[0]
            if ns in NOT_NS or (namespaces and ns not in namespaces) or ref == own \
                    or ref in known:
                continue
            add(ref, s)
        for m in RE_BARE_IN_TEXT.finditer(words) if own_id else ():
            ref = own_id(m.group(1))
            if ref and ref != own and not {ref, m.group(1)} & known:
                add(ref, s)
        for m in RE_BIB_IN_TEXT.finditer(words):
            key, pin = "bib:" + m.group(1), m.group(2)
            # a pinpoint may hold spaces: a declared one is recognised where it stands
            if any(_covers(b, words, m.start()) for b in bibs) or \
                    (not pin and any(b.split("#", 1)[0] == key for b in bibs)):
                continue
            add(m.group(0), s)
    return out


def prove_view(a, text, hyp_texts=None, statement="", subject="", namespaces=None,
               own_id=None):
    """What the prove workflow reads (module docstring): ``{"form", "stepped",
    "composite", "violations", "gap_steps", "gaps", "inputs", "dependencies"}``.
    ``violations`` are the parse's and, for a step tree, one per id of
    :func:`undeclared_in_text`; one about what the attempt declares has ``kind``
    ``dependencies`` (the workflow gives those one fix round). ``inputs`` are the ids of the
    ``BY`` lines, ``dependencies`` the declared list. ``gaps`` holds each ``## Gaps``
    entry naming a step, with ``gap`` (the step's body is ``GAP.``) and ``conjecture`` (the
    one-line conjecture of that step); ``composite`` is ``steps.composite_without_steps``
    (a prose attempt that D4 (b) says must take the form)."""
    by = a.by_name()
    gaps = []
    for g in gap_items(a, text):
        st = by.get(g["step"])
        gaps.append(dict(g, gap=bool(st and st.gap),
                         conjecture=conjecture(a, st.name, hyp_texts, statement)["text"]
                         if st else ""))
    viol = [{"step": f.step, "line": f.line, "message": f.message, "kind": f.kind}
            for f in a.violations]
    for u in undeclared_in_text(a, subject, namespaces, own_id):
        viol.append({"step": u["step"], "line": u["line"], "kind": "dependencies",
                     "message": "%s is cited in the step but declared nowhere: in its BY and "
                                "in dependencies: when the step uses it, in its DEF when it is "
                                "a definition only unfolded" % u["id"]})
    inputs = list(dict.fromkeys(S._dep_key(r.target) for s in a.steps for r in s.by
                                if r.kind in ("registry", "bib")))
    return {"form": a.form, "stepped": bool(a.steps),
            "composite": S.composite_without_steps(text),
            "violations": viol,
            "gap_steps": [s.name for s in a.steps if s.gap],
            "gaps": gaps, "inputs": inputs, "dependencies": list(a.dependencies)}


def input_uses(a):
    """``{input: {"steps": [...], "items": [...]}}``: for each registry id (its item
    fragment dropped) or bib pinpoint a ``BY`` line cites, the steps citing it and the
    items whose closure holds it."""
    out = {}
    for s in a.steps:
        for r in s.by:
            if r.kind in ("registry", "bib"):
                row = out.setdefault(S._dep_key(r.target), {"steps": [], "items": []})
                if s.name not in row["steps"]:
                    row["steps"].append(s.name)
    for k, c in S.closures(a).items():
        for x in c["inputs"]:
            row = out.get(S._dep_key(x))
            if row is not None and k not in row["items"]:
                row["items"].append(k)
    return out


# --------------------------------------------------------------------------- promotion

class PromoteError(ValueError):
    pass


def _subtree(a, name):
    return S._subtree(a.by_name(), name)


def _fmt_refs(refs):
    return ", ".join(refs)


def _head(st, number, by, defs):
    head = "**%s.** %s" % (number, "QED." if st.kind == "qed" else st.assertion)
    if by:
        head += "  BY %s." % _fmt_refs(by)
    if defs:
        head += (" " if by else "  ") + "DEF %s." % _fmt_refs(defs)
    return head


def promote(a, text, name, new_ref, hyp_texts=None, item_texts=None, statement="",
            note=""):
    """Turn step ``name`` of attempt ``a`` (whose file text is ``text``) into the claim
    ``new_ref`` (module docstring). Returns ``{"status", "hypotheses", "conclusion",
    "statement_lines", "dependencies", "attempt", "parent"}``: the new object's status
    (``sketch``, or ``open`` for a GAP leaf), its hypotheses ``[{"key", "text", "from"}]``
    and conclusion, its ``## Statement`` lines, its first attempt's proof section and
    dependencies (``attempt`` is None for a GAP leaf), and ``parent``, the attempt's new
    text. Raises :class:`PromoteError` when the step cannot be promoted."""
    by = a.by_name()
    if name not in by:
        name = _full(a, name) or name
    if name not in by:
        raise PromoteError("no step %s in %s" % (name, a.path))
    st = by[name]
    if st.kind == "qed":
        raise PromoteError("%s is a QED step: it is the deduction of its parent's goal, "
                           "never a statement of its own" % name)
    sub = _subtree(a, name)
    inner_gaps = [n for n in sub if by[n].gap and n != name]
    if inner_gaps:
        raise PromoteError("the subtree of %s holds the GAP step(s) %s: promote the GAP "
                           "step itself, or close it first" % (name, ", ".join(inner_gaps)))
    leaf_gap = st.gap and not st.children
    hyp_texts, item_texts = hyp_texts or {}, item_texts or {}
    subset = set(sub)
    # -- the new hypotheses, in the module docstring's order
    hyps, key_of = [], {}

    def add(ref, txt, src):
        if ref in key_of:
            return
        key_of[ref] = "H%d" % (len(hyps) + 1)
        hyps.append({"key": key_of[ref], "text": " ".join(str(txt).split()), "from": src})
    cited_h = []
    for n in sub:
        for r in by[n].by:
            if r.kind == "hyp" and r.target not in cited_h:
                cited_h.append(r.target)
    for h in sorted(cited_h, key=lambda x: int(x[1:])):
        add(("hyp", h), hyp_texts.get(h) or "%s of the statement" % h, h)
    for x in _chain(a, st):
        if x.kind in ("assume", "case") and x.assume:
            add(("step", x.name), x.assume, x.name)
    for n in sub:
        for r in by[n].by:
            if r.kind == "step" and r.target in by and r.target not in subset:
                anc = {y.name for y in _chain(a, by[n])}
                if r.target in anc:
                    continue
                add(("step", r.target), _assertion_of(a, r.target, "step", item_texts),
                    r.target)
            elif r.kind == "item":
                add(("item", r.target), _assertion_of(a, r.target, "item", item_texts),
                    r.target)
    conclusion = goal_of(a, st, statement)
    if st.item and item_texts.get(st.item):
        conclusion = " ".join(item_texts[st.item].split())
    lines = ["**%s.** %s" % (h["key"], h["text"]) for h in hyps]
    lines.append("Then " + conclusion.rstrip(".") + "." if hyps else conclusion.rstrip(".") + ".")
    # -- the new attempt's proof: the subtree, its levels moved up, its references renamed
    shift = st.level
    deps = []

    def rename(r, citer):
        if r.kind == "hyp":
            return key_of.get(("hyp", r.target), r.raw)
        if r.kind == "item":
            return key_of.get(("item", r.target), r.raw)
        if r.kind == "step":
            if r.target in subset and r.target != name:
                lv, ix = by[r.target].level, by[r.target].index
                return "<%d>%d" % (lv - shift, ix)
            k = key_of.get(("step", r.target))
            if k:
                return k
            return r.raw
        if r.kind in ("registry", "bib"):
            d = S._dep_key(r.target)
            if d not in deps:
                deps.append(d)
        return r.raw

    def body_tokens(body):
        def sub_tok(m):
            lv, ix = int(m.group(1)), int(m.group(2))
            return "<%d>%d" % (lv - shift, ix) if lv > shift else m.group(0)
        return S.RE_STEPNO.sub(sub_tok, body)

    out = []
    if not leaf_gap:
        if st.children:
            if st.body.strip():
                out.append(body_tokens(st.body.strip()))
                out.append("")
            for n in sub[1:]:
                x = by[n]
                refs = [rename(r, x) for r in x.by] if x.by_given else None
                out.append("  " * (x.level - shift - 1) +
                           _head(x, "<%d>%d" % (x.level - shift, x.index), refs, x.defs))
                if x.body.strip():
                    out.extend("  " * (x.level - shift - 1) + ln
                               for ln in body_tokens(x.body).split("\n"))
                out.append("")
        else:
            refs = [rename(r, st) for r in st.by] if st.by_given else []
            q = S.Step("<1>1", 1, 1, "<1>1", None, 0, kind="qed")
            out.append(_head(q, "<1>1", refs, st.defs))
            if st.body.strip():
                out.extend(body_tokens(st.body).split("\n"))
    # -- the parent attempt: the step's head keeps its assertion, its BY becomes the new
    # id and its local references; its body and sub-steps give way to the record of it
    # applying the new statement needs its hypotheses: cite each one where it lives
    apply_refs = []
    for h in hyps:
        kind, ref = next(k for k, v in key_of.items() if v == h["key"])
        if kind == "hyp" or kind == "item":
            apply_refs.append(ref)
        else:
            apply_refs.append(by[ref].number)
    keep = [r.raw for r in st.by if r.kind in ("hyp", "step", "item")]
    new_by = list(dict.fromkeys([new_ref] + apply_refs + keep))
    parent = _rewrite_parent(a, text, st, sub, new_by, new_ref, leaf_gap, note)
    return {"status": "open" if leaf_gap else "sketch", "hypotheses": hyps,
            "conclusion": conclusion, "statement_lines": lines,
            "dependencies": deps, "attempt": None if leaf_gap else "\n".join(out).rstrip() + "\n",
            "parent": parent}


def _rewrite_parent(a, text, st, sub, new_by, new_ref, leaf_gap, note):
    raw = text.replace("\r\n", "\n").split("\n")
    first = st.line - 1
    nxt = [s.line for s in a.steps if s.line > st.line and s.name not in sub]
    # the step runs to the next step outside its subtree, or to the end of ## Proof
    _m, body, bfirst, _p = S.split_attempt(text, a.path)
    proof, pline = S.sections(body, bfirst).get("Proof", ("", bfirst))
    proof_end = pline - 1 + len(proof.split("\n"))
    end = (min(nxt) - 1) if nxt else proof_end
    while end > first + 1 and not raw[end - 1].strip():
        end -= 1
    indent = re.match(r"^(\s*)", raw[first]).group(1)
    head = indent + _head(st, st.number, new_by, st.defs)
    rec = indent + "<!-- promoted to %s%s -->" % (new_ref, (": " + note) if note else "")
    new = raw[:first] + [head, rec] + raw[end:]
    out = "\n".join(new)
    # dependencies: drop what only the removed lines cited, add the new id
    kept_deps = set()
    for s in a.steps:
        if s.name in sub:
            continue
        for r in s.by:
            if r.kind in ("registry", "bib"):
                kept_deps.add(S._dep_key(r.target))
    deps = [d for d in a.dependencies if S._dep_key(d) in kept_deps]
    if new_ref not in deps:
        deps.append(new_ref)
    out = _set_deps(out, deps)
    if leaf_gap:
        out = _rewrite_gap_entry(a, out, st, new_ref)
    return out


def _set_deps(text, deps):
    lines = text.split("\n")
    end = next((i for i in range(1, len(lines)) if lines[i] == "---"), None)
    val = "dependencies: [%s]" % ", ".join(deps)
    if end is None:
        return text
    for i in range(1, end):
        if lines[i].startswith("dependencies:"):
            j = i + 1
            while j < end and lines[j].startswith((" ", "\t", "-")):
                j += 1
            lines[i:j] = [val]
            return "\n".join(lines)
    lines.insert(end, val)
    return "\n".join(lines)


def _rewrite_gap_entry(a, text, st, new_ref):
    lines = text.split("\n")
    in_gaps = False
    for i, ln in enumerate(lines):
        m = S.RE_SECTION.match(ln)
        if m and not ln.startswith("###"):
            in_gaps = m.group(1).strip() == "Gaps"
            continue
        if in_gaps:
            g = RE_GAP_TEXT.match(ln)
            if g and _full(a, g.group(2)) == st.name:
                lines[i] = "- [fix-known] %s: rests on %s (open; promoted from this step)" % (
                    st.name, new_ref)
    return "\n".join(lines)
