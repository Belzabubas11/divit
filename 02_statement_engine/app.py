"""Financial Statement Analysis Engine - upload any company. Run: streamlit run app.py"""
import io
import os
import sys

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import engine as E      # noqa: E402
import yf_loader        # noqa: E402
import ui               # noqa: E402

try:
    st.set_page_config(page_title="Financial Statement Analysis Engine", layout="wide", page_icon="🧾")
except st.errors.StreamlitAPIException:
    pass
ui.style()
ui.hero("Project 2 · credit & quality of earnings", "Financial Statement<br>Analysis Engine")

src = st.radio("Source", ["Ticker (Yahoo Finance)", "Upload CSV / Excel", "Sample: healthy", "Sample: troubled"],
               horizontal=True, label_visibility="collapsed")


@st.cache_data(show_spinner=False, ttl=3600)
def from_ticker(t):
    return yf_loader.from_yfinance(t, verbose=False)


df, name, synthetic = None, "", False
try:
    if src.startswith("Ticker"):
        t = st.text_input("Ticker", "KO").strip().upper()
        with st.spinner(f"Pulling {t} statements..."):
            df, name = from_ticker(t), t
    elif src.startswith("Upload"):
        tmpl = E.sample_statements().round(1)
        st.download_button("Download input template (CSV)", tmpl.to_csv(index_label="Line item"),
                           file_name="statements_template.csv")
        up = st.file_uploader("Income statement + balance sheet + cash flow in one sheet: line items as rows, "
                              "fiscal years as columns (oldest → newest)", type=["csv", "xlsx", "xls"])
        if up is None:
            st.info(f"Needs these 20 rows: {', '.join(E.REQUIRED)}. Capex and interest expense as positive numbers.")
            st.stop()
        raw = pd.read_excel(up, index_col=0) if up.name.endswith(("xlsx", "xls")) else pd.read_csv(up, index_col=0)
        df, name = raw, os.path.splitext(up.name)[0]
    else:
        troubled = src.endswith("troubled")
        df, name, synthetic = E.sample_statements(troubled), ("Troubled" if troubled else "Healthy") + " sample (synthetic)", True
    res = E.analyse(df, name=name)
except Exception as e:
    st.error(f"Engine stopped: {e}")
    st.stop()

d, r = res["statements"], res["ratios"]
y, p = d.columns[-1], d.columns[-2]
if synthetic:
    st.info("SYNTHETIC DATA: invented statements for testing the rules.")

ui.win_bar(f"Financial Statement Analysis Engine — {name}")
with st.container(border=True):
    tabs = st.tabs(["Overview", "Ratios", "Red flags", "Scores", "Statements"])

    with tabs[0]:
        l, rr = st.columns([1.5, 1])
        l.markdown('<div class="hero" style="font-size:1.7rem">STATEMENT<br>OVERVIEW</div>', unsafe_allow_html=True)
        kpis = [("Revenue", d.loc["Revenue", y]), ("Net income", d.loc["Net Income", y]),
                ("Op. cash flow", d.loc["Operating Cash Flow", y]), ("Equity", d.loc["Equity", y])]
        rows = "".join(f"<div style='display:flex;justify-content:space-between'><span class='note'>[ {k} ]</span>"
                       f"<span class='mono'>{ui.fmt_big(v)}</span></div>" for k, v in kpis)
        rr.markdown(f"<div class='tile mono'>{rows}<div class='note' style='margin-top:6px'>{y} · YoY revenue "
                    f"{res['yoy'].loc['Revenue', y]:+.1%}</div></div>", unsafe_allow_html=True)

        opex_other = d.loc["Revenue"] - d.loc["COGS"] - d.loc["Operating Income"]
        fig = go.Figure()
        fig.add_bar(x=d.columns, y=d.loc["COGS"], name="Cost of revenue", marker_color="#1f3a8a")
        fig.add_bar(x=d.columns, y=opex_other, name="Operating expenses", marker_color=ui.BLUE)
        fig.add_bar(x=d.columns, y=d.loc["Operating Income"], name="Operating income", marker_color=ui.GREEN)
        fig.add_scatter(x=d.columns, y=d.loc["Operating Cash Flow"], name="Operating cash flow",
                        mode="lines+markers", line=dict(color=ui.ORANGE, width=2))
        fig.update_layout(barmode="stack", height=340, title="REVENUE BREAKDOWN BY YEAR")
        st.plotly_chart(fig, width="stretch")

        k1, k2 = st.columns(2)
        with k1:
            st.markdown("**KEY RATIOS**")
            show = ["Gross margin", "Net margin", "ROE", "Current ratio", "Interest coverage", "Cash conversion (CFO/NI)"]
            html = "".join(f"<div style='display:flex;justify-content:space-between;border-bottom:1px solid {ui.LINE};"
                           f"padding:4px 0'><span>{k}</span><span class='mono'>"
                           f"{(f'{r.loc[k, y]:.1%}' if k in ('Gross margin', 'Net margin', 'ROE') else f'{r.loc[k, y]:.2f}x')}"
                           f"</span></div>" for k in show)
            st.markdown(f"<div class='tile'>{html}</div>", unsafe_allow_html=True)
        with k2:
            st.markdown(f"**RED FLAGS** <span class='badge'>{len(res['flags'])}</span>", unsafe_allow_html=True)
            if res["flags"]:
                for f in res["flags"][:6]:
                    st.markdown(f"<div class='flag'>⚑ {f}</div>", unsafe_allow_html=True)
            else:
                st.markdown("<div class='ok'>No rule fired. Read the filing notes before calling it clean.</div>",
                            unsafe_allow_html=True)
        st.markdown(f"<div class='tile' style='margin-top:12px'><div class='lab'>Analyst note</div>"
                    f"{res['narrative']}</div>", unsafe_allow_html=True)

    with tabs[1]:
        pct = {"Gross margin", "Operating margin", "Net margin", "ROE", "ROA"}
        fmt = r.copy().astype(object)
        for k in r.index:
            fmt.loc[k] = [("" if pd.isna(v) else (f"{v:.1%}" if k in pct else
                          (ui.fmt_big(v) if k == "Free cash flow" else f"{v:,.2f}"))) for v in r.loc[k]]
        st.dataframe(fmt, width="stretch")
        pick = st.multiselect("Trend", list(r.index), default=["Gross margin", "Operating margin", "Net margin"])
        tf = go.Figure()
        for k in pick:
            tf.add_scatter(x=r.columns, y=r.loc[k], name=k, mode="lines+markers")
        tf.update_layout(height=300)
        st.plotly_chart(tf, width="stretch")
        st.markdown("**DuPont: ROE = net margin × asset turnover × equity multiplier**")
        st.dataframe(res["dupont"].style.format("{:.3f}"), width="stretch")
        st.markdown(f"Revenue CAGR **{res['cagr']['Revenue']:.1%}** · Net income CAGR **{res['cagr']['Net Income']:.1%}** "
                    f"over {d.shape[1] - 1} years")

    with tabs[2]:
        for f in res["flags"]:
            st.markdown(f"<div class='flag'>⚑ {f}</div>", unsafe_allow_html=True)
        if not res["flags"]:
            st.markdown("<div class='ok'>No flags triggered.</div>", unsafe_allow_html=True)
        st.markdown("**The rules** (latest year vs prior year or a fixed threshold; heuristics, a human judges)")
        st.dataframe(pd.DataFrame(E.RULES, columns=["Rule", "Threshold"]), hide_index=True, width="stretch")
        st.caption("Not valid for banks or insurers (no COGS/inventory). Acquisitions and seasonality trip rules innocently.")

    with tabs[3]:
        z, fsc = res["altman_z"], res["piotroski"]
        s1, s2 = st.columns(2)
        zl = z.iloc[-1]
        with s1:
            g = go.Figure(go.Indicator(mode="gauge+number", value=zl, title={"text": f"Altman Z ({y}, book equity)"},
                                       gauge={"axis": {"range": [0, 6]}, "bar": {"color": ui.TEXT},
                                              "steps": [{"range": [0, 1.8], "color": "#3a1416"},
                                                        {"range": [1.8, 3], "color": "#3a2e12"},
                                                        {"range": [3, 6], "color": "#0f2a1d"}]}))
            g.update_layout(height=260)
            st.plotly_chart(g, width="stretch")
        with s2:
            g2 = go.Figure(go.Indicator(mode="gauge+number", value=int(fsc.iloc[-1]), title={"text": f"Piotroski F ({y})"},
                                        gauge={"axis": {"range": [0, 9]}, "bar": {"color": ui.TEXT},
                                               "steps": [{"range": [0, 3], "color": "#3a1416"},
                                                         {"range": [3, 7], "color": "#3a2e12"},
                                                         {"range": [7, 9], "color": "#0f2a1d"}]}))
            g2.update_layout(height=260)
            st.plotly_chart(g2, width="stretch")
        st.dataframe(pd.DataFrame({"Altman Z": z}).join(fsc.rename("Piotroski F")).T.style.format("{:.2f}", na_rep=""),
                     width="stretch")
        st.caption("Z: >3 safe, 1.8–3 grey, <1.8 distress. Z reacts slowly — that's why explicit rules exist.")

    with tabs[4]:
        st.dataframe(d.style.format(ui.fmt_big), width="stretch")
        bal = E.check_balance(d)
        st.markdown("<div class='ok'>Balance sheet balances every year (within 1%).</div>" if not bal else
                    "".join(f"<div class='flag'>{b}</div>" for b in bal), unsafe_allow_html=True)

buf = io.BytesIO()
E.write_report(res, buf, name)
st.download_button("⬇ Download Excel report", buf.getvalue(), file_name=f"{name.split()[0]}_report.xlsx", type="primary")
ui.disclaimer()
