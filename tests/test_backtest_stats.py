"""Tests for the backtest risk numbers (backtest.performance_stats).

These returns are per-call results at one date. They are not a time series,
so the ratio names say "like" (sharpe_like, sortino_like).
"""

import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "01_research_terminal"))

import backtest as BT  # noqa: E402

EXPECTED_KEYS = {
    "n", "win_rate", "avg_return", "median_return", "best", "worst",
    "sharpe_like", "note", "profit_factor", "expectancy", "downside_dev",
    "sortino_like", "max_loss", "mean_excess_vs_sp",
}


def test_performance_stats_known_list():
    s = BT.performance_stats([0.10, -0.05, 0.20, -0.10])
    assert set(s) == EXPECTED_KEYS
    assert s["n"] == 4
    assert s["win_rate"] == pytest.approx(0.5)
    assert s["avg_return"] == pytest.approx(0.0375)
    assert s["expectancy"] == pytest.approx(0.0375)
    assert s["profit_factor"] == pytest.approx(2.0)  # 0.30 / 0.15
    assert s["median_return"] == pytest.approx(0.025)
    assert s["best"] == pytest.approx(0.20)
    assert s["worst"] == pytest.approx(-0.10)
    assert s["max_loss"] == pytest.approx(-0.10)
    assert s["downside_dev"] == pytest.approx(0.025)  # std of [-0.05, -0.10]
    assert s["sortino_like"] == pytest.approx(0.0375 / 0.025)
    assert s["sharpe_like"] is not None and s["sharpe_like"] > 0
    assert "not an annual Sharpe" in s["note"]


def test_all_wins_has_no_profit_factor_or_downside():
    s = BT.performance_stats([0.10, 0.20, 0.30])
    assert s["n"] == 3
    assert s["win_rate"] == pytest.approx(1.0)
    assert s["profit_factor"] is None
    assert s["downside_dev"] is None
    assert s["sortino_like"] is None
    assert s["max_loss"] == pytest.approx(0.10)


def test_empty_returns_never_raise():
    for empty in ([], None, pd.Series([], dtype=float)):
        s = BT.performance_stats(empty)
        assert set(s) == EXPECTED_KEYS
        assert s["n"] == 0
        for key in EXPECTED_KEYS - {"n", "note"}:
            assert s[key] is None


def test_single_return_has_no_spread_ratios():
    s = BT.performance_stats([0.05])
    assert s["n"] == 1
    assert s["avg_return"] == pytest.approx(0.05)
    assert s["sharpe_like"] is None
    assert s["profit_factor"] is None  # no losing returns


def test_group_stats_splits_long_and_short():
    df = pd.DataFrame({
        "Call": ["Long", "Long", "Short", "Short"],
        "Our return": [0.10, -0.05, 0.20, -0.10],
        "S&P 500": [0.02, 0.02, 0.02, 0.02],
    })
    g = BT.group_stats(df)
    assert set(g) == {"all", "Long", "Short"}
    assert g["all"]["n"] == 4
    assert g["all"]["avg_return"] == pytest.approx(0.0375)
    assert g["all"]["profit_factor"] == pytest.approx(2.0)
    assert g["all"]["mean_excess_vs_sp"] == pytest.approx(0.0375 - 0.02)
    assert g["Long"]["n"] == 2
    assert g["Long"]["avg_return"] == pytest.approx(0.025)
    assert g["Long"]["win_rate"] == pytest.approx(0.5)
    assert g["Short"]["n"] == 2
    assert g["Short"]["avg_return"] == pytest.approx(0.05)
    assert g["Short"]["profit_factor"] == pytest.approx(2.0)


def test_group_stats_handles_empty_and_missing_groups():
    empty_df = pd.DataFrame(columns=["Call", "Our return", "S&P 500", "Result"])
    g = BT.group_stats(empty_df)
    for group in ("all", "Long", "Short"):
        assert g[group]["n"] == 0
        assert g[group]["profit_factor"] is None
    assert BT.group_stats(None)["all"]["n"] == 0

    only_long = pd.DataFrame({"Call": ["Long"], "Our return": [0.10]})
    g2 = BT.group_stats(only_long)
    assert g2["Long"]["n"] == 1
    assert g2["Short"]["n"] == 0
    assert g2["Short"]["avg_return"] is None


# ---- New helpers: risk_stats, sharpe_table, random test, equity curves ----

def test_risk_stats_known_list():
    s = BT.risk_stats([0.10, -0.05, 0.20, -0.10])
    assert set(s) == {"n", "mean_return", "std_return", "sharpe", "sortino",
                       "downside_dev", "max_drawdown"}
    assert s["n"] == 4
    assert s["mean_return"] == pytest.approx(0.0375)
    # CFA-style downside dev over ALL calls: sqrt(mean(min(r,0)^2))
    expected_down = ((0.05 ** 2 + 0.10 ** 2) / 4) ** 0.5
    assert s["downside_dev"] == pytest.approx(expected_down)
    assert s["sortino"] == pytest.approx(0.0375 / expected_down)
    # equity: 1 -> 1.1 -> 1.045 -> 1.254 -> 1.1286; worst fall -10%
    assert s["max_drawdown"] == pytest.approx(-0.10)
    assert s["sharpe"] is not None and s["sharpe"] > 0


def test_risk_stats_empty_and_single():
    assert BT.risk_stats([]) == {"n": 0, "mean_return": None, "std_return": None,
                                  "sharpe": None, "sortino": None,
                                  "downside_dev": None, "max_drawdown": None}
    one = BT.risk_stats([0.10])
    assert one["n"] == 1
    assert one["sharpe"] is None  # no spread with one call
    assert one["sortino"] is None  # no downside


def test_sharpe_table_groups_and_per_ticker():
    df = pd.DataFrame({
        "Ticker": ["AAA", "AAA", "AAA", "BBB"],
        "Call": ["Long", "Long", "Short", "Long"],
        "Our return": [0.10, 0.20, -0.05, 0.30],
    })
    rows = BT.sharpe_table(df)
    assert [r["group"] for r in rows] == ["All calls", "Long calls", "Short calls", "AAA"]
    assert rows[0]["n"] == 4
    assert rows[1]["n"] == 3
    assert rows[3]["n"] == 3  # AAA has 3 calls, BBB has 1 (below min_calls=3)


def test_random_calls_test_deterministic_and_verdicts():
    our = [0.10] * 20
    stock = [0.10] * 20
    calls = ["Long"] * 20
    a = BT.random_calls_test(our, stock, calls, n_runs=1000, seed=7)
    b = BT.random_calls_test(our, stock, calls, n_runs=1000, seed=7)
    assert a == b  # deterministic for fixed seed
    assert a["real_mean"] == pytest.approx(0.10)
    assert a["verdict"] == "skill"
    assert a["p_value"] is not None and a["p_value"] < 0.05
    assert a["p5"] <= a["median"] <= a["p95"]

    bad = BT.random_calls_test([-0.10] * 20, stock, calls, n_runs=1000, seed=7)
    assert bad["verdict"] == "luck"
    assert bad["share_beating"] is not None and bad["share_beating"] > 0.20


def test_random_calls_test_empty_is_safe():
    r = BT.random_calls_test([], [], [])
    assert r["n"] == 0
    assert r["verdict"] == "unclear"
    assert r["real_mean"] is None


def test_equity_curves_tiny_panel():
    idx = pd.bdate_range("2020-01-01", periods=6)  # Jan 1,2,3,6,7,8
    panel = pd.DataFrame({
        "AAA": [100.0, 110.0, 121.0, 110.0, 132.0, 145.2],
        "BBB": [50.0, 55.0, 60.0, 55.0, 44.0, 40.0],
        "^GSPC": [10.0, 11.0, 12.0, 11.0, 13.0, 14.3],
    }, index=idx)
    df = pd.DataFrame({
        "Ticker": ["AAA", "BBB"],
        "Call": ["Long", "Short"],
        "Our return": [0.452, 0.20],
        "Price then": [100.0, 50.0],
    })
    eq = BT.equity_curves(panel, df, call_date="2020-01-03")
    # (a) start is the last panel date on/before the call date.
    assert eq["start"] == pd.Timestamp("2020-01-03")
    # (b) per-ticker series start at the call date with exactly 1000.
    aaa = eq["per_ticker"]["AAA"]
    assert aaa.index[0] == pd.Timestamp("2020-01-03")
    assert float(aaa.iloc[0]) == pytest.approx(1000.0)
    # (c) SPY is matched: 1,000 dollars per call in ^GSPC on the same
    # call date, so 2 sleeves start at 2,000 and end at 2 * 1000*14.3/12.
    assert eq["spy"].index[0] == pd.Timestamp("2020-01-03")
    assert float(eq["spy"].iloc[0]) == pytest.approx(2000.0)
    assert float(eq["spy"].iloc[-1]) == pytest.approx(2 * 1000 * 14.3 / 12)
    # (d) strategy is the SUM of sleeves: AAA Long 1000*145.2/121 = 1200,
    # BBB Short 1000*(2 - 40/60) = 1333.333; starts at 2,000 (2 x 1,000).
    strat = eq["strategy"]
    assert strat.index[0] == pd.Timestamp("2020-01-03")
    assert float(strat.iloc[0]) == pytest.approx(2000.0)
    assert float(strat.iloc[-1]) == pytest.approx(1200.0 + 1000 * (2 - 40 / 60))
    # (e) the strategy path moves: it is not flat at its final value.
    assert len({round(float(v), 6) for v in strat}) > 1
    assert float(strat.iloc[1]) != pytest.approx(float(strat.iloc[-1]))
    # (f) legacy call_date=None starts at the first panel date; both
    # sleeves start there, so the strategy starts at 2,000.
    legacy = BT.equity_curves(panel, df)
    assert legacy["start"] == pd.Timestamp("2020-01-01")
    assert float(legacy["strategy"].iloc[0]) == pytest.approx(2000.0)
    assert float(legacy["spy"].iloc[0]) == pytest.approx(2000.0)
