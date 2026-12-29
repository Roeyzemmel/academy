"""Discharge (#127, the human's ruling of 2026-11-27: "mechanical"): a ``proved-modulo``
record becomes ``proved`` once every input in its ``modulo`` list is established.

An input is established when it

* resolves (through the federation, aliases included; a bare id is read in the record's
  own namespace) to a record whose status is ``proved`` -- not ``proved-modulo``: a chain
  discharges bottom-up -- or to a definition tagged ``notation-only`` (the decision
  table drops such a definition from a verdict's modulo, #103). An input that names one
  item of a structured record (``GEO-140#C1``, #180) is established by that item's own
  status; the record alone needs the whole record proved, and an item never stands for
  its record or for another item. An item's status is not re-read when the statement is
  reworded, and the staleness check looks at settled records only, so in a record that is
  not itself ``proved`` the item counts only when a verified version of the **current**
  statement confirms it, or a pass on the item as it stands when only a sibling item was
  reworded since (#200, :func:`_item_unverified`); or
* is a card pinpoint ``bib:KEY#PIN`` whose card in the Expert's library (``cards/KEY/``,
  the card at that pinpoint) has verdict ``match`` and no unresolved ``[CHECK]``
  (:func:`_card`, #191): what the decision table counts as established for a ``bib:`` input.

Anything else holds the record and is reported: free text (it names no record, so it
cannot be followed), an id that does not resolve or whose home is not beside this repo,
an input that is itself proved-modulo or less, a ``bib:`` item without a pinpoint or
without a matching card.

The change itself is written by the record's profile (``fsl.set_status`` with grounds of
basis ``discharge``; ``s1kb.discharge``), which assesses the record again here rather
than trust the caller: the status goes to ``proved``, ``modulo`` is removed, one evidence
row ``discharge | <inputs> | proved | - | <each input and its status>`` and one history
row ``YYYY-MM-DD | proved | discharged: inputs X, Y proved`` are added. The two CONFIRMED
reviews that carried ``proved-modulo`` stay on the record as its evidence and are not
re-read: the discharge adds only the inputs. ``core.grounds.check_grounds`` is the gate
(basis ``discharge``, or proof grounds carrying a ``discharge`` list).

An input that is refuted is refused in the ``modulo`` of ``proved-modulo``
(:func:`refuted_problems`, asked by every profile's status change), and what rests on one
refuted since is reported, never downgraded (:func:`rests_on_refuted`; #203).
"""
from __future__ import annotations

import datetime
import re
from pathlib import Path

from . import federation, projection, schema, structure, workspace
from . import grounds as _grounds
from .common import ac

#: the card verdict that makes a ``bib:`` input established
CARD_MATCH = "match"

#: what every refusal and report about a refuted input says (#203, :func:`refuted_input`)
REFUTED_INPUT = "and nothing is proved modulo a refuted input"


def library_cards(repo):
    """The Expert library's ``cards/`` folder as seen from ``repo``, or None."""
    names = sorted(workspace.instances_of_role("expert"))
    for inst in names:
        home = workspace.instance_home(inst, repo)
        if home is None:
            continue
        rel = (((workspace.read_config(home) or {}).get("paths") or {}).get("cards")
               or "cards")
        if isinstance(rel, list):
            rel = rel[0]
        root = Path(home) / rel
        if root.is_dir():
            return root
    return None


def _card(path):
    """``(the flat key: value lines of a card's frontmatter, why it establishes nothing)``: ({},
    a reason) when it is unreadable; None for the reason of a ``match`` card with no unresolved
    ``[CHECK]`` (``ac.open_checks``: the human's decision of 2026-12-29, #191; however the
    source was read, an automatic extraction included)."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}, "no verdict"
    meta = _grounds.record_fields(text)
    word = str(meta.get("verdict") or "").strip().lower() or "no verdict"
    marks = ac.open_checks(text) if word == CARD_MATCH else []
    if marks:
        return meta, "%s with an unresolved [CHECK]%s: \"%s\"" % (
            CARD_MATCH, " (the first of %d)" % len(marks) if marks[1:] else "", marks[0])
    return meta, None if word == CARD_MATCH else word


def card_state(item, repo):
    """``(established, detail)`` of a ``bib:KEY#PIN`` input."""
    key, _, pin = item[len("bib:"):].partition("#")
    key, pin = key.strip(), pin.strip()
    if not pin:
        return False, "no pinpoint: a citation counts at the pinpoint of its card"
    cards = library_cards(repo)
    if cards is None:
        return False, "no Expert library beside this repo: the card cannot be read"
    d = cards / key
    if not d.is_dir():
        return False, "the library has no card of %s" % key
    found, doubt = [], []
    for p in sorted(d.glob("*.md")):
        if p.name.startswith("_"):
            continue
        meta, lacks = _card(p)
        why = ac.card_doubt(pin, p.stem, meta.get("pinpoint"))
        if why is None:
            found.append((p, lacks))
        elif why:
            doubt.append("; %s is not taken: %s" % (p.name, why))
    if not found:
        return False, "no card of %s at %s%s" % (key, pin, "".join(doubt))
    for p, lacks in found:
        if lacks is None:
            return True, "card %s/%s, %s" % (key, p.name, CARD_MATCH)
    return False, "the card of %s at %s says %s (only %s counts%s)" % (
        key, pin, ", ".join(sorted({v for _, v in found})), CARD_MATCH, _to_resolve(found))


def _to_resolve(found):
    """What a refusal adds when a card lacks only a check: how the mark is resolved."""
    return ", and no open [CHECK]: a cite ticket checks what it marks against the source and says " \
        "so at the mark" if any("[CHECK]" in v for _p, v in found) else ""


def _head(s):
    """``(id, pointer text)`` of an item ``id`` / ``id#pin`` / ``id (pointer)``, or
    ``(None, "")`` for free text."""
    m = re.match(r"^(\S+?)\s*\((.*)\)\s*$", s)
    head, pointer = (m.group(1), m.group(2)) if m else (s, "")
    head = head.split("#", 1)[0]
    if not head or re.search(r"\s", head) or not schema.looks_like_id(head) and \
            not re.match(r"^[A-Za-z][\w′'.-]*$", head):
        return None, ""
    return head, pointer


def _item_unverified(rec, key, repo):
    """Why proved item ``key`` of ``rec``, a record that is not itself ``proved``, does not
    count: no review pass or cited version of its current statement confirms it
    (``core.itemread.unconfirmed``). None when one does, and, as for a whole record
    (``core.stale``), when there is no library to ask or ``rec`` is not of the registered
    home. An error reading the passes holds the input."""
    from . import itemread, stale
    root = stale.reviews_root(repo)
    st = federation.store_from(rec.ns, repo)
    if root is None or st is None or not stale.is_registered_home(st.ns, st.home):
        return None
    try:
        return itemread.unconfirmed(st, rec, key, root)
    except Exception as exc:            # noqa: BLE001 -- said as the reason
        return "its review passes cannot be read (%s)" % exc


def resolve_input(item, own_ns, repo):
    """One modulo input: ``{"input", "id", "status", "established", "why"}``."""
    s = ac.unquoted(item)
    out = {"input": str(item), "id": None, "status": None, "established": False, "why": ""}
    if not s:
        out["why"] = "an empty item"
        return out
    if s.startswith("bib:"):
        ok, why = card_state(s, repo)
        out.update(id=s, status="cited" if ok else None, established=ok, why=why)
        return out
    head, _pointer = _head(s)
    if head is None:
        out["why"] = ("free text: it names no record, so it cannot be followed (write it "
                      "as an id or bib:KEY#PIN)")
        return out
    spaces = workspace.namespaces()
    ns = head.split(":", 1)[0] if ":" in head else None
    qid = head if ns in spaces else "%s:%s" % (own_ns, head)
    state, rec, detail = federation.resolve(qid, repo)
    if rec is None:
        out["why"] = ("%s does not resolve (%s%s)"
                      % (qid, state, ": " + detail if detail else ""))
        return out
    out["id"], name, st = rec.qid, rec.qid, rec.status or ""
    key = schema.split_item(s)[1]
    items = structure.parse_items(rec.fields)[0] if key else {}
    if items:                     # `ns:id#C1` of a structured record: that item's status
        bad = structure.item_problem(rec.fields, key, rec.qid)
        if bad:
            out["why"] = bad
            return out
        out["item_cited"], st = key, items[key][0]
        name = "%s#%s" % (rec.qid, key)
        if st == "proved" and rec.status != "proved":
            why = _item_unverified(rec, key, repo)
            if why:
                out.update(status=st, why="%s is proved in a record that is %s, and %s: "
                           "re-verify it" % (name, rec.status or "without a status", why))
                return out
    out["status"] = st or None
    tags = rec.fields.get("tags") if isinstance(rec.fields.get("tags"), list) else []
    kind = str(rec.fields.get("kind") or rec.type or "")
    if st == "proved":
        out["established"] = True
    elif kind in ("definition", "def", "defn") and "notation-only" in tags:
        out.update(status="notation-only", established=True)
    elif st == "proved-modulo":
        out["why"] = "%s is proved-modulo (a chain discharges bottom-up)" % name
    else:
        out["why"] = "%s is %s" % (name, st or "without a status")
    return out


def item_problem(ref, own_ns, repo):
    """Why the item input ``ref`` (``ns:id#key``, a bare id read in ``own_ns``) names no
    item of a record this repo can read; None when it does, when ``ref`` names no item, or
    when its home is not beside this repo."""
    head, key = schema.split_item(ref)
    if not key:
        return None
    qid = head if head.split(":", 1)[0] in workspace.namespaces() else \
        "%s:%s" % (own_ns, head)
    state, rec, detail = federation.resolve(qid, repo)
    if state == "unchecked":
        return None
    if rec is None:
        return "%s does not resolve%s" % (qid, (" (%s)" % detail) if detail else "")
    return structure.item_problem(rec.fields, key, rec.qid)


def _name(i):
    """An input as a report names it: its id, with the item it cites."""
    return (i.get("id") or i["input"]) + (("#" + i["item_cited"])
                                          if i.get("item_cited") else "")


def input_key(item, own_ns, repo):
    """What two spellings of one modulo input share: the id it resolves to, a ``bib:``
    key with its pinpoint in one spelling (``ac.pin_key``), else its text."""
    s = ac.unquoted(item)
    if s.startswith("bib:"):
        key, _, pin = s[len("bib:"):].partition("#")
        return "bib", key.strip(), ac.pin_key(pin)
    r = resolve_input(s, own_ns, repo)
    return ("id", r["id"], schema.split_item(s)[1]) if r["id"] else ("text", s, "")


def established_now(item, own_ns, repo):
    """``resolve_input`` of one input, held to the input's **current** statement (#133):
    a ``proved`` record whose statement changed after its last positive review pass
    (``core.stale``: its status shows as ``proved (stale)``) is not established for a
    new proposal, so ``established`` turns False and ``why`` says so. The decision
    table's conclude step reads the registry through this, never a rule of its own. An
    item of a record that is not ``proved`` is held to its current statement by
    :func:`resolve_input` already; one of a ``proved`` record that is stale still counts when
    a pass confirms the item as it stands (``core.stale.standing``, #200)."""
    out = resolve_input(item, own_ns, repo)
    if not out["established"] or out["status"] != "proved" or not out["id"]:
        return out
    if out.get("item_cited") and federation.resolve(out["id"], repo)[1].status != "proved":
        return out              # resolve_input asked the passes about the item itself
    try:
        from . import stale
        ns, rid = federation.split(out["id"])
        store = federation.store_from(ns, repo)
        root = stale.reviews_root(repo)
        hit = [i for i in stale.find(store, root, {rid}) if i.get("kind") == "stale"] \
            if store is not None and root is not None else []
    except Exception:          # noqa: BLE001 -- no review library: the status stands
        hit = []
    if hit and out.get("item_cited") not in hit[0].get("standing", ()):
        out.update(established=False,
                   why="%s is proved on an earlier statement (hash %s, now %s): stale "
                       "until a reword pass lands" % (out["id"], hit[0].get("pass_hash"),
                                                      hit[0].get("hash")))
    return out


def successor(item, own_ns, repo, limit=16):
    """The id that stands today for the input ``item``, a whole record whose id is gone,
    superseded or dropped, when the registry records it: the one active record whose
    ``supersedes`` names it (or its own ``superseded_by``), followed through a chain. None when
    ``item`` is a live record, one item of a record, a citation or text, and when the registry
    names no successor, or more than one."""
    s = ac.unquoted(item)
    if s.startswith("bib:") or schema.split_item(s)[1]:
        return None
    head, _pointer = _head(s)
    if head is None:
        return None
    qid = head if head.split(":", 1)[0] in workspace.namespaces() and ":" in head else \
        "%s:%s" % (own_ns, head)
    seen = {qid}
    for _ in range(limit):
        rec = federation.resolve(qid, repo)[1]
        if rec is not None and _live(rec):
            return qid if len(seen) > 1 else None
        nxt = _superseders(rec.qid if rec is not None else qid, rec, repo) - seen
        if len(nxt) != 1:
            return None
        qid = nxt.pop()
        seen.add(qid)
    return None


def _refuted(rec):
    """Whether ``rec`` is refuted, or was when it was superseded or dropped (its newest history
    row that names a status and not a lifecycle)."""
    words = [str(rec.status), str(rec.fields.get("status") or "")]
    words += [w for w in (schema.history_cells(str(h))[1] for h in rec.fields.get("history") or ())
              if w and w not in _grounds.LIFECYCLE_TARGETS][:1]
    return any(w.lower().startswith("refuted") for w in words)


def same_statement(item, new, own_ns, repo):
    """Whether the record ``new`` says what the replaced input ``item`` says, so that a run that
    relied on the one relied on the other: both statements are on record and have one hash, and
    ``item`` was not refuted. A correction or an improvement is another statement.

    In the paper the old label often stands on the successor's own environment, whose text is
    the successor's and says nothing of the old statement: then the hash is the one of the old
    record's last positive review pass, and without a pass the answer is no."""
    head = _head(ac.unquoted(item))[0]
    old = federation.resolve(head if ":" in head else "%s:%s" % (own_ns, head), repo)[1]
    rec = federation.resolve(new, repo)[1]
    if old is None or rec is None or _refuted(old):
        return False
    was, now = (federation.store_from(r.ns, repo) for r in (old, rec))
    if "\\label{%s}" % rec.id in str(was.statement_text(old.id) or ""):
        from . import stale
        root = stale.reviews_root(repo)
        last = next((v for v in map(stale.positive, reversed(stale.passes(root, old.qid))) if v),
                    None) if root is not None else None
        return bool(last and set(last["hashes"]) & set(now.statement_hash_forms(rec.id)))
    h = was.statement_hash(old.id)
    return bool(h) and h == now.statement_hash(rec.id)


def refuted_input(item, own_ns, repo, store=None):
    """What says that the ``modulo`` input ``item`` is refuted (the human's decision of
    2026-12-29, #203: nothing is set ``proved-modulo`` it), None when nothing does::

        {"input", "id", "status", "why"}       # why: the input, and what can be done

    It is when the record it names is ``refuted`` / ``refuted-as-stated`` (a v1 notebook's
    ``Disproved``); one item of a structured record by that item's own status, so an item stands
    although a sibling is refuted; a superseded or dropped record when it was refuted before
    (:func:`_refuted`), or when a record with the same statement is, at any step of the chain
    that replaced it, itself replaced since or not (its item, for an item). A record that was merely
    superseded, a citation, free text and an id that does not resolve are not.
    ``store``: the caller's own store of its namespace, read instead of the cached one."""
    s = ac.unquoted(item)
    head = None if not s or s.startswith("bib:") else _head(s)[0]
    if head is None:
        return None

    def find(q):
        if store is not None and q.split(":", 1)[0] == store.ns:
            return store.records.get(store.lookup(q.split(":", 1)[1])[0])
        return federation.resolve(q, repo)[1]
    rec = find(head if ":" in head and head.split(":", 1)[0] in workspace.namespaces()
               else "%s:%s" % (own_ns, head))
    if rec is None:
        return None
    key = schema.split_item(s)[1]

    def said(r):
        """The status that makes ``r``, or its item ``key``, refuted; None when it is not."""
        held = structure.parse_items(r.fields)[0] or {}
        if key and held:
            word = str(held[key][0]) if key in held else ""
            return word if word.startswith("refuted") else None
        return (r.fields.get("status") or r.status) \
            if (_false(r) if _live(r) else _refuted(r)) else None
    first, todo, seen = rec, [(rec.qid, rec, True)], {rec.qid}
    while todo:                 # a retired record: what replaced it with the same statement
        qid, rec, same = todo.pop(0)
        status = said(rec) if same and rec is not None else None
        if status:
            break
        for q in () if rec is not None and _live(rec) else \
                sorted(_superseders(qid, rec, repo) - seen):
            seen.add(q)             # a later record may have the first statement again
            todo.append((q, find(q), same and same_statement(qid, q, own_ns, repo) or
                         same_statement(first.qid, q, own_ns, repo)))
    else:
        return None
    items = structure.parse_items(rec.fields)[0] or {}
    tail = "#" + key if key and items else ""
    name = rec.qid + tail if rec is first else "%s%s, now %s%s," % (first.qid, tail, rec.qid, tail)
    if not str(status).lower().startswith(("refuted", "disproved")):
        status = "refuted (now %s)" % rec.status
    todo = []
    for q in sorted(_superseders(rec.qid, rec, repo) - {rec.qid}):
        new = find(q)
        if new is not None and _live(new) and not _false(new):
            todo.append("%s replaces it: a new review of a proof that uses %s instead" % (q, q))
    good = [] if key else [k for k, v in items.items() if not str(v[0]).startswith("refuted")]
    if good:
        todo.append("when the proof uses only %s, a new review whose runs name %s" % (
            "an item that stands" if len(good) > 1 else "the item that stands",
            " or ".join("%s#%s" % (rec.qid, k) for k in good)))
    todo.append("a proof that does not use it, and a new review")
    return {"input": str(item), "id": rec.qid, "status": str(status),
            "why": "%s is %s, %s. What can be done: %s; until then the claim is open or sketch, "
                   "with a note" % (name, status, REFUTED_INPUT, "; or ".join(todo))}


def refuted_problems(status, modulo, own_ns, repo, store=None):
    """The refusals of a change to ``proved-modulo`` the inputs ``modulo``: one for each that is
    refuted (:func:`refuted_input`). [] for any other status."""
    if status != "proved-modulo":
        return []
    got = (refuted_input(m, own_ns, repo, store) for m in modulo or ())
    return ["%s: %s" % (g["input"], g["why"]) for g in got if g]


def rests_on_refuted(store, only=None):
    """What of ``store`` is ``proved-modulo`` an input that has since been refuted, sorted: the
    live records, a structured one item by item (``item``; '' for a whole record). It is
    reported (``registry.py check``, ``stale``) and nothing is downgraded: the status stays
    until somebody changes it::

        {"kind": "refuted-input", "qid", "id", "item", "status", "input", "refuted", "why", "file"}
    """
    out = []
    for rid in sorted(store.records):
        rec = store.records[rid]
        if only is not None and rid not in only or not _live(rec):
            continue
        items = structure.parse_items(rec.fields)[0] or {}
        if items:
            rests = [(k, v[1]) for k, v in items.items() if v[0] == "proved-modulo"]
        elif rec.status == "proved-modulo":
            got = modulo_of(store, rid)         # None: schema v1, its inputs are `open`
            rests = [("", (rec.fields.get("open") or []) if got is None else got)]
        else:
            rests = []
        for key, modulo in rests:
            for m in modulo if isinstance(modulo, list) else [modulo]:
                bad = refuted_input(m, rec.ns, store.home, store)
                if bad:
                    out.append({"kind": "refuted-input", "qid": rec.qid, "id": rid, "item": key,
                                "status": "proved-modulo", "input": str(m),
                                "refuted": bad["status"], "why": bad["why"], "file": rec.file})
    return out


def refuted_warning(got):
    """One entry of :func:`rests_on_refuted` as ``check`` says it."""
    return ("%sproved-modulo %s, an input that has since been refuted: %s. The status is kept; "
            "it needs a decision" % ("item %s is " % got["item"] if got["item"] else "",
                                     got["input"], got["why"]))


def _false(rec):
    return rec.cls == projection.FALSE


def _live(rec):
    return str(rec.fields.get("lifecycle") or "active") not in _grounds.LIFECYCLE_TARGETS and \
        rec.status not in _grounds.LIFECYCLE_TARGETS


def _superseders(qid, rec, repo):
    """The ids recorded as replacing ``qid``: ``superseded_by`` of its record (schema v1), and
    every record of the homes beside ``repo`` whose ``supersedes`` names it."""
    def ids(v, ns):
        return {x if ":" in x and x.split(":", 1)[0] in spaces else "%s:%s" % (ns, x)
                for x in (str(i).strip() for i in (v if isinstance(v, list) else [v])) if x}
    spaces = workspace.namespaces()
    out = ids(rec.fields.get("superseded_by") or [], rec.ns) if rec is not None else set()
    for ns, st in federation.reachable(repo).items():
        out |= {r.qid for r in st.records.values()
                if qid in ids(r.fields.get("supersedes") or [], ns)}
    return out


def checked_by_hand(item, repo):
    """``(established, detail)`` of a ``bib:KEY#PIN`` that the grounds' ``established`` names:
    the concluder read the card and passed the input by ``--established``, because the card is
    filed under a longer pinpoint. The card is still what decides: one of KEY whose pinpoint
    field names PIN first (``ac.names_first``) and whose verdict is ``match``."""
    s = ac.unquoted(item)
    if not s.startswith("bib:"):
        return False, "only a citation can be named so; the registry says what a record is"
    key, _, pin = s[len("bib:"):].partition("#")
    cards = library_cards(repo)
    if cards is None or not (cards / key.strip()).is_dir():
        return False, "the library has no card of %s" % key.strip()
    said = []
    for p in sorted((cards / key.strip()).glob("*.md")):
        meta, lacks = _card(p) if not p.name.startswith("_") else ({}, None)
        if ac.names_first(pin, meta.get("pinpoint")):
            said.append((p.name, lacks))
    ok = [n for n, lacks in said if lacks is None]
    if ok:
        return True, "card %s/%s, %s" % (key.strip(), ok[0], CARD_MATCH)
    return False, "no card of %s names %s first in its pinpoint field with verdict %s%s%s" % (
        key.strip(), pin.strip(), CARD_MATCH,
        " (%s)" % ", ".join("%s: %s" % s for s in said) if said else "", _to_resolve(said))


def modulo_of(store, rid):
    """The record's ``modulo`` list ([] when none), or None for a schema-v1 record."""
    kb = getattr(store, "kb", None)
    if kb is not None:                    # the notebook profile: its file as written
        e = kb.entities.get(rid)
        v2 = e.v2 if e is not None else None
        if v2 is None:
            return None
        m = v2.get("modulo")
    else:
        f = store.records[rid].fields
        if not schema.is_v2(f):
            return None
        m = f.get("modulo")
    return [str(x) for x in m] if isinstance(m, list) else []


def assess(qid, repo):
    """Whether record ``qid`` (seen from ``repo``) is dischargeable now::

        {"id", "status", "modulo", "inputs": [resolve_input ...], "dischargeable",
         "problems": [why not]}
    """
    out = {"id": qid, "status": None, "modulo": [], "inputs": [], "dischargeable": False,
           "problems": []}
    state, rec, detail = federation.resolve(qid, repo)
    if rec is None:
        out["problems"].append("%s does not resolve (%s%s)"
                               % (qid, state, ": " + detail if detail else ""))
        return out
    out["id"], out["status"] = rec.qid, rec.status
    store = federation.store_from(rec.ns, repo)
    if rec.status == "proved-modulo" and store.structure(rec.id) is not None:
        return _assess_items(out, rec, repo)
    if rec.status != "proved-modulo":
        out["problems"].append("status %s, not proved-modulo" % (rec.status or "none"))
        return out
    modulo = modulo_of(store, rec.id)
    if modulo is None:
        out["problems"].append("a schema-v1 record keeps no modulo list to follow")
        return out
    out["modulo"] = modulo
    home = store.home
    out["inputs"] = [resolve_input(m, rec.ns, home) for m in modulo]
    ok, why = _grounds.check_grounds("proved", grounds(out))
    out["dischargeable"] = ok
    if not ok:
        out["problems"] = why
    return out


def _assess_items(out, rec, repo):
    """A structured record (#127): discharged per item. ``items`` holds each
    proved-modulo item's assessment; the record is dischargeable when one item is (its
    items then become proved and the record is re-derived: proved once every item is)."""
    from . import itemedit
    per = itemedit.assess(rec.qid, repo)
    out["items"] = per
    out["modulo"] = sorted({m for a in per.values() for m in a["modulo"]})
    out["inputs"] = []
    seen = set()
    for k, a in per.items():
        for i in a["inputs"]:
            if i["input"] not in seen:
                seen.add(i["input"])
                out["inputs"].append(dict(i, item=k))
    out["dischargeable"] = any(a["dischargeable"] for a in per.values())
    if not out["dischargeable"]:
        out["problems"] = ["item %s: %s" % (k, "; ".join(a["problems"]))
                           for k, a in per.items()] or ["no item is proved-modulo"]
    return out


def grounds(a):
    """The discharge grounds of an assessment (what ``check_grounds`` reads)."""
    return {"basis": "discharge", "modulo": list(a.get("modulo") or []),
            "inputs": [dict(i) for i in a.get("inputs") or []],
            "note": history_note(a)}


def _said(i):
    return "%s %s" % (_name(i), i.get("status") or "open")


def history_note(a):
    """``discharged: inputs X, Y proved`` (statuses named where not ``proved``)."""
    ins = a.get("inputs") or []
    if ins and all(i.get("status") == "proved" for i in ins):
        return "discharged: inputs %s proved" % ", ".join(_name(i) for i in ins)
    return "discharged: inputs %s" % ", ".join(_said(i) for i in ins)


def evidence_row(a):
    """The one evidence row a discharge adds (schema v2)."""
    ins = a.get("inputs") or []
    ref = ", ".join(_name(i).replace("|", "/") for i in ins)
    note = "; ".join("%s: %s%s" % (i["input"], i.get("status"),
                                   (" (%s)" % i["why"]) if i.get("why") else "")
                     for i in ins)
    return schema.evidence_row("discharge", ref, "proved", "",
                               ("inputs established: " + note).replace("|", "/"))


def explain(i):
    """One input as a report line."""
    if i.get("established"):
        extra = (" (%s)" % i["why"]) if i.get("why") else ""
        return "%s %s%s" % (_name(i), i.get("status"), extra)
    return "%s: %s" % (i["input"], i.get("why") or "not established")


def candidates(repo, ids=(), namespaces=(), inputs=()):
    """The qualified ids to assess: ``ids`` (bare ones in this repo's namespace), every
    proved-modulo record of ``namespaces``, and every proved-modulo record of any
    reachable namespace whose ``modulo`` names one of ``inputs``."""
    own = workspace.repo_ns(repo)
    out = []
    for i in ids:
        q = i if federation.split(i)[0] in workspace.namespaces() else "%s:%s" % (own, i)
        if q not in out:
            out.append(q)
    for ns in namespaces:
        st = federation.store_from(ns, repo)
        for rid in sorted(st.records) if st is not None else ():
            if st.records[rid].status == "proved-modulo" and \
                    st.records[rid].qid not in out:
                out.append(st.records[rid].qid)
    if inputs:
        want = set()
        for q in inputs:
            r = resolve_input(q, own, repo)
            want.add(r["id"] or q)
        for ns, st in sorted(federation.reachable(repo).items()):
            for rid in sorted(st.records):
                rec = st.records[rid]
                if rec.status != "proved-modulo" or rec.qid in out:
                    continue
                for m in modulo_of(st, rid) or []:
                    if resolve_input(m, ns, st.home)["id"] in want:
                        out.append(rec.qid)
                        break
    return out


def apply(qid, repo, date=None):
    """Discharge ``qid`` through its profile; returns the assessment it rested on.
    Raises ``ValueError`` with the reasons when the record is not dischargeable or its
    profile refuses the edit."""
    a = assess(qid, repo)
    if not a["dischargeable"]:
        raise ValueError("%s is not dischargeable:\n- %s" % (qid, "\n- ".join(a["problems"])))
    ns, rid = federation.split(a["id"])
    store = federation.store_from(ns, repo)
    home = Path(store.home)
    date = date or datetime.date.today().isoformat()
    if "items" in a:
        from . import itemedit
        try:
            itemedit.discharge(a["id"], repo, date=date)
        except itemedit.Refused as exc:
            raise ValueError("refused: %s" % exc)
        finally:
            federation.CACHE.clear()
        return a
    from ..profiles import s1kb, fsl      # late: the profiles import the core
    try:
        if getattr(store, "kb", None) is not None:
            s1kb.discharge(home, rid, date=date)
        else:
            fsl.set_status(home, a["id"], "proved", {"basis": "discharge"}, date=date)
    except fsl.Refused as exc:
        raise ValueError("refused: %s" % exc)
    finally:
        federation.CACHE.clear()
    return a
