/* Small SVG chart kit in the coffee style + number formatters. */
(function () {
  const C = { cream: "#f5e9da", muted: "#c4ab95", dim: "#9c8270", line: "rgba(245,233,218,.13)", good: "#9fd08a", bad: "#ef7d6c",
    caramel: "#eaa75a", cinnamon: "#e07f50", pistachio: "#b9c77d", vanilla: "#f1d6a2", latte: "#c9a582" };
  const NS = "http://www.w3.org/2000/svg";

  // ---------- formatters
  const F = {
    pct: (v, d = 1) => v == null || !isFinite(v) ? "—" : (v < 0 ? "−" : "") + Math.abs(v * 100).toFixed(d) + "%",
    spct: (v, d = 1) => v == null || !isFinite(v) ? "—" : (v >= 0 ? "+" : "−") + Math.abs(v * 100).toFixed(d) + "%",
    x: (v, d = 1) => v == null || !isFinite(v) ? "—" : v.toFixed(d) + "x",
    n: (v, d = 0) => v == null || !isFinite(v) ? "—" : (v < 0 ? "−" : "") + Math.abs(v).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }),
    usd: (v, d = 0) => v == null || !isFinite(v) ? "—" : (v < 0 ? "−$" : "$") + Math.abs(v).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }),
    big: (v, cur = "$") => {
      if (v == null || !isFinite(v)) return "—";
      const a = Math.abs(v), s = v < 0 ? "−" : "";
      if (a >= 1e12) return s + cur + (a / 1e12).toFixed(2) + "T";
      if (a >= 1e9) return s + cur + (a / 1e9).toFixed(2) + "B";
      if (a >= 1e6) return s + cur + (a / 1e6).toFixed(1) + "M";
      if (a >= 1e3) return s + cur + (a / 1e3).toFixed(1) + "K";
      return s + cur + a.toFixed(0);
    },
  };

  function svg(el, w, h) {
    el.innerHTML = "";
    const s = document.createElementNS(NS, "svg");
    s.setAttribute("viewBox", `0 0 ${w} ${h}`); s.setAttribute("width", "100%"); s.setAttribute("height", "100%");
    s.style.overflow = "visible"; el.appendChild(s);
    s.add = (tag, attrs, text) => { const n = document.createElementNS(NS, tag); for (const k in attrs) n.setAttribute(k, attrs[k]); if (text != null) n.textContent = text; s.appendChild(n); return n; };
    s.innerHTML = `<defs><filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>`;
    return s;
  }
  const dims = el => { const b = el.getBoundingClientRect(); return [Math.max(320, b.width), Math.max(180, b.height)]; };
  const nice = (lo, hi, n = 5) => {
    const span = hi - lo || 1, step0 = span / n, mag = Math.pow(10, Math.floor(Math.log10(step0)));
    const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= step0);
    const a = Math.floor(lo / step) * step, out = []; for (let v = a; v <= hi + step * 0.001; v += step) out.push(+v.toFixed(10));
    if (out[out.length - 1] < hi - step * 0.001) out.push(+(out[out.length - 1] + step).toFixed(10));   // top tick must cover the max
    return out;
  };

  function tipBox(el) {
    let t = el.querySelector(".ctip");
    if (!t) { t = document.createElement("div"); t.className = "ctip"; el.style.position = "relative"; el.appendChild(t);
      Object.assign(t.style, { position: "absolute", pointerEvents: "none", padding: "8px 10px", borderRadius: "10px", background: "rgba(40,27,21,.95)",
        border: "1px solid rgba(245,233,218,.2)", font: "500 12px IBM Plex Mono, monospace", color: C.cream, opacity: 0, transition: "opacity .15s", whiteSpace: "nowrap", zIndex: 5 }); }
    return t;
  }

  /* line chart: series [{name, data:[...], color, dash, fill}], labels [...] */
  function line(el, series, labels, o = {}) {
    const [W, H] = dims(el), m = { l: 64, r: 18, t: 14, b: 30 };
    const s = svg(el, W, H), all = series.flatMap(x => x.data).filter(v => v != null && isFinite(v));
    let lo = Math.min(...all, o.zero ? 0 : Infinity), hi = Math.max(...all, o.zero ? 0 : -Infinity);
    const ticks = nice(lo, hi); lo = ticks[0]; hi = ticks[ticks.length - 1];
    const X = i => m.l + (i / Math.max(1, labels.length - 1)) * (W - m.l - m.r), Y = v => m.t + (1 - (v - lo) / (hi - lo || 1)) * (H - m.t - m.b);
    ticks.forEach(v => { s.add("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), stroke: v === 0 ? "rgba(245,233,218,.35)" : C.line });
      s.add("text", { x: m.l - 10, y: Y(v) + 4, "text-anchor": "end", fill: C.dim, "font-size": 11, "font-family": "IBM Plex Mono" }, (o.fmt || F.big)(v)); });
    const every = Math.ceil(labels.length / 12);
    labels.forEach((l, i) => { if (i % every === 0) s.add("text", { x: X(i), y: H - 8, "text-anchor": "middle", fill: C.dim, "font-size": 11, "font-family": "IBM Plex Mono" }, l); });
    series.forEach(sr => {
      const d = sr.data.map((v, i) => (i ? "L" : "M") + X(i) + "," + Y(v)).join("");
      if (sr.fill) { s.add("path", { d: d + `L${X(sr.data.length - 1)},${Y(Math.max(lo, 0))}L${X(0)},${Y(Math.max(lo, 0))}Z`, fill: sr.color, opacity: .1 }); }
      s.add("path", { d, fill: "none", stroke: sr.color, "stroke-width": sr.width || 2.4, "stroke-dasharray": sr.dash || "", filter: sr.glow === false ? "" : "url(#glow)", "stroke-linejoin": "round" });
    });
    if (o.legend !== false) {
      let lx = m.l; series.forEach(sr => { s.add("rect", { x: lx, y: -6, width: 14, height: 3, fill: sr.color, rx: 2 });
        const t = s.add("text", { x: lx + 20, y: -1, fill: C.muted, "font-size": 12 }, sr.name); lx += 34 + sr.name.length * 7; });
    }
    // hover
    const tip = tipBox(el), guide = s.add("line", { y1: m.t, y2: H - m.b, stroke: "rgba(245,233,218,.3)", "stroke-dasharray": "3 3", opacity: 0 });
    const ov = s.add("rect", { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: "transparent" });
    ov.addEventListener("mousemove", e => {
      const b = s.getBoundingClientRect(), px = (e.clientX - b.left) * W / b.width;
      const i = Math.max(0, Math.min(labels.length - 1, Math.round((px - m.l) / (W - m.l - m.r) * (labels.length - 1))));
      guide.setAttribute("x1", X(i)); guide.setAttribute("x2", X(i)); guide.setAttribute("opacity", 1);
      tip.innerHTML = `<div style="color:${C.dim};margin-bottom:4px">${labels[i]}</div>` + series.map(sr => `<div><span style="color:${sr.color}">●</span> ${sr.name}: <b>${(o.tipfmt || o.fmt || F.big)(sr.data[i])}</b></div>`).join("");
      tip.style.opacity = 1; const left = X(i) / W * b.width; tip.style.left = (left > b.width * 0.6 ? left - tip.offsetWidth - 14 : left + 14) + "px"; tip.style.top = "10px";
    });
    ov.addEventListener("mouseleave", () => { tip.style.opacity = 0; guide.setAttribute("opacity", 0); });
  }

  /* horizontal range bars: rows [{label, lo, hi, color, note}], marker {value, label} */
  function ranges(el, rows, o = {}) {
    const [W] = dims(el), rowH = 44, m = { l: 150, r: 30, t: 26, b: 30 }, H = m.t + m.b + rows.length * rowH;
    el.style.height = H + "px";
    const s = svg(el, W, H), vals = rows.flatMap(r => [r.lo, r.hi]).concat(o.marker ? [o.marker.value] : []);
    let lo = Math.min(...vals), hi = Math.max(...vals); const pad = (hi - lo) * 0.12; const ticks = nice(lo - pad, hi + pad); lo = ticks[0]; hi = ticks[ticks.length - 1];
    const X = v => m.l + (v - lo) / (hi - lo) * (W - m.l - m.r);
    ticks.forEach(v => { s.add("line", { x1: X(v), x2: X(v), y1: m.t - 6, y2: H - m.b, stroke: C.line });
      s.add("text", { x: X(v), y: H - 10, "text-anchor": "middle", fill: C.dim, "font-size": 11, "font-family": "IBM Plex Mono" }, (o.fmt || F.usd)(v)); });
    rows.forEach((r, i) => {
      const y = m.t + i * rowH + 8;
      s.add("text", { x: m.l - 14, y: y + 17, "text-anchor": "end", fill: C.cream, "font-size": 13 }, r.label);
      s.add("rect", { x: X(r.lo), y, width: Math.max(4, X(r.hi) - X(r.lo)), height: 26, rx: 8, fill: r.color, opacity: .85, filter: "url(#glow)" });
      s.add("text", { x: X(r.lo) - 6, y: y + 17, "text-anchor": "end", fill: C.muted, "font-size": 11, "font-family": "IBM Plex Mono" }, (o.fmt || F.usd)(r.lo));
      s.add("text", { x: X(r.hi) + 6, y: y + 17, fill: C.muted, "font-size": 11, "font-family": "IBM Plex Mono" }, (o.fmt || F.usd)(r.hi));
    });
    if (o.marker) {
      const x = X(o.marker.value);
      s.add("line", { x1: x, x2: x, y1: m.t - 14, y2: H - m.b, stroke: C.cream, "stroke-width": 2, "stroke-dasharray": "5 4" });
      s.add("text", { x, y: m.t - 18, "text-anchor": "middle", fill: C.cream, "font-size": 12, "font-weight": 600 }, o.marker.label);
    }
  }

  /* tornado: rows [{label, down, up}] centred at 0 */
  function tornado(el, rows, o = {}) {
    const [W] = dims(el), rowH = 40, m = { l: 190, r: 70, t: 30, b: 28 }, H = m.t + m.b + rows.length * rowH;
    el.style.height = H + "px";
    const s = svg(el, W, H), mx = Math.max(...rows.flatMap(r => [Math.abs(r.down), Math.abs(r.up)])) * 1.1;
    const X = v => m.l + (v + mx) / (2 * mx) * (W - m.l - m.r);
    s.add("line", { x1: X(0), x2: X(0), y1: m.t - 10, y2: H - m.b, stroke: "rgba(245,233,218,.4)" });
    s.add("text", { x: X(-mx / 2), y: m.t - 14, "text-anchor": "middle", fill: C.dim, "font-size": 11, "font-family": "IBM Plex Mono" }, "driver −10%");
    s.add("text", { x: X(mx / 2), y: m.t - 14, "text-anchor": "middle", fill: C.dim, "font-size": 11, "font-family": "IBM Plex Mono" }, "driver +10%");
    rows.forEach((r, i) => {
      const y = m.t + i * rowH + 6;
      s.add("text", { x: m.l - 14, y: y + 18, "text-anchor": "end", fill: C.cream, "font-size": 13 }, r.label);
      [["down", r.down], ["up", r.up]].forEach(([k, v]) => {
        const x0 = X(Math.min(0, v)), w = Math.abs(X(v) - X(0)), clr = v >= 0 ? C.good : C.bad;
        s.add("rect", { x: x0, y: y + (k === "down" ? 0 : 14), width: Math.max(1, w), height: 13, rx: 4, fill: clr, opacity: k === "down" ? .55 : .85 });
      });
      const big = Math.max(Math.abs(r.down), Math.abs(r.up));
      s.add("text", { x: W - m.r + 10, y: y + 18, fill: C.muted, "font-size": 11, "font-family": "IBM Plex Mono" }, "±" + F.big(big));
    });
  }

  /* waterfall / bridge: steps [{label, value, total:bool}] */
  function bridge(el, steps, o = {}) {
    const [W, H] = dims(el), m = { l: 60, r: 10, t: 24, b: 46 };
    const s = svg(el, W, H); let run = 0; const bars = [];
    steps.forEach(st => { if (st.total) { bars.push({ ...st, a: 0, b: st.value }); run = st.value; } else { bars.push({ ...st, a: run, b: run + st.value }); run += st.value; } });
    const vals = bars.flatMap(b => [b.a, b.b, 0]); const ticks = nice(Math.min(...vals), Math.max(...vals)); const lo = ticks[0], hi = ticks[ticks.length - 1];
    const Y = v => m.t + (1 - (v - lo) / (hi - lo)) * (H - m.t - m.b), bw = (W - m.l - m.r) / bars.length;
    ticks.forEach(v => { s.add("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), stroke: C.line });
      s.add("text", { x: m.l - 8, y: Y(v) + 4, "text-anchor": "end", fill: C.dim, "font-size": 11, "font-family": "IBM Plex Mono" }, (o.fmt || F.big)(v)); });
    bars.forEach((b, i) => {
      const x = m.l + i * bw + bw * 0.16, w = bw * 0.68, clr = b.total ? (o.accent || C.caramel) : b.value >= 0 ? C.latte : C.bad;
      s.add("rect", { x, y: Y(Math.max(b.a, b.b)), width: w, height: Math.max(2, Math.abs(Y(b.a) - Y(b.b))), rx: 6, fill: clr, opacity: b.total ? .95 : .7, filter: b.total ? "url(#glow)" : "" });
      s.add("text", { x: x + w / 2, y: Y(Math.max(b.a, b.b)) - 7, "text-anchor": "middle", fill: C.cream, "font-size": 11, "font-family": "IBM Plex Mono" }, (o.fmt || F.big)(b.value));
      const lab = s.add("text", { x: x + w / 2, y: H - 26, "text-anchor": "middle", fill: C.muted, "font-size": 11 }, b.label);
      if (b.sub) s.add("text", { x: x + w / 2, y: H - 12, "text-anchor": "middle", fill: C.dim, "font-size": 10 }, b.sub);
    });
  }

  /* histogram: bins (centres), counts, marks [{value,label,color}] */
  function hist(el, bins, counts, marks = [], o = {}) {
    const [W, H] = dims(el), m = { l: 20, r: 20, t: 34, b: 30 }, s = svg(el, W, H);
    const lo = bins[0] - (bins[1] - bins[0]) / 2, hi = bins[bins.length - 1] + (bins[1] - bins[0]) / 2, mx = Math.max(...counts);
    const X = v => m.l + (v - lo) / (hi - lo) * (W - m.l - m.r), bw = (W - m.l - m.r) / bins.length;
    bins.forEach((b, i) => { const h = counts[i] / mx * (H - m.t - m.b);
      s.add("rect", { x: X(b) - bw / 2 + 1, y: H - m.b - h, width: bw - 2, height: h, rx: 3, fill: b < 0 ? C.bad : (o.color || C.pistachio), opacity: .75 }); });
    nice(lo, hi, 6).forEach(v => { if (v >= lo && v <= hi) s.add("text", { x: X(v), y: H - 8, "text-anchor": "middle", fill: C.dim, "font-size": 11, "font-family": "IBM Plex Mono" }, F.big(v)); });
    marks.forEach((mk, i) => { const x = X(mk.value);
      s.add("line", { x1: x, x2: x, y1: m.t - 6, y2: H - m.b, stroke: mk.color || C.cream, "stroke-width": 1.6, "stroke-dasharray": "4 3" });
      s.add("text", { x, y: m.t - 12 - (i % 2) * 0, "text-anchor": "middle", fill: mk.color || C.cream, "font-size": 11, "font-family": "IBM Plex Mono" }, mk.label); });
  }

  /* grouped/stacked vertical bars: cats [...], stacks [{name, data, color}] */
  function stack(el, cats, stacks, o = {}) {
    const [W, H] = dims(el), m = { l: 64, r: 10, t: 26, b: 30 }, s = svg(el, W, H);
    const tot = cats.map((_, i) => stacks.reduce((a, st) => a + Math.max(0, st.data[i]), 0));
    const ticks = nice(0, Math.max(...tot)), hi = ticks[ticks.length - 1];
    const Y = v => m.t + (1 - v / hi) * (H - m.t - m.b), bw = (W - m.l - m.r) / cats.length;
    ticks.forEach(v => { s.add("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), stroke: C.line });
      s.add("text", { x: m.l - 8, y: Y(v) + 4, "text-anchor": "end", fill: C.dim, "font-size": 11, "font-family": "IBM Plex Mono" }, F.big(v, o.cur ?? "$")); });
    cats.forEach((c, i) => {
      let base = 0; const x = m.l + i * bw + bw * 0.2, w = bw * 0.6;
      stacks.forEach(st => { const v = Math.max(0, st.data[i]); s.add("rect", { x, y: Y(base + v), width: w, height: Y(base) - Y(base + v), fill: st.color, opacity: .85, rx: 3 }); base += v; });
      s.add("text", { x: x + w / 2, y: H - 10, "text-anchor": "middle", fill: C.muted, "font-size": 11, "font-family": "IBM Plex Mono" }, c);
    });
    let lx = m.l; stacks.forEach(st => { s.add("rect", { x: lx, y: -14, width: 10, height: 10, rx: 2, fill: st.color });
      s.add("text", { x: lx + 15, y: -5, fill: C.muted, "font-size": 12 }, st.name); lx += 30 + st.name.length * 7; });
  }

  /* gauge (semi-circle) */
  function gauge(el, v, min, max, zones, label) {
    const W = 220, H = 140, s = svg(el, W, H), cx = 110, cy = 100, r = 86;
    const ang = x => Math.PI * (1 - (Math.min(max, Math.max(min, x)) - min) / (max - min));
    const arc = (a, b, clr) => { const p = t => [cx + r * Math.cos(t), cy - r * Math.sin(t)]; const [x1, y1] = p(ang(a)), [x2, y2] = p(ang(b));
      s.add("path", { d: `M${x1},${y1} A${r},${r} 0 0 1 ${x2},${y2}`, stroke: clr, "stroke-width": 14, fill: "none", opacity: .8 }); };
    zones.forEach(z => arc(z[0], z[1], z[2]));
    const a = ang(v); s.add("line", { x1: cx, y1: cy, x2: cx + (r - 22) * Math.cos(a), y2: cy - (r - 22) * Math.sin(a), stroke: C.cream, "stroke-width": 3, "stroke-linecap": "round", filter: "url(#glow)" });
    s.add("circle", { cx, cy, r: 6, fill: C.cream });
    s.add("text", { x: cx, y: cy + 34, "text-anchor": "middle", fill: C.cream, "font-size": 24, "font-weight": 700, "font-family": "IBM Plex Mono" }, label);
  }

  window.Charts = { line, ranges, tornado, bridge, hist, stack, gauge, F, C };
})();
