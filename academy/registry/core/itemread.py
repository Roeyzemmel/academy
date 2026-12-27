"""A run's word on one item, and an item's standing on the review passes, read through the
Expert's own decision table (#180 and its review).

Nothing here is a second reading of the runs: the ``steps:`` words against the pass's
``steps.json``, the primary models, the pair's outcome per item are the table's
(``decision_table.read_record``, ``check_steps``, ``is_primary``, ``decide``; loaded by
``core.stale.decision_table``). The ``items:`` line has one reader, the table's own
(``academy_common._verdicts``, #195), which ``core.grounds.item_word`` asks about one item.
"""
from __future__ import annotations

from pathlib import Path

from . import discharge as _dis
from . import stale

PROVED = ("proved", "proved-modulo")
CONFIRMED = ("confirmed", "confirmed-modulo")


def _items_of(st, rid):
    """``decision_table.registry_items`` of the record as this store reads it (the home
    being edited, which may be a worktree of the registered one)."""
    sv = st.structure(rid)
    if not sv:
        return None
    return {"hash": st.statement_hash(rid), "hashes": st.statement_hash_forms(rid),
            "items": {k: {"hash": sv["hashes"].get(k), "status": v[0], "modulo": list(v[1])}
                      for k, v in sv["items"].items()}}


def decide_item(dt, st, rid, path_a, path_b, key, established_of=None):
    """``(item result or None, outcome)`` of the table on one blind pair, as its command
    line decides it (the pass's ``steps.json`` included)."""
    res = dt.decide(dt.read_record(str(path_a)), dt.read_record(str(path_b)),
                    exists=dt.registry_exists, links_of=dt.registry_links,
                    items_of=lambda _q: _items_of(st, rid), established_of=established_of,
                    steps=dt.steps_beside(str(path_a)))
    return (res.get("items") or {}).get(key), str(res.get("outcome") or "")


class Runs:
    """What ``grounds.check_verdict_refs`` asks about the runs of item ``key`` of ``rec``
    for a change to ``status`` with the grounds' ``modulo``."""

    def __init__(self, st, rec, key, status, modulo):
        self.st, self.rec, self.key, self.status = st, rec, key, status
        self.modulo = list(modulo)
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

    def lost(self, x):
        """Why input ``x``, which a run names for the item, is lost by the grounds: None
        when their modulo names it (in any spelling) or it is established now."""
        ns, home = self.rec.ns, self.st.home
        k = _dis.input_key(x, ns, home)
        if any(_dis.input_key(m, ns, home) == k for m in self.modulo):
            return None
        a = _dis.established_now(x, ns, home)
        return None if a["established"] else (a["why"] or "%s is not established" % x)


def _word(dt, path, rec, key):
    """The run's word on item ``key`` with its steps counted, or None; "unreadable" when its
    ``items:`` line has a problem (#195: what it meant to say of the item is not known)."""
    if rec.get("item_problems"):
        return "unreadable"
    data = dt.steps_beside(str(path))
    read = dt.check_steps(rec, None, data)[0] if data else rec
    return ((read.get("items") or {}).get(key) or {}).get("verdict")


def unconfirmed(st, rec, key, root):
    """Why no verified version of the **current** statement carries item ``key`` (None when
    one does): a closed pass on it that the table gives a confirmed outcome, for the item
    or for the whole, or a version the record's evidence cites
    (``stale.evidence_verified``). A run on the same statement that calls the item weaker
    than CONFIRMED (its steps counted; the pass open or closed, not abandoned) stops
    everything older than its pass from counting."""
    forms = set(st.statement_hash_forms(rec.id))
    dt = stale.decision_table()
    if dt is None:
        return stale.decision_table_problem()
    weak = None                 # the newest pass on this text with a weaker word on it
    for d in reversed(stale.passes(root, rec.qid)):
        if not d.is_dir() or (d / "abandoned.md").is_file():
            continue
        recs = stale.latest_records(d)
        if not forms & {r.get("statement_hash") for _p, r in recs.values()}:
            continue
        v = stale.positive(d)
        if v is not None and forms & set(v["hashes"]):
            return None
        if any(r.get("statement_hash") in forms and _word(dt, p, r, key) not in
               (None, "CONFIRMED") for p, r in recs.values() if not dt.is_reword(r)):
            weak = d
            break
        a, b = recs.get("A"), recs.get("B")
        if not (d / "decision.md").is_file() or a is None or b is None or dt.is_reword(a[1]) or \
                not {a[1].get("statement_hash"), b[1].get("statement_hash")} <= forms:
            continue
        try:
            it, _out = decide_item(dt, st, rec.id, a[0], b[0], key)
        except Exception:               # noqa: BLE001 -- unreadable: it confirms nothing
            continue
        if it is not None and it.get("outcome") in CONFIRMED:
            return None
    if forms & {v["hash"] for v in stale.evidence_verified(
            rec, st.home, stale.subject_dir(root, rec.qid))
            if weak is None or v["time"] > stale.pass_order(weak)}:
        return None
    if weak is not None:
        return "the pass %s on the current statement does not confirm it" % weak.name
    return "no review pass confirms it on the current statement"
