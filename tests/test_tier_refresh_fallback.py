"""Tier list refresh fallback (app.refresh_tier_data).

The live refresh must never crash the page: when Yahoo returns too little
usable data it falls back to the last saved snapshot, keeps that snapshot's
timestamp, and reports refreshed_at as null.
"""
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "01_research_terminal"))

import app  # noqa: E402


SAVED = {
    "generated_at": "2026-12-20T00:00:00+00:00",
    "count": 432,
    "rows": [{"ticker": "KO", "tier": "A"}],
}


def _install(fake_fetch_all, saved=None):
    """Point the Yahoo and saved-snapshot calls at stubs."""
    br = types.ModuleType("build_rankings")
    br.fetch_all = fake_fetch_all
    br._jsonable = lambda x: x
    sys.modules["build_rankings"] = br
    if saved is None:
        app.RK.load_saved = lambda path=None: {}
    else:
        app.RK.load_saved = lambda path=None: (saved if saved is not False else {})
    app.st.cache_data.clear()


@pytest.fixture(autouse=True)
def _clean_cache():
    app.st.cache_data.clear()
    yield
    app.st.cache_data.clear()


def test_live_refresh_succeeds_with_300_rows_replaces_snapshot():
    _install(lambda tickers: ([{"ticker": f"T{i}"} for i in range(300)], []), saved=SAVED)
    res = app.refresh_tier_data(101, force=False)
    assert res["used_fallback"] is False
    assert res["updated"] == 300
    assert res["refreshed_at"] is not None
    assert res["error"] is None
    assert res["data"]["count"] == 300
    assert res["data"]["generated_at"] != SAVED["generated_at"]


def test_live_refresh_with_zero_rows_falls_back():
    _install(lambda tickers: ([], list(tickers)), saved=SAVED)
    res = app.refresh_tier_data(102, force=False)
    assert res["used_fallback"] is True
    assert res["refreshed_at"] is None
    assert res["data"]["generated_at"] == SAVED["generated_at"]
    assert len(res["data"]["rows"]) == 1
    assert "0 usable rows" in (res["error"] or "")


def test_live_refresh_with_250_rows_still_falls_back():
    _install(lambda tickers: ([{"ticker": f"T{i}"} for i in range(250)], []), saved=SAVED)
    res = app.refresh_tier_data(103, force=False)
    assert res["used_fallback"] is True
    assert res["refreshed_at"] is None
    assert "250 usable rows" in (res["error"] or "")


def test_no_saved_snapshot_and_failed_refresh_is_clear_not_crash():
    _install(lambda tickers: ([], list(tickers)), saved=None)
    res = app.refresh_tier_data(104, force=False)
    assert res["used_fallback"] is True
    assert res["refreshed_at"] is None
    assert res["data"] == {}
    assert res["error"] is not None


def test_force_flag_path_does_not_crash():
    _install(lambda tickers: ([{"ticker": f"T{i}"} for i in range(320)], []), saved=SAVED)
    res = app.refresh_tier_data(105, force=True)
    assert res["used_fallback"] is False
    assert res["updated"] == 320
    assert res["refreshed_at"] is not None


def test_import_failure_falls_back():
    # Remove build_rankings so the import inside refresh_tier_data fails.
    sys.modules.pop("build_rankings", None)
    # Make the import fail by inserting a broken module.
    broken = types.ModuleType("build_rankings")
    def _boom(*a, **k):
        raise RuntimeError("boom")
    broken.fetch_all = _boom
    # Force the import to raise by replacing __import__? Instead patch sys.modules
    # with a module whose attribute access raises on import-time usage.
    class _Broken(types.ModuleType):
        def __getattr__(self, name):
            raise RuntimeError("import failed")
    sys.modules["build_rankings"] = _Broken("build_rankings")
    app.RK.load_saved = lambda path=None: SAVED
    app.st.cache_data.clear()
    res = app.refresh_tier_data(106, force=False)
    assert res["used_fallback"] is True
    assert res["refreshed_at"] is None
    assert "import failed" in (res["error"] or "")
    # restore
    sys.modules.pop("build_rankings", None)