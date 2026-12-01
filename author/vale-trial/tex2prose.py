#!/usr/bin/env python3
"""tex2prose: LaTeX section file -> plain prose for a prose linter, with a line map.

Trial extractor for academy issue #141 (phase 0). Not a LaTeX parser: a scanner that is
good enough for the paper's section files.

- inline and display math -> the placeholder token MATHX<n>, numbered (so a sentence that begins with a
  symbol begins with MATHX);
- \\cref/\\Cref/\\ref/\\eqref -> "Ref" (a word, as in the PDF: "Lemma 3"), \\cite -> "Cite" (a bare word: "[cite]: ..." or "(cite): ..." at a line start makes Vale lose the line in Markdown);
- margin notes (the macros of the home's author.noteMacros, given with --notes), \\label,
  figure inclusion, section titles and environment options are dropped with their arguments;
- other commands lose their name and keep their braced text (\\emph{x} -> x, \\Added{x} -> x);
- \\item, \\begin{env}, \\end{env}, \\par and blank lines become paragraph breaks, so an item
  or a statement starts a new sentence;
- comments are dropped.

The output is Markdown with no markup, not plain text: Vale 3.13.1 does not split sentences
at a blank line in a .txt file (an item ending with ";" ran into the next), while a Markdown
paragraph is its own block. Leading spaces are dropped (an indented line would be code).

Writes <out>.md and <out>.map.json: for every output line, the list of source line numbers
(1-based) of its characters, so a finding at (line, column) maps back exactly.

usage: tex2prose.py SRC.tex OUT_STEM [--notes ACADEMY_JSON]
  --notes: a home's .claude/academy.json; the macros of its author.noteMacros (human,
           coauthors, machine) are dropped with their argument. Without it, notes stay in.
"""
import json
import re
import sys

MATH_ENVS = {"equation", "equation*", "align", "align*", "gather", "gather*", "multline",
             "multline*", "eqnarray", "eqnarray*", "displaymath", "math", "tikzcd",
             "pmatrix", "psmallmatrix", "array", "cases", "aligned", "split"}
DROP_ENVS = {"tikzpicture", "comment"}
# commands whose arguments are dropped entirely (number of braced args to drop)
DROP_ARGS = {"label": 1, "includestandalone": 1, "includegraphics": 1, "input": 1,
             "hypertarget": 1, "vspace": 1, "hspace": 1, "setlength": 2, "addcontentsline": 3,
             "texttt": 1,
             "section": 1, "subsection": 1, "subsubsection": 1, "section*": 1,
             "subsection*": 1, "subsubsection*": 1, "chapter": 1, "url": 1, "phantomsection": 0,
             "newcommand": 2, "renewcommand": 2, "index": 1, "footnotemark": 0}
REFS = {"cref": "Ref", "Cref": "Ref", "ref": "Ref", "eqref": "Ref", "autoref": "Ref",
        "pageref": "Ref", "cite": "Cite", "citep": "Cite", "citet": "Cite"}
PARA_CMDS = {"par", "item", "paragraph", "medskip", "bigskip", "smallskip", "noindent",
             "newline", "centering", "caption"}
SPACE_CMDS = {",", ";", ":", "!", " ", "quad", "qquad", "allowbreak", "\\", "enspace",
              "thinspace", "nobreak"}


def strip_comments(src):
    out = []
    for line in src.split("\n"):
        m = re.search(r"(?<!\\)%", line)
        out.append(line[: m.start()] if m else line)
    return "\n".join(out)


class Scanner:
    def __init__(self, src):
        self.s = strip_comments(src)
        self.i = 0
        self.line = 1
        self.out = []      # output characters
        self.lines = []    # source line of each output character
        self.nmath = 0

    # --- low level ---------------------------------------------------------------------
    def emit(self, text, line=None):
        for ch in text:
            self.out.append(ch)
            self.lines.append(line if line is not None else self.line)

    def para(self):
        self.emit("\n\n")

    def adv(self, n=1):
        for _ in range(n):
            if self.i < len(self.s):
                if self.s[self.i] == "\n":
                    self.line += 1
                self.i += 1

    def skip_ws(self):
        while self.i < len(self.s) and self.s[self.i] in " \t\n":
            self.adv()

    def group(self, open_="{", close="}"):
        """Skip a balanced group starting at self.i (which must be open_); return its text."""
        assert self.s[self.i] == open_
        depth, start = 0, self.i
        while self.i < len(self.s):
            c = self.s[self.i]
            if c == "\\":
                self.adv(2)
                continue
            if c == open_:
                depth += 1
            elif c == close:
                depth -= 1
                if depth == 0:
                    self.adv()
                    return self.s[start + 1: self.i - 1]
            self.adv()
        return self.s[start + 1:]

    def opt_arg(self):
        j = self.i
        while j < len(self.s) and self.s[j] in " \t":
            j += 1
        if j < len(self.s) and self.s[j] == "[":
            while self.i < j:
                self.adv()
            self.group("[", "]")
            return True
        return False

    def brace_arg(self):
        j = self.i
        while j < len(self.s) and self.s[j] in " \t\n":
            j += 1
        if j < len(self.s) and self.s[j] == "{":
            while self.i < j:
                self.adv()
            return self.group()
        return None

    def skip_to(self, pat):
        m = re.compile(pat).search(self.s, self.i)
        end = m.end() if m else len(self.s)
        while self.i < end:
            self.adv()

    def math(self, line, pad=True):
        # numbered, so that every sentence's text is unique: Vale locates a sentence-scope
        # match by searching for its text, and two identical sentences ("MATHX.") would be
        # reported at the first one's line
        self.nmath += 1
        tok = "MATHX%d" % self.nmath
        self.emit(" %s " % tok if pad else tok, line)

    # --- main loop ---------------------------------------------------------------------
    def run(self):
        s = self.s
        while self.i < len(s):
            c = s[self.i]
            if c == "$":
                line = self.line
                if s.startswith("$$", self.i):
                    self.adv(2)
                    self.skip_to(r"(?<!\\)\$\$")
                else:
                    self.adv()
                    self.skip_to(r"(?<!\\)\$")
                self.math(line, pad=False)
                continue
            if c == "\\":
                if s.startswith("\\(", self.i) or s.startswith("\\[", self.i):
                    line, close = self.line, ("\\)" if s[self.i + 1] == "(" else "\\]")
                    self.adv(2)
                    self.skip_to(re.escape(close))
                    self.math(line)
                    continue
                m = re.compile(r"\\([A-Za-z]+\*?|[\s\S])").match(s, self.i)
                name = m.group(1)
                line = self.line
                self.adv(len(m.group(0)))
                self.command(name, line)
                continue
            if c in "{}":
                self.adv()
                continue
            if c == "~":
                self.emit(" ")
                self.adv()
                continue
            if c == "\n":
                # blank line = paragraph break
                j = self.i + 1
                while j < len(s) and s[j] in " \t":
                    j += 1
                if j < len(s) and s[j] == "\n":
                    self.para()
                else:
                    self.emit("\n")
                self.adv()
                continue
            if s.startswith("``", self.i) or s.startswith("''", self.i):
                self.emit('"')
                self.adv(2)
                continue
            if s.startswith("---", self.i):
                self.emit("\u2014")
                self.adv(3)
                continue
            if s.startswith("--", self.i):
                self.emit("\u2013")
                self.adv(2)
                continue
            self.emit(c)
            self.adv()
        return "".join(self.out), self.lines

    def command(self, name, line):
        if name in ("begin", "end"):
            env = self.brace_arg() or ""
            if name == "begin" and env in MATH_ENVS:
                self.skip_to(r"\\end\{" + re.escape(env) + r"\}")
                self.math(line)
                return
            if name == "begin" and env in DROP_ENVS:
                self.skip_to(r"\\end\{" + re.escape(env) + r"\}")
                return
            if name == "begin":
                self.opt_arg()  # statement title or list options: not a sentence
            self.para()
            return
        if name in REFS:
            self.opt_arg()
            self.opt_arg()
            self.brace_arg()
            self.emit(REFS[name], line)
            return
        if name in DROP_ARGS:
            if name.startswith(("sub", "sec", "chap")):
                self.para()
            self.opt_arg()
            for _ in range(DROP_ARGS[name]):
                self.brace_arg()
            return
        if name in PARA_CMDS:
            self.para()
            if name == "item":
                self.opt_arg()
            if name == "paragraph":
                self.brace_arg()  # run-in title dropped
            return
        if name in SPACE_CMDS or name.isspace():
            self.emit(" ", line)
            return
        if name in ("%", "&", "#", "_", "{", "}", "$"):
            self.emit(name, line)
            return
        if name in ("dots", "ldots", "cdots"):
            self.emit("\u2026", line)
            return
        if name == "S":
            self.emit("\u00a7", line)
            return
        # any other command: drop its name, keep its argument text (scanned normally)


def load_notes(path):
    with open(path, encoding="utf-8") as f:
        macros = json.load(f).get("author", {}).get("noteMacros", {})
    for names in macros.values():
        for name in names:
            DROP_ARGS[name.lstrip("\\")] = 1


def main():
    args = sys.argv[1:]
    if "--notes" in args:
        k = args.index("--notes")
        load_notes(args[k + 1])
        del args[k: k + 2]
    src_path, stem = args[0], args[1]
    with open(src_path, encoding="utf-8") as f:
        src = f.read().replace("\r\n", "\n")
    text, lines = Scanner(src).run()
    # collapse runs of 3+ newlines to 2, and runs of spaces, keeping the map in step
    out_chars, out_lines = [], []
    nl = 0
    for ch, ln in zip(text, lines):
        if ch == "\n":
            nl += 1
            if nl > 2:
                continue
        else:
            nl = 0
        if ch in " \t" and (not out_chars or out_chars[-1] in " \t\n"):
            continue  # runs of spaces, and leading spaces (an indented line is code in Markdown)
        out_chars.append(ch)
        out_lines.append(ln)
    # one line per paragraph: a single newline becomes a space (the map is per character, so
    # nothing is lost), because Vale 3.13.1 drops a sentence-scope match on a Markdown line
    # that starts with "(Ref): ..." or "(Cite): ..."
    for k, ch in enumerate(out_chars):
        if ch == "\n" and (k == 0 or out_chars[k - 1] != "\n") and \
                (k + 1 == len(out_chars) or out_chars[k + 1] != "\n"):
            out_chars[k] = " "
    text = "".join(out_chars)
    # map: per output line, the source line of each column (1-based columns)
    cmap, cur = [], []
    for ch, ln in zip(text, out_lines):
        if ch == "\n":
            cmap.append(cur or [ln])
            cur = []
        else:
            cur.append(ln)
    cmap.append(cur or [out_lines[-1] if out_lines else 1])
    with open(stem + ".md", "w", encoding="utf-8") as f:
        f.write(text)
    with open(stem + ".map.json", "w", encoding="utf-8") as f:
        json.dump(cmap, f)


if __name__ == "__main__":
    main()
