"""Out-of-sample check of the distress rules on US bankruptcies 2015-2024.

For each company, use only fiscal years whose report would have been public before the Chapter 11 date
(fiscal year end + 75 days < filing date), compute the rule-book metrics with calibrate.compute and test
the calibrated distress rules. Writes rulebook/failure_test.json. Bankruptcy dates are approximate (press
dates); CIKs from SEC EDGAR company search.
Run:  SEC_USER_AGENT="Name email" .venv/Scripts/python.exe rulebook/test_failures.py
"""
import json
import os
import sys
import warnings
from datetime import date, timedelta

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "02_statement_engine"))
import calibrate  # noqa: E402
import sec_loader as sl  # noqa: E402

sl.N_YEARS = 25   # keep old years: several of these companies kept filing after emerging from Chapter 11

CASES = [  # name, CIK, Chapter 11 date
    ("Whiting Petroleum", 1255474, "2020-04-01"), ("Frontier Communications", 20520, "2020-04-14"),
    ("Diamond Offshore", 949039, "2020-04-26"), ("Intelsat", 1525773, "2020-05-13"),
    ("J.C. Penney", 1166126, "2020-05-15"), ("Hertz", 1657853, "2020-05-22"),
    ("Chesapeake Energy", 895126, "2020-06-28"), ("Mallinckrodt", 1567892, "2020-10-12"),
    ("Revlon", 887921, "2022-06-15"), ("Endo International", 1593034, "2022-08-16"),
    ("Party City", 1592058, "2023-01-17"), ("Bed Bath & Beyond", 886158, "2023-04-23"),
    ("SmileDirectClub", 1775625, "2023-09-29"), ("Rite Aid", 84129, "2023-10-15"),
    ("WeWork", 1813756, "2023-11-06"), ("JOANN", 1834585, "2024-03-18"),
    ("Express", 1483510, "2024-04-22"), ("Big Lots", 768835, "2024-09-09"),
    ("Tupperware", 1008654, "2024-09-17"), ("Spirit Airlines", 1498710, "2024-11-18"),
    # second batch, 2015-2020 (dates approximate, from press reports)
    ("Walter Energy", 837173, "2015-07-15"), ("Alpha Natural Resources", 1301063, "2015-08-03"),
    ("Arch Coal", 1037676, "2016-01-11"), ("Peabody Energy", 1064728, "2016-04-13"),
    ("Ultra Petroleum", 1022646, "2016-04-29"), ("Aeropostale", 1168213, "2016-05-04"),
    ("Linn Energy", 1326428, "2016-05-11"), ("Penn Virginia", 77159, "2016-05-12"),
    ("Breitburn Energy", 1357371, "2016-05-15"), ("SandRidge Energy", 1349436, "2016-05-16"),
    ("Gymboree", 786110, "2017-06-11"), ("Cumulus Media", 1058623, "2017-11-29"),
    ("Cenveo", 920321, "2018-02-02"), ("iHeartMedia", 1400891, "2018-03-14"),
    ("Westmoreland Coal", 106455, "2018-10-09"), ("Sears Holdings", 1310067, "2018-10-15"),
    ("PG&E", 1004980, "2019-01-29"), ("Windstream", 1282266, "2019-02-25"),
    ("Weatherford", 1603923, "2019-07-01"), ("Sanchez Energy", 1528837, "2019-08-11"),
    ("Fred's", 724571, "2019-09-09"), ("EP Energy", 1584952, "2019-10-03"),
    ("Destination Maternity", 896985, "2019-10-21"), ("Dean Foods", 931336, "2019-11-12"),
    ("Approach Resources", 1405073, "2019-11-18"), ("McDermott", 708819, "2020-01-21"),
    ("Pier 1 Imports", 278130, "2020-02-17"), ("Pyxus", 939930, "2020-06-15"),
]


def rules(m):
    g = m.get
    stress = ((g("interest_coverage") is not None and g("interest_coverage") < 1.5) or
              (g("fcf_margin") is not None and g("fcf_margin") < 0) or
              (g("debt_to_ebitda") is not None and g("debt_to_ebitda") > 5) or
              (g("ebitda_margin") is not None and g("ebitda_margin") <= 0))
    z = g("altman_z2")
    return {
        "S03 Altman distress + stress (red)": z is not None and z < 1.1 and stress,
        "S03 Altman grey/distress (amber+)": z is not None and z < 2.6,
        "D01 debt/EBITDA > 5x or EBITDA <= 0": (g("debt_to_ebitda") is not None and g("debt_to_ebitda") > 5) or
            (g("ebitda_margin") is not None and g("ebitda_margin") <= 0 and (g("debt_to_assets") or 0) > 0.10),   # rule text: 'EBITDA <= 0 with debt'; material = debt > 10% of assets
        "D04 EBIT/interest < 1.5x": g("interest_coverage") is not None and g("interest_coverage") < 1.5,
        "M07 operating loss": g("op_margin") is not None and g("op_margin") < 0,
        "G01 revenue shrinking": g("rev_growth_yoy") is not None and g("rev_growth_yoy") < 0,
        "S02 Piotroski <= 2": g("piotroski_f") is not None and g("piotroski_f") <= 2,
        "S02b Piotroski <= 4": g("piotroski_f") is not None and g("piotroski_f") <= 4,
        "D08 negative equity": bool(g("equity_negative")),
    }


def main():
    out, hits = [], {}
    for name, cik, ch11 in CASES:
        facts = sl._get(sl.FACTS_URL.format(cik=cik), f"facts_{cik}.json")
        if not facts:
            out.append({"name": name, "error": "no company facts"}); continue
        try:
            df = sl.clean(sl.from_facts(facts, cik=cik))
        except Exception as e:
            out.append({"name": name, "error": f"{type(e).__name__}: {e}"}); continue
        ends = df.attrs.get("ends", {})
        cut = date.fromisoformat(ch11)
        keep = [c for c in df.columns if c in ends and date.fromisoformat(ends[c]) + timedelta(days=75) < cut]
        if len(keep) < 3:
            out.append({"name": name, "error": f"only {len(keep)} usable years before {ch11}", "cols": list(df.columns)}); continue
        sub = df[keep]
        sub.attrs = df.attrs
        m = calibrate.compute(sub)
        if not m:
            out.append({"name": name, "error": "metrics not computable"}); continue
        r = rules(m)
        for k, v in r.items():
            hits.setdefault(k, []).append(v)
        out.append({"name": name, "chapter11": ch11, "fiscal_year_used": m["fy"], "year_end": ends[keep[-1]],
                    "altman_z2": m["altman_z2"], "piotroski_f": m["piotroski_f"], "debt_to_ebitda": m["debt_to_ebitda"],
                    "interest_coverage": m["interest_coverage"], "op_margin": m["op_margin"], "fcf_margin": m["fcf_margin"],
                    "rules_fired": [k for k, v in r.items() if v]})
    n = sum(1 for o in out if "error" not in o)
    sp = json.load(open(os.path.join(HERE, "flag_rates.json"), encoding="utf-8"))["rates"]
    summary = {k: {"bankrupt_hit_pct": round(100 * sum(v) / len(v), 1), "n": len(v)} for k, v in hits.items()}
    any_red = [o for o in out if "error" not in o and any(k.startswith(("S03 Altman distress", "D01", "D04")) for k in o["rules_fired"])]
    json.dump({"cases": out, "tested": n, "summary": summary,
               "any_distress_red_pct": round(100 * len(any_red) / n, 1) if n else None,
               "sp500_false_alarm_reference": {"S03 red": 3.9, "D01 red": 7.7, "D04 red": sp.get("D04 red", {}).get("fires_pct")}},
              open(os.path.join(HERE, "failure_test.json"), "w", encoding="utf-8"), indent=1)
    for o in out:
        if "error" in o:
            print(f"{o['name']:26s} ERROR {o['error']}")
        else:
            print(f"{o['name']:26s} {o['fiscal_year_used']} (end {o['year_end']})  Z''={o['altman_z2']}  F={o['piotroski_f']}  D/EBITDA={o['debt_to_ebitda']}  EBIT/int={o['interest_coverage']}  -> {len(o['rules_fired'])} flags")
    print(f"\n{n} tested")
    for k, v in summary.items():
        print(f"{v['bankrupt_hit_pct']:6.1f}%  {k}")
    print(f"any distress red (S03 red / D01 / D04): {round(100 * len(any_red) / n, 1)}%")


if __name__ == "__main__":
    main()
