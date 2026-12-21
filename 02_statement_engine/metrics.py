"""Every rule-book metric (rulebook/metrics.json) that SEC filings and daily prices can give, for each fiscal year
and the trailing 12 months (TTM = the last 4 quarters).

Inputs: the engine's annual table and quarterly table (sec_loader / yf_loader, 20 lines + attrs['extras'] with the
extra 'sec+' lines) and optional daily prices. Output: one JSON-ready dict the Statements page renders.
Conventions (metrics.json legend): flows over the period (TTM = sum of 4 quarters), balance-sheet items at period end,
'avg' = average of the period's start and end. A metric that cannot be computed honestly is None (page shows —).
"""
import json
import math
import os

import numpy as np
import pandas as pd

from bank import FLOWS as BANK_FLOWS
from sec_loader import EXTRA_FLOW

HERE = os.path.dirname(os.path.abspath(__file__))
DEFS_PATH = os.path.join(os.path.dirname(HERE), "rulebook", "metrics.json")
FLOWS = ["Revenue", "COGS", "Operating Income", "Interest Expense", "Net Income", "Depreciation",
         "Operating Cash Flow", "Capex"]
GROUPS = [("growth", "Growth"), ("margins", "Margins"), ("returns", "Returns"), ("efficiency", "Efficiency"),
          ("liquidity", "Liquidity"), ("leverage", "Debt & coverage"), ("quality", "Earnings quality"),
          ("capital_return", "Capital return"), ("per_share", "Per share"), ("valuation", "Valuation"),
          ("market", "Price & risk"), ("scores", "Scores"), ("sector_bank", "Bank"), ("sector_saas", "Software (SaaS)"),
          ("filings", "Filings")]
WHY_MISSING = {"est": "needs analyst estimates (later phase: nightly data)",
               "kpi": "needs company releases, 10-K text or the earnings call (later phase: AI notes)",
               "own": "needs ownership filings or short interest (later phase: nightly data)"}
UNIVERSE = {"magic_formula", "quality_composite", "multiple_vs_peers", "mohanram_g"}   # need every stock / peers ranked
NEEDS_MODEL = {"dcf_upside", "implied_growth", "roic_minus_wacc"}                     # on the Equity Research page


def defs():
    with open(DEFS_PATH, encoding="utf-8") as f:
        return json.load(f)["metrics"]


_GDPDEF = {}


def _deflator(year):
    """US GDP implicit price deflator (World Bank NY.GDP.DEFL.ZS, from BEA), index 1968 = 100, for Ohlson's SIZE term
    (Ohlson used the GNP deflator; the two series differ by a fraction of a percent). A year not published yet -> None."""
    if not _GDPDEF:
        import tempfile
        import time
        import urllib.request
        path = os.path.join(tempfile.gettempdir(), "divit_sec", "gdpdef_wb.json")
        try:
            if not (os.path.exists(path) and time.time() - os.path.getmtime(path) < 7 * 86400):
                raw = urllib.request.urlopen("https://api.worldbank.org/v2/country/USA/indicator/NY.GDP.DEFL.ZS"
                                             "?format=json&per_page=100", timeout=20).read().decode()
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(raw)
            with open(path, encoding="utf-8") as f:
                rows = json.load(f)[1]
        except Exception:
            return None
        _GDPDEF.update({int(r["date"]): float(r["value"]) for r in rows if r.get("value")})
    if 1968 not in _GDPDEF or year not in _GDPDEF:
        return None
    return _GDPDEF[year] / _GDPDEF[1968] * 100


# ------------------------------------------------------------------ period table
def _cols(df):
    """{period: {line: value}} from an engine table + its extras."""
    out = {}
    ex = df.attrs.get("extras", {}) or {}
    inv = df.attrs.get("investments", {}) or {}
    for c in df.columns:
        d = {r: (float(df.loc[r, c]) if pd.notna(df.loc[r, c]) else None) for r in df.index}
        for k, vals in ex.items():
            if not k.startswith("_"):
                d[k] = vals.get(c)
        d["Short-term Investments"] = inv.get(c, d.get("Short-term Investments"))
        for key in ("filled", "unverified"):     # copied from the nearest period / failed an accounting check
            for r, cs in (df.attrs.get(key, {}) or {}).items():
                if c in cs:
                    d[r] = None
        out[c] = d
    return out


def _ttm(q):
    """TTM columns from up to 12 quarters: the last 4, the 4 before and the 4 before that (for growth and the scores
    that compare two years). Flows are summed (a missing quarter makes the TTM value missing), balance-sheet lines
    are the last quarter's, shares the 4-quarter average."""
    cols = list(q.columns)
    if len(cols) < 4:
        return []
    data = _cols(q)
    flows = set(FLOWS) | set(EXTRA_FLOW) | set(BANK_FLOWS)

    def build(sel):
        last = data[sel[-1]]
        d = {}
        for k in set().union(*[data[c].keys() for c in sel]):
            vals = [data[c].get(k) for c in sel]
            if k in flows:
                d[k] = sum(vals) if all(v is not None for v in vals) else None
            elif k == "Shares":                      # average of the 4 quarters' filed counts, all 4 needed
                d[k] = float(np.mean(vals)) if all(vals) else None
            else:
                d[k] = last.get(k)
        return d

    ends = q.attrs.get("ends", {})

    def back_to_back(sel):                       # 4 quarters in a row, no gap (a dropped quarter must not be skipped)
        ds = [pd.Timestamp(ends[c]) for c in sel if c in ends]
        return len(ds) == len(sel) and all(80 <= (b - a).days <= 125 for a, b in zip(ds, ds[1:]))

    out = []
    for k in range(3):
        if len(cols) < 4 * (k + 1):
            break
        sel = cols[len(cols) - 4 * (k + 1): len(cols) - 4 * k]
        if not back_to_back(sel):
            break
        out.append(build(sel))
    return out


def table(annual, quarterly=None):
    """Ordered periods (FY..., TTM) with a 'previous period' link for each (TTM -> TTM a year earlier)."""
    data = _cols(annual)
    order = list(annual.columns)
    prev = {c: (order[i - 1] if i else None) for i, c in enumerate(order)}
    ends = annual.attrs.get("ends", {})
    if quarterly is not None and quarterly.shape[1] >= 4:
        qends = quarterly.attrs.get("ends", {})
        last_q = quarterly.columns[-1]
        newer = (qends.get(last_q) and ends.get(order[-1]) and qends[last_q] > ends[order[-1]]) or \
                (not qends and not ends)
        ttm = _ttm(quarterly)
        if ttm and newer:
            lab = f"TTM {last_q}"
            names = [lab, "_ttm_prev", "_ttm_prev2"][:len(ttm)]
            for k, (nm, d) in enumerate(zip(names, ttm)):
                data[nm] = d
                prev[nm] = names[k + 1] if k + 1 < len(names) else None
            order.append(lab)
            ends[lab] = qends.get(last_q)
    return order, data, prev, ends


# ------------------------------------------------------------------ helpers
def _div(a, b, floor=None):
    if a is None or b is None or b <= 0 or (floor is not None and b < floor):
        return None
    return a / b


def _gr(a, b):
    if a is None or b is None or b <= 0 or a < 0:
        return None
    return a / b - 1


def _avg(a, b):
    if a is None:
        return None
    return (a + b) / 2 if b is not None else a


def _sub(a, b):
    return None if a is None or b is None else a - b


# ------------------------------------------------------------------ one period
def period(data, prev, c, price=None, bench=None):
    """All filing metrics for period c (plus price metrics when `price` is given)."""
    X = data[c]
    p = prev.get(c)
    P = data.get(p) if p else None
    pp = prev.get(p) if p else None
    PP = data.get(pp) if pp else None
    g = lambda k, d=X: (d or {}).get(k)
    z = lambda k, d=X: (d or {}).get(k) or 0.0
    rev, rev_p = g("Revenue"), g("Revenue", P)
    m = {}
    if not rev or rev <= 0:
        return m
    oi, oi_p, ni, ni_p = g("Operating Income"), g("Operating Income", P), g("Net Income"), g("Net Income", P)
    cogs, cogs_p = g("COGS"), g("COGS", P)
    da, da_p = g("Depreciation"), g("Depreciation", P)
    ocf, ocf_p = g("Operating Cash Flow"), g("Operating Cash Flow", P)
    capex, capex_p = g("Capex"), g("Capex", P)
    capex, capex_p = (abs(capex) if capex is not None else None), (abs(capex_p) if capex_p is not None else None)
    fcf = ocf - capex if ocf is not None and capex is not None else None
    fcf_p = ocf_p - capex_p if ocf_p is not None and capex_p is not None else None
    ta, ta_p = g("Total Assets"), g("Total Assets", P)
    eq, eq_p = g("Equity"), g("Equity", P)
    ca, cl, ca_p, cl_p = g("Current Assets"), g("Current Liabilities"), g("Current Assets", P), g("Current Liabilities", P)
    tl, tl_p = g("Total Liabilities"), g("Total Liabilities", P)
    debt, debt_p = g("Total Debt"), g("Total Debt", P)
    cash = z("Cash") + z("Short-term Investments")
    cash_p = z("Cash", P) + z("Short-term Investments", P) if P else None
    rec, rec_p, inv, inv_p = g("Receivables"), g("Receivables", P), g("Inventory"), g("Inventory", P)
    ppe, ppe_p = g("PP&E"), g("PP&E", P)
    sh, sh_p = g("Shares"), g("Shares", P)
    intexp = g("Interest Expense")
    ebitda = oi + da if oi is not None and da is not None else None
    ebitda_p = oi_p + da_p if oi_p is not None and da_p is not None else None
    avg_ta, avg_eq = _avg(ta, ta_p), _avg(eq, eq_p)
    pti, tax = g("Pre-tax Income"), g("Income Tax")
    rate = tax / pti if tax is not None and pti and pti > 0 and 0 <= tax / pti <= 0.5 else None
    t_eff = rate                                       # the company's own effective rate; none -> NOPAT metrics show —
    debt_known = debt is not None and not (debt == 0 and (intexp or 0) > 0.002 * rev)   # data guard 'debt_known'
    ic = debt + eq - cash if debt_known and eq is not None else None
    ic_p = debt_p + eq_p - cash_p if P and debt_p is not None and eq_p is not None else None
    ltd, ltd_p = g("Long-term Debt"), g("Long-term Debt", P)
    if ltd is None and debt == 0:
        ltd = 0.0
    if ltd_p is None and debt_p == 0:
        ltd_p = 0.0
    std = debt - ltd if debt_known and ltd is not None else None       # current portion + short-term borrowings
    so, so_p = g("Shares Outstanding"), g("Shares Outstanding", P)

    # growth
    m["rev_growth_yoy"] = _gr(rev, rev_p)
    rev_pp = g("Revenue", PP)
    gr_prev = _gr(rev_p, rev_pp)
    m["rev_accel"] = _sub(m["rev_growth_yoy"], gr_prev)
    for n, key in ((3, "rev_cagr_3y"), (5, "rev_cagr_5y")):
        back, cc = c, 0
        while back and cc < n:
            back, cc = prev.get(back), cc + 1
        r0 = g("Revenue", data.get(back)) if back and back != "_ttm_prev" and cc == n else None
        m[key] = (rev / r0) ** (1 / n) - 1 if r0 and r0 > 0 and not c.startswith("TTM") else None
    gp = rev - cogs if cogs is not None and cogs > 0 else None
    gp_p = rev_p - cogs_p if rev_p and cogs_p is not None and cogs_p > 0 else None
    m["gp_growth"] = _gr(gp, gp_p)
    m["ebitda_growth"] = _gr(ebitda, ebitda_p) if ebitda_p and ebitda_p > 0 else None
    m["ebit_growth"] = _gr(oi, oi_p) if oi_p and oi_p > 0 else None
    eps, eps_p = g("EPS Diluted"), g("EPS Diluted", P)         # as reported (TTM = sum of the 4 quarters)
    m["eps_growth"] = _gr(eps, eps_p) if eps and eps > 0 and eps_p and eps_p > 0 else None
    m["ocf_growth"] = _gr(ocf, ocf_p)
    m["fcf_growth"] = _gr(fcf, fcf_p) if fcf and fcf > 0 and fcf_p and fcf_p > 0 else None
    bvps, bvps_p = _div(eq, so), _div(eq_p, so_p)             # per share outstanding at the period end
    m["bvps_growth"] = _gr(bvps, bvps_p) if bvps and bvps > 0 else None
    dps, dps_p = g("Dividends per Share"), g("Dividends per Share", P)
    m["dps_growth"] = _gr(dps, dps_p) if dps and dps_p else None
    m["backlog_growth"] = _gr(g("Backlog (RPO)"), g("Backlog (RPO)", P))

    # margins
    m["gross_margin"] = gp / rev if gp is not None else None
    m["ebitda_margin"] = ebitda / rev if ebitda is not None else None
    m["op_margin"] = oi / rev if oi is not None else None
    m["net_margin"] = ni / rev if ni is not None else None
    m["ocf_margin"] = ocf / rev if ocf is not None else None
    m["fcf_margin"] = fcf / rev if fcf is not None else None
    m["capex_pct"] = capex / rev if capex is not None else None
    m["da_pct"] = da / rev if da is not None else None
    m["pretax_margin"] = pti / rev if pti is not None else None
    m["rd_pct"] = g("R&D") / rev if g("R&D") is not None else None
    m["sga_pct"] = g("SG&A") / rev if g("SG&A") is not None else None
    m["sbc_pct"] = g("Stock-based Comp") / rev if g("Stock-based Comp") is not None else None
    m["tax_rate"] = tax / pti if tax is not None and pti and pti > 0 else None
    op_m_p = oi_p / rev_p if oi_p is not None and rev_p else None
    m["margin_change"] = _sub(m["op_margin"], op_m_p)
    m["incremental_margin"] = ((oi - oi_p) / (rev - rev_p) if oi is not None and oi_p is not None and rev_p
                               and rev - rev_p > 0.02 * rev_p else None)

    # returns
    m["roe"] = _div(ni, avg_eq) if ni is not None else None
    roe_p = _div(ni_p, _avg(eq_p, g("Equity", PP))) if ni_p is not None else None
    m["roe_change"] = _sub(m["roe"], roe_p)
    m["roa"] = _div(ni, avg_ta) if ni is not None else None
    avg_ic = _avg(ic, ic_p) if ic is not None else None
    m["roic"] = _div(oi * (1 - t_eff), avg_ic) if oi is not None and t_eff is not None and avg_ic else None
    m["croic"] = _div(fcf, avg_ic) if fcf is not None and avg_ic else None
    m["roce"] = _div(oi, ta - cl if ta and cl is not None else None) if oi is not None else None
    m["gp_assets"] = _div(gp, ta) if gp is not None else None
    m["dupont_net_margin"] = m["net_margin"]
    m["dupont_turnover"] = _div(rev, avg_ta)
    m["dupont_multiplier"] = _div(avg_ta, avg_eq) if avg_eq and avg_eq > 0 else None
    m["dupont_tax_burden"] = _div(ni, pti) if ni is not None and pti and pti > 0 else None
    m["dupont_interest_burden"] = _div(pti, oi) if pti is not None and oi and oi > 0 else None

    # efficiency
    m["asset_turnover"] = m["dupont_turnover"]
    m["fixed_asset_turnover"] = _div(rev, _avg(ppe, ppe_p))
    m["dso"] = _avg(rec, rec_p) / rev * 365 if rec is not None else None
    m["dio"] = _avg(inv, inv_p) / cogs * 365 if inv and cogs and cogs > 0 else None
    m["inventory_turnover"] = _div(cogs, _avg(inv, inv_p)) if inv and cogs else None
    ap, ap_p = g("Accounts Payable"), g("Accounts Payable", P)
    m["dpo"] = _avg(ap, ap_p) / cogs * 365 if ap is not None and cogs and cogs > 0 else None
    m["ccc"] = (m["dso"] + (m["dio"] or 0) - m["dpo"]) if m["dso"] is not None and m["dpo"] is not None else None
    m["nwc_pct"] = ((ca - z("Cash") - z("Short-term Investments") - (cl - std)) / rev
                    if ca is not None and cl is not None and std is not None else None)
    m["capex_to_da"] = _div(capex, da) if capex is not None else None

    # liquidity
    m["current_ratio"] = _div(ca, cl)
    m["quick_ratio"] = _div((ca or 0) - (inv or 0), cl) if ca is not None else None
    m["cash_ratio"] = _div(cash, cl)
    m["ocf_to_cl"] = _div(ocf, cl)
    cash_opex = rev - oi - da if oi is not None and da is not None else None   # operating costs before depreciation
    m["defensive_interval"] = (_div(cash + rec, cash_opex / 365) if cash_opex and cash_opex > 0 and rec is not None else None)
    m["cash_runway"] = cash / (-fcf) * 12 if fcf is not None and fcf < 0 else None

    # leverage
    m["debt_to_equity"] = _div(debt, eq) if debt_known else None
    m["debt_to_assets"] = _div(debt, ta) if debt_known else None
    m["debt_to_capital"] = _div(debt, debt + eq) if debt_known and eq is not None and debt + eq > 0 else None
    m["liabilities_to_assets"] = _div(tl, ta)
    m["net_debt"] = debt + z("Lease Liabilities") - cash if debt_known else None
    m["net_debt_to_ebitda"] = (debt - cash) / ebitda if debt_known and ebitda and ebitda > 0 else None
    m["debt_to_ebitda"] = _div(debt, ebitda) if debt_known and ebitda and ebitda > 0 else None
    # FFO (S&P: cash flow before working-capital changes) needs the working-capital lines; not estimated from NI + D&A
    ffo = None
    m["ffo_to_debt"] = None
    m["cfo_to_debt"] = _div(ocf, debt) if debt_known and debt else None
    m["focf_to_debt"] = _div(fcf, debt) if debt_known and debt else None
    m["interest_coverage"] = _div(oi, intexp, 1e-9) if intexp and intexp > 0 and oi is not None else None
    m["ebitda_interest"] = _div(ebitda, intexp, 1e-9) if intexp and intexp > 0 and ebitda is not None else None
    m["equity_negative"] = (eq < 0) if eq is not None else None
    dcf = fcf - z("Dividends Paid") - z("Buybacks") if fcf is not None else None
    m["dcf_to_debt"] = _div(dcf, debt) if debt_known and debt else None
    ip = g("Interest Paid")
    m["ffo_cash_interest"] = (ffo + ip) / ip if ffo is not None and ip and ip > 0 else None
    lease = g("Lease Cost")
    m["fccr"] = ((oi + lease) / ((intexp or 0) + lease) if oi is not None and lease and (intexp or 0) + lease > 0 else None)
    m["debt_maturity_12m"] = std / cash if std is not None and cash > 0 else None

    # earnings quality
    m["cash_conversion"] = _div(ocf, ni, 0.01 * rev) if ocf is not None and ni else None
    m["fcf_conversion"] = _div(fcf, ni, 0.01 * rev) if fcf is not None and ni else None
    m["sloan_accruals"] = (ni - ocf) / avg_ta if ni is not None and ocf is not None and avg_ta else None
    m["tata"] = (ni - ocf) / ta if ni is not None and ocf is not None and ta else None
    m["one_off_gains"] = (ni > 1.2 * oi) if ni is not None and oi is not None and oi > 0 else None
    m["dso_vs_growth"] = _sub(_gr(rec, rec_p), m["rev_growth_yoy"])
    m["inventory_vs_growth"] = _sub(_gr(inv, inv_p), m["rev_growth_yoy"]) if inv else None
    gppe, gppe_p = g("Gross PP&E"), g("Gross PP&E", P)
    m["dep_rate_change"] = (da / gppe - da_p / gppe_p) if da and gppe and da_p and gppe_p else None
    sbc = g("Stock-based Comp")
    m["sbc_to_fcf"] = _div(sbc, fcf) if sbc is not None and fcf and fcf > 0 else None
    gw = g("Goodwill")
    m["goodwill_to_assets"] = ((gw or 0) + z("Intangibles")) / ta if ta and (gw is not None or g("Intangibles") is not None) else None

    # capital return
    m["net_share_issuance"] = _gr(sh, sh_p)
    m["asset_growth"] = _gr(ta, ta_p)
    divs, bb = g("Dividends Paid"), g("Buybacks")
    m["payout_ratio"] = _div(divs, ni) if divs is not None and ni and ni > 0 else None
    m["fcf_payout"] = _div((divs or 0) + (bb or 0), fcf) if (divs is not None or bb is not None) and fcf and fcf > 0 else None
    acq = g("Acquisitions")
    nwc = (ca - cl) if ca is not None and cl is not None else None
    nwc_p = (ca_p - cl_p) if ca_p is not None and cl_p is not None else None
    nopat = oi * (1 - t_eff) if oi is not None and t_eff is not None else None
    m["reinvestment_rate"] = (_div(capex - da + (nwc - nwc_p) + (acq or 0), nopat)
                              if nopat and nopat > 0 and nwc is not None and nwc_p is not None and capex is not None
                              and da is not None else None)
    m["acquisitions_pct_ocf"] = _div(acq, ocf) if acq is not None and ocf and ocf > 0 else None

    # per share
    m["eps_diluted"] = eps
    m["bvps"] = bvps
    m["fcf_per_share"] = _div(fcf, sh) if fcf is not None else None
    m["ocf_per_share"] = _div(ocf, sh) if ocf is not None else None
    m["rev_per_share"] = _div(rev, sh)
    tbv = eq - (gw or 0) - z("Intangibles") if eq is not None else None
    m["tbvps"] = _div(tbv, so) if tbv is not None else None
    m["dps"] = dps

    # banks (bank lines: deposits, loans, provisions, noninterest expense)
    if g("Deposits"):
        m["bank_efficiency"] = _div(g("Noninterest Expense"), rev) if g("Noninterest Expense") is not None else None
        m["bank_ldr"] = _div(g("Loans"), g("Deposits"))
        prov, loans = g("Provision for Credit Losses"), _avg(g("Loans"), g("Loans", P))
        m["bank_credit_cost"] = _div(prov, loans) if prov is not None else None
        m["bank_deposit_growth"] = _gr(g("Deposits"), g("Deposits", P))
    m["saas_rpo"] = g("Backlog (RPO)")
    m["deferred_rev_growth"] = _gr(g("Deferred Revenue"), g("Deferred Revenue", P))

    # scores
    m["rule_of_40"] = (m["rev_growth_yoy"] + m["ebitda_margin"]) if None not in (m["rev_growth_yoy"], m["ebitda_margin"]) else None
    m["altman_z2"] = None
    if ta and tl and None not in (ca, cl, oi, eq, g("Retained Earnings")):
        m["altman_z2"] = 6.56 * (ca - cl) / ta + 3.26 * g("Retained Earnings") / ta + 6.72 * oi / ta + 1.05 * eq / tl
    m["piotroski_f"] = _piotroski(X, P, PP)
    m["montier_c"] = _montier(X, P)
    m["beneish_m"] = _beneish(X, P)
    m["ohlson_o"] = _ohlson(X, P, c)

    if price:
        m.update(_valuation(X, m, price, fcf, ebitda, gp, debt, cash, ta, tl, ca, cl, oi, rev, debt_known, eps))
    return m


def _piotroski(X, P, PP):
    """Piotroski (2000), the 9 tests as defined in the paper: ROA and CFO on beginning-of-year assets; leverage =
    long-term debt / average total assets; liquidity = current ratio; EQ_OFFER = shares outstanding did not rise;
    margin = gross margin; turnover = sales / beginning assets. Any input not reported -> no score (None)."""
    try:
        if P is None or PP is None:
            return None
        g = lambda k, d: d.get(k)
        need = [(k, d) for d in (X, P) for k in ("Net Income", "Operating Cash Flow", "Total Assets", "Long-term Debt",
                                                 "Current Assets", "Current Liabilities", "Shares Outstanding", "COGS",
                                                 "Revenue")]
        if any(g(k, d) is None for k, d in need) or g("Total Assets", PP) is None or g("Net Income", P) is None:
            return None
        ta_p, ta_pp = g("Total Assets", P), g("Total Assets", PP)
        roa1, roa0 = g("Net Income", X) / ta_p, g("Net Income", P) / ta_pp
        cfo1 = g("Operating Cash Flow", X) / ta_p
        lev1 = g("Long-term Debt", X) / ((g("Total Assets", X) + ta_p) / 2)
        lev0 = g("Long-term Debt", P) / ((ta_p + ta_pp) / 2)
        cr1 = g("Current Assets", X) / g("Current Liabilities", X)
        cr0 = g("Current Assets", P) / g("Current Liabilities", P)
        gm1 = 1 - g("COGS", X) / g("Revenue", X)
        gm0 = 1 - g("COGS", P) / g("Revenue", P)
        at1, at0 = g("Revenue", X) / ta_p, g("Revenue", P) / ta_pp
        bits = [roa1 > 0, cfo1 > 0, roa1 > roa0, cfo1 > roa1, lev1 < lev0 or (lev1 == 0 and lev0 == 0), cr1 > cr0,
                g("Shares Outstanding", X) <= g("Shares Outstanding", P), gm1 > gm0, at1 > at0]
        return int(sum(bits))
    except (TypeError, ZeroDivisionError, AttributeError):
        return None


def _montier(X, P):
    """Montier (2008) C-score, 6 binary signals. Depreciation test uses gross PP&E when tagged, else net PP&E."""
    try:
        need = ("Current Assets", "Operating Cash Flow", "Net Income", "Receivables", "Revenue", "Gross PP&E",
                "Depreciation", "Total Assets", "Cash")
        if P is None or any(X.get(k) is None or P.get(k) is None for k in need):
            return None
        z = lambda k, d: d.get(k) or 0.0
        rev, rev_p = z("Revenue", X), z("Revenue", P)
        ni, ocf, ni_p, ocf_p = z("Net Income", X), z("Operating Cash Flow", X), z("Net Income", P), z("Operating Cash Flow", P)
        oca = lambda d: (z("Current Assets", d) - z("Cash", d) - z("Short-term Investments", d) - z("Receivables", d)
                         - z("Inventory", d)) / z("Revenue", d)
        base = "Gross PP&E"                                  # Montier (2008): depreciation / gross PP&E
        cogs, cogs_p = z("COGS", X), z("COGS", P)
        bits = [(ni - ocf) > (ni_p - ocf_p),
                z("Receivables", X) / rev > z("Receivables", P) / rev_p,
                bool(z("Inventory", X) and cogs and cogs_p and z("Inventory", X) / cogs > z("Inventory", P) / cogs_p),
                oca(X) > oca(P),
                z("Depreciation", X) / max(z(base, X), 1) < z("Depreciation", P) / max(z(base, P), 1),
                z("Total Assets", X) / z("Total Assets", P) - 1 > 0.10]
        return int(sum(bits))
    except (TypeError, ZeroDivisionError, AttributeError):
        return None


def _beneish(X, P):
    """Beneish (1999) 8-variable M-score; every input must be reported (no neutral stand-ins)."""
    try:
        z = lambda k, d: d.get(k) or 0.0
        rev, rev_p = z("Revenue", X), z("Revenue", P)
        ta, ta_p = z("Total Assets", X), z("Total Assets", P)
        need = ("Receivables", "COGS", "SG&A", "Current Assets", "PP&E", "Depreciation", "Net Income",
                "Operating Cash Flow", "Current Liabilities", "Long-term Debt")
        if P is None or not (rev and rev_p and ta and ta_p) or any(X.get(k) is None or P.get(k) is None for k in need):
            return None
        dsri = (z("Receivables", X) / rev) / (z("Receivables", P) / rev_p)
        gm, gm_p = (1 - z("COGS", X) / rev), (1 - z("COGS", P) / rev_p)
        gmi = gm_p / gm
        aqi = (1 - (z("Current Assets", X) + z("PP&E", X)) / ta) / (1 - (z("Current Assets", P) + z("PP&E", P)) / ta_p)
        sgi = rev / rev_p
        dep, dep_p = z("Depreciation", X), z("Depreciation", P)
        depi = (dep_p / (dep_p + z("PP&E", P))) / (dep / (dep + z("PP&E", X)))
        sgai = (z("SG&A", X) / rev) / (z("SG&A", P) / rev_p)
        tata = (z("Net Income", X) - z("Operating Cash Flow", X)) / ta
        lvgi = ((z("Current Liabilities", X) + z("Long-term Debt", X)) / ta) / ((z("Current Liabilities", P) + z("Long-term Debt", P)) / ta_p)
        return (-4.84 + 0.920 * dsri + 0.528 * gmi + 0.404 * aqi + 0.892 * sgi + 0.115 * depi - 0.172 * sgai
                + 4.679 * tata - 0.327 * lvgi)
    except (TypeError, ZeroDivisionError, AttributeError):
        return None


def _ohlson(X, P, c):
    """Ohlson (1980) model 1, 1-year bankruptcy probability; assets in dollars / US GDP deflator (1968 = 100) of the
    year before the balance sheet (p. 118); cutoff 0.038 (p. 126)."""
    try:
        ta, tl, ca, cl, ni = (X.get(k) for k in ("Total Assets", "Total Liabilities", "Current Assets", "Current Liabilities", "Net Income"))
        ni1 = P.get("Net Income")
        da = X.get("Depreciation")          # FFO = net income + depreciation (Ohlson's 1980 funds statement)
        if None in (ta, tl, ca, cl, ni, ni1, da) or ta <= 0 or tl <= 0 or ca <= 0:
            return None
        year = int("".join(ch for ch in c.split()[-1] if ch.isdigit())[-4:])
        idx = _deflator(year - 1)
        if idx is None:
            return None
        size = math.log(ta / idx)
        chin = (ni - ni1) / (abs(ni) + abs(ni1)) if (abs(ni) + abs(ni1)) else 0.0
        intwo = 1.0 if ni < 0 and ni1 < 0 else 0.0
        o = (-1.32 - 0.407 * size + 6.03 * tl / ta - 1.43 * (ca - cl) / ta + 0.0757 * cl / ca - 1.72 * (1.0 if tl > ta else 0.0)
             - 2.37 * ni / ta - 1.83 * (ni + da) / tl + 0.285 * intwo - 0.521 * chin)
        return 1 / (1 + math.exp(-o))
    except (TypeError, ValueError, ZeroDivisionError, OverflowError, AttributeError):
        return None


def _valuation(X, m, price, fcf, ebitda, gp, debt, cash, ta, tl, ca, cl, oi, rev, debt_known, eps):
    """Multiples on the share price at the period end (today for the latest column). Market cap = close x shares
    outstanding at the period end (today: Yahoo, all share classes)."""
    px, mc = price.get("price"), price.get("market_cap")
    out = {"market_cap": mc}
    if not mc:
        return out
    ev = mc + (debt or 0) + (X.get("Preferred Stock") or 0) + (X.get("Minority Interest") or 0) - cash if debt_known else None
    out.update(ev=ev,
               # price / diluted EPS as reported; a filer whose EPS is not in the data (Yahoo, non-US): market cap /
               # net income, the same ratio on period-end shares instead of the year's weighted average
               pe_ttm=(px / eps if px and eps and eps > 0 else
                       (mc / X["Net Income"] if eps is None and mc and (X.get("Net Income") or 0) > 0 else None)),
               ev_ebitda=_div(ev, ebitda) if ev and ebitda and ebitda > 0 else None,
               ev_ebit=_div(ev, oi) if ev and oi and oi > 0 else None,
               ev_sales=ev / rev if ev else None,
               ev_gross_profit=_div(ev, gp) if ev and gp else None,
               ps=mc / rev,
               pb=_div(mc, X.get("Equity")),
               ptbv=_div(px, m.get("tbvps")) if px and m.get("tbvps") and m["tbvps"] > 0 else None,
               p_fcf=mc / fcf if fcf and fcf > 0 else None,
               fcf_yield=fcf / mc if fcf is not None else None,
               earnings_yield=_div(oi, ev) if oi is not None and ev and ev > 0 else None,
               dividend_yield=(m["dps"] / px) if m.get("dps") and px else None,
               buyback_yield=((X.get("Buybacks") or 0) - (X.get("Stock Issued") or 0)) / mc if X.get("Buybacks") is not None else None)
    if X.get("Buybacks") is not None or X.get("Dividends Paid") is not None:
        paydown = (X.get("Debt Repaid") or 0) - (X.get("Debt Issued") or 0)
        out["shareholder_yield"] = ((X.get("Dividends Paid") or 0) + (X.get("Buybacks") or 0) - (X.get("Stock Issued") or 0)
                                    + paydown) / mc
    if ta and tl and None not in (ca, cl, oi, X.get("Retained Earnings")):
        out["altman_z"] = (1.2 * (ca - cl) / ta + 1.4 * X.get("Retained Earnings") / ta + 3.3 * oi / ta
                           + 0.6 * mc / tl + 1.0 * rev / ta)
    return out


# ------------------------------------------------------------------ prices
def market(hist, bench):
    """Price & risk metrics from daily closes (pandas Series, oldest first) and the S&P 500 (SPY) closes."""
    out = {}
    if hist is None or len(hist) < 60:
        return out
    close = hist["Close"].astype(float)
    r = close.pct_change().dropna()
    last = close.iloc[-1]
    yr = close[close.index >= close.index[-1] - pd.Timedelta(days=365)]
    out["volatility"] = float(r[-252:].std() * math.sqrt(252))
    out["max_drawdown"] = float(last / yr.max() - 1)
    month_ago = close[close.index <= close.index[-1] - pd.Timedelta(days=30)]
    year_ago = close[close.index <= close.index[-1] - pd.Timedelta(days=365)]
    if len(month_ago) and len(year_ago):
        out["momentum_12_1"] = float(month_ago.iloc[-1] / year_ago.iloc[-1] - 1)
    if "Volume" in hist:
        out["avg_volume"] = float((hist["Close"] * hist["Volume"]).iloc[-20:].mean())
    if bench is not None and len(bench) > 60:
        b = bench["Close"].astype(float)
        j = pd.concat([r, b.pct_change()], axis=1, join="inner").dropna().iloc[-504:]   # 2 years of days
        if len(j) > 120:
            cov = np.cov(j.iloc[:, 0], j.iloc[:, 1])
            out["beta"] = float(cov[0, 1] / cov[1, 1])
        rs = {}
        for months in (3, 6, 12):
            t0 = close.index[-1] - pd.Timedelta(days=int(months * 30.4))
            a, bb = close[close.index <= t0], b[b.index <= t0]
            if len(a) and len(bb):
                rs[f"{months}m"] = float((last / a.iloc[-1]) / (b.iloc[-1] / bb.iloc[-1]) - 1)
        out["rel_strength"] = rs.get("12m")
        out["_rel_strength_all"] = rs
    return out


def close_on(hist, day):
    """Last close on or before a date (period-end price for historical multiples)."""
    if hist is None or not day:
        return None
    s = hist["Close"][hist.index <= pd.Timestamp(day).tz_localize(hist.index.tz) if hist.index.tz else pd.Timestamp(day)]
    return float(s.iloc[-1]) if len(s) else None


# ------------------------------------------------------------------ all of it
def analyse(annual, quarterly=None, hist=None, bench=None, market_cap=None, fx=None):
    """market_cap: today's, in the quote currency (all share classes / ADRs). fx: daily rate quote -> reporting currency
    when they differ (TSM: USD ADR, TWD statements). A past period's market cap = today's x price change x share-count
    change, converted at that day's rate, so ADR ratios and share classes cancel out."""
    order, data, prev, ends = table(annual, quarterly)
    values = {}
    latest = order[-1]
    px_now = float(hist["Close"].iloc[-1]) if hist is not None and len(hist) else None
    fx_now = float(fx["Close"].iloc[-1]) if fx is not None and len(fx) else (1.0 if fx is None else None)
    sdate = {}
    for df in (annual, quarterly):
        if df is not None:
            sdate.update((df.attrs.get("extras") or {}).get("_shares_date", {}))
    day = lambda c: sdate.get(c.replace("TTM ", ""), ends.get(c))
    # k = statement shares per quoted share (ADR ratio, or share class: BRK-B = 1/1500 of a Class A share).
    # Taken from today's market cap and only used when it is a whole ratio (1, 2, 1/5, 1500...): else no prices.
    so_last, k = data[latest].get("Shares Outstanding"), None
    if not so_last:          # only to find the whole ratio below: the newest filed count of any period will do
        so_last = next((data[c].get("Shares Outstanding") for c in reversed(order) if data[c].get("Shares Outstanding")), None)
    # a ratio other than 1 exists only for ADRs (quoted in another currency, or statements from Yahoo for a foreign
    # filer) and companies with several share classes (cover page). A single-class company whose ratio is off has
    # issued or bought back shares since its last filing (Transocean 2026: x2 after a merger): its ratio stays 1 and
    # past market caps use the counts filed for each period; today's uses Yahoo's (all shares now).
    structural = fx is not None or (annual.attrs.get("extras") or {}).get("_multi_class") \
        or not str(annual.attrs.get("source", "")).startswith("SEC")
    drift = None
    if px_now and market_cap and so_last and fx_now:
        r = market_cap / (px_now * so_last)
        if structural:
            # whole ratios that exist: 1 share, ADRs (2, 3, 4, 5, 8, 10, 20...), Berkshire A = 1,500 B
            nice = [1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 100, 1500]
            cands = [float(n) for n in nice] + [1.0 / n for n in nice[1:]]
            best = min(cands, key=lambda q: abs(r / q - 1))
            k = best if abs(r / best - 1) < 0.03 else None
        elif 1 / 3 <= r <= 3:            # beyond 3x it is more likely a unit error than real issuance: no prices
            k = 1.0
            drift = r - 1 if abs(r - 1) >= 0.03 else None
    for c in order:
        price = None
        if k and c == latest:
            price = {"price": px_now * k * fx_now, "market_cap": market_cap * fx_now, "date": None}
        elif k:
            d = day(c)
            px, so = close_on(hist, d), data[c].get("Shares Outstanding")
            rate = close_on(fx, d) if fx is not None else 1.0
            if px and so and rate:
                price = {"price": px * k * rate, "market_cap": px * k * rate * so, "date": d}
        values[c] = period(data, prev, c, price)
    mk = market(hist, bench)
    values[latest].update({k: v for k, v in mk.items() if not k.startswith("_")})
    # P/E vs its own 5-year average (FY-end prices)
    pes = [values[c].get("pe_ttm") for c in order[:-1] if values[c].get("pe_ttm")]
    if values[latest].get("pe_ttm") and len(pes) >= 3:
        values[latest]["pe_vs_5y"] = values[latest]["pe_ttm"] / float(np.mean(pes)) - 1
    for c in order[1:]:                                   # quarter-to-quarter growth needs the quarterly view
        values[c].setdefault("rev_growth_qoq", None)
    if quarterly is not None and quarterly.shape[1] >= 2:
        rq = quarterly.loc["Revenue"].astype(float)
        if rq.iloc[-2] > 0:
            values[latest]["rev_growth_qoq"] = float(rq.iloc[-1] / rq.iloc[-2] - 1)
    if annual.attrs.get("recast"):
        values[latest]["xbrl_recast_ni"] = annual.attrs["recast"]

    groups, missing, shown = [], [], 0
    by_group = {g: [] for g, _ in GROUPS}
    for d in defs():
        vals = [_clean(values[c].get(d["id"])) for c in order]
        have = any(v is not None for v in vals)
        row = {k: d.get(k) for k in ("id", "name", "unit", "better", "formula", "why", "data")}
        row["values"] = vals
        if d["id"] == "rel_strength" and mk.get("_rel_strength_all"):
            row["detail"] = mk["_rel_strength_all"]
        if have and d["group"] in by_group:
            by_group[d["group"]].append(row)
            shown += 1
        else:
            missing.append({"id": d["id"], "name": d["name"], "group": d["group"], "reason": _reason(d)})
    for gid, gname in GROUPS:
        if by_group[gid]:
            groups.append({"id": gid, "name": gname, "rows": by_group[gid]})
    return {"columns": order, "ends": {c: ends.get(c) for c in order}, "groups": groups, "missing": missing,
            "price_dates": {c: day(c) for c in order[:-1]}, "share_ratio": k, "share_drift": drift,
            "counts": {"shown": shown, "total": len(defs())}}


def _clean(v):
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if v is None:
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return v
    return v if np.isfinite(v) else None


def _reason(d):
    if d["data"] in WHY_MISSING:
        return WHY_MISSING[d["data"]]
    if d["id"] in UNIVERSE:
        return "needs every stock or its competitors ranked together (later phase: scanner)"
    if d["id"] in NEEDS_MODEL:
        return "comes from the valuation model on the Equity Research page"
    if d["group"].startswith("sector_"):
        return "sector metric: not reported by this company"
    return "not in this company's filings (or not meaningful, e.g. negative earnings)"
