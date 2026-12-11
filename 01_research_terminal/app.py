"""Equity Research Terminal - one-click research. Run: streamlit run app.py (or the hub: streamlit run ../app.py)"""
import io
import os
import sys

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import terminal as T            # noqa: E402
import ui                       # noqa: E402
from excel_report import valuation_workbook   # noqa: E402

try:
    st.set_page_config(page_title="Equity Research Terminal", layout="wide", page_icon="📈")
except st.errors.StreamlitAPIException:
    pass
ui.style()
ui.hero("Project 1 · equity research", "Equity Research Terminal")

# ---------- one-click search bar (as in the reel) ----------
c1, c2, c3, c4 = st.columns([1.2, 2.4, 1, 1])
ticker = c1.text_input("Ticker", "KO", label_visibility="collapsed", placeholder="Ticker").strip().upper()
peers_txt = c2.text_input("Peers", "PEP, KDP, MNST", label_visibility="collapsed", placeholder="Peers, comma separated")
offline = c3.toggle("Offline demo", value=False, help="Fictional SynthCo, no network")
go_btn = c4.button("Research", type="primary", width="stretch")

with st.sidebar:
    st.markdown("### Assumptions")
    T.RF = st.slider("Risk-free rate (FRED DGS10)", 0.0, 0.07, T.RF, 0.0005, format="%.4f")
    T.ERP = st.slider("Equity risk premium", 0.03, 0.08, T.ERP, 0.0025, format="%.4f")
    T.G_TERM = st.slider("Terminal growth", 0.0, 0.04, T.G_TERM, 0.0025, format="%.4f")
    g0 = st.slider("Year-1 FCF growth", 0.0, 0.25, 0.08, 0.01)
    fade = st.slider("Growth fade per year", 0.0, 0.05, 0.01, 0.005)
    fcf_basis = st.radio("FCF base year", ["Latest year", "3-year average (normalised)"], index=0)
    beta_ovr = st.number_input("Beta override (0 = use Yahoo)", 0.0, 3.0, 0.0, 0.05,
                               help="Yahoo's raw regression beta is noisy; Damodaran's industry betas are a sturdier source")
    st.caption("Date every assumption in your README. Beta from Yahoo is noisy.")


@st.cache_data(show_spinner=False, ttl=3600)
def load(tkr, peer_list, off):
    if off:
        return T.synthetic_company(), T.synthetic_peers()
    return T.fetch_live(tkr), T.live_peers(peer_list)


if "loaded" not in st.session_state or go_btn:
    st.session_state.loaded = (ticker, tuple(p.strip().upper() for p in peers_txt.split(",") if p.strip()), offline)
tkr, peer_list, off = st.session_state.loaded
try:
    with st.spinner(f"Pulling {tkr if not off else 'SynthCo'} and {len(peer_list)} peers..."):
        c, peers = load(tkr, peer_list, off)
    c = dict(c)
    if fcf_basis.startswith("3") and len(c.get("fcf_hist", [])) >= 3:
        c["fcf0"] = float(np.mean(c["fcf_hist"][:3]))
    if beta_ovr > 0:
        c["beta"] = beta_ovr
    warns = T.check_inputs(c)
except Exception as e:                       # show the reason, never a stack trace
    st.error(f"Could not value {tkr}: {e}")
    st.stop()

path = [max(g0 - fade * i, 0.0) for i in range(5)]
a = T.analyse(c, peers, growth_path=path)
d = a["dcf"]
up = d["value_per_share"] / c["price"] - 1
h = c["hist"]
chg = h.iloc[-1] / h.iloc[-2] - 1
for w in warns:
    st.warning(w)
if c.get("synthetic"):
    st.info("SYNTHETIC DATA: invented numbers for testing. Never present as real.")

# ---------- price window ----------
ui.win_bar(f"{c['name']} · {c.get('source', '')}")
with st.container(border=True):
    hc1, hc2 = st.columns([3, 2])
    hc1.markdown(f"<span class='mono' style='font-size:1.4rem;font-weight:700'>{c['ticker']}</span>&nbsp;&nbsp;"
                 f"<span class='mono' style='font-size:1.4rem'>{c['price']:,.2f}</span>&nbsp;"
                 f"<span class='{'up' if chg >= 0 else 'down'} mono'>{chg:+.2%}</span>", unsafe_allow_html=True)
    rng = hc2.radio("Range", ["1M", "6M", "1Y", "5Y"], index=2, horizontal=True, label_visibility="collapsed")
    days = {"1M": 22, "6M": 126, "1Y": 252, "5Y": 1260}[rng]
    o = c["ohlc"].copy()
    o["SMA50"], o["SMA200"] = o.Close.rolling(50).mean(), o.Close.rolling(200).mean()
    o = o.iloc[-days:]
    fig = go.Figure()
    if days <= 252:
        fig.add_candlestick(x=o.index, open=o.Open, high=o.High, low=o.Low, close=o.Close, name="Price",
                            increasing_line_color=ui.GREEN, decreasing_line_color=ui.RED)
    else:
        fig.add_scatter(x=o.index, y=o.Close, name="Price", line=dict(color=ui.TEXT, width=1))
    fig.add_scatter(x=o.index, y=o.SMA50, name="SMA 50", line=dict(color=ui.ORANGE, width=1.4))
    fig.add_scatter(x=o.index, y=o.SMA200, name="SMA 200", line=dict(color=ui.BLUE, width=1.4))
    fig.update_layout(height=380, xaxis_rangeslider_visible=False)
    st.plotly_chart(fig, width="stretch")

# ---------- headline tiles ----------
t = st.columns(5)
with t[0]: ui.tile("DCF value / share", f"{d['value_per_share']:,.2f}", f"<span class='{'up' if up >= 0 else 'down'}'>{up:+.0%} vs price</span>", "blue")
with t[1]: ui.tile("WACC", f"{a['wacc']:.2%}", f"Ke {a['ke']:.2%} · β {c['beta']:.2f}")
with t[2]: ui.tile("Terminal value share", f"{d['tv_share_of_ev']:.0%}", "of enterprise value", "red" if d["tv_share_of_ev"] > .75 else "")
with t[3]: ui.tile("Peer range", f"{a['implied'].min():,.0f}–{a['implied'].max():,.0f}", "median multiples")
with t[4]: ui.tile("Reverse DCF", f"{a['implied_growth']:.1%}" if np.isfinite(a["implied_growth"]) else "n/a",
                   "FCF growth priced in", "green")
st.write("")

tab1, tab2, tab3, tab4 = st.tabs(["Valuation", "Comps", "Tear sheet", "Model inputs"])
with tab1:
    l, r = st.columns([1.1, 1])
    with l:
        st.markdown("**Sensitivity: value per share** (WACC rows × terminal growth columns)")
        s = a["sens"]
        hm = go.Figure(go.Heatmap(z=s.values, x=s.columns, y=s.index, text=np.round(s.values, 1),
                                  texttemplate="%{text}", colorscale=[[0, "#3a1416"], [.5, "#1b2340"], [1, "#0f2a1d"]],
                                  showscale=False))
        hm.add_shape(type="rect", x0=.5, x1=1.5, y0=.5, y1=1.5, line=dict(color=ui.ORANGE, width=2))
        hm.update_layout(height=260, xaxis=dict(type="category", title="terminal growth"),
                         yaxis=dict(type="category", autorange="reversed", title="WACC"))
        st.plotly_chart(hm, width="stretch")
        st.caption(f"A 1-point WACC move shifts value by {s.iloc[0, 1] / s.iloc[1, 1] - 1:+.0%} / "
                   f"{s.iloc[2, 1] / s.iloc[1, 1] - 1:+.0%}.")
    with r:
        st.markdown("**Football field** (value per share)")
        ranges = {"DCF sensitivity": (s.values.min(), s.values.max()),
                  "DCF bear–bull": (min(a["scenarios"].values()), max(a["scenarios"].values())),
                  "Peer multiples": (a["implied"].min(), a["implied"].max())}
        ff = go.Figure()
        for i, (k, (lo, hi)) in enumerate(ranges.items()):
            ff.add_bar(y=[k], x=[hi - lo], base=[lo], orientation="h", name=k,
                       marker_color=[ui.BLUE, ui.VIOLET, ui.ORANGE][i], text=f"{lo:,.0f} – {hi:,.0f}",
                       textposition="inside")
        ff.add_vline(x=c["price"], line_dash="dash", line_color=ui.RED,
                     annotation_text=f"Price {c['price']:,.2f}", annotation_font_color=ui.RED)
        ff.update_layout(height=260, showlegend=False, barmode="overlay")
        st.plotly_chart(ff, width="stretch")
    st.markdown("**Where the value comes from**")
    wf = go.Figure(go.Waterfall(x=["PV of FCF (5y)", "PV of terminal", "Enterprise value", "Net debt", "Equity value"],
                                measure=["relative", "relative", "total", "relative", "total"],
                                y=[d["pv_fcf"].sum(), d["pv_terminal"], 0, -(c["debt"] - c["cash"]), 0],
                                increasing_marker_color=ui.BLUE, decreasing_marker_color=ui.RED,
                                totals_marker_color=ui.ORANGE, connector_line_color=ui.LINE))
    wf.update_layout(height=280)
    st.plotly_chart(wf, width="stretch")
    sc = pd.DataFrame({"Value / share": a["scenarios"]}).T
    st.dataframe(sc.style.format("{:,.2f}"), width="stretch")

with tab2:
    comps = a["comps"].copy()
    med = comps[["EV/EBITDA", "P/E", "EV/Sales"]].median()
    st.dataframe(comps.style.format({"mkt_cap": ui.fmt_big, "ev": ui.fmt_big, "EV/EBITDA": "{:.1f}x",
                                     "P/E": "{:.1f}x", "EV/Sales": "{:.2f}x"}), width="stretch")
    m = st.columns(3)
    for i, k in enumerate(["EV/EBITDA", "P/E", "EV/Sales"]):
        with m[i]:
            ui.tile(f"Median {k}", f"{med[k]:.1f}x", f"implied {a['implied'][k]:,.2f}/share")
    bar = go.Figure(go.Bar(x=comps.index, y=comps["EV/EBITDA"], marker_color=ui.BLUE))
    bar.add_hline(y=med["EV/EBITDA"], line_dash="dot", line_color=ui.ORANGE, annotation_text="median")
    bar.update_layout(height=260, title="EV/EBITDA by peer")
    st.plotly_chart(bar, width="stretch")

with tab3:
    r_ = a["ratios"]
    sheet = f"""<div class="sheet"><div style="display:flex;justify-content:space-between">
    <div><h3>{c['name']}</h3><div class="k">Analyst-style summary · {c.get('source', '')}</div></div>
    <span class="badge">EDUCATIONAL</span></div>
    <div class="row"><div><div class="k">Price</div><div class="v">{c['price']:,.2f}</div></div>
    <div><div class="k">DCF value</div><div class="v">{d['value_per_share']:,.2f}</div></div>
    <div><div class="k">Upside</div><div class="v">{up:+.0%}</div></div>
    <div><div class="k">P/E</div><div class="v">{r_['P/E']:.1f}x</div></div>
    <div><div class="k">EV/EBITDA</div><div class="v">{r_['EV/EBITDA']:.1f}x</div></div></div>
    <p><b>Valuation.</b> Two-stage DCF at {a['wacc']:.2%} WACC and {T.G_TERM:.1%} terminal growth gives
    {d['value_per_share']:,.2f} per share; terminal value is {d['tv_share_of_ev']:.0%} of EV, so the answer rests on
    long-run assumptions. Bear/base/bull: {a['scenarios']['Bear']:,.2f} / {a['scenarios']['Base']:,.2f} /
    {a['scenarios']['Bull']:,.2f}. Peers imply {a['implied'].min():,.2f}–{a['implied'].max():,.2f}.</p>
    <p><b>Market view.</b> Today's price implies {a['implied_growth']:.1%} a year FCF growth for five years.</p>
    <p><b>Quality.</b> EBITDA margin {r_['EBITDA margin']:.1%}, ROE {r_['ROE']:.1%},
    net debt/EBITDA {r_['Net debt/EBITDA']:.1f}x.</p>
    <p><b>Headlines.</b><br>{'<br>'.join('· ' + n for n in c['news'][:5])}</p></div>"""
    st.markdown(sheet, unsafe_allow_html=True)
    md = T.tear_sheet(c, a, path=os.path.join(T.OUT, "tear_sheet.md"))
    st.download_button("Download tear sheet (.md)", md, file_name=f"{c['ticker']}_tear_sheet.md")

with tab4:
    st.dataframe(pd.DataFrame({k: [v] for k, v in c.items()
                               if isinstance(v, (int, float)) and k != "synthetic"}).T.rename(columns={0: "value"})
                 .style.format("{:,.4g}"), width="stretch")
    st.dataframe(pd.DataFrame({"Assumption": list(T.assumptions()),
                               "Value": [f"{v:.2%}" for v, _ in T.assumptions().values()],
                               "Source": [s_ for _, s_ in T.assumptions().values()]}), width="stretch",
                 hide_index=True)
    st.caption("FCF growth path: " + ", ".join(f"{g:.1%}" for g in path))

buf = io.BytesIO()
valuation_workbook(c, peers, a, buf)
st.download_button("⬇ Download Excel valuation model (live formulas)", buf.getvalue(),
                   file_name=f"{c['ticker']}_valuation.xlsx", type="primary")
ui.disclaimer()
