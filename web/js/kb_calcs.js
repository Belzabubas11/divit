// Calculators from the original Finance KB (22 Mar 2026), unchanged

  
  function calcPerp() {
    const cf = parseFloat(document.getElementById('perp-cf').value) || 0;
    const r = parseFloat(document.getElementById('perp-r').value) / 100 || 0;
    const g = parseFloat(document.getElementById('perp-g').value) / 100 || 0;
    const res = document.getElementById('perp-result');
    if (g >= r) {
      res.innerHTML = '<span style="color:var(--red); font-family:IBM Plex Mono,monospace; font-size:13px;">Error: g must be less than r</span>';
      return;
    }
    const pv = cf / (r - g);
    res.innerHTML = "PV = <span class=\"val\" style=\"margin-left:8px\">€" + pv.toLocaleString('en-EU', {minimumFractionDigits: 2, maximumFractionDigits: 2}) + "</span>";
  }

  function calcDCF() {
    const cf = parseFloat(document.getElementById('dcf-cf').value) || 0;
    const r = parseFloat(document.getElementById('dcf-r').value) / 100 || 0;
    const n = parseInt(document.getElementById('dcf-n').value) || 0;
    let total = 0;
    let breakdown = '';
    for (let t = 1; t <= n; t++) {
      const pv = cf / Math.pow(1 + r, t);
      total += pv;
      breakdown += `<div style="padding:3px 0; border-bottom:1px solid var(--border);">Year ${t} → ${cf.toLocaleString('en-EU')} / (1+r)^${t} = <span style="color:var(--text)">€${pv.toLocaleString('en-EU', {minimumFractionDigits: 2, maximumFractionDigits: 2})}</span></div>`;
    }
    document.getElementById('dcf-breakdown').innerHTML = breakdown;
    document.getElementById('dcf-result').innerHTML =
      `Total DCF = <span class="val" style="margin-left:8px">€${total.toLocaleString('en-EU', {minimumFractionDigits: 2, maximumFractionDigits: 2})}</span>`;
  }

  function calcRP() {
    const rfr = parseFloat(document.getElementById('rfr').value) || 0;
    const rp = parseFloat(document.getElementById('rp').value) || 0;
    const fv = parseFloat(document.getElementById('rp-fv').value) || 0;
    const r = (rfr + rp) / 100;
    const pv = fv / (1 + r);
    document.getElementById('rp-result').innerHTML =
      `Discount Rate = <span class="val" style="margin-left:8px; margin-right:16px">${(rfr + rp).toFixed(1)}%</span>
      &nbsp;→&nbsp; PV = <span class="val" style="margin-left:8px">€${pv.toLocaleString('en-EU', {minimumFractionDigits: 2, maximumFractionDigits: 2})}</span>`;
  }

  function calcIS() {
    const rev = parseFloat(document.getElementById('is-rev').value) || 0;
    const cogs = parseFloat(document.getElementById('is-cogs').value) || 0;
    const opex = parseFloat(document.getElementById('is-opex').value) || 0;
    const intExp = parseFloat(document.getElementById('is-int').value) || 0;
    const taxRate = parseFloat(document.getElementById('is-tax').value) / 100 || 0;

    const grossProfit = rev - cogs;
    const ebit = grossProfit - opex;
    const ebt = ebit - intExp;
    const tax = ebt > 0 ? ebt * taxRate : 0;
    const netIncome = ebt - tax;

    const fmt = v => (v < 0 ? '−€' : '€') + Math.abs(v).toLocaleString('en-EU', {minimumFractionDigits: 0, maximumFractionDigits: 0});
    const pct = (v, base) => base !== 0 ? ' (' + (v/base*100).toFixed(1) + '% margin)' : '';
    const color = v => v >= 0 ? 'var(--green)' : 'var(--red)';

    document.getElementById('is-result').innerHTML = `
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Revenue &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--text)">${fmt(rev)}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">− COGS &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--red)">(${fmt(cogs)})</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">= Gross Profit &nbsp; <span style="color:${color(grossProfit)}">${fmt(grossProfit)}${pct(grossProfit, rev)}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">− Op. Expenses &nbsp; <span style="color:var(--red)">(${fmt(opex)})</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">= EBIT &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:${color(ebit)}">${fmt(ebit)}${pct(ebit, rev)}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">− Interest &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--red)">(${fmt(intExp)})</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">= EBT &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:${color(ebt)}">${fmt(ebt)}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">− Tax (${(taxRate*100).toFixed(0)}%) &nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--red)">(${fmt(tax)})</span></div>
      <div style="padding:8px 0; color:var(--text-muted); font-size:13px;">= Net Income &nbsp;&nbsp;&nbsp; <span style="color:${color(netIncome)}; font-size:15px; font-weight:500;">${fmt(netIncome)}${pct(netIncome, rev)}</span></div>
    `;
  }

  function calcFCF() {
    const ni = parseFloat(document.getElementById('fcf-ni').value) || 0;
    const da = parseFloat(document.getElementById('fcf-da').value) || 0;
    const wc = parseFloat(document.getElementById('fcf-wc').value) || 0;
    const capex = parseFloat(document.getElementById('fcf-capex').value) || 0;

    const cfo = ni + da + wc;
    const fcf = cfo - capex;

    const fmt = v => (v < 0 ? '−€' : '€') + Math.abs(v).toLocaleString('en-EU', {minimumFractionDigits: 0, maximumFractionDigits: 0});
    const color = v => v >= 0 ? 'var(--green)' : 'var(--red)';

    document.getElementById('fcf-result').innerHTML = `
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Net Income &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--text)">${fmt(ni)}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">+ D&A (add back) &nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--green)">+${fmt(da)}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">± Working Capital &nbsp;&nbsp;&nbsp; <span style="color:${color(wc)}">${wc >= 0 ? '+' : ''}${fmt(wc)}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">= CFO &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:${color(cfo)}; font-weight:500;">${fmt(cfo)}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">− CapEx &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--red)">(${fmt(capex)})</span></div>
      <div style="padding:8px 0; color:var(--text-muted); font-size:13px;">= Free Cash Flow &nbsp;&nbsp;&nbsp; <span style="color:${color(fcf)}; font-size:15px; font-weight:500;">${fmt(fcf)}</span></div>
    `;
  }

  function calcLiquidity() {
    const ca = parseFloat(document.getElementById('liq-ca').value) || 0;
    const inv = parseFloat(document.getElementById('liq-inv').value) || 0;
    const cl = parseFloat(document.getElementById('liq-cl').value) || 0;

    if (cl === 0) { document.getElementById('liq-result').innerHTML = '<span style="color:var(--red)">Error: Current Liabilities cannot be zero</span>'; return; }

    const current = ca / cl;
    const quick = (ca - inv) / cl;

    const ratingColor = (v) => v >= 1.5 ? 'var(--green)' : v >= 1.0 ? 'var(--gold)' : 'var(--red)';
    const ratingLabel = (v) => v >= 1.5 ? 'Healthy' : v >= 1.0 ? 'Acceptable' : 'Danger Zone';
    const gap = current - quick;
    const gapNote = gap > 0.3 ? '⚠ Large gap — significant inventory dependency' : 'Gap within normal range';

    document.getElementById('liq-result').innerHTML = `
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Current Assets &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--text)">€${ca.toLocaleString('en-EU')}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">− Inventory &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--text-muted)">€${inv.toLocaleString('en-EU')}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Current Liabilities &nbsp; <span style="color:var(--text)">€${cl.toLocaleString('en-EU')}</span></div>
      <div style="padding:8px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Current Ratio &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:${ratingColor(current)}; font-size:15px; font-weight:500;">${current.toFixed(2)}</span> <span style="color:${ratingColor(current)}; margin-left:8px; font-size:11px;">${ratingLabel(current)}</span></div>
      <div style="padding:8px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Quick Ratio &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:${ratingColor(quick)}; font-size:15px; font-weight:500;">${quick.toFixed(2)}</span> <span style="color:${ratingColor(quick)}; margin-left:8px; font-size:11px;">${ratingLabel(quick)}</span></div>
      <div style="padding:8px 0; color:${gap > 0.3 ? 'var(--red)' : 'var(--text-muted)'}; font-size:11px;">${gapNote}</div>
    `;
  }

  function calcLeverage() {
    const debt = parseFloat(document.getElementById('lev-debt').value) || 0;
    const equity = parseFloat(document.getElementById('lev-equity').value) || 0;
    const ebit = parseFloat(document.getElementById('lev-ebit').value) || 0;
    const interest = parseFloat(document.getElementById('lev-int').value) || 0;

    const fmt = v => '€' + Math.abs(v).toLocaleString('en-EU', {minimumFractionDigits: 0, maximumFractionDigits: 0});

    if (equity === 0 || interest === 0) { document.getElementById('lev-result').innerHTML = '<span style="color:var(--red)">Error: Equity and Interest Expense cannot be zero</span>'; return; }

    const de = debt / equity;
    const coverage = ebit / interest;
    const debtPct = (debt / (debt + equity) * 100).toFixed(1);

    const deColor = de > 3 ? 'var(--red)' : de > 1.5 ? 'var(--gold)' : 'var(--green)';
    const covColor = coverage < 1.5 ? 'var(--red)' : coverage < 3 ? 'var(--gold)' : 'var(--green)';
    const covLabel = coverage < 1.5 ? 'Danger Zone' : coverage < 3 ? 'Watch closely' : 'Healthy buffer';

    document.getElementById('lev-result').innerHTML = `
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Total Debt &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--text)">${fmt(debt)}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Total Equity &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--text)">${fmt(equity)}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Debt as % of Capital &nbsp; <span style="color:${deColor}">${debtPct}%</span></div>
      <div style="padding:8px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Debt-to-Equity &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:${deColor}; font-size:15px; font-weight:500;">${de.toFixed(2)}x</span></div>
      <div style="padding:8px 0; color:var(--text-muted);">Interest Coverage &nbsp;&nbsp;&nbsp; <span style="color:${covColor}; font-size:15px; font-weight:500;">${coverage.toFixed(2)}x</span> <span style="color:${covColor}; margin-left:8px; font-size:11px;">${covLabel}</span></div>
    `;
  }

  function calcDebtEbitda() {
    const debt = parseFloat(document.getElementById('ebitda-debt').value) || 0;
    const ebit = parseFloat(document.getElementById('ebitda-ebit').value) || 0;
    const da = parseFloat(document.getElementById('ebitda-da').value) || 0;
    const ebitda = ebit + da;

    if (ebitda <= 0) { document.getElementById('ebitda-result').innerHTML = '<span style="color:var(--red)">Error: EBITDA must be positive</span>'; return; }

    const ratio = debt / ebitda;
    const fmt = v => '€' + v.toLocaleString('en-EU', {minimumFractionDigits: 0, maximumFractionDigits: 0});
    const color = ratio < 3 ? 'var(--green)' : ratio < 5 ? 'var(--gold)' : 'var(--red)';
    const label = ratio < 2 ? 'Conservative' : ratio < 3 ? 'Standard' : ratio < 5 ? 'Elevated' : ratio < 6 ? 'High leverage' : 'Highly leveraged';

    document.getElementById('ebitda-result').innerHTML = `
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">EBIT &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--text)">${fmt(ebit)}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">+ D&A (add back) &nbsp; <span style="color:var(--green)">+${fmt(da)}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">= EBITDA &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--text); font-weight:500;">${fmt(ebitda)}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Total Debt &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--text)">${fmt(debt)}</span></div>
      <div style="padding:8px 0; color:var(--text-muted);">Debt / EBITDA &nbsp;&nbsp;&nbsp;&nbsp; <span style="color:${color}; font-size:15px; font-weight:500;">${ratio.toFixed(2)}x</span> <span style="color:${color}; margin-left:8px; font-size:11px;">${label}</span></div>
    `;
  }

  function calcProfitability() {
    const rev = parseFloat(document.getElementById('prof-rev').value) || 0;
    const cogs = parseFloat(document.getElementById('prof-cogs').value) || 0;
    const opex = parseFloat(document.getElementById('prof-opex').value) || 0;
    const below = parseFloat(document.getElementById('prof-below').value) || 0;

    if (rev === 0) { document.getElementById('prof-result').innerHTML = '<span style="color:var(--red)">Error: Revenue cannot be zero</span>'; return; }

    const grossProfit = rev - cogs;
    const ebit = grossProfit - opex;
    const netIncome = ebit - below;

    const grossMargin = (grossProfit / rev * 100);
    const ebitMargin = (ebit / rev * 100);
    const netMargin = (netIncome / rev * 100);
    const gap = grossMargin - ebitMargin;

    const fmt = v => '€' + Math.abs(v).toLocaleString('en-EU', {minimumFractionDigits: 0, maximumFractionDigits: 0});
    const mColor = v => v >= 20 ? 'var(--green)' : v >= 8 ? 'var(--gold)' : 'var(--red)';
    const gapNote = gap > 30 ? '⚠ Large Gross→EBIT gap — investigate OpEx' : gap > 15 ? 'Moderate OpEx compression' : 'OpEx within normal range';
    const gapColor = gap > 30 ? 'var(--red)' : gap > 15 ? 'var(--gold)' : 'var(--green)';

    document.getElementById('prof-result').innerHTML = `
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Gross Profit &nbsp;&nbsp; ${fmt(grossProfit)} &nbsp;→&nbsp; <span style="color:${mColor(grossMargin)}; font-weight:500;">Gross Margin ${grossMargin.toFixed(1)}%</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">EBIT &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; ${fmt(ebit)} &nbsp;→&nbsp; <span style="color:${mColor(ebitMargin)}; font-weight:500;">EBIT Margin ${ebitMargin.toFixed(1)}%</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Net Income &nbsp;&nbsp;&nbsp;&nbsp; ${fmt(netIncome)} &nbsp;→&nbsp; <span style="color:${mColor(netMargin)}; font-weight:500;">Net Margin ${netMargin.toFixed(1)}%</span></div>
      <div style="padding:8px 0; color:${gapColor}; font-size:11px;">Gross→EBIT compression: ${gap.toFixed(1)}pp &nbsp;|&nbsp; ${gapNote}</div>
    `;
  }

  function calcEfficiency() {
    const rev = parseFloat(document.getElementById('eff-rev').value) || 0;
    const assets = parseFloat(document.getElementById('eff-assets').value) || 0;
    const cogs = parseFloat(document.getElementById('eff-cogs').value) || 0;
    const inv = parseFloat(document.getElementById('eff-inv').value) || 0;
    const ar = parseFloat(document.getElementById('eff-ar').value) || 0;

    if (assets === 0 || inv === 0 || ar === 0) { document.getElementById('eff-result').innerHTML = '<span style="color:var(--red)">Error: Assets, Inventory and Receivables cannot be zero</span>'; return; }

    const assetTurn = rev / assets;
    const invTurn = cogs / inv;
    const dso = 365 / (rev / ar);

    const atColor = assetTurn > 1.5 ? 'var(--green)' : assetTurn > 0.7 ? 'var(--gold)' : 'var(--text-muted)';
    const atLabel = assetTurn > 1.5 ? 'Asset-light' : assetTurn > 0.7 ? 'Moderate' : 'Capital-intensive';
    const invColor = invTurn > 20 ? 'var(--green)' : invTurn > 6 ? 'var(--gold)' : 'var(--red)';
    const dsoColor = dso < 30 ? 'var(--green)' : dso < 60 ? 'var(--gold)' : 'var(--red)';
    const dsoLabel = dso < 30 ? 'Fast collection' : dso < 60 ? 'Watch trend' : '⚠ Working capital strain';

    document.getElementById('eff-result').innerHTML = `
      <div style="padding:8px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Asset Turnover &nbsp;&nbsp;&nbsp;&nbsp; <span style="color:${atColor}; font-size:15px; font-weight:500;">${assetTurn.toFixed(2)}x</span> <span style="color:${atColor}; margin-left:8px; font-size:11px;">${atLabel}</span></div>
      <div style="padding:8px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Inventory Turnover &nbsp; <span style="color:${invColor}; font-size:15px; font-weight:500;">${invTurn.toFixed(1)}x</span> <span style="color:var(--text-muted); margin-left:8px; font-size:11px;">per year</span></div>
      <div style="padding:8px 0; color:var(--text-muted);">DSO &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:${dsoColor}; font-size:15px; font-weight:500;">${dso.toFixed(0)} days</span> <span style="color:${dsoColor}; margin-left:8px; font-size:11px;">${dsoLabel}</span></div>
    `;
  }

  function calcDuPont() {
    const ni = parseFloat(document.getElementById('dup-ni').value) || 0;
    const rev = parseFloat(document.getElementById('dup-rev').value) || 0;
    const assets = parseFloat(document.getElementById('dup-assets').value) || 0;
    const equity = parseFloat(document.getElementById('dup-equity').value) || 0;

    if (rev === 0 || assets === 0 || equity === 0) { document.getElementById('dup-result').innerHTML = '<span style="color:var(--red)">Error: Revenue, Assets and Equity cannot be zero</span>'; return; }

    const netMargin = ni / rev;
    const assetTurn = rev / assets;
    const leverage = assets / equity;
    const roe = netMargin * assetTurn * leverage;

    const dominantDriver = () => {
      const scores = [Math.abs(netMargin - 0.1), Math.abs(assetTurn - 1), Math.abs(leverage - 1)];
      if (leverage > 2.5) return { label: 'Financial Engineering', color: 'var(--red)' };
      if (netMargin > 0.2) return { label: 'Operational Excellence — Margins', color: 'var(--green)' };
      if (assetTurn > 1.5) return { label: 'Operational Excellence — Asset Efficiency', color: 'var(--green)' };
      return { label: 'Balanced', color: 'var(--gold)' };
    };

    const driver = dominantDriver();
    const roeColor = roe > 0.15 ? 'var(--green)' : roe > 0.08 ? 'var(--gold)' : 'var(--red)';

    document.getElementById('dup-result').innerHTML = `
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Net Margin &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--text); font-weight:500;">${(netMargin*100).toFixed(1)}%</span> <span style="color:var(--text-muted); margin-left:8px; font-size:11px;">(Net Income / Revenue)</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Asset Turnover &nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--text); font-weight:500;">${assetTurn.toFixed(2)}x</span> <span style="color:var(--text-muted); margin-left:8px; font-size:11px;">(Revenue / Assets)</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Leverage Multiplier &nbsp;<span style="color:var(--text); font-weight:500;">${leverage.toFixed(2)}x</span> <span style="color:var(--text-muted); margin-left:8px; font-size:11px;">(Assets / Equity)</span></div>
      <div style="padding:8px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">ROE &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:${roeColor}; font-size:15px; font-weight:500;">${(roe*100).toFixed(1)}%</span></div>
      <div style="padding:8px 0; color:${driver.color}; font-size:11px;">Primary driver: ${driver.label}</div>
    `;
  }

  
  function calcComps() {
    const ebitda = parseFloat(document.getElementById('comps-ebitda').value) || 0;
    const debt = parseFloat(document.getElementById('comps-debt').value) || 0;
    const cash = parseFloat(document.getElementById('comps-cash').value) || 0;
    const low = parseFloat(document.getElementById('comps-low').value) || 0;
    const mid = parseFloat(document.getElementById('comps-mid').value) || 0;
    const high = parseFloat(document.getElementById('comps-high').value) || 0;

    if (ebitda === 0) { document.getElementById('comps-result').innerHTML = '<span style="color:var(--red)">Error: EBITDA cannot be zero</span>'; return; }

    const fmt = v => '€' + (v/1000000).toFixed(0) + 'M';
    const evLow = low * ebitda; const eqLow = evLow - debt + cash;
    const evMid = mid * ebitda; const eqMid = evMid - debt + cash;
    const evHigh = high * ebitda; const eqHigh = evHigh - debt + cash;

    document.getElementById('comps-result').innerHTML = `
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Low &nbsp;&nbsp;(${low}x) &nbsp;&nbsp; EV: <span style="color:var(--text)">${fmt(evLow)}</span> &nbsp;→&nbsp; Equity: <span style="color:var(--red)">${fmt(eqLow)}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Mid &nbsp;&nbsp;(${mid}x) &nbsp;&nbsp; EV: <span style="color:var(--text)">${fmt(evMid)}</span> &nbsp;→&nbsp; Equity: <span style="color:var(--gold); font-weight:500;">${fmt(eqMid)}</span> ← central estimate</div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">High (${high}x) &nbsp;&nbsp; EV: <span style="color:var(--text)">${fmt(evHigh)}</span> &nbsp;→&nbsp; Equity: <span style="color:var(--green)">${fmt(eqHigh)}</span></div>
      <div style="padding:8px 0; color:var(--gold); font-size:11px;">Valuation Range: ${fmt(eqLow)} – ${fmt(eqHigh)}</div>
    `;
  }

  function showPillar(id) {
    var btn = document.getElementById('btn-' + id);
    if (btn && btn.classList.contains('locked')) return;
    document.getElementById('pillar1-content').style.display = (id === 'p1') ? 'block' : 'none';
    document.getElementById('pillar2-content').style.display = (id === 'p2') ? 'block' : 'none';
    document.getElementById('pillar3-content').style.display = (id === 'p3') ? 'block' : 'none';
    document.getElementById('pillar4-content').style.display = (id === 'p4') ? 'block' : 'none';
    document.getElementById('pillar5-content').style.display = (id === 'p5') ? 'block' : 'none';
    document.querySelectorAll('.pillar-btn').forEach(function(b) { b.classList.remove('active'); });
    if (btn) btn.classList.add('active');
  }

  function calcBuyback() {
    const ni = parseFloat(document.getElementById('bb-ni').value) || 0;
    const shares = parseFloat(document.getElementById('bb-shares').value) || 0;
    const amount = parseFloat(document.getElementById('bb-amount').value) || 0;
    const price = parseFloat(document.getElementById('bb-price').value) || 0;
    if (shares === 0 || price === 0) { document.getElementById('bb-result').innerHTML = '<span style="color:var(--red)">Error: shares and price cannot be zero</span>'; return; }
    const epsBefore = ni / shares;
    const sharesBought = amount / price;
    const sharesAfter = shares - sharesBought;
    const epsAfter = ni / sharesAfter;
    const epsChange = ((epsAfter - epsBefore) / epsBefore * 100);
    const epsColor = epsChange > 0 ? 'var(--green)' : 'var(--red)';
    document.getElementById('bb-result').innerHTML = `
      <div style="padding:4px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Shares bought back: <span style="color:var(--text)">${sharesBought.toFixed(2)}M</span> &nbsp;|&nbsp; Shares remaining: <span style="color:var(--text)">${sharesAfter.toFixed(2)}M</span></div>
      <div style="padding:4px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">EPS before buyback: <span style="color:var(--text)">€${epsBefore.toFixed(2)}</span></div>
      <div style="padding:4px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">EPS after buyback: <span style="color:${epsColor}; font-weight:500;">€${epsAfter.toFixed(2)}</span></div>
      <div style="padding:6px 0; color:${epsColor}; font-size:11px;">EPS accretion: +${epsChange.toFixed(1)}% — same net income, fewer shares. Not value creation, value redistribution.</div>
    `;
  }

  function calcMA() {
    const price = parseFloat(document.getElementById('ma-price').value) || 0;
    const wacc = parseFloat(document.getElementById('ma-wacc').value) / 100 || 0;
    const claimed = parseFloat(document.getElementById('ma-syn').value) || 0;
    const rate = parseFloat(document.getElementById('ma-rate').value) / 100 || 0;
    if (wacc === 0) { document.getElementById('ma-result').innerHTML = '<span style="color:var(--red)">Error: WACC cannot be zero</span>'; return; }
    const breakEven = price * wacc;
    const realSyn = claimed * rate;
    const pvSyn = realSyn / wacc;
    const valueCreated = pvSyn - price;
    const verdict = valueCreated > 0 ? { label: 'Value Creating', color: 'var(--green)' } : { label: 'Value Destroying', color: 'var(--red)' };
    document.getElementById('ma-result').innerHTML = `
      <div style="padding:4px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Break-even annual synergy: <span style="color:var(--gold); font-weight:500;">€${breakEven.toFixed(0)}M/yr</span> (= €${price}M × ${(wacc*100).toFixed(1)}%)</div>
      <div style="padding:4px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Realistic synergies (${(rate*100).toFixed(0)}% of claimed): <span style="color:var(--text)">€${realSyn.toFixed(0)}M/yr</span></div>
      <div style="padding:4px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">PV of realistic synergies: <span style="color:var(--text)">€${pvSyn.toFixed(0)}M</span></div>
      <div style="padding:6px 0; color:${verdict.color}; font-weight:500;">${verdict.label}: Value created = €${valueCreated.toFixed(0)}M</div>
    `;
  }

  function calcCAPM() {
    const rf = parseFloat(document.getElementById('capm-rf').value) / 100 || 0;
    const beta = parseFloat(document.getElementById('capm-beta').value) || 0;
    const erp = parseFloat(document.getElementById('capm-erp').value) / 100 || 0;
    const ke = rf + beta * erp;
    const keColor = ke < 0.07 ? 'var(--green)' : ke < 0.12 ? 'var(--gold)' : 'var(--red)';
    const keLabel = ke < 0.07 ? 'Low — defensive / low-beta stock' : ke < 0.12 ? 'Moderate' : 'High — volatile / high-growth stock';
    document.getElementById('capm-result').innerHTML =
      `Ke = ${(rf*100).toFixed(1)}% + ${beta.toFixed(2)} × ${(erp*100).toFixed(1)}% = <span class="val" style="color:${keColor}">${(ke*100).toFixed(2)}%</span> <span style="font-size:11px; color:${keColor}; margin-left:8px;">${keLabel}</span>`;
  }

  function calcWACC() {
    const ke = parseFloat(document.getElementById('wacc-ke').value) / 100 || 0;
    const e = parseFloat(document.getElementById('wacc-e').value) || 0;
    const d = parseFloat(document.getElementById('wacc-d').value) || 0;
    const kd = parseFloat(document.getElementById('wacc-kd').value) / 100 || 0;
    const tax = parseFloat(document.getElementById('wacc-tax').value) / 100 || 0;
    const v = e + d;
    if (v === 0) { document.getElementById('wacc-result').innerHTML = '<span style="color:var(--red)">Error: E + D cannot be zero</span>'; return; }
    const ev = e / v;
    const dv = d / v;
    const kdAt = kd * (1 - tax);
    const wKe = ev * ke;
    const wKd = dv * kdAt;
    const wacc = wKe + wKd;
    const waccColor = wacc < 0.07 ? 'var(--green)' : wacc < 0.11 ? 'var(--gold)' : 'var(--red)';
    document.getElementById('wacc-result').innerHTML = `
      <div style="padding:4px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">E/V = ${(ev*100).toFixed(1)}% &nbsp;|&nbsp; D/V = ${(dv*100).toFixed(1)}%</div>
      <div style="padding:4px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">After-tax Kd = ${(kd*100).toFixed(1)}% × (1 − ${(tax*100).toFixed(0)}%) = <span style="color:var(--text)">${(kdAt*100).toFixed(2)}%</span></div>
      <div style="padding:4px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Weighted Ke = ${(ev*100).toFixed(1)}% × ${(ke*100).toFixed(1)}% = <span style="color:var(--text)">${(wKe*100).toFixed(2)}%</span></div>
      <div style="padding:4px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Weighted Kd = ${(dv*100).toFixed(1)}% × ${(kdAt*100).toFixed(2)}% = <span style="color:var(--text)">${(wKd*100).toFixed(2)}%</span></div>
      <div style="padding:8px 0; color:var(--text-muted);">WACC = <span style="color:${waccColor}; font-size:16px; font-weight:500;">${(wacc*100).toFixed(2)}%</span></div>
    `;
  }

  function calcBond() {
    const face = parseFloat(document.getElementById('bond-face').value) || 0;
    const couponRate = parseFloat(document.getElementById('bond-coupon').value) / 100 || 0;
    const yield_ = parseFloat(document.getElementById('bond-yield').value) / 100 || 0;
    const years = parseInt(document.getElementById('bond-years').value) || 0;
    if (face === 0 || years === 0 || yield_ === 0) { document.getElementById('bond-result').innerHTML = '<span style="color:var(--red)">Enter valid inputs</span>'; return; }
    const coupon = face * couponRate;
    let price = 0;
    for (let t = 1; t <= years; t++) { price += coupon / Math.pow(1 + yield_, t); }
    price += face / Math.pow(1 + yield_, years);
    const parDiff = price - face;
    const diffColor = parDiff >= 0 ? 'var(--green)' : 'var(--red)';
    const diffLabel = parDiff >= 0 ? 'trading at a premium' : 'trading at a discount';
    document.getElementById('bond-result').innerHTML =
      `Bond Price = <span class="val" style="margin-left:8px">€${price.toFixed(2)}</span> &nbsp;|&nbsp; <span style="color:${diffColor}; font-size:12px;">${diffLabel} (${parDiff >= 0 ? '+' : ''}€${parDiff.toFixed(2)} vs par)</span>`;
  }

  function calcPV() {
    const fv = parseFloat(document.getElementById('fv').value) || 0;
    const r = parseFloat(document.getElementById('rate').value) / 100 || 0;
    const n = parseFloat(document.getElementById('years').value) || 0;
    const pv = fv / Math.pow(1 + r, n);
    document.getElementById('pv-result').innerHTML =
      `Present Value = <span class="val" style="margin-left:8px">€${pv.toLocaleString('en-EU', {minimumFractionDigits: 2, maximumFractionDigits: 2})}</span>`;
  }

  function calcEV() {
    const mktcap = parseFloat(document.getElementById('ev-mktcap').value) || 0;
    const debt = parseFloat(document.getElementById('ev-debt').value) || 0;
    const cash = parseFloat(document.getElementById('ev-cash').value) || 0;
    const ev = mktcap + debt - cash;
    const fmt = v => '€' + v.toLocaleString('en-EU', {minimumFractionDigits: 0, maximumFractionDigits: 0});
    document.getElementById('ev-result').innerHTML = `
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Market Cap &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--text)">${fmt(mktcap)}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">+ Total Debt &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--red)">+${fmt(debt)}</span></div>
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">− Cash &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--green)">−${fmt(cash)}</span></div>
      <div style="padding:8px 0; color:var(--text-muted);">= Enterprise Value &nbsp;<span style="color:var(--gold); font-size:15px; font-weight:500;">${fmt(ev)}</span></div>
    `;
  }

  function calcMultiples() {
    const mktcap = parseFloat(document.getElementById('mult-mktcap').value) || 0;
    const ni = parseFloat(document.getElementById('mult-ni').value) || 0;
    const debt = parseFloat(document.getElementById('mult-debt').value) || 0;
    const cash = parseFloat(document.getElementById('mult-cash').value) || 0;
    const ebitda = parseFloat(document.getElementById('mult-ebitda').value) || 0;

    if (ni === 0 || ebitda === 0) { document.getElementById('mult-result').innerHTML = '<span style="color:var(--red)">Error: Net Income and EBITDA cannot be zero</span>'; return; }

    const ev = mktcap + debt - cash;
    const pe = mktcap / ni;
    const evEbitda = ev / ebitda;
    const fmt = v => '€' + v.toLocaleString('en-EU', {minimumFractionDigits: 0, maximumFractionDigits: 0});

    const peColor = pe < 10 ? 'var(--green)' : pe < 25 ? 'var(--gold)' : 'var(--red)';
    const evColor = evEbitda < 8 ? 'var(--green)' : evEbitda < 15 ? 'var(--gold)' : 'var(--red)';
    const peLabel = pe < 10 ? 'Low — cheap or value trap' : pe < 25 ? 'Moderate' : 'High — growth priced in';
    const evLabel = evEbitda < 8 ? 'Below market average' : evEbitda < 15 ? 'Mid-range' : 'Premium — high growth or low risk';

    document.getElementById('mult-result').innerHTML = `
      <div style="padding:5px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">Enterprise Value &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--text)">${fmt(ev)}</span></div>
      <div style="padding:8px 0; border-bottom:1px solid var(--border); color:var(--text-muted);">P/E Ratio &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:${peColor}; font-size:15px; font-weight:500;">${pe.toFixed(1)}x</span> <span style="color:${peColor}; margin-left:8px; font-size:11px;">${peLabel}</span></div>
      <div style="padding:8px 0; color:var(--text-muted);">EV/EBITDA &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:${evColor}; font-size:15px; font-weight:500;">${evEbitda.toFixed(2)}x</span> <span style="color:${evColor}; margin-left:8px; font-size:11px;">${evLabel}</span></div>
    `;
  }

  function calcPortReturn() {
    const wa = parseFloat(document.getElementById('pr-wa').value) / 100 || 0;
    const ra = parseFloat(document.getElementById('pr-ra').value) / 100 || 0;
    const wb = parseFloat(document.getElementById('pr-wb').value) / 100 || 0;
    const rb = parseFloat(document.getElementById('pr-rb').value) / 100 || 0;
    const rp = wa * ra + wb * rb;
    const fmt = v => (v * 100).toFixed(2) + '%';
    document.getElementById('pr-result').innerHTML =
      `E(R<sub>p</sub>) = ${(wa*100).toFixed(0)}% × ${fmt(ra)} + ${(wb*100).toFixed(0)}% × ${fmt(rb)} = <span class="val" style="margin-left:8px">${fmt(rp)}</span>`;
  }

  function calcPortVar() {
    const wa = parseFloat(document.getElementById('pv-wa').value) / 100 || 0;
    const sa = parseFloat(document.getElementById('pv-sa').value) / 100 || 0;
    const wb = parseFloat(document.getElementById('pv-wb').value) / 100 || 0;
    const sb = parseFloat(document.getElementById('pv-sb').value) / 100 || 0;
    const rho = parseFloat(document.getElementById('pv-rho').value) || 0;
    const variance = wa*wa*sa*sa + wb*wb*sb*sb + 2*wa*wb*sa*sb*rho;
    const sigma = Math.sqrt(variance);
    const fmt = v => (v * 100).toFixed(2) + '%';
    const weightedAvg = wa*sa + wb*sb;
    const benefit = weightedAvg - sigma;
    const benefitColor = benefit > 0 ? 'var(--green)' : benefit < 0 ? 'var(--red)' : 'var(--text-dim)';
    document.getElementById('pv-result').innerHTML =
      `σ<sub>p</sub>² = ${variance.toFixed(6)} &nbsp;→&nbsp; σ<sub>p</sub> = <span class="val" style="margin-left:4px">${fmt(sigma)}</span>
      <div style="margin-top:8px; font-size:12px; color:var(--text-muted)">Weighted avg of individual σ: ${fmt(weightedAvg)}</div>
      <div style="font-size:12px; color:${benefitColor}">Diversification benefit: ${fmt(benefit)} reduction in risk</div>`;
  }

  function calcSharpe() {
    const rp = parseFloat(document.getElementById('sh-rp').value) || 0;
    const rf = parseFloat(document.getElementById('sh-rf').value) || 0;
    const sd = parseFloat(document.getElementById('sh-sd').value) || 0;
    if (sd === 0) { document.getElementById('sh-result').innerHTML = '<span style="color:var(--red)">Error: std deviation cannot be zero</span>'; return; }
    const sharpe = (rp - rf) / sd;
    const color = sharpe >= 1 ? 'var(--green)' : sharpe >= 0.5 ? 'var(--gold)' : sharpe >= 0 ? 'var(--text-dim)' : 'var(--red)';
    const label = sharpe >= 1 ? 'Excellent' : sharpe >= 0.5 ? 'Good' : sharpe >= 0 ? 'Acceptable' : 'Poor';
    document.getElementById('sh-result').innerHTML =
      `Sharpe = (${rp}% − ${rf}%) / ${sd}% = <span class="val" style="margin-left:8px; color:${color}">${sharpe.toFixed(2)}</span> <span style="color:${color}; font-size:11px; margin-left:8px">${label}</span>
      <div style="margin-top:8px; font-size:12px; color:var(--text-muted)">Per 1% of risk taken, earned ${sharpe.toFixed(2)}% excess return above Rf</div>`;
  }

  function calcOptionValue() {
    const S = parseFloat(document.getElementById('op-s').value) || 0;
    const K = parseFloat(document.getElementById('op-k').value) || 0;
    const callIV = Math.max(S - K, 0);
    const putIV = Math.max(K - S, 0);
    const callStatus = S > K ? 'In the money' : S === K ? 'At the money' : 'Out of the money';
    const putStatus = S < K ? 'In the money' : S === K ? 'At the money' : 'Out of the money';
    const callColor = callIV > 0 ? 'var(--green)' : 'var(--text-muted)';
    const putColor = putIV > 0 ? 'var(--green)' : 'var(--text-muted)';
    document.getElementById('op-result').innerHTML =
      `<div style="padding:4px 0; border-bottom:1px solid var(--border)">Call intrinsic value = max(${S} − ${K}, 0) = <span style="color:${callColor}; font-weight:500">€${callIV.toFixed(2)}</span> <span style="color:${callColor}; font-size:11px; margin-left:8px">${callStatus}</span></div>
       <div style="padding:4px 0">Put intrinsic value &nbsp;= max(${K} − ${S}, 0) = <span style="color:${putColor}; font-weight:500">€${putIV.toFixed(2)}</span> <span style="color:${putColor}; font-size:11px; margin-left:8px">${putStatus}</span></div>`;
  }

  function calcDelta() {
    const dOp = parseFloat(document.getElementById('dl-op').value) || 0;
    const dSp = parseFloat(document.getElementById('dl-sp').value) || 0;
    if (dSp === 0) { document.getElementById('dl-result').innerHTML = '<span style="color:var(--red)">Error: stock move cannot be zero</span>'; return; }
    const delta = dOp / dSp;
    const abs = Math.abs(delta);
    const label = abs >= 0.8 ? 'Deep in the money' : abs >= 0.45 ? 'At the money' : abs >= 0.1 ? 'Out of the money' : 'Deep out of the money';
    const color = abs >= 0.5 ? 'var(--green)' : 'var(--text-dim)';
    document.getElementById('dl-result').innerHTML =
      `Delta = ${dOp} / ${dSp} = <span class="val" style="margin-left:8px; color:${color}">${delta.toFixed(3)}</span> <span style="color:${color}; font-size:11px; margin-left:8px">${label}</span>
      <div style="margin-top:8px; font-size:12px; color:var(--text-muted)">For every €1 move in the stock, option moves €${Math.abs(delta).toFixed(3)}</div>`;
  }

  function calcProtPut() {
    const shares = parseFloat(document.getElementById('pp-shares').value) || 0;
    const entry = parseFloat(document.getElementById('pp-entry').value) || 0;
    const strike = parseFloat(document.getElementById('pp-strike').value) || 0;
    const prem = parseFloat(document.getElementById('pp-prem').value) || 0;
    const exit = parseFloat(document.getElementById('pp-exit').value) || 0;
    const stockPL = (exit - entry) * shares;
    const putPayoff = Math.max(strike - exit, 0) * shares;
    const premiumCost = prem * shares;
    const netPL = stockPL + putPayoff - premiumCost;
    const unhedgedPL = stockPL;
    const saving = netPL - unhedgedPL;
    const fmt = v => (v < 0 ? '−€' : '€') + Math.abs(v).toLocaleString('en-EU');
    const col = v => v >= 0 ? 'var(--green)' : 'var(--red)';
    document.getElementById('pp-result').innerHTML =
      `<div style="padding:4px 0; border-bottom:1px solid var(--border); color:var(--text-muted)">Stock P&L &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:${col(stockPL)}">${fmt(stockPL)}</span></div>
       <div style="padding:4px 0; border-bottom:1px solid var(--border); color:var(--text-muted)">Put payoff &nbsp;&nbsp;&nbsp;&nbsp; <span style="color:${col(putPayoff)}">${fmt(putPayoff)}</span></div>
       <div style="padding:4px 0; border-bottom:1px solid var(--border); color:var(--text-muted)">Premium paid &nbsp; <span style="color:var(--red)">−${fmt(premiumCost)}</span></div>
       <div style="padding:6px 0; color:var(--text-muted)">Net P&L &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:${col(netPL)}; font-size:15px; font-weight:500">${fmt(netPL)}</span></div>
       <div style="font-size:12px; color:var(--text-muted); margin-top:4px">Without hedge: ${fmt(unhedgedPL)} &nbsp;|&nbsp; Hedge saved: <span style="color:var(--green)">${fmt(Math.abs(saving))}</span></div>`;
  }
  function calcLTVCAC() {
    const acv = parseFloat(document.getElementById('ltv-acv').value) || 0;
    const churn = parseFloat(document.getElementById('ltv-churn').value) || 0;
    const cac = parseFloat(document.getElementById('ltv-cac').value) || 0;
    if (churn <= 0 || cac <= 0) { document.getElementById('ltv-result').innerHTML = '<span style="color:var(--red)">Error: churn and CAC must be greater than zero</span>'; return; }
    const lifetime = 1 / (churn / 100);
    const ltv = acv * lifetime;
    const ratio = ltv / cac;
    const health = ratio >= 5 ? ['Exceptional', 'var(--green)'] : ratio >= 3 ? ['Healthy', 'var(--gold)'] : ['Weak — revisit unit economics', 'var(--red)'];
    const fmt = v => '€' + v.toLocaleString('en-EU', {maximumFractionDigits: 0});
    document.getElementById('ltv-result').innerHTML =
      `<div style="padding:4px 0; border-bottom:1px solid var(--border); color:var(--text-muted)">Customer Lifetime &nbsp; <span style="color:var(--text)">${lifetime.toFixed(1)} years</span></div>
       <div style="padding:4px 0; border-bottom:1px solid var(--border); color:var(--text-muted)">LTV &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--text)">${fmt(ltv)}</span></div>
       <div style="padding:4px 0; border-bottom:1px solid var(--border); color:var(--text-muted)">CAC &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:var(--text)">${fmt(cac)}</span></div>
       <div style="padding:6px 0; color:var(--text-muted)">LTV/CAC &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <span style="color:${health[1]}; font-size:15px; font-weight:500">${ratio.toFixed(1)}x — ${health[0]}</span></div>`;
  }
