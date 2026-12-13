import os
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, d) for d in ("01_research_terminal", "02_statement_engine", "03_fpa_engine")]
import valuation as V   # noqa: E402
import engine as E      # noqa: E402
import fpa as F         # noqa: E402


# ---- Project 1 ----
def test_dcf_matches_hand_calc():
    d = V.dcf(100, [0.0, 0.0], 0.10, 0.02, 0, 1)            # flat FCF of 100 for 2 years
    tv = 100 * 1.02 / (0.10 - 0.02)
    expected = 100 / 1.1 + 100 / 1.1 ** 2 + tv / 1.1 ** 2
    assert d["enterprise_value"] == pytest.approx(expected)


def test_dcf_rejects_wacc_below_growth():
    with pytest.raises(ValueError):
        V.dcf(100, [0.05], 0.03, 0.04, 0, 1)


def test_value_falls_when_wacc_rises():
    s = V.sensitivity(100, [.05] * 5, 0, 10, [.08, .09, .10], [.02, .025, .03])
    assert (s.diff().dropna().values < 0).all() and (s.diff(axis=1).dropna(axis=1).values > 0).all()


def test_net_debt_reduces_equity():
    a = V.dcf(100, [.05] * 3, .09, .02, 0, 10)
    b = V.dcf(100, [.05] * 3, .09, .02, 500, 10)
    assert a["equity_value"] - b["equity_value"] == pytest.approx(500)


def test_wacc_between_costs():
    w = V.wacc(800, 200, 0.10, 0.06, 0.25)
    assert 0.045 < w < 0.10


def test_comps_median_ignores_outlier():
    peers = pd.DataFrame({"price": [10] * 4, "shares": [1] * 4, "debt": [0] * 4, "cash": [0] * 4,
                          "ebitda": [1, 1, 1, 0.01], "net_income": [1] * 4, "revenue": [5] * 4},
                         index=list("ABCD"))
    t = V.comps_table(peers)
    assert t["EV/EBITDA"].median() == pytest.approx(10)


# ---- Project 2 ----
def test_sample_balances():
    assert E.check_balance(E.sample_statements()) == []


def test_healthy_has_no_flags_troubled_has_many():
    assert E.red_flags(E.sample_statements(False)) == []
    assert len(E.red_flags(E.sample_statements(True))) >= 4


def test_unbalanced_sheet_is_caught():
    df = E.sample_statements()
    df.loc["Equity", "FY2026"] += 200
    assert any("does not balance" in f for f in E.check_balance(df))


def test_ratio_hand_check():
    df = E.sample_statements()
    r = E.ratios(df)
    assert r.loc["Net margin", "FY2026"] == pytest.approx(df.loc["Net Income", "FY2026"] / df.loc["Revenue", "FY2026"])


def test_piotroski_range():
    p = E.piotroski(E.sample_statements())
    assert p.between(0, 9).all()


def test_missing_line_item_errors(tmp_path):
    f = tmp_path / "x.csv"
    E.sample_statements().drop("Inventory").to_csv(f)
    with pytest.raises(ValueError):
        E.load_statements(f)


# ---- Project 3 ----
def test_scenarios_are_ordered():
    s = F.scenario_summary(F.run_scenarios())
    assert s.loc["Worst", "Revenue"] < s.loc["Base", "Revenue"] < s.loc["Best", "Revenue"]
    assert s.loc["Worst", "EBIT"] < s.loc["Base", "EBIT"] < s.loc["Best", "EBIT"]


def test_seasonality_averages_to_one():
    assert F.SEASONALITY.mean() == pytest.approx(1.0)


def test_pnl_identity():
    f = F.forecast(F.SCENARIOS["Base"])
    assert np.allclose(f["Gross profit"] - f.Opex, f.EBIT) and np.allclose(f.EBIT - f.Tax, f["Net income"])


def test_variance_sign_logic():
    b = F.run_scenarios()["Base"]
    a = b.copy()
    a["Revenue"] *= 1.1
    a["COGS"] *= 1.1
    v = F.variance(b, a).groupby("Line").Favourable.all()
    assert v["Revenue"] and not v["COGS"]                # revenue up = good, cost up = bad


def test_rolling_forecast_uses_actuals():
    b = F.run_scenarios()["Base"]
    a = F.fake_actuals(b)
    r = F.rolling_forecast(b, a, 3)
    assert r.Revenue.iloc[2] == a.Revenue.iloc[2] and r.Revenue.iloc[3] == b.Revenue.iloc[3]


def test_planted_cogs_overrun_is_flagged():
    b = F.run_scenarios()["Base"]
    fl = F.flag_variances(F.variance(b, F.fake_actuals(b)))
    assert (fl.Line == "COGS").sum() >= 5


# ---- Extra checks for the additions beyond the guide ----
def test_blank_cell_is_rejected():
    df = E.sample_statements()
    df.loc["Capex", "FY2024"] = np.nan
    with pytest.raises(ValueError):
        E.validate(df)


def test_reverse_dcf_round_trip():
    g = V.reverse_dcf(price=V.dcf(100, [.06] * 5, .09, .025, 0, 10)["value_per_share"],
                      fcf0=100, wacc_=.09, g=.025, net_debt=0, shares=10)
    assert g == pytest.approx(0.06, abs=1e-6)


def test_customers_closed_form():
    f = F.forecast(F.SCENARIOS["Base"])
    assert f.Customers.iloc[-1] == pytest.approx(1000 * (1 + 0.03 - 0.02) ** 12)   # 1,126.8


def test_dupont_equals_roe():
    d = E.dupont(E.sample_statements())
    r = E.ratios(E.sample_statements())
    assert np.allclose(d.loc["ROE"].dropna(), r.loc["ROE"].dropna())


# ---- negative cash flow and unusable beta ----
def test_dcf_ramp_moves_from_burn_to_margin():
    r = V.dcf(-100, [0.5, 0.4, 0.3, 0.2, 0.1], 0.1, 0.025, 0, 1, ramp=(50, -100, 0.1))
    rev5 = 50 * np.prod([1.5, 1.4, 1.3, 1.2, 1.1])
    assert r["fcf"][0] == pytest.approx(0.8 * -100 + 0.2 * 50 * 1.5 * 0.1)
    assert r["fcf"][-1] == pytest.approx(rev5 * 0.1)          # year 5 = revenue x long-run margin


def test_fix_negative_fcf_and_sane_beta():
    import terminal as T
    peers = pd.DataFrame({"fcf0": [10.0, 30.0, -5.0], "revenue": [100.0, 200.0, 50.0], "beta": [1.2, 0.8, -0.1]})
    c = {"fcf0": -20.0, "revenue": 100.0, "pre_wc_margins": [0.08, 0.12, -0.02]}
    T.fix_negative_fcf(c, peers)
    assert c["fcf_mode"]["mode"] == "pre_wc" and c["fcf0"] == pytest.approx(8.0)
    c = {"fcf0": -20.0, "revenue": 100.0, "pre_wc_margins": [-0.1]}
    T.fix_negative_fcf(c, peers)
    assert c["fcf_mode"]["mode"] == "ramp" and c["ramp"] == (100.0, -20.0, pytest.approx(0.125))
    c = {"beta": -0.2}
    T.sane_beta(c, peers)
    assert c["beta"] == pytest.approx(1.0) and "unusable" in c["beta_note"]
