"""Hub for all three tools. Run from the repo root:  streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="Finance Projects", layout="wide", page_icon="📈")
pg = st.navigation({"Finance projects": [
    st.Page("01_research_terminal/app.py", title="Equity Research Terminal", icon="📈",
            url_path="research", default=True),
    st.Page("02_statement_engine/app.py", title="Statement Analysis Engine", icon="🧾", url_path="statements"),
    st.Page("03_fpa_engine/app.py", title="FP&A Forecasting Engine", icon="📊", url_path="fpa"),
]})
pg.run()
