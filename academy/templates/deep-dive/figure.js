// The drawing library of a deep-dive figure (references/deep-dive-page.md, "Figures").
// It runs, with the figure's code, inside a sandboxed frame of an opaque origin: neither
// can reach the page. A drawing is a list of shapes, sent to the page as data; page.js
// checks every value and makes the SVG. In: {code} once, then {v, n}. Out: {n, w, h, ops,
// says} or {n, error}.
(function () {
  function Draw() { this.ops = []; this.map = function (p) { return p; }; this.scale = 1; this.size(340, 240); }
  var P = Draw.prototype;
  P.size = function (w, h) { this.w = w; this.h = h; return this; };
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
  function check(p) {
    if (!p || !isFinite(p[0]) || !isFinite(p[1])) throw new Error("not a point: " + JSON.stringify(p));
    return p;
  }
  function look(o, width) {
    return { fill: o.fill === undefined ? "none" : o.fill, color: o.color === undefined ? "ink" : o.color,
      width: o.width || width, dash: o.dash === true ? "5 4" : o.dash, opacity: o.opacity };
  }
  P.put = function (shape, a, o) { this.ops.push([shape, Object.assign(a, o)]); };
  P.d = function (pts) {
    var m = this.map;
    return "M" + pts.map(function (p) { var q = m(check(p)); return q[0].toFixed(2) + " " + q[1].toFixed(2); }).join("L");
  };
  P.path = function (pts, o) { this.put("path", { d: this.d(pts) }, look(o || {}, 1.8)); };
  P.line = function (p, q, o) { this.path([p, q], o); };
  P.poly = function (pts, o) { this.put("path", { d: this.d(pts) + "Z" }, look(o || {}, 1.6)); };
  P.circle = function (c, r, o) {                               // r in the plane's units
    var q = this.map(check(c));
    this.put("circle", { cx: q[0], cy: q[1], r: r * this.scale }, look(o || {}, 1.6));
  };
  P.dot = function (p, o) {                                     // r in pixels
    var q = this.map(check(p)); o = o || {};
    this.put("circle", { cx: q[0], cy: q[1], r: o.r || 4.5 },
             { fill: o.color === undefined ? "ink" : o.color, color: "none", opacity: o.opacity });
  };
  P.ring = function (p, o) {
    var q = this.map(check(p)); o = o || {};
    this.put("circle", { cx: q[0], cy: q[1], r: o.r || 9 }, look(o, 2));
  };
  P.arrow = function (p, q, o) {
    o = o || {};
    this.line(p, q, o);
    var a = this.map(p), b = this.map(q), t = Math.atan2(b[1] - a[1], b[0] - a[0]);
    var side = function (u) { return "L" + (b[0] - 9 * Math.cos(t + u)).toFixed(2) + " " + (b[1] - 9 * Math.sin(t + u)).toFixed(2); };
    this.put("path", { d: "M" + b[0].toFixed(2) + " " + b[1].toFixed(2) + side(-0.4) + side(0.4) + "Z" },
             { fill: o.color === undefined ? "ink" : o.color, color: "none", opacity: o.opacity });
  };
  // a label near p: _{..} and ^{..} are sub- and superscripts, *..* is italic.
  // o: dx, dy (pixels), anchor, size, color, bold
  P.text = function (p, s, o) {
    o = o || {};
    var q = this.map(check(p)), f = o.size || 15, off = 0, parts = [];
    String(s).split(/([_^]\{[^}]*\}|\*[^*]+\*)/).forEach(function (part) {
      if (!part) return;
      var m = part.match(/^([_^])\{(.*)\}$/), want = m ? (m[1] === "_" ? 0.28 : -0.38) * f : 0;
      parts.push({ s: (m ? m[2] : part).replace(/\*/g, ""), dy: want - off, small: !!m, it: /\*/.test(part) });
      off = want;
    });
    this.put("text", { x: q[0] + (o.dx || 0), y: q[1] + (o.dy === undefined ? 5 : o.dy), size: f, parts: parts },
             { fill: o.color === undefined ? "ink" : o.color, color: "none", anchor: o.anchor || "middle", bold: !!o.bold });
  };
  // the straight segment from p with holonomy h on the torus R^2/Z^2, cut where it leaves
  // the unit square (the cuts are computed, not sampled)
  P.wrap = function (p, h, o) {
    var ts = [0, 1];
    [0, 1].forEach(function (i) {
      if (!h[i]) return;
      var a = Math.min(p[i], p[i] + h[i]), b = Math.max(p[i], p[i] + h[i]);
      for (var n = Math.ceil(a); n <= b; n++) { var t = (n - p[i]) / h[i]; if (t > 1e-9 && t < 1 - 1e-9) ts.push(t); }
    });
    ts.sort(function (x, y) { return x - y; });
    for (var k = 0; k + 1 < ts.length; k++) {
      if (ts[k + 1] - ts[k] < 1e-9) continue;
      var mid = (ts[k] + ts[k + 1]) / 2, c = [Math.floor(p[0] + mid * h[0]), Math.floor(p[1] + mid * h[1])];
      this.line([p[0] + ts[k] * h[0] - c[0], p[1] + ts[k] * h[1] - c[1]],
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

  var bad = "";
  window.addEventListener("error", function (e) { bad = bad || String(e.message); });
  function install(code) {
    // a script of its own: code that does not parse is an error event, nothing more
    var s = document.createElement("script");
    s.textContent = "window.__draw = function (D, v) {\n" + code + "\n};";
    document.head.appendChild(s);
    if (!window.__draw && !bad) bad = "the code defines no drawing";
  }
  window.addEventListener("message", function (e) {
    if (e.source !== window.parent) return;
    var m = e.data, D = new Draw(), says;
    if (m.code !== undefined) { install(String(m.code)); return; }
    try {
      if (bad) throw new Error(bad);
      says = window.__draw(D, m.v);
      window.parent.postMessage({ n: m.n, w: D.w, h: D.h, ops: D.ops,
        says: says === undefined ? "" : String(says) }, "*");
    } catch (x) { window.parent.postMessage({ n: m.n, error: String(x) }, "*"); }
  });
})();
