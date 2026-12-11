/* Animated finance backgrounds — one per project, drawn on canvas.
   equity: glowing candlesticks + moving average     statements: ledger rows + rising stacked bars
   fpa:    history line fanning into forecast paths  library: drifting formulas                      */
(function () {
  const PAL = {
    equity: [234, 167, 90], statements: [224, 127, 80], fpa: [185, 199, 125], library: [241, 214, 162],
  };
  const FAN = [[79, 143, 232], [224, 82, 74], [242, 201, 76], [155, 107, 214], [60, 198, 208], [240, 136, 60], [224, 111, 168]];
  const rgba = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;
  function rng(seed) { let s = seed; return () => (s = (s * 16807) % 2147483647) / 2147483647; }

  function make(canvas, kind, opts = {}) {
    const ctx = canvas.getContext("2d");
    const col = PAL[kind];
    let W = 0, H = 0, raf = 0, t0 = performance.now(), running = false;
    const r = rng(kind.length * 977 + 13);
    const dense = opts.dense || 1;

    // ---- data
    const candles = []; let p = 100;
    for (let i = 0; i < 400; i++) {
      const o = p, c = o * (1 + (r() - 0.47) * 0.04); const h = Math.max(o, c) * (1 + r() * 0.012), l = Math.min(o, c) * (1 - r() * 0.012);
      candles.push({ o, c, h, l, v: 0.3 + r() }); p = c;
    }
    const ledger = Array.from({ length: 60 }, () => ({ w: 0.25 + r() * 0.55, n: (r() * 900000 + 10000) | 0, neg: r() < 0.18 }));
    const bars = Array.from({ length: 9 }, (_, i) => ({ a: 0.35 + i * 0.06 + r() * 0.05, b: 0.18 + r() * 0.08, c: 0.1 + r() * 0.07 }));
    const paths = Array.from({ length: 46 }, () => ({ drift: (r() - 0.45) * 0.9, vol: 0.25 + r() * 0.6, seed: r() * 1000 }));
    const hist = Array.from({ length: 60 }, (_, i) => 0.62 - i * 0.004 + Math.sin(i / 4) * 0.03 + (r() - 0.5) * 0.03);
    const FORMULAS = ["WACC = E/V·Ke + D/V·Kd(1−T)", "PV = CF ÷ (1+r)ᵗ", "Ke = Rf + β·ERP", "TV = FCF·(1+g) ÷ (r−g)",
      "ROE = NM × AT × EM", "Z = 1.2A + 1.4B + 3.3C + 0.6D + E", "σₚ² = w₁²σ₁² + w₂²σ₂² + 2w₁w₂ρσ₁σ₂", "Sharpe = (Rp − Rf) ÷ σp",
      "EV = Equity + Debt − Cash", "Δ = ∂V ÷ ∂S", "P = Σ C ÷ (1+y)ᵗ", "LTV ÷ CAC > 3", "D = Σ t·PV(CFₜ) ÷ P", "NPV = Σ CFₜ ÷ (1+r)ᵗ − I₀"];
    const floats = Array.from({ length: 22 }, (_, i) => ({ f: FORMULAS[i % FORMULAS.length], x: r(), y: r(), s: 0.6 + r() * 0.9, sp: 0.2 + r() * 0.5 }));

    function size() {
      const d = Math.min(window.devicePixelRatio || 1, 2);
      const b = canvas.getBoundingClientRect();
      W = Math.max(1, b.width); H = Math.max(1, b.height);
      canvas.width = W * d; canvas.height = H * d; ctx.setTransform(d, 0, 0, d, 0, 0);
    }
    const ro = new ResizeObserver(size); ro.observe(canvas); size();

    function grid(step, a) {
      ctx.strokeStyle = rgba([245, 233, 218], a); ctx.lineWidth = 1; ctx.beginPath();
      for (let x = (W % step) / 2; x < W; x += step) { ctx.moveTo(x + .5, 0); ctx.lineTo(x + .5, H); }
      for (let y = (H % step) / 2; y < H; y += step) { ctx.moveTo(0, y + .5); ctx.lineTo(W, y + .5); }
      ctx.stroke();
    }

    function drawEquity(t) {
      grid(44, 0.04);
      const cw = Math.max(7, W / 34) / dense, n = Math.ceil(W / cw) + 2;
      const off = (t * 9) % cw, start = Math.floor(t * 9 / cw) % (candles.length - n - 1);
      const seg = candles.slice(start, start + n);
      let lo = Infinity, hi = -Infinity; seg.forEach(k => { lo = Math.min(lo, k.l); hi = Math.max(hi, k.h); });
      const pad = (hi - lo) * 0.25; lo -= pad; hi += pad;
      const Y = v => H * 0.1 + (1 - (v - lo) / (hi - lo)) * H * 0.62;
      // volume
      seg.forEach((k, i) => { const x = i * cw - off; ctx.fillStyle = rgba(col, 0.1); ctx.fillRect(x + cw * 0.2, H - k.v * H * 0.14, cw * 0.6, k.v * H * 0.14); });
      // area under close
      ctx.beginPath(); seg.forEach((k, i) => { const x = i * cw - off + cw / 2; i ? ctx.lineTo(x, Y(k.c)) : ctx.moveTo(x, Y(k.c)); });
      ctx.lineTo(W, H); ctx.lineTo(0, H); ctx.closePath();
      const g = ctx.createLinearGradient(0, 0, 0, H); g.addColorStop(0, rgba(col, 0.16)); g.addColorStop(1, rgba(col, 0)); ctx.fillStyle = g; ctx.fill();
      // candles
      ctx.shadowColor = "rgba(0,0,0,.35)"; ctx.shadowBlur = 6;
      seg.forEach((k, i) => {
        const x = i * cw - off, up = k.c >= k.o; const c = up ? [38, 158, 92] : [184, 48, 38];
        ctx.strokeStyle = rgba(c, 0.85); ctx.fillStyle = rgba(c, up ? 0.85 : 0.75);
        ctx.beginPath(); ctx.moveTo(x + cw / 2, Y(k.h)); ctx.lineTo(x + cw / 2, Y(k.l)); ctx.stroke();
        const y1 = Y(Math.max(k.o, k.c)), y2 = Y(Math.min(k.o, k.c));
        ctx.fillRect(x + cw * 0.18, y1, cw * 0.64, Math.max(1.5, y2 - y1));
      });
      ctx.shadowBlur = 0;
      // SMA
      ctx.beginPath(); ctx.strokeStyle = rgba([245, 233, 218], 0.55); ctx.lineWidth = 1.5;
      seg.forEach((k, i) => { const j = start + i, w = candles.slice(Math.max(0, j - 9), j + 1); const m = w.reduce((s, q) => s + q.c, 0) / w.length; const x = i * cw - off + cw / 2; i ? ctx.lineTo(x, Y(m)) : ctx.moveTo(x, Y(m)); });
      ctx.stroke();
      // last price tag
      const last = seg[seg.length - 3]; const y = Y(last.c);
      ctx.setLineDash([4, 4]); ctx.strokeStyle = rgba(col, 0.6); ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); ctx.setLineDash([]);
    }

    function drawStatements(t) {
      grid(36, 0.035);
      // ledger rows scrolling up
      const rh = 26 / dense, off = (t * 12) % rh, first = Math.floor(t * 12 / rh);
      ctx.font = `500 ${11 / dense + 1}px "IBM Plex Mono", monospace`;
      for (let i = 0; i < H / rh + 2; i++) {
        const L = ledger[(first + i) % ledger.length], y = i * rh - off;
        ctx.fillStyle = rgba([245, 233, 218], 0.05); ctx.fillRect(W * 0.06, y + rh * 0.35, W * L.w * 0.5, 5);
        ctx.fillStyle = L.neg ? "rgba(239,125,108,.35)" : rgba(col, 0.28); ctx.textAlign = "right";
        ctx.fillText((L.neg ? "(" : "") + L.n.toLocaleString("en-US") + (L.neg ? ")" : ""), W * 0.94, y + rh * 0.6);
        ctx.strokeStyle = rgba([245, 233, 218], 0.05); ctx.beginPath(); ctx.moveTo(W * 0.04, y + rh); ctx.lineTo(W * 0.96, y + rh); ctx.stroke();
      }
      // stacked bars growing
      const n = bars.length, bw = W / (n * 1.7), base = H * 0.9;
      ctx.shadowColor = rgba(col, 0.8); ctx.shadowBlur = 14;
      bars.forEach((b, i) => {
        const grow = 0.85 + 0.15 * Math.sin(t * 0.8 + i * 0.6), x = W * 0.08 + i * bw * 1.6, sc = H * 0.62 * grow;
        const parts = [[b.a, rgba(col, 0.75)], [b.b, rgba(col, 0.42)], [b.c, "rgba(245,233,218,.35)"]]; let y = base;
        parts.forEach(([v, c]) => { const h = v * sc * 0.75; ctx.fillStyle = c; ctx.fillRect(x, y - h, bw, h); y -= h + 2; });
      });
      ctx.shadowBlur = 0;
      // trend line on top of bars
      ctx.beginPath(); ctx.strokeStyle = "rgba(245,233,218,.7)"; ctx.lineWidth = 2;
      bars.forEach((b, i) => { const x = W * 0.08 + i * bw * 1.6 + bw / 2, grow = 0.85 + 0.15 * Math.sin(t * 0.8 + i * 0.6); const y = H * 0.9 - (b.a + b.b + b.c) * H * 0.62 * grow * 0.75 - 14; i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); });
      ctx.stroke();
    }

    function drawFpa(t) {
      grid(40, 0.035);
      const split = W * 0.42, n = hist.length, dx = split / (n - 1);
      const Y = v => H * (1 - v) * 0.9 + H * 0.02;
      // history
      ctx.beginPath(); hist.forEach((v, i) => i ? ctx.lineTo(i * dx, Y(v)) : ctx.moveTo(0, Y(v)));
      ctx.strokeStyle = "rgba(245,233,218,.85)"; ctx.lineWidth = 2; ctx.shadowColor = "rgba(245,233,218,.6)"; ctx.shadowBlur = 8; ctx.stroke(); ctx.shadowBlur = 0;
      // "today" marker
      ctx.setLineDash([3, 5]); ctx.strokeStyle = rgba(col, 0.6); ctx.beginPath(); ctx.moveTo(split, 0); ctx.lineTo(split, H); ctx.stroke(); ctx.setLineDash([]);
      // fan of forecast paths
      const steps = 40, sx = (W - split) / steps, y0 = hist[n - 1], reveal = Math.min(1, ((t * 0.25) % 1.4));
      const fan = []; for (let s = 0; s <= steps; s++) fan.push([]);
      paths.forEach(pth => {
        let v = y0; ctx.beginPath(); ctx.moveTo(split, Y(v));
        for (let s = 1; s <= steps * reveal; s++) {
          v += pth.drift * 0.006 + Math.sin(pth.seed + s * 0.7 + t * 0.3) * 0.006 * pth.vol; fan[s].push(v);
          ctx.lineTo(split + s * sx, Y(v));
        }
        ctx.strokeStyle = rgba(FAN[paths.indexOf(pth) % FAN.length], 0.38); ctx.lineWidth = 1; ctx.stroke();
      });
      // P10-P90 band
      const q = (a, p) => { const s = [...a].sort((x, y) => x - y); return s[Math.floor(p * (s.length - 1))]; };
      const shown = fan.filter(a => a.length);
      if (shown.length > 2) {
        ctx.beginPath(); shown.forEach((a, s) => ctx.lineTo(split + (s + 1) * sx, Y(q(a, 0.9))));
        for (let s = shown.length - 1; s >= 0; s--) ctx.lineTo(split + (s + 1) * sx, Y(q(shown[s], 0.1)));
        ctx.closePath(); ctx.fillStyle = "rgba(245,233,218,.07)"; ctx.fill();
        ctx.beginPath(); ctx.moveTo(split, Y(y0)); shown.forEach((a, s) => ctx.lineTo(split + (s + 1) * sx, Y(q(a, 0.5))));
        ctx.strokeStyle = "rgba(245,233,218,.95)"; ctx.lineWidth = 2.5; ctx.shadowColor = "rgba(245,233,218,.7)"; ctx.shadowBlur = 12; ctx.stroke(); ctx.shadowBlur = 0;
      }
    }

    function drawLibrary(t) {
      floats.forEach((f, i) => {
        const y = ((f.y - t * f.sp * 0.012) % 1 + 1) % 1, x = f.x;
        ctx.font = `500 ${(12 + f.s * 9) / dense}px "IBM Plex Mono", Consolas, monospace`;
        ctx.fillStyle = rgba(col, 0.1 + 0.25 * Math.sin(y * Math.PI)); ctx.textAlign = "center";
        ctx.fillText(f.f, x * W, y * H);
      });
    }

    const draw = { equity: drawEquity, statements: drawStatements, fpa: drawFpa, library: drawLibrary }[kind];
    function frame(now) {
      if (!running) return;
      const t = Math.max(0, (now - t0) / 1000);
      ctx.clearRect(0, 0, W, H); draw(t);
      raf = requestAnimationFrame(frame);
    }
    return {
      start() { if (!running) { running = true; raf = requestAnimationFrame(frame); } },
      stop() { running = false; cancelAnimationFrame(raf); },
      still() { ctx.clearRect(0, 0, W, H); draw(6); },
      destroy() { this.stop(); ro.disconnect(); },
    };
  }
  window.FinBG = { make };
})();
