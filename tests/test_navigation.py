"""Tests for the three-page navigation."""

import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "01_research_terminal"))

PAGES = {
    "overview": "pages/overview.py",
    "research": "pages/research.py",
    "tools": "pages/tools.py",
}

OLD_TABS = {
    "Overview", "Investment case", "Company", "DCF", "Sensitivity", "Comps",
    "Tear sheet", "Backtest", "Tier list", "Statement engine",
}


def _run_page(name):
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
    at.session_state["offline"] = True
    at.run()
    if name != "overview":
        at.switch_page(PAGES[name])
        at.run()
    return at


def test_each_page_exists_and_runs():
    for name in PAGES:
        at = _run_page(name)
        assert not at.exception, [str(e.value) for e in at.exception]


PAGE_TABS = {
    "overview": {"Overview", "Company"},
    "research": {"Investment case", "DCF", "Sensitivity", "Comps", "Tear sheet"},
    "tools": {"Backtest", "Tier list", "Statement engine"},
}


def test_each_page_shows_only_its_own_tabs():
    for name in PAGES:
        at = _run_page(name)
        assert not at.exception, [str(e.value) for e in at.exception]
        assert {t.label for t in at.tabs} == PAGE_TABS[name], (name, [t.label for t in at.tabs])


def test_each_old_tab_is_reachable_on_some_page():
    found = set()
    for name in PAGES:
        at = _run_page(name)
        assert not at.exception, [str(e.value) for e in at.exception]
        found.update(t.label for t in at.tabs)
    assert OLD_TABS.issubset(found), OLD_TABS - found


def test_picker_state_survives_page_change():
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
    at.session_state["offline"] = True
    at.session_state["stock"] = "AAPL"
    at.run()
    assert at.session_state.get("stock") == "AAPL"
    at.switch_page(PAGES["research"])
    at.run()
    assert at.session_state.get("stock") == "AAPL", "picker state lost on page change"
    at.switch_page(PAGES["tools"])
    at.run()
    assert at.session_state.get("stock") == "AAPL", "picker state lost on page change"