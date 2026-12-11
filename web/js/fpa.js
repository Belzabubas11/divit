/* Project 03 — FP&A Forecasting Engine */
(function () {
  const { F, C } = Charts;
  const S = { case: "Base", live: null, threshold: 0.05, closed: 3 };
  let last = null, req = 0;
  const CASE_CLR = { Worst: C.bad, Base: C.latte, Best: C.good, Live: C.pistachio };
  const DRV = {
    start_customers: { lib: "driver-based-forecast", step: 50, min: 100, max: 5000, fmt: v => F.n(v), means: "Paying customers on 1 January." },
    monthly_growth: { lib: "driver-based-forecast", step: 0.0025, min: 0, max: 0.1, fmt: v => F.pct(v, 2), means: "New customers each month, as % of the base." },
    churn: { lib: "churn-stress-testing", step: 0.0025, min: 0, max: 0.1, fmt: v => F.pct(v, 2), means: "Customers who cancel each month." },
    arpu: { lib: "arpu", step: 1, min: 10, max: 150, fmt: v => "$" + v.toFixed(0), means: "What one customer pays per month." },
    price_rise: { lib: "arpu", step: 0.01, min: 0, max: 0.2, fmt: v => F.pct(v, 0), means: "Price increase from July." },
    cogs_pct: { lib: "profitability-ratios", step: 0.01, min: 0.1, max: 0.6, fmt: v => F.pct(v, 0), means: "Direct cost to serve, % of revenue." },
    opex_growth: { lib: "driver-based-forecast", step: 0.001, min: 0, max: 0.03, fmt: v => F.pct(v, 1), means: "Monthly growth of fixed costs (salaries, rent)." },
  };

  function render(root) {
    root.innerHTML = `
      <section class="blk">
        <div class="panel glow fade-in" style="padding:26px 28px">
          <div class="explain">
            <div><div class="kicker">What is FP&A? — plain words</div>
              <h3>The finance team that plans the company's money</h3>
              <p><b style="color:var(--cream)">F</b>inancial <b style="color:var(--cream)">P</b>lanning & <b style="color:var(--cream)">A</b>nalysis. Every year they write a budget: what we expect to earn and spend, month by month.
              Every month they compare it with what really happened and explain the gaps, so managers can act.
              This engine does that job for a small subscription business (think a software or membership company).</p>
              <p style="margin-top:10px">${UI.lib("what-is-fpa", "Read the full explanation →")}</p></div>
            <div class="steps">
              <div class="step"><b>1 · LEVERS</b><span>You set 7 business levers: customers, growth, ${UI.lib("churn-stress-testing", "churn")}, ${UI.lib("arpu", "price")}, costs.</span></div>
              <div class="step"><b>2 · PLAN</b><span>It turns them into a 12-month profit & loss plan (${UI.lib("driver-based-forecast", "driver-based")}).</span></div>
              <div class="step"><b>3 · STRESS</b><span>A bad, normal and good year side by side (${UI.lib("scenarios", "scenarios")}).</span></div>
              <div class="step"><b>4 · WHAT MATTERS</b><span>Which lever moves profit most (${UI.lib("tornado", "tornado")}) and the odds of a loss (${UI.lib("monte-carlo", "Monte Carlo")}).</span></div>
              <div class="step"><b>5 · CHECK</b><span>Plan vs actual: flags only the lines that missed (${UI.lib("variance-analysis", "variance")}).</span></div>
            </div>
          </div>
        </div>
      </section>
      <div id="fp">${UI.loading("Building the plan")}</div>${UI.disclaimer}`;
    run(true);
  }

  async function run(full) {
    const my = ++req, out = UI.$("#fp"); if (!out) return;
    try {
      const d = await UI.api("/api/fpa", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ live: S.live, case: S.case, threshold: S.threshold, closed: S.closed }) });
      if (my !== req) return;
      last = d; if (!S.live) S.live = Object.fromEntries(Object.entries(d.drivers).map(([k, v]) => [k, v.Live]));
      if (full || !UI.$("#board")) paint(out, d); else update(d);
    } catch (e) { if (my === req) out.innerHTML = UI.err(e); }
  }
  const rerun = UI.debounce(() => run(false), 250);

  function paint(out, d) {
    out.innerHTML = `
      <section class="blk fade-in">
        <div class="blk-h"><h2>The levers</h2><span class="sub">three fixed cases + your own “Live” case — drag the sliders</span>
          <span class="right" style="display:flex;gap:8px;align-items:center"><span class="note">Show case</span><div id="case"></div></span></div>
        <div class="panel scroll-x" id="board"></div>
      </section>
      <section class="blk fade-in"><div class="grid g4" id="tiles"></div></section>
      <section class="blk fade-in grid g2">
        <div class="panel"><div class="kicker" style="color:var(--dim)">Revenue per month · all cases</div><div id="rev" class="chart" style="margin-top:18px"></div></div>
        <div class="panel"><div class="kicker" style="color:var(--dim)">Operating profit (EBIT) per month</div><div id="ebit" class="chart" style="margin-top:18px"></div></div>
      </section>
      <section class="blk fade-in">
        <div class="blk-h"><h2>Scenario summary</h2><span class="sub">full year 2027</span></div>
        <div class="panel scroll-x" id="summ"></div>
      </section>
      <section class="blk fade-in grid g2">
        <div><div class="blk-h"><h2>${UI.lib("tornado", "Which lever matters most")}</h2><span class="sub">each lever ±10%, effect on full-year EBIT</span></div>
          <div class="panel"><div id="torn"></div><p class="note" id="tornNote"></p></div></div>
        <div><div class="blk-h"><h2>${UI.lib("monte-carlo", "1,500 possible years")}</h2><span class="sub">random growth, churn and price</span></div>
          <div class="panel"><div id="mc" class="chart"></div><p class="note" id="mcNote"></p></div></div>
      </section>
      <section class="blk fade-in">
        <div class="blk-h"><h2>${UI.lib("variance-analysis", "Budget vs actual")}</h2><span class="sub">Base plan vs simulated actuals · flags misses in the wrong direction</span></div>
        <div class="grid g2">
          <div class="panel"><div class="kicker" style="color:var(--dim)">EBIT: budget vs actual</div><div id="bva" class="chart" style="margin-top:18px"></div></div>
          <div class="panel"><div style="display:flex;gap:20px;flex-wrap:wrap;align-items:center">
              <div class="field" style="flex:1;min-width:180px"><label>Flag threshold · <span id="thv"></span></label><input type="range" id="th" min="0.01" max="0.2" step="0.01"></div>
              <div class="field" style="flex:1;min-width:180px"><label>${UI.lib("rolling-forecast", "Months closed")} · <span id="clv"></span></label><input type="range" id="cl" min="0" max="12" step="1"></div></div>
            <div id="comm" style="margin-top:14px"></div></div>
        </div>
        <div class="panel scroll-x" style="margin-top:12px" id="flags"></div>
      </section>
      <section class="blk fade-in">
        <div class="blk-h"><h2>Monthly P&L</h2><span class="sub" id="plsub"></span><span class="right"><button class="btn primary" id="xl">Excel model ↓</button></span></div>
        <div class="panel scroll-x" id="pl"></div>
        <p class="note">The Excel model has a live “Select case” dropdown: every number is a formula, so changing the case recalculates the whole sheet.</p>
      </section>`;
    UI.seg(UI.$("#case"), ["Worst", "Base", "Best", "Live"].map(c => [c, c]), S.case, v => { S.case = v; run(false); });
    const th = UI.$("#th"), cl = UI.$("#cl"); th.value = S.threshold; cl.value = S.closed;
    th.oninput = () => { S.threshold = +th.value; UI.$("#thv").textContent = F.pct(S.threshold, 0); rerun(); };
    cl.oninput = () => { S.closed = +cl.value; UI.$("#clv").textContent = S.closed; rerun(); };
    UI.$("#thv").textContent = F.pct(S.threshold, 0); UI.$("#clv").textContent = S.closed;
    UI.$("#xl").onclick = () => UI.download("/api/fpa/excel", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ live: S.live }) }, "FPA_Model.xlsx");
    board(d); update(d);
  }

  function board(d) {
    const el = UI.$("#board");
    el.innerHTML = `<table class="tbl"><tr><th>Lever</th><th>Worst</th><th>Base</th><th>Best</th><th style="text-align:left;width:34%">Live — yours</th><th></th></tr>
      ${Object.entries(d.drivers).map(([k, v]) => { const m = DRV[k];
        return `<tr data-k="${k}"><td>${UI.lib(m.lib, v.label.replace(/ %.*| \(.*/, ""))}<div class="note">${m.means}</div></td>
          <td style="color:${C.bad}">${m.fmt(v.Worst)}</td><td>${m.fmt(v.Base)}</td><td style="color:${C.good}">${m.fmt(v.Best)}</td>
          <td style="text-align:left"><input type="range" min="${m.min}" max="${m.max}" step="${m.step}" value="${S.live[k]}"></td>
          <td class="lv" style="color:var(--accent);font-weight:700">${m.fmt(S.live[k])}</td></tr>`; }).join("")}</table>`;
    UI.$$("tr[data-k]", el).forEach(tr => {
      const k = tr.dataset.k, inp = UI.$("input", tr);
      inp.oninput = () => {
        S.live[k] = +inp.value; UI.$(".lv", tr).textContent = DRV[k].fmt(S.live[k]);
        if (S.case !== "Live") { S.case = "Live"; UI.seg(UI.$("#case"), ["Worst", "Base", "Best", "Live"].map(c => [c, c]), S.case, v => { S.case = v; run(false); }); }
        rerun();
      };
    });
  }

  function update(d) {
    const sm = d.summary, row = c => sm.data[sm.index.indexOf(c)], col = n => sm.columns.indexOf(n), r = row(d.case);
    UI.$("#tiles").innerHTML =
      UI.tile("Revenue · FY 2027", F.usd(r[col("Revenue")]), d.case + " case", "hl") +
      UI.tile("Operating profit (EBIT)", F.usd(r[col("EBIT")]), F.pct(r[col("EBIT margin")], 1) + " margin", r[col("EBIT")] < 0 ? "warn" : "ok") +
      UI.tile("Customers in December", F.n(r[col("Exit customers")]), "from " + F.n(d.drivers.start_customers[d.case]) + " in January") +
      UI.tile(UI.lib("break-even", "Break-even month"), d.break_even || "never", d.break_even ? "first month EBIT > 0" : "EBIT stays negative all year", d.break_even ? "" : "warn");
    const m = d.months.map(x => x.slice(5));
    const ser = (obj) => ["Worst", "Base", "Best", "Live"].filter(c => c !== "Live" || d.case === "Live").map(c => ({ name: c, data: obj[c], color: CASE_CLR[c], width: c === d.case ? 3.2 : 1.6, glow: c === d.case, dash: c === "Live" ? "6 4" : "" }));
    Charts.line(UI.$("#rev"), ser(d.revenue), m, { fmt: v => F.big(v), tipfmt: v => F.usd(v) });
    Charts.line(UI.$("#ebit"), ser(d.ebit), m, { fmt: v => F.big(v), tipfmt: v => F.usd(v), zero: true });

    UI.$("#summ").innerHTML = `<table class="tbl"><tr><th>Case</th>${sm.columns.map(c => `<th>${c}</th>`).join("")}</tr>
      ${sm.index.filter(c => c !== "Live" || d.case === "Live").map(c => `<tr class="${c === d.case ? "strong" : ""}"><td><span style="color:${CASE_CLR[c]}">●</span> ${c}</td>${row(c).map((v, j) => {
        const n = sm.columns[j]; return `<td class="${n === "EBIT" && v < 0 ? "down" : ""}">${n.includes("margin") ? F.pct(v, 1) : n.includes("customers") ? F.n(v) : F.usd(v)}</td>`; }).join("")}</tr>`).join("")}</table>`;

    const t = d.tornado;
    Charts.tornado(UI.$("#torn"), t.drivers.map((n, i) => ({ label: n, down: t.down[i], up: t.up[i] })));
    UI.$("#tornNote").innerHTML = `Top lever: <b style="color:var(--cream)">${t.drivers[0]}</b> — watch it weekly. Bars show the change in full-year EBIT.`;

    const mc = d.monte_carlo;
    Charts.hist(UI.$("#mc"), mc.bins, mc.counts, [{ value: mc.p10, label: "P10", color: C.bad }, { value: mc.p50, label: "P50", color: C.cream }, { value: mc.p90, label: "P90", color: C.good }]);
    UI.$("#mcNote").innerHTML = `P10 ${F.usd(mc.p10)} · median ${F.usd(mc.p50)} · P90 ${F.usd(mc.p90)}. Chance of a full-year loss: <b style="color:var(--cream)">${F.pct(mc.p_loss, 0)}</b>.`;

    const v = d.variance;
    Charts.line(UI.$("#bva"), [{ name: "Budget", data: v.budget_ebit, color: C.latte, dash: "6 4" }, { name: "Actual", data: v.actual_ebit, color: C.pistachio }], m, { fmt: x => F.big(x), tipfmt: x => F.usd(x), zero: true });
    const ro = d.rolling;
    UI.$("#comm").innerHTML = `<p style="line-height:1.6;color:#ead9c6;margin:0">${v.commentary}</p>
      <div class="grid g2" style="margin-top:12px">${UI.tile("Lines flagged", `${v.flagged}<span style="font-size:15px;color:var(--dim)"> / ${v.total_lines}</span>`, "misses > " + F.pct(S.threshold, 0), v.flagged ? "warn" : "ok")}
      ${UI.tile(UI.lib("rolling-forecast", "Rolling FY EBIT"), F.usd(ro.ebit), `${ro.closed} actual + ${12 - ro.closed} forecast months · budget ${F.usd(ro.budget_ebit)}`)}</div>
      <p class="note">Actuals here are simulated from the plan (labelled synthetic) so the workflow can be shown end to end.</p>`;
    UI.$("#flags").innerHTML = v.rows.length ? `<table class="tbl"><tr><th>Month</th><th>Line</th><th>Budget</th><th>Actual</th><th>Variance</th><th>%</th></tr>
      ${v.rows.map(x => `<tr><td class="mono">${x.Month}</td><td style="text-align:right">${x.Line}</td><td>${F.usd(x.Budget)}</td><td>${F.usd(x.Actual)}</td><td class="down">${F.usd(x.Variance)}</td><td class="down">${F.spct(x["Variance %"], 1)}</td></tr>`).join("")}</table>`
      : `<div class="okmsg">No line missed by more than ${F.pct(S.threshold, 0)}.</div>`;

    const pl = d.pl;
    UI.$("#plsub").textContent = d.case + " case · $";
    UI.$("#pl").innerHTML = `<table class="tbl"><tr><th>Line</th>${pl.columns.map(c => `<th>${c.slice(5)}</th>`).join("")}<th>FY</th></tr>
      ${pl.index.map((k, i) => { const vals = pl.data[i], fy = k === "Customers" ? vals[vals.length - 1] : vals.reduce((a, b) => a + b, 0);
        return `<tr class="${["Revenue", "EBIT", "Net income"].includes(k) ? "strong" : ""}"><td>${k}</td>${vals.map(x => `<td class="${x < 0 ? "down" : ""}">${F.n(x)}</td>`).join("")}<td class="${fy < 0 ? "down" : ""}" style="color:var(--accent)">${F.n(fy)}</td></tr>`; }).join("")}</table>`;
  }

  window.Projects.fpa = { render };
})();
