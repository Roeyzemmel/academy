#!/usr/bin/env python3
"""Why did a workflow's agent return nothing?

    py lost_run.py --label "run A" --agent expert:rigor-reviewer
                   [--session ID] [--projects DIR] [--journal FILE] [--wait SECONDS]

A workflow script gets ``null`` from ``agent()`` with no reason, whether the run hit a usage
limit, crashed or was skipped. Claude Code writes the reason into the run's transcript, and
this reads it. Prints one JSON object (ASCII, one line)::

    {"verdict": "usage-limit" | "other" | "unknown", "model": "fable" | ... | null,
     "cause": "<one line>", "label": "...", "run": "<agent id>" | null}

- ``usage-limit``: the run's last turn is Claude Code's own error entry for the limit **of
  the model the run was launched on** ("You've hit your Fable limit ..."). Another model
  can still run.
- ``other``: another recorded end: the account's own limit ("You've hit your 5-hour limit",
  which stops every model), another API error, an interruption by the user.
- ``unknown``: anything else: no session, no journal, no such run, a transcript that just
  ends. Never a guess: a caller that relaunches on ``usage-limit`` does nothing on it.

``model`` is the family the run was launched on, as Claude Code recorded it (the run's
``.meta.json``; else the model of its turns), whether the launch named it or the agent file.

**The run.** ``$CLAUDE_CODE_SESSION_ID`` (or ``--session``) names the session, whose folder
under ``~/.claude/projects`` (``$CLAUDE_CONFIG_DIR/projects``) holds
``subagents/workflows/<wf>/journal.jsonl`` and the runs' transcripts. The workflow is the one
whose own ``cause of <label>`` stage is running this script now (the caller,
``STAGE_PREFIX``): its transcript holds the call, not answered yet. So a parallel workflow's
run of the same label is not read, nor one of a workflow whose cause stage was itself lost
(the journal's ``started`` row then stays without a result for ever). The run is the last one of that label started
before that stage, of that agent type, with no result. ``--journal`` names a journal instead
(by hand, for a finished workflow: the last run of the label).

**The signal** is the entry's structure, never its words alone: ``isApiErrorMessage``, the
``<synthetic>`` model, ``error: rate_limit``; then the words before the first middle dot say
whose limit it is. The words quoted in a tool result or a turn count for nothing. The entry
may be written a moment after the caller was told, so an ``unknown`` transcript is read again
for up to ``--wait`` seconds (default 5).

Read-only. Standard library only. Exit 0 with a verdict, 2 on a usage error.
"""
import argparse
import glob
import json
import os
import re
import sys
import time

#: the label of the workflow stage that runs this script, before the lost run's label (the
#: max-tier block of the workflows; tests/test_workflow_max_tier.py pins the two together)
STAGE_PREFIX = "cause of "
FAMILIES = ("fable", "opus", "sonnet", "haiku")
RE_SESSION = re.compile(r"^[A-Za-z0-9_-]+$")
RE_LIMIT = re.compile(r"\b(?:hit|reached|exceeded)\b.*\blimit\b", re.I)
INTERRUPTED = "[Request interrupted by user"
#: a stage whose call has been open this long is taken as killed during it, when another one
#: is asking too (alone, it is the caller, held by a permission prompt)
LIVE_SECONDS = 3600


def family(name):
    """The model family an alias or id names, or None."""
    n = str(name or "").lower()
    return next((f for f in FAMILIES if f in n), None)


def rows_of(path):
    """The JSON objects of a .jsonl file, malformed lines skipped; [] when unreadable."""
    out = []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if isinstance(d, dict):
                    out.append(d)
    except OSError:
        pass
    return out


def text_of(row):
    c = (row.get("message") or {}).get("content")
    if isinstance(c, list):
        return " ".join(str(b.get("text", "")) for b in c
                        if isinstance(b, dict) and b.get("type") == "text").strip()
    return str(c or "").strip()


def turns_of(path):
    return [r for r in rows_of(path) if r.get("type") in ("assistant", "user")]


def is_error(row):
    """Claude Code's own error entry (never an agent's words)."""
    return row.get("isApiErrorMessage") is True and (row.get("message") or {}).get("model") == "<synthetic>"


def is_interruption(row):
    return row["type"] == "user" and text_of(row).startswith(INTERRUPTED)


def is_calling(path):
    """Whether the transcript is of an agent running this script now: a tool call naming it
    has no answer yet, and the run did not end in an error or an interruption."""
    turns = turns_of(path)
    if not turns or is_error(turns[-1]) or is_interruption(turns[-1]):
        return False
    calls = set()
    for t in turns:
        c = (t.get("message") or {}).get("content")
        for b in c if isinstance(c, list) else []:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use" and "lost_run.py" in json.dumps(b.get("input")):
                calls.add(b.get("id"))
            elif b.get("type") == "tool_result":
                calls.discard(b.get("tool_use_id"))
    return bool(calls)


def journals(session, projects):
    if not RE_SESSION.match(str(session or "")):
        return []
    return sorted(glob.glob(os.path.join(glob.escape(projects), "*", session, "subagents",
                                         "workflows", "*", "journal.jsonl")))


def lost_agent(journal, label, stage=True):
    """``(asked, agent id)`` of one journal. ``asked``: when its ``cause of <label>`` stage
    made the call it is waiting on (its transcript's mtime), None when no such stage is
    running this script (0 with ``stage`` off). The agent: the last run of ``label`` started
    before that stage, None when there is none or it returned."""
    rows = rows_of(journal)
    done = {r.get("agentId") for r in rows if r.get("type") == "result"}
    started = [r for r in rows if r.get("type") == "started"]
    asked = 0
    if stage:
        asks = [i for i, r in enumerate(started) if r.get("label") == STAGE_PREFIX + label]
        if not asks or started[asks[-1]].get("agentId") in done:
            return None, None
        path = os.path.join(os.path.dirname(journal), "agent-%s.jsonl" % started[asks[-1]].get("agentId"))
        if not is_calling(path):
            return None, None
        asked = os.path.getmtime(path)
        started = started[:asks[-1]]
    runs = [r.get("agentId") for r in started if r.get("label") == label]
    return asked, (runs[-1] if runs and runs[-1] not in done else None)


def judge(folder, aid, agent):
    """The verdict on one lost run, from its meta file and its transcript."""
    def out(verdict, cause, model=None):
        return {"verdict": verdict, "model": model, "cause": " ".join(cause.split())[:300], "run": aid}
    base = os.path.join(folder, "agent-%s" % aid)
    try:
        with open(base + ".meta.json", encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, ValueError):
        meta = None
    if not isinstance(meta, dict) or meta.get("agentType") != agent:
        return out("unknown", "the lost run is not on record as a run of %s" % agent)
    turns = turns_of(base + ".jsonl")
    model = family(meta.get("model"))
    if not model:
        ran = [family((r.get("message") or {}).get("model")) for r in turns if r["type"] == "assistant"]
        model = next((m for m in reversed(ran) if m), None)
    if not turns:
        return out("unknown", "the lost run left no transcript", model)
    last = turns[-1]
    text = text_of(last)
    if is_error(last):
        whose = text.split("\u00b7")[0]
        if last.get("error") == "rate_limit" and RE_LIMIT.search(whose) and family(whose):
            if not model:
                return out("unknown", "%s (the model the run was launched on is not on record)" % text)
            if family(whose) == model:
                return out("usage-limit", text, model)
        return out("other", text or "an API error", model)
    if is_interruption(last):
        return out("other", "interrupted by the user", model)
    return out("unknown", "the lost run's transcript ends with no error on record", model)


def _once(label, agent, session, projects, journal):
    def unknown(cause):
        return {"verdict": "unknown", "model": None, "cause": cause, "run": None}
    if journal:
        asking = [(journal, lost_agent(journal, label, stage=False)[1])]
    else:
        if not session:
            return unknown("no session id ($CLAUDE_CODE_SESSION_ID)")
        found = [(j,) + lost_agent(j, label) for j in journals(session, projects)]
        found = [f for f in found if f[1] is not None]
        newest = max([asked for _j, asked, _aid in found], default=0)
        asking = [(j, aid) for j, asked, aid in found if newest - asked <= LIVE_SECONDS]
        if not asking:
            return unknown("no workflow of this session is asking about %r" % label)
    got = [judge(os.path.dirname(j), aid, agent) if aid else
           unknown("no lost run %r in the workflow's journal" % label) for j, aid in asking]
    if len({(g["verdict"], g["model"]) for g in got}) > 1:
        return unknown("%d workflows of this session are asking about %r, and their runs ended "
                       "differently" % (len(got), label))
    return got[0]


def classify(label, agent, session=None, projects=None, journal=None, wait=5.0, sleep=time.sleep):
    """The verdict (the module docstring) on the lost run ``label`` of agent type ``agent``."""
    projects = projects or os.path.join(
        os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"), "projects")
    left = wait
    while True:
        r = _once(label, agent, session, projects, journal)
        if r["verdict"] != "unknown" or left <= 0:
            return dict(r, label=label)
        sleep(0.5)
        left -= 0.5


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--label", required=True, help="the lost run's label")
    ap.add_argument("--agent", required=True, help="its agent type, <plugin>:<name>")
    ap.add_argument("--session", default=os.environ.get("CLAUDE_CODE_SESSION_ID"))
    ap.add_argument("--projects", help="default: ~/.claude/projects")
    ap.add_argument("--journal", help="read this workflow journal, not the asking workflow's")
    ap.add_argument("--wait", type=float, default=5.0)
    a = ap.parse_args(argv)
    print(json.dumps(classify(a.label, a.agent, a.session, a.projects, a.journal, a.wait)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
