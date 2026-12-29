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
from html.parser import HTMLParser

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
        "hero": dict(copy.deepcopy(FIGURE), figure="hero"),
        "sections": [
            {"heading": "Introduction", "blocks": [
                {"text": "The result uses [[#count]]."},
                {"statement": "main", "main": True, "id": "s1:GEO-1", "type": "Theorem",
                 "title": "torsion", "text": "Every point is a torsion point.",
                 "uses": ["base", "count"]}]},
            {"key": "sec-count", "heading": "The count", "outline": "counts the coverings.",
             "blocks": [
                {"idea": "There are finitely many coverings."},
                copy.deepcopy(FIGURE),
                {"statement": "deg", "type": "Definition", "title": "degree",
                 "text": "The *degree* is $d$."},
                {"statement": "base", "id": "paper:lem:base", "type": "Lemma", "title": "base",
                 "text": "It covers.", "quoted": "[[@P|Lemma 3.1]]"},
                {"statement": "count", "part_of": "s1:GEO-1", "step": "step 2", "type": "Lemma",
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

    @staticmethod
    def figure_data(page):
        return json.loads(re.search(r'<script type="application/json" id="figure-data">(.*?)'
                                    r'</script>', page, re.S).group(1))

    def no_homes(self):
        """A workspace of no instance: without one, the machine's own would be read."""
        p = os.path.join(self.dir, "workspace.json")
        write(p, '{"instances": {}}')
        return p

    def subject_is(self, status, **more):
        for s in (self.g["object"], self.g["statements"][0]):
            s.update(status=status, **more)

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
        data = self.figure_data(page)
        self.assertEqual(sorted(data["draw"]), ["grid", "hero", "last"])
        self.assertIn("const pts = [[0,0]];", data["draw"]["grid"])
        self.assertIn('type="range" min="1" max="6"', page)
        self.assertIn('data-value="right"', page)
        self.assertIn("Next", page)
        self.assertNotRegex(page, r"<img|<iframe")

    def test_a_script_cannot_close_its_tag(self):
        self.w["hero"]["draw"] = 'D.text([0,0], "</script><b>");'
        page = self.page()
        self.assertNotIn("</script><b>", page)
        self.assertIn("</script><b>", self.figure_data(page)["draw"]["hero"])

    def test_the_writers_macros_join_the_gathered_ones(self):
        self.g["macros"] = {"\\R": "\\mathbb{R}"}
        self.w["macros"] = {"\\TM": "T_L(X)"}
        self.assertEqual(self.bundle()["macros"], {"\\R": "\\mathbb{R}", "\\TM": "T_L(X)"})
        self.w["macros"] = {"\\R": "R"}                      # the paper's notation wins
        self.assertEqual(self.bundle()["macros"], {"\\R": "\\mathbb{R}"})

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

    def test_the_old_form_renders_as_before(self):
        # its records, reviews and cards are the page; nothing of them is folded away
        self.w = {"sections": [{"heading": "In words", "markdown": "It says so."}]}
        for kind in rp.DEEP_DIVE_KINDS:
            page = rp.render_deep_dive(self.bundle(), kind)
            self.check_contract(page)
            main = page[page.index("<main"):page.index("</main>")]
            self.assertTrue(main.startswith('<main class="page">\n<header class="masthead">'))
            for shown in ("It says so.", "The record's own words", "no card for XYZ",
                          "What this page could not find", "Generated by /academy:deep-dive"):
                self.assertIn(shown, main)
            self.assertEqual(re.findall(r"<details[^>]*>", main), ['<details class="legend">'])
            self.assertNotIn("figure-data", page)
            self.assertNotIn(rp.KATEX_CSS, page)

    def test_heading_levels_are_in_order(self):
        self.w["sections"][0]["blocks"].insert(0, {"text": "### The question\n\nWhich?"})
        self.w["provenance"] = "## How\n\nShortened."
        self.g["cards"] = [{"key": "P", "pinpoint": "Thm1", "text": "# One\n\n#### Two\n\nq"}]
        self.w["sections"].append({"heading": "Details", "appendix": True, "blocks": [
            {"statement": "z", "type": "Lemma", "text": "Z.", "status": "not reviewed"},
            {"proof_of": "z", "text": "Direct."}]})
        levels = [int(x) for x in re.findall(r"<h([1-6])>", self.page())]
        self.assertEqual(levels[0], 1)
        for a, b in zip(levels, levels[1:]):
            self.assertLessEqual(b, a + 1, levels)


NODE = shutil.which("node")


@unittest.skipUnless(NODE, "node is not installed")
class TestDrawing(unittest.TestCase):
    """The arithmetic of the figures' drawing functions (page.js), under a stub page."""

    #: a window whose parent collects what the frame's code sends; made() is the last answer
    FRAME = ("var sent=[],on={};var window={parent:{postMessage:function(m){sent.push(m);}},"
             "addEventListener:function(k,f){on[k]=f;}};"
             "var document={head:{appendChild:function(s){try{(0,eval)(s.textContent.replace("
             "'window.__draw','globalThis.__draw'));window.__draw=globalThis.__draw;}"
             "catch(e){on.error({message:String(e)});}}},createElement:function(){return {};}};")
    ASK = ("on.message({source:window.parent,data:{code:%s}});"
           "on.message({source:window.parent,data:{v:{},n:1}});")
    PAGE = ("function E(t){return {tag:t,a:{},kids:[],setAttribute:function(k,v){this.a[k]=v;},"
            "appendChild:function(c){this.kids.push(c);}};}"
            "var document={getElementById:function(){return null;},addEventListener:function(){},"
            "querySelectorAll:function(){return [];},createElementNS:function(n,t){return E(t);}};"
            "var window={addEventListener:function(){}};var location={hash:''};")

    def node(self, *parts):
        r = subprocess.run([NODE, "-"], input="".join(parts), capture_output=True, text=True,
                           encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def asset(self, name):
        with open(os.path.join(rp.TEMPLATE_DIR, name), encoding="utf-8") as fh:
            return fh.read()

    def draw(self, code):
        """What the page receives of a figure's code."""
        return self.node(self.FRAME, self.asset("figure.js"), self.ASK % json.dumps(code),
                         "console.log(JSON.stringify(sent[0]));")

    def shape(self, op):
        """The element the page makes of one shape, or its refusal."""
        return self.node(self.PAGE, self.asset("page.js"), "var got;try{got=window.DD.shape(%s);}"
                         "catch(e){got=String(e);}console.log(JSON.stringify(got));" % json.dumps(op))

    def test_a_segment_on_the_torus_is_cut_where_it_leaves_the_square(self):
        got = self.draw("D.size(1,1);D.wrap([0.5,0.5],[2,1]);")
        self.assertEqual([o["d"] for _s, o in got["ops"]],
                         ["M0.50 0.50L1.00 0.75", "M0.00 0.75L0.50 1.00",
                          "M0.50 0.00L1.00 0.25", "M0.00 0.25L0.50 0.50"])

    def test_the_plane_has_y_up_and_one_scale(self):
        got = self.draw("D.size(120,1);D.plane(0,2,0,1,{pad:10});D.dot([0,0]);D.dot([2,1]);")
        self.assertEqual([got["w"], got["h"]] + [[o["cx"], o["cy"]] for _s, o in got["ops"]],
                         [120, 70, [10, 60], [110, 10]])

    def test_code_that_fails_or_does_not_parse_is_an_answer(self):
        self.assertIn("not a point", self.draw("D.dot([0,NaN]);")["error"])
        self.assertIn("SyntaxError", self.draw("D.plane(0, 1, 0, 1;")["error"])

    def test_the_page_makes_only_shapes_it_knows(self):
        got = self.shape(["circle", {"cx": 1, "cy": 2, "r": 3, "fill": 1, "onload": "x()",
                                     "href": "javascript:x()"}])
        self.assertEqual(sorted(got["a"]), ["cx", "cy", "fill", "r", "stroke", "stroke-linecap",
                                            "stroke-linejoin"])
        self.assertEqual(got["a"]["fill"], "var(--fig-1)")
        for bad in (["script", {}], ["circle", {"cx": "1);x(", "cy": 0, "r": 1}],
                    ["path", {"d": "M0 0\"/><script>"}], ["path", {"d": "", "fill": "url(//x)"}],
                    ["path", {"d": "M0 0", "dash": "url(x)"}]):
            self.assertIn("Error", self.shape(bad), bad)
        label = self.shape(["text", {"x": 0, "y": 0, "size": 15, "parts": [
            {"s": "<b>x</b>", "dy": 0}]}])
        self.assertEqual(label["kids"][0]["textContent"], "<b>x</b>")

    def test_the_frame_is_sandboxed(self):
        js = self.asset("page.js")
        self.assertEqual(re.findall(r'"sandbox", "([^"]*)"', js), ["allow-scripts"])
        self.assertNotIn("innerHTML = ", js.replace('tip.innerHTML = ', ""))
        self.assertNotRegex(js, r"\beval\b|new Function")

    def test_a_slider_shows_the_value_it_stands_for(self):
        for v, over, want in ((7, 10, "0.7"), (20, 10, "2"), (3, 7, "3/7"), (5, 1, "5"),
                              (0.5, 1, "0.5"), (-3, 4, "-0.75")):
            self.assertEqual(rp.ddp.shown_value(v, over), want)
            self.assertEqual(self.node(self.PAGE, self.asset("page.js"),
                                       "console.log(JSON.stringify(window.DD.shown(%s,%s)));"
                                       % (v, over)), want)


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
        self.w["statements"] = [{"id": "bib:AB12#Thm2.1", "title": "x",
                                 "status": "cited (card verified, match)"}]
        card = "---\nkey: AB12\npinpoint: Theorem 2.1\n%s---\n\n> q\n"
        for fields, words in (
                (None, "published, quote not checked"),            # no card, whatever is said
                ("verdict: match\n", "published"),
                ("verdict: match\nstatus: unverified\n", "published, quote not checked"),
                ("verdict: partial\n", "published, card matches in part"),
                ("verdict: unreachable\n", "published, quote not checked"),
                ("verdict: mismatch\n", "published, card does not match")):
            self.g["cards"] = [{"key": "AB12", "pinpoint": "theorem-2-1", "text": card % fields}] \
                if fields else []
            self.assertEqual(self.problems(), [])
            self.assertIn(">%s</a>" % words, body_of(self.page()), fields)
        self.g["cards"] = [{"key": "AB12", "pinpoint": "thm2.1", "text": card % "verdict: match\n"}]
        self.w["statements"][0]["status"] = "cited (card verified, mismatch: other bound)"
        self.assertIn(">published, card does not match</a>", body_of(self.page()))    # may lower

    def test_every_node_of_the_diagram_says_its_status(self):
        self.g["statements"][3]["status"] = "open"
        self.stmt("count").update(status="not reviewed")
        del self.stmt("count")["part_of"], self.stmt("count")["step"]
        self.subject_is("proved-modulo", modulo=["s1:GEO-2"])
        nodes = dict(re.findall(r'data-node="(\w+)".*?<text class="mark"[^>]*>([^<]*)<',
                                self.page(), re.S))
        self.assertEqual(nodes, {"base": "open", "count": "not reviewed", "main": "inputs open"})
        self.assertEqual(self.page().count('class="node quoted unsettled"'), 1)

    def test_what_stands_under_a_statement_is_named_by_its_status(self):
        for status, word, ends in (("proved", "Proof", True), ("sketch", "Sketch", False),
                                   ("proved-modulo", "Proof from the open inputs", True),
                                   ("open", "Attempt", False), ("conjectured", "Attempt", False),
                                   ("supported", "Attempt", False),
                                   ("proved (stale)", "Proof of the earlier wording", False)):
            self.subject_is(status)
            fold = re.search(r'<details class="proof" id="proof-count"><summary>(.*?)</summary>'
                             r'(.*?)</details>', self.page(), re.S)
            self.assertEqual(fold.group(1), word)
            self.assertEqual("end of proof" in fold.group(2), ends, status)

    def test_the_mark_does_not_depend_on_the_writers_type(self):
        for typ in ("Lemma", "Remark", "Example", "Definition", "Question", "Construction"):
            for status, word in (("open", "open"), ("sketch", "sketch, not proved"),
                                 ("refuted", "false"), ("proved (stale)", "proved, reworded since")):
                self.setUp()
                self.g["statements"][2].update(status=status, kind="claim")
                self.w["sections"][1]["blocks"].append(
                    {"statement": "x", "type": typ, "id": "s1:GEO-3", "text": "T."})
                self.assertIn('href="#prov-x">%s</a>' % word, self.page(), (typ, status))
        self.setUp()
        self.g["statements"][2].update(status="n/a \u2014 definition", kind="definition")
        self.w["sections"][1]["blocks"].append(
            {"statement": "x", "type": "Theorem", "id": "s1:GEO-3", "text": "T.",
             "quoted": "[[@P|Definition 1]]"})
        self.assertTrue(any("'x'" in p and "asserts nothing" in p for p in self.problems()))

    def test_a_step_names_a_step_of_a_recorded_proof(self):
        proof = os.path.join(self.dir, "attempt-1.md")
        write(proof, "## Proof\n\n**<1>2.** Finite.\n\n**Step 12.** Other. **(b)** Last.\n")
        self.g["statements"][0]["proof"] = proof
        s = self.stmt("count")
        for step, ok in (("step 2", True), ("Step 12", True), ("(b)", True), ("<1>2", True),
                         ("step 1", False), ("step 3", False), ("", False)):
            s["step"] = step
            self.assertEqual(self.problems() == [], ok, step)
        s["step"] = "step 2"
        self.assertIn("step 2 of the recorded proof of <code>s1:GEO-1</code> (proved), "
                      "<code>proofs/GEO-1/attempt-1.md</code>", self.page())
        del self.g["statements"][0]["proof"]
        self.assertTrue(any("no recorded proof" in p for p in self.problems()))

    def test_the_main_result_is_the_subject(self):
        self.stmt("base").update(main=True)
        self.assertTrue(any("'base'" in p and "not the subject" in p for p in self.problems()))

    def test_a_subject_stated_by_its_items(self):
        # keeper-grounds (#180): a structured record's statement is its items
        self.subject_is("proved-modulo", modulo=["s1:GEO-2"], items={"C1": "proved", "C2": "open"})
        self.stmt("main")["id"] = "s1:GEO-1#C1"
        self.assertTrue(any("s1:GEO-1#C2" in p for p in self.problems()))
        self.w["sections"][1]["blocks"].append(
            {"statement": "two", "type": "Proposition", "id": "s1:GEO-1#C2", "text": "Second."})
        self.assertEqual(self.problems(), [])
        body = body_of(self.page())
        self.assertIn('href="#prov-main">proved</a>', body)
        self.assertIn('href="#prov-two">open</a>', body)
        self.subject_is("proved (stale)", modulo=[])
        self.assertIn('href="#prov-main">proved, reworded since</a>', body_of(self.page()))
        self.stmt("main")["id"] = "s1:GEO-1#C7"
        self.assertTrue(any("no status" in p for p in self.problems()))


class TestProse(PageCase):
    def said(self, text, where=0):
        self.setUp()
        self.w["sections"][where]["blocks"].append({"text": text})
        return self.problems()

    def test_a_statement_outside_a_statement_block(self):
        for text in ("**Theorem.** All points.", "**Lemma 3** Yes.", "### Main theorem\n\nAll.",
                     "Then **Corollary (easy).** So."):
            self.assertTrue(any("dressed" in p for p in self.said(text)), text)
        for text in ("### Main result\n\nAll.", "The **main** theorem says so.", "**Claims** differ."):
            self.assertEqual(self.said(text), [], text)

    def test_numbers_typed_by_hand(self):
        for text in ("By Theorem 3.2 it holds.", "See Section 4.", "Lemma A gives it.", "Figure 2 shows it."):
            self.assertTrue(any("by hand" in p for p in self.said(text)), text)
        for text in ("By [[@P|Theorem 3.2]] it holds.", "Theorem $A$ is no number.", "A Lemma for 3 points."):
            self.assertEqual(self.said(text), [], text)
        self.setUp()
        self.w["sections"][1]["outline"] = "proves Lemma 2.3."
        self.assertTrue(any("by hand" in p for p in self.problems()))

    def test_we_prove_only_what_is_proved(self):
        self.assertEqual(self.said("We prove that all points are periodic."), [])
        for text in ("We prove it.", "This proves the claim.", "We now prove [[#main]].", "It is proved below."):
            self.w = written()
            self.g = gathered()
            self.subject_is("sketch")
            self.w["sections"][0]["blocks"].append({"text": text})
            self.assertTrue(any("the subject is sketch" in p for p in self.problems()), text)
        for text in ("It is not proved.", "We argue for it.", "The case is proved in [[@P|Lemma 4]]."):
            self.w["sections"][0]["blocks"][-1]["text"] = text
            self.assertEqual(self.problems(), [], text)
        self.subject_is("proved-modulo", modulo=["s1:GEO-2"])
        self.w["sections"][0]["blocks"][-1]["text"] = "Given the helper, we prove it."
        self.assertEqual(self.problems(), [])

    def test_a_title_does_not_say_a_status(self):
        self.stmt("count")["title"] = "finitely many, proved"
        self.assertTrue(any("in its title" in p for p in self.problems()))

    def test_a_command_is_not_redefined_in_the_text(self):
        self.assertTrue(any("redefines" in p for p in self.said("$\\gdef\\in{\\notin}$ x")))


class TestForm(PageCase):
    """Every field the writer gives: a wrong one is named, and no value becomes markup."""

    def fields(self, value, path=()):
        items = value.items() if isinstance(value, dict) else enumerate(value) \
            if isinstance(value, list) else ()
        for k, v in items:
            yield path + (k,), v
            for x in self.fields(v, path + (k,)):
                yield x

    def full(self):
        w = written()
        w["macros"] = {"\\TM": "T"}
        s = w["sections"][1]["blocks"][4]
        s.update(shown="Shorter.", note="A note.", short="many")
        w["sections"][2]["blocks"][2]["shown"] = "Same."
        w["hero"]["controls"][1]["labels"] = ["l", "r"]
        w["hero"]["controls"][0].update(step=1, over=2)
        w["sections"][0]["key"] = "intro"
        w["sections"].append({"heading": "D", "key": "det", "appendix": True, "outline": "is one.",
                              "blocks": [{"text": "T."}]})
        return w

    def put(self, path, value):
        self.w = self.full()
        at = self.w
        for k in path[:-1]:
            at = at[k]
        at[path[-1]] = value

    def test_the_whole_format_passes(self):
        self.w = self.full()
        self.assertEqual(self.problems(), [])

    def test_a_wrong_value_is_refused_by_name(self):
        for path, old in list(self.fields(self.full())):
            for bad in (None, 7, True, "x\ny", [], [1], {}, {"a": 1}, [None], [[1]]):
                self.put(path, bad)
                try:
                    probs = self.problems()
                except rp.ac.AcademyError as e:
                    probs = [str(e)]
                if not probs:
                    self.page()                         # accepted: it must render
                    rp.deep_dive_notes(self.bundle())

    def test_the_message_names_the_field(self):
        for path, bad, where in (
                (("hero", "controls", 0, "range"), [1], "hero.controls[0].range"),
                (("hero", "controls", 0, "range"), [3, 1], "hero.controls[0].range"),
                (("hero", "controls", 0, "value"), 9, "hero.controls[0].value"),
                (("hero", "controls", 1, "choice"), "left", "hero.controls[1].choice"),
                (("hero", "controls", 2, "steps"), "four", "hero.controls[2].steps"),
                (("hero", "controls", 0, "name"), "a b", "hero.controls[0].name"),
                (("sections", 1, "blocks", 4, "uses"), "base", "sections[1].blocks[4].uses"),
                (("sections", 1, "blocks", 4, "type"), "Proved theorem", "sections[1].blocks[4].type"),
                (("sections", 1, "blocks", 4, "statement"), "a b", "sections[1].blocks[4].statement"),
                (("sections", 1, "markdown"), "x", "sections[1].markdown"),
                (("glossary", 0, "key"), 3, "glossary[0].key"),
                (("macros",), {"R": "x"}, "macros['R']")):
            self.put(path, bad)
            self.assertTrue(any(where in p for p in self.problems()), (where, self.problems()))

    def test_no_value_becomes_markup(self):
        bad = "<img src=x onerror=alert(1)>\"' onfocus='alert(2)' x=\"</script><b id=q>"
        for path, old in list(self.fields(self.full())):
            if not isinstance(old, str):
                continue
            self.put(path, bad)
            page = rp.render_deep_dive(self.bundle())         # rendered even when refused
            seen = Tags()
            seen.feed(page)
            self.assertNotIn("img", seen.tags, path)
            self.assertNotIn("q", seen.ids, path)
            self.assertFalse(seen.handlers, (path, seen.handlers))
        self.put(("macros",), {bad: bad})
        seen = Tags()
        seen.feed(rp.render_deep_dive(self.bundle()))
        self.assertNotIn("img", seen.tags)

    def test_a_file_that_is_no_page_is_refused_not_a_traceback(self):
        g, f = os.path.join(self.dir, "g.json"), os.path.join(self.dir, "w.json")
        write(g, json.dumps(self.g))
        for text in ("{", "[]", '"x"', '{"sections": 3}', '{"sections": [{"blocks": [1]}]}',
                     '{"sections": [], "macros": 3}', '{"sections": [], "statements": 3}'):
            write(f, text)
            err = io.StringIO()
            with redirect_stderr(err), redirect_stdout(io.StringIO()):
                rc = rp.main(["--workspace", self.no_homes(), "--deep-dive", f, "--bundle", g, "--check"])
            self.assertEqual(rc, 2, (text, err.getvalue()))


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.ids, self.handlers = set(), set(), []

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        self.ids |= {v for k, v in attrs if k == "id"}
        self.handlers += [k for k, _v in attrs if k.startswith("on")]


class TestReader(PageCase):
    def test_definitions_nodes_and_choices_are_described(self):
        page = self.page()
        self.assertRegex(page, r'data-term="per" aria-describedby="gd-per"')
        self.assertRegex(page, r'role="button" aria-pressed="false" aria-label="Lemma 2\.3, proved"')
        self.assertIn('aria-pressed="true">left<', page)
        with open(os.path.join(rp.TEMPLATE_DIR, "page.css"), encoding="utf-8") as fh:
            self.assertRegex(fh.read(), r"\.node:focus-visible rect \{[^}]*--accent")

    def test_the_page_says_a_mark_grades_the_record(self):
        self.assertIn("a mark grades the record, not the wording here", self.page())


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
        self.assertEqual([p.split(" is ")[0] for p in self.problems()],
                         ["sections[1].blocks[5]", "sections[1].blocks[6]"])

    def test_cli_refuses_and_prints_the_notes(self):
        w, g, out = (os.path.join(self.dir, n) for n in ("w.json", "g.json", "o.html"))
        write(g, json.dumps(self.g))
        self.w["sections"][2]["blocks"] = self.w["sections"][2]["blocks"][2:]
        write(w, json.dumps(self.w))
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            self.assertEqual(rp.main(["--workspace", self.no_homes(), "--deep-dive", w,
                                      "--bundle", g, "--out", out]), 0, err.getvalue())
        self.assertIn("note:", err.getvalue())
        self.stmt("base")["uses"] = ["count"]
        write(w, json.dumps(self.w))
        os.remove(out)
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(rp.main(["--workspace", self.no_homes(), "--deep-dive", w,
                                      "--bundle", g, "--out", out]), 2)
        self.assertIn("forward", err.getvalue())
        self.assertFalse(os.path.exists(out))
        with redirect_stderr(err):                          # its statuses come from the bundle
            self.assertEqual(rp.main(["--workspace", self.no_homes(), "--deep-dive", w, "--out", out]), 2)
        with redirect_stdout(io.StringIO()):                # the gathered bundle alone: fit
            self.assertEqual(rp.main(["--deep-dive", g, "--check"]), 0)
        self.g["statements"][1]["status"] = None
        write(g, json.dumps(self.g))
        with redirect_stderr(err):
            self.assertEqual(rp.main(["--deep-dive", g, "--check"]), 2)
        self.assertIn("s1:GEO-2 has no status", err.getvalue())


class TestTheReferencesExample(unittest.TestCase, PageContract):
    """references/deep-dive-page.md is what the explainer copies from: its example renders."""

    def test_it_passes_every_check(self):
        path = os.path.join(PLUGIN, "references", "deep-dive-page.md")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        page = json.loads(re.search(r"```json\n(.*?)\n```", text, re.S).group(1))
        rec = {"id": "nb:SQ-1", "title": "t", "status": "proved", "proof": "proofs/SQ-1.md"}
        bundle = dict(page, kind="claim", subject="nb:SQ-1", object=rec, statements=[rec])
        self.assertEqual(rp.check_deep_dive(bundle), [])
        self.assertEqual(rp.deep_dive_notes(bundle), [])
        self.check_contract(rp.render_deep_dive(bundle))
        with open(os.path.join(rp.TEMPLATE_DIR, "figure.js"), encoding="utf-8") as fh:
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
        self.stale = []
        self.b = self.gather()

    def gather(self):
        def run(home):
            return subprocess.CompletedProcess([], 0, json.dumps({"items": self.stale}), "")
        return gd.gather("s1:GEO-1", self.ws, stale=run)

    def test_a_reworded_claim_is_not_plain_proved(self):
        self.stale = [{"qid": "s1:GEO-1", "kind": "stale", "pass": "2026-01-01-T-1"},
                      {"qid": "paper:lem:base", "kind": "unreviewed", "pass": ""}]
        b = self.gather()
        self.assertEqual(b["object"]["status"], "proved (stale)")
        self.assertEqual([s["status"] for s in b["statements"] if s["id"] == "paper:lem:base"],
                         ["proved"])
        page = rp.render_deep_dive(dict(b, sections=[{"heading": "I", "blocks": [
            {"statement": "m", "main": True, "type": "Theorem", "id": "s1:GEO-1", "text": "X."}]}]))
        self.assertIn("Claimed theorem A", page)
        self.assertIn(">proved, reworded since</a>", page)

    def test_an_item_that_still_counts_is_not_marked_with_its_record(self):
        """#200: only C2 was reworded; the staleness reader says that C1 stands."""
        p = os.path.join(self.dir, "pa", "claims", "lem__base.md")
        with open(p, encoding="utf-8") as fh:
            text = fh.read()
        write(p, text.replace("status: proved", "status: proved\nitems:\n  C1: [proved]\n  C2: [proved]"))
        index, shown = gd.load_index(self.ws), []
        for standing in (["C1"], []):
            items = [{"qid": "paper:lem:base", "kind": "stale", "pass": "2026-12-01-T-1",
                      "standing": standing}]
            s = gd.stmt(index["paper:lem:base"], "subject", 0)
            b = dict(gd._base_bundle("paper:lem:base", "claim"), object=s, statements=[s])
            gd.mark_stale(b, index, lambda _h, i=items: subprocess.CompletedProcess(
                [], 0, json.dumps({"items": i}), ""))
            b = json.loads(json.dumps(b, default=str))
            s, st = b["statements"][0], rp.ddp.Page(b, {}).statuses
            shown.append((s["status"], s["items"], st["paper:lem:base#C1"], st["paper:lem:base#C2"]))
        old = "proved (stale)"
        self.assertEqual(shown, [(old, {"C1": "proved", "C2": old}, "proved", old),
                                 (old, {"C1": old, "C2": old}, old, old)])

    def test_a_home_that_cannot_be_compared_is_said(self):
        b = gd.gather("s1:GEO-1", self.ws,
                      stale=lambda home: subprocess.CompletedProcess([], 2, "", "no library"))
        self.assertTrue(any("reworded" in n and "could not be checked" in n for n in b["notes"]))

    def test_what_is_missing_is_a_note(self):
        self.assertTrue(any("library is not here" in n for n in self.b["notes"]))
        os.remove(os.path.join(self.dir, "pa", ".build", "main.aux"))
        self.assertTrue(any("no full build" in n for n in self.gather()["notes"]))
        self.ws["instances"]["author@x"]["home"] = os.path.join(self.dir, "gone")
        self.assertTrue(any("author@x" in n and "not here" in n for n in self.gather()["notes"]))

    def test_a_bundle_older_than_the_registry_is_refused(self):
        ids = {"s1:GEO-1", "paper:lem:base"}
        self.assertEqual(gd.changed_since(self.b, self.ws, ids), [])
        p = os.path.join(self.dir, "nb", "claims", "GEO-1.md")
        with open(p, encoding="utf-8") as fh:
            text = fh.read()
        write(p, text.replace("status: proved", "status: open"))
        self.assertIn("open now", gd.changed_since(self.b, self.ws, ids)[0])
        write(p, text.replace("\nX.\n", "\nY.\n"))
        self.assertIn("was reworded", gd.changed_since(self.b, self.ws, ids)[0])
        self.assertEqual(gd.changed_since(self.b, self.ws, {"paper:lem:base"}), [])
        write(p, text.replace("status: proved", "status: proved\nmodulo: [s1:GEO-9]"))
        self.assertIn("open inputs", gd.changed_since(self.b, self.ws, ids)[0])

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
