"""reviews.py -- where proof-review records live, and the statement hash.

    py reviews.py resolve NS:NAME                     the registry id NAME stands for (#166):
                                                      itself, or the record whose old label
                                                      it is; the commands below refuse one
    py reviews.py hash --claim NS:ID                  the registry engine's statement hash of
                                                      a record: the one to pin a pass on (T-0464)
    py reviews.py hash --claim NS:ID --item KEY       the hash of one item of a structured
                                                      record (#127: its hypotheses + its text)
    py reviews.py hash (--file F | --text T)          the hash of a given text (a statement no
                                                      longer in the registry: a reword old.txt)
    py reviews.py dir SUBJECT PASS [--home H]         the pass folder for a subject
    py reviews.py new-pass SUBJECT [--ticket T-NNNN]  open a pass: its name (date + ticket or time);
                                                      refused while another pass on SUBJECT is open;
                                                      -2 is added when that name was abandoned
    py reviews.py new-pass SUBJECT --reword-of BASE [--ticket T-NNNN]
                                                      open a reword pass (T-0347) on a
                                                      statement reworded after BASE, a
                                                      CONFIRMED x2 pass or a confirmed
                                                      reword pass (#127); name ends -reword
    py reviews.py new-pass SUBJECT --reword-of BASE --base-subject OLD_ID [--ticket T-NNNN]
                                                      the same, on a renamed record whose
                                                      base pass is filed under OLD_ID, an
                                                      id SUBJECT's record supersedes (T-0476)
    py reviews.py amend-brief SUBJECT PASS [--attempt F] [--ticket T] [--out-dir SCRATCH]
                                                      run B's bundle in amend mode: run A's
                                                      suggested dependencies and the amended
                                                      proof, never A's report (2026-11-20)
    py reviews.py reword-brief SUBJECT PASS (--old-file F | --old-text T)
                  [--new-file F | --new-text T] [--findings F_OR_TEXT ...]
                  [--ticket T] [--out-dir SCRATCH]    the reword run's brief bundle
                                                      (--out-dir: written to its own file,
                                                      <SCRATCH>/<subject>-<pass>/, #146)
    py reviews.py steps-json SUBJECT PASS [--attempt F]
                                                      write the attempt's step tree into the
                                                      pass folder (steps.json, #127) when the
                                                      proof is in the step form; prints JSON
                                                      (written, level1, skeleton, reason)
    py reviews.py snapshot SUBJECT PASS [--attest WORDS]
                                                      record the statement and proof run A
                                                      reviews (attempt.json, #176) when no
                                                      attempt file does (a paper statement);
                                                      prints JSON (reviewed, current, changed)
    py reviews.py abandon SUBJECT PASS --reason R     close an open pass with no decision
    py reviews.py list SUBJECT [--home H] [--json]    passes and their records

Layout (plan section 3.4): ``<expert home>/reviews/<ns>/<id-slug>/<pass>/`` holds
``A.md`` and ``B.md`` (verdicts landed by ``land_verdict.py``) and ``decision.md``
(the review-chair's record of the decision table's outcome), or ``abandoned.md`` for
a pass closed without one. ``new-pass`` notes the pass it opens as
``<subject dir>/.open/<pass>`` (outside the pass folder, which holds nothing but a
stepped proof's ``steps.json`` while a run is in flight), and refuses a second pass on the same statement while one is open -- a
pass folder or note with neither ``decision.md`` nor ``abandoned.md`` -- since two
concurrent passes on one statement are forbidden (verify/references/conclude.md).
``<id-slug>`` is the id with every character outside ``[A-Za-z0-9._-]`` turned into ``-``
(``paper:lem:strip-bound`` -> ``paper/lem-strip-bound``).

**Reword passes** (T-0347, the human's decision of 2026-10-12). A statement whose wording changed after a
pass decided CONFIRMED x2 gets one informed run, not a new blind pair. ``new-pass
--reword-of BASE`` refuses unless BASE (a pass of the same subject) holds runs A and B
whose decision table gives ``confirmed`` / ``confirmed-modulo`` and is not abandoned; it
opens ``<date>-<ticket>-reword`` and notes ``reword_of`` and ``base_hash`` in its
``.open`` note.

**A reword on a reword** (#127, the human's ruling of 2026-11-27: "rewording in general
should have the previous confirmed statement as reference"). BASE may also be a reword
pass whose run R the decision table confirms on its own chain, which must end in a
blind CONFIRMED x2 pass (``base_decision``). The old statement is then the wording that
R confirmed (its ``statement_hash`` is the new pass's ``base_hash``), so the word diff is
the last step only; the ``.open`` note adds ``root_pass``, ``root_hash`` and ``chain``,
and the bundle gives R the ``root_pass`` / ``root_hash`` lines to copy. ``reword-brief`` checks the old statement against ``base_hash`` and the
new one against it (it must differ), and writes the bundle the reword run reads: the
brief's fields (``run: R``, ``mode: reword``, ``base_pass``, ``base_hash``, the new
``statement_hash``), both statements, a word diff, the base pass's ``decision.md`` and
its two run records inlined (the run cannot read ``reviews/``: the blind guard still
closes it), and the findings that prompted the rewording. Write it outside
``reviews/`` (the session scratchpad).

**A stepped proof** (#127, phase 3c). At a pass's start the verify workflow runs
``steps-json``: the attempt's ``registry.py steps --json`` (its steps, hashes, item
closures and findings) is written to ``<pass>/steps.json`` when the proof is in the step
form, and kept when the pass already has one (a resumed pass: it records what run A
reviewed). The decision table reads it beside the runs (the per-step words against the
items) and a later repair diffs its step hashes against it. The command prints the
level-1 steps and the step skeleton (each step's assertion with its ``BY`` / ``DEF``)
that the workflow puts in the reviewers' brief; a proof without steps, or a statement
with no attempt file (a tex proof), writes nothing and says why.

**The item hashes of a structured record** (#200). ``new-pass`` writes them into
``<pass>/items.json`` (:func:`pass_items`): the run records carry the whole statement's
hash only. When a sibling item is reworded later, the pass still counts on an item whose
own hash and the ``shared`` hash (the text the items share) are unchanged.

**A paper statement's attempt** (#176). A notebook claim's proof is an attempt file, so
the attempt run A reviewed is a path the pass records in its repair ask; a paper label's
proof is the tex, which no file records. At a blind pass's start the verify workflow runs
``snapshot``: for a statement of the ``paper`` rule set it writes ``<pass>/attempt.json``
(the statement and the proof that follows it, as the Author plugin's ``statement.py``
reads them, with the proof's hash), kept on a resumed pass, and prints the pointer it
recorded (``reviewed``) beside the same read now (``current``) and whether the proof
hash ``changed``: a dependency amendment counts only when it did. A pass where a run
landed before any snapshot (opened before #176) records nothing, since the proof it
reviewed is not on record, unless ``--attest`` gives the human's words that the proof is
unchanged since run A. Until a run lands, a rerun rewrites the snapshot (a lost run A);
only an open pass takes one. Any other subject writes nothing.

**A renamed record** (T-0476, the human's decision of 2026-10-17: a label rename is a
rewording, given one reword run). The record's id is its label, so a rename makes a new
record that ``supersedes`` the old id, while the CONFIRMED x2 base pass stays in the old
id's folder. ``new-pass SUBJECT --reword-of BASE --base-subject OLD_ID`` reads the base
pass under ``OLD_ID``'s folder, and refuses unless ``OLD_ID`` is namespaced and
SUBJECT's current registry record supersedes it, directly or through the records it
supersedes (a chain of renames, #127; read through the registry engine, so an unreadable
record refuses too). The pass itself is opened under
SUBJECT, and its ``.open`` note records ``base_subject``; ``reword-brief`` reads the base
from there and tells run R to copy ``base_subject: OLD_ID`` into its VERDICT block, which
``land_verdict.py`` keeps and ``decision_table.py`` follows.
"""

import argparse
import datetime
import difflib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import _expert as ex  # noqa: E402
import decision_table as dt  # noqa: E402
from decision_table import statement_hash, statement_hash_forms  # noqa: E402

RE_SUBJECT = re.compile(r"^([a-z0-9][a-z0-9-]*):(.+)$")
RE_PASS = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def split_subject(subject):
    m = RE_SUBJECT.match(str(subject or "").strip())
    if not m:
        return None, None
    return m.group(1), m.group(2)


def reviews_root(home):
    return ex.home_path(home, ex.expert_config(home), "reviews", "reviews")


def subject_dir(home, subject):
    ns, cid = split_subject(subject)
    if not ns:
        return os.path.join(reviews_root(home), "_unsorted", ex.slug_id(subject or "unknown"))
    return os.path.join(reviews_root(home), ns, ex.slug_id(cid))


def pass_dir(home, subject, pass_name):
    p = pass_name if pass_name and RE_PASS.match(pass_name) else ex.slug_id(pass_name or "")
    return os.path.join(subject_dir(home, subject), p or "unpaired")


def bundle_path(scratch, subject, pass_name, kind="reword"):
    """Where a pass's brief bundle goes under the session's scratch folder ``scratch``:
    ``<scratch>/<subject slug>-<pass>/<kind>-bundle.md`` (``kind`` reword or amend). One
    file per claim and pass (#146: two reword passes run side by side in one session
    shared ``<scratch>/bundle.md``, and the second overwrote the first's)."""
    p = pass_name if pass_name and RE_PASS.match(pass_name) else ex.slug_id(pass_name or "")
    return os.path.join(scratch, "%s-%s" % (ex.slug_id(subject or "unknown"), p or "unpaired"),
                        "%s-bundle.md" % ex.slug_id(kind))


def _write_bundle(text, out=None, out_dir=None, subject="", pass_name="", kind="reword"):
    """Write a brief bundle to ``out``, or to its per-pass path under ``out_dir``
    (``bundle_path``), and print the path; with neither, print the bundle."""
    path = out or (bundle_path(out_dir, subject, pass_name, kind) if out_dir else None)
    if not path:
        print(text, end="")
        return
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(path.replace("\\", "/"))


def new_pass(ticket=None, now=None):
    now = now or datetime.datetime.now()
    if ticket:
        return "%s-%s" % (now.strftime("%Y-%m-%d"), ticket)
    return now.strftime("%Y-%m-%d-%H%M")


OPEN_DIR = ".open"
CLOSERS = ("decision.md", "abandoned.md")


def _closed(subject_path, name):
    return any(os.path.isfile(os.path.join(subject_path, name, f)) for f in CLOSERS)


def open_passes(home, subject):
    """The names of the subject's open passes: noted by ``new-pass`` or holding landed
    runs, with neither decision.md nor abandoned.md. Folders starting with ``_`` or
    ``.`` (``_unfiled``) are not passes."""
    d = subject_dir(home, subject)
    names = set()
    if os.path.isdir(d):
        for n in os.listdir(d):
            if n[:1] not in ("_", ".") and os.path.isdir(os.path.join(d, n)):
                names.add(n)
        if os.path.isdir(os.path.join(d, OPEN_DIR)):
            names.update(os.listdir(os.path.join(d, OPEN_DIR)))
    return sorted(n for n in names if not _closed(d, n))


class Refused(Exception):
    pass


REWORD_SUFFIX = "-reword"


def base_decision(home, subject, base):
    """``(A, B, result)`` of the base pass ``base`` of ``subject`` (for a renamed record,
    ``subject`` is the base_subject, the superseded id): its run records and its
    decision table. Raises Refused unless it is a CONFIRMED x2 pass (``confirmed`` /
    ``confirmed-modulo``), present and not abandoned, or (#127, the human's ruling of
    2026-11-27: a reword has the previous confirmed statement as reference) a reword pass
    whose run R the table confirms on its own chain back to a blind CONFIRMED x2 pass;
    then ``(R, None, result)``, ``result`` carrying ``chain``, ``root_pass`` and
    ``root_hash``. Either way ``A["statement_hash"]`` is the hash the base confirmed."""
    d = pass_dir(home, subject, base)
    a, b, notes = dt.base_records(None, base, d)
    if dt.is_link(a, b):
        sub = a.get("_base") or (None, None, [])
        res = dt.decide(a, None, base=sub[:2], base_notes=sub[2])
        if res["outcome"] not in ("confirmed", "confirmed-modulo"):
            why = "; ".join(x for x in res.get("anomalies") or [] if x) or res["summary"]
            raise Refused("the base pass %s of %s is a reword pass its decision table does "
                          "not confirm (it gives %s: %s): a reword stands only on a "
                          "confirmed pass whose chain ends in a CONFIRMED x2 blind pass; "
                          "run a full blind pass instead" % (base, subject, res["outcome"],
                                                            why))
        return a, None, res
    if a is None or b is None:
        raise Refused("the base pass %s of %s cannot carry a reword: %s%s"
                      % (base, subject, "; ".join(notes) or "its runs A and B are missing",
                         dt.elsewhere(d)))
    res = dt.decide(a, b)
    if res["outcome"] not in ("confirmed", "confirmed-modulo"):
        raise Refused("the base pass %s of %s is not CONFIRMED x2 (its table gives %s): a "
                      "reword needs a confirmed base; run a full blind pass instead"
                      % (base, subject, res["outcome"]))
    return a, b, res


def base_chain(res, base, base_hash):
    """``(chain, root_pass, root_hash)`` of a base pass's decision ``res`` (from
    ``base_decision``): the passes from the blind root to ``base``; for a blind base,
    ``base`` alone."""
    chain = list(res.get("chain") or [])
    if chain and res.get("mode") == "reword":
        return chain + [base], res.get("root_pass") or chain[0], res.get("root_hash") or ""
    return [base], base, base_hash


def _registry_store(ns):
    """The registry engine's store of namespace ``ns`` (its home from the workspace), or
    None when the engine or the home cannot be found. Raises nothing."""
    try:
        plugin = os.path.join(ex.ac.repo_root(), "academy")
        if plugin not in sys.path:
            sys.path.insert(0, plugin)
        from registry.core import federation, workspace as rws
        info = rws.namespaces().get(ns)
        home = info and info.get("home")
        if not home or not os.path.isdir(str(home)):
            return None
        return federation.store(ns, home)
    except Exception:        # an unreadable registry: the caller refuses
        return None


def registry_supersedes(subject):
    """The ids ``subject``'s current registry record lists in ``supersedes`` (a list),
    read through the registry engine; None when the engine, the namespace's home or the
    record cannot be found."""
    ns, name = split_subject(subject)
    if not ns:
        return None
    st = _registry_store(ns)
    try:
        rec = st.get(name) if st is not None else None
    except Exception:
        return None
    if rec is None:
        return None
    sup = rec.fields.get("supersedes")
    if isinstance(sup, (list, tuple)):
        return [str(x).strip() for x in sup if str(x or "").strip()]
    return [str(sup).strip()] if sup else []


def registry_bears_on(subject):
    """The ids ``subject``'s registry record lists in ``bears_on`` (a list; empty when the
    engine, the home or the record cannot be read). Raises nothing."""
    ns, name = split_subject(subject)
    st = _registry_store(ns) if ns else None
    try:
        rec = st.get(name) if st is not None else None
    except Exception:
        return []
    val = rec.fields.get("bears_on") if rec is not None else None
    if isinstance(val, (list, tuple)):
        return [str(x).strip() for x in val if str(x or "").strip()]
    return [str(val).strip()] if val else []


def registry_statement(subject):
    """``(text, hash)`` of ``subject``'s statement as the registry engine gives it -- the
    text ``py -m registry statement <ns:id>`` prints and ``claims_set_status`` checks a
    verdict's ``statement_hash`` against (T-0464, T-1179) -- or ``(None, None)`` when
    ``subject`` is not ``ns:id`` or the engine, its home or the record (by its exact id,
    not an alias) cannot be found. For a notebook record (``s1``, ``flat``) the text is
    the ``## Statement`` section *with* its heading line; for a paper label the whole
    LaTeX environment, ``\\begin``/``\\label``/``\\end`` included."""
    ns, name = split_subject(subject)
    if not ns:
        return None, None
    st = _registry_store(ns)
    if st is None:
        return None, None
    try:
        rid, exact = st.lookup(name)
        if rid is None or not exact:
            return None, None
        text = st.statement_text(rid)
        h = st.statement_hash(rid)
    except Exception:
        return None, None
    if text is None or not h:
        return None, None
    return text, h


def resolve_subject(subject):
    """``(registry id, why)`` of the record ``subject`` names (#166): the id itself, or the
    record it is another name of -- an old label the registry resolves (a notebook's
    ``aliases``), or for a paper a second ``\\label`` of the statement that carries the
    record's. The id is None when there is none, or more than one, and ``why`` says so. An id
    with an ending the registry only drops (``GEO-31b`` read as ``GEO-31``) is none."""
    ns, name = split_subject(subject)
    if not ns:
        return None, "%r is not a namespaced id (ns:id)" % subject
    st = _registry_store(ns)
    if st is None:
        return None, "the registry of %s cannot be read (no home, or no engine)" % ns
    try:
        rid, _exact = st.lookup(name)
        if rid is not None and _ending_dropped(st, name):
            return None, "%s is no record of %s (%s:%s, without the ending, is another statement)" % (
                subject, ns, ns, rid)
        if rid is not None:
            return "%s:%s" % (ns, rid), ""
        named = _same_environment(ns, st, name)
    except Exception as exc:
        return None, "the registry of %s cannot be read (%s)" % (ns, exc)
    if len(named) == 1:
        return "%s:%s" % (ns, named[0]), ""
    if named:
        return None, "%s stands on the statement of several records (%s): name one" % (
            subject, ", ".join("%s:%s" % (ns, n) for n in named))
    return None, "no record of %s has the id or the old label %s" % (ns, name)


def _ending_dropped(st, name):
    """Whether the notebook found ``name`` only by dropping its last letter or prime
    (``s1kb.lookup``): the name itself is neither an id nor an old label."""
    kb = getattr(st, "kb", None)
    if kb is None or name in st.records:
        return False
    from registry.profiles import s1kb
    return s1kb.normalize(name) not in kb.by_norm


#: the statement environments of a paper whose ``author.theorems.all`` names none (pinned.py's)
STATEMENT_ENVS = ("thm", "prop", "lem", "fact", "cor", "conj", "defn", "rmk", "ex", "exc", "exer",
                  "quest", "claim", "claim*", "problem", "case")
_RE_COMMENT = re.compile(r"(?<!\\)((?:\\\\)*)%[^\n]*")
_RE_VERBATIM = re.compile(r"\\begin\{(verbatim\*?|lstlisting|minted|comment)\}.*?\\end\{\1\}", re.S)
_RE_ENV_OR_LABEL = re.compile(r"\\(begin|end|label)\s*\{([^{}]*)\}")


#: the labels of a statement's parts, never another name of the statement
_PART_LABELS = ("it:", "eq:", "diag:", "fig:", "tab:", "sec:")


def statement_labels(text, envs=STATEMENT_ENVS):
    """``[[label]]``: for each statement environment of a LaTeX ``text``, the labels that stand
    directly in it, between its ``\\begin`` and the ``\\end`` that matches it. Not a label of a
    list or an equation inside it (``it:``, ``eq:``, .. wherever they stand), or one of an
    environment never closed."""
    out, stack = [], []
    for m in _RE_ENV_OR_LABEL.finditer(_RE_VERBATIM.sub("", _RE_COMMENT.sub(r"\1", text))):
        kind, name = m.group(1), m.group(2).strip()
        if kind == "begin":
            stack.append((name, []))
        elif kind == "label":
            if stack and not name.startswith(_PART_LABELS):
                stack[-1][1].append(name)
        elif any(e == name for e, _ls in stack):
            while stack[-1][0] != name:
                stack.pop()
            env, labels = stack.pop()
            if env in envs and labels:
                out.append(labels)
    return out


def _same_environment(ns, st, label):
    """The records of the paper ``ns`` whose own label stands on the statement that carries
    ``label`` too (:func:`statement_labels`)."""
    from registry.profiles import fsl
    if _namespace_home(ns)[1] != "paper":
        return []
    try:
        named = ((ex.ac.load_config(str(st.home)).get("author") or {}).get("theorems") or {}).get("all") or []
    except ex.ac.AcademyError:
        named = []
    envs = set(STATEMENT_ENVS) | set(named)
    return sorted({x for t in fsl._paper_texts(st.home) for ls in statement_labels(t, envs)
                   if label in ls for x in ls if x in st.records})


def _other_name(subject):
    """The refusal for a ``subject`` that is only another name of a record, or an id with an
    ending no record has; '' otherwise."""
    rid, why = resolve_subject(subject)
    if rid is None:
        return why if "without the ending" in why else ""
    if rid == str(subject).strip():
        return ""
    return "%s is another name of %s: use that id (a pass and its runs are filed under it)" % (subject, rid)


def supersedes_closure(subject, supersedes_of=None, limit=64):
    """The ids ``subject``'s record supersedes, directly or through the records it
    supersedes (a chain of renames), each read as given and in the superseding record's
    namespace (a bare ``lem:x`` in a paper record is ``paper:lem:x``). None when
    ``subject``'s own record cannot be read; a superseded record that cannot be read
    ends its branch. ``supersedes_of`` (id -> list or None) replaces the registry
    lookup."""
    look = supersedes_of or registry_supersedes
    first = look(subject)
    if first is None:
        return None
    out, todo, sup = set(), [], first
    cur = subject
    while True:
        ns = split_subject(cur)[0]
        for x in sup or []:
            x = str(x or "").strip()
            for q in {x} | ({"%s:%s" % (ns, x)} if ns and not x.startswith(ns + ":")
                           else set()):
                if q and q != subject and q not in out:
                    out.add(q)
                    todo.append(q)
        if not todo or len(out) >= limit:
            return out
        cur = todo.pop(0)
        try:
            sup = look(cur)
        except Exception:        # an unreadable superseded record ends its branch
            sup = None


def check_base_subject(subject, base_subject, supersedes_of=None):
    """Refused unless ``base_subject`` is a namespaced id that ``subject``'s record
    supersedes (T-0476), directly or through a chain of renames (#127,
    ``supersedes_closure``). ``supersedes_of`` (subject -> list or None) replaces the
    registry lookup."""
    if not split_subject(base_subject)[0]:
        raise Refused("--base-subject %r is not a namespaced id (ns:id): the id "
                      "the base pass is filed under" % base_subject)
    if base_subject == subject:
        return
    full = supersedes_closure(subject, supersedes_of)
    if full is None:
        raise Refused("cannot read %s's registry record, so its supersedes cannot be "
                      "checked: a base pass of %s counts only for a record that "
                      "supersedes it" % (subject, base_subject))
    if base_subject not in full:
        sup = (supersedes_of or registry_supersedes)(subject) or []
        raise Refused("%s's record does not supersede %s, directly or through the records "
                      "it supersedes (it lists %s): a base pass filed under another id "
                      "counts only for the record that supersedes it"
                      % (subject, base_subject, ", ".join(sup) or "none"))


def open_pass(home, subject, ticket=None, now=None, reword_of=None, base_subject=None,
              supersedes_of=None):
    """Open a pass on ``subject`` and return its name; the same name again if that pass
    is already open (a rerun of the same step), and the name of the subject's one open
    pass when it was opened for the same ``ticket`` (a rerun on another day, #89).
    Raises Refused while another pass on the subject is open. ``reword_of`` opens a reword pass on that base pass (T-0347);
    refused unless the base is CONFIRMED x2, or a confirmed reword pass chained to one
    (#127; ``base_decision``). The ``.open`` note records ``reword_of``, ``base_hash``
    (the hash the base confirmed), the chain's ``root_pass`` / ``root_hash`` and
    ``chain`` (root first). ``base_subject``
    (T-0476) reads the base pass under that id instead, refused unless ``subject``'s
    record supersedes it (``check_base_subject``). A pass abandoned under the name is never
    given back: the name takes ``-2``, ``-3``, ... (before ``-reword``; #171)."""
    name = new_pass(ticket, now)
    base_hash = None
    chain = None
    if base_subject and not reword_of:
        raise Refused("--base-subject names where a reword's base pass is filed: give "
                      "--reword-of <base pass> too")
    if reword_of:
        if base_subject:
            check_base_subject(subject, base_subject, supersedes_of)
        a, _b, res = base_decision(home, base_subject or subject, reword_of)
        base_hash = a.get("statement_hash") or ""
        chain = base_chain(res, reword_of, base_hash)
    name = _not_abandoned(home, subject, name, REWORD_SUFFIX if reword_of else "")
    others = [p for p in open_passes(home, subject) if p != name]
    mine = [p for p in others if ticket and _pass_ticket(home, subject, p) == ticket
            and p.endswith(REWORD_SUFFIX) == bool(reword_of)]
    if ticket and others and others == mine and len(mine) == 1:
        # #89: a rerun of this ticket on another day resumes its own open pass (the runs
        # already landed there are concluded, not relaunched) instead of being refused
        return mine[0]
    if others:
        raise Refused("%s already has an open pass %s (no decision.md): conclude it, or "
                      "close it with `reviews.py abandon %s %s --reason ...`, before "
                      "opening another; two concurrent passes on one statement are "
                      "never run" % (subject, ", ".join(others), subject, others[0]))
    d = os.path.join(subject_dir(home, subject), OPEN_DIR)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("ticket: %s\nopened: %s\n" % (ticket or "none",
                                                (now or datetime.datetime.now())
                                                .strftime("%Y-%m-%d %H:%M")))
        if reword_of:
            fh.write("reword_of: %s\nbase_hash: %s\n" % (reword_of, base_hash))
            fh.write("root_pass: %s\nroot_hash: %s\nchain: %s\n"
                     % (chain[1], chain[2], " -> ".join(chain[0])))
        if base_subject:
            fh.write("base_subject: %s\n" % base_subject)
    return name


def _not_abandoned(home, subject, name, suffix=""):
    """``name + suffix``, or ``name-2`` + ``suffix``, ... : the first that is no abandoned
    pass of ``subject`` (#171: a rerun of the ticket on the day its pass was abandoned got
    the closed folder back, with the runs the abandoning set aside)."""
    n, out = 1, name + suffix
    while os.path.isfile(os.path.join(subject_dir(home, subject), out, "abandoned.md")):
        n += 1
        out = "%s-%d%s" % (name, n, suffix)
    return out


def _pass_ticket(home, subject, pass_name):
    """The ticket a pass was opened for: its ``.open`` note's ``ticket:``, else the
    ``T-NNNN`` its name ends with (before ``-2`` and ``-reword``); '' when neither says."""
    t = pass_note(home, subject, pass_name).get("ticket", "")
    if t and t != "none":
        return t
    m = re.search(r"(T-\d{4,})(?:-\d+)?(?:%s)?$" % re.escape(REWORD_SUFFIX), pass_name)
    return m.group(1) if m else ""


def pass_note(home, subject, pass_name):
    """The ``key: value`` lines of the pass's ``.open`` note ({} when there is none)."""
    p = os.path.join(subject_dir(home, subject), OPEN_DIR, pass_name)
    out = {}
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as fh:
            for ln in fh.read().splitlines():
                k, sep, v = ln.partition(":")
                if sep:
                    out[k.strip()] = v.strip()
    return out


def word_diff(old, new):
    """``old`` -> ``new`` word by word: ``[-removed-]`` and ``{+added+}``, as git's
    ``--word-diff=plain``."""
    a, b = str(old or "").split(), str(new or "").split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False) \
            .get_opcodes():
        if op == "equal":
            out.extend(a[i1:i2])
            continue
        if i2 > i1:
            out.append("[-%s-]" % " ".join(a[i1:i2]))
        if j2 > j1:
            out.append("{+%s+}" % " ".join(b[j1:j2]))
    return " ".join(out)


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def reword_brief(home, subject, pass_name, old_text, new_text, findings=(), ticket=None,
                 current=None, proof_file=None, base_proof_file=None):
    """The reword run's brief bundle (Markdown). Raises Refused when ``pass_name`` is not
    a reword pass, its base is not CONFIRMED x2, the old statement's hash is not the base
    pass's, or the statement did not change.

    ``current`` (subject -> ``(text, hash)`` or ``(None, None)``, the CLI's is
    :func:`registry_statement`) is the registry's statement now (T-0464): ``new_text``
    None takes its text, and a given ``new_text`` must hash like it, since the reword
    verdict's ``statement_hash`` is checked against that hash when a status is set.
    Without ``current``, or when it cannot read ``subject``, a given text is taken as
    is.

    ``proof_file`` (#147, the human's ruling of 2026-11-28: after a reword GAP the next review is a reword
    against the last confirmed statement, even if the proof was rewritten): the proof as it
    stands, when it changed since the base pass; it is inlined with ``base_proof_file``
    (the proof the base pass reviewed, when it exists), and R is told the proof changed. A
    named file that is missing, or a base proof without the proof now, is refused."""
    for what, f in (("--proof-file", proof_file), ("--base-proof-file", base_proof_file)):
        if f and not os.path.isfile(f):
            raise Refused("%s %s is not a file" % (what, f))
    if base_proof_file and not proof_file:
        raise Refused("--base-proof-file needs --proof-file: the base pass's proof is given "
                      "only to compare with the proof as it stands")
    note = pass_note(home, subject, pass_name)
    base = note.get("reword_of")
    if not base:
        raise Refused("%s of %s is not a reword pass (open one with `new-pass %s "
                      "--reword-of <base pass>`)" % (pass_name, subject, subject))
    base_subject = note.get("base_subject") or ""
    a, b, res = base_decision(home, base_subject or subject, base)
    base_hash = a.get("statement_hash") or ""
    chain, root_pass, root_hash = base_chain(res, base, base_hash)
    if current is not None:
        cur_text, cur_h = current(subject)
        if new_text is None:
            if cur_h is None:
                raise Refused("the registry engine cannot read the statement of %s: give "
                              "the new statement with --new-file" % subject)
            new_text = cur_text
        elif cur_h is not None and statement_hash(new_text) != cur_h:
            raise Refused("the new statement hashes to %s, but the registry's statement "
                          "of %s hashes to %s (`reviews.py hash --claim %s`): a reword "
                          "verdict on that text could not ground a status change; omit "
                          "--new-file/--new-text to take the registry's text"
                          % (statement_hash(new_text), subject, cur_h, subject))
    elif new_text is None:
        raise Refused("no new statement given")
    old_h, new_h = statement_hash(old_text), statement_hash(new_text)
    # a base_hash stored before 2026-12-02 was taken with the notes, comments, labels and
    # environment name: it is matched in any of the text's forms
    if base_hash not in statement_hash_forms(old_text):
        raise Refused("the old statement hashes to %s, not the base pass's base_hash %s: "
                      "give the statement exactly as the base pass reviewed it"
                      % (old_h, base_hash))
    if new_h == old_h or base_hash in statement_hash_forms(new_text):
        if new_h == base_hash:
            raise Refused("the statement did not change (its hash is base_hash %s): the "
                          "base pass's decision applies; no reword pass is needed"
                          % base_hash)
        raise Refused("the statement did not change: it matches the base pass (legacy hash "
                      "form): base_hash %s was taken before 2026-12-02 with the notes, "
                      "comments, own labels and environment name, which no longer count "
                      "(its hash now %s); the base pass's decision applies; no reword pass "
                      "is needed" % (base_hash, new_h))
    if ticket is None:
        t = note.get("ticket")
        ticket = t if t and t != "none" else None
    bdir = pass_dir(home, base_subject or subject, base)
    dec = os.path.join(bdir, "decision.md")
    out = ["# Reword review bundle: %s" % subject, "",
           "You are run R of a reword pass (mode: reword). You are not blind to the base "
           "pass: it is inlined below. Judge whether the proof as reviewed still covers "
           "the new wording (rigor-reviewer, \"Reword mode\").", "",
           "Copy these into your VERDICT block unchanged:", "", "```",
           "subject: %s" % subject, "pass: %s" % pass_name, "run: R", "mode: reword",
           "base_pass: %s" % base, "base_hash: %s" % base_hash]
    if base_subject:
        out.append("base_subject: %s" % base_subject)
    if len(chain) > 1:
        out += ["root_pass: %s" % root_pass, "root_hash: %s" % root_hash]
    out += ["statement_hash: %s" % new_h, "ticket: %s" % (ticket or "none"), "```", ""]
    if len(chain) > 1:
        out += ["The base pass is itself a reword pass (#127): it confirmed the wording "
                "shown below as reviewed, and its chain goes back to the blind CONFIRMED "
                "x2 pass %s (on %s): %s. The change to judge is only the last step, from "
                "that confirmed wording to the statement now." % (root_pass, root_hash,
                                                                  " -> ".join(chain)), ""]
    if base_subject:
        out += ["The statement's record supersedes %s (a renamed label): the base pass "
                "was filed under that id, and reviewed the statement as it then read."
                % base_subject, ""]
    out += ["Base pass outcome (decision table): %s; modulo: %s"
            % (res["outcome"], ", ".join(res["modulo"]) or "none"), "",
            "## The statement as reviewed (base_hash %s)" % base_hash, "",
            str(old_text).strip(), "",
            "## The statement now (statement_hash %s)" % new_h, "", str(new_text).strip(),
            "", "## The change, word by word ([-removed-] {+added+})", "",
            word_diff(old_text, new_text), ""]
    if proof_file:
        out += ["The proof changed since the base pass (#147: after a reword GAP the next "
                "review is a reword against the last confirmed statement, even if the proof "
                "was rewritten). The base runs below reviewed the earlier proof: use them as "
                "a map, and review every step of the proof now that differs from the one "
                "they reviewed in full, as a blind reviewer would (rigor-reviewer, \"Reword "
                "mode\").", "",
                "## The proof now (`%s`)" % str(proof_file).replace("\\", "/"), "",
                _read(proof_file).strip(), ""]
        if base_proof_file:
            out += ["## The proof as the base pass reviewed it (`%s`)"
                    % str(base_proof_file).replace("\\", "/"), "",
                    _read(base_proof_file).strip(), ""]
        else:
            out += ["## The proof as the base pass reviewed it", "",
                    "(not given: compare with the base runs' reports)", ""]
    sections = [("The base pass's decision", dec)] + \
        [("The base pass's run %s" % r.get("run"), r.get("file")) for r in (a, b)
         if r is not None]
    for title, path in sections:
        shown = str(path or "").replace("\\", "/")
        out += ["## %s (`%s`)" % (title, shown), ""]
        out += [_read(path).strip() if path and os.path.isfile(path)
                else "(missing: %s)" % shown, ""]
    out += ["## The findings that prompted the rewording", ""]
    if not findings:
        out += ["(none given)", ""]
    for f in findings:
        if os.path.isfile(f):
            out += ["### `%s`" % f.replace("\\", "/"), "", _read(f).strip(), ""]
        else:
            out += ["- %s" % f, ""]
    return "\n".join(out).rstrip() + "\n"


def amend_brief(home, subject, pass_name, attempt=None, ticket=None, current=None):
    """Run B's bundle in amend mode (the human's design, 2026-11-20): the pass's run A is
    CONFIRMED with ``add_dependency``; the producer added those to the proof and to
    ``depends_on``; run B reviews the amended proof, told the suggestion only. Never A's
    report, verdict or findings: B stays blind to everything but what was added.

    ``attempt`` is the amended proof: a file (inlined) or a pointer (given as is).
    ``current`` (subject -> ``(text, hash)``, the CLI's is :func:`registry_statement`):
    when it reads the statement, its hash must still be run A's (an amendment never
    rewords the statement). Raises Refused when run A is missing, is not CONFIRMED with a
    suggestion, run B has landed, or the statement moved."""
    d = pass_dir(home, subject, pass_name)
    a_path = os.path.join(d, "A.md")
    if not os.path.isfile(a_path):
        raise Refused("the pass %s of %s has no run A" % (pass_name, subject))
    if any(f == "B.md" or f.startswith("B-") for f in os.listdir(d)):
        raise Refused("run B of %s has already landed: no amend run to brief" % pass_name)
    a = dt.read_record(a_path)
    res = dt.decide(a)
    if res["outcome"] != "awaiting-amendment":
        raise Refused("run A of %s is not CONFIRMED with a suggested dependency (its table "
                      "gives %s): an amend run has no base" % (pass_name, res["outcome"]))
    deps = res["add_dependency"]
    h = a.get("statement_hash") or ""
    note = ""
    if current is not None:
        cur_text, cur_h = current(subject)
        if cur_h is None:
            note = ("(the registry's statement of %s could not be read here: its hash was "
                    "not re-checked against run A's)" % subject)
        elif cur_h != h and h not in statement_hash_forms(cur_text or ""):
            raise Refused("the statement of %s hashes to %s now, not run A's %s: an "
                          "amendment adds dependencies, it never rewords the statement; "
                          "the pass cannot carry it" % (subject, cur_h, h))
    if ticket is None:
        t = pass_note(home, subject, pass_name).get("ticket") or _pass_ticket(home, subject,
                                                                             pass_name)
        ticket = t if t and t != "none" else None
    out = ["# Amend review bundle: %s" % subject, "",
           "You are run B of this pass, in amend mode (rigor-reviewer, \"Amend mode\"). "
           "The first review of this proof found it complete given dependencies it did not "
           "list; the producer has added exactly those to the proof and to the claim's "
           "depends_on. That suggestion is all you are told of the first review. Review the "
           "amended proof in full.", "",
           "Copy these into your VERDICT block unchanged:", "", "```",
           "subject: %s" % subject, "pass: %s" % pass_name, "run: B", "mode: amend",
           "base_pass: %s" % pass_name, "base_hash: %s" % h,
           "amended_with: %s" % ", ".join(deps), "statement_hash: %s" % h,
           "ticket: %s" % (ticket or "none"), "```", ""]
    if note:
        out += [note, ""]
    out += ["## The dependencies added", ""] + ["- %s" % x for x in deps] + [""]
    out += ["## The amended proof", ""]
    if attempt and os.path.isfile(attempt):
        out += ["### `%s`" % attempt.replace("\\", "/"), "", _read(attempt).strip(), ""]
    elif attempt:
        out += ["It is at `%s` (read it there)." % str(attempt).replace("\\", "/"), ""]
    else:
        out += ["(where the brief says the proof lives)", ""]
    return "\n".join(out).rstrip() + "\n"


def abandon_pass(home, subject, pass_name, reason, now=None):
    if pass_name not in open_passes(home, subject):
        raise Refused("%s has no open pass %r" % (subject, pass_name))
    path = os.path.join(pass_dir(home, subject, pass_name), "abandoned.md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("---\nsubject: %s\npass: %s\nabandoned: %s\n---\n\n%s\n"
                 % (subject, pass_name, (now or datetime.datetime.now())
                    .strftime("%Y-%m-%d"), reason.strip()))
    return path


def recorded_outcome(d):
    """The outcome the pass folder ``d``'s decision.md records ('' when none): the registry
    engine's reading (``registry.core.stale.recorded_outcome``), so this and ``registry.py
    stale`` never read a decision differently; '' when the engine cannot be found."""
    try:
        plugin = os.path.join(ex.ac.repo_root(), "academy")
        if plugin not in sys.path:
            sys.path.insert(0, plugin)
        from registry.core import stale
        return stale.recorded_outcome(d)
    except Exception:        # noqa: BLE001 -- no engine: nothing recorded is read
        return ""


STEPS_FILE = dt.STEPS_FILE


def _registry_cli():
    return os.path.join(ex.ac.repo_root(), "academy", "scripts", "registry.py")


def registry_steps(subject, attempt=None):
    """``(code, stdout, stderr)`` of ``registry.py --repo <the namespace's home> steps
    SUBJECT --json [--attempt F]``: the step tree as the registry engine reads it (exit 1
    with JSON on a violation, 2 when no record or attempt is found)."""
    import subprocess
    ns, _name = split_subject(subject)
    repo = None
    try:
        plugin = os.path.join(ex.ac.repo_root(), "academy")
        if plugin not in sys.path:
            sys.path.insert(0, plugin)
        from registry.core import workspace as rws
        info = rws.namespaces().get(ns) if ns else None
        repo = info and info.get("home")
    except Exception:        # no workspace: the attempt alone, from the cwd
        repo = None
    cmd = [sys.executable, _registry_cli(), "--repo", str(repo or os.getcwd()), "steps",
           subject, "--json"] + (["--attempt", os.path.abspath(attempt)] if attempt else [])
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        return 2, "", str(exc)
    return p.returncode, p.stdout, p.stderr


def step_skeleton(data):
    """The step skeleton of a ``steps.json`` (design section 4: the reviewer's starting
    ledger): one line per step, indented by level, its assertion with its ``BY`` and
    ``DEF``, a ``[GAP]`` the prover wrote; then each item's proving step."""
    out = []
    for s in data.get("steps") or ():
        what = "QED" if s.get("kind") == "qed" else " ".join(str(s.get("assertion") or "")
                                                              .split())
        line = "  " * (int(s.get("level") or 1) - 1) + "%s %s" % (s.get("name"), what)
        if s.get("by"):
            line += "  BY " + ", ".join(s["by"])
        if s.get("def"):
            line += "  DEF " + ", ".join(s["def"])
        if s.get("gap"):
            line += "  [GAP]"
        out.append(line)
    items = {k: v.get("step") for k, v in (data.get("items") or {}).items()
             if isinstance(v, dict)}
    if items:
        out.append("items: " + "; ".join("%s <- %s" % (k, v or "the top-level QED")
                                         for k, v in items.items()))
    return "\n".join(out)


def pass_steps(home, subject, pass_name, attempt=None, runner=None):
    """Write the attempt's ``steps.json`` into the pass folder (#127, phase 3c) and return
    ``{"written", "kept", "attempt", "form", "level1", "violations", "skeleton",
    "reason"}``: ``written`` the file's path ('' when nothing was written: a proof without
    steps, no attempt file, an unreadable tree; ``reason`` says which), ``kept`` when the
    pass already had one (it is never rewritten: it records what run A reviewed).
    ``runner(subject, attempt)`` replaces :func:`registry_steps`."""
    path = os.path.join(pass_dir(home, subject, pass_name), STEPS_FILE)
    out = {"written": "", "kept": False, "attempt": "", "form": "", "level1": [],
           "violations": 0, "skeleton": "", "reason": ""}
    if os.path.isfile(path):
        data = dt.read_steps(path)
        if not data or data.get("_error"):
            out["reason"] = "the pass's %s cannot be read (%s): not rewritten" % (
                STEPS_FILE, (data or {}).get("_error") or "empty")
            return out
        out["kept"] = True
    else:
        code, stdout, stderr = (runner or registry_steps)(subject, attempt)
        try:
            data = json.loads(stdout) if stdout.strip() else None
        except ValueError:
            data = None
        if not isinstance(data, dict):
            out["reason"] = ("no step tree for %s (%s): no %s" % (
                subject, " ".join(str(stderr or "").split())[:300] or "exit %s" % code,
                STEPS_FILE))
            return out
        if not data.get("steps"):
            out["reason"] = ("the attempt %s is not in the step form: no %s"
                             % (data.get("attempt") or "?", STEPS_FILE))
            out["attempt"] = data.get("attempt") or ""
            return out
        plugin = os.path.join(ex.ac.repo_root(), "academy")
        if plugin not in sys.path:
            sys.path.insert(0, plugin)
        from registry.core import steps as rsteps
        rsteps.write_steps_json(path, data)
    out["written"] = path.replace("\\", "/")
    out["attempt"] = data.get("attempt") or ""
    out["form"] = data.get("form") or ""
    out["level1"] = [s["name"] for s in data.get("steps") or ()
                     if int(s.get("level") or 1) == 1]
    out["violations"] = sum(1 for f in data.get("findings") or ()
                            if (f or {}).get("level") == "V")
    out["skeleton"] = step_skeleton(data)
    return out


SNAPSHOT_FILE = "attempt.json"
#: a run record in a pass folder (land_verdict.py: A.md, A-2.md, A-noverdict.md)
RE_RUN_FILE = re.compile(r"^[ABR](?:-[^\\/]+)?\.md$")


def _namespace_home(ns):
    """``(home, rule set)`` of namespace ``ns``: its home in workspace.json (None when it
    has none) and the registry rule set (``paper``, ``notebook``, ``lab``; '' when the
    engine cannot be found)."""
    if not ns:
        return None, ""
    try:
        plugin = os.path.join(ex.ac.repo_root(), "academy")
        if plugin not in sys.path:
            sys.path.insert(0, plugin)
        from registry.core import workspace as rws
        info = rws.namespaces().get(ns) or {}
        home = info.get("home")
        return (str(home) if home else None), rws.rule_set(ns, home)
    except Exception:        # no workspace or engine: not a tex statement we can read
        return None, ""


def statement_cli(label, home):
    """``(code, stdout, stderr)`` of the Author plugin's ``statement.py <label> --proof
    --json --home <home>``: the statement's environment and the proof that follows it."""
    import subprocess
    cmd = [sys.executable, os.path.join(ex.ac.repo_root(), "author", "scripts",
                                        "statement.py"), label, "--proof", "--json",
           "--home", str(home)]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        return 2, "", str(exc)
    return p.returncode, p.stdout, p.stderr


def tex_statement(subject, runner=None):
    """``(is_tex, rec, why)`` for ``subject`` (#176). ``is_tex``: its namespace's rule set
    is ``paper``, so its proof lives in the tex and no proof attempt file records it.
    ``rec``: ``{file, lines, proof_file, proof_lines, statement, proof}`` as the Author
    plugin's ``statement.py`` reads them now (the proof that follows the statement, or one
    elsewhere that names it; ``proof_lines`` None and ``proof`` '' when there is none), or
    None with ``why``.
    ``runner(label, home)`` replaces :func:`statement_cli`."""
    ns, name = split_subject(subject)
    home, rules = _namespace_home(ns)
    if rules != "paper":
        return False, None, ""
    if not home:
        return True, None, "the paper namespace %s has no home in workspace.json" % ns
    code, stdout, stderr = (runner or statement_cli)(name, home)
    try:
        data = json.loads(stdout) if str(stdout or "").strip() else None
    except ValueError:
        data = None
    found = (data.get("found") or []) if isinstance(data, dict) else []
    if not found:
        return True, None, ("statement.py found no statement labelled %s in %s (%s)" % (
            name, home, " ".join(str(stderr or "").split())[:300] or "exit %s" % code))
    r = found[0]
    proof = r.get("proof") or {}
    return True, {"file": r.get("file") or "", "lines": r.get("lines") or [],
                  "proof_file": proof.get("file") or r.get("file") or "",
                  "proof_lines": proof.get("lines") or None,
                  "statement": r.get("text") or "", "proof": proof.get("text") or ""}, ""


def _snapshot_id(rec, h):
    """How a snapshot names the attempt: ``<file> lines A-B, proof lines C-D (proof hash
    H)``, the pointer a brief and a repair ask can give."""
    lines = rec.get("lines") or ["?", "?"]
    pl = rec.get("proof_lines")
    pf = rec.get("proof_file") or ""
    where = "proof %s lines" % pf if pf and pf != rec.get("file") else "proof lines"
    return "%s lines %s-%s, %s (proof hash %s)" % (
        rec.get("file") or "?", lines[0], lines[-1],
        "%s %s-%s" % (where, pl[0], pl[-1]) if pl else "no proof environment follows", h)


def pass_snapshot(home, subject, pass_name, attest=None, runner=None, now=None):
    """Record the statement and proof run A reviews when no proof attempt file does (#176:
    a paper label, whose proof is the tex), as ``<pass>/attempt.json``, and say whether
    the proof changed since. Returns ``{"tex", "written", "kept", "attested",
    "has_proof", "reviewed", "reviewed_hash", "current", "current_hash", "changed",
    "reason"}`` (no texts: they stay in the file; ``has_proof``: the snapshot holds a
    proof, or with none on record, one follows the statement now). ``reviewed`` is the
    snapshot's pointer (``_snapshot_id``), ``current`` the same read now; ``changed`` is
    true when the stored proof text, hashed now, differs from the proof now.

    Raises Refused unless ``pass_name`` is an open pass of ``subject`` (``new-pass``
    opened it; no decision.md or abandoned.md). Until a run lands the snapshot is
    (re)written on every call, so a rerun after a lost run A records what the next A
    reviews; once one has landed it is kept and never rewritten. A pass where a run landed
    before any snapshot (opened before #176) has the proof it reviewed off record, and
    nothing is written unless ``attest`` (the human's words that the proof is unchanged
    since run A) is given. A subject that is not a tex statement (a notebook or lab claim,
    whose attempt file the prepare stage reports) writes nothing."""
    attest = str(attest or "").strip()
    if pass_name not in open_passes(home, subject):
        raise Refused("%s has no open pass %r (new-pass opens one; a concluded or "
                      "abandoned pass takes no snapshot)" % (subject, pass_name))
    out = {"tex": False, "written": "", "kept": False, "attested": "", "has_proof": False,
           "reviewed": "", "reviewed_hash": "", "current": "", "current_hash": "",
           "changed": False, "reason": ""}
    is_tex, rec, why = tex_statement(subject, runner)
    if not is_tex:
        out["reason"] = ("%s is not a paper statement: its proof attempt file is the "
                         "attempt (the prepare stage reports it); no %s"
                         % (subject, SNAPSHOT_FILE))
        return out
    out["tex"] = True
    if rec is not None:
        out["current_hash"] = statement_hash(rec["proof"])
        out["current"] = _snapshot_id(rec, out["current_hash"])
        out["has_proof"] = bool(rec["proof_lines"])     # the snapshot's, once there is one
    d = pass_dir(home, subject, pass_name)
    path = os.path.join(d, SNAPSHOT_FILE)
    landed = sorted(f for f in (os.listdir(d) if os.path.isdir(d) else ())
                    if RE_RUN_FILE.match(f))
    reasons = []
    snap = None
    if os.path.isfile(path) and (landed or rec is None):
        try:
            with open(path, encoding="utf-8") as fh:
                snap = json.load(fh)
        except (OSError, ValueError) as exc:
            out["reason"] = "the pass's %s cannot be read (%s): not rewritten" % (
                SNAPSHOT_FILE, exc)
            return out
        out["kept"] = True
        if attest:
            reasons.append("a snapshot is on record: the attestation is not taken")
    elif rec is None:
        out["reason"] = "%s: no %s" % (why, SNAPSHOT_FILE)
        return out
    elif landed and not attest:
        out["reason"] = (
            "run(s) %s landed in the pass %s before any snapshot (a pass opened before "
            "#176): the proof run A reviewed is not on record, and a snapshot taken now "
            "may not be it; only the human's word that the proof is unchanged since run A "
            "records it (reviews.py snapshot %s %s --attest <their words>), else a fresh "
            "pass" % (", ".join(landed), pass_name, subject, pass_name))
        return out
    else:
        snap = {"subject": subject, "pass": pass_name,
                "taken": (now or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M"),
                "attested": attest if landed else "",
                "statement_hash": registry_statement(subject)[1] or "",
                "file": rec["file"], "lines": rec["lines"], "proof_file": rec["proof_file"],
                "proof_lines": rec["proof_lines"],
                "proof_hash": out["current_hash"], "attempt": out["current"],
                "statement": rec["statement"], "proof": rec["proof"]}
        os.makedirs(d, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(snap, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
        out["written"] = path.replace("\\", "/")
    out["attested"] = str(snap.get("attested") or "")
    out["has_proof"] = bool(snap.get("proof_lines"))
    out["reviewed"] = str(snap.get("attempt") or "")
    # the stored text, hashed now: what run A was given, whatever hash was stored with it
    out["reviewed_hash"] = (statement_hash(snap["proof"]) if isinstance(snap.get("proof"), str)
                            else str(snap.get("proof_hash") or ""))
    out["changed"] = bool(out["reviewed_hash"] and out["current_hash"]
                          and out["reviewed_hash"] != out["current_hash"])
    if not out["has_proof"]:
        reasons.append("no proof environment follows the statement: the snapshot holds "
                       "the statement alone, so an amended proof cannot be recognised")
    if rec is None:
        reasons.append("the proof cannot be read now (%s)" % why)
    out["reason"] = "; ".join(reasons)
    return out


def list_passes(home, subject):
    """Every pass folder of ``subject``, oldest first: ``{"pass", "dir", "files",
    "outcome", "abandoned"}`` (``outcome``: what its decision.md records, #147)."""
    d = subject_dir(home, subject)
    out = []
    if not os.path.isdir(d):
        return out
    for p in sorted(os.listdir(d)):
        full = os.path.join(d, p)
        if os.path.isdir(full):
            files = sorted(os.listdir(full))
            out.append({"pass": p, "dir": full.replace("\\", "/"), "files": files,
                        "outcome": recorded_outcome(full),
                        "abandoned": "abandoned.md" in files})
    return out


def registry_item_hashes(subject):
    """``(whole hash, {item key: item hash})`` of a structured record (#127), read
    through the registry engine; ``(None, {})`` when it cannot be read and ``(hash, {})``
    for a record without items."""
    ns, name = split_subject(subject)
    st = _registry_store(ns) if ns else None
    if st is None:
        return None, {}
    try:
        rid, exact = st.lookup(name)
        if rid is None or not exact:
            return None, {}
        s = st.structure(rid)
        return st.statement_hash(rid), dict((s or {}).get("hashes") or {})
    except Exception:
        return None, {}


#: the pass's item hashes (#200), beside its run records
ITEMS_FILE = "items.json"


def pass_items(home, subject, pass_name, read=None):
    """Write the item hashes of a structured record into the pass folder (#200) and return
    the file's path ('' when nothing is written: a record without items, an unreadable
    registry, a pass where a run landed): ``{"subject", "pass", "statement_hash", "shared",
    "items": {key: item hash}}``, the statement the pass reviews, item by item. A run record
    carries the whole statement's hash only, so which items a later rewording left as they
    were could not be told. Like :func:`pass_snapshot`, (re)written until a run lands, never
    after. ``read(subject)`` replaces the registry. The registry reads it
    (``registry.core.itemread``): the pass still counts on an item whose hash and the
    ``shared`` hash are unchanged when a sibling item is reworded (the human's decision of
    2026-12-29)."""
    d = pass_dir(home, subject, pass_name)
    if os.path.isdir(d) and any(RE_RUN_FILE.match(f) or f in CLOSERS for f in os.listdir(d)):
        return ""
    got = (read or registry_structure)(subject)
    if not got or not got.get("items"):
        return ""
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, ITEMS_FILE)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(dict({"subject": subject, "pass": pass_name}, **got), fh, indent=1,
                  ensure_ascii=False)
        fh.write("\n")
    return path


def registry_structure(subject):
    """``{"statement_hash", "shared", "items"}`` of a structured record, or None."""
    ns, name = split_subject(subject)
    st = _registry_store(ns) if ns else None
    try:
        rid, exact = st.lookup(name) if st is not None else (None, False)
        s = st.structure(rid) if rid is not None and exact else None
        return {"statement_hash": st.statement_hash(rid), "shared": s["shared"],
                "items": dict(s["hashes"])} if s else None
    except Exception:        # noqa: BLE001 -- best effort: the pass opens without the file
        return None


def main(argv=None):
    ex.utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("hash")
    g = h.add_mutually_exclusive_group(required=True)
    g.add_argument("--claim", help="ns:id: hash the registry engine's statement text of "
                                   "this record (the hash claims_set_status checks); "
                                   "the way to hash a statement that stands now")
    g.add_argument("--file", help="hash this text as given (a statement no longer in "
                                  "the registry, e.g. a reword pass's old.txt)")
    g.add_argument("--text")
    rs = sub.add_parser("resolve", help="the registry id SUBJECT names: itself, or the record "
                        "whose old label (or, in a paper, second label) it is (#166)")
    rs.add_argument("subject")
    h.add_argument("--item", help="with --claim: the hash of this item of a structured "
                                  "record (#127)")
    d = sub.add_parser("dir")
    d.add_argument("subject")
    d.add_argument("pass_name")
    d.add_argument("--home")
    n = sub.add_parser("new-pass")
    n.add_argument("subject")
    n.add_argument("--ticket")
    n.add_argument("--reword-of", default=None,
                   help="open a reword pass on this base pass: CONFIRMED x2 (T-0347), or a "
                        "confirmed reword pass chained to one (#127)")
    n.add_argument("--base-subject", default=None,
                   help="with --reword-of: the id the base pass is filed under, when the "
                        "statement's label was renamed; SUBJECT's record must list it in "
                        "supersedes (T-0476)")
    n.add_argument("--home")
    rb = sub.add_parser("reword-brief")
    rb.add_argument("subject")
    rb.add_argument("pass_name")
    go = rb.add_mutually_exclusive_group(required=True)
    go.add_argument("--old-file")
    go.add_argument("--old-text")
    gn = rb.add_mutually_exclusive_group()
    gn.add_argument("--new-file", help="default: the registry's statement of SUBJECT, "
                                       "which a given text must hash like")
    gn.add_argument("--new-text")
    rb.add_argument("--findings", action="append", default=[],
                    help="a file (inlined) or a line of text; repeatable")
    rb.add_argument("--ticket")
    rb.add_argument("--proof-file", help="the proof as it stands, when it changed since the "
                                         "base pass (#147): inlined, and R is told so")
    rb.add_argument("--base-proof-file", help="with --proof-file: the proof the base pass "
                                              "reviewed, inlined for comparison")
    rb.add_argument("--out", help="write the bundle here (outside reviews/) instead of "
                                  "printing it")
    rb.add_argument("--out-dir", help="the session's scratch folder: write the bundle to "
                                      "its own file there, <dir>/<subject>-<pass>/"
                                      "<kind>-bundle.md (#146), and print the path")
    rb.add_argument("--home")
    am = sub.add_parser("amend-brief")
    am.add_argument("subject")
    am.add_argument("pass_name")
    am.add_argument("--attempt", help="the amended proof: a file (inlined) or where it "
                                      "lives (given as is)")
    am.add_argument("--ticket")
    am.add_argument("--out", help="write the bundle here (outside reviews/) instead of "
                                  "printing it")
    am.add_argument("--out-dir", help="the session's scratch folder: write the bundle to "
                                      "its own file there, <dir>/<subject>-<pass>/"
                                      "<kind>-bundle.md (#146), and print the path")
    am.add_argument("--home")
    sj = sub.add_parser("steps-json", help="write the attempt's steps.json into the pass "
                        "folder (#127; a stepped proof only)")
    sj.add_argument("subject")
    sj.add_argument("pass_name")
    sj.add_argument("--attempt", help="the attempt file (default: the record's proof:, else "
                                      "its newest attempt, as registry.py steps finds it)")
    sj.add_argument("--home")
    sn = sub.add_parser("snapshot", help="record the statement and proof run A reviews in "
                        "the pass folder (attempt.json, #176; a paper statement only)")
    sn.add_argument("subject")
    sn.add_argument("pass_name")
    sn.add_argument("--attest", help="the human's words that the proof is unchanged since "
                                     "run A: records it in a pass where a run landed first")
    sn.add_argument("--home")
    ab = sub.add_parser("abandon")
    ab.add_argument("subject")
    ab.add_argument("pass_name")
    ab.add_argument("--reason", required=True)
    ab.add_argument("--home")
    ls = sub.add_parser("list")
    ls.add_argument("subject")
    ls.add_argument("--home")
    ls.add_argument("--json", action="store_true")
    rf = sub.add_parser("researcher-for", help="the Researcher a falsifier request on "
                        "SUBJECT goes to, or human (decision_table.researcher_for)")
    rf.add_argument("subject")
    rf.add_argument("--bears-on", action="append", default=[],
                    help="an id the claim's record lists in bears_on (repeatable); the "
                         "registry record's own bears_on is added when it can be read")
    rf.add_argument("--party", action="append", default=[],
                    help="an instance of the verify ticket or its parent chain (from, to; "
                         "repeatable)")
    args = ap.parse_args(argv)
    if args.cmd == "researcher-for":
        try:
            ws = ex.ac.load_workspace()
        except ex.ac.AcademyError as exc:
            sys.stderr.write("reviews: refused: workspace.json cannot be read (%s)\n" % exc)
            return 1
        bears = list(args.bears_on) + registry_bears_on(args.subject)
        inst, why = dt.researcher_for(args.subject, ws, bears, args.party)
        print(json.dumps({"instance": inst, "why": why}))
        return 0
    if args.cmd == "resolve":
        rid, why = resolve_subject(args.subject)
        if rid is None:
            sys.stderr.write("reviews: refused: %s\n" % why)
            return 1
        print(rid)
        return 0
    other = _other_name(args.claim if args.cmd == "hash" else args.subject) if args.cmd in (
        "hash", "new-pass", "snapshot", "steps-json") and (args.cmd != "hash" or args.claim) else ""
    if other:
        sys.stderr.write("reviews: refused: %s\n" % other)
        return 1
    if args.cmd == "hash":
        if args.claim:
            if not split_subject(args.claim)[0]:
                sys.stderr.write("reviews: refused: --claim %r is not a namespaced id "
                                 "(ns:id)\n" % args.claim)
                return 1
            if args.item:
                _whole, items = registry_item_hashes(args.claim)
                if args.item not in items:
                    sys.stderr.write("reviews: refused: %s has no item %s (`py -m registry "
                                     "statement %s --items` lists them)\n"
                                     % (args.claim, args.item, args.claim))
                    return 1
                print(items[args.item])
                return 0
            _text, h = registry_statement(args.claim)
            if h is None:
                sys.stderr.write("reviews: refused: the registry engine cannot read the "
                                 "statement of %s (no record by that exact id, or its "
                                 "home is not found); `py -m registry statement %s` "
                                 "says why\n" % (args.claim, args.claim))
                return 1
            print(h)
            return 0
        if args.file:
            with open(args.file, "r", encoding="utf-8") as fh:
                text = fh.read()
        else:
            text = args.text
        print(statement_hash(text))
        return 0
    home = ex.expert_home(home=args.home)
    if not home:
        sys.stderr.write("reviews: no expert home (pass --home)\n")
        return 2
    if args.cmd == "new-pass":
        try:
            name = open_pass(home, args.subject, args.ticket, reword_of=args.reword_of,
                             base_subject=args.base_subject)
        except Refused as exc:
            sys.stderr.write("reviews: refused: %s\n" % exc)
            return 1
        try:
            pass_items(home, args.subject, name)
        except OSError as exc:
            sys.stderr.write("reviews: %s not written: %s\n" % (ITEMS_FILE, exc))
        print(name)
        return 0
    if args.cmd == "reword-brief":
        old = _read(args.old_file) if args.old_file else args.old_text
        new = _read(args.new_file) if args.new_file else args.new_text
        try:
            text = reword_brief(home, args.subject, args.pass_name, old, new,
                                args.findings, args.ticket, current=registry_statement,
                                proof_file=args.proof_file,
                                base_proof_file=args.base_proof_file)
        except Refused as exc:
            sys.stderr.write("reviews: refused: %s\n" % exc)
            return 1
        _write_bundle(text, args.out, args.out_dir, args.subject, args.pass_name, "reword")
        return 0
    if args.cmd == "amend-brief":
        try:
            text = amend_brief(home, args.subject, args.pass_name, args.attempt, args.ticket,
                               current=registry_statement)
        except Refused as exc:
            sys.stderr.write("reviews: refused: %s\n" % exc)
            return 1
        _write_bundle(text, args.out, args.out_dir, args.subject, args.pass_name, "amend")
        return 0
    if args.cmd == "steps-json":
        if not split_subject(args.subject)[0]:
            sys.stderr.write("reviews: refused: %r is not a namespaced id (ns:id)\n"
                             % args.subject)
            return 1
        print(json.dumps(pass_steps(home, args.subject, args.pass_name, args.attempt),
                         indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "snapshot":
        if not split_subject(args.subject)[0]:
            sys.stderr.write("reviews: refused: %r is not a namespaced id (ns:id)\n"
                             % args.subject)
            return 1
        try:
            res = pass_snapshot(home, args.subject, args.pass_name, args.attest)
        except Refused as exc:
            sys.stderr.write("reviews: refused: %s\n" % exc)
            return 1
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "abandon":
        try:
            print(abandon_pass(home, args.subject, args.pass_name, args.reason)
                  .replace("\\", "/"))
        except Refused as exc:
            sys.stderr.write("reviews: refused: %s\n" % exc)
            return 1
        return 0
    if args.cmd == "dir":
        print(pass_dir(home, args.subject, args.pass_name).replace("\\", "/"))
        return 0
    rows = list_passes(home, args.subject)
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for r in rows:
            print("%s\t%s%s%s" % (r["pass"], ", ".join(r["files"]),
                                   "\t[outcome %s]" % r["outcome"] if r["outcome"] else "",
                                   "\t[abandoned]" if r["abandoned"] else ""))
        if not rows:
            print("no review passes for %s" % args.subject)
    return 0


if __name__ == "__main__":
    sys.exit(main())
