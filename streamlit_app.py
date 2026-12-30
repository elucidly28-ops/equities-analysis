"""Entry point for Streamlit Community Cloud and local runs.

Uses Streamlit's own multi-page navigation so each page is a real page
with its own URL.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for _p in (str(ROOT / "01_research_terminal"), str(ROOT / "02_statement_engine")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import streamlit as st

st.set_page_config(page_title="Equity Research Terminal", layout="wide", page_icon="📈")

pages = [
    st.Page(str(ROOT / "pages" / "overview.py"), title="Overview", icon="📈", default=True),
    st.Page(str(ROOT / "pages" / "research.py"), title="Research", icon="🔬"),
    st.Page(str(ROOT / "pages" / "tools.py"), title="Tools", icon="🧰"),
]
pg = st.navigation(pages)
pg.run()