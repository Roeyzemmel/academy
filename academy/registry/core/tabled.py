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

What the table leaves to the human stays theirs: two CONFIRMED runs on different inputs give a
status only on the settler's record, or on the human's ruling (``grounds.ruling``, its ticket),
read on the board. The passes the table confirmed before #182 (``stale.TABLED_PER_ITEM``) are
decided as the staleness reader counts them, item by item.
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


def _decide(dt, st, rid, a, b, steps, established_of):
    return dt.decide(a, b, exists=dt.registry_exists, links_of=dt.registry_links,
                     items_of=lambda _q: items_of(st, rid), established_of=established_of,
                     steps=steps)


def decide_pair(dt, st, rid, path_a, path_b, established_of=None):
    """The table on one blind (or amend) pair, as its command line decides it (the pass's
    ``steps.json`` included)."""
    return _decide(dt, st, rid, dt.read_record(str(path_a)), dt.read_record(str(path_b)),
                   dt.steps_beside(str(path_a)), established_of)


def _listed(dt, st, rid, path_a, path_b):
    """The result of a pass of ``stale.TABLED_PER_ITEM``, None for any other: the table on the
    same two runs with run A's suggestion set aside, as it decided them when they were
    concluded and as the staleness reader counts them."""
    a, b = dt.read_record(str(path_a)), dt.read_record(str(path_b))
    if not stale.tabled_per_item(Path(path_a).parent, a, b):
        return None
    return _decide(dt, st, rid, dict(a, add_dependency=[]), dict(b, add_dependency=[]),
                   dt.steps_beside(str(path_a)), dt.registry_established)


def _rulings():
    """``academy/scripts/rulings.py`` (it reads the board), loaded when a ruling is named."""
    import importlib
    import sys
    here = str(Path(__file__).resolve().parents[2] / "scripts")
    if here not in sys.path:
        sys.path.append(here)       # last: scripts/registry.py shadows this package
    return importlib.import_module("rulings")


def _options(got):
    """``{"union", "intersection"}``: the two lists a ruling chooses between, of a table result
    that leaves them open; None when it leaves nothing of the kind open."""
    if got.get("outcome") == "disagreement" and got.get("modulo_options"):
        return {o["label"]: list(o["modulo"]) for o in got["modulo_options"]}
    if got.get("outcome") == "settle-dependencies":
        both = list(got.get("modulo") or ())
        return {"intersection": both, "union": both + [
            str(x.get("input")) for x in got.get("differing_inputs") or ()]}
    return None


def _ruled(st, rid, path_a, path_b, got, key, tid):
    """What the human's ruling ``tid`` gives on this pass (:func:`_said`): it must be on the
    board, answered by the human, about this claim and these two runs. For one item the answer
    is read on the item's own two lists."""
    try:
        r = _rulings().recorded(tid)
    except Exception as exc:            # noqa: BLE001 -- an unreadable board gives no ruling
        return _said(None, (), "grounds.ruling %s cannot be applied: %s" % (tid, exc))
    d = Path(path_a).resolve().parent
    if r["subject"] != "%s:%s" % (st.ns, rid):
        return _said(None, (), "the ruling %s is about %s" % (tid, r["subject"]))
    dt = stale.decision_table()
    runs = {(x.get("run_id"), x.get("statement_hash")) for x in
            (dt.read_record(str(p)) for p in (path_a, path_b))}
    if d.parts[-4:] != tuple(Path(r["pass_dir"]).parts) or Path(path_b).resolve().parent != d \
            or runs != {(v["run_id"], v["statement_hash"]) for v in r["verdicts"]}:
        return _said(None, (), "the ruling %s is on the pass %s, not on these runs"
                     % (tid, r["pass_dir"]))
    if key and r["which"] == "listed":
        return _said(None, (), "the ruling %s names a list for the whole claim: set the record, "
                     "not item %s" % (tid, key))
    modulo = _options(got)[r["which"]] if key else r["modulo"]
    return _said("proved-modulo" if modulo else "proved", modulo)


def _missing(d, res, got):
    """What two CONFIRMED runs on different inputs still need, in one line."""
    o = _options(got)
    differ = sorted(set(o["union"]) - set(o["intersection"]))
    ruling = ("the human's ruling on the lists: the Expert's decision ticket on this pass, "
              "answered (a) union or (b) intersection, its id in grounds.ruling")
    head = "%s: the runs name different inputs (%s): " % (got["outcome"], ", ".join(differ))
    if got["outcome"] == "disagreement":
        return head + "and one names a blocking step, so it needs " + ruling
    rec, sd = stale._settler_record(d), stale.settle_deps()
    if rec is None:
        return head + ("no valid settler record beside them (S.json is missing): it needs the "
                       "dependency-settler's record in the pass, or %s, or a new pass" % ruling)
    stops = _rulings().settler_stops(rec)
    if any(x["case"] in _rulings().NO_STATUS_CASES for x in stops):
        return head + ("the settler stopped (%s), and no ruling on the lists gives a status: it "
                       "needs the statement reworded or the proof repaired, and a new pass"
                       % "; ".join("%s, case %s" % (x["input"], x["case"]) for x in stops))
    bad = sd.check(rec, res) if sd is not None and isinstance(rec, dict) else ["unreadable"]
    if bad:
        return head + "no valid settler record beside them (%s): it needs a corrected one, or %s" % (
            "; ".join(str(x) for x in bad), ruling)
    return head + "the settler stopped (%s): it needs %s" % (sd.apply(rec, res).get("summary"),
                                                             ruling)


#: what an outcome that gives no status waits for
_NEXT = {"disagreement": "a repair of the blocking step, and a new pass",
         "single-negative": "a repair, and a new pass", "invalid-amend": "a new pass: the one run "
         "A opened was never reviewed with the inputs it suggests",
         "new-pass-after-amendment": "the suggested inputs added, and a new pass",
         "awaiting-amendment": "the suggested inputs added, and run B on the amended proof",
         "awaiting-b": "run B of the pass",
         "degraded": "the weaker run repeated on a primary model",
         "incomplete": "a readable record of each run",
         "per-item": "each item set on its own (grounds.item)"}


def _pair(dt, st, rid, path_a, path_b, key, ruling=None):
    res = decide_pair(dt, st, rid, path_a, path_b, dt.registry_established)
    if res.get("outcome") == "invalid-amend":
        res = _listed(dt, st, rid, path_a, path_b) or res
    it = (res.get("items") or {}).get(key) if key else None
    got = it or res
    d = Path(path_a).parent
    if got.get("proposed_status") in PROVED:
        return _said(got["proposed_status"], got.get("modulo"))
    if _options(got):
        s = stale.settlement(d, res) if got["outcome"] == res.get("outcome") == \
            "settle-dependencies" else None
        if s:
            return _said("proved-modulo" if s["modulo"] else "proved", s["modulo"])
        if ruling:
            return _ruled(st, rid, path_a, path_b, got, key, ruling)
        return _said(None, (), _missing(d, res, got))
    out = str(got.get("outcome") or "")
    why = "; ".join(x for x in [str(got.get("summary") or "")] + [
        str(a) for a in got.get("anomalies") or ()] if x)
    return _said(None, (), "%s%s%s" % (out or "no outcome", (" (%s)" % why) if why else "",
                                       ("; it needs " + _NEXT[out]) if out in _NEXT else ""))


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
        if base["why"]:
            return _said(None, (), "invalid-base (its base pass %s gives no status by itself: %s); "
                         "a ruling is on the pass it names and does not carry through a rewording: "
                         "it needs a new blind pass on the current statement"
                         % (rec["base_pass"], base["why"]))
    return _said(None, (), "%s (%s)" % (res.get("outcome"), "; ".join(
        res.get("anomalies") or []) or res.get("summary") or ""))


def last_link(dt, recs):
    """The ``(path, record)`` of the last reword run among ``recs``, whose statement no other one
    starts from; None when none is a reword run."""
    rw = [(p, r) for p, r in recs if dt.is_reword(r)]
    bases = {r.get("base_hash") for _p, r in rw}
    return next((x for x in rw if x[1].get("statement_hash") not in bases), rw[-1] if rw else None)


def reading(st, rid, paths, key=None, ruling=None):
    """``{"status", "modulo", "why"}``: what the table proposes for the record (or its item
    ``key``) on the records ``paths``, the two runs of a pair or, when one is a reword run, the
    last link of its chain (its base is found from it). ``ruling``: the ticket of the human's
    ruling on the pair's lists, when the grounds name one. ``status`` None, with ``why``, when it
    proposes no proved status."""
    dt = stale.decision_table()
    if dt is None:
        return _said(None, (), stale.decision_table_problem())
    recs = [(p, dt.read_record(str(p))) for p in paths]
    last = last_link(dt, recs)
    if last:
        rw = [p for p, r in recs if dt.is_reword(r)]
        # the base pass is the grounds' own base rows' (one link), else found from R's record
        near = {str(Path(p).resolve().parent) for p, r in recs if not dt.is_reword(r)}
        return _reword(dt, st, rid, last[0], near.pop() if len(rw) == len(near) == 1 else None)
    by = {str(r.get("run") or Path(p).stem).upper()[:1]: p for p, r in recs}
    if len(recs) != 2:
        return _said(None, (), "it decides two runs of one pass, %d %s given: it needs the record "
                     "of the pass's other run" % (len(recs), "is" if len(recs) == 1 else "are"))
    if set(by) != {"A", "B"} or len({Path(p).resolve().parent for p, _r in recs}) != 1:
        return _said(None, (), "they are not run A and run B of one pass (%s): it needs both runs "
                     "of the pass that reviewed the current statement" % ", ".join(
                         "/".join(Path(p).parts[-2:]) for p, _r in recs))
    return _pair(dt, st, rid, by["A"], by["B"], key, ruling)


def _inputs(v):
    return [v] if isinstance(v, str) else list(v or ())


def grounds_problems(st, rid, status, grounds, resolve, key=None):
    """:func:`problems` for the ``grounds`` of a change to ``status``: their rows' records,
    found by ``resolve``. [] for grounds that are no proof review (``core.grounds`` reports a
    row without a record)."""
    g = grounds or {}
    if g.get("basis") != "proof" or status not in PROVED:
        return []
    return problems(st, rid, status, _inputs(g.get("modulo")),
                    [resolve(str(r.get("ref") or "").strip()) for r in g.get("verdicts") or ()],
                    key, ruling=g.get("ruling"), established=_inputs(g.get("established")))


def lost(x, ns, home, modulo, established=()):
    """Why input ``x`` of the runs is lost by grounds with ``modulo`` (None when it is not): it
    is neither named there, in any spelling, nor established now, nor a citation the grounds'
    ``established`` names and its card carries. A record that replaced it stands for it, in the
    modulo or as established, only with the same statement (``discharge.same_statement``)."""
    have = {_dis.input_key(m, ns, home) for m in modulo}
    k = _dis.input_key(x, ns, home)
    if k in have:
        return None
    new = _dis.successor(x, ns, home)
    if new and not _dis.same_statement(x, new, ns, home):
        return ("%s was replaced by %s, which is not shown to have the statement the runs relied on: it "
                "needs a reword pass, or a new review, that names %s" % (x, new, new))
    if new and _dis.input_key(new, ns, home) in have:
        return None
    now = _dis.established_now(new or x, ns, home)
    if now["established"]:
        return None
    why = now["why"] or "%s is not established" % (new or x)
    if now["why"].endswith("does not resolve (missing)"):
        why += (": if it was renamed, its record must say so (aliases); if it was replaced by "
                "another statement, it needs a reword pass or a new review")
    bad = _dis.refuted_input(new or x, ns, home)
    if bad:
        why = bad["why"]
    if new:
        why = "%s is replaced by %s: %s" % (x, new, why)
    if k in {_dis.input_key(e, ns, home) for e in established}:
        ok, said = _dis.checked_by_hand(x, home)
        if ok:
            return None
        why += "; grounds.established names it, but %s" % said
    elif k[0] == "bib" and _dis.checked_by_hand(x, home)[0]:
        why += ("; %s: when that is the result the runs cite, name the input in "
                "grounds.established" % _dis.checked_by_hand(x, home)[1])
    return why


def advice(why):
    """What a refusal adds to :func:`lost`'s reason: to name the input, unless it was replaced
    or is refuted (then no grounds may name it, and the reason says what can be done)."""
    return "" if " was replaced by " in why or _dis.REFUTED_INPUT in why \
        else " (add it to grounds.modulo)"


def ruled_out(st, rid, key, grounds, resolve):
    """The inputs of the runs that the ruling the grounds name leaves out for item ``key``:
    empty without a ruling that applies."""
    g = grounds or {}
    if not g.get("ruling"):
        return []
    try:
        dt = stale.decision_table()
        paths = [resolve(str(r.get("ref") or "").strip()) for r in g.get("verdicts") or ()]
        got = reading(st, rid, paths, key, g["ruling"])
        res = decide_pair(dt, st, rid, paths[0], paths[1], dt.registry_established)
        o = _options((res.get("items") or {}).get(key) or res)
    except Exception:                   # noqa: BLE001 -- grounds_problems says why
        return []
    return [x for x in o["union"] if x not in got["modulo"]] if got["status"] and o else []


def problems(st, rid, status, modulo, paths, key=None, ruling=None, established=()):
    """Why the table does not carry the record (or item ``key``) to ``status`` with the
    grounds' ``modulo`` on the records ``paths``; [] when it does, or when ``status`` is not
    ``proved`` / ``proved-modulo``. ``ruling``: the human's ruling on the pass's lists;
    ``established``: citations the concluder checked against a card (:func:`lost`)."""
    if status not in PROVED:
        return []
    what = "item %s" % key if key else "the claim"
    try:
        got = reading(st, rid, paths, key, ruling)
    except Exception as exc:            # noqa: BLE001 -- said as the refusal
        return ["the decision table cannot decide these runs (%s)" % exc]
    if got["status"] is None:
        return ["the decision table proposes no status for %s on these runs: %s"
                % (what, got["why"])]
    out = []
    for x in got["modulo"]:
        why = lost(x, st.ns, st.home, modulo or (), established)
        if why:
            out.append("the runs%s confirm %s modulo %s, which the grounds' modulo does not name: "
                       "%s%s" % (" (as ruled)" if ruling else "", what, x, why,
                                 advice(why)))
    return out
