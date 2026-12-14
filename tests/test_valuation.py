"""Tests for the Project 1 valuation engine. Run: pytest"""

import numpy as np
import pandas as pd
import pytest

from valuation import (
    capm,
    comps_table,
    dcf,
    implied_price_from_comps,
    key_ratios,
    project_fcf,
    sensitivity,
    wacc,
)


def test_capm():
    assert capm(0.04, 1.2, 0.05) == pytest.approx(0.04 + 1.2 * 0.05)


def test_wacc_weights_sum_to_one():
    w = wacc(mkt_cap=600.0, debt=400.0, cost_equity=0.10, cost_debt=0.05, tax=0.20)
    assert w == pytest.approx(0.6 * 0.10 + 0.4 * 0.05 * 0.8)


def test_project_fcf():
    out = project_fcf(100.0, [0.10, 0.10])
    assert list(out) == pytest.approx([110.0, 121.0])


def test_dcf_matches_hand_calc():
    r = dcf(100.0, [0.0, 0.0], 0.10, 0.02, net_debt=0.0, shares=100.0)
    pv = 100 / 1.1 + 100 / 1.21
    tv = 100 * 1.02 / (0.10 - 0.02) / 1.21
    assert r["enterprise_value"] == pytest.approx(pv + tv)
    assert r["value_per_share"] == pytest.approx((pv + tv) / 100)


def test_dcf_rejects_wacc_at_or_below_growth():
    with pytest.raises(ValueError):
        dcf(100.0, [0.05], 0.02, 0.02, 0.0, 10.0)


def test_dcf_rejects_bad_shares():
    with pytest.raises(ValueError):
        dcf(100.0, [0.05], 0.10, 0.02, 0.0, 0.0)


def test_net_debt_reduces_equity_by_exact_amount():
    base = dcf(100.0, [0.0, 0.0], 0.10, 0.02, 0.0, 100.0)
    levered = dcf(100.0, [0.0, 0.0], 0.10, 0.02, 500.0, 100.0)
    assert base["enterprise_value"] == pytest.approx(levered["enterprise_value"])
    assert base["equity_value"] - levered["equity_value"] == pytest.approx(500.0)


def test_higher_wacc_lowers_value_and_higher_growth_raises_it():
    low = dcf(100.0, [0.05], 0.08, 0.02, 0.0, 10.0)["value_per_share"]
    high = dcf(100.0, [0.05], 0.12, 0.02, 0.0, 10.0)["value_per_share"]
    assert high < low
    g_low = dcf(100.0, [0.05], 0.10, 0.01, 0.0, 10.0)["value_per_share"]
    g_high = dcf(100.0, [0.05], 0.10, 0.03, 0.0, 10.0)["value_per_share"]
    assert g_high > g_low


def test_sensitivity_shape_and_monotonicity():
    s = sensitivity(100.0, [0.05] * 5, 0.0, 10.0, [0.08, 0.09, 0.10], [0.02, 0.03])
    assert s.shape == (3, 2)
    assert np.all(s.values[0, :] > s.values[2, :])  # lower WACC = higher value


def test_comps_table_adds_multiples():
    peers = pd.DataFrame(
        {
            "price": [10.0],
            "shares": [100.0],
            "debt": [200.0],
            "cash": [100.0],
            "ebitda": [50.0],
            "net_income": [20.0],
            "revenue": [200.0],
        },
        index=["P"],
    )
    t = comps_table(peers)
    assert t.loc["P", "ev"] == pytest.approx(1100.0)
    assert t.loc["P", "EV/EBITDA"] == pytest.approx(22.0)
    assert t.loc["P", "P/E"] == pytest.approx(50.0)
    assert t.loc["P", "EV/Sales"] == pytest.approx(5.5)


def test_comps_median_ignores_outlier():
    peers = pd.DataFrame(
        {
            "price": [10.0, 10.0, 10.0],
            "shares": [100.0] * 3,
            "debt": [0.0] * 3,
            "cash": [0.0] * 3,
            "ebitda": [100.0, 100.0, 10.0],
            "net_income": [100.0, 100.0, 10.0],
            "revenue": [200.0] * 3,
        },
        index=["A", "B", "C"],
    )
    t = comps_table(peers)
    assert t["P/E"].median() == pytest.approx(10.0)


def test_implied_price_from_comps():
    table = pd.DataFrame(
        {"mkt_cap": [1.0], "ev": [1.0], "EV/EBITDA": [10.0], "P/E": [20.0], "EV/Sales": [2.0]},
        index=["P"],
    )
    target = {
        "debt": 300.0,
        "cash": 100.0,
        "ebitda": 100.0,
        "net_income": 50.0,
        "revenue": 500.0,
        "shares": 100.0,
    }
    out = implied_price_from_comps(target, table)
    assert out["EV/EBITDA"] == pytest.approx((10 * 100 - 200) / 100)
    assert out["P/E"] == pytest.approx(20 * 50 / 100)
    assert out["EV/Sales"] == pytest.approx((2 * 500 - 200) / 100)


def test_key_ratios_handle_zero_denominators():
    r = key_ratios(10.0, 100.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    assert r["Market cap"] == pytest.approx(1000.0)
    assert np.isnan(r["P/E"])
