"""Shared look for all three apps: dark terminal style from the reel (mac-window cards, mono headings)."""
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

BG, CARD, LINE, MUTED, TEXT = "#0a0b0f", "#12141a", "#23262f", "#8b93a3", "#e8ebf1"
BLUE, ORANGE, RED, GREEN, VIOLET = "#3b6cff", "#ff7a2f", "#e5484d", "#2fbf71", "#8b5cf6"

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;600;700&display=swap');
html, body, [class*="css"], .stApp {{ font-family: 'Inter', sans-serif; }}
.stApp {{ background: radial-gradient(1200px 600px at 50% -10%, #16203d 0%, {BG} 55%); }}
section[data-testid="stSidebar"] {{ background: #0d0f14; border-right: 1px solid {LINE}; }}
h1, h2, h3 {{ letter-spacing: -0.02em; }}
.mono {{ font-family: 'JetBrains Mono', monospace; }}
.hero {{ font-family:'JetBrains Mono',monospace; font-weight:700; font-size:2.1rem; line-height:1.05;
        letter-spacing:.02em; text-transform:uppercase; color:{TEXT}; margin:.2rem 0 .6rem; }}
.kicker {{ font-family:'JetBrains Mono',monospace; color:{MUTED}; font-size:.72rem; letter-spacing:.14em; text-transform:uppercase; }}
.win {{ background:{CARD}; border:1px solid {LINE}; border-radius:14px; overflow:hidden; margin-bottom:14px;
        box-shadow: 0 20px 50px rgba(0,0,0,.45); }}
.win-bar {{ display:flex; align-items:center; gap:7px; padding:9px 12px; border-bottom:1px solid {LINE}; background:#0f1116; }}
.dot {{ width:11px; height:11px; border-radius:50%; display:inline-block; }}
.win-title {{ flex:1; text-align:center; color:{MUTED}; font-size:.75rem; margin-right:40px; }}
.win-body {{ padding:14px 16px; }}
.tile {{ background:{CARD}; border:1px solid {LINE}; border-radius:12px; padding:12px 14px; height:100%; }}
.tile.red {{ background: linear-gradient(160deg, #3a1416 0%, #1a0c0d 100%); border-color:#5a2226; }}
.tile.blue {{ background: linear-gradient(160deg, #142048 0%, #0e1324 100%); border-color:#24345f; }}
.tile.green {{ background: linear-gradient(160deg, #0f2a1d 0%, #0c1712 100%); border-color:#1f4a33; }}
.tile .lab {{ color:{MUTED}; font-size:.72rem; text-transform:uppercase; letter-spacing:.08em; }}
.tile .val {{ color:{TEXT}; font-family:'JetBrains Mono',monospace; font-size:1.45rem; font-weight:600; margin-top:2px; }}
.tile .sub {{ font-size:.78rem; margin-top:2px; }}
.up {{ color:{GREEN}; }} .down {{ color:{RED}; }}
.flag {{ border-left:3px solid {RED}; background:rgba(229,72,77,.08); padding:8px 12px; border-radius:6px;
         margin:6px 0; color:#ffd7d8; font-size:.9rem; }}
.ok {{ border-left:3px solid {GREEN}; background:rgba(47,191,113,.08); padding:8px 12px; border-radius:6px; color:#c9f5dc; }}
.note {{ color:{MUTED}; font-size:.78rem; }}
.badge {{ display:inline-block; padding:2px 8px; border-radius:6px; font-size:.7rem; font-weight:600;
          background:#2a1214; color:#ff8f93; border:1px solid #5a2226; }}
.sheet h3 {{ margin:0; }}
.sheet {{ background:#f6f7f9; color:#14161b; border-radius:10px; padding:18px 20px; }}
.sheet .row {{ display:flex; gap:22px; margin:10px 0 6px; }}
.sheet .k {{ color:#6b7280; font-size:.7rem; text-transform:uppercase; }}
.sheet .v {{ font-family:'JetBrains Mono',monospace; font-weight:700; font-size:1.1rem; }}
div[data-testid="stMetric"] {{ background:{CARD}; border:1px solid {LINE}; border-radius:12px; padding:10px 14px; }}
.stTabs [data-baseweb="tab-list"] {{ gap:6px; }}
.stTabs [data-baseweb="tab"] {{ background:#0f1116; border:1px solid {LINE}; border-radius:8px; padding:6px 14px; }}
.stTabs [aria-selected="true"] {{ background:#1b2340; border-color:{BLUE}; }}
.stButton>button, .stDownloadButton>button {{ border-radius:10px; border:1px solid {LINE}; }}
.stButton>button[kind="primary"] {{ background:{BLUE}; border-color:{BLUE}; }}
</style>
"""

pio.templates["term"] = go.layout.Template(layout=go.Layout(
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="JetBrains Mono, monospace", color=TEXT, size=11),
    xaxis=dict(gridcolor="#1a1d25", zerolinecolor=LINE, linecolor=LINE),
    yaxis=dict(gridcolor="#1a1d25", zerolinecolor=LINE, linecolor=LINE),
    colorway=[BLUE, ORANGE, GREEN, VIOLET, RED, "#22c3ee"],
    legend=dict(orientation="h", y=1.08, x=0, bgcolor="rgba(0,0,0,0)"),
    margin=dict(l=10, r=10, t=36, b=10), hoverlabel=dict(bgcolor="#1b1e27", font_family="JetBrains Mono")))
pio.templates.default = "term"


def style():
    st.markdown(CSS, unsafe_allow_html=True)


def window(title, body_html=""):
    """Mac-style window card (static HTML)."""
    st.markdown(f"""<div class="win"><div class="win-bar"><span class="dot" style="background:#ff5f57"></span>
    <span class="dot" style="background:#febc2e"></span><span class="dot" style="background:#28c840"></span>
    <span class="win-title">{title}</span></div><div class="win-body">{body_html}</div></div>""",
                unsafe_allow_html=True)


def win_bar(title):
    """Just the title bar, for wrapping native Streamlit content underneath."""
    st.markdown(f"""<div class="win" style="margin-bottom:0;border-bottom:none;border-radius:14px 14px 0 0;box-shadow:none">
    <div class="win-bar" style="border-bottom:none"><span class="dot" style="background:#ff5f57"></span>
    <span class="dot" style="background:#febc2e"></span><span class="dot" style="background:#28c840"></span>
    <span class="win-title">{title}</span></div></div>""", unsafe_allow_html=True)


def tile(label, value, sub="", kind=""):
    st.markdown(f'<div class="tile {kind}"><div class="lab">{label}</div><div class="val">{value}</div>'
                f'<div class="sub">{sub}</div></div>', unsafe_allow_html=True)


def hero(kicker, title):
    st.markdown(f'<div class="kicker">{kicker}</div><div class="hero">{title}</div>', unsafe_allow_html=True)


def fmt_big(x):
    a = abs(x)
    for d, s in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= d:
            return f"{x / d:,.2f}{s}"
    return f"{x:,.0f}"


def disclaimer():
    st.markdown('<p class="note" style="margin-top:2rem">Educational, not investment advice. '
                'Synthetic data is labelled; never put synthetic numbers on a resume.</p>', unsafe_allow_html=True)
