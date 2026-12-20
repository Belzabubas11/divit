"""Consistency check for the rule book files: JSON parses, ids are unique, every rule points at a metric
that exists, every metric has the required fields, evidence grades and flags are valid.
Run: .venv/Scripts/python.exe rulebook/validate.py   (exit code 1 on any problem)
"""
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
load = lambda n: json.load(open(os.path.join(HERE, n), encoding="utf-8"))
metrics, rules, events = load("metrics.json")["metrics"], load("rules.json")["rules"], load("events.json")["events"]
problems = []

for name, items in (("metric", metrics), ("rule", rules), ("event", events)):
    dup = [k for k, c in Counter(i["id"] for i in items).items() if c > 1]
    if dup:
        problems.append(f"duplicate {name} ids: {dup}")

MF = ("id", "name", "group", "formula", "inputs", "unit", "better", "data", "used_by", "why")
for m in metrics:
    miss = [f for f in MF if f not in m]
    if miss:
        problems.append(f"metric {m['id']} missing {miss}")
    if m.get("better") not in ("higher", "lower", "range", "context"):
        problems.append(f"metric {m['id']} bad 'better': {m.get('better')}")
    if m.get("data") not in ("have", "sec+", "price", "est", "kpi", "own"):
        problems.append(f"metric {m['id']} bad 'data': {m.get('data')}")

ids = {m["id"] for m in metrics}
RF = ("id", "name", "metric", "test", "when", "flag", "severity", "evidence", "sectors", "say")
for r in rules:
    miss = [f for f in RF if f not in r]
    if miss:
        problems.append(f"rule {r['id']} missing {miss}")
    if r.get("metric") not in ids:
        problems.append(f"rule {r['id']} -> unknown metric '{r.get('metric')}'")
    if r.get("flag") not in ("red", "amber", "green"):
        problems.append(f"rule {r['id']} bad flag {r.get('flag')}")
    if r.get("severity") not in (1, 2, 3):
        problems.append(f"rule {r['id']} bad severity {r.get('severity')}")
    if r.get("evidence") not in ("A", "B", "C", "D"):
        problems.append(f"rule {r['id']} bad evidence {r.get('evidence')}")
    if r.get("test") not in ("abs", "trend", "hist", "peer", "score", "event"):
        problems.append(f"rule {r['id']} bad test {r.get('test')}")
for e in events:
    if e.get("evidence") not in ("A", "B", "C", "D"):
        problems.append(f"event {e['id']} bad evidence {e.get('evidence')}")

used = {r["metric"] for r in rules}
print(f"{len(metrics)} metrics in {len({m['group'] for m in metrics})} groups, {len(rules)} rules "
      f"({Counter(r['flag'] for r in rules)}), {len(events)} chart events")
print("evidence (rules):", dict(sorted(Counter(r["evidence"] for r in rules).items())),
      " (events):", dict(sorted(Counter(e["evidence"] for e in events).items())))
print("data source of metrics:", dict(Counter(m["data"] for m in metrics)))
print(f"metrics with no rule yet (display only): {len(ids - used)}")
if problems:
    print("PROBLEMS:\n  " + "\n  ".join(problems))
    sys.exit(1)
print("OK: no problems")
