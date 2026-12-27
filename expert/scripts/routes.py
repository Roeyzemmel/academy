"""routes.py -- the Expert's routing table: which skill or agent handles a ticket.

The one part of the Expert's inbox that is not shared (``inbox.py`` wraps the academy's
``inbox_core``). ``route(meta)`` gives ``{how, target, why}``:

| kind | route |
|---|---|
| verify | skill ``expert:verify`` (review-chair; two rigor-reviewer runs) |
| verify whose subject is a ``bib:`` card (``ac.card_subject``) | skill ``expert:cite``: a card has no proof to review (#172) |
| cite | skill ``expert:cite`` (librarian) |
| lookup, question | agent ``clerk``; a miss escalates to ``librarian`` |
| referee | skill ``expert:referee`` |
| notation | skill ``expert:domain`` (librarian) |
| any kind with ``final_to`` beyond the Expert | agent ``research-intake`` (toward the Researcher or Scientist) or ``paper-liaison`` (toward an Author): a relay |
| an Author's ``decision`` for the keeper whose whole title and ask want only ``aliases`` rows or a ``where`` of its paper's records | ``reject``: no keeper tool writes those fields and the record is in the Author's home, so the Author files it as an ``apply`` ticket to itself (#177) |
| research without ``final_to``, or with ``final_to`` the Expert | agent ``research-intake``, read as ``final_to: researcher`` |
| note | ``human``: a note is for the Author; block with ``waiting_on [human]`` |
| decision, other | ``human``: block the ticket with ``waiting_on: [human]`` |
| any other kind | ``reject``: not Expert work; the reason names the role it belongs to and, for Researcher or Scientist work, says to ask through a ``research`` ticket to the Expert with ``final_to``; for an Author kind (``ac.AUTHOR_KINDS``), says to file it as the Author, as the ``tickets_create`` refusal does (#131) |
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import _academy as ac  # noqa: E402

ROUTES = {
    "verify": ("skill", "expert:verify", "review-chair runs the pair and applies the table"),
    "cite": ("skill", "expert:cite", "librarian: bib entry, card, index row"),
    "lookup": ("agent", "clerk", "quick answer from hot.md and the library; a miss escalates"),
    "question": ("agent", "clerk", "the clerk first; a miss escalates to the librarian"),
    "referee": ("skill", "expert:referee", "cold whole-paper read, landed as a packet"),
    "notation": ("skill", "expert:domain", "librarian edits the domain pack"),
    "research": ("agent", "research-intake",
                 "relay toward the Researcher: no final_to (or final_to the Expert) is "
                 "read as final_to researcher"),
    "note": ("human", "human", "a note is for the Author; block with waiting_on [human]"),
    "decision": ("human", "human", "only the human decides: block with waiting_on [human]"),
    "other": ("human", "human", "no Expert route: block with waiting_on [human]"),
}
BELONGS = {
    "prove": "researcher", "review-experiment": "researcher", "generalize": "researcher",
    "experiment": "scientist", "test": "scientist", "code": "scientist",
}
BELONGS.update({k: "author" for k in ac.AUTHOR_KINDS})
#: relay tickets (final_to beyond the Expert) go to the relay of their crossing
RELAYS = {"researcher": "research-intake", "scientist": "research-intake",
          "author": "paper-liaison"}


def _final_role(meta):
    ft = meta.get("final_to")
    return ac.role_of(ft) if ft and ft not in ac.ROLES else ft


#: #177: the one wording read as an ask for the naming fields of a paper's registry record
#: only (its ``aliases``, its ``where``). A rejection is final, so the whole title and the
#: whole ask must be made of these clauses; anything else is relayed
_LABEL = r"(?:[a-z][a-z0-9]*:){1,2}[A-Za-z0-9][\w-]*"
_TEX = r"[\w./-]+\.tex"
_NO_STATUS = r"\(?no (?:other )?status change\)?"
_PAIR = (r"(?:the )?(?:alias )?%s (?:on|to|for|->) (?:the record (?:of )?)?%s"
         r"(?: \(and its where to %s\))?" % (_LABEL, _LABEL, _TEX))
_ASK_CLAUSE = "|".join((
    r"(?:add|record|write) (?:the )?alias(?:es)?(?: rows?)?(?: %s)?"
    r"(?: for \w+ labels? added in [\w-]+(?: \(T-\d+\))?)?:? %s(?:(?:,? and|,) %s)*"
    % (_NO_STATUS, _PAIR, _PAIR),
    r"(?:set|update) (?:the )?where (?:of|on) %s to %s" % (_LABEL, _TEX)))
#: what may stand beside them: no status asked, the reword reviews owed (verify tickets)
_BESIDE = r"%s|record the reword reviews? owed(?: listed in the detail)?" % _NO_STATUS
_TITLE_CLAUSE = "|".join((
    r"(?:alias|where|where/alias|alias/where)(?: rows?)?(?: of| for)? %s(?: (?:on|to) %s)?" % (_LABEL, _LABEL),
    r"(?:alias|where)(?: rows?)? for the retyped [\w-]+ (?:statements?|labels?)",
    r"%s reworded" % _LABEL))
RE_NAMING_ASK = re.compile(r"(?i)(?:%s)(?:; (?:%s|%s))*\.?" % (_ASK_CLAUSE, _ASK_CLAUSE, _BESIDE))
#: a title: "Keeper: ...", its clauses, and where it was found, in brackets
RE_NAMING_TITLE = re.compile(r"(?i)(?:keeper|registry|paper records?): (?:%s)(?:; (?:%s))*"
                             r"(?: \((?:markings|appendix|section|sec)[ :][\w.,: -]*\))?\.?"
                             % (_TITLE_CLAUSE, _TITLE_CLAUSE))
NAMING_WHY = ("an alias or where edit of a paper's record changes no status, no keeper tool "
              "writes those fields, and the record is in the Author's home, so relaying it ends "
              "blocked (#177): reject it with that reason; the Author files it as an apply "
              "ticket to its own instance (a reworded statement shows in registry.py stale, and "
              "its review is a verify ticket)")


def naming_only(meta):
    """Whether a new ``decision`` ticket from an Author asks the keeper for ``aliases`` or
    ``where`` of its records and for nothing else (#177): its title and its ask are read
    whole (``RE_NAMING_TITLE``, ``RE_NAMING_ASK``). In doubt it is relayed, and
    research-intake, which reads the detail too, fails it fast. A ticket already relayed
    keeps its route."""
    if ac.role_of(meta.get("from")) != "author" or meta.get("_return") or \
            meta.get("kind") != "decision" or \
            meta.get("status") not in (None, "open", "accepted"):
        return False
    title, ask = (" ".join(str(meta.get(k) or "").split()) for k in ("title", "ask"))
    return bool(RE_NAMING_TITLE.fullmatch(title) and RE_NAMING_ASK.fullmatch(ask))


def route(meta):
    final = _final_role(meta)
    if final == "researcher" and naming_only(meta):
        return {"how": "reject", "target": None, "why": NAMING_WHY}
    if final and final != "expert" and final in RELAYS:
        return {"how": "agent", "target": RELAYS[final],
                "why": "relay toward %s: check, sharpen, forward (final_to)" % final}
    kind = meta.get("kind") or "other"
    card = ac.card_subject(meta)
    if card:
        how, target, _why = ROUTES["cite"]
        return {"how": how, "target": target,
                "why": "the input to establish is the card %s, which has no proof to review "
                       "(#172): librarian" % card}
    if kind in ROUTES:
        how, target, why = ROUTES[kind]
        return {"how": how, "target": target, "why": why}
    role = BELONGS.get(kind, "another role")
    why = "a %s ticket is %s work, not Expert work; reject it with that reason" % (kind, role)
    if role in ("researcher", "scientist"):
        why += ("; ask through a research ticket to the Expert with final_to %s" % role)
    elif role == "author":
        # no relay carries an Author's own kind: say what tickets_create says (#131)
        why += ("; it is filed as the Author (instance: the Author, to: the Author), "
                "not through the Expert")
    return {"how": "reject", "target": None, "why": why}
