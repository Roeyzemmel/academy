"""reviews.py -- the experiment-review pair: landed runs, the decision table, the grounds.

Plan section 8 (experiment review) and references/budget.md. The reviews are the files
``land_review.py`` writes under ``<home>/<paths.audits>/<subject slug>/``. This script
never writes: it reads them and says what happens next.

Usage (from a Researcher home, or with --home, which goes before the subcommand; a workflow
always gives it: the home a clerk happens to sit in is no answer, #184):

    py reviews.py list SUBJECT [--json]          the landed runs for a claim id
    py reviews.py decide SUBJECT [--json]        state, next step, proposed status, grounds
    py reviews.py landed SUBJECT --run A|B [--known ID ...] [--json]
                                                 the runs landed in ANY Researcher home (those of
                                                 workspace.json and the cwd's), and the reports
                                                 kept unparsed there, but for the ids already known
    py reviews.py home [--ticket T-NNNN] [--instance researcher@x]
                                                 the home that ticket's (or instance's) pass
                                                 decides in, as JSON; an error, never a guess
    py reviews.py pending [--json]               subjects waiting for run B
    py reviews.py brief SUBJECT --run A|B [--result R] [--ticket T-NNNN] [--report P-NNNN]

The decision table (run B only after a positive run A; neither run sees the other):

    no run A                                   need-A
    run A GAP / BROKEN (or capped)             not-cleared       (B is never launched)
    run A positive, no later run B             need-B
    B not positive                             not-cleared
    both SOUND                                 cleared
    both SOUND MODULO                          cleared-modulo    (assumptions quoted)
    SOUND with SOUND MODULO                    unresolved        (disagreement is not averaged)
    different commits, or different outcomes   unresolved

The commit is the hash a run's ``Commit:`` line opens with (#192): a short hash stands for a
longer one it begins, and what follows it is a remark, never another commit. The remarks are
reported with the outcome (``commit_remarks``) and kept in the grounds' note. Only a remark
accepted as harmless (``RE_COMMIT_HARMLESS``: "unchecked", "clean", "no uncommitted changes")
leaves the pair as it is: any other, and one that names a different hash, leaves it unresolved
with the reason said. Which commit the script was read at is then a question for a reader. A run that names no hash gives a grounds problem, never a status.

``decide --json`` also says where it looked (``home``, ``instance``; ``listed_home``: the home
workspace.json lists for that instance, when this is another checkout of it), the ids of every landed
run of the subject in any Researcher home (``landed``) and of the reports kept unparsed
(``kept``), the landed runs outside this home (``elsewhere``: path, ticket, and ``move_to``,
the folder where it would count), and the landed runs of the current round the table does
not count (``uncounted``: a run launched twice, #184). Those change no state: the table
reads one A and one B, as above.

A cleared pair proposes ``supported`` (outcome supports) or ``refuted`` (outcome refutes);
never ``proved``. The grounds object is the shape the MCP ``claims_set_status`` checks
(``check_grounds``, basis computation); ``grounds_problems`` lists what it would refuse
(no commit, validation not passed, inconclusive outcome).

Exit codes: 0 success, 1 nothing found (list / decide with no runs is still 0), 2 error.
"""

import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import _academy as ac  # noqa: E402
import _researcher as rs  # noqa: E402


def audits_dir(home):
    home, cfg, _ = rs.researcher_home(home) if home else (None, None, None)
    if not home:
        raise ac.AcademyError("not in a Researcher home (give --home)")
    if not rs.home_there(home):
        raise ac.AcademyError("the Researcher home %s is not there or is empty (a submodule not initialised?)" % home)
    return rs.notebook_paths(home, cfg)["audits"]


def load_runs(audits, subject):
    """The landed runs for ``subject``, oldest first: list of dicts (meta + 'path')."""
    folder = os.path.join(audits, rs.subject_slug(subject))
    out = []
    if not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".md"):
            continue
        path = os.path.join(folder, name)
        try:
            meta, _ = ac.read_frontmatter(rs.read_text(path) or "")
        except ac.AcademyError:
            continue
        if meta.get("run") not in ("A", "B"):
            continue
        meta = dict(meta)
        meta["path"] = path.replace("\\", "/")
        meta["_key"] = (str(meta.get("landed") or ""), name)
        out.append(meta)
    out.sort(key=lambda m: m["_key"])
    return out


def current_pair(runs):
    """``(a, b)``: the latest run A and the run B landed after it (or None)."""
    a_idx = None
    for i, r in enumerate(runs):
        if r["run"] == "A":
            a_idx = i
    if a_idx is None:
        return None, None
    b = None
    for r in runs[a_idx + 1:]:
        if r["run"] == "B":
            b = r
    return runs[a_idx], b


def uncounted(runs):
    """The landed runs of the current round that ``current_pair`` leaves out, as
    ``run A SOUND MODULO (2026-12-25-A-2.md)``: more than one run A with no B between them,
    or more than one B after it. Information for the report; it decides nothing."""
    a, b = current_pair(runs)
    if a is None:
        return []
    i = runs.index(a)
    while i and runs[i - 1]["run"] == "A":
        i -= 1
    return ["run %s %s (%s)" % (r["run"], _v(r) or r.get("verdict"), os.path.basename(r["path"]))
            for r in runs[i:] if r is not a and r is not b]


def run_id(run):
    """The id of a landed run: its ``run_id`` (the agent's), else its file name."""
    return str(run.get("run_id") or os.path.splitext(os.path.basename(run["path"]))[0])


def _slashes(path):
    return os.path.abspath(path).replace("\\", "/")


def _places(home=None, ws=None):
    """``[(home, instance, audits)]``: every folder a review can have landed in: the homes of
    ``rs.review_homes``, then the kept folder (instance None: each run there names its own)."""
    kept = rs.kept_reviews(ws)
    return [(h, i, rs.notebook_paths(h, cfg)["audits"]) for h, cfg, i in rs.review_homes(home, ws)] + [(kept, None, kept)]


def landed_anywhere(subject, home=None, ws=None):
    """``[(home, instance, run)]``: the landed runs of ``subject`` in ``home`` and in every
    other home a review can have landed in (``rs.review_homes``). The land_review hook lands in
    the ticket's home, but in the session's cwd when it cannot read the ticket, so a run can
    land elsewhere than where the pass decides; or in the kept folder (#193). A run two homes hold (two checkouts of one notebook) is named once, ``home`` first."""
    out, seen = [], set()
    for found, instance, audits in _places(home, ws):
        for r in load_runs(audits, subject):
            if r.get("run_id") and r["run_id"] in seen:
                continue
            seen.add(r.get("run_id"))
            out.append((_slashes(found), instance or r.get("instance"), r))
    return out


def kept_unparsed(subject, home=None, ws=None):
    """``[(home, instance, id, path, problems, subject)]``: the reports of ``subject`` (or of no
    subject the hook could read) kept under ``_unparsed/`` in any of those homes."""
    out, seen = [], set()
    for found, instance, audits in _places(home, ws):
        folder = os.path.join(audits, "_unparsed")
        for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            path = os.path.join(folder, name)
            try:
                meta, _ = ac.read_frontmatter(rs.read_text(path) or "")
            except ac.AcademyError:
                continue
            if name.endswith(".md") and meta.get("subject") in (None, "", subject) and not (instance is None and name in seen):
                seen.add(name)
                out.append((_slashes(found), instance, name[:-3], _slashes(path), meta.get("problems") or [],
                            meta.get("subject") or ""))
    return out


def _ticket(r):
    """The ticket a landed run names, or '' (none, or no ticket id)."""
    return rs.ticket_id(r.get("ticket"))


def _inside(path, folder):
    return os.path.realpath(path).startswith(os.path.join(os.path.realpath(folder), ""))


def resolve_home(ticket=None, instance=None, ws=None):
    """``{"home", "instance", "why"}`` of the Researcher a pass is for: the instance the
    ticket is addressed to, or the one named. AcademyError when neither settles it, or when
    they disagree: a home is never guessed (#184)."""
    ws = ws if ws is not None else ac.load_workspace()
    why = "the instance given"
    if ticket:
        if not ac.RE_TICKET_ID.match(ticket):
            raise ac.AcademyError("%s is no ticket id" % ticket)
        try:
            to = ac.open_store(ws).get(ticket)[1].get("to")
        except Exception as exc:
            raise ac.AcademyError("the board gave no %s (%s)" % (ticket, exc))
        if instance and to != instance:
            raise ac.AcademyError("%s is addressed to %s, not to %s" % (ticket, to, instance))
        instance, why = to, "%s is addressed to it" % ticket
    if not instance:
        raise ac.AcademyError("no ticket and no instance: nothing says which Researcher this is for")
    inst = (ws.get("instances") or {}).get(instance) or {}
    if inst.get("role") != "researcher" or not inst.get("home"):
        raise ac.AcademyError("%s is no Researcher instance of workspace.json with a home" % instance)
    if not rs.home_there(inst["home"]):
        raise ac.AcademyError("the home of %s is not there or is empty (%s; a submodule not initialised?)"
                              % (instance, _slashes(inst["home"])))
    return {"home": _slashes(inst["home"]), "instance": instance, "why": why}


def listed_home(home, instance, ws=None):
    """The home workspace.json lists for ``instance`` when ``home`` is another checkout of it
    ('' otherwise): the runs of a ticket land there, not in ``home`` (#193)."""
    listed = rs.listed_homes(ws if ws is not None else rs.workspace_or_none()).get(instance)
    if not listed or not rs.home_there(listed) or os.path.realpath(listed) == os.path.realpath(home):
        return ""
    return _slashes(listed)


def _v(run):
    return rs.norm_verdict(run.get("verdict"))[0]


def _ref(path):
    """A landed review file as an evidence ref: ``<home directory name>:<relative path>``
    (the registry's cross-repo ref form), else the path as it is."""
    home, _, _ = rs.researcher_home(path)
    rel = ac._rel_to(home, path) if home else None
    return "%s:%s" % (os.path.basename(home.rstrip("/")), rel) if rel else path


#: a commit hash opening a run's ``Commit:`` line, and one named inside its remark (six
#: characters or more, as the opening one; the English words spelled with a-f are none)
RE_COMMIT = re.compile(r"^[\s`'\"(\[]*([0-9a-f]{6,40})(?![0-9A-Za-z])", re.I)
RE_NAMED_COMMIT = re.compile(r"(?<![0-9A-Za-z])(?!(?:decade|facade|accede|acceded|deface|defaced|"
                             r"efface|effaced)(?![0-9A-Za-z]))[0-9a-f]{6,40}(?![0-9A-Za-z])", re.I)
#: the remarks accepted as harmless, clause by clause (the clauses of a remark are separated
#: by ``,`` ``;`` ``:``): the match was not checked, or there was nothing to find. The human
#: has not ruled on any other, so it leaves the pair unresolved, as before #192: a list of
#: doubtful words let "working tree not clean" or "script updated since" through
_READ = r"(?:the )?(?:files?|scripts?|code|working[- ](?:copy|tree))(?: (?:i )?(?:read|reviewed))?"
RE_COMMIT_HARMLESS = re.compile(
    r"(?:the match |identity )?(?:unchecked|unverified|not (?:checked|verified|matched|compared|diffed))"
    r"(?: (?:to|against|with) " + _READ + r")?"
    r"|(?:a )?clean(?: (?:working )?tree| checkout)?(?: at (?:the )?run(?: start| time)?)?"
    r"|(?:with )?no (?:uncommitted |local |unstaged )?(?:changes?|edits?|diff)"
    r"|(?:(?:the )?(?:script|file|code) )?(?:is )?unchanged(?: since(?: (?:then|the run|{hash}))?)?"
    r"|no (?:shell|git|(?:queue |job |queue job |run )?(?:job|record|log))"
    r"|from the (?:result|result's|run's|job's) (?:provenance|stamp|json|record)(?: only)?"
    r"|(?:as )?committed|(?:checked|verified|matched|read) at (?:{hash}|this commit|that commit)"
    .replace("{hash}", "[0-9a-f]{6,40}"), re.I)


def commit_of(run):
    """``(hash, remark)`` of a run's ``commit``: the hash it opens with, lower case ('' when
    it opens with none), and the rest."""
    text = str(run.get("commit") or "").strip()
    m = RE_COMMIT.match(text)
    if not m:
        return "", "" if text.lower() in ("", "none") else text
    rest = text[m.end():].strip(" \t`'\".,;:")
    if rest.startswith("(") and rest.endswith(")"):
        rest = rest[1:-1]
    return m.group(1).lower(), rest.strip()


def _unaccepted(remark):
    """The first clause of a commit's ``remark`` that is no accepted harmless one ('' when
    every clause is)."""
    for clause in re.split(r"[,;:]", " ".join(remark.split())):
        c = clause.strip(" .()[]`'\"")
        if c and not RE_COMMIT_HARMLESS.fullmatch(c):
            return c
    return ""


def _same_commit(x, y):
    """Whether two hashes name one commit: one begins the other."""
    return x.startswith(y) or y.startswith(x)


def compare_commits(a, b):
    """``(commit, reasons, problems, remarks)`` of a pair: the one commit both runs reviewed
    (the longer spelling; '' when they do not agree on one), why they do not, the runs
    naming none, and every run's remark."""
    reasons, problems, remarks, hashes = [], [], [], []
    for x in (a, b):
        h, remark = commit_of(x)
        hashes.append(h)
        name = "run %s" % (x.get("run") or "?")
        if remark:
            remarks.append("%s's commit %s: %s" % (name, h or "(none)", remark))
        if not h:
            problems.append("no commit hash in %s's review record%s"
                            % (name, " (%s)" % remark if remark else ""))
            continue
        doubt = _unaccepted(remark)
        if doubt:
            reasons.append("%s's remark on commit %s is none of those accepted as harmless "
                           "(%r), so the script may not be that commit's: settle which script "
                           "the run and the review used" % (name, h, doubt))
        other = [o.lower() for o in RE_NAMED_COMMIT.findall(remark)
                 if not _same_commit(o.lower(), h)]
        if other:
            reasons.append("%s names a second commit beside %s (%s): read which one the script "
                           "was reviewed at" % (name, h, ", ".join(other)))
    ha, hb = hashes
    if ha and hb and not _same_commit(ha, hb):
        reasons.insert(0, "the runs reviewed different commits (%s, %s)" % (ha, hb))
    agreed = "" if reasons or problems else max(hashes, key=len)
    return agreed, reasons, problems, remarks


def decide(runs):
    """Apply the decision table to the landed runs of one subject."""
    a, b = current_pair(runs)
    out = {"state": None, "next": "", "a": a and a["path"], "b": b and b["path"],
           "verdicts": [x and _v(x) for x in (a, b) if x], "proposed_status": None,
           "assumptions": [], "grounds": None, "grounds_problems": [], "reasons": [],
           "commit_remarks": []}
    if a is None:
        out.update(state="need-A", next="launch experiment-reviewer run A")
        return out
    if _v(a) not in rs.POSITIVE:
        why = "run A: %s%s" % (_v(a) or a.get("verdict"),
                               " (capped: %s on %s)" % (a.get("verdict_given"), a.get("model"))
                               if a.get("capped") else "")
        out.update(state="not-cleared", next="report; run B is not launched",
                   reasons=[why])
        return out
    if b is None:
        out.update(state="need-B", next="launch experiment-reviewer run B (fresh, blind to A)")
        return out
    vb = _v(b)
    if vb not in rs.POSITIVE:
        out.update(state="not-cleared", next="report both runs; file the blocking step",
                   reasons=["run B: %s" % (vb or b.get("verdict"))])
        return out
    va = _v(a)
    reasons = []
    if va != vb:
        reasons.append("the runs disagree: A %s, B %s" % (va, vb))
    commit, differ, gp, remarks = compare_commits(a, b)
    out["commit_remarks"] = remarks
    reasons.extend(differ)
    oa, ob = a.get("outcome"), b.get("outcome")
    if oa != ob:
        reasons.append("the runs read the outcome differently (%s, %s)" % (oa, ob))
    if reasons:
        out.update(state="unresolved", reasons=reasons,
                   next="report both runs; the weaker run's blocking step is the next item")
        return out
    modulo = va == "SOUND MODULO"
    out["state"] = "cleared-modulo" if modulo else "cleared"
    if modulo:
        out["assumptions"] = [x.get("assumption") for x in (a, b) if x.get("assumption")]
    out["proposed_status"] = {"supports": "supported", "refutes": "refuted"}.get(oa)
    if not (a.get("validation") == "passed" and b.get("validation") == "passed"):
        gp.append("the validation case is not recorded as passed by both runs")
    if out["proposed_status"] is None:
        gp.append("outcome %s proposes no status" % oa)
    out["grounds_problems"] = gp
    out["grounds"] = {
        "basis": "computation",
        # the landed runs are experiment-reviewer's (land_review.py lands no other agent);
        # what they graded is an experiment, the Scientist experimenter's work
        "producer_role": "experimenter",
        "verdicts": [{"verdict": _v(x), "run_id": str(x.get("run_id") or x["path"]),
                      "commit": commit or commit_of(x)[0],
                      "grader_role": "experiment-reviewer", "ref": _ref(x["path"])}
                     for x in (a, b)],
        "commit": commit,
        "validation_passed": not any("validation" in p for p in gp),
        "outcome": oa,
        "note": "; ".join(["experiment review pair: %s; %s" % (a["path"], b["path"])] + remarks),
    }
    if modulo:
        out["grounds"]["modulo"] = out["assumptions"]
    out["next"] = ("claim-keeper: claims_set_status %s with these grounds" %
                   out["proposed_status"] if not gp else
                   "report: cleared, but the grounds are incomplete (%s)" % "; ".join(gp))
    return out


def pending(audits):
    """Subjects whose current pair has a positive A and no B yet."""
    out = []
    if not os.path.isdir(audits):
        return out
    for slug in sorted(os.listdir(audits)):
        folder = os.path.join(audits, slug)
        if slug.startswith("_") or not os.path.isdir(folder):
            continue
        runs = load_runs(audits, slug)
        if runs and decide(runs)["state"] == "need-B":
            out.append(runs[-1].get("subject") or slug)
    return out


def brief(subject, run, result=None, ticket=None, report=None):
    lines = [
        "Review one computed result. You are run %s of an experiment-review pair; another "
        "run may exist, and you must not look for it or account for it." % run,
        "Subject: %s." % subject,
    ]
    if result:
        lines.append("Result: %s." % result)
    if report:
        lines.append("Experiment report packet: %s (read it with packets_get)." % report)
    if ticket:
        lines.append("Ticket: %s." % ticket)
    lines.append("Follow your agent definition and the checklist "
                 "skills/review-experiment/checklist.md. End with the '## Review record' "
                 "block, Run: %s." % run)
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--home", help="the Researcher home (default: from the cwd)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("list", "decide", "landed"):
        p = sub.add_parser(name)
        p.add_argument("subject")
        p.add_argument("--json", action="store_true")
        if name == "landed":
            p.add_argument("--run", required=True, choices=("A", "B"))
            p.add_argument("--known", nargs="*", default=[], metavar="ID",
                           help="run ids already landed before the run asked about")
    p = sub.add_parser("home")
    p.add_argument("--ticket")
    p.add_argument("--instance")
    p = sub.add_parser("pending")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("brief")
    p.add_argument("subject")
    p.add_argument("--run", required=True, choices=("A", "B"))
    p.add_argument("--result")
    p.add_argument("--ticket")
    p.add_argument("--report")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "brief":
            print(brief(args.subject, args.run, args.result, args.ticket, args.report))
            return 0
        if args.cmd == "home":
            print(json.dumps(resolve_home(args.ticket, args.instance), ensure_ascii=False))
            return 0
        audits = audits_dir(args.home or os.getcwd())
        home, _, instance = rs.researcher_home(args.home or os.getcwd())
        listed = listed_home(home, instance)
        # the home as it was given, so a caller can compare it with the one it asked for
        home = _slashes(args.home or home)
        # where a run that landed elsewhere would have to be, to count here
        move_to = _slashes(os.path.join(audits, rs.subject_slug(args.subject))) if args.cmd in ("landed", "decide") else None
        if args.cmd == "landed":
            found = [{"home": h, "instance": i, "here": _inside(r["path"], audits),
                      "run_id": run_id(r), "verdict": _v(r) or r.get("verdict"), "path": r["path"],
                      "ticket": _ticket(r), "move_to": move_to}
                     for h, i, r in landed_anywhere(args.subject, args.home or home)
                     if r["run"] == args.run and run_id(r) not in args.known]
            unparsed = [{"home": h, "instance": i, "here": _inside(p, audits), "path": p, "problems": probs,
                         "subject": subj}
                        for h, i, k, p, probs, subj in kept_unparsed(args.subject, args.home or home)
                        if k not in args.known]
            if args.json:
                print(json.dumps({"home": home, "found": found, "unparsed": unparsed}, ensure_ascii=False, indent=1))
            else:
                print("\n".join(["%s  %s  %s" % (f["run_id"], f["verdict"], f["path"]) for f in found] +
                                ["unparsed  %s  (%s)" % (u["path"], "; ".join(u["problems"])) for u in unparsed])
                      or "(no new run %s landed for %s in any Researcher home)" % (args.run, args.subject))
            return 0
        if args.cmd == "pending":
            subs = pending(audits)
            print(json.dumps(subs) if args.json else ("\n".join(subs) or "(none)"))
            return 0
        runs = load_runs(audits, args.subject)
        if args.cmd == "list":
            rows = [{k: v for k, v in r.items() if not k.startswith("_")} for r in runs]
            if args.json:
                print(json.dumps(rows, ensure_ascii=False, indent=1))
            else:
                for r in rows:
                    print("%s  run %s  %-12s %s%s" % (r.get("landed"), r["run"],
                                                     r.get("verdict"), r["path"],
                                                     "  (capped)" if r.get("capped") else ""))
                if not rows:
                    print("(no landed runs for %s)" % args.subject)
            return 0 if rows else 1
        d = decide(runs)
        everywhere = landed_anywhere(args.subject, args.home or home)
        d.update(home=home, instance=instance, listed_home=listed, uncounted=uncounted(runs),
                 landed=[run_id(r) for _, _, r in everywhere],
                 kept=[k for _, _, k, _, _, _ in kept_unparsed(args.subject, args.home or home)],
                 elsewhere=[{"run": r["run"], "path": r["path"], "home": h, "instance": i, "move_to": move_to,
                             "ticket": _ticket(r)}
                            for h, i, r in everywhere if not _inside(r["path"], audits)])
        if args.json:
            print(json.dumps(d, ensure_ascii=False, indent=1))
        else:
            print("%s: %s -- next: %s" % (args.subject, d["state"], d["next"]))
            for r in d["reasons"] + d["grounds_problems"]:
                print("  - %s" % r)
            for r in d["commit_remarks"]:
                print("  - %s" % r)
            for r in d["uncounted"]:
                print("  - landed, not counted: %s" % r)
            if d["proposed_status"]:
                print("  proposed status: %s" % d["proposed_status"])
        return 0
    except ac.AcademyError as exc:
        sys.stderr.write("reviews.py: %s\n" % exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())
