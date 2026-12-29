"""A run's word on one item, and an item's standing on the review passes, read through the
Expert's own decision table (#180 and its review).

Nothing here is a second reading of the runs: the ``steps:`` words against the pass's
``steps.json``, the primary models, the pair's outcome per item are the table's
(``decision_table.read_record``, ``check_steps``, ``is_primary``, ``decide``; loaded by
``core.stale.decision_table``). The ``items:`` line has one reader, the table's own
(``academy_common._verdicts``, #195), which ``core.grounds.item_word`` asks about one item.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import discharge as _dis
from . import stale, tabled

PROVED = tabled.PROVED
CONFIRMED = ("confirmed", "confirmed-modulo")
#: a pass's item hashes, written by ``expert/scripts/reviews.py new-pass`` (#200)
ITEMS_FILE = "items.json"


def decide_item(dt, st, rid, path_a, path_b, key, established_of=None):
    """``(item result or None, outcome)`` of the table on one blind pair
    (``tabled.decide_pair``)."""
    res = tabled.decide_pair(dt, st, rid, path_a, path_b, established_of)
    return (res.get("items") or {}).get(key), str(res.get("outcome") or "")


class Runs:
    """What ``grounds.check_verdict_refs`` asks about the runs of item ``key`` of ``rec``
    for a change to ``status`` with the grounds' ``modulo``."""

    def __init__(self, st, rec, key, status, modulo, established=(), ruled_out=()):
        self.st, self.rec, self.key, self.status = st, rec, key, status
        self.modulo, self.established = list(modulo), list(established)
        self.ruled_out = [_dis.input_key(x, rec.ns, st.home) for x in ruled_out]
        self.dt = stale.decision_table()
        self.keys = list(st.structure(rec.id)["items"])

    def body_items(self, text):
        """The ``items:`` of the VERDICT block in the body: what the table reads when the
        frontmatter has none."""
        block = (self.dt.parse_verdict_block(text) or {}) if self.dt else {}
        return str(block.get("items") or "")

    def read(self, path):
        """The run as the table reads it: ``{"word", "modulo"}`` on the item with its steps
        counted (None without an entry), ``others`` ``{item: word}`` of the record's other
        items, ``whole`` the record-level modulo, ``model_problem``. None without a table."""
        dt = self.dt
        if dt is None:
            return None
        rec = dt.read_record(str(path))
        read, data = rec, dt.steps_beside(str(path))
        if data:
            read = dt.check_steps(rec, None, data)[0]
        it = (read.get("items") or {}).get(self.key) or {}
        return {"word": it.get("verdict"), "modulo": list(it.get("modulo") or []),
                "others": {k: v["verdict"] for k, v in (rec.get("items") or {}).items()
                           if k != self.key and k in self.keys},
                "whole": list(rec.get("modulo") or []),
                "model_problem": "" if dt.is_primary(rec.get("model")) else
                "its model %r is not a primary" % (rec.get("model") or "unnamed")}

    def proposal_problem(self, paths):
        """Why the table does not propose this change of the item on the pair ``paths``
        (None when it does)."""
        if self.dt is None:
            return "the decision table cannot be read (%s)" % stale.decision_table_problem()
        dt, files = self.dt, {Path(p).resolve() for p in paths}
        if len(paths) != 2 or len({p.parent for p in files}) != 1:
            return "they are not the two runs of one pass"
        d = next(iter(files)).parent
        if (d / "abandoned.md").is_file():
            return "their pass %s is abandoned" % d.name
        last = {k: Path(v[0]).resolve() for k, v in stale.latest_records(d).items()}
        a, b = last.get("A"), last.get("B")
        if files != {a, b}:
            return "they are not the latest records of runs A and B of their pass"
        try:
            it, out = decide_item(dt, self.st, self.rec.id, a, b, self.key,
                                  dt.registry_established)
        except Exception as exc:        # noqa: BLE001 -- said as the refusal
            return "the decision table cannot decide them (%s)" % exc
        if it is None:
            return "the decision table decides them on the whole statement (%s)" % out
        got = it.get("proposed_status")
        if got == self.status or (got, self.status) == PROVED:
            return None
        return "the decision table gives item %s %s and proposes %s" % (
            self.key, it.get("outcome"),
            " ".join([got] + [str(m) for m in it.get("modulo") or ()]) if got
            else "no status")

    advice = staticmethod(tabled.advice)

    def lost(self, x):
        """Why input ``x``, which a run names for the item, is lost by the grounds: None
        when it is not (``tabled.lost``), or when the human's ruling leaves it out."""
        ns, home = self.rec.ns, self.st.home
        if _dis.input_key(x, ns, home) in self.ruled_out:
            return None
        return tabled.lost(x, ns, home, self.modulo, self.established)


def _word(dt, path, rec, key):
    """The run's word on item ``key`` with its steps counted, or None; "unreadable" when its
    ``items:`` line has a problem (#195: what it meant to say of the item is not known)."""
    if rec.get("item_problems"):
        return "unreadable"
    data = dt.steps_beside(str(path))
    read = dt.check_steps(rec, None, data)[0] if data else rec
    return ((read.get("items") or {}).get(key) or {}).get("verdict")


def recorded_items(d, qid):
    """``{"statement_hash", "shared", "items"}`` of the pass folder ``d`` from the
    ``items.json`` that ``reviews.py new-pass`` wrote for ``qid`` (#200): the statement the
    pass reviews, item by item. None without the file, and for one that is of another pass or
    record, or that lacks a hash."""
    d = Path(d)
    try:
        got = json.loads((d / ITEMS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(got, dict) or got.get("subject") != qid or got.get("pass") != d.name \
            or not isinstance(got.get("items"), dict) or not got["items"] \
            or not all(got.get(k) and isinstance(got[k], str) for k in ("statement_hash", "shared")):
        return None
    return got


def same_item(got, now, key):
    """Whether item ``key`` of the structure ``now`` (``Store.structure``) reads as the pass's
    ``items.json`` ``got`` recorded it (the human's decision of 2026-12-29, #200): the item's
    own hash, its hypotheses in it, and the hash of what the items share are both unchanged."""
    h = ((now or {}).get("hashes") or {}).get(key)
    return bool(got and h and got["items"].get(key) == h and got["shared"] == now.get("shared"))


def _wordings(d, forms, now, qid, key):
    """``(on, known, same)`` of the pass ``d``: the statement hashes on which a run of it read
    item ``key`` as it stands (the statement's own ``forms`` and, by its ``items.json``, the one
    it records), those whose wording of the item is known, and whether that file shows it."""
    got, forms = recorded_items(d, qid), set(forms)
    known = forms | ({got["statement_hash"]} if got else set())
    same = same_item(got, now, key)
    return (known if same else forms), known, same


def _weaker(dt, recs, key, hashes):
    """Whether a blind run of ``recs`` on one of ``hashes`` calls item ``key`` weaker than
    CONFIRMED, its steps counted."""
    return any(r.get("statement_hash") in hashes
               and _word(dt, p, r, key) not in (None, "CONFIRMED")
               for p, r in recs.values() if not dt.is_reword(r))


def _negative(dt, recs, key, on, known):
    """Whether a run of ``recs`` speaks against item ``key`` as it stands, for what counts by
    the hashes of an ``items.json`` alone. Every run is read, the reword run R too, on a hash of
    ``on`` or on one whose wording of the item is not ``known``; a run that gives the item no
    word of its own by its whole verdict, and so one whose whole verdict names a doubt that
    none of its items carries (``decision_table._whole_weaker``, #190)."""
    def word(p, r):
        got = _word(dt, p, r, key)
        return r.get("verdict") if got is None or got == "CONFIRMED" and dt._whole_weaker(r) else got
    return any((r.get("statement_hash") in on or r.get("statement_hash") not in known)
               and word(p, r) != "CONFIRMED" for p, r in recs.values())


def pass_problem(st, rec, key, status, grounds, resolve):
    """Why the pass of ``grounds`` for item ``key`` (whose ``item_hash`` is the current one)
    does not count on the item as it stands, None when it does (#200): its ``items.json``
    records another wording of what the items share, or, for a proved status, a later pass
    speaks against the item as it stands, as :func:`unconfirmed` reads both. A pass without
    that file is taken on its ``item_hash``, as before."""
    dt = stale.decision_table()
    paths = [Path(p) for p in (resolve(str(r.get("ref") or "").strip())
                               for r in grounds.get("verdicts") or ()) if p and Path(p).is_file()]
    if dt is None or not paths:
        return None                     # check_verdict_refs says so
    recs = [(p, dt.read_record(str(p))) for p in paths]
    p, r = tabled.last_link(dt, recs) or recs[0]
    d, forms, now = p.resolve().parent, st.statement_hash_forms(rec.id), st.structure(rec.id)
    got = recorded_items(d, rec.qid)
    if got is None or r.get("statement_hash") != got["statement_hash"]:
        return None
    if not same_item(got, now, key) and r.get("statement_hash") not in forms:
        return ("the text the items share changed after the review of %s (its items.json gives "
                "shared %s, now %s): re-verify the item" % (d.name, got["shared"], now["shared"]))
    root = stale.reviews_root(st.home)
    if status not in PROVED or root is None or not stale.is_registered_home(st.ns, st.home):
        return None
    for q in reversed(stale.passes(root, rec.qid)):
        if q.name == d.name:
            break
        if not q.is_dir() or (q / "abandoned.md").is_file():
            continue
        last = stale.latest_records(q)
        on, known, _same = _wordings(q, forms, now, rec.qid, key)
        v = stale.positive(q)
        if v is not None and on & set(v["hashes"]):
            continue
        if _weaker(dt, last, key, on) or r.get("statement_hash") not in forms and \
                _negative(dt, last, key, on, known):
            return ("the later pass %s does not confirm item %s on the wording that stands (or "
                    "does not say which wording it read): repair it, or a new pass" % (q.name, key))
    return None


def _confirms(dt, st, rec, key, d, recs, on):
    """Whether the closed pass ``d`` gives item ``key`` a confirmed outcome on two blind runs
    that are both on hashes ``on``."""
    a, b = recs.get("A"), recs.get("B")
    if not (d / "decision.md").is_file() or a is None or b is None or dt.is_reword(a[1]) or \
            not {a[1].get("statement_hash"), b[1].get("statement_hash")} <= on:
        return False
    try:
        it, _out = decide_item(dt, st, rec.id, a[0], b[0], key)
    except Exception:               # noqa: BLE001 -- unreadable: it confirms nothing
        return False
    return it is not None and it.get("outcome") in CONFIRMED


def unconfirmed(st, rec, key, root, recorded=False):
    """Why no verified version of the statement as it stands carries item ``key`` (None when
    one does): a closed pass that read the item as it stands and that the table gives a
    confirmed outcome, for the item or for the whole, or a version the record's evidence cites
    (``stale.evidence_verified``).

    A pass read the item as it stands when it is on the current whole statement or, when a
    sibling was reworded since, when the item's hash and the ``shared`` hash of its
    ``items.json`` are both the current ones (:func:`same_item`). A pass without that file
    counts on the whole statement only. ``recorded``: only the passes with the file count
    (what the staleness reader asks, which reads the others by the whole statement).

    A run that read the item as it stands and calls it weaker than CONFIRMED (its steps
    counted; the pass open or closed, not abandoned) stops everything older than its pass from
    counting. The older passes that count by their ``items.json`` alone are stopped by any
    later run that speaks against the item (:func:`_negative`): a reword run, a whole verdict
    of a run that gives the item no word, a run that does not say which wording it read."""
    forms, now = set(st.statement_hash_forms(rec.id)), st.structure(rec.id)
    dt = stale.decision_table()
    if dt is None:
        return stale.decision_table_problem()
    weak = None                 # the newest pass on this text with a weaker word on it
    against = None              # the newest pass that speaks against what counts by hashes alone
    for d in reversed(stale.passes(root, rec.qid)):
        if not d.is_dir() or (d / "abandoned.md").is_file():
            continue
        recs = stale.latest_records(d)
        on, known, same = _wordings(d, forms, now, rec.qid, key)
        hashes = {r.get("statement_hash") for _p, r in recs.values()}
        newer, by_hashes = against, recorded or not forms & hashes
        v = stale.positive(d) if on & hashes else None
        whole = v is not None and bool(on & set(v["hashes"]))
        if against is None and not whole and _negative(dt, recs, key, on, known):
            against = d
        if not on & hashes:
            continue
        if not whole and _weaker(dt, recs, key, on):
            weak, text = d, "the current statement" if forms & hashes else "this wording of it"
            break
        if recorded and not same or by_hashes and newer is not None:
            continue
        if whole or _confirms(dt, st, rec, key, d, recs, on):
            return None
    if not recorded and forms & {v["hash"] for v in stale.evidence_verified(
            rec, st.home, stale.subject_dir(root, rec.qid))
            if weak is None or v["time"] > stale.pass_order(weak)}:
        return None
    if weak is not None:
        return "the pass %s on %s does not confirm it" % (weak.name, text)
    if against is not None:
        return ("the pass %s does not confirm it, and nothing shows that it read another wording"
                % against.name)
    return "no review pass confirms it on the current statement"
