"""FP&A Excel model. The 'Scenario manager' sheet is LIVE: pick Worst/Base/Best in the dropdown
(or edit the 'Live' column) and the 12-month P&L recalculates with Excel formulas."""
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

import fpa as F

NAVY = PatternFill("solid", fgColor="1F2A44")
INPUT = PatternFill("solid", fgColor="FFF4CC")
ACTIVE = PatternFill("solid", fgColor="DDEBF7")
GREEN = PatternFill("solid", fgColor="C6EFCE")
RED = PatternFill("solid", fgColor="FDE2E1")
WB = Font(bold=True, color="FFFFFF")
BLUE = Font(color="1F4E9E")
BOLD = Font(bold=True)
DRIVERS = list(F.DRIVER_LABELS)       # row order on the sheet


def _hdr(ws, row, vals, col=1):
    for i, v in enumerate(vals):
        c = ws.cell(row=row, column=col + i, value=v)
        c.fill, c.font, c.alignment = NAVY, WB, Alignment(horizontal="center" if i else "left")


def _scenario_sheet(wb):
    ws = wb.active
    ws.title = "Scenario manager"
    ws.column_dimensions["A"].width = 28
    for i in range(2, 15):
        ws.column_dimensions[get_column_letter(i)].width = 11
    ws["A1"], ws["A1"].font = "Scenario manager", Font(bold=True, size=14)
    ws["A3"], ws["A3"].font = "Select case  >", BOLD
    ws["B3"] = "Base"
    ws["B3"].fill, ws["B3"].font = GREEN, BOLD
    dv = DataValidation(type="list", formula1='"Worst,Base,Best,Live"', allow_blank=False)
    ws.add_data_validation(dv)
    dv.add("B3")
    ws["D3"] = "<- dropdown: Worst / Base / Best / Live. Edit yellow cells; the P&L below recalculates."
    ws["D3"].font = Font(italic=True, color="7F7F7F")

    _hdr(ws, 5, ["Assumption", "Worst", "Base", "Best", "Live", "Active"])
    for r, k in enumerate(DRIVERS, start=6):
        ws.cell(row=r, column=1, value=F.DRIVER_LABELS[k])
        fmt = "#,##0" if k == "start_customers" else ("$0.00" if k == "arpu" else "0.0%")
        for j, sc in enumerate(["Worst", "Base", "Best", "Base"], start=2):     # Live starts as a copy of Base
            c = ws.cell(row=r, column=j, value=F.SCENARIOS[sc][k])
            c.number_format, c.fill, c.font = fmt, INPUT, BLUE
        a = ws.cell(row=r, column=6, value=f"=INDEX(B{r}:E{r},MATCH($B$3,$B$5:$E$5,0))")
        a.number_format, a.fill, a.font = fmt, ACTIVE, BOLD
    # rows 6..12 = start, growth, churn, arpu, price_rise, cogs, opex_growth  -> F6..F12
    consts = [("Fixed opex / month (start)", F.FIXED_OPEX_START, "$#,##0"),
              ("Variable opex % of revenue", F.VARIABLE_OPEX_PCT, "0.0%"),
              ("Tax rate (no tax on losses)", F.TAX, "0.0%"),
              ("Price rise month (1-12)", F.PRICE_RISE_MONTH, "0")]
    for r, (lab, v, fmt) in enumerate(consts, start=14):
        ws.cell(row=r, column=1, value=lab)
        c = ws.cell(row=r, column=6, value=v)
        c.number_format, c.fill, c.font = fmt, INPUT, BLUE
    # F14 fixed, F15 var %, F16 tax, F17 rise month

    top = 19
    months = [str(m) for m in F.MONTHS]
    _hdr(ws, top, ["Active case P&L ($)"] + months + ["FY total"])
    labels = ["Month #", "Seasonality", "Customers", "ARPU", "Revenue", "COGS", "Gross profit",
              "Opex", "EBIT", "Tax", "Net income"]
    for i, lab in enumerate(labels):
        ws.cell(row=top + 1 + i, column=1, value=lab).font = BOLD if lab in ("Revenue", "EBIT", "Net income") else Font()
    R = {lab: top + 1 + i for i, lab in enumerate(labels)}
    for j in range(12):
        col = get_column_letter(2 + j)
        prev = get_column_letter(1 + j)
        ws[f"{col}{R['Month #']}"] = j + 1
        s = ws[f"{col}{R['Seasonality']}"]
        s.value, s.number_format, s.fill, s.font = float(F.SEASONALITY[j]), "0.000", INPUT, BLUE
        base_c = "$F$6" if j == 0 else f"{prev}{R['Customers']}"
        ws[f"{col}{R['Customers']}"] = f"={base_c}*(1+$F$7-$F$8)"
        ws[f"{col}{R['ARPU']}"] = f"=$F$9*(1+$F$10*({col}{R['Month #']}>=$F$17))"
        ws[f"{col}{R['Revenue']}"] = f"={col}{R['Customers']}*{col}{R['ARPU']}*{col}{R['Seasonality']}"
        ws[f"{col}{R['COGS']}"] = f"={col}{R['Revenue']}*$F$11"
        ws[f"{col}{R['Gross profit']}"] = f"={col}{R['Revenue']}-{col}{R['COGS']}"
        ws[f"{col}{R['Opex']}"] = f"=$F$14*(1+$F$12)^({col}{R['Month #']}-1)+{col}{R['Revenue']}*$F$15"
        ws[f"{col}{R['EBIT']}"] = f"={col}{R['Gross profit']}-{col}{R['Opex']}"
        ws[f"{col}{R['Tax']}"] = f"=MAX({col}{R['EBIT']},0)*$F$16"
        ws[f"{col}{R['Net income']}"] = f"={col}{R['EBIT']}-{col}{R['Tax']}"
        for lab in ("Customers", "Revenue", "COGS", "Gross profit", "Opex", "EBIT", "Tax", "Net income"):
            ws[f"{col}{R[lab]}"].number_format = "#,##0"
        ws[f"{col}{R['ARPU']}"].number_format = "$0.00"
    for lab in ("Revenue", "COGS", "Gross profit", "Opex", "EBIT", "Tax", "Net income"):
        c = ws.cell(row=R[lab], column=14, value=f"=SUM(B{R[lab]}:M{R[lab]})")
        c.number_format, c.font, c.fill = "#,##0", BOLD, ACTIVE
    c = ws.cell(row=R["Customers"], column=14, value=f"=M{R['Customers']}")
    c.number_format, c.font = "#,##0", BOLD
    ws.cell(row=R["Net income"] + 2, column=1, value="EBIT margin").font = BOLD
    m = ws.cell(row=R["Net income"] + 2, column=14, value=f"=N{R['EBIT']}/N{R['Revenue']}")
    m.number_format, m.font = "0.0%", BOLD
    red_txt = Font(color="C00000")
    ws.conditional_formatting.add(f"B{R['EBIT']}:N{R['EBIT']}",
                                  FormulaRule(formula=[f"B{R['EBIT']}<0"], font=red_txt))
    ws.freeze_panes = "B6"
    return R


def build_workbook(runs, summary, torn, path, budget=None, actual=None):
    wb = Workbook()
    _scenario_sheet(wb)

    # ---- static scenario summary + revenue-by-scenario chart ----
    ss = wb.create_sheet("Scenario summary")
    ss.column_dimensions["A"].width = 16
    _hdr(ss, 1, ["Scenario"] + list(summary.columns))
    for i, (k, row) in enumerate(summary.iterrows(), start=2):
        ss.cell(row=i, column=1, value=k).font = BOLD
        for j, col in enumerate(summary.columns, start=2):
            c = ss.cell(row=i, column=j, value=float(row[col]))
            c.number_format = "0.0%" if "margin" in col else "#,##0"
            ss.column_dimensions[get_column_letter(j)].width = 15
    r0 = len(summary) + 4
    _hdr(ss, r0, ["Month"] + list(runs))
    for i, m in enumerate(F.MONTHS, start=r0 + 1):
        ss.cell(row=i, column=1, value=str(m))
        for j, k in enumerate(runs, start=2):
            ss.cell(row=i, column=j, value=round(float(runs[k].Revenue.iloc[i - r0 - 1]), 0)).number_format = "#,##0"
    ch = LineChart()
    ch.title, ch.y_axis.title, ch.height, ch.width = "Revenue by scenario ($)", "$", 8, 18
    ch.add_data(Reference(ss, min_col=2, max_col=1 + len(runs), min_row=r0, max_row=r0 + 12), titles_from_data=True)
    ch.set_categories(Reference(ss, min_col=1, min_row=r0 + 1, max_row=r0 + 12))
    ss.add_chart(ch, "I2")

    for k, f in runs.items():
        ws = wb.create_sheet(f"{k} monthly")
        out = f.round(0).copy()
        out.index = out.index.astype(str)
        _hdr(ws, 1, ["Month"] + list(out.columns))
        for i, (m, row) in enumerate(out.iterrows(), start=2):
            ws.cell(row=i, column=1, value=m)
            for j, v in enumerate(row.values, start=2):
                ws.cell(row=i, column=j, value=float(v)).number_format = "#,##0"
        for j in range(1, len(out.columns) + 2):
            ws.column_dimensions[get_column_letter(j)].width = 13

    # ---- tornado ----
    ts = wb.create_sheet("Sensitivity")
    ts.column_dimensions["A"].width = 26
    ts["A1"], ts["A1"].font = "Change in base-case annual EBIT for a 10% move in each driver ($)", BOLD
    _hdr(ts, 3, ["Driver", "-10%", "+10%"])
    for i, (k, row) in enumerate(torn.iterrows(), start=4):
        ts.cell(row=i, column=1, value=F.DRIVER_LABELS.get(k, k))
        for j, v in enumerate(row.values, start=2):
            ts.cell(row=i, column=j, value=round(float(v), 0)).number_format = "#,##0;[Red]-#,##0"
    bc = BarChart()
    bc.type, bc.title, bc.height, bc.width = "bar", "Tornado: EBIT impact", 7, 16
    bc.add_data(Reference(ts, min_col=2, max_col=3, min_row=3, max_row=3 + len(torn)), titles_from_data=True)
    bc.set_categories(Reference(ts, min_col=1, min_row=4, max_row=3 + len(torn)))
    bc.overlap = 100
    ts.add_chart(bc, "E3")

    # ---- budget vs actual ----
    if budget is not None and actual is not None:
        v = F.variance(budget, actual)
        va = wb.create_sheet("Budget vs actual")
        _hdr(va, 1, ["Month", "Line", "Budget", "Actual", "Variance", "Variance %", "Favourable", "Flag"])
        flagged = F.flag_variances(v)
        for i, (m, row) in enumerate(v.iterrows(), start=2):
            is_flag = ((flagged.index == m) & (flagged.Line == row.Line)).any()
            vals = [str(m), row.Line, row.Budget, row.Actual, row.Variance, row["Variance %"],
                    "Yes" if row.Favourable else "No", "MISS" if is_flag else ""]
            for j, val in enumerate(vals, start=1):
                c = va.cell(row=i, column=j, value=float(val) if j in (3, 4, 5, 6) else val)
                if j in (3, 4, 5):
                    c.number_format = "#,##0;[Red]-#,##0"
                if j == 6:
                    c.number_format = "+0.0%;[Red]-0.0%"
                if is_flag:
                    c.fill = RED
        for j, w in enumerate([10, 10, 12, 12, 12, 12, 12, 8], start=1):
            va.column_dimensions[get_column_letter(j)].width = w
        va.freeze_panes = "A2"
        va.cell(row=1, column=10, value="Commentary").font = BOLD
        va.cell(row=2, column=10, value=F.commentary(v)).alignment = Alignment(wrap_text=True, vertical="top")
        va.column_dimensions["J"].width = 70
        va.cell(row=4, column=10, value=f"{len(flagged)} of {len(v)} lines missed budget by >5% in the wrong direction.")
        if (actual.index.equals(budget.index)) and actual.attrs.get("synthetic", True):
            va.cell(row=6, column=10, value="Actuals are SIMULATED (fake_actuals) - replace with real data.").font = Font(color="C00000", italic=True)
    wb.save(path)
    return path
