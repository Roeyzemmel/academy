"""A pinpoint (``Theorem 1.12(a)``) and the card it names: one reader (#196).

The registry's discharge, the deep dive and the Expert's cards each compared pinpoints by
their letters and digits only, so ``Thm1.12`` and ``Thm11.2`` were one pinpoint and a
``match`` card at one established the other.
"""

import re

_RE_NUMBERED_ITEM = re.compile(r"(?<=\d)[^0-9a-z(]*\(\s*(?=\d)")
_RE_OTHER = re.compile(r"[^0-9a-z\x01]+")
_RE_BETWEEN_DIGITS = re.compile(r"(?<=\d) (?=\d)")


def pin_key(pin):
    """What the spellings of one pinpoint share: its letters and digits, a separator between
    two numbers kept as ``-`` and a numbered item as ``(``. ``Theorem 1.12``,
    ``theorem-1-12`` and ``Theorem1.12`` agree; ``Theorem 11.2``, ``Theorem 1.1(2)`` and
    ``Thm 1.12`` (another word) do not."""
    s = _RE_NUMBERED_ITEM.sub("\x01", str(pin or "").lower())
    s = _RE_BETWEEN_DIGITS.sub("-", _RE_OTHER.sub(" ", s).strip())
    return s.replace(" ", "").replace("\x01", "(")


def card_at(pin, stem, field=""):
    """Whether the card of file ``<stem>.md`` with frontmatter ``pinpoint: <field>`` is the
    card at ``pin``. A stem is a slug, in which ``1(2)``, ``1.2`` and a second card of ``1``
    look alike: there the ``field`` decides, unless ``pin`` is the slug itself."""
    want, said = pin_key(pin), pin_key(field)
    if not want:
        return False
    if want == said:
        return True

    def flat(k):
        return k.replace("(", "-")
    name = flat(pin_key(stem))
    if name != flat(want):
        return False
    if str(pin).strip().lower() == str(stem).lower():
        return True
    return not (said and re.fullmatch(re.escape(flat(said)) + r"(?:-\d+)?", name))
