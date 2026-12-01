#!/usr/bin/env python3
"""tex2prose -- a LaTeX section file as plain prose, with an exact map back to the .tex.

The input of the style table (``style_patterns.py``, ``check_paper.py`` W6, #141). Not a
LaTeX parser: a scanner that is good enough for a paper's section files.

- inline and display math, and the math environments, become the token ``MATHX<n>``
  (numbered, so that two sentences reading "MATHX." differ); a display whose content ends
  with ``.``, ``,`` or ``;`` keeps that punctuation after its token, so the sentence ends
  there;
- ``\\cref``-like commands become ``Ref`` and ``\\cite``-like ones ``Cite`` (their optional
  arguments are dropped);
- the note macros given (a home's ``author.noteMacros``: ``note_macros``), ``\\label``,
  figure inclusion, headings and environment options are dropped with their arguments;
- any other command loses its name and keeps its braced text (``\\emph{x}`` -> ``x``,
  ``\\textbf{x}`` -> ``x``);
- ``\\item``, ``\\begin``, ``\\end``, ``\\par`` and a blank line start a new paragraph, so an
  item or a statement starts a new sentence;
- comments are dropped; whitespace runs collapse to one space.

``extract`` returns a ``Prose``: the text (paragraphs separated by a blank line), for every
character its offset in the source (``line_at`` gives the source line), and, when
``statement_envs`` is given, the innermost statement environment each character lies in
(``statement_at``). ``sentences`` splits prose into sentences; it knows the usual
abbreviations ("e.g.", "i.e.", "cf.", "loc. cit.", "resp.", "et al.", "p.", "Thm.").

usage: tex2prose.py FILE.tex [--config ACADEMY_JSON] [--sentences] [--map]
  prints the prose; --sentences one sentence per line as ``<tex line>\\t<sentence>``;
  --map the prose followed by a JSON list of the source line of every character.
  --config: a home's .claude/academy.json, whose author.noteMacros and author.theorems
  are used (without it, notes stay in).
"""

from __future__ import annotations

import bisect
import json
import re
import sys
from typing import Iterable, List, Optional, Sequence, Tuple

MATH_ENVS = {"equation", "equation*", "align", "align*", "alignat", "alignat*", "gather",
             "gather*", "multline", "multline*", "eqnarray", "eqnarray*", "displaymath",
             "math", "tikzcd", "flalign", "flalign*"}
DROP_ENVS = {"tikzpicture", "comment", "verbatim", "lstlisting", "minted"}
#: environments whose first braced argument is a specification, not text
SPEC_ENVS = {"tabular": 1, "tabular*": 2, "tabularx": 2, "minipage": 1, "wrapfigure": 2,
             "array": 1}
#: commands dropped with this many braced arguments (after any optional ones)
DROP_ARGS = {"label": 1, "includestandalone": 1, "includegraphics": 1, "input": 1,
             "include": 1, "hypertarget": 1, "vspace": 1, "vspace*": 1, "hspace": 1,
             "hspace*": 1, "setlength": 2, "addcontentsline": 3, "texttt": 1,
             "section": 1, "subsection": 1, "subsubsection": 1, "section*": 1,
             "subsection*": 1, "subsubsection*": 1, "chapter": 1, "chapter*": 1, "url": 1,
             "newcommand": 2, "renewcommand": 2, "providecommand": 2, "index": 1,
             "color": 1, "nocite": 1, "bibliography": 1, "bibliographystyle": 1}
#: commands whose first braced argument is dropped and whose second is kept
DROP_FIRST = {"textcolor", "colorbox", "href"}
HEADINGS = {"section", "subsection", "subsubsection", "section*", "subsection*",
            "subsubsection*", "chapter", "chapter*"}
REFS = {"cref": "Ref", "Cref": "Ref", "ref": "Ref", "eqref": "Ref", "autoref": "Ref",
        "pageref": "Ref", "cpageref": "Ref", "Cpageref": "Ref", "crefrange": "Ref",
        "cite": "Cite", "citep": "Cite", "citet": "Cite", "Cite": "Cite"}
PARA_CMDS = {"par", "item", "paragraph", "paragraph*", "medskip", "bigskip", "smallskip",
             "noindent", "newline", "centering", "caption", "newpage", "clearpage"}
SPACE_CMDS = {",", ";", ":", "!", " ", "quad", "qquad", "allowbreak", "\\", "enspace",
              "thinspace", "nobreak", "linebreak", "\n", "\t"}
LITERAL_CMDS = {"%": "%", "&": "&", "#": "#", "_": "_", "{": "{", "}": "}", "$": "$",
                "dots": "\u2026", "ldots": "\u2026", "textellipsis": "\u2026",
                "S": "\u00a7", "-": ""}

_PLAIN = re.compile(r"[^$\\{}~\n`']+")
_CMD = re.compile(r"\\([A-Za-z]+\*?|[\s\S])")
_DOLLAR = re.compile(r"(?<!\\)\$")
_DOLLAR2 = re.compile(r"(?<!\\)\$\$")
_MATH_END_PUNCT = re.compile(r"([.,;])\s*(?:\\[,;:! ]\s*|\\q?quad\s*|\\[a-z]*space\s*)*$")


def blank_comments(text: str) -> str:
    """Every ``%`` comment replaced by spaces, offsets kept (``\\%`` is no comment)."""
    out = []
    for line in text.split("\n"):
        m = re.search(r"(?<!\\)(?:\\\\)*%", line)
        if m:
            cut = m.end() - 1
            line = line[:cut] + " " * (len(line) - cut)
        out.append(line)
    return "\n".join(out)


class Prose:
    """Extracted prose: ``text``, the source ``offsets`` of its characters, the source
    lines, and the statement environment of each character."""

    def __init__(self, text: str, offsets: List[int], stmt: List[int],
                 statements: List[Tuple[str, int]], line_starts: List[int]) -> None:
        self.text = text
        self.offsets = offsets
        self._stmt = stmt
        self.statements = statements          # (env, line of its \begin)
        self._line_starts = line_starts

    def line_of_offset(self, off: int) -> int:
        return bisect.bisect_right(self._line_starts, off)

    def line_at(self, i: int) -> int:
        """The 1-based source line of prose character ``i``."""
        if not self.offsets:
            return 1
        return self.line_of_offset(self.offsets[min(max(i, 0), len(self.offsets) - 1)])

    def statement_at(self, i: int) -> Optional[Tuple[str, int]]:
        """``(env, line of its \\begin)`` of the statement environment character ``i``
        lies in, or None."""
        if not self._stmt:
            return None
        k = self._stmt[min(max(i, 0), len(self._stmt) - 1)]
        return self.statements[k] if k >= 0 else None

    def source(self, a: int, b: int, src: str) -> str:
        """The source text of prose span ``[a, b)``, whitespace collapsed."""
        if a >= b or not self.offsets:
            return ""
        return re.sub(r"\s+", " ", src[self.offsets[a]:self.offsets[b - 1] + 1]).strip()


class _Scanner:
    def __init__(self, src: str, drop: Iterable[str], statement_envs: Iterable[str]) -> None:
        self.s = blank_comments(src)
        self.n = len(self.s)
        self.i = 0
        self.chars: List[str] = []
        self.offs: List[int] = []
        self.stmt: List[int] = []
        self.cur = -1                          # current statement index
        self.envs: List[Tuple[str, int]] = []   # (env, statement index before it)
        self.statements: List[Tuple[str, int]] = []
        self.stmt_envs = set(statement_envs or ())
        self.drop = dict(DROP_ARGS)
        for name in drop or ():
            self.drop[str(name).strip().lstrip("\\")] = 1
        self.nmath = 0
        self.line_starts = [0] + [m.end() for m in re.finditer("\n", src)]

    # -- output -----------------------------------------------------------------------
    def emit(self, text: str, off: int) -> None:
        k = len(text)
        self.chars.extend(text)
        self.offs.extend([off] * k)
        self.stmt.extend([self.cur] * k)

    def emit_run(self, a: int, b: int) -> None:
        self.chars.extend(self.s[a:b])
        self.offs.extend(range(a, b))
        self.stmt.extend([self.cur] * (b - a))

    def para(self, off: int) -> None:
        self.emit("\n\n", off)

    def math(self, off: int, content: str = "") -> None:
        self.nmath += 1
        tok = "MATHX%d" % self.nmath
        m = _MATH_END_PUNCT.search(content)
        self.emit(tok + (m.group(1) if m else ""), off)

    # -- reading ----------------------------------------------------------------------
    def _skip_ws(self, newlines: bool = True) -> int:
        j = self.i
        ws = " \t\n" if newlines else " \t"
        while j < self.n and self.s[j] in ws:
            j += 1
        return j

    def group(self, open_: str = "{", close: str = "}") -> str:
        """Skip the balanced group at ``self.i``; return its content."""
        depth, start = 0, self.i
        s = self.s
        j = self.i
        while j < self.n:
            c = s[j]
            if c == "\\":
                j += 2
                continue
            if c == open_:
                depth += 1
            elif c == close:
                depth -= 1
                if depth == 0:
                    self.i = j + 1
                    return s[start + 1:j]
            j += 1
        self.i = self.n
        return s[start + 1:]

    def opt_arg(self) -> Optional[str]:
        j = self._skip_ws(newlines=False)
        if j < self.n and self.s[j] == "[":
            self.i = j
            return self.group("[", "]")
        return None

    def brace_arg(self) -> Optional[str]:
        j = self._skip_ws()
        if j < self.n and self.s[j] == "{":
            self.i = j
            return self.group()
        return None

    def skip_past(self, pat: "re.Pattern[str]") -> str:
        m = pat.search(self.s, self.i)
        start = self.i
        if m is None:
            self.i = self.n
            return self.s[start:]
        self.i = m.end()
        return self.s[start:m.start()]

    # -- main loop --------------------------------------------------------------------
    def run(self) -> None:
        s = self.s
        while self.i < self.n:
            m = _PLAIN.match(s, self.i)
            if m:
                self.emit_run(self.i, m.end())
                self.i = m.end()
                continue
            c = s[self.i]
            start = self.i
            if c == "$":
                if s.startswith("$$", self.i):
                    self.i += 2
                    content = self.skip_past(_DOLLAR2)
                else:
                    self.i += 1
                    content = self.skip_past(_DOLLAR)
                self.math(start, content)
            elif c == "\\":
                if s.startswith("\\(", self.i) or s.startswith("\\[", self.i):
                    close = "\\)" if s[self.i + 1] == "(" else "\\]"
                    self.i += 2
                    content = self.skip_past(re.compile(re.escape(close)))
                    self.emit(" ", start)
                    self.math(start, content)
                    self.emit(" ", start)
                    continue
                cm = _CMD.match(s, self.i)
                if cm is None:                  # a backslash at the very end
                    self.i += 1
                    continue
                self.i = cm.end()
                self.command(cm.group(1), start)
            elif c in "{}":
                self.i += 1
            elif c == "~":
                self.emit(" ", start)
                self.i += 1
            elif c == "\n":
                j = self.i + 1
                while j < self.n and s[j] in " \t":
                    j += 1
                if j < self.n and s[j] == "\n":
                    self.para(start)
                else:
                    self.emit(" ", start)
                self.i += 1
            elif s.startswith("``", self.i) or s.startswith("''", self.i):
                self.emit('"', start)
                self.i += 2
            else:                               # a single ` or '
                self.emit(c, start)
                self.i += 1

    def command(self, name: str, start: int) -> None:
        if name in ("begin", "end"):
            env = (self.brace_arg() or "").strip()
            if name == "begin":
                if env in MATH_ENVS:
                    content = self.skip_past(re.compile(r"\\end\s*\{%s\}" % re.escape(env)))
                    self.emit(" ", start)
                    self.math(start, content)
                    self.emit(" ", start)
                    return
                if env in DROP_ENVS:
                    self.skip_past(re.compile(r"\\end\s*\{%s\}" % re.escape(env)))
                    return
                self.envs.append((env, self.cur))
                if env in self.stmt_envs:
                    self.statements.append((env, bisect.bisect_right(self.line_starts,
                                                                      start)))
                    self.cur = len(self.statements) - 1
                self.opt_arg()                  # a statement title or list options
                for _ in range(SPEC_ENVS.get(env, 0)):
                    self.brace_arg()
                self.para(start)
                return
            self.para(start)
            for k in range(len(self.envs) - 1, -1, -1):
                if self.envs[k][0] == env:
                    self.cur = self.envs[k][1]
                    del self.envs[k:]
                    break
            return
        if name in REFS:
            self.opt_arg()
            self.opt_arg()
            self.brace_arg()
            self.emit(REFS[name], start)
            return
        if name in self.drop:
            if name in HEADINGS:
                self.para(start)
            self.opt_arg()
            for _ in range(self.drop[name]):
                self.brace_arg()
            if name in HEADINGS:
                self.para(start)
            return
        if name in DROP_FIRST:
            self.brace_arg()
            return
        if name in PARA_CMDS:
            self.para(start)
            if name == "item":
                self.opt_arg()
            elif name.startswith("paragraph"):
                self.brace_arg()                # a run-in title
            elif name == "caption":
                self.opt_arg()
            return
        if name in SPACE_CMDS:
            self.emit(" ", start)
            if name == "\\":
                self.opt_arg()                  # \\[2pt]
            return
        if name in LITERAL_CMDS:
            self.emit(LITERAL_CMDS[name], start)
            return
        # any other command: its name goes, its argument text is scanned as text


def _collapse(chars: List[str], offs: List[int], stmt: List[int]
              ) -> Tuple[str, List[int], List[int]]:
    """Collapse whitespace: paragraphs separated by one blank line, words by one space."""
    raw = "".join(chars)
    out: List[str] = []
    o_offs: List[int] = []
    o_stmt: List[int] = []
    prev_end = 0
    for m in re.finditer(r"\S+", raw):
        a, b = m.start(), m.end()
        if out:
            gap = raw[prev_end:a]
            # a paragraph break; else one space, none before closing punctuation
            sep = "\n\n" if "\n" in gap else ("" if raw[a] in ".,;:!?)" else " ")
            out.append(sep)
            o_offs.extend([offs[a]] * len(sep))
            o_stmt.extend([stmt[a]] * len(sep))
        out.append(m.group())
        o_offs.extend(offs[a:b])
        o_stmt.extend(stmt[a:b])
        prev_end = b
    return "".join(out), o_offs, o_stmt


def extract(src: str, drop_macros: Iterable[str] = (),
            statement_envs: Iterable[str] = ()) -> Prose:
    """The prose of one section file's source (see the module doc)."""
    src = src.replace("\r\n", "\n").replace("\r", "\n")
    sc = _Scanner(src, drop_macros, statement_envs)
    sc.run()
    text, offs, stmt = _collapse(sc.chars, sc.offs, sc.stmt)
    return Prose(text, offs, stmt, sc.statements, sc.line_starts)


def note_macros(author: Optional[dict]) -> List[str]:
    """The names (no backslash) of every margin-note macro of an ``author`` block's
    ``noteMacros`` (human, coauthors, machine, and any other kind)."""
    notes = (author or {}).get("noteMacros") if isinstance(author, dict) else None
    out: List[str] = []
    if isinstance(notes, dict):
        for names in notes.values():
            if isinstance(names, str):
                names = [names]
            for name in names or ():
                name = str(name).strip().lstrip("\\")
                if name and name not in out:
                    out.append(name)
    return out


# --------------------------------------------------------------------------------------
# Sentences
# --------------------------------------------------------------------------------------

#: words that end with a period without ending a sentence (lower case, no final period);
#: never "ref" or "cite", which would swallow the end of "... by Ref." (the tokens)
ABBREVIATIONS = {
    "e.g", "i.e", "cf", "resp", "viz", "vs", "al", "cit", "loc", "op", "ibid",
    "p", "pp", "ch", "chap", "sec", "secs", "thm", "thms", "prop", "props", "lem", "lems",
    "cor", "cors", "def", "defn", "defs", "eq", "eqs", "eqn", "fig", "figs", "no", "nos",
    "vol", "vols", "ed", "eds", "approx", "esp", "ca", "rem", "ex", "exs",
    "mr", "mrs", "ms", "dr", "prof", "st", "w.r.t", "a.e", "s.t",
}
_END = re.compile(r"[.!?][\"')\]]*(?=\s|$)")
_WORD_BEFORE = re.compile(r"([A-Za-z][A-Za-z.]*)\.$")


def _is_abbreviation(text: str, dot: int) -> bool:
    """Whether the ``.`` at ``dot`` closes an abbreviation. A single capital is not one:
    "Theorem A. Then ..." ends a sentence (names are citations, read as ``Cite``)."""
    m = _WORD_BEFORE.search(text, max(0, dot - 12), dot + 1)
    return bool(m) and m.group(1).lower() in ABBREVIATIONS


def sentences(text: str) -> List[Tuple[int, int]]:
    """``(start, end)`` of every sentence of ``text`` (prose from ``extract``)."""
    out: List[Tuple[int, int]] = []
    for pa, pb in paragraphs(text):
        start = pa
        for m in _END.finditer(text, pa, pb):
            j = m.end()
            while j < pb and text[j].isspace():
                j += 1
            if j >= pb:
                break
            nxt = text[j]
            if nxt.islower():
                continue
            if text[m.start()] == "." and _is_abbreviation(text, m.start()):
                continue
            out.append((start, m.end()))
            start = j
        if start < pb:
            out.append((start, pb))
    return out


def paragraphs(text: str) -> List[Tuple[int, int]]:
    """``(start, end)`` of every paragraph (separated by a blank line)."""
    out = []
    pos = 0
    for m in re.finditer(r"\n\s*\n", text):
        if m.start() > pos:
            out.append((pos, m.start()))
        pos = m.end()
    if pos < len(text):
        out.append((pos, len(text)))
    return out


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------

def _author_block(path: Optional[str]) -> Optional[dict]:
    if not path:
        return None
    with open(path, encoding="utf-8-sig") as fh:
        data = json.load(fh)
    block = data.get("author") if isinstance(data, dict) else None
    return block if isinstance(block, dict) else None


def main(argv: Optional[Sequence[str]] = None) -> int:
    import argparse
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(description="A LaTeX section file as plain prose.")
    ap.add_argument("file")
    ap.add_argument("--config", default=None, help="a home's .claude/academy.json")
    ap.add_argument("--sentences", action="store_true",
                    help="one sentence per line, prefixed by its tex line and a tab")
    ap.add_argument("--map", action="store_true",
                    help="also print the source line of every character (JSON)")
    args = ap.parse_args(argv)
    try:
        block = _author_block(args.config)
        with open(args.file, encoding="utf-8", newline="") as fh:
            src = fh.read()
    except (OSError, ValueError) as exc:
        print("tex2prose: %s" % exc, file=sys.stderr)
        return 2
    theorems = (block or {}).get("theorems") or {}
    prose = extract(src, note_macros(block),
                    (theorems.get("all") or ()) if isinstance(theorems, dict) else ())
    if args.sentences:
        for a, b in sentences(prose.text):
            print("%d\t%s" % (prose.line_at(a), prose.text[a:b]))
        return 0
    print(prose.text)
    if args.map:
        print(json.dumps([prose.line_at(i) for i in range(len(prose.text))]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
