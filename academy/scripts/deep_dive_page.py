"""deep_dive_page.py -- the paper form of a /academy:deep-dive page (academy #186).

A library of render_packets.py, with no command line. The explainer writes the page as
JSON (the format, with an example: ``references/deep-dive-page.md``): sections made of
blocks (text, idea, figure, statement, proof_of), a glossary and references. This module
numbers the statements, turns references into links, writes the line "Uses" under each
statement and the diagram of dependencies from the one table (each statement's ``uses``),
and puts every id, path and review into the collapsed provenance.

**The rule**: no page shows a statement as better established than the registry says,
whatever the writer's file contains. So the mark, the word before the number, the word for
its proof and the node of the diagram all come from the record's status; the writer gives
only which record a statement is, or that it has none ("not reviewed").

``malformed(bundle)`` names every field that is not of the format (deep_dive_form.py); a
page with one is not read further. ``Page(bundle, statuses, titles)``: ``problems()``
forbid publishing (what a script can decide: a statement without a status, a forward
reference, a promised figure that is not there, ...), ``notes()`` are for the writer.
Bundles with no blocks (the older form, a list of ``{"heading", "markdown"}``) are not
pages: ``is_page`` is False.
"""

import html
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))

import academy_common as ac  # noqa: E402
import deep_dive_form as form  # noqa: E402

#: what the explainer's file may add to the gathered bundle, besides its sections
PAGE_KEYS = ("title", "lead", "hero", "glossary", "references", "provenance")

#: record kinds that assert nothing (their status, if any, says how settled the wording is)
RECORD_SETTINGS = ("definition", "defn", "def", "example", "direction")
#: the only statuses a writer may give, to a statement with no record of its own
UNRECORDED = ("not reviewed",)

#: the mark next to a statement, by status, in a reader's words
WORDS = {"proved": "proved", "proved-modulo": "proved, inputs open",
         "sketch": "sketch, not proved", "conjectured": "conjectured",
         "supported": "computed, not proved", "open": "open", "refuted": "false",
         "refuted-as-stated": "false as stated"}

#: the same in a node of the diagram, where there is no room
SHORT = {"proved, inputs open": "inputs open", "sketch, not proved": "sketch",
         "computed, not proved": "computed only", "published, quote not checked":
         "quote unchecked", "published, card does not match": "card mismatch",
         "published, card matches in part": "match in part",
         "proved, reworded since": "reworded since",
         "inputs open, reworded since": "reworded since"}

RE_REF = re.compile(r"\[\[([^\[\]\s|]+)(?:\|(.+?))?\]\](?!\])", re.S)
RE_BOARD_ID = re.compile(r"\b[TP]-\d{4,}\b")
RE_PROMISE = re.compile(r"\b(?:the|this|next|above|below|previous)\s+"
                        r"(?:figure|picture|diagram)s?\b", re.I)
#: a statement dressed as one of ours, outside a statement block
RE_DRESSED = re.compile(r"(?:\*\*|^\s*#{1,6}\s+)\s*((?:Main\s+[Tt]heorem|Theorem|Lemma|Proposition|"
                        r"Corollary|Conjecture|Claim)\b[^*\n]{0,30})", re.M)
#: a number typed by hand
RE_TYPED = re.compile(r"\b(?:(?:Theorem|Lemma|Proposition|Corollary|Conjecture|Definition|"
                      r"Example|Remark|Section|Figure|Appendix|Thm|Prop|Cor)s?\.?[~\s]+\d+(?:\.\d+)*"
                      r"|(?:Theorem|Lemma|Proposition|Corollary|Conjecture|Appendix)\s+"
                      r"[A-Z](?![\w'-]))")
RE_WE_PROVE = re.compile(r"\b(?:(?:we|this|which|it)\s+(?:(?:now|then|also|can|will|shall|thus|"
                         r"hence|therefore|have|has)\s+)*prove[sdn]?|(?:is|are|was)\s+(?:now\s+)?"
                         r"prove[dn])\b", re.I)
RE_GIVEN = re.compile(r"\b(?:given|modulo|assum\w*|if|conditional\w*)\b", re.I)
#: a status in a title would stand next to the mark
RE_STATUS_WORD = re.compile(r"\b(?:proved|proven|established|verified|published|reviewed|"
                            r"confirmed)\b", re.I)
RE_REDEFINE = re.compile(r"\\(?:gdef|xdef|edef|def|let|global|futurelet|(?:re)?newcommand|"
                         r"providecommand)\b")
#: what the writer may say of a citation (its card is read by script: cite_status)
RE_CITED = re.compile(r"^cited(?: \((?:no card|card (?:un)?verified(?:, [^()<>]{1,120})?)\))?$")


def text_of(value):
    """A text field: a string, or a list of lines."""
    if isinstance(value, (list, tuple)):
        return "\n".join(str(x) for x in value)
    return "" if value is None else str(value)


def _blocks(section):
    b = section.get("blocks") if isinstance(section, dict) else None
    return b if isinstance(b, list) else []


def is_page(bundle):
    """In the paper form: a section with blocks, or a field only that form has."""
    sections = bundle.get("sections")
    return any(bundle.get(k) for k in ("lead", "hero", "glossary", "references")) or (
        isinstance(sections, list) and any(isinstance(s, dict) and "blocks" in s
                                           for s in sections))


def malformed(bundle):
    return form.problems(bundle)


def _esc(s):
    return html.escape(str(s), quote=True)


def _anchor(key):
    return re.sub(r"[^A-Za-z0-9_-]", "-", str(key))


def _status_key(status):
    s = str(status or "").strip().lower()
    return {"established": "proved", "disproved": "refuted", "conjectural": "conjectured",
            "reduced": "proved-modulo"}.get(s, s)


def _is_settled(status):
    s = _status_key(status)
    return s == "proved" or s.startswith("cited")


# ----------------------------------------------------------------------------
# Citations: what a card says of its quote
# ----------------------------------------------------------------------------

def _pin(s):
    """A pinpoint with its first word written out (``Thm1.3`` as ``theorem1.3``), for
    ``ac.card_at``. Only the page does this: the discharge takes the card's own word."""
    s = str(s or "").lower()
    for short, word in (("thm", "theorem"), ("lem", "lemma"), ("prop", "proposition"),
                        ("cor", "corollary"), ("defn", "definition"), ("def", "definition"),
                        ("rmk", "remark"), ("rem", "remark"), ("sec", "section")):
        s = re.sub(r"\b%s(?![a-z])" % short, word, s)
    return s


#: a ``match`` card with an unresolved ``[CHECK]`` (``ac.open_checks``)
OPEN_CHECK = "open [CHECK]"


def cite_status(bid, cards):
    """The status of ``bib:KEY#PIN`` by the bundle's cards: the best card at that pinpoint."""
    key, _, pin = str(bid)[len("bib:"):].partition("#")
    found = []
    for c in cards or []:
        if str(c.get("key")) != key or not pin:
            continue
        m = re.match(r"---\s*\n(.*?)\n---", str(c.get("text") or ""), re.S)
        meta = dict(re.findall(r"^([a-z_]+):[ \t]*(.*)$", m.group(1), re.M)) if m else {}
        if not ac.card_at(_pin(pin), _pin(c.get("pinpoint")), _pin(meta.get("pinpoint"))):
            continue
        verdict = re.split(r"[^a-z/-]", (meta.get("verdict") or "").strip().lower())[0]
        if not verdict:
            continue
        checked = "unverified" if (meta.get("status") or "").strip() == "unverified" else "verified"
        said = {"match": "match", "partial": "partial match"}.get(
            verdict, "mismatch" if verdict == "mismatch" else "no match: " + verdict)
        if verdict == "match" and ac.open_checks(c.get("text")):
            said = OPEN_CHECK                   # no more than the registry counts (#191)
        found.append("cited (card %s, %s)" % (checked, said))
    return max(found, key=cite_rank) if found else "cited (no card)"


def cite_rank(status):
    """2 for a checked quote that matches, 0 for a card that does not, else 1."""
    s = str(status)
    if "mismatch" in s:
        return 0
    return 2 if "card verified, match" in s else 1


def cite_words(status):
    s = str(status)
    if "mismatch" in s:
        return "published, card does not match"
    if "partial" in s:
        return "published, card matches in part"
    if OPEN_CHECK.lower() in s.lower():
        return "published, a [CHECK] of its card is open"
    return "published" if cite_rank(s) == 2 else "published, quote not checked"


class Page(object):
    def __init__(self, bundle, statuses, titles=None):
        self.b = bundle
        self.statuses = dict(statuses or {})
        self.titles = dict(titles or {})
        for s in list(bundle.get("statements") or []) + [bundle.get("object") or {}]:
            items = s.get("items") if isinstance(s.get("items"), dict) else {}
            for k, st in items.items():             # a structured record's items (#180)
                if "(stale)" in str(s.get("status")) and "(stale)" not in str(st) \
                        and k not in (s.get("standing") or ()):
                    st = "%s (stale)" % st
                self.statuses["%s#%s" % (s.get("id"), k)] = st
        self.sections = [s if isinstance(s, dict) else {} for s in bundle.get("sections") or []]
        self.refs = {str(r.get("key")): r for r in bundle.get("references") or []}
        self.terms = {str(t.get("key")): t for t in bundle.get("glossary") or []}
        self.stmts, self.figs, self.secs, self.proofs = {}, {}, {}, {}
        self.order, self.shape = [], []         # statement keys; malformed blocks, doubled keys
        hero = bundle.get("hero")
        if isinstance(hero, dict):
            self._figure(hero, 0)
        self._number()

    # -- numbering ------------------------------------------------------------------

    def _claim_key(self, key, table, item):
        if any(key in t for t in (self.stmts, self.figs, self.secs)):
            self.shape.append("the key %r is used twice" % key)
        table[key] = item

    def _figure(self, block, sec):
        self._claim_key(str(block.get("figure")), self.figs,
                        {"block": block, "n": len(self.figs) + 1, "sec": sec})

    def _number(self):
        pos, main, body, app = 0, 0, 0, 0
        for i, s in enumerate(self.sections):
            if s.get("appendix"):
                app += 1
                s_no, s_word = chr(64 + app), "Appendix"
            else:
                body += 1
                s_no, s_word = str(body), "Section"
            self._claim_key(str(s.get("key") or "section-%d" % (i + 1)), self.secs,
                            {"no": s_no, "word": s_word, "i": i})
            count = 0
            for b in _blocks(s):
                pos += 1
                if not isinstance(b, dict):
                    continue
                if "figure" in b:
                    self._figure(b, i)
                elif "proof_of" in b:
                    if str(b["proof_of"]) in self.proofs:
                        self.shape.append("%r is proved twice (\"proof_of\")" % b["proof_of"])
                    self.proofs[str(b["proof_of"])] = {"pos": pos, "sec": i, "block": b}
                elif "statement" in b:
                    key = str(b["statement"])
                    if b.get("main"):
                        main += 1
                        no = chr(64 + main)
                    else:
                        count += 1
                        no = "%s.%d" % (s_no, count)
                    self._claim_key(key, self.stmts, {"block": b, "no": no, "pos": pos, "sec": i})
                    self.order.append(key)

    def _in_appendix(self, sec):
        return bool(self.sections[sec].get("appendix"))

    def _place(self, key):
        """Where a statement is established: at its proof in the text; a routine proof in
        an appendix may use only what stands before the statement."""
        st, pr = self.stmts[key], self.proofs.get(key)
        if pr and (st["block"].get("main") or not self._in_appendix(pr["sec"])):
            return max(pr["pos"], st["pos"])
        return st["pos"]

    # -- statuses -------------------------------------------------------------------

    def _type(self, key):
        return str(self.stmts[key]["block"].get("type") or "statement").lower()

    def _rid(self, key):
        b = self.stmts[key]["block"]
        return str(b.get("id") or b.get("part_of") or "")

    def _is_setting_record(self, key):
        """Its own record is of a kind that asserts nothing (a definition, an example)."""
        b, rec = self.stmts[key]["block"], self._record(key)
        return bool(b.get("id")) and (
            _status_key(rec.get("status")).startswith("n/a")
            or str(rec.get("kind") or "").strip().lower() in RECORD_SETTINGS)

    def _claims(self, key):
        """Does it assert something? By its record when it has one; the writer's word for it
        counts only for a block with no record that sets up notation or asks."""
        if self._rid(key):
            return not self._is_setting_record(key)
        return self._type(key) not in form.SETTINGS

    def status(self, key):
        """The status shown: the registry's for a record or a step of one; else ``not
        reviewed``, or None for a definition with no record."""
        rid = self._rid(key)
        return self.statuses.get(rid) if rid else UNRECORDED[0] if self._claims(key) else None

    def words(self, key):
        """(the mark's words or None, the css class). Only a definition whose wording is
        settled goes without a mark; the writer's ``type`` changes nothing here."""
        st = _status_key(self.status(key))
        if not self._claims(key):
            if not st or st == "proved" or st.startswith("n/a"):
                return None, ""
            if st in WORDS and not st.startswith("refuted"):
                return st, "open"
        return self._mark_of(st)

    def label(self, key, sep=" "):
        """"Lemma 2.1", escaped; a statement that is not proved is never called a theorem."""
        st, word = _status_key(self.status(key)), self._type(key).capitalize()
        if st.startswith("refuted"):
            word = "Refuted claim"
        elif self._claims(key) and not _is_settled(st):
            if st == "conjectured":
                word = "Conjecture"
            elif self._type(key) in form.CLAIMS and self._type(key) != "conjecture":
                word = "Claimed " + word.lower()
        return _esc(word) + sep + self.stmts[key]["no"]

    def _argument(self, key):
        """(what the text under a statement is called, whether it ends in a proof's mark)."""
        st = _status_key(self.status(key))
        if _is_settled(st):
            return "Proof", True
        return {"proved-modulo": ("Proof from the open inputs", True), "sketch": ("Sketch", False),
                "proved (stale)": ("Proof of the earlier wording", False),
                "proved-modulo (stale)": ("Proof of the earlier wording", False),
                "open": ("Attempt", False), "conjectured": ("Attempt", False),
                "supported": ("Attempt", False), "refuted": ("Failed attempt", False),
                "refuted-as-stated": ("Failed attempt", False)}.get(
                    st, ("Argument, not reviewed", False))

    # -- the checks -----------------------------------------------------------------

    def _texts(self):
        """(section index, position, owner, text) of every prose string of the body; the
        owner is the statement whose text or proof it is, as ("text"|"proof", key). The
        outline is shown in the introduction, whatever section a line of it belongs to."""
        yield 0, 0, None, text_of(self.b.get("lead"))
        if isinstance(self.b.get("hero"), dict):
            yield 0, 0, None, self._figure_text(self.b["hero"])
        for i, s in enumerate(self.sections):
            yield 0, 0, None, text_of(s.get("outline"))
        pos = 0
        for i, s in enumerate(self.sections):
            yield i, pos, None, text_of(s.get("heading"))
            for b in _blocks(s):
                pos += 1
                if not isinstance(b, dict):
                    continue
                if "statement" in b:
                    key = str(b["statement"])
                    yield i, pos, ("text", key), text_of(b.get("text"))
                    yield i, pos, ("proof", key), text_of(b.get("proof"))
                    yield i, pos, None, "\n".join([text_of(b.get("shown"))] + [
                        str(x) for x in b.get("standard") or []])
                elif "proof_of" in b:
                    yield i, pos, ("proof", str(b["proof_of"])), text_of(b.get("text"))
                    yield i, pos, None, text_of(b.get("shown"))
                elif "figure" in b:
                    yield i, pos, None, self._figure_text(b)
                else:
                    yield i, pos, None, "\n".join(text_of(b.get(k)) for k in ("text", "idea"))

    @staticmethod
    def _figure_text(b):
        return "\n".join([text_of(b.get("caption"))] + [
            str(x) for c in b.get("controls") or []
            for x in [c.get("label") or ""] + list(c.get("labels") or [])])

    def _prose_problems(self):
        """Statements that pass by the statement blocks: dressed as one, numbered by hand, or
        "we prove" when the subject is not proved."""
        out, subject = [], self.b.get("object") or {}
        st = _status_key(self.statuses.get(str(subject.get("id"))) or subject.get("status"))
        unproved = bool(subject) and str(self.b.get("kind") or "claim") == "claim" \
            and st != "proved"
        texts = [("title", text_of(self.b.get("title")))]
        texts += [("section %r" % self.sections[sec].get("heading") if self.sections else "page",
                   text) for sec, _p, _o, text in self._texts()]
        for key, f in self.figs.items():
            texts += [("figure %r" % key, text_of(f["block"].get(k))) for k in ("alt", "draw")]
        texts += [("glossary %r" % k, text_of(t.get("text"))) for k, t in self.terms.items()]
        for where, text in texts:
            for m in RE_REDEFINE.finditer(text):
                out.append("%s: %s redefines a command; use \"macros\"" % (where, m.group(0)))
            bare = re.sub(r"\$\$.+?\$\$|\$[^$\n]+?\$", " ", RE_REF.sub(" ", text), flags=re.S)
            for m in RE_DRESSED.finditer(bare):
                out.append("%s: \"%s\" is dressed as a statement; make it a statement block"
                           % (where, m.group(1).strip()))
            for m in RE_TYPED.finditer(bare):
                out.append("%s: \"%s\" is numbered by hand; refer by [[#key]], or cite by "
                           "[[@key|%s]]" % (where, m.group(0), m.group(0)))
            for sentence in re.split(r"(?<=[.?!])\s+", text) if unproved else []:
                m = RE_WE_PROVE.search(sentence)
                other = any(x.group(1)[0] not in "#?" for x in RE_REF.finditer(sentence))
                if m and not other and not (st.startswith("proved-modulo")
                                            and RE_GIVEN.search(sentence)):
                    out.append("%s: \"%s\", but the subject is %s: say what is shown, and from "
                               "what" % (where, m.group(0), st or "of no status"))
        for key in self.order:
            b = self.stmts[key]["block"]
            m = RE_STATUS_WORD.search("%s %s" % (b.get("title") or "", b.get("short") or ""))
            if m:
                out.append("statement %r: \"%s\" in its title; the mark says its status"
                           % (key, m.group(0)))
        return out

    def problems(self):
        out = list(self.shape)
        out += self._statement_problems()
        out += self._reference_problems()
        out += self._figure_problems()
        out += self._prose_problems()
        first_app = next((i for i, s in enumerate(self.sections) if s.get("appendix")), None)
        if first_app is not None and any(not s.get("appendix")
                                         for s in self.sections[first_app:]):
            out.append("an appendix stands before a section of the text; put it last")
        out += self._subject_problems()
        return list(dict.fromkeys(out))

    def _subject_problems(self):
        """The subject is the main result, stated by its record or, for a structured record,
        by every one of its items."""
        out, kind = [], str(self.b.get("kind") or "claim")
        subject = str((self.b.get("object") or {}).get("id") or "")
        mains = [k for k in self.order if self.stmts[k]["block"].get("main")]
        if kind != "claim":
            return ["statement %r is \"main\" and names no record (\"id\")" % k for k in mains
                    if not self.stmts[k]["block"].get("id")]
        if not any(self.stmts[k]["sec"] == 0 for k in mains):
            out.append("the main result is not in the first section (\"main\": true)")
        if not subject:
            return out
        ids = {str(s["block"].get("id")) for s in self.stmts.values()}
        for k in mains:
            if str(self.stmts[k]["block"].get("id") or "").split("#")[0] != subject:
                out.append("statement %r is \"main\" and is not the subject %s (\"id\")"
                           % (k, subject))
        items = sorted(i for i in self.statuses if i.startswith(subject + "#"))
        if subject not in ids:
            left = [i for i in items if i not in ids]
            if not items or len(left) == len(items):
                out.append("the subject %s is stated nowhere on the page (\"id\")" % subject)
            elif left:
                out.append("the subject %s is stated by its items, and %s is not on the page"
                           % (subject, ", ".join(left)))
        return out

    def _step_problem(self, key):
        """Why ``part_of`` does not name a step of a recorded proof, or None."""
        b, rec = self.stmts[key]["block"], self._record(key)
        step = " ".join(str(b.get("step") or "").split())
        if not rec.get("proof"):
            return "%s has no recorded proof, so nothing is a step of it" % b["part_of"]
        if not step:
            return "name the step of the proof (\"step\": \"step 3\")"
        if not os.path.isfile(str(rec["proof"])):
            return None                             # gathered elsewhere: nothing to compare
        with open(str(rec["proof"]), encoding="utf-8", errors="replace") as fh:
            proof = " ".join(re.sub(r"[*_`]", "", fh.read()).split()).lower()
        want = [step.lower()]
        m = re.match(r"^step\s+(?:<1>)?(\d+)$", step, re.I)
        if m:                                       # the step form writes <1>3 for step 3
            want.append("<1>" + m.group(1))
        if any(re.search(r"(?<![\w.])%s(?!\.?\w)" % re.escape(w), proof) for w in want):
            return None
        return "the recorded proof %s has no %r" % (rec.get("proof_file") or rec["proof"], step)

    def _statement_problems(self):
        out = []
        for key in self.order:
            b = self.stmts[key]["block"]
            rid, step, given = b.get("id"), b.get("part_of"), b.get("status")
            name = "statement %r" % key
            if (rid or step) and given:
                out.append("%s: its status is the registry's; remove \"status\"" % name)
            elif rid or step:
                if not self.status(key):
                    out.append("%s: the bundle gives %s no status" % (name, rid or step))
                elif step and self._step_problem(key):
                    out.append("%s: %s" % (name, self._step_problem(key)))
                elif rid and self._is_setting_record(key) and self._type(key) in form.CLAIMS:
                    out.append("%s is typed %s, and its record is a %s, which asserts nothing" % (
                        name, b.get("type"), self._record(key).get("kind") or "definition"))
            elif self._type(key) in form.CLAIMS and not given:
                out.append("%s has no status: name its record (\"id\"), the record whose "
                           "proof it is a step of (\"part_of\"), or say \"not reviewed\"" % name)
            elif given and given not in UNRECORDED:
                out.append("%s has no record, so its only status is \"not reviewed\"" % name)
            proof = b.get("proof") or key in self.proofs
            if b.get("proof") and key in self.proofs:
                out.append("%s is proved twice (\"proof\" and \"proof_of\")" % name)
            if b.get("quoted") and proof:
                out.append("%s is quoted, so it is cited without a proof" % name)
            st = _status_key(self.status(key))
            if proof and st.startswith("refuted"):
                out.append("%s is %s: no proof stands under it; give the counterexample as a "
                           "statement of its own" % (name, st))
            if proof and not self._claims(key):
                out.append("%s asserts nothing by its type or its record, and has a proof" % name)
            if self._claims(key) and self._type(key) in form.CLAIMS and not proof \
                    and not b.get("quoted") and (
                    _is_settled(st) or st in ("proved-modulo", "sketch") + UNRECORDED):
                out.append("%s has neither a proof on the page nor a source (\"quoted\")" % name)
        for key in self.proofs:
            if key not in self.stmts:
                out.append("a proof of %r, which is no statement of the page" % key)
        return out

    def _uses(self, key):
        """(statement keys, citations) of the ``uses`` of a statement."""
        uses = [str(u) for u in self.stmts[key]["block"].get("uses") or []]
        return [u for u in uses if not u.startswith("@")], [u for u in uses if u.startswith("@")]

    def _reference_problems(self):
        out = []
        for key in self.order:
            for u in self._uses(key)[0]:
                if u not in self.stmts:
                    out.append("statement %r uses %r, which is no statement of the page"
                               % (key, u))
                elif self._place(u) >= self._place(key):
                    out.append("statement %r uses %r, which is established only later (a "
                               "forward dependency)" % (key, u))
        extra = [text_of(self.b.get("provenance"))] + [
            text_of(t.get("text")) for t in list(self.terms.values()) + list(self.refs.values())]
        extra += [text_of(self.stmts[k]["block"].get(f)) for k in self.order
                  for f in ("quoted", "note", "title")]
        extra += ["[[%s]]" % u for k in self.order for u in self._uses(k)[1]]
        for text in extra:
            out += self._unknown(text)
        for sec, pos, owner, text in self._texts():
            out += self._unknown(text)
            for m in RE_BOARD_ID.finditer(text):
                out.append("%s in the body: ticket and packet ids go in \"provenance\""
                           % m.group(0))
            for ref in (m.group(1) for m in RE_REF.finditer(text)):
                k = self._stmt_ref(ref)
                if not k or (owner and k == owner[1]):
                    continue
                if owner and owner[0] == "proof" and owner[1] in self.stmts:
                    if self._claims(k) and k not in self._uses(owner[1])[0]:
                        out.append("the proof of %r cites %r, which its \"uses\" does not list"
                                   % (owner[1], k))
                    late = self.stmts[k]["pos"] > self._place(owner[1])
                else:
                    late = sec > 0 and self.stmts[k]["pos"] > pos
                if late:
                    out.append("section %r: a forward reference to %r, which is stated later"
                               % (self.sections[sec].get("heading"), k))
        return out

    def cites(self, bibkey):
        """Does the page cite this source: a reference, or a statement quoted from it?"""
        return str(bibkey) in self.refs or any(
            str(s["block"].get("id") or "").startswith("bib:%s#" % bibkey)
            for s in self.stmts.values())

    def _stmt_ref(self, ref):
        """The statement a ``#key`` or an ``ns:id`` reference names, if it is on the page."""
        if ref.startswith("#"):
            k = ref[1:].split(":")[0]
            return k if k in self.stmts else None
        if ref[0] in "@?":
            return None
        return next((k for k in self.order if self.stmts[k]["block"].get("id") == ref), None)

    def _unknown(self, text):
        out = []
        for m in RE_REF.finditer(text):
            ref = m.group(1)
            if ref.startswith("#"):
                known = any(ref[1:].split(":")[0] in t for t in (self.stmts, self.figs, self.secs))
            elif ref.startswith("@"):
                known = ref[1:] in self.refs
            elif ref.startswith("?"):
                known = ref[1:] in self.terms
            else:
                known = bool(self.statuses.get(ref))
            if not known:
                out.append("[[%s]] names nothing the page or the bundle gives%s" % (
                    ref, "" if ref[0] in "#@?" else " a status"))
        return out

    def _figure_problems(self):
        out = []
        for key, f in self.figs.items():
            for field in ("draw", "alt", "caption"):
                if not text_of(f["block"].get(field)).strip():
                    out.append("figure %r has no \"%s\"" % (key, field))
        drawn = {f["sec"] for f in self.figs.values()}
        promised = {}
        for sec, _pos, _owner, text in self._texts():
            linked = any(m.group(1)[1:] in self.figs for m in RE_REF.finditer(text))
            m = RE_PROMISE.search(text)
            if m and not linked and sec not in drawn:
                promised.setdefault(sec, m.group(0))
        for sec, words in promised.items():
            if sec == 0 and self.nodes():
                continue                            # the diagram of dependencies stands there
            out.append("section %r says %r and has no figure"
                       % (self.sections[sec].get("heading"), words))
        return out

    def notes(self):
        """What the writer should look at again; nothing here forbids publishing."""
        out = []
        for i, s in enumerate(self.sections):
            if i == 0 or s.get("appendix"):
                continue
            seen = set()
            for b in _blocks(s):
                if not isinstance(b, dict):
                    continue
                seen.update(k for k in ("idea", "figure") if k in b)
                if "proof_of" in b or b.get("proof"):
                    out += ["section %r proves something before it gives %s" % (
                        s.get("heading"), w) for k, w in (("idea", "an idea"),
                                                          ("figure", "a figure"))
                            if k not in seen]
                    break
        used = {u for k in self.order for u in self._uses(k)[0]}
        for key in self.order:
            st = self.stmts[key]
            if self._claims(key) and key not in used and not st["block"].get("main") \
                    and st["sec"] > 0 and not self._in_appendix(st["sec"]) \
                    and any(s["block"].get("main") for s in self.stmts.values()):
                out.append("%s (%r) is used by nothing on the page: an appendix, or leave it out"
                           % (self.label(key), key))
        return out

    # -- references in prose ----------------------------------------------------------

    def expand(self, text, keep, inline):
        """``[[#key]]`` ``[[#key:2]]`` ``[[@P|Lemma 4]]`` ``[[?term|words]]`` ``[[ns:id|words]]``
        as links; ``keep`` stashes finished HTML, ``inline`` renders the words."""
        def sub(m):
            ref, words = m.group(1), m.group(2)
            shown = inline(words) if words else None
            if ref.startswith("@"):
                return keep('<a class="cite" href="#ref-%s">[%s%s]</a>' % (
                    _anchor(ref[1:]), _esc(ref[1:]), ", " + shown if shown else ""))
            if ref.startswith("?"):
                t = self.terms.get(ref[1:]) or {}
                return keep('<span class="term" tabindex="0" data-term="%s" '
                            'aria-describedby="gd-%s">%s</span>' % (
                    _anchor(ref[1:]), _anchor(ref[1:]), shown or inline(str(t.get("term") or ref[1:]))))
            key = self._stmt_ref(ref)
            if key or ref.startswith("#"):
                key = key or ref[1:].split(":")[0]
                item = ref.split(":")[1] if ref.startswith("#") and ":" in ref else ""
                return keep('<a href="#p-%s">%s%s</a>' % (
                    _anchor(key), shown or self._name(key), "(%s)" % _esc(item) if item else ""))
            word, cls = self._mark_of(self.statuses.get(ref))
            title = self.titles.get(ref) or ref
            return keep('<span class="rec" title="%s">%s</span> <span class="badge st-%s">%s'
                        '</span>' % (_esc("%s: %s" % (ref, title)), shown or inline(title),
                                     cls, _esc(word)))
        return RE_REF.sub(sub, text)

    @staticmethod
    def _mark_of(status):
        """(words, css class) of any status, the one place where it becomes a reader's word."""
        st = _status_key(status)
        if st.startswith("n/a"):
            return st.split("— ")[-1], "na"
        if st.startswith("cited"):
            return cite_words(st), "cited"
        if st.endswith("(stale)"):
            return ("inputs open, reworded since" if "modulo" in st
                    else "proved, reworded since"), "open"
        cls = {"proved-modulo": "modulo", "conjectured": "conj",
               "refuted-as-stated": "refuted"}.get(st, st if st in WORDS else "open")
        return WORDS.get(st, st or "no status recorded"), cls

    def _name(self, key):
        if key in self.stmts:
            return self.label(key, "&nbsp;")
        if key in self.figs:
            return "Figure&nbsp;%d" % self.figs[key]["n"]
        if key in self.secs:
            return "%s&nbsp;%s" % (self.secs[key]["word"], self.secs[key]["no"])
        return _esc(key)

    # -- HTML -------------------------------------------------------------------------

    def blocks(self, inline, markdown, library=""):
        """The template's values: ``inline(text)`` and ``markdown(text)`` render prose;
        ``library`` is the source of figure.js."""
        self.inline, self.md, self.library = inline, markdown, library
        hero = self.b.get("hero")
        lead = text_of(self.b.get("lead"))
        return {
            "lead": '<div class="lead">%s</div>' % markdown(lead) if lead else "",
            "hero": self._figure_html(hero) if isinstance(hero, dict) else "",
            "sections": "".join(self._section_html(i, s) for i, s in enumerate(self.sections)),
            "references": self._references_html(), "glossary": self._glossary_html(),
            "page_provenance": self._provenance_html(), "script": self._script_html()}

    def _section_html(self, i, s):
        sec = next(v for v in self.secs.values() if v["i"] == i)
        key = next(k for k, v in self.secs.items() if v["i"] == i)
        head = ("Appendix %s. %s" if sec["word"] == "Appendix" else "%s %s") % (
            sec["no"], self.inline(str(s.get("heading") or "")))
        out = ['<section class="part" id="p-%s"><h2>%s</h2>' % (_anchor(key), head)]
        for b in _blocks(s):
            if not isinstance(b, dict):
                continue
            if "idea" in b:
                out.append('<div class="idea"><b>The idea</b>%s</div>' % self.md(
                    text_of(b["idea"])))
            elif "figure" in b:
                out.append(self._figure_html(b))
            elif "statement" in b:
                out.append(self._statement_html(str(b["statement"])))
            elif "proof_of" in b:
                out.append(self._proof_html(b, i))
            elif "text" in b:
                out.append(self.md(text_of(b["text"])))
        if i == 0:
            out += [self._diagram_html(), self._outline_html()]
        out.append("</section>")
        return "".join(out)

    def _outline_html(self):
        rows = []
        for key, v in self.secs.items():
            line = text_of(self.sections[v["i"]].get("outline"))
            if line and v["i"] > 0:
                rows.append('<li><a href="#p-%s">%s</a> %s</li>' % (
                    _anchor(key), self._name(key), self.inline(line)))
        return '<nav aria-label="Outline"><h3>Outline</h3><ul class="outline">%s</ul></nav>' \
            % "".join(rows) if rows else ""

    def _statement_html(self, key):
        b = self.stmts[key]["block"]
        cls = " main" if b.get("main") else " quoted" if b.get("quoted") else ""
        word, wcls = self.words(key)
        mark = '<a class="badge st-%s" href="#prov-%s">%s</a>' % (
            wcls, _anchor(key), _esc(word)) if word else ""
        title = " (%s)" % self.inline(str(b["title"])) if b.get("title") else ""
        out = ['<div class="thm%s" id="p-%s"><div class="thm-h"><span>%s%s</span> %s</div>'
               '<div class="thm-b">%s</div>' % (cls, _anchor(key), self.label(key), title, mark,
                                                self.md(text_of(b.get("text"))))]
        out.append(self._given_html(key))
        out.append(self._uses_html(key))
        out.append("</div>")
        if b.get("proof"):
            word, ends = self._argument(key)
            out.append(self._fold(word, b, "proof", 'id="proof-%s"' % _anchor(key), ends))
        return "".join(out)

    def _given_html(self, key):
        """The open inputs a statement rests on, by its record or the one it is a step of."""
        rec, st = self._record(key), _status_key(self.status(key))
        mod = list(rec.get("modulo") or rec.get("open_inputs") or [])
        if not self._claims(key) or _is_settled(st) or not (mod or st.startswith("proved-modulo")):
            return ""
        names = "; ".join(self.inline("[[%s]]" % m) if self.statuses.get(str(m)) else _esc(m)
                          for m in mod) or "inputs its record does not list"
        whole = " These are the open inputs of the whole proof it is a step of." \
            if self.stmts[key]["block"].get("part_of") else ""
        return '<p class="given">Proved only given: %s.%s</p>' % (names, whole)

    def _uses_html(self, key):
        b, out = self.stmts[key]["block"], []
        if not self._claims(key) and not b.get("uses") and not b.get("quoted"):
            return ""
        if b.get("quoted"):
            out.append("Quoted from %s." % self.inline(text_of(b["quoted"])))
        own, cited = self._uses(key)
        names = ['<a href="#p-%s">%s</a>%s' % (
            _anchor(u), self._name(u), " (%s)" % self.inline(str(self.stmts[u]["block"]["title"]))
            if self.stmts[u]["block"].get("title") else "") for u in own if u in self.stmts]
        names += [self.inline("[[%s]]" % u) for u in cited]
        if names:
            out.append("Uses %s." % ", ".join(names))
        elif not b.get("quoted") and self._claims(key) and (b.get("proof") or key in self.proofs):
            out.append("Uses only the definitions%s." % (
                " and standard facts" if b.get("standard") else ""))
        if b.get("standard"):
            out.append("Standard facts: %s." % "; ".join(
                self.inline(str(x)) for x in b["standard"]))
        pr = self.proofs.get(key)
        if pr and (pr["sec"] != self.stmts[key]["sec"]):
            where = next(k for k, v in self.secs.items() if v["i"] == pr["sec"])
            out.append('<a href="#proof-%s">%s in %s</a>.' % (
                _anchor(key), self._argument(key)[0], self._name(where)))
        return '<p class="uses">%s</p>' % " ".join(out) if out else ""

    def _fold(self, summary, b, field, attrs, ends):
        """A proof, folded; ``shown`` says in a line how it differs from the recorded one."""
        note = '<p class="note">%s</p>' % self.inline(text_of(b["shown"])) if b.get("shown") else ""
        return '<details class="proof" %s><summary>%s</summary>%s%s</details>' % (
            attrs, summary, self._qed(text_of(b.get(field)), ends), note)

    def _qed(self, text, ends):
        """An argument; the end mark only when it is a proof."""
        out = self.md(text)
        if not ends:
            return out
        mark = '<span class="qed" aria-label="end of proof">&#8718;</span>'
        return out[:-4] + " " + mark + "</p>" if out.endswith("</p>") \
            else out + '<p class="qed-line">%s</p>' % mark

    def _proof_html(self, b, sec):
        key = str(b["proof_of"])
        if key not in self.stmts:
            return ""
        st, name, (word, ends) = self.stmts[key], self.label(key), self._argument(key)
        said = "%s of %s" % (word, name) if "," not in word else "%s: %s" % (name, word.lower())
        attrs = 'id="proof-%s"' % _anchor(key)
        if self._in_appendix(sec):
            note = '<p class="note">%s</p>' % self.inline(text_of(b["shown"])) \
                if b.get("shown") else ""
            return ('<div class="proof-open" %s><h3>%s</h3><p class="note"><a href="#p-%s">'
                    'Back to the statement</a></p>%s%s</div>' % (
                        attrs, said, _anchor(key), self._qed(text_of(b.get("text")), ends), note))
        if st["sec"] == sec:
            return self._fold(said, b, "text", attrs, ends)
        return ('<details class="proof"><summary>Statement of %s</summary>%s</details>' % (
            name, self.md(text_of(st["block"].get("text"))))
            + self._fold(said, b, "text", attrs, ends))

    def _figure_html(self, b):
        key = str(b.get("figure"))
        rows = "".join(self._control_html(key, c) for c in b.get("controls") or [])
        # should the script not run, the figure says that it failed
        return ('<figure id="p-%s"><svg viewBox="0 0 340 240" role="img" aria-label="%s"></svg>'
                '%s<div class="out" aria-live="polite">This figure could not be drawn.</div>'
                '<figcaption><b>Figure %d.</b> %s'
                '</figcaption></figure>' % (
                    _anchor(key), _esc(text_of(b.get("alt"))),
                    '<div class="controls">%s</div>' % rows if rows else "",
                    self.figs[key]["n"], self.inline(text_of(b.get("caption")))))

    def _control_html(self, key, c):
        name, label = _esc(c.get("name")), self.inline(str(c.get("label") or ""))
        if c.get("range"):
            lo, hi = c["range"][0], c["range"][1]
            val, over = c.get("value", lo), c.get("over", 1)
            return ('<label class="rng"><span>%s</span> <input type="range" min="%s" max="%s" '
                    'step="%s" value="%s" data-name="%s" data-over="%s"><output>%s</output>'
                    '</label>' % (label, _esc(lo), _esc(hi), _esc(c.get("step", 1)), _esc(val),
                                  name, _esc(over), _esc(shown_value(val, over))))
        if c.get("choice"):
            val = c.get("value", c["choice"][0])
            labels = c.get("labels") or c["choice"]
            return '<span class="choice" data-name="%s" role="group" aria-label="%s">%s%s</span>' % (
                name, _esc(re.sub(r"[$\\]", "", str(c.get("label") or name))), "<span>%s</span> " % label if label else "", "".join(
                    '<button type="button" data-value="%s" aria-pressed="%s">%s</button>' % (
                        _esc(x), "true" if x == val else "false", self.inline(str(t)))
                    for x, t in zip(c["choice"], labels)))
        n = int(c.get("steps") or 1)
        return ('<span class="steps" data-name="%s" data-steps="%d"><button type="button" '
                'data-by="-1">Back</button><button type="button" data-by="1">Next</button> '
                '<span class="at"></span></span>' % (name, n))

    def _references_html(self):
        rows = "".join('<li id="ref-%s">[%s] %s</li>' % (
            _anchor(k), _esc(k), self.inline(text_of(r.get("text")))) for k, r in self.refs.items())
        return '<section class="part"><h2>References</h2><ul class="refs">%s</ul></section>' \
            % rows if rows else ""

    def _glossary_html(self):
        rows = "".join('<dt id="gt-%s">%s</dt><dd id="gd-%s">%s</dd>' % (
            _anchor(k), self.inline(str(t.get("term") or k)), _anchor(k),
            self.inline(text_of(t.get("text")))) for k, t in self.terms.items())
        return '<section class="part"><h2>Glossary</h2><dl class="gloss">%s</dl></section>' \
            % rows if rows else ""

    # -- provenance -------------------------------------------------------------------

    def _record(self, key):
        """The bundle's entry of the record a statement is, or is a step or an item of."""
        rid = self._rid(key)
        for want in (rid, rid.split("#")[0]):
            for s in list(self.b.get("statements") or []) + [self.b.get("object") or {}]:
                if rid and str(s.get("id")) == want:
                    return s
        return {}

    def record_ids(self):
        """The records whose status the page shows: its statements', their open inputs, and
        those its prose links to."""
        out = {self._rid(k).split("#")[0] for k in self.order}
        for k in self.order:
            rec = self._record(k)
            out |= {str(m).split("#")[0] for m in rec.get("modulo") or rec.get("open_inputs") or []}
        for _s, _p, _o, text in self._texts():
            out |= {m.group(1).split("#")[0] for m in RE_REF.finditer(text)
                    if m.group(1)[0] not in "#@?"}
        return out - {""}

    def _provenance_html(self):
        rows = []
        for key in self.order:
            b, rec = self.stmts[key]["block"], self._record(key)
            st = self.status(key)
            if b.get("id"):
                bits = ["<code>%s</code>, %s" % (_esc(b["id"]), _esc(st))]
                bits += ["%s <code>%s</code>" % (w, _esc(rec[f])) for f, w in
                         (("number", "number in the last build"), ("where", "record"),
                          ("proof_file", "proof")) if rec.get(f)]
            elif b.get("part_of"):
                bits = ["%s of the recorded proof of <code>%s</code> (%s), <code>%s</code>; no "
                        "record of its own" % (
                            self.inline(str(b.get("step") or "a step")), _esc(b["part_of"]),
                            _esc(st), _esc(rec.get("proof_file") or "no proof on record"))]
            else:
                bits = ["in no record, not reviewed"]
            if rec.get("id"):
                bits.append('<a href="#s-%s">the record in its own words</a>' % _anchor(rec["id"]))
            note = " " + self.inline(text_of(b["note"])) if b.get("note") else ""
            rows.append('<li id="prov-%s"><b><a href="#p-%s">%s</a></b>: %s.%s</li>' % (
                _anchor(key), _anchor(key), self.label(key), "; ".join(bits), note))
        text = text_of(self.b.get("provenance"))
        return '%s<h3>Statement by statement</h3><ul class="prov">%s</ul>' % (
            self.md(text) if text else "", "".join(rows))

    # -- the diagram of dependencies -----------------------------------------------------

    def nodes(self):
        """{key: [keys it uses]} of the statements that claim something and touch another
        one; empty when that is no picture (fewer than three)."""
        table = {k: [u for u in self._uses(k)[0] if u in self.stmts and self._claims(u)]
                 for k in self.order if self._claims(k)}
        used = {u for us in table.values() for u in us}
        table = {k: us for k, us in table.items() if us or k in used}
        return table if len(table) > 2 else {}

    def _diagram_html(self):
        table = self.nodes()
        if not table:
            return ""
        spots, routes, width, height = layout(table)
        out, drawn = [], set()
        for (a, b), pts in routes.items():
            d = "M%.1f %.1f" % pts[0]
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                mid = (y0 + y1) / 2.0
                d += "C%.1f %.1f %.1f %.1f %.1f %.1f" % (x0, mid, x1, mid, x1, y1)
            out.append('<path class="edge" data-from="%s" data-to="%s" d="%s"/>' % (
                _esc(a), _esc(b), d))
        for key, (x, y) in spots.items():
            st, b = self.stmts[key], self.stmts[key]["block"]
            kind = ("main" if b.get("main") else "quoted" if b.get("quoted") else "later"
                    if key in self.proofs and self._in_appendix(self.proofs[key]["sec"]) else "")
            lines = _wrap(str(b.get("short") or b.get("title") or ""))
            mark = self.words(key)[0] or "definition"
            top = y - BOX_H / 2.0
            text = "".join('<text x="%.1f" y="%.1f">%s</text>' % (x, top + 31 + 12 * i, _esc(w))
                           for i, w in enumerate(lines))
            text += '<text class="mark" x="%.1f" y="%.1f">%s</text>' % (
                x, y + BOX_H / 2.0 - 8, _esc(SHORT.get(mark, mark)))
            name = self.label(key)
            shape = kind + ("" if _is_settled(self.status(key)) else " unsettled")
            inner = '<rect class="inner" x="%.1f" y="%.1f" width="%d" height="%d" rx="3"/>' % (
                x - BOX_W / 2.0 + 3, top + 3, BOX_W - 6, BOX_H - 6) if kind == "later" else ""
            out.append('<g class="node %s" tabindex="0" role="button" aria-pressed="false" '
                       'aria-label="%s, %s" data-node="%s" data-uses="%s" data-name="%s">'
                       '<rect x="%.1f" y="%.1f" width="%d" height="%d" rx="5"/>%s'
                       '<text class="no" x="%.1f" y="%.1f">%s</text>%s</g>' % (
                           shape.strip(), name, _esc(mark), _esc(key), _esc(" ".join(table[key])),
                           name, x - BOX_W / 2.0, top, BOX_W, BOX_H, inner, x, top + 18,
                           st["no"] if not b.get("main") else name if _is_settled(
                               self.status(key)) else "Main result " + st["no"], text))
            drawn.update(["unsettled"] + ([kind] if kind != "main" else [])
                         if "unsettled" in shape else [kind])   # an open main result says so
        kinds = [('', "argued in the text"), ("later", "argued in an appendix"),
                 ("quoted", "quoted"), ("main", "main result"),
                 ("unsettled", "dotted: not established")]
        legend = "".join('<span><i class="lg %s"></i>%s</span>' % k for k in kinds
                         if k[0] in drawn)
        return ('<h3>What rests on what</h3><figure class="deps" id="dependencies"><div class="wide">'
                '<svg viewBox="0 0 %d %d" style="width:%dpx;max-width:max(100%%,%dpx)" role="group" aria-label="Diagram of the '
                'dependencies between the statements">%s</svg></div><div class="out" '
                'aria-live="polite"></div><div class="legend-row">%s</div><figcaption>Each statement '
                'stands below what it uses, with its status. Tap one to see everything it rests on; the line "Uses" '
                'under each statement says the same.</figcaption></figure>' % (
                    width, height, width, int(width * 0.8), "".join(out), legend))

    def _script_html(self):
        """The figures' code, as data: page.js hands it to a sandboxed frame each."""
        if not self.figs:
            return ""
        return '<script type="application/json" id="figure-data">%s</script>' % script_json(
            {"frame": FRAME % self.library, "draw": {
                key: text_of(f["block"].get("draw")) for key, f in self.figs.items()}})


#: the frame a figure's code runs in: an opaque origin (page.js sets the sandbox), and no
#: network of its own
FRAME = ('<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src '
         '\'none\'; script-src \'unsafe-inline\'"><title>figure</title><script>%s</script>')


def script_json(value):
    """JSON that is safe inside a script element."""
    return json.dumps(value).replace("<", "\\u003c").replace(">", "\\u003e").replace(
        "&", "\\u0026")


def shown_value(v, over=1):
    """What a slider shows for ``v``: ``v/over``, exact when it is no finite decimal (the
    same rule as DD.shown in page.js)."""
    if not over or over == 1:
        return str(v)
    s = ("%.4f" % (v / over)).rstrip("0").rstrip(".")
    return s if abs(float(s) - v / over) < 1e-12 else "%s/%s" % (v, over)


# ----------------------------------------------------------------------------
# Layout of the diagram: layers by longest path, long edges routed between the boxes
# ----------------------------------------------------------------------------

BOX_W, BOX_H, GAP_X, GAP_Y, LANE = 106, 70, 11, 32, 8


def _wrap(title, width=17, lines=2):
    """At most two short lines of a title; a title with mathematics is left out (the
    writer gives ``short``)."""
    if "$" in title or not title:
        return []
    out = [""]
    for w in title.split():
        if out[-1] and len(out[-1]) + 1 + len(w) > width:
            out.append("")
        out[-1] = (out[-1] + " " + w).strip()
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1][:width - 1] + "…"
    return out


def layout(table):
    """({key: (x, y)}, {(from, to): [(x, y), ...]}, width, height) for ``{key: uses}``.

    A statement stands below everything it uses. An edge over several layers gets a lane
    of its own in each layer between, so it passes between boxes and never behind one.
    """
    depth = {}

    def level(k, seen=()):
        if k not in depth:
            depth[k] = 1 + max([level(u, seen + (k,)) for u in table.get(k, [])
                                if u not in seen and u != k] or [-1])
        return depth[k]

    for k in table:
        level(k)
    for k in table:                 # an input nothing else pulls up stands just above its use
        below = [depth[x] for x in table if k in table[x]]
        if not table[k] and below:
            depth[k] = min(below) - 1
    layers = [[] for _ in range(max(depth.values()) + 1)]
    for k in table:
        layers[depth[k]].append(k)
    links, chains = [], {}
    for k in table:
        for u in table[k]:
            chain = [u] + [(u, k, d) for d in range(depth[u] + 1, depth[k])] + [k]
            for d, n in zip(range(depth[u] + 1, depth[k]), chain[1:-1]):
                layers[d].append(n)
            links += list(zip(chain, chain[1:]))
            chains[(u, k)] = chain
    for sweep in range(8):
        down = sweep % 2 == 0
        for d in (range(1, len(layers)) if down else range(len(layers) - 2, -1, -1)):
            beside = layers[d + (-1 if down else 1)]
            place = {n: i / max(1.0, len(beside) - 1.0) for i, n in enumerate(beside)}
            pairs = [(b, a) if down else (a, b) for a, b in links]
            near = {n: [place[o] for m, o in pairs if m == n and o in place] for n in layers[d]}
            centre = {n: sum(v) / len(v) if v else 0.5 for n, v in near.items()}
            layers[d].sort(key=centre.get)

    def size(n):
        return LANE if isinstance(n, tuple) else BOX_W

    widths = [sum(size(n) for n in la) + GAP_X * (len(la) - 1) for la in layers]
    width = max(widths) + 12
    spot = {}
    for d, la in enumerate(layers):
        x = (width - widths[d]) / 2.0
        for n in la:
            spot[n] = (x + size(n) / 2.0, 6 + BOX_H / 2.0 + d * (BOX_H + GAP_Y))
            x += size(n) + GAP_X
    routes = {}
    for pair, chain in chains.items():
        pts = [(spot[chain[0]][0], spot[chain[0]][1] + BOX_H / 2.0)]
        for n in chain[1:-1]:
            pts += [(spot[n][0], spot[n][1] - BOX_H / 2.0), (spot[n][0], spot[n][1] + BOX_H / 2.0)]
        pts.append((spot[chain[-1]][0], spot[chain[-1]][1] - BOX_H / 2.0))
        routes[pair] = pts
    return ({k: spot[k] for k in table}, routes, int(width) + 1,
            int(12 + len(layers) * BOX_H + (len(layers) - 1) * GAP_Y))
