"""Tests for the full analyst-consensus reader in terminal.py.

Fake tickers only. No network. The reader must never raise: a full fake
parses every field, an empty fake gives Nones, and a raising fake still
gives the empty shape.
"""

import numpy as np
import pandas as pd

import terminal as T


EMPTY = {
    "targets": {"current": None, "low": None, "high": None, "mean": None, "median": None},
    "recs": {"strong_buy": None, "buy": None, "hold": None, "sell": None,
             "strong_sell": None, "total": None, "period": ""},
    "eps_trend": {"growth": None, "analysts": None, "end_date": ""},
    "growth_est": {"stock_trend": None, "earnings": None, "revenue": None, "growth": None},
    "last_earnings": {"estimate": None, "actual": None, "surprise_pct": None},
    "recent_upgrades": None,
    "recent_downgrades": None,
}


class FullTicker:
    analyst_price_targets = {"current": 100.0, "low": 80.0, "high": 150.0,
                             "mean": 125.5, "median": 130.0}
    recommendations = pd.DataFrame(
        {"strongBuy": [5], "buy": [10], "hold": [3], "sell": [1], "strongSell": [0]},
        index=["0m"],
    )
    eps_trend = pd.DataFrame(
        {"growth": [0.02, 0.11], "analystCount": [20, 18],
         "endDate": [pd.Timestamp("2026-09-30"), pd.Timestamp("2026-12-31")]},
        index=["0q", "0y"],
    )
    growth_estimates = pd.DataFrame(
        {"growth": [0.05, 0.12, 0.08, 0.10]},
        index=["Stock Trend", "Earnings", "Revenue", "Growth"],
    )
    earnings_history = pd.DataFrame(
        {"epsEstimate": [1.20, 1.30], "epsActual": [1.10, 1.43],
         "surprisePercent": [-8.3, 10.0]},
        index=[pd.Timestamp("2026-06-30"), pd.Timestamp("2026-09-30")],
    )
    upgrades_downgrades = pd.DataFrame(
        {"Action": ["up", "main", "down", "up", "reiterate", "down"]}
    )  # last 5 rows: main, down, up, reiterate, down -> 1 up, 2 down


class EmptyTicker:
    analyst_price_targets = {}
    recommendations = pd.DataFrame()
    eps_trend = pd.DataFrame()
    growth_estimates = pd.DataFrame()
    earnings_history = pd.DataFrame()
    upgrades_downgrades = pd.DataFrame()


class NoneTicker:
    analyst_price_targets = None
    recommendations = None
    eps_trend = None
    growth_estimates = None
    earnings_history = None
    upgrades_downgrades = None


class RaisingTicker:
    @property
    def analyst_price_targets(self):
        raise RuntimeError("boom")

    @property
    def recommendations(self):
        raise RuntimeError("boom")

    @property
    def eps_trend(self):
        raise RuntimeError("boom")

    @property
    def growth_estimates(self):
        raise RuntimeError("boom")

    @property
    def earnings_history(self):
        raise RuntimeError("boom")

    @property
    def upgrades_downgrades(self):
        raise RuntimeError("boom")


def test_full_fake_parses_every_field():
    out = T.analyst_consensus(FullTicker())

    assert out["targets"] == {"current": 100.0, "low": 80.0, "high": 150.0,
                              "mean": 125.5, "median": 130.0}
    assert out["recs"] == {"strong_buy": 5.0, "buy": 10.0, "hold": 3.0, "sell": 1.0,
                           "strong_sell": 0.0, "total": 19, "period": "0m"}
    # 0y row wins over the first row.
    assert out["eps_trend"]["growth"] == 0.11
    assert out["eps_trend"]["analysts"] == 18
    assert out["eps_trend"]["end_date"] == "2026-12-31 00:00:00"
    assert out["growth_est"] == {"stock_trend": 0.05, "earnings": 0.12,
                                 "revenue": 0.08, "growth": 0.10}
    # Newest quarter by index.
    assert out["last_earnings"] == {"estimate": 1.30, "actual": 1.43, "surprise_pct": 10.0}
    assert out["recent_upgrades"] == 1
    assert out["recent_downgrades"] == 2


def test_empty_fake_gives_empty_shape_without_raising():
    assert T.analyst_consensus(EmptyTicker()) == EMPTY


def test_none_fake_gives_empty_shape_without_raising():
    assert T.analyst_consensus(NoneTicker()) == EMPTY


def test_raising_fake_gives_empty_shape_without_raising():
    assert T.analyst_consensus(RaisingTicker()) == EMPTY


def test_bare_object_with_no_attributes_gives_empty_shape():
    assert T.analyst_consensus(object()) == EMPTY


def test_one_bad_part_does_not_break_the_rest():
    class MixedTicker(FullTicker):
        recommendations = "not a frame"

    out = T.analyst_consensus(MixedTicker())
    assert out["recs"] == EMPTY["recs"]
    assert out["targets"]["mean"] == 125.5
    assert out["growth_est"]["earnings"] == 0.12


def test_nan_values_become_none():
    class NanTicker:
        analyst_price_targets = {"current": np.nan, "low": 50.0}
        recommendations = pd.DataFrame(
            {"strongBuy": [np.nan], "buy": [2]}, index=["0m"])

    out = T.analyst_consensus(NanTicker())
    assert out["targets"]["current"] is None
    assert out["targets"]["low"] == 50.0
    assert out["recs"]["strong_buy"] is None
    assert out["recs"]["buy"] == 2.0
    assert out["recs"]["total"] == 2


def test_eps_trend_falls_back_to_first_row_without_0y():
    class NoYearTicker:
        eps_trend = pd.DataFrame(
            {"growth": [0.03], "analystCount": [7],
             "endDate": [pd.Timestamp("2026-09-30")]},
            index=["0q"],
        )

    out = T.analyst_consensus(NoYearTicker())
    assert out["eps_trend"] == {"growth": 0.03, "analysts": 7,
                                "end_date": "2026-09-30 00:00:00"}


def test_synthetic_company_has_empty_consensus_shape():
    c = T.synthetic_company()
    assert c["consensus"] == EMPTY
    # The old analyst dict is unchanged.
    assert c["analyst"]["target_mean"] == 120.0
    assert c["analyst"]["count"] == 12
