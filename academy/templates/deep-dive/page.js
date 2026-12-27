// The deep-dive page's script (references/deep-dive-page.md, "Figures"): DD.figure draws
// one figure from its controls' values; below it the hover definitions, the diagram of
// dependencies, and links into folds. No library, no network.
(function () {
  var NS = "http://www.w3.org/2000/svg", DD = window.DD = {};
  function byId(id) { return document.getElementById(id); }
  function each(list, f) { Array.prototype.forEach.call(list, f); }
  function math(el) { if (window.__typeset) window.__typeset(el); }
  function colour(c) {
    if (c === undefined || c === null || c === "ink") return "currentColor";
    if (c === "none") return "none";
    if (c === "muted") return "var(--muted)";
    return "var(--fig-" + String(c).toLowerCase() + ")";       // 1 2 3, and the fills a b c
  }

  // ---------- drawing ----------
  function Draw(svg) { this.svg = svg; this.map = function (p) { return p; }; this.scale = 1; this.size(340, 240); }
  var P = Draw.prototype;
  P.size = function (w, h) { this.w = w; this.h = h; this.svg.setAttribute("viewBox", "0 0 " + w + " " + h); return this; };
  // mathematical coordinates, y up, one scale for both axes. o: pad, and for panels
  // left, top, width (after D.size)
  P.plane = function (x0, x1, y0, y1, o) {
    o = o || {};
    var panel = o.width !== undefined, pad = o.pad === undefined ? 26 : o.pad;
    var W = panel ? o.width : this.w, s = (W - 2 * pad) / (x1 - x0), H = s * (y1 - y0) + 2 * pad;
    var L = o.left || 0, T = o.top || 0;
    if (!panel) this.size(W, H);
    this.scale = s;
    this.map = function (p) { return [L + pad + (p[0] - x0) * s, T + H - pad - (p[1] - y0) * s]; };
    return this;
  };
  P.el = function (tag, attrs, text) {
    var e = document.createElementNS(NS, tag);
    for (var k in attrs) if (attrs[k] !== undefined && attrs[k] !== null) e.setAttribute(k, attrs[k]);
    if (text !== undefined) e.textContent = text;
    this.svg.appendChild(e);
    return e;
  };
  function stroke(o, width) {
    return { fill: o.fill === undefined ? "none" : colour(o.fill), stroke: colour(o.color),
      "stroke-width": o.width || width, "stroke-dasharray": o.dash === true ? "5 4" : o.dash,
      opacity: o.opacity, "stroke-linejoin": "round", "stroke-linecap": "round" };
  }
  function check(p) {
    if (!p || !isFinite(p[0]) || !isFinite(p[1])) throw new Error("not a point: " + JSON.stringify(p));
    return p;
  }
  P.d = function (pts) {
    var m = this.map;
    return "M" + pts.map(function (p) { var q = m(check(p)); return q[0].toFixed(2) + " " + q[1].toFixed(2); }).join("L");
  };
  P.path = function (pts, o) { o = o || {}; return this.el("path", Object.assign(stroke(o, 1.8), { d: this.d(pts) })); };
  P.line = function (p, q, o) { return this.path([p, q], o); };
  P.poly = function (pts, o) { o = o || {}; return this.el("path", Object.assign(stroke(o, 1.6), { d: this.d(pts) + "Z" })); };
  P.circle = function (c, r, o) {                               // r in the plane's units
    var q = this.map(check(c)); o = o || {};
    return this.el("circle", Object.assign(stroke(o, 1.6), { cx: q[0], cy: q[1], r: r * this.scale }));
  };
  P.dot = function (p, o) {                                     // r in pixels
    var q = this.map(check(p)); o = o || {};
    return this.el("circle", { cx: q[0], cy: q[1], r: o.r || 4.5, fill: colour(o.color), opacity: o.opacity });
  };
  P.ring = function (p, o) {
    var q = this.map(check(p)); o = o || {};
    return this.el("circle", Object.assign(stroke(o, 2), { cx: q[0], cy: q[1], r: o.r || 9 }));
  };
  P.arrow = function (p, q, o) {
    o = o || {};
    this.line(p, q, o);
    var a = this.map(p), b = this.map(q), t = Math.atan2(b[1] - a[1], b[0] - a[0]), h = 9;
    return this.el("path", { fill: colour(o.color), opacity: o.opacity, d: "M" + b[0] + " " + b[1] +
      "L" + (b[0] - h * Math.cos(t - 0.4)) + " " + (b[1] - h * Math.sin(t - 0.4)) +
      "L" + (b[0] - h * Math.cos(t + 0.4)) + " " + (b[1] - h * Math.sin(t + 0.4)) + "Z" });
  };
  // a label near p: _{..} and ^{..} are sub- and superscripts, *..* is italic.
  // o: dx, dy (pixels), anchor, size, color, bold
  P.text = function (p, s, o) {
    o = o || {};
    var q = this.map(check(p)), f = o.size || 15, off = 0;
    var e = this.el("text", { x: q[0] + (o.dx || 0), y: q[1] + (o.dy === undefined ? 5 : o.dy), "font-size": f,
      "text-anchor": o.anchor || "middle", fill: colour(o.color), "font-weight": o.bold ? 600 : undefined });
    String(s).split(/([_^]\{[^}]*\}|\*[^*]+\*)/).forEach(function (part) {
      if (!part) return;
      var m = part.match(/^([_^])\{(.*)\}$/), it = /\*/.test(part), want = m ? (m[1] === "_" ? 0.28 : -0.38) * f : 0;
      var t = document.createElementNS(NS, "tspan");
      if (want !== off) t.setAttribute("dy", (want - off).toFixed(2));
      if (m) t.setAttribute("font-size", (0.74 * f).toFixed(1));
      if (it) { t.setAttribute("font-style", "italic"); t.setAttribute("font-family", "Georgia, serif"); }
      t.textContent = (m ? m[2] : part).replace(/\*/g, "");
      off = want;
      e.appendChild(t);
    });
    return e;
  };
  // the straight segment from p with holonomy h on the torus R^2/Z^2, cut where it leaves
  // the unit square (the cuts are computed, not sampled)
  P.wrap = function (p, h, o) {
    var ts = [0, 1], self = this;
    [0, 1].forEach(function (i) {
      if (!h[i]) return;
      var a = Math.min(p[i], p[i] + h[i]), b = Math.max(p[i], p[i] + h[i]);
      for (var n = Math.ceil(a); n <= b; n++) { var t = (n - p[i]) / h[i]; if (t > 1e-9 && t < 1 - 1e-9) ts.push(t); }
    });
    ts.sort(function (x, y) { return x - y; });
    for (var k = 0; k + 1 < ts.length; k++) {
      if (ts[k + 1] - ts[k] < 1e-9) continue;
      var mid = (ts[k] + ts[k + 1]) / 2, c = [Math.floor(p[0] + mid * h[0]), Math.floor(p[1] + mid * h[1])];
      self.line([p[0] + ts[k] * h[0] - c[0], p[1] + ts[k] * h[1] - c[1]],
                [p[0] + ts[k + 1] * h[0] - c[0], p[1] + ts[k + 1] * h[1] - c[1]], o);
    }
  };
  // numbers
  P.gcd = function (a, b) { a = Math.abs(a); b = Math.abs(b); while (b) { var t = a % b; a = b; b = t; } return a; };
  P.mod = function (a, n) { return ((a % n) + n) % n; };
  P.frac = function (x) { return x - Math.floor(x); };
  P.tex = function (p, q) {                                     // p/q reduced, for $...$
    var g = this.gcd(p, q) || 1, s = p * q < 0 ? "-" : ""; p = Math.abs(p / g); q = Math.abs(q / g);
    return q === 1 ? s + p : s + "\\tfrac{" + p + "}{" + q + "}";
  };

  // ---------- one figure ----------
  function value(x) { return x !== "" && isFinite(x) ? +x : x; }
  DD.figure = function (key, draw) {
    var fig = byId("p-" + key), svg = fig.querySelector("svg"), out = fig.querySelector(".out"), v = {};
    function run() {
      while (svg.firstChild) svg.removeChild(svg.firstChild);
      var says;
      try { says = draw(new Draw(svg), v); }
      catch (e) { fig.setAttribute("data-error", String(e)); says = "This figure could not be drawn."; }
      says = says === undefined ? "" : String(says);
      if (out.getAttribute("data-says") === says) return;
      out.setAttribute("data-says", says);
      out.textContent = says;
      math(out);
    }
    each(fig.querySelectorAll("input[data-name]"), function (i) {
      v[i.dataset.name] = +i.value;
      i.addEventListener("input", function () { v[i.dataset.name] = +i.value; i.nextElementSibling.textContent = i.value; run(); });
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
    run();
  };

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
    var nodes = {}, on = null, line = dep.querySelector(".out");
    each(dep.querySelectorAll(".node"), function (n) {
      nodes[n.dataset.node] = { el: n, uses: n.dataset.uses ? n.dataset.uses.split(" ") : [] };
    });
    var link = function (k) { return '<a href="#p-' + k.replace(/[^A-Za-z0-9_-]/g, "-") + '">' + nodes[k].el.dataset.name + "</a>"; };
    var select = function (k) {
      on = on === k ? null : k;
      var all = {}, stack = on ? nodes[on].uses.slice() : [];
      while (stack.length) { var u = stack.pop(); if (!all[u]) { all[u] = 1; stack = stack.concat(nodes[u].uses); } }
      Object.keys(nodes).forEach(function (x) {
        var c = nodes[x].el.classList, direct = on && nodes[on].uses.indexOf(x) >= 0;
        c.toggle("off", !!on && x !== on && !all[x]); c.toggle("direct", !!direct || x === on);
      });
      each(dep.querySelectorAll(".edge"), function (e) {
        var t = e.dataset.to, mine = on && (t === on || all[t]);
        e.classList.toggle("on", !!on && t === on); e.classList.toggle("off", !!on && !mine);
      });
      if (!on) { line.textContent = ""; return; }
      var rest = Object.keys(nodes).filter(function (x) { return all[x] && nodes[on].uses.indexOf(x) < 0; });
      line.innerHTML = link(on) + (nodes[on].uses.length ? " uses " + nodes[on].uses.map(link).join(", ") : " uses no other statement") +
        (rest.length ? ", and through them " + rest.map(link).join(", ") : "") + ".";
    };
    Object.keys(nodes).forEach(function (k) {
      nodes[k].el.addEventListener("click", function () { select(k); });
      nodes[k].el.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); select(k); } });
    });
  }
})();
