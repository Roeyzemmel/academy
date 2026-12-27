"""What the Expert's decision table says of the review records a status change rests on
(#194): the status it proposes on those very runs, and the inputs that status rests on.

:func:`core.grounds.check_verdict_refs` compares each verdict word with its record. Two
records that say CONFIRMED used to end the check there: an open input a run names could be
left out of the grounds, and a run on a model that is not a primary counted. Which of the
inputs are really the claim's is not a comparison of two lists (the table drops a definition
tagged notation-only, an input reached through another, and leaves the rest to the
dependency-settler), so the table is asked about the same runs, as ``core.stale`` and
``core.itemread`` ask it.

:func:`problems` is the check: the status is no stronger than the table's, and every input of
the table's modulo is in the grounds' ``modulo`` or established now.
"""
from __future__ import annotations

from pathlib import Path

from . import discharge as _dis
from . import stale

PROVED = ("proved", "proved-modulo")


def items_of(st, rid):
    """``decision_table.registry_items`` of the record as this store reads it (the home
    being edited, which may be a worktree of the registered one)."""
    sv = st.structure(rid)
    if not sv:
        return None
    return {"hash": st.statement_hash(rid), "hashes": st.statement_hash_forms(rid),
            "items": {k: {"hash": sv["hashes"].get(k), "status": v[0], "modulo": list(v[1])}
                      for k, v in sv["items"].items()}}


def _said(status, modulo, why=""):
    return {"status": status, "modulo": list(modulo or ()), "why": why}


def decide_pair(dt, st, rid, path_a, path_b, established_of=None):
    """The table on one blind (or amend) pair, as its command line decides it (the pass's
    ``steps.json`` included)."""
    return dt.decide(dt.read_record(str(path_a)), dt.read_record(str(path_b)),
                     exists=dt.registry_exists, links_of=dt.registry_links,
                     items_of=lambda _q: items_of(st, rid), established_of=established_of,
                     steps=dt.steps_beside(str(path_a)))


def _pair(dt, st, rid, path_a, path_b, key):
    res = decide_pair(dt, st, rid, path_a, path_b, dt.registry_established)
    it = (res.get("items") or {}).get(key) if key else None
    got = it or res
    out = str(got.get("outcome") or "")
    if got.get("proposed_status") in PROVED:
        return _said(got["proposed_status"], got.get("modulo"))
    if str(res.get("outcome") or "") == out == "settle-dependencies":
        s = stale.settlement(Path(path_a).parent, res)
        if s:
            return _said("proved-modulo" if s["modulo"] else "proved", s["modulo"])
        return _said(None, (), "settle-dependencies, and no valid settler record beside them")
    if out == "disagreement" and got.get("modulo_options"):
        # both CONFIRMED on different inputs: the union of what they name loses nothing (the
        # narrower ruling is the human's word, which is grounds of its own)
        return _said("proved-modulo", got.get("modulo"))
    why = "; ".join(x for x in [str(got.get("summary") or "")] + [
        str(a) for a in got.get("anomalies") or ()] if x)
    return _said(None, (), "%s%s" % (out or "no outcome", (" (%s)" % why) if why else ""))


def _reword(dt, st, rid, path_r, base_dir=None, depth=0):
    rec = dt.read_record(str(path_r))
    ba, bb, notes = dt.base_records(str(path_r), rec.get("base_pass"), base_dir,
                                    rec.get("base_subject") or None)
    res = dt.decide(rec, None, base=(ba, bb), base_notes=notes, exists=dt.registry_exists,
                    links_of=dt.registry_links, established_of=dt.registry_established)
    if res.get("proposed_status") in PROVED:
        return _said(res["proposed_status"], res.get("modulo"))
    if res.get("outcome") == "invalid-base" and depth < 32 and res.get("base_outcome") in (
            "settle-dependencies", "invalid-base") and rec.get("base_pass"):
        # the table reads no settlement: a base settled by its settler record is read here
        # (as core.stale does), its inputs carried with R's
        bs = str(rec.get("base_subject") or "").strip()
        subj = Path(path_r).resolve().parent.parent
        if ":" in bs:
            ns, _, cid = bs.partition(":")
            subj = subj.parent.parent / ns / stale.slug_id(cid)
        last = stale.latest_records(subj / rec["base_pass"])
        r, a, b = (last.get(k, (None, None))[0] for k in "RAB")
        base = _reword(dt, st, rid, r, None, depth + 1) if r and not (a or b) else \
            _pair(dt, st, rid, a, b, None) if a and b else _said(None, ())
        if base["status"]:
            mod = base["modulo"] + [m for m in rec.get("modulo") or () if m not in base["modulo"]]
            return _said("proved-modulo" if mod else "proved", mod)
    return _said(None, (), "%s (%s)" % (res.get("outcome"), "; ".join(
        res.get("anomalies") or []) or res.get("summary") or ""))


def reading(st, rid, paths, key=None):
    """``{"status", "modulo", "why"}``: what the table proposes for the record (or its item
    ``key``) on the records ``paths``, the two runs of a pair or, when one is a reword run, the
    last link of its chain (its base is found from it). ``status`` None, with ``why``, when it
    proposes no proved status."""
    dt = stale.decision_table()
    if dt is None:
        return _said(None, (), stale.decision_table_problem())
    recs = [(p, dt.read_record(str(p))) for p in paths]
    rw = [(p, r) for p, r in recs if dt.is_reword(r)]
    if rw:
        bases = {r.get("base_hash") for _p, r in rw}
        last = [p for p, r in rw if r.get("statement_hash") not in bases] or [rw[-1][0]]
        # the base pass is the grounds' own base rows' (one link), else found from R's record
        near = {str(Path(p).resolve().parent) for p, r in recs if not dt.is_reword(r)}
        return _reword(dt, st, rid, last[0], near.pop() if len(rw) == len(near) == 1 else None)
    by = {}
    for p, r in recs:
        by.setdefault(str(r.get("run") or "").upper()[:1], p)
    if len(recs) == 2 and set(by) == {"A", "B"}:
        a, b = by["A"], by["B"]
    elif len(recs) == 2:
        a, b = recs[0][0], recs[1][0]
    else:
        return _said(None, (), "it decides two runs of one pass, %d are given" % len(recs))
    return _pair(dt, st, rid, a, b, key)


def grounds_problems(st, rid, status, grounds, resolve, key=None):
    """:func:`problems` for the ``grounds`` of a change to ``status``: their rows' records,
    found by ``resolve``. [] for grounds that are no proof review (``core.grounds`` reports a
    row without a record)."""
    g = grounds or {}
    if g.get("basis") != "proof" or status not in PROVED:
        return []
    mod = g.get("modulo") or []
    return problems(st, rid, status, [mod] if isinstance(mod, str) else mod,
                    [resolve(str(r.get("ref") or "").strip()) for r in g.get("verdicts") or ()],
                    key)


def problems(st, rid, status, modulo, paths, key=None):
    """Why the table does not carry the record (or item ``key``) to ``status`` with the
    grounds' ``modulo`` on the records ``paths``; [] when it does, or when ``status`` is not
    ``proved`` / ``proved-modulo``."""
    if status not in PROVED:
        return []
    what = "item %s" % key if key else "the claim"
    try:
        got = reading(st, rid, paths, key)
    except Exception as exc:            # noqa: BLE001 -- said as the refusal
        return ["the decision table cannot decide these runs (%s)" % exc]
    if got["status"] is None:
        return ["the decision table proposes no status for %s on these runs: %s"
                % (what, got["why"])]
    ns, home, out = st.ns, st.home, []
    have = {_dis.input_key(m, ns, home) for m in modulo or ()}
    for x in got["modulo"]:
        if _dis.input_key(x, ns, home) in have:
            continue
        now = _dis.established_now(x, ns, home)
        if not now["established"]:
            out.append("the runs confirm %s modulo %s, which the grounds' modulo does not name: "
                       "%s (add it to grounds.modulo)"
                       % (what, x, now["why"] or "%s is not established" % x))
    return out
