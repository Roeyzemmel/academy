"""rulings.py -- a ruling the human answers files its follow-up by code (#121 item 4).

A **ruling ticket** is a ``decision`` ticket from an Expert instance to the human about
the inputs of one review pass whose two blind runs are both CONFIRMED on one statement
hash (verify's ``disagreement`` on the modulo lists, expert ``conclude.md`` section 4.3).
It is recognised mechanically: the ticket's text (or its parent's pass, ``<date>-<parent>``)
names the pass folder ``reviews/<ns>/<slug>/<pass>/`` in the Expert's home, whose ``A.md``
and ``B.md`` are both CONFIRMED, about one subject, on one hash, with distinct run ids, and
whose modulo lists differ (union != intersection).

When the pass holds the table the settler stage wrote (``S-table.json``, verify.js), the
lists are the table's reduced ones: the intersection is its agreed ``modulo``, the union
adds its ``differing_inputs`` (its ``dropped_inputs`` stay out). When it holds the
dependency-settler's record (``S.json``), its stops are read: case 12 (different readings),
11 (circular) and 7 with no existing result (a hidden step) leave no status to give, so
only (c) re-run after a reword or repair and (d) decline are offered; a case-9 stop
(unverified hypotheses, an open [CHECK]) keeps all four, and its evidence is quoted in the
keeper ticket.

Its options (``options``): (a) the union of the two modulo lists, (b) their intersection,
(c) a re-run, (d) decline. ``decisions.py record`` calls :func:`record` for such a ticket,
and in the same step files the follow-up the answer needs, then delivers the ruling with
the follow-up named in its result and thread:

* (a) / (b): a ``decision`` ticket to the claim-keeper's instance (the rule of the MCP's
  ``claims_propose_status``: the Researcher owning the namespace, else one sharing the
  owner's domains), ``parent`` the ruling, asking to set ``proved-modulo`` the chosen list
  (``proved`` when it is empty), with the pass's two verdict files as ``grounds``
  (``Grounds (JSON):`` line; :func:`grounds_in` reads it back);
* (c): a ``verify`` ticket back to the Expert for a fresh blind pass;
* (d): nothing; the ruling is rejected (as for any ticket).

Idempotent: a ruling that already has a follow-up (a ``keeper follow-up: T-NNNN`` thread
line, a ``decision`` / ``verify`` ticket whose title or ask names the ruling, or a
claim-keeper's line on it) files nothing new; a delivered or closed one whose answer stands
writes nothing at all, and one whose answer does not (the human wrote after it, or decided
another ticket on the pass) gets that same answer once more (#203; :func:`record`). A
record that was interrupted (the follow-up filed, then the line or the delivery lost)
is completed by the next record: the answer line, the follow-up line and the delivery
are each written when missing. An ``accepted`` ruling without a follow-up (answered
before this existed: the stall of #121) gets it on its next record. ``stalled`` lists
the rulings answered but not delivered.

A bare ``proceed`` names no modulo (T-1521's "proceed" was "repair first"), so a ruling
refuses it and asks for a letter.

**Own options (#125).** A ruling whose ask carries its own lettered options ("(a) accept
...; (b) re-run ...; (c) wait ...", as T-0979's) is read by them (:func:`own_options`,
:func:`classify` by keyword): a letter is the ticket's own, an own accept takes the modulo
list its text names, a wait / split / other files nothing, and ``action`` names the answer
by what it does (refused when it disagrees with the letter). A re-run is filed even when
an earlier, different answer was acted on (T-0979: the keeper set a status on (a)); the
thread says the earlier status stands until the new pass decides. Any other answer over
such an earlier one is refused unless ``force``; an earlier answer with no letter (a bare
``proceed``) that was acted on counts as different. An own accept option takes the list
it names ("proved-modulo [..]", or a plain "proved"), refused when it names none. A
decline is always recorded (the ruling is rejected) and undoes nothing. Options count
only when presented (``_presented``), each with its own text, the last run winning.
"""

import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, HERE)

import academy_common as ac  # noqa: E402
import board as boardlib  # noqa: E402

#: a pass folder named in the ticket's text or a ``file:`` ref (``reviews/<ns>/<slug>/<pass>``)
RE_PASS_PATH = re.compile(r"reviews/([a-z0-9][a-z0-9-]*)/([^/\s`'\"()\[\]]+)/"
                          r"(\d{4}-\d{2}-\d{2}-[A-Za-z0-9-]+)")
RE_ABOUT_INPUTS = re.compile(r"(?i)\bmodulo\b|\binputs?\b")
RE_FOLLOW_UP = re.compile(r"\bkeeper follow-up: (T-\d{4,})")
RE_GROUNDS = re.compile(r"^Grounds \(JSON\): (\{.*\})\s*$", re.M)
NONE_WORDS = ("", "none", "-", "n/a", "[]", "null")
#: paper-label prefixes an unqualified modulo input may carry (decision_table.LABEL_PREFIXES)
LABEL_PREFIXES = {"lem", "thm", "defn", "def", "cor", "prop", "fact", "rmk", "obs",
                  "ex", "claim", "conj", "eq", "sec", "nota", "assm", "hyp"}
CHOICES = {"a": "union", "union": "union",
           "b": "intersection", "intersection": "intersection",
           "c": "rerun", "rerun": "rerun", "re-run": "rerun",
           "d": "decline", "decline": "decline", "no": "decline", "n": "decline"}
LETTER = {"union": "a", "intersection": "b", "rerun": "c", "decline": "d"}
#: the kinds a ruling's follow-up has: the keeper's status decision, or a verify re-run
FOLLOW_UP_KINDS = ("decision", "verify")
#: the settler's stops that leave no status to give (settle_deps.py): 12 different readings,
#: 11 circular, 7 a hidden step with no existing result
NO_STATUS_CASES = (12, 11, 7)
STOP_NAMES = {12: "different readings", 11: "circular", 9: "unverified hypotheses or an "
              "open [CHECK]", 7: "hidden step with no existing result"}


# ----------------------------------------------------------------------------
# Reading a pass
# ----------------------------------------------------------------------------

def _fields(text):
    """The ``key: value`` fields of a review record: its frontmatter, else the last
    ``VERDICT`` block."""
    lines = str(text or "").replace("\r\n", "\n").split("\n")
    block = []
    if lines and lines[0].strip() == "---":
        for ln in lines[1:]:
            if ln.strip() == "---":
                break
            block.append(ln)
    else:
        starts = [i for i, ln in enumerate(lines) if ln.strip() == "VERDICT"]
        if starts:
            for ln in lines[starts[-1] + 1:]:
                if ln.strip().startswith("```") or not ln.strip():
                    break
                block.append(ln)
    out = {}
    for ln in block:
        if ln[:1] in (" ", "\t", "-") or ":" not in ln:
            continue
        k, v = ln.split(":", 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
            v = v[1:-1]
        out[k.strip()] = "" if v in ("null", "~") else v
    return out


def _split_top(s):
    """``s`` split on the commas and semicolons outside brackets (#103)."""
    out, depth, cur = [], 0, []
    for ch in str(s):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif ch in ",;" and depth == 0:
            out.append("".join(cur))
            cur = []
            continue
        cur.append(ch)
    out.append("".join(cur))
    return out


def modulo_list(value, subject="", author_ns=False):
    """A record's ``modulo`` as a list in one spelling: split at top-level commas, quotes
    and spaces collapsed, an unqualified paper label qualified with the subject's
    namespace when an Author owns it, duplicates dropped (registry aliases are not
    resolved: the keeper's ``claims_set_status`` checks the ids)."""
    s = str(value or "").strip()
    if s.lower() in NONE_WORDS:
        return []
    if s.startswith("[") and s.endswith("]"):
        s = s[1:-1]
    ns = str(subject or "").partition(":")[0]
    out = []
    for it in _split_top(s):
        it = ac.unquoted(it)
        if not it or it.lower() in NONE_WORDS:
            continue
        head = it.partition("#")[0]
        if (author_ns and ns and " " not in head and not any(c in head for c in "()[]{}")
                and head.partition(":")[0].lower() in LABEL_PREFIXES and ":" in head):
            it = "%s:%s" % (ns, it)
        if it not in out:
            out.append(it)
    return out


def _owner(workspace, ns):
    for name, inst in (workspace or {}).get("instances", {}).items():
        if inst.get("ns") == ns:
            return name, inst
    return None, {}


def keeper_instance(workspace, ns):
    """The claim-keeper's instance for namespace ``ns``: the rule of the MCP tool
    ``claims_propose_status`` (``academy/mcp/tools/claims.py`` ``_keeper_instance``)."""
    insts = (workspace or {}).get("instances", {})
    owner, info = _owner(workspace, ns)
    if owner and info.get("role") == "researcher":
        return owner
    doms = set(info.get("domains") or [])
    cands = [n for n, i in insts.items() if i.get("role") == "researcher"
             and (not doms or doms & set(i.get("domains") or []))]
    cands = cands or [n for n, i in insts.items() if i.get("role") == "researcher"]
    if not cands:
        raise ac.AcademyError("no researcher instance (claim-keeper) in workspace.json")
    return cands[0]


def _read_run(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return _fields(fh.read())
    except OSError:
        return None


def _pass_dirs(home, text, parent, subjects):
    """Candidate pass folders: the paths the ticket's text names, then the parent's pass."""
    seen = []
    for ns, slug, p in RE_PASS_PATH.findall(text):
        d = os.path.join(home, "reviews", ns, slug, p)
        if d not in seen:
            seen.append(d)
    if not seen and parent:
        found = sorted(glob.glob(os.path.join(home, "reviews", "*", "*", "*-" + parent)),
                       reverse=True)
        seen = found
    if len(seen) > 1 and subjects:
        keep = [d for d in seen if (_read_run(os.path.join(d, "A.md")) or {}).get("subject")
                in subjects]
        seen = keep or seen
    return seen


def _json(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _item(x):
    return str(x.get("input") if isinstance(x, dict) else x or "").strip()


def settler_stops(record):
    """The stops of a dependency-settler record (``S.json``): ``[{"case", "input",
    "evidence"}]``, the rule of ``settle_deps.apply``."""
    if not isinstance(record, dict):
        return []
    rd = record.get("readings") or {}
    if rd.get("differ"):
        return [{"case": 12, "input": "the statement", "evidence": str(rd.get("evidence") or "")}]
    out = []
    for e in record.get("inputs") or ():
        if not isinstance(e, dict):
            continue
        case = e.get("case")
        if case in (11, 9) or (case == 7 and not str(e.get("chosen") or "").strip()):
            out.append({"case": case, "input": _item(e),
                        "evidence": " ".join(str(e.get("evidence") or "").split())})
    return out


def _uniq(items):
    out = []
    for x in items:
        if x and x not in out:
            out.append(x)
    return out


def find_ruling(board, tid, workspace=None, ticket=None):
    """The ruling ``tid`` is, as a dict, or None when it is not one (module docstring).

    ``ticket``: ``(path, meta, body)`` when already read."""
    ws = workspace if workspace is not None else boardlib._workspace_or_none()
    if not ws:
        return None
    _path, meta, body = ticket or boardlib.get_ticket(board, tid)
    insts = ws.get("instances", {})
    frm = meta.get("from")
    if meta.get("kind") != "decision" or meta.get("to") != ac.HUMAN:
        return None
    if (insts.get(frm) or {}).get("role") != "expert":
        return None
    head = ac.before_thread(body)
    text = " ".join(str(meta.get(k) or "") for k in ("title", "ask", "deliverable")) + "\n" + head
    if not RE_ABOUT_INPUTS.search(text):
        return None
    home = (insts.get(frm) or {}).get("home")
    if not home:
        return None
    refs = [str(r) for r in (meta.get("refs") or [])]
    subjects = [r for r in refs if ":" in r and not r.startswith(("file:", "bib:"))]
    for d in _pass_dirs(home, text + "\n" + " ".join(refs), meta.get("parent"), subjects):
        a, b = _read_run(os.path.join(d, "A.md")), _read_run(os.path.join(d, "B.md"))
        if not a or not b:
            continue
        if any(ac_norm(r.get("verdict")) != "CONFIRMED" for r in (a, b)):
            continue
        subject, h = a.get("subject") or "", a.get("statement_hash") or ""
        if not subject or b.get("subject") != subject or not h or b.get("statement_hash") != h:
            continue
        ids = [a.get("run_id") or "", b.get("run_id") or ""]
        if not all(ids) or ids[0] == ids[1]:
            continue
        ns = subject.partition(":")[0]
        _o, owner = _owner(ws, ns)
        author_ns = owner.get("role") == "author"
        la = modulo_list(a.get("modulo"), subject, author_ns)
        lb = modulo_list(b.get("modulo"), subject, author_ns)
        union, inter = la + [x for x in lb if x not in la], [x for x in la if x in lb]
        table = _json(os.path.join(d, "S-table.json"))
        reduced = isinstance(table, dict) and "differing_inputs" in table
        if reduced:
            inter = _uniq([_item(x) for x in table.get("modulo") or ()])
            union = _uniq(inter + [_item(x) for x in table.get("differing_inputs") or ()])
        if set(union) == set(inter):
            continue            # the lists agree: nothing to rule on
        stops = settler_stops(_json(os.path.join(d, "S.json")))
        rel = os.path.relpath(d, home).replace("\\", "/")
        return {
            "id": meta["id"], "subject": subject, "pass": os.path.basename(d),
            "pass_dir": rel, "expert": frm, "statement_hash": h,
            "producer_role": owner.get("role") or "",
            "modulo_lists": {"A": la, "B": lb},
            "union": union, "intersection": inter,
            "reduced": bool(reduced),
            "dropped": [_item(x) for x in (table.get("dropped_inputs") or ())] if reduced else [],
            "stops": stops,
            "no_status": any(x["case"] in NO_STATUS_CASES for x in stops),
            "verdicts": [{"verdict": "CONFIRMED", "run_id": r.get("run_id"),
                          "statement_hash": h, "grader_role": "expert",
                          "ref": "file:%s/%s/%s.md" % (frm, rel, run)}
                         for run, r in (("A", a), ("B", b))],
            "keeper": keeper_instance(ws, ns),
            "packets": [r for r in refs if ac.RE_PACKET_ID.match(r)],
            "priority": meta.get("priority") or "normal",
        }
    return None


def ac_norm(v):
    return " ".join(str(v or "").replace("_", " ").replace("-", " ").upper().split())


# ----------------------------------------------------------------------------
# Options and the follow-up
# ----------------------------------------------------------------------------

def _fmt(items):
    return "[" + ", ".join(items) + "]" if items else "no inputs"


def _stops_text(r):
    return "; ".join("%s (case %s, %s)%s" % (x["input"], x["case"], STOP_NAMES.get(x["case"], ""),
                                             (": " + x["evidence"]) if x["evidence"] else "")
                     for x in r.get("stops") or ())


def options(r):
    """The options of a ruling, ``{label, description}`` as decisions.py shows them: four,
    or only (c) and (d) when the settler stopped on a case that leaves no status."""
    if r.get("no_status"):
        return [
            {"label": "(c) Re-run", "description": "No status: the dependency-settler stopped "
             "(%s); a verify ticket for a fresh blind pass after the reword or repair goes to %s"
             % (_stops_text(r), r["expert"])},
            {"label": "(d) Decline", "description": "Reject the ruling; nothing is filed."},
        ]
    return [
        {"label": "(a) Union", "description": "%s %s modulo the union of both runs' lists %s; "
         "the keeper ticket is filed now" % (r["subject"], _target(r["union"]), _fmt(r["union"]))},
        {"label": "(b) Intersection", "description": "%s %s modulo what both runs list %s; "
         "the keeper ticket is filed now" % (r["subject"], _target(r["intersection"]),
                                              _fmt(r["intersection"]))},
        {"label": "(c) Re-run", "description": "No status now: a verify ticket for a fresh "
         "blind pass goes to %s" % r["expert"]},
        {"label": "(d) Decline", "description": "Reject the ruling; nothing is filed."},
    ]


def _target(modulo):
    return "proved-modulo" if modulo else "proved"


def parse_choice(choice, r=None):
    c = str(choice or "").strip().lower().strip("()")
    if c in CHOICES:
        if r and r.get("no_status") and CHOICES[c] in ("union", "intersection"):
            raise ac.AcademyError(
                "%s: the dependency-settler stopped (%s): no status can be given; answer "
                "c/re-run or d/decline" % (r["id"], _stops_text(r)))
        return CHOICES[c]
    raise ac.AcademyError(
        "a ruling on the inputs takes a/union, b/intersection, c/re-run or d/decline, not %r "
        "(a bare proceed names no modulo)" % choice)


# ----------------------------------------------------------------------------
# A ticket's own lettered options (#125)
# ----------------------------------------------------------------------------

#: a letter opening an option: ``(a) `` at the start or after a space or ``:;,``
RE_OWN_MARK = re.compile(r"(?:^|(?<=[\s:;,]))\(([a-h])\)\s+(?=\S)")
#: the action an option's text names, by keyword; the earliest keyword in the text wins
ACTION_WORDS = (
    ("rerun", re.compile(r"(?i)\bre-?run\b|\bre-?verif|\brun\s+(?:it\s+|them\s+|both\s+)?"
                         r"again\b|\bfresh\b(?:\s+[\w-]+){0,3}?\s+(?:pairs?|runs?|pass(?:es)?|"
                         r"reviews?)\b|\bblind\s+(?:pairs?|runs?|pass(?:es)?)\b")),
    ("split", re.compile(r"(?i)\bsplit\b")),
    ("wait", re.compile(r"(?i)\bwait\b|\bpostpone\b|\bdefer\b")),
    ("decline", re.compile(r"(?i)\bdecline\b|\breject\b|\bdrop\b")),
    ("accept", re.compile(r"(?i)\baccept\b|\bunion\b|\bintersection\b|\bproceed\b|"
                          r"\bproved(?:-modulo)?\b|\bkeeper\b|\bredeploy\b")),
)
ACTION_LABEL = {"accept": "Accept", "rerun": "Re-run", "wait": "Wait", "split": "Split",
                "decline": "Decline", "other": "Other"}
#: ``--action`` words (and words given as ``--choice``) and the answer they name
ACTIONS = {"rerun": "rerun", "re-run": "rerun", "accept": "accept", "wait": "wait",
           "split": "split", "decline": "decline", "no": "decline", "n": "decline",
           "union": "union", "intersection": "intersection"}


def kind_of(which):
    """The action class of an answer: union and intersection are both an accept."""
    return "accept" if which in ("union", "intersection", "listed") else which


#: words that present a list of options just before its "(a)"
RE_OPTION_CUE = re.compile(r"(?i)\b(?:options?|choose|choices?|rule|ruling|decide|pick|"
                           r"either|one of)\b")
#: a paragraph break, kept while the text's other whitespace is collapsed
PARA = "\u2029"
#: words too slight to be an option's text on their own
SLIGHT = {"and", "or", "the", "a", "an", "both", "of", "to", "in", "on"}


def _substantial(t):
    return any(len(w) >= 2 and w.lower() not in SLIGHT for w in re.findall(r"[A-Za-z][\w-]*", t))


def _presented(prefix):
    """True when the text before an "(a)" presents options: it ends with ':' or '?', or a
    cue word (Options, Choose, Please rule ...) stands in its last 60 characters."""
    p = prefix.rstrip().rstrip("`*_")
    return p.endswith((":", "?")) or bool(RE_OPTION_CUE.search(p[-60:]))


def _run(text, marks, i):
    """The options of the run starting at ``marks[i]`` (an "(a)"), or {} when it is none."""
    seq, want = [marks[i]], "b"
    for m in marks[i + 1:]:
        if m.group(1) == want:
            seq.append(m)
            want = chr(ord(want) + 1)
    out = {}
    for j, m in enumerate(seq):
        last = j + 1 == len(seq)
        t = text[m.end():len(text) if last else seq[j + 1].start()]
        if last:                                  # the last option ends with its sentence
            t = re.split(r"\.\s|%s" % PARA, t, maxsplit=1)[0]
        t = t.replace(PARA, " ")
        t = re.sub(r"[\s;,.]*(?:\b(?:or|and)\b)?[\s;,.]*$", "", t).strip()
        if not _substantial(t):
            return {}
        out[m.group(1)] = t
    return out if len(out) >= 2 else {}


def _lettered(text):
    """The options "(a) ...; (b) ...[; (c) ...]" a text presents, or {}: a full run from (a)
    on, each option with real text, presented as options (``_presented``); the last such run
    in the text wins (an earlier stray "(a)", a precedent's "D1 (a)", is prose)."""
    paras = re.split(r"\n[ \t]*\n", str(text or "").replace("\r\n", "\n"))
    text = (" %s " % PARA).join(" ".join(p.split()) for p in paras)
    marks = list(RE_OWN_MARK.finditer(text))
    for i in reversed(range(len(marks))):
        if marks[i].group(1) != "a" or not _presented(text[:marks[i].start()]):
            continue
        out = _run(text, marks, i)
        if out:
            return out
    return {}


def own_options(meta, body=None):
    """The ticket's own lettered options ``{letter: text}`` ("(a) ...; (b) ...; (c) ..." in
    its ask, else, when ``body`` is given, in the body's ``## Ask`` section), or ``{}``.
    A ruling is read with its body, in the listing and in ``record`` alike; a plain ticket
    with its ask line only (decisions.py), so the letters listed are the letters recorded."""
    out = _lettered((meta or {}).get("ask"))
    if out or not body:
        return out
    head = ac.before_thread(body)
    m = re.search(r"^## Ask[ \t]*\n(.*?)(?=^## |\Z)", head, re.M | re.S)
    return _lettered(m.group(1)) if m else {}


#: what presents alternatives without letters (#86, T-0896: "drop the note, or a literature
#: lookup and a one-line remark"): the text after the last cue of a sentence
RE_ALT_CUE = re.compile(r"(?i):|\b(?:either|whether to|whether|decide|choose|pick|one of|"
                        r"options?|alternatives?)\b")
RE_ALT_SPLIT = re.compile(r"(?i),\s*or\s+|\s*;\s*or\s+")
RE_EITHER = re.compile(r"(?i)^either\s+(.+?)\s+or\s+(.+)$")


def alternatives(text):
    """The alternatives an ask names without letters, ``{"a": ..., "b": ...}``, or ``{}``.

    A sentence presents them after a cue (``RE_ALT_CUE``: a ':', "either", "whether to",
    "Decide", "Choose" ...), or as a question: "A, or B[, or C]" or "either A or B". Each
    alternative needs real text (``_substantial``, two words or more); a plain "or" with no
    comma inside a statement ("proved or refuted") is not a choice put to the human. A
    keyword heuristic, like the lettered options': the listing shows what it read, and
    ``record`` stores the alternative chosen (``decision_choice``)."""
    t = " ".join(str(text or "").replace("`", "").split())
    for sent in reversed(re.split(r"(?<=[.?!])\s+", t)):
        cues = list(RE_ALT_CUE.finditer(sent))
        if cues:
            seg = sent[cues[-1].end():]
            if cues[-1].group(0).lower() == "either":
                seg = "either " + seg
        elif sent.endswith("?"):
            seg = sent
        else:
            continue
        seg = seg.strip().rstrip(".?!").strip()
        m = RE_EITHER.match(seg)
        parts = [m.group(1), m.group(2)] if m else RE_ALT_SPLIT.split(seg)
        parts = [p.strip(" ,;") for p in parts]
        if not 2 <= len(parts) <= 4:
            continue
        if all(_substantial(p) and len(p.split()) >= 2 for p in parts):
            return {chr(ord("a") + i): p for i, p in enumerate(parts)}
    return {}


def alternative_dicts(alts):
    """The alternatives as decisions.py shows them, each its own label, then a decline."""
    out = [{"label": "(%s) %s" % (k, v[:48]), "description": v} for k, v in alts.items()]
    out.append({"label": "(decline) Decline",
                "description": "None of these: reject or hold the ticket; nothing proceeds."})
    return out


#: a negation; it reaches the first keyword after it in its clause ("do not, under any
#: circumstances, take proved but re-run": proved), and no further ("no wait, re-run": wait)
RE_NEG = re.compile(r"(?i)\b(?:not|don't|dont|never|without|no)\b")
#: what ends a negation's reach before any keyword: a clause end, or a turn ("but")
RE_NEG_END = re.compile(r"(?i)[;:]|\bbut\b|\binstead\b|\brather\b")
#: a negation after its keyword: "accept nothing", "accept none"
RE_NEG_AFTER = re.compile(r"(?i)^[\s`]*(?:nothing|none)\b")


def classify(text):
    """The action an option's text names: rerun, split, wait, decline, accept or other.
    The earliest keyword that is not negated wins (``RE_NEG``, ``RE_NEG_AFTER``); an accept
    whose text negates 'proved' ("not proved yet") is other, so no status is proposed from
    it. A keyword heuristic: an option it cannot read is other, and a ruling then needs
    ``--action``."""
    text = str(text or "")
    hits = sorted((m.start(), m.end(), name) for name, rx in ACTION_WORDS
                  for m in rx.finditer(text))
    negated = set()
    for n in RE_NEG.finditer(text):
        for h in hits:
            if h[0] < n.end():
                continue
            if not RE_NEG_END.search(text[n.end():h[0]]):
                negated.add(h)
            break
    negated.update(h for h in hits if RE_NEG_AFTER.match(text[h[1]:]))
    live = [h for h in hits if h not in negated]
    name = live[0][2] if live else "other"
    if name == "accept" and any(h in negated and text[h[0]:h[1]].lower() == "proved"
                                for h in hits):
        return "other"
    return name


def own_option_dicts(own):
    """The own options as decisions.py shows them (``{label, description}``)."""
    return [{"label": "(%s) %s" % (k, ACTION_LABEL[classify(v)]), "description": v}
            for k, v in own.items()]


def _own_names(own):
    return "; ".join("(%s) %s" % (k, v) for k, v in own.items())


def _action(action):
    if action in (None, ""):
        return None
    a = str(action).strip().lower()
    if a not in ACTIONS:
        raise ac.AcademyError("--action takes rerun, accept, wait, split, decline, union or "
                              "intersection, not %r" % action)
    return ACTIONS[a]


def pick_own(own, choice, action, tid):
    """The ticket's own option an answer names: ``(letter, action class, text, action)``.
    ``choice`` is one of its letters (or an action word); ``action`` an ``--action``; when
    both are given their classes must agree."""
    act = _action(action)
    c = str(choice or "").strip().lower().strip("()")
    names = _own_names(own)
    if c and c not in own:
        if c in ACTIONS and not act:
            act, c = ACTIONS[c], ""
        else:
            raise ac.AcademyError(
                "%s has its own options: %s. --choice takes one of their letters, or give "
                "--action rerun|accept|wait|decline" % (tid, names))
    if c:
        cls = classify(own[c])
        if cls == "other" and act:
            return c, kind_of(act), own[c], act       # the action reads what the text does not
        if act and kind_of(act) != cls:
            raise ac.AcademyError(
                "%s: --choice %s is the ticket's own (%s) %r, a %s, but --action %s says "
                "otherwise. The ticket's own options: %s" % (tid, c, c, own[c], cls, act, names))
        return c, cls, own[c], act
    if not act:
        raise ac.AcademyError("%s: name the answer with --choice <letter> or --action. The "
                              "ticket's own options: %s" % (tid, names))
    hits = [k for k in own if classify(own[k]) == kind_of(act)]
    if len(hits) != 1:
        raise ac.AcademyError(
            "%s: %s of the ticket's own options is a %s; name the letter. Its options: %s"
            % (tid, "none" if not hits else "more than one", kind_of(act), names))
    return hits[0], kind_of(act), own[hits[0]], act


#: an explicit modulo list in an option's text: "proved-modulo [x, y]", "modulo `[x]`"
RE_LISTED = re.compile(r"(?i)\bmodulo\b[\s`]*\[([^\]]*)\]")


def _accept_list(r, text, force=False):
    """``(which, modulo)``: the list an own 'accept' option takes. An explicit "modulo
    [...]" list is taken as written (named union / intersection when it is one of them,
    else ``listed``); else the words union / intersection; else a run list all of whose
    items the text names; else a plain "proved" (no modulo). Anything else is refused: the
    human states the list (review 5)."""
    low = text.lower()
    ns = str(r.get("subject") or "")
    m = RE_LISTED.search(text)
    if m:
        lst = modulo_list(m.group(1), ns)
        for which in ("intersection", "union"):
            if set(lst) == set(r[which]):
                return which, list(r[which])
        return "listed", lst
    if ("union" in low) != ("intersection" in low):
        which = "union" if "union" in low else "intersection"
        return which, list(r[which])
    if r["union"] and all(x in text for x in r["union"]):
        return "union", list(r["union"])
    if r["intersection"] and all(x in text for x in r["intersection"]):
        return "intersection", list(r["intersection"])
    if re.search(r"\bproved\b(?!-)", low):          # "take proved": no modulo
        if not r["intersection"]:
            return "intersection", []
        if not force:                      # plain proved would drop what both runs list
            raise ac.AcademyError(
                "%s: the ticket's own option %r says proved, but both runs list %s; nothing "
                "is recorded: state the list (--action intersection for proved-modulo %s, or "
                "--force to take plain proved)" % (r["id"], text, _fmt(r["intersection"]),
                                                   _fmt(r["intersection"])))
        return "listed", []
    raise ac.AcademyError(
        "%s: the ticket's own option %r names no modulo list and no plain 'proved'; nothing "
        "is recorded: the human must state the list (the runs' lists, for reference: union "
        "%s, intersection %s)" % (r["id"], text, _fmt(r["union"]), _fmt(r["intersection"])))


def resolve(r, meta, body, choice, action=None, force=False):
    """The answer ``choice`` / ``action`` names on ruling ``r``: ``{"letter", "which",
    "option"}``. ``which`` is union, intersection, rerun, decline, or (an own option only)
    wait, split or other; ``option`` the ticket's own option text, else None. With its own
    lettered options the ticket's letters are read (#125); else the generic four."""
    own = own_options(meta, body)
    act = _action(action)
    if (own and choice in (None, "") and act in ("rerun", "decline")
            and not any(classify(v) == act for v in own.values())):
        # a re-run (or a decline) is always an answer to a ruling, even when none of the
        # ticket's own options is one (T-0981); "-" is no letter, so none is misread
        return {"letter": "-", "which": act, "option": None, "modulo": None}
    if own:
        letter, cls, text, act = pick_own(own, choice, action, r["id"])
        if cls == "other":
            raise ac.AcademyError(
                "%s: the ticket's own (%s) %r names no action this tool reads; nothing is "
                "recorded. Say what it does with --action rerun|accept|wait|split|decline "
                "(with or without the letter)" % (r["id"], letter, text))
        if cls == "accept":
            which, modulo = ((act, list(r[act])) if act in ("union", "intersection")
                             else _accept_list(r, text, force))
        else:
            which, modulo = cls, None
    else:
        if act in ("accept", "wait", "split"):
            raise ac.AcademyError(
                "%s offers (a) union, (b) intersection, (c) re-run, (d) decline: --action %s "
                "is none of them%s" % (r["id"], act, " (name union or intersection)"
                                       if act == "accept" else ""))
        which = parse_choice(choice, r) if choice not in (None, "") else None
        if which and act and which != act:
            raise ac.AcademyError(
                "%s: --choice %s is (%s) %s, but --action says %s; its options are (a) "
                "union, (b) intersection, (c) re-run, (d) decline"
                % (r["id"], choice, LETTER[which], which, act))
        which = which or act
        if not which:
            raise ac.AcademyError("%s: name the answer with --choice or --action" % r["id"])
        letter, text = LETTER[which], None
        modulo = list(r[which]) if which in ("union", "intersection") else None
    if r.get("no_status") and which in ("union", "intersection", "listed"):
        parse_choice("union", r)                                # raises: no status to give
    return {"letter": letter, "which": which, "option": text, "modulo": modulo}


def _what(which, letter):
    """How an accept answer reads in a note: the union / intersection of the runs' lists,
    or the list the ticket's own option names."""
    if which == "listed":
        return "(%s) the modulo list the ruling's own option names" % letter
    return "(%s) the %s of both runs' modulo lists" % (letter or LETTER[which], which)


#: the human's lines that say nothing about the answer: what :func:`record` and a move of the
#: ticket write. Any other line of theirs after the answer is a note on it
_RE_BOOKKEEPING = re.compile(
    r"keeper follow-up: T-\d{4,}(?: to \S+)? \([^\n]*\)|status [a-z-]+ -> [a-z-]+"
    r"|set result: Ruling \([^\n]*|set (?:waiting_on|packets|cowork|campaign|agenda|priority|budget): [^\n]*"
    r"|renumbered \([^\n]*")


def human_word(body):
    """``(decision, note)`` of a ruling's thread, ``(date, text)`` each or None: the human's own
    last ``human decision:`` line, and the first line with the human's authority after it that
    is neither one nor bookkeeping. With a note the answer no longer stands by itself."""
    decision = note = None
    for d, w, t in ac.thread_lines(body):
        if w == ac.HUMAN and t.startswith("human decision:"):
            decision, note = (d, t), None
        elif decision and not note and ac.is_human_speaker(w) and not _RE_BOOKKEEPING.fullmatch(t.strip()):
            note = (d, t)
    return decision, note


#: where an answer given again stands in the day: straight after ``(<letter>) <which>``, the
#: other tickets on the pass and how many thread entries each had then. Read there only: what
#: follows it (an option's own text, the comment) is not this code's
_RE_AFTER = re.compile(r"^human decision: \([a-h-]\) [a-z-]+ \[after (T-\d{4,} #\d+(?:, T-\d{4,} #\d+)*)\]")


def _after(text):
    """``{ticket: entries}`` of an answer line's order marker (:data:`_RE_AFTER`)."""
    m = _RE_AFTER.match(text)
    return {t: int(n) for t, n in re.findall(r"(T-\d{4,}) #(\d+)", m.group(1))} if m else {}


def _words(body, start=0):
    """Whether the thread holds, from entry ``start`` on, a line with the human's authority that
    is not bookkeeping."""
    return any(ac.is_human_speaker(w) and not _RE_BOOKKEEPING.fullmatch(t.strip())
               for _d, w, t in ac.thread_lines(body)[start:])


def _marker(board, r, ws):
    """The order marker of an answer given again now (:data:`_RE_AFTER`), or ''. A first answer
    carries none: two different ones of one day on two tickets leave none."""
    seen = ["%s #%d" % (tid, len(ac.thread_lines(b))) for tid, b in _on_the_pass(board, r, ws)
            if _words(b)]
    return " [after %s]" % ", ".join(seen) if seen else ""


def _on_the_pass(board, r, ws):
    """The other decision tickets to the human on ruling ``r``'s pass, ``[(id, body)]``: they
    name its folder, or are rulings on it."""
    store, out = ac.as_store(board), []
    named = set(store.search(r["pass"]))
    for m in boardlib.list_tickets(board, include_terminal=True):
        if m.get("kind") != "decision" or m.get("to") != ac.HUMAN or m.get("id") == r["id"]:
            continue
        refs = " ".join(str(x) for x in m.get("refs") or ())
        if not (m["id"] in named or r["pass"] in refs
                or m.get("parent") and r["pass"].endswith("-" + str(m["parent"]))):
            continue
        t = boardlib.get_ticket(board, m["id"])
        text = "%s\n%s\n%s" % (m.get("ask") or "", refs, ac.before_thread(t[2]))
        paths = {"reviews/%s/%s/%s" % p for p in RE_PASS_PATH.findall(text)}
        if r["pass_dir"] in paths or (find_ruling(board, m["id"], ws, t) or {}).get("pass_dir") \
                == r["pass_dir"]:
            out.append((m["id"], t[2]))
    return out


def _withdrawn(board, r, body, which, ws):
    """Why the answer ``which`` of ruling ``r`` is not the human's last word on its pass ('' when
    it is): a note after it, its follow-up cancelled, or a later decision on another ticket."""
    clear = ("ask the human for a clear answer: /academy:decide records it once more "
             "(`decisions.py record %s --choice ...`)" % r["id"])
    decision, note = human_word(body)
    if note:
        return "the human wrote after the answer: \"%s\"; %s" % (_short(note[1]), clear)
    fus = [m.group(1) for _d, w, t in ac.thread_lines(body) if w == ac.HUMAN
           for m in [RE_FOLLOW_UP.match(t)] if m]
    if fus and (boardlib.get_ticket(board, fus[-1])[1].get("status") == "cancelled"):
        return "its follow-up %s was cancelled, so the answer was withdrawn; %s with --force" % (
            fus[-1], clear)
    after = _after(decision[1])
    for tid, other in _on_the_pass(board, r, ws):
        d, n = human_word(other)
        last = n or d
        if not last or last[0] < decision[0]:
            continue
        if last[0] == decision[0] and tid in after and not _words(other, after[tid]):
            continue            # answered again after it, on the same day
        m = RE_ANSWER_LINE.match(last[1])
        if m and m.group(2) == which and which in ("union", "intersection"):
            continue            # the same answer once more
        return "%s holds %s on the same pass: \"%s\"; %s" % (
            tid, "a later word of the human" if last[0] > decision[0] else
            "another word of the human of the same day (which came last cannot be read)",
            _short(last[1]), "name that ruling if it takes a list, else " + clear)
    return ""


def recorded(tid, workspace=None, board=None):
    """The human's recorded answer to ruling ``tid``: its :func:`find_ruling` dict with
    ``which`` (``union``, ``intersection`` or ``listed``) and ``modulo``, the list the answer
    takes. AcademyError says why there is none: no such ticket, no ruling of an Expert to the
    human, not answered by the human (their own thread line, as :func:`record` writes it),
    the last answer is no list or no longer the human's last word on the pass
    (:func:`_withdrawn`), or the settler's stop leaves no status. What the claim-keeper
    checks a change on a ruling against (``grounds.ruling``, registry ``core.tabled``)."""
    tid = str(tid or "").strip()
    if not re.match(r"^T-\d{4,}$", tid):
        raise ac.AcademyError("%r is no ticket id" % tid)
    ws = workspace if workspace is not None else ac.load_workspace()
    board = board if board is not None else ac.open_store(ws)
    ticket = boardlib.get_ticket(board, tid)
    _path, meta, body = ticket
    r = find_ruling(board, tid, ws, ticket)
    if r is None:
        raise ac.AcademyError("%s is no ruling: an Expert's decision ticket to the human on the "
                              "inputs of a pass with two CONFIRMED runs whose lists differ" % tid)
    said = human_word(body)[0]
    if meta.get("status") in ("rejected", "cancelled"):
        raise ac.AcademyError("%s is %s" % (tid, meta["status"]))
    if not said:
        raise ac.AcademyError("%s is not answered by the human yet" % tid)
    m = RE_ANSWER_LINE.match(said[1])
    which = m.group(2) if m else ""
    if which not in ("union", "intersection", "listed"):
        raise ac.AcademyError("the human's last answer on %s takes no modulo list: \"%s\""
                              % (tid, _short(said[1])))
    why = _withdrawn(board, r, body, which, ws)
    if why:
        raise ac.AcademyError("%s: %s" % (tid, why))
    if r["no_status"]:
        raise ac.AcademyError("%s: the dependency-settler stopped (%s): no list gives a status"
                              % (tid, _stops_text(r)))
    if which == "listed":
        own = own_options(meta, body)
        if m.group(1) not in own:
            raise ac.AcademyError("%s: the option (%s) of the answer is not in the ticket"
                                  % (tid, m.group(1)))
        modulo = _accept_list(r, own[m.group(1)], force=True)[1]
    else:
        modulo = list(r[which])
    return dict(r, which=which, modulo=modulo)


def grounds(r, which, quote="", modulo=None, letter=None):
    modulo = list(r[which]) if modulo is None else list(modulo)
    g = {"basis": "proof", "ruling": r["id"], "verdicts": [dict(v) for v in r["verdicts"]],
         "producer_role": r["producer_role"], "statement_hash": r["statement_hash"],
         "note": "the human's ruling %s: %s%s"
                 % (r["id"], _what(which, letter), (" -- " + quote) if quote else "")}
    if modulo:
        g["modulo"] = modulo
    return g


def grounds_in(body):
    """The grounds a follow-up ticket carries, parsed back (None when it has none)."""
    m = RE_GROUNDS.search(body or "")
    return json.loads(m.group(1)) if m else None


def follow_ups(board, tid, body=None):
    """Every live follow-up of ruling ``tid``: ``[(ref, how, action)]``, the thread's
    ``keeper follow-up:`` lines first (``how`` ``line``), then the tickets naming the ruling
    in their title or ask (``ticket``), then a claim-keeper's line on it (``keeper``; ref
    the speaker). ``action`` is ``rerun`` (a verify ticket) or ``accept`` (a keeper's
    decision ticket, or the keeper's own action). A cancelled or rejected follow-up is not
    live (the way to take an answer back is to cancel its follow-up, then record again)."""
    if body is None:
        body = boardlib.get_ticket(board, tid)[2]
    metas = {m.get("id"): m for m in boardlib.list_tickets(board, include_terminal=True)}
    dead = ("cancelled", "rejected")
    out, keeper = [], None
    for _d, who, text in ac.thread_lines(body):
        m = RE_FOLLOW_UP.search(text)
        if m and not any(o[0] == m.group(1) for o in out):
            k = metas.get(m.group(1))
            if k is None:
                out.append((m.group(1), "line", "rerun" if "re-run" in text else "accept"))
            elif k.get("status") not in dead:
                out.append((m.group(1), "line", "rerun" if k.get("kind") == "verify"
                            else "accept"))
        if keeper is None and str(who).endswith("/claim-keeper"):
            keeper = who
    names = re.compile(r"\b%s\b" % re.escape(tid))
    for m in metas.values():
        if (m.get("kind") in FOLLOW_UP_KINDS and m.get("to") != ac.HUMAN
                and m.get("id") != tid and m.get("status") not in dead
                and not any(o[0] == m.get("id") for o in out)
                and names.search("%s %s" % (m.get("title") or "", m.get("ask") or ""))):
            out.append((m["id"], "ticket", "rerun" if m.get("kind") == "verify" else "accept"))
    if keeper:
        out.append((keeper, "keeper", "accept"))
    return out


def _best(fus):
    """The follow-up to name: the last ``line``, else the first ticket, else the keeper.
    ``fus`` is a :func:`follow_ups` list (or part of one)."""
    lines = [f for f in fus if f[1] == "line"]
    return lines[-1] if lines else (fus[0] if fus else None)


def follow_up_of(board, tid, body=None):
    """The follow-up a ruling already has, as ``(ref, how)``, or None. ``how`` is ``line``
    (a ``keeper follow-up: T-NNNN`` line in its thread; ref the ticket id), ``keeper`` (a
    claim-keeper's line on it: the keeper acted, as on T-0979; ref the speaker) or
    ``ticket`` (a ``decision`` / ``verify`` ticket to a role whose title or ask names the
    ruling, as this code files it: ``... (ruling T-NNNN)``; ref its id). A ticket that
    only lists the ruling in its refs is not one: it may be about something else."""
    f = _best(follow_ups(board, tid, body))
    return (f[0], f[1]) if f else None


def plan(r, which, comment="", modulo=None, letter=None):
    """The follow-up ticket's fields for answer ``which`` (no write), or None for decline.
    ``modulo`` / ``letter``: the list and letter of an own option (``which`` ``listed``)."""
    quote = " ".join(str(comment or "").split())
    vrefs = [v["ref"] for v in r["verdicts"]]
    refs = [r["subject"], r["id"]] + [p for p in r["packets"] if p not in (r["subject"],)] + vrefs
    if which == "rerun":
        return {"to": r["expert"], "kind": "verify",
                "title": "Re-run the blind pass on %s (ruling %s)" % (r["subject"], r["id"]),
                "ask": "Verify %s in a fresh blind pass: the human ordered a re-run instead of "
                       "ruling on the inputs of pass %s (%s)." % (r["subject"], r["pass"], r["id"]),
                "deliverable": "A new pass with its decision record and packet.",
                "refs": refs,
                "detail": "The human's answer on %s: (c) re-run%s.\n\nThe earlier pass: `%s` "
                          "(A and B CONFIRMED on hash %s, modulo lists differing).%s"
                          % (r["id"], (" -- " + quote) if quote else "", r["pass_dir"],
                             r["statement_hash"],
                             ("\n\nThe dependency-settler stopped (S.json, S.md in the pass "
                              "folder): %s. Re-run once the statement is reworded or the proof "
                              "repaired." % _stops_text(r)) if r.get("stops") else "")}
    if which not in ("union", "intersection", "listed"):
        return None
    g = grounds(r, which, quote, modulo, letter)
    status = _target(g.get("modulo"))
    return {"to": r["keeper"], "kind": "decision",
            "title": "Status of %s -> %s (ruling %s)" % (r["subject"], status, r["id"]),
            "ask": "Set %s to %s%s (claims_set_status) on the human's ruling %s (%s), with "
                   "the grounds below (their `ruling` names it)." % (r["subject"], status,
                                            (" modulo " + _fmt(g["modulo"])) if g.get("modulo") else "",
                                            r["id"], which),
            "deliverable": "The status is set with grounds, or the ticket is rejected with "
                           "the reason.",
            "refs": refs,
            "detail": "\n\n".join(p for p in [
                "The human's answer on %s: %s%s."
                % (r["id"], _what(which, letter), (" -- \"%s\"" % quote) if quote else ""),
                "Pass `%s` of the Expert %s: A and B CONFIRMED on statement hash %s. "
                "A lists %s; B lists %s." % (r["pass_dir"], r["expert"], r["statement_hash"],
                                            _fmt(r["modulo_lists"]["A"]),
                                            _fmt(r["modulo_lists"]["B"])),
                ("The list %s is the ruling's own option's, neither run's list nor their "
                 "union or intersection (both list %s): check it before setting the status."
                 % (_fmt(g.get("modulo") or []), _fmt(r["intersection"])))
                if which == "listed" else "",
                ("The lists are the decision table's reduced ones (S-table.json): agreed %s; "
                 "differing %s; dropped mechanically %s." % (
                     _fmt(r["intersection"]), _fmt([x for x in r["union"]
                                                    if x not in r["intersection"]]),
                     _fmt(r["dropped"]))) if r.get("reduced") else "",
                ("The dependency-settler's stops (S.json, S.md in the pass folder): %s."
                 % _stops_text(r)) if r.get("stops") else "",
                "If the claim's statement hash is no longer %s (the statement was edited), do "
                "not set it: reject this ticket with that reason, for a re-run. An input that "
                "is itself unsettled stays in the modulo list." % r["statement_hash"],
                "Grounds (JSON): " + json.dumps(g, ensure_ascii=False, separators=(", ", ": ")),
            ] if p)}


def _deliver(board, tid, result, date):
    meta = boardlib.get_ticket(board, tid)[1]
    if meta.get("status") == "open":
        boardlib.transition_ticket(board, tid, "accepted", as_instance=ac.HUMAN, date=date)
        meta = boardlib.get_ticket(board, tid)[1]
    if meta.get("status") == "accepted":
        boardlib.transition_ticket(board, tid, "in-progress", as_instance=ac.HUMAN, date=date)
    boardlib.transition_ticket(board, tid, "delivered", result=result, as_instance=ac.HUMAN,
                               date=date)


#: this code's answer line: ``human decision: (<letter>) <which>``
RE_ANSWER_LINE = re.compile(r"^human decision: \(([a-h-])\) ([a-z-]+)")


def _answers(body):
    """``(letter, which)`` of this code's earlier answer lines on a ruling, in order."""
    out = []
    for _d, w, t in ac.thread_lines(body):
        # the human's own answer only: `human (via ...)` or `human/decisions` is bookkeeping
        m = RE_ANSWER_LINE.match(t) if w == ac.HUMAN else None
        if m and (m.group(1), m.group(2)) not in out:
            out.append((m.group(1), m.group(2)))
    return out


def _legacy(body):
    """True when the thread holds a human answer this code cannot read (no ``(x) <which>``,
    not a decline): a bare ``proceed`` from before #121, as on T-0979."""
    # the human's own answer only: `human (via ...)` or `human/decisions` is bookkeeping
    return any(w == ac.HUMAN and t.startswith("human decision:")
               and not RE_ANSWER_LINE.match(t) and not t.startswith("human decision: decline")
               for _d, w, t in ac.thread_lines(body))


def _is_answer(text):
    """A human answer line that is not a decline, by its recorded class, not its letter."""
    if not text.startswith("human decision:"):
        return False
    m = RE_ANSWER_LINE.match(text)
    return m.group(2) != "decline" if m else not text.startswith("human decision: decline")


def _dead_follow_ups(board, body):
    """The ``keeper follow-up:`` tickets of a thread that are cancelled or rejected."""
    ids = [m.group(1) for _d, _w, t in ac.thread_lines(body) for m in [RE_FOLLOW_UP.search(t)]
           if m]
    metas = {m.get("id"): m for m in boardlib.list_tickets(board, include_terminal=True)}
    return [i for i in dict.fromkeys(ids)
            if (metas.get(i) or {}).get("status") in ("cancelled", "rejected")]


def _answered(body, letter, which):
    """True when the thread already holds this code's answer line for this answer."""
    want = "human decision: (%s) %s" % (letter, which)
    # the human's own answer only: `human (via ...)` or `human/decisions` is bookkeeping
    return any(w == ac.HUMAN and (t == want or t.startswith(want + " "))
               for _d, w, t in ac.thread_lines(body))


def _last_word(body, letter, which):
    """Whether the human's last word on the ruling is this answer: nothing to write again. An
    answer repeated over another one, or after a note, is written."""
    decision, note = human_word(body)
    want = "human decision: (%s) %s" % (letter, which)
    return bool(decision) and not note and (decision[1] == want or decision[1].startswith(want + " "))


def _earlier(body):
    """The last human answer on the ruling, as ``<date> "<line>"``, or None."""
    # the human's own answer only: `human (via ...)` or `human/decisions` is bookkeeping
    rows = [(d, t) for d, w, t in ac.thread_lines(body)
            if w == ac.HUMAN and t.startswith("human decision:")]
    if not rows:
        return None
    d, t = rows[-1]
    t = " ".join(t.split())
    return '%s "%s"' % (d, t if len(t) <= 160 else t[:157] + "...")


#: the result :func:`record` delivers a ruling with
_RE_RESULT = re.compile(r"^Ruling \(([a-h-])\) ([a-z-]+): (?:follow-up (T-\d{4,}))?")


def _finished_on(meta, body):
    """``(letter, which, follow-up or None)`` a finished ruling was delivered on: its result,
    else its last answer line; None when neither can be read."""
    m = _RE_RESULT.match(str(meta.get("result") or ""))
    if m:
        return m.groups()
    said = human_word(body)[0]
    m = RE_ANSWER_LINE.match(said[1]) if said else None
    return (m.group(1), m.group(2), None) if m else None


def _acted(fus):
    return ", ".join("the claim-keeper's action (%s)" % ref if how == "keeper"
                     else "%s (%s)" % (ref, "a re-run" if act == "rerun" else "the status")
                     for ref, how, act in fus)


def _short(text, n=120):
    t = " ".join(str(text or "").split())
    return t if len(t) <= n else t[:n - 3] + "..."


def record(board, r, choice, comment="", workspace=None, date=None, ticket=None,
           action=None, force=False, lead=None):
    """Record the human's answer to ruling ``r`` and file its follow-up in the same step.

    ``choice`` is a letter (the ticket's own when its ask carries lettered options, #125,
    else the generic four) or ``None``; ``action`` (rerun, accept, wait, split, decline,
    union, intersection) names the answer by what it does, and must agree with the letter
    when both are given.

    Returns ``{"ref", "status", "choice", "follow_up", "filed"}``; ``filed`` is True only
    when this call filed the follow-up. Each step is written only when missing (the answer
    line, the follow-up, its ``keeper follow-up:`` line, the delivery), so a second record
    of a delivered ruling writes nothing and one after an interruption completes it. The
    answer a delivered or closed ruling was delivered on, given again when something of the
    human's came after it (:func:`_withdrawn`), is written once more, so the ruling stands
    again (#203); when its follow-up is no longer live that takes ``force`` and files a new
    one. Another answer on a finished ruling is refused.

    A follow-up of the same action is reused. A re-run is filed even when an earlier,
    different answer was acted on (the keeper set a status): a thread line names that
    answer and says its status stands until the new pass decides. Any other answer over an
    earlier, different one that was acted on is refused unless ``force``. A wait, split or
    other own option files nothing.

    ``lead`` is free text the human gave with this answer: its ``lead:`` line stands before the
    answer line, which is then written even when it stands already, so it is part of the answer
    and no later note on it."""
    date = date or ac.today()
    tid = r["id"]
    _path, meta, body = ticket or boardlib.get_ticket(board, tid)
    pick = resolve(r, meta, body, choice, action, force)
    which, letter, own = pick["which"], pick["letter"], pick["option"]
    cls = kind_of(which)
    status = meta.get("status")
    head, rest = "human decision: (%s) %s" % (letter, which), ""
    if own:
        rest += " [the ticket's own (%s): %s]" % (letter, _short(own))
    elif letter == "-":
        rest += " [not one of the ticket's own options]"
    if str(comment).strip():
        rest += " -- " + " ".join(str(comment).split())
    lead = " ".join(str(lead or "").split())

    def say(marker=""):
        if lead:
            boardlib.append_to_ticket(board, tid, "lead: " + lead, as_instance=ac.HUMAN, date=date)
        boardlib.append_to_ticket(board, tid, head + marker + rest, as_instance=ac.HUMAN, date=date)
    fus = follow_ups(board, tid, body)
    answered = _answered(body, letter, which)
    # an earlier accept that differs: another list by letter, or an answer with no letter
    # this code can read (a bare "proceed", before #121) that was acted on (review 3)
    clash = cls == "accept" and (
        any(kind_of(w) == "accept" and w != which for _l, w in _answers(body))
        or (not answered and _legacy(body) and any(f[2] == "accept" for f in fus)))
    match = [] if clash else [f for f in fus if f[2] == cls]
    differing = [f for f in fus if f not in match]
    ws = workspace if workspace is not None else boardlib._workspace_or_none()
    on = _finished_on(meta, body) if status in ("delivered", "closed") else None
    if status == "delivered" and match and on is None:
        if lead:
            boardlib.append_to_ticket(board, tid, "lead: " + lead, as_instance=ac.HUMAN, date=date)
        return {"ref": tid, "status": status, "choice": letter, "follow_up": _best(match)[0],
                "filed": False}
    if on and on[1] == which and (which in LETTER or on[0] == letter):
        # the answer it was delivered on, given again: written when it does not stand (a note
        # after it, a close with a reason, a later decision on the pass; :func:`_withdrawn`)
        live = [f for f in fus if f[2] == cls and on[2] in (None, f[0])]
        if live or cls not in ("accept", "rerun"):
            if lead or not _last_word(body, letter, which) or (
                    cls == "accept" and _withdrawn(board, r, body, which, ws)):
                say(_marker(board, r, ws))
            f = _best(live)
            return {"ref": tid, "status": status, "choice": letter,
                    "follow_up": f[0] if f else None, "filed": False}
        if not force:
            raise ac.AcademyError(
                "%s is %s on (%s) %s, but its follow-up %s is no longer live (cancelled or "
                "rejected). When the human answers so again, record it with --force: the "
                "ruling is taken up again and a new follow-up filed" % (
                    tid, status, letter, which, on[2] or ", ".join(_dead_follow_ups(board, body))
                    or "(none found)"))
        # before the answer line: this move's reason is a note on the earlier one
        boardlib.transition_ticket(board, tid, "in-progress", as_instance=ac.HUMAN, date=date,
                                   reason="answered again; its follow-up is no longer live")
        meta, body = boardlib.get_ticket(board, tid)[1:]
        status, match, differing = meta.get("status"), [], [f for f in fus if f[2] != cls]
    if status not in ("open", "accepted", "in-progress"):
        raise ac.AcademyError(
            "%s is %s%s: a finished ruling takes no other answer; ask the Expert for a new ruling"
            % (tid, status, " on (%s) %s" % on[:2] if on else ""))
    if which == "decline":
        if lead or not _last_word(body, letter, which):
            say()
        reason = " ".join(str(comment).split()) or "declined via /academy:decide"
        boardlib.transition_ticket(board, tid, "rejected" if status == "open" else "cancelled",
                                   reason=reason, as_instance=ac.HUMAN, date=date)
        have = _best(fus)
        return {"ref": tid, "status": "rejected" if status == "open" else "cancelled",
                "choice": letter, "follow_up": have[0] if have else None, "filed": False}
    over = differing and not match
    if over and cls != "rerun" and not force:
        tickets = [f[0] for f in differing if f[1] != "keeper"]
        if any(f[1] == "keeper" for f in differing):
            # the keeper's action is no ticket: nothing here undoes it (review 4)
            advice = "; the claim-keeper's status change is undone only by the claim-keeper"
        else:
            advice = "; or, as the human, cancel %s first, then record again" % ", ".join(tickets)
        raise ac.AcademyError(
            "%s was answered before (%s) and that answer was acted on: %s. (%s) %s is not "
            "recorded over it (a re-run would be: the earlier status stands until the new "
            "pass decides). To record it anyway, pass --force: what was done on the earlier "
            "answer stays done%s." % (
                tid, _earlier(body) or "the keeper acted on the ruling", _acted(differing),
                letter, which, advice))
    if lead or not _last_word(body, letter, which):
        say(_marker(board, r, ws) if answered else "")
    filed, new, how, to = False, None, None, ""
    if match:
        new, how = _best(match)[:2]
    elif cls in ("accept", "rerun"):
        spec = plan(r, which, comment, pick["modulo"], letter)
        _p, stored = boardlib.create_ticket(
            board, spec["to"], spec["title"], spec["ask"], spec["deliverable"],
            kind=spec["kind"], priority=r["priority"], refs=spec["refs"], parent=tid,
            budget={"runs": 1}, detail=spec["detail"], as_instance=ac.HUMAN,
            workspace=workspace, date=date, return_meta=True)
        new, how, to, filed = stored["id"], "ticket", spec["to"], True
    if how == "ticket":
        boardlib.append_to_ticket(
            board, tid, "keeper follow-up: %s%s (%s)" % (
                new, (" to " + to) if to else "",
                ("a re-run; no new status until it decides" if over else
                 "a re-run; no status now") if cls == "rerun" else "the status, on this ruling"),
            as_instance=ac.HUMAN, date=date)
    if over:
        boardlib.append_to_ticket(
            board, tid, "earlier ruling: %s, acted on: %s. %s" % (
                _earlier(body) or "none recorded by decisions.py", _acted(differing),
                ("Its status stands until the new pass %s decides." % new) if cls == "rerun"
                else "This answer (%s) %s was recorded over it with --force; what was done on "
                     "the earlier one is not undone." % (letter, which)),
            as_instance=ac.HUMAN, agent="decisions", date=date)
    if how == "keeper":
        result = ("Ruling (%s) %s: nothing filed; the claim-keeper had already set the status "
                  "(%s) before this answer" % (letter, which, new))
    elif new:
        result = "Ruling (%s) %s: follow-up %s%s" % (
            letter, which, new, " (the earlier ruling's status stands until it decides)"
            if over and cls == "rerun" else "")
    else:
        result = "Ruling (%s) %s: nothing filed (the ticket's own option: %s)" % (
            letter, which, _short(own, 100))
    _deliver(board, tid, result, date)
    return {"ref": tid, "status": "delivered", "choice": letter, "follow_up": new,
            "filed": filed}


# ----------------------------------------------------------------------------
# Stalled rulings
# ----------------------------------------------------------------------------

def stalled(board, workspace=None):
    """Rulings the human answered (a ``human decision:`` line, not a decline) that are not
    delivered: ``[{"id", "subject", "answer", "follow_up"}]``. ``follow_up`` is what
    ``follow_up_of`` found (an interrupted record, or a keeper who acted), or None (the
    stall of #121); ``record <id> --choice <a-c>`` completes either."""
    ws = workspace if workspace is not None else boardlib._workspace_or_none()
    roles = {n: i.get("role") for n, i in (ws or {}).get("instances", {}).items()}
    metas = boardlib.list_tickets(board, include_terminal=True)
    out = []
    for m in metas:
        if (m.get("kind") != "decision" or m.get("to") != ac.HUMAN
                or roles.get(m.get("from")) != "expert"
                or m.get("status") not in ("open", "accepted", "in-progress")):
            continue
        t = boardlib.get_ticket(board, m["id"])
        # the human's own answer only: `human (via ...)` or `human/decisions` is bookkeeping
        answers = [x for _d, w, x in ac.thread_lines(t[2]) if w == ac.HUMAN and _is_answer(x)]
        if not answers:
            continue
        r = find_ruling(board, m["id"], ws, ticket=t)
        if not r:
            continue
        have = follow_up_of(board, m["id"], t[2])
        out.append({"id": m["id"], "subject": r["subject"], "answer": answers[-1],
                    "follow_up": have[0] if have else None})
    return out
