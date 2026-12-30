"""Regression tests for bad search input in the Streamlit app."""
from __future__ import annotations

import pickle
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "01_research_terminal"))
sys.path.insert(0, str(ROOT / "02_statement_engine"))

from streamlit.testing.v1 import AppTest  # noqa: E402

SNAP_DIR = Path("/tmp/company_snaps")


def _stubs(monkeypatch):
    import terminal as T
    import thesis as TH
    import congress as CG
    import yf_loader as YF

    monkeypatch.setattr(T, "search_companies", lambda q: [], raising=False)
    monkeypatch.setattr(
        T, "fetch_live",
        lambda t: (_ for _ in ()).throw(ValueError("delisted or no data")),
        raising=False,
    )
    monkeypatch.setattr(T, "related_tickers", lambda *a, **k: [], raising=False)
    monkeypatch.setattr(
        T, "live_peers", lambda *a, **k: __import__("pandas").DataFrame(),
        raising=False,
    )
    monkeypatch.setattr(T, "wiki_summary", lambda *a, **k: "", raising=False)
    monkeypatch.setattr(T, "investor_page", lambda *a, **k: {}, raising=False)
    monkeypatch.setattr(T, "investor_materials", lambda *a, **k: {}, raising=False)
    monkeypatch.setattr(TH, "google_news", lambda *a, **k: [], raising=False)
    monkeypatch.setattr(
        TH, "macro_news", lambda *a, **k: {"macro": [], "sector": []}, raising=False
    )
    monkeypatch.setattr(TH, "market_context", lambda *a, **k: {}, raising=False)
    monkeypatch.setattr(CG, "fetch_congress_rows", lambda *a, **k: [], raising=False)
    monkeypatch.setattr(
        CG, "contracts_for_company",
        lambda *a, **k: {"ok": False, "error": "none"}, raising=False,
    )
    monkeypatch.setattr(
        YF, "from_yfinance",
        lambda t: (_ for _ in ()).throw(
            ValueError("Yahoo Finance returned no statements")
        ),
        raising=False,
    )


def _run(monkeypatch, session=None):
    _stubs(monkeypatch)
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=20)
    if session:
        for key, value in session.items():
            at.session_state[key] = value
    at.run()
    return at


def _assert_clear(at):
    assert not at.exception, [str(e.value) for e in at.exception]
    assert (
        at.error or at.warning or at.info
    ), "expected a clear message, got none"


def test_empty_search_does_not_crash(monkeypatch):
    at = _run(monkeypatch, {"stock": ""})
    _assert_clear(at)


def test_one_character_search_does_not_crash(monkeypatch):
    at = _run(monkeypatch, {"stock": "a"})
    _assert_clear(at)


def test_lowercase_ticker_does_not_crash(monkeypatch):
    at = _run(monkeypatch, {"stock": "ko"})
    _assert_clear(at)


def test_ticker_with_a_space_does_not_crash(monkeypatch):
    at = _run(monkeypatch, {"stock": "AA PL"})
    _assert_clear(at)


def test_unknown_ticker_does_not_crash(monkeypatch):
    at = _run(monkeypatch, {"stock": "ZZZZZZZZ"})
    _assert_clear(at)


def test_very_long_string_does_not_crash(monkeypatch):
    at = _run(monkeypatch, {"stock": "thisisaverylongstringthatshouldnotmatchanything1234567890"})
    _assert_clear(at)


def test_same_company_opened_twice_does_not_crash(monkeypatch):
    at1 = _run(monkeypatch, {"stock": "AAPL"})
    _assert_clear(at1)
    at2 = _run(monkeypatch, {"stock": "AAPL"})
    _assert_clear(at2)


def test_database_ticker_with_dash_loads(monkeypatch):
    import terminal as T
    import thesis as TH
    import congress as CG
    import yf_loader as YF

    if not (SNAP_DIR / "BRK-B.pkl").exists():
        pytest.skip("company snapshot BRK-B.pkl is not present in this environment")
    with open(SNAP_DIR / "BRK-B.pkl", "rb") as fh:
        snap = pickle.load(fh)
    monkeypatch.setattr(T, "search_companies", lambda q: [
        {
            "symbol": "BRK-B",
            "name": (snap.get("live") or {}).get("name") or "BRK-B",
            "exchange": "NYSE",
            "kind": "stock",
            "sector": "",
            "industry": "",
        }
    ], raising=False)
    monkeypatch.setattr(T, "fetch_live", lambda t: snap["live"], raising=False)
    monkeypatch.setattr(T, "related_tickers", lambda *a, **k: [], raising=False)
    monkeypatch.setattr(T, "live_peers", lambda *a, **k: __import__("pandas").DataFrame(), raising=False)
    monkeypatch.setattr(T, "wiki_summary", lambda *a, **k: "", raising=False)
    monkeypatch.setattr(T, "investor_page", lambda *a, **k: {}, raising=False)
    monkeypatch.setattr(T, "investor_materials", lambda *a, **k: {}, raising=False)
    monkeypatch.setattr(TH, "google_news", lambda *a, **k: [], raising=False)
    monkeypatch.setattr(TH, "macro_news", lambda *a, **k: {"macro": [], "sector": []}, raising=False)
    monkeypatch.setattr(TH, "market_context", lambda *a, **k: {}, raising=False)
    monkeypatch.setattr(CG, "fetch_congress_rows", lambda *a, **k: [], raising=False)
    monkeypatch.setattr(CG, "contracts_for_company", lambda *a, **k: {"ok": False, "error": "none"}, raising=False)
    monkeypatch.setattr(YF, "from_yfinance", lambda t: snap["statements"].copy(), raising=False)

    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=30)
    at.session_state["stock"] = "BRK-B"
    at.session_state["se_source"] = "Yahoo Finance ticker"
    at.session_state["se_ticker_in"] = "BRK-B"
    at.session_state["se_ticker_btn"] = True
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert len(at.tabs) == 10
