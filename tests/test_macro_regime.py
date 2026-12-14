"""Tests for the breadth market check (rules.regime_from_breadth / market_regime2).

The S&P 500 verdict always stands when it is clear. Breadth only settles a
mixed or unknown verdict, and only when its votes are one-sided. These tests
hold that line, plus the old behaviour with no inputs at all.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "01_research_terminal"))

import rules as R


ALL_GOOD = {
    "rsp_spy": 0.02, "iwm_spy": 0.015, "hyg_lqd": 0.01,
    "yield_curve": 0.4, "spy_tlt": 0.03, "xly_xlp": 0.012,
}
ALL_BAD = {
    "rsp_spy": -0.02, "iwm_spy": -0.015, "hyg_lqd": -0.01,
    "yield_curve": -0.5, "spy_tlt": -0.03, "xly_xlp": -0.012,
}
# A mixed S&P 500 read: one good sign, one bad sign, one flat.
MIXED_SP = {"bp_gap": 0.01, "sp_1y": -0.08, "sp_2y": 0.04}
STRONG_SP_GOOD = {"bp_gap": 0.03, "sp_1y": 0.12, "sp_2y": 0.20}
STRONG_SP_BAD = {"bp_gap": -0.05, "sp_1y": -0.10, "sp_2y": -0.15}


# ---------- regime_from_breadth ---------------------------------------------


def test_breadth_all_good_votes_good():
    out = R.regime_from_breadth(ALL_GOOD)
    assert out["votes_good"] >= 4
    assert out["votes_bad"] == 0
    assert len(out["names"]) == 6
    assert "Breadth check" in out["label_detail"]


def test_breadth_credit_stress_and_inverted_curve_vote_bad():
    out = R.regime_from_breadth({"hyg_lqd": -0.02, "yield_curve": -0.3})
    assert out["votes_bad"] == 2
    assert out["votes_good"] == 0
    assert out["votes"] == {"hyg_lqd": "bad", "yield_curve": "bad"}


def test_breadth_small_moves_are_neutral():
    out = R.regime_from_breadth({"rsp_spy": 0.001, "xly_xlp": -0.001})
    assert out["votes_good"] == 0 and out["votes_bad"] == 0
    assert out["votes"]["rsp_spy"] == "neutral"


def test_breadth_empty_and_none_never_raise():
    for signs in (None, {}, {"rsp_spy": None}, {"iwm_spy": "n/a"}):
        out = R.regime_from_breadth(signs)
        assert out["votes_good"] == 0
        assert out["votes_bad"] == 0
        assert out["label_detail"]


# ---------- market_regime2 ---------------------------------------------------


def test_strong_good_sp_stays_good_even_with_bad_breadth():
    out = R.market_regime2(**STRONG_SP_GOOD, breadth=ALL_BAD)
    assert out["regime"] == "good"
    assert out["base_regime"] == "good"
    assert out["breadth"]["votes_bad"] >= 4
    assert "S&P 500 verdict stands" in out["detail"]


def test_strong_bad_sp_stays_bad_even_with_good_breadth():
    out = R.market_regime2(**STRONG_SP_BAD, breadth=ALL_GOOD)
    assert out["regime"] == "bad"
    assert out["base_regime"] == "bad"
    assert "S&P 500 verdict stands" in out["detail"]


def test_mixed_sp_settled_good_by_one_sided_breadth():
    out = R.market_regime2(**MIXED_SP, breadth=ALL_GOOD)
    assert out["base_regime"] == "mixed"
    assert out["regime"] == "good"
    assert "breadth decided it" in out["label"]


def test_mixed_sp_settled_bad_by_one_sided_breadth():
    out = R.market_regime2(**MIXED_SP, breadth=ALL_BAD)
    assert out["base_regime"] == "mixed"
    assert out["regime"] == "bad"
    assert "breadth decided it" in out["label"]


def test_mixed_breadth_does_not_settle_mixed_sp():
    split = {"rsp_spy": 0.02, "iwm_spy": 0.02, "hyg_lqd": -0.02, "yield_curve": 0.4}
    out = R.market_regime2(**MIXED_SP, breadth=split)
    assert out["regime"] == "mixed"
    assert out["base_regime"] == "mixed"


def test_no_inputs_keeps_old_unknown_behaviour():
    out = R.market_regime2()
    assert out["regime"] == "unknown"
    assert out["base_regime"] == "unknown"
    assert out["breadth"] is None
    # And plain market_regime is untouched.
    assert R.market_regime()["regime"] == "unknown"
    assert R.market_regime(0.02, 0.12, 0.20)["regime"] == "good"


def test_no_breadth_keeps_old_mixed_behaviour():
    out = R.market_regime2(**MIXED_SP)
    assert out["regime"] == "mixed"
    assert out["breadth"] is None
    assert out["detail"] == R.market_regime(**MIXED_SP)["detail"]


def test_unknown_sp_settled_by_breadth():
    out = R.market_regime2(breadth=ALL_GOOD)
    assert out["base_regime"] == "unknown"
    assert out["regime"] == "good"


# ---------- decide_stance through market_regime2 ------------------------------


def test_good_regime2_blocks_a_minus5_cyclical_short():
    market = R.market_regime2(**MIXED_SP, breadth=ALL_GOOD)
    assert market["regime"] == "good"
    call = R.decide_stance(-5, "Cyclical", "mid", market=market)
    assert call["stance"] == "Long"
    # Without the market it is still a Short, so the market did the work.
    assert R.decide_stance(-5, "Cyclical", "mid")["stance"] == "Short"


def test_bad_regime2_flips_minus1_to_short():
    market = R.market_regime2(**MIXED_SP, breadth=ALL_BAD)
    assert market["regime"] == "bad"
    assert R.decide_stance(-1, "Cyclical", "mid", market=market)["stance"] == "Short"
    assert R.decide_stance(-1, "Cyclical", "mid")["stance"] == "Long"
    # A strong score stays Long even in a bad market.
    assert R.decide_stance(3, "Cyclical", "mid", market=market)["stance"] == "Long"


def test_protected_names_stay_long_under_regime2():
    bad = R.market_regime2(**MIXED_SP, breadth=ALL_BAD)
    assert R.decide_stance(-5, "Cyclical", "mid", kind="etf", market=bad)["stance"] == "Long"


# ---------- thesis wiring (no network: ctx passed in) -------------------------


def test_build_thesis_carries_breadth_keys():
    import thesis as TH

    c = {
        "ticker": "KO", "name": "Coca-Cola", "kind": "stock",
        "sector": "Consumer Defensive", "price": 60.0, "currency": "USD",
        "beta": 0.6, "debt": 40e9, "cash": 10e9, "revenue": 45e9,
        "ebitda": 12e9, "net_income": 10e9, "fcf0": 8e9,
        "history": {"revenue": [40e9, 43e9, 45e9], "fcf": [6e9, 7e9, 8e9]},
        "analyst": {"target_mean": 66.0, "count": 20, "rating": "buy",
                    "revenue_growth": 0.05},
        "wiki": "Drinks company.", "investor": {}, "materials": {},
    }
    a = {"dcf": {"value_per_share": 66.0, "tv_share_of_ev": 0.6}, "ratios": {}, "note": ""}
    ctx = {**MIXED_SP, "ten_year": 0.04, "breadth": ALL_GOOD}
    # market_context keys are sp500_1y/sp500_2y/sp_bp_gap; map the mixed read in.
    ctx = {"sp500_1y": -0.08, "sp500_2y": 0.04, "sp_bp_gap": 0.01,
           "ten_year": 0.04, "breadth": ALL_GOOD}
    out = TH.build_thesis(c, a, external_news=[], ctx=ctx)
    assert out["macro_scored"] is True
    assert out["market_breadth"] is not None
    assert out["market_breadth"]["votes_good"] >= 4
    assert out["market_regime"] == "good"
    assert any("Breadth check" in line for line in out["macro"])
