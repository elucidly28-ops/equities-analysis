"""Tests for the wide random run (backtest.run_big_test) and its cache.

These tests use small fake panels and fake judges, so they need no network.
"""

import json
import os
import sys
import time

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "01_research_terminal"))

import backtest as BT  # noqa: E402


def _fake_panel():
    n = 5800  # business days 2004-01-01 .. ~2026, covers every trial date
    idx = pd.bdate_range("2004-01-01", periods=n)
    base = {
        "AAPL": [100.0] * n,
        "JPM": [50.0] * n,
        "SPY": [200.0] * n,
        "^GSPC": [250.0] * n,
        "RSP": [100.0] * n, "IWM": [100.0] * n, "HYG": [100.0] * n,
        "LQD": [100.0] * n, "XLY": [100.0] * n, "XLP": [100.0] * n,
        "TLT": [100.0] * n, "^TNX": [3.0] * n, "^IRX": [2.0] * n,
    }
    vary = pd.DataFrame(base, index=idx).astype(float)
    vary["AAPL"] = [100.0 + i * 0.02 for i in range(n)]   # rises slowly
    vary["JPM"] = [50.0 - i * 0.002 for i in range(n)]    # falls slowly
    vary["^GSPC"] = [250.0 + i * 0.01 for i in range(n)]
    return vary


def _det(ticker, call_name, price):
    return {
        "ticker": ticker, "name": f"{ticker} Co",
        "call": call_name, "sector": "Technology" if ticker == "AAPL" else "Financial Services",
        "sector_class": "Neutral", "size": "Large", "gate": "", "overruled": False,
        "score": 3 if call_name == "Long" else -3, "price_2018": float(price),
        "market_regime": "good", "market": {"regime": "good"},
        "horizon": {"horizon": "Long-term"},
    }


def _patches(monkeypatch):
    panel = _fake_panel()
    monkeypatch.setattr(BT, "price_panel", lambda tickers, start="1999-01-01": panel)
    monkeypatch.setattr(BT, "fundamentals", lambda tk, as_of="": {})
    monkeypatch.setattr(BT, "pick_tickers", lambda seed, n: (["AAPL", "JPM"], ["SPY"]))
    monkeypatch.setattr(BT, "_rf_at", lambda call_date: 0.03)

    def fake_decide(ticker, price, bench, fund, rf, breadth=None):
        call_name = "Long" if ticker == "AAPL" else "Short"
        return _det(ticker, call_name, float(price.iloc[-1]))

    def fake_decide_etf(ticker, price, bench, breadth=None):
        return _det(ticker, "Long", float(price.iloc[-1]))

    monkeypatch.setattr(BT, "decide", fake_decide)
    monkeypatch.setattr(BT, "decide_etf", fake_decide_etf)
    return panel


def test_big_run_trials_deterministic_and_spread():
    a = BT.big_run_trials(n_trials=30)
    b = BT.big_run_trials(n_trials=30)
    assert a == b
    assert len(a) == 30
    assert [s["trial"] for s in a] == list(range(1, 31))
    assert len({s["seed"] for s in a}) == 30
    for s in a:
        y = int(s["call_date"][:4])
        assert 2005 <= y <= 2025
        assert 1 <= int(s["call_date"][5:7]) <= 12
        assert 1 <= int(s["call_date"][8:10]) <= 28
        assert s["check_on"] == "today" or s["check_on"] > s["call_date"]


def test_run_big_test_shape(monkeypatch):
    _patches(monkeypatch)
    panel = _fake_panel()
    res = BT.run_big_test(n_trials=2, breadth_panel=panel)
    s, df = res["summary"], res["table"]
    assert s["kind"] == "big_random"
    assert s["n_trials"] == 2
    assert s["pool_size"] == len(BT.UNIVERSE) + len(BT.ETF_UNIVERSE)
    assert s["names_scored"] == len(df)
    assert len(df) == 6  # 2 trials x (AAPL, JPM, SPY)
    assert s["longs"] == 4 and s["shorts"] == 2
    std_cols = ["Ticker", "Company", "Type", "Call", "Market", "Sector", "Score",
                "Price then", "Price at check", "Stock return", "Our return",
                "vs S&P 500", "S&P 500", "Result"]
    assert list(df.columns)[:14] == std_cols
    assert {"Trial", "Call date", "Check date"} <= set(df.columns)
    assert [r["group"] for r in s["sharpe"]] == ["All calls", "Long calls", "Short calls"]
    assert s["random_test"]["n"] == 6
    assert s["random_test"]["runs"] == 1000
    assert s["cleaned"]["n"] == 6 and s["cleaned"]["n_outliers_removed"] == 0
    assert set(s["by_regime"]) == {"good", "bad", "mixed", "unknown"}
    assert s["by_regime"]["good"]["n"] == 6
    assert s["equity"]["strategy"], "strategy points must not be empty"
    # Summed sleeves: each call adds 1,000 dollars to both lines on its
    # call date. The first shown point is the end of the first week
    # (weekly resample), so it sits near 1,000 per started call rather
    # than exactly on it. Both lines start at the same value (matched).
    assert s["equity"]["spy"] and s["equity"]["spy"][0][1] >= 1000.0
    assert s["equity"]["strategy"][0][1] == pytest.approx(s["equity"]["spy"][0][1], rel=0.15)
    assert "AAPL" in s["equity"]["per_ticker"]
    assert s["equity"]["per_ticker"]["AAPL"][0][1] == pytest.approx(1000.0, rel=0.02)


def test_big_cache_roundtrip(tmp_path, monkeypatch):
    panel = _fake_panel()
    _patches(monkeypatch)
    res = BT.run_big_test(n_trials=1, breadth_panel=panel)
    cache_file = tmp_path / "big_backtest_cache.json"
    monkeypatch.setattr(BT, "big_cache_path", lambda: cache_file)
    BT.save_big_cache(res)
    assert cache_file.exists()
    payload = json.loads(cache_file.read_text(encoding="utf-8"))
    assert payload["version"] == BT.BIG_CACHE_VERSION
    data = BT.load_big_cache()
    assert data is not None
    out = BT.unpack_big_cache(data)
    assert list(out["table"].columns) == BT.BIG_TABLE_COLS
    assert len(out["table"]) == len(res["table"])
    assert out["summary"]["kind"] == "big_random"
    assert out["summary"]["names_scored"] == len(out["table"])
    assert out["table"].iloc[0]["Ticker"] == res["table"].iloc[0]["Ticker"]
    # corrupt file -> None
    cache_file.write_text("{not json", encoding="utf-8")
    assert BT.load_big_cache() is None
    # version mismatch -> None
    cache_file.write_text(json.dumps({"version": 999, "result": {}}), encoding="utf-8")
    assert BT.load_big_cache() is None


def test_saved_big_cache_in_repo_loads(tmp_path, monkeypatch):
    # The saved copy in the repo must load, so a fresh cloud build shows the
    # last big test at once. No newer run exists on that first load.
    seed = BT.big_cache_seed_path()
    assert seed.exists(), "data/big_backtest_cache.json must be in the repo"
    monkeypatch.setattr(BT, "big_cache_path", lambda: tmp_path / "none.json")
    data = BT.load_big_cache()
    assert data is not None
    out = BT.unpack_big_cache(data)
    assert list(out["table"].columns) == BT.BIG_TABLE_COLS
    assert len(out["table"]) > 0
    assert out["summary"].get("kind") == "big_random"


def test_big_cache_missing_files(tmp_path, monkeypatch):
    # No saved run and no copy in the repo: the page still works (None).
    monkeypatch.setattr(BT, "big_cache_path", lambda: tmp_path / "none.json")
    monkeypatch.setattr(BT, "big_cache_seed_path", lambda: tmp_path / "seed.json")
    assert BT.load_big_cache() is None


def test_start_big_job_completes(monkeypatch):
    def fake_run(progress=None, n_trials=30, seed_base=910000, breadth_panel=None):
        return {"table": pd.DataFrame(columns=BT.BIG_TABLE_COLS),
                "summary": {"kind": "big_random", "n_trials": n_trials}}

    monkeypatch.setattr(BT, "run_big_test", fake_run)
    monkeypatch.setattr(BT, "save_big_cache", lambda result: None)
    job_id = BT.start_big_job(n_trials=1)
    deadline = time.time() + 10
    state = {}
    while time.time() < deadline:
        state = BT.big_job(job_id)
        if state.get("status") in ("done", "error"):
            break
        time.sleep(0.05)
    assert state.get("status") == "done"
    assert state["result"]["summary"]["kind"] == "big_random"
    BT.drop_job(job_id)


def test_big_equity_holds_each_call_to_panel_end(monkeypatch):
    idx = pd.date_range("2020-01-01", periods=11, freq="D")
    panel = pd.DataFrame({
        "AAA": [100.0 + 10.0 * i for i in range(11)],   # ends at 200
        "BBB": [100.0 - 5.0 * i for i in range(11)],    # ends at 50
        "^GSPC": [100.0] * 11,
    }, index=idx)
    monkeypatch.setattr(BT, "price_panel", lambda tickers, start="1999-01-01": panel)
    df = pd.DataFrame({
        "Ticker": ["AAA", "BBB"],
        "Call": ["Long", "Short"],
        "Call date": ["2020-01-02", "2020-01-03"],
        "Check date": ["2020-01-04", "2020-01-05"],
        # Entry = panel price on the call date (AAA 110, BBB 85).
        "Price then": [110.0, 85.0],
    })
    eq = BT._big_equity(df)
    strat = dict(eq["strategy"])
    spy = dict(eq["spy"])
    # First call starts 2020-01-02: one 1,000-dollar sleeve.
    assert strat["2020-01-02"] == pytest.approx(1000.0)
    assert spy["2020-01-02"] == pytest.approx(1000.0)
    # Held to the END (2020-01-11), not sold at the check date. SUM model:
    # AAA Long 1000*200/110 (entry = panel price on Jan 2),
    # BBB Short 1000*(2 - 50/90) (entry = panel price on Jan 3 = 90).
    expected = 1000.0 * (200.0 / 110.0) + 1000.0 * (2.0 - 50.0 / 90.0)
    assert strat["2020-01-11"] == pytest.approx(expected)
    # Matched SPY: 1,000 dollars per call in ^GSPC (flat at 100), so both
    # sleeves stay at 1,000 and the line ends at 2,000.
    assert spy["2020-01-11"] == pytest.approx(2000.0)
    # Value keeps moving after the check dates.
    assert strat["2020-01-11"] > strat["2020-01-06"] > strat["2020-01-04"]
