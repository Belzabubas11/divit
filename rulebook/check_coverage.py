"""Data-availability check for the rule book: which extra XBRL inputs (data = 'sec+' in metrics.json) do
S&P 500 companies actually report in recent filings? Samples N companies per GICS sector from data/sp500.json,
reads SEC company facts (cached by sec_loader) and counts, per input, how many companies have a value
for a period ending on or after CUTOFF. Writes rulebook/coverage_result.json and prints a table.

Run:  SEC_USER_AGENT="Name email" .venv/Scripts/python.exe rulebook/check_coverage.py [per_sector]
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "02_statement_engine"))
import sec_loader as sl  # noqa: E402

CUTOFF = "2025-01-01"
INPUTS = {
    "SG&A": ["SellingGeneralAndAdministrativeExpense", "GeneralAndAdministrativeExpense"],
    "R&D": ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"],
    "Sales & marketing": ["SellingAndMarketingExpense", "SellingExpense"],
    "Advertising": ["AdvertisingExpense", "MarketingAndAdvertisingExpense"],
    "Stock-based comp": ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"],
    "Pre-tax income": sl.PRETAX,
    "Income tax": ["IncomeTaxExpenseBenefit"],
    "Dividends paid": ["PaymentsOfDividends", "PaymentsOfDividendsCommonStock"],
    "Dividends per share": ["CommonStockDividendsPerShareDeclared", "CommonStockDividendsPerShareCashPaid"],
    "Buybacks": ["PaymentsForRepurchaseOfCommonStock"],
    "Stock issued": ["ProceedsFromIssuanceOfCommonStock", "ProceedsFromStockOptionsExercised",
                     "ProceedsFromIssuanceOfCommonStockAndWarrants"],
    "Debt issued": ["ProceedsFromIssuanceOfLongTermDebt", "ProceedsFromIssuanceOfDebt",
                    "ProceedsFromIssuanceOfSeniorLongTermDebt", "ProceedsFromDebtNetOfIssuanceCosts"],
    "Debt repaid": ["RepaymentsOfLongTermDebt", "RepaymentsOfDebt", "RepaymentsOfSeniorDebt"],
    "Accounts payable": ["AccountsPayableCurrent", "AccountsPayableAndAccruedLiabilitiesCurrent"],
    "Goodwill": ["Goodwill"],
    "Intangibles": ["IntangibleAssetsNetExcludingGoodwill", "FiniteLivedIntangibleAssetsNet"],
    "Gross PP&E": ["PropertyPlantAndEquipmentGross"],
    "Debt due < 1 year": sl.DEBT_CURRENT + sl.DEBT_SHORT,
    "Interest paid (cash)": ["InterestPaidNet", "InterestPaid"],
    "Acquisitions": ["PaymentsToAcquireBusinessesNetOfCashAcquired", "PaymentsToAcquireBusinessesGross"],
    "Operating lease liability": ["OperatingLeaseLiability", "OperatingLeaseLiabilityNoncurrent"],
    "Lease cost": ["OperatingLeaseCost", "LeaseCost"],
    "RPO (backlog)": ["RevenueRemainingPerformanceObligation"],
    "Deferred revenue": ["ContractWithCustomerLiabilityCurrent", "ContractWithCustomerLiability",
                         "DeferredRevenueCurrent"],
    "Change in receivables": ["IncreaseDecreaseInAccountsReceivable"],
    "Change in inventory": ["IncreaseDecreaseInInventories"],
    "AOCI": ["AccumulatedOtherComprehensiveIncomeLossNetOfTax"],
    "Preferred stock": ["PreferredStockValue"],
    "Shares outstanding (cover)": ["dei:EntityCommonStockSharesOutstanding"],
}


def has_recent(facts, tags):
    for tag in tags:
        ns, name = tag.split(":") if ":" in tag else ("us-gaap", tag)
        units = facts.get("facts", {}).get(ns, {}).get(name, {}).get("units", {})
        for pts in units.values():
            for p in pts:
                if p.get("end", "") >= CUTOFF and p.get("form", "") in sl.STATEMENT_FORMS + ("10-K/A", "10-Q/A"):
                    return tag
    return None


def main():
    per = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    sp = json.load(open(os.path.join(ROOT, "data", "sp500.json"), encoding="utf-8"))
    by = {}
    for r in sp:
        by.setdefault(r["s"], []).append(r)
    sample = []
    for sector, rows in sorted(by.items()):
        rows = sorted(rows, key=lambda r: r["t"])
        step = max(1, len(rows) // per)
        sample += rows[::step][:per]                   # spread through the alphabet, deterministic
    res = {k: {"have": [], "missing": [], "tags": {}} for k in INPUTS}
    done, failed = [], []
    for r in sample:
        cik, _ = sl.lookup_cik(r["t"])
        if not cik:
            failed.append(r["t"]); continue
        try:
            facts = sl._get(sl.FACTS_URL.format(cik=cik), f"facts_{cik}.json")
        except sl.SecUnavailable as e:
            failed.append(f"{r['t']} ({e})"); continue
        if not facts:
            failed.append(r["t"]); continue
        done.append((r["t"], r["s"]))
        for k, tags in INPUTS.items():
            t = has_recent(facts, tags)
            (res[k]["have"] if t else res[k]["missing"]).append(r["t"])
            if t:
                res[k]["tags"][t] = res[k]["tags"].get(t, 0) + 1
        time.sleep(0.15)                                  # SEC fair-access limit is 10 requests/second
    n = len(done)
    out = {"cutoff": CUTOFF, "companies": done, "failed": failed,
           "inputs": {k: {"pct": round(100 * len(v["have"]) / n) if n else 0, "missing": v["missing"],
                          "tags": v["tags"]} for k, v in res.items()}}
    json.dump(out, open(os.path.join(ROOT, "rulebook", "coverage_result.json"), "w", encoding="utf-8"), indent=1)
    print(f"{n} companies checked, {len(failed)} failed: {failed}")
    for k, v in sorted(out["inputs"].items(), key=lambda kv: -kv[1]["pct"]):
        print(f"{v['pct']:>4}%  {k:28s} missing: {', '.join(v['missing'][:12])}")


if __name__ == "__main__":
    main()
