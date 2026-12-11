"""FP&A Forecasting & Scenario Engine. Run: streamlit run app.py"""
import io
import os
import sys

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import fpa as F                       # noqa: E402
import ui                             # noqa: E402
from excel_model import build_workbook   # noqa: E402

try:
    st.set_page_config(page_title="FP&A Forecasting Engine", layout="wide", page_icon="📊")
except st.errors.StreamlitAPIException:
    pass
ui.style()
ui.hero("Project 3 · FP&A", "Forecasting &amp; Scenario Engine")

# ---------- scenario manager (editable 'Live' column, like the Excel in the reel) ----------
ui.win_bar("FPA_Model.xlsx — Scenario manager")
with st.container(border=True):
    top = st.columns([1, 3])
    case = top[0].selectbox("Select case", ["Base", "Best", "Worst", "Live"], index=0)
    top[1].caption("Edit the **Live** column; the forecast, tornado and Excel export all follow it. "
                   "Drivers are placeholders for a generic subscription business — calibrate from a real filing.")
    tbl = pd.DataFrame({sc: [F.SCENARIOS[sc][k] for k in F.DRIVER_LABELS] for sc in ("Worst", "Base", "Best")},
                       index=list(F.DRIVER_LABELS.values()))
    tbl["Live"] = tbl["Base"]
    ed = st.data_editor(tbl, width="stretch", disabled=["Worst", "Base", "Best"],
                        column_config={c: st.column_config.NumberColumn(c, format="%.3f") for c in tbl.columns})
    live = {k: float(ed.loc[lab, "Live"]) for k, lab in F.DRIVER_LABELS.items()}
    scen = dict(F.SCENARIOS, Live=live)
    runs = F.run_scenarios(scen)
    summ = F.scenario_summary(runs)
    act = runs[case]

    o = summ.loc[case]
    t = st.columns(5)
    with t[0]: ui.tile("Revenue (FY)", f"${o.Revenue:,.0f}", case, "blue")
    with t[1]: ui.tile("Gross margin", f"{o['Gross margin']:.1%}")
    with t[2]: ui.tile("EBIT", ("-" if o.EBIT < 0 else "") + f"${abs(o.EBIT):,.0f}", f"{o['EBIT margin']:.1%} margin", "green" if o.EBIT >= 0 else "red")
    with t[3]: ui.tile("Exit customers", f"{o['Exit customers']:,.0f}", f"from {scen[case]['start_customers']:,.0f}")
    with t[4]: ui.tile("Break-even month", F.break_even(act) or "never", "first EBIT > 0")
    st.write("")

    l, r = st.columns([1.4, 1])
    with l:
        fig = go.Figure()
        colors = {"Worst": ui.RED, "Base": ui.BLUE, "Best": ui.GREEN, "Live": ui.ORANGE}
        for k, f in runs.items():
            fig.add_scatter(x=f.index.astype(str), y=f.Revenue, name=k, mode="lines+markers",
                            line=dict(color=colors[k], width=3 if k == case else 1.5,
                                      dash="dot" if k == "Live" else "solid"))
        fig.update_layout(height=330, title="REVENUE BY SCENARIO ($/MONTH)", yaxis_tickformat="$,.0f")
        st.plotly_chart(fig, width="stretch")
    with r:
        st.markdown("**Scenario summary**")
        usd = lambda v: f"-${abs(v):,.0f}" if v < 0 else f"${v:,.0f}"
        st.dataframe(summ.style.format({"Revenue": usd, "Gross margin": "{:.1%}", "EBIT": usd,
                                        "EBIT margin": "{:.1%}", "Net income": usd,
                                        "Exit customers": "{:,.0f}"}), width="stretch")
    pl = act.T.copy()
    pl.columns = [str(c) for c in pl.columns]
    pl["FY"] = pl.sum(axis=1)
    pl.loc["Customers", "FY"] = act.Customers.iloc[-1]
    st.markdown(f"**{case} case P&L ($)**")
    st.dataframe(pl.style.format("{:,.0f}"), width="stretch")

tab1, tab2, tab3 = st.tabs(["Sensitivity (tornado)", "Budget vs actual", "Monte Carlo"])
with tab1:
    torn = F.tornado(base=scen[case])
    tf = go.Figure()
    lab = [F.DRIVER_LABELS[k] for k in torn.index][::-1]
    tf.add_bar(y=lab, x=torn["-10%"][::-1], orientation="h", name="driver −10%", marker_color=ui.RED)
    tf.add_bar(y=lab, x=torn["+10%"][::-1], orientation="h", name="driver +10%", marker_color=ui.GREEN)
    tf.update_layout(barmode="overlay", height=320, title="CHANGE IN ANNUAL EBIT FOR A 10% DRIVER MOVE ($)",
                     xaxis_tickformat="$,.0f")
    st.plotly_chart(tf, width="stretch")
    top_d = torn.index[0]
    st.markdown(f"<div class='tile'>Biggest lever: <b>{F.DRIVER_LABELS[top_d]}</b> — a 10% move changes EBIT by "
                f"<span class='mono'>${torn.loc[top_d].abs().max():,.0f}</span>. "
                f"Smallest: {F.DRIVER_LABELS[torn.index[-1]]}.</div>", unsafe_allow_html=True)

with tab2:
    budget = runs["Base"]
    upl = st.file_uploader("Actuals CSV (columns Revenue, COGS, Opex; one row per closed month). "
                           "Leave empty for simulated actuals with a planted COGS overrun.", type=["csv"])
    try:
        actual = F.load_actuals(upl) if upl else F.fake_actuals(budget)
    except Exception as e:
        st.error(str(e))
        st.stop()
    if not upl:
        st.info("SIMULATED actuals (budget + noise, COGS +12% from April). Replace with real data before claiming a variance.")
    n_closed = len(actual)
    bud = budget.iloc[:n_closed]
    v = F.variance(bud, actual)
    thr = st.slider("Flag threshold", 0.01, 0.20, 0.05, 0.01, format="%.2f")
    flagged = F.flag_variances(v, thr)
    m = st.columns(3)
    fy = v.groupby("Line")[["Budget", "Actual"]].sum()
    for i, ln in enumerate(["Revenue", "COGS", "EBIT"]):
        b_, a_ = fy.loc[ln, "Budget"], fy.loc[ln, "Actual"]
        bad = (a_ > b_) if ln == "COGS" else (a_ < b_)
        with m[i]:
            ui.tile(ln, f"${a_:,.0f}", f"<span class='{'down' if bad else 'up'}'>{a_ / b_ - 1:+.1%} vs budget</span>",
                    "red" if bad and abs(a_ / b_ - 1) > thr else "")
    st.markdown(f"<div class='tile' style='margin:12px 0'>{F.commentary(v)}</div>", unsafe_allow_html=True)
    bv = go.Figure()
    bv.add_bar(x=bud.index.astype(str), y=bud.EBIT, name="Budget EBIT", marker_color="#2a3350")
    bv.add_bar(x=actual.index.astype(str), y=actual.EBIT, name="Actual EBIT", marker_color=ui.ORANGE)
    bv.update_layout(barmode="group", height=300, title="EBIT: BUDGET VS ACTUAL ($)")
    st.plotly_chart(bv, width="stretch")
    st.markdown(f"**Exceptions only** — {len(flagged)} of {len(v)} lines missed by more than {thr:.0%} in the wrong direction")
    show = flagged.copy()
    show.index = show.index.astype(str)
    st.dataframe(show.style.format({"Budget": "{:,.0f}", "Actual": "{:,.0f}", "Variance": "{:,.0f}",
                                    "Variance %": "{:+.1%}"}), width="stretch")
    nclose = st.slider("Months closed (rolling forecast)", 0, n_closed, min(3, n_closed))
    roll = F.rolling_forecast(budget, actual.reindex(budget.index).fillna(budget), nclose)
    st.markdown(f"Rolling full-year EBIT with {nclose} closed month(s): **${roll.EBIT.sum():,.0f}** "
                f"(budget ${budget.EBIT.sum():,.0f})")

with tab3:
    mc = F.monte_carlo(base=scen[case], n=1500)
    hg = go.Figure(go.Histogram(x=mc, nbinsx=50, marker_color=ui.BLUE))
    for q, col in ((.1, ui.RED), (.5, ui.TEXT), (.9, ui.GREEN)):
        hg.add_vline(x=mc.quantile(q), line_dash="dash", line_color=col, annotation_text=f"P{int(q * 100)}")
    hg.update_layout(height=320, title=f"ANNUAL EBIT DISTRIBUTION — {case.upper()} ± UNCERTAINTY", xaxis_tickformat="$,.0f")
    st.plotly_chart(hg, width="stretch")
    st.caption(f"P10 ${mc.quantile(.1):,.0f} · P50 ${mc.quantile(.5):,.0f} · P90 ${mc.quantile(.9):,.0f} · "
               f"P(EBIT<0) {(mc < 0).mean():.0%}. Growth σ 1pt, churn σ 0.5pt, ARPU σ $2 (assumptions).")

buf = io.BytesIO()
excel_runs = {k: runs[k] for k in ("Worst", "Base", "Best")}
build_workbook(excel_runs, F.scenario_summary(excel_runs), F.tornado(), buf, runs["Base"],
               F.fake_actuals(runs["Base"]))
st.download_button("⬇ Download Excel model (live Scenario manager)", buf.getvalue(), file_name="FPA_Model.xlsx",
                   type="primary")
ui.disclaimer()
