/* Project 02 — Statement Analysis Engine */
(function () {
  const { F, C } = Charts;
  const S = { source: "ticker", ticker: "GOOGL", file: null, tab: "ratios" };
  let last = null;
  const RLIB = { "Gross margin": "profitability-ratios", "Operating margin": "profitability-ratios", "Net margin": "profitability-ratios", ROE: "profitability-ratios",
    ROA: "profitability-ratios", "Current ratio": "liquidity-ratios", "Debt/Equity": "leverage-ratios", "Interest coverage": "leverage-ratios",
    "DSO (days)": "dso-dio", "DIO (days)": "dso-dio", "Asset turnover": "efficiency-ratios", "Cash conversion (CFO/NI)": "cash-conversion", "Free cash flow": "the-cash-flow-statement" };
  const LOWER_BETTER = ["Debt/Equity", "DSO (days)", "DIO (days)"];
  const PCT = ["Gross margin", "Operating margin", "Net margin", "ROE", "ROA"];
  const fmtR = (k, v) => PCT.includes(k) ? F.pct(v, 1) : k.includes("days") ? F.n(v, 0) + "d" : k === "Free cash flow" ? F.big(v, "") : F.x(v, 2);

  function render(root) {
    root.innerHTML = `
      <section class="blk">${UI.explain("A health check for any company's accounts",
        "Annual reports are long; the warning signs hide in how numbers move together. This engine reads the " +
        UI.lib("the-income-statement", "income statement") + ", " + UI.lib("the-balance-sheet", "balance sheet") + " and " + UI.lib("the-cash-flow-statement", "cash flow statement") +
        ", computes 13 ratios, scores the company with " + UI.lib("piotroski-f", "Piotroski F") + " and " + UI.lib("altman-z", "Altman Z") +
        ", and writes a sentence every time one of its " + UI.lib("red-flag-rules", "red-flag rules") + " fires.",
        ["Pick a ticker, upload a file, or use a sample", "It checks the data: rows present, " + UI.lib("balance-check", "sheet balances"),
          "Ratios, trends and scores across years", "Red flags + analyst note + Excel report"])}</section>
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
        <span class="note" style="padding-bottom:12px">Yahoo Finance annual statements, last 4 years</span>`;
      UI.$("#stk").addEventListener("keydown", e => e.key === "Enter" && run());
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
    if (S.source === "ticker") { S.ticker = (UI.$("#stk")?.value || S.ticker).trim().toUpperCase(); fd.append("ticker", S.ticker); }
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
    out.innerHTML = `
      <section class="blk fade-in">
        <div class="blk-h"><h2>${d.name}</h2><span class="sub mono">${yrs[0]} – ${L}</span>
          <span class="right">${d.synthetic ? `<span class="chip syn">Synthetic data — invented</span>` : `<span class="chip">Live · Yahoo Finance</span>`}</span></div>
        <div class="grid g5">
          ${UI.tile(UI.lib("piotroski-f", "Piotroski F"), fz + "<span style='font-size:16px;color:var(--dim)'>/9</span>", fz >= 7 ? "strong" : fz <= 3 ? "weak" : "average", fz >= 7 ? "ok" : fz <= 3 ? "warn" : "")}
          ${UI.tile(UI.lib("altman-z", "Altman Z"), z == null ? "—" : z.toFixed(2), zone + " · book-equity version", z > 3 ? "ok" : z < 1.8 ? "warn" : "")}
          ${UI.tile(UI.lib("red-flag-rules", "Red flags"), d.flags.length, d.flags.length ? "rules fired in " + L : "none fired", d.flags.length ? "warn hl" : "ok")}
          ${UI.tile(UI.lib("growth-cagr", "Revenue CAGR"), F.pct(d.cagr.Revenue, 1), "a year, " + yrs.length + " years")}
          ${UI.tile(UI.lib("cash-conversion", "Cash conversion"), F.x(r("Cash conversion (CFO/NI)"), 2), "operating cash ÷ net income", r("Cash conversion (CFO/NI)") < 0.8 ? "warn" : "")}
        </div>
      </section>
      <section class="blk fade-in grid g2">
        <div class="panel"><div class="kicker" style="color:var(--dim)">Where each dollar of revenue went</div><div id="revmix" class="chart" style="margin-top:14px"></div></div>
        <div class="panel ${d.flags.length ? "" : "glow"}"><div class="kicker" style="color:var(--dim)">Analyst note</div>
          <p style="line-height:1.65;color:#ead9c6">${d.narrative}</p>
          ${d.flags.length ? d.flags.map(f => `<div class="flag">${f}</div>`).join("") : `<div class="okmsg">No rule fired. Still read the notes to the accounts.</div>`}
          ${d.balance.length ? `<div class="flag">Balance check: ${d.balance.join("; ")}</div>` : `<p class="note">✓ ${UI.lib("balance-check", "Balance check")}: assets = liabilities + equity in every year.</p>`}</div>
      </section>
      <section class="blk fade-in grid g3">
        <div class="panel" style="text-align:center"><div class="kicker" style="color:var(--dim)">Piotroski F · ${L}</div><div id="g1" style="height:140px;margin-top:8px"></div>
          <div class="note">${yrs.map(y => `${y.replace("FY", "")}: <b>${d.piotroski[y] ?? "—"}</b>`).join(" · ")}</div></div>
        <div class="panel" style="text-align:center"><div class="kicker" style="color:var(--dim)">Altman Z · ${L}</div><div id="g2" style="height:140px;margin-top:8px"></div>
          <div class="note">${yrs.map(y => `${y.replace("FY", "")}: <b>${d.altman_z[y] != null ? d.altman_z[y].toFixed(2) : "—"}</b>`).join(" · ")}</div></div>
        <div class="panel"><div class="kicker" style="color:var(--dim)">${UI.lib("dupont-decomposition", "DuPont")} · why ROE moved</div>
          <table class="tbl" style="margin-top:10px">${d.dupont.index.map((k, i) => `<tr class="${k === "ROE" ? "strong" : ""}"><td>${k}</td>${[P, L].map(y => `<td>${k === "ROE" || k === "Net margin" ? F.pct(d.dupont.data[i][yrs.indexOf(y)], 1) : F.x(d.dupont.data[i][yrs.indexOf(y)], 2)}</td>`).join("")}</tr>`).join("")}
          <tr><td class="note">years</td><td class="note">${P}</td><td class="note">${L}</td></tr></table>
          <p class="note">ROE = net margin × asset turnover × equity multiplier.</p></div>
      </section>
      <section class="blk fade-in">
        <div class="blk-h"><div id="tabs"></div><span class="right"><button class="btn primary" id="xl">Excel report ↓</button></span></div>
        <div class="panel scroll-x" id="tabbody"></div>
      </section>`;

    Charts.stack(UI.$("#revmix"), yrs.map(y => y.replace("FY", "")), [
      { name: "Cost of goods", data: yrs.map(y => s("COGS", y)), color: "rgba(224,127,80,.75)" },
      { name: "Operating costs", data: yrs.map(y => s("Revenue", y) - s("COGS", y) - s("Operating Income", y)), color: "rgba(201,165,130,.7)" },
      { name: "Operating profit", data: yrs.map(y => s("Operating Income", y)), color: "rgba(234,167,90,.95)" },
    ], { cur: "" });
    Charts.gauge(UI.$("#g1"), fz, 0, 9, [[0, 3, C.bad], [3, 7, C.latte], [7, 9, C.good]], fz + "/9");
    if (z != null) Charts.gauge(UI.$("#g2"), z, 0, 5, [[0, 1.8, C.bad], [1.8, 3, C.latte], [3, 5, C.good]], z.toFixed(2));
    UI.seg(UI.$("#tabs"), [["ratios", "Ratios"], ["yoy", "YoY growth"], ["statements", "Statements"], ["rules", "Rules"]], S.tab, v => { S.tab = v; tab(d); });
    UI.$("#xl").onclick = () => UI.download("/api/statements/excel", { method: "POST", body: form() }, "statements_report.xlsx");
    tab(d);
  }

  function tab(d) {
    const el = UI.$("#tabbody"), yrs = d.years;
    if (S.tab === "ratios") {
      el.innerHTML = `<table class="tbl"><tr><th>Ratio</th>${yrs.map(y => `<th>${y}</th>`).join("")}<th>Trend</th></tr>
        ${d.ratios.index.map((k, i) => { const row = d.ratios.data[i], a = row[row.length - 2], b = row[row.length - 1];
          const better = a == null || b == null ? null : (b > a) !== LOWER_BETTER.includes(k);
          return `<tr><td>${UI.lib(RLIB[k] || "efficiency-ratios", k)}</td>${row.map(v => `<td>${fmtR(k, v)}</td>`).join("")}
            <td>${better == null || Math.abs(b - a) < 1e-9 ? "—" : better ? `<span class="up">▲ better</span>` : `<span class="down">▼ worse</span>`}</td></tr>`; }).join("")}</table>`;
    } else if (S.tab === "yoy") {
      el.innerHTML = `<table class="tbl"><tr><th>Line item</th>${d.yoy.columns.map(y => `<th>${y}</th>`).join("")}</tr>
        ${d.yoy.index.map((k, i) => `<tr><td>${k}</td>${d.yoy.data[i].map(v => `<td class="${v > 0 ? "up" : v < 0 ? "down" : ""}">${F.spct(v, 1)}</td>`).join("")}</tr>`).join("")}</table>
        <p class="note">${UI.lib("growth-cagr", "YoY")} = change vs the year before.</p>`;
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
