"""Bank rules on real data: S&P 500 banks (GICS Diversified / Regional Banks) as the normal group and four
2023 stress cases (SVB, Silvergate, PacWest, NYCB) on their last annual report before the trouble.
Writes rulebook/bank_test.json.
Run:  SEC_USER_AGENT="Name email" .venv/Scripts/python.exe rulebook/bank_calibrate.py
"""
import json
import math
import os
import sys
import warnings

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "02_statement_engine"))
import sec_loader as sl  # noqa: E402

sl.N_YEARS = 25
YEAR = sys.argv[1] if len(sys.argv) > 1 else "latest"
STRESS = [("Charles Schwab (broker, big HTM book)", 316709, "2022-12-31"), ("SVB Financial", 719739, "2022-12-31"), ("Silvergate Capital", 1312109, "2022-12-31"),
          ("PacWest Bancorp", 1102112, "2022-12-31"), ("New York Community Bancorp", 910073, "2023-12-31")]
TAGS = {
    "aoci": ["AccumulatedOtherComprehensiveIncomeLossNetOfTax"],
    "htm_loss": ["HeldToMaturitySecuritiesAccumulatedUnrecognizedHoldingLoss"],
    "htm_cost": ["DebtSecuritiesHeldToMaturityExcludingAccruedInterestAfterAllowanceForCreditLoss", "HeldToMaturitySecurities", "DebtSecuritiesHeldToMaturityAmortizedCostAfterAllowanceForCreditLoss",
                 "HeldToMaturitySecuritiesAmortizedCostAfterAllowanceForCreditLoss"],
    "htm_fv": ["HeldToMaturitySecuritiesFairValue", "DebtSecuritiesHeldToMaturityFairValue"],
    "goodwill": ["Goodwill"],
    "intang": ["IntangibleAssetsNetExcludingGoodwill", "FiniteLivedIntangibleAssetsNet"],
    "uninsured": ["UninsuredDeposits", "TimeDepositsInExcessOfInsuranceLimit"],
}


def stock_at(facts, tags, end):
    g = facts.get("facts", {}).get("us-gaap", {})
    for t in tags:
        for pts in g.get(t, {}).get("units", {}).values():
            v = [p["val"] for p in pts if p.get("end") == end and "start" not in p]
            if v:
                return float(v[-1])
    return None


def metrics(facts, df, col):
    ends = df.attrs.get("ends", {})
    v = lambda r, c=col: (lambda x: None if x is None or (isinstance(x, float) and math.isnan(x)) else float(x))(df.loc[r, c] if r in df.index else None)
    cols = list(df.columns)
    i = cols.index(col)
    prev = cols[i - 1] if i > 0 else None
    end = ends.get(col) or f"{col[2:]}-12-31"   # engine bank path has no end dates; S&P banks use calendar years
    ta, eq, rev = v("Total Assets"), v("Equity"), v("Revenue")
    gw = (stock_at(facts, TAGS["goodwill"], end) or 0) + (stock_at(facts, TAGS["intang"], end) or 0)
    tce = eq - gw if eq is not None else None
    aoci = stock_at(facts, TAGS["aoci"], end)
    hc, hf = stock_at(facts, TAGS["htm_cost"], end), stock_at(facts, TAGS["htm_fv"], end)
    htm_loss = stock_at(facts, TAGS["htm_loss"], end)
    if htm_loss is None:
        htm_loss = (hc - hf) if hc is not None and hf is not None else None
    unreal = (-(aoci or 0) if (aoci or 0) < 0 else 0) + max(htm_loss or 0, 0)
    dep, dep_p = v("Deposits"), (v("Deposits", prev) if prev else None)
    loans = v("Loans")
    m = {"fy": col, "end": end,
         "efficiency": v("Noninterest Expense") / rev if rev and v("Noninterest Expense") is not None else None,
         "roe": v("Net Income") / eq if eq and v("Net Income") is not None else None,
         "roa": v("Net Income") / ta if ta and v("Net Income") is not None else None,
         "rotce": v("Net Income") / tce if tce and tce > 0 and v("Net Income") is not None else None,
         "nii_to_assets": v("Net Interest Income") / ta if ta and v("Net Interest Income") is not None else None,
         "loans_to_deposits": loans / dep if loans and dep else None,
         "credit_cost": v("Provision for Credit Losses") / loans if loans and v("Provision for Credit Losses") is not None else None,
         "equity_to_assets": eq / ta if eq and ta else None,
         "assets_to_equity": ta / eq if eq and ta else None,
         "deposit_growth": dep / dep_p - 1 if dep and dep_p else None,
         "htm_unrealised_loss": htm_loss, "aoci": aoci,
         "unrealised_loss_to_tce": unreal / tce if tce and tce > 0 else None,
         "uninsured_share": (stock_at(facts, TAGS["uninsured"], end) or 0) / dep if dep and stock_at(facts, TAGS["uninsured"], end) else None}
    m["K01 efficiency > 65%"] = m["efficiency"] is not None and m["efficiency"] > 0.65
    m["K03 ROTCE < 8%"] = m["rotce"] is not None and m["rotce"] < 0.08
    m["K05 loans/deposits > 110%"] = m["loans_to_deposits"] is not None and m["loans_to_deposits"] > 1.10
    m["K08 unrealised losses > 25% TCE"] = m["unrealised_loss_to_tce"] is not None and m["unrealised_loss_to_tce"] > 0.25
    m["K09 deposits down > 5% or uninsured > 50%"] = (m["deposit_growth"] is not None and m["deposit_growth"] < -0.05) or (m["uninsured_share"] is not None and m["uninsured_share"] > 0.5)
    m["K11 assets > 20x equity"] = m["assets_to_equity"] is not None and m["assets_to_equity"] > 20
    return {k: (round(x, 4) if isinstance(x, float) else x) for k, x in m.items()}


FLAGS = ["K01 efficiency > 65%", "K03 ROTCE < 8%", "K05 loans/deposits > 110%", "K08 unrealised losses > 25% TCE",
         "K09 deposits down > 5% or uninsured > 50%", "K11 assets > 20x equity"]


def frame(cik):
    facts = sl._get(sl.FACTS_URL.format(cik=cik), f"facts_{cik}.json")
    df = sl.from_facts(facts, cik=cik) if facts else None
    return facts, df


def main():
    sp = json.load(open(os.path.join(os.path.dirname(HERE), "data", "sp500.json"), encoding="utf-8"))
    banks = [r for r in sp if r["i"] in ("Diversified Banks", "Regional Banks")]
    normal, errors = [], {}
    for r in banks:
        cik, _ = sl.lookup_cik(r["t"])
        try:
            facts, df = frame(cik)
            if df is None or df.attrs.get("kind") != "bank":
                errors[r["t"]] = "not read as a bank"; continue
            col = YEAR if YEAR in df.columns else list(df.columns)[-1]
            normal.append({"t": r["t"], **metrics(facts, df, col)})
        except Exception as e:
            errors[r["t"]] = f"{type(e).__name__}: {e}"
    stress = []
    for name, cik, end in STRESS:
        try:
            facts, df = frame(cik)
            if df is None:
                stress.append({"name": name, "error": "engine returned no bank frame"}); continue
            col = f"FY{end[:4]}" if f"FY{end[:4]}" in df.columns else None
            stress.append({"name": name, **metrics(facts, df, col)} if col else {"name": name, "error": f"no column ending {end}"})
        except Exception as e:
            stress.append({"name": name, "error": f"{type(e).__name__}: {e}"})
    rates = {f: round(100 * sum(1 for b in normal if b[f]) / len(normal), 1) for f in FLAGS} if normal else {}
    json.dump({"normal_banks": normal, "errors": errors, "stress_cases": stress, "sp500_bank_flag_rates_pct": rates},
              open(os.path.join(HERE, f"bank_test_{YEAR}.json"), "w", encoding="utf-8"), indent=1)
    print(f"{len(normal)} S&P banks read, errors: {errors}")
    for b in sorted(normal, key=lambda b: -(b["unrealised_loss_to_tce"] or 0)):
        print(f"   {b['t']:5s} unreal/TCE={b['unrealised_loss_to_tce']}  LDR={b['loans_to_deposits']}  ROTCE={b['rotce']}  dep.growth={b['deposit_growth']}")
    for f in FLAGS:
        print(f"{rates.get(f, 0):5.1f}%  {f:42s} {', '.join(b['t'] for b in normal if b[f])[:90]}")
    for s in stress:
        if "error" in s:
            print(s["name"], "ERROR", s["error"]); continue
        print(f"{s['name']:28s} {s['fy']}  unreal/TCE={s['unrealised_loss_to_tce']}  LDR={s['loans_to_deposits']}  dep.growth={s['deposit_growth']}  "
              f"uninsured={s['uninsured_share']}  ROTCE={s['rotce']}  eff={s['efficiency']}  -> {[f.split()[0] for f in FLAGS if s[f]]}")


if __name__ == "__main__":
    main()
