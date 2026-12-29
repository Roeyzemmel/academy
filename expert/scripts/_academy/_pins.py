"""A pinpoint (``Theorem 1.12(a)``) and the card it names: one reader (#196).

The registry's discharge, the deep dive and the Expert's cards each compared pinpoints by
their letters and digits only, so ``Thm1.12`` and ``Thm11.2`` were one pinpoint and a
``match`` card at one established the other.

:func:`open_checks` reads the ``[CHECK]`` marks of a card's text: with one of them open the
card establishes nothing (#191, the human's decision of 2026-12-29).
"""

import re

_RE_NUMBERED_ITEM = re.compile(r"(?<=\d)[^0-9a-z(]*\(\s*(?=\d)")
_RE_PRIME = re.compile(r"(?<=\d)\s*(?:['\u2019\u2032]+|\u2033|\^\{?\\prime\}?)(?![a-z0-9])")
#: what stands between two numbers: ``.`` one number (1.12), ``-`` a range (14-16), else ``,``
_RE_BETWEEN = re.compile(r"(?<=[\d'])([^0-9a-z(']+)(?=\d)")
#: a file name written as a pinpoint (``prop1-39-normal-coverings``), never a range
_RE_SLUG = re.compile(r"^(?=.*(?:[a-z]-|-[a-z]))[a-z0-9-]+$")
_RE_OTHER = re.compile(r"[^0-9a-z.,('-]+")
_RE_LOOSE = re.compile(r"(?<![\d'])[.,'(-]+|[.,-]+(?!\d)|\((?!\d)")


def unquoted(item):
    """An input as text: spaces collapsed, the quotes around it dropped. The last ``'`` of
    ``bib:KEY#Lemma 2.3'`` is a prime, not a quote."""
    s = " ".join(str(item or "").split()).strip('`"')
    if s[:1] == "'":
        return s[1:-1].strip("`\"") if s[-1:] == "'" and len(s) > 1 else s[1:]
    return s if re.search(r"\d'+$", s) else s.rstrip("`'\"")


def _between(m):
    s = m.group(1)
    return "-" if re.search(r"[-\u2010-\u2015]", s) else "." if "." in s else ","


def pin_key(pin):
    """What the spellings of one pinpoint share: its letters and digits, with what stands
    between two numbers (``1.12``, the range ``14-16``, the item ``1(2)``) and a prime.
    ``Theorem 1.12`` and ``theorem1.12`` agree; ``Theorem 11.2``, ``Theorem 1(12)``,
    ``Theorem 1-12``, ``Theorem 1.12'`` and ``Thm 1.12`` (another word) do not. In a file
    name (``theorem-1-12``) the numbers are read as ``1.12``, the usual case."""
    s = _RE_PRIME.sub("'", str(pin or "").lower())
    s = _RE_NUMBERED_ITEM.sub("(", s)
    s = _RE_BETWEEN.sub("." if _RE_SLUG.match(s.strip()) else _between, s)
    return _RE_LOOSE.sub("", _RE_OTHER.sub("", s))


def _flat(key):
    """``key`` as a file name keeps it: every separator ``-``, no prime."""
    return re.sub(r"[.,(]", "-", key.replace("'", ""))


def _numbers(key):
    m = re.search(r"\d.*", key)
    return m.group(0) if m else ""


def card_doubt(pin, stem, field=""):
    """How the card of file ``<stem>.md`` with frontmatter ``pinpoint: <field>`` stands to
    ``pin``: ``None`` when it is the card at ``pin``, ``""`` when it is another one, else why
    that cannot be told. A file name is a slug, in which ``1.2``, ``1(2)``, ``1-2``, ``1.2'``
    and a second card of ``1`` look alike: the ``field`` decides between them, unless ``pin``
    is the file name itself. Where neither tells, the card is not taken."""
    want, said = pin_key(pin), pin_key(field)
    if not want:
        return ""
    if want == said:
        return None
    if _flat(pin_key(stem)) != _flat(want):
        return ""
    slug = str(pin).strip()
    if slug.lower() == str(stem).lower() or _RE_SLUG.match(slug) and want == pin_key(stem):
        return None
    num, has = _numbers(want), _numbers(said)
    if not has:
        return None if not re.search(r"[.,('-]", num) else (
            "its file name does not tell %s from another spelling of these numbers, and its "
            "pinpoint field names no number" % pin)
    if has.startswith(num) and not re.match(r"[\d.,('-]", has[len(num):]):
        return None
    return "its file name is alike, and its pinpoint field says %s" % str(field).strip()


_WORDS = {"section": "sect", "sec": "sect", "\u00a7": "sect", "thm": "theorem", "lem": "lemma",
          "prop": "proposition", "cor": "corollary", "def": "definition", "defn": "definition",
          "rmk": "remark", "rem": "remark", "ex": "example", "ch": "chapter"}
_RE_LABELLED = re.compile(r"(?i)(\b[a-z]+\.?|\u00a7)\s*(\d[\d.]*(?:\s*\(\w{1,3}\))*['\u2019\u2032]?)")


def _labelled(text):
    m = _RE_LABELLED.search(str(text or ""))
    if not m:
        return None
    word = m.group(1).lower().rstrip(".")
    return _WORDS.get(word, word), pin_key("x" + m.group(2).rstrip("."))[1:]


#: what may stand before the pinpoint a card is of: nothing else ("Proof of", "Remark after")
_RE_LEAD = re.compile(r"(?i)[\s(\[]*(?:new(?:\s+pinpoint)?|pinpoint|intro(?:duction)?)?[\s,:(]*")
#: what follows it on a card of something beside it ("Lemma 6, proof", "Sect. 2 (before 2.1)",
#: "Section 3, Remark 3.4", "Theorem 1.2 - proof"); "Lemma 3.1 (p. 4; proof pp. 4-5)" only says where its proof is
_RE_BESIDE = re.compile(
    r"(?i)(?:[\s,;:()\u2010-\u2015-]|v\d+\b|printed\b|(?:pp?\.\s*)[\d\u2013-]+)*(?:(?:the|its|first|last|final|following|"
    r"preceding)\s+)*(?:proof\b(?!\s*(?:pp?\.|sec))|sketch\b|remarks?\b|after\b|before\b|paragraph\b|"
    r"sentence\b|text\b|following\b|preceding\b|discussion\b|example\b|footnote\b)")


def names_first(pin, field):
    """Whether a card whose ``field`` names more than a pinpoint is the card of ``pin``: its
    first pinpoint is ``pin``, however the word is abbreviated (``Sect. 3.5 The developing map``
    for ``Sect3.5``, ``NEW pinpoint, \u00a72.1`` for ``Section 2.1``), and the card is of that
    result itself, not of its proof or of what stands beside it. Looser than :func:`card_at`:
    only for an input that a person or a run says it checked against the card
    (``grounds.established``)."""
    field = str(field or "")
    want, m = _labelled(pin), _RE_LABELLED.search(field)
    rest = _RE_LABELLED.sub("", str(pin or ""), count=1).strip(" .")
    return bool(want and m) and not rest and want == _labelled(field) \
        and bool(_RE_LEAD.fullmatch(field[:m.start()])) and not _RE_BESIDE.match(field[m.end():])


def card_at(pin, stem, field=""):
    """Whether the card of file ``<stem>.md`` with ``pinpoint: <field>`` is the card at
    ``pin`` (:func:`card_doubt`)."""
    return card_doubt(pin, stem, field) is None


#: a check mark (``[CHECK]``, ``[CHECK T-1144]``, any case; ``[CHECK]s``, ``**[CHECK]**``) and
#: what the decision table takes for one (``decision_table.RE_OPEN_CHECK``)
_RE_MARK = re.compile(r"(?i)\[\s*check\b(?:[^\[\]]*(\])(?:s\b|[*`]+)?)?")
#: where a line starts something else than the sentence above it: a bullet, a heading, a quote,
#: a table row, a ``field:`` (the frontmatter's ``checked: DATE`` is of the card, not of a mark)
_RE_NEW_BLOCK = re.compile(r"\n[ \t]*(?=\n|[-*+>#|]|\d+[.)][ \t]|[A-Za-z_]+:)")
#: words that govern the mark from before it: ``None of the [CHECK]s is resolved``, ``once the
#: [CHECK] is confirmed``
_RE_GOVERNED = re.compile(
    r"(?i)\b(?:not|no|none|neither|never|nobody|some|half|most|many|few|if|once|when|whenever|until|"
    r"till|unless|whether|while|after|before|that|which|pretend|assume|assuming|suppose|say|says|claims)"
    r"(?:\s+(?:all|any|both|each|every|one|of|the|this|these|those|its|his|her|their|that|a|"
    r"attempt's|proof's|card's))*[\s*`(]*$")
#: said of the mark itself: ``[CHECK] is confirmed``, ``[CHECK] resolved``, ``[CHECK] on the
#: standing hypotheses settled above``
_RE_SETTLED = re.compile(
    r"(?i)[\s*`]*(?:(?:(?:is|are|was|were|has\s+been|have\s+been)\s+(?:now\s+)?)?%s|"
    r"(?:on|of|about)\s+(?P<what>[^:,()\[\]]{1,80}?)\s+(?:(?:is|are|was|were)\s+%s|"
    r"%s(?=\s+(?:above|below|here)\b|\s*[:,)]|\s*$)))"
    % (("(?:confirmed|settled|resolved|verified|checked)\\b",) * 3))
#: all that may follow the word in its sentence: where, when or against what it was settled, a
#: parenthesis, and the reason after a colon. Anything else leaves the mark open
_RE_THEN = re.compile(
    r"(?i)(?:\s+(?:above|below|here)\b|,?\s+(?:(?:on|in|by|at|of|against|from|with)\s+)?"
    r"(?:\d{4}-\d\d-\d\d\b|[TP]-\d+\b|pp?\.\s*\d[\d\u2013,-]*|v\d+\b)|"
    r"\s+(?:in|by|of|against|from|with)\s+(?:the\s+)?(?:(?:published|printed|journal|arxiv)\s+version|"
    r"source|quote|paper|text|extraction|pdf|page\s+images?|original)\b)*"
    r"(?:\s*\([^()]*\))?[\s*`)]*(?::\s*(?P<why>\S.*))?$")
#: a reason names something that can be looked up: a number, a quotation, a place
_RE_EVIDENCE = re.compile(r"(?i)\d|[\"\u201c\u201d$]|\bquote|\babove\b|\bbelow\b")
#: and not denied, limited, put off, asked, or said by a clause of something else
_RE_UNSETTLED = re.compile(
    r"(?i)\?|\b(?:not|no|never|nor|none|cannot|only|except|but|partly|partially|later|until|till|unless|"
    r"if|whether|when|once|while|should|must|may|might|need|needs|be|open|pending|still|yet|"
    r"what|which|that|who|how|we|i|he|she|they|it|"
    r"part|parts|partial|half|some|most|almost|nearly|hardly|barely|scarcely|nobody|nothing|nowhere|"
    r"neither|without|false|falsely|untrue|wrong|wrongly|incorrect|incorrectly|negative|negatively|"
    r"fail|fails|failed|failing|error|errors|mistake|mistaken|differ|differs|different|contradict\w*|"
    r"refute[sd]?|disprove[ds]?|disproved|doubt\w*|un(?:clear|confirmed|settled|resolved|verified|checked|"
    r"known|proved)|missing|lack|lacks|lacking|absent|instead|however|although|though|apart|excluding|"
    r"modulo|assum\w+|maybe|perhaps|probably|presumably|apparently|supposedly|allegedly|seems?|"
    r"\d+\s+(?:out\s+)?of\s+\d+|guess\w*|memory|todo|tbc|tbd)\b|n't\b")
#: what the next clause, sentence or line takes back: ``confirmed. But H3 fails.``
_RE_TAKEN_BACK = re.compile(
    r"(?i)[\W\d_]*(?:but|except|excepting|however|only|not|though|although|yet|still|apart|unless|"
    r"nevertheless|nonetheless|partly|partially|in\s+part|wrong|wrongly|false|falsely|negative|"
    r"(?:this|that|it|these|they)\s+(?:(?:is|are|was|were|does|do|did|holds?)\s+)?"
    r"(?:only|not|wrong|false|incorrect|fails?|failed))\b")
_RE_DEFEATED = re.compile(
    r"(?i)\b(?:but|except|however|only|not|cannot|open|partly|partially|part|wrong|false|incorrect|"
    r"fails?|failed|unless|though|although)\b|n't\b")
#: the end of a sentence; the period of ``p. 67`` is none
_RE_STOP = re.compile(r"(?i)(?<!\bp)(?<!\bpp)[.!](?=\s|$)|(?<=\bp)\.(?=\s*$)|\[\s*check\b")


def open_checks(text):
    """The unresolved ``[CHECK]`` marks of a card's ``text``, each as the words before it; []
    when there is none. A mark is resolved only when the card records it as checked: right after
    it, in the same sentence, the card says of it that it is confirmed, settled, resolved,
    verified or checked, and then at most where, when or against what, and after a colon the
    reason; with no word that denies, limits or puts that off, there or in what follows. In
    doubt it is open: a mark that stands alone, one that is only mentioned, one settled in
    another place (say it at the mark, or replace the mark by the quote)."""
    out = []
    blocks = [" ".join(b.split()) for b in
              _RE_NEW_BLOCK.split(str(text or "").replace("\r\n", "\n"))]
    for n, block in enumerate(blocks):
        for m in _RE_MARK.finditer(block):
            if not (m.group(1) and _recorded(block[:m.start()], block[m.end():], blocks[n + 1:])):
                out.append(re.sub(r"^[-*+>#|\s]+", "", block[:m.end()])[-120:])
    return out


def _recorded(before, after, blocks):
    """Whether the words ``after`` a mark record it as checked (:func:`open_checks`);
    ``blocks``: the lines under its own."""
    stop = _RE_STOP.search(after)
    sentence, rest = (after[:stop.start()], after[stop.start():]) if stop else (after, "")
    said, _, clauses = sentence.partition(";")
    got = _RE_SETTLED.match(said)
    then = _RE_THEN.match(said, got.end()) if got else None
    if not then or _RE_GOVERNED.search(before) or _RE_UNSETTLED.search(said) or \
            then.group("why") and not _RE_EVIDENCE.search(then.group("why")):
        return False
    rest = rest if rest.strip(" .!") else " ".join(b for b in blocks if b)
    return not (_RE_DEFEATED.search(clauses) or _RE_TAKEN_BACK.match(rest))
