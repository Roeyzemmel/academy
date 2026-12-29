"""Tickets (docs/protocol.md): vocabulary, transitions, routing edges, blocking,
validation, file names and the thread. Rules on ticket data only; the two rules that
read other tickets through a store (``relay_depth``, ``mirror_blocks``) are in ``_store``.

Part of the academy library (see the package docstring in ``__init__.py``); callers use
the names through the package, never through this module.
"""

import os
import re

from ._base import (
    AcademyError, HUMAN, MODELS, RE_COWORK, RE_DATE, RE_INSTANCE, RE_PACKET_ID,
    RE_TICKET_ID, ROLES, today)
from ._files import IDS_DIR, write_frontmatter

# ----------------------------------------------------------------------------
# Tickets
# ----------------------------------------------------------------------------

TICKET_STATUSES = ("open", "accepted", "in-progress", "delivered", "closed",
                   "rejected", "cancelled", "blocked", "partial")
TERMINAL = ("closed", "rejected", "cancelled")
#: #100 part 1 (the human's ruling, 2026-11-20): the work was done but the deliverable was
#: not met. Not terminal (the sender reopens, closes or cancels it), never taken by an inbox
#: pick, and back for a waiter or a relay's return leg as a delivered ticket is
PARTIAL = "partial"
#: the statuses of a ticket that is back with its receiver's answer (delivered or partial)
BACK = ("delivered", PARTIAL)
TICKET_KINDS = ("verify", "cite", "lookup", "prove", "review-experiment", "generalize",
                "experiment", "test", "code", "notation", "referee", "build", "figure",
                "decision", "question", "research", "note", "write", "apply", "copy",
                "sweep", "other")
PRIORITIES = ("high", "normal", "low")

#: (from, to) -> parties who may make the transition; 'human' may make any, always.
#: Mirrors permissions.json "tickets.transitions" (a test keeps them equal).
TRANSITIONS = {
    ("open", "accepted"): ("receiver",),
    ("open", "rejected"): ("receiver",),
    ("open", "blocked"): ("receiver",),
    ("open", "cancelled"): ("sender",),
    ("accepted", "in-progress"): ("receiver",),
    ("accepted", "blocked"): ("receiver",),
    ("accepted", "rejected"): ("receiver",),
    ("accepted", "cancelled"): ("sender",),
    ("in-progress", "delivered"): ("receiver",),
    ("in-progress", "blocked"): ("receiver",),
    # started and put back, untouched, for a later run (a clerk releasing a ticket it took):
    # one direct step, no reason (#123: 20 refusals 2026-11-14..19 of the hint offered
    # before, in-progress -> blocked -> accepted, whose blocked needs waiting_on)
    ("in-progress", "accepted"): ("receiver",),
    # started, and it turns out it cannot be done as asked: rejected with a reason, as from
    # open or accepted (the human's decision, 2026-11-14; before, the route offered was
    # in-progress -> blocked -> accepted -> rejected)
    ("in-progress", "rejected"): ("receiver",),
    ("in-progress", "cancelled"): ("sender",),
    ("blocked", "accepted"): ("receiver",),
    ("blocked", "in-progress"): ("receiver",),
    ("blocked", "cancelled"): ("sender",),
    ("delivered", "closed"): ("sender",),
    ("delivered", "in-progress"): ("sender",),
    # #100: the work done, the deliverable not met; a delivered ticket --check refused for
    # want of its artefact is re-marked by its receiver
    ("in-progress", "partial"): ("receiver",),
    ("delivered", "partial"): ("receiver",),
    ("partial", "in-progress"): ("sender",),
    ("partial", "closed"): ("sender",),
    ("partial", "cancelled"): ("sender",),
    # re-review of ca04c0e, finding B: a partial ticket reopened twice is parked on the
    # human by its sender (waiting_on [human], with the reason)
    ("partial", "blocked"): ("sender",),
}

#: ticket frontmatter fields by owner (mirrors permissions.json "tickets.fields")
TICKET_FIELDS = {
    "system": ("id", "from", "created", "updated"),
    # decision_choice: the alternative the human chose on /academy:decide (#86), which the
    # agent that resumes the ticket does; written only by decisions.py record, as the human
    "human_only": ("to", "decision_choice"),
    "sender": ("title", "kind", "ask", "deliverable", "refs", "priority", "budget",
               "parent", "blocks", "agenda", "domain", "final_to", "campaign", "cowork"),
    "receiver": ("status", "result", "waiting_on", "blocked_by", "reopen_if", "packets"),
}
TICKET_KEY_ORDER = ("id", "title", "kind", "from", "to", "status", "priority", "ask",
                    "deliverable", "refs", "agenda", "domain", "parent", "final_to", "campaign",
                    "cowork", "decision_choice", "blocks", "waiting_on", "blocked_by", "reopen_if", "budget", "result",
                    "packets", "created", "updated")
REQUIRED_TICKET_FIELDS = ("id", "title", "kind", "from", "to", "status", "ask",
                          "deliverable", "priority", "budget", "created", "updated")
THREAD_HEADING = "## Thread"
#: the speaker of a line the main Claude session wrote as the human (#100): not the
#: human's own words, which stay plain ``human`` (``format_who(..., via=...)``)
HUMAN_VIA_SESSION = "human (via main session)"
#: the values of ``via``: who actually wrote a ``human`` line
VIA_SESSION = "session"
VIAS = (VIA_SESSION, "human")
RE_THREAD_LINE = re.compile(r"^- (\d{4}-\d{2}-\d{2}) (human \(via [^)]*\)|[^\s:]+): (.*)$")
RE_WHO = re.compile(r"^(human|human \(via main session\)"
                    r"|(author|researcher|expert|scientist)@[a-z0-9][a-z0-9-]*"
                    r"(/[a-z0-9][a-z0-9-]*)?)$")


def is_party(name):
    """True for a valid 'from'/'to' value: an instance name or 'human'."""
    return name == HUMAN or (isinstance(name, str) and RE_INSTANCE.match(name) is not None)


#: the ticket chain (docs/protocol.md section 5); permissions.json tickets.edges overrides
CHAIN_DEFAULT = ("author", "expert", "researcher", "scientist")
#: the directional relay of a crossing: (from role, middle role, "down" or "up") -> agent
RELAYS = {("author", "expert", "down"): "research-intake",
          ("researcher", "expert", "up"): "paper-liaison",
          ("expert", "researcher", "down"): "experiment-spec",
          ("scientist", "researcher", "up"): "lit-request"}
#: the agent name of a role skill running in the main session inside a home
MAIN_AGENT = "main"
#: the ticket kinds only an Author's own agents do (author/scripts/routes.py); no relay
#: carries them, so a non-Author files one as the Author, to itself (#131)
AUTHOR_KINDS = ("write", "apply", "copy", "figure", "build", "sweep")


def role_of(party, workspace=None):
    """The role of an instance name ('author@main' -> 'author'); None for 'human'."""
    if not party or party == HUMAN:
        return None
    inst = (workspace or {}).get("instances", {}).get(party)
    if inst and inst.get("role"):
        return inst["role"]
    m = RE_INSTANCE.match(str(party))
    return m.group(1) if m else None


def ticket_edges(perms):
    """permissions.json tickets.edges with defaults: chain, maxHops, liaisons, exempt."""
    e = ((perms or {}).get("tickets") or {}).get("edges") or {}
    return {"chain": list(e.get("chain") or CHAIN_DEFAULT),
            "maxHops": int(e.get("maxHops", 3)),
            "liaisons": dict(e.get("liaisons") or {}),
            "exempt": list(e.get("exempt") or [])}


def relay_direction(frm, to, final_to, chain=None, workspace=None):
    """Which way a relay ticket travels along ``chain``: +1 down (toward its last role),
    -1 up (toward its first), 0 when it cannot be told.

    Read from ``frm`` to ``final_to``; failing that (a party without a chain role, such
    as 'human', or the same role at both ends) from ``frm`` to ``to``, then from ``to``
    to ``final_to``. A party is a chain role or an instance.
    """
    chain = list(chain or CHAIN_DEFAULT)

    def place(party):
        if not party:
            return None
        role = party if party in chain else role_of(party, workspace)
        return chain.index(role) if role in chain else None

    f, t, F = place(frm), place(to), place(final_to)
    for a, b in ((f, F), (f, t), (t, F)):
        if a is not None and b is not None and a != b:
            return 1 if b > a else -1
    return 0


def relay_return_ready(meta, status_of, workspace=None):
    """Whether a blocked relay parent is ready for its return leg (protocol section 5.2).

    True when ``meta`` is ``blocked``, carries a ``final_to`` beyond its receiver's own
    role, waits on ticket ids only (no ``human``), and every one of them is
    ``delivered``, ``partial`` or terminal. ``status_of`` maps a ticket id to its status (None when
    the ticket is not found). A ``research`` ticket to an Expert with no ``final_to``
    (or ``final_to`` the Expert) reads as ``final_to: researcher``, as research-intake
    reads it.
    """
    if meta.get("status") != "blocked" or not _relay_final(meta, workspace):
        return False
    return released_waits(meta, status_of)


def _relay_final(meta, workspace=None):
    """The role a relay ticket is passed on to, beyond its receiver's own; None when
    ``meta`` is no relay ticket (its receiver answers it)."""
    ft = meta.get("final_to")
    final = (ft if ft in ROLES else role_of(ft, workspace)) if ft else None
    receiver = role_of(meta.get("to"), workspace)
    if meta.get("kind") == "research" and receiver == "expert" and \
            final in (None, "expert"):
        final = "researcher"
    return final if final != receiver else None


def relay_children_back(meta, metas, workspace=None):
    """The ids of the children a released relay ticket was answered by (#178): ``meta`` is
    a relay ticket that is ``open``, ``accepted`` or ``in-progress``, and ``metas`` (the
    board's) hold children its receiver filed under it, toward ``final_to``, that are back
    (``BACK``). Such a ticket is concluded with them, not relayed again. Empty when there
    is none, or while another such child is still out. A child already ``closed`` was
    concluded before: the relay was reopened for more than its answer. A rejected or
    cancelled child answers nothing."""
    if meta.get("status") not in ("open", "accepted", "in-progress"):
        return []
    final, receiver = _relay_final(meta, workspace), role_of(meta.get("to"), workspace)
    if final not in CHAIN_DEFAULT or receiver not in CHAIN_DEFAULT[1:-1]:
        return []                                # the ends of the chain relay nothing
    at = CHAIN_DEFAULT.index(receiver)
    step = CHAIN_DEFAULT[at + (1 if CHAIN_DEFAULT.index(final) > at else -1)]
    back = []
    for m in metas:
        ft = m.get("final_to")
        if (m.get("parent") != meta.get("id") or m.get("from") != meta.get("to")
                or role_of(m.get("to"), workspace) != step
                or (ft if ft in ROLES else role_of(ft, workspace)) != final):
            continue
        if m.get("status") in BACK:
            back.append(str(m.get("id")))
        elif m.get("status") not in TERMINAL:
            return []
    return back


def released_waits(meta, status_of):
    """Whether a pending-blocked ticket has nothing left to wait for: ``meta`` is ``blocked``
    (not a dead route), ``waiting_on`` holds ticket ids only (no ``human``, no instance),
    and every one of them is back (``BACK``: delivered or partial) or terminal. ``status_of`` maps a ticket id to
    its status (None when not found). The shared wait rule of the relay return leg and of
    a wrapper that releases its own blocked tickets (the Author's)."""
    if meta.get("status") != "blocked" or is_dead_route(meta):
        return False
    waits = [str(w) for w in (meta.get("waiting_on") or [])]
    if not waits or not all(RE_TICKET_ID.match(w) for w in waits):
        return False
    return all(status_of(w) in BACK + TERMINAL for w in waits)


def ticket_edge_allowed(frm, to, agent, perms, workspace=None, final_to=None, depth=0,
                        clerical=False, kind=None):
    """Whether ``agent`` of instance ``frm`` may file a ticket to ``to``.

    Rules (docs/protocol.md section 5): 'human' at either end is allowed; a clerical
    ticket or an exempt agent is allowed; the same role is allowed; otherwise the roles
    must be adjacent in the chain and ``agent`` a liaison of that direction.
    ``final_to`` (a role or instance) must lie beyond ``to`` as seen from ``frm``, and
    ``depth`` (relay_depth of the parent, counted in the direction of this ticket) + 1
    may not exceed maxHops. ``kind`` only shapes a refusal: an Author-side kind
    (``AUTHOR_KINDS``) to an Author is told to be filed from the Author instance, since no
    inbox relays it (#131).
    Returns ``(allowed, reason)``.
    """
    edges = ticket_edges(perms)
    chain = edges["chain"]
    rf, rt = role_of(frm, workspace), role_of(to, workspace)
    if final_to:
        rF = final_to if final_to in chain else role_of(final_to, workspace)
        if rF not in chain:
            return False, "final_to must be a chain role or an instance, not %r" % final_to
        if rt is None:
            return False, "final_to needs a receiver with a role, not 'human'"
        if rF != rt and rf in chain and rt in chain:
            i, j, k = chain.index(rf), chain.index(rt), chain.index(rF)
            if not (min(i, k) < j < max(i, k)):
                return False, ("final_to %s does not lie beyond %s as seen from %s"
                               % (rF, rt, rf))
        if depth + 1 > edges["maxHops"]:
            return False, "the relay chain would exceed %d hops" % edges["maxHops"]
    if frm == HUMAN or to == HUMAN:
        return True, "human"
    if clerical or agent in edges["exempt"]:
        return True, "clerical"
    if rf == rt:
        return True, "same role"
    if rf not in chain or rt not in chain:
        return False, "unknown role for %r or %r" % (frm, to)
    i, j = chain.index(rf), chain.index(rt)
    if abs(i - j) != 1:
        step = chain[i + (1 if j > i else -1)]
        relay = RELAYS.get((rf, step, "down" if j > i else "up"), "its relay")
        return False, ("%s may not file to %s: file to the %s with final_to %s; "
                       "%s relays it" % (rf, rt, step, rt, relay))
    names = edges["liaisons"].get("%s->%s" % (rf, rt), [])
    who = agent or MAIN_AGENT
    if who in names:
        return True, "liaison"
    if rt == "author" and kind in AUTHOR_KINDS:
        return False, ("%s is not a liaison for %s->author (liaisons: %s); a %s ticket is "
                       "the Author's own work and no inbox relays it: file it as the Author "
                       "(instance: %s, to: %s), not through your %s instance"
                       % (who, rf, ", ".join(names) or "none", kind, to, to, rf))
    return False, ("%s is not a liaison for %s->%s (liaisons: %s); file it to your own "
                   "%s instance instead, with the ask: its inbox routes it and a liaison "
                   "files it with the %s"
                   % (who, rf, rt, ", ".join(names) or "none", rf, rt))


def parties(meta, instance):
    """The parties ``instance`` plays on a ticket: a subset of {'sender','receiver'}.

    ``instance`` is the caller's instance name, or 'human' for the human (who is also
    allowed everything regardless).
    """
    out = set()
    if meta.get("from") == instance:
        out.add("sender")
    if meta.get("to") == instance:
        out.add("receiver")
    return out


def transition_route(old, new):
    """The shortest chain of statuses from ``old`` to ``new`` over TRANSITIONS, or None."""
    seen, queue = {old: [old]}, [old]
    for cur in queue:
        for (a, b) in TRANSITIONS:
            if a == cur and b not in seen:
                seen[b] = seen[cur] + [b]
                queue.append(b)
    return seen.get(new)


def can_transition(old, new, party_set, human=False):
    """Whether a caller playing ``party_set`` may move a ticket from ``old`` to ``new``.

    The human may make any change between two valid statuses, including
    re-opening a terminal ticket (-> 'open'). Returns (allowed, reason).
    """
    if old not in TICKET_STATUSES or new not in TICKET_STATUSES:
        return False, "unknown status %r -> %r" % (old, new)
    if old == new:
        return True, "no change"
    if human:
        return True, "human"
    who = TRANSITIONS.get((old, new))
    if who is None:
        route = transition_route(old, new)
        hint = "; go one step at a time: %s" % " -> ".join(route) if route else ""
        if route and new == "delivered" and old in ("open", "accepted"):
            hint += ("; or, as the receiver, in one call: tickets_update deliver: true "
                     "with fields.result")
        return False, "%s -> %s is not a transition%s" % (old, new, hint)
    if set(who) & set(party_set):
        return True, "allowed"
    return False, "%s -> %s is made by the %s" % (old, new, " or ".join(who))


def allowed_moves(old, party_set, human=False):
    """The statuses a caller playing ``party_set`` may move a ticket to from ``old``
    (sorted; every other valid status for the human)."""
    if human:
        return sorted(s for s in TICKET_STATUSES if s != old)
    return sorted(b for (a, b), who in TRANSITIONS.items()
                  if a == old and set(who) & set(party_set))


def editable_fields(party_set, human=False):
    """The frontmatter fields a caller may change directly (status goes via can_transition)."""
    if human:
        return set(TICKET_KEY_ORDER)
    out = set()
    for p in party_set:
        if p in ("sender", "receiver"):
            out.update(TICKET_FIELDS[p])
    return out


def is_dead_route(meta):
    """A ticket whose route was abandoned: both ``blocked_by`` and ``reopen_if`` (the one
    predicate of validate_ticket, apply_blocking, the inbox core and the board codec)."""
    return bool(meta.get("blocked_by") and meta.get("reopen_if"))


#: ``blocked_by`` names a ticket or a registry object: ``T-0007``, ``GEO-31``, ``Q1``,
#: ``EX-L3``, ``PA-5w``, or namespaced (``paper:lem:x``, ``lab:foo``, ``nb:GEO-31``)
RE_BLOCKED_BY = re.compile(r"^(?:[a-z][a-z0-9]*:[^\s:]+(?::[^\s:]+)*"
                           r"|[A-Z][A-Z0-9]*(?:-[A-Za-z0-9.]+)+|[A-Z]+\d+)$")

BLOCK_FIELDS = ("waiting_on", "blocked_by", "reopen_if")
REOPEN_ONLY = "reopen applies only to blocked -> accepted of a dead-route ticket"


def reason_needed(old, new):
    """Whether moving a ticket ``old -> new`` must carry a reason in the thread."""
    return new in ("rejected", "cancelled") or (old, new) in (("delivered", "in-progress"),
                                                                (PARTIAL, "in-progress"))


def _has_tried_after_reopen(body):
    """True when the thread has a ``tried:`` entry after its last ``reopened:`` entry (a
    second dead-route block needs its own)."""
    tried = False
    for _date, _who, text in thread_lines(body):
        if text.startswith("reopened:"):
            tried = False
        elif text.startswith("tried:"):
            tried = True
    return tried


def apply_blocking(old_meta, meta, new, reason="", waiting_on=None, blocked_by=None,
                   reopen_if=None, reopen="", human=False):
    """The blocking rules of a status move ``old_meta['status'] -> new`` (docs/protocol.md
    section 4), once for board.py and the MCP ``tickets_update``.

    ``meta`` is the ticket being changed (mutated in place); ``old_meta`` its state before
    the move. Returns the thread entries to append, in the one order every transport
    writes them -- ``tried:`` and ``set blocked_by/reopen_if`` (a dead route) or ``set
    waiting_on`` (pending) on the way into ``blocked``, ``reopened:`` on the way out of a
    dead route; the caller appends them (after any ``set result:`` line, before its own
    ``status old -> new`` line). Raises AcademyError.

    A dead-route ticket leaves ``blocked`` only by ``accepted`` with ``reopen`` (the new
    mechanism) or by ``cancelled``; **the human** may leave it by any transition, giving
    ``reopen`` or ``reason`` as the record (written as ``reopened:`` when the ticket goes
    to ``accepted``). ``reopen`` applies only to a dead-route ticket moving to ``accepted``.
    """
    old = old_meta.get("status")
    was_dead = old == "blocked" and is_dead_route(old_meta)
    reason = " ".join(str(reason or "").split())
    reopen = " ".join(str(reopen or "").split())
    bb = " ".join(str(blocked_by or "").split()) or None
    ri = " ".join(str(reopen_if or "").split()) or None
    wo = [str(w) for w in (waiting_on or [])]
    lines = []
    add = lines.append

    if new != "blocked" and (bb or ri or wo):
        raise AcademyError("blocked_by, reopen_if and waiting_on belong to a move to blocked")
    if reopen and not (was_dead and new == "accepted"):
        raise AcademyError(REOPEN_ONLY)
    if reason_needed(old, new) and not reason:
        raise AcademyError("%s -> %s needs a reason" % (old, new))
    if new == "blocked":
        if wo and (bb or ri):
            raise AcademyError("blocked is pending (waiting_on) or a dead route "
                               "(blocked_by and reopen_if), not both")
        if bb or ri:
            if not (bb and ri):
                raise AcademyError("a dead-route block needs both blocked_by and reopen_if")
            if not RE_BLOCKED_BY.match(bb):
                raise AcademyError("blocked_by must be a ticket or registry id (T-0007, "
                                   "GEO-31, paper:lem:x), not %r" % bb)
            if not reason:
                raise AcademyError("a dead-route block needs a reason naming what was tried")
            meta["blocked_by"], meta["reopen_if"], meta["waiting_on"] = bb, ri, []
            add("tried: %s" % reason)
            add("set blocked_by: %s; reopen_if: %s" % (bb, ri))
        else:
            wo = wo or [str(w) for w in (meta.get("waiting_on") or [])]
            if not wo:
                raise AcademyError("a blocked ticket needs waiting_on, or both blocked_by "
                                   "and reopen_if")
            meta["waiting_on"] = wo
            meta.pop("blocked_by", None)
            meta.pop("reopen_if", None)
            add("set waiting_on: [%s]" % ", ".join(wo))
        return lines
    if was_dead and new != "cancelled":
        if new == "accepted":
            if not (reopen or (human and reason)):
                raise AcademyError("a dead-route ticket reopens by blocked -> accepted with "
                                   "reopen (the new mechanism)")
        elif not human:
            raise AcademyError("a dead-route ticket reopens only by blocked -> accepted "
                               "with reopen (the new mechanism); the sender may cancel, "
                               "with a reason")
        elif not reason:
            raise AcademyError("the human leaving a dead route gives a reason (the new "
                               "mechanism, or why the route is dropped)")
        if new == "accepted":
            add("reopened: %s" % (reopen or reason))
    if meta.get("waiting_on"):
        meta["waiting_on"] = []
    meta.pop("blocked_by", None)
    meta.pop("reopen_if", None)
    return lines


# ---- the subject of a prove ticket (#189) -------------------------------------------------
#: the ref that says a prove ticket wants a NEW claim registered in namespace <ns>
NEW_REF = "new:"
RE_NEW_REF = re.compile(r"^new:([a-z][a-z0-9]*)$")
_RE_QUALIFIED = re.compile(r"^[a-z][a-z0-9]*:\S+$")
_RE_BARE_CLAIM = re.compile(r"^(?![TP]-\d+$)[A-Z][A-Z0-9]*-\S+$")
#: qualified refs that name no claim (as inbox.js's NOT_CLAIM, which leaves out lab: too)
_NOT_CLAIM_REF = ("bib:", "file:", "http:", "https:", "doi:", "arxiv:", "check:", NEW_REF)
#: words that ask for a NEW claim, in the title, the ask's first line or the deliverable. They
#: never decide the subject, they make a ticket with no ``new:`` ref ambiguous, whatever its
#: title names (T-1200's named the claim its new one came from). "Registered", "the register",
#: "new statement", "proof object" and "a new proof of claim 2" do not count: they are said of
#: claims that exist
_KIND = r"(?:claim|object|record)s?(?![\w-])(?!\s+\(?\d)"
_BETWEEN = r"(?:(?!(?:proof|of|for|to|in|on|from|by)\b)[\w-]+\s+){0,2}"
_RE_ASKS_NEW = re.compile(
    r"(?i)(?<!\bthe\s)(?<!\ba\s)(?<!\bits\s)(?<!\bclaim\s)\bregister(?:ing)?\b(?!\s+(?:entry|entries|row|says)\b)"
    r"|\bnew\s+" + _BETWEEN + _KIND +
    r"|\b(?:add|create|open)\s+(?:an?|one|the)\s+" + _BETWEEN + _KIND +
    r"|(?P<as>\bas\s+(?:a|one)\s+claim(?![\w-]))"        # by any verb but one of use (_RE_USED)
    r"|\bas\s+(?:its\s+own|an?\s+(?:new|separate))\s+" + _KIND +
    r"|(?P<part>\bas\s+(?:its\s+own|an?\s+(?:new|separate))\s+(?:lemma|theorem|proposition|corollary)(?![\w-]))"
    r"|\b(?:its|their)\s+own\s+claim\s+ids?\b"
    r"|\bstate\s+and\s+prove\s+(?:an?|one)\b|\bprove\s+(?:an?|one)\s+(?:[\w-]+\s+)?corollary\s+(?:of|to)\b"
    r"|\bcandidate\s+object\b"
    r"|\b(?:an?|one)\s+notebook\s+object\b|(?:^|[.;:]\s*)notebook\s+object\s+for\b"
    r"|\bobjects/claim/<ID>|\b(?:by|with|via|through)\s+claims_new\b", re.M)
#: "step 3 uses it as a claim without proof" is said of a step that exists: the verb of use
#: nearest before "as a claim", with no other verb of asking after it, asks for nothing
_RE_USED = re.compile(r"(?i)\b(?P<be>(?:is|are|was|were|be|been|being|gets?)\s+(?:\w+ly\s+|only\s+|there\s+)?)?"
                      r"(?:(?P<part>used|using|cited|citing|taken|taking|treated|treating|assumed|assuming|invoked|"
                      r"invoking|quoted|quoting|read|reading)|(?P<alone>rel(?:y|ies|ied|ying)|appears?|stands?|counts?)"
                      r"|uses?|cites?|takes?|treats?|assumes?|invokes?|quotes?|reads)\b"
                      r"(?P<rest>(?:(?!\b(?:and|then|but)\b)[^.;:\n])*)$")
#: what may follow a verb and is not its object: adverbs, then nothing or a preposition ("as"
#: too: in "the estimate GEO-143 treats as obvious as a claim" the verb has had its own, #203)
_RE_NO_OBJECT = re.compile(r"(?i)^\s*(?:(?:\w+ly|only|also|twice|once|here|there|later|below|above|again|on|upon)\b\s*)*"
                           r"(?:$|(?:in|at|for|by|from|to|within|throughout|without|with|during|before|after|under|as)\b)")
_RE_RELATIVE = re.compile(r"(?i)\b(?:that|which|whom?|whose|what)\b")


def _is_use(before):
    """Whether "as a claim", with ``before`` ahead of it in its clause, says how a text uses
    something ("step 3 uses it as a claim", "it is cited there as a claim"). In "State the lemma
    that GEO-143 uses as a claim" the verb of use only says which lemma, and the claim is asked
    for: the verb has no object of its own there, or stands in a relative clause without one."""
    found = None
    for m in re.finditer(r"\b\w", before):       # the nearest verb, not the first one
        u = _RE_USED.match(before, m.start())
        if u and not (found and u.start("rest") == found.start("rest")):    # "is cited" is one
            found = u
    if not found:
        return False
    if not _RE_NO_OBJECT.match(found.group("rest")):
        return True
    if _RE_RELATIVE.search(before[:found.start()]):
        return False
    return bool(found.group("alone") and not re.match(r"(?i)rel", found.group("alone"))
                or found.group("be") and found.group("part"))


#: ... unless the words before deny that very thing ("do not register it", "without a new
#: claim"; a denial of something else, "the theorem not covered by X as a new claim", is none)
_RE_DENIED = re.compile(
    r"(?i)(?:\b(?:not|never|no|without|nor|cannot)|n't)\s+"
    r"(?:(?:(?:to|be|as|an?|any|the|need|needs|it|this|them|or)\s+)*"
    r"|(?:to\s+|need\s+to\s+)?(?:regist|add|creat|open|stat|writ|record|formulat|fil|mak|split|turn|prov)\w*\s+"
    r"(?:(?!(?:but|instead|and)\b)[^\s.,;:]+\s+){0,8})$")
#: ... or leave it open, in their own part of the clause ("a new claim if needed"; not "as a
#: new claim, and where needed add lemmas")
_COND = r"\b(?:if|when|where)\s+(?:needed|necessary|required)\b"
_RE_MAYBE_BEFORE = re.compile(r"(?i)" + _COND + r",?\s*(?:(?!and\b)[^\s.,;:]+\s+)*$")
_RE_MAYBE_AFTER = re.compile(r"(?i)^(?:(?!and\b)[^\s.,;:]+\s+|\s+)*?\(?" + _COND)
#: the other side of an alternative: a claim that exists, or leaving things as they are
_RE_LEAVES = re.compile(r"(?i)\b(?:leave|decline)\b")
#: the ref is where the wanted statement is used, not the statement (T-0069)
_RE_PLACE = (r"(?i)\b(?:step|sentence|line|inference)s?\s+(?:in|of)\s+the\s+proof\s+of\s+"
             r"`?(?:[a-z][a-z0-9]*:)?%s(?![\w′-])")
#: a claim id in a title: qualified, or bare (``GEO-150``; two letters at least). Bare paper
#: labels are left out, as the verify route's ``titleIds`` leaves them out
_RE_TITLE_ID = re.compile(r"(?<![\w:#/.-])((?:[a-z][a-z0-9]*:)?[A-Z][A-Z]+-\d+"
                          r"|[a-z][a-z0-9]*:[A-Za-z][\w:.-]*\w′*)(?![\w′-])")
_NOT_TITLE_ID = re.compile(r"^(?:[a-z][a-z0-9]*:)?DIR-\d+$|^(?:bib|file|check|https?|doi|arxiv|"
                           r"new|lem|thm|defn?|cor|prop|fact|rmk|obs|ex|claim|conj|eq|sec|fig|tab):")
#: matrix groups, never a claim (``SL-2``)
_RE_GROUP = re.compile(r"^P?[SG]L-\d+$")
#: definitions and assumptions: named before the claim in a title, they are what it is about
_RE_SETTING = re.compile(r"^(?:[a-z][a-z0-9]*:)?(?:DEF|[OPG]A)-")
#: what a title says of the claim that uses the one to prove ("needed by GEO-143")
_RE_USER = re.compile(r"(?i)\([^()]*\)|\b(?:needed|used|required|cited|wanted)\s+(?:by|for|in)\s+[^\s,;]+"
                      r"|\b(?:an?\s+)?input\s+(?:of|to|for)\s+[^\s,;]+")
PROVE_SUBJECT_HOW = (
    "for a NEW claim put new:<ns> in refs (new:%s: it is registered first, and the other refs "
    "are its inputs); for a claim that exists put it first in refs, name it in the title when "
    "refs hold more than one, and ask for a claim to register in a ticket of its own; when the "
    "ticket wants no new claim, reword what reads as one (\"register\", \"as a claim\", \"a "
    "notebook object\") or deny it (\"do not register a claim\")")


def claim_refs(meta):
    """The refs that name a claim, in order: the qualified ones (``bib:``, ``file:``,
    ``arxiv:``, URLs and ``new:`` are none), else the bare ids."""
    refs = [str(r).strip() for r in (meta.get("refs") or [])]
    out = [r for r in refs if _RE_QUALIFIED.match(r) and not r.startswith(_NOT_CLAIM_REF)]
    return out or [r for r in refs if _RE_BARE_CLAIM.match(r)]


def _bare_ref(ref):
    """``ref`` without its namespace and item (``s1:GEO-143#C2`` -> ``GEO-143``)."""
    ref = str(ref).split("#", 1)[0]
    return ref.split(":", 1)[1] if ":" in ref else ref


def _ref_at(text, ref):
    """Where ``text`` first names ``ref``'s claim, with or without its namespace; -1."""
    m = re.search(r"(?<![\w-])%s(?![\w′-])" % re.escape(_bare_ref(ref)), str(text or ""))
    return m.start() if m else -1


def _names_ref(text, ref):
    """Whether ``text`` names ``ref``'s claim."""
    return _ref_at(text, ref) >= 0


def _strangers(title, claims, ns=None):
    """``[(position, id)]`` of the claims a title names that ``claims`` do not hold. A bare
    ref is the receiver's (``ns``): the title may name it with that namespace."""
    out, title = [], str(title or "")
    known = {str(c).split("#", 1)[0] for c in claims} | {_bare_ref(c) for c in claims}
    bare = {_bare_ref(c) for c in claims if ":" not in str(c)}
    for m in _RE_TITLE_ID.finditer(title):
        i = m.group(1)
        if ":" in i and _bare_ref(i) in bare and ns in (None, i.split(":", 1)[0]):
            continue
        if not _NOT_TITLE_ID.match(i) and not re.match(r"^[TP]-\d+$", i) \
                and not _RE_GROUP.match(i) and i not in known:
            out.append((m.start(), i))
    return out


def _alternative(before, after):
    """Whether the words matched between ``before`` and ``after`` (one clause) are only one
    side of an alternative whose other side is a claim that exists or leaving it: "an attempt
    on flat:PRIM-4 or a new object" (T-1373), "either ... as a separate claim or a decision to
    leave it" (T-1088)."""
    m = re.search(r"(?i)^(.*)\bor\s+(?:as\s+)?(?:an?\s+|one\s+)?$", before)
    if m:
        side = m.group(1)
        return bool(_RE_TITLE_ID.search(side)) and not _RE_ASKS_NEW.search(side)
    m = re.search(r"(?i)^[^,]*?\bor\b(.*)$", after) if re.search(r"(?i)\beither\b", before) else None
    return bool(m) and bool(_RE_LEAVES.search(m.group(1)) or _RE_TITLE_ID.search(m.group(1))) \
        and not _RE_ASKS_NEW.search(m.group(1))


def _opens_with(title, ref):
    """Whether the title starts with ``ref``'s claim, one verb before it at most ("Prove
    s1:GEO-3 ...", "Repair the ...")."""
    return bool(re.match(r"(?:\w+\s+)?(?:the\s+)?`?(?:[a-z][a-z0-9]*:)?%s(?![\w′-])"
                         % re.escape(_bare_ref(ref)), str(title or "").strip()))


def asks_new_claim(*texts, parts=True):
    """The words of ``texts`` that ask for a new claim ('' when none does): neither denied
    ("do not register it") nor left open ("a new claim if needed", or as one side of an
    alternative) in their own clause. ``parts`` false: "as its own lemma" asks for none (said
    in the repair of a claim, whose clause is split off: T-0513)."""
    for t in texts:
        t = str(t or "")
        for m in _RE_ASKS_NEW.finditer(t):
            if m.group("part") and not parts:
                continue
            name = "as" if m.group("as") else 0
            before = re.split(r"[.;:\n]", t[:m.start(name)])[-1]
            after = re.split(r"[.;:\n]", t[m.end():])[0]
            if m.group("as") and _is_use(before):
                continue
            if not (_RE_DENIED.search(before) or _RE_MAYBE_BEFORE.search(before)
                    or _RE_MAYBE_AFTER.search(after) or _alternative(before, after)):
                return " ".join(m.group(name).split()).strip(".;: ")
    return ""


def prove_subject(meta, ns=None):
    """What a ``prove`` ticket asks to have proved, read from its explicit form, never guessed
    (#189; docs/protocol.md section 3, "Ref forms"): ``{"mode": "new", "ns"}`` (the ref
    ``new:<ns>``), ``{"mode": "claim", "claim"}`` (the first claim of ``refs``),
    ``{"mode": "none"}`` (no ref names a claim) or ``{"mode": "ambiguous", "why"}``. ``ns``:
    the receiver's namespace, when known. None for a ticket of another kind."""
    if meta.get("kind") != "prove":
        return None

    def bad(why):
        return {"mode": "ambiguous", "why": "%s: %s" % (why, PROVE_SUBJECT_HOW % (ns or "s1"))}
    news = [r for r in (str(x).strip() for x in (meta.get("refs") or []))
            if r.startswith(NEW_REF)]
    claims, title = claim_refs(meta), meta.get("title")
    if news:
        if len(news) > 1:
            return bad("refs hold %s, and a prove ticket has one subject (one ticket per new "
                       "claim)" % ", ".join(news))
        m = RE_NEW_REF.match(news[0])
        if not m:
            return bad("%s is not new:<ns>" % news[0])
        if ns and m.group(1) != ns:
            return bad("%s, but this ticket's receiver keeps namespace %s" % (news[0], ns))
        return {"mode": "new", "ns": m.group(1)}
    # the ask's first line: the rest is detail, often a run's words on a proof (#201)
    ask = str(meta.get("ask") or "").strip().split("\n", 1)[0]
    asked = asks_new_claim(title, ask, meta.get("deliverable"),
                           parts=not (claims and _opens_with(title, claims[0])))
    if asked:
        return bad("the ticket asks for a new claim (\"%s\"), and refs hold no new:<ns>" % asked)
    if not claims:
        return {"mode": "none", "why": bad("refs name no claim")["why"]}
    named = [r for r in claims if _names_ref(title, r)]
    others = _strangers(title, claims, ns)
    plain = _RE_USER.sub(" ", str(title or ""))
    if not named:
        if others:              # never read as the one ref: often the parent (T-0540)
            return bad("the title names %s, which refs do not hold" % ", ".join(i for _p, i in others))
        if len(claims) > 1:
            return bad("refs name %d claims (%s) and the title none of them"
                       % (len(claims), ", ".join(claims)))
        if re.search(_RE_PLACE % re.escape(_bare_ref(claims[0])),
                     "%s\n%s" % (meta.get("ask") or "", meta.get("deliverable") or "")):
            return bad("the ask names %s as the place of a step, and the title does not name it"
                       % claims[0])
    elif claims[0] not in named:
        return bad("the title names %s, and the first claim in refs is %s"
                   % (", ".join(named), claims[0]))
    elif not _names_ref(plain, claims[0]) and any(_names_ref(plain, r) for r in named):
        # "Prove GEO-135 (needed by GEO-143)" with GEO-143 first
        return bad("the title asks for %s, and names %s, the first claim in refs, only beside it"
                   % (next(r for r in named if _names_ref(plain, r)), claims[0]))
    elif any(_opens_with(title, r) and _bare_ref(r) != _bare_ref(claims[0]) for r in named):
        # "Prove flat:FND-33 and write attempt-4 of flat:periodic-..." (T-1583): two asks
        return bad("the title opens with %s, and the first claim in refs is %s"
                   % (next(r for r in named if _opens_with(title, r)), claims[0]))
    elif any(p < _ref_at(title, claims[0]) and not _RE_SETTING.match(i) for p, i in others):
        return bad("the title names %s first, which refs do not hold"
                   % next(i for _p, i in others if not _RE_SETTING.match(i)))
    return {"mode": "claim", "claim": claims[0]}


#: the claim that uses the input a verify ticket is about, in its title: "(modulo input of
#: s1:GEO-135)" (#172); one level of brackets inside
_RE_INPUT_OF = re.compile(r"(?i)\s*\((?:[^()]|\([^()]*\))*?\binput\s+of\b(?:[^()]|\([^()]*\))*\)")


def card_subject(meta):
    """The library card (its ``bib:`` ref) a ``verify`` ticket asks to establish, or '' when
    it asks about a claim (#172, T-2425): the title, read without "(modulo input of X)",
    names no claim, and it names a ``bib:`` ref or the first ref is one. A card has no proof
    to review: the ticket is the librarian's."""
    if meta.get("kind") != "verify":
        return ""
    refs = [str(r).strip() for r in (meta.get("refs") or [])]
    cards = [r for r in refs if r.startswith("bib:")]
    title = _RE_INPUT_OF.sub("", str(meta.get("title") or ""))
    claims = claim_refs(meta)
    if not cards or any(_names_ref(title, c) for c in claims) or _strangers(title, claims):
        return ""
    named = [c for c in cards if c in title]
    return named[0] if named else refs[0] if refs[0] in cards else ""


def receiver_ns(meta, workspace):
    """The registry namespace of the ticket's receiver, or None."""
    inst = ((workspace or {}).get("instances") or {}).get(meta.get("to")) or {}
    return inst.get("ns") or None


def prove_subject_problem(meta, workspace=None):
    """Why a ``prove`` ticket may not be filed as it stands: its subject is ambiguous or
    missing (empty string when it is clear, or for another kind)."""
    s = prove_subject(meta, receiver_ns(meta, workspace))
    return s["why"] if s and s["mode"] in ("ambiguous", "none") else ""


def validate_ticket(meta, body=None, workspace=None):
    """Return a list of problems with a ticket (empty when valid). See docs/protocol.md.

    With ``workspace`` (a loaded workspace.json), ``from``, ``to`` and an instance
    ``final_to`` must also name an instance of it (or ``human``): a ticket addressed to
    an instance that was renamed or removed is a problem, not a silent dead letter.
    """
    probs = []
    for f in REQUIRED_TICKET_FIELDS:
        if meta.get(f) in (None, ""):
            probs.append("missing %s" % f)
    known = set(TICKET_KEY_ORDER)
    for k in meta:
        if k not in known:
            probs.append("unknown field %s" % k)
    if meta.get("id") and not RE_TICKET_ID.match(str(meta["id"])):
        probs.append("id must look like T-0001")
    if meta.get("kind") and meta["kind"] not in TICKET_KINDS:
        probs.append("kind %r is not one of %s" % (meta["kind"], ", ".join(TICKET_KINDS)))
    for f in ("from", "to"):
        if meta.get(f) and not is_party(meta[f]):
            probs.append("%s must be an instance name or 'human'" % f)
    if workspace is not None:
        known_inst = (workspace.get("instances") or {})
        for f in ("from", "to"):
            v = meta.get(f)
            if v and is_party(v) and v != HUMAN and v not in known_inst:
                probs.append("%s %r is not an instance of workspace.json" % (f, v))
        ft = meta.get("final_to")
        if ft and ft not in ROLES and RE_INSTANCE.match(str(ft)) and ft not in known_inst:
            probs.append("final_to %r is not an instance of workspace.json" % ft)
    st = meta.get("status")
    if st and st not in TICKET_STATUSES:
        probs.append("status %r is not one of %s" % (st, ", ".join(TICKET_STATUSES)))
    if meta.get("priority") and meta["priority"] not in PRIORITIES:
        probs.append("priority must be one of %s" % ", ".join(PRIORITIES))
    for f in ("created", "updated"):
        if meta.get(f) and not RE_DATE.match(str(meta[f])):
            probs.append("%s must be YYYY-MM-DD" % f)
    for f in ("refs", "blocks", "waiting_on", "packets"):
        if meta.get(f) is not None and not isinstance(meta[f], list):
            probs.append("%s must be a list" % f)
    for f in ("blocks",):
        for t in meta.get(f) or []:
            if not RE_TICKET_ID.match(str(t)):
                probs.append("%s entry %r is not a ticket id" % (f, t))
    for p in meta.get("packets") or []:
        if not RE_PACKET_ID.match(str(p)):
            probs.append("packets entry %r is not a packet id" % p)
    if meta.get("parent") and not RE_TICKET_ID.match(str(meta["parent"])):
        probs.append("parent must be a ticket id")
    if meta.get("campaign") is not None and (not isinstance(meta["campaign"], str)
                                             or "\n" in meta["campaign"]):
        probs.append("campaign must be a registry id (the campaign's target)")
    if meta.get("cowork") is not None and not RE_COWORK.match(str(meta["cowork"])):
        probs.append("cowork must be a slug [a-z0-9-] (the plan file board/cowork/<slug>.md)")
    if meta.get("decision_choice") is not None and (
            not isinstance(meta["decision_choice"], str) or "\n" in meta["decision_choice"]):
        probs.append("decision_choice must be one line (the human's chosen alternative)")
    if meta.get("campaign") and meta.get("cowork"):
        probs.append("a ticket belongs to one workplan: campaign or cowork, not both")
    ft = meta.get("final_to")
    if ft and ft not in ROLES and not RE_INSTANCE.match(str(ft)):
        probs.append("final_to must be a role or an instance name, not %r" % ft)
    b = meta.get("budget")
    if b is not None:
        if not isinstance(b, dict):
            probs.append("budget must be a map {runs[, max_model]}")
        else:
            if not (isinstance(b.get("runs"), int) and b["runs"] >= 1):
                probs.append("budget.runs must be a positive integer")
            # optional advisory note, never a gate; checked only for typos
            if b.get("max_model") is not None and b["max_model"] not in MODELS:
                probs.append("budget.max_model, when given, must be one of %s"
                             % ", ".join(MODELS))
    for f in ("blocked_by", "reopen_if"):
        v = meta.get(f)
        if v is not None and (not isinstance(v, str) or "\n" in v):
            probs.append("%s must be a single line" % f)
    pending = bool(meta.get("waiting_on"))
    dead = is_dead_route(meta)
    if isinstance(meta.get("blocked_by"), str) and meta["blocked_by"].strip() \
            and "\n" not in meta["blocked_by"] and not RE_BLOCKED_BY.match(
                meta["blocked_by"].strip()):
        probs.append("blocked_by must be a ticket or registry id (T-0007, GEO-31, "
                     "paper:lem:x), not %r" % meta["blocked_by"])
    if st == "blocked":
        if pending and (meta.get("blocked_by") or meta.get("reopen_if")):
            probs.append("a blocked ticket is pending (waiting_on) or a dead route "
                         "(blocked_by and reopen_if), not both")
        elif not pending and not dead:
            probs.append("a blocked ticket needs waiting_on, or both blocked_by and reopen_if")
    else:
        if pending:
            probs.append("waiting_on must be empty unless status is blocked")
        if meta.get("blocked_by") or meta.get("reopen_if"):
            probs.append("blocked_by and reopen_if must be empty unless status is blocked")
    if st in ("delivered", "closed", PARTIAL) and not meta.get("result"):
        probs.append("a %s ticket needs result" % st)
    if body is not None:
        if THREAD_HEADING not in body.split("\n"):
            probs.append("missing '## Thread' section")
        else:
            if st == "blocked" and dead and not pending and \
                    not _has_tried_after_reopen(body):
                probs.append("a dead-route block needs a thread line 'tried: <what was "
                             "tried>' (after the last 'reopened:' line, if any)")
            for ln in thread_lines(body, raw=True):
                if not RE_THREAD_LINE.match(ln) and not ln.startswith("  "):
                    probs.append("malformed thread line: %r" % ln)
                    continue
                m = RE_THREAD_LINE.match(ln)
                if m and not RE_WHO.match(m.group(2)):
                    probs.append("bad speaker %r in thread" % m.group(2))
    return probs


def slugify(title, maxlen=40, default="ticket"):
    """Lower-case ASCII slug of ``title``: [a-z0-9-], at most ``maxlen`` chars."""
    s = re.sub(r"[^a-z0-9]+", "-", str(title).lower()).strip("-")
    if len(s) > maxlen:
        s = s[:maxlen].rstrip("-")
    return s or default


def ticket_filename(tid, title):
    """'T-0007', 'Check Lemma 4.2' -> 'T-0007-check-lemma-4-2.md' (never renamed later)."""
    return "%s-%s.md" % (tid, slugify(title))


def packet_filename(pid, title):
    """'P-0003', 'Verify lem:x' -> 'P-0003-verify-lem-x.md'."""
    return "%s-%s.md" % (pid, slugify(title, default="packet"))


def find_ticket(board, tid):
    """Path of the ticket file with id ``tid`` anywhere on the board, or None."""
    return _find_by_id(board, tid)


def find_packet(board, pid):
    """Path of the packet file with id ``pid`` (under board/packets/), or None.

    Two packet files with one id (P-0360, P-0361, P-0368, P-0380: allocated on parallel
    branches) raise AcademyError listing both, never the first ``os.walk`` match (#90:
    ``decisions.py record`` wrote into the wrong twin). ``P-0360@<text>`` picks the one
    whose path under packets/ contains ``<text>`` (an instance folder or the slug)."""
    pid, _, hint = str(pid).partition("@")
    root = os.path.join(str(board), "packets")
    found = _find_all_by_id(root, pid)
    if hint:
        found = [p for p in found if hint in os.path.relpath(p, root).replace(os.sep, "/")]
    if len(found) > 1:
        rels = [os.path.relpath(p, root).replace(os.sep, "/") for p in found]
        raise AcademyError("%s names %d packet files (%s): say which, as %s@<folder or slug>"
                           % (pid, len(found), ", ".join(rels), pid))
    return found[0] if found else None


def _find_all_by_id(root, xid):
    rx = re.compile(r"^%s(?:-.*)?\.md$" % re.escape(xid))
    out = []
    for dirpath, dirnames, filenames in os.walk(str(root)):
        dirnames[:] = sorted(d for d in dirnames if d not in (".git", IDS_DIR))
        out.extend(os.path.join(dirpath, f) for f in sorted(filenames) if rx.match(f))
    return out


def _find_by_id(root, xid):
    rx = re.compile(r"^%s(?:-.*)?\.md$" % re.escape(xid))
    for dirpath, dirnames, filenames in os.walk(str(root)):
        dirnames[:] = [d for d in dirnames if d not in (".git", IDS_DIR)]
        for f in filenames:
            if rx.match(f):
                return os.path.join(dirpath, f)
    return None


def _thread_at(lines):
    """The index of the ticket's own '## Thread' heading in ``lines``, or None: the **last**
    one. The board writes the thread after every other section, and indents what an entry
    continues with, so a heading that an ask or a result holds always stands before it."""
    return next((i for i in range(len(lines) - 1, -1, -1) if lines[i] == THREAD_HEADING), None)


def before_thread(body):
    """The body above the ticket's own '## Thread' section (all of it without one)."""
    lines = body.replace("\r\n", "\n").split("\n")
    i = _thread_at(lines)
    return body if i is None else "\n".join(lines[:i]) + "\n"


def thread_lines(body, raw=False):
    """The entries of the body's '## Thread' section (the last section of a ticket;
    :func:`_thread_at`: a thread written inside the ask is text of the ask).

    With ``raw`` the non-blank lines are returned as they are (continuation lines
    included); otherwise a list of ``(date, who, text)`` with continuation lines
    (indented two spaces) joined to their entry by a newline.
    """
    lines = body.replace("\r\n", "\n").split("\n")
    at = _thread_at(lines)
    if at is None:
        return []
    start = at + 1
    section = []
    for ln in lines[start:]:
        if ln.startswith("## "):
            break
        if ln.strip():
            section.append(ln.rstrip())
    if raw:
        return section
    out = []
    for ln in section:
        m = RE_THREAD_LINE.match(ln)
        if m:
            out.append([m.group(1), m.group(2), m.group(3)])
        elif ln.startswith("  ") and out:
            out[-1][2] += "\n" + ln[2:]
    return [tuple(x) for x in out]


def format_who(instance, agent="", via=None):
    """Thread speaker: 'human', '<instance>' or '<instance>/<bare agent>'.

    ``via`` says who wrote a human line (#100): ``"session"`` (the main Claude session
    acting as the human) gives ``human (via main session)``; ``"human"`` or None (the
    human's own hand, or their quoted answer) gives ``human``. It never qualifies an
    instance."""
    if via not in (None, "") + VIAS:
        raise AcademyError("via must be one of %s, not %r" % (", ".join(VIAS), via))
    if not instance or instance == HUMAN:
        return HUMAN_VIA_SESSION if via == VIA_SESSION else HUMAN
    return "%s/%s" % (instance, agent) if agent else instance


def is_human_speaker(who):
    """True for a line spoken with the human's authority: ``human`` or
    ``human (via main session)``."""
    return who in (HUMAN, HUMAN_VIA_SESSION)


def append_thread(body, who, text, date=None):
    """Return ``body`` with one entry appended to its '## Thread' section.

    Creates the section at the end if it is missing. Multi-line ``text`` is written
    as continuation lines indented by two spaces. Existing lines are never touched.
    """
    if not RE_WHO.match(who):
        raise AcademyError("bad thread speaker %r" % who)
    date = date or today()
    # a lone \r too: a file board reads it back as a line break, so it could forge a line (#203)
    parts = str(text).strip().replace("\r\n", "\n").replace("\r", "\n").split("\n")
    entry = ["- %s %s: %s" % (date, who, parts[0])] + ["  " + p for p in parts[1:]]
    body = body.replace("\r\n", "\n")
    lines = body.split("\n")
    if THREAD_HEADING not in lines:
        base = body.rstrip("\n")
        return (base + "\n\n" if base else "") + THREAD_HEADING + "\n\n" + \
            "\n".join(entry) + "\n"
    start = _thread_at(lines) + 1
    end = len(lines)
    for j in range(start, len(lines)):
        if lines[j].startswith("## "):
            end = j
            break
    last = end
    while last > start and not lines[last - 1].strip():
        last -= 1
    if last == start:                      # empty section: keep one blank line
        new = lines[:start] + [""] + entry + lines[end:] if end < len(lines) else \
            lines[:start] + [""] + entry + [""]
    else:
        new = lines[:last] + entry + lines[last:]
    out = "\n".join(new)
    return out if out.endswith("\n") else out + "\n"


def thread_is_append_only(old_body, new_body):
    """True when ``new_body``'s thread starts with every line of ``old_body``'s thread."""
    old, new = thread_lines(old_body, raw=True), thread_lines(new_body, raw=True)
    return new[:len(old)] == old


def new_ticket(meta, ask_detail=""):
    """Render a new ticket file (frontmatter in canonical order + the standard body)."""
    ordered = {k: meta[k] for k in TICKET_KEY_ORDER if k in meta}
    for k in meta:
        if k not in ordered:
            ordered[k] = meta[k]
    body = "\n## Ask\n\n%s\n\n## Result\n\n\n%s\n\n" % (
        ask_detail.strip() or ordered.get("ask", ""), THREAD_HEADING)
    return write_frontmatter(ordered, body)
