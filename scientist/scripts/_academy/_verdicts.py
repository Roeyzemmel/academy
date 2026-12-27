"""The ``items:`` / ``steps:`` line of a review record: one strict reader (#195).

The decision table (``expert/scripts/decision_table.py``), the registry's keeper
(``academy/registry/core/grounds.py``) and the hook that lands a verdict
(``expert/scripts/land_verdict.py``) read the line here. Two readers of one grammar differed
on ``C1 CONFIRMED (on fable)``, ``C1 CONFIRMED, modulo x`` or ``modulo [x, y]``, so the table
proposed what the keeper refused.

The grammar: entries separated by ``;``, each ``KEY VERDICT [modulo a, b]``. ``KEY:`` and an
``it:`` prefix on a paper label are read past, the verdict word may be in any case, the inputs
may stand in one flow list ``[a, b]``, and a bracket protects the ``,`` and ``;`` inside it
(``x (a; b)`` is one input). Everything else is a problem, never a guess.
"""

import re

from ._pins import unquoted

PROOF_WORDS = ("CONFIRMED", "PLAUSIBLE", "GAP", "DISPROVED")     # strongest first
NO_ENTRIES = ("", "none", "-", "n/a", "[]", "null")
_ENTRY_OPEN, _ENTRY_CLOSE = "([{", ")]}"
_RE_ENTRY_WORD = re.compile(r"\b(?:%s)\b" % "|".join(PROOF_WORDS))
_RE_ENTRY_MODULO = re.compile(r"(?i)^modulo\b\s*")
#: a line that starts another field of a review record (their names are lower case)
_RE_RECORD_FIELD = re.compile(r"^[a-z][a-z0-9_]*\s*:")
#: ``C1-C3``, ``C1 to C3``: a range of numbered items
_RE_ITEM_RANGE = re.compile(r"(?i)(?<![\w#])([a-z]+)(\d+)\W*?(?:[-\u2013\u2014]|\.\.+|\bto\b)"
                            r"\W*?([a-z]*)(\d+)(?!\w)")


def split_outside_brackets(s, seps):
    """``s`` split at the characters ``seps`` outside brackets, blanks dropped."""
    out, depth, cur = [], 0, []
    for ch in str(s):
        if ch in seps and depth == 0:
            out.append("".join(cur))
            cur = []
            continue
        depth += (ch in _ENTRY_OPEN) - (ch in _ENTRY_CLOSE and depth > 0)
        cur.append(ch)
    out.append("".join(cur))
    return [x.strip() for x in out if x.strip()]


def _balanced(s):
    stack = []
    for ch in s:
        if ch in _ENTRY_OPEN:
            stack.append(_ENTRY_CLOSE[_ENTRY_OPEN.index(ch)])
        elif ch in _ENTRY_CLOSE and (not stack or stack.pop() != ch):
            return False
    return not stack


def weakest_word(words):
    """The weakest of the verdict ``words`` ('' for none)."""
    known = [w for w in words if w in PROOF_WORDS]
    return max(known, key=PROOF_WORDS.index) if known else ""


def _entry_inputs(rest):
    """``(inputs, why)`` of what follows an entry's verdict; ``why`` when it is not
    ``modulo ids``."""
    if not rest:
        return [], ""
    if not _RE_ENTRY_MODULO.match(rest):
        return [], "after the verdict only `modulo ids`"
    s = _RE_ENTRY_MODULO.sub("", rest, count=1).strip()
    why = ""
    if not s:
        why = "`modulo` names no input"
    elif not _balanced(s):
        why = "its brackets do not match"
    elif _RE_ENTRY_WORD.search(s):
        why = "a second verdict word among its inputs (one entry per item, separated by `;`)"
    if s.startswith("[") and s.endswith("]") and _balanced(s[1:-1]):
        s = s[1:-1]             # a flow list [a, b], not a pinpoint "x [Thm 11]"
    out = []
    for x in split_outside_brackets(s, ",;"):
        x = unquoted(x)
        if x and x.lower() not in NO_ENTRIES and x not in out:
            out.append(x)
    return out, why


def read_verdict_line(v, what="items", key_ok=None, key_hint=""):
    """``(entries, bad)`` of an ``items:`` or ``steps:`` line: ``entries`` a list of
    ``(key, word, inputs)`` in order, ``bad`` a list of ``{"part", "why", "key", "word",
    "inputs"}``, the parts that are not an entry, each with what can still be read of it
    (``word`` the weakest verdict word it holds, '' for none), so that a reader may lower a
    word by it and never raise one. ``key_ok`` tests a key (``key_hint`` says what it must
    be)."""
    s = str(v or "").strip()
    if s.lower() in NO_ENTRIES:
        return [], []
    entries, bad = [], []
    for part in split_outside_brackets(s, ";"):
        toks = part.split(None, 2)
        key = toks[0].rstrip(":")
        if what == "items" and key.startswith("it:"):
            key = key[3:]
        word = toks[1].upper() if len(toks) > 1 else ""
        inputs, why = [], ""
        if not key or word not in PROOF_WORDS:
            why = "no key and verdict word at its start"
        elif key_ok is not None and not key_ok(key):
            why = "%s is not %s" % (key, key_hint)
        else:
            inputs, why = _entry_inputs(toks[2].strip() if len(toks) > 2 else "")
        if why:
            low = weakest_word([word] + _RE_ENTRY_WORD.findall(part) +
                               ([w for w in PROOF_WORDS if re.match(w + r"\b", word)]))
            bad.append({"part": part, "why": why, "key": key, "word": low, "inputs": inputs})
        else:
            entries.append((key, word, inputs))
    return entries, bad


def verdict_entries(v, what="items", key_ok=None, key_hint=""):
    """``({key: {"verdict", "modulo"}}, problems)`` of the line. A part that is no entry is
    a problem and gives its key, when it has a legal one and a verdict word, no stronger a
    word than it holds; a key given twice is a problem and keeps the weaker word and both
    lists of inputs. A line with a problem supports nothing (the table's rule)."""
    entries, bad = read_verdict_line(v, what, key_ok, key_hint)
    problems = ["%s entry %r is not `KEY VERDICT [modulo ids]`: %s" % (what, b["part"], b["why"])
                for b in bad]
    out = {}
    for key, word, inputs in entries + [(b["key"], b["word"], b["inputs"]) for b in bad]:
        if not key or not word or (key_ok is not None and not key_ok(key)):
            continue
        old = out.get(key)
        if old:
            problems.append("%s entry %s is given twice" % (what, key))
            word = weakest_word([word, old["verdict"]])
            inputs = old["modulo"] + [x for x in inputs if x not in old["modulo"]]
        out[key] = {"verdict": word, "modulo": list(inputs)}
    return out, problems


def line_words(v):
    """Every verdict word written in the line, in its order: what a run whose line cannot
    be read has said at least once."""
    return _RE_ENTRY_WORD.findall(str(v or ""))


def speaks_of(s, key):
    """Whether ``s`` speaks of item ``key``: the key as a word (in any case or decoration,
    not as the pointer of an input, ``x#C1``), or a range of items that contains it."""
    if re.search(r"(?i)(?<![\w#-])%s(?!\w|-(?!(?:%s)\b)\w)"
                 % (re.escape(key), "|".join(PROOF_WORDS)), s):
        return True
    m = re.match(r"^([A-Za-z]+)(\d+)$", key)
    return bool(m) and any(
        r.group(1).lower() == m.group(1).lower() == (r.group(3) or r.group(1)).lower()
        and int(r.group(2)) <= int(m.group(2)) <= int(r.group(4))
        for r in _RE_ITEM_RANGE.finditer(s))


def item_word(line, key):
    """``(verdict, modulo, problem)``: a run's word on item ``key`` in its ``items:`` line.
    ``(None, [], None)`` when the line does not speak of it; ``problem`` when it does in
    any other form than an entry of its own: an entry that cannot be read, two entries, a
    list, a range, a decorated or differently written key, an entry run into another one's
    inputs."""
    entries, bad = read_verdict_line(line)
    for b in bad:
        if b["key"] == key or speaks_of(b["part"], key):
            return None, [], ("its items entry %r is not `KEY VERDICT [modulo ids]` (%s), and it "
                              "speaks of item %s" % (b["part"], b["why"], key))
    for k, _w, _m in entries:
        if k != key and speaks_of(k, key):
            return None, [], ("its items entry for %s is not written `%s VERDICT [modulo ids]`, "
                              "and it speaks of item %s" % (k, key, key))
    hits = [(w, m) for k, w, m in entries if k == key]
    if not hits:
        return None, [], None
    if len(hits) > 1:
        return None, [], "its items line gives item %s twice" % key
    return hits[0][0], hits[0][1], None


def items_line(text):
    """The ``items:`` value of a review record's leading frontmatter; '' when there is
    none. Everything up to the next field belongs to it, however it is laid out (wrapped,
    a YAML list or map), and a second ``items:`` line is joined on: the reader refuses
    what is not an entry, so nothing said of an item is passed over here."""
    lines = str(text or "").replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return ""
    vals, inside = [], False
    for ln in lines[1:]:
        if ln.strip() == "---":
            break
        if re.match(r"^items\s*:", ln):
            vals.append([ln.split(":", 1)[1].strip()])
            inside = True
        elif _RE_RECORD_FIELD.match(ln):
            inside = False
        elif inside:
            vals[-1].append(ln.strip())
    out = []
    for v in vals:
        s = " ".join(v).strip()
        out.append(s[1:-1] if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"" else s)
    return "; ".join(x for x in out if x)
