"""A pinpoint (``Theorem 1.12(a)``) and the card it names: one reader (#196).

The registry's discharge, the deep dive and the Expert's cards each compared pinpoints by
their letters and digits only, so ``Thm1.12`` and ``Thm11.2`` were one pinpoint and a
``match`` card at one established the other.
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


def card_at(pin, stem, field=""):
    """Whether the card of file ``<stem>.md`` with ``pinpoint: <field>`` is the card at
    ``pin`` (:func:`card_doubt`)."""
    return card_doubt(pin, stem, field) is None
