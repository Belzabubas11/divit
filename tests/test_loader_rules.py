"""Loader rules found by the all-filers audit (no network: hand-made SEC company-facts points)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "02_statement_engine"))
import sec_loader as S  # noqa: E402


def _facts(tags):
    return {"facts": {"us-gaap": {t: {"units": {u: pts}} for t, (u, pts) in tags.items()}}}


def test_12_month_value_comes_from_the_annual_report():
    # Comfort Systems: a Q1 2026 10-Q tags its Q1 2025 revenue with full-year dates
    pts = [{"start": "2025-01-01", "end": "2025-12-31", "val": 9101641000, "form": "10-K", "filed": "2026-02-19"},
           {"start": "2025-01-01", "end": "2025-12-31", "val": 1831286000, "form": "10-Q", "filed": "2026-04-23"}]
    assert S._latest(pts, True)[("2025-01-01", "2025-12-31")]["val"] == 9101641000


def test_balance_sheet_value_comes_from_a_balance_sheet():
    # MicroStrategy: 2026 10-Qs open their equity table at 31 Dec 2024 restated for a new accounting rule
    bs = [{"end": "2024-12-31", "val": 25843685000, "accn": "K24", "form": "10-K", "filed": "2025-02-18"}]
    eq = [{"end": "2024-12-31", "val": 18229984000, "accn": "K24", "form": "10-K", "filed": "2025-02-18"},
          {"end": "2024-12-31", "val": 30976362000, "accn": "Q26", "form": "10-Q", "filed": "2026-05-06"}]
    f = _facts({"LiabilitiesAndStockholdersEquity": ("USD", bs), "StockholdersEquity": ("USD", eq)})
    assert S._series(f, ["StockholdersEquity"], "USD", "stock")["2024-12-31"]["val"] == 18229984000


def test_split_seen_in_a_restated_count_applies_to_older_counts():
    # Tesla: end-2021 count 1,033M until July 2022, 3,100M from October 2022 (3-for-1); end-2020 960M filed only before
    so = [{"end": "2020-12-31", "val": 960e6, "accn": "a", "form": "10-K", "filed": "2021-02-08"},
          {"end": "2021-12-31", "val": 1033e6, "accn": "b", "form": "10-Q", "filed": "2022-07-25"},
          {"end": "2021-12-31", "val": 3100e6, "accn": "c", "form": "10-Q", "filed": "2022-10-24"}]
    f = _facts({"CommonStockSharesOutstanding": ("shares", so)})
    out = S._series(f, ["CommonStockSharesOutstanding"], "USD", "stock")
    assert out["2020-12-31"]["val"] == 2880e6 and out["2021-12-31"]["val"] == 3100e6


def test_non_equity_claims_from_the_filed_total():
    import numpy as np
    # StepStone: liabilities 661.1M, equity 249.4M, total 1,320.8M -> 410.3M of minority interests sit in between
    v, between = S._non_equity(1320772000.0, 661079000.0, 249408000.0, np.nan, np.nan)
    assert v == 1320772000.0 - 249408000.0 and between
    # Flywire: equity filed with the wrong sign (liabilities - equity = total) -> no remainder taken
    v, between = S._non_equity(998715000.0, 201730000.0, -796985000.0, np.nan, 201730000.0)
    assert v == 201730000.0 and not between
