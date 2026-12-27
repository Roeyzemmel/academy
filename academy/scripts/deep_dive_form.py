"""deep_dive_form.py -- the form of the explainer's page file (academy #186).

A library of deep_dive_page.py, with no command line. ``problems(page)`` reads every field
the writer gives, once, before anything is numbered or rendered, and says of each bad one
where it stands (``sections[1].blocks[3].controls[0].range``) and what it must be. A page
that passes holds only the known fields, each of its type; keys and control names are plain
words, so they are safe as ids and in the page's script. The format is
``references/deep-dive-page.md``.
"""

import re

#: the environments of a statement: a closed list, so that the word shown is one of ours.
#: CLAIMS assert something. Of the others a remark, an example and a construction may, and
#: a script cannot tell, so without a record they are marked "not reviewed" (ASIDES).
CLAIMS = ("theorem", "proposition", "lemma", "corollary", "claim", "conjecture", "fact",
          "observation", "statement")
ASIDES = ("remark", "example", "construction")
SETTINGS = ("definition", "notation", "setting", "convention", "question", "problem")
TYPES = CLAIMS + ASIDES + SETTINGS

RE_KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
RE_REFKEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+:-]*$")
RE_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
RE_MACRO = re.compile(r"^\\([A-Za-z]+|[^A-Za-z\s])$")
RE_ID = re.compile(r"^[a-z][a-z0-9]*:[^\s\[\]|<>\"&]+$")


def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) < 1e9


def _text(x):
    return isinstance(x, str) or (isinstance(x, list) and all(isinstance(y, str) for y in x))


def _strings(x):
    return isinstance(x, list) and all(isinstance(y, str) for y in x)


def _match(rx, what):
    return (lambda x: isinstance(x, str) and bool(rx.match(x))), what


TEXT = _text, "text, or a list of lines"
LINE = (lambda x: isinstance(x, str) and "\n" not in x), "one line of text"
FLAG = (lambda x: isinstance(x, bool)), "true or false"
KEY = _match(RE_KEY, "a word of letters, digits, - and _, beginning with a letter")
ID = _match(RE_ID, "a record's id, such as \"s1:GEO-1\"")
NAME = _match(RE_NAME, "a name the figure's code can use (v.name)")
STRINGS = _strings, "a list of strings"
LIST = (lambda x: isinstance(x, list)), "a list"
OBJECT = (lambda x: isinstance(x, dict)), "an object"
NUMBER = _is_number, "a number"
VALUE = (lambda x: isinstance(x, str) or _is_number(x)), "a number, or one of the choices"
TYPE = (lambda x: isinstance(x, str) and x.lower() in TYPES), \
    "one of " + ", ".join(t.capitalize() for t in TYPES)

FIGURE = {"figure": KEY, "alt": TEXT, "caption": TEXT, "draw": TEXT, "controls": LIST}
BLOCK = {
    "text": {"text": TEXT}, "idea": {"idea": TEXT}, "figure": FIGURE,
    "statement": {"statement": KEY, "type": TYPE, "title": LINE, "short": LINE, "text": TEXT,
                  "main": FLAG, "id": ID, "part_of": ID, "step": LINE, "status": LINE,
                  "uses": STRINGS, "standard": STRINGS, "quoted": LINE, "proof": TEXT,
                  "shown": TEXT, "note": TEXT},
    "proof_of": {"proof_of": KEY, "text": TEXT, "shown": TEXT}}
SECTION = {"heading": LINE, "key": KEY, "outline": TEXT, "appendix": FLAG, "blocks": LIST}
PAGE = {"title": LINE, "lead": TEXT, "hero": OBJECT, "glossary": LIST, "references": LIST,
        "provenance": TEXT, "sections": LIST, "macros": OBJECT}
TERM = {"key": KEY, "term": LINE, "text": TEXT}
REFERENCE = {"key": _match(RE_REFKEY, "a bibliography key"), "text": TEXT}
CONTROL = {"name": NAME, "label": LINE, "range": LIST, "step": NUMBER, "value": VALUE,
           "over": NUMBER, "choice": LIST, "labels": STRINGS, "steps": NUMBER}


def _fields(where, item, spec, need, out):
    """Check one object against its fields; True when it is one."""
    if not isinstance(item, dict):
        out.append("%s must be an object" % where)
        return False
    for k in item:
        if k not in spec:
            out.append("%s.%s is no field of the format (%s)" % (where, k, ", ".join(spec)))
        elif not spec[k][0](item[k]):
            out.append("%s.%s must be %s" % (where, k, spec[k][1]))
    for k in need:
        if k not in item:
            out.append("%s.%s is missing" % (where, k))
    return True


def _control(where, c, out):
    if not _fields(where, c, CONTROL, ("name",), out):
        return
    kinds = [k for k in ("range", "choice", "steps") if k in c]
    if len(kinds) != 1:
        out.append("%s must have one of range, choice, steps" % where)
        return
    val = c.get("value")
    if "range" in c:
        r = c["range"]
        if not (isinstance(r, list) and len(r) == 2 and all(map(_is_number, r)) and r[0] < r[1]):
            out.append("%s.range must be two numbers, the lower one first" % where)
        elif val is not None and not (_is_number(val) and r[0] <= val <= r[1]):
            out.append("%s.value must be a number in the range" % where)
        if _is_number(c.get("step")) and c["step"] <= 0:
            out.append("%s.step must be positive" % where)
        if "over" in c and not (isinstance(c["over"], int) and c["over"] > 0):
            out.append("%s.over must be a positive integer (the value shown is v/over)" % where)
    elif "choice" in c:
        ch = c["choice"]
        if not (isinstance(ch, list) and ch and all(
                isinstance(x, str) or _is_number(x) for x in ch)):
            out.append("%s.choice must be a list of words or numbers" % where)
            return
        if isinstance(c.get("labels"), list) and len(c["labels"]) != len(ch):
            out.append("%s.labels must name each choice" % where)
        if val is not None and val not in ch:
            out.append("%s.value must be one of the choices" % where)
    elif not (isinstance(c["steps"], int) and not isinstance(c["steps"], bool)
              and 1 <= c["steps"] <= 60):
        out.append("%s.steps must be a whole number from 1 to 60" % where)


def _figure(where, b, out):
    if _fields(where, b, FIGURE, ("figure",), out) and isinstance(b.get("controls"), list):
        for i, c in enumerate(b["controls"]):
            _control("%s.controls[%d]" % (where, i), c, out)
        names = [c.get("name") for c in b["controls"] if isinstance(c, dict)]
        if len(set(map(str, names))) < len(names):
            out.append("%s.controls: two controls have one name" % where)


def _block(where, b, out):
    kinds = [k for k in BLOCK if isinstance(b, dict) and k in b]
    if "text" in kinds and len(kinds) > 1:
        kinds.remove("text")                    # the text of a statement or of a proof
    if len(kinds) != 1:
        out.append("%s is no block: one of %s" % (where, ", ".join(BLOCK)))
        return
    if kinds[0] == "figure":
        return _figure(where, b, out)
    need = {"statement": ("statement", "type", "text"), "proof_of": ("proof_of", "text")}
    _fields(where, b, BLOCK[kinds[0]], need.get(kinds[0], ()), out)
    if kinds[0] == "statement" and "id" in b and "part_of" in b:
        out.append("%s has both \"id\" and \"part_of\": it is a record, or a step of one" % where)


def problems(page):
    """[message] of every field of the writer's page that is not of the format."""
    out = []
    known = {k: page[k] for k in PAGE if k in page}
    _fields("page", known, PAGE, ("sections",), out)
    if isinstance(page.get("hero"), dict):
        _figure("hero", page["hero"], out)
    for name, spec in (("glossary", TERM), ("references", REFERENCE)):
        for i, x in enumerate(page[name] if isinstance(page.get(name), list) else []):
            _fields("%s[%d]" % (name, i), x, spec, ("key", "text"), out)
    macros = page.get("macros")
    for k, v in (macros.items() if isinstance(macros, dict) else ()):
        if not RE_MACRO.match(str(k)) or not isinstance(v, str):
            out.append("macros[%r] must be a command (\"\\\\name\") with its TeX as text" % k)
    for i, s in enumerate(page["sections"] if isinstance(page.get("sections"), list) else []):
        where = "sections[%d]" % i
        if _fields(where, s, SECTION, ("heading", "blocks"), out) and \
                isinstance(s.get("blocks"), list):
            for j, b in enumerate(s["blocks"]):
                _block("%s.blocks[%d]" % (where, j), b, out)
    return out
