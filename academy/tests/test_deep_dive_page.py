"""Tests for deep_dive_page.py: the paper form of a /academy:deep-dive page (#186).

Run from the repo root:  py -m unittest discover academy/tests
"""

import copy
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PLUGIN, "lib"))
sys.path.insert(0, os.path.join(PLUGIN, "scripts"))
sys.path.insert(0, HERE)

import render_packets as rp  # noqa: E402
import gather_deep_dive as gd  # noqa: E402
from test_render import PageContract, write  # noqa: E402

FIGURE = {"figure": "grid", "alt": "A square with a point", "caption": "The torus, marked at $0$.",
          "controls": [{"name": "n", "label": "$n$", "range": [1, 6], "value": 3},
                       {"name": "side", "choice": ["left", "right"]},
                       {"name": "k", "steps": 4}],
          "draw": ["D.plane(0, 1, 0, 1);", "const pts = [[0,0]];",
                   "D.dot(pts[0], {color: 1});", "return `$n=${v.n}$`;"]}


def gathered():
    """What gather_deep_dive.py would hold for the subject s1:GEO-1."""
    return {"schema": 1, "kind": "claim", "subject": "s1:GEO-1", "title": "A long record title",
            "generated": "2026-12-27",
            "object": {"id": "s1:GEO-1", "title": "A long record title", "status": "proved",
                       "statement": "The record's own words.", "role": "subject"},
            "statements": [
                {"id": "s1:GEO-1", "title": "A long record title", "status": "proved",
                 "role": "subject", "statement": "The record's own words.",
                 "proof": "/home/x/proofs/GEO-1/attempt-1.md",
                 "proof_file": "proofs/GEO-1/attempt-1.md"},
                {"id": "s1:GEO-2", "title": "Helper", "status": "sketch", "role": "dependency"},
                {"id": "s1:GEO-3", "title": "Elsewhere", "status": "open", "role": "rests_on"},
                {"id": "paper:lem:base", "title": "Base", "status": "proved", "number": "3.1",
                 "role": "dependency"}],
            "sections": [], "cards": [], "reviews": [
                {"path": "library/reviews/s1/GEO-1/A.md", "text": "CONFIRMED"}],
            "reports": [], "results": [], "notes": ["no card for XYZ"], "macros": {}}


def written():
    """The explainer's file, in the paper form."""
    return {
        "title": "Torsion points", "lead": "We ask which points are [[?per|periodic]].",
        "hero": dict(FIGURE, figure="hero"),
        "sections": [
            {"heading": "Introduction", "blocks": [
                {"text": "The result uses [[#count]]."},
                {"statement": "main", "main": True, "id": "s1:GEO-1", "type": "Theorem",
                 "title": "torsion", "text": "Every point is a torsion point.",
                 "uses": ["base", "count"]}]},
            {"key": "sec-count", "heading": "The count", "outline": "counts the coverings.",
             "blocks": [
                {"idea": "There are finitely many coverings."},
                dict(FIGURE),
                {"statement": "deg", "type": "Definition", "title": "degree",
                 "text": "The *degree* is $d$."},
                {"statement": "base", "id": "paper:lem:base", "type": "Lemma", "title": "base",
                 "text": "It covers.", "quoted": "[[@P|Lemma 3.1]]"},
                {"statement": "count", "part_of": "s1:GEO-1", "type": "Lemma",
                 "title": "finitely many", "text": "There are finitely many.",
                 "uses": ["base"], "standard": ["Mahler's criterion"],
                 "proof": "By [[#base]] and [[#deg]] it does, as the figure shows."}]},
            {"heading": "The proof", "outline": "proves the theorem.", "blocks": [
                {"idea": "Put the two together."}, {"figure": "last", "alt": "a", "caption": "c",
                                                     "draw": "D.dot([0, 0]);"},
                {"proof_of": "main", "text": "Follows from [[#base]] and [[#count]]."}]}],
        "references": [{"key": "P", "text": "Our paper."}],
        "glossary": [{"key": "per", "term": "periodic", "text": "Of finite orbit."}],
        "provenance": "The proof is shortened."}


class PageCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="academy-ddp-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.w = written()
        self.g = gathered()

    def bundle(self):
        p = os.path.join(self.dir, "g.json")
        write(p, json.dumps(self.g))
        return rp.merge_sections(copy.deepcopy(self.w), p)

    def problems(self):
        return rp.check_deep_dive(self.bundle())

    def page(self):
        return rp.render_deep_dive(self.bundle())

    def stmt(self, key):
        for s in self.w["sections"]:
            for b in s["blocks"]:
                if b.get("statement") == key:
                    return b
        raise KeyError(key)


def body_of(page):
    """The page before the fold that holds the provenance."""
    return page[page.index("<main"):page.index('id="provenance"')]


class TestPaperForm(PageCase, PageContract):
    def test_renders_and_keeps_the_page_contract(self):
        self.assertEqual(self.problems(), [])
        for kind in rp.DEEP_DIVE_KINDS:
            with self.subTest(kind=kind):
                page = rp.render_deep_dive(self.bundle(), kind)
                self.check_contract(page)
                self.assertNotRegex(page, r"\{\{[^}$]*\}\}")
                self.assertNotIn("[[#", page)

    def test_mathematics_is_set_in_html_only_when_its_stylesheet_came(self):
        # MathML in Chromium draws no blackboard bold and no long overline; the page he
        # liked (#186) used KaTeX's stylesheet. Without it the page falls back to MathML.
        page = self.page()
        self.assertIn('href="%s"' % rp.KATEX_CSS, page)
        self.assertLess(page.index(rp.KATEX_CSS), page.index("katex.min.js"))
        self.assertIn("katex-mathml", page)                          # the probe
        self.assertIn('"output": "mathml"', page)
        self.assertNotIn(rp.KATEX_CSS, rp.head("Dashboard"))

    def test_the_title_is_the_writers(self):
        self.assertIn("<h1>Torsion points</h1>", self.page())

    def test_statements_are_numbered_and_references_follow(self):
        body = body_of(self.page())
        for want in ("Theorem A (torsion)", "Definition 2.1 (degree)", "Lemma 2.2 (base)",
                     "Lemma 2.3 (finitely many)", "<h2>2 The count</h2>",
                     'href="#p-count">Lemma&nbsp;2.3</a>'):
            self.assertIn(want, body)

    def test_the_uses_line_is_the_table_of_dependencies(self):
        body = body_of(self.page())
        uses = re.findall(r'<p class="uses">(.*?)</p>', body, re.S)
        count = next(u for u in uses if "Mahler" in u)
        self.assertIn("Lemma&nbsp;2.2</a> (base)", count)
        self.assertTrue(any("Quoted from" in u and "[P, Lemma 3.1]" in u for u in uses))
        # the diagram is drawn from the same table
        self.assertIn('data-node="count" data-uses="base"', body)
        self.assertIn('data-node="main" data-uses="base count"', body)
        self.assertNotIn('data-node="deg"', body)            # a definition is no node

    def test_an_outline_from_the_sections(self):
        self.assertRegex(body_of(self.page()), r'href="#p-sec-count">Section&nbsp;2</a> counts')

    def test_figures_are_scripts_with_controls_in_the_page(self):
        page = self.page()
        self.assertEqual(page.count("DD.figure("), 3)
        self.assertIn('type="range" min="1" max="6"', page)
        self.assertIn('data-value="right"', page)
        self.assertIn("Next", page)
        self.assertNotRegex(page, r"<img|<iframe")

    def test_a_script_cannot_close_its_tag(self):
        self.w["hero"]["draw"] = 'D.text([0,0], "</script><b>");'
        self.assertNotIn('"</script><b>', self.page())

    def test_the_writers_macros_join_the_gathered_ones(self):
        self.g["macros"] = {"\\R": "\\mathbb{R}"}
        self.w["macros"] = {"\\TM": "T_L(X)"}
        self.assertEqual(self.bundle()["macros"], {"\\R": "\\mathbb{R}", "\\TM": "T_L(X)"})

    def test_glossary_on_hover_and_references(self):
        page = self.page()
        self.assertIn('data-term="per"', page)
        self.assertIn('id="gd-per"', page)
        self.assertIn('id="ref-P"', page)

    def test_provenance_is_collapsed_and_holds_the_ids(self):
        page = self.page()
        body, prov = body_of(page), page[page.index('id="provenance"'):]
        for metadata in ("s1:GEO-1", "attempt-1.md", "CONFIRMED", "no card for XYZ",
                         "The record's own words"):
            self.assertNotIn(metadata, body.replace('id="p-', ""), metadata)
            self.assertIn(metadata, prov, metadata)
        self.assertIn("The proof is shortened.", prov)
        self.assertNotIn("/home/x", page)
        self.assertNotRegex(page, r'<details[^>]*id="provenance"[^>]*\bopen\b')

    def test_only_the_cards_of_cited_sources_are_reproduced(self):
        self.g["cards"] = [{"key": "AB12", "pinpoint": "Thm1", "text": "the used quote"},
                           {"key": "XY99", "pinpoint": "Thm2", "text": "the other quote"}]
        self.w["references"].append({"key": "AB12", "text": "A. B., 2012."})
        page = self.page()
        self.assertIn("the used quote", page)
        self.assertNotIn("the other quote", page)
        self.assertIn("XY99", page)                         # named, so nothing vanishes

    def test_a_record_that_is_not_on_the_page_keeps_its_mark(self):
        self.w["sections"][0]["blocks"].append({"text": "Compare [[s1:GEO-3|the other case]]."})
        self.assertRegex(body_of(self.page()), r'the other case</span>\s*<span class="badge st-open')

    def test_the_old_form_still_renders(self):
        self.w = {"sections": [{"heading": "In words", "markdown": "It says so."}]}
        page = self.page()
        self.check_contract(page)
        self.assertIn("It says so.", body_of(page))
        self.assertIn("The record's own words", body_of(page))    # the subject's card


NODE = shutil.which("node")


@unittest.skipUnless(NODE, "node is not installed")
class TestDrawing(unittest.TestCase):
    """The arithmetic of the figures' drawing functions (page.js), under a stub page."""

    def run_js(self, code):
        stub = ("var made=[];function E(t){return {tag:t,a:{},kids:[],style:{},"
                "setAttribute:function(k,v){this.a[k]=v;},getAttribute:function(k){return this.a[k];},"
                "appendChild:function(c){this.kids.push(c);made.push(c);},removeChild:function(){},"
                "querySelectorAll:function(){return [];}};}"
                "var svg=E('svg'),out=E('div'),fig=E('figure');"
                "fig.querySelector=function(s){return s==='svg'?svg:out;};"
                "var document={getElementById:function(i){return i==='p-f'?fig:null;},"
                "createElementNS:function(n,t){return E(t);},querySelectorAll:function(){return [];},"
                "addEventListener:function(){}};var window={addEventListener:function(){}};"
                "var location={hash:''};")
        with open(os.path.join(rp.TEMPLATE_DIR, "page.js"), encoding="utf-8") as fh:
            src = stub + fh.read() + ";var DD=window.DD;" + code
        r = subprocess.run([NODE, "-"], input=src, capture_output=True, text=True,
                           encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_a_segment_on_the_torus_is_cut_where_it_leaves_the_square(self):
        got = self.run_js("DD.figure('f',function(D){D.size(1,1);D.wrap([0.5,0.5],[2,1]);});"
                          "console.log(JSON.stringify(made.map(function(e){return e.a.d;})));")
        self.assertEqual(got, ["M0.50 0.50L1.00 0.75", "M0.00 0.75L0.50 1.00",
                               "M0.50 0.00L1.00 0.25", "M0.00 0.25L0.50 0.50"])

    def test_the_plane_has_y_up_and_one_scale(self):
        got = self.run_js("DD.figure('f',function(D){D.size(120,1);D.plane(0,2,0,1,{pad:10});"
                          "D.dot([0,0]);D.dot([2,1]);});console.log(JSON.stringify("
                          "[svg.a.viewBox].concat(made.map(function(e){return [e.a.cx,e.a.cy];}))));")
        self.assertEqual(got, ["0 0 120 70", [10, 60], [110, 10]])

    def test_a_figure_that_fails_says_so(self):
        got = self.run_js("DD.figure('f',function(D){D.dot([0,NaN]);});"
                          "console.log(JSON.stringify([fig.a['data-error'],out.textContent]));")
        self.assertIn("not a point", got[0])
        self.assertEqual(got[1], "This figure could not be drawn.")


class TestStatus(PageCase):
    def test_a_registry_status_is_never_the_writers(self):
        self.stmt("main")["status"] = "proved"
        self.assertTrue(any("main" in p and "registry" in p for p in self.problems()))

    def test_a_statement_with_no_record_needs_a_status(self):
        s = self.stmt("count")
        del s["part_of"]
        self.assertTrue(any("count" in p and "no status" in p for p in self.problems()))
        s["status"] = "proved"
        self.assertTrue(any("count" in p and "not reviewed" in p for p in self.problems()))
        s["status"] = "not reviewed"
        self.assertEqual(self.problems(), [])
        self.assertIn(">not reviewed</a>", self.page())

    def test_a_sketch_is_never_a_theorem(self):
        self.g["object"]["status"] = self.g["statements"][0]["status"] = "sketch"
        body = body_of(self.page())
        self.assertIn("Claimed theorem A (torsion)", body)
        self.assertIn("Claimed lemma 2.3", body)                 # a step of a sketch
        self.assertNotIn(">Theorem", body)
        self.assertNotIn(" Theorem&nbsp;A", body)
        for status, word in (("conjectured", "Conjecture A"), ("refuted", "Refuted claim A"),
                             ("open", "Claimed theorem A"), ("supported", "Claimed theorem A"),
                             ("proved-modulo", "Claimed theorem A")):
            self.g["object"]["status"] = self.g["statements"][0]["status"] = status
            self.assertIn(word, body_of(self.page()), status)

    def test_the_mark_leads_to_the_provenance(self):
        page = self.page()
        self.assertIn('<a class="badge st-proved" href="#prov-main">proved</a>', page)
        self.assertIn('id="prov-main"', page)

    def test_open_inputs_are_named_under_the_statement(self):
        for s in (self.g["object"], self.g["statements"][0]):
            s.update(status="proved-modulo", modulo=["s1:GEO-2"])
        self.assertRegex(body_of(self.page()), r"Proved only given.*?Helper")
        self.g["statements"][0].update(open_inputs=["paper:lem:far"], modulo=[])
        self.g["object"].update(modulo=[])
        self.assertEqual(self.problems(), [])
        self.assertRegex(body_of(self.page()), r"Proved only given.*?paper:lem:far")

    def test_the_mark_of_a_citation_says_whether_it_was_checked(self):
        s = self.stmt("base")
        s["id"] = "bib:AB12#Thm2.1"
        for status, words in (("cited (card verified, match)", ">published<"),
                              ("cited (no card)", ">published, quote not checked<")):
            self.w["statements"] = [{"id": "bib:AB12#Thm2.1", "title": "x", "status": status}]
            self.assertEqual(self.problems(), [])
            self.assertIn(words, body_of(self.page()))


class TestOrder(PageCase):
    def test_a_forward_use_is_refused(self):
        self.stmt("base")["uses"] = ["count"]
        self.assertTrue(any("base" in p and "count" in p and "forward" in p
                            for p in self.problems()))

    def test_a_forward_reference_in_the_text_is_refused_outside_the_introduction(self):
        self.w["sections"][1]["blocks"].insert(0, {"text": "We shall need [[#count]]."})
        self.assertTrue(any("forward" in p for p in self.problems()))

    def test_the_main_theorem_uses_what_stands_before_its_proof(self):
        self.assertEqual(self.problems(), [])
        proof = self.w["sections"].pop(2)
        self.w["sections"].insert(1, proof)
        self.assertTrue(any("main" in p and "forward" in p for p in self.problems()))

    def test_a_proof_in_the_appendix_uses_what_stands_before_its_statement(self):
        s = self.stmt("base")
        del s["quoted"]
        self.w["sections"].append({"heading": "Details", "appendix": True, "blocks": [
            {"proof_of": "base", "text": "By [[#count]]."}]})
        s["uses"] = ["count"]
        self.assertTrue(any("forward" in p for p in self.problems()))
        s["uses"] = []
        self.w["sections"][-1]["blocks"][0]["text"] = "Direct."
        self.assertEqual(self.problems(), [])
        self.assertIn("Proof in Appendix&nbsp;A", self.page())
        self.assertIn("<h2>Appendix A. Details</h2>", self.page())

    def test_a_dependency_used_and_not_stated_is_refused(self):
        self.stmt("count")["uses"] = []
        self.assertTrue(any("count" in p and "does not list" in p for p in self.problems()))

    def test_the_main_result_comes_first(self):
        self.stmt("main")["main"] = False
        self.assertTrue(any("main result" in p for p in self.problems()))

    def test_a_claims_page_states_its_subject_by_its_record(self):
        self.stmt("main").pop("id")
        self.stmt("main")["status"] = "not reviewed"
        self.assertTrue(any("s1:GEO-1" in p and "stated" in p for p in self.problems()))

    def test_an_appendix_stands_last(self):
        self.w["sections"][1]["appendix"] = True
        self.assertTrue(any("appendix" in p for p in self.problems()))

    def test_unknown_and_doubled_keys(self):
        self.w["sections"][0]["blocks"][0]["text"] = "[[#nowhere]] [[@Q|1]] [[?zz]]"
        probs = " ".join(self.problems())
        for k in ("nowhere", "[[@Q", "[[?zz"):
            self.assertIn(k, probs)
        self.w = written()
        self.stmt("deg")["statement"] = "base"
        self.assertTrue(any("twice" in p for p in self.problems()))


class TestFigures(PageCase):
    def test_a_promised_figure_must_be_there(self):
        self.w["sections"][1]["blocks"].pop(1)
        self.assertTrue(any("The count" in p and "figure" in p for p in self.problems()))

    def test_a_figure_is_drawn_described_and_captioned(self):
        for k in ("draw", "alt", "caption"):
            self.w = written()
            del self.w["sections"][1]["blocks"][1][k]
            self.assertTrue(any("grid" in p and k in p for p in self.problems()), k)

    def test_a_step_without_idea_or_figure_is_noted_not_refused(self):
        self.assertEqual(rp.deep_dive_notes(self.bundle()), [])
        self.w["sections"][2]["blocks"] = self.w["sections"][2]["blocks"][2:]
        self.assertEqual(self.problems(), [])
        notes = " ".join(rp.deep_dive_notes(self.bundle()))
        self.assertIn("The proof", notes)
        self.assertIn("idea", notes)
        self.assertIn("figure", notes)


class TestRest(PageCase):
    def test_a_statement_is_proved_or_quoted(self):
        del self.stmt("count")["proof"]
        self.assertTrue(any("count" in p and "neither" in p for p in self.problems()))
        self.w = written()
        self.stmt("base")["proof"] = "Easy."
        self.assertTrue(any("base" in p and "quoted" in p for p in self.problems()))

    def test_no_ticket_or_packet_ids_in_the_body(self):
        self.w["sections"][0]["blocks"][0]["text"] += " Reviewed in T-2795."
        self.assertTrue(any("T-2795" in p for p in self.problems()))
        self.w = written()
        self.w["provenance"] = "Reviewed in T-2795."
        self.assertEqual(self.problems(), [])

    def test_a_malformed_block_is_named_not_a_traceback(self):
        self.w["sections"][1]["blocks"].append({"txt": "x"})
        self.w["sections"][1]["blocks"].append("just words")
        self.assertEqual(len([p for p in self.problems() if "block" in p]), 2)

    def test_cli_refuses_and_prints_the_notes(self):
        w, g, out = (os.path.join(self.dir, n) for n in ("w.json", "g.json", "o.html"))
        write(g, json.dumps(self.g))
        self.w["sections"][2]["blocks"] = self.w["sections"][2]["blocks"][2:]
        write(w, json.dumps(self.w))
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            self.assertEqual(rp.main(["--deep-dive", w, "--bundle", g, "--out", out]), 0)
        self.assertIn("note:", err.getvalue())
        self.stmt("base")["uses"] = ["count"]
        write(w, json.dumps(self.w))
        os.remove(out)
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(rp.main(["--deep-dive", w, "--bundle", g, "--out", out]), 2)
        self.assertIn("forward", err.getvalue())
        self.assertFalse(os.path.exists(out))


class TestTheReferencesExample(unittest.TestCase, PageContract):
    """references/deep-dive-page.md is what the explainer copies from: its example renders."""

    def test_it_passes_every_check(self):
        path = os.path.join(PLUGIN, "references", "deep-dive-page.md")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        page = json.loads(re.search(r"```json\n(.*?)\n```", text, re.S).group(1))
        rec = {"id": "nb:SQ-1", "title": "t", "status": "proved"}
        bundle = dict(page, kind="claim", subject="nb:SQ-1", object=rec, statements=[rec])
        self.assertEqual(rp.check_deep_dive(bundle), [])
        self.assertEqual(rp.deep_dive_notes(bundle), [])
        self.check_contract(rp.render_deep_dive(bundle))
        with open(os.path.join(rp.TEMPLATE_DIR, "page.js"), encoding="utf-8") as fh:
            js = fh.read()
        for name in set(re.findall(r"\bD\.([a-z]+)\(", text)):         # every call exists
            self.assertIn("P.%s = function" % name, js)


REC = "---\nid: %s\ntitle: %s\nkind: claim\nstatus: proved\n%s---\n\n## Statement\n\nX.\n"


class TestGatherForThePage(unittest.TestCase):
    """What the explainer needs besides the records: the proof, its inputs, the numbers of
    the paper, the style sources."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="academy-ddg-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        nb, pa = os.path.join(self.dir, "nb"), os.path.join(self.dir, "pa")
        for home, role, ns in ((nb, "researcher", "s1"), (pa, "author", "paper")):
            write(os.path.join(home, ".claude", "academy.json"), json.dumps(
                {"schema": 1, "role": role, "instance": role + "@x", "ns": ns,
                 "domains": ["d"], "registry": {"root": "claims"}}))
        write(os.path.join(nb, "claims", "GEO-1.md"),
              REC % ("GEO-1", "g", "proof: proofs/GEO-1/attempt-1.md\n"))
        write(os.path.join(nb, "proofs", "GEO-1", "attempt-1.md"),
              "---\nobject: s1:GEO-1\ndependencies: [paper:lem:base, paper:lem:gone]\n---\n\n"
              "In the words of paper:defn:per; see s1:GEO-1, note:x and paper:lem:none.\n")
        write(os.path.join(pa, "claims", "lem__base.md"), REC % ("lem:base", "b", ""))
        write(os.path.join(pa, "claims", "defn__per.md"), (REC % (
            "defn:per", "p", "modulo: [lem:open]\n")).replace("status: proved", "status: proved-modulo"))
        write(os.path.join(pa, ".build", "main.aux"),
              "\\newlabel{lem:base}{{3.1}{57}{}{lem.3.1}{}}\n"
              "\\newlabel{lem:base@cref}{{[lem][1][3]3.1}{[1][56][]57}}\n")
        write(os.path.join(pa, ".claude", "rules", "style.md"), "# Style\n")
        self.ws = {"instances": {
            "researcher@x": {"role": "researcher", "home": nb, "ns": "s1", "domains": ["d"]},
            "author@x": {"role": "author", "home": pa, "ns": "paper", "domains": ["d"]}},
            "board": os.path.join(self.dir, "board")}
        self.b = gd.gather("s1:GEO-1", self.ws)

    def test_the_proof_and_its_declared_inputs(self):
        self.assertTrue(self.b["object"]["proof"].endswith("proofs/GEO-1/attempt-1.md"))
        self.assertTrue(os.path.isfile(self.b["object"]["proof"]))
        base = [s for s in self.b["statements"] if s["id"] == "paper:lem:base"]
        self.assertEqual([s["role"] for s in base], ["dependency"])
        self.assertNotIn("paper:lem:gone", [s["id"] for s in self.b["statements"]])
        self.assertTrue(any("paper:lem:gone" in n for n in self.b["notes"]))
        self.assertEqual(rp.check_deep_dive(self.b), [])

    def test_the_records_the_proof_names_can_be_cited(self):
        named = [s["id"] for s in self.b["statements"] if s["role"] == "named"]
        self.assertEqual(named, ["paper:defn:per"])
        per = next(s for s in self.b["statements"] if s["id"] == "paper:defn:per")
        self.assertNotIn("modulo", per)             # its inputs are not gathered here ...
        self.assertEqual(per["open_inputs"], ["paper:lem:open"])      # ... and still named

    def test_the_number_of_a_statement_of_the_paper(self):
        base = next(s for s in self.b["statements"] if s["id"] == "paper:lem:base")
        self.assertEqual(base["number"], "3.1")
        self.assertRegex(self.b["numbers_from"], r"main\.aux, built \d{4}-\d\d-\d\d")

    def test_the_style_sources(self):
        names = [p.replace("\\", "/") for p in self.b["style"]]
        self.assertTrue(names[0].endswith("references/writing-style.md"))
        self.assertTrue(names[1].endswith("pa/.claude/rules/style.md"))
        self.assertTrue(all(os.path.isfile(p) for p in names))


if __name__ == "__main__":
    unittest.main()
