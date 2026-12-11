"""Build web/data/library.json from the original Finance KB (earliest version, 22 Mar 2026) + library_extra.py.
Usage: python tools/build_library.py path/to/finance-kb.html
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from library_extra import EXTRA  # noqa: E402

# KB card number -> project that uses the concept
USED_IN = {
    "equity": [1, 2, 3, 4, 5, 15, 16, 17, 18, 19, 20, 21, 22, 33, 38],
    "statements": [6, 7, 8, 9, 10, 11, 12, 13, 14],
    "fpa": [48, 49, 50, 51],
}
PROJECT_OF = {n: p for p, ns in USED_IN.items() for n in ns}


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def strip(x):
    import html
    return html.unescape(re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", x)).strip())


def balanced_div(t, start):
    """Return the full <div ...>...</div> starting at index `start`."""
    depth, i = 0, start
    for m in re.finditer(r"<div\b|</div>", t[start:]):
        depth += 1 if m.group(0) == "<div" else -1
        if depth == 0:
            return t[start:start + m.end()]
    return t[start:]


def parse_kb(path):
    t = open(path, encoding="utf-8").read()
    marks = []   # (pos, kind, text)
    for m in re.finditer(r'class="pillar-header"[^>]*>(.*?)</div>', t, re.S):
        marks.append((m.start(), "pillar", strip(m.group(1))))
    for m in re.finditer(r'class="section-title"[^>]*>(.*?)</div>', t, re.S):
        marks.append((m.start(), "layer", strip(m.group(1))))
    cards = []
    for m in re.finditer(r'<div class="concept-card"', t):
        block = balanced_div(t, m.start())
        num = int(strip(re.search(r'class="card-number"[^>]*>(.*?)</div>', block, re.S).group(1)))
        title = strip(re.search(r'class="card-title"[^>]*>(.*?)</div>', block, re.S).group(1))
        sub = strip(re.search(r'class="card-subtitle"[^>]*>(.*?)</div>', block, re.S).group(1))
        b0 = block.find('<div class="card-body"')
        body = balanced_div(block, b0)
        body = body[body.find(">") + 1: body.rfind("</div>")]
        tags = [strip(x) for x in re.findall(r'<span class="tag">(.*?)</span>', body)]
        body = re.sub(r'<div class="tags">.*?</div>', "", body, flags=re.S)
        prev = [mk for mk in marks if mk[0] < m.start()]
        pillar = next((x[2] for x in reversed(prev) if x[1] == "pillar"), "")
        layer = next((x[2] for x in reversed(prev) if x[1] == "layer"), "")
        cards.append(dict(id=slug(title), num=num, title=title, subtitle=sub, pillar=pillar, layer=layer,
                          project=PROJECT_OF.get(num, "beyond"), tags=tags, html=body, source="kb"))
    # the KB's calculator functions (calcDCF, calcWACC, ...) keep the library interactive
    script = re.search(r"<script>(.*?)</script>", t, re.S).group(1)
    script = re.sub(r"function toggle\(card, event\)\s*\{.*?\n  \}\n", "", script, flags=re.S)
    # the KB ran every calculator on page load; here each runs when its card opens
    script = re.sub(r"window\.addEventListener\('load',[^\n]*\n", "", script)
    return cards, script


def main(kb_path):
    cards, script = parse_kb(kb_path)
    for e in EXTRA:
        cards.append(dict(e, num=None, pillar="Added for these projects", layer="", source="new",
                          tags=e.get("tags") or []))
    out = os.path.join(ROOT, "web", "data", "library.json")
    json.dump({"source": os.path.basename(kb_path), "entries": cards}, open(out, "w", encoding="utf-8"), ensure_ascii=False)
    open(os.path.join(ROOT, "web", "js", "kb_calcs.js"), "w", encoding="utf-8").write(
        "// Calculators from the original Finance KB (22 Mar 2026), unchanged\n" + script)
    by = {}
    for c in cards:
        by[c["project"]] = by.get(c["project"], 0) + 1
    print(f"{len(cards)} entries ->", by)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/Downloads/finance-kb.html"))
