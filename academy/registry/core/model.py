"""The profile-neutral view of a registry: records and stores.

Each profile keeps its own native objects (the fsl-claims ``Claim``, the s1-kb
``Entity``), because the shims expose them unchanged. The engine's cross-namespace
layer (federation, graph, sql, the MCP tools) sees them through this interface.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field


@dataclass
class Record:
    ns: str
    type: str            # the profile's entity type: claim, assumption, example, verdict, ...
    id: str              # the id inside the namespace (no "ns:" prefix)
    fields: dict
    body: str
    file: str            # absolute path
    status: str = ""     # the raw status word, '' when the record carries none
    cls: str = "n/a"     # the projection class
    title: str = ""
    links: list = field(default_factory=list)   # [(rel, qualified target or raw)]

    @property
    def qid(self):
        return f"{self.ns}:{self.id}"


class Store:
    """One namespace loaded through its profile. Subclasses fill ``records``."""

    profile = ""

    def __init__(self, ns, home):
        self.ns, self.home = ns, home
        self.records: dict[str, Record] = {}
        self.errors: list[str] = []

    def lookup(self, name):
        """(id or None, exact): exact is False when resolved by alias or normalisation."""
        if name in self.records:
            return name, True
        return None, False

    def aliases(self, rid):
        """The old labels of record ``rid`` (none unless the profile has aliases)."""
        return []

    def get(self, name):
        rid, _ = self.lookup(name)
        return self.records.get(rid) if rid else None

    def statement_text(self, rid):
        """The text a proof review is given on, and hashed: here the title and the body.
        ``py -m registry statement <ns:id>`` prints it with its hash, so a review can be
        given on exactly this text."""
        r = self.records.get(rid)
        return (r.title + "\n" + r.body) if r else None

    def statement_hash(self, rid):
        t = self.statement_text(rid)
        return statement_hash_of(t) if t is not None else None

    def statement_hash_forms(self, rid):
        """The forms a stored hash of the statement may have (:func:`statement_hash_forms`;
        the current hash first), [] when there is no statement."""
        t = self.statement_text(rid)
        return statement_hash_forms(t) if t is not None else []

    def verified_texts(self, wanted):
        """``{rid: {stored hash: {"text", "commit", "file"}}}``: the earlier versions of
        statements whose hash a review stored (``wanted``: rid -> set of hashes), from the
        home's history. None here; the paper profile reads its git history."""
        return {}

    # -- structured records (#127; core/structure.py) -------------------------
    paper_items = False     #: whether the items are a tex environment's \label{it:..}

    def body_parts(self, rid):
        """``(hypotheses, items)`` texts of record ``rid``'s statement (``{key: text}``):
        here its ``**H<n>.**`` / ``**C<n>.**`` lines; a profile whose statements are
        LaTeX environments overrides it."""
        from . import structure
        return structure.nb_parts(self.statement_text(rid) or "")

    def body_parse(self, rid):
        """The full parse of record ``rid``'s statement (``structure.nb_parse``: parts,
        the list form's numbering, problems)."""
        from . import structure
        return structure.nb_parse(self.statement_text(rid) or "")

    def structure(self, rid):
        """The structured view of record ``rid``, or None when it is not one: ``{"items":
        {key: (status, [modulo])}, "hypotheses": {H<n>: text}, "texts": {key: text},
        "hashes": {key: item hash}, "shared": the hash of the rest of the statement
        (``structure.shared_hash``), "status": derived, "modulo": derived}``."""
        from . import structure
        r = self.records.get(rid)
        if r is None or not structure.has_structure(r.fields):
            return None
        bh, bi = self.body_parts(rid)
        if self.paper_items:
            bh = {}
        hyps = structure.hypothesis_texts(r.fields, bh)
        items, _p = structure.parse_items(r.fields)
        st, mod = structure.derive(items)
        texts = {k: bi.get(k) for k in items}
        return {"items": items, "hypotheses": hyps, "texts": texts,
                "hashes": structure.item_hashes(hyps, {k: t for k, t in texts.items()
                                                       if t is not None}),
                "shared": structure.shared_hash(self.statement_text(rid), texts),
                "status": st, "modulo": mod}

    def item_hash(self, rid, key):
        """The hash of item ``key`` of record ``rid`` (None when it has no such item)."""
        s = self.structure(rid)
        return (s or {}).get("hashes", {}).get(key)


#: the reword marks (#137): generated by ``author/scripts/reword_marks.py`` on a settled
#: statement reworded after its review; never part of the statement
REWORD_MARK, STRUCK_MARK = "\\Reworded", "\\Struck"
RE_MARK = re.compile(r"\\(Reworded|Struck)(?![A-Za-z@])\s*\{")


def _group_end(text, start):
    """The index of the ``}`` closing the group whose ``{`` is at ``start - 1`` (escaped
    braces ``\\{`` ``\\}`` skipped), or None when it is not closed."""
    depth, i = 1, start
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return None


def strip_marks(text):
    """``text`` without the reword marks: ``\\Reworded{x}`` as ``x``, ``\\Struck{x}`` as
    nothing (#137). An unclosed mark is left as written. Nothing else is touched."""
    text = text or ""
    if REWORD_MARK not in text and STRUCK_MARK not in text:
        return text
    out, i = [], 0
    while True:
        m = RE_MARK.search(text, i)
        end = _group_end(text, m.end()) if m else None
        if m is None or end is None:
            out.append(text[i:])
            return "".join(out)
        out.append(text[i:m.start()])
        if m.group(1) == "Reworded":
            out.append(strip_marks(text[m.end():end]))
        i = end + 1


# ------------------------------------------------------------------ the statement hash
#
# The one definition of what a statement's hash covers (the human's ruling of
# 2026-12-02: "comments do not count"). Every hash of a statement -- the stores'
# ``statement_hash``, the Expert's ``decision_table.statement_hash``, the Author's
# ``pinned.py`` and ``reword_marks.py`` -- is :func:`statement_hash_of`.

#: the machine-note macros every Author home has (``author.noteMacros.machine`` default)
DEFAULT_NOTE_MACROS = ("\\Claude", "\\cl")
#: a ``%`` comment to the end of its line (an escaped ``\%`` is a character)
RE_TEX_COMMENT = re.compile(r"(?<!\\)%[^\n]*")
RE_TEX_COMMENT_TYPED = re.compile(r"[ \t]*(?<!\\)%[^\n]*\n?")
RE_TEX_OUTER_BEGIN = re.compile(r"^\s*\\begin\{([A-Za-z*]+)\}")
RE_TEX_ENV_EDGE = re.compile(r"\s*(\\(?:begin|end)\{[^{}]*\})\s*")
_MACROS = {}


def note_macros_of(cfg):
    """Every margin-note macro (with its backslash) of one home's ``author.noteMacros``
    (all groups: human, coauthors, machine)."""
    a = (cfg or {}).get("author") if isinstance(cfg, dict) else None
    nm = a.get("noteMacros") if isinstance(a, dict) else None
    vals = nm.values() if isinstance(nm, dict) else ([nm] if nm else [])
    out = set()
    for v in vals:
        for m in ([v] if isinstance(v, str) else v or []):
            if isinstance(m, str) and m.strip().startswith("\\") and len(m.strip()) > 1:
                out.add(m.strip())
    return out


def note_macros():
    """The note macros a statement hash ignores: :data:`DEFAULT_NOTE_MACROS` and every
    Author home's ``author.noteMacros`` in the workspace (cached per workspace file;
    ``registry.clear_cache`` clears it). The workspace is found as everywhere else
    (``workspace.workspace_path``: ``$ACADEMY_WORKSPACE``, else a ``workspace.json`` beside
    or above the academy checkout).

    **The hash assumes the workspace's noteMacros.** Without a workspace only the defaults
    are known (the machine macros the academy ships; a human's macro, ``\\ada``-style, is
    each home's own and cannot be known): a statement carrying such a note then hashes
    differently. Hash a paper's statements where its workspace is found."""
    try:
        from . import workspace
    except ImportError:                 # loaded by path, outside the package
        return sorted(DEFAULT_NOTE_MACROS)
    try:
        key = str(workspace.workspace_path() or "")
    except Exception:                   # noqa: BLE001 -- no workspace: the defaults
        key = ""
    if key not in _MACROS:
        out = set(DEFAULT_NOTE_MACROS)
        try:
            for inst in workspace.instances_of_role("author"):
                home = workspace.instance_home(inst)
                if home is not None:
                    out |= note_macros_of(workspace.read_config(home) or {})
        except Exception:               # noqa: BLE001 -- an unreadable home adds nothing
            pass
        _MACROS[key] = sorted(out)
    return _MACROS[key]


def clear_note_macros():
    _MACROS.clear()


def _skip_group(text, i, open_, close):
    """The index after the balanced group opening at ``text[i]``, or None when the group
    never closes."""
    depth = 0
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c == open_:
            depth += 1
        elif c == close:
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return None


def _skip_blank(text, j):
    """The index after the blanks at ``j``: spaces and tabs, and at most one line end
    (TeX reads it as a space; a blank line ends the macro's arguments)."""
    n = len(text)
    while j < n and text[j] in " \t":
        j += 1
    if j < n and text[j] == "\r":
        j += 1
    if j < n and text[j] == "\n":
        j += 1
        while j < n and text[j] in " \t":
            j += 1
    return j


def strip_comments(text):
    """``text`` without its ``%`` comments (the line ends kept)."""
    return RE_TEX_COMMENT.sub("", text or "")


RE_ENV_EDGE_AT = re.compile(r"\\(?:begin|end)\{")


def note_calls(text, macros=None):
    """``[(start, end)]`` of the note macros' calls in ``text``, left to right: ``\\m``,
    an optional ``[opt]`` and a ``{arg}`` (braces balanced; the argument may start on the
    next line). A macro name only matches whole (``\\cl`` is not ``\\claim``); a macro
    with no ``{`` after it, or whose group never closes, is no call: its text stays."""
    names = sorted({str(m).strip().lstrip("\\") for m in
                    (note_macros() if macros is None else macros) if str(m).strip()},
                   key=len, reverse=True)
    if not names or not text:
        return []
    pat = re.compile(r"\\(?:%s)(?![A-Za-z@])" % "|".join(re.escape(n) for n in names))
    comments = [m.span() for m in RE_TEX_COMMENT.finditer(text)]
    out, pos = [], 0
    for hit in pat.finditer(text):
        if hit.start() < pos or any(a <= hit.start() < b for a, b in comments):
            continue
        j = _skip_blank(text, hit.end())
        if j < len(text) and text[j] == "[":
            k = _skip_group(text, j, "[", "]")
            if k is None:
                continue
            j = _skip_blank(text, k)
        if j < len(text) and text[j] == "{":
            k = _skip_group(text, j, "{", "}")
            if k is None:
                continue                # unclosed: never swallow the rest
            out.append((hit.start(), k))
            pos = k
    return out


def strip_notes(text, macros=None, typed=False):
    """``text`` without its ``%`` comments and without the note macros' calls
    (:func:`note_calls`). ``macros``: the note macros (default :func:`note_macros`).
    ``typed``: each removed as it was typed in -- a comment with its line end, a note
    with the blanks before it when what follows it is a blank, the end of the text,
    another note or an environment's edge (so ``non \\Claude{n}trivial`` keeps its
    blank) -- what the text read before they were added."""
    text = text or ""
    if not typed:
        text = strip_comments(text)
    calls = note_calls(text, macros)
    if not calls:
        return RE_TEX_COMMENT_TYPED.sub("", text) if typed else text
    starts = {s for s, _e in calls}
    out, pos = [], 0
    for s, e in calls:
        head = text[pos:s]
        if typed and (e >= len(text) or text[e].isspace() or e in starts or
                      RE_ENV_EDGE_AT.match(text, e)):
            head = head.rstrip(" \t")
        out.append(head)
        pos = e
    out.append(text[pos:])
    # typed: the notes first, so a comment after a note still takes its line end with it
    return RE_TEX_COMMENT_TYPED.sub("", "".join(out)) if typed else "".join(out)


def own_label_spans(text):
    """``[(start, end)]`` of the statement's own ``\\label``s in a LaTeX environment: those
    directly in its outer environment, not inside a nested one (a list's items, an
    equation), and not an item label (``it:``) wherever it stands. These are no wording;
    the others (their names and places bind item verdicts, #127) are."""
    out, depth = [], 0
    tok = re.compile(r"\\(begin|end)\{[^{}]*\}|\\label\s*\{([^{}]*)\}")
    for m in tok.finditer(text or ""):
        if m.group(1) == "begin":
            depth += 1
        elif m.group(1) == "end":
            depth -= 1
        elif depth <= 1 and not m.group(2).strip().startswith("it:"):
            out.append((m.start(), m.end()))
    return out


def _drop_spans(text, spans, repl=" "):
    out, pos = [], 0
    for s, e in spans:
        out.append(text[pos:s])
        out.append(repl)
        pos = e
    out.append(text[pos:])
    return "".join(out)


def is_tex_statement(text):
    """Whether ``text`` is a LaTeX statement environment (a paper's statement: it opens
    with ``\\begin{<env>}``), whose hash follows :func:`tex_statement_norm`."""
    return RE_TEX_OUTER_BEGIN.match(text or "") is not None


def _collapse(text):
    return re.sub(r"\s+", " ", text or "").strip()


def tex_statement_norm(text, macros=None):
    """What a LaTeX statement's hash covers: the text without the reword marks (#137), the
    margin notes and ``%`` comments (:func:`strip_notes`), its own ``\\label``s
    (:func:`own_label_spans`; item labels and nested ones count) and the outer
    environment's name (``\\begin{lem}`` and ``\\begin{cor}`` read alike, as do their
    ``\\end``), whitespace collapsed. The optional title and every inner environment
    count."""
    t = strip_notes(strip_marks(text or ""), macros)
    t = _drop_spans(t, own_label_spans(t))
    m = RE_TEX_OUTER_BEGIN.match(t)
    if m:
        env = m.group(1)
        t = t[:m.start(1)] + t[m.end(1):]
        end = t.rfind("\\end{%s}" % env)
        if end >= 0:
            t = t[:end] + "\\end{}" + t[end + len(env) + 6:]
    # the spacing at an environment's edge is no wording: a note or a comment removed
    # just before ``\\end{..}`` leaves a space the text without it never had
    return RE_TEX_ENV_EDGE.sub(r"\1", _collapse(t))


def statement_norm(text, macros=None):
    """The text a statement hash is taken of: :func:`tex_statement_norm` for a LaTeX
    environment, else the text without the reword marks, whitespace collapsed."""
    if is_tex_statement(text):
        return tex_statement_norm(text, macros)
    return _collapse(strip_marks(text or ""))


def _sha(norm):
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def statement_hash_of(text, macros=None):
    """sha256 of :func:`statement_norm`, 16 hex digits. The reword marks are not part of
    the statement (#137), nor, in a LaTeX environment, the notes, comments, labels and
    the environment's name (2026-12-02), so none of them moves it."""
    return _sha(statement_norm(text, macros))


def legacy_statement_hash_of(text):
    """The hash as it was taken before 2026-12-02 (the reword marks stripped, nothing
    else): the hashes stored then on a LaTeX statement are of this form."""
    return _sha(_collapse(strip_marks(text or "")))


#: the heading line a notebook statement opens with (the line ``s1kb.section`` looks for)
RE_MD_HEADING = re.compile(r"\A\s*## Statement[ \t\r]*\n", re.I)


def _under_heading(text):
    """The text under the ``## Statement`` heading ``text`` opens with; '' when it opens with
    none, with two, or has nothing under it."""
    m = RE_MD_HEADING.match(text or "")
    rest = text[m.end():] if m else ""
    return "" if RE_MD_HEADING.match(rest + "\n") else rest.strip()


def statement_hash_forms(text, macros=None):
    """The hashes a stored ``statement_hash`` of ``text`` may have, the current one
    first: :func:`statement_hash_of`, then (a LaTeX environment) the legacy hash of the
    text and the legacy hash of the text without its notes and comments, removed as they
    stand and as they were typed in (:func:`strip_notes`; a hash stored before notes were
    added), or (a notebook's ``## Statement`` section) the hash of the text under that
    heading line, as the reviews before T-0464 / T-1179 took it (#207). Distinct, in that
    order."""
    out = [statement_hash_of(text, macros)]
    if is_tex_statement(text):
        bare = strip_marks(text or "")
        for h in (legacy_statement_hash_of(text),
                  _sha(_collapse(strip_notes(bare, macros))),
                  _sha(_collapse(strip_notes(bare, macros, typed=True)))):
            if h not in out:
                out.append(h)
    else:
        bare = _collapse(strip_marks(_under_heading(text)))
        if bare:
            out.append(_sha(bare))
    return out


def hash_matches(text, stored, macros=None):
    """Whether a stored ``statement_hash`` is one of ``text``'s forms."""
    return bool(stored) and str(stored).strip() in statement_hash_forms(text, macros)
