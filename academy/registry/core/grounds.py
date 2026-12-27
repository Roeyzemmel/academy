"""Grounds for a status change (plan section 8), as pure functions.

Moved here from the MCP server so that the mutation paths share one rule set: the MCP
tool ``claims_set_status`` and the engine's fsl-claims ``set-status`` apply
:func:`check_grounds` and :func:`check_verdict_refs`; the s1-kb profile's ``set-status``
anchors a change on a verdict file instead and applies the same verdict rules to that
file (``s1kb.verdict_file_problems``). The MCP module re-exports :func:`check_grounds`.

``grounds`` is a dict::

    {"basis": "proof" | "computation" | "human",
     "verdicts": [{"verdict": ..., "run_id": ..., "grader_role": ..., "ref": ...,
                   "statement_hash": ..., "commit": ...}, ...],
     "producer_role": ...,       # the agent (bare name) that produced what was graded
     "statement_hash": ...,      # optional; the hash the verdicts were given on
     "commit": ...,              # computation: the result's commit hash
     "validation_passed": bool,  # computation: the validation case reproduced
     "outcome": "supports" | "refutes",   # computation: the report's conclusion
     "modulo": [ids],            # proved-modulo: the missing inputs
     "superseded_by": id,        # superseded: the record that replaces this one
     "quote": "...", "where": "...",      # human: the human's words, and where said
     "note": "..."}              # the reason, required for an unsettled target

Rules:

* the human (main session) with no grounds at all: accepted (the human's word);
* any grounds that are given must pass, even for the human;
* ``basis: human``: a non-empty ``quote`` of the human's word; any status. From anyone
  but the human, ``where`` must also name the ticket or packet (``T-0007`` /
  ``P-0012``) that holds the quote; the MCP server checks that it does;
* unsettled targets (open/conjectured/sketch) and the lifecycle moves (superseded,
  dropped): a non-empty ``note``; superseded also names ``superseded_by``;
* proof: only proved/proved-modulo (all CONFIRMED) or refuted/refuted-as-stated (all
  DISPROVED); computation: only supported/refuted/refuted-as-stated (all SOUND, or all
  SOUND MODULO), never proved;
* both: at least two verdicts with distinct run ids, each with the ``ref`` of its review
  record; every verdict names its ``grader_role`` and the grounds name the
  ``producer_role``; the graders are the reviewers of the basis (proof:
  ``rigor-reviewer``, or ``expert`` for a review an Expert instance ran; computation:
  ``experiment-reviewer``), the producer is none of the reviewer roles, and no grader
  is the producer (never grade your own work);
* proof: all verdicts on one statement hash, equal to the claim's current one when it
  is known; proved-modulo needs ``modulo``, proved needs none;
* proof with ``mode: reword`` (T-0347, the human's decision of 2026-10-12: a statement reworded after a
  CONFIRMED x2 pass): the base pass's CONFIRMED verdicts on ``base_hash`` plus exactly
  one reword row (``mode: reword``, ``base_hash``, ``reword_scope`` equivalent / weaker /
  covered) CONFIRMED on the new hash, which is the claim's current one; proved or
  proved-modulo only (:func:`reword_problems`). Outside such grounds a reword row never
  counts as a blind verdict;
* reword grounds on a **renamed** record (T-0476): the base pass may be filed under the
  superseded id. The grounds then name it as ``base_subject`` (a namespaced id; on the
  grounds and/or the rows, one value throughout), and :func:`check_verdict_refs`
  accepts base records whose ``subject`` is ``base_subject`` only when the claim being
  changed lists that id in its ``supersedes``, directly or (#127, given the lookup)
  through the records it supersedes. The reword row's own record must still be about
  the claim, and must record the same ``base_subject``;
* a reword **chain** (#127, the human's ruling of 2026-11-27: "rewording in general
  should have the previous confirmed statement as reference"): the blind root's two
  CONFIRMED rows on one hash, then reword rows each CONFIRMED with a carrying scope,
  the first resting on the root's hash and each next one on the hash the previous link
  confirmed, the last on the claim's current hash (:func:`reword_chain`); a missing,
  forked or non-confirmed link, or a GAP or ``exceeds`` link, is refused;
* computation: one commit hash for all, the validation case passed, and ``outcome``
  matching the target (supports -> supported, refutes -> refuted*);
* discharge (#127, the human's ruling of 2026-11-27): ``basis: discharge`` carries a
  proved-modulo record to ``proved`` and nothing else: ``modulo`` (the record's inputs)
  and ``inputs`` (each ``{input, id, status}``, as ``core.discharge`` resolved it), every
  input established (``proved``, a ``cited`` card match, a ``notation-only``
  definition). Proof grounds for ``proved`` that still name a ``modulo`` pass only with
  such a ``discharge`` list beside the same CONFIRMED verdicts
  (:func:`discharge_problems`); without one, proved with open inputs is proved-modulo.
  The statuses are the caller's: the profiles resolve the inputs again before writing.

The roles in the grounds are declared by the caller. :func:`check_verdict_refs` ties
the rows to the files: each ``ref`` must be a landed review record on disk whose own
``verdict`` and ``run_id`` match the row, and whose ``subject``, ``statement_hash`` and
reviewer (``agent``, or the hook that landed it), when it records them, agree too.

One item of a structured record (#127, #180): a run on such a record gives its own word
on each item (its ``items:`` line), beside one verdict for the whole. Grounds for an item
are tied to the run's word **on that item** (:func:`item_word`): a CONFIRMED record does
not carry an item it calls a GAP, and a GAP on C3 does not hold C1. The keeper asks for
this only with grounds that name the item and carry its current ``item_hash``
(``core.itemedit``); all other grounds, and a run with no entry for the item, are read by
the record's verdict. The item's word is no stronger than the steps under it (a word lowered
so supports nothing the record does not say: a false step refutes no statement), and it
counts **against** the record's verdict only when all of this holds:

* the record says GAP or DISPROVED, and another item of the same run is that weak; a
  PLAUSIBLE (or capped) record, and a run on a model that is not a primary, are never
  read past;
* the two runs are the latest A and B of one pass that is not abandoned, and the decision
  table, asked about them, proposes that status for the item;
* no input is lost: those the runs name for the item, those its steps rest on, and the
  whole ``modulo`` of a run that gives no word on the item are each in the grounds'
  ``modulo`` or established now.

An ``items:`` line that mentions the item in any form but one ``KEY VERDICT [modulo a,
b]`` entry is refused, whatever the record's verdict.
"""

import re

CLAIM_STATUSES = ("open", "conjectured", "sketch", "supported", "proved-modulo",
                  "proved", "refuted", "refuted-as-stated", "superseded", "dropped")
UNSETTLED = ("open", "conjectured", "sketch")
PROOF_TARGETS = ("proved", "proved-modulo", "refuted", "refuted-as-stated")
COMPUTATION_TARGETS = ("supported", "refuted", "refuted-as-stated")
PROOF_VERDICTS = ("CONFIRMED", "PLAUSIBLE", "GAP", "DISPROVED")
EXPERIMENT_VERDICTS = ("SOUND", "SOUND MODULO", "GAP", "BROKEN")
BASES = ("proof", "computation", "human")
#: an input's status that discharges it (#127): a proved record, a ``bib:`` card
#: pinpoint whose card says match, a definition tagged notation-only
ESTABLISHED_INPUTS = ("proved", "cited", "notation-only")
LIFECYCLE_TARGETS = ("superseded", "dropped")
# the reviewers of each basis (plan section 8): proofs go to the Expert's rigor-reviewer
# pair (``expert`` when an Expert decision table names only the role), experiments to
# the Researcher's experiment-reviewer pair
PROOF_GRADERS = ("rigor-reviewer", "expert")
COMPUTATION_GRADERS = ("experiment-reviewer",)
REVIEWER_ROLES = PROOF_GRADERS + COMPUTATION_GRADERS + ("referee", "review-chair")
# the hook that lands a review record, for records that do not name their agent
LANDED_BY = {"researcher/land_review": "experiment-reviewer"}
RE_BOARD_REF = re.compile(r"\b[TP]-\d{4,}\b")
#: a namespaced registry id (``paper:lem:x``, ``lab:foo``): what ``base_subject`` must be
RE_NS_ID = re.compile(r"^[a-z0-9][a-z0-9-]*:\S+$")


#: a reword run's finding on the new wording against the proof as reviewed; only these
#: three carry the base pass's verdicts over (``exceeds`` sends the statement to a full
#: blind pass)
REWORD_SCOPES = ("equivalent", "weaker", "covered")


def norm_verdict(v):
    return " ".join(str(v or "").replace("_", " ").replace("-", " ").upper().split())


def modulo_list(grounds):
    """The grounds' ``modulo`` as a list of texts: one given as a plain string is one
    input, never its characters (#181)."""
    v = (grounds or {}).get("modulo") or []
    return [str(m) for m in ([v] if isinstance(v, str) else v)]


def is_reword(d):
    """True when ``d`` (grounds, a verdict row or a record's fields) says ``mode: reword``."""
    return isinstance(d, dict) and str(d.get("mode") or "").strip().lower() == "reword"


def _h(d, k="statement_hash"):
    return str((d or {}).get(k) or "").strip()


def reword_chain(rows):
    """``(root, chain, left)`` of the rows of reword grounds (#127): ``root`` the one
    statement hash of the blind rows ('' when they give none or several), ``chain`` the
    reword rows in order from the root (each one's ``base_hash`` the previous link's
    ``statement_hash``, the first's the root), ``left`` the reword rows the walk did not
    reach (a broken or forked chain)."""
    hashes = {_h(r) for r in rows if not is_reword(r)}
    root = hashes.pop() if len(hashes) == 1 else ""
    left = [r for r in rows if is_reword(r)]
    chain, cur, seen = [], root, {root}
    while cur and left:
        nxt = [r for r in left if _h(r, "base_hash") == cur]
        if len(nxt) != 1:
            break
        chain.append(nxt[0])
        left.remove(nxt[0])
        cur = _h(nxt[0])
        if not cur or cur in seen:
            break
        seen.add(cur)
    return root, chain, left


def reword_problems(new_status, grounds, rows, statement_hash=None):
    """Why reword grounds do not carry ``new_status`` (empty when they do).

    T-0347 (the human's decision, 2026-10-12): a statement reworded after a CONFIRMED x2 pass needs one
    informed reword run, not a new blind pair. The grounds are the base pass's two (or
    more) CONFIRMED verdicts, each on ``base_hash`` (the statement as reviewed), plus
    exactly one reword row (``mode: reword``) CONFIRMED on the new ``statement_hash``,
    naming the same ``base_hash`` and a ``reword_scope`` in REWORD_SCOPES. The new hash
    must be the claim's current one when it is known, and differ from ``base_hash``.
    Distinct run ids, roles, refs and ``modulo`` are checked by :func:`check_grounds`.

    A chain (#127, the human's ruling of 2026-11-27: a reword has the previous confirmed
    statement as reference): the blind root's two CONFIRMED rows on one hash, then
    several reword rows, each CONFIRMED with a carrying scope, the first on the root's
    hash, each next one's ``base_hash`` the previous link's ``statement_hash``
    (:func:`reword_chain`), every reword row reached, the last on the claim's current
    hash. ``grounds.base_hash`` is the last link's ``base_hash`` (the statement it was
    checked against); ``grounds.root_hash``, when given, must be the blind rows' hash.

    ``base_subject`` (T-0476, a renamed record), when the grounds or any row name it,
    must be one namespaced id, the same everywhere it is given (on a chain each row names
    its own); whether the claim supersedes it is :func:`check_verdict_refs`' check (it
    knows the claim)."""
    probs = []
    rw = [r for r in rows if is_reword(r)]
    base = [r for r in rows if not is_reword(r)]
    named = [str(d.get("base_subject") or "").strip() for d in [grounds] + list(rows)
             if str(d.get("base_subject") or "").strip()]
    if len(rw) <= 1 and len(set(named)) > 1:
        probs.append("reword grounds name more than one base_subject (%s): the base pass "
                     "is filed under one id" % ", ".join(sorted(set(named))))
    else:
        for n in sorted(set(named)):
            if not RE_NS_ID.match(n):
                probs.append("base_subject %r is not a namespaced id (ns:id)" % n)
    if new_status not in ("proved", "proved-modulo"):
        probs.append("a reword review carries only proved / proved-modulo, not %r"
                     % new_status)
    base_hash = str(grounds.get("base_hash") or "").strip()
    if not base_hash:
        probs.append("reword grounds need grounds.base_hash: the hash of the statement "
                     "the base pass reviewed")
    if not rw:
        probs.append("reword grounds need at least one reword verdict (mode: reword), "
                     "0 given")
    if len(base) < 2:
        probs.append("reword grounds need the base pass's two CONFIRMED verdicts on "
                     "base_hash, %d given" % len(base))
    last = None
    if len(rw) == 1:
        last = rw[0]
        if base_hash and any(_h(r) != base_hash for r in base):
            probs.append("every base verdict must be given on base_hash %s (its own "
                         "statement_hash)" % base_hash)
    elif len(rw) > 1:
        root, chain, left = reword_chain(rows)
        if not root:
            probs.append("the blind verdicts under a reword chain must all be given on one "
                         "statement hash, the blind root pass's")
        elif left or not chain:
            probs.append("the reword verdicts do not form one chain from the blind root's "
                         "hash %s: %s (each link's base_hash must be the statement_hash the "
                         "link before it confirmed)"
                         % (root, ", ".join("%s on %s from %s"
                                            % (r.get("run_id") or "?", _h(r) or "?",
                                               _h(r, "base_hash") or "?")
                                            for r in (left or rw))))
        else:
            last = chain[-1]
            seen = [root] + [_h(r) for r in chain]
            if len(set(seen)) != len(seen):
                probs.append("the reword chain comes back to a wording it already "
                             "confirmed (%s): that pass's own grounds apply"
                             % " -> ".join(seen))
            for r in chain[:-1]:
                if str(r.get("reword_scope") or "").strip().lower() not in REWORD_SCOPES:
                    probs.append("the reword link %s's reword_scope must be one of %s (got "
                                 "%r)" % (r.get("run_id") or "?", ", ".join(REWORD_SCOPES),
                                          r.get("reword_scope")))
        rh = str(grounds.get("root_hash") or "").strip()
        if root and rh and rh != root:
            probs.append("grounds.root_hash %s is not the blind verdicts' hash %s"
                         % (rh, root))
    if last is not None:
        r = last
        new = str(r.get("statement_hash") or grounds.get("statement_hash") or "").strip()
        given = str(grounds.get("statement_hash") or "").strip()
        if not new:
            probs.append("the reword verdict needs the new statement hash it was given on")
        elif given and given != new:
            probs.append("grounds.statement_hash %s is not the reword verdict's %s"
                         % (given, new))
        elif base_hash and new == base_hash:
            probs.append("the statement did not change (statement_hash = base_hash): "
                         "the base pass's own grounds apply, not a reword")
        elif statement_hash and not _is_current(new, statement_hash):
            probs.append("the reword verdict's statement hash %s is not the claim's "
                         "current %s" % (new, _current(statement_hash)))
        if str(r.get("base_hash") or "").strip() != base_hash:
            probs.append("the reword verdict must name the base_hash %s it was checked "
                         "against (got %r)" % (base_hash or "?", r.get("base_hash")))
        if str(r.get("reword_scope") or "").strip().lower() not in REWORD_SCOPES:
            probs.append("the reword verdict's reword_scope must be one of %s (got %r): "
                         "new wording beyond the proof needs a full blind pass"
                         % (", ".join(REWORD_SCOPES), r.get("reword_scope")))
    return probs


def discharge_problems(modulo, inputs):
    """Why ``inputs`` (``[{input, id, status, why}]``) do not discharge ``modulo``
    (empty when every item of it is an established input)."""
    if not isinstance(inputs, list) or not all(isinstance(i, dict) for i in inputs):
        return ["the discharge must be a list of inputs {input, id, status}"]
    by = {str(i.get("input") or "").strip(): i for i in inputs}
    probs = []
    for m in modulo or []:
        i = by.get(str(m).strip())
        if i is None:
            probs.append("modulo input %r is not in the discharge" % str(m))
        elif i.get("status") not in ESTABLISHED_INPUTS or \
                (i.get("status") == "cited" and not str(i.get("id") or "").startswith("bib:")):
            probs.append("modulo input %r is not established: %s"
                         % (str(m), i.get("why") or "%s is %s" % (i.get("id") or m,
                                                                   i.get("status") or "open")))
    return probs


def norm_role(r):
    """'researcher:prover' -> 'prover'; '' when absent."""
    r = str(r or "").strip().lower()
    return r.split(":")[-1].strip()


def _forms(statement_hash):
    """The claim's current hash as a list of its forms (a string is one form)."""
    if isinstance(statement_hash, (list, tuple, set, frozenset)):
        return [str(h).strip() for h in statement_hash if str(h or "").strip()]
    return [str(statement_hash).strip()] if statement_hash else []


def _current(statement_hash):
    forms = _forms(statement_hash)
    return forms[0] if forms else ""


def _is_current(h, statement_hash):
    """Whether a verdict's hash ``h`` is the claim's current statement: one of its forms
    (``model.statement_hash_forms``: a hash stored before 2026-12-02 on a LaTeX statement
    was taken with its notes, comments, labels and environment name)."""
    return str(h or "").strip() in _forms(statement_hash)


def check_grounds(new_status, grounds, statement_hash=None, human=False,
                  statuses=CLAIM_STATUSES):
    """``(ok, reasons)``: whether ``grounds`` justify ``new_status`` (module docstring).
    ``statement_hash``: the claim's current hash, or the list of its forms (the current
    hash first, ``Store.statement_hash_forms``); a verdict on any form is on it."""
    if new_status not in statuses:
        return False, ["%r is not a registry status (%s)" % (new_status, ", ".join(statuses))]
    if not grounds:
        if human:
            return True, ["the human's word (no grounds recorded)"]
        return False, ["no grounds given: a status change needs two agreeing verdicts "
                       "(plan section 8) or the human's quoted word"]
    if not isinstance(grounds, dict):
        return False, ["grounds must be an object"]
    basis = grounds.get("basis")
    if basis == "discharge":
        if new_status != "proved":
            return False, ["a discharge carries proved-modulo to proved only, not %r"
                           % new_status]
        modulo = grounds.get("modulo") or []
        if not modulo:
            return False, ["a discharge needs grounds.modulo: the record's missing inputs"]
        probs = discharge_problems(modulo, grounds.get("inputs"))
        if probs:
            return False, probs
        return True, ["discharge: every modulo input established"]
    if basis not in BASES:
        return False, ["grounds.basis must be 'proof', 'computation' or 'human'"]

    if basis == "human":
        if not str(grounds.get("quote") or "").strip():
            return False, ["basis 'human' needs grounds.quote: the human's words, verbatim"]
        if not human and not RE_BOARD_REF.search(str(grounds.get("where") or "")):
            return False, ["basis 'human' from an agent needs grounds.where naming the "
                           "ticket or packet (T-0007 / P-0012) that holds the quote"]
        return True, ["the human's quoted word"]

    if new_status in UNSETTLED + LIFECYCLE_TARGETS:
        if not str(grounds.get("note") or "").strip():
            return False, ["moving to %s needs grounds.note (the reason)" % new_status]
        if new_status == "superseded" and not str(grounds.get("superseded_by") or "").strip():
            return False, ["superseded needs grounds.superseded_by: the replacing record's id"]
        return True, ["%s with a stated reason" % new_status]

    if basis == "computation" and new_status not in COMPUTATION_TARGETS:
        return False, ["computation never establishes %r: experiment evidence reaches "
                       "only %s" % (new_status, ", ".join(COMPUTATION_TARGETS))]
    if basis == "proof" and new_status not in PROOF_TARGETS:
        return False, ["a proof review reaches only %s, not %r"
                       % (", ".join(PROOF_TARGETS), new_status)]

    probs = []
    rows = grounds.get("verdicts") or []
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        return False, ["grounds.verdicts must be a list of objects"]
    if len(rows) < 2:
        probs.append("two agreeing verdicts are required, %d given" % len(rows))
    verdicts = [norm_verdict(r.get("verdict")) for r in rows]
    runs = [str(r.get("run_id") or "").strip() for r in rows]
    if any(not r for r in runs):
        probs.append("every verdict needs a run_id")
    elif len(set(runs)) != len(runs):
        probs.append("the verdicts' run ids must be distinct (independent runs)")

    producer = norm_role(grounds.get("producer_role") or grounds.get("producer"))
    graders = [norm_role(r.get("grader_role") or r.get("grader")) for r in rows]
    if not producer:
        probs.append("grounds.producer_role is required: who produced what was graded")
    fit = PROOF_GRADERS if basis == "proof" else COMPUTATION_GRADERS
    if any(not g for g in graders):
        probs.append("every verdict needs its grader_role")
    elif producer and producer in graders:
        probs.append("a grader is the producer (%s): nobody grades their own work" % producer)
    elif any(g not in fit for g in graders):
        probs.append("a %s review is graded by %s, not %s"
                     % (basis, " / ".join(fit),
                        ", ".join(sorted(set(g for g in graders if g not in fit)))))
    if producer and producer in REVIEWER_ROLES and producer not in graders:
        probs.append("the producer %r is a reviewer role: name who produced what was "
                     "graded" % producer)
    if any(not str(r.get("ref") or "").strip() for r in rows):
        probs.append("every verdict needs the ref of its review record")

    if basis == "proof":
        bad = [v for v in verdicts if v not in PROOF_VERDICTS]
        if bad:
            probs.append("unknown proof verdict(s) %s" % ", ".join(sorted(set(bad))))
        need = "CONFIRMED" if new_status in ("proved", "proved-modulo") else "DISPROVED"
        if verdicts and any(v != need for v in verdicts):
            probs.append("%s needs every verdict %s; got %s"
                         % (new_status, need, ", ".join(verdicts)))
        if is_reword(grounds):
            probs.extend(reword_problems(new_status, grounds, rows, statement_hash))
        else:
            if any(is_reword(r) for r in rows):
                probs.append("a reword run is not a blind review: it counts only in "
                             "grounds with mode: reword (with its base pass)")
            hashes = [str(r.get("statement_hash") or grounds.get("statement_hash") or "")
                      for r in rows]
            if any(not h for h in hashes):
                probs.append("every proof verdict needs the statement hash it was given on")
            elif len(set(hashes)) != 1:
                probs.append("the verdicts were given on different statements (hashes "
                             "differ)")
            elif statement_hash and not _is_current(hashes[0], statement_hash):
                probs.append("the verdicts' statement hash %s is not the claim's current %s "
                             "(the statement changed after the review: re-verify it, or for "
                             "a reword use grounds mode: reword with the base pass)"
                             % (hashes[0], _current(statement_hash)))
        modulo = grounds.get("modulo") or []
        if new_status == "proved-modulo" and not modulo:
            probs.append("proved-modulo needs grounds.modulo (the missing inputs)")
        if new_status == "proved" and modulo:
            if grounds.get("discharge"):
                probs.extend(discharge_problems(modulo, grounds["discharge"]))
            else:
                probs.append("proved with open inputs is proved-modulo (once every input "
                             "is proved, a discharge: registry.py discharge)")
    else:
        bad = [v for v in verdicts if v not in EXPERIMENT_VERDICTS]
        if bad:
            probs.append("unknown experiment verdict(s) %s" % ", ".join(sorted(set(bad))))
        if verdicts and (len(set(verdicts)) != 1 or verdicts[0] not in
                         ("SOUND", "SOUND MODULO")):
            probs.append("computation needs agreeing SOUND verdicts; got %s"
                         % ", ".join(verdicts))
        commits = [str(r.get("commit") or grounds.get("commit") or "") for r in rows]
        if not rows or any(not c for c in commits):
            probs.append("the result's commit hash is required")
        elif len(set(commits)) != 1:
            probs.append("the verdicts reviewed different commits")
        if grounds.get("validation_passed") is not True:
            probs.append("the validation case must have passed (validation_passed: true)")
        want = "supports" if new_status == "supported" else "refutes"
        if grounds.get("outcome") != want:
            probs.append("%s needs outcome %r from the report's conclusion"
                         % (new_status, want))
    if probs:
        return False, probs
    return True, ["%s grounds: %d agreeing verdicts" % (basis, len(rows))]


def record_fields(text):
    """The flat ``key: value`` lines of a review record's leading frontmatter, quotes
    stripped; {} when there is none."""
    lines = str(text or "").replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return {}
    out = {}
    for ln in lines[1:]:
        if ln.strip() == "---":
            return out
        if ln[:1] in (" ", "\t", "-") or ":" not in ln:
            continue
        k, v = ln.split(":", 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
            v = v[1:-1]
        out[k.strip()] = "" if v in ("null", "~") else v
    return {}


#: the brackets inside which a ``;`` or ``,`` separates nothing (``x (a; b), y``)
_OPEN, _CLOSE = "([{", ")]}"
_NO_ITEMS = ("", "none", "-", "n/a", "[]", "null")
_RE_ITEM_MODULO = re.compile(r"(?i)^modulo\b\s*")


def _split_top(s, seps):
    """``s`` split at the characters ``seps`` outside brackets, blanks dropped."""
    out, depth, cur = [], 0, []
    for ch in str(s):
        if ch in seps and depth == 0:
            out.append("".join(cur))
            cur = []
            continue
        depth += (ch in _OPEN) - (ch in _CLOSE and depth > 0)
        cur.append(ch)
    out.append("".join(cur))
    return [x.strip() for x in out if x.strip()]


#: a line that starts another field of a review record (their names are lower case)
_RE_FIELD = re.compile(r"^[a-z][a-z0-9_]*\s*:")


def items_line(text):
    """The ``items:`` value of a review record's leading frontmatter; '' when there is
    none. Everything up to the next field belongs to it, however it is laid out (wrapped,
    a YAML list or map), and a second ``items:`` line is joined on: :func:`item_word`
    refuses what is not an entry, so nothing said of an item is passed over here."""
    lines = str(text or "").replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return ""
    vals, inside = [], False
    for ln in lines[1:]:
        if ln.strip() == "---":
            break
        if re.match(r"^items\s*:", ln):
            vals.append([ln.split(":", 1)[1].strip()])
            inside = True
        elif _RE_FIELD.match(ln):
            inside = False
        elif inside:
            vals[-1].append(ln.strip())
    out = []
    for v in vals:
        s = " ".join(v).strip()
        out.append(s[1:-1] if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"" else s)
    return "; ".join(x for x in out if x)


_RE_WORD = re.compile(r"\b(?:%s)\b" % "|".join(PROOF_VERDICTS))
#: ``C1-C3``, ``C1 to C3``: a range of numbered items
_RE_RANGE = re.compile(r"(?i)(?<![\w#])([a-z]+)(\d+)\W*?(?:[-\u2013\u2014]|\.\.+|\bto\b)"
                       r"\W*?([a-z]*)(\d+)(?!\w)")


def _mentions(s, key):
    """Whether ``s`` speaks of item ``key``: the key as a word (in any case or decoration,
    not as the pointer of an input, ``x#C1``), or a range of items that contains it."""
    if re.search(r"(?i)(?<![\w#-])%s(?!\w|-(?!(?:%s)\b)\w)"
                 % (re.escape(key), "|".join(PROOF_VERDICTS)), s):
        return True
    m = re.match(r"^([A-Za-z]+)(\d+)$", key)
    return bool(m) and any(
        r.group(1).lower() == m.group(1).lower() == (r.group(3) or r.group(1)).lower()
        and int(r.group(2)) <= int(m.group(2)) <= int(r.group(4))
        for r in _RE_RANGE.finditer(s))


def item_word(line, key):
    """``(verdict, modulo, problem)``: a run's word on item ``key`` in its ``items:`` line
    (entries ``KEY VERDICT [modulo a, b]`` separated by ``;``, the grammar of the Expert's
    ``decision_table.parse_items``; ``KEY:`` and an ``it:`` prefix are read past).
    ``(None, [], None)`` when the line does not speak of it; ``problem`` when it does in
    any other form: an entry that cannot be read, two entries, a list, a range, a
    decorated or differently written key, an entry run into another one's modulo."""
    if str(line or "").strip().lower() in _NO_ITEMS:
        return None, [], None
    hits = []
    for part in _split_top(line, ";"):
        toks = part.split(None, 2)
        k = toks[0].rstrip(":")
        word = norm_verdict(toks[1]) if len(toks) > 1 else ""
        rest = toks[2].strip() if len(toks) > 2 else ""
        good = word in PROOF_VERDICTS and (not rest or bool(_RE_ITEM_MODULO.match(rest)))
        own = (k[3:] if k.startswith("it:") else k) == key
        # a second entry inside this one's modulo ("C1 GAP modulo x, C2 GAP")
        run_in = good and _RE_WORD.search(rest) and (own or _mentions(rest, key))
        if run_in or (not good if own else _mentions(toks[0] if good else part, key)):
            return None, [], ("its items entry %r is not `KEY VERDICT [modulo ids]`, and it "
                              "speaks of item %s" % (part, key))
        if own:
            hits.append((word, rest))
    if not hits:
        return None, [], None
    if len(hits) > 1:
        return None, [], "its items line gives item %s twice" % key
    word, rest = hits[0]
    mod = _split_top(_RE_ITEM_MODULO.sub("", rest, count=1), ",")
    return word, [m for m in mod if m.lower() not in _NO_ITEMS], None


def _override_problem(said, read):
    """Why a run's word on an item does not count against its record's verdict ``said``
    (None when it may)."""
    if read is None:
        return "the decision table cannot be read"
    if said not in ("GAP", "DISPROVED"):
        return "a record's %s is never read past" % (said or "verdict")
    if read["model_problem"]:
        return read["model_problem"]
    weak = ("DISPROVED",) if said == "DISPROVED" else ("DISPROVED", "GAP")
    if not any(w in weak for w in read["others"].values()):
        return "no other item of that run is %s, so nothing says the %s is not on this one" \
            % (said, said)
    return None


def _ids(v):
    """``supersedes`` as a list of ids, whether a scalar (v1) or a list (v2)."""
    if not v:
        return []
    if isinstance(v, (list, tuple, set)):
        return [str(x).strip() for x in v if str(x or "").strip()]
    return [str(v).strip()]


def _qualified(ids, ns):
    """``ids`` with every entry also read in namespace ``ns``: a bare entry (``lem:x`` in
    a paper record) names a record of the claim's own namespace, as
    ``reviews.check_base_subject`` reads it. Compared as full ids, never stripped."""
    out = set()
    for i in ids:
        i = str(i or "").strip()
        if not i:
            continue
        out.add(i)
        if ns and not i.startswith(ns + ":"):
            out.add("%s:%s" % (ns, i))
    return out


def supersedes_closure(claim_id, supersedes=(), supersedes_of=None, limit=64):
    """The ids the claim supersedes, directly (``supersedes``, its own field) or, with
    ``supersedes_of`` (id -> that record's ``supersedes``, or None when it cannot be
    read), through the records it supersedes (a chain of renames, #127). Every entry is
    also read in the namespace of the record that lists it (:func:`_qualified`)."""
    ns_of = (lambda i: str(i).split(":", 1)[0] if ":" in str(i or "") else "")
    out = set(_qualified(_ids(supersedes), ns_of(claim_id)))
    out.discard(str(claim_id or ""))
    if supersedes_of is None:
        return out
    todo, seen = sorted(out), set()
    while todo and len(out) < limit:
        cur = todo.pop(0)
        if cur in seen:
            continue
        seen.add(cur)
        try:
            more = supersedes_of(cur)
        except Exception:       # noqa: BLE001 -- an unreadable record ends its branch
            more = None
        for i in sorted(_qualified(_ids(more), ns_of(cur))):
            if i not in out and i != str(claim_id or ""):
                out.add(i)
                todo.append(i)
    return out


def check_verdict_refs(grounds, resolve, claim_id=None, supersedes=(), supersedes_of=None,
                       item=None, runs=None):
    """Problems (empty when fine) tying each verdict row of proof/computation ``grounds``
    to its review record on disk. ``resolve(ref)`` returns a path or None. Each record
    must exist and carry the row's ``verdict`` and ``run_id``; when it records them,
    its ``subject`` must be ``claim_id`` (with or without the namespace), its
    ``statement_hash`` the row's, and its reviewer (``agent``, or the hook that landed
    it) one of the basis' graders.

    The one exception (T-0476, a renamed record): in reword grounds of basis proof, a
    base row (not the reword row) whose ``base_subject`` (the row's, else the grounds')
    is the record's subject is accepted when ``supersedes`` -- the claim's own
    ``supersedes`` field, a scalar or a list, a bare entry read in the claim's
    namespace -- lists that id, or (#127) when ``supersedes_of`` reaches it through the
    records the claim supersedes (:func:`supersedes_closure`). Once a base row is
    admitted so, the reword record resting on it (the one whose ``base_hash`` is that
    row's hash) must record that same ``base_subject``, or be filed under it.

    On a reword chain (#127) an earlier link's record (a reword row that is not the last
    link) may be about such a superseded id too, on the same condition; each reword row
    is compared with its own ``base_hash`` / ``base_pass`` (the grounds' stand in only
    for the last link's).

    ``item`` (#180; the caller has compared the grounds' ``item_hash`` with the item's
    current one): each row's verdict is compared with the run's word on that item
    (:func:`item_word`), lowered to the weakest step under it; a run that gives none is
    read by its record's verdict. ``runs`` (``core.itemread.Runs``) reads the runs as the
    decision table does. A word that differs from its record's verdict counts on the
    conditions of the module's docstring only; without ``runs``, never. Reword grounds are
    read by the record's verdict."""
    g = grounds or {}
    if g.get("basis") not in ("proof", "computation"):
        return []
    fit = PROOF_GRADERS if g["basis"] == "proof" else COMPUTATION_GRADERS
    sup = _ids(supersedes)
    claim_ns = str(claim_id or "").split(":", 1)[0] if ":" in str(claim_id or "") else ""
    sup_full = supersedes_closure(claim_id, supersedes, supersedes_of)
    rows_all = [r for r in g.get("verdicts") or [] if isinstance(r, dict)]
    many = sum(1 for r in rows_all if is_reword(r)) > 1
    final_h = str(g.get("statement_hash") or "").strip()
    admitted = []               # (base_subject, statement hash) of rows admitted so
    reword_recs = []            # (ref, record fields) of the reword rows
    probs = []
    if g["basis"] != "proof" or is_reword(g):
        item = None
    named = []                  # (ref, input) the runs name for the item
    paths = []                  # the records' files
    on_item = False             # a run counts on the item against its record's verdict
    for r in rows_all:
        ref = str(r.get("ref") or "").strip()
        if not ref:
            continue            # check_grounds reports it
        p = resolve(ref)
        try:
            with open(str(p), encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, TypeError):
            probs.append("review record %s: not found on disk" % ref)
            continue
        f = record_fields(text)
        if not f.get("verdict") or not f.get("run_id"):
            probs.append("review record %s: not a landed review record (no verdict and "
                         "run_id in its frontmatter)" % ref)
            continue
        said, row_says = norm_verdict(f["verdict"]), norm_verdict(r.get("verdict"))
        word, inputs, bad, by = None, [], None, ""
        if item:
            paths.append(p)
            word, inputs, bad = item_word(
                items_line(text) or (runs.body_items(text) if runs else ""), item)
            if not bad and f.get(item) and _RE_WORD.match(f[item].upper()):
                bad = "it gives item %s as a field of its own, not in `items:`" % item
            read = runs.read(p) if runs else None
            own = word
            if read and word is None:
                inputs = read["whole"]
            elif read and read["word"]:
                inputs = inputs + [x for x in read["modulo"] if x not in inputs]
                if PROOF_VERDICTS.index(read["word"]) > PROOF_VERDICTS.index(word):
                    word, by = read["word"], " by its steps"
        if bad:
            probs.append("review record %s: %s" % (ref, bad))
        elif (word or said) != row_says:
            probs.append("review record %s says %s%s, the grounds say %s"
                         % (ref, word or said, (" on item %s%s" % (item, by)) if word
                            else "", row_says))
        elif word and (own != said or by):      # a step lowers an item, it refutes none
            on_item = True
            why = _override_problem(said, read)
            if why:
                probs.append("review record %s says %s, and its %s on item %s%s does not "
                             "count against it: %s" % (ref, said, word, item, by, why))
        named += [(ref, x) for x in inputs]
        if f["run_id"] != str(r.get("run_id") or "").strip():
            probs.append("review record %s is run %s, the grounds say %s"
                         % (ref, f["run_id"], r.get("run_id")))
        # the last link of a chain is the reword row on the grounds' statement hash
        last = is_reword(r) and (not many or _h(r) == final_h)
        subj = f.get("subject")
        if claim_id and subj:
            want = {str(claim_id), str(claim_id).split(":", 1)[-1]}
            if subj not in want and subj.split(":", 1)[-1] not in want:
                bs = str(r.get("base_subject") or g.get("base_subject") or "").strip()
                proof_rw = g.get("basis") == "proof" and is_reword(g)
                if proof_rw and not is_reword(r) and bs \
                        and bs in _qualified([subj], claim_ns):
                    if bs in sup_full:
                        admitted.append((bs, _h(r) or _h(f)))
                    else:
                        probs.append("review record %s is about base_subject %s, which "
                                     "%s does not list in supersedes (%s): a base pass "
                                     "of another record counts only for the record that "
                                     "supersedes it" % (ref, bs, claim_id,
                                                        ", ".join(sup) or "none"))
                elif proof_rw and is_reword(r) and many and not last:
                    # an earlier link filed under a superseded id (#127)
                    q = _qualified([subj], claim_ns)
                    hit = sorted(q & sup_full)
                    if hit:
                        admitted.append((hit[0], _h(r) or _h(f)))
                    else:
                        probs.append("review record %s (a link of the reword chain) is "
                                     "about %s, which %s does not supersede (%s)"
                                     % (ref, subj, claim_id, ", ".join(sup) or "none"))
                else:
                    probs.append("review record %s is about %s, not %s"
                                 % (ref, subj, claim_id))
        h = str(r.get("statement_hash") or g.get("statement_hash") or "")
        if f.get("statement_hash") and h and f["statement_hash"] != h:
            probs.append("review record %s was given on statement %s, the grounds say %s"
                         % (ref, f["statement_hash"], h))
        if is_reword(r) != is_reword(f):
            probs.append("review record %s is %s, the grounds give it as %s"
                         % (ref, "a reword run" if is_reword(f) else "a blind run",
                            "a reword run" if is_reword(r) else "a blind verdict"))
        elif is_reword(r):
            reword_recs.append((ref, f))
            # the record must carry the reword run's own judgement and base, and they
            # must be the row's (or, for the last link, the grounds')
            for k in ("base_hash", "reword_scope", "base_pass", "base_subject"):
                fb = g.get(k) if (k != "reword_scope" and last) else ""
                want = str(r.get(k) or fb or "")
                have = str(f.get(k) or "")
                if not want:
                    continue
                if not have:
                    probs.append("review record %s records no %s, the grounds say %s"
                                 % (ref, k, want))
                elif have.strip().lower() != want.strip().lower():
                    probs.append("review record %s has %s %s, the grounds say %s"
                                 % (ref, k, have, want))
        who = norm_role(f.get("agent")) or LANDED_BY.get(f.get("landed_by", ""), "")
        if who and who not in fit:
            probs.append("review record %s was written by %s, not a %s reviewer (%s)"
                         % (ref, who, g["basis"], " / ".join(fit)))
    if on_item and runs is not None:
        why = runs.proposal_problem(paths)
        if why:
            probs.append("the runs do not carry item %s against a record's verdict: %s"
                         % (item, why))
        for ref, x in named:
            why = runs.lost(x)
            if why:
                probs.append("review record %s confirms item %s modulo %s, which the "
                             "grounds' modulo does not name: %s (add it to grounds.modulo)"
                             % (ref, item, x, why))
    # a base pass of a superseded id counts only with a reword run that was told of it:
    # the reword record resting on the admitted row records it as base_subject, or (a
    # chain link filed beside it) is about that id itself
    for bs in sorted({b for b, _h0 in admitted}):
        hashes = {h0 for b, h0 in admitted if b == bs}
        resting = [(ref, f) for ref, f in reword_recs
                   if not many or str(f.get("base_hash") or "").strip() in hashes]
        for ref, f in resting:
            have = str(f.get("base_subject") or "").strip()
            if have == bs or (not have and bs in _qualified([f.get("subject") or ""],
                                                            claim_ns) and many):
                continue
            probs.append("review record %s records %s, but the base rows stand on "
                         "base_subject %s: the reword run must name the base pass's "
                         "subject" % (ref, ("base_subject %s" % have) if have
                                      else "no base_subject", bs))
    return probs


def summary(grounds, human="the human"):
    """One line for a history row: what the change rests on (no ': ', so the row stays
    a bare value in the dialect)."""
    if not grounds:
        return "%s's word" % human
    b = grounds.get("basis")
    if b == "human":
        where = str(grounds.get("where") or "").strip()
        return '%s\'s word "%s"%s' % (human, str(grounds.get("quote")).strip(),
                                      (" (%s)" % where) if where else "")
    rows = grounds.get("verdicts") or []
    if not rows:
        return str(grounds.get("note") or "").strip()
    runs = ", ".join("%s %s" % (norm_verdict(r.get("verdict")), r.get("run_id")) for r in rows)
    return "%s review (%s)" % (b, runs)
