"""Statement drift after a review (#109 part 1; the human's ruling of 2026-11-20).

A ``proved`` / ``proved-modulo`` claim is **stale** when its current statement hash (the
one ``py -m registry statement <ns:id>`` prints and ``claims_set_status`` compares)
is the hash of **no verified version** on record (the human's ruling of 2026-12-02: "it
might be a diff from any verified version"): not of any positive review pass of its own,
nor of a positive pass or a human attestation with a ``statement_hash`` that its
record's evidence cites (:func:`evidence_verified`). A hash stored before the hash
ignored notes, comments, labels and the environment's name (``model.statement_hash_of``)
matches through ``model.statement_hash_forms``, or, for a paper statement, through the
text it was taken of, read from git (``Store.verified_texts``, ``core.history``). Its
**last positive review pass** -- the reword base, and the pass the warning names -- is
the newest (:func:`pass_order`: by date, then by run time within a day) pass folder
under the library's ``reviews/<ns>/<id-slug>/`` that is closed by a ``decision.md`` (not
``abandoned.md``) and that the Expert's own decision table
(``expert/scripts/decision_table.py``) gives ``confirmed`` or ``confirmed-modulo``:

* a blind (or amend) pass: ``decide`` on the latest record of runs A and B (so the
  primary-model rule and differing modulo lists count as the table counts them). When
  the table gives ``settle-dependencies`` the settlement decides: the pass's settler
  record (``S.json``, or the JSON block of ``S.md``) checked and applied by
  ``settle_deps.py`` (``confirmed-settled``), else, with no such record (the passes
  settled before it existed, T-1461), the outcome ``decision.md`` records
  (``confirmed`` / ``confirmed-modulo``). The passes of :data:`TABLED_PER_ITEM`, a fixed
  list, stay positive although the table now gives them ``invalid-amend`` (#182);
* a reword pass: ``decide`` on its latest ``R`` record (``mode: reword``) with its base
  pass's records; when the table gives ``invalid-base`` because the base was settled,
  the reword pass stands if its base pass is positive by the rule above, run R is
  ``CONFIRMED`` within a reword scope and ``decision.md`` records a confirmed outcome.

Otherwise ``decision.md``'s wording is not read. The latest record of a run letter is the one with
the greatest ``run_id``: a relaunch lands as ``A-2.md`` and the like (``land_verdict.py``),
and it is the run the pass kept. Without the decision table (an Expert plugin not beside
this one) nothing is flagged.

The reword ticket is filed only for a base pass the reword route accepts:
``reviews.base_decision`` (``base_records`` + ``decide`` on the base pass's ``A.md`` and
``B.md``, or on a reword base's ``R.md`` and its chain back to the blind root, never a
relaunch file) must give ``confirmed`` / ``confirmed-modulo``; otherwise the claim is
held and the reason says so.

What follows from it:

* ``check`` warns on every stale claim (a warning: ``--strict`` fails on it);
* the generated views show its status as ``proved (stale)`` / ``proved-modulo (stale)``
  (display only: the stored status is unchanged, and the claim-keeper's own hash checks
  are unchanged);
* ``registry.py stale [--ns NS] [--section S] [--file-reword]`` lists them grouped by
  section and files one reword verify ticket per claim, titled
  ``Verify <claim> (reword of <base pass>)`` (the title the inbox passes to ``verify.js``
  as ``mode: reword``, #85). The base pass is the last positive pass itself, blind or
  reword (#127, the human's ruling of 2026-11-27: a reword has the previous confirmed
  statement as reference; a reword base's chain ends in a CONFIRMED x2 blind pass).

A stale claim is **held** (listed, never filed) when a later closed pass already
reviewed the current statement without a positive outcome (it needs the human or a
repair, not a reword), when a pass on it is still open, or when its base pass name is
not one the inbox reads. The base pass is always one of the claim's own passes, so the
title route needs no ``base_subject`` (a renamed record's earlier passes are reached
through the chain). Nothing here reads the board; the command line does.

A ``proved`` / ``proved-modulo`` claim that has review passes but **no positive one** is
reported too (kind ``unreviewed``): ``check`` warns "proved without a positive review
pass on record" and ``stale`` lists it as held; the views do not mark it.

The Expert's ``decision_table.py`` and ``settle_deps.py`` are loaded by file path from
``<academy repo>/expert/scripts`` (:data:`DT_PATH`) under private module names, so no
other module of that name on ``sys.path`` stands in for them. When the table is missing,
``check`` and ``stale`` say so (:func:`decision_table_problem`).
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
from pathlib import Path

from . import workspace
from .model import statement_hash_of

POSITIVE_STATUSES = ("proved", "proved-modulo")
OPEN_DIR = ".open"
CLOSERS = ("decision.md", "abandoned.md")
#: a run record: ``A.md``, a relaunch ``A-2.md``, ``R-rv-....md`` (land_verdict.py)
RE_RUN_FILE = re.compile(r"^([A-Z])(?:-[A-Za-z0-9._-]+)?\.md$")
#: the base pass names the inbox reads from a title (inbox.js, #85)
RE_BASE_PASS = re.compile(r"^\d{4}-\d{2}-\d{2}(?:-[A-Za-z0-9][A-Za-z0-9._-]*)?$")



def slug_id(cid):
    """A registry id as one path segment, as the Expert's ``_expert.slug_id``."""
    s = "".join(c if (c.isalnum() or c in "-_.") else "-" for c in str(cid))
    while "--" in s:
        s = s.replace("--", "-")
    return s.strip("-.") or "item"


_DT = {}
#: the Expert plugin's decision table, beside this plugin
DT_PATH = Path(__file__).resolve().parents[3] / "expert" / "scripts" / "decision_table.py"


def _load(key, path, name):
    if key not in _DT:
        mod = None
        path = Path(path)
        if path.is_file():
            here = str(path.parent)
            if here not in sys.path:
                sys.path.insert(0, here)        # its own imports (_academy)
            try:
                spec = importlib.util.spec_from_file_location(name, str(path))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
            except Exception:   # noqa: BLE001 -- unusable: decision_table_problem says so
                mod = None
        _DT[key] = mod
    return _DT[key]


def decision_table():
    """The Expert plugin's ``decision_table`` module (:data:`DT_PATH`), loaded by path
    under a private name, or None when it is not there or does not load."""
    return _load("dt", DT_PATH, "_academy_stale_decision_table")


def settle_deps():
    """The Expert plugin's ``settle_deps`` module (beside :data:`DT_PATH`), or None."""
    return _load("sd", Path(DT_PATH).parent / "settle_deps.py", "_academy_stale_settle_deps")


def decision_table_problem():
    """'' when the decision table loads, else the one line ``check`` and ``stale`` say."""
    if decision_table() is not None:
        return ""
    return ("the statement-drift check did not run: the Expert's decision table %s %s"
            % (Path(DT_PATH).as_posix(), "does not load" if Path(DT_PATH).is_file()
               else "is missing (expected at <academy repo>/expert/scripts/decision_table.py)"))


def expert_instance():
    """The first Expert instance of the workspace (sorted by name), or None."""
    names = sorted(workspace.instances_of_role("expert"))
    return names[0] if names else None


def reviews_root(repo=None):
    """The library's ``reviews/`` folder as seen from ``repo`` (the Expert home's
    ``paths.reviews``), or None when the workspace names no Expert or its home is not
    here (a lab clone on a server)."""
    inst = expert_instance()
    home = workspace.instance_home(inst, repo) if inst else None
    if home is None:
        return None
    rel = (((workspace.read_config(home) or {}).get("paths") or {}).get("reviews")
           or "reviews")
    if isinstance(rel, list):
        rel = rel[0]
    root = Path(home) / rel
    return root if root.is_dir() else None


def is_registered_home(ns, home):
    """Whether ``home`` is the workspace's home of ``ns`` or a worktree of it (its
    directory name is the home's, or that name and a ``-suffix``). The library's passes
    are about that home's records: a copy elsewhere (a temp dir with the same ``ns``) is
    never compared against them."""
    if home is None:
        return False
    return workspace.registered(home) == ns or workspace._by_name(home)[0] == ns


def subject_dir(root, qid):
    ns, _, cid = str(qid).partition(":")
    return Path(root) / ns / slug_id(cid)


#: a memo of pass reads, live only during one :func:`find` (passes do not change then)
_MEMO = None


def _memo(kind, d, fn):
    if _MEMO is None:
        return fn()
    key = (kind, str(d))
    if key not in _MEMO:
        _MEMO[key] = fn()
    return _MEMO[key]


def latest_records(d):
    """{run letter: (path, record fields)} of the pass folder ``d``: per letter (the
    record's ``run``, else the file's), the record with the greatest ``run_id``."""
    return _memo("latest", d, lambda: _latest_records(d))


def _latest_records(d):
    dt = decision_table()
    out = {}
    for n in sorted(os.listdir(d)):
        m = RE_RUN_FILE.match(n)
        if not m:
            continue
        try:
            rec = dt.read_record(str(d / n))
        except (OSError, ValueError):
            continue
        if not rec.get("verdict"):
            continue
        letter = (rec.get("run") or m.group(1)).strip().upper()[:1] or m.group(1)
        key = (rec.get("run_id") or "", n)
        if letter not in out or key > out[letter][0]:
            out[letter] = (key, d / n, rec)
    return {k: (v[1], v[2]) for k, v in out.items()}


def _outcome(res):
    return str((res or {}).get("outcome") or "")


_WORDS = ("confirmed-settled", "confirmed-modulo", "confirmed", "settle-dependencies",
          "disagreement", "single-negative", "disproved", "degraded", "invalid-base",
          "invalid-pair", "invalid-amend", "incomplete", "awaiting-amendment", "awaiting-b",
          "full-pass-needed", "reword-gap", "no-change", "new-pass-after-amendment")
#: the outcome a decision.md records, in its spellings ("- outcome: `confirmed`",
#: "Outcome (decision_table.py): confirmed-modulo", "## Outcome" then "`confirmed`;"); never
#: the tail of another field's name, e.g. ``base_outcome: `confirmed``` (review of 18a47db)
RE_RECORDED = re.compile(r"(?<![A-Za-z_])outcome\W{0,6}(?:\(decision_table\.py[^)\n]*\)\W{0,4})?\s*`?(%s)\b"
                         % "|".join(re.escape(w) for w in _WORDS), re.I)


def recorded_outcome(d):
    """The last outcome word the pass's decision.md records ('' when none or no file)."""
    try:
        text = (Path(d) / "decision.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    found = [m.group(1).lower() for m in RE_RECORDED.finditer(text)]
    return found[-1] if found else ""


def recorded_confirmed(d):
    """Whether the pass's decision.md records a confirmed outcome (any of its outcome
    lines says ``confirmed``, ``confirmed-modulo`` or ``confirmed-settled``)."""
    try:
        text = (Path(d) / "decision.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return any(m.group(1).lower().startswith("confirmed") for m in RE_RECORDED.finditer(text))


def _settler_record(d):
    """The pass's settler record (S.json, or the first JSON block of S.md), or None."""
    p = Path(d) / "S.json"
    try:
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8"))
        md = Path(d) / "S.md"
        if md.is_file():
            m = re.search(r"```json\s*\n(.*?)\n```", md.read_text(encoding="utf-8"), re.S)
            if m:
                return json.loads(m.group(1))
    except (OSError, ValueError):
        return {}
    return None


def settled(d, table):
    """Whether a ``settle-dependencies`` pass was settled to a confirmed outcome: its
    settler record, checked and applied by ``settle_deps.py``, decides; without one, the
    outcome decision.md records."""
    if _settler_record(d) is None:
        return recorded_confirmed(d)
    return settlement(d, table) is not None


def settlement(d, table):
    """``{"modulo": the settled inputs}`` of a ``settle-dependencies`` pass whose settler
    record, checked and applied by ``settle_deps.py``, settles it; None when it has none, or
    one that does not. A pass settled before those records existed has only its decision.md:
    its modulo is then every input either run names."""
    rec = _settler_record(d)
    if rec is None:
        return {"modulo": list(table.get("modulo") or []) + [
            str(x.get("input")) for x in table.get("differing_inputs") or ()]} \
            if recorded_confirmed(d) else None
    sd = settle_deps()
    if sd is None or not isinstance(rec, dict) or sd.check(rec, table):
        return None
    out = sd.apply(rec, table)
    return {"modulo": list(out.get("modulo") or [])} \
        if _outcome(out).startswith("confirmed") else None


#: The recorded passes (``<ns>/<id-slug>/<pass>`` under the library's ``reviews/``) that the
#: decision table confirmed when they were concluded and gives ``invalid-amend`` since #182:
#: a structured run A (``items:``), CONFIRMED with a suggested dependency, was decided per
#: item, so B ran blind on the unamended proof and the pair came out confirmed. The statuses
#: resting on them were set then, so the repaired table does not un-review those claims.
#: The list is closed: a pass made after the repair is never added, and one not listed is
#: decided by the table alone, whatever its decision.md says. The human may strike an entry
#: (its claim is then reported as proved without a positive review); for T-2782 that is the
#: question of packet P-0748, D1.
TABLED_PER_ITEM = frozenset((
    "flat/FND-78/2026-12-11-T-2229",
    "paper/cor-descend-dihedral/2026-12-13-T-2314",
    "paper/cor-relative-marking-compatible/2026-12-24-T-2612",
    "paper/lem-dihedral-structure-group/2026-12-04-1424",
    "paper/lem-quotient-flat-structure/2026-12-13-T-1809",
    "paper/prop-descend-flat/2026-12-12-T-2313",
    "paper/prop-garage-stabilisers/2026-12-18-T-2494",
    "paper/prop-polygon-determined/2026-12-04-1454",
    "paper/prop-unfolding-compact-iff/2026-12-16-T-2451",
    "paper/rmk-dihedral-unfolding/2026-12-14-T-1900",
    "paper/thm-torus-periodic-points/2026-12-26-T-2782",
    "s1/GEO-130/2026-12-24-T-2692",
    "s1/GEO-137/2026-12-26-T-2740",
))


def tabled_per_item(d, a, b):
    """Whether the ``invalid-amend`` pass ``d`` is one of :data:`TABLED_PER_ITEM` and still a
    pair: structured runs, both CONFIRMED, B blind, one statement hash, two run ids (the
    amend table stops before those checks), and a confirmed outcome in decision.md. Such a
    pass is still no reword base (:func:`reword_base_refusal`)."""
    return "/".join(Path(d).parts[-3:]) in TABLED_PER_ITEM \
        and bool(a.get("items")) and a.get("verdict") == b.get("verdict") == "CONFIRMED" \
        and str(b.get("mode") or "") != "amend" \
        and bool(a.get("statement_hash")) and a.get("statement_hash") == b.get("statement_hash") \
        and bool(a.get("run_id")) and bool(b.get("run_id")) and a["run_id"] != b["run_id"] \
        and recorded_confirmed(d)


def read_pass(d):
    """What the pass folder ``d`` says: ``{"pass", "decided", "abandoned", "hashes",
    "outcome"}`` (``hashes``: the statement hashes of its latest records; ``outcome``: the
    outcome its decision.md records, ``recorded_outcome``)."""
    d = Path(d)
    info = {"pass": d.name, "decided": (d / "decision.md").is_file(),
            "abandoned": (d / "abandoned.md").is_file(), "hashes": set(),
            "outcome": recorded_outcome(d)}
    if d.is_dir() and decision_table() is not None:
        info["hashes"] = {r.get("statement_hash") for _p, r in latest_records(d).values()
                          if r.get("statement_hash")}
    return info


def positive(d):
    """``{"hash", "hashes", "mode", "base_pass", "base_subject"}`` when the decision table
    gives the closed pass ``d`` ``confirmed`` / ``confirmed-modulo``, else None."""
    out = _memo("positive", d, lambda: _positive(Path(d)))
    return dict(out) if out is not None else None


def _positive(d):
    dt = decision_table()
    if dt is None or not (d / "decision.md").is_file() or (d / "abandoned.md").is_file():
        return None
    recs = latest_records(d)
    try:
        r = recs.get("R")
        if r is not None and dt.is_reword(r[1]):
            rec = r[1]
            ba, bb, notes = dt.base_records(str(r[0]), rec.get("base_pass"), None,
                                            rec.get("base_subject") or None)
            res = dt.decide(rec, None, base=(ba, bb), base_notes=notes)
            ok = _outcome(res).startswith("confirmed")
            if not ok and _outcome(res) == "invalid-base" and rec.get("base_pass"):
                # a settled base (a reword over a settle-dependencies pass): the table does not
                # read settlements, so the base is judged here
                bs = str(rec.get("base_subject") or "").strip()
                base_dir = (d.parent.parent.parent / bs.split(":", 1)[0] /
                            slug_id(bs.split(":", 1)[1]) if ":" in bs else d.parent) \
                    / str(rec["base_pass"]).strip()
                ok = (positive(base_dir) is not None and rec.get("verdict") == "CONFIRMED"
                      and bool(rec.get("reword_scope")) and recorded_confirmed(d))
            if not ok or not rec.get("statement_hash"):
                return None
            return {"hash": rec["statement_hash"], "hashes": {rec["statement_hash"]},
                    "mode": "reword", "base_pass": str(rec.get("base_pass") or "").strip(),
                    "base_subject": str(rec.get("base_subject") or "").strip()}
        a, b = (recs.get(k, (None, None))[1] for k in ("A", "B"))
        if a is None or b is None:
            return None
        res = dt.decide(a, b)
        if not (_outcome(res).startswith("confirmed") or
                _outcome(res) == "settle-dependencies" and settled(d, res) or
                _outcome(res) == "invalid-amend" and tabled_per_item(d, a, b)):
            return None
    except Exception:               # noqa: BLE001 -- an unreadable pass is not positive
        return None
    hashes = {rr.get("statement_hash") for k, (_p, rr) in recs.items()
              if k in ("A", "B") and rr.get("statement_hash")}
    if not hashes:
        return None
    return {"hash": "/".join(sorted(hashes)), "hashes": hashes, "mode": "blind",
            "base_pass": d.name, "base_subject": ""}


#: how a history row names the ruling a status was set on (``grounds.summary``; the notebook
#: profile's ``set-status --ruling``). A row on one item says nothing of the whole record
_RE_RULED = re.compile(r"\breview \(CONFIRMED ([^\s,();]+), CONFIRMED ([^\s,();]+)\) on ruling T-\d{4,}\b")
_RE_RULED_REF = re.compile(r"\(verdict (\S+) on ruling T-\d{4,}\b")


def ruled(rec, d):
    """What :func:`positive` gives, with ``pass``, for a closed pass ``d`` that the decision
    table leaves to the human (A and B CONFIRMED on one hash, their lists differing) and on
    whose ruling the record ``rec`` got its status, by its history; else None (#203). The pass
    itself stays not positive: no reword base, and no ground without that ruling."""
    d, dt = Path(d), decision_table()
    rows = (rec.fields if isinstance(rec.fields, dict) else {}).get("history")
    if dt is None or not isinstance(rows, list) or not (d / "decision.md").is_file() \
            or (d / "abandoned.md").is_file():
        return None
    recs = latest_records(d)
    a, b = (recs.get(k, (None, None))[1] for k in ("A", "B"))
    if a is None or b is None or not a.get("statement_hash"):
        return None
    runs, here = (a.get("run_id"), b.get("run_id")), "/".join(d.parts[-3:]) + "/"
    for row in rows:
        cells = [c.strip() for c in str(row).split("|", 2)]
        if len(cells) < 3 or cells[1] not in POSITIVE_STATUSES or cells[2].startswith("item "):
            continue
        m, ref = _RE_RULED.search(cells[2]), _RE_RULED_REF.search(cells[2])
        if m and m.groups() == runs or ref and ("/" + ref.group(1).rsplit("/", 1)[0] + "/").endswith("/" + here):
            break
    else:
        return None
    try:
        res = dt.decide(a, b)
    except Exception:               # noqa: BLE001 -- an unreadable pass is not ruled on
        return None
    if not (_outcome(res) == "disagreement" and res.get("modulo_options")
            or _outcome(res) == "settle-dependencies"):
        return None
    return {"hash": a["statement_hash"], "hashes": {a["statement_hash"]}, "mode": "blind",
            "base_pass": d.name, "base_subject": "", "pass": d.name}


def reword_base_refusal(root, subject, base_pass):
    """Why the reword route would refuse ``base_pass`` of ``subject`` as its base ('' when
    it accepts it): the check of ``reviews.base_decision``, on the base pass's ``A.md``
    and ``B.md``, or (#127) on a reword base's ``R.md`` with its chain."""
    dt = decision_table()
    d = subject_dir(root, subject) / base_pass
    try:
        a, b, notes = dt.base_records(None, base_pass, str(d))
        if dt.is_link(a, b):
            sub = a.get("_base") or (None, None, [])
            res = dt.decide(a, None, base=sub[:2], base_notes=sub[2])
            out = _outcome(res)
            return "" if out.startswith("confirmed") else \
                "the decision table gives %s on its R.md and its chain (%s)" % (
                    out or "no outcome", "; ".join(res.get("anomalies") or []) or
                    res.get("summary") or "no reason")
        if a is None or b is None:
            return "; ".join(notes) or "its runs A and B are missing"
        out = _outcome(dt.decide(a, b))
    except Exception as exc:        # noqa: BLE001 -- said as the refusal
        return "its records cannot be read (%s)" % exc
    return "" if out.startswith("confirmed") else \
        "the decision table gives %s on its A.md and B.md" % (out or "no outcome")


RE_RUN_TIME = re.compile(r"(\d{8})-(\d{6})")


def run_time(rec):
    """``YYYYMMDDHHMMSS`` of a run record's ``run_id`` (``rv-20261119-173107-...``), or ''."""
    m = RE_RUN_TIME.search(str((rec or {}).get("run_id") or ""))
    return m.group(1) + m.group(2) if m else ""


def pass_order(d):
    """The sort key of a pass folder: its name's date, then the latest ``run_id`` time of
    its runs (two passes of one day are ordered by when they ran: ``2026-11-19-T-1690``
    ran before ``2026-11-19-T-1488``), a pass with no timed run last in its day, then
    its name."""
    d = Path(d)
    t = ""
    if d.is_dir() and decision_table() is not None:
        t = max((run_time(r) for _p, r in latest_records(d).values()), default="")
    return (d.name[:10], t or "~", d.name)


def passes(root, qid):
    """``read_pass`` of every pass of ``qid``, oldest first (:func:`pass_order`: by date,
    then by run time within a day), the open ones noted only in ``.open/`` included."""
    d = subject_dir(root, qid)
    if not d.is_dir():
        return []
    names = {n for n in os.listdir(d) if n[:1] not in ("_", ".") and (d / n).is_dir()}
    if (d / OPEN_DIR).is_dir():
        names.update(os.listdir(d / OPEN_DIR))
    days = {}
    for n in names:
        days.setdefault(n[:10], []).append(n)
    # the runs are read only to order the passes of one day
    return sorted((d / n for n in names),
                  key=lambda p: pass_order(p) if len(days[p.name[:10]]) > 1
                  else (p.name[:10], "", p.name))


#: ``file:<instance>/<path>`` (docs/protocol.md, ref forms)
RE_INSTANCE_FILE = re.compile(r"^file:([a-z]+@[a-z0-9][a-z0-9-]*)/(.+)$")


def _ref_path(ref, home):
    m = RE_INSTANCE_FILE.match(str(ref or "").strip())
    if m:
        h = workspace.instance_home(m.group(1), home)
        return None if h is None else Path(h) / m.group(2).split("#")[0]
    ref = str(ref or "").strip()
    if not ref or ref.startswith(("http://", "https://")) or home is None:
        return None
    p = Path(home) / ref.split("#")[0]
    return p


def _front(path):
    """The top-level ``key: value`` scalars of a file's frontmatter ({} when none)."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    lines = text.lstrip("\ufeff").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out = {}
    for ln in lines[1:]:
        if ln.strip() == "---":
            break
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*?)\s*$", ln)
        if m:
            out[m.group(1)] = m.group(2).strip("\"'")
    return out


def first_run(d):
    """The earliest ``run_id`` time of a pass's runs (``YYYYMMDDHHMMSS``), or '': when the
    statement was first presented to it."""
    d = Path(d)
    if not d.is_dir() or decision_table() is None:
        return ""
    times = [t for t in (run_time(r) for _p, r in latest_records(d).values()) if t]
    return min(times) if times else ""


def _when(key):
    """A :func:`pass_order` key as one sortable string: the run time, else the date."""
    return key[1] if key[1] != "~" else key[0].replace("-", "")


def evidence_verified(rec, home, own=None):
    """The verified versions a record's evidence cites (2026-12-02): each row whose
    reference is a run record (``A.md``, ``B.md``, ``R.md``, a relaunch) of a pass the
    decision table gives positive (:func:`positive`; a renamed record's pass under its
    old id included), or a human attestation (``kind: attestation``) carrying a
    ``statement_hash``. ``[{"hash", "pass", "subject", "time", "source"}]``. ``own``: the
    record's own pass folder, whose runs are its passes' (skipped here)."""
    dt = decision_table()
    fields = rec.fields if isinstance(rec.fields, dict) else {}
    rows = fields.get("evidence")
    if dt is None or not isinstance(rows, list):
        return []
    out, seen = [], set()
    for row in rows:
        cells = [c.strip() for c in str(row).split("|")]
        if len(cells) < 2:
            continue
        p = _ref_path(cells[1], home)
        if p is None or p in seen or not p.is_file():
            continue
        seen.add(p)
        if own is not None and RE_RUN_FILE.match(p.name) and \
                os.path.normcase(str(p.parent.parent)) == os.path.normcase(str(own)):
            continue
        head = _front(p)
        if head.get("kind", "").lower() == "attestation":
            h = head.get("statement_hash", "")
            if h:
                date = (head.get("date") or p.stem)[:10]
                out.append({"hash": h, "pass": p.stem, "subject": head.get("subject", ""),
                            "time": (date, date.replace("-", "") + "235959", p.stem),
                            "source": "attestation", "first_run": ""})
            continue
        try:
            r = dt.read_record(str(p))
        except (OSError, ValueError):
            continue
        h = str((r or {}).get("statement_hash") or "").strip()
        if not h:
            continue
        if not RE_RUN_FILE.match(p.name) or positive(p.parent) is None:
            continue
        out.append({"hash": h, "pass": p.parent.name, "subject": str(r.get("subject") or ""),
                    "time": pass_order(p.parent), "source": "evidence",
                    "first_run": first_run(p.parent)})
    return out


def label(status):
    """How a view shows a stale claim's status."""
    return "%s (stale)" % status


def standing(store, root, rec):
    """The items of the structured record ``rec`` that a pass confirms as they stand by the
    hashes of its ``items.json`` (#200: ``core.itemread.unconfirmed``), although the statement
    around them changed; [] for a record without items."""
    from . import itemread              # late: it imports this module
    s = store.structure(rec.id)
    if not s or not any((p / itemread.ITEMS_FILE).is_file() for p in passes(root, rec.qid)):
        return []
    return [k for k in s["items"]
            if itemread.unconfirmed(store, rec, k, root, recorded=True) is None]


def _newest_negative(ps):
    """Whether the newest pass of ``ps`` speaks against its statement: not positive, with a run
    (the reword run too) whose verdict is not CONFIRMED. An abandoned pass says nothing, nor
    does an open one whose runs confirm: the pass before it is asked."""
    for p in reversed(ps):
        if not p.is_dir() or (p / "abandoned.md").is_file():
            continue
        if positive(p) is None and any(r.get("verdict") != "CONFIRMED"
                                       for _p, r in latest_records(p).values()):
            return True
        if (p / "decision.md").is_file():
            return False
    return False


def find(store, root, only=None):
    """The stale claims of ``store`` (a ``model.Store``) against the reviews under
    ``root`` (None: none), sorted by section then id. ``only``: record ids to look at.
    Each is ``{"kind", "qid", "id", "status", "title", "file", "section", "hash", "pass",
    "pass_hash", "mode", "base_pass", "base_subject", "hold", "verified", "standing"}``, ``kind``
    ``stale`` or ``unreviewed`` (passes on record, none positive and none on whose ruling the
    human's answer set the status, :func:`ruled`); ``hold`` says why no
    reword ticket may be filed for it ('' when one may). Nothing for a store whose home
    is not the namespace's registered home (``is_registered_home``).

    A claim is not stale when its statement is **any verified version** on record (the
    human's ruling of 2026-12-02): its current hash, in any of its forms
    (``model.statement_hash_forms``: a hash stored before notes, comments, labels and the
    environment's name stopped counting), is the hash of any positive pass of its own,
    of a positive pass its evidence cites or of an attestation with a hash
    (:func:`evidence_verified`); or, for a paper statement, the text a verified hash was
    taken of (read from git, ``Store.verified_texts``) hashes as the statement now.
    Nor is a structured record each of whose items a pass confirms as it stands, by the hashes
    of its ``items.json`` (:func:`standing`, #200), unless its newest pass is negative
    (:func:`_newest_negative`); of a stale one, ``standing`` lists the items that do.
    ``verified``: those versions, newest first (``{"hash", "pass", "subject", "time",
    "source", "first_run"}``; ``first_run`` the pass's earliest run time); ``pass`` is the newest positive pass of its own (:func:`pass_order`),
    the reword base."""
    if root is None or decision_table() is None or \
            not is_registered_home(store.ns, store.home):
        return []
    global _MEMO
    outer, _MEMO = _MEMO, (_MEMO if _MEMO is not None else {})
    try:
        return _find(store, root, only)
    finally:
        _MEMO = outer


def _find(store, root, only):
    out, todo = [], []
    for rid in sorted(store.records):
        if only is not None and rid not in only:
            continue
        rec = store.records[rid]
        if rec.status not in POSITIVE_STATUSES:
            continue
        forms = store.statement_hash_forms(rid)
        if not forms:
            continue
        ps = passes(root, rec.qid)
        # newest first: a positive pass on the statement as it stands ends the look
        if any(v is not None and set(forms) & v["hashes"]
               for v in (positive(p) or ruled(rec, p) for p in reversed(ps))):
            continue
        pos = [(k, v) for k, v in ((k, positive(p) or ruled(rec, p)) for k, p in enumerate(ps))
               if v is not None]
        verified = [{"hash": h, "pass": ps[k].name, "subject": "", "time": pass_order(ps[k]),
                     "source": "pass", "first_run": first_run(ps[k])}
                    for k, v in pos for h in sorted(v["hashes"])]
        verified += evidence_verified(rec, store.home, subject_dir(root, rec.qid))
        verified.sort(key=lambda v: v["time"], reverse=True)
        fields = rec.fields if isinstance(rec.fields, dict) else {}
        where = fields.get("where") if isinstance(fields.get("where"), str) else ""
        base_item = {"qid": rec.qid, "id": rid, "status": rec.status, "title": rec.title,
                     "file": rec.file, "section": where or "(no section)"}
        if set(forms) & {v["hash"] for v in verified}:
            continue
        items = standing(store, root, rec)
        base_item["standing"] = items
        whole = bool(items) and set(items) == set(store.structure(rid)["items"]) \
            and not _newest_negative(ps)
        if not pos:
            if ps and not whole:
                out.append(dict(base_item, **{
                    "kind": "unreviewed", "hash": "", "pass": "", "pass_hash": "",
                    "mode": "", "base_pass": "", "base_subject": "", "verified": [],
                    "hold": "%s without a positive review pass on record (%d pass(es), "
                            "the last %s): the status rests on no confirmed pass; the "
                            "human decides (a blind verify)"
                            % (rec.status, len(ps), ps[-1].name)}))
            continue
        if not whole:
            todo.append((rid, rec, ps, pos, verified, forms, base_item))
    # a hash stored on the text before the rule changed: the texts, read once for all
    texts = store.verified_texts({rid: {v["hash"] for v in verified}
                                  for rid, _r, _p, _o, verified, _f, _b in todo}) \
        if todo else {}
    for rid, rec, ps, pos, verified, forms, base_item in todo:
        got = texts.get(rid) or {}
        if any(statement_hash_of(t["text"]) == forms[0] for t in got.values()):
            continue
        h = forms[0]
        k, last = pos[-1]
        last = dict(last, **{"pass": ps[k].name})
        hold = []
        # #127: the next reword stands on the last positive pass itself, blind or reword
        base = last["pass"]
        for p in map(read_pass, ps[k + 1:]):
            if p["abandoned"]:
                continue
            on_now = bool(set(forms) & p["hashes"])
            if not p["decided"]:
                hold.append("the pass %s is still open" % p["pass"])
            elif on_now and p["outcome"] == "reword-gap":
                # #147 (the human's ruling, 2026-11-28): a gap in a reword review is
                # repaired, then reworded on the last confirmed pass, even if the proof was
                # rewritten
                hold.append("the later reword pass %s found a gap in the current statement "
                            "(reword-gap): its repair goes to the producer first; once the "
                            "repair lands (the statement or the proof changed), the next pass "
                            "is a reword against %s (#147)" % (p["pass"], base))
            elif on_now:
                hold.append("the later pass %s reviewed the current statement and is not "
                            "positive: the human decides (a repair or a blind pass), not "
                            "a reword" % p["pass"])
        if not RE_BASE_PASS.match(base):
            hold.append("the base pass %r is no name the inbox reads as a reword base: "
                        "file a blind verify" % base)
        else:
            why = reword_base_refusal(root, rec.qid, base)
            if why:
                hold.append("the reword route (reviews.base_decision) would refuse the base "
                            "pass %s: %s; a blind verify instead" % (base, why))
        out.append(dict(base_item, **{
            "kind": "stale", "hash": h, "pass": last["pass"], "pass_hash": last["hash"],
            "mode": last["mode"], "base_pass": base, "base_subject": "",
            "hold": "; ".join(hold),
            "verified": [dict(v, time=_when(v["time"])) for v in verified]}))
    out.sort(key=lambda i: (i["section"], i["qid"]))
    return out


def warning(item):
    """The ``check`` warning for a stale or unreviewed claim (the path is the
    caller's)."""
    if item.get("kind") == "unreviewed":
        return "%s without a positive review pass on record (the last pass is %s)" % (
            item["status"], item["hold"].rsplit("the last ", 1)[-1].split(")", 1)[0])
    return ("statement changed since its last positive review pass %s (statement hash %s, "
            "now %s): its status shows as `%s` until a reword pass lands; "
            "`registry.py stale --file-reword` files it%s"
            % (item["pass"], item["pass_hash"], item["hash"], label(item["status"]),
               standing_note(item, "; ")))


def standing_note(item, lead=""):
    """The items of a stale record that still count, in words; '' when none does."""
    got = item.get("standing")
    return "%sitem(s) %s still count: their own text and the text the items share are as a " \
        "pass confirmed them" % (lead, ", ".join(got)) if got else ""


def ticket_title(qid, base_pass):
    """The reword verify ticket's title: the inbox reads ``(reword of <pass>)`` (#85)."""
    return "Verify %s (reword of %s)" % (qid, base_pass)


def ticket_ask(item):
    via = "" if item["mode"] == "blind" else \
        (" (its last positive pass is the reword pass %s, on hash %s: the new reword is "
         "checked against the wording it confirmed)" % (item["pass"], item["pass_hash"]))
    sub = (" The base pass is filed under %s (base_subject)." % item["base_subject"]) \
        if item["base_subject"] else ""
    return ("Reword review of %s (mode reword, base_pass %s): its statement changed after "
            "its last positive review pass%s (statement hash %s, now %s, %s). Its %s "
            "status shows as %s until this pass lands. Does the proof as reviewed still "
            "prove the new wording?%s"
            % (item["qid"], item["base_pass"], via, item["pass_hash"], item["hash"],
               item["section"], item["status"], label(item["status"]), sub))


def ticket_refs(item, expert):
    ns, _, cid = item["qid"].partition(":")
    refs = [item["qid"]]
    if expert:
        refs.append("file:%s/reviews/%s/%s/%s/decision.md"
                    % (expert, ns, slug_id(item["base_subject"].partition(":")[2]
                                           if item["base_subject"] else cid),
                       item["base_pass"]))
    return refs
