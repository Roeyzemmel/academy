"""routes.py -- the Author's routing table: who handles a ticket or a landing, by kind.

The one part of the Author's inbox that is not shared (``inbox.py`` wraps the academy's
``inbox_core``). The board is the Author's only queue: every work item is a ticket.
``route(meta)`` gives ``{how, target, why}`` for a ticket addressed to the Author, by
its kind (``KIND_ROUTES``).

The tables (kind -> agent, ask -> receiver, returned kind -> lander) are generated from
the data below: ``py routes.py --tables`` prints them, ``py routes.py --sync FILE`` rewrites
the marked blocks of a doc (``skills/inbox/references/routing.md`` holds them; a test
compares). A ``question`` or ``other`` ticket is answered or done by math-writer (#92:
they went to the human even after the human accepted them); a ``decision`` ticket and a
kind with no Author route (an Expert's kind sent here) route to ``human``: asked, never
guessed. The rules applied before the kind (``RULES``, the ``rules`` table): another role's
kind is rejected; an agenda pass (``agenda_pass``) is ``/author:agenda``; a ``question`` or
``other`` naming the human's decided edit (``decided_edit``) is math-editor's; a missing
argument goes to research unless it was delivered.

``land_route(kind)`` is the agent that lands a returned ticket (one this Author filed to
another role that came back ``delivered``): see the landing table.

``OUT_ROUTES`` is how the Author files an ask that leaves it (used by
``agenda.py gaps --file``; a hand-filed ticket uses ``board.py new`` /
``tickets_create`` with the same kind, ``final_to`` and ``agenda``).

The role cut (academy/references/roster-rules.md): the Researcher proves, the Author only
lands. ``route`` rejects a ticket of another role's kind (``BELONGS``), and sends a
self-ticket whose ask needs a new argument (``needs_argument``) to ``research``: the
writer files the argument as a ``research`` ticket and lands what returns. Not when the
argument exists: an ``apply`` ticket's edit is decided (math-editor), and a ticket whose
refs or waiting_on name a delivered ``research`` or ``prove`` ticket, or one of whose
children (tickets whose ``parent`` is it, the return leg) is such a ticket
(``delivered_argument``), or whose first ref is proved in another namespace's registry
(``proved_source``), or that asks to land a complete proof attempt it names
(``named_attempt``, #183) is landed by the agent of its kind (#92: T-1441, T-1385, T-1494).
``check_filed(meta)`` is the check on what an Author writer files for a missing
argument: kind ``research``, to the Expert, ``final_to: researcher``; ``gaps.py`` runs it
before filing.
"""

import re

#: ticket kind -> (how, target, why)
KIND_ROUTES = {
    "write": ("agent", "math-writer", "prose, definitions, a write-up from a source"),
    "apply": ("agent", "math-editor", "the edit is already decided"),
    "copy": ("agent", "math-editor", "copy-edit a settled section; no mathematics"),
    "figure": ("agent", "figure-maker", "an illustration"),
    "build": ("agent", "tex-engineer", "toolchain or build repair"),
    "notation": ("agent", "notation-auditor", "a notation decision or clash"),
    "sweep": ("agent", "note-sweeper", "the machine-note sweep"),
    "note": ("agent", "math-writer", "fold the literature result into the paper"),
    "question": ("agent", "math-writer", "answer it from the paper, the registry and the "
                 "library; an edit it settles is made, research asked, a choice only the "
                 "human can make blocked on the human"),
    "other": ("agent", "math-writer", "the fallback: triaged as a question (done, asked "
              "onward or blocked on the human with the reason)"),
}
#: the ticket kinds an Author files to itself (the work items that stay in the Author)
SELF_KINDS = ("write", "apply", "copy", "figure", "build", "notation", "sweep")
#: ask -> (role of the receiver, ticket kind, final_to, deliverable key). An ask that
#: needs the Researcher or the Scientist goes to the Expert as ``research`` with
#: ``final_to`` (docs/protocol.md section 5).
OUT_ROUTES = {
    "lead": ("expert", "research", "researcher", "prove"),
    "verify": ("expert", "verify", None, "verify"),
    "cite": ("expert", "cite", None, "cite"),
    "experiment": ("expert", "research", "scientist", "experiment"),
    "referee": ("expert", "referee", None, "referee"),
}
DELIVERABLES = {
    "prove": "A proof (or a refutation) of the statement, as a proof object with its "
             "status proposed; the ticket result names it.",
    "verify": "A verification packet with two verdicts; the ticket result names the "
              "verdict and whether a recolour is proposed.",
    "cite": "A bibliography entry and a card with the verbatim quote and version; the "
            "ticket result gives the key and pinpoint.",
    "experiment": "An experiment report packet with its ## Conclusion; the ticket result "
                  "names the lab claim.",
    "referee": "A referee packet on the built PDF.",
}
#: kinds that are another role's work: the Author asks for them, it never does them
BELONGS = {"prove": "researcher", "generalize": "researcher",
           "review-experiment": "researcher", "experiment": "scientist",
           "test": "scientist", "code": "scientist"}
#: an ask that needs an argument nobody has delivered yet (the Researcher's work)
RE_NEEDS_ARGUMENT = re.compile(
    r"(?i)(?<!\bno )(?<!\bnot a )\b(missing|new|own|fresh)\s+(argument|proof|lemma|step)s?\b"
    r"|\bfill (in )?the gap\b|\brepair (the|its) (proof|argument)\b"
    r"|\bconstruct (a|the) proof\b|\b(find|give|write) a (new )?proof\b"
    r"|\bprove (that|it|the|items?)\b|\bcleaner formulation\b|\bunifying lemma\b"
    r"|\b(add|drop|weaken|strengthen) (a |the )?hypothes"
    # removing an exception strengthens the statement (T-0368, review of badbc50)
    r"|\b(remove|drop|without) (the |its |an |any )?([\w-]+ )?exceptions?\b(?! list)")
#: an ask that says outright it needs no argument (#128, T-1948: "EDITORIAL ONLY: it needs
#: no new argument", routed to research twice on "add the hypothesis")
RE_EDITORIAL = re.compile(
    r"(?i)\beditorial(?:\s+only|\s*:)|\b(?:needs?|requires?|with) no (?:new )?(?:argument|proof)s?\b"
    r"|\bno new (?:argument|proof)s? (?:is )?(?:needed|required)\b"
    r"|\bis not a new argument\b")
#: #183: an ask to land something
RE_LANDING = re.compile(r"(?i)\bland\b|\btranscribe\b")
#: the phrases of a landing that hold a word of ``RE_LANDING_DOUBT`` and want nothing more:
#: what the attempt proves, the proof to be landed, the review owed afterwards
_ATTEMPT = r"(?:both |the |these |all )?(?:attempts?|\S*proofs/\S+?/attempt-\d+\.md)"
RE_LANDING_PHRASE = re.compile(
    r"(?i)\b%s proves? the (?:statement|proposition|lemma|theorem|corollary|claim)\b(?: under [A-Z]\d+\b)?"
    r"|\bland (?:the|its) new proof (?:of|from)\b|\bthe new proof's (?:inputs|dependencies)\b"
    r"|\bneeds its own verify ticket\b|\bland later \(Recommended\)"
    r"|\bthe repairs? (?=\S+ delivered\b)|\bdelivered for verify T-\d+(?:'s)? GAPs?\b"
    # T-2687: a clause the attempts assume, added as such or shown to be there already
    r"|\bwhich the (?:written )?statement does not say\b"
    r"|\badd that clause to the statement as an added assumption\b"
    r"|\bor say why the (?:existing )?wording already implies it\b" % _ATTEMPT)
#: a word that may want an argument, or take the landing back: with one, it is research
RE_LANDING_DOUBT = re.compile(
    r"(?i)\b(?:prov(?:e|es|ing)|disprov\w*|show(?:s|ing)?|deriv\w*|establish\w*|justif\w*|deduc\w*|"
    r"extend\w*|extension|generali[sz]\w*|convers\w*|argu\w*|missing|fresh|gaps?|repair|fix\w*|find|"
    r"construct\w*|strengthen\w*|weaken\w*|drop\w*|remov\w*|refut\w*|counterexamples?|false|wrong|"
    r"incorrect|invalid|incomplete|new (?:lemma|proof|step|statement|case)s?|a proof|hypothes\w*|"
    r"assum\w*|cases?|implies|so that|need(?:s|ed)?|unless|until|once|if|when|after|before|first|yet|"
    r"later|instead|except\w*|but|however|without|not|never|nothing|none|no|cannot|wait\w*|"
    r"hold)\b|n['\u2019]t\b|\?")
#: the words a clause of a landing opens with: what a landing does, or no verb at all. A
#: clause opening with any other plain word is work of its own
LANDING_HEADS = frozenset(
    "land transcribe write keep record mark declare cite the its their each both all this that "
    "these it which with in into from per so as at on of for to under statement item items proof "
    "proofs reviewed confirmed delivered proved attempt attempts lemma proposition theorem corollary one two three".split())
RE_CLAUSE = re.compile(r"(?:[.;:,!]|\s-{1,2})(?=\s|$)|\b(?:and|or|then)\b")
_PATH_CHAR = r"[^\s;,'\"()\[\]<>`]"
RE_ATTEMPT_PATH = re.compile(r"(?:file:([^/\s]+)/+)?(%s*?)(proofs/%s+?/attempt-)(\d+)\.md"
                             % (_PATH_CHAR, _PATH_CHAR))
RE_ATTEMPT_BARE = re.compile(r"(?<![\w/])attempt-(\d+)(?:\.md)?(?!\w)")
#: the self kinds whose ask is checked for a missing argument (``check_filed``)
WRITER_KINDS = ("write", "apply", "copy", "note")
#: the kinds with no work of their own: math-writer triages them (#92)
TRIAGE_KINDS = ("question", "other")
#: the kinds ``route`` sends to research when the ask needs an argument: not ``apply``,
#: whose edit is already decided (KIND_ROUTES; #92, T-1441 went to research four times on
#: "add ... the hypothesis", the human's own decided edit)
ROUTED_WRITER_KINDS = tuple(k for k in WRITER_KINDS if k != "apply") + TRIAGE_KINDS
#: the kinds an agenda pass may be filed as (T-0051 was a ``write``)
AGENDA_KINDS = WRITER_KINDS + TRIAGE_KINDS
#: an ask for a pass over the agenda (``/author:agenda``), not an edit of the paper
RE_AGENDA_PASS = re.compile(r"(?i)\bagenda pass\b|/author:agenda\b")
#: a returned argument that did not deliver one (T-1341: "returned unproved: no lead"); a
#: bare "gap" is no verdict ("fills the gap"), the verdict word GAP is
RE_NOT_DELIVERED = re.compile(
    r"(?i:\bunproved\b|\bnot proved\b|\brefuted\b|\bgap (?:remains|stands|is still open)\b)"
    r"|\bGAP\b")
#: a review's result that does not let its attempt be landed
RE_REVIEW_REFUSED = re.compile(
    r"(?i)\bdisprov(?:ed|es)\b|\bdisagree(?:s|ment)?\b|\bsingle-negative\b|\bcounterexample\b"
    r"|\bgaps?\b|\bnot cleared\b|\binvalid-(?:amend|pair|base)\b|\bdegraded\b|\bincomplete\b"
    r"|\bnew-pass-after-amendment\b|\bawaiting-amendment\b|\bfull-pass-needed\b")
#: the pair's word for the proof it read, and the words that beside it are said of something
#: else: the inputs the runs list, an input's status, a remark
RE_CONFIRMED_PAIR = re.compile(r"\bCONFIRMED\s*x\s*2\b|\b[Bb]oth (?:runs )?CONFIRMED\b")
RE_NOT_CONFIRMED_PAIR = re.compile(r"(?i)\b(?:not|never|no longer|earlier|previous|former)\b[^.;:]{0,20}$")
RE_BESIDE_A_PAIR = re.compile(r"(?i:\bdisagree(?:s|ment)?\b|\bnot proved\b|\bunproved\b"
                              r"|\bgap (?:remains|stands|is still open)\b)|\bgaps?\b")
#: ... but a gap that a run or an item has is its verdict, in any case
RE_LABELLED_GAP = re.compile(r"(?i)(?:\b(?:[AB]|C\d+|items?\s+\S+)|\([ivx]+\)),?\s+(?:is\s+)?(?:an?\s+)?gaps?\b"
                             r"|\bgaps?(?=\s*(?:by\b|at\s+<|x\s*2))")
#: brackets that say a defect, or what is still to be repaired: never dropped
RE_BRACKET_DEFECT = re.compile(r"(?i)\bgaps?\b|\bdisprov|\bcounterexample\b|\brepair(?!ed\b)")
#: a gap of an earlier pass, said as repaired before the pair's word (T-0147)
RE_REPAIRED_GAP = re.compile(r"(?i)\bgaps?\b(?:\s*\([^()]*\))?\s+(?:is\s+|are\s+|was\s+|were\s+)?repaired\b")
#: what a result says of an input's own proof (T-1815: "input risk: prop:x GAP (T-1382)")
#: and in the bracket after an input: "modulo lem:x (sketch, GAP T-0025)"
RE_INPUT_STATE = re.compile(r"(?i)(\bmodulo\s+(?:[a-z][\w:.#-]*[:-][\w:.#-]+(?:\s*,\s*|\s+and\s+)?)+\s*)"
                            r"\((?:sketch|open|conjectured|supported|proved(?:-modulo)?|not proved|cited)\b(?:(?!\b(?:run|DISPROVED|C\d+)\b)[^()])*\)")
#: a bracket on a pass this one replaces: "(...; supersedes pass 0649, A CONFIRMED/B GAP)"
RE_SUPERSEDED_PASS = re.compile(r"\bsupersedes\s+(?:the\s+|T-\d+\s+)?pass\b[^();]*(?=\))")
RE_INPUT_RISK = re.compile(r"(?i)\binput risks?:\s*[a-z][\w:.-]*:[\w:.-]+\s+GAP(?:\s*\(T-\d+\))?(?=\s*(?:[;.]|$))")
#: a review that has said what it found: delivered, or partial (#100)
REVIEWED_STATUSES = ("delivered", "closed", "partial")
#: words before "<who>'s decision" that say it is still wanted, not taken
RE_DECISION_WANTED = re.compile(
    r"(?i)\b(?:needs?|needing|awaits?|awaiting|pending|to be|wait(?:s|ing)? for|"
    r"ask(?:s|ing)? for|requires?|wants?|until)\s+$")
#: ticket kinds whose delivery is an argument, and the statuses that say it was delivered
ARGUMENT_TICKET_KINDS = ("research", "prove")
DELIVERED_STATUSES = ("delivered", "closed")
#: the deliverable of a ticket the Author files to itself
SELF_DELIVERABLE = ("The work done in the paper and recorded; this ticket delivered with "
                    "a one-line result.")
#: returned-ticket kind -> the agent that lands it in the tex
LAND_ROUTES = {"verify": "math-editor", "cite": "math-editor", "research": "math-writer",
               "prove": "math-writer", "experiment": "math-writer"}
#: the rules ``route`` applies before the kind, in order: (rule, kinds, how, target, why)
RULES = (
    ("another role's kind (`BELONGS`)", ", ".join(BELONGS), "reject", None,
     "the Author only lands: ask through a `research` ticket to the Expert"),
    ("an agenda pass (`agenda_pass`)", ", ".join(AGENDA_KINDS), "skill", "author:agenda",
     "runs in the main session; deliver the ticket with what it changed"),
    ("the human's decided edit (`decided_edit`), needing an argument", ", ".join(TRIAGE_KINDS),
     "agent", "math-writer", "make the decided change; file `research` for the argument"),
    ("the human's decided edit (`decided_edit`)", ", ".join(TRIAGE_KINDS), "agent",
     "math-editor", "the edit is already decided, as an `apply` ticket"),
    ("a missing argument, delivered (`delivered_argument`, `proved_source`)",
     ", ".join(ROUTED_WRITER_KINDS), "agent", "(the kind's)",
     "land it: a ref, a wait, or the newest child (none still out, not unproved) "
     "delivered it"),
    ("a missing argument, in a named attempt (`named_attempt`)",
     ", ".join(ROUTED_WRITER_KINDS), "agent", "(the kind's)",
     "land it: the ask is a landing and nothing else, of a proof attempt whose outcome is "
     "complete and which no review refused (#183)"),
    ("a missing argument asked separately (`separate_argument`)",
     ", ".join(ROUTED_WRITER_KINDS), "wait", "(the child)",
     "an argument child still out that the ticket does not wait on: block on it, file "
     "nothing new"),
    ("a missing argument, not delivered (`needs_argument`)", ", ".join(ROUTED_WRITER_KINDS),
     "research", "expert", "file `research` to the Expert, final_to researcher; park on it"),
)


def agenda_pass(meta):
    """True when a ticket's title or ask asks for a pass over the agenda (T-0051: "Run an
    /author:agenda pass ..."): the skill's work, not an edit of the paper."""
    text = " ".join(str(meta.get(k) or "") for k in ("title", "ask"))
    return bool(RE_AGENDA_PASS.search(text))


def decided_edit(meta, human=None):
    """True when a ticket's title or ask says the human already decided the edit (T-0085
    "per <name>'s decision", T-1441 "per the human's word"): an ``apply`` in all but its
    kind. Only the human's decision, already taken: not a choice still open ("Decide the
    repair", "to be decided"), not one still wanted ("needs <name>'s decision between A and
    B", "awaiting the human's decision"), not another's ("the reviewer decided on T-12")."""
    if _chosen(meta).startswith("(") or _chosen(meta).startswith("accept and release"):
        return True             # an alternative the human chose on /academy:decide (#86)
    names = ["the human"] + [n for n in [human or _human()] if n and n != "the human"]
    who = "(?:%s)" % "|".join(re.escape(n) for n in names)
    text = " ".join(str(meta.get(k) or "") for k in ("title", "ask"))
    poss = re.compile(r"(?i)\b%s['\u2019]s (?:decision|word|instruction|ruling|choice)\b"
                      % who)
    for m in poss.finditer(text):
        if not RE_DECISION_WANTED.search(text[max(0, m.start() - 24):m.start()]):
            return True
    past = re.compile(r"(?i)\b%s (?:has |had )?(?:decided|chose|ruled)\b"
                      r"|\b(?:as|already) decided by %s\b|\bdecided by %s\b"
                      % (who, who, who))
    return bool(past.search(text))


def _chosen(meta):
    """The human's answer on /academy:decide (``decision_choice``, #86), or ``""``; a
    "not now" is no answer."""
    c = " ".join(str(meta.get("decision_choice") or "").split())
    return "" if c.startswith("not now") else c


def needs_argument(meta):
    """True when a ticket's title or ask asks for an argument that does not exist yet
    (a missing step, a new proof or lemma, a hypothesis change): Researcher work. Never
    when the ask says it needs none (``RE_EDITORIAL``: "editorial only", "needs no new
    argument"; #128)."""
    return bool(argument_words(meta))


def argument_words(meta):
    """The words of the title or ask that ask for the argument (``needs_argument``), or
    ``""``: the research route quotes them (#183)."""
    text = " ".join(str(meta.get(k) or "") for k in ("title", "ask"))
    m = None if RE_EDITORIAL.search(text) else RE_NEEDS_ARGUMENT.search(text)
    return " ".join(m.group(0).split()) if m else ""


def _instances():
    try:
        import _academy as ac
        return dict((ac.load_workspace() or {}).get("instances") or {})
    except Exception:    # a routing table answers even without a workspace
        return {}


def _attempts_in(texts, insts):
    """``[(shown, file or None)]``: the proof attempts the texts name by path, and the
    ``attempt-<n>`` named beside one (T-2687: ".../attempt-1.md ... and attempt-2.md") that
    exist. A path is read in the home it names (``file:<instance>/``, or the home's folder
    name before ``proofs/``), else in every home; ``None``: not found."""
    import os
    homes = {n: str(i.get("home")) for n, i in insts.items() if i.get("home")}
    out = []

    def add(shown, full):
        if full is None or os.path.realpath(full) not in [os.path.realpath(f) for _s, f in out
                                                          if f]:
            out.append((shown, full))

    for text in texts:
        dirs, seen = [], set()
        for inst, pre, rel, n in RE_ATTEMPT_PATH.findall(str(text)):
            seen.add(n)
            folder = os.path.basename(pre.rstrip("/"))
            by_name = [h for h in homes.values() if folder and os.path.basename(
                h.rstrip("/\\")) == folder]
            where = by_name or ([homes[inst]] if inst in homes
                                else [] if folder or inst else list(homes.values()))
            hits = [os.path.join(h, rel) for h in where if os.path.isfile(
                os.path.join(h, rel + n + ".md"))]
            dirs += hits
            for h in hits or [None]:
                add(rel + n + ".md", h and h + n + ".md")
        for n in RE_ATTEMPT_BARE.findall(str(text)):
            for d in dirs if n not in seen else ():
                if os.path.isfile(d + n + ".md"):
                    add("proofs/" + d.replace("\\", "/").rsplit("/proofs/", 1)[-1] + n + ".md",
                        d + n + ".md")
    return out


def _outcome(path):
    """The ``outcome:`` of an attempt file's frontmatter, ``""`` when it has none."""
    try:
        import _academy as ac
        with open(path, encoding="utf-8") as fh:
            return str((ac.read_frontmatter(fh.read())[0] or {}).get("outcome") or "").strip().lower()
    except Exception:    # unreadable: no outcome
        return ""


def only_lands(meta):
    """Whether the title and the ask are a landing and nothing else (#183): in doubt False,
    and the ticket goes to research. Without the phrases of ``RE_LANDING_PHRASE``, no word of
    ``RE_LANDING_DOUBT`` is left, brackets and quotes included, and every clause opens with a
    word of ``LANDING_HEADS`` or with a label, an id or a path. An ask that does not land,
    or a title alone, is none."""
    ask = " ".join(str(meta.get("ask") or "").split())
    title = " ".join(str(meta.get("title") or "").split())
    if not RE_LANDING.search(ask):
        return False
    for text in (title, ask):
        left = RE_LANDING_PHRASE.sub(" , ", text)
        if RE_LANDING_DOUBT.search(RE_ATTEMPT_PATH.sub("proofs/x", left)):
            return False
        while re.search(r"\([^()]*\)", left):
            left = re.sub(r"\([^()]*\)", " ", left)
        for clause in RE_CLAUSE.split(left):
            head = (clause.split() or [""])[0].strip("\"'")
            if re.match(r"^[A-Za-z]+$", head) and len(head) > 1 and \
                    head.lower() not in LANDING_HEADS and not re.match(r"^[A-Z][a-z]+ allowed\b", clause.strip()):
                return False
    return True


def named_attempt(meta, ticket_of=None):
    """``(attempt, why not)`` (#183: T-2687 and T-2701 asked to land an attempt they named
    by path, and were sent to research on "prove the statement" and "the new proof's
    inputs"): the proof attempt this ticket lands, or ``""`` with what held it back (``""``
    when it names none). The ask must be a landing and nothing else (``only_lands``), and
    name an attempt, by its path or through a ref's CONFIRMED ``verify`` ticket that names
    it. Every attempt named must exist and be ``complete`` (one ``superseded`` beside a
    complete one is passed over), and no review may have refused it (``_refused``). An
    unreviewed attempt is landed as a delivered ``prove`` ticket's is: landing gives no
    status."""
    insts = _instances()
    refs = [str(r).strip() for r in _as_list(meta.get("refs"))]
    text = " ".join(str(meta.get(k) or "") for k in ("title", "ask"))
    found = _attempts_in([text] + refs, insts)
    if not only_lands(meta):
        return "", "it names %s, and is not a landing only" % found[0][0] if found else ""
    if ticket_of is None:
        ticket_of = _workspace_tickets()
    if not found:
        for tid in refs:
            if not re.match(r"^T-\d+$", tid):
                continue
            try:
                t = ticket_of(tid) or {}
            except Exception:    # a routing table answers even when the board cannot
                continue
            if (t.get("kind") == "verify" and t.get("status") in REVIEWED_STATUSES
                    and re.search(r"\bCONFIRMED\b", str(t.get("result") or ""))):
                found = _attempts_in(_as_list(t.get("refs")), insts)
            if found:
                break
    good = ""
    for shown, full in found:
        if full is None:
            return "", "%s is not found" % shown
        outcome = _outcome(full)
        if outcome == "superseded":
            continue
        if outcome != "complete":
            return "", "%s is %s" % (shown, outcome or "without an outcome")
        tid = _refused(full, ticket_of, insts)
        if tid:
            return "", "%s was refused by its review %s" % (shown, tid)
        good = good or shown
    return good, "" if good or not found else "every attempt it names is superseded"


def _review_refuses(t):
    """Whether a ``verify`` ticket's result refuses what it reviewed. A result that says the
    pair is CONFIRMED x2 is read without its brackets (an input's state, an earlier pass),
    unless they say a defect or a repair, without a gap it says was repaired before that pair
    or is an input's ("input risk: <id> GAP", "modulo <id> (sketch, GAP T-1)") or a superseded
    pass's, and without the words of ``RE_BESIDE_A_PAIR``: a disagreement is then one on the inputs, and
    "not proved" the status. A GAP of a run or an item beside it still refuses."""
    res = str(t.get("result") or "")
    bare = re.sub(r"\((?=[^()]*\s)[^()]*\)",
                  lambda m: m.group(0) if RE_BRACKET_DEFECT.search(m.group(0)) else " ",
                  RE_SUPERSEDED_PASS.sub("", RE_INPUT_STATE.sub(r"\1", RE_INPUT_RISK.sub(" ", res))))
    first = RE_CONFIRMED_PAIR.search(bare)
    if first:
        bare = RE_REPAIRED_GAP.sub(" ", bare[:first.start()]) + bare[first.start():]
    pair = RE_CONFIRMED_PAIR.search(bare)
    if pair and not RE_NOT_CONFIRMED_PAIR.search(bare[:pair.start()]):
        res = RE_BESIDE_A_PAIR.sub(" ", RE_LABELLED_GAP.sub(" GAP ", bare))
    return bool(RE_NOT_DELIVERED.search(res) or RE_REVIEW_REFUSED.search(res))


def _refused(path, ticket_of, insts):
    """The review that refused the attempt ``path``, or ``""``. The newest finished
    ``verify`` ticket whose refs or ask name the attempt's file decides. A newer one that
    names the attempt's claim and no attempt refuses it too: which proof it read is not
    said, so it can hold the attempt back and never clears it. One not newer than the ticket
    the attempt was written for (its first "ticket T-NNNN"; without one, not newer than its
    ``date``) reviewed an earlier proof."""
    import os
    metas = getattr(ticket_of, "metas", None)
    try:
        rows = list(metas() or ()) if metas else []
    except Exception:    # a routing table answers even when the board cannot
        rows = []
    rows = [t for t in rows if t.get("kind") == "verify" and t.get("status") in REVIEWED_STATUSES]
    claim, born, date = _attempt_subject(path)
    by_path, by_claim = [], []
    for t in rows:
        words = [str(t.get("ask") or "")] + [str(x) for x in _as_list(t.get("refs"))]
        if any(RE_ATTEMPT_PATH.search(w) for w in words):
            if any(f and os.path.realpath(f) == os.path.realpath(path)
                   for _s, f in _attempts_in(words, insts)):
                by_path.append(t)
        elif claim and _names_claim(t, claim):
            num = _ticket_num(t.get("id")) or 0
            if num > born if born else not date or str(t.get("updated") or "9") >= date:
                by_claim.append(t)

    def newest(ts):
        return max(ts, key=lambda m: _ticket_num(m.get("id")) or 0) if ts else {}

    last = newest(by_path)
    if last and _review_refuses(last):
        return str(last.get("id"))
    after = newest([t for t in by_claim
                    if (_ticket_num(t.get("id")) or 0) > (_ticket_num(last.get("id")) or 0)])
    return str(after.get("id")) if after and _review_refuses(after) else ""


#: a claim a title names: a label or an id, with or without its namespace
RE_TITLE_CLAIM = re.compile(r"(?<![\w:#/.-])(?:[a-z][a-z0-9]*:)?(?:(?:lem|thm|prop|cor|defn?|fact|rmk|obs|ex|"
                            r"claim|conj|eq|sec|nota|assm|hyp):[\w-]+|[A-Z][A-Z]+-\d+|(?<=:)[A-Za-z][\w-]*)")
#: where a title turns from what is verified to what uses it or what it uses
RE_TITLE_USE = re.compile(r"(?i)\b(?:inputs?\s+(?:of|to|for)|(?:used|needed|cited|wanted)\s+(?:in|by|for)|uses|"
                          r"using|modulo|for|under|given|assuming|from|which|that|because|since|behind)\b")


def _names_claim(t, claim):
    """Whether a ``verify`` ticket is about ``claim``: the title names it as what is verified,
    not in brackets, nor after "input of", "used by", "modulo" and the like (a review of an
    input or of a user of ``claim`` is none of ``claim``). The first ref counts when the title
    names no claim there, or one that no ref holds (another spelling) and not ``claim`` itself."""
    refs = [str(x).split("#", 1)[0].strip() for x in _as_list(t.get("refs"))]
    label = claim.split(":", 1)[1] if claim.count(":") else claim
    whole = str(t.get("title") or "")
    title = re.sub(r"\((?:then|and)\s+([^()]*)\)", r" and \1 ", whole)
    while re.search(r"\([^()]*(?:\)|$)", title):
        title = re.sub(r"\([^()]*(?:\)|$)", " ", title)
    named = [m.group(0) for m in RE_TITLE_CLAIM.finditer(RE_TITLE_USE.split(title, maxsplit=1)[0])]
    if any(n in (claim, label) or n.endswith(":" + label) for n in named):
        return True
    known = {r.split(":", 1)[-1] for r in refs} | set(refs)
    if any(n in known or n.split(":", 1)[-1] in known for n in named) or named and label in whole:
        return False
    return refs[:1] == [claim]


def _attempt_subject(path):
    """``(claim, ticket number, date)`` of an attempt file: its ``object:`` (a paper claim
    proved in a notebook is ``<notebook>:paper:<label>``), the ticket it was written for (0
    when it names none) and its ``date:``."""
    try:
        import _academy as ac
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        fm = ac.read_frontmatter(text)[0] or {}
    except Exception:    # unreadable: no subject
        return "", 0, ""
    obj = str(fm.get("object") or "").strip()
    m = re.match(r"^[a-z][a-z0-9]*:((?:[a-z][a-z0-9]*:){2}.+)$", obj)
    born = re.search(r"\bticket\s+(T-\d+)", text)
    return (m.group(1) if m else obj, _ticket_num(born.group(1)) if born else 0,
            str(fm.get("date") or "").strip())


#: registry statuses that say the argument exists (a write ticket then only lands it)
LANDABLE_STATUSES = ("proved", "proved-modulo")


def proved_source(meta, status_of=None):
    """The ticket's subject, its first ref, when it names a claim of another namespace (a
    notebook, the lab) whose registry status is proved or proved-modulo: the argument
    exists, so the ticket lands it, whatever its wording (#92, T-0426 sent to research
    three times for flat:FND-14). Only the first ref: a later proved ref is often a lemma
    the asked argument would use (review of d4ffad3). The paper's own namespace is
    skipped: a repair asked of a paper claim proved on the human's word, or with a GAP
    review, needs a new argument although the registry says proved (T-1387, T-1626);
    a delivered repair is found by ``delivered_argument`` instead (T-1385).
    ``status_of`` (qid -> status or None) replaces the registry lookup; '' when it does
    not qualify or the registry cannot be read."""
    own = ""
    if status_of is None:
        status_of, own = _registry_status, _own_ns(meta.get("to"))
    for ref in list(meta.get("refs") or ())[:1]:
        ns, _, name = str(ref).partition(":")
        if not name or not re.match(r"^[a-z][a-z0-9]*$", ns) or ns in ("file", "bib", own):
            continue
        try:
            st = status_of(str(ref))
        except Exception:    # a routing table answers even when the registry cannot
            st = None
        if str(st or "").strip().lower() in LANDABLE_STATUSES:
            return str(ref)
    return ""


def _asks_argument(t):
    """A ``research`` or ``prove`` ticket, not an experiment relayed to the Scientist
    (``check_filed``'s rule)."""
    return (t.get("kind") in ARGUMENT_TICKET_KINDS
            and str(t.get("final_to") or "").split("@")[0] != "scientist")


def _is_argument(t):
    """An argument ticket delivered or closed."""
    return _asks_argument(t) and t.get("status") in DELIVERED_STATUSES


def _child_argument(kids):
    """The child that delivered the argument, or '': only the newest argument child counts
    (an older one answered another gap: T-0876's T-0881), none while another is still out
    (T-0876's T-0880 blocked), and not one whose result says it delivered none (unproved,
    GAP, refuted: T-1341). Rejected and cancelled children are skipped."""
    asks = [t for t in kids if _asks_argument(t)
            and t.get("status") not in ("rejected", "cancelled")]
    if not asks or any(t.get("status") not in DELIVERED_STATUSES for t in asks):
        return ""
    t = max(asks, key=lambda m: _ticket_num(m.get("id")) or 0)
    if RE_NOT_DELIVERED.search(str(t.get("result") or "")):
        return ""
    return str(t.get("id"))


def delivered_argument(meta, ticket_of=None):
    """The first ticket that delivered the argument this ticket asks for, so it lands it,
    whatever its wording: a ``research`` or ``prove`` ticket now delivered or closed named
    by the refs or ``waiting_on`` (#92, T-1385 sent to research again after T-1618
    delivered the repair), else its newest argument child, back and not unproved
    (``_child_argument``; its ``parent`` is this ticket: the return leg; T-1494, whose
    child T-1664 came back, was released with ``waiting_on`` emptied and refs naming only
    the verify). A ``research`` ticket relayed to the
    Scientist is an experiment, not an argument. ``ticket_of`` (``ticket_lookup``: id ->
    meta or None, with ``children``; the inbox passes its own board's) replaces the
    workspace board's; a plain callable has no children. '' when none qualifies or the
    board cannot be read."""
    tids = []
    for r in _as_list(meta.get("refs")) + _as_list(meta.get("waiting_on")):
        r = str(r).strip()
        if re.match(r"^T-\d+$", r) and r not in tids:
            tids.append(r)
    own = str(meta.get("id") or "").strip()
    if (tids or own) and ticket_of is None:
        ticket_of = _workspace_tickets()
    for tid in tids:
        try:
            t = ticket_of(tid) or {}
        except Exception:    # a routing table answers even when the board cannot
            continue
        if _is_argument(t):
            return tid
    children = getattr(ticket_of, "children", None)
    if own and children is not None:
        try:
            kids = list(children(own) or ())
        except Exception:
            kids = []
        return _child_argument(kids)
    return ""


def separate_argument(meta, ticket_of=None):
    """The argument child (``research`` or ``prove``, ``parent`` this ticket) still out
    that this ticket does not wait on, or '': the argument is asked separately, so the
    ticket waits on it and never routes to research again (#128: T-1948 filed T-1949,
    which does not block it, and was then routed to research a second time and blocked on
    the human). A child named in ``waiting_on`` or ``blocks`` does not count: that is a
    ticket parked on its argument."""
    own = str(meta.get("id") or "").strip()
    if not own:
        return ""
    if ticket_of is None:
        ticket_of = _workspace_tickets()
    children = getattr(ticket_of, "children", None)
    if children is None:
        return ""
    try:
        kids = list(children(own) or ())
    except Exception:    # a routing table answers even when the board cannot
        return ""
    waits = {_ticket_num(w) for w in _as_list(meta.get("waiting_on"))}
    waits |= {_ticket_num(w) for w in _as_list(meta.get("blocks"))}
    out = [t for t in kids if _asks_argument(t)
           and t.get("status") not in DELIVERED_STATUSES + ("rejected", "cancelled")
           and _ticket_num(t.get("id")) not in waits]
    return str(min(out, key=lambda m: _ticket_num(m.get("id")) or 0).get("id")) if out else ""


def _as_list(v):
    """A field that should be a list, as one: a scalar is one item, None none."""
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return list(v)
    return [v]


def _ticket_num(tid):
    m = re.search(r"\d+", str(tid or ""))
    return int(m.group()) if m else None


class TicketLookup(object):
    """``ticket_of`` for ``delivered_argument``: called with a ticket id, its meta (None when
    it is not on the board), by number as a store finds an issue; ``children(tid)`` the
    metas whose ``parent`` is that ticket. ``metas`` (no argument -> the board's metas) is
    read once, on the first question (``status_lookup``'s reason: a request per ticket on
    a github board)."""

    def __init__(self, metas):
        self._metas = metas
        self._by_num = None
        self._kids = None

    def _load(self):
        if self._by_num is None:
            by_num, kids = {}, {}
            for m in self._metas() or ():
                if not m:
                    continue
                by_num[_ticket_num(m.get("id"))] = m
                p = _ticket_num(m.get("parent"))
                if p is not None:
                    kids.setdefault(p, []).append(m)
            self._by_num, self._kids = by_num, kids

    def __call__(self, tid):
        self._load()
        return self._by_num.get(_ticket_num(tid))

    def metas(self):
        self._load()
        return list(self._by_num.values())

    def children(self, tid):
        self._load()
        return list(self._kids.get(_ticket_num(tid), ()))


def ticket_lookup(store):
    """A ``TicketLookup`` on a board store (one listing)."""
    return TicketLookup(lambda: (m for _ref, m in store.iter_meta() if m))


def _own_ns(instance):
    try:
        import _academy as ac
        return str(((ac.load_workspace() or {}).get("instances") or {})
                   .get(str(instance or ""), {}).get("ns") or "")
    except Exception:
        return ""


def _workspace_tickets():
    """``ticket_lookup`` on the workspace's board; one that knows no ticket when the board
    cannot be opened (a routing table answers even then)."""
    try:
        import _academy as ac
        look = ticket_lookup(ac.open_store(ac.load_workspace()))
        look._load()
        return look
    except Exception:
        return lambda _tid: None


def _registry_status(qid):
    import os
    import sys
    import _academy as ac
    plugin = os.path.join(ac.repo_root(), "academy")
    if plugin not in sys.path:
        sys.path.insert(0, plugin)
    from registry.core import federation, workspace as rws
    ns, _, name = qid.partition(":")
    info = rws.namespaces().get(ns)
    home = info and info.get("home")
    if not home or not os.path.isdir(str(home)):
        return None
    rec = federation.store(ns, home).get(name)
    return rec.status if rec is not None else None


def research_route(why):
    return {"how": "research", "target": "expert",
            "why": "%s: the Researcher proves, the Author only lands. File a `research` "
                   "ticket to the Expert with final_to researcher (check_filed), block "
                   "this one waiting on it, and land what returns" % why}


def decision_ticket(meta, question, options):
    """The ``tickets_create`` fields of the ``decision`` ticket to the human by which a
    writer asks a choice only the human can make (a ``question`` that needs one), then
    blocks ``meta`` waiting on it. The options go in the one-line ask, which is what
    ``decisions.py list`` shows (it builds a ticket's item from the ask, with fixed
    Proceed/Decline options; a block reason is not read)."""
    opts = [" ".join(str(o).split()) for o in options if str(o).strip()]
    if len(opts) < 2:
        raise ValueError("a decision needs at least two options")
    q = " ".join(str(question).split()).rstrip("?.:; ")
    ask = "%s? %s" % (q, "; ".join("(%s) %s" % (chr(97 + i), o) for i, o in enumerate(opts)))
    refs = [str(r) for r in _as_list(meta.get("refs")) if isinstance(r, (str, int))]
    if meta.get("id") and meta["id"] not in refs:
        refs.append(meta["id"])
    out = {"kind": "decision", "from": meta.get("to"), "to": "human",
           "title": "Decide: %s" % q, "ask": ask, "parent": meta.get("id"), "refs": refs,
           "deliverable": "The chosen option, as the ticket result."}
    if meta.get("agenda"):
        out["agenda"] = meta["agenda"]
    return out


def check_filed(meta):
    """Problems with a ticket an Author writer files for a missing argument (empty: it
    passes). The role cut: an argument is asked of the Researcher as ``kind: research``,
    ``to`` the Expert (the Author's only neighbour), ``final_to: researcher``; never a
    self ``write``/``apply`` ticket, never ``prove`` to the Expert."""
    probs = []
    kind = meta.get("kind")
    asks_argument = (kind == "prove" or (kind == "research" and str(
        meta.get("final_to") or "researcher").split("@")[0] != "scientist")
        or (kind in WRITER_KINDS + SELF_KINDS and needs_argument(meta)))
    if not asks_argument:
        return probs
    to = str(meta.get("to") or "")
    if kind in WRITER_KINDS or kind in SELF_KINDS:
        probs.append("a missing argument is not a `%s` ticket: file `research` to the "
                     "Expert with final_to researcher" % kind)
    elif kind != "research":
        probs.append("an argument is asked as kind `research`, not `%s`" % kind)
    if to and not to.startswith("expert@"):
        probs.append("an Author files to the Expert (its only neighbour), not %s" % to)
    if kind == "research" or kind not in WRITER_KINDS + SELF_KINDS:
        ft = str(meta.get("final_to") or "")
        if ft.split("@")[0] != "researcher":
            probs.append("final_to must be researcher (the Researcher proves), not %r"
                         % (ft or None))
    return probs


def _human():
    """The human's name from workspace.json (``human.name``), else 'the human'."""
    try:
        import _academy as ac
        return ac.human_name()
    except Exception:       # a routing table must answer even without a workspace
        return "the human"


def route(meta, ticket_of=None):
    """``{how, target, why}`` for a ticket to the Author. ``ticket_of`` (``ticket_lookup``)
    reads the tickets the refs name; default: the workspace's board.

    A ``question`` / ``other`` the human accepted on /academy:decide (``decision_choice``,
    #86) is not put back to the human: a chosen alternative is a decided edit
    (``decided_edit``), and a plain acceptance keeps its writer, told not to block on the
    human for it again (10 such tickets came straight back as gates, 2026-11-19)."""
    r = _route(meta, ticket_of)
    choice = _chosen(meta)
    if choice and (meta.get("kind") or "other") in TRIAGE_KINDS and r["how"] == "agent":
        r = dict(r, why=r["why"] + "; the human accepted it on /academy:decide (decision_"
                 "choice: %s): do it, and never block on the human or file a decision "
                 "ticket for the same choice" % choice)
    return r


def _route(meta, ticket_of=None):
    meta = dict(meta, refs=[str(r) for r in _as_list(meta.get("refs"))
                            if isinstance(r, (str, int))])
    kind = meta.get("kind") or "other"
    if kind in BELONGS:
        role = BELONGS[kind]
        return {"how": "reject", "target": None,
                "why": "a %s ticket is %s work, not the Author's (the Author only lands); "
                       "reject it, and ask through a `research` ticket to the Expert with "
                       "final_to %s" % (kind, role, role)}
    if kind in AGENDA_KINDS and agenda_pass(meta):
        return {"how": "skill", "target": "author:agenda",
                "why": "an agenda pass: /author:agenda runs in the main session (its gaps "
                       "and vision steps ask %s); deliver this ticket with what it changed"
                       % _human()}
    if kind in TRIAGE_KINDS and decided_edit(meta):
        if needs_argument(meta):
            # T-0368: the decision strengthens a statement; the writer makes the change
            # and files the research ticket for the argument
            return {"how": "agent", "target": "math-writer",
                    "why": "the change is decided (the ask says so) but needs an argument: "
                           "make it in the conjecture colour and file the `research` ticket "
                           "to the Expert with final_to researcher"}
        return {"how": "agent", "target": "math-editor",
                "why": "the edit is already decided (the ask says so): made as an `apply` "
                       "ticket, never sent to research"}
    if kind in ROUTED_WRITER_KINDS and needs_argument(meta):
        tid = delivered_argument(meta, ticket_of)
        src = "" if tid else proved_source(meta)
        if tid or src:
            how, target, _why = KIND_ROUTES[kind]
            said = ("%s delivered it" % tid if tid
                    else "%s is proved in the registry" % src)
            return {"how": how, "target": target,
                    "why": "land the argument: %s, so it exists (the ask's wording is "
                           "not a missing argument)" % said}
        att, held = named_attempt(meta, ticket_of)
        if att:
            how, target, _why = KIND_ROUTES[kind]
            return {"how": how, "target": target,
                    "why": "land the argument: the ask names %s, a complete attempt, so it "
                           "exists (#183; %r is not a missing argument). What the ask wants "
                           "and no attempt proves is a research ticket of its own"
                           % (att, argument_words(meta))}
        sep = separate_argument(meta, ticket_of)
        if sep:
            # the human's ruling (2026-11-27, #128): park the ticket on the argument already
            # asked, never file it again and never launch the writer before it is back
            return {"how": "wait", "target": sep,
                    "why": "the argument is asked in %s, still out: block this ticket waiting "
                           "on it, file nothing new (#128)" % sep}
        return research_route(
            "the ask needs an argument nobody has delivered (it says %r; no delivered research "
            "or prove ticket, no source proved elsewhere%s)" % (
                argument_words(meta), "; " + held if held else ", no complete attempt to land"))
    if kind in KIND_ROUTES:
        how, target, why = KIND_ROUTES[kind]
        return {"how": how, "target": target, "why": why}
    return {"how": "human", "target": "human",
            "why": "no Author route for a %s ticket: ask %s (accept and file a work "
                   "ticket, reject with a reason, forward)" % (kind, _human())}


#: what ``route`` does with a kind it has no entry for (the kinds table's last row)
FALLBACK = ("human", "human", "a `decision` (the human's by definition), or a kind with no "
            "Author route (an Expert's kind sent here): asked, never guessed")


def land_route(kind):
    if kind == "referee":
        return {"how": "skill", "target": "author:notes",
                "why": "land the returned referee packet as tickets"}
    return {"how": "agent", "target": LAND_ROUTES.get(kind, "math-editor"),
            "why": "land the returned %s ticket in the tex" % kind}


# ----------------------------------------------------------------------------
# The documentation tables, generated from the data above
# ----------------------------------------------------------------------------

BLOCKS = ("kinds", "rules", "out", "land")


def agents():
    """Every agent the Author's routes name (a ticket route or a landing)."""
    return sorted({t for _h, t, _w in KIND_ROUTES.values()}
                  | {t for t in LAND_ROUTES.values()} | {"math-editor"})


def render_table(name):
    """The markdown table of block ``name`` (``kinds``, ``out`` or ``land``)."""
    if name == "kinds":
        rows = ["| kind | how | target | why |", "|---|---|---|---|"]
        rows += ["| `%s` | %s | `%s` | %s |" % (k, h, t, w)
                 for k, (h, t, w) in KIND_ROUTES.items()]
        rows.append("| any other kind | %s | `%s` | %s |" % FALLBACK)
    elif name == "rules":
        rows = ["| rule, before the kind | kinds | how | target | why |",
                "|---|---|---|---|---|"]
        rows += ["| %s | %s | %s | %s | %s |" % (rule, kinds, how,
                                                 ("`%s`" % t) if t and t[0] != "(" else (t or "-"),
                                                 why)
                 for rule, kinds, how, t, why in RULES]
    elif name == "out":
        rows = ["| ask | kind | to | final_to |", "|---|---|---|---|"]
        rows += ["| `%s` | `%s` | %s | %s |" % (a, kind, role, ("`%s`" % ft) if ft else "-")
                 for a, (role, kind, ft, _d) in OUT_ROUTES.items()]
    elif name == "land":
        rows = ["| returned kind | how | target |", "|---|---|---|"]
        for kind in sorted(LAND_ROUTES) + ["referee", "(any other)"]:
            r = land_route("other" if kind == "(any other)" else kind)
            rows.append("| `%s` | %s | `%s` |" % (kind, r["how"], r["target"]))
    else:
        raise KeyError(name)
    return "\n".join(rows)


def block_markers(name):
    return "<!-- routes:%s -->" % name, "<!-- /routes:%s -->" % name


def extract_block(text, name):
    """The text between a doc's markers for block ``name`` (stripped), or None."""
    a, b = block_markers(name)
    if a not in text or b not in text:
        return None
    return text.split(a, 1)[1].split(b, 1)[0].strip("\n")


def sync_text(text):
    """``text`` with every marked block regenerated."""
    for name in BLOCKS:
        a, b = block_markers(name)
        if a in text and b in text:
            head, rest = text.split(a, 1)
            tail = rest.split(b, 1)[1]
            text = head + a + "\n" + render_table(name) + "\n" + b + tail
    return text


def main(argv=None):
    import sys
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--tables"]:
        for name in BLOCKS:
            print("%s\n" % render_table(name))
        return 0
    if len(argv) == 2 and argv[0] == "--sync":
        with open(argv[1], encoding="utf-8", newline="") as fh:
            text = fh.read()
        new = sync_text(text)
        if new != text:
            with open(argv[1], "w", encoding="utf-8", newline="") as fh:
                fh.write(new)
        return 0
    if len(argv) == 2 and argv[0] == "--check-filed":
        # the notes workflow (2026-10-31): a JSON list of proposed ticket metas in, one list
        # of check_filed problems per ticket out, in order (empty: the ticket passes)
        import json
        with open(argv[1], encoding="utf-8") as fh:
            metas = json.load(fh)
        print(json.dumps([check_filed(m) for m in metas]))
        return 0
    sys.stderr.write("routes.py: --tables | --sync FILE | --check-filed FILE\n")
    return 2


if __name__ == "__main__":
    import sys
    sys.exit(main())
