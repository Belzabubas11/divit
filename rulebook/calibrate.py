"""Calibrate the rule book on the whole S&P 500 (non-financials) from SEC filings.

For every company in data/sp500.json: read annual statements with sec_loader.from_sec, compute the metrics the
engine's 20 lines support (data = 'have'), the Piotroski F, Altman Z'' and Montier C scores, then write
  rulebook/sp500_metrics.json    one row per company (latest fiscal year), the start of the phase-3 database
  rulebook/benchmarks_sp500.json p10 / p25 / median / p75 / p90 per metric, for the whole set and per sector
  rulebook/flag_rates.json       how often each 'have'-based rule fires, to check thresholds are not silly
Run:  SEC_USER_AGENT="Name email" .venv/Scripts/python.exe rulebook/calibrate.py
"""
import json
import math
import os
import sys
import time
import warnings

warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, "rulebook")
sys.path.insert(0, os.path.join(ROOT, "02_statement_engine"))
import numpy as np  # noqa: E402
import sec_loader as sl  # noqa: E402

TAX = 0.21  # US statutory rate for NOPAT where the engine has no tax line (marked in output)


def num(df, row, col):
    try:
        v = float(df.loc[row, col])
        return None if math.isnan(v) else v
    except Exception:
        return None


def div(a, b, min_b=None):
    """Ratio, or None when it would be meaningless (missing, zero or negative denominator)."""
    if a is None or b is None or b <= 0:
        return None
    if min_b is not None and b < min_b:
        return None
    return a / b


def growth(a, b):
    if a is None or b is None or b <= 0 or a < 0:
        return None
    return a / b - 1


def compute(df):
    cols = list(df.columns)
    if len(cols) < 3 or "Operating Income" not in df.index:
        return None
    t, p, pp = cols[-1], cols[-2], cols[-3]
    v = lambda r, c=t: num(df, r, c)
    z = lambda r, c=t: num(df, r, c) or 0.0
    rev, rev_p = v("Revenue"), v("Revenue", p)
    if not rev or rev <= 0:
        return None
    ta, ta_p, ta_pp = v("Total Assets"), v("Total Assets", p), v("Total Assets", pp)
    avg_ta = (ta + ta_p) / 2 if ta and ta_p else ta
    eq, eq_p = v("Equity"), v("Equity", p)
    avg_eq = (eq + eq_p) / 2 if eq is not None and eq_p is not None else eq
    oi, oi_p, ni, ni_p = v("Operating Income"), v("Operating Income", p), v("Net Income"), v("Net Income", p)
    da, ocf, capex = z("Depreciation"), v("Operating Cash Flow"), abs(z("Capex"))
    cogs, cogs_p = v("COGS"), v("COGS", p)
    debt, cash = v("Total Debt"), z("Cash") + float(df.attrs.get("investments", {}).get(t, 0) or 0)
    intexp = v("Interest Expense")
    ebitda = (oi or 0) + da
    fcf = ocf - capex if ocf is not None else None
    ca, cl = v("Current Assets"), v("Current Liabilities")
    tl = v("Total Liabilities")
    debt_known = not (debt in (None, 0) and (intexp or 0) > 0.002 * rev)   # rules.json guard 'debt_known'
    m = {"fy": t}
    m["rev_growth_yoy"] = growth(rev, rev_p)
    if len(cols) >= 4:
        r3 = v("Revenue", cols[-4])
        m["rev_cagr_3y"] = (rev / r3) ** (1 / 3) - 1 if r3 and r3 > 0 else None
    m["rev_growth_prev"] = growth(rev_p, v("Revenue", pp))
    m["rev_accel"] = (m["rev_growth_yoy"] - m["rev_growth_prev"]) if None not in (m["rev_growth_yoy"], m["rev_growth_prev"]) else None
    m["ebit_growth"] = growth(oi, oi_p) if oi and oi_p and oi_p > 0 else None
    m["eps_growth"] = None
    sh, sh_p = v("Shares"), v("Shares", p)
    if ni and ni_p and sh and sh_p and ni > 0 and ni_p > 0:
        m["eps_growth"] = (ni / sh) / (ni_p / sh_p) - 1
    m["ocf_growth"] = growth(ocf, v("Operating Cash Flow", p))
    m["gross_margin"] = 1 - cogs / rev if cogs is not None and cogs > 0 else None
    gm_p = 1 - cogs_p / rev_p if cogs_p and rev_p else None
    m["op_margin"] = oi / rev if oi is not None else None
    m["net_margin"] = ni / rev if ni is not None else None
    m["ebitda_margin"] = ebitda / rev if oi is not None else None
    m["ocf_margin"] = ocf / rev if ocf is not None else None
    m["fcf_margin"] = fcf / rev if fcf is not None else None
    m["capex_pct"] = capex / rev
    m["da_pct"] = da / rev
    m["incremental_margin"] = (oi - oi_p) / (rev - rev_p) if oi is not None and oi_p is not None and rev_p and rev - rev_p > 0.02 * rev_p else None
    m["roe"] = div(ni, avg_eq) if ni is not None else None
    m["roa"] = div(ni, avg_ta) if ni is not None else None
    ic = (debt or 0) + (eq or 0) - cash
    ic_p = (v("Total Debt", p) or 0) + (eq_p or 0) - (z("Cash", p) + float(df.attrs.get("investments", {}).get(p, 0) or 0))
    m["roic"] = div(oi * (1 - TAX), (ic + ic_p) / 2) if oi is not None and debt_known else None
    m["roce"] = div(oi, (ta - cl) if ta and cl else None) if oi is not None else None
    m["gp_assets"] = div(rev - cogs, ta) if cogs else None
    m["asset_turnover"] = div(rev, avg_ta)
    m["fixed_asset_turnover"] = div(rev, v("PP&E"))
    rec, inv = v("Receivables"), v("Inventory")
    m["dso"] = rec / rev * 365 if rec is not None else None
    m["dio"] = inv / cogs * 365 if inv and cogs and cogs > 0 else None
    m["current_ratio"] = div(ca, cl)
    m["quick_ratio"] = div((ca or 0) - (inv or 0), cl) if ca else None
    m["cash_ratio"] = div(cash, cl)
    m["debt_to_equity"] = div(debt, eq) if debt_known else None
    m["debt_to_assets"] = div(debt, ta) if debt_known else None
    m["liabilities_to_assets"] = div(tl, ta)
    m["debt_to_ebitda"] = div(debt, ebitda) if debt_known and ebitda > 0 else None
    m["net_debt_to_ebitda"] = ((debt or 0) - cash) / ebitda if debt_known and ebitda > 0 else None
    m["interest_coverage"] = div(oi, intexp, 1e-9) if intexp and intexp > 0 else None
    m["ebitda_interest"] = div(ebitda, intexp, 1e-9) if intexp and intexp > 0 else None
    m["cfo_to_debt"] = div(ocf, debt) if debt_known and debt else None
    m["focf_to_debt"] = div(fcf, debt) if debt_known and debt else None
    m["cash_conversion"] = div(ocf, ni, 0.01 * rev) if ocf is not None and ni else None
    m["sloan_accruals"] = (ni - ocf) / avg_ta if ni is not None and ocf is not None and avg_ta else None
    m["net_share_issuance"] = growth(sh, sh_p)
    m["asset_growth"] = growth(ta, ta_p)
    m["capex_to_da"] = div(capex, da)
    m["net_cash"] = (debt is not None and debt_known and debt - cash < 0)
    m["equity_negative"] = eq is not None and eq < 0
    m["debt_known"] = debt_known
    # Piotroski (approximation on engine rows: leverage = total debt / avg assets; equity issue = diluted shares up > 0.5 %)
    try:
        roa1, roa0 = ni / ta_p, (ni_p or 0) / ta_pp
        cfo1 = ocf / ta_p
        lev1, lev0 = (debt or 0) / avg_ta, (v("Total Debt", p) or 0) / ((ta_p + ta_pp) / 2)
        cr1, cr0 = ca / cl, v("Current Assets", p) / v("Current Liabilities", p)
        at1, at0 = rev / ta_p, rev_p / ta_pp
        # dMARGIN: gross margin per Piotroski; companies with no COGS line (24 % of the S&P 500) use operating margin
        # instead, otherwise they lose the point automatically (rules.json data guard 'piotroski_no_cogs')
        if m["gross_margin"] is not None and gm_p is not None:
            margin_up = m["gross_margin"] > gm_p
        else:
            margin_up = oi / rev > oi_p / rev_p
        bits = [roa1 > 0, cfo1 > 0, roa1 > roa0, cfo1 > roa1, lev1 <= lev0, cr1 > cr0,
                sh <= sh_p * 1.005, margin_up, at1 > at0]
        m["piotroski_f"] = int(sum(bits))
    except Exception:
        m["piotroski_f"] = None
    try:
        x1 = (ca - cl) / ta
        m["altman_z2"] = 6.56 * x1 + 3.26 * z("Retained Earnings") / ta + 6.72 * oi / ta + 1.05 * eq / tl
    except Exception:
        m["altman_z2"] = None
    # Montier C approximation: depreciation / NET PP&E (Montier uses gross PP&E, tagged for only 57 % of companies)
    try:
        def oca(c):
            return (z("Current Assets", c) - z("Cash", c) - z("Receivables", c) - z("Inventory", c)) / z("Revenue", c)
        c_bits = [(ni - ocf) > ((ni_p or 0) - (v("Operating Cash Flow", p) or 0)),
                  (rec or 0) / rev > (v("Receivables", p) or 0) / rev_p,
                  bool(inv and cogs and cogs_p and inv / cogs > (v("Inventory", p) or 0) / cogs_p),
                  oca(t) > oca(p),
                  da / max(z("PP&E"), 1) < z("Depreciation", p) / max(z("PP&E", p), 1),
                  ta / ta_p - 1 > 0.10]
        m["montier_c"] = int(sum(c_bits))
    except Exception:
        m["montier_c"] = None
    return {k: (round(x, 4) if isinstance(x, float) else x) for k, x in m.items()}


RULES = {   # rule id -> test on one company's metrics (only rules computable from 'have' data)
    "G01": lambda m: m["rev_growth_yoy"] is not None and m["rev_growth_yoy"] < 0,
    "G02": lambda m: m["rev_accel"] is not None and m["rev_accel"] < -0.10,
    "G08": lambda m: m["eps_growth"] is not None and m["rev_growth_yoy"] is not None and m["eps_growth"] > 0.15 and m["rev_growth_yoy"] < 0.03,
    "G09": lambda m: m["ocf_growth"] is not None and m["ocf_growth"] < 0 and m["eps_growth"] is not None and m["eps_growth"] > 0,
    "M07": lambda m: m["op_margin"] is not None and m["op_margin"] < 0,
    "M09*": lambda m: m["capex_pct"] is not None and m["capex_pct"] > 0.15,
    "R03": lambda m: m["roe"] is not None and m["roe"] > 0.20,
    "R02*": lambda m: m["roic"] is not None and m["roic"] < 0.06,
    "R01*": lambda m: m["roic"] is not None and m["roic"] > 0.10,
    "L01": lambda m: m["current_ratio"] is not None and m["current_ratio"] < 1 and (m["quick_ratio"] or 0) < 0.5,
    "L03": lambda m: m["current_ratio"] is not None and m["current_ratio"] < 1,
    "L05": lambda m: bool(m["net_cash"]),
    "D01": lambda m: m["debt_to_ebitda"] is not None and m["debt_to_ebitda"] > 4,
    "D02": lambda m: m["debt_to_ebitda"] is not None and m["debt_to_ebitda"] < 2,
    "D04 red": lambda m: m["interest_coverage"] is not None and m["interest_coverage"] < 1.5,
    "D04 amber": lambda m: m["interest_coverage"] is not None and 1.5 <= m["interest_coverage"] < 3,
    "D05": lambda m: m["cfo_to_debt"] is not None and m["cfo_to_debt"] > 0.20,
    "D10": lambda m: m["debt_to_equity"] is not None and m["debt_to_equity"] < 0.40,
    "D08/D09 neg equity": lambda m: bool(m["equity_negative"]),
    "Q01*": lambda m: m["cash_conversion"] is not None and m["cash_conversion"] < 0.8,
    "Q02": lambda m: m["cash_conversion"] is not None and 1 <= m["cash_conversion"] <= 3,
    "C01 amber": lambda m: m["net_share_issuance"] is not None and m["net_share_issuance"] > 0.03,
    "C02": lambda m: m["net_share_issuance"] is not None and m["net_share_issuance"] < -0.01,
    "C07": lambda m: m["asset_growth"] is not None and m["asset_growth"] > 0.20,
    "E06*": lambda m: m["capex_to_da"] is not None and m["capex_to_da"] < 0.8,
    "S01": lambda m: m["piotroski_f"] is not None and m["piotroski_f"] >= 8,
    "S02": lambda m: m["piotroski_f"] is not None and m["piotroski_f"] <= 2,
    "S03 red": lambda m: m["altman_z2"] is not None and m["altman_z2"] < 1.1,
    "S03 grey": lambda m: m["altman_z2"] is not None and 1.1 <= m["altman_z2"] < 2.6,
    "S04": lambda m: m["altman_z2"] is not None and m["altman_z2"] >= 2.6,
    "S08 red": lambda m: m["montier_c"] is not None and m["montier_c"] >= 5 and (m["rev_growth_yoy"] or 0) < 0.25,
    "S08 amber": lambda m: m["montier_c"] is not None and (m["montier_c"] == 4 or (m["montier_c"] >= 5 and (m["rev_growth_yoy"] or 0) >= 0.25)),
    "S11 rule of 40 (all sectors)": lambda m: None not in (m["rev_growth_yoy"], m["ebitda_margin"]) and (m["rev_growth_yoy"] + m["ebitda_margin"]) >= 0.40,
}


def pct(xs):
    a = np.array([x for x in xs if isinstance(x, (int, float)) and not isinstance(x, bool) and x is not None and np.isfinite(x)])
    if len(a) < 5:
        return None
    q = np.percentile(a, [10, 25, 50, 75, 90])
    return {"n": int(len(a)), "p10": round(q[0], 4), "p25": round(q[1], 4), "median": round(q[2], 4),
            "p75": round(q[3], 4), "p90": round(q[4], 4)}


def main():
    sp = json.load(open(os.path.join(ROOT, "data", "sp500.json"), encoding="utf-8"))
    rows, skipped = [], {}
    t0 = time.time()
    for i, r in enumerate(sp):
        if r["s"] == "Financials" or r["s"] == "Real Estate":
            skipped[r["t"]] = "financial/REIT: own rules"
            continue
        try:
            df = sl.from_sec(r["t"])
            m = compute(df) if df is not None else None
        except Exception as e:
            m, skipped[r["t"]] = None, f"{type(e).__name__}: {str(e)[:80]}"
        if m:
            rows.append({"t": r["t"], "n": r["n"], "s": r["s"], "i": r["i"], **m})
        elif r["t"] not in skipped:
            skipped[r["t"]] = "no usable annual data"
        if i % 50 == 0:
            print(f"{i}/{len(sp)}  {len(rows)} ok  {time.time() - t0:.0f}s", flush=True)
        time.sleep(0.12)
    json.dump({"date": time.strftime("%Y-%m-%d"), "source": "SEC company facts via sec_loader (annual)",
               "tax_rate_for_roic": TAX, "companies": rows, "skipped": skipped},
              open(os.path.join(HERE, "sp500_metrics.json"), "w", encoding="utf-8"), indent=1)
    keys = [k for k in rows[0] if k not in ("t", "n", "s", "i", "fy", "net_cash", "equity_negative", "debt_known")]
    bench = {"all": {k: pct([r.get(k) for r in rows]) for k in keys}, "by_sector": {}}
    for s in sorted({r["s"] for r in rows}):
        sub = [r for r in rows if r["s"] == s]
        bench["by_sector"][s] = {"companies": len(sub), **{k: pct([r.get(k) for r in sub]) for k in keys}}
    json.dump(bench, open(os.path.join(HERE, "benchmarks_sp500.json"), "w", encoding="utf-8"), indent=1)
    rates = {}
    for rid, f in RULES.items():
        hit = [r["t"] for r in rows if f(r)]
        rates[rid] = {"fires_pct": round(100 * len(hit) / len(rows), 1), "count": len(hit), "examples": hit[:15]}
    json.dump({"companies": len(rows), "note": "* = threshold variant computable from engine rows only",
               "rates": rates}, open(os.path.join(HERE, "flag_rates.json"), "w", encoding="utf-8"), indent=1)
    print(f"done: {len(rows)} companies, {len(skipped)} skipped, {time.time() - t0:.0f}s")
    for rid, v in rates.items():
        print(f"{v['fires_pct']:>6}%  {rid:28s} {', '.join(v['examples'][:8])}")


if __name__ == "__main__":
    main()
