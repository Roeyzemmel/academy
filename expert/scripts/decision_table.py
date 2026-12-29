"""decision_table.py -- the proof-review decision table, applied mechanically.

    py decision_table.py A.md [B.md|-] [--established id1,id2] [--primary M1,M2] [--json]
    py decision_table.py canon [--subject S] ITEM...   # each input in canonical spelling

Takes the verdict records of run A and (optionally) run B -- files landed by
``land_verdict.py`` under ``<expert home>/reviews/<ns>/<id>/<pass>/`` or any text
ending in a ``VERDICT`` block -- and prints the outcome. The review-chair runs it
and follows it; it never substitutes its own reading (roster-rules.md, rule 3).

The table (from the old /paper:verify, in the academy's verdict words):

| Run A | Run B | Outcome |
|---|---|---|
| CONFIRMED | not yet run | ``awaiting-b``: launch B with the identical brief |
| CONFIRMED | CONFIRMED, no inputs on either | ``confirmed``: propose ``proved``; recolour earned |
| CONFIRMED modulo X | CONFIRMED modulo X (same set) | ``confirmed-modulo``: propose ``proved-modulo``; recolour only if every input in X is established |
| CONFIRMED (modulo X) | CONFIRMED modulo Y, X and Y differ only in definitions | a definition tagged ``notation-only`` in its registry record is dropped (``dropped_definitions``); any other is an input of both runs (``kept_definitions``), so ``confirmed-modulo`` (#103) |
| CONFIRMED (modulo X) | CONFIRMED modulo Y, still different after the mechanical reduction, no blocking step | ``settle-dependencies``: no status yet; the dependency-settler classifies each differing input (``differing_inputs``), ``settle_deps.py`` checks and applies it (#121) |
| CONFIRMED (modulo X) | CONFIRMED modulo Y, a run naming a blocking step | ``disagreement`` |
| CONFIRMED | GAP | ``disagreement``: no status; file the weaker run's blocking step |
| CONFIRMED over a weaker item, or paired with such a run | | where the whole verdicts decide (a run gives no ``items:``), that run is read as its weakest item and modulo its items' inputs too (#190), with an anomaly: never a status from the stronger word |
| a whole verdict weaker than every item the run gives | any | the whole verdict decides, by the rows here, with an anomaly: no item gets a status (#190) |
| DISPROVED (either run) | any | ``disproved``: no status; the counterexample goes to the human at once |
| GAP | not run | ``single-negative``: no status; A's blocking step is the repair item; B skipped by design |
| PLAUSIBLE (either run) | any non-DISPROVED | ``degraded``: a fallback verdict never counts; re-run that run on a primary |
| two CONFIRMED with a shared run id, differing statement hashes or subjects | | ``invalid-pair``: no status; the pair is not two independent reviews of one statement |
| anything else | | ``no-change``: report the union of the findings (a fallback: with the four verdict words and the sequencing rule no input reaches it) |
| run A missing or unreadable | | ``incomplete`` |

A **reword run** (T-0347, the human's decision of 2026-10-12: a statement reworded after a CONFIRMED x2
pass gets one informed run, not a new blind pair) is a record with ``mode: reword``,
``base_pass``, ``base_hash`` and ``reword_scope`` (equivalent / weaker / covered /
exceeds). Given as run A, it is decided by ``decide_reword`` against the base pass's
A and B (found beside the reword pass, or ``--base-dir``): R CONFIRMED with scope
equivalent / weaker / covered on a base the table confirms on ``base_hash`` gives
``confirmed`` / ``confirmed-modulo`` (the base's modulo plus R's), with grounds of
``mode: reword``; R GAP gives ``reword-gap`` (#147, the human's ruling of 2026-11-28: "gaps
in reword reviews - this counts as a reword as well, compared to the last verified
statement": no status; R's blocking step is the repair item, routed as a blind GAP's,
and the next pass is a reword against the claim's last confirmed pass, which
``registry.py stale`` names, once the repair lands; R's own base is checked and an
unconfirmed one is an anomaly); CONFIRMED with ``exceeds`` gives ``full-pass-needed`` (no
status; a fresh blind pass: a defensive route, since rigor-reviewer.md makes ``exceeds`` a
GAP); a missing, abandoned or unconfirmed base, another hash, subject or pass, a
shared run id or an unchanged statement gives ``invalid-base``. A reword record given as
run B is an ``invalid-pair``: it is never half of a blind pair.

A reword run may stand on a **confirmed reword pass** (#127, the human's ruling of
2026-11-27: "rewording in general should have the previous confirmed statement as
reference"). ``base_records`` reads such a base pass (one run R, no A and B) as
``(R, None)`` with ``R["_base"]`` its own base, followed back to the blind CONFIRMED x2
root (at most :data:`MAX_CHAIN` links, no loops); ``decide_reword`` decides the base link
first, and the new run's ``base_hash`` must be the hash that link confirmed (its
``statement_hash``). The outcome carries the chain's modulo (each link's plus the root's),
``chain`` (the passes from the root to the base) and ``root_pass`` / ``root_hash``; the
grounds hold every link's row (newest first) and the root's two rows. A broken link
(missing, abandoned, not confirmed, GAP, another hash) gives ``invalid-base``. A reword
record naming ``root_pass`` / ``root_hash`` must name the chain's.

The base pass's modulo is carried over only while it is open (#133): an input
established at conclude time (the registry's ``proved`` on its current statement, a
matching card or a notation-only definition, read through ``registry.core.discharge``
by ``registry_established``; or named by ``--established``) is dropped from the reword
outcome (``established_dropped``), and R proposes ``proved`` when none remains. The CLI
reads the registry for every mode (``--no-registry`` turns it off), so ``--established``
need not list the proved inputs by hand.

A reword run on a **renamed** record (T-0476) names ``base_subject``: the superseded id
whose reviews folder holds the base pass. The base is then read from
``<reviews>/<ns>/<dir of base_subject>/<base_pass>/`` and its runs must be about
``base_subject``; the result and its grounds (top level and every row) carry
``base_subject``. Whether the claim supersedes that id is checked where the status is
set (``registry.core.grounds.check_verdict_refs``) and when the pass is opened
(``reviews.py new-pass --base-subject``), not here.

A **structured record** (#127, the human's ruling of 2026-11-27: "Hypotheses + items")
is decided per item when its runs carry ``items:`` (``C1 CONFIRMED; C2 CONFIRMED modulo
X; C3 GAP``): each item by the table above on its own entries, the whole outcome
derived (``decide_items``: all confirmed -> ``confirmed``; all confirmed or
confirmed-modulo -> ``confirmed-modulo`` with the union; an item awaiting B ->
``awaiting-b``; else ``per-item``, with ``items`` and ``proposed_items``). Each item's
grounds carry ``item`` and ``item_hash``. An input of a run's own modulo line that none of
its items lists is read on every item it CONFIRMED (#190). A run without ``items:`` on a structured
record falls back to the whole-statement decision, with ``items_note``. A run A that is
CONFIRMED on at least one item launches B (``should_launch_b``). A suggested dependency
(``add_dependency`` of a run CONFIRMED as a whole) is not decided per item (#182): the
amend table decides, on the whole statement (``decide_amend``, ``_read_by_items``).

A **stepped proof** (#127, phase 3c; the human's decisions D5 (B) and D8 (b) of 2026-12-02)
has a ``steps.json`` in its pass folder, written by the verify workflow at the pass's
start (``reviews.py steps-json``); the CLI reads the one beside run A (``--steps`` names
another, ``-`` none). Its runs give ``steps:``, one word per level-1 step (``<1>1
CONFIRMED; <1>4 GAP; <1>6 CONFIRMED modulo nb:DEF-3``; a sub-step only with a finding).
Decisions stay per item (or on the whole statement); :func:`check_steps` adds the
consistency checks first: a level-1 step without a word is the anomaly
``steps-incomplete``; an item (or the statement) a run calls CONFIRMED while a step of its
closure is weaker is an anomaly, and the item is read at the weaker word (a GAP item then
routes as any GAP); a CONFIRMED item lacking a modulo its closure's steps carry is read
modulo it too; a step outside every item's closure (#202) adds its inputs to the whole's,
read on every CONFIRMED item, and its weaker word to ``steps_note``; a ``blocking`` must name a step the run calls GAP; and (D8 (b)) the
closure's proposed modulo and hypotheses against the run's item modulo and
``hypotheses_used`` are anomalies only, the run's word deciding. When A and B disagree,
the steps where their words differ are named in the summary and on every item to file
(``steps.differ``). A run without ``steps:`` on a stepped proof is read as today, with
``steps_note``; a proof without ``steps.json`` is decided exactly as before; a reword or
amend pass is not checked.

Mechanical rules applied before the table:

* The primaries are workspace.json's ``grading.primaryModels``, equal in authority
  (``PRIMARY_MODELS``, Fable, Opus 5.5 and Opus 5.6, when the workspace sets none); ``--primary``
  takes a comma-separated list instead. A CONFIRMED given on any other model (Sonnet,
  Haiku, an older Opus, a bare ``opus`` that names no version, or no model at all) is
  read as PLAUSIBLE (roster-rules.md, "Graders degrade"). Every run's recorded model is kept
  in ``runs[].model``.
* The definition rule (the human's ruling of 2026-11-20 on #103, replacing T-0148's
  unconditional drop, which gave the wrong ``proved`` on T-1475): a definition listed in
  a CONFIRMED run's modulo stays an input, giving ``proved-modulo``, unless its registry
  record is tagged ``notation-only`` (``tags: [notation-only]``; a reviewer's own
  ``(notation only)`` mark is read past, never trusted). A tagged definition is dropped
  from both lists (``dropped_definitions``); any other definition either run lists is an
  input of both (``kept_definitions``, one per definition, its pointer variant when
  there is one), mechanically, so it never reaches the dependency-settler; it is kept
  out of the stage-1 reduction (never a route for a case-4 drop) and added back after.
  An entry with an open ``[CHECK]`` is not kept: it is held to the settler's case 9 like
  any input. A pending kept definition is a ``definition-input`` item, never a
  ``verify-input``: a ``decision`` to the human, filed at most once per definition id
  (``route.once``, ``route.title``), whether to tag it notation-only; a definition with
  an open ``[CHECK]`` both runs list is a ``definition-check`` decision, filed the same
  way. The tag is read on the head (``d (item 2)`` tagged is dropped); an entry with an
  open ``[CHECK]`` is never dropped. The same rule
  applies to a reword run's and an amend pass's modulo. Both lists are named in the
  grounds' note. An id is a definition when the registry kind of its head token
  (``definition_head``: pointer text and a ``#`` pinpoint removed) is a definition
  (``definition`` / ``def`` / ``defn``, looked up through the registry engine), or, when
  the registry cannot be read or has no such record, when its label starts with
  ``defn:`` / ``def:`` or its id with ``DEF-``. A ``bib:`` input is never one.
* One input, one spelling (#103): before any comparison every modulo list (a run's own,
  its items' and its steps', #191, and ``--established``) is normalised by
  ``normalise_modulo``: split only on top-level commas (a list landed split inside
  brackets is rejoined), a pointer's trailing text dropped, an unqualified label qualified with the subject's namespace, an alias
  resolved to its record id, and a pinpoint's punctuation between word and number
  removed (``#Thm-2.6`` = ``#Thm2.6``). A ``disagreement`` that remains carries
  ``modulo_options``: the union and the intersection, the ruling's two options.
* Differing inputs are not a conflict (#121; the human's design of 2026-11-20): two
  CONFIRMED runs, neither naming a blocking step, whose modulo lists differ are first
  reduced mechanically, stage 1 of the human's fixed order, only where the registry shows
  it (``links_of``, qid -> ``{depends_on, cites, modulo}``; the CLI passes
  ``registry_links``): the definition rule above; case 13, a shared input that is itself proved-modulo carries its modulo; case
  4, an input only one run lists is dropped when another listed input reaches it through
  ``depends_on`` (transitively, never through the subject) or, for a card
  ``bib:KEY[#PIN]``, ``cites`` KEY. What still differs gives ``settle-dependencies``:
  ``differing_inputs`` each with its admissibility facts (``input_facts``: an open
  [CHECK], registry existence with an unknown namespace counted as not shown, a cycle
  back to the subject), both runs' lists in ``modulo_lists``, the drops in
  ``dropped_inputs``, and ``grounds_template`` (both verdict rows, no modulo, no note:
  ``grounds`` itself stays None). The settler and ``settle_deps.py`` take it from there.
* B present after a non-CONFIRMED A is a process anomaly (B should not have run);
  it is reported, and the outcome is taken from A alone.

Every item to file (``file_items``) carries its ``route``, from ``follow_up`` (the role
cut, academy/references/roster-rules.md): a finding classed ``hypothesis`` or
``statement`` (the VERDICT block's ``gap_class``; without one, a blocking step that
names a hypothesis, an assumption or the statement, or asks to strengthen a hypothesis
or weaken the claim), and any missing proof step, is a ``prove`` ticket to the
Researcher with the falsifier -- never an Author ``apply`` / ``write`` ticket. Only a
``wording`` finding goes back to the statement's owner as a ``question``.

Exit code: 0 on an outcome, 2 on a usage error. The JSON carries ``grounds`` in the
shape ``claims_propose_status`` / ``check_grounds`` expect.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import _academy as ac  # noqa: E402

VERDICTS = ("CONFIRMED", "PLAUSIBLE", "GAP", "DISPROVED")
#: the reword run's own fields (T-0347): blank on every blind run
REWORD_FIELDS = ("mode", "base_pass", "base_hash", "reword_scope", "base_subject",
                 "root_pass", "root_hash")
#: the reword fields a record carries only when its brief gave them: ``base_subject``
#: (T-0476, a renamed record) and the chain's blind root (#127, a reword on a reword)
REWORD_OPTIONAL = ("base_subject", "root_pass", "root_hash")
#: the longest reword chain followed back to its blind root (a loop guard)
MAX_CHAIN = 32
#: the dependency amendment (the human's design, 2026-11-20): ``add_dependency`` is a
#: reviewer's suggestion (inputs the proof relies on but does not list); ``amended_with``
#: is an amend run's list of the dependencies the amendment added (``mode: amend``, with
#: ``base_pass`` and ``base_hash`` naming run A of the same pass)
AMEND_FIELDS = ("add_dependency", "amended_with")
#: a structured record's per-item reading (#127): ``items`` (``C1 CONFIRMED; C2 CONFIRMED
#: modulo paper:lem:x; C3 GAP``) and ``hypotheses_used`` (the H's the proof used)
ITEM_FIELDS = ("items", "hypotheses_used")
#: a stepped proof's per-step reading (#127, phase 3c; the human's decision D5 (B)): one
#: word per level-1 step, ``<1>0 CONFIRMED; <1>4 GAP; <1>6 CONFIRMED modulo nb:DEF-3``
STEP_FIELDS = ("steps",)
FIELDS = ("subject", "pass", "run", "run_id", "verdict", "modulo", "model",
          "statement_hash", "blocking", "ticket", "gap_class") + REWORD_FIELDS + AMEND_FIELDS \
    + ITEM_FIELDS + STEP_FIELDS
LIST_FIELDS = ("modulo",) + AMEND_FIELDS
#: a reword run's reading of the new wording against the proof as reviewed: ``equivalent``
#: (the same content), ``weaker`` (implied by the old statement), ``covered`` (claims more
#: than the old statement, but only what the reviewed proof already shows), ``exceeds``
#: (claims more than the proof gives: a full blind pass)
REWORD_SCOPES = ("equivalent", "weaker", "covered", "exceeds")
REWORD_CARRIES = ("equivalent", "weaker", "covered")
#: a finding's class (VERDICT ``gap_class``): what it touches decides who repairs it
GAP_CLASSES = ("hypothesis", "statement", "proof", "wording")
RE_HYPOTHESIS = re.compile(r"(?i)hypothes|assum|\bstatement\b|STRENGTHEN_HYPOTHESIS|"
                           r"WEAKEN_CLAIM|OVERSTATED|falsifi|counterexample to the statement")
NONE_WORDS = ("", "none", "-", "n/a", "[]", "null")
#: a registry namespace: the only shape joined into a reviews path (``base_subject``)
RE_NS = re.compile(r"^[a-z0-9][a-z0-9-]*$")

OUTCOMES = ("awaiting-b", "confirmed", "confirmed-modulo", "disagreement", "disproved",
            "single-negative", "degraded", "invalid-pair", "no-change", "incomplete",
            "full-pass-needed", "invalid-base", "awaiting-amendment", "invalid-amend",
            "new-pass-after-amendment", "settle-dependencies", "per-item", "reword-gap")


# ----------------------------------------------------------------------------
# Statement hash
# ----------------------------------------------------------------------------

_CACHE = {}


def _engine_model():
    """The registry engine's ``model`` module: imported from the package, else (the
    package not importable) loaded by path from ``<academy repo>/academy/registry/core/
    model.py`` under a private name, else None."""
    try:
        plugin = os.path.join(ac.repo_root(), "academy")
        if plugin not in sys.path:
            sys.path.insert(0, plugin)
        import importlib
        return importlib.import_module("registry.core.model")
    except ImportError:
        pass
    try:
        import importlib.util
        path = os.path.join(ac.repo_root(), "academy", "registry", "core", "model.py")
        spec = importlib.util.spec_from_file_location("_expert_registry_model", path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod        # its dataclasses look their module up
        spec.loader.exec_module(mod)
        return mod
    except Exception:       # noqa: BLE001 -- no engine on this machine
        return None


def _engine_statement_hash_of():
    """``registry.core.model.statement_hash_of``, imported so this hash is always the
    engine's own -- the text ``py -m registry statement <ns:id>`` hashes -- rather than
    a reimplementation that could silently drift from it (the package, else its
    ``model.py`` loaded by path). Only with no engine on this machine at all, the hash
    of the text without its reword marks (the form stored before 2026-12-02)."""
    if "fn" not in _CACHE:
        mod = _engine_model()
        fn = getattr(mod, "statement_hash_of", None) if mod is not None else None
        if fn is None:
            def fn(text):
                # the reword marks are not part of the statement (#137)
                norm = " ".join(ac.strip_reword_marks(str(text or "")).split())
                return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]
        _CACHE["fn"] = fn
    return _CACHE["fn"]


def statement_hash_forms(text):
    """The forms a stored hash of ``text`` may have, the current one first (the engine's
    ``statement_hash_forms``; a hash stored before 2026-12-02 on a LaTeX statement was
    taken on the whole text, notes included)."""
    mod = _engine_model()
    fn = getattr(mod, "statement_hash_forms", None) if mod is not None else None
    return fn(text) if fn is not None else [statement_hash(text)]


def statement_hash(text):
    """sha256 of the statement with all whitespace collapsed, first 16 hex digits --
    the same computation as ``py -m registry statement <ns:id>``, imported from the
    registry engine when it can be found (see ``_engine_statement_hash_of``)."""
    return _engine_statement_hash_of()(text)


# ----------------------------------------------------------------------------
# Parsing a verdict
# ----------------------------------------------------------------------------

RE_FIELD = re.compile(r"^\s*([A-Za-z_]+)\s*:\s*(.*?)\s*$")
#: the VERDICT fields whose value may wrap onto indented lines (#127)
CONTINUED = ("steps", "items")


def _split_list(v):
    if isinstance(v, list):
        items = _rejoin(v)
    else:
        s = str(v or "").strip()
        if s.lower() in NONE_WORDS:
            return []
        if s.startswith("[") and s.endswith("]"):     # a flow list [a, b], not a pinpoint "x [Thm 11]"
            s = s[1:-1]
        items = _split_top(s)
    out = []
    for it in items:
        it = ac.unquoted(it)
        if it and it.lower() not in NONE_WORDS:
            out.append(it)
    return out


_OPEN, _CLOSE = "([{", ")]}"


def _split_top(s):
    """Split ``s`` on the commas and semicolons outside brackets (#103: a pointer
    ``lem:x (lifting, for covers)`` is one input, not two)."""
    out, depth, cur = [], 0, []
    for ch in str(s):
        if ch in _OPEN:
            depth += 1
        elif ch in _CLOSE:
            depth = max(0, depth - 1)
        elif ch in ",;" and depth == 0:
            out.append("".join(cur))
            cur = []
            continue
        cur.append(ch)
    out.append("".join(cur))
    if depth:            # an unclosed bracket: no nesting to respect, split flat
        return re.split(r"[,;]", str(s))
    return out


def _rejoin(items):
    """A list landed before #103 was split inside brackets: put the pieces of one
    bracketed pointer back together (``['x (a', 'b)']`` -> ``['x (a, b)']``)."""
    out, cur, depth = [], None, 0
    for it in items:
        t = str(it)
        cur = t if cur is None else cur + ", " + t.strip()
        depth += sum(t.count(c) for c in _OPEN) - sum(t.count(c) for c in _CLOSE)
        if depth <= 0:
            out.append(cur)
            cur, depth = None, 0
    if cur is not None:  # an unclosed bracket: leave the list as it was landed
        return [str(it) for it in items]
    return out


def norm_verdict(v):
    """One of VERDICTS, or '' if ``v`` is not a verdict word.

    Accepts the word alone or followed by commentary (``CONFIRMED (on fable)``);
    the old six statuses are *not* accepted: a reviewer must use the four words.
    """
    s = " ".join(str(v or "").upper().replace("_", " ").split())
    for w in VERDICTS:
        if s == w or s.startswith(w + " ") or s.startswith(w + "(") or s.startswith(w + ","):
            return w
    return ""


def parse_verdict_block(text):
    """The fields of the last ``VERDICT`` block in ``text`` (a dict), or None.

    The block is a line reading ``VERDICT`` followed by ``key: value`` lines, up
    to a blank line, a code fence or the end. Keys are lower-cased.
    """
    lines = str(text or "").replace("\r\n", "\n").split("\n")
    start = None
    for i, ln in enumerate(lines):
        if ln.strip().strip("`*#: ").upper() == "VERDICT":
            start = i
    if start is None:
        return None
    out = {}
    last = None
    for ln in lines[start + 1:]:
        if not ln.strip() or ln.strip().startswith("```"):
            if out:
                break
            continue
        m = RE_FIELD.match(ln)
        if last in CONTINUED and ln[:1].isspace() and not (
                m and m.group(1).lower() in FIELDS + ("verdict",)):
            # a wrapped ``steps:`` / ``items:`` line (#127): an indented continuation
            out[last] = (out[last] + " " + ln.strip()).strip()
            continue
        if not m:
            break
        last = m.group(1).lower()
        # a second ``items:`` line is read too (#195): the reader names an item given twice
        out[last] = "%s; %s" % (out[last], m.group(2)) if last == "items" and out.get(last) \
            else m.group(2)
    return out or None


def parse_record(text):
    """A verdict record from a landed file (frontmatter) or a raw report (VERDICT block).

    Returns a dict with the FIELDS (``modulo`` a list, ``verdict`` normalised, ''
    when missing) plus ``problems`` (list of strings) and ``raw_verdict``.
    """
    fields = None
    if str(text or "").lstrip().startswith("---"):
        try:
            meta, _body = ac.read_frontmatter(text)
            fields = {k: meta.get(k) for k in FIELDS if k in meta}
        except ac.AcademyError:
            fields = None
    if fields is None or not fields.get("verdict"):
        block = parse_verdict_block(text)
        if block is not None:
            fields = dict(fields or {})
            fields.update(block)
    elif any(not fields.get(k) for k in ("gap_class",) + AMEND_FIELDS + ITEM_FIELDS
             + STEP_FIELDS):
        # a landed record keeps the report (and its VERDICT block) as its body
        block = parse_verdict_block(text) or {}
        for k in ("gap_class",) + AMEND_FIELDS + ITEM_FIELDS + STEP_FIELDS:
            if not fields.get(k) and block.get(k):
                fields[k] = block[k]
    rec = {k: "" for k in FIELDS}
    for k in LIST_FIELDS:
        rec[k] = []
    rec["problems"] = []
    if not fields:
        rec["problems"].append("no VERDICT block or verdict record found")
        rec["raw_verdict"] = ""
        return rec
    for k in FIELDS:
        v = fields.get(k)
        if k in LIST_FIELDS:
            rec[k] = _split_list(v)
        else:
            rec[k] = "" if v is None else str(v).strip()
    rec["raw_verdict"] = rec["verdict"]
    rec["verdict"] = norm_verdict(rec["verdict"])
    if not rec["verdict"]:
        rec["problems"].append("verdict %r is not one of %s"
                               % (rec["raw_verdict"], ", ".join(VERDICTS)))
    if rec["blocking"].lower() in NONE_WORDS:
        rec["blocking"] = ""
    gc = rec["gap_class"].strip().lower()
    rec["gap_class"] = gc if gc in GAP_CLASSES else ""
    rec["mode"] = rec["mode"].strip().lower()
    sc = rec["reword_scope"].strip().lower()
    rec["reword_scope"] = sc if sc in REWORD_SCOPES else ""
    line = ac.items_line(text) or rec["items"]
    rec["items_line"] = "" if isinstance(line, dict) else str(line)
    rec["items"], rec["item_problems"] = parse_items(line)
    rec["steps"], rec["step_problems"] = parse_steps(rec["steps"])
    hu = rec["hypotheses_used"]
    rec["hypotheses_used"] = [] if str(hu).strip().lower() in NONE_WORDS \
        else [h.strip() for h in re.split(r"[,;\s]+", str(hu)) if h.strip()]
    return rec


def parse_items(v):
    """``({key: {"verdict": W, "modulo": [...]}}, problems)`` of a VERDICT block's
    ``items:`` line (#127): entries separated by ``;``, each ``KEY VERDICT [modulo a, b]``
    (``KEY:`` and an ``it:`` prefix on a paper label are read past). Empty for none. A line
    with a problem gives no item a status (:func:`_unread_items`)."""
    return _entries(v, "items")


#: a step's full name in a ``steps:`` entry or a ``blocking`` line (#127, phase 3c)
RE_STEP_NAME = re.compile(r"^<[0-9]+>[0-9]+(?:\.<[0-9]+>[0-9]+)*$")
RE_STEP_REF = re.compile(r"<[0-9]+>[0-9]+(?:\.<[0-9]+>[0-9]+)*")


def parse_steps(v):
    """``({step: {"verdict": W, "modulo": [...]}}, problems)`` of a VERDICT block's
    ``steps:`` line (#127, phase 3c; the human's decision D5 (B)): entries separated by
    ``;``, each ``<1>4 VERDICT [modulo a, b]`` (a level-2 step by its full name,
    ``<1>4.<2>2``, only when it carries a finding). Empty for none."""
    return _entries(v, "steps", key_ok=RE_STEP_NAME.match,
                    key_hint="a step name (<1>4, or <1>4.<2>2 for a sub-step)")


def _entries(v, what, key_ok=None, key_hint=""):
    """The ``KEY VERDICT [modulo ids]`` entries of an ``items:`` or ``steps:`` line, by the
    academy's one strict reader (``academy_common._verdicts``, #195: the keeper and the
    landing hook read the line with it too)."""
    if isinstance(v, dict) and all(isinstance(e, dict) and e.get("verdict") for e in v.values()):
        return v, []
    return ac.verdict_entries(v, what, key_ok, key_hint)


def _unread_items(rec):
    """``(rec, note)``: a run whose ``items:`` line has a problem gives no item a word
    (#195): what the line meant to say of any item is not known, so the run is read on the
    whole statement, no stronger than any verdict word the line holds. One that is still
    CONFIRMED then has no readable verdict (``problems``: the outcome is ``incomplete`` and
    the run is relaunched); a GAP or a DISPROVED keeps its route."""
    if not rec or rec.get("problems") or not rec.get("item_problems"):
        return rec, ""
    said = [v["verdict"] for v in (rec.get("items") or {}).values()]
    said += ac.line_words(rec.get("items_line") or "; ".join(rec["item_problems"]))
    word = ac.weakest_word([rec["verdict"]] + said)
    why = "its items line cannot be read (%s)" % "; ".join(rec["item_problems"])
    out = dict(rec, items={}, verdict=word)
    if word == "CONFIRMED":
        out["problems"] = [why + ": it confirms nothing; relaunch the run"]
        return out, ""
    return out, "run %s: %s: no item gets a word from it, and the run is read as %s" % (
        rec.get("run") or "?", why, word)


def is_reword(rec):
    """True when ``rec`` is a reword run's record (``mode: reword``, T-0347)."""
    return bool(rec) and str(rec.get("mode") or "").strip().lower() == "reword"


def is_amend(rec):
    """True when ``rec`` is an amend run's record (``mode: amend``, 2026-11-20): run B
    reviewing the proof amended with the dependencies run A suggested."""
    return bool(rec) and str(rec.get("mode") or "").strip().lower() == "amend"


# ----------------------------------------------------------------------------
# Who repairs a finding (the role cut)
# ----------------------------------------------------------------------------

def gap_class(rec):
    """The class of a run's blocking finding: the VERDICT's ``gap_class`` when given,
    else ``hypothesis`` when the blocking step names a hypothesis, an assumption or the
    statement (or asks to strengthen a hypothesis / weaken the claim), else ``proof``.
    '' when the run names no blocking step. Unclassified is never read as wording: a
    wording finding must say so."""
    if not rec:
        return ""
    if rec.get("gap_class"):
        return rec["gap_class"]
    text = rec.get("blocking") or ""
    if not text:
        return ""
    return "hypothesis" if RE_HYPOTHESIS.search(text) else "proof"


def follow_up(item, subject="", producer_role="", rec=None):
    """The ticket a ``file_items`` entry becomes: ``{kind, to_role, final_to, gap_class,
    why}``. roster-rules.md "Role cut", rule 3: hypothesis-level findings, statement
    changes and missing arguments go to the Researcher as ``prove`` tickets with the
    falsifier (an existing input the proof only fails to cite is no missing argument: for a
    paper's tex proof, an ``apply`` ticket to its Author, #179); a counterexample goes to the human; a ``wording`` finding alone goes back
    to the statement's owner."""
    kind = item.get("kind")
    gc = item.get("gap_class") or gap_class(rec)
    if kind == "counterexample":
        return {"kind": "decision", "to_role": "human", "final_to": None, "gap_class": gc,
                "why": "a counterexample goes to the human at once"}
    if kind == "verify-input":
        # #172: the title names the input alone (a verify ticket's title is where its claim is
        # read), the citing claim is in the ask; a card has no proof to review
        i = item.get("text") or ""
        card = i.startswith("bib:")
        return {"kind": "cite" if card else "verify", "to_role": "expert", "final_to": None,
                "gap_class": gc, "title": "%s %s" % ("Cite" if card else "Verify", i),
                "ask": "Establish %s, a modulo input of %s." % (i, subject or "the claim"),
                "why": "an input that is a library card: its verdict, or a better pinpoint"
                       if card else "an input that is itself a proof to review"}
    if kind == "definition-input":
        # #103 (the coordinator's decision on the review of 47ab60e): a definition has no
        # status to verify; the human says once per definition whether it is notation-only
        d = item.get("definition") or item.get("text") or ""
        return {"kind": "decision", "to_role": "human", "final_to": None, "gap_class": gc,
                "once": True, "title": "Definition input: %s" % d,
                "ask": ("%s is an input of %s: tag it notation-only (tags: [notation-only] "
                        "on its registry record; then the claim can be proved) or keep it "
                        "as an input (the claim stays proved-modulo it)"
                        % (d, subject or "the claim")),
                "why": "a definition kept as an input (the definition rule, #103): filed "
                       "at most once per definition id, across passes and claims"}
    if kind == "definition-check":
        # re-review of e800543, R2: a definition with an open [CHECK] that both runs list
        # has no status to verify; the human resolves the check, once per entry
        d = item.get("definition") or ""
        e = " ".join(str(item.get("text") or "").split())
        return {"kind": "decision", "to_role": "human", "final_to": None, "gap_class": gc,
                "once": True, "title": "Definition check: %s" % e,
                "ask": ("%s is an input of %s with an open check (%s): resolve the check, "
                        "or tag %s notation-only; the claim stays proved-modulo it until "
                        "then" % (d, subject or "the claim", e, d)),
                "why": "an open [CHECK] on a definition both runs list (case 9's mark): a "
                       "definition is never a verify ticket"}
    if kind == "inputs":
        return {"kind": "decision", "to_role": "human", "final_to": None, "gap_class": gc,
                "why": "the runs disagree on the inputs: a ruling or a re-run"}
    if kind == "add-dependency":
        # 2026-11-20: the producer adds exactly these to the proof and its depends_on; the
        # verify ticket waits on it, and run B then reviews the amended proof (amend mode)
        if producer_role == "author":
            # #179: the proof is the paper's tex, which no Researcher edits, and the Author's
            # inbox rejects a prove ticket; citing an existing input is an edit already
            # decided, no new argument
            return {"kind": "apply", "to_role": "author", "final_to": None,
                    "mode": "repair", "gap_class": "proof",
                    "why": "a dependency the paper's proof relies on but does not cite: its "
                           "Author cites it in the tex proof and adds it to depends_on (an "
                           "apply ticket: no new argument); it files no verify ticket"}
        return {"kind": "prove", "to_role": "researcher",
                "final_to": "scientist" if producer_role == "scientist" else None,
                "mode": "repair", "gap_class": "proof",
                "why": "a dependency the proof relies on but does not list: the producer "
                       "adds it to the proof and to depends_on (prove ticket, mode repair)"}
    if producer_role == "scientist":
        return {"kind": "question", "to_role": "researcher", "final_to": "scientist",
                "gap_class": gc, "why": "a lab claim: the Scientist repairs, through "
                                        "the Researcher (not a neighbour of the Expert)"}
    if gc == "wording":
        owner = producer_role or "author"
        return {"kind": "question", "to_role": owner, "final_to": None, "gap_class": gc,
                "why": "wording only: the statement's owner, in its next wording batch "
                       "(a pinned statement waits for the human's release)"}
    return {"kind": "prove", "to_role": "researcher", "final_to": None,
            "gap_class": gc or "proof",
            "why": "a %s finding: the Researcher repairs it (prove ticket with the "
                   "falsifier), never an Author apply or write ticket"
                   % (gc or "proof-step")}


# ----------------------------------------------------------------------------
# Which inputs are definitions (the definition rule, #103; T-0148 is replaced)
# ----------------------------------------------------------------------------

DEFINITION_KINDS = ("definition", "def", "defn")
RE_DEF_LABEL = re.compile(r"^(?:defn?:|DEF-)")


def registry_kind(qid):
    """The registry kind of ``qid`` (``ns:id``): the record's ``kind`` field, else its
    entity type; None when the registry engine, the namespace's home or the record
    cannot be found. Loaded through the engine (``registry.core.federation``), never by
    reading files."""
    ns, _, name = str(qid or "").partition(":")
    if not name or ns == "bib":
        return None
    try:
        plugin = os.path.join(ac.repo_root(), "academy")
        if plugin not in sys.path:
            sys.path.insert(0, plugin)
        from registry.core import federation, workspace as rws
        info = rws.namespaces().get(ns)
        home = info and info.get("home")
        if not home or not os.path.isdir(str(home)):
            return None
        rec = federation.store(ns, home).get(name)
    except Exception:        # an unreadable registry falls back to the label
        return None
    if rec is None:
        return None
    return str(rec.fields.get("kind") or rec.type or "").strip().lower() or None


def definition_head(item):
    """The registry id an input names, read on its head token (review of 47ab60e): the
    reviewer's ``(notation only)`` mark, pointer text after a space, ``(`` or ``[`` and a
    ``#`` pinpoint removed. ``s1:GEO-9 (clause 2)`` -> ``s1:GEO-9``,
    ``paper:defn:c#labelled-points`` -> ``paper:defn:c``; ``""`` for a ``bib:`` card or
    free text."""
    s = ac.unquoted(item)
    s = RE_NOTATION_MARK.sub("", s)
    if not s or s.startswith("bib:"):
        return ""
    tok = re.split(r"\s|\(|\[", s, maxsplit=1)[0].split("#", 1)[0]
    return tok if _bare_id(tok) else ""


def is_definition(qid, kind_of=None):
    """True when the input ``qid`` names a definition: by the registry kind of its head
    (``definition_head``; ``kind_of``, default ``registry_kind``) when the registry knows
    it, else by its label (``ns:defn:...``, ``ns:def:...``, ``ns:DEF-...``). A ``bib:``
    input never is."""
    q = str(qid or "").strip()
    if not q or q.startswith("bib:"):
        return False
    head = definition_head(q) or q
    kind = (kind_of or registry_kind)(head)
    if kind:
        return kind.lower() in DEFINITION_KINDS
    _ns, _, name = head.partition(":")
    return bool(RE_DEF_LABEL.match(name or head))


# The definition rule (the human's ruling of 2026-11-20 on #103, replacing T-0148's drop):
# a definition listed in a modulo stays an input, of both runs, unless it is marked
# notation-only on the registry record (a reviewer's own mark is not trusted). T-0148 dropped every definition one run
# listed, which turned a pair that differed on a definition the argument relies on into a
# wrong ``proved`` (T-1475, #103's third comment).

#: the reviewer's mark: the modulo entry ends with ``(notation only)`` (any case, a hyphen
#: or a space between the words)
RE_NOTATION_MARK = re.compile(r"(?i)\s*\(\s*notation[\s-]+only\s*\)\s*$")
#: the registry's mark: the definition record's ``tags`` include this tag
NOTATION_TAG = "notation-only"


def registry_tags(qid):
    """The ``tags`` of the record ``qid`` (``ns:id``), lower-cased; None when the registry,
    the home or the record cannot be found."""
    ns, _, name = str(qid or "").partition(":")
    if not name or ns == "bib":
        return None
    try:
        plugin = os.path.join(ac.repo_root(), "academy")
        if plugin not in sys.path:
            sys.path.insert(0, plugin)
        from registry.core import federation, workspace as rws
        info = rws.namespaces().get(ns)
        home = info and info.get("home")
        if not home or not os.path.isdir(str(home)):
            return None
        rec = federation.store(ns, home).get(name)
    except Exception:        # an unreadable registry marks nothing
        return None
    if rec is None:
        return None
    raw = (getattr(rec, "fields", None) or {}).get("tags") or []
    return [str(t).strip().lower() for t in ([raw] if isinstance(raw, str) else raw)]


def notation_only(item, kind_of=None, tags_of=None):
    """The definition id ``item`` names when it is marked notation-only, else None: the
    registry record's ``tags`` (``tags_of``, default ``registry_tags``) include
    ``notation-only``, and it is a definition (``is_definition``). A reviewer's
    ``(notation only)`` on the entry is read past, never trusted on its own. Anything
    else stays an input."""
    s = str(item or "").strip()
    head = definition_head(s)       # the tag is the record's: read on the head (R1)
    if not head or has_open_check(s):
        return None
    if not is_definition(head, kind_of):
        return None
    # the reviewer's own mark is not trusted (review of e9a0272: a run could mark a
    # definition the argument relies on): only the registry record's tag drops it
    tags = (tags_of or registry_tags)(head) or ()
    return head if NOTATION_TAG in [str(t).strip().lower() for t in tags] else None


def merge_kept(spellings):
    """One kept input per definition (nit (a) of the review of 47ab60e): the spellings
    grouped by ``definition_head``; a group keeps its pointer variants (``d (item 2)``),
    each once, and the bare id only when it has none. Sorted."""
    groups = {}
    for x in spellings:
        groups.setdefault(definition_head(x) or x, set()).add(x)
    out = []
    for head, xs in groups.items():
        out.extend(sorted(x for x in xs if x != head) or [head])
    return sorted(out)


def apply_definition_rule(lists, kind_of=None, tags_of=None):
    """The definition rule (the human's ruling of 2026-11-20 on #103) over modulo lists:
    ``(rest, dropped, kept)``. ``dropped``: the definitions tagged ``notation-only`` in
    their registry records (``notation_only``), out of every list. ``kept``: every other
    definition any list names (``is_definition``, read on the head token), spelled without
    the reviewer's mark, one per definition (``merge_kept``): an input of every run, added
    back by the caller after the comparison, so it is never a route for a case-4 drop.
    ``rest``: each list without the definitions. An entry with an open ``[CHECK]`` is not
    kept: it stays in ``rest`` and is held to the settler's case 9 like any input."""
    dropped, kept, rest = set(), [], []
    for lst in lists:
        out = []
        for item in lst or ():
            gone = notation_only(item, kind_of, tags_of)
            if gone:
                dropped.add(gone)
            elif (definition_head(item) and not has_open_check(item)
                  and is_definition(item, kind_of)):
                kept.append(RE_NOTATION_MARK.sub("", " ".join(str(item).split())).strip())
            else:
                out.append(item)
        rest.append(out)
    return rest, sorted(dropped), merge_kept(kept)


def _input_items(pending, run, kept, kind_of=None):
    """The items a pending input becomes: a ``verify-input``, or, for a kept definition
    (``kept``), a ``definition-input`` naming the definition's id (review of 47ab60e,
    finding 3: a definition has no status to verify; the human decides once whether it is
    notation-only), or, for a definition with an open ``[CHECK]`` both runs list, a
    ``definition-check`` (re-review, R2: the human resolves the check; no verify)."""
    kept, out = set(kept or ()), []
    for i in pending:
        if i in kept:
            out.append({"run": run, "kind": "definition-input", "text": i,
                        "definition": definition_head(i) or i})
        elif has_open_check(i) and is_definition(i, kind_of):
            out.append({"run": run, "kind": "definition-check", "text": i,
                        "definition": definition_head(i) or i})
        else:
            out.append({"run": run, "kind": "verify-input", "text": i})
    return out


# ----------------------------------------------------------------------------
# One spelling per input (#103): the runs' modulo lists are compared canonically
# ----------------------------------------------------------------------------

# the label prefixes of a paper's statements: ``lem:y`` written without its namespace
LABEL_PREFIXES = {"lem", "thm", "defn", "def", "cor", "prop", "fact", "rmk", "obs",
                  "ex", "claim", "conj", "eq", "sec", "nota", "assm", "hyp"}


def _registry_lookup(qid):
    """``(readable, record id or None)`` for ``qid`` (``ns:name``): ``readable`` is False
    when the registry, the home or the store cannot be read (the id is then unknown, not
    absent)."""
    ns, _, name = str(qid or "").partition(":")
    if not name or ns == "bib":
        return False, None
    try:
        plugin = os.path.join(ac.repo_root(), "academy")
        if plugin not in sys.path:
            sys.path.insert(0, plugin)
        from registry.core import federation, workspace as rws
        spaces = rws.namespaces()
        if spaces and ns not in spaces:
            # no registry namespace of the workspace (check:, tex:, uncited:): read, and no
            # record (#121: not shown to exist, never "may exist")
            return True, None
        info = spaces.get(ns)
        home = info and info.get("home")
        if not home or not os.path.isdir(str(home)):
            return False, None
        store = federation.store(ns, home)
        rid, exact = store.lookup(name)
        # only the id itself or a registered alias: a profile's normalisation (case,
        # a trailing sub-item letter: CRIT-3a -> CRIT-3) is not the same input
        if rid and not exact and name not in [str(a) for a in (store.aliases(rid) or ())]:
            rid = None
    except Exception:        # an unreadable registry leaves the spelling as written
        return False, None
    return True, ("%s:%s" % (ns, rid) if rid else None)


def registry_canonical(qid):
    """The record id ``qid`` (``ns:name``) resolves to in the registry, aliases
    included; None when the registry, the home or the record cannot be found."""
    return _registry_lookup(qid)[1]


def registry_established(items, subject=""):
    """``{input: assessment}`` of the inputs among ``items`` that the registry shows
    established **now** (#133): ``registry.core.discharge.established_now`` on each, the
    discharge's own rule (a ``proved`` record on its current statement, a ``bib:`` card
    pinpoint whose card says match, a definition tagged notation-only), read from the
    home of the subject's namespace. {} when the registry cannot be read: the table then
    goes by ``--established`` alone, as before."""
    ns = str(subject or "").partition(":")[0]
    out = {}
    try:
        plugin = os.path.join(ac.repo_root(), "academy")
        if plugin not in sys.path:
            sys.path.insert(0, plugin)
        from registry.core import discharge, workspace as rws
        info = rws.namespaces().get(ns) or {}
        home = info.get("home")
        if not home or not os.path.isdir(str(home)):
            return {}
        for it in items:
            if it in out:
                continue
            a = discharge.established_now(it, ns, str(home))
            if a.get("established"):
                out[it] = {k: a.get(k) for k in ("input", "id", "status", "why")}
    except Exception:        # noqa: BLE001 -- an unreadable registry establishes nothing
        return {}
    return out


def registry_exists(qid):
    """True / False: the registry (readable) has / lacks the record ``qid`` (False too for
    a namespace the workspace has none of: ``check:``, ``tex:``, ``uncited:``); None when
    it cannot be read. For a differing input None is "not shown to exist", like False
    (``input_facts``); only an add_dependency suggestion reads it as "may exist"."""
    readable, rid = _registry_lookup(qid)
    return (rid is not None) if readable else None


RE_DEP_ID = re.compile(r"^[a-z0-9][a-z0-9-]*:[^\s()\[\]{}<>,;#]+$")
RE_DEP_BIB = re.compile(r"^bib:[A-Za-z0-9][A-Za-z0-9_:.+/-]*$")
#: an open check mark (``[CHECK]``, ``[CHECK T-1144]``, any case): what it marks is not
#: verified, so it is never a dependency (#121, case 9)
RE_OPEN_CHECK = re.compile(r"(?i)\[\s*check\b")
#: one word of a pinpoint: a slug with a digit (``Thm2.6``, ``2-3``, ``Lem4.2-reading``),
#: a section sign, or a pinpoint word (``Assumption 3.2``, ``§2.3 Example``)
RE_PIN_TOKEN = re.compile(r"^(?:[\w.'+/:§-]*\d[\w.'+/:§-]*|§[\w.'+/:§-]*)$")
PIN_WORDS = {
    "thm", "thms", "theorem", "theorems", "lem", "lemma", "lemmas", "prop", "props",
    "proposition", "propositions", "cor", "corollary", "corollaries", "def", "defn",
    "definition", "definitions", "rmk", "rem", "remark", "remarks", "sec", "sect",
    "section", "sections", "item", "items", "p", "p.", "pp", "pp.", "page", "pages", "ex",
    "example", "examples", "exercise", "eq", "equation", "fig", "figure", "tab", "table",
    "claim", "step", "fact", "obs", "observation", "ch", "chapter", "app", "appendix",
    "assumption", "assumptions", "part", "case", "line", "lines", "para", "paragraph",
    "conj", "conjecture", "notation", "construction", "proof", "statement"}
RE_PIN_SLUG = re.compile(r"^[\w.'+/:§-]+$")
#: the items of a pinpointed result, ``(a)``, ``(ii)``, ``(a)-(c)`` (#168): one letter, a
#: roman numeral or a number in each bracket; any other bracket is pointer text
_PIN_ITEM = r"\((?:[A-Za-z]|[ivxIVX]{2,6}|\d{1,2})['′]?\)"
RE_PIN_ITEMS = re.compile(r"(?<=\w)\s*(%s(?:\s*(?:-{1,3}|[–—])?\s*%s)*)(?=\s|$)"
                          % (_PIN_ITEM, _PIN_ITEM))
RE_PIN_ITEMS_END = re.compile(r"(?<=\w)(?:%s-?)*%s$" % (_PIN_ITEM, _PIN_ITEM))


def has_open_check(item):
    """True when ``item`` carries an open check mark (``[CHECK ...]``)."""
    return bool(RE_OPEN_CHECK.search(str(item or "")))


def pinpoint_ok(pin):
    """True when ``pin`` (the text after ``#``) is a pinpoint, not free text: one slug
    with no brackets (``Thm2.6``, ``labelled-points``), or a few words each a pinpoint
    word or carrying a number (``Assumption 3.2``, ``§2.3 Example``, ``items 2-3``); a word
    may end with the items it means (``Prop1.40(a)-(c)``, #168)."""
    words = [RE_PIN_ITEMS_END.sub("", w) for w in _norm_pin_items(pin).split()]
    if not words:
        return False
    if len(words) == 1:
        return bool(RE_PIN_SLUG.match(words[0]))
    return all(RE_PIN_TOKEN.match(w) or w.lower() in PIN_WORDS for w in words)


def dependency_ok(item, exists=None):
    """True when ``item`` (in canonical spelling) names an existing result, as a suggested
    dependency must (2026-11-20 review): a registry id ``ns:id`` (known to the registry
    when ``exists``, qid -> True / False / None for unreadable, can tell) or a
    ``bib:KEY``, either with an optional ``#pinpoint`` (``pinpoint_ok``: a pinpoint, never
    free text after it). A statement in words, a bare unqualified id, a pointer phrase or
    anything carrying an open ``[CHECK ...]`` is not a dependency: a lemma that remains to
    be proved is a GAP (#121: the 93e5325 report)."""
    s = ac.unquoted(item)
    if has_open_check(s):
        return False
    head, hash_, pin = s.partition("#")
    if hash_ and not pinpoint_ok(pin):
        return False
    if head.startswith("bib:"):
        return bool(RE_DEP_BIB.match(head))
    if not RE_DEP_ID.match(head):
        return False
    if exists is not None and exists(head) is False:
        return False
    return True


def _check_deps(rec, exists, notes):
    """``rec`` with a suggestion that names no existing result made GAP-equivalent for
    the amend route: the verdict GAP, the blocking step the suggestion, no
    add_dependency (an anomaly in ``notes``)."""
    if not rec or rec.get("problems") or not rec.get("add_dependency"):
        return rec
    bad = [d for d in rec["add_dependency"] if not dependency_ok(d, exists)]
    if not bad:
        return rec
    out = dict(rec)
    out["add_dependency"] = []
    out["dependencies_not_results"] = bad
    notes.append("run %s suggests add_dependency %s, which is not an existing result (a "
                 "registry id ns:id, or bib:KEY[#pinpoint]): not a dependency; the run "
                 "counts as GAP for the amend route (a lemma that remains to be proved is "
                 "a GAP)" % (rec.get("run") or "?", ", ".join(bad)))
    if str(rec.get("verdict") or "").upper().startswith("CONFIRMED"):
        out["verdict_as_written"] = rec.get("verdict")
        out["verdict"] = "GAP"
        # the run is GAP, so are its items (#127): else B is launched for them
        out["items"] = {k: dict(v, verdict="GAP") if v.get("verdict") == "CONFIRMED" else v
                        for k, v in (rec.get("items") or {}).items()}
        out["blocking"] = ("the proof relies on %s, which is not an existing result: it "
                           "remains to be proved" % "; ".join(bad))
    return out


def canon_input(item, subject="", canon=None):
    """One modulo input in its canonical spelling, never merging two different inputs:
    whitespace collapsed and quotes stripped; a ``#`` pinpoint's punctuation between a
    theorem-style word and its number removed (``#Thm-2.6`` -> ``#Thm2.6``); and, for a
    bare id only (no space or bracket before the ``#``), an unqualified paper label
    qualified (``lem:y`` -> ``paper:lem:y``: with the subject's namespace when that is
    an Author's, or when the registry knows the qualified id) and an alias resolved to
    its record id (``canon``, default ``registry_canonical``: exact ids and registered
    aliases only). Pointer text (``lem:y (first clause)``) is kept as written: it may
    restrict the input."""
    s = ac.unquoted(item)
    if not s:
        return s
    head, hash_, pin = s.partition("#")
    if hash_:
        pin = _norm_pinpoint(pin)
    if " " in head or any(c in head for c in _OPEN + _CLOSE) or head.startswith("bib:"):
        return head + hash_ + pin
    lookup = canon or registry_canonical
    sub_ns = str(subject or "").partition(":")[0]
    if ":" not in head:
        # a bare notebook id (OBS-3): qualified only when the registry knows it
        got = lookup("%s:%s" % (sub_ns, head)) if sub_ns else None
        return (got or head) + hash_ + pin
    if head.partition(":")[0].lower() in LABEL_PREFIXES:
        q = "%s:%s" % (sub_ns, head) if sub_ns else ""
        if not q or not (producer_role_for(subject) == "author" or lookup(q)):
            return head + hash_ + pin
        head = q
    got = lookup(head)
    return (got or head) + hash_ + pin


RE_PIN_GLUE = re.compile(
    r"(?i)(\b(?:thm|theorem|lem|lemma|prop|proposition|cor|corollary|defn?|definition|rmk|"
    r"rem|remark|sect?|section|item|pp?|ex|example|eq|fig|figure|tab|table|claim|step|"
    r"fact|obs|ch|chapter|app|appendix)|§)[\s.\-]+(?=\d)")


def _norm_pinpoint(pin):
    """A pinpoint without the punctuation between a word and its number:
    ``Thm-2.6``, ``Thm 2.6`` -> ``Thm2.6``; ``item-4`` -> ``item4``; ``p. 2`` -> ``p2``;
    and its items next to it (``_norm_pin_items``)."""
    return _norm_pin_items(RE_PIN_GLUE.sub(r"\1", pin.strip()))


def _norm_pin_items(pin):
    """A pinpoint's items in one spelling (#168): ``1.40 (a)--(c)`` -> ``1.40(a)-(c)``.
    verify.js depKey does the same."""
    return RE_PIN_ITEMS.sub(
        lambda m: re.sub(r"[-–—]+", "-", re.sub(r"\s+", "", m.group(1))), str(pin or ""))


def normalise_modulo(items, subject="", canon=None):
    """``items`` in canonical spelling, duplicates dropped, order kept."""
    out = []
    for it in items or ():
        c = canon_input(it, subject, canon)
        if c and c not in out:
            out.append(c)
    return out


# ----------------------------------------------------------------------------
# Two CONFIRMED runs' differing inputs (#121): the mechanical part, through the registry
# ----------------------------------------------------------------------------

#: a card pinpoint as one mechanical input: ``bib:KEY`` or ``bib:KEY#PIN``, the pinpoint
#: with no pointer text (no space, no bracket) that could restrict it
RE_CARD = re.compile(r"^bib:([A-Za-z0-9][A-Za-z0-9_:.+/-]*)(?:#[^\s()\[\]{}]+)?$")
#: the most records one closure walks (a guard, never reached by a real registry)
CLOSURE_CAP = 5000


def registry_links(qid):
    """``{"depends_on": [qid...], "modulo": [qid...], "cites": [KEY...]}`` of the record
    ``qid`` (``ns:name``), read through the registry engine: its ``depends_on`` and
    ``modulo`` links qualified (with the record's namespace when they name none) and
    resolved to record ids, its ``cites`` bibkeys bare; None when the registry, the home
    or the record cannot be found."""
    ns, _, name = str(qid or "").partition(":")
    if not name or ns == "bib":
        return None
    try:
        plugin = os.path.join(ac.repo_root(), "academy")
        if plugin not in sys.path:
            sys.path.insert(0, plugin)
        from registry.core import federation, workspace as rws
        spaces = rws.namespaces()
        info = spaces.get(ns)
        home = info and info.get("home")
        if not home or not os.path.isdir(str(home)):
            return None
        rec = federation.store(ns, home).get(name)
    except Exception:        # an unreadable registry normalises nothing
        return None
    if rec is None:
        return None
    got = {"depends_on": [], "modulo": []}
    for rel, tgt in getattr(rec, "links", None) or ():
        t = str(tgt or "").strip()
        if rel not in got or not t:
            continue
        if t.partition(":")[0] not in spaces or not t.partition(":")[2]:
            t = "%s:%s" % (ns, t)
        t = registry_canonical(t) or t
        if t not in got[rel]:
            got[rel].append(t)
    cites = []
    raw = (getattr(rec, "fields", None) or {}).get("cites") or []
    for k in ([raw] if isinstance(raw, str) else raw):
        k = str(k).strip()
        k = (k[4:] if k.startswith("bib:") else k).partition("#")[0].strip()
        if k and k not in cites:
            cites.append(k)
    return {"depends_on": got["depends_on"], "modulo": got["modulo"], "cites": cites}


def is_declared(item, declared):
    """True when the proof declares ``item``: ``declared`` is the subject's
    ``registry_links``; an id (its ``#pinpoint`` or pointer text aside) in its
    ``depends_on`` or ``modulo``, a ``bib:KEY[#PIN]`` whose KEY it ``cites``."""
    if not declared:
        return False
    head = re.split(r"[\s#(\[{]", str(item or ""), maxsplit=1)[0]
    if head.startswith("bib:"):
        return head[4:] in (declared.get("cites") or ())
    return head in (declared.get("depends_on") or ()) or head in (declared.get("modulo") or ())


def _bare_id(item):
    """A registry id with no pinpoint and no pointer text (``ns:id``), not a ``bib:``."""
    s = str(item or "")
    return not s.startswith("bib:") and bool(RE_DEP_ID.match(s))


def _closure(qid, links_of, memo, stop=None):
    """``(ids, keys)``: every record ``qid`` reaches through its registry links, as
    ``{id: how}`` (``depends_on``, transitively; ``modulo`` once the path has crossed a
    ``modulo`` link: a carried modulo, #121 case 13), and every bibkey ``qid`` or one of
    those records ``cites``."""
    key = (qid, stop)
    if key in memo:
        return memo[key]
    ids, keys, todo, seen = {}, set(), [(qid, "depends_on")], {qid}
    while todo and len(seen) <= CLOSURE_CAP:
        node, how = todo.pop(0)
        got = links_of(node) or {}
        keys.update(got.get("cites") or ())
        for rel in ("depends_on", "modulo"):
            step = "modulo" if rel == "modulo" else how
            for d in got.get(rel) or ():
                ids.setdefault(d, step)
                if d not in seen and d != stop:      # never walk through the subject
                    seen.add(d)
                    todo.append((d, step))
    memo[key] = (ids, keys)
    return memo[key]


def reduce_differing(ma, mb, links_of=None, declared=None, subject=""):
    """The mechanical stage of two CONFIRMED runs' differing modulo lists (#121, stage 1):
    ``{dropped, differing, agreed}``. ``dropped``: ``[{"input", "via", "how", "case"}]``,
    an input only one run lists that ``via`` reaches through the registry (``links_of``):
    ``how`` ``modulo`` (``via`` carries it as a modulo, at any depth: case 13),
    ``depends_on`` (transitively) or ``cites`` (a card pinpoint ``bib:KEY[#PIN]`` whose
    KEY ``via`` or a record it reaches cites): case 4, granularity. ``via`` is a bare
    registry id both runs list, or one only the other run lists that the proof declares
    (``declared``, the subject's ``registry_links``: the more direct input); two inputs
    that reach each other drop neither. ``differing``: what is left for the
    dependency-settler, sorted. ``agreed``: what both runs list plus each declared input
    that covers the other run's (sorted). Without the registry nothing is dropped. The
    notation-only definitions are dropped and every other definition is put in both lists
    before this (``notation_only``, ``kept_definitions``): no definition differs here."""
    ma, mb = set(ma), set(mb)
    shared = ma & mb
    only_a, only_b = ma - mb, mb - ma
    dropped, memo = [], {}
    if links_of is not None:
        heads = sorted(y for y in shared if _bare_id(y))
        for x in sorted(only_a | only_b):
            if has_open_check(x):
                continue          # an open [CHECK] is held to case 9, never case 4
            other = only_b if x in only_a else only_a
            vias = heads + sorted(y for y in other if _bare_id(y) and is_declared(y, declared))
            card = RE_CARD.match(x)
            for y in vias:
                ids, keys = _closure(y, links_of, memo, subject or None)
                if subject and (y == subject or subject in ids):
                    continue      # a via that is circular through the subject drops nothing
                if _bare_id(x) and x in ids and y not in _closure(x, links_of, memo)[0]:
                    how = ids[x]
                    dropped.append({"input": x, "via": y, "how": how,
                                    "case": 13 if how == "modulo" else 4})
                    break
                if card and card.group(1) in keys:
                    dropped.append({"input": x, "via": y, "how": "cites", "case": 4})
                    break
    gone = {d["input"] for d in dropped}
    covering = {d["via"] for d in dropped} - shared - gone
    differing = sorted((only_a | only_b) - gone - covering)
    return {"dropped": dropped, "differing": differing, "agreed": sorted(shared | covering)}


def _result_head(item, subject="", canon=None):
    """``(head, pointer)``: the existing-result part of an input, in canonical spelling, and
    whether pointer text follows it. ``lem:y (first clause)`` under ``paper:lem:x`` ->
    ``("paper:lem:y", True)`` (a pointer restricts an existing result: its id is
    normalised, #103, before anything is looked up); ``bib:LMW16#§2.3 Example`` is whole
    (a pinpoint of words); free text gives ``("", False)``. The open-check mark is not
    looked at here (``has_open_check``)."""
    s = ac.unquoted(item)
    if dependency_ok(s):
        return s, False
    tok = re.split(r"\s|\(|\[", s, maxsplit=1)[0]
    if tok and tok != s and dependency_ok(tok):
        return canon_input(tok, subject, canon), True
    if ":" not in tok and tok and tok != s:
        # an unqualified paper label with pointer text (``lem:y`` has its colon; ``OBS-3``
        # with pointer text is qualified only when the registry knows it)
        got = canon_input(tok, subject, canon)
        if got != tok and dependency_ok(got):
            return got, True
    return "", False


def input_facts(item, run, subject="", exists=None, links_of=None, canon=None,
                kind_of=None):
    """The admissibility facts of one differing input (#121), what the dependency-settler
    needs and cannot work out itself: ``{input, run, shape, result, pointer, open_check,
    exists, cycle, definition}``.

    * ``definition``: the input names a definition (``is_definition``, its head token's
      registry kind, ``kind_of``, else its label): no settler case drops it (the
      definition rule, #103; ``settle_deps.py`` refuses by this fact).

    * ``open_check``: the input carries an open ``[CHECK ...]``; it never passes
      ``dependency_ok`` and is held to case 9 (``shape`` ``check`` whatever else it is).
    * ``result``: the existing result it names (``_result_head``: a registry id or a
      ``bib:`` card pinpoint, normalised, pointer text after it allowed, ``pointer`` then
      True), or ``""`` for free text (``shape`` ``text``).
    * ``exists`` (a registry id only): True when the registry (``exists``) shows the
      record; False when it does not show it: a record it lacks, a namespace the
      workspace has none of (``check:``, ``tex:``, ``uncited:``), or a registry that
      cannot be read (``shape`` ``unshown``). Never "may exist". None when the caller
      gave no registry check, and for a card (the library is not read here); False for
      free text.
    * ``cycle``: the result is the subject, or its registry links (``depends_on`` and
      ``modulo``, transitively) reach the subject: circular, case 11 (``shape``
      ``cycle``).
    ``shape`` is the first of ``check``, ``text``, ``card``, ``unshown``, ``cycle``,
    ``id`` that holds."""
    s = str(item or "")
    check = has_open_check(s)
    head, pointer = _result_head(s, subject, canon)
    rid = head.partition("#")[0]
    is_card = head.startswith("bib:")
    known = None
    if not head:
        known = False
    elif not is_card and exists is not None:
        known = exists(rid) is True
    cycle = bool(head) and not is_card and bool(subject) and (
        rid == subject or (links_of is not None
                           and subject in _closure(rid, links_of, {})[0]))
    if check:
        shape = "check"
    elif not head:
        shape = "text"
    elif is_card:
        shape = "card"
    elif known is False:
        shape = "unshown"
    elif cycle:
        shape = "cycle"
    else:
        shape = "id"
    return {"input": s, "run": run, "shape": shape, "result": head, "pointer": pointer,
            "open_check": check, "exists": known, "cycle": cycle,
            "definition": is_definition(s, kind_of)}


def missing_verdict(path, a, b):
    """What to say when a verdict file is not there. It is nearly always one of two
    things (the ledger, five times in five weeks): the run has not ended, so the
    ``land_verdict`` hook has not filed its verdict yet, or the folder is not the pass
    folder (a path relative to another directory, a pass of another statement)."""
    run = "A" if path == a else "B" if path == b else "the base pass"
    folder = os.path.dirname(os.path.abspath(path)) if path else "?"
    there = sorted(os.listdir(folder)) if os.path.isdir(folder) else None
    if there is None:
        what = ("the folder %s does not exist: `reviews.py dir <id> <pass>` prints the pass "
                "folder (an absolute path), `reviews.py list <id>` the passes" % folder)
    else:
        what = ("the pass folder holds %s: the land_verdict hook files a run's verdict when "
                "the reviewer ends, so the run is still going, ended without a VERDICT "
                "block, or landed elsewhere (`reviews.py list <id>`)"
                % (", ".join(there) or "nothing yet"))
    return ("decision_table: run %s's verdict is not at %s; %s. Nothing to decide yet.\n"
            % (run, path, what))


def read_record(path):
    if path in (None, "", "-"):
        return None
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        rec = parse_record(fh.read())
    rec["file"] = path
    return rec


# ----------------------------------------------------------------------------
# The table
# ----------------------------------------------------------------------------

#: the primaries when workspace.json sets no ``grading.primaryModels`` (docs/config.md)
PRIMARY_MODELS = ac.DEFAULT_PRIMARY_MODELS


def configured_primaries(workspace=None):
    """The grading primaries of the workspace (``grading.primaryModels``)."""
    return ac.primary_models(workspace)



def model_label(name):
    """A model name reduced to the label the roster rules use: ``fable``,
    ``opus-<major>.<minor>`` for a versioned Opus, or the family (``opus``, ``sonnet``, ``haiku``) of any other model; the name itself
    (lower-cased) when it names no known family, '' when empty.

    ``claude-opus-5-6``, ``claude-opus-5-6[1m]``, ``Opus 5.6`` and ``opus-5.6`` all
    read as ``opus-5.6``; a bare ``opus`` names no version and reads as ``opus``."""
    return ac.model_label(name)  # the one copy, academy_common (T-0350)


def _primaries(primary=None):
    if primary is None:
        primary = configured_primaries()
    if isinstance(primary, str):
        primary = [p for p in re.split(r"[,;]", primary) if p.strip()]
    return tuple(sorted({model_label(p) for p in primary if model_label(p)}))


def is_primary(model, primary=None):
    """True when ``model`` is one of the primaries (default: the configured ones)."""
    lab = model_label(model)
    return bool(lab) and lab in _primaries(primary)


def effective(rec, primary=None):
    """(verdict, note): CONFIRMED on a non-primary model reads as PLAUSIBLE."""
    v = rec["verdict"]
    if v == "CONFIRMED" and not is_primary(rec.get("model"), primary):
        return "PLAUSIBLE", ("run %s: CONFIRMED on %r, not a primary (%s): read as "
                             "PLAUSIBLE" % (rec.get("run") or "?", rec.get("model") or "an "
                                            "unnamed model", ", ".join(_primaries(primary))))
    return v, ""


def should_launch_b(rec_a, primary=None):
    """Run B is launched only after a positive run A (CONFIRMED on a primary): on a
    structured record (#127), A CONFIRMED on at least one item, unless its whole verdict is
    weaker than every item (#190: that word decides) or its ``items:`` line cannot be read
    (#195: it is relaunched, or its weaker word filed)."""
    rec_a, _note = _unread_items(rec_a)
    if not rec_a or rec_a["problems"] or _whole_weaker(rec_a):
        return False
    if effective(rec_a, primary)[0] == "CONFIRMED":
        return True
    return is_primary(rec_a.get("model"), primary) and any(
        (it or {}).get("verdict") == "CONFIRMED" for it in (rec_a.get("items") or {}).values())


GRADER_ROLE = "expert"    # every proof review here is run by an Expert instance


def producer_role_for(subject, override=None, workspace=None):
    """The role of the instance that produced the reviewed proof: the role that owns
    ``subject``'s namespace in workspace.json (``paper:`` -> ``author``, ``nb:`` ->
    ``researcher``, ``lab:`` -> ``scientist``). ``override`` (a CLI flag) always wins;
    '' when the namespace has no owning instance or workspace.json cannot be read."""
    if override:
        return override
    ns = str(subject or "").split(":", 1)[0].strip()
    if not ns:
        return ""
    try:
        ws = workspace if workspace is not None else ac.load_workspace()
    except ac.AcademyError:
        return ""
    for inst in ws.get("instances", {}).values():
        if inst.get("ns") == ns:
            return inst.get("role") or ""
    return ""


def researcher_for(subject, workspace, bears_on=(), parties=()):
    """``(instance, why)``: the Researcher a claim's falsifier request goes to (review V1
    #5), or ``("human", why)`` when the rule names none or several. In order: the
    Researcher instance owning ``subject``'s namespace; else the one Researcher instance
    owning the namespace of an id in the claim's ``bears_on``; else the one Researcher
    instance among ``parties`` (the verify ticket's and its parent chain's ``from`` and
    ``to``). A step naming several stops at the human: nobody guesses between them."""
    insts = (workspace or {}).get("instances", {}) or {}

    def researcher_of_ns(ns):
        return sorted(n for n, i in insts.items()
                      if i.get("ns") == ns and i.get("role") == "researcher")

    ns = str(subject or "").split(":", 1)[0].strip()
    own = researcher_of_ns(ns) if ns else []
    if len(own) == 1:
        return own[0], "the Researcher owning the namespace %s" % ns
    if len(own) > 1:
        return "human", ("several Researchers own the namespace %s (%s): the human decides"
                         % (ns, ", ".join(own)))
    steps = (
        ("bears_on", sorted({r for b in bears_on or ()
                             for r in researcher_of_ns(str(b).split(":", 1)[0].strip())
                             if ":" in str(b)})),
        ("the ticket's parent chain", sorted({str(p) for p in parties or ()
                                              if (insts.get(str(p)) or {}).get("role")
                                              == "researcher"})))
    for name, found in steps:
        if len(found) == 1:
            return found[0], "the one Researcher named by %s of %s" % (name, subject)
        if len(found) > 1:
            return "human", ("%s of %s names several Researchers (%s): the human decides"
                             % (name, subject, ", ".join(found)))
    return "human", ("no Researcher owns %s's namespace, and neither its bears_on nor the "
                     "ticket's parent chain names one: the human decides" % subject)


def _hand_checked(res, given, established_of):
    """Writes into every grounds of ``res`` the citations of ``--established`` that the
    registry itself does not show established (``established``): the claim-keeper checks them
    against the card's pinpoint field, and otherwise reads them as lost."""
    cites = [x for x in given if x.startswith("bib:")]
    if cites and established_of is not None:
        known = established_of(cites)
        cites = [x for x in cites if x not in known]
    if cites:
        for r in [res] + list((res.get("items") or {}).values()):
            if r.get("grounds"):
                r["grounds"]["established"] = list(cites)


def _grounds(recs, modulo, note, producer_role=""):
    rows = [{"verdict": r["_eff"], "run_id": r.get("run_id") or "",
             "statement_hash": r.get("statement_hash") or "",
             "grader_role": GRADER_ROLE,
             "ref": r.get("file") or ""} for r in recs]
    g = {"basis": "proof", "verdicts": rows, "note": note}
    if producer_role:
        g["producer_role"] = producer_role
    hashes = {r.get("statement_hash") for r in recs if r.get("statement_hash")}
    if len(hashes) == 1:
        g["statement_hash"] = hashes.pop()
    if modulo:
        g["modulo"] = list(modulo)
    return g


def _canon_rec(rec, canon):
    """``rec`` with every modulo list in canonical spelling: its own (``LIST_FIELDS``), its
    items' and its steps' (#191: a list left as written was a second input to every
    comparison, and never matched an established one). ``_item_inputs``: what the items and
    steps name, for :func:`_all_inputs`."""
    if not rec or not any(rec.get(k) for k in LIST_FIELDS + ("items", "steps")):
        return rec
    subj = rec.get("subject")
    out = dict(rec)
    for k in LIST_FIELDS:
        if rec.get(k):
            out[k] = normalise_modulo(rec[k], subj, canon)
    if out.get("modulo") != list(rec.get("modulo") or []):
        out["modulo_as_written"] = list(rec["modulo"])
    named = []
    for k in ("items", "steps"):
        if rec.get(k):
            out[k] = {n: dict(v, modulo=normalise_modulo(v.get("modulo"), subj, canon))
                      for n, v in rec[k].items()}
            named += [m for v in out[k].values() for m in v["modulo"] if m not in named]
    out["_item_inputs"] = named
    return out


def _canon_chain(rec, canon, depth=0):
    """``_canon_rec`` on ``rec`` and on every record of its reword chain (``_base``)."""
    out = _unread_items(_canon_rec(rec, canon))[0]
    if out and out.get("_base") and depth < MAX_CHAIN:
        ba, bb, notes = out["_base"]
        out = dict(out)
        out["_base"] = (_canon_chain(ba, canon, depth + 1),
                        _canon_chain(bb, canon, depth + 1), notes)
    return out


def _all_inputs(recs, depth=0):
    """Every modulo / suggested input of ``recs`` (their items' and steps' too) and of
    their reword chains (canonical, in first-seen order)."""
    out = []
    for r in recs:
        if not r:
            continue
        for k in LIST_FIELDS + ("_item_inputs",):
            for m in r.get(k) or ():
                if m not in out:
                    out.append(m)
        if r.get("_base") and depth < MAX_CHAIN:
            for m in _all_inputs(list(r["_base"][:2]), depth + 1):
                if m not in out:
                    out.append(m)
    return out


def decide(rec_a, rec_b=None, established=(), primary=None, producer_role=None,
           kind_of=None, base=None, base_notes=(), canon=None, exists=None, links_of=None,
           tags_of=None, items_of=None, established_of=None, steps=None, steps_file="",
           recorded=None):
    """Apply the table (``_decide``) and give every item to file its ``route``
    (``follow_up``). ``kind_of`` (qid -> registry kind or None) replaces the registry
    lookup that decides which inputs are definitions, ``tags_of`` (qid -> the record's
    tags or None) the one that reads a definition's ``notation-only`` tag.

    A reword run's record as ``rec_a`` goes to :func:`decide_reword`, with ``base`` the
    base pass's ``(A, B)`` records (``base_records`` finds them) and ``base_notes`` what
    finding them turned up.

    Every modulo list (and ``established``) is first put in canonical spelling
    (``normalise_modulo``, #103), so two runs that name one input two ways agree;
    ``canon`` (qid -> record id or None) replaces the registry's alias lookup.

    A suggested dependency (``add_dependency``) must name an existing result
    (``dependency_ok``; ``exists``, qid -> True / False / None, checks a registry id: the
    CLI passes ``registry_exists``); a run whose suggestion does not is GAP-equivalent
    for the amend route, with an anomaly.

    ``links_of`` (qid -> ``{depends_on, modulo, cites}`` or None; the CLI passes
    ``registry_links``) is the registry's reach for two CONFIRMED runs' differing inputs
    (#121): ``reduce_differing`` drops what it shows mechanically, and ``input_facts``
    gives what is left its admissibility facts (``exists`` reads existence there, and a
    None from it is "not shown"); without it nothing is dropped.

    A run whose ``items:`` line has a problem gives no item a word (:func:`_unread_items`,
    #195).

    ``items_of`` (qid -> ``{"hash": whole hash, "items": {key: {"hash", "status"}}}`` or
    None; the CLI passes ``registry_items``) names a structured record's items (#127):
    a blind pass whose runs carry ``items:`` is then decided per item
    (:func:`decide_items`).

    ``established_of`` (a list of canonical inputs -> ``{input: assessment}`` of those
    established now; the CLI passes ``registry_established``) adds to ``established``
    every modulo input of the runs, of a reword run's base chain and of an amend
    suggestion that the registry shows established at conclude time (#133), so a carried
    or listed input that is already proved never yields ``proved-modulo`` by itself; the
    assessments are in ``established_inputs``.

    ``steps`` (the pass's ``steps.json``, a dict; the CLI reads the one beside run A, or
    ``--steps``) makes a blind pass on a stepped proof check its runs' ``steps:`` words
    against the items (#127, phase 3c: :func:`check_steps`); ``steps_file`` is its path,
    for the result. Without it (a proof without steps, a pass opened before 3c) nothing
    changes. A reword or amend pass is not checked.

    ``recorded`` (the pass's ``items.json``, :func:`items_beside`; the CLI reads it): with it
    an item's grounds keep their ``item_hash`` when only a sibling item was reworded since
    the runs (#200)."""
    rec_a, ua = _unread_items(_canon_rec(rec_a, canon))
    rec_b, ub = _unread_items(_canon_rec(rec_b, canon))
    dep_notes = [n for n in (ua, ub) if n]
    rec_a = _check_deps(rec_a, exists, dep_notes)
    rec_b = _check_deps(rec_b, exists, dep_notes)
    if base:
        base = tuple(_canon_chain(r, canon) for r in base)
    est_info = {}
    subj = (rec_a or {}).get("subject") or ""
    established = normalise_modulo(established, subj, canon)
    if established_of is not None:
        cands = _all_inputs([rec_a, rec_b] + list(base or ()))
        try:
            est_info = dict(established_of(cands, subj) or {})
        except Exception:        # noqa: BLE001 -- the registry read is best effort
            est_info = {}
        established += sorted(est_info)
    rec_a, rec_b = _keep_whole(rec_a), _keep_whole(rec_b)
    step_info = None
    if steps and (steps.get("steps") or steps.get("_error")) and not is_reword(rec_a) \
            and not (is_amend(rec_a) or is_amend(rec_b)):
        rec_a, rec_b, step_info = check_steps(rec_a, rec_b, steps, established)
    whole_a, whole_b, weak_notes = rec_a, rec_b, []
    if not is_reword(rec_a) and not _amend_pair(rec_a, rec_b, primary):
        reg = items_of(rec_a["subject"]) if items_of is not None and (rec_a or {}).get(
            "subject") else None
        keys, short, weak, over = _item_keys(rec_a, rec_b, reg)
        if not keys or short or weak or over:    # the whole verdicts decide, not the items
            (whole_a, na), (whole_b, nb) = _read_by_items(rec_a), _read_by_items(rec_b)
        else:
            (rec_a, na), (rec_b, nb) = _whole_inputs(rec_a), _whole_inputs(rec_b)
            whole_a, whole_b = rec_a, rec_b
        weak_notes = [n for n in (na, nb) if n]
    res = _decide_canon(whole_a, whole_b, established, primary, producer_role, kind_of, base,
                        base_notes, canon, links_of, exists, tags_of)
    res["anomalies"] = weak_notes + list(res.get("anomalies") or [])
    if est_info:
        res["established_inputs"] = [dict(est_info[k], input=k) for k in sorted(est_info)]
    res["anomalies"] = dep_notes + list(res.get("anomalies") or [])
    if res.get("mode") == "amend":
        # #182: the amend table's outcome stands. Deciding it again per item, on entries that
        # carry no add_dependency, launched B blind on the unamended proof
        if any((x or {}).get("items") for x in (rec_a, rec_b)):
            res["items_note"] = ("a dependency is suggested: decided on the whole statement "
                                 "(the amend table), not per item")
    elif not is_reword(rec_a):
        res = decide_items(res, rec_a, rec_b, established, primary, producer_role,
                           kind_of, links_of, exists, canon, tags_of, items_of, recorded)
    if step_info is not None:
        res = attach_steps(res, step_info, steps_file)
    return res


# ----------------------------------------------------------------------------
# Per-item decisions (#127)
# ----------------------------------------------------------------------------

def registry_items(qid):
    """``{"hash": whole hash, "items": {key: {"hash", "status", "modulo"}}}`` of a
    structured record (#127) through the registry engine; None when it is not one or
    cannot be read."""
    ns, _, name = str(qid or "").partition(":")
    if not name:
        return None
    try:
        plugin = os.path.join(ac.repo_root(), "academy")
        if plugin not in sys.path:
            sys.path.insert(0, plugin)
        from registry.core import federation, workspace as rws
        info = rws.namespaces().get(ns)
        home = info and info.get("home")
        if not home or not os.path.isdir(str(home)):
            return None
        st = federation.store(ns, home)
        rid, exact = st.lookup(name)
        if rid is None or not exact:
            return None
        sv = st.structure(rid)
        if not sv:
            return None
        return {"hash": st.statement_hash(rid), "hashes": st.statement_hash_forms(rid),
                "shared": sv["shared"], "items": {k: {"hash": sv["hashes"].get(k), "status": v[0],
                              "modulo": list(v[1])} for k, v in sv["items"].items()}}
    except Exception:        # an unreadable registry: decided as a whole statement
        return None


def items_beside(path, subject):
    """The ``items.json`` of the pass folder holding the run file ``path`` (#200), as the
    registry engine reads it for ``subject`` (``core.itemread.recorded_items``), or None."""
    try:
        plugin = os.path.join(ac.repo_root(), "academy")
        if plugin not in sys.path:
            sys.path.insert(0, plugin)
        from registry.core import itemread
        return itemread.recorded_items(os.path.dirname(os.path.abspath(path)), subject)
    except Exception:        # noqa: BLE001 -- no engine: the whole statement decides
        return None


def _same_item(recorded, recs, reg, key):
    """Whether the runs read item ``key`` as it stands although the statement around it
    changed: they are on the statement ``recorded`` is of, and the item's hash and the hash of
    what the items share are the current ones (#200, ``core.itemread.same_item``)."""
    ih = reg["items"][key].get("hash")
    return bool(recorded and ih and reg.get("shared")) and recorded["shared"] == reg["shared"] \
        and recorded["items"].get(key) == ih \
        and all(r.get("statement_hash") == recorded["statement_hash"] for r in recs)


def _item_rec(rec, key):
    """Run ``rec`` read on item ``key`` alone: that item's verdict and modulo."""
    if rec is None:
        return None
    it = (rec.get("items") or {}).get(key)
    out = dict(rec)
    out.pop("_eff", None)
    out["items"] = {}
    out["add_dependency"] = []
    out["verdict"] = it["verdict"]
    out["raw_verdict"] = it["verdict"]
    out["modulo"] = list(it.get("modulo") or [])
    if it["verdict"] in ("CONFIRMED", "PLAUSIBLE"):
        out["blocking"] = ""
    return out


#: how far a per-item outcome has come: the whole outcome is the least-advanced
_ITEM_FINAL = ("confirmed", "confirmed-modulo")


def _keep_whole(rec):
    """``rec`` with its whole verdict and modulo line, as the run wrote them, kept beside
    what the steps make of them (``check_steps``)."""
    if not rec or not rec.get("items"):
        return rec
    return dict(rec, _whole={"verdict": rec["verdict"], "modulo": list(rec["modulo"])})


def _whole_weaker(rec):
    """The run's whole verdict when it is weaker than every item it gives, '' otherwise
    (#190; the whole verdict is the weakest of the items', #127): it names a doubt that no
    item carries, so the items alone would drop it."""
    items = (rec or {}).get("items") or {}
    if not items or rec.get("problems"):
        return ""
    whole = (rec.get("_whole") or rec)["verdict"]
    _key, low = _weakest((k, v["verdict"]) for k, v in items.items())
    return whole if WORD_RANK.get(whole, 3) < WORD_RANK[low] else ""


def _whole_inputs(rec):
    """``(rec, note)``: a run decided per item, with the inputs of its own modulo line that
    no item lists read on every item it CONFIRMED (#190): which item rests on them is not
    said, and dropping them made the item ``proved``."""
    items = (rec or {}).get("items") or {}
    if not items or rec.get("problems"):
        return rec, ""
    listed = {m for v in items.values() for m in v.get("modulo") or ()}
    more = [m for m in (rec.get("_whole") or rec)["modulo"] if m not in listed]
    on = [k for k, v in items.items() if v["verdict"] == "CONFIRMED"]
    if not more or not on:
        return rec, ""
    out = dict(rec, items={k: dict(v, modulo=list(v.get("modulo") or []) + more)
                           if k in on else v for k, v in items.items()})
    return out, ("run %s: its modulo line lists %s, which no item lists: read on every item it "
                 "calls CONFIRMED (%s)" % (rec.get("run") or "?", ", ".join(more),
                                           ", ".join(on)))


def _item_keys(rec_a, rec_b, reg=None):
    """``(keys, short, weak, over)`` for a blind pass decided per item: the items (the
    structured record's, else the first run's that gives some; empty when no run does), the
    readable runs that leave one out, the further items, not among them, that a run calls
    weaker than CONFIRMED, and the runs whose whole verdict is weaker than every item of
    theirs. With ``short``, ``weak`` or ``over`` the whole statement is decided instead."""
    recs = [r for r in (rec_a, rec_b) if r is not None and not r.get("problems")]
    given = [r for r in recs if r.get("items")]
    if not given:
        return [], [], [], []
    keys = list(reg["items"]) if reg else list(given[0]["items"])
    short = [r for r in recs if set(keys) - set(r.get("items") or {})]
    weak = sorted({k for r in recs for k, v in (r.get("items") or {}).items()
                   if k not in keys and v["verdict"] != "CONFIRMED"})
    return keys, short, weak, [r for r in recs if _whole_weaker(r)]


def decide_items(res, rec_a, rec_b=None, established=(), primary=None, producer_role=None,
                 kind_of=None, links_of=None, exists=None, canon=None, tags_of=None,
                 items_of=None, recorded=None):
    """The table per item (#127, the human's ruling of 2026-11-27): when the runs carry
    ``items:``, each item is decided from the two runs' entries for it by the same rules
    (:func:`_decide` on the item's verdict and modulo), and the whole outcome is derived:
    every item confirmed -> ``confirmed``; every item confirmed or confirmed-modulo ->
    ``confirmed-modulo``, modulo the union; an item awaiting B -> ``awaiting-b`` (B reviews
    every item); every item the same other outcome -> that outcome; else ``per-item``
    (no whole status; ``items`` lists each item's outcome and ``proposed_items`` the item
    statuses to set). A run without ``items:`` on a structured record leaves the
    whole-statement decision, with a note, each run read by its items (``_read_by_items``, in
    :func:`decide`: no stronger than its weakest item, modulo theirs too). So does a run
    whose whole verdict is weaker than every item it gives (#190); an input of its modulo
    line that no item lists is read on every item (``_whole_inputs``). Each item's grounds carry ``item`` and, when
    the runs' statement hash is the record's current one, or ``recorded`` shows that they read
    the item as it stands (:func:`_same_item`), ``item_hash`` (the keeper checks it against the
    item's hash)."""
    recs = [r for r in (rec_a, rec_b) if r is not None and not r.get("problems")]
    if len(recs) < sum(r is not None for r in (rec_a, rec_b)) or not recs:
        return res              # a run without a readable verdict: no item is decided (#195)
    subject = (rec_a or {}).get("subject") or ""
    reg = items_of(subject) if items_of is not None and subject else None
    with_items = [r for r in recs if r.get("items")]
    for r in recs:
        for p in r.get("item_problems") or ():
            res["anomalies"].append("run %s items: %s" % (r.get("run") or "?", p))
    if not with_items:
        if reg:
            res["items_note"] = ("the record is structured (items %s) but no run gave an "
                                 "`items:` line: decided on the whole statement"
                                 % ", ".join(reg["items"]))
            res["anomalies"].append(res["items_note"])
        return res
    keys, short, weak, over = _item_keys(rec_a, rec_b, reg)
    for r in over:
        res["anomalies"].append("run %s: its whole verdict is %s, weaker than every item it "
                                "gives (%s): the whole verdict decides, and no item gets a "
                                "status" % (r.get("run") or "?", _whole_weaker(r), "; ".join(
                                    "%s %s" % (k, _word(v)) for k, v in r["items"].items())))
    if short:
        res["items_note"] = ("run %s gave no `items:` entry for %s: decided on the whole "
                             "statement" % (", ".join(r.get("run") or "?" for r in short),
                                            ", ".join(sorted(set(keys) - set(
                                                short[0].get("items") or {})))))
        res["anomalies"].append(res["items_note"])
        return res
    if weak:
        res["items_note"] = ("item(s) %s, weaker than CONFIRMED, are given by one run only or "
                             "are not items of the record: decided on the whole statement"
                             % ", ".join(weak))
        res["anomalies"].append(res["items_note"])
        return res
    if over:
        res["items_note"] = ("the whole verdict of run %s is weaker than its items: decided on "
                             "the whole statement"
                             % ", ".join(r.get("run") or "?" for r in over))
        return res
    extra = sorted(set().union(*[set(r["items"]) for r in recs]) - set(keys))
    if extra:
        res["anomalies"].append("items %s are not items of the record: ignored"
                                % ", ".join(extra))
    hyps = sorted(set().union(*[set(r.get("hypotheses_used") or ()) for r in recs]))
    res["hypotheses_used"] = {r.get("run") or "?": list(r.get("hypotheses_used") or ())
                              for r in recs}
    whole_now = (reg or {}).get("hash")
    run_hash = next((r.get("statement_hash") for r in recs if r.get("statement_hash")), "")
    per = {}
    for k in keys:
        ia, ib = _item_rec(rec_a, k), _item_rec(rec_b, k)
        r = _decide(ia, ib, established, primary, producer_role, kind_of, links_of,
                    exists, canon, tags_of)
        _route_items(r, ia, ib, producer_role)
        g = r.get("grounds")
        if g:
            g["item"] = k
            ih = ((reg or {}).get("items") or {}).get(k, {}).get("hash")
            if ih and whole_now and (run_hash in (reg.get("hashes") or [whole_now])
                                     or _same_item(recorded, recs, reg, k)):
                g["item_hash"] = ih
            elif reg:
                r["anomalies"].append("item %s: the statement changed since the runs (hash "
                                      "%s, now %s): its grounds carry no item_hash"
                                      % (k, run_hash or "?", whole_now or "?"))
        per[k] = r
    res["items"] = {k: {key: r.get(key) for key in (
        "outcome", "proposed_status", "modulo", "pending_inputs", "grounds", "summary",
        "file_items", "anomalies")} for k, r in per.items()}
    for k, r in per.items():        # what a ruling or the settler has left to decide for it
        res["items"][k].update({key: r[key] for key in ("differing_inputs", "modulo_options")
                                if r.get(key)})
    res["proposed_items"] = {k: [r["proposed_status"]] + list(
        r["modulo"] if r["proposed_status"] == "proved-modulo" else [])
        for k, r in per.items() if r.get("proposed_status")}
    outs = [r["outcome"] for r in per.values()]
    union = []
    for r in per.values():
        for m in r.get("modulo") or ():
            if m not in union and r["outcome"] == "confirmed-modulo":
                union.append(m)
    note = "; ".join("%s %s" % (k, r["outcome"]) for k, r in per.items())
    if hyps:
        note += "; hypotheses used: %s" % ", ".join(hyps)
    res["file_items"] = [dict(it, item=k, text="item %s: %s" % (k, it.get("text") or ""))
                         for k, r in per.items() for it in r.get("file_items") or ()]
    whole = _grounds(recs, union, "per item (#127): " + note,
                     producer_role_for(subject, producer_role)) if all(
        o in _ITEM_FINAL for o in outs) else None
    if all(o == "confirmed" for o in outs):
        res.update(outcome="confirmed", proposed_status="proved", recolour=True, modulo=[],
                   pending_inputs=[], grounds=whole, launch_b=False,
                   summary="every item CONFIRMED x2: propose proved (%s)" % note)
    elif all(o in _ITEM_FINAL for o in outs):
        pend = sorted(set(m for m in union if m not in set(established or ())))
        res.update(outcome="confirmed-modulo", proposed_status="proved-modulo",
                   modulo=union, pending_inputs=pend, recolour=not pend, grounds=whole,
                   launch_b=False,
                   summary="every item CONFIRMED x2, modulo %s: propose proved-modulo "
                           "(%s)" % (", ".join(union), note))
    elif "awaiting-b" in outs:
        res.update(outcome="awaiting-b", launch_b=True, proposed_status=None, grounds=None,
                   recolour=False,
                   summary="item(s) %s CONFIRMED in A: launch run B with the identical "
                           "brief (it reviews every item; %s)"
                           % (", ".join(k for k, r in per.items()
                                        if r["outcome"] == "awaiting-b"), note))
    elif len(set(outs)) == 1:
        one = next(iter(per.values()))
        res.update(outcome=outs[0], proposed_status=None, grounds=None, recolour=False,
                   launch_b=False, needs_human=one.get("needs_human", False),
                   summary="every item %s (%s)" % (outs[0], note))
    else:
        res.update(outcome="per-item", proposed_status=None, grounds=None, recolour=False,
                   launch_b=False,
                   needs_human=any(r.get("needs_human") for r in per.values()),
                   summary="decided per item: %s; set the proposed item statuses (the "
                           "record's status is derived from them)" % note)
    # B after a GAP A is the sequencing of a structured record, not an anomaly
    res["anomalies"] = [a for a in res["anomalies"]
                        if "was launched after a non-positive run A" not in a]
    for k, r in per.items():
        res["anomalies"].extend("item %s: %s" % (k, a) for a in r.get("anomalies") or ()
                                if "was launched after a non-positive run A" not in a)
    return res


# ----------------------------------------------------------------------------
# Stepped proofs (#127, phase 3c): the per-step words checked against the items
# ----------------------------------------------------------------------------

#: the file the verify workflow writes into a pass folder at the pass's start: the
#: attempt's step tree, hashes and item closures (``registry.py steps --json``)
STEPS_FILE = "steps.json"
#: the verdict words, weakest first: a parent step's or an item's word is never stronger
#: than the words under it
WORD_RANK = {"DISPROVED": 0, "GAP": 1, "PLAUSIBLE": 2, "CONFIRMED": 3}


def read_steps(path):
    """The ``steps.json`` at ``path`` (a dict), or None when there is none. A file that
    is not JSON gives ``{"_error": why}``: the table then names it, and decides as for a
    proof without steps."""
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        return {"_error": "%s is not readable JSON (%s)" % (path, exc)}
    return data if isinstance(data, dict) else {"_error": "%s holds no object" % path}


def steps_beside(path):
    """The ``steps.json`` of the pass folder holding the run file ``path``, or None."""
    if not path or path == "-":
        return None
    return read_steps(os.path.join(os.path.dirname(os.path.abspath(path)), STEPS_FILE))


def _level1(name):
    return str(name).split(".", 1)[0]


def _weakest(pairs):
    """``(step, word)`` with the weakest word of ``pairs`` (first in order on a tie)."""
    best = None
    for name, w in pairs:
        if best is None or WORD_RANK.get(w, 3) < WORD_RANK.get(best[1], 3):
            best = (name, w)
    return best


def _word(entry):
    if not entry:
        return "none"
    m = entry.get("modulo") or []
    return entry["verdict"] + (" modulo " + ", ".join(m) if m else "")


def _input_key(x):
    """An input compared by what it names: a registry id without its item fragment, a
    card by its key (``bib:KEY``), whitespace and quotes dropped."""
    s = ac.unquoted(x)
    head = s.split("#", 1)[0]
    return head.split(" ", 1)[0] if head.startswith("bib:") else head


def _run_words(r, level1, names, run):
    """Run ``r``'s step words resolved on the tree: ``({full name: entry}, anomalies)``,
    each level-1 step's entry made no stronger than a sub-step entry under it."""
    words, an = {}, []
    for n, e in (r.get("steps") or {}).items():
        if n not in names:
            an.append("run %s steps: %s is not a step of the attempt (steps.json): ignored"
                      % (run, n))
            continue
        words[n] = dict(e)
    for n, e in list(words.items()):
        p = _level1(n)
        if p == n or p not in words:
            continue
        if WORD_RANK[words[p]["verdict"]] > WORD_RANK[e["verdict"]]:
            an.append("run %s steps: %s is %s but its sub-step %s is %s: %s read at %s "
                      "(a parent's word is the weaker of the two)"
                      % (run, p, words[p]["verdict"], n, e["verdict"], p, e["verdict"]))
            words[p] = dict(words[p], verdict=e["verdict"])
    missing = [n for n in level1 if n not in words]
    if missing:
        an.append("steps-incomplete: run %s gave no word for %s (one word per level-1 step): "
                  "it is read by its %s as today" % (run, ", ".join(missing),
                                                      "items" if r.get("items") else "verdict"))
    return words, an


def _closure_words(words, names):
    """``(step, entry)`` of every step of ``names`` that has a word: its own, else its
    level-1 step's."""
    out, seen = [], set()
    for n in names:
        key = n if n in words else _level1(n)
        if key in words and key not in seen:
            seen.add(key)
            out.append((key, words[key]))
    return out


def _read_weaker(run, what, word, closure, modulo, anomalies, prove_step=None):
    """The consistency of ``what`` (an item, or the statement) at ``word`` against the
    words of its ``closure`` (``(step, entry)`` pairs); returns ``(word, extra modulo)``
    to read it at: the weaker word, and the modulo of its CONFIRMED steps it lacks."""
    have = {_input_key(x) for x in modulo}
    low = _weakest((n, e["verdict"]) for n, e in closure)
    if word == "CONFIRMED" and low and WORD_RANK[low[1]] < WORD_RANK["CONFIRMED"]:
        n, w = low
        if prove_step and _level1(prove_step) == n:
            anomalies.append("run %s: step %s (PROVE %s) is %s but %s is CONFIRMED: %s read "
                             "at %s (the weaker word, D5 (B))" % (
                                 run, n, what.replace("item ", ""), w, what, what, w))
        else:
            anomalies.append("run %s: %s is CONFIRMED but %s in its closure is %s: %s read "
                             "at %s (the weaker word, D5 (B))" % (run, what, n, w, what, w))
        return w, []
    extra = []
    if word == "CONFIRMED":
        for n, e in closure:
            for m in e.get("modulo") or ():
                if _input_key(m) not in have and m not in extra:
                    extra.append(m)
        if extra:
            anomalies.append("run %s: %s is CONFIRMED without the modulo of steps in its "
                             "closure (%s): read modulo them too" % (run, what,
                                                                     ", ".join(extra)))
    return word, extra


def _outside(run, r, words, items, info):
    """The words of the steps outside every item's closure (a QED, a step no item's proof
    reaches; #202), read on the whole statement: an input they are CONFIRMED modulo, that no
    item and not the run's own modulo line names, joins that line, so it is read on every
    item the run CONFIRMED (:func:`_whole_inputs`, #190: a structured record's status is
    derived from its items'); a weaker word holds no item (D5 (B)) and is said in the notes."""
    if not items or not r["items"]:
        return
    read = {n for c in items.values() for n, _e in _closure_words(words, c.get("closure") or [])}
    out = [(n, e) for n, e in words.items() if n not in read]
    have = {_input_key(m) for v in r["items"].values() for m in v.get("modulo") or ()}
    whole = r.get("_whole") or {"verdict": r["verdict"], "modulo": list(r.get("modulo") or [])}
    have |= {_input_key(m) for m in whole["modulo"]}
    more, at = [], []
    for n, e in out:
        new = [m for m in e.get("modulo") or () if _input_key(m) not in have and m not in more]
        if e["verdict"] == "CONFIRMED" and new:
            more += new
            at.append(n)
    if more:
        r["_whole"] = dict(whole, modulo=list(whole["modulo"]) + more)
        r["modulo"] = list(r.get("modulo") or []) + [m for m in more
                                                     if m not in (r.get("modulo") or [])]
        info["anomalies"].append("run %s: %s, outside every item's closure, is CONFIRMED modulo "
                                 "%s, which neither an item nor the run's modulo names: read on "
                                 "the whole statement" % (run, ", ".join(at), ", ".join(more)))
    weak = ["%s %s" % (n, e["verdict"]) for n, e in out if e["verdict"] != "CONFIRMED"]
    if weak:
        note = ("run %s: %s, outside every item's closure: it holds no item (D5 (B)); no item's "
                "proof uses it, so say whether the statement needs it" % (run, ", ".join(weak)))
        info["notes"].append(note)
        info["anomalies"].append(note)


def _d8(run, k, c, item, established, anomalies):
    """D8 (b): item ``k``'s closure proposes its modulo (the closure's inputs not
    established at the pass's start) and its inputs; the run's word decides, a mismatch
    is an anomaly."""
    if item["verdict"] != "CONFIRMED":
        return
    est = {_input_key(x) for x in established or ()}
    inputs = {_input_key(x) for x in c.get("inputs") or ()}
    proposed = c.get("modulo")
    proposed = list(c.get("inputs") or []) if proposed is None else list(proposed)
    run_mod = {_input_key(x) for x in item.get("modulo") or ()}
    lacks = []
    for x in proposed:
        kx = _input_key(x)
        if kx not in run_mod and kx not in est and kx not in lacks:
            lacks.append(kx)
    if lacks:
        anomalies.append("closure (D8): item %s: its closure (%s) cites %s, not established "
                         "at the pass's start, which run %s's modulo does not list: the run's "
                         "word decides" % (k, ", ".join(c.get("closure") or []) or "-",
                                           ", ".join(lacks), run))
    extra = sorted(x for x in run_mod if x not in inputs)
    if extra:
        anomalies.append("closure (D8): item %s: run %s lists modulo %s, which no step of its "
                         "closure cites: the run's word decides" % (k, run, ", ".join(extra)))


def check_steps(rec_a, rec_b, data, established=()):
    """The per-step words of a stepped proof against its items (#127, phase 3c; the human's
    decisions D5 (B) and D8 (b), design section 4). ``data`` is the pass's ``steps.json``.

    Returns ``(rec_a, rec_b, info)``: copies of the runs, each item (and the whole verdict)
    read at the weaker word when a step of its closure is weaker (D5 (B): an item
    CONFIRMED by a run must have every step of its closure CONFIRMED, and its modulo must
    contain those steps' modulo; a step outside every closure: :func:`_outside`), and ``info`` = ``{"anomalies", "notes", "words",
    "differ", "level1"}``. Decisions stay per item; nothing else changes. A run without a
    ``steps:`` line is read as today, with a note; one missing a level-1 step's word gives
    the anomaly ``steps-incomplete``; a ``blocking`` that names no step, or a step the run
    does not call GAP, is an anomaly; the item closure's proposed modulo and hypotheses
    against the run's (D8 (b)) are anomalies only, the run's word deciding."""
    info = {"anomalies": [], "notes": [], "words": {}, "differ": [], "level1": []}
    if data.get("_error"):
        info["anomalies"].append("steps.json: %s: decided as a proof without steps"
                                 % data["_error"])
        return rec_a, rec_b, info
    tree = [s for s in data.get("steps") or () if isinstance(s, dict) and s.get("name")]
    names = [s["name"] for s in tree]
    level1 = [s["name"] for s in tree if int(s.get("level") or 1) == 1]
    info["level1"] = level1
    items = {k: v for k, v in (data.get("items") or {}).items() if isinstance(v, dict)}
    all_hyps = []
    for s in tree:
        for b in s.get("by") or ():
            if re.match(r"^H[1-9][0-9]*$", str(b).strip()) and b.strip() not in all_hyps:
                all_hyps.append(b.strip())
    hyps_items = []
    for c in items.values():
        for h in c.get("hypotheses") or ():
            if h not in hyps_items:
                hyps_items.append(h)
    out = []
    for r in (rec_a, rec_b):
        if r is None or r.get("problems") or is_reword(r) or is_amend(r):
            out.append(r)
            continue
        run = r.get("run") or "?"
        r = dict(r)
        r["items"] = {k: dict(v) for k, v in (r.get("items") or {}).items()}
        for p in r.get("step_problems") or ():
            info["anomalies"].append("run %s steps: %s" % (run, p))
        if not r.get("steps"):
            info["notes"].append("run %s gave no `steps:` line on a stepped proof (%d level-1 "
                                 "steps): read by its %s as today"
                                 % (run, len(level1), "items" if r["items"] else "verdict"))
            out.append(r)
            continue
        words, an = _run_words(r, level1, set(names), run)
        info["anomalies"].extend(an)
        info["words"][run] = {n: _word(e) for n, e in words.items()}
        # blocking names a step, one the run calls GAP (design 4)
        if r.get("blocking"):
            refs = RE_STEP_REF.findall(r["blocking"])
            if not refs:
                info["anomalies"].append("run %s: its blocking names no step (the proof is "
                                         "in the step form)" % run)
            else:
                n = refs[0]
                e = words.get(n) or words.get(_level1(n))
                if n not in names:
                    info["anomalies"].append("run %s: its blocking step %s is not a step of "
                                             "the attempt" % (run, n))
                elif not e or e["verdict"] not in ("GAP", "DISPROVED"):
                    info["anomalies"].append("run %s: its blocking step %s is not one it "
                                             "calls GAP (it says %s)" % (run, n, _word(e)))
        # the whole verdict against every step (named only when no item carries it: on a
        # structured record the items' own anomalies say it, and decide them)
        whole = norm_verdict(r.get("verdict"))
        w, extra = _read_weaker(run, "the statement", whole,
                                _closure_words(words, names), r.get("modulo") or [],
                                [] if (items and r["items"]) else info["anomalies"])
        if w != whole:
            r["verdict"] = r["raw_verdict"] = w
            low = _weakest((n, e["verdict"]) for n, e in _closure_words(words, names))
            if w in ("GAP", "DISPROVED") and not r.get("blocking"):
                r["blocking"] = "%s: %s in run %s's own steps: line" % (low[0], w, run)
        elif extra:
            r["modulo"] = list(r.get("modulo") or []) + extra
        # each item against its closure (D5 (B)), then the closure's proposal (D8 (b))
        for k, c in items.items():
            it = r["items"].get(k)
            if not it:
                continue
            _d8(run, k, c, it, established, info["anomalies"])
            cl = _closure_words(words, c.get("closure") or [])
            w, extra = _read_weaker(run, "item " + k, it["verdict"], cl,
                                    it.get("modulo") or [], info["anomalies"],
                                    prove_step=c.get("step"))
            if w != it["verdict"]:
                r["items"][k] = dict(it, verdict=w)
            elif extra:
                r["items"][k] = dict(it, modulo=list(it.get("modulo") or []) + extra)
        _outside(run, r, words, items, info)
        used = r.get("hypotheses_used") or []
        if used:
            proposed = hyps_items if items else all_hyps
            lack = [h for h in proposed if h not in used]
            more = [h for h in used if h not in proposed]
            if lack or more:
                info["anomalies"].append(
                    "closure (D8): run %s's hypotheses_used (%s) %s the closure's (%s)%s%s: "
                    "the run's word decides" % (
                        run, ", ".join(used), "differs from", ", ".join(proposed) or "none",
                        "; not used by the run: %s" % ", ".join(lack) if lack else "",
                        "; cited by no step: %s" % ", ".join(more) if more else ""))
        out.append(r)
    wa, wb = info["words"].get("A"), info["words"].get("B")
    if wa is not None and wb is not None:
        order = [n for n in names if n in wa or n in wb]
        info["differ"] = [{"step": n, "A": wa.get(n, "none"), "B": wb.get(n, "none")}
                          for n in order if wa.get(n, "none") != wb.get(n, "none")]
    return out[0], out[1], info


def differ_text(differ):
    return "; ".join("%s (A %s, B %s)" % (d["step"], d["A"], d["B"]) for d in differ)


#: the outcomes after which the runs' step differences are named for the follow-up
_STEP_DIFFER_OUTCOMES = ("disagreement", "per-item", "settle-dependencies", "no-change",
                         "degraded")


def attach_steps(res, info, path=""):
    """Put ``check_steps``'s ``info`` into the result: ``steps`` (the level-1 steps, each
    run's words, where A and B differ), its anomalies and note; when the outcome is not
    an agreement, the steps where the runs differ are named in the summary and on every
    item to file, so the follow-up targets a step instead of "the proof"."""
    res["steps"] = {"file": path, "level1": info["level1"], "words": info["words"],
                    "differ": info["differ"]}
    res["anomalies"] = list(res.get("anomalies") or []) + info["anomalies"]
    if info["notes"]:
        res["steps_note"] = "; ".join(info["notes"])
    disagree = res.get("outcome") in _STEP_DIFFER_OUTCOMES or any(
        (r or {}).get("outcome") in _STEP_DIFFER_OUTCOMES
        for r in (res.get("items") or {}).values())
    if info["differ"] and disagree:
        t = differ_text(info["differ"])
        res["summary"] = (res.get("summary") or "") + "; the runs differ on steps " + t
        for it in res.get("file_items") or ():
            it["steps"] = [d["step"] for d in info["differ"]]
            it["text"] = (it.get("text") or "") + " (steps where A and B differ: %s)" % t
    return res


def _decide_canon(rec_a, rec_b, established, primary, producer_role, kind_of, base,
                  base_notes, canon, links_of=None, exists=None, tags_of=None):
    subj = (rec_a or {}).get("subject") or ""
    established = normalise_modulo(established, subj, canon)
    if is_reword(rec_a):
        ba, bb = tuple(base or (None, None))[:2]
        notes = list(base_notes)
        if rec_b is not None:
            notes.append("a second record was given with a reword run: ignored (a reword "
                         "pass has one run, R)")
        return decide_reword(rec_a, ba, bb, established, primary, producer_role, kind_of,
                             notes, tags_of=tags_of)
    if _amend_pair(rec_a, rec_b, primary):
        res = decide_amend(rec_a, rec_b, established, primary, producer_role, kind_of,
                           tags_of=tags_of)
        _route_items(res, rec_a, rec_b, producer_role)
        return res
    res = _decide(rec_a, rec_b, established, primary, producer_role, kind_of, links_of,
                  exists, canon, tags_of)
    for r in (rec_a, rec_b):
        if r and r.get("add_dependency"):
            res["anomalies"].append("run %s suggests add_dependency %s on a %s verdict: "
                                    "ignored (a dependency is suggested only with CONFIRMED)"
                                    % (r.get("run") or "?", ", ".join(r["add_dependency"]),
                                       r.get("verdict") or "missing"))
    _route_items(res, rec_a, rec_b, producer_role)
    return res


def _amend_pair(rec_a, rec_b, primary=None):
    """Whether a pass's pair goes to the amend table (``decide_amend``), not the blind
    one: either run is an amend run, or either suggests a dependency. One test for a
    pass's own table and for a reword run's base (#149)."""
    return is_amend(rec_b) or is_amend(rec_a) or _suggests(rec_a, primary) \
        or _suggests(rec_b, primary)


def _suggests(rec, primary=None):
    """A readable CONFIRMED (on a primary) that suggests dependencies to add: the verdict as
    written, so that a run whose items are weaker (``_read_by_items``) still goes to the
    amend table, which reads it by them, and never to the blind one, which does not."""
    return bool(rec) and not rec["problems"] and bool(rec.get("add_dependency")) \
        and effective(rec, primary)[0] == "CONFIRMED"


def _no_stronger(rec):
    """``(rec, note)``: a run read no stronger than the weakest of its items (#127: a run's
    whole ``verdict`` is the weakest of the items'). ``rec`` itself, and no note, when its
    verdict says so already or it has no items."""
    items = (rec or {}).get("items") or {}
    if not items or rec.get("problems"):
        return rec, ""
    key, word = _weakest((k, v["verdict"]) for k, v in items.items())
    if WORD_RANK[word] >= WORD_RANK.get(rec["verdict"], 3):
        return rec, ""
    return dict(rec, verdict=word), "run %s: it says %s but item %s is %s: read as %s" % (
        rec.get("run") or "?", rec["verdict"], key, word, word)


def _read_by_items(rec):
    """``(rec, note)``: a structured run (#127) read on the whole statement, where its whole
    verdict decides (the amend table, a run without ``items:`` beside it, a reword and its
    base: #190): its verdict no stronger than the weakest of its items', its modulo holding
    theirs (what a run's whole lines must say: rigor-reviewer, "A structured statement").
    ``rec`` itself, and no note, when they agree or there are no items."""
    items = (rec or {}).get("items") or {}
    if not items or rec.get("problems"):
        return rec, ""
    out, note = _no_stronger(rec)
    more = []
    for v in items.values():
        more += [m for m in v.get("modulo") or () if m not in more + list(rec["modulo"])]
    if more:
        out = dict(out, modulo=list(rec["modulo"]) + more)
        note = (note + "; " if note else "run %s: " % (rec.get("run") or "?")) + (
            "its items are modulo %s, which its modulo line leaves out: added"
            % ", ".join(more))
    return out, note


def _route_items(res, rec_a, rec_b, producer_role):
    if res.get("file_items"):
        subject = (rec_a or {}).get("subject") or ""
        prod = producer_role_for(subject, producer_role)
        by_run = {str(r.get("run") or "").upper(): r for r in (rec_a, rec_b) if r}
        for it in res["file_items"]:
            run = str(it.get("run") or "")
            rec = by_run.get(run.upper()[:1]) if len(run) == 1 else None
            if rec is None and it.get("kind") == "repair":
                rec = next((r for r in (rec_b, rec_a) if r and r.get("blocking")), None)
            it["gap_class"] = gap_class(rec) if it.get("kind") == "repair" else ""
            it["route"] = follow_up(it, subject, prod, rec)
    return res


def _new_result():
    return {"outcome": "", "launch_b": False, "proposed_status": None, "recolour": False,
            "needs_human": False, "modulo": [], "pending_inputs": [], "file_items": [],
            "anomalies": [], "grounds": None, "summary": "", "runs": [],
            "dropped_definitions": [], "kept_definitions": [], "modulo_options": []}


def _decide(rec_a, rec_b=None, established=(), primary=None, producer_role=None,
            kind_of=None, links_of=None, exists=None, canon=None, tags_of=None):
    """Apply the table. ``rec_a`` / ``rec_b`` come from ``parse_record``; ``rec_b``
    may be None (not launched). ``established`` lists the modulo inputs known to be
    established (registry ``proved`` or a verified citation card). ``producer_role``
    overrides the namespace-owner lookup (``producer_role_for``) when given."""
    res = _new_result()
    established = set(established or ())

    if rec_a is None or rec_a["problems"]:
        res["outcome"] = "incomplete"
        res["summary"] = "run A has no readable verdict: nothing to conclude"
        if rec_a:
            res["anomalies"].extend("run A: " + p for p in rec_a["problems"])
        return res

    rw = [r for r in (rec_a, rec_b) if is_reword(r)]
    if rw:
        res["outcome"] = "invalid-pair"
        res["anomalies"].extend("run %s is a reword run (mode: reword): it is not blind and "
                                "is never half of a blind pair" % (r.get("run") or "?")
                                for r in rw)
        res["summary"] = "the two runs are not two blind reviews of one statement"
        return res

    prod_role = producer_role_for(rec_a.get("subject"), producer_role)

    recs = [rec_a] + ([rec_b] if rec_b is not None else [])
    for r in recs:
        eff, note = effective(r, primary)
        r["_eff"] = eff
        if note:
            res["anomalies"].append(note)
    if rec_b is not None and rec_b["problems"]:
        res["anomalies"].extend("run B: " + p for p in rec_b["problems"])
    for r in recs:
        res["runs"].append({k: r.get(k) for k in ("run", "run_id", "verdict", "model",
                                                   "modulo", "statement_hash", "blocking",
                                                   "file")})
        if r.get("modulo_as_written"):
            res["runs"][-1]["modulo_as_written"] = r["modulo_as_written"]
        res["runs"][-1]["effective"] = r["_eff"]

    a = rec_a["_eff"]
    b = rec_b["_eff"] if rec_b is not None and not rec_b["problems"] else None

    if rec_b is not None and a != "CONFIRMED":
        res["anomalies"].append("run B was launched after a non-positive run A (%s); "
                                "the outcome is taken from A alone" % a)
        b = None
        recs = [rec_a]

    # DISPROVED dominates.
    if a == "DISPROVED" or b == "DISPROVED":
        res["outcome"] = "disproved"
        res["needs_human"] = True
        who = [r for r in recs if r["_eff"] == "DISPROVED"]
        res["file_items"] = [{"run": r.get("run"), "kind": "counterexample",
                              "text": r.get("blocking") or "see the run's report"}
                             for r in who]
        if len(recs) == 2 and a == b == "DISPROVED" and _pair_ok(rec_a, rec_b, res):
            res["proposed_status"] = "refuted"
            res["grounds"] = _grounds(recs, [], "two DISPROVED verdicts", prod_role)
            res["summary"] = "both runs DISPROVED: propose refuted"
        else:
            res["summary"] = ("DISPROVED by run %s: no status change; the counterexample "
                              "goes to %s at once"
                              % (", ".join(r.get("run") or "?" for r in who),
                                 ac.human_name()))
        return res

    if b is None:
        if a == "CONFIRMED":
            if rec_b is not None:        # B present but unreadable
                res["outcome"] = "incomplete"
                res["summary"] = "run B has no readable verdict: conclude nothing yet"
                return res
            res["outcome"] = "awaiting-b"
            res["launch_b"] = True
            res["summary"] = "A is CONFIRMED: launch run B with the identical brief"
            return res
        if a == "PLAUSIBLE":
            res["outcome"] = "degraded"
            res["summary"] = ("A is PLAUSIBLE (fallback or reduced strength): it never "
                              "counts; re-run A on a primary model (%s)"
                              % ", ".join(_primaries(primary)))
            return res
        res["outcome"] = "single-negative"
        res["file_items"] = [{"run": rec_a.get("run") or "A", "kind": "repair",
                              "text": rec_a.get("blocking") or "see run A's report"}]
        res["summary"] = "A is GAP: no status change; file A's blocking step; B skipped by design"
        return res

    if "PLAUSIBLE" in (a, b):
        res["outcome"] = "degraded"
        res["summary"] = ("a PLAUSIBLE verdict never counts toward two agreeing verdicts: "
                          "re-run the PLAUSIBLE run on a primary model (%s)"
                          % ", ".join(_primaries(primary)))
        return res

    if a == b == "CONFIRMED":
        if not _pair_ok(rec_a, rec_b, res):
            res["outcome"] = "invalid-pair"
            res["summary"] = "the two runs are not independent reviews of one statement"
            return res
        # the definition rule (the human's ruling of 2026-11-20, #103): a definition either
        # run lists is an input of both, unless its registry record is tagged notation-only
        (la, lb), defs, kept = apply_definition_rule([rec_a["modulo"], rec_b["modulo"]],
                                                     kind_of, tags_of)
        res["dropped_definitions"] = defs
        res["kept_definitions"] = kept
        kd = set(kept)
        # the kept definitions stay out of the comparison and the reduction (no case-4 drop
        # through a definition, review of 47ab60e), and are added back to both lists after
        ma, mb = set(la), set(lb)
        dnote = ("; notation-only definitions dropped from the modulo lists (not inputs, "
                 "the definition rule, #103): %s" % ", ".join(defs)) if defs else ""
        if res["kept_definitions"]:
            dnote += ("; definitions kept as inputs of both runs (no notation-only tag on "
                      "their records, the definition rule, #103): %s"
                      % ", ".join(res["kept_definitions"]))
        if ma != mb and not (rec_a.get("blocking") or rec_b.get("blocking")):
            subject = rec_a.get("subject") or ""
            declared = links_of(subject) if links_of is not None and subject else None
            red = reduce_differing(ma, mb, links_of, declared, subject)
            res["modulo_lists"] = {"A": list(rec_a["modulo"]), "B": list(rec_b["modulo"])}
            res["dropped_inputs"] = red["dropped"]
            if red["differing"]:
                red = dict(red, agreed=sorted(set(red["agreed"]) | kd))
                _settle_dependencies(res, red, ma, subject, exists, links_of, canon, dnote,
                                     kind_of)
                # the grounds settle_deps.py completes (modulo, note) once the record is
                # applied: the concluder proposes with grounds made in code (#121 part 3)
                res["grounds_template"] = _grounds(recs, [], "", prod_role)
                return res
            ma = mb = set(red["agreed"])
            dnote += ("; the runs' lists (A %s, B %s) differ only mechanically (#121, stage "
                      "1), dropped: %s" % (
                          ", ".join(rec_a["modulo"]) or "none",
                          ", ".join(rec_b["modulo"]) or "none",
                          ", ".join("%s (reached through %s, registry %s, case %d)"
                                    % (d["input"], d["via"], d["how"], d["case"])
                                    for d in red["dropped"])))
        ma, mb = ma | kd, mb | kd
        if ma != mb:
            res["outcome"] = "disagreement"
            res["modulo"] = sorted(ma | mb)
            res["file_items"] = [{"run": "A+B", "kind": "inputs",
                                  "text": "the runs name different inputs: A %s, B %s "
                                          "(differing: %s)"
                                          % (sorted(ma) or "none", sorted(mb) or "none",
                                             ", ".join(sorted(ma ^ mb)))}]
            # the ruling's two real options (#103)
            res["modulo_options"] = [
                {"label": "union", "modulo": sorted(ma | mb),
                 "means": "proved-modulo every input either run named"},
                {"label": "intersection", "modulo": sorted(ma & mb),
                 "means": "proved-modulo only the inputs both runs named"}]
            res["summary"] = ("both CONFIRMED but on different inputs (%s), with a blocking "
                              "step named: no status change; the ruling is union or "
                              "intersection" % ", ".join(sorted(ma ^ mb)))
            return res
        if not ma:
            res["outcome"] = "confirmed"
            res["proposed_status"] = "proved"
            res["recolour"] = True
            res["grounds"] = _grounds(recs, [], "two CONFIRMED verdicts, no open inputs"
                                      + dnote, prod_role)
            res["summary"] = "CONFIRMED x2: propose proved; recolour earned" + dnote
            return res
        res["outcome"] = "confirmed-modulo"
        res["modulo"] = sorted(ma)
        res["pending_inputs"] = sorted(ma - established)
        res["proposed_status"] = "proved-modulo"
        res["recolour"] = not res["pending_inputs"]
        res["grounds"] = _grounds(recs, sorted(ma), "two CONFIRMED verdicts modulo %s"
                                  % ", ".join(sorted(ma)) + dnote, prod_role)
        res["file_items"] = _input_items(res["pending_inputs"], "A+B", kept, kind_of)
        res["summary"] = ("CONFIRMED x2 modulo %s: propose proved-modulo; %s"
                          % (", ".join(sorted(ma)),
                             "recolour earned (every input established)" if res["recolour"]
                             else "stays sketch until %s are established"
                             % ", ".join(res["pending_inputs"])) + dnote)
        return res

    if a == "CONFIRMED" and b == "GAP":
        res["outcome"] = "disagreement"
        res["file_items"] = [{"run": rec_b.get("run") or "B", "kind": "repair",
                              "text": rec_b.get("blocking") or "see run B's report"}]
        res["summary"] = ("A CONFIRMED, B GAP: no status change; relay both reports and "
                          "file B's blocking step")
        return res

    res["outcome"] = "no-change"
    res["file_items"] = [{"run": r.get("run"), "kind": "repair", "text": r.get("blocking")}
                         for r in recs if r.get("blocking")]
    res["summary"] = "no status change; report the union of the findings"
    return res


def _settle_dependencies(res, red, ma, subject, exists, links_of, canon, dnote="",
                         kind_of=None):
    """#121: two CONFIRMED runs, no blocking step, whose modulo lists still differ after
    the mechanical reduction (``red``, from ``reduce_differing``): ``res`` filled as
    ``settle-dependencies``. No status and no ticket: the dependency-settler classifies
    each differing input. ``modulo`` is what the runs agree on; ``differing_inputs`` each
    differing input with its run and its admissibility facts (``input_facts``); both
    runs' lists stay in ``modulo_lists``."""
    res["outcome"] = "settle-dependencies"
    res["modulo"] = list(red["agreed"])
    res["differing_inputs"] = [input_facts(x, "A" if x in ma else "B", subject, exists,
                                           links_of, canon, kind_of)
                               for x in red["differing"]]
    lists = res.get("modulo_lists") or {}
    gone = ("; dropped mechanically: %s" % ", ".join(
        "%s (reached through %s, case %d)" % (d["input"], d["via"], d["case"])
        for d in red["dropped"])) if red["dropped"] else ""
    res["summary"] = (
        "CONFIRMED x2 on differing modulo lists (A %s, B %s): after the mechanical "
        "reduction (#121, stage 1) %s still differ%s: no status yet; the "
        "dependency-settler classifies each differing input%s%s"
        % (", ".join(lists.get("A") or []) or "none",
           ", ".join(lists.get("B") or []) or "none",
           ", ".join("%s (run %s, %s)" % (d["input"], d["run"], d["shape"])
                     for d in res["differing_inputs"]),
           "s" if len(res["differing_inputs"]) == 1 else "", gone, dnote))
    return res


# ----------------------------------------------------------------------------
# The reword pass (T-0347, the human's decision of 2026-10-12): one informed run on a reworded statement
# ----------------------------------------------------------------------------

def slug_id(cid):
    """A registry id as one path segment (``_expert.slug_id``, repeated here so the
    table needs only ``_academy``): ``lem:strip-bound`` -> ``lem-strip-bound``."""
    s = "".join(c if (c.isalnum() or c in "-_.") else "-" for c in str(cid))
    while "--" in s:
        s = s.replace("--", "-")
    return s.strip("-.") or "item"


def branches_holding(path, files=("decision.md", "A.md", "B.md")):
    """The branches (local, then ``origin/``) of the repository holding ``path`` whose tree
    has ``path/<file>`` for every one of ``files``, when the checked-out tree lacks one:
    the pass was committed on another ticket branch that never reached this one (#130:
    "the base pass has no decision.md" while the record sat on a forked branch). [] when
    the checkout has them all, or git cannot tell."""
    if all(os.path.isfile(os.path.join(path, f)) for f in files):
        return []
    top = path
    while top and not os.path.isdir(top):
        top = os.path.dirname(top)
    try:
        def git(*args, **kw):
            if "input" not in kw:
                kw["stdin"] = subprocess.DEVNULL
            return subprocess.run(["git", "-C", top] + list(args), capture_output=True,
                                  text=True, timeout=30, **kw)
        root = git("rev-parse", "--show-toplevel").stdout.strip()
        if not root:
            return []
        rel = os.path.relpath(os.path.abspath(path), root).replace(os.sep, "/")
        refs = git("for-each-ref", "--sort=-committerdate", "--format=%(refname:short)",
                   "refs/heads/", "refs/remotes/origin/").stdout.split()
        refs = [r for r in refs if r not in ("origin", "origin/HEAD")]
        if not refs:
            return []
        query = "".join("%s:%s/%s\n" % (r, rel, f) for r in refs for f in files)
        out = git("cat-file", "--batch-check", input=query).stdout.splitlines()
    except (OSError, subprocess.SubprocessError):
        return []
    if len(out) != len(refs) * len(files):
        return []
    n = len(files)
    return [r for k, r in enumerate(refs)
            if not any(line.endswith(" missing") for line in out[k * n:(k + 1) * n])]


#: the files of a complete reword pass (#127: a reword base has R.md, no A.md or B.md)
REWORD_FILES = ("decision.md", "R.md")


def elsewhere(d):
    """A note naming the branches that hold the pass ``d`` the checkout lacks, or '': a
    blind pass (decision, A, B) or a reword pass (decision, R), as a chain's links are."""
    held = branches_holding(d)
    if not held and not os.path.isfile(os.path.join(d, "A.md")):
        held = branches_holding(d, REWORD_FILES)
    if not held:
        return ""
    return ("; the pass is complete on %s, not on the checked-out branch: merge that branch "
            "in (py scripts/ship.py sync, or a merge of the ticket branch) and retry"
            % ", ".join(held[:3]) + (" and %d more" % (len(held) - 3) if len(held) > 3 else ""))


def base_records(r_path, base_pass, base_dir=None, base_subject=None, _seen=None):
    """``(A, B, notes)``: the base pass's run records for the reword record at
    ``r_path``. The base pass is the sibling folder ``base_pass`` of the reword pass
    (``<subject dir>/<base_pass>/``), or, when the reword run names ``base_subject``
    (T-0476, a renamed record), ``<reviews>/<ns>/<dir of base_subject>/<base_pass>/``
    beside the reword pass's own subject folder; ``base_dir`` overrides both. An
    abandoned base pass, or a missing folder or run, gives None in its place and a note
    saying why.

    A base pass that is itself a reword pass (#127: its ``R.md`` is a reword record, and
    it has no ``A.md`` or ``B.md``) gives ``(R, None, notes)``, with ``R["_base"]`` the
    ``base_records`` of R's own base, followed back to the blind root; a loop, or a chain
    longer than :data:`MAX_CHAIN`, ends in ``(None, None, [why])``."""
    if not base_dir and not base_pass:
        return None, None, ["the reword run names no base_pass: its base is missing"]
    if base_dir:
        d = base_dir
    elif base_subject:
        ns, _, cid = str(base_subject).strip().partition(":")
        if not RE_NS.match(ns) or not cid:
            return None, None, ["base_subject %r is not a namespaced id (ns:id)"
                                % base_subject]
        # <reviews>/<ns>/<subject dir>/<pass>/R.md -> <reviews>
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(r_path)))))
        d = os.path.join(root, ns, slug_id(cid), base_pass)
    else:
        d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(r_path))),
                         base_pass)
    shown = d.replace("\\", "/")
    if not os.path.isdir(d):
        return None, None, ["the base pass folder %s is missing%s" % (shown, elsewhere(d))]
    if os.path.isfile(os.path.join(d, "abandoned.md")):
        return None, None, ["the base pass %s was abandoned, so its decision is missing"
                            % shown]
    notes = []
    if not os.path.isfile(os.path.join(d, "decision.md")):
        notes.append("the base pass %s has no decision.md: its table is recomputed from "
                      "its runs%s" % (shown, elsewhere(d)))
    recs = []
    for run in ("A", "B"):
        p = os.path.join(d, run + ".md")
        recs.append(read_record(p) if os.path.isfile(p) else None)
    r_file = os.path.join(d, "R.md")
    if recs == [None, None] and os.path.isfile(r_file):
        rec_r = read_record(r_file)
        if is_reword(rec_r):
            # a reword base (#127): follow its own base, back to the blind root
            seen = set(_seen or ())
            key = os.path.normcase(os.path.abspath(d))
            if key in seen:
                rec_r["_base"] = (None, None, ["the reword chain loops back to %s" % shown])
            elif len(seen) >= MAX_CHAIN:
                rec_r["_base"] = (None, None, ["the reword chain is longer than %d links"
                                               % MAX_CHAIN])
            else:
                seen.add(key)
                rec_r["_base"] = base_records(r_file, rec_r.get("base_pass"), None,
                                              rec_r.get("base_subject") or None, seen)
            return rec_r, None, notes
    return recs[0], recs[1], notes


def is_link(base_a, base_b):
    """Whether ``(base_a, base_b)`` is a reword base (#127): one reword record, no B."""
    return is_reword(base_a) and base_b is None


def _base_problems(rec_r, base_a, base_b):
    """Why the base records cannot carry the reword run (a list of anomalies). The base
    is a blind pair ``(A, B)``, or a reword link ``(R, None)`` (#127, ``is_link``)."""
    link = is_link(base_a, base_b)
    recs = [base_a] if link else [base_a, base_b]
    if any(b is None or b["problems"] for b in recs):
        return ["the base pass %s is missing or unreadable (%s)"
                % (rec_r.get("base_pass") or "?", "its run R" if link
                   else "its runs A and B")]
    probs = []
    if not link:
        for b in recs:
            if is_reword(b):
                probs.append("the base run %s is a reword record: a base pass must be a "
                             "blind pair, or a reword pass of one run R"
                             % (b.get("run") or "?"))
        if probs:
            return probs
    bh, new = rec_r.get("base_hash") or "", rec_r.get("statement_hash") or ""
    if not bh:
        probs.append("the reword run names no base_hash")
    for b in recs:
        if bh and (b.get("statement_hash") or "") != bh:
            probs.append("base_hash %s is not the base run %s's statement_hash %s%s"
                         % (bh, b.get("run") or "?", b.get("statement_hash") or "(none)",
                            " (the wording the base reword pass confirmed)" if link
                            else ""))
    if not new:
        probs.append("the reword run has no statement_hash")
    elif bh and new == bh:
        probs.append("the statement did not change (statement_hash = base_hash): the base "
                     "pass's own decision applies, not a reword")
    subj, bsubj = rec_r.get("subject"), rec_r.get("base_subject") or ""
    for b in recs:
        if bsubj and b.get("subject") != bsubj:
            probs.append("the base pass reviewed subject %s, not the reword run's "
                         "base_subject %s" % (b.get("subject") or "(none)", bsubj))
            break
        if not bsubj and subj and b.get("subject") and b["subject"] != subj:
            probs.append("the base pass reviewed subject %s, the reword run %s (a base "
                         "pass of a superseded id needs base_subject)"
                         % (b["subject"], subj))
            break
    for b in recs:
        bp = b.get("pass") or ""
        if bp and rec_r.get("base_pass") and bp != rec_r["base_pass"]:
            probs.append("the base run %s belongs to pass %s, not base_pass %s"
                         % (b.get("run") or "?", bp, rec_r["base_pass"]))
    rid = rec_r.get("run_id") or ""
    if not rid or rid in [b.get("run_id") for b in recs]:
        probs.append("the reword run's run id %s is not distinct from the base runs'"
                     % (rid or "(none)"))
    return probs


def _reword_grounds(rec_r, base_recs, modulo, note, prod_role, base_res=None):
    """The reword grounds: R's row, then the base's rows. On a reword base (#127,
    ``base_res`` its decision) the base's rows are its own grounds' rows (each link's,
    newest first, then the root's A and B), and the grounds name the chain."""
    link = base_res is not None and base_res.get("mode") == "reword"
    g = _grounds([rec_r] + ([] if link else list(base_recs)), modulo, note, prod_role)
    g["verdicts"][0].update({"mode": "reword", "base_hash": rec_r.get("base_hash") or "",
                             "base_pass": rec_r.get("base_pass") or "",
                             "reword_scope": rec_r.get("reword_scope") or ""})
    g.update({"mode": "reword", "base_pass": rec_r.get("base_pass") or "",
              "base_hash": rec_r.get("base_hash") or "",
              "statement_hash": rec_r.get("statement_hash") or ""})
    bsubj = rec_r.get("base_subject") or ""
    if not link:
        if bsubj:
            g["base_subject"] = bsubj
            for row in g["verdicts"]:
                row["base_subject"] = bsubj
        g.update({"root_pass": rec_r.get("base_pass") or "",
                  "root_hash": rec_r.get("base_hash") or "",
                  "chain": [rec_r.get("base_pass") or ""]})
        return g
    # a chain: every reword row names its own base; a row whose record is about another
    # (superseded) id than R's says so as base_subject (the blind rows) or rests on the
    # next link's base_subject (the links)
    if bsubj:
        g["verdicts"][0]["base_subject"] = bsubj
    subj = rec_r.get("subject") or ""
    about = base_res.get("root_subject") or ""
    for row in (base_res.get("grounds") or {}).get("verdicts") or []:
        row = dict(row)
        if row.get("mode") != "reword":
            if about and about != subj:
                row["base_subject"] = about
            else:
                row.pop("base_subject", None)
        g["verdicts"].append(row)
    g.update({"root_pass": base_res.get("root_pass") or "",
              "root_hash": base_res.get("root_hash") or "",
              "chain": list(base_res.get("chain") or []) + [rec_r.get("base_pass") or ""]})
    return g


def _reword_base(res, rec_r, base_a, base_b, established, primary, producer_role,
                 kind_of, tags_of, _depth):
    """Decide the reword run's base for ``decide_reword``: ``(link, bad, base_res)``, with
    ``bad`` the reasons the base does not carry a confirmed decision on ``base_hash`` (empty
    when it does). Fills ``res``'s ``base_outcome``, base anomalies, ``chain`` and
    ``root_*`` as far as the base allows."""
    link = is_link(base_a, base_b)
    bad = _base_problems(rec_r, base_a, base_b)
    base_res = None
    if not bad and link:
        # a reword base (#127): decide that link first, on its own base
        if _depth >= MAX_CHAIN:
            bad.append("the reword chain is longer than %d links" % MAX_CHAIN)
        else:
            sub = base_a.get("_base") or (None, None, [
                "the base reword run %s's own base was not loaded" % (base_a.get("run_id")
                                                                       or "?")])
            base_res = decide_reword(dict(base_a), sub[0], sub[1], established, primary,
                                     producer_role, kind_of, sub[2], tags_of, _depth + 1)
    elif not bad and _amend_pair(base_a, base_b, primary):
        # #149: a base confirmed through the amend route is decided by the amend table,
        # as the pass's own table decides it (its modulo carries the added dependency)
        base_res = decide_amend(base_a, base_b, established, primary, producer_role,
                                kind_of, tags_of=tags_of)
    elif not bad:
        (read_a, na), (read_b, nb) = _read_by_items(base_a), _read_by_items(base_b)
        res["anomalies"].extend("base pass: " + n for n in (na, nb) if n)
        base_res = _decide(read_a, read_b, established, primary, producer_role, kind_of,
                           tags_of=tags_of)
        for own, got in ((base_a, read_a), (base_b, read_b)):
            if own and "_eff" in got:      # the reword's grounds read the base's own records
                own["_eff"] = got["_eff"]
    if base_res is not None:
        res["base_outcome"] = base_res["outcome"]
        res["anomalies"].extend("base pass: " + a for a in base_res["anomalies"])
        if base_res["outcome"] not in ("confirmed", "confirmed-modulo"):
            bad.append("the base pass %s is not confirmed (its table gives %s)"
                       % (rec_r.get("base_pass") or "?", base_res["outcome"]))
        elif link:
            ids = [v.get("run_id") for v in (base_res.get("grounds") or {})
                   .get("verdicts") or []]
            if (rec_r.get("run_id") or "") in ids:
                bad.append("the reword run's run id %s is not distinct from the chain's "
                           "runs'" % rec_r.get("run_id"))
    if base_res is not None and not bad:
        if link:
            res["chain"] = list(base_res.get("chain") or []) + [rec_r.get("base_pass") or ""]
            res["root_pass"] = base_res.get("root_pass") or ""
            res["root_hash"] = base_res.get("root_hash") or ""
            res["root_subject"] = base_res.get("root_subject") or ""
        else:
            res["chain"] = [rec_r.get("base_pass") or ""]
            res["root_pass"] = rec_r.get("base_pass") or ""
            res["root_hash"] = rec_r.get("base_hash") or ""
            res["root_subject"] = base_a.get("subject") or ""
        for k in ("root_pass", "root_hash"):
            said = rec_r.get(k) or ""
            if said and said.lower() not in NONE_WORDS and said != res[k]:
                bad.append("the reword run names %s %s, but its chain's is %s"
                           % (k, said, res[k] or "(none)"))
    return link, bad, base_res


def decide_reword(rec_r, base_a=None, base_b=None, established=(), primary=None,
                  producer_role=None, kind_of=None, base_notes=(), tags_of=None, _depth=0):
    """The reword table (T-0347). ``rec_r`` is the reword run's record (``mode:
    reword``); ``base_a`` / ``base_b`` the base pass's runs, both CONFIRMED on
    ``base_hash`` for the reword to carry anything. A reword base (#127): ``base_a`` the
    base pass's run R (``base_b`` None) with ``base_a["_base"]`` its own base records
    (``base_records``); that link is decided first by this same table, recursively back
    to the blind root, and counts as the base's decision (its modulo carried).

    | Reword run R | Base pass | Outcome |
    |---|---|---|
    | DISPROVED | any | ``disproved``: the counterexample to the new wording goes to the human |
    | PLAUSIBLE (or CONFIRMED on a non-primary) | any | ``degraded``: re-run R on a primary |
    | GAP (any ``reword_scope``, ``exceeds`` included) | any (checked: an unconfirmed base is an anomaly) | ``reword-gap`` (#147): no status, no recolour, no blind pass; R's blocking step is one ``repair`` item to the producer, routed as a blind GAP's; the next pass is a reword against the claim's last confirmed pass (``registry.py stale`` names it; it may be later than R's ``base_pass``) once the repair lands |
    | CONFIRMED with ``reword_scope: exceeds`` | any | ``full-pass-needed``: no status; open a fresh blind pass (run A) on the new statement. A defensive route: rigor-reviewer.md makes ``exceeds`` a GAP, so a CONFIRMED ``exceeds`` is a malformed record (the ruling of #147 names gaps only) |
    | CONFIRMED with no ``reword_scope`` | any | ``incomplete``: relaunch R |
    | CONFIRMED, scope equivalent / weaker / covered | missing, abandoned, not CONFIRMED x2, other hash / subject / pass, shared run id, or an unchanged statement | ``invalid-base``: no status |
    | CONFIRMED, scope equivalent / weaker / covered | CONFIRMED x2 on base_hash (modulo X; an amend pair decided by the amend table, #149) | ``confirmed`` / ``confirmed-modulo`` on X plus R's modulo: propose proved / proved-modulo; recolour as the normal table |
    | CONFIRMED, scope equivalent / weaker / covered | a reword pass this table confirms (modulo X), its R on base_hash | the same, X being that link's modulo (its own base's included) |
    """
    res = _new_result()
    res.update({"mode": "reword", "launch_full_pass": False, "base_outcome": None,
                "base_pass": (rec_r or {}).get("base_pass") or "",
                "base_hash": (rec_r or {}).get("base_hash") or "",
                "base_subject": (rec_r or {}).get("base_subject") or "",
                "chain": [], "root_pass": "", "root_hash": "", "root_subject": "",
                "reword_finding": ""})
    res["anomalies"].extend(base_notes or ())
    established = set(established or ())
    if rec_r is None or rec_r["problems"]:
        res["outcome"] = "incomplete"
        res["summary"] = "the reword run has no readable verdict: nothing to conclude"
        if rec_r:
            res["anomalies"].extend("run R: " + p for p in rec_r["problems"])
        return res
    prod_role = producer_role_for(rec_r.get("subject"), producer_role)
    rec_r, weak = _read_by_items(rec_r)
    if weak:
        res["anomalies"].append(weak)
    eff, note = effective(rec_r, primary)
    rec_r["_eff"] = eff
    if note:
        res["anomalies"].append(note)
    row = {k: rec_r.get(k) for k in ("run", "run_id", "verdict", "model", "modulo",
                                     "statement_hash", "blocking", "file", "base_hash",
                                     "reword_scope", "base_subject")}
    row["effective"] = eff
    res["runs"].append(row)
    scope = rec_r.get("reword_scope") or ""

    if eff == "DISPROVED":
        res["outcome"] = "disproved"
        res["needs_human"] = True
        res["file_items"] = [{"run": rec_r.get("run") or "R", "kind": "counterexample",
                              "text": rec_r.get("blocking") or "see the reword run's report"}]
        res["summary"] = ("the reword run DISPROVED the new wording: no status change; the "
                          "counterexample goes to %s at once" % ac.human_name())
        _route_items(res, rec_r, None, producer_role)
        return res
    if eff == "PLAUSIBLE":
        res["outcome"] = "degraded"
        res["summary"] = ("the reword run is PLAUSIBLE (fallback or reduced strength): it "
                          "never counts; re-run it on a primary model (%s)"
                          % ", ".join(_primaries(primary)))
        return res
    if eff == "GAP":
        # #147 (the human's ruling, 2026-11-28): a gap in a reword review counts as a
        # reword too, against the last verified statement: the gap goes back to the
        # producer as a repair, and the next pass is again a reword, on the last confirmed
        # pass. R's own base is checked as for a CONFIRMED R (review of 18a47db, finding 3),
        # but R may name an older base than the last confirmed pass (finding 1), and this
        # table sees no later pass: registry.py stale names the next base
        res["outcome"] = "reword-gap"
        res["reword_finding"] = rec_r.get("blocking") or ""
        _link, bad, _base = _reword_base(res, rec_r, base_a, base_b, established, primary,
                                         producer_role, kind_of, tags_of, _depth)
        if bad:
            res["anomalies"].extend(bad)
            res["anomalies"].append("R's base pass %s cannot be confirmed: the next reword's "
                                    "base is the claim's last confirmed pass, if any "
                                    "(registry.py stale, reviews.py list)"
                                    % (res["base_pass"] or "(none named)"))
        res["file_items"] = [{"run": rec_r.get("run") or "R", "kind": "repair",
                              "text": res["reword_finding"] or "see the reword run's report"}]
        res["summary"] = ("the reword run is GAP: the new wording is %s (%s); no status "
                          "change; file R's blocking step to the producer as a repair; once "
                          "it lands, the next pass is a reword against the last confirmed "
                          "pass, as registry.py stale names it (R's base pass %s%s), not a "
                          "fresh blind pass"
                          % ("beyond what the proof as reviewed gives" if scope == "exceeds"
                             else "not covered by the proof as reviewed",
                             res["reword_finding"] or "see its report",
                             res["base_pass"] or "(none named)",
                             " is not a confirmed pass: see the anomalies" if bad else ""))
        _route_items(res, rec_r, None, producer_role)
        return res
    if scope == "exceeds":
        res["outcome"] = "full-pass-needed"
        res["launch_full_pass"] = True
        res["reword_finding"] = rec_r.get("blocking") or ""
        res["summary"] = ("the reword run finds the new wording claims more than the proof "
                          "as reviewed gives (%s): no status change; open a fresh blind pass "
                          "(run A) on the new statement"
                          % (res["reword_finding"] or "see its report"))
        return res
    if scope not in REWORD_CARRIES:
        res["outcome"] = "incomplete"
        res["anomalies"].append("the reword run is CONFIRMED but gives no reword_scope (%s): "
                                "relaunch it" % ", ".join(REWORD_SCOPES))
        res["summary"] = "the reword run gives no reword_scope: relaunch it"
        return res

    link, bad, base_res = _reword_base(res, rec_r, base_a, base_b, established, primary,
                                       producer_role, kind_of, tags_of, _depth)
    if bad:
        res["outcome"] = "invalid-base"
        res["anomalies"].extend(bad)
        res["summary"] = ("no status change: the base pass does not carry a confirmed "
                          "decision (a CONFIRMED x2 blind pair, or a confirmed reword pass "
                          "chained to one) on base_hash for this reword run; fix the base "
                          "in the brief, or open a fresh blind pass")
        return res

    # the definition rule on R's modulo too (nit (b) of the review of 47ab60e)
    (r_rest,), r_dropped, r_kept = apply_definition_rule([rec_r["modulo"]], kind_of, tags_of)
    base_kept = base_res.get("kept_definitions") or []
    kept = merge_kept(list(base_kept) + r_kept)
    res["dropped_definitions"] = sorted(set(base_res.get("dropped_definitions") or [])
                                        | set(r_dropped))
    res["kept_definitions"] = kept
    mod = sorted((set(base_res["modulo"]) - set(base_kept)) | set(r_rest) | set(kept))
    # #133: the base pass's modulo is the base's view of its inputs; an input established
    # now (registry proved on its current statement, a matching card, --established) is
    # no longer open, so it is dropped here and, when none remains, R proposes proved
    gone = sorted(m for m in mod if m in established)
    mod = [m for m in mod if m not in established]
    res["established_dropped"] = gone
    base_recs = [base_a, base_b]
    how = ("reword run CONFIRMED (%s) on base pass %s%s, %s on %s"
           % (scope, rec_r.get("base_pass"),
              (" of %s" % rec_r["base_subject"]) if rec_r.get("base_subject") else "",
              ("a confirmed reword pass (chain %s)" % " -> ".join(res["chain"])) if link
              else "CONFIRMED x2", rec_r.get("base_hash")))
    if gone:
        how += "; inputs established now, dropped from the carried modulo: %s" \
            % ", ".join(gone)
    if not mod:
        res["outcome"] = "confirmed"
        res["proposed_status"] = "proved"
        res["recolour"] = True
        res["grounds"] = _reword_grounds(rec_r, base_recs, [], how + ", no open inputs",
                                         prod_role, base_res)
        res["summary"] = "%s: propose proved; recolour earned" % how
        return res
    res["outcome"] = "confirmed-modulo"
    res["modulo"] = mod
    res["pending_inputs"] = sorted(set(mod) - established)
    res["proposed_status"] = "proved-modulo"
    res["recolour"] = not res["pending_inputs"]
    res["grounds"] = _reword_grounds(rec_r, base_recs, mod, "%s, modulo %s"
                                     % (how, ", ".join(mod)), prod_role, base_res)
    res["file_items"] = _input_items(res["pending_inputs"], "R", kept, kind_of)
    res["summary"] = ("%s, modulo %s: propose proved-modulo; %s"
                      % (how, ", ".join(mod), "recolour earned (every input established)"
                         if res["recolour"] else "stays sketch until %s are established"
                         % ", ".join(res["pending_inputs"])))
    _route_items(res, rec_r, None, producer_role)
    return res


# ----------------------------------------------------------------------------
# The dependency amendment (the human's design, 2026-11-20): A CONFIRMED with a suggested
# dependency, the producer adds it, B reviews the amended proof informed of the suggestion
# ----------------------------------------------------------------------------

def _amend_problems(rec_a, rec_b):
    """Why ``rec_b`` is not an amend run of ``rec_a``'s suggestion (a list of anomalies)."""
    probs = []
    if is_amend(rec_a):
        probs.append("run A is an amend record: an amend run is only ever run B")
    if not rec_a.get("add_dependency"):
        probs.append("run A suggested nothing (no add_dependency): an amend B has no base; "
                     "the blind pair applies")
        return probs
    if not is_amend(rec_b):
        probs.append("run A suggested dependencies %s, but run B is not an amend run "
                     "(mode: amend) of the amended proof: a blind B on the unamended proof "
                     "is not the second verdict" % ", ".join(rec_a["add_dependency"]))
        return probs
    pa = rec_a.get("pass") or ""
    if (rec_b.get("base_pass") or "") != pa or (rec_b.get("pass") or "") != pa:
        probs.append("the amend run's base_pass %s (pass %s) is not run A's pass %s"
                     % (rec_b.get("base_pass") or "(none)", rec_b.get("pass") or "(none)",
                        pa or "(none)"))
    ha = rec_a.get("statement_hash") or ""
    if (rec_b.get("base_hash") or "") != ha:
        probs.append("the amend run's base_hash %s is not run A's statement_hash %s"
                     % (rec_b.get("base_hash") or "(none)", ha or "(none)"))
    if not ha or (rec_b.get("statement_hash") or "") != ha:
        probs.append("the statement changed (A %s, B %s): an amendment adds dependencies "
                     "to the proof, never rewords the statement (a reword pass does)"
                     % (ha or "(none)", rec_b.get("statement_hash") or "(none)"))
    ia, ib = rec_a.get("run_id") or "", rec_b.get("run_id") or ""
    if not ia or not ib or ia == ib:
        probs.append("the runs' run ids (A %s, B %s) are not two distinct runs"
                     % (ia or "(none)", ib or "(none)"))
    sa, sb = rec_a.get("subject"), rec_b.get("subject")
    if sa and sb and sa != sb:
        probs.append("subjects differ (A %s, B %s)" % (sa, sb))
    want, got = set(rec_a["add_dependency"]), set(rec_b.get("amended_with") or ())
    if want != got:
        probs.append("the amend run reviewed other dependencies (amended_with %s) than "
                     "run A suggested (%s): it must list exactly those"
                     % (", ".join(sorted(got)) or "none", ", ".join(sorted(want))))
    return probs


def decide_amend(rec_a, rec_b=None, established=(), primary=None, producer_role=None,
                 kind_of=None, tags_of=None):
    """The amend table (the human's design, 2026-11-20). ``rec_a`` is run A, CONFIRMED
    with ``add_dependency`` X; ``rec_b`` run B in amend mode (``mode: amend``,
    ``base_pass`` A's pass, ``base_hash`` A's statement hash, ``amended_with`` X), the
    informed review of the proof amended with X. The two count as the two agreeing
    verdicts, and X enters the modulo list until it is established. A structured run (#127)
    is decided on its whole verdict, read by its items (``_read_by_items``), never per item.

    | Run A | Run B | Outcome |
    |---|---|---|
    | CONFIRMED + add_dependency X | not yet run | ``awaiting-amendment``: no B yet; the producer adds X to the proof and depends_on (``add-dependency`` item: a prove ticket, mode repair; for a paper's own proof an apply ticket to its Author, #179) |
    | CONFIRMED + X | amend, CONFIRMED, amended_with X, modulo Y | ``confirmed-modulo`` on A's modulo, Y and X (propose proved-modulo); ``confirmed`` (proved) when every one is established |
    | CONFIRMED + X | amend, GAP | ``disagreement``: no status; file B's blocking step |
    | CONFIRMED + X | amend, DISPROVED | ``disproved``: no status; the counterexample goes to the human |
    | CONFIRMED + X, an item weaker (W) | not yet run | W's own outcome (``single-negative``, ``disproved``, ``degraded``), X ignored; no B |
    | CONFIRMED or GAP (#127: some items), no X | blind (not amend), CONFIRMED + add_dependency Z | ``new-pass-after-amendment``: no status, whole or per item; Z to the producer (``add-dependency`` item, as A's suggestion), A's GAP for repair, then a new pass |
    | CONFIRMED + X | blind (not amend) | ``invalid-amend``: no status; X to the producer, then a new pass (a DISPROVED or PLAUSIBLE run first: ``disproved``, ``degraded``) |
    | either PLAUSIBLE (or CONFIRMED off a primary) | | ``degraded`` |
    | no X, or B not amend, or amended_with != X, another pass / hash / statement / subject, a shared run id, or B suggesting further dependencies | | ``invalid-amend``: no status |
    """
    res = _new_result()
    rb = rec_b or {}
    res.update({"mode": "amend", "base_pass": rb.get("base_pass") or (rec_a or {}).get("pass") or "",
                "base_hash": rb.get("base_hash") or (rec_a or {}).get("statement_hash") or "",
                "add_dependency": list((rec_a or {}).get("add_dependency") or []),
                "added_dependencies": []})
    established = set(established or ())
    given = (rec_a, rec_b)
    (rec_a, note_a), (rec_b, note_b) = _read_by_items(rec_a), _read_by_items(rec_b)
    res["anomalies"].extend(n for n in (note_a, note_b) if n)
    if rec_a is None or rec_a["problems"]:
        res["outcome"] = "incomplete"
        res["summary"] = "run A has no readable verdict: nothing to conclude"
        if rec_a:
            res["anomalies"].extend("run A: " + p for p in rec_a["problems"])
        return res
    prod_role = producer_role_for(rec_a.get("subject"), producer_role)
    recs = [rec_a] + ([rec_b] if rec_b is not None else [])
    for r, own in zip(recs, given):
        eff, note = effective(r, primary) if not r["problems"] else ("", "")
        r["_eff"] = own["_eff"] = eff      # the caller's record too: a reword's grounds read it
        if note:
            res["anomalies"].append(note)
        row = {k: r.get(k) for k in ("run", "run_id", "verdict", "model", "modulo",
                                     "statement_hash", "blocking", "file", "mode",
                                     "add_dependency", "amended_with")}
        row["effective"] = eff
        res["runs"].append(row)
    if rec_b is not None and rec_b["problems"]:
        res["outcome"] = "incomplete"
        res["anomalies"].extend("run B: " + p for p in rec_b["problems"])
        res["summary"] = "run B has no readable verdict: conclude nothing yet"
        return res
    a = rec_a["_eff"]
    b = rec_b["_eff"] if rec_b is not None else None

    if rec_b is None:
        if is_amend(rec_a):
            res["outcome"] = "invalid-amend"
            res["anomalies"].append("run A is an amend record: an amend run is only ever "
                                    "run B")
            res["summary"] = "no status change: run A cannot be an amend run"
            return res
        # only reached for a CONFIRMED A (on a primary) that suggests dependencies
        deps = rec_a["add_dependency"]
        if a != "CONFIRMED":
            # an item of it is weaker: tabled on that word alone, and no B is launched (a
            # blind B after a suggestion never counts)
            own = _decide(dict(rec_a, add_dependency=[]), None, established, primary,
                          producer_role, kind_of, tags_of=tags_of)
            res.update({k: own[k] for k in ("outcome", "summary", "file_items",
                                            "needs_human")}, add_dependency=[])
            res["anomalies"].append("run %s suggests add_dependency %s on a verdict its items "
                                    "make %s: ignored (a dependency is suggested only with "
                                    "CONFIRMED)" % (rec_a.get("run") or "A", ", ".join(deps), a))
            return res
        res["outcome"] = "awaiting-amendment"
        res["file_items"] = [{"run": rec_a.get("run") or "A", "kind": "add-dependency",
                              "text": ", ".join(deps)}]
        res["summary"] = ("A is CONFIRMED and suggests adding %s: no B yet; the producer adds "
                          "exactly that to the proof and to depends_on, then run B reviews "
                          "the amended proof (amend mode)" % ", ".join(deps))
        return res

    if b == "DISPROVED" or a == "DISPROVED":
        res["outcome"] = "disproved"
        res["needs_human"] = True
        res["file_items"] = [{"run": r.get("run"), "kind": "counterexample",
                              "text": r.get("blocking") or "see the run's report"}
                             for r in recs if r["_eff"] == "DISPROVED"]
        res["summary"] = ("DISPROVED in the amend pass: no status change; the counterexample "
                          "goes to %s at once" % ac.human_name())
        return res
    if "PLAUSIBLE" in (a, b):
        res["outcome"] = "degraded"
        res["summary"] = ("a PLAUSIBLE verdict never counts toward two agreeing verdicts: "
                          "re-run the PLAUSIBLE run on a primary model (%s)"
                          % ", ".join(_primaries(primary)))
        return res
    gaps = [{"run": r.get("run"), "kind": "repair",
             "text": r.get("blocking") or "see run %s's report" % (r.get("run") or "?")}
            for r in recs if r["_eff"] == "GAP"]
    if not is_amend(rec_a) and not is_amend(rec_b) and _suggests(given[1], primary) \
            and not _suggests(given[0], primary):
        # 2026-11-20 review: the blind B (not A) suggests a dependency. Nothing to pair: A
        # reviewed the proof as it stands and B the same proof, so neither saw the amended
        # one. The producer adds it (as A's suggestion is routed), then a new pass. The same
        # after an A that is GAP on some items (#127): B says the proof leaves an input out,
        # so no item gets a status from it; the GAP is repaired too.
        deps = rec_b["add_dependency"]
        res["outcome"] = "new-pass-after-amendment"
        res["add_dependency"] = list(deps)
        res["file_items"] = [{"run": rec_b.get("run") or "B", "kind": "add-dependency",
                              "text": ", ".join(deps)}] + gaps
        res["summary"] = ("no status change: run B (not run A) is CONFIRMED and suggests "
                          "adding %s; the producer adds it to the proof and to depends_on, "
                          "and a new pass (a fresh blind A) is needed after the repair: "
                          "this pair has no amend run to count" % ", ".join(deps))
        if gaps:
            res["summary"] += "; run %s's GAP is filed for repair too" % ", ".join(
                str(g["run"] or "?") for g in gaps)
        return res
    bad = _amend_problems(rec_a, rec_b)
    if not bad and a != "CONFIRMED":
        bad.append("run A is %s: an amend run follows only a CONFIRMED A" % a)
    if not bad and b == "CONFIRMED" and rec_b.get("add_dependency"):
        bad.append("the amend run suggests further dependencies (%s): the amended proof "
                   "still does not list its inputs; amend it again and rerun B"
                   % ", ".join(rec_b["add_dependency"]))
    if bad:
        res["outcome"] = "invalid-amend"
        res["anomalies"].extend(bad)
        res["summary"] = ("no status change: run B is not a valid amend run of run A's "
                          "suggestion")
        if not is_amend(rec_a) and not is_amend(rec_b):
            # a blind B landed after A's suggestion (a pass of before #182): the suggestion,
            # and what either run found, still go to the producer
            res["file_items"] = ([{"run": rec_a.get("run") or "A", "kind": "add-dependency",
                                   "text": ", ".join(rec_a["add_dependency"])}]
                                 if a == "CONFIRMED" else []) + gaps
            res["summary"] = ("no status change: run B is a blind run on the proof without "
                              "what run A suggested (%s), not an amend run: the producer adds "
                              "it, and a new pass is needed after the repair"
                              % ", ".join(rec_a["add_dependency"]))
        return res
    added = sorted(rec_a["add_dependency"])
    res["added_dependencies"] = added
    if b == "GAP":
        res["outcome"] = "disagreement"
        res["file_items"] = [{"run": rec_b.get("run") or "B", "kind": "repair",
                              "text": rec_b.get("blocking") or "see run B's report"}]
        res["summary"] = ("A CONFIRMED with %s suggested, the amend run B GAP on the amended "
                          "proof: no status change; file B's blocking step" % ", ".join(added))
        return res
    if b != "CONFIRMED":
        res["outcome"] = "no-change"
        res["summary"] = "no status change: run B is %s" % (b or "missing")
        return res
    # the definition rule, as in a blind pair (review of 47ab60e)
    (la, lb), res["dropped_definitions"], kept = apply_definition_rule(
        [rec_a["modulo"], rec_b["modulo"]], kind_of, tags_of)
    res["kept_definitions"] = kept
    mod = sorted(set(la) | set(lb) | set(added) | set(kept))
    res["modulo"] = mod
    res["pending_inputs"] = sorted(set(mod) - established)
    how = ("run A CONFIRMED (%s) suggesting %s, run B (amend, %s) CONFIRMED on the proof "
           "amended with it, pass %s" % (rec_a.get("run_id") or "?", ", ".join(added),
                                         rec_b.get("run_id") or "?", rec_a.get("pass") or "?"))
    if not res["pending_inputs"]:
        res["outcome"] = "confirmed"
        res["proposed_status"] = "proved"
        res["recolour"] = True
        res["grounds"] = _amend_grounds(rec_a, rec_b, [], added, how + "; every input (%s) "
                                        "established" % ", ".join(mod), prod_role)
        res["summary"] = "%s; every input established: propose proved; recolour earned" % how
        return res
    res["outcome"] = "confirmed-modulo"
    res["proposed_status"] = "proved-modulo"
    res["grounds"] = _amend_grounds(rec_a, rec_b, mod, added, "%s, modulo %s"
                                    % (how, ", ".join(mod)), prod_role)
    res["file_items"] = _input_items(res["pending_inputs"], "A+B", kept, kind_of)
    res["summary"] = ("%s: propose proved-modulo %s; stays sketch until %s are established"
                      % (how, ", ".join(mod), ", ".join(res["pending_inputs"])))
    return res


def _amend_grounds(rec_a, rec_b, modulo, added, note, prod_role):
    g = _grounds([rec_a, rec_b], modulo, note, prod_role)
    g["verdicts"][1].update({"mode": "amend", "base_hash": rec_b.get("base_hash") or ""})
    g.update({"mode": "amend", "base_pass": rec_b.get("base_pass") or "",
              "added_dependencies": list(added)})
    return g


def _pair_ok(ra, rb, res):
    ok = True
    ia, ib = ra.get("run_id"), rb.get("run_id")
    if not ia or not ib:
        res["anomalies"].append("a run has no run_id")
        ok = False
    elif ia == ib:
        res["anomalies"].append("runs A and B share the run id %s" % ia)
        ok = False
    ha, hb = ra.get("statement_hash"), rb.get("statement_hash")
    if not ha or not hb:
        res["anomalies"].append("a run has no statement_hash")
        ok = False
    elif ha != hb:
        res["anomalies"].append("statement hashes differ (A %s, B %s): the statement "
                                "changed between the runs" % (ha, hb))
        ok = False
    sa, sb = ra.get("subject"), rb.get("subject")
    if sa and sb and sa != sb:
        res["anomalies"].append("subjects differ (A %s, B %s)" % (sa, sb))
        ok = False
    return ok


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------

def _text(res):
    out = ["outcome: %s" % res["outcome"], "summary: %s" % res["summary"]]
    if res.get("mode") == "reword":
        out.append("mode: reword (base pass %s, base_hash %s, base outcome %s%s)"
                   % (res.get("base_pass") or "?", res.get("base_hash") or "?",
                      res.get("base_outcome") or "not read",
                      (", base_subject %s" % res["base_subject"])
                      if res.get("base_subject") else ""))
        if len(res.get("chain") or []) > 1:
            out.append("chain: %s (blind root %s on %s)"
                       % (" -> ".join(res["chain"]), res.get("root_pass") or "?",
                          res.get("root_hash") or "?"))
    if res["launch_b"]:
        out.append("next: launch run B")
    if res.get("mode") == "amend":
        out.append("mode: amend (pass %s, suggested %s, added %s)"
                   % (res.get("base_pass") or "?",
                      ", ".join(res.get("add_dependency") or []) or "none",
                      ", ".join(res.get("added_dependencies") or []) or "none"))
    if res.get("launch_full_pass"):
        out.append("next: open a fresh blind pass (run A) on the new statement")
    if res["outcome"] == "reword-gap":
        out.append("next: after the repair, a reword pass against the last confirmed pass "
                   "(registry.py stale names it; R's base pass was %s)"
                   % (res.get("base_pass") or "not named"))
    if res["proposed_status"]:
        out.append("propose: %s" % res["proposed_status"])
    out.append("recolour: %s" % ("yes" if res["recolour"] else "no"))
    if res["modulo"]:
        out.append("modulo: %s" % ", ".join(res["modulo"]))
    if res["pending_inputs"]:
        out.append("pending inputs: %s" % ", ".join(res["pending_inputs"]))
    if res.get("established_dropped"):
        out.append("established now, dropped from the carried modulo: %s"
                   % ", ".join(res["established_dropped"]))
    for i in res.get("established_inputs") or ():
        out.append("established (registry): %s %s" % (i["input"], i.get("status") or ""))
    for opt in res.get("modulo_options") or ():
        out.append("option %s: modulo %s" % (opt["label"],
                                             ", ".join(opt["modulo"]) or "none"))
    for run, lst in sorted((res.get("modulo_lists") or {}).items()):
        out.append("run %s listed: %s" % (run, ", ".join(lst) or "none"))
    for g in res.get("dropped_inputs") or ():
        out.append("dropped: %s (reached through %s, registry %s, case %d)"
                   % (g["input"], g["via"], g["how"], g["case"]))
    for d in res.get("differing_inputs") or ():
        facts = ["result %s%s" % (d["result"], " with pointer text" if d["pointer"] else "")
                 if d["result"] else "no existing result named"]
        if d["open_check"]:
            facts.append("open [CHECK]")
        if d["exists"] is not None and d["result"]:
            facts.append("in the registry" if d["exists"] else "not shown to exist")
        if d["cycle"]:
            facts.append("reaches the subject")
        out.append("differing input (run %s, %s): %s  [%s]"
                   % (d["run"], d["shape"], d["input"], "; ".join(facts)))
    if res.get("dropped_definitions"):
        out.append("dropped definitions (notation only, not inputs): %s"
                   % ", ".join(res["dropped_definitions"]))
    if res.get("kept_definitions"):
        out.append("kept definitions (inputs of both runs, no notation-only tag): %s"
                   % ", ".join(res["kept_definitions"]))
    for k, r in (res.get("items") or {}).items():
        out.append("item %s: %s%s%s" % (k, r["outcome"],
                                         (" -> propose %s" % r["proposed_status"])
                                         if r.get("proposed_status") else "",
                                         (" modulo %s" % ", ".join(r["modulo"]))
                                         if r.get("modulo") else ""))
    if res.get("items_note"):
        out.append("items: %s" % res["items_note"])
    st = res.get("steps") or {}
    for run, words in sorted((st.get("words") or {}).items()):
        out.append("steps (run %s): %s" % (run, "; ".join(
            "%s %s" % (n, w) for n, w in words.items())))
    if st.get("differ"):
        out.append("steps where A and B differ: %s" % differ_text(st["differ"]))
    if res.get("steps_note"):
        out.append("steps: %s" % res["steps_note"])
    for it in res["file_items"]:
        r = it.get("route") or {}
        out.append("file (%s, run %s%s): %s%s" % (
            it["kind"], it["run"], (", %s" % it["gap_class"]) if it.get("gap_class") else "",
            it["text"], ("  -> %s ticket to %s%s" % (r["kind"], r["to_role"],
                                                     (" (final_to %s)" % r["final_to"])
                                                     if r.get("final_to") else ""))
            if r else ""))
    for an in res["anomalies"]:
        out.append("anomaly: %s" % an)
    return "\n".join(out)


def main_canon(argv):
    """``decision_table.py canon --subject S ITEM...``: each input in canonical spelling
    (``canon_input``), one per line (the verify workflow compares suggested dependencies
    with a claim's declared inputs in it)."""
    ap = argparse.ArgumentParser(prog="decision_table.py canon")
    ap.add_argument("--subject", default="")
    ap.add_argument("items", nargs="*")
    args = ap.parse_args(argv)
    for it in args.items:
        print(canon_input(it, args.subject))
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0] == "canon":
        return main_canon(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("a", help="run A's verdict file")
    ap.add_argument("b", nargs="?", default=None, help="run B's verdict file, or - / omitted")
    ap.add_argument("--established", default="",
                    help="comma-separated modulo inputs known to be established")
    ap.add_argument("--primary", default=None,
                    help="comma-separated primary models (default: workspace.json "
                         "grading.primaryModels, else %s)" % ",".join(PRIMARY_MODELS))
    ap.add_argument("--producer-role", default=None,
                    help="override the namespace-owner lookup for grounds.producer_role")
    ap.add_argument("--base-dir", default=None,
                    help="a reword run (mode: reword): the base pass folder (default: the "
                         "sibling folder its base_pass names, under its base_subject's "
                         "folder when it names one)")
    ap.add_argument("--no-registry", action="store_true",
                    help="do not read the registry for inputs established now (#133): go "
                         "by --established alone")
    ap.add_argument("--steps", default=None,
                    help="the pass's steps.json (#127; default: the one beside run A's "
                         "file, when there is one); - for none")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        ra = read_record(args.a)
        rb = read_record(args.b)
        base, notes = None, ()
        if is_reword(ra):
            ba, bb, notes = base_records(args.a, ra.get("base_pass"), args.base_dir,
                                         ra.get("base_subject"))
            base = (ba, bb)
    except FileNotFoundError as exc:
        sys.stderr.write(missing_verdict(exc.filename or "", args.a, args.b))
        return 2
    except OSError as exc:
        sys.stderr.write("decision_table: %s\n" % exc)
        return 2
    if args.steps == "-":
        steps, steps_file = None, ""
    elif args.steps:
        steps, steps_file = read_steps(args.steps), args.steps
        if steps is None:
            sys.stderr.write("decision_table: --steps %s: no such file\n" % args.steps)
            return 2
    else:
        steps = steps_beside(args.a)
        steps_file = os.path.join(os.path.dirname(os.path.abspath(args.a)), STEPS_FILE) \
            if steps is not None else ""
    res = decide(ra, rb, _split_list(args.established), args.primary, args.producer_role,
                 base=base, base_notes=notes, exists=registry_exists,
                 links_of=registry_links, items_of=registry_items,
                 established_of=None if args.no_registry else registry_established,
                 steps=steps, steps_file=steps_file.replace("\\", "/"),
                 recorded=items_beside(args.a, ra.get("subject")))
    _hand_checked(res, _split_list(args.established),
                  None if args.no_registry else registry_established)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    print(json.dumps(res, indent=2, ensure_ascii=False) if args.json else _text(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
