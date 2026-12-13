/* Project 01 — Equity Research Terminal */
(function () {
  const { F, C } = Charts;
  const DEF = { rf: 0.043, erp: 0.05, g: 0.025, g0: -1, fade: -1, fcf_basis: "normalised", beta: 0 };   // g0/fade -1 = analysts' consensus
  const S = Object.assign({ ticker: "GOOGL", peers: "MSFT,META,AMZN", offline: false, view: "desk", range: "1Y" }, DEF);
  let last = null, dataBeta = null, chart = null, req = 0;
  let comp = [], compFor = null;                 // ranked top-5 competitors and the ticker they belong to
  const MOVES = {};                              // /api/equity/moves results per ticker (also feeds the ranking)
  const getMoves = t => (MOVES[t] = MOVES[t] || UI.api("/api/equity/moves?ticker=" + encodeURIComponent(t)).catch(e => { delete MOVES[t]; throw e; }));

  const DIALS = [
    { k: "rf", name: "Risk-free rate", lib: "the-discount-rate", min: 0, max: 0.08, step: 0.0025, fmt: v => F.pct(v, 2),
      means: "What a 'safe' 10-year US government bond pays. Every other return is priced on top of it." },
    { k: "erp", name: "Equity risk premium", lib: "equity-risk-premium", min: 0.02, max: 0.09, step: 0.0025, fmt: v => F.pct(v, 2),
      means: "The extra yearly return investors want for owning shares instead of bonds." },
    { k: "beta", name: "Beta", lib: "beta", min: 0.2, max: 2.5, step: 0.05, fmt: v => v.toFixed(2),
      means: "How much the stock swings with the market. 1 = moves with it; 0.5 = half as much." },
    { k: "g0", name: "Next-year FCF growth", lib: "discounted-cash-flow-dcf", min: -0.2, max: 1, step: 0.005, fmt: v => F.pct(v, 1),
      means: "How fast free cash flow grows in year 1 of the 5-year forecast." },
    { k: "fade", name: "Growth fade per year", lib: "discounted-cash-flow-dcf", min: -0.05, max: 0.25, step: 0.0025, fmt: v => F.pct(v, 2),
      means: "How much growth slows each year as the company matures." },
    { k: "g", name: "Terminal growth", lib: "perpetuity-gordon-growth-model", min: 0, max: 0.04, step: 0.0025, fmt: v => F.pct(v, 2),
      means: "Growth forever after year 5. Keep it at or below long-run GDP growth (~2–3%)." },
  ];
  const SRC = { margin_lr: "default: competitors' median", roe_lr: "default: half of today's edge lasts", rf: "FRED 10y Treasury · placeholder, date it", erp: "Damodaran implied ERP · placeholder", g: "≤ long-run nominal GDP",
    g0: "analyst assumption", fade: "analyst assumption", beta: "Yahoo 5y monthly beta" };

  function qs(extra = {}) {
    const p = { ticker: S.ticker, peers: S.peers, offline: S.offline, rf: S.rf, erp: S.erp, g: S.g, g0: S.g0, fade: S.fade,
      fcf_basis: S.fcf_basis, beta: S.beta || 0, ...extra };
    if (S.roe_lr) p.roe_lr = S.roe_lr;
    if (S.margin_lr) p.margin_lr = S.margin_lr;
    return new URLSearchParams(p).toString();
  }

  function render(root) {
    root.innerHTML = `
      <section class="blk"><div class="panel glow" style="max-width:640px;margin:0 auto">
        <div style="display:flex;gap:12px;align-items:end">
          <div class="field" style="flex:1"><label>Ticker</label><input class="input mono" id="tk" value="${S.ticker}" style="font-size:20px;text-align:center;letter-spacing:.08em"></div>
          <button class="btn primary" id="go" style="height:46px">Research ↗</button>
        </div>
        <div class="kicker" style="margin:18px 0 8px;color:var(--dim)">Top 5 competitors · used for the peer multiples · edit any row</div>
        <div id="comp"></div>
        <p class="note" style="margin:8px 0 0">Ranked from every NASDAQ and NYSE company worth $50M+: closest business description first, plus same industry and similar size.</p>
      </div></section>
      <div id="eq"></div>${UI.disclaimer}`;
    const go = () => research(UI.$("#tk").value.trim().toUpperCase() || "GOOGL");
    UI.$("#go").onclick = go;
    UI.$("#tk").addEventListener("keydown", e => e.key === "Enter" && go());
    drawComp();
    go();
  }

  function drawComp(loading) {
    const box = UI.$("#comp"); if (!box) return;
    const rows = [0, 1, 2, 3, 4].map(i => comp[i] || { ticker: "" });
    box.innerHTML = rows.map((c, i) => `<div style="display:grid;grid-template-columns:28px 120px 1fr;gap:12px;align-items:center;padding:5px 0;border-top:1px solid rgba(245,233,218,.07)">
        <b class="mono" style="color:var(--caramel);text-align:right">${i + 1}</b>
        <input class="input mono cp" data-i="${i}" value="${loading ? "…" : c.ticker}" style="padding:6px 10px" ${loading ? "disabled" : ""}>
        <span class="note" style="margin:0">${loading ? "ranking…" : c.name ? `${c.name} · ${c.why && c.why.includes("annual report") ? c.why : c.industry || c.why}${c.cap ? " · " + F.big(c.cap) : ""}${c.exchange ? " · " + c.exchange : ""}` : ""}</span></div>`).join("");
    UI.$$(".cp", box).forEach(inp => inp.addEventListener("keydown", e => e.key === "Enter" && research(S.ticker, true)));
  }

  async function research(t, manual) {
    S.ticker = t; S.beta = 0; dataBeta = null; S.roe_lr = 0; S.margin_lr = 0; S.g0 = -1; S.fade = -1;
    const out = UI.$("#eq"); const my = ++req;
    if (manual || compFor === t) {                // same company: use the rows as typed
      const typed = UI.$$("#comp .cp").map(i => i.value.trim().toUpperCase()).filter(Boolean);
      comp = typed.map(x => comp.find(c => c.ticker === x) || { ticker: x });
    } else {                                      // new company: rank its competitors first
      drawComp(true);
      out.innerHTML = UI.loading(`Ranking ${t}'s closest competitors`);
      try { comp = (await UI.api("/api/equity/competitors?ticker=" + encodeURIComponent(t))).competitors || []; }
      catch (e) { comp = []; }
      if (my !== req) return;
      compFor = t; drawComp();
    }
    S.peers = comp.map(c => c.ticker).join(",");
    run(true);
  }

  async function run(full) {
    const out = UI.$("#eq"); if (!out) return;
    const my = ++req;
    if (full) out.innerHTML = UI.loading(`Fetching ${S.ticker} and its competitors from Yahoo Finance`);
    else UI.$$(".live", out).forEach(n => (n.style.opacity = .55));
    try {
      const d = await UI.api("/api/equity?" + qs());
      if (my !== req) return;
      last = d; if (dataBeta == null) dataBeta = d.beta;
      if (!comp.length && d.peers && d.peers.length) {      // the server picked the competitors: show them in the rows
        comp = d.peers.map(x => ({ ticker: x })); S.peers = d.peers.join(","); compFor = d.ticker; drawComp();
      }
      if (full || !UI.$("#studio")) paint(out, d); else update(d);
    } catch (e) { if (my === req) out.innerHTML = UI.err(e); }
  }

  // ---------------------------------------------------------------- full paint
  function paint(out, d) {
    const cur = d.currency && d.currency !== "USD" ? d.currency + " " : "$";
    out.innerHTML = `
      <section class="blk fade-in">
        <div class="blk-h"><h2>${d.name}</h2><span class="sub mono">${d.ticker} · ${d.source}</span>
          <span class="right">${d.synthetic ? `<span class="chip syn">Synthetic data — invented</span>` : `<span class="chip">Live · Yahoo Finance</span>`}</span></div>
        ${d.warnings.map(w => `<div class="flag">${w}</div>`).join("")}
        <div class="grid g5 live" id="tiles"></div>
      </section>

      <section class="blk fade-in">
        <div class="blk-h"><h2>Price chart</h2><span class="sub">drag to pan · scroll to zoom · hover for prices</span>
          <span class="right" id="cview"></span></div>
        <div class="panel" style="padding:12px">
          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:10px" id="ctools">
            <div id="crange"></div>
            <label class="toggle on" data-t="sma50"><i></i>SMA 50</label>
            <label class="toggle on" data-t="sma200"><i></i>SMA 200</label>
            <label class="toggle on" data-t="vol"><i></i>Volume</label>
            <label class="toggle on" data-t="fair"><i></i>Fair-value lines</label>
            <label class="toggle" data-t="log"><i></i>Log scale</label>
          </div>
          <div id="legend" class="mono" style="font-size:12px;color:var(--muted);min-height:18px;margin:0 0 6px 4px"></div>
          <div class="tvbox" id="cbox"></div>
          <p class="note" style="margin:10px 4px 0">${UI.lib("moving-averages", "SMA")} = simple moving average. Dashed lines mark the DCF value and the bear/bull range from the dials below.
          “Full chart” loads TradingView’s free embedded chart (indicators, drawing tools) for real tickers.</p>
        </div>
      </section>

      <section class="blk fade-in">
        <div class="blk-h"><h2>Assumption studio</h2><span class="sub">every dial changes the value live · ? opens the explanation</span>
          <span class="right"><button class="btn ghost" id="reset">Reset to defaults</button></span></div>
        <div class="panel" style="margin-bottom:14px"><div id="chain" class="live"></div></div>
        <div class="studio" id="studio"></div>
        <div class="grid g2" style="margin-top:12px">
          <div class="panel"><div class="kicker" style="color:var(--dim)">Starting cash flow</div>
            <div style="display:flex;align-items:center;gap:14px;margin-top:10px;flex-wrap:wrap"><div id="fcfb"></div>
            <span class="note" id="fcfnote">${UI.lib("free-cash-flow-base", "Why it matters")}: every forecast year grows from this number.</span></div></div>
          <div class="panel"><div class="kicker" style="color:var(--dim)">Fixed inputs</div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px" id="fixed"></div></div>
        </div>
        <div class="panel live" style="margin-top:12px"><div class="kicker" style="color:var(--dim)">The 5-year growth path these dials create</div><div id="gpath" style="display:flex;gap:10px;margin-top:12px"></div></div>
      </section>

      <section class="blk fade-in">
        <div class="blk-h"><h2>${d.kind === "bank" ? "From book value to a share price" : "From cash flows to a share price"}</h2><span class="sub">${UI.lib("present-value", "present values")}, in ${cur.trim()}</span></div>
        <div class="panel live"><div id="bridge" class="chart"></div><div id="bridgeNote" class="note" style="text-align:center;margin-top:6px"></div></div>
      </section>

      <section class="blk fade-in grid g2">
        <div><div class="blk-h"><h2>${UI.lib("sensitivity-table", "Sensitivity")}</h2><span class="sub">value per share · rows ${d.kind === "bank" ? "cost of equity" : "WACC"}, columns terminal growth</span></div>
          <div class="panel live"><div id="sens"></div></div></div>
        <div><div class="blk-h"><h2>${UI.lib("football-field", "Football field")}</h2><span class="sub">all methods on one ruler</span></div>
          <div class="panel live"><div id="ff"></div></div></div>
      </section>

      <section class="blk fade-in">
        <div class="blk-h"><h2>${UI.lib("comparable-company-analysis", "Peer comparison")}</h2><span class="sub">${UI.lib("p-e-ev-ebitda", "multiples")} · the median is used to price ${d.ticker}</span></div>
        <div class="panel scroll-x live" id="comps"></div>
      </section>

      ${d.synthetic ? "" : `<section class="blk fade-in">
        <div class="blk-h"><h2>How the share price moves</h2><span class="sub">vs the S&amp;P 500 (SPY) · 2 years of daily prices</span></div>
        <div id="moves">${UI.loading("Comparing daily price moves")}</div>
      </section>`}

      <section class="blk fade-in">
        <div class="blk-h"><h2>Analyst note</h2><span class="sub">the one-page summary a recruiter reads</span>
          <span class="right" style="display:flex;gap:8px"><button class="btn" id="mdl">Note (.md)</button><button class="btn primary" id="xl">Excel model ↓</button></span></div>
        <div class="paper live" id="paper"></div>
      </section>`;

    // chart view switch
    UI.seg(UI.$("#cview"), [["desk", "Valuation chart"], ["tv", "Full chart"]], S.view, v => { S.view = v; drawChart(d); });
    UI.seg(UI.$("#crange"), ["1M", "3M", "6M", "1Y", "3Y", "5Y"].map(r => [r, r]), S.range, v => { S.range = v; setRange(); });
    UI.$$("#ctools .toggle").forEach(t => t.onclick = () => { t.classList.toggle("on"); applyToggles(); });

    // dials
    const st = UI.$("#studio");
    dialsFor(d).forEach(dl => {
      const el = UI.h(`<div class="dial" data-k="${dl.k}">
        <div class="top"><span class="name">${dl.name}</span><span class="q" data-lib="${dl.lib}">?</span></div>
        <div class="big"><b class="v"></b><span class="nudge"><button data-n="-1">−</button><button data-n="1">+</button></span></div>
        <input type="range" min="${dl.min}" max="${dl.max}" step="${dl.step}">
        <div class="means">${dl.means}</div><span class="src"></span></div>`);
      const inp = UI.$("input", el);
      const set = v => { v = Math.min(dl.max, Math.max(dl.min, +(+v).toFixed(4))); S[dl.k] = v; syncDial(el, dl); rerun(); };
      inp.oninput = () => set(inp.value);
      UI.$$(".nudge button", el).forEach(b => b.onclick = () => set(cur_(dl) + dl.step * +b.dataset.n));
      st.appendChild(el); syncDial(el, dl);
    });
    if (d.kind === "bank") {                      // banks start from book value, not cash flow
      const pnl = UI.$("#fcfb").closest(".panel");
      UI.$(".kicker", pnl).textContent = "Starting book value";
      UI.$("#fcfb").innerHTML = `<b class="mono" style="font-size:18px;color:var(--cream)">${F.big(d.bank.book_value)}</b>`;
      UI.$("#fixed").innerHTML = [`ROE today ${F.pct(d.bank.roe, 1)} · net income to common ÷ common equity`, `Valued as: ${d.industry || "financial company"} · excess-return model`]
        .map(t => `<span class="chip">🔒 ${t}</span>`).join("");
    } else {
      UI.seg(UI.$("#fcfb"), FCFB, S.fcf_basis, v => { S.fcf_basis = v; rerun(); });
      const o = d.fcf_options || {};
      if (o.margins && o.margins.length > 1) UI.$("#fcfnote").innerHTML = `${UI.lib("free-cash-flow-base", "Why it matters")}: every forecast year grows from this number.
        Normalised = last-12-month revenue × the median free-cash-flow margin (${o.margins.map(m => F.pct(m, 0)).join(", ")}; latest first) = <b>${F.big(o.normalised)}</b>
        vs <b>${F.big(o.latest)}</b> in the last 12 months. ${d.flow_basis ? "Figures: " + d.flow_basis + "." : ""}`;
      if (d.fcf_mode) UI.$("#fcfnote").innerHTML = `<b style="color:var(--latte)">Negative cash flow, so a different starting point:</b> ${d.fcf_mode.text}`;
      UI.$("#fixed").innerHTML = ["Tax rate", "Pre-tax cost of debt"].map(k => `<span class="chip">🔒 ${k} ${F.pct(d.assumptions[k].value, 1)} · ${d.assumptions[k].source}</span>`).join("");
    }
    UI.$("#reset").onclick = () => { Object.assign(S, DEF); S.beta = 0; S.roe_lr = 0; S.margin_lr = 0; dialsFor(d).forEach(dl => syncDial(UI.$(`.dial[data-k=${dl.k}]`), dl)); UI.seg(UI.$("#fcfb"), FCFB, S.fcf_basis, v => { S.fcf_basis = v; rerun(); }); rerun(); };
    UI.$("#xl").onclick = () => UI.download("/api/equity/excel?" + qs(), {}, d.ticker + "_valuation.xlsx");
    UI.$("#mdl").onclick = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([last.tear_sheet], { type: "text/markdown" })); a.download = last.ticker + "_tear_sheet.md"; a.click(); };

    drawChart(d);
    update(d);
    if (!d.synthetic) moves(d);
  }

  async function moves(d) {
    const el = UI.$("#moves"); if (!el) return;
    try {
      const m = await getMoves(d.ticker);
      if (!UI.$("#moves") || last?.ticker !== m.ticker) return;
      const s = m.stats;
      const t = (label, v, sub, cls = "") => UI.tile(label, v, sub, cls);
      el.innerHTML = `<div class="grid g4">
          ${t("Beta", F.n(s.beta, 2), `moves ${F.n(s.beta, 2)}% when the S&P 500 moves 1%` + (d.beta ? ` · Yahoo 5-year monthly: ${F.n(d.beta, 2)}` : ""))}
          ${t("Alpha", F.spct(s.alpha, 1), "a year on average over 2 years, beyond what beta explains (Jensen)", s.alpha > 0 ? "ok" : "warn")}
          ${t("Correlation", F.n(s.correlation, 2), `${F.pct(s.r_squared, 0)} of daily moves explained by the market`)}
          ${t("Volatility", F.pct(s.volatility, 0), "a year (standard deviation)")}
          ${t("Sharpe ratio", F.n(s.sharpe, 2), `return above the ${F.pct(s.rf, 1)} risk-free rate ÷ volatility`)}
          ${t("Max drawdown", F.pct(s.max_drawdown, 0), "worst fall from a peak, 2 years", s.max_drawdown < -0.35 ? "warn" : "")}
          ${t("1-year return", F.spct(s.return_1y, 1), `S&P 500: ${F.spct(s.market_return_1y, 1)}`, s.return_1y > s.market_return_1y ? "ok" : "warn")}
          ${(() => { const sc = s.sector || {}; return t("Sector beta", F.n(sc.etf_beta ?? sc.median_beta, 2),
              `${m.sector}${sc.etf ? " (" + sc.etf + " ETF)" : ""} · median of ${sc.n} sector stocks ${F.n(sc.median_beta, 2)}` +
              (sc.beta_vs_sector != null ? ` · ${m.ticker} vs its sector: ${F.n(sc.beta_vs_sector, 2)}` : "")); })()}
        </div>
        <div class="grid g2" style="margin-top:14px;align-items:start">
        <div class="panel"><div class="kicker" style="color:var(--dim)">Which sectors it really moves with · official: ${m.sector}</div>
          <table class="tbl" style="margin-top:10px"><tr><th>Sector ETF</th><th style="text-align:left">Tracks</th><th>Correlation</th><th>Beta to it</th></tr>
          ${(m.exposure || []).slice(0, 6).map(x => `<tr><td><b>${x.etf}</b></td><td style="text-align:left;font-family:var(--sans)">${x.name}${x.official ? " · <span class='up'>official sector</span>" : ""}</td>
            <td>${F.n(x.correlation, 2)}</td><td>${F.n(x.beta, 2)}</td></tr>`).join("")}</table>
          <p class="note">A company can trade like more than its official label: GICS puts Alphabet and Meta in Communication Services and Amazon in Consumer Discretionary, yet all move with the tech giants (QQQ). A sector ETF that holds a lot of the stock itself scores higher partly for that reason.</p></div>
        <div class="panel"><div class="kicker" style="color:var(--dim)">Moves most like · ${m.compared} S&amp;P 500 companies compared in ${(m.searched || [m.sector]).join(", ")}</div>
          <table class="tbl" style="margin-top:10px"><tr><th>Company</th><th style="text-align:left">Industry</th><th>Correlation</th></tr>
          ${m.twins.map(w => `<tr><td><b>${w.ticker}</b> · ${w.name}</td><td style="text-align:left;font-family:var(--sans)">${w.industry}${w.same_industry ? " · <span class='up'>same industry</span>" : w.sector !== m.sector ? ` · <span style="color:var(--dim)">${w.sector}</span>` : ""}</td>
            <td>${F.n(w.correlation, 2)}</td></tr>`).join("")}</table>
          <p class="note">Correlation of daily returns, ${s.from} to ${s.to}: 1 = always move together, 0 = unrelated. Above 0.6 is a close twin.</p></div></div>`;
    } catch (e) { el.innerHTML = UI.err(e); }
  }

  const BK = () => last && last.kind === "bank";
  const FCFB = [["normalised", "Normalised"], ["latest", "Last 12 months"], ["avg3", "3-year average"]];
  // banks: growth dials act on book value, plus a long-run ROE dial (excess-return model)
  const RAMP = d => d && d.fcf_mode && d.fcf_mode.mode === "ramp";
  const dialsFor = d => d.kind !== "bank" ? (!RAMP(d) ? DIALS : [...DIALS.map(dl => dl.k === "g0"
      ? { ...dl, name: "Next-year revenue growth", means: "No positive cash flow yet: the model grows revenue, and cash flow = revenue × margin." }
      : dl.k === "fade" ? { ...dl, means: "How much revenue growth slows each year." } : dl),
    { k: "margin_lr", name: "Long-run cash margin", lib: "free-cash-flow-base", min: 0.01, max: 0.4, step: 0.0025, fmt: v => F.pct(v, 1),
      means: "Free cash flow as a share of revenue from year 5 on. The margin moves there in a straight line from today's." }]) : [...DIALS.map(dl => dl.k === "g0"
      ? { ...dl, name: "Next-year book value growth", lib: "book-value", means: "How fast the bank's book value (shareholders' equity) grows in year 1." }
      : dl.k === "fade" ? { ...dl, means: "How much book value growth slows each year." } : dl),
    { k: "roe_lr", name: "Long-run ROE", lib: "return-on-equity", min: 0, max: 0.4, step: 0.0025, fmt: v => F.pct(v, 2),
      means: "Return on equity from year 5 on. Default: half of today's edge over the cost of equity lasts; below it, ROE recovers to it." }];
  const GD = () => (last && last.growth_default) || { g0: 0.08, fade: 0.01, source: "analyst assumption" };
  const cur_ = dl => (dl.k === "g0" || dl.k === "fade") && S[dl.k] === -1 ? GD()[dl.k] : dl.k === "beta" ? (S.beta || dataBeta || 1) : dl.k === "roe_lr" ? (S.roe_lr || (last && last.bank && last.bank.roe_lr_default) || 0.1) : dl.k === "margin_lr" ? (S.margin_lr || (RAMP(last) && last.fcf_mode.target_default) || 0.1) : S[dl.k];
  function syncDial(el, dl) {
    const v = cur_(dl), def = dl.k === "g0" || dl.k === "fade" ? GD()[dl.k] : dl.k === "beta" ? dataBeta : dl.k === "roe_lr" ? last && last.bank && last.bank.roe_lr_default : dl.k === "margin_lr" ? RAMP(last) && last.fcf_mode.target_default : DEF[dl.k];
    UI.$(".v", el).textContent = dl.fmt(v); UI.$("input", el).value = v;
    const changed = def != null && Math.abs(v - def) > 1e-9;
    el.classList.toggle("changed", changed);
    UI.$(".src", el).textContent = changed ? `changed · default ${dl.fmt(def)}` : (dl.k === "g0" || dl.k === "fade") && !BK() ? GD().source : SRC[dl.k];
  }
  const rerun = UI.debounce(() => run(false), 280);

  // ---------------------------------------------------------------- live parts
  function update(d) {
    UI.$$(".live").forEach(n => (n.style.opacity = 1));
    const up = d.upside, cur = d.currency && d.currency !== "USD" ? d.currency + " " : "$";
    const fv = d.dcf.value_per_share;
    if (d.kind === "bank") return updateBank(d, up, cur, fv);
    if (d.fcf_mode && UI.$("#fcfnote")) UI.$("#fcfnote").innerHTML = `<b style="color:var(--latte)">Negative cash flow, so a different starting point:</b> ${d.fcf_mode.text}`;
    UI.$("#tiles").innerHTML =
      UI.tile("Share price", cur + d.price.toFixed(2), d.synthetic ? "synthetic" : "last close") +
      (fv >= 0 ? UI.tile(UI.lib("discounted-cash-flow-dcf", "DCF value / share"), cur + fv.toFixed(2), `<span class="${up >= 0 ? "up" : "down"}">${F.spct(up, 0)} vs price</span>`, up >= 0 ? "hl ok" : "hl warn")
        : UI.tile(UI.lib("discounted-cash-flow-dcf", "DCF value / share"), "below 0", `<span class="down">debt and near-term cash burn outweigh all future cash flow (${cur}${fv.toFixed(2)})</span>`, "hl warn")) +
      UI.tile(UI.lib("wacc", "WACC"), F.pct(d.wacc, 2), "discount rate") +
      UI.tile(UI.lib("terminal-value-share", "Terminal value share"), F.pct(d.dcf.tv_share, 0), d.dcf.tv_share > 0.75 ? "high: rests on the far future" : "of enterprise value", d.dcf.tv_share > 0.75 ? "warn" : "") +
      UI.tile(UI.lib("reverse-dcf", "Price implies growth"), F.pct(d.implied_growth, 1), "a year, for 5 years");

    // assumption chain: Rf + β·ERP = Ke → WACC → value
    const ev = d.inputs.debt + d.price * d.inputs.shares, ew = d.price * d.inputs.shares / ev;
    UI.$("#chain").innerHTML = `<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;font-family:var(--mono);font-size:13px">
      ${chip("Risk-free", F.pct(S.rf, 2))}<span>+</span>${chip("β", (S.beta || dataBeta).toFixed(2))}<span>×</span>${chip("ERP", F.pct(S.erp, 2))}<span>=</span>
      ${chip(UI.lib("cost-of-equity-capm", "Cost of equity"), F.pct(d.ke, 2), 1)}<span>→ blend ${F.pct(ew, 0)} equity / ${F.pct(1 - ew, 0)} debt →</span>
      ${chip(UI.lib("wacc", "WACC"), F.pct(d.wacc, 2), 1)}<span>→ discount 5y FCF + terminal →</span>
      ${chip("Value / share", cur + fv.toFixed(2), 2)}</div>`;
    UI.$("#gpath").innerHTML = d.growth_path.map((g, i) => `<div style="flex:1;text-align:center">
      <div style="height:70px;display:flex;align-items:flex-end;justify-content:center"><div style="width:60%;height:${Math.min(70, Math.max(4, Math.abs(g) / Math.max(0.25, ...d.growth_path.map(Math.abs)) * 70))}px;border-radius:6px;background:${g >= 0 ? "var(--accent)" : "var(--bad)"};box-shadow:0 0 14px rgba(var(--accent-rgb),.4)"></div></div>
      <div class="mono" style="margin-top:6px">${F.pct(g, 1)}</div><div class="note">Year ${i + 1}</div></div>`).join("") +
      `<div style="flex:1;text-align:center;border-left:1px dashed var(--line-2)"><div style="height:70px;display:flex;align-items:flex-end;justify-content:center"><div style="width:60%;height:${Math.min(70, Math.max(4, S.g / Math.max(0.25, ...d.growth_path.map(Math.abs)) * 70))}px;border-radius:6px;background:var(--latte)"></div></div><div class="mono" style="margin-top:6px">${F.pct(S.g, 1)}</div><div class="note">forever</div></div>`;

    // bridge
    const nd = d.inputs.debt - d.inputs.cash;
    Charts.bridge(UI.$("#bridge"), [
      ...d.dcf.pv_fcf_years.map((v, i) => ({ label: "Y" + (i + 1), value: v, sub: "PV FCF" })),
      { label: "Terminal", value: d.dcf.pv_terminal, sub: "PV" },
      { label: "Enterprise", value: d.dcf.enterprise_value, total: true, sub: "value" },
      { label: "Net debt", value: -nd, sub: nd >= 0 ? "minus" : "plus cash" },
      { label: "Equity", value: d.dcf.equity_value, total: true, sub: "value" },
    ], { fmt: v => F.big(v, cur.trim() === "$" ? "$" : "") });
    UI.$("#bridgeNote").innerHTML = `Equity value ${F.big(d.dcf.equity_value)} ÷ ${F.big(d.inputs.shares, "")} shares = <b class="mono" style="color:var(--accent)">${cur}${fv.toFixed(2)} per share</b>`;

    // sensitivity heat table
    const sv = d.sens.data.flat(), lo = Math.min(...sv), hi = Math.max(...sv);
    const heat = v => { const t = (v - lo) / (hi - lo || 1); return `rgba(${Math.round(239 - t * 80)},${Math.round(125 + t * 83)},${Math.round(108 + t * 30)},${0.18 + t * 0.32})`; };
    UI.$("#sens").innerHTML = `<table class="tbl heat"><tr><th>WACC \\ g</th>${d.sens.columns.map(c => `<th style="text-align:center">${c}</th>`).join("")}</tr>
      ${d.sens.index.map((r, i) => `<tr><td class="mono">${r}</td>${d.sens.data[i].map((v, j) => `<td class="${i === 1 && j === 1 ? "base" : ""}" style="background:${heat(v)}">${v.toFixed(2)}</td>`).join("")}</tr>`).join("")}</table>
      <p class="note">Outlined = base case. Price today ${cur}${d.price.toFixed(2)}. Spread ${F.pct((hi - lo) / fv, 0)} of base value across this grid.</p>`;

    // football field
    const imp = Object.values(d.implied).filter(v => v != null);
    const rows = [
      { label: "DCF sensitivity", lo, hi, color: C.caramel },
      { label: "Bear → Bull", lo: Math.min(d.scenarios.Bear, d.scenarios.Bull), hi: Math.max(d.scenarios.Bear, d.scenarios.Bull), color: C.latte },
    ];
    if (imp.length) rows.push({ label: "Peer multiples", lo: Math.min(...imp), hi: Math.max(...imp), color: C.cinnamon });
    Charts.ranges(UI.$("#ff"), rows, { marker: { value: d.price, label: "Price " + cur + d.price.toFixed(2) }, fmt: v => cur + v.toFixed(0) });

    // comps
    const cc = d.comps;
    const med = cc.columns.map((_, j) => { const v = cc.data.map(r => r[j]).filter(x => x != null).sort((a, b) => a - b); const m = v.length; return m ? (m % 2 ? v[(m - 1) / 2] : (v[m / 2 - 1] + v[m / 2]) / 2) : null; });
    const fmtC = (c, v) => c === "mkt_cap" || c === "ev" ? F.big(v) : F.x(v);
    const head = { mkt_cap: "Market cap", ev: "Enterprise value" };
    UI.$("#comps").innerHTML = `<table class="tbl"><tr><th>Company</th>${cc.columns.map(c => `<th>${head[c] || c}</th>`).join("")}</tr>
      ${cc.index.map((n, i) => `<tr><td class="mono">${n}</td>${cc.data[i].map((v, j) => `<td>${fmtC(cc.columns[j], v)}</td>`).join("")}</tr>`).join("")}
      <tr class="strong"><td>Median</td>${med.map((v, j) => `<td style="color:var(--accent)">${fmtC(cc.columns[j], v)}</td>`).join("")}</tr>
      <tr><td><b>${d.ticker}</b> (target)</td><td>${F.big(d.ratios["Market cap"])}</td><td>${F.big(d.ratios["Enterprise value"])}</td>
        ${["EV/EBITDA", "P/E", "EV/Sales"].map(k => `<td>${F.x(d.ratios[k])}</td>`).join("")}</tr>
      <tr><td>Implied price at peer median</td><td></td><td></td>${["EV/EBITDA", "P/E", "EV/Sales"].map(k => `<td style="color:var(--cream)">${d.implied[k] != null ? cur + d.implied[k].toFixed(2) : "—"}</td>`).join("")}</tr></table>`;

    // tear sheet
    UI.$("#paper").innerHTML = `<div style="display:flex;justify-content:space-between;align-items:start;gap:20px;flex-wrap:wrap">
        <div><span class="badge">${d.synthetic ? "SYNTHETIC" : "RESEARCH NOTE"}</span><h3 style="margin-top:10px">${d.name}</h3>
        <div class="k" style="margin-top:4px">${d.ticker} · ${new Date().toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}</div></div>
        <div style="text-align:right"><div class="k">Fair value (DCF)</div><div class="v" style="font-size:30px">${cur}${fv.toFixed(2)}</div><div class="k" style="color:${up >= 0 ? "#3e7a2c" : "#b0412f"}">${F.spct(up, 0)} vs ${cur}${d.price.toFixed(2)}</div></div></div>
      <div class="row">${[["WACC", F.pct(d.wacc, 2)], ["Terminal g", F.pct(S.g, 1)], ["Bear / Bull", `${d.scenarios.Bear.toFixed(0)} / ${d.scenarios.Bull.toFixed(0)}`],
        ["P/E", F.x(d.ratios["P/E"])], ["EV/EBITDA", F.x(d.ratios["EV/EBITDA"])], ["ROE", F.pct(d.ratios.ROE, 1)]].map(([k, v]) => `<div><div class="k">${k}</div><div class="v">${v}</div></div>`).join("")}</div>
      ${md(d.tear_sheet.replace(/^# .*\n/, "").replace(/^\*Data:.*\n/m, ""))}`;

    // fair-value lines on the desk chart
    if (chart && S.view === "desk") chart.setFair(d);
  }
  function updateBank(d, up, cur, fv) {
    const b = d.bank, r = d.ratios;
    UI.$("#tiles").innerHTML =
      UI.tile("Share price", cur + d.price.toFixed(2), "last close") +
      UI.tile(UI.lib("excess-return-model", "Value / share"), cur + fv.toFixed(2), `<span class="${up >= 0 ? "up" : "down"}">${F.spct(up, 0)} vs price</span> · excess-return model`, up >= 0 ? "hl ok" : "hl warn") +
      UI.tile(UI.lib("cost-of-equity-capm", "Cost of equity"), F.pct(d.ke, 2), "discount rate · no WACC for banks") +
      UI.tile(UI.lib("price-to-book", "Price / book"), F.x(r["P/B"], 2), `book value ${cur}${F.n(r["Book value / share"], 2)} a share`) +
      UI.tile(UI.lib("return-on-equity", "Price implies ROE"), F.pct(b.implied_roe, 1), `a lasting ROE · today ${F.pct(b.roe, 1)}`, b.implied_roe > b.roe + 0.03 ? "warn" : "");
    UI.$("#chain").innerHTML = `<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;font-family:var(--mono);font-size:13px">
      ${chip("Risk-free", F.pct(S.rf, 2))}<span>+</span>${chip("β", (S.beta || dataBeta).toFixed(2))}<span>×</span>${chip("ERP", F.pct(S.erp, 2))}<span>=</span>
      ${chip(UI.lib("cost-of-equity-capm", "Cost of equity"), F.pct(d.ke, 2), 1)}<span>→ ROE ${F.pct(b.roe, 1)} fading to ${F.pct(b.roe_lr, 1)} →</span>
      ${chip("Book value", F.big(b.book_value))}<span>+ PV of profit above the cost of equity →</span>
      ${chip("Value / share", cur + fv.toFixed(2), 2)}</div>`;
    UI.$("#gpath").innerHTML = d.growth_path.map((g, i) => `<div style="flex:1;text-align:center">
      <div style="height:70px;display:flex;align-items:flex-end;justify-content:center"><div style="width:60%;height:${Math.min(70, Math.max(4, Math.abs(g) / Math.max(0.25, ...d.growth_path.map(Math.abs)) * 70))}px;border-radius:6px;background:${g >= 0 ? "var(--accent)" : "var(--bad)"}"></div></div>
      <div class="mono" style="margin-top:6px">${F.pct(g, 1)}</div><div class="note">Year ${i + 1} · ROE ${F.pct(b.roe_path[i], 1)}</div></div>`).join("") +
      `<div style="flex:1;text-align:center;border-left:1px dashed var(--line-2)"><div style="height:70px;display:flex;align-items:flex-end;justify-content:center"><div style="width:60%;height:${Math.min(70, Math.max(4, S.g / Math.max(0.25, ...d.growth_path.map(Math.abs)) * 70))}px;border-radius:6px;background:var(--latte)"></div></div><div class="mono" style="margin-top:6px">${F.pct(S.g, 1)}</div><div class="note">forever · ROE ${F.pct(b.roe_lr, 1)}</div></div>`;
    Charts.bridge(UI.$("#bridge"), [
      { label: "Book", value: b.book_value, sub: "today" },
      ...d.dcf.pv_fcf_years.map((v, i) => ({ label: "Y" + (i + 1), value: v, sub: "PV excess" })),
      { label: "Terminal", value: d.dcf.pv_terminal, sub: "PV" },
      { label: "Equity", value: d.dcf.equity_value, total: true, sub: "value" },
    ], { fmt: v => F.big(v, cur.trim() === "$" ? "$" : "") });
    UI.$("#bridgeNote").innerHTML = `Book value + the present value of profits above the ${F.pct(d.ke, 1)} shareholders require = ${F.big(d.dcf.equity_value)} ÷ ${F.big(d.inputs.shares, "")} shares = <b class="mono" style="color:var(--accent)">${cur}${fv.toFixed(2)} per share</b>`;
    const sv = d.sens.data.flat(), lo = Math.min(...sv), hi = Math.max(...sv);
    const heat = v => { const t = (v - lo) / (hi - lo || 1); return `rgba(${Math.round(239 - t * 80)},${Math.round(125 + t * 83)},${Math.round(108 + t * 30)},${0.18 + t * 0.32})`; };
    UI.$("#sens").innerHTML = `<table class="tbl heat"><tr><th>Ke \\ g</th>${d.sens.columns.map(c => `<th style="text-align:center">${c}</th>`).join("")}</tr>
      ${d.sens.index.map((rr, i) => `<tr><td class="mono">${rr}</td>${d.sens.data[i].map((v, j) => `<td class="${i === 1 && j === 1 ? "base" : ""}" style="background:${heat(v)}">${v.toFixed(2)}</td>`).join("")}</tr>`).join("")}</table>
      <p class="note">Outlined = base case. Price today ${cur}${d.price.toFixed(2)}.</p>`;
    const imp = Object.values(d.implied).filter(v => v != null);
    const rows = [{ label: "Excess-return sensitivity", lo, hi, color: C.caramel },
      { label: "Bear → Bull", lo: Math.min(d.scenarios.Bear, d.scenarios.Bull), hi: Math.max(d.scenarios.Bear, d.scenarios.Bull), color: C.latte }];
    if (imp.length) rows.push({ label: "Peer P/E and P/B", lo: Math.min(...imp), hi: Math.max(...imp), color: C.cinnamon });
    Charts.ranges(UI.$("#ff"), rows, { marker: { value: d.price, label: "Price " + cur + d.price.toFixed(2) }, fmt: v => cur + v.toFixed(0) });
    const cc = d.comps, med = cc.columns.map((_, j) => { const v = cc.data.map(x => x[j]).filter(x => x != null && (cc.columns[j] === "ROE" || x > 0)).sort((a, z) => a - z); const m = v.length; return m ? (m % 2 ? v[(m - 1) / 2] : (v[m / 2 - 1] + v[m / 2]) / 2) : null; });
    const fmtC = (c, v) => c === "mkt_cap" ? F.big(v) : c === "ROE" ? F.pct(v, 1) : c === "P/B" ? F.x(v, 2) : F.x(v);
    UI.$("#comps").innerHTML = `<table class="tbl"><tr><th>Company</th><th>Market cap</th><th>P/E</th><th>P/B</th><th>ROE</th></tr>
      ${cc.index.map((n, i) => `<tr><td class="mono">${n}</td>${cc.data[i].map((v, j) => `<td>${fmtC(cc.columns[j], v)}</td>`).join("")}</tr>`).join("")}
      <tr class="strong"><td>Median</td>${med.map((v, j) => `<td style="color:var(--accent)">${fmtC(cc.columns[j], v)}</td>`).join("")}</tr>
      <tr><td><b>${d.ticker}</b> (target)</td><td>${F.big(r["Market cap"])}</td><td>${F.x(r["P/E"])}</td><td>${F.x(r["P/B"], 2)}</td><td>${F.pct(r.ROE, 1)}</td></tr>
      <tr><td>Implied price at peer median</td><td></td>${["P/E", "P/B"].map(k => `<td style="color:var(--cream)">${d.implied[k] != null ? cur + d.implied[k].toFixed(2) : "—"}</td>`).join("")}<td></td></tr></table>
      <p class="note">Banks are compared on price-to-earnings and price-to-book; EV/EBITDA does not apply (deposits are not debt financing). Loss-makers are left out of the P/E median.</p>`;
    UI.$("#paper").innerHTML = `<div style="display:flex;justify-content:space-between;align-items:start;gap:20px;flex-wrap:wrap">
        <div><span class="badge">RESEARCH NOTE</span><h3 style="margin-top:10px">${d.name}</h3>
        <div class="k" style="margin-top:4px">${d.ticker} · ${new Date().toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}</div></div>
        <div style="text-align:right"><div class="k">Fair value (excess return)</div><div class="v" style="font-size:30px">${cur}${fv.toFixed(2)}</div><div class="k" style="color:${up >= 0 ? "#3e7a2c" : "#b0412f"}">${F.spct(up, 0)} vs ${cur}${d.price.toFixed(2)}</div></div></div>
      <div class="row">${[["Cost of equity", F.pct(d.ke, 2)], ["Terminal g", F.pct(S.g, 1)], ["Bear / Bull", `${d.scenarios.Bear.toFixed(0)} / ${d.scenarios.Bull.toFixed(0)}`],
        ["P/E", F.x(r["P/E"])], ["P/B", F.x(r["P/B"], 2)], ["ROE", F.pct(r.ROE, 1)]].map(([k, v]) => `<div><div class="k">${k}</div><div class="v">${v}</div></div>`).join("")}</div>
      ${md(d.tear_sheet.replace(/^# .*\n/, "").replace(/^\*Data:.*\n/m, ""))}`;
    if (chart && S.view === "desk") chart.setFair(d);
  }
  const chip = (k, v, hl) => `<span style="display:inline-flex;flex-direction:column;padding:8px 12px;border-radius:12px;border:1px solid ${hl ? "rgba(var(--accent-rgb),.6)" : "var(--line-2)"};background:${hl === 2 ? "rgba(var(--accent-rgb),.2)" : "var(--glass)"};${hl ? "box-shadow:0 0 18px rgba(var(--accent-rgb),.2)" : ""}">
    <span style="font-size:10px;letter-spacing:.12em;text-transform:uppercase;color:var(--dim)">${k}</span><b style="font-size:16px;color:${hl ? "var(--accent)" : "var(--cream)"}">${v}</b></span>`;

  function md(t) {
    const inl = s => s.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\*(.+?)\*/g, "<i>$1</i>");
    let out = "", list = false;
    t.split("\n").forEach(l => {
      if (/^- /.test(l)) { if (!list) { out += "<ul>"; list = true; } out += `<li>${inl(l.slice(2))}</li>`; return; }
      if (list) { out += "</ul>"; list = false; }
      if (/^## /.test(l)) out += `<div class="k" style="margin-top:18px">${l.slice(3)}</div>`;
      else if (l.trim()) out += `<p>${inl(l)}</p>`;
    });
    return out + (list ? "</ul>" : "");
  }

  // ---------------------------------------------------------------- chart (TradingView Lightweight Charts / TradingView widget)
  function drawChart(d) {
    const box = UI.$("#cbox"); if (!box) return;
    if (chart) { chart.remove(); chart = null; }
    box.innerHTML = "";
    UI.$("#ctools").style.display = S.view === "desk" ? "flex" : "none";
    UI.$("#legend").style.display = S.view === "desk" ? "" : "none";
    if (S.view === "tv") {
      if (d.synthetic) { box.innerHTML = `<div class="loading" style="height:100%;animation:none">TradingView needs a real ticker.</div>`; return; }
      const wrap = UI.h(`<div class="tradingview-widget-container" style="height:100%;width:100%"><div class="tradingview-widget-container__widget" style="height:100%;width:100%"></div></div>`);
      const sc = document.createElement("script");
      sc.src = "https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js"; sc.async = true;
      sc.text = JSON.stringify({ autosize: true, symbol: d.ticker, interval: "D", timezone: "Etc/UTC", theme: "dark", style: "1", locale: "en",
        backgroundColor: "rgba(58, 40, 31, 1)", gridColor: "rgba(245, 233, 218, 0.06)", allow_symbol_change: true, withdateranges: true,
        hide_side_toolbar: false, details: true, studies: ["STD;SMA", "STD;RSI"], support_host: "https://www.tradingview.com" });
      wrap.appendChild(sc); box.appendChild(wrap); return;
    }
    if (!window.LightweightCharts) { box.innerHTML = UI.err("Chart library did not load (offline?)."); return; }
    const LW = LightweightCharts;
    const ch = LW.createChart(box, {
      autoSize: true,
      layout: { background: { type: "solid", color: "#3a281f" }, textColor: "#c4ab95", fontFamily: "IBM Plex Mono", fontSize: 11 },
      grid: { vertLines: { color: "rgba(245,233,218,.05)" }, horzLines: { color: "rgba(245,233,218,.05)" } },
      crosshair: { mode: LW.CrosshairMode.Normal, vertLine: { color: "rgba(241,214,162,.5)", labelBackgroundColor: "#6a4a39" }, horzLine: { color: "rgba(241,214,162,.5)", labelBackgroundColor: "#6a4a39" } },
      rightPriceScale: { borderColor: "rgba(245,233,218,.15)", scaleMargins: { top: 0.08, bottom: 0.22 } },
      timeScale: { borderColor: "rgba(245,233,218,.15)", rightOffset: 6, timeVisible: false },
    });
    const candles = ch.addCandlestickSeries({ upColor: "#9fd08a", downColor: "#ef7d6c", borderUpColor: "#9fd08a", borderDownColor: "#ef7d6c", wickUpColor: "#b6dca5", wickDownColor: "#f19a8c" });
    candles.setData(d.candles.map(({ time, open, high, low, close }) => ({ time, open, high, low, close })));
    const vol = ch.addHistogramSeries({ priceFormat: { type: "volume" }, priceScaleId: "vol", lastValueVisible: false, priceLineVisible: false });
    ch.priceScale("vol").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    vol.setData(d.candles.map(c => ({ time: c.time, value: c.volume, color: c.close >= c.open ? "rgba(159,208,138,.35)" : "rgba(239,125,108,.35)" })));
    const sma = n => d.candles.map((c, i) => i < n - 1 ? null : { time: c.time, value: d.candles.slice(i - n + 1, i + 1).reduce((s, x) => s + x.close, 0) / n }).filter(Boolean);
    const s50 = ch.addLineSeries({ color: "#eaa75a", lineWidth: 2, lastValueVisible: false, priceLineVisible: false, crosshairMarkerVisible: false });
    const s200 = ch.addLineSeries({ color: "#f1d6a2", lineWidth: 2, lineStyle: 0, lastValueVisible: false, priceLineVisible: false, crosshairMarkerVisible: false });
    s50.setData(sma(50)); s200.setData(sma(200));
    let fair = [];
    const legend = UI.$("#legend");
    const lastC = d.candles[d.candles.length - 1];
    const leg = c => { if (!c) return; const chg = c.close / c.open - 1;
      legend.innerHTML = `<b style="color:var(--cream)">${d.ticker}</b> · 1D &nbsp; O <b>${c.open.toFixed(2)}</b> H <b>${c.high.toFixed(2)}</b> L <b>${c.low.toFixed(2)}</b> C <b>${c.close.toFixed(2)}</b> <span class="${chg >= 0 ? "up" : "down"}">${F.spct(chg, 2)}</span>
        &nbsp; <span style="color:#eaa75a">— SMA50</span> <span style="color:#f1d6a2">— SMA200</span>`; };
    leg(lastC);
    ch.subscribeCrosshairMove(p => { const c = p && p.seriesData && p.seriesData.get(candles); leg(c || lastC); });
    chart = {
      remove: () => ch.remove(), ch, candles, s50, s200, vol,
      setFair(dd) {
        fair.forEach(l => candles.removePriceLine(l)); fair = [];
        if (!UI.$('[data-t="fair"]').classList.contains("on")) return;
        const add = (price, title, color, style) => fair.push(candles.createPriceLine({ price, color, lineWidth: 1, lineStyle: style, axisLabelVisible: true, title }));
        add(dd.dcf.value_per_share, "DCF value", "#eaa75a", 2);
        add(dd.scenarios.Bear, "Bear", "rgba(239,125,108,.8)", 3);
        add(dd.scenarios.Bull, "Bull", "rgba(159,208,138,.8)", 3);
      },
    };
    chart.setFair(last || d);
    applyToggles(); setRange();
  }
  function applyToggles() {
    if (!chart) return;
    const on = k => UI.$(`[data-t="${k}"]`).classList.contains("on");
    chart.s50.applyOptions({ visible: on("sma50") }); chart.s200.applyOptions({ visible: on("sma200") }); chart.vol.applyOptions({ visible: on("vol") });
    chart.ch.priceScale("right").applyOptions({ mode: on("log") ? LightweightCharts.PriceScaleMode.Logarithmic : LightweightCharts.PriceScaleMode.Normal });
    chart.setFair(last);
  }
  function setRange() {
    if (!chart || !last) return;
    const days = { "1M": 30, "3M": 91, "6M": 182, "1Y": 365, "3Y": 1095, "5Y": 1826 }[S.range];
    const end = last.candles[last.candles.length - 1].time, from = end - days * 86400;
    chart.ch.timeScale().setVisibleRange({ from: Math.max(from, last.candles[0].time), to: end });
  }

  window.Projects.equity = { render };
})();
