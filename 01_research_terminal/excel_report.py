"""Excel valuation model with LIVE formulas (change WACC or growth in Excel and the value updates)."""
import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

NAVY = PatternFill("solid", fgColor="1F2A44")
INPUT = PatternFill("solid", fgColor="FFF4CC")
OUTPUT = PatternFill("solid", fgColor="DDEBF7")
KEY = PatternFill("solid", fgColor="C6EFCE")
WHITE_B = Font(bold=True, color="FFFFFF")
BLUE = Font(color="1F4E9E")            # banker convention: blue = hard-coded input
BOLD = Font(bold=True)
THIN = Border(bottom=Side(style="thin", color="BFBFBF"))


def _hdr(ws, row, values, start=1):
    for i, v in enumerate(values):
        cell = ws.cell(row=row, column=start + i, value=v)
        cell.fill, cell.font = NAVY, WHITE_B
        cell.alignment = Alignment(horizontal="center" if i else "left")


def _widths(ws, widths):
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


def valuation_workbook(c, peers, a, path):
    import terminal as T
    RF, ERP, G_TERM, TAX, COST_DEBT, ASSUMPTIONS = T.RF, T.ERP, T.G_TERM, T.TAX, T.COST_DEBT, T.assumptions()
    wb = Workbook()
    ws = wb.active
    ws.title = "DCF"
    _widths(ws, [30, 14, 14, 14, 14, 14, 4, 26])
    ws["A1"] = f"{c['name']} discounted cash flow"
    ws["A1"].font = Font(bold=True, size=14)
    ws["H1"] = "Figures in reporting units" + ("  |  SYNTHETIC DATA" if c.get("synthetic") else "")
    ws["H1"].font = Font(italic=True, color="C00000" if c.get("synthetic") else "7F7F7F")

    # ---- inputs (blue font, yellow fill) ----
    _hdr(ws, 3, ["Inputs", "Value"])
    inputs = [("Last FCF (FCF0)", c["fcf0"], "#,##0"), ("Risk-free rate", RF, "0.00%"),
              ("Beta", c["beta"], "0.00"), ("Equity risk premium", ERP, "0.00%"),
              ("Pre-tax cost of debt", COST_DEBT, "0.00%"), ("Tax rate", TAX, "0.00%"),
              ("Share price", c["price"], "0.00"), ("Shares outstanding", c["shares"], "#,##0"),
              ("Total debt", c["debt"], "#,##0"), ("Cash", c["cash"], "#,##0"),
              ("Terminal growth", G_TERM, "0.00%")]
    for i, (lab, val, fmt) in enumerate(inputs, start=4):
        ws.cell(row=i, column=1, value=lab)
        cell = ws.cell(row=i, column=2, value=float(val))
        cell.fill, cell.font, cell.number_format = INPUT, BLUE, fmt
    # rows: 4 FCF0, 5 rf, 6 beta, 7 erp, 8 kd, 9 tax, 10 price, 11 shares, 12 debt, 13 cash, 14 g
    calc = [("Market cap", "=B10*B11", "#,##0"), ("Cost of equity (CAPM)", "=B5+B6*B7", "0.00%"),
            ("WACC", "=B15/(B15+B12)*B16+B12/(B15+B12)*B8*(1-B9)", "0.00%"),
            ("Net debt", "=B12-B13", "#,##0")]
    for i, (lab, f, fmt) in enumerate(calc, start=15):
        ws.cell(row=i, column=1, value=lab)
        cell = ws.cell(row=i, column=2, value=f)
        cell.number_format, cell.fill = fmt, OUTPUT
    # 15 mkt cap, 16 ke, 17 WACC, 18 net debt

    # ---- projection ----
    _hdr(ws, 20, ["Line item"] + [f"Year {i}" for i in range(1, 6)])
    ws["A21"], ws["A22"], ws["A23"], ws["A24"] = "FCF growth %", "Free cash flow", "Discount factor", "PV of free cash flow"
    for j, gr in enumerate(a["growth_path"]):
        col = get_column_letter(2 + j)
        prev = "$B$4" if j == 0 else f"{get_column_letter(1 + j)}22"
        g = ws[f"{col}21"]
        g.value, g.fill, g.font, g.number_format = float(gr), INPUT, BLUE, "0.0%"
        ws[f"{col}22"] = f"={prev}*(1+{col}21)"
        ws[f"{col}23"] = f"=1/(1+$B$17)^{j + 1}"
        ws[f"{col}24"] = f"={col}22*{col}23"
        ws[f"{col}22"].number_format = ws[f"{col}24"].number_format = "#,##0"
        ws[f"{col}23"].number_format = "0.0000"

    out = [("Sum of PV of FCF", "=SUM(B24:F24)", "#,##0"),
           ("Terminal value (Gordon)", "=F22*(1+B14)/(B17-B14)", "#,##0"),
           ("PV of terminal value", "=B27*F23", "#,##0"),
           ("Enterprise value", "=B26+B28", "#,##0"),
           ("Less: net debt", "=B18", "#,##0"),
           ("Equity value", "=B29-B30", "#,##0"),
           ("Value per share", "=B31/B11", "0.00"),
           ("Upside vs price", "=B32/B10-1", "+0.0%;-0.0%"),
           ("Terminal value share of EV", "=B28/B29", "0.0%")]
    for i, (lab, f, fmt) in enumerate(out, start=26):
        ws.cell(row=i, column=1, value=lab).font = BOLD if i in (29, 32) else Font()
        cell = ws.cell(row=i, column=2, value=f)
        cell.number_format, cell.fill = fmt, (KEY if i == 32 else OUTPUT)
        cell.border = THIN
    ws["C27"] = "check: WACC must exceed g"
    ws["C27"].font = Font(italic=True, color="7F7F7F")

    # ---- sensitivity (values from Python, same engine) ----
    r0 = 37
    ws.cell(row=r0 - 1, column=1, value="Sensitivity: value per share (WACC rows x terminal growth columns)").font = BOLD
    _hdr(ws, r0, ["WACC \\ g"] + list(a["sens"].columns))
    for i, (idx, row) in enumerate(a["sens"].iterrows(), start=r0 + 1):
        ws.cell(row=i, column=1, value=idx).font = BOLD
        for j, v in enumerate(row.values, start=2):
            cell = ws.cell(row=i, column=j, value=round(float(v), 2))
            cell.number_format = "0.00"
            if i == r0 + 2 and j == 3:
                cell.fill = KEY

    # ---- where the value comes from chart ----
    ws["H3"], ws["I3"] = "Where the value comes from", ""
    ws["H4"], ws["I4"] = "PV of cash flows", "=B26"
    ws["H5"], ws["I5"] = "PV of terminal value", "=B28"
    ch = BarChart()
    ch.type, ch.title, ch.legend = "bar", "Where the value comes from", None
    ch.add_data(Reference(ws, min_col=9, min_row=4, max_row=5))
    ch.set_categories(Reference(ws, min_col=8, min_row=4, max_row=5))
    ch.height, ch.width = 6, 12
    ws.add_chart(ch, "H8")

    # ---- Comps ----
    cs = wb.create_sheet("Comps")
    _widths(cs, [14, 18, 18, 12, 10, 12])
    cs["A1"] = f"{c['name']} comparable companies"
    cs["A1"].font = Font(bold=True, size=14)
    t = a["comps"]
    _hdr(cs, 3, ["Company", "Market cap", "EV", "EV/EBITDA", "P/E", "EV/Sales"])
    for i, (tk, row) in enumerate(t.iterrows(), start=4):
        cs.cell(row=i, column=1, value=tk)
        for j, col in enumerate(t.columns, start=2):
            cell = cs.cell(row=i, column=j, value=float(row[col]))
            cell.number_format = "#,##0" if j < 4 else "0.0x"
    last = 3 + len(t)
    cs.cell(row=last + 1, column=1, value="Peer median").font = BOLD
    for j in range(4, 7):
        L = get_column_letter(j)
        cell = cs.cell(row=last + 1, column=j, value=f"=MEDIAN({L}4:{L}{last})")
        cell.number_format, cell.fill, cell.font = "0.0x", KEY, BOLD
    _hdr(cs, last + 3, ["Implied price", "Per share"])
    for i, (k, v) in enumerate(a["implied"].items(), start=last + 4):
        cs.cell(row=i, column=1, value=k)
        cs.cell(row=i, column=2, value=round(float(v), 2)).number_format = "0.00"
    cs.cell(row=last + 7, column=1, value="Current price")
    cs.cell(row=last + 7, column=2, value=round(c["price"], 2)).number_format = "0.00"

    # ---- Notes ----
    ns = wb.create_sheet("Notes")
    _widths(ns, [26, 12, 70])
    ns["A1"], ns["A1"].font = "Assumptions, sources and dates", Font(bold=True, size=14)
    _hdr(ns, 3, ["Assumption", "Value", "Source / date"])
    for i, (k, (v, src)) in enumerate(ASSUMPTIONS.items(), start=4):
        ns.cell(row=i, column=1, value=k)
        ns.cell(row=i, column=2, value=v).number_format = "0.00%"
        ns.cell(row=i, column=3, value=src)
    ns.cell(row=10, column=1, value="Data source")
    ns.cell(row=10, column=3, value=c["source"])
    ns.cell(row=12, column=1, value="Educational, not investment advice.").font = Font(italic=True)
    wb.save(path)
    return path
