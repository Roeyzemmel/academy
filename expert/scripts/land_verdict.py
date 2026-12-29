"""SubagentStop hook: land a rigor-reviewer's verdict as a review record.

The rigor-reviewer is read-only (no Write, no shell; roster-rules.md rule 2), so its
verdict reaches the files here. Fires for ``expert:rigor-reviewer`` (or a bare
``rigor-reviewer``) only; silent for every other agent. It reads the agent's final
message (``_expert.final_message``: the message of a closing ``SubagentHandback`` call
when the reviewer ended with one, T-1194), parses its closing ``VERDICT`` block
(decision_table.parse_verdict_block) and writes::

    <expert home>/reviews/<ns>/<id-slug>/<pass>/<run>.md

with the block's fields as frontmatter plus a hook-assigned ``run_id``, ``agent``
and ``landed`` date, and the whole report as the body. A reword run's block
(``mode: reword``, T-0347) lands as ``R.md`` whatever its ``run`` says, and its record
also keeps ``mode``, ``base_pass``, ``base_hash`` and ``reword_scope``; a block missing a
pass-shaped ``base_pass`` or a hex ``base_hash`` is blocked once, like a placeholder pass.
On a renamed record (T-0476) the block may also name ``base_subject``, the superseded id
the base pass is filed under; it is kept (only when given) and must be a namespaced id
(``ns:id``), else the stop is blocked once. A reword on a reword pass (#127) may also
name ``root_pass`` and ``root_hash``, the chain's blind root; they are kept only when given.

A stepped proof's run (#127, phase 3c) gives ``steps:``, one word per level-1 step
(``<1>1 CONFIRMED; <1>4 GAP; <1>6 CONFIRMED modulo nb:DEF-3``): it is kept after the item
keys, only when given. A line not in that shape blocks the stop once, naming what is
wrong; a second stop lands it as written, and the decision table reports its problems as
anomalies.

**Idempotent by run.** A landing is keyed by the reviewer's agent id (the tail of
``run_id``): a second SubagentStop of the same reviewer -- the hook firing twice, a
manual re-landing -- finds its record and leaves it (identical report) or rewrites it in
place (a changed report), never a ``<run>-2.md``. Only a *different* reviewer landing
the same run letter of the same pass is written as ``<run>-2.md``, and the hook says so.

**Never filed under a placeholder pass.** The pass and statement hash come from the
brief; a block whose ``pass`` is not a pass name (``YYYY-MM-DD[-...]``, as
``reviews.py new-pass`` prints) or whose ``statement_hash`` is not hex (``not in
brief``) blocks the stop once, asking for them; a second stop lands the report under
``<subject>/_unfiled/`` with a visible error for the review-chair, so it never reaches
a pass folder the decision table reads (2026-10-07: ``not-in-brief/B.md``).

With no ``VERDICT`` block the stop is blocked once, asking the reviewer to close
with it (``stop_hook_active`` prevents a loop); a second stop without it lands the
report under ``<run>-noverdict.md`` so nothing is lost. Every landing that does not
happen (no library home, a write error, an empty final message) is reported as a
visible ``systemMessage``, never skipped silently. The library home comes from
workspace.json (the first Expert instance; ``$ACADEMY_WORKSPACE`` overrides it).
"""

import datetime
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import _expert as ex  # noqa: E402
from _expert import ac  # noqa: E402
import decision_table as dt  # noqa: E402
import reviews  # noqa: E402

AGENT = "rigor-reviewer"
#: ``gap_class`` (the blocking finding's class) is read back by decision_table.py
RECORD_KEYS = ("subject", "pass", "run", "run_id", "verdict", "modulo", "model",
               "statement_hash", "blocking", "gap_class", "ticket", "agent", "landed")
#: a reword run's own keys (T-0347), written after ``statement_hash`` and only for a
#: block that says ``mode: reword``; a blind run's record is unchanged
REWORD_KEYS = dt.REWORD_FIELDS
#: the dependency amendment (2026-11-20): a suggestion (``add_dependency``, any run, written
#: after ``modulo`` only when given) and an amend run's own keys (``mode: amend``, written
#: after ``statement_hash`` only for a block that says so); a record without either is
#: unchanged
AMEND_KEYS = ("mode", "base_pass", "base_hash", "amended_with")


#: a structured record's per-item reading (#127), written after ``gap_class`` only when the
#: block gives it; a record without it is unchanged
ITEM_KEYS = dt.ITEM_FIELDS
#: a stepped proof's per-step words (#127, phase 3c: ``steps: <1>1 CONFIRMED; <1>4 GAP``),
#: written after the item keys only when the block gives them; its shape is checked
#: (``steps_problems``) and a bad one blocks the stop once
STEP_KEYS = dt.STEP_FIELDS


def record_keys(reword, base_subject=False, amend=False, suggests=False, chain=False,
                items=()):
    """The record's keys in order; ``base_subject`` (T-0476) only when the block gave one,
    so a reword record of the same subject is unchanged; ``root_pass`` / ``root_hash``
    (#127, a reword on a reword: the chain's blind root) only when the block gave them;
    ``add_dependency`` only when the block suggests one, the amend keys only for an amend
    run; ``items`` (#127): the per-item and per-step keys the block gave."""
    keys = RECORD_KEYS
    if items:
        i = keys.index("gap_class") + 1
        keys = keys[:i] + tuple(k for k in ITEM_KEYS + STEP_KEYS if k in items) + keys[i:]
    if suggests:
        i = keys.index("modulo") + 1
        keys = keys[:i] + ("add_dependency",) + keys[i:]
    i = keys.index("statement_hash") + 1
    if reword:
        rk = tuple(k for k in REWORD_KEYS
                   if (base_subject or k != "base_subject")
                   and (chain or k not in ("root_pass", "root_hash")))
        keys = keys[:i] + rk + keys[i:]
    elif amend:
        keys = keys[:i] + AMEND_KEYS + keys[i:]
    return keys

ASK = ("Close your report with the VERDICT block, exactly in the shape your "
       "instructions give (VERDICT, then subject, pass, run, verdict, modulo, model, "
       "statement_hash, blocking, gap_class, ticket; add_dependency when you suggest one; items and hypotheses_used when the statement names its items; steps when the proof is in the step form; in reword mode also mode, base_pass, "
       "base_hash, reword_scope, and base_subject, root_pass, root_hash when the bundle gives them; in amend mode also mode, base_pass, base_hash, "
       "amended_with), as the last thing in your final message. "
       "The hook that lands your verdict reads only that block.")


RE_PASS_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}(?:-[A-Za-z0-9][A-Za-z0-9._-]*)?$")
RE_HASH = re.compile(r"^[0-9a-f]{8,64}$")
UNFILED = "_unfiled"

ASK_PASS = ("Your VERDICT block's %s is not a value from your brief (got %s). Copy "
            "subject, pass and statement_hash exactly as the brief gives them, and close "
            "with the VERDICT block again. If the brief gave none, say so in one line and "
            "close anyway: the record is then held aside for the review-chair.")


ASK_STEPS = ("Your VERDICT block's steps line is not in its shape (%s). Write it on one line "
             "as `steps: <1>1 CONFIRMED; <1>2 GAP; <1>3 CONFIRMED modulo <ids>`: one entry "
             "per level-1 step of the proof, separated by `;`, each the step's number, one of "
             "CONFIRMED, PLAUSIBLE, GAP, DISPROVED, and optionally `modulo` with the inputs; a "
             "sub-step by its full name (<1>4.<2>2) only when it carries a finding. Close with "
             "the VERDICT block again.")


ASK_ITEMS = ("Your VERDICT block's items line is not in its shape (%s). Write it on one line "
             "as `items: C1 CONFIRMED; C2 GAP; C3 CONFIRMED modulo <ids>`: one entry per item of "
             "the statement, separated by `;`, each the item's key as the brief writes it, one of "
             "CONFIRMED, PLAUSIBLE, GAP, DISPROVED, and optionally `modulo` with the inputs, "
             "separated by commas; no remark, no range, no item twice. Close with the VERDICT "
             "block again.")


def items_problems(block):
    """What is wrong with a VERDICT block's ``items:`` line (#195), by the reader the
    decision table and the registry's keeper use; empty when it is absent or well formed.
    Past this one question a line with a problem gives no item a status."""
    return dt.parse_items((block or {}).get("items"))[1]


def steps_problems(block):
    """What is wrong with a VERDICT block's ``steps:`` line (#127, phase 3c): the parser's
    problems; empty when the line is absent or well formed."""
    v = str((block or {}).get("steps") or "").strip()
    if v.lower() in dt.NONE_WORDS:
        return []
    parsed, probs = dt.parse_steps(v)
    if not parsed and not probs:
        probs = ["no entry"]
    return probs


def agent_key(event):
    """The reviewer's agent id, as the tail of its run ids ('x' when there is none)."""
    return "".join(c for c in str(event.get("agent_id") or event.get("session_id") or "")
                   if c.isalnum())[:6].lower() or "x"


def run_id(event, now=None):
    now = now or datetime.datetime.now()
    return "rv-%s-%s" % (now.strftime("%Y%m%d-%H%M%S"), agent_key(event))


def free_path(folder, stem):
    p = os.path.join(folder, stem + ".md")
    n = 2
    while os.path.exists(p):
        p = os.path.join(folder, "%s-%d.md" % (stem, n))
        n += 1
    return p


def block_problems(block):
    """What makes a VERDICT block unfit to file into a pass: a list of field names."""
    probs = []
    subject = (block.get("subject") or "").strip()
    if not reviews.split_subject(subject)[0]:
        probs.append("subject")
    if not RE_PASS_NAME.match((block.get("pass") or "").strip()):
        probs.append("pass")
    if not RE_HASH.match((block.get("statement_hash") or "").strip().lower()):
        probs.append("statement_hash")
    if dt.is_reword(block):
        if not (block.get("pass") or "").strip().endswith(reviews.REWORD_SUFFIX) \
                and "pass" not in probs:
            probs.append("pass")    # a reword run lands only in a reword pass
        if not RE_PASS_NAME.match((block.get("base_pass") or "").strip()):
            probs.append("base_pass")
        if not RE_HASH.match((block.get("base_hash") or "").strip().lower()):
            probs.append("base_hash")
        bs = (block.get("base_subject") or "").strip()
        if bs and bs.lower() not in dt.NONE_WORDS and not reviews.split_subject(bs)[0]:
            probs.append("base_subject")
    elif dt.is_amend(block):
        # an amend run is run B of the pass that run A opened (2026-11-20)
        if (block.get("base_pass") or "").strip() != (block.get("pass") or "").strip() \
                or not RE_PASS_NAME.match((block.get("base_pass") or "").strip()):
            probs.append("base_pass")
        if not RE_HASH.match((block.get("base_hash") or "").strip().lower()):
            probs.append("base_hash")
        if not dt._split_list(block.get("amended_with")):
            probs.append("amended_with")
    return probs


def _same_run(folder, key, body):
    """``(path, meta, same_body)`` of the record in ``folder`` landed by the same
    reviewer (run id ending in ``-key``), or of one with this very body when the
    reviewer has no id; None if there is none."""
    if not os.path.isdir(folder):
        return None
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".md") or name == "decision.md":
            continue
        path = os.path.join(folder, name)
        try:
            with open(path, "r", encoding="utf-8") as fh:
                meta, old_body = ac.read_frontmatter(fh.read())
        except (OSError, ac.AcademyError):
            continue
        rid = str(meta.get("run_id") or "")
        same_body = old_body.strip() == body.strip()
        if (key != "x" and rid.endswith("-" + key)) or (key == "x" and same_body):
            return path, meta, same_body
    return None


def land(event, text, home, now=None, report=None):
    """Write the record; return its path. ``text`` is the reviewer's final message.

    ``report`` (a list) collects what the caller should tell: a duplicate skipped, a
    record rewritten, a held-aside landing."""
    report = report if report is not None else []
    now = now or datetime.datetime.now()
    block = dt.parse_verdict_block(text) or {}
    subject = (block.get("subject") or "").strip()
    run = (block.get("run") or "").strip().upper()[:1] or "X"
    reword = dt.is_reword(block)
    amend = not reword and dt.is_amend(block)
    if reword:
        run = "R"           # a reword pass has one run, R, whatever the block says
    elif amend:
        run = "B"           # an amend run is run B of its pass (2026-11-20)
    probs = block_problems(block) if block else []
    if block and probs:
        folder = os.path.join(reviews.subject_dir(home, subject or "unknown"), UNFILED)
        pass_name = (block.get("pass") or "").strip() or None
    else:
        pass_name = (block.get("pass") or "").strip() or \
            "%s-unpaired" % now.strftime("%Y-%m-%d")
        folder = reviews.pass_dir(home, subject or "unknown", pass_name)
    rec = dt.parse_record(text)
    ns, name = ac.agent_identity(event)
    key = agent_key(event)
    body = "\n" + text.strip() + "\n"
    meta = {
        "subject": subject or None,
        "pass": pass_name,
        "run": run,
        "run_id": run_id(event, now),
        "verdict": rec["verdict"] or (block.get("verdict") or None),
        "modulo": rec["modulo"],
        "model": block.get("model") or None,
        "statement_hash": block.get("statement_hash") or None,
        "blocking": rec["blocking"] or None,
        "gap_class": rec.get("gap_class") or None,
        "ticket": block.get("ticket") or None,
        "agent": ("%s:%s" % (ns, name)) if ns else name,
        "landed": now.strftime("%Y-%m-%d"),
    }
    bsubj = ""
    chain = False
    if reword:
        bsubj = rec.get("base_subject") or ""
        if bsubj.lower() in dt.NONE_WORDS:
            bsubj = ""
        meta.update({"mode": "reword", "base_pass": rec["base_pass"] or None,
                     "base_hash": rec["base_hash"] or None,
                     "reword_scope": rec["reword_scope"] or None,
                     "base_subject": bsubj or None})
        for k in ("root_pass", "root_hash"):
            v = rec.get(k) or ""
            meta[k] = None if v.lower() in dt.NONE_WORDS else v
        chain = bool(meta["root_pass"] or meta["root_hash"])
    elif amend:
        meta.update({"mode": "amend", "base_pass": rec["base_pass"] or None,
                     "base_hash": rec["base_hash"] or None,
                     "amended_with": rec["amended_with"]})
    suggests = bool(rec.get("add_dependency"))
    if suggests:
        meta["add_dependency"] = rec["add_dependency"]
    given = tuple(k for k in ITEM_KEYS + STEP_KEYS
                  if str(block.get(k) or "").strip().lower() not in dt.NONE_WORDS)
    for k in given:
        meta[k] = str(block.get(k)).strip()
    prior = _same_run(folder, key, body)
    if prior:
        path, old, same_body = prior
        if same_body:
            report.append("already landed (run id %s); nothing written" % old.get("run_id"))
            return path
        meta["run_id"] = old.get("run_id") or meta["run_id"]
        report.append("the same reviewer's record was rewritten in place (run id %s)"
                      % meta["run_id"])
    else:
        stem = run if block else run + "-noverdict"
        if block and probs:
            stem = "%s-%s" % (run, meta["run_id"])
        path = free_path(folder, stem)
        if os.path.basename(path) != stem + ".md":
            report.append("run %s of this pass was already landed by another reviewer: "
                          "this one is %s; the review-chair decides which run counts"
                          % (run, os.path.basename(path)))
    if block and probs:
        report.append("ERROR: not filed into a pass: the VERDICT block's %s %s not from "
                      "the brief; held aside for the review-chair, who moves it into the "
                      "pass folder once pass and statement hash are known"
                      % (" and ".join(probs), "is" if len(probs) == 1 else "are"))
    ac.atomic_write(path, ac.write_frontmatter(
        {k: meta[k] for k in record_keys(reword, bool(bsubj), amend, suggests, chain,
                                         given)}, body))
    return path


def _error(text):
    sys.stderr.write("land_verdict: %s\n" % text)
    return ac.emit({"systemMessage": "rigor-reviewer verdict NOT landed: %s" % text})


def main():
    event = ac.read_event()
    if not ex.is_expert_agent(event, AGENT):
        return 0
    text = ex.final_message(event)
    if not text.strip():
        # nothing said (limit error, crash): nothing to land, but say so
        return _error("the reviewer ended with no final message (a limit or a crash?); "
                      "relaunch the run")
    block = dt.parse_verdict_block(text)
    if not event.get("stop_hook_active"):
        if block is None:
            return ac.emit_block(ASK)
        probs = block_problems(block)
        if probs:
            got = ", ".join("%s %r" % (p, (block.get(p) or "").strip()) for p in probs)
            return ac.emit_block(ASK_PASS % (" and ".join(probs), got))
        ip = items_problems(block)
        if ip:
            return ac.emit_block(ASK_ITEMS % "; ".join(ip))
        sp = steps_problems(block)
        if sp:
            return ac.emit_block(ASK_STEPS % "; ".join(sp))
    home = ex.expert_home()
    if not home or not os.path.isdir(home):
        return _error("no Expert library home in workspace.json (%s); the report is only "
                      "in the agent's transcript" % (home or "none"))
    report = []
    try:
        path = land(event, text, home, report=report)
    except (OSError, ac.AcademyError) as exc:
        return _error("could not write the record: %s" % exc)
    msg = "rigor-reviewer verdict landed: %s" % path.replace("\\", "/")
    if report:
        msg += " (" + "; ".join(report) + ")"
    return ac.emit({"systemMessage": msg})


if __name__ == "__main__":
    sys.exit(main())
