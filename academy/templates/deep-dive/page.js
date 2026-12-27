// The deep-dive page's script (references/deep-dive-page.md): the figures, whose code runs
// in a sandboxed frame each (figure.js) and answers with shapes that are checked here; the
// hover definitions, the diagram of dependencies, and links into folds. No library, no
// network.
(function () {
  var NS = "http://www.w3.org/2000/svg", DD = window.DD = {};
  function byId(id) { return document.getElementById(id); }
  function each(list, f) { Array.prototype.forEach.call(list, f); }
  function math(el) { if (window.__typeset) window.__typeset(el); }

  // ---------- a drawing, made from data that is not trusted ----------
  function number(x) { x = +x; if (!isFinite(x)) throw new Error("not a number in the drawing"); return x; }
  function colour(c) {
    c = String(c === undefined || c === null ? "ink" : c).toLowerCase();
    if (c === "ink") return "currentColor";
    if (c === "none") return "none";
    if (c === "muted") return "var(--muted)";
    if (/^[123abc]$/.test(c)) return "var(--fig-" + c + ")";    // 1 2 3, and the fills a b c
    throw new Error("no such colour: " + c.slice(0, 20));
  }
  function look(o) {
    var a = { fill: colour(o.fill), stroke: colour(o.color), "stroke-linejoin": "round", "stroke-linecap": "round" };
    if (o.width !== undefined) a["stroke-width"] = number(o.width);
    if (o.opacity !== undefined) a.opacity = number(o.opacity);
    if (o.dash) {
      if (!/^[\d., ]{1,40}$/.test(String(o.dash))) throw new Error("dash: true, or lengths such as '5 4'");
      a["stroke-dasharray"] = String(o.dash);
    }
    return a;
  }
  function make(tag, attrs, text) {
    var e = document.createElementNS(NS, tag);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    if (text !== undefined) e.textContent = text;
    return e;
  }
  DD.shape = function (op) {
    var o = op[1], a = look(o), e;
    if (op[0] === "path") {
      if (!/^[MLZ\d. -]*$/.test(String(o.d))) throw new Error("not a path");
      a.d = String(o.d);
      return make("path", a);
    }
    if (op[0] === "circle") {
      a.cx = number(o.cx); a.cy = number(o.cy); a.r = number(o.r);
      return make("circle", a);
    }
    if (op[0] === "text") {
      e = make("text", { x: number(o.x), y: number(o.y), "font-size": number(o.size), fill: a.fill,
        "text-anchor": o.anchor === "start" || o.anchor === "end" ? o.anchor : "middle" });
      if (o.bold) e.setAttribute("font-weight", "600");
      each(o.parts, function (p) {
        var t = make("tspan", {}, String(p.s).slice(0, 200));
        if (number(p.dy)) t.setAttribute("dy", number(p.dy).toFixed(2));
        if (p.small) t.setAttribute("font-size", (0.74 * number(o.size)).toFixed(1));
        if (p.it) { t.setAttribute("font-style", "italic"); t.setAttribute("font-family", "Georgia, serif"); }
        e.appendChild(t);
      });
      return e;
    }
    throw new Error("no such shape");
  };

  // ---------- one figure ----------
  var FAILED = "This figure could not be drawn.";
  function value(x) { return x !== "" && isFinite(x) ? +x : x; }
  // the value a slider stands for: v/over, exact when it is no finite decimal
  DD.shown = function (v, over) {
    if (!over || over === 1) return String(v);
    var x = v / over, s = String(+x.toFixed(4));
    return Math.abs(+s - x) < 1e-12 ? s : v + "/" + over;
  };
  DD.figure = function (fig, code, frameSource) {
    var svg = fig.querySelector("svg"), out = fig.querySelector(".out"), v = {}, asked = 0, loads = 0, late;
    function say(s) {
      if (out.getAttribute("data-says") === s) return;
      out.setAttribute("data-says", s);
      out.textContent = s;
      math(out);
    }
    function clear() { while (svg.firstChild) svg.removeChild(svg.firstChild); }
    function fail(why) { clearTimeout(late); clear(); fig.setAttribute("data-error", String(why).slice(0, 300)); say(FAILED); }
    function answer(m) {
      if (!m || m.n !== asked) return;                          // an older drawing
      clearTimeout(late);
      if (m.error !== undefined) return fail(m.error);
      try {
        if (!Array.isArray(m.ops) || m.ops.length > 5000) throw new Error("too many shapes");
        var made = m.ops.map(DD.shape), box = "0 0 " + number(m.w) + " " + number(m.h);
        clear();
        svg.setAttribute("viewBox", box);
        made.forEach(function (e) { svg.appendChild(e); });
      } catch (e) { return fail(e); }
      fig.removeAttribute("data-error");
      say(String(m.says).slice(0, 600));
    }
    var frame = document.createElement("iframe");
    frame.setAttribute("sandbox", "allow-scripts");             // no allow-same-origin: an opaque origin
    frame.setAttribute("aria-hidden", "true");
    frame.setAttribute("tabindex", "-1");
    frame.style.display = "none";
    frame.srcdoc = frameSource;
    function run() {
      asked += 1;
      if (!loads) return;                                       // asked again when it has loaded
      clearTimeout(late);
      late = setTimeout(function () { fail("no answer from the figure's code"); }, 5000);
      frame.contentWindow.postMessage({ v: v, n: asked }, "*");
    }
    window.addEventListener("message", function (e) { if (loads === 1 && e.source === frame.contentWindow) answer(e.data); });
    frame.addEventListener("load", function () {
      loads += 1;
      if (loads > 1) { fail("the figure's code left its frame"); frame.parentNode.removeChild(frame); return; }
      frame.contentWindow.postMessage({ code: code }, "*");
      run();
    });
    fig.setAttribute("data-error", "not drawn");                // until a drawing came
    say("");
    late = setTimeout(function () { fail("the figure's frame did not load"); }, 8000);

    each(fig.querySelectorAll("input[data-name]"), function (i) {
      function read() {
        v[i.dataset.name] = +i.value;
        var s = DD.shown(+i.value, +i.dataset.over);
        i.setAttribute("aria-valuetext", s); i.nextElementSibling.textContent = s;
      }
      read();
      i.addEventListener("input", function () { read(); run(); });
    });
    each(fig.querySelectorAll(".choice"), function (c) {
      var bs = c.querySelectorAll("button");
      each(bs, function (b) {
        if (b.getAttribute("aria-pressed") === "true") v[c.dataset.name] = value(b.dataset.value);
        b.addEventListener("click", function () {
          each(bs, function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
          v[c.dataset.name] = value(b.dataset.value); run();
        });
      });
    });
    each(fig.querySelectorAll(".steps"), function (c) {
      var n = +c.dataset.steps, bs = c.querySelectorAll("button"), at = c.querySelector(".at");
      function show() {
        at.textContent = "Step " + (v[c.dataset.name] + 1) + " of " + n;
        bs[0].disabled = v[c.dataset.name] === 0; bs[1].disabled = v[c.dataset.name] === n - 1;
      }
      v[c.dataset.name] = 0; show();
      each(bs, function (b) { b.addEventListener("click", function () { v[c.dataset.name] += +b.dataset.by; show(); run(); }); });
    });
    document.body.appendChild(frame);
  };
  if (byId("figure-data")) {
    var data = JSON.parse(byId("figure-data").textContent);
    Object.keys(data.draw).forEach(function (k) { DD.figure(byId("p-" + k), data.draw[k], data.frame); });
  }

  // ---------- links into a fold open it ----------
  function reveal(hash) {
    var t = hash && hash.length > 1 && byId(decodeURIComponent(hash.slice(1)));
    if (!t) return;
    for (var e = t; e; e = e.parentElement) if (e.tagName === "DETAILS") e.open = true;
    t.scrollIntoView();
  }
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest('a[href^="#"]');
    if (a) setTimeout(function () { reveal(a.getAttribute("href")); }, 0);
  });
  window.addEventListener("load", function () { reveal(location.hash); });

  // ---------- hover definitions ----------
  var tip = byId("tip"), tipFor = null;
  function hide() { if (tip) tip.hidden = true; tipFor = null; }
  function show(el) {
    var t = byId("gt-" + el.dataset.term), d = byId("gd-" + el.dataset.term);
    if (!tip || !d) return;
    tip.innerHTML = "<b>" + t.innerHTML + "</b><br>" + d.innerHTML;
    tip.hidden = false; tipFor = el;
    var r = el.getBoundingClientRect(), room = document.documentElement.clientWidth;
    tip.style.maxWidth = Math.min(320, room - 24) + "px";
    tip.style.left = Math.max(12, Math.min(r.left, room - tip.offsetWidth - 12)) + window.scrollX + "px";
    tip.style.top = (r.bottom + tip.offsetHeight + 12 > window.innerHeight && r.top > tip.offsetHeight + 12 ?
      r.top - tip.offsetHeight - 6 : r.bottom + 6) + window.scrollY + "px";
  }
  each(document.querySelectorAll(".term"), function (el) {
    el.addEventListener("mouseenter", function () { show(el); });
    el.addEventListener("mouseleave", hide);
    el.addEventListener("focus", function () { show(el); });
    el.addEventListener("blur", hide);
    el.addEventListener("click", function (e) { e.stopPropagation(); show(el); });
  });
  document.addEventListener("click", hide);
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") hide(); });

  // ---------- the diagram of dependencies ----------
  var dep = byId("dependencies");
  if (dep) {
    var nodes = Object.create(null), on = null, line = dep.querySelector(".out");
    each(dep.querySelectorAll(".node"), function (n) {
      nodes[n.dataset.node] = { el: n, uses: n.dataset.uses ? n.dataset.uses.split(" ") : [] };
    });
    var list = function (keys) {                                // links, as elements: no HTML from data
      keys.forEach(function (k, i) {
        var a = document.createElement("a");
        a.setAttribute("href", "#p-" + k); a.textContent = nodes[k].el.dataset.name;
        if (i) line.appendChild(document.createTextNode(", "));
        line.appendChild(a);
      });
    };
    var words = function (s) { line.appendChild(document.createTextNode(s)); };
    var select = function (k) {
      on = on === k ? null : k;
      var all = Object.create(null), stack = on ? nodes[on].uses.slice() : [];
      while (stack.length) { var u = stack.pop(); if (!all[u]) { all[u] = 1; stack = stack.concat(nodes[u].uses); } }
      Object.keys(nodes).forEach(function (x) {
        var c = nodes[x].el.classList, direct = on && nodes[on].uses.indexOf(x) >= 0;
        nodes[x].el.setAttribute("aria-pressed", x === on ? "true" : "false");
        c.toggle("off", !!on && x !== on && !all[x]); c.toggle("direct", !!direct || x === on);
      });
      each(dep.querySelectorAll(".edge"), function (e) {
        var t = e.dataset.to, mine = on && (t === on || all[t]);
        e.classList.toggle("on", !!on && t === on); e.classList.toggle("off", !!on && !mine);
      });
      line.textContent = "";
      if (!on) return;
      var uses = nodes[on].uses, rest = Object.keys(nodes).filter(function (x) { return all[x] && uses.indexOf(x) < 0; });
      list([on]);
      words(uses.length ? " uses " : " uses no other statement");
      list(uses);
      if (rest.length) { words(", and through them "); list(rest); }
      words(".");
    };
    Object.keys(nodes).forEach(function (k) {
      nodes[k].el.addEventListener("click", function () { select(k); });
      nodes[k].el.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); select(k); } });
    });
  }
})();
