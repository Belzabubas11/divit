/* Project 02 — Statement Analysis Engine */
(function () {
  const { F, C } = Charts;
  const S = { source: "ticker", ticker: "GOOGL", period: "annual", cmp: "yoy", file: null, tab: "ratios" };
  let last = null;
  const RLIB = { "Gross margin": "profitability-ratios", "Operating margin": "profitability-ratios", "Net margin": "profitability-ratios", ROE: "profitability-ratios",
    ROA: "profitability-ratios", "Current ratio": "liquidity-ratios", "Debt/Equity": "leverage-ratios", "Interest coverage": "leverage-ratios",
    "DSO (days)": "dso-dio", "DIO (days)": "dso-dio", "Asset turnover": "efficiency-ratios", "Cash conversion (CFO/NI)": "cash-conversion", "Free cash flow": "the-cash-flow-statement",
    "Pre-tax margin": "profitability-ratios", "Efficiency ratio": "profitability-ratios", "Net interest share": "profitability-ratios",
    "Credit cost": "profitability-ratios", "Loans/Deposits": "liquidity-ratios", "Equity/Assets": "leverage-ratios", "Cash/Deposits": "liquidity-ratios" };
  const LOWER_BETTER = ["Debt/Equity", "DSO (days)", "DIO (days)", "Efficiency ratio", "Credit cost"];
  const PCT = ["Gross margin", "Operating margin", "Net margin", "ROE", "ROA", "Pre-tax margin", "Efficiency ratio", "Net interest share",
    "Credit cost", "Loans/Deposits", "Equity/Assets", "Cash/Deposits"];
  const fmtR = (k, v) => PCT.includes(k) ? F.pct(v, 1) : k.includes("days") ? F.n(v, 0) + "d" : k === "Free cash flow" ? F.big(v, "") : F.x(v, 2);

  function render(root) {
    root.innerHTML = `
      <section class="blk"><div class="panel glow">
        <div style="display:flex;gap:14px;align-items:end;flex-wrap:wrap">
          <div class="field"><label>Data source</label><div id="src"></div></div>
          <div id="srcIn" style="display:flex;gap:10px;align-items:end;flex:1;min-width:280px"></div>
          <button class="btn primary" id="go">Analyse ↗</button>
        </div></div></section>
      <div id="st"></div>${UI.disclaimer}`;
    UI.seg(UI.$("#src"), [["ticker", "Ticker"], ["upload", "Upload file"], ["healthy", "Healthy sample"], ["troubled", "Troubled sample"]], S.source, v => { S.source = v; srcInputs(); if (v === "healthy" || v === "troubled") run(); });
    UI.$("#go").onclick = run;
    srcInputs(); run();
  }

  function srcInputs() {
    const el = UI.$("#srcIn");
    if (S.source === "ticker") {
      el.innerHTML = `<div class="field" style="width:180px"><label>Ticker</label><input class="input mono" id="stk" value="${S.ticker}"></div>
        <div class="field"><label>Period</label><div id="per"></div></div>
        <span class="note" style="padding-bottom:12px">${S.period === "quarter"
          ? "The last 8 quarters from the company's 10-Q / 10-K filings (SEC), so each recent quarter can be compared with the same quarter a year earlier"
          : "The last 5 years from the company's 10-K filings (SEC)"} · non-US companies: Yahoo Finance</span>`;
      UI.$("#stk").addEventListener("keydown", e => e.key === "Enter" && run());
      UI.seg(UI.$("#per"), [["annual", "Annual"], ["quarter", "Quarterly"]], S.period, v => { S.period = v; srcInputs(); run(); });
    } else if (S.source === "upload") {
      el.innerHTML = `<label class="dropzone" id="dz" style="flex:1">${S.file ? "📄 " + S.file.name : "Drop a CSV or Excel file here, or click to choose"}
        <input type="file" accept=".csv,.xlsx,.xls" hidden id="fin"></label>
        <a class="btn ghost" href="/api/statements/template">Template (.csv)</a>`;
      const dz = UI.$("#dz"), fin = UI.$("#fin");
      fin.onchange = () => { S.file = fin.files[0]; srcInputs(); };
      dz.ondragover = e => { e.preventDefault(); dz.classList.add("drag"); };
      dz.ondragleave = () => dz.classList.remove("drag");
      dz.ondrop = e => { e.preventDefault(); S.file = e.dataTransfer.files[0]; srcInputs(); run(); };
    } else el.innerHTML = `<span class="note" style="padding-bottom:12px">Invented five-year company — ${S.source === "healthy" ? "steady and clean" : "growing, but with problems hidden in the details"}. Synthetic, never quote as real.</span>`;
  }

  function form() {
    const fd = new FormData(); fd.append("source", S.source);
    if (S.source === "ticker") { S.ticker = (UI.$("#stk")?.value || S.ticker).trim().toUpperCase(); fd.append("ticker", S.ticker); fd.append("period", S.period); }
    if (S.source === "upload" && S.file) fd.append("file", S.file);
    return fd;
  }

  async function run() {
    const out = UI.$("#st");
    if (S.source === "upload" && !S.file) { out.innerHTML = `<div class="note" style="margin-top:20px">Choose a file first. Rows needed: download the template to see the 20 line items.</div>`; return; }
    out.innerHTML = UI.loading(S.source === "ticker" ? `Reading ${UI.$("#stk")?.value || S.ticker}'s statements` : "Running the engine");
    try { last = await UI.api("/api/statements", { method: "POST", body: form() }); paint(out, last); }
    catch (e) { out.innerHTML = UI.err(e); }
  }

  function paint(out, d) {
    const yrs = d.years, L = yrs[yrs.length - 1], P = yrs[yrs.length - 2];
    const s = (row, y) => d.statements.data[d.statements.index.indexOf(row)][yrs.indexOf(y)];
    const r = (row, y = L) => d.ratios.data[d.ratios.index.indexOf(row)][yrs.indexOf(y)];
    const fz = d.piotroski[L], z = d.altman_z[L];
    const zone = z == null ? "—" : z > 3 ? "safe" : z > 1.8 ? "grey zone" : "distress";
    const Q = d.period === "quarter", YA = Q && yrs.length >= 5 ? yrs[yrs.length - 5] : null;   // same quarter a year earlier
    const lbl = y => y.replace("FY", "");
    const BK = d.kind === "bank";
    out.innerHTML = `
      <section class="blk fade-in">
        <div class="blk-h"><h2>${d.name}</h2><span class="sub mono">${Q ? `latest quarter ${L} · ${yrs[0]} – ${L}` : `${yrs[0]} – ${L}`}</span>
          <span class="right">${d.synthetic ? `<span class="chip syn">Synthetic data — invented</span>` : `<span class="chip">Live · ${(d.source || "Yahoo Finance").split(" · ")[0]} · ${Q ? "quarterly" : "annual"}</span>`}</span></div>
        ${BK ? `<div class="grid g5">
          ${UI.tile(UI.lib("profitability-ratios", "Return on equity"), F.pct(r("ROE"), 1), "net income ÷ equity" + (Q ? " · annualised" : ""), r("ROE") >= 0.1 ? "ok" : r("ROE") < 0.05 ? "warn" : "")}
          ${UI.tile(UI.lib("profitability-ratios", "Efficiency ratio"), F.pct(r("Efficiency ratio"), 0), "costs per $ of revenue · lower is leaner", r("Efficiency ratio") > 0.65 ? "warn" : r("Efficiency ratio") < 0.55 ? "ok" : "")}
          ${UI.tile(UI.lib("red-flag-rules", "Red flags"), d.flags.length, d.flags.length ? "rules fired in " + L + (YA ? " vs " + YA : "") : "none fired", d.flags.length ? "warn hl" : "ok")}
          ${Q ? UI.tile(UI.lib("growth-cagr", "Revenue YoY"), F.spct(d.cagr.Revenue, 1), YA ? `${L} vs ${YA}` : "needs 5 quarters", d.cagr.Revenue < 0 ? "warn" : "")
             : UI.tile(UI.lib("growth-cagr", "Revenue CAGR"), F.pct(d.cagr.Revenue, 1), "a year, " + yrs.length + " years")}
          ${UI.tile(UI.lib("leverage-ratios", "Equity / assets"), F.pct(r("Equity/Assets"), 1), "capital cushion", r("Equity/Assets") < 0.06 ? "warn" : "")}`
        : (() => {                                   // the six numbers an analyst reads first
          const B = P;                                 // quarterly: vs the quarter before; annual: vs the year before
          const est = !Q && d.estimate;                // annual: the year in progress, actual quarters + analyst consensus
          const om = y => s("Operating Income", y) / s("Revenue", y);
          const fcf = y => s("Operating Cash Flow", y) - s("Capex", y);
          const eps = y => s("Net Income", y) / s("Shares", y);
          const g = B ? s("Revenue", L) / s("Revenue", B) - 1 : null;
          const dm = B ? (om(L) - om(B)) * 100 : null;
          const eg = B && eps(B) > 0 ? eps(L) / eps(B) - 1 : null;
          const inv = (d.investments || {})[L] || 0;  // marketable securities count as cash here
          const nc = s("Cash", L) + inv - s("Total Debt", L);
          const vs = B ? `${L} vs ${B}` : "needs an earlier period";
          const rng = a => a[0] === a[1] ? a[0] : a[0].slice(-4) === a[1].slice(-4) ? `${a[0].slice(0, 2)}–${a[1]}` : `${a[0]}–${a[1]}`;
          const tiles = [];
          // 1 · revenue growth
          if (est && est.revenue_growth != null)
            tiles.push(UI.tile(UI.lib("growth-cagr", `Revenue growth · ${est.year} projected`), F.spct(est.revenue_growth, 1),
              `${est.year} projected vs ${L}: ${rng(est.quarters)} actual ${F.big(est.ytd_revenue)} + analyst consensus ${F.big(est.rest_revenue)} (${est.analysts} analysts)` +
              (est.last_q_ya ? ` · ${est.last_q} vs ${est.last_q_ya}: ${F.spct(est.last_q_growth, 1)}` : ""),
              est.revenue_growth < 0 ? "warn" : est.revenue_growth > 0.1 ? "ok" : ""));
          else if (est && est.prev_revenue)
            tiles.push(UI.tile(UI.lib("growth-cagr", `Revenue growth · ${est.year} so far`), F.spct(est.ytd_revenue / est.prev_revenue - 1, 1),
              `${rng(est.quarters)} vs ${rng(est.quarters_prev)} · no analyst projection available` +
              (est.last_q_ya ? ` · ${est.last_q} vs ${est.last_q_ya}: ${F.spct(est.last_q_growth, 1)}` : ""), est.ytd_revenue < est.prev_revenue ? "warn" : ""));
          else
            tiles.push(UI.tile(UI.lib("growth-cagr", "Revenue growth"), F.spct(g, 1),
              vs + (Q ? (YA ? ` · vs ${YA}: ${F.spct(d.cagr.Revenue, 1)}` : "") : ` · ${F.pct(d.cagr.Revenue, 1)} a year ${lbl(yrs[0])}–${lbl(L)}`), g < 0 ? "warn" : g > 0.1 ? "ok" : ""));
          // 2 · operating margin
          if (est && est.prev_revenue) {
            const m1 = est.ytd_op / est.ytd_revenue, m0 = est.prev_op / est.prev_revenue, dd = (m1 - m0) * 100;
            tiles.push(UI.tile(UI.lib("profitability-ratios", `Operating margin · ${est.year} so far`), F.pct(m1, 1),
              `${rng(est.quarters)}: ${dd >= 0 ? "+" : "−"}${Math.abs(dd).toFixed(1)} pts vs ${rng(est.quarters_prev)}`, dd < -2 ? "warn" : dd > 1 ? "ok" : ""));
          } else
            tiles.push(UI.tile(UI.lib("profitability-ratios", "Operating margin"), F.pct(om(L), 1), dm == null ? "operating profit ÷ revenue" : `${dm >= 0 ? "+" : "−"}${Math.abs(dm).toFixed(1)} pts vs ${B}`, dm < -2 ? "warn" : dm > 1 ? "ok" : ""));
          // 3 · free cash flow
          if (est && est.prev_revenue)
            tiles.push(UI.tile(UI.lib("the-cash-flow-statement", `Free cash flow · ${est.year} so far`), F.big(est.ytd_fcf),
              `${rng(est.quarters)} · ${F.pct(est.ytd_fcf / est.ytd_revenue, 1)} of revenue · ${F.big(est.prev_fcf)} in ${rng(est.quarters_prev)}`, est.ytd_fcf < 0 ? "warn hl" : ""));
          else
            tiles.push(UI.tile(UI.lib("the-cash-flow-statement", "Free cash flow"), F.big(fcf(L)), `${F.pct(fcf(L) / s("Revenue", L), 1)} of revenue · operating cash − capex`, fcf(L) < 0 ? "warn hl" : ""));
          // 4 · EPS growth
          if (est && est.eps_growth != null)
            tiles.push(UI.tile(UI.lib("p-e-ev-ebitda", `EPS growth · ${est.year} projected`), F.spct(est.eps_growth, 1),
              `analyst consensus $${F.n(est.eps, 2)} a share vs $${F.n(est.eps_year_ago, 2)} in ${L} (${est.eps_analysts} analysts)` + (est.one_off ? " · this year includes one-off gains (net income far above operating profit)" : ""), est.eps_growth < 0 ? "warn" : est.eps_growth > 0.1 ? "ok" : ""));
          else if (est && est.prev_eps > 0)
            tiles.push(UI.tile(UI.lib("p-e-ev-ebitda", `EPS growth · ${est.year} so far`), F.spct(est.ytd_eps / est.prev_eps - 1, 1),
              `≈ $${F.n(est.ytd_eps, 2)} a share in ${rng(est.quarters)} vs $${F.n(est.prev_eps, 2)}` +
              (est.one_off ? " · net income was far above operating profit: one-off gains, e.g. on investments" : " · net income ÷ shares"),
              est.ytd_eps < est.prev_eps ? "warn" : ""));
          else
            tiles.push(UI.tile(UI.lib("p-e-ev-ebitda", "EPS growth"), eg == null ? "—" : F.spct(eg, 1), `≈ $${F.n(eps(L), 2)} a share vs $${B ? F.n(eps(B), 2) : "—"}` + ([L, B].filter(y => y && s("Net Income", y) > 1.2 * s("Operating Income", y)).map(y => ` · ${y} net income was far above operating profit: one-off gains, e.g. on investments`)[0] || " · net income ÷ shares"), eg < 0 ? "warn" : eg > 0.1 ? "ok" : ""));
          // 5 · return on equity
          tiles.push(UI.tile(UI.lib("profitability-ratios", "Return on equity"), F.pct(r("ROE"), 1), "net income ÷ equity" + (Q ? " · annualised" : ` · ${L}`), r("ROE") >= 0.15 ? "ok" : r("ROE") < 0.05 ? "warn" : ""));
          // 6 · net cash: the latest balance sheet
          const NC = est ? est.net_cash : nc, cs = est ? est.cash : s("Cash", L), iv = est ? est.investments : inv, db = est ? est.debt : s("Total Debt", L);
          tiles.push(UI.tile(UI.lib("leverage-ratios", NC >= 0 ? "Net cash" : "Net debt"), F.big(Math.abs(NC)),
            `${est ? "at " + est.last_q + " · " : ""}cash ${F.big(cs)}${iv ? " + investments " + F.big(iv) : ""} − debt ${F.big(db)}`, NC >= 0 ? "ok" : ""));
          return `<div class="grid g3">${tiles.join("")}`;
        })()}
        </div>
      </section>
      <section class="blk fade-in grid g2">
        <div class="panel"><div class="kicker" style="color:var(--dim)">Where each dollar of revenue went</div><div id="revmix" class="chart" style="margin-top:14px"></div></div>
        <div class="panel ${d.flags.length ? "" : "glow"}"><div class="kicker" style="color:var(--dim)">Analyst note</div>
          <p style="line-height:1.65;color:#ead9c6">${d.narrative}</p>
          ${d.flags.length ? d.flags.map(f => `<div class="flag">${f}</div>`).join("") : `<div class="okmsg">No rule fired. Still read the notes to the accounts.</div>`}
          ${(d.filings || []).length ? `<p class="note">Source filings: ${d.filings.slice(-4).map(f => f.url
              ? `<a href="${f.url}" target="_blank" rel="noopener">${f.period} · ${f.form}${f.derived ? " (Q4 = year − 9 months)" : ""}</a>`
              : `${f.period} · ${f.form}`).join(" · ")}</p>` : ""}
          ${(d.data_notes || []).map(n => `<p class="note">ⓘ ${n}</p>`).join("")}
          ${d.balance.length ? `<div class="flag">Balance check: ${d.balance.join("; ")}</div>` : `<p class="note">✓ ${UI.lib("balance-check", "Balance check")}: assets = liabilities + equity in every year.</p>`}</div>
      </section>
      <section class="blk fade-in grid g3">
        ${BK ? `<div class="panel" style="grid-column:span 2"><div class="kicker" style="color:var(--dim)">Bank lens · ${L}</div>
          <table class="tbl" style="margin-top:10px">${[["Loans/Deposits", "how much of the deposits is lent out"], ["Credit cost", "provisions for bad loans ÷ loans"],
            ["Net interest share", "revenue from the lending spread"], ["Cash/Deposits", "cash on hand vs deposits"], ["ROA", "net income ÷ assets" + (Q ? ", annualised" : "")]]
            .map(([k, w]) => `<tr><td>${k}</td><td>${fmtR(k, r(k))}</td><td class="note" style="text-align:left">${w}</td></tr>`).join("")}</table>
          <p class="note">Banks are read differently: money is their raw material, so cost of sales, inventory, Altman Z and Piotroski F do not apply.</p></div>` : `
        <div class="panel" style="text-align:center"><div class="kicker" style="color:var(--dim)">Piotroski F · ${L}${YA ? " vs " + YA : ""}</div><div id="g1" style="height:140px;margin-top:8px"></div>
          <div class="note">${yrs.filter(y => d.piotroski[y] != null).map(y => `${lbl(y)}: <b>${d.piotroski[y]}</b>`).join(" · ")}</div></div>
        <div class="panel" style="text-align:center"><div class="kicker" style="color:var(--dim)">Altman Z · ${L}</div><div id="g2" style="height:140px;margin-top:8px"></div>
          <div class="note">${yrs.map(y => `${y.replace("FY", "")}: <b>${d.altman_z[y] != null ? d.altman_z[y].toFixed(2) : "—"}</b>`).join(" · ")}</div></div>`}
        <div class="panel"><div class="kicker" style="color:var(--dim)">${UI.lib("dupont-decomposition", "DuPont")} · why ROE moved</div>
          <table class="tbl" style="margin-top:10px">${d.dupont.index.map((k, i) => `<tr class="${k === "ROE" ? "strong" : ""}"><td>${k}</td>${[P, L].map(y => `<td>${k === "ROE" || k === "Net margin" ? F.pct(d.dupont.data[i][yrs.indexOf(y)], 1) : F.x(d.dupont.data[i][yrs.indexOf(y)], 2)}</td>`).join("")}</tr>`).join("")}
          <tr><td class="note">years</td><td class="note">${P}</td><td class="note">${L}</td></tr></table>
          <p class="note">ROE = net margin × asset turnover × equity multiplier.</p></div>
      </section>
      <section class="blk fade-in">
        <div class="blk-h"><div id="tabs"></div><span class="right"><button class="btn primary" id="xl">Excel report ↓</button></span></div>
        <div class="panel scroll-x" id="tabbody"></div>
      </section>`;

    Charts.stack(UI.$("#revmix"), yrs.map(y => y.replace("FY", "")), BK ? [
      { name: "Provision for bad loans", data: yrs.map(y => s("Provision for Credit Losses", y) || 0), color: "rgba(224,127,80,.75)" },
      { name: "Operating costs", data: yrs.map(y => s("Noninterest Expense", y)), color: "rgba(201,165,130,.7)" },
      { name: "Pre-tax profit", data: yrs.map(y => s("Pre-tax Income", y)), color: "rgba(234,167,90,.95)" },
    ] : [
      { name: "Cost of goods", data: yrs.map(y => s("COGS", y)), color: "rgba(224,127,80,.75)" },
      { name: "Operating costs", data: yrs.map(y => s("Revenue", y) - s("COGS", y) - s("Operating Income", y)), color: "rgba(201,165,130,.7)" },
      { name: "Operating profit", data: yrs.map(y => s("Operating Income", y)), color: "rgba(234,167,90,.95)" },
    ], { cur: "" });
    if (!BK) Charts.gauge(UI.$("#g1"), fz, 0, 9, [[0, 3, C.bad], [3, 7, C.latte], [7, 9, C.good]], fz + "/9");
    if (!BK && z != null) Charts.gauge(UI.$("#g2"), z, 0, 5, [[0, 1.8, C.bad], [1.8, 3, C.latte], [3, 5, C.good]], z.toFixed(2));
    UI.seg(UI.$("#tabs"), [["ratios", "Ratios"], ["yoy", Q ? "Growth" : "YoY growth"], ["statements", "Statements"], ["rules", "Rules"]], S.tab, v => { S.tab = v; tab(d); });
    UI.$("#xl").onclick = () => UI.download("/api/statements/excel", { method: "POST", body: form() }, Q ? "statements_quarterly_report.xlsx" : "statements_report.xlsx");
    tab(d);
  }

  function tab(d) {
    const el = UI.$("#tabbody"), yrs = d.years;
    if (S.tab === "ratios") {
      el.innerHTML = `<table class="tbl"><tr><th>Ratio</th>${yrs.map(y => `<th>${y}</th>`).join("")}<th>Trend</th></tr>
        ${d.ratios.index.map((k, i) => { const row = d.ratios.data[i], a = row[row.length - 2], b = row[row.length - 1];
          const better = a == null || b == null ? null : (b > a) !== LOWER_BETTER.includes(k);
          return `<tr><td>${UI.lib(RLIB[k] || "efficiency-ratios", k)}</td>${row.map(v => `<td>${fmtR(k, v)}</td>`).join("")}
            <td>${better == null || Math.abs(b - a) < 1e-9 ? "—" : better ? `<span class="up">▲ better</span>` : `<span class="down">▼ worse</span>`}</td></tr>`; }).join("")}</table>
        ${d.period === "quarter" ? `<p class="note">Quarterly view: ROE, ROA, asset turnover and DSO/DIO use the quarter × 4 (annualised run-rate) so they compare with annual figures. Margins and free cash flow are the quarter itself. Trend = vs the previous quarter.</p>` : ""}`;
    } else if (S.tab === "yoy") {
      const Q = d.period === "quarter", G = Q && S.cmp === "qoq" ? d.qoq : d.yoy;
      const keep = G.columns.map((c, j) => G.data.some(r => r[j] != null));          // drop columns with nothing to compare
      const cols = G.columns.filter((c, j) => keep[j]);
      const prev = c => { const i = yrs.indexOf(c); return Q && S.cmp === "yoy" ? yrs[i - 4] : yrs[i - 1]; };
      el.innerHTML = `${Q ? `<div id="cmp" style="margin-bottom:14px"></div>` : ""}
        <table class="tbl"><tr><th>Line item</th>${cols.map(y => `<th>${y}<div class="note" style="font-weight:400">vs ${prev(y)}</div></th>`).join("")}</tr>
        ${G.index.map((k, i) => `<tr><td>${k}</td>${G.data[i].filter((v, j) => keep[j]).map(v => `<td class="${v > 0 ? "up" : v < 0 ? "down" : ""}">${F.spct(v, 1)}</td>`).join("")}</tr>`).join("")}</table>
        <p class="note">${Q ? (S.cmp === "yoy" ? `${UI.lib("growth-cagr", "YoY")} = vs the same quarter a year earlier, the fair test for seasonal businesses. Yahoo keeps 5 quarters, so only the latest quarter has a YoY figure.`
          : "QoQ = vs the quarter just before. Seasonality (e.g. a strong Q4) moves these.") : `${UI.lib("growth-cagr", "YoY")} = change vs the year before.`}</p>`;
      if (Q) UI.seg(UI.$("#cmp"), [["yoy", "vs same quarter last year (YoY)"], ["qoq", "vs previous quarter (QoQ)"]], S.cmp, v => { S.cmp = v; tab(d); });
    } else if (S.tab === "statements") {
      const big = Math.max(...d.statements.data.flat().map(Math.abs)) > 1e6;
      el.innerHTML = `<table class="tbl"><tr><th>Line item</th>${yrs.map(y => `<th>${y}</th>`).join("")}</tr>
        ${d.statements.index.map((k, i) => `<tr class="${["Revenue", "Net Income", "Total Assets", "Operating Cash Flow"].includes(k) ? "strong" : ""}"><td>${k}</td>${d.statements.data[i].map(v => `<td>${big ? F.big(v, "") : F.n(v, 1)}</td>`).join("")}</tr>`).join("")}</table>`;
    } else {
      el.innerHTML = `<table class="tbl"><tr><th>Rule</th><th style="text-align:left">Fires when</th></tr>${d.rules.map(([n, w]) => `<tr><td>${n}</td><td style="text-align:left;font-family:var(--sans)">${w}</td></tr>`).join("")}</table>
        <p class="note">Rules are heuristics, not verdicts — a flag tells you which note in the annual report to read next.</p>`;
    }
  }

  window.Projects.statements = { render };
})();
