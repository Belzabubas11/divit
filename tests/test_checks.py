"""The accounting checks must catch broken data and leave good data alone (no network)."""
import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "02_statement_engine"))
import checks as C  # noqa: E402


def _year(**kw):
    d = {"Revenue": 1000.0, "COGS": 600.0, "Operating Income": 150.0, "Interest Expense": 10.0, "Net Income": 100.0,
         "Depreciation": 40.0, "Cash": 50.0, "Receivables": 80.0, "Inventory": 70.0, "Current Assets": 300.0,
         "PP&E": 400.0, "Total Assets": 1000.0, "Current Liabilities": 200.0, "Total Debt": 300.0,
         "Total Liabilities": 600.0, "Equity": 400.0, "Retained Earnings": 250.0, "Shares": 100.0,
         "Operating Cash Flow": 160.0, "Capex": 50.0}
    d.update(kw)
    return d


def _df(cols, ends, extras=None):
    df = pd.DataFrame(cols)
    df.attrs = {"ends": ends, "extras": extras or {}}
    return df


def _good():
    a = _df({"FY2025": _year(), "FY2026": _year()}, {"FY2025": "2025-12-31", "FY2026": "2026-12-31"},
            {"EPS Diluted": {"FY2025": 1.0, "FY2026": 1.0}, "Shares Outstanding": {"FY2025": 99.0, "FY2026": 98.0}})
    qs = {f"Q{i} 2026": _year(Revenue=250.0, COGS=150.0, **{"Operating Income": 37.5, "Net Income": 25.0,
                                                             "Operating Cash Flow": 40.0, "Capex": 12.5,
                                                             "Depreciation": 10.0, "Interest Expense": 2.5})
          for i in range(1, 5)}
    q = _df(qs, {f"Q{i} 2026": d for i, d in zip(range(1, 5), ("2026-03-31", "2026-06-30", "2026-09-30", "2026-12-31"))})
    return a, q


def test_good_data_passes():
    a, q = _good()
    n = [0]
    assert C.run(a, q, n) == []
    assert n[0] > 50                       # the tests actually ran (QSUM included)


def test_each_break_is_caught():
    a, q = _good()
    a.loc["Total Assets", "FY2026"] = 1100.0                      # does not balance
    a.loc["Cash", "FY2025"] = 500.0                              # bigger than current assets
    a.attrs["extras"]["EPS Diluted"]["FY2026"] = 1.5           # EPS x shares != net income
    a.attrs["extras"]["Shares Outstanding"]["FY2025"] = 1.0    # share-class / scale error
    q.loc["Revenue", "Q3 2026"] = 2500.0                       # quarter in the wrong units
    ids = {r["id"] for r in C.run(a, q)}
    assert {"BAL", "PART", "EPS", "SHR", "QSUM"} <= ids


def test_fail_closed_blanks_the_value():
    import metrics as M
    a, q = _good()
    a.attrs["extras"]["EPS Diluted"]["FY2026"] = 1.5
    res = C.run(a, q)
    b = C.apply(a, res, "annual")
    assert b.attrs["unverified"] == {"EPS Diluted": ["FY2026"]}
    assert M._cols(b)["FY2026"]["EPS Diluted"] is None
    assert M._cols(b)["FY2025"]["EPS Diluted"] == 1.0
    assert a.attrs.get("unverified") is None                   # the cached original is untouched


def test_derived_liabilities_skip_balance_check():
    a, _ = _good()
    a.loc["Total Liabilities", "FY2026"] = 700.0
    a.attrs["liab_derived"] = ["FY2026"]
    assert not [r for r in C.run(a) if r["id"] == "BAL"]


def test_quarters_with_a_gap_are_not_summed():
    a, q = _good()
    q = q.drop(columns=["Q2 2026"])                            # the table has a hole: no 4 back-to-back quarters
    q.attrs = {"ends": {"Q1 2026": "2026-03-31", "Q3 2026": "2026-09-30", "Q4 2026": "2026-12-31"}}
    assert not [r for r in C.run(a, q) if r["id"] == "QSUM"]


def test_eps_on_net_income_to_common():
    a, _ = _good()
    a.attrs["extras"]["EPS Diluted"]["FY2026"] = 0.80          # 80 to common after 20 of preferred dividends
    a.attrs["extras"]["Net Income to Common"] = {"FY2026": 80.0}
    assert not [r for r in C.run(a) if r["id"] == "EPS"]


def test_q4_eps_checked_against_the_years_average_shares():
    a, q = _good()
    q.attrs["filled"] = {"Shares": ["Q4 2026"]}               # Q4 count not filed: the year's average stands in
    q.attrs["extras"] = {"EPS Diluted": {"Q4 2026": 1.90}}     # Q4 = FY - 9M gone wrong (net income / shares = 0.25)
    assert [r for r in C.run(None, q) if r["id"] == "EPS"]
    q.attrs["extras"] = {"EPS Diluted": {"Q4 2026": 0.25}}
    assert not [r for r in C.run(None, q) if r["id"] == "EPS"]
