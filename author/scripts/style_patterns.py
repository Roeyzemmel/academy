#!/usr/bin/env python3
"""style_patterns -- the style pattern table and its run over a section's prose (#141).

The plugin's rows are ``references/style-patterns.md`` (each citing its line of the
academy's ``writing-style.md``); a paper adds, replaces or switches off rows in its own
``.claude/rules/style.md`` under ``## Style patterns``, in the same seven columns
(``id | pattern | scope | test | level | source | message``). ``check_paper.py`` reports
the hits as W6 warnings, never blocking.

    default_rows()              the plugin's rows
    load_rows(path)             (rows, problems) of every pattern table in a Markdown file
    merge(base, extra)          base with extra's rows added / replacing by id / switched off
    check(prose, rows)          the hits over a ``tex2prose.Prose``
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import tex2prose

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TABLE = os.path.join(os.path.dirname(HERE), "references", "style-patterns.md")
COLUMNS = ("id", "pattern", "scope", "test", "level", "source", "message")
SCOPES = ("sentence", "paragraph")
LEVELS = ("W", "off")
_TEST = re.compile(r"^(start|match|count>(\d+))$")
_SOURCE = re.compile(r'^(?P<file>[^\s:]+):(?P<line>\d+)(?:\s+"(?P<quote>.*)")?$')


@dataclass
class Row:
    id: str
    pattern: str
    scope: str
    test: str
    level: str
    source: str
    message: str
    regex: "re.Pattern[str]"

    @property
    def limit(self) -> int:
        m = _TEST.match(self.test)
        return int(m.group(2)) if m and m.group(2) else 0

    def source_ref(self) -> Optional[Tuple[str, int, str]]:
        """``(file, line, quoted words)`` of the source cell, or None."""
        m = _SOURCE.match(self.source)
        if not m:
            return None
        return (m.group("file"), int(m.group("line")),
                (m.group("quote") or "").replace('\\"', '"'))


@dataclass
class Hit:
    rule: str
    line: int                  # the tex line (of the sentence start, or the match)
    sentence: str              # the prose of the unit
    tex: str                   # the unit's tex source, whitespace collapsed
    message: str
    statement: Optional[Tuple[str, int]]   # (env, \begin line) when in statement text
    key: str                   # a line-free key: the rule and the unit's prose


def _cells(line: str) -> List[str]:
    """The cells of a Markdown table row; ``\\|`` is a pipe inside a cell."""
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    parts = re.split(r"(?<!\\)\|", body)
    return [p.strip().replace("\\|", "|") for p in parts]


def _unquote(cell: str) -> str:
    if len(cell) >= 2 and cell.startswith("`") and cell.endswith("`"):
        return cell[1:-1]
    return cell


def parse_rows(text: str, where: str = "") -> Tuple[List[Row], List[str]]:
    """Every row of every table in ``text`` whose header is the seven columns."""
    rows: List[Row] = []
    problems: List[str] = []
    lines = text.splitlines()
    k = 0
    while k < len(lines):
        head = lines[k]
        if head.lstrip().startswith("|") and \
                tuple(c.lower() for c in _cells(head)) == COLUMNS:
            k += 2                              # the header and its |---| line
            while k < len(lines) and lines[k].lstrip().startswith("|"):
                row, problem = _parse_row(lines[k], "%s:%d" % (where, k + 1))
                if row is not None:
                    rows.append(row)
                if problem:
                    problems.append(problem)
                k += 1
            continue
        k += 1
    return rows, problems


def _parse_row(line: str, where: str) -> Tuple[Optional[Row], str]:
    cells = _cells(line)
    if len(cells) != len(COLUMNS):
        return None, "%s: %d cells, not %d" % (where, len(cells), len(COLUMNS))
    rid, pattern, scope, test, level, source, message = cells
    pattern = _unquote(pattern)
    if not re.match(r"^[A-Za-z][\w-]*$", rid):
        return None, "%s: bad id %r" % (where, rid)
    if level not in LEVELS:
        return None, "%s: %s: level %r is not W or off" % (where, rid, level)
    if level == "off":
        return Row(rid, pattern, scope, test, level, source, message, re.compile("(?!)")), ""
    if scope not in SCOPES:
        return None, "%s: %s: scope %r is not sentence or paragraph" % (where, rid, scope)
    if not _TEST.match(test):
        return None, "%s: %s: test %r is not start, match or count>N" % (where, rid, test)
    try:
        regex = re.compile(pattern)
    except re.error as exc:
        return None, "%s: %s: the pattern does not compile (%s)" % (where, rid, exc)
    return Row(rid, pattern, scope, test, level, source, message, regex), ""


def load_rows(path: str) -> Tuple[List[Row], List[str]]:
    """``(rows, problems)`` of the pattern tables of the Markdown file ``path``
    (``([], [])`` when it is missing)."""
    try:
        with open(path, encoding="utf-8-sig") as fh:
            text = fh.read()
    except OSError:
        return [], []
    return parse_rows(text, os.path.basename(path))


_DEFAULT: Optional[List[Row]] = None


def default_rows() -> List[Row]:
    """The plugin's rows (``references/style-patterns.md``)."""
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT, _problems = load_rows(DEFAULT_TABLE)
    return list(_DEFAULT)


def merge(base: Sequence[Row], extra: Sequence[Row]) -> List[Row]:
    """``base`` with ``extra``'s rows: a new id is added, an id already there is replaced,
    and a row of level ``off`` removes its id."""
    out = list(base)
    for row in extra:
        out = [r for r in out if r.id != row.id]
        if row.level != "off":
            out.append(row)
    return out


def _unit_key(rule: str, prose: str) -> str:
    norm = re.sub(r"MATHX\d+", "MATHX", prose)
    norm = re.sub(r"\s+", " ", norm).strip()
    return hashlib.sha1(("%s\n%s" % (rule, norm)).encode("utf-8")).hexdigest()[:8]


def check(prose: "tex2prose.Prose", rows: Sequence[Row], src: Optional[str] = None
          ) -> List[Hit]:
    """The hits of ``rows`` over ``prose``, in text order. ``src`` (the file's source)
    gives each hit its tex; without it the prose stands in."""
    text = prose.text
    units = {"sentence": tex2prose.sentences(text), "paragraph": tex2prose.paragraphs(text)}
    hits: List[Tuple[int, int, Hit]] = []
    for order, row in enumerate(rows):
        if row.level == "off":
            continue
        for a, b in units[row.scope]:
            unit = text[a:b]
            at: Optional[int] = None
            if row.test == "start":
                m = row.regex.match(unit)
                if m and m.group().strip():
                    at = a
            elif row.test == "match":
                m = row.regex.search(unit)
                if m:
                    at = a + m.start()
            else:
                found = list(row.regex.finditer(unit))
                if len(found) > row.limit:
                    at = a + found[0].start()
            if at is None:
                continue
            tex = prose.source(a, b, src) if src is not None else unit
            hits.append((at, order, Hit(row.id, prose.line_at(at), unit, tex, row.message,
                                        prose.statement_at(a), _unit_key(row.id, unit))))
    hits.sort(key=lambda h: (h[0], h[1]))
    return [h[2] for h in hits]
