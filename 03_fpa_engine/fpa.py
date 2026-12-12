"""Project 3: Financial Planning and Forecasting Engine (driver-based, 3 scenarios, budget vs actuals)."""
import numpy as np
import pandas as pd

MONTHS = pd.period_range("2027-01", periods=12, freq="M")
_raw = np.array([.85, .85, .95, 1.0, 1.0, 1.05, 1.0, .95, 1.05, 1.1, 1.15, 1.25])
SEASONALITY = _raw / _raw.mean()      # normalised: seasonality moves revenue between months, never in total

# ---------- 1. Scenario drivers (the only things you change) ----------------
SCENARIOS = {
    "Worst": dict(start_customers=1000, monthly_growth=0.010, churn=0.030, arpu=48.0, price_rise=0.00,
                  cogs_pct=0.34, opex_growth=0.010),
    "Base": dict(start_customers=1000, monthly_growth=0.030, churn=0.020, arpu=50.0, price_rise=0.03,
                 cogs_pct=0.30, opex_growth=0.008),
    "Best": dict(start_customers=1000, monthly_growth=0.050, churn=0.015, arpu=52.0, price_rise=0.05,
                 cogs_pct=0.28, opex_growth=0.008),
}
DRIVER_LABELS = {"start_customers": "Starting customers", "monthly_growth": "Monthly growth %",
                 "churn": "Monthly churn %", "arpu": "ARPU ($/month)", "price_rise": "Price rise in July %",
                 "cogs_pct": "COGS % of revenue", "opex_growth": "Fixed opex growth %/month"}
FIXED_OPEX_START = 28_000.0     # monthly salaries, rent, software
VARIABLE_OPEX_PCT = 0.12        # sales and marketing as a share of revenue
TAX = 0.21
PRICE_RISE_MONTH = 7            # July


# ---------- 2. Forecast -----------------------------------------------------
def forecast(d, months=MONTHS, season=SEASONALITY):
    n = len(months)
    cust = np.zeros(n)
    c = d["start_customers"]
    for i in range(n):
        c = c * (1 + d["monthly_growth"] - d["churn"])          # net adds = gross growth - churn
        cust[i] = c
    arpu = d["arpu"] * (1 + d["price_rise"] * (np.arange(n) >= PRICE_RISE_MONTH - 1))
    revenue = cust * arpu * season
    cogs = revenue * d["cogs_pct"]
    fixed = FIXED_OPEX_START * (1 + d["opex_growth"]) ** np.arange(n)
    opex = fixed + revenue * VARIABLE_OPEX_PCT
    ebit = revenue - cogs - opex
    # tax on the year's cumulative profit: early loss months offset later profits (21% of the full-year EBIT if > 0)
    taxable = np.maximum(np.cumsum(ebit), 0)
    tax = np.diff(np.concatenate([[0.0], taxable])) * TAX
    return pd.DataFrame({"Customers": cust, "Revenue": revenue, "COGS": cogs, "Gross profit": revenue - cogs,
                         "Opex": opex, "EBIT": ebit, "Tax": tax, "Net income": ebit - tax}, index=months)


def run_scenarios(scenarios=None):
    return {k: forecast(v) for k, v in (scenarios or SCENARIOS).items()}


def scenario_summary(runs):
    rows = {k: {"Revenue": f.Revenue.sum(), "Gross margin": f["Gross profit"].sum() / f.Revenue.sum(),
                "EBIT": f.EBIT.sum(), "EBIT margin": f.EBIT.sum() / f.Revenue.sum(),
                "Net income": f["Net income"].sum(), "Exit customers": f.Customers.iloc[-1]}
            for k, f in runs.items()}
    order = [k for k in ("Worst", "Base", "Best") if k in rows] + [k for k in rows if k not in ("Worst", "Base", "Best")]
    return pd.DataFrame(rows).T.loc[order]


def break_even(f):
    """Extension 6: first month EBIT turns positive (None if never)."""
    pos = f.index[f.EBIT > 0]
    return str(pos[0]) if len(pos) else None


# ---------- 3. Sensitivity: which driver matters most? ----------------------
def tornado(base=None, bump=0.10, metric="EBIT"):
    base = base or SCENARIOS["Base"]
    b0 = forecast(base)[metric].sum()
    out = {}
    for k in ("monthly_growth", "churn", "arpu", "cogs_pct", "opex_growth"):
        up, dn = dict(base), dict(base)
        up[k] *= 1 + bump
        dn[k] *= 1 - bump
        out[k] = (forecast(dn)[metric].sum() - b0, forecast(up)[metric].sum() - b0)
    t = pd.DataFrame(out, index=["-10%", "+10%"]).T
    return t.reindex(t.abs().max(axis=1).sort_values(ascending=False).index)


def monte_carlo(base=None, n=2000, seed=1):
    """Extension 1: EBIT distribution over growth, churn and ARPU uncertainty (P10/P50/P90)."""
    base = base or SCENARIOS["Base"]
    rng = np.random.default_rng(seed)
    out = np.empty(n)
    for i in range(n):
        d = dict(base)
        d["monthly_growth"] = max(rng.normal(base["monthly_growth"], 0.01), 0)
        d["churn"] = max(rng.normal(base["churn"], 0.005), 0)
        d["arpu"] = rng.normal(base["arpu"], 2.0)
        out[i] = forecast(d).EBIT.sum()
    return pd.Series(out, name="Annual EBIT")


# ---------- 4. Budget vs actuals with correct favourable/unfavourable logic -
COST_LINES = {"COGS", "Opex", "Tax"}          # for costs, spending MORE than budget is unfavourable


def variance(budget: pd.DataFrame, actual: pd.DataFrame, lines=("Revenue", "COGS", "Opex", "EBIT")):
    rows = []
    for ln in lines:
        b, a = budget[ln], actual[ln]
        diff = a - b
        fav = (diff < 0) if ln in COST_LINES else (diff > 0)
        rows.append(pd.DataFrame({"Line": ln, "Budget": b, "Actual": a, "Variance": diff,
                                  "Variance %": diff / b.replace(0, np.nan), "Favourable": fav}))
    return pd.concat(rows)


def flag_variances(v, threshold=0.05):
    """Management by exception: only lines that miss budget by more than the threshold in the wrong direction."""
    return v[(~v.Favourable) & (v["Variance %"].abs() > threshold)]


def rolling_forecast(budget, actual, n_actual):
    """Replace budget with actuals for closed months, keep budget for open months."""
    out = budget.copy()
    out.iloc[:n_actual] = actual.iloc[:n_actual]
    return out


def fake_actuals(budget, seed=3):
    """OFFLINE TESTING ONLY: budget plus noise, with a planted COGS overrun from month 4."""
    rng = np.random.default_rng(seed)
    a = budget.copy()
    a["Revenue"] = budget.Revenue * (1 + rng.normal(0, .03, len(a)))
    a["COGS"] = a.Revenue * 0.30 * np.where(np.arange(len(a)) >= 3, 1.12, 1.0)
    a["Opex"] = budget.Opex * (1 + rng.normal(0, .02, len(a)))
    a["EBIT"] = a.Revenue - a.COGS - a.Opex
    return a


def load_actuals(path, index=MONTHS):
    """Real actuals: CSV with columns Revenue, COGS, Opex (EBIT recomputed), one row per closed month."""
    a = pd.read_csv(path)
    missing = [c for c in ("Revenue", "COGS", "Opex") if c not in a.columns]
    if missing:
        raise ValueError(f"Actuals CSV missing columns {missing}")
    a = a[["Revenue", "COGS", "Opex"]].astype(float)
    a["EBIT"] = a.Revenue - a.COGS - a.Opex
    a.index = index[:len(a)]
    return a


def commentary(v):
    """Extension 7: three sentences on the biggest full-year variance."""
    fy = v.groupby("Line")[["Budget", "Actual", "Variance"]].sum()
    fy["Variance %"] = fy.Variance / fy.Budget
    rev, ebit = fy.loc["Revenue"], fy.loc["EBIT"]
    costs = fy.loc[[x for x in fy.index if x in COST_LINES]]
    worst = costs["Variance"].idxmax()
    return (f"Revenue came in {rev['Variance %']:+.1%} vs budget ({rev.Actual:,.0f} vs {rev.Budget:,.0f}), "
            f"while EBIT moved {ebit['Variance %']:+.0%} ({ebit.Actual:,.0f} vs {ebit.Budget:,.0f}). "
            f"The largest cost miss is {worst}, {costs.loc[worst, 'Variance %']:+.1%} over budget. "
            f"Next step: split the {worst} miss into volume and price/efficiency with a flexible budget.")


# ---------- 5. Excel export: one workbook a manager can open ----------------
def export_excel(runs, summary, path="outputs/fpa_model.xlsx", budget=None, actual=None):
    import os, sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from excel_model import build_workbook
    return build_workbook(runs, summary, tornado(), path, budget, actual)


if __name__ == "__main__":
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(os.path.join(here, "outputs"), exist_ok=True)
    runs = run_scenarios()
    s = scenario_summary(runs)
    print(s.round(3).to_string())
    print(tornado().round(0))
    budget = runs["Base"]
    actual = fake_actuals(budget)
    v = variance(budget, actual)
    fl = flag_variances(v)
    print(f"\n{len(fl)} of {len(v)} lines flagged")
    print(fl.round(2).head(8).to_string())
    print("\n" + commentary(v))
    print("Break-even month (base):", break_even(runs["Base"]))
    mc = monte_carlo()
    print(f"Monte Carlo EBIT P10/P50/P90: {mc.quantile(.1):,.0f} / {mc.quantile(.5):,.0f} / {mc.quantile(.9):,.0f}")
    import sys
    sys.path.insert(0, here)
    p = export_excel(runs, s, os.path.join(here, "outputs", "fpa_model.xlsx"), budget, actual)
    print("Excel model:", p)
