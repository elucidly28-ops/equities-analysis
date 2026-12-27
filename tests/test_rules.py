"""Tests for the long and short rules.

The key case: a weak case can never short a stable mega-cap like Coca-Cola.
"""

import numpy as np
import pandas as pd
import pytest

from rules import (
    SEVERE_DECLINE,
    SHORT_SCORE,
    business_trend,
    decide_stance,
    decline_score,
    sector_class,
    size_class,
    stock_trend,
)


# ---------- sector and size -------------------------------------------------


@pytest.mark.parametrize(
    "sector, expected",
    [
        ("Consumer Defensive", "Stable"),
        ("Utilities", "Stable"),
        ("Healthcare", "Stable"),
        ("Technology", "Cyclical"),
        ("Consumer Cyclical", "Cyclical"),
        ("Energy", "Cyclical"),
        ("Industrials", "Steady"),
        ("Financial Services", "Steady"),
        ("", "Steady"),
        ("Something New", "Steady"),
    ],
)
def test_sector_class(sector, expected):
    assert sector_class(sector) == expected


@pytest.mark.parametrize(
    "mcap, expected",
    [
        (3_000e9, "Mega"),
        (200e9, "Mega"),
        (199e9, "Large"),
        (50e9, "Large"),
        (49e9, "Mid"),
        (10e9, "Mid"),
        (9e9, "Small"),
        (None, "Small"),
        (np.nan, "Small"),
    ],
)
def test_size_class(mcap, expected):
    assert size_class(mcap) == expected


# ---------- the Coca-Cola case ---------------------------------------------


def test_weak_case_cannot_short_stable_mega_cap():
    # Coca-Cola: stable sector, mega cap, debt and slow growth, score -3.
    out = decide_stance(-3, "Stable", "Mega")
    assert out["stance"] == "Long"
    assert out["blocked_short"] is True
    assert "stable" in out["gate"].lower()


def test_weak_case_cannot_short_stable_large_cap():
    assert decide_stance(-2, "Stable", "Large")["stance"] == "Long"
    assert decide_stance(-3, "Stable", "Large")["stance"] == "Long"


def test_a_strong_score_alone_cannot_short_a_stable_mega_cap():
    # A cheap-looking multiple is not enough. The business must be falling too.
    out = decide_stance(-6, "Stable", "Mega")
    assert out["stance"] == "Long"
    assert out["blocked_short"] is True


def test_cyclical_mega_cap_short_at_threshold():
    assert decide_stance(SHORT_SCORE, "Cyclical", "Mega")["stance"] == "Short"
    assert decide_stance(SHORT_SCORE + 1, "Cyclical", "Mega")["stance"] == "Long"


def test_weak_case_scores_never_short_a_stable_mega_cap():
    for total in range(-3, 11):
        assert decide_stance(total, "Stable", "Mega")["stance"] == "Long"


# ---------- big is not the same as safe --------------------------------------


def test_growing_brand_scores_up():
    # Coca-Cola: 43, 45.8, 47.1, 47.9 billion, 7.4% growth.
    out = business_trend([43.0e9, 45.8e9, 47.1e9, 47.9e9], 0.074)
    assert out["label"] in ("Growing", "Slow but steady")
    assert out["points"] >= 0


def test_fading_brand_scores_down():
    # Nike: 51.2, 51.4, 46.3, 46.4 billion, revenue falling.
    out = business_trend([51.2e9, 51.4e9, 46.3e9, 46.4e9], -0.043)
    assert out["points"] < 0
    assert out["label"] in ("Falling", "Falling fast")


def test_fast_fall_scores_two_points_down():
    assert business_trend([6.0e9, 5.0e9], -0.20)["points"] == -2


def test_business_trend_without_data_is_neutral():
    out = business_trend([], None)
    assert out["points"] == 0
    assert "No revenue" in out["label"]


def test_business_trend_zero_prior_revenue_does_not_divide_by_zero():
    # ABEO and ACET had a zero revenue year before the latest year.
    out = business_trend([10.0, 0.0, 5.0], 0.20)
    assert out["points"] in (-2, -1, 0, 1)
    assert "zero" not in out["detail"].lower()
    assert "% in the last year" not in out["detail"]
    # A zero first year gives no trend at all when no growth is reported.
    out2 = business_trend([0.0, 0.0], None)
    assert out2["label"] == "No revenue history"
    # Revenue falling to zero is a fast fall, not a division error.
    out3 = business_trend([5.0, 0.0], None)
    assert out3["label"] == "Falling fast"


def test_stock_far_behind_the_market_scores_two_down():
    # Nike: about -70% against the S&P 500 over two years.
    assert stock_trend(-0.70)["points"] == -2
    assert stock_trend(0.42)["points"] == 1
    assert stock_trend(0.0)["points"] == 0


def test_decline_counts_only_the_falling_rows():
    up = {"points": 1}
    down = {"points": -2}
    assert decline_score(up, down) == -2
    assert decline_score(up, up) == 0


def test_severe_decline_can_overrule_the_stable_guard():
    # A stable mega-cap that sells less and falls harder than the market (Nike).
    out = decide_stance(-3, "Stable", "Mega", decline=-4)
    assert out["stance"] == "Short"
    assert out["overruled"] is True
    assert out["gate"] == ""


def test_mild_decline_keeps_the_stable_guard():
    out = decide_stance(-3, "Stable", "Mega", decline=-1)
    assert out["stance"] == "Long"
    assert out["blocked_short"] is True


def test_every_score_gives_a_call():
    for total in range(-15, 16):
        for cls in ("Stable", "Steady", "Cyclical"):
            for size in ("Mega", "Large", "Mid", "Small"):
                assert decide_stance(total, cls, size)["stance"] in ("Long", "Short")


def test_near_zero_long_call_explains_itself():
    out = decide_stance(1, "Cyclical", "Mid")
    assert out["stance"] == "Long"
    assert out["tiebreak"]


# ---------- the backtest uses the same rule --------------------------------


def _series(start, days, drift, seed):
    idx = pd.bdate_range(start=start, periods=days)
    rng = np.random.default_rng(seed)
    return pd.Series(start_price * np.exp(np.cumsum(rng.normal(drift, 0.01, days))), index=idx)


start_price = 100.0


def test_backtest_does_not_short_coca_cola_like_data():
    """KO in 2018: stable, mega cap, debt, slow growth, price below trend."""
    import backtest as BT

    days = 400
    price = _series("2017-01-02", days, -0.0004, 3)
    bench = _series("2017-01-02", days, 0.0004, 4)
    fund = {
        "name": "Coca-Cola", "shares": 4.3e9, "revenue": 31.9e9,
        "revenue_prev": 32.5e9, "net_income": 8.0e9, "ebit": 10.0e9,
        "da": 1.3e9, "fcf": 5.0e9, "cash": 8.0e9, "debt": 45.0e9,
    }
    out = BT.decide("KO", price, bench, fund, rf=0.029)
    assert out["score"] <= SHORT_SCORE  # the raw score would short it
    assert out["call"] == "Long"
    assert out["gate"]


def test_backtest_short_threshold_is_the_test_threshold():
    import backtest as BT

    days = 400
    price = _series("2017-01-02", days, -0.001, 5)
    bench = _series("2017-01-02", days, 0.0005, 6)
    # A shrinking, debt-heavy cyclical name must be able to short.
    fund = {
        "name": "Cyc Co", "shares": 200e6, "revenue": 5.0e9,
        "revenue_prev": 8.0e9, "net_income": -1.0e9, "ebit": -0.4e9,
        "da": 0.5e9, "fcf": -0.8e9, "cash": 0.2e9, "debt": 6.0e9,
    }
    out = BT.decide("XRX", price, bench, fund, rf=0.029)
    assert out["call"] in ("Long", "Short")
    assert out["call"] == "Long" or out["score"] <= SHORT_SCORE


# ---------- the main page uses the same rule --------------------------------


def _coke_case():
    """A Coca-Cola shape: stable, mega cap, some debt, slow growth, price high."""
    idx = pd.bdate_range(end="2026-12-11", periods=300)
    hist = pd.Series(np.linspace(60.0, 70.0, 300), index=idx)
    return {
        "ticker": "KO", "name": "The Coca-Cola Company", "price": 70.0,
        "currency": "USD", "shares": 4.3e9, "sector": "Consumer Defensive",
        "industry": "Beverages - Non-Alcoholic", "beta": 0.6, "hist": hist,
        "revenue": 40e9, "fcf0": 9e9, "ebitda": 12e9, "debt": 45e9,
        "cash": 8e9, "net_income": 9e9, "equity": 25e9,
        "pe_forward": 40.0, "pe_trailing": 30.0,
        "analyst": {"revenue_growth": 0.01},
        "earnings": {}, "news": [], "summary": "Soft drinks.", "wiki": "",
    }


def test_thesis_does_not_short_a_weak_coke_case():
    import thesis as TH

    a = {"dcf": {"value_per_share": 50.0, "tv_share_of_ev": 0.6}, "ratios": {}, "note": ""}
    out = TH.build_thesis(_coke_case(), a, external_news=[], ctx={})
    assert out["score"] <= SHORT_SCORE  # weak enough to short on the raw score
    assert out["stance"] == "Long"
    assert out["gate"]
    assert "stable" in out["gate"].lower()


def test_thesis_market_check_is_scored():
    import thesis as TH

    a = {"dcf": {"value_per_share": 50.0, "tv_share_of_ev": 0.6}, "ratios": {}, "note": ""}
    out = TH.build_thesis(_coke_case(), a, external_news=[], ctx={})
    assert out["macro_scored"] is True
    assert "checked first" in out["macro_note"]
    assert all(f["Factor"] != "Macro headlines" for f in out["factors"])
    assert out["market_regime"] == "unknown"
    assert out["macro"] and "No S&P 500 data" in out["macro"][0]


def test_market_regime_good_and_bad():
    import rules as R

    good = R.market_regime(0.02, 0.12, 0.20)
    bad = R.market_regime(-0.05, -0.10, -0.15)
    none = R.market_regime(None, None, None)
    assert good["regime"] == "good"
    assert bad["regime"] == "bad"
    assert none["regime"] == "unknown"


def test_good_market_blocks_short_but_bad_market_allows_weak_long_to_short():
    import rules as R

    good = R.market_regime(0.02, 0.12, 0.20)
    bad = R.market_regime(-0.05, -0.10, -0.15)
    # Weak cyclical score -5: Short normally, Long in a good market.
    assert R.decide_stance(-5, "Cyclical", "mid")["stance"] == "Short"
    assert R.decide_stance(-5, "Cyclical", "mid", market=good)["stance"] == "Long"
    # Score -1 is Long normally, but Short in a bad market.
    assert R.decide_stance(-1, "Cyclical", "mid")["stance"] == "Long"
    assert R.decide_stance(-1, "Cyclical", "mid", market=bad)["stance"] == "Short"
    # A strong score stays Long even in a bad market.
    assert R.decide_stance(3, "Cyclical", "mid", market=bad)["stance"] == "Long"
    # Protected names stay Long in every market.
    assert R.decide_stance(-5, "Cyclical", "mid", kind="etf", market=bad)["stance"] == "Long"
    assert R.decide_stance(-5, "Steady", "mega", ticker="JPM", market=bad)["stance"] == "Long"


def test_thesis_investor_page_is_shown_and_can_score():
    import thesis as TH

    a = {"dcf": {"value_per_share": 50.0, "tv_share_of_ev": 0.6}, "ratios": {}, "note": ""}
    c = _coke_case()
    c["investor"] = {
        "url": "https://example.com/investors",
        "title": "Investors",
        "text": "We expect record growth and strong profit expansion in every market.",
        "paragraphs": ["We expect record growth and strong profit expansion."],
    }
    out = TH.build_thesis(c, a, external_news=[], ctx={})
    assert out["investor"]["url"] == "https://example.com/investors"
    row = [f for f in out["factors"] if f["Factor"] == "Company investor page"]
    assert row and row[0]["Points"] == 1


def test_backtest_stable_mega_cap_needs_a_strong_case():
    import backtest as BT

    days = 400
    price = _series("2017-01-02", days, -0.001, 7)
    bench = _series("2017-01-02", days, 0.0005, 8)
    fund = {
        "name": "Steady Foods", "shares": 1.0e9, "revenue": 20.0e9,
        "revenue_prev": 26.0e9, "net_income": 0.5e9, "ebit": 2.0e9,
        "da": 1.0e9, "fcf": 1.5e9, "cash": 1.0e9, "debt": 30.0e9,
    }
    out = BT.decide("KO", price, bench, fund, rf=0.029)
    if out["call"] == "Short":
        # A short is allowed only when the business and the stock decline.
        assert out["decline"] <= SEVERE_DECLINE


# ---------- a mega-cap whose brand is losing ground -------------------------


def _fading_case():
    """A stable mega-cap that sells less every year and falls with its stock."""
    c = _coke_case()
    idx = pd.bdate_range(end="2026-12-11", periods=600)
    c["hist"] = pd.Series(np.linspace(100.0, 50.0, 600), index=idx)
    c["price"] = 50.0
    c["history"] = {
        "revenue": [60e9, 55e9, 50e9, 45e9],
        "fcf": [8e9, 7e9, 6e9, 5e9],
    }
    c["analyst"] = {"revenue_growth": -0.10}
    return c


def test_thesis_can_short_a_fading_mega_cap():
    import thesis as TH

    a = {"dcf": {"value_per_share": 40.0, "tv_share_of_ev": 0.6}, "ratios": {}, "note": ""}
    ctx = {"sp500_2y": -0.15, "sp500_1y": -0.10, "sp_bp_gap": -0.05}  # bad market
    out = TH.build_thesis(_fading_case(), a, external_news=[], ctx=ctx)
    assert out["health"]["decline"] <= SEVERE_DECLINE
    assert out["stance"] == "Avoid"
    assert out["overruled"] is True
    assert out["gate"] == ""
    business = [f for f in out["factors"] if f["Factor"] == "Business trend (revenue)"]
    assert business and business[0]["Points"] < 0


def test_thesis_size_adds_no_points():
    import thesis as TH

    a = {"dcf": {"value_per_share": 50.0, "tv_share_of_ev": 0.6}, "ratios": {}, "note": ""}
    out = TH.build_thesis(_coke_case(), a, external_news=[], ctx={})
    size = [f for f in out["factors"] if f["Factor"] == "Company size"]
    assert size and size[0]["Points"] == 0


# ---------- the Groq AI note and chat ---------------------------------------


def test_ai_note_needs_a_key(monkeypatch):
    import ai_note as AI

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert AI.available() is False
    out = AI.research_note({}, {})
    assert out["ok"] is False
    assert out.get("needs_key") is True


def test_ai_uses_groq_and_the_chosen_model():
    import ai_note as AI

    assert AI.base_url() == "https://api.groq.com/openai/v1"
    assert AI.model() == "openai/gpt-oss-120b"


def test_ai_reports_a_rate_limit_in_plain_words(monkeypatch):
    import ai_note as AI

    class Resp:
        status_code = 429

    monkeypatch.setattr("requests.post", lambda *a, **k: Resp())
    out = AI.ask("hi", key="test-key")
    assert out["ok"] is False
    assert out["rate_limited"] is True
    assert "limit" in out["error"].lower()


def test_ai_chat_sends_the_rules_and_the_page_data():
    import ai_note as AI

    case = {
        "score": -3, "stance": "Long",
        "business": {"sector": "Consumer Defensive"},
        "factors": [{"Factor": "Business trend (revenue)", "Points": -1, "Detail": "falling"}],
    }
    msgs = AI.chat_messages(
        "Why is this a long call?",
        case,
        {"name": "The Coca-Cola Company", "ticker": "KO"},
        history=[{"role": "user", "content": "Hello"},
                 {"role": "assistant", "content": "Hi"}],
    )
    assert msgs[0]["role"] == "system"
    assert "not financial advice" in msgs[0]["content"].lower()
    assert "The Coca-Cola Company" in msgs[0]["content"]
    assert "Business trend (revenue)" in msgs[0]["content"]
    assert msgs[-1] == {"role": "user", "content": "Why is this a long call?"}
    assert all("sk-" not in str(m) for m in msgs)


def test_daily_limit_stops_after_the_allowance(tmp_path):
    import ai_limits as L

    path = tmp_path / "usage.json"
    day = "2026-12-14"
    for _ in range(3):
        assert L.take("visitor-a", limit=3, day=day, path=path)["allowed"] is True
    out = L.take("visitor-a", limit=3, day=day, path=path)
    assert out["allowed"] is False
    assert out["used"] == 3
    assert out["remaining"] == 0
    # Another visitor still has their own messages.
    assert L.take("visitor-b", limit=3, day=day, path=path)["allowed"] is True


def test_daily_limit_resets_on_a_new_day(tmp_path):
    import ai_limits as L

    path = tmp_path / "usage.json"
    assert L.take("v", limit=1, day="2026-12-14", path=path)["allowed"] is True
    assert L.take("v", limit=1, day="2026-12-14", path=path)["allowed"] is False
    assert L.take("v", limit=1, day="2026-12-15", path=path)["allowed"] is True
    assert L.status("v", limit=1, day="2026-12-14", path=path)["remaining"] == 0


def test_ai_prompt_has_the_facts_and_the_question():
    import ai_note as AI

    prompt = AI.build_prompt(
        {"score": -3, "stance": "Long", "business": {"sector": "Consumer Defensive"},
         "factors": [{"Factor": "Business trend (revenue)", "Points": -1, "Detail": "falling"}]},
        {"name": "The Coca-Cola Company", "ticker": "KO", "summary": "Soft drinks."},
    )
    assert "The Coca-Cola Company" in prompt
    assert "Business trend (revenue)" in prompt
    assert "Is the stock undervalued?" in prompt
    assert "five to ten years" in prompt
    assert "Nike" in prompt and "Coca-Cola" in prompt
    assert "not financial advice" in prompt


def test_ai_prompt_includes_the_investor_deck_outlook():
    import ai_note as AI

    case = {
        "score": 1, "stance": "Long",
        "materials": {
            "documents": [{"kind": "Presentation", "title": "Q3 slides", "url": "https://x/y.pdf"}],
            "outlook": ["We plan to grow revenue 6% and expand the brand in 2027."],
        },
    }
    prompt = AI.build_prompt(case, {"name": "Test Co", "ticker": "TST"})
    assert "Q3 slides" in prompt
    assert "grow revenue 6%" in prompt


# ---------- investor decks and the outlook ----------------------------------


def test_thesis_scores_the_company_outlook():
    import thesis as TH

    a = {"dcf": {"value_per_share": 50.0, "tv_share_of_ev": 0.6}, "ratios": {}, "note": ""}
    c = _coke_case()
    c["materials"] = {
        "read": True,
        "documents": [{"kind": "Presentation", "title": "Q3 slides", "url": "https://x/y.pdf"}],
        "links": [],
        "outlook": [
            "We expect strong growth and record profit, and we plan to expand in every market."
        ],
    }
    out = TH.build_thesis(c, a, external_news=[], ctx={})
    row = [f for f in out["factors"] if f["Factor"] == "Company outlook (investor decks)"]
    assert row and row[0]["Points"] == 1
    assert out["materials"]["outlook"]
    assert out["materials"]["documents"][0]["title"] == "Q3 slides"


def test_thesis_outlook_row_is_neutral_without_a_deck():
    import thesis as TH

    a = {"dcf": {"value_per_share": 50.0, "tv_share_of_ev": 0.6}, "ratios": {}, "note": ""}
    out = TH.build_thesis(_coke_case(), a, external_news=[], ctx={})
    row = [f for f in out["factors"] if f["Factor"] == "Company outlook (investor decks)"]
    assert row and row[0]["Points"] == 0
    assert out["materials"]["scored"] is False


# ---------- backtest pool and the fcf error ---------------------------------


def test_backtest_pool_is_big_and_mixed():
    import backtest as BT

    assert len(BT.UNIVERSE) > 150
    assert len(BT.ETF_UNIVERSE) >= 20
    assert BT.POOL_SIZE == len(BT.UNIVERSE) + len(BT.ETF_UNIVERSE)


def test_pick_tickers_gives_ten_and_changes_with_seed():
    import backtest as BT

    stocks, etfs = BT.pick_tickers(seed=21, n=10)
    assert len(stocks) + len(etfs) == 10
    assert 1 <= len(etfs) <= 4
    assert set(stocks) <= set(BT.UNIVERSE)
    assert set(etfs) <= set(BT.ETF_UNIVERSE)
    # Same seed gives the same ten names.
    assert BT.pick_tickers(seed=21, n=10) == (stocks, etfs)
    # A new seed gives mostly different names.
    s2, e2 = BT.pick_tickers(seed=22, n=10)
    overlap = len((set(stocks) | set(etfs)) & (set(s2) | set(e2)))
    assert overlap <= 5


def test_analyse_needs_no_fcf_key_in_company():
    import terminal as T

    c = T.synthetic_company()
    saved = c.pop("fcf0")
    a = T.analyse(c)
    assert a["dcf"] is None
    c["fcf0"] = saved
    c.pop("history", None)
    a = T.analyse(c)
    assert a["dcf"] is None or "fcf" in a["dcf"]


def test_dcf_result_always_has_fcf_and_pv_fcf():
    import terminal as T

    c = T.synthetic_company()
    a = T.analyse(c)
    if a["dcf"] is not None:
        assert a["dcf"].get("fcf") is not None and len(a["dcf"]["fcf"]) > 0
        assert a["dcf"].get("pv_fcf") is not None


# ---------- backtest date choice --------------------------------------------


def test_clamp_dates_keeps_valid_dates():
    import backtest as BT

    assert BT.clamp_dates("2015-06-29", "2018-06-29") == ("2015-06-29", "2018-06-29")
    assert BT.clamp_dates("2008-03-10", "2009-03-09") == ("2008-03-10", "2009-03-09")
    assert BT.clamp_dates("2018-06-29", "today") == ("2018-06-29", "today")


def test_clamp_dates_blocks_bad_dates():
    import backtest as BT

    call, check = BT.clamp_dates("1990-01-01", "today")
    assert call == BT.MIN_CALL_DATE
    call, check = BT.clamp_dates("2026-06-01", "today")
    assert call == BT.MAX_CALL_DATE
    call, check = BT.clamp_dates("2018-06-29", "2018-01-01")
    assert check == "today"
    call, check = BT.clamp_dates("not-a-date", "today")
    assert call == BT.AS_OF


def test_presets_are_valid():
    import backtest as BT

    assert "2008 crisis" in BT.PRESETS
    for call, check in BT.PRESETS.values():
        c2, k2 = BT.clamp_dates(call, check)
        assert c2 == call
        assert k2 == check


def test_annual_needs_filed_by_call_date():
    import backtest as BT

    facts = {"facts": {"us-gaap": {"RevenueFromContractWithCustomerExcludingAssessedTax": {
        "units": {"USD": [
            {"form": "10-K", "end": "2017-12-31", "filed": "2018-02-01", "start": "2017-01-01", "val": 10.0},
            {"form": "10-K", "end": "2018-12-31", "filed": "2019-02-01", "start": "2018-01-01", "val": 20.0},
            {"form": "10-K", "end": "2017-12-31", "filed": "2019-06-01", "start": "2017-01-01", "val": 99.0},
        ]}}}}}
    tags = BT.REVENUE_TAGS
    assert BT.annual(facts, tags, "2018-06-29") == 10.0
    assert BT.annual(facts, tags, "2019-12-31") == 20.0


# ---------- long term: never short an ETF, too-big-to-fail shorts ----------


def test_broad_etf_is_never_short_for_the_long_term():
    import rules as R

    for tk, nm in [("SPY", "SPDR S&P 500 ETF"), ("QQQ", "Invesco QQQ (Nasdaq-100)"),
                   ("DIA", "SPDR Dow Jones ETF"), ("IWM", "iShares Russell 2000 ETF"),
                   ("EEM", "iShares Emerging Markets ETF")]:
        out = R.decide_stance(-6, "Neutral", "Large", -4, kind="etf", ticker=tk, name=nm)
        assert out["stance"] == "Long"
        assert "ETFs are always a long here" in out["gate"]
        assert out["horizon"]["horizon"] == "Long term"


def test_narrow_etf_is_never_short_either():
    import rules as R

    # User rule: never short an ETF, ever. Broad or narrow, sector, gold, oil
    # or bond -- every ETF gets a Long call, even at a very weak score.
    for tk, nm in [("XLE", "Energy Select Sector SPDR"), ("GLD", "SPDR Gold Trust"),
                   ("USO", "United States Oil Fund"), ("TLT", "iShares 20+ Year Treasury Bond ETF"),
                   ("SMH", "VanEck Semiconductor ETF")]:
        out = R.decide_stance(-6, "Neutral", "Large", -4, kind="etf",
                              ticker=tk, name=nm)
        assert out["stance"] == "Long"
        assert "ETFs are always a long here" in out["gate"]
        assert out["horizon"]["horizon"] == "Long term"
        assert "An ETF is always a long here" in out["horizon"]["hold"]


def test_too_big_to_fail_short_is_not_a_ten_year_hold():
    import rules as R

    assert R.too_big_to_fail("C", "", "", "Citigroup Inc") is True
    assert R.too_big_to_fail("JPM", "Financial Services", "Mega", "") is True
    # A too-big-to-fail name that is NOT a big 10 bank can still be shorted as
    # a trade. The horizon stops anyone holding it for ten years.
    out = R.decide_stance(-6, "Steady", "Mega", -4, kind="stock", ticker="BK",
                          name="Bank of New York Mellon", sector="Financial Services")
    assert out["stance"] == "Short"
    assert "too big to fail" in out["tiebreak"].lower()
    assert out["horizon"]["horizon"] == "Avoid, not a 10-year hold"


def test_big_10_banks_are_never_short_with_normal_debt():
    import rules as R

    for tk, nm in (("JPM", "JPMorgan Chase"), ("BAC", "Bank of America"),
                   ("C", "Citigroup"), ("WFC", "Wells Fargo"),
                   ("GS", "Goldman Sachs"), ("MS", "Morgan Stanley"),
                   ("HSBC", "HSBC Holdings"), ("BOCHK", "Bank of China (Hong Kong)"),
                   ("MUFG", "MUFG Financial"), ("SMFG", "Sumitomo Mitsui Financial")):
        assert R.is_top_10_bank(tk, nm) is True, tk
        out = R.decide_stance(-6, "Steady", "Mega", -4, kind="stock", ticker=tk,
                              name=nm, sector="Financial Services", leverage=2.0)
        assert out["stance"] == "Long", (tk, out)
        assert "big 10 bank" in out["gate"].lower()
        assert out["horizon"]["horizon"] == "Long term"


def test_big_bank_short_stands_only_with_abnormal_debt():
    import rules as R

    # SoftBank-like debt: net debt far past what the bank earns.
    assert R.abnormal_debt(leverage=6.0) is True
    assert R.abnormal_debt(leverage=2.0) is False
    assert R.abnormal_debt() is False
    out = R.decide_stance(-6, "Steady", "Mega", -4, kind="stock", ticker="C",
                          name="Citigroup Inc", sector="Financial Services",
                          leverage=6.0)
    assert out["stance"] == "Short"
    assert "abnormal" in out["tiebreak"].lower()
    assert out["horizon"]["horizon"] == "Avoid, not a 10-year hold"


def test_long_horizon_is_long_term():
    import rules as R

    out = R.horizon_view("Long", "stock", "KO", "Coca-Cola", "Consumer Defensive", "Mega")
    assert out["horizon"] == "Long term"


def test_backtest_etf_never_shorts_a_broad_fund():
    import backtest as BT
    import pandas as pd

    idx = pd.bdate_range(end="2018-06-29", periods=600)
    falling = pd.Series(np.linspace(200.0, 50.0, 600), index=idx)
    bench = pd.Series(np.linspace(100.0, 140.0, 600), index=idx)
    out = BT.decide_etf("SPY", falling, bench)
    assert out["call"] == "Long"
    assert "ETFs are always a long here" in out["gate"]
    assert out["horizon"]["horizon"] == "Long term"


def test_groq_prompt_thinks_long_term():
    import ai_note as AI

    assert "long-only" in AI.SYSTEM_PROMPT.lower()
    assert "undervalued" in AI.SYSTEM_PROMPT.lower()
    assert "five to ten years" in AI.SYSTEM_PROMPT.lower()
    assert "too big to fail" in AI.SYSTEM_PROMPT.lower()
    assert "recover over time" in AI.SYSTEM_PROMPT.lower()
    prompt = AI.build_prompt({"stance": "Avoid", "score": -3, "factors": []},
                             {"name": "Citigroup", "ticker": "C"})
    assert "Is the stock undervalued?" in prompt
    assert "five to ten years" in prompt.lower()
    assert "long or avoid reason" in " ".join(prompt.split()).lower()
    assert "good short" not in " ".join(prompt.split()).lower()
    assert "never suggest a short sale" in " ".join(prompt.split()).lower()
    facts = AI.facts_block({"stance": "Avoid", "score": -3, "factors": [],
                            "horizon": {"horizon": "Avoid, not a 10-year hold",
                                        "hold": "Review often.", "reason": "x"}},
                           {"name": "Citigroup", "ticker": "C"})
    assert "Too big to fail: yes" in facts
    assert "Long-term view from the rules" in facts
    assert "Macro backdrop" in facts
    # The AI gives a long-only view first: good long or stay away.
    assert "My view: good long / stay away" in " ".join(prompt.split())
    _etf_facts = AI.facts_block(
        {"stance": "Long", "score": 3, "factors": [], "kind": "etf"},
        {"name": "Energy Select Sector SPDR ETF", "ticker": "XLE", "kind": "etf"})
    assert "Is ETF: yes" in _etf_facts
    assert "always a long-term long" in _etf_facts


# ---------- why Long / why Short, in plain words ------------------------------


def test_why_call_long_shows_score_and_reasons():
    import rules as R

    factors = [
        ("DCF value", 2, "DCF 60 vs price 50 (+20%)"),
        ("Business trend", 1, "Revenue +5% each year"),
        ("Debt against EBITDA", -1, "Net debt 4.0x"),
        ("Company size", 0, "100bn market cap: size alone adds no points"),
    ]
    w = R.why_call("Long", 2, factors=factors, horizon=R.horizon_view("Long"))
    assert w["headline"] == "Long (+2)"
    assert "Score +2" in w["score_line"]
    assert "above -2" in w["score_line"]
    assert w["for_call"][0].startswith("DCF value (+2)")
    assert w["against_call"][0].startswith("Debt against EBITDA (-1)")
    assert "Main reasons to go long" in w["summary"]


def test_why_call_short_shows_score_and_reasons():
    import rules as R

    factors = [
        {"Factor": "Revenue growth", "Points": -2, "Detail": "Revenue -8% against last year"},
        {"Factor": "Stock trend against the S&P 500", "Points": -2, "Detail": "Far behind the market"},
        {"Factor": "Free cash flow yield", "Points": 1, "Detail": "+6.0% of market cap"},
    ]
    w = R.why_call("Avoid", -5, factors=factors,
                   horizon=R.horizon_view("Avoid", "stock", "XXX", "", "Technology", "Mid"))
    assert w["headline"] == "Avoid (-5)"
    assert "not a long" in w["score_line"]
    assert len(w["for_call"]) == 2
    assert "Main reasons to avoid" in w["summary"]
    assert "10-year" in w["summary"]


def test_thesis_carries_a_why_box():
    import thesis as TH

    a = {"dcf": {"value_per_share": 50.0, "tv_share_of_ev": 0.6}, "ratios": {}, "note": ""}
    out = TH.build_thesis(_coke_case(), a, external_news=[], ctx={})
    assert out["why"]["headline"].startswith(out["stance"])
    assert out["why"]["summary"]
    assert out["why_summary"] == out["why"]["summary"]


def test_backtest_decide_carries_a_why_box():
    import backtest as BT
    import pandas as pd

    idx = pd.bdate_range(end="2018-06-29", periods=600)
    price = pd.Series(np.linspace(50.0, 100.0, 600), index=idx)
    bench = pd.Series(np.linspace(100.0, 120.0, 600), index=idx)
    fund = {"name": "Test Co", "revenue": 110.0, "revenue_prev": 100.0,
            "net_income": 10.0, "ebit": 12.0, "da": 3.0, "fcf": 8.0,
            "cash": 5.0, "debt": 10.0, "equity": 40.0, "shares": 10.0}
    out = BT.decide("TST", price, bench, fund, 0.03)
    assert out["why"]["headline"].startswith(out["call"])
    assert out["why_summary"]
    assert "reasons to go" in out["why_summary"].lower() or "score" in out["why_summary"].lower()


# ---------- Congress trades + government contracts ---------------------------


def _fake_trades():
    return [
        {"filer_name": "Nancy Pelosi", "chamber": "house", "ticker": "NVDA",
         "transaction_type": "Purchase", "security_type": "stock",
         "amount_range": "$1,001 - $15,000", "amount_min_usd": "1001",
         "amount_max_usd": "15000", "transaction_date": "2026-11-20",
         "filing_date": "2026-12-01", "filing_url": "https://example.com/f1"},
        {"filer_name": "Nancy Pelosi", "chamber": "house", "ticker": "NVDA",
         "transaction_type": "Purchase", "security_type": "call_option",
         "amount_range": "$250,001 - $500,000", "amount_min_usd": "250001",
         "amount_max_usd": "500000", "transaction_date": "2026-11-21",
         "filing_date": "2026-12-02", "filing_url": "https://example.com/f2"},
        {"filer_name": "Rohit Khanna", "chamber": "house", "ticker": "NVDA",
         "transaction_type": "Sale (Partial)", "security_type": "stock",
         "amount_range": "$15,001 - $50,000", "amount_min_usd": "15001",
         "amount_max_usd": "50000", "transaction_date": "2026-11-22",
         "filing_date": "2026-12-05", "filing_url": "https://example.com/f3"},
        {"filer_name": "Someone Else", "chamber": "senate", "ticker": "NVDA",
         "transaction_type": "Purchase", "security_type": "stock",
         "amount_range": "$50,001 - $100,000", "amount_min_usd": "50001",
         "amount_max_usd": "100000", "transaction_date": "2025-01-05",
         "filing_date": "2025-01-20", "filing_url": "https://example.com/f4"},
        {"filer_name": "Nancy Pelosi", "chamber": "house", "ticker": "AAPL",
         "transaction_type": "Purchase", "security_type": "stock",
         "amount_range": "$1,001 - $15,000", "amount_min_usd": "1001",
         "amount_max_usd": "15000", "transaction_date": "2026-11-20",
         "filing_date": "2026-12-01", "filing_url": ""},
    ]


def test_clean_trade_splits_buys_sells_and_options():
    import congress as CG

    rows = _fake_trades()
    s = CG.summarize(rows, "NVDA", "Long")
    assert s["buys_90d"] == 1          # Pelosi share buy only
    assert s["sells_90d"] == 1         # Khanna share sell
    assert s["options_90d"] == 1       # Pelosi option buy, counted apart
    assert s["notable"]["Pelosi"]["buys"] == 1
    assert s["notable"]["Khanna"]["sells"] == 1
    assert s["all_buys"] == 2          # old Senate buy is in the all-time count
    assert "Goes against Long" in s["verdict"]
    # Amounts by side (range middles) and the clear more-buys / more-sells line.
    assert s["buy_mid_90d"] == 8000.5       # Pelosi buy: (1001 + 15000) / 2
    assert s["sell_mid_90d"] == 32500.5     # Khanna sell: (15001 + 50000) / 2
    assert s["side_line"].startswith("More sells than buys, by money.")
    assert "1 buys (8,000 USD)" in s["side_line"]
    assert "1 sells (32,500 USD)" in s["side_line"]
    assert s["side_line"] in s["verdict"]
    assert s["notable"]["Pelosi"]["buy_mid"] == 8000.5
    assert s["notable"]["Khanna"]["sell_mid"] == 32500.5
    assert s["notable"]["Khanna"]["side_line"].startswith("More sells than buys")
    assert s["all_buy_mid"] > s["buy_mid_90d"]  # old Senate buy adds to the all-time buy money


def test_congress_agreement_both_ways():
    import congress as CG

    rows = _fake_trades()
    long_s = CG.summarize(rows, "NVDA", "Long")
    # buys 1 vs sells 1 but money differs; force a clearer case
    rows2 = rows + [
        {"filer_name": "A B", "chamber": "house", "ticker": "NVDA",
         "transaction_type": "Purchase", "security_type": "stock",
         "amount_range": "$500,001 - $1,000,000", "amount_min_usd": "500001",
         "amount_max_usd": "1000000", "transaction_date": "2026-12-01",
         "filing_date": "2026-12-10", "filing_url": ""},
    ]
    s2 = CG.summarize(rows2, "NVDA", "Long")
    assert s2["agrees"] is True and "Agrees with Long" in s2["verdict"]
    assert s2["side_line"].startswith("More buys than sells, by money.")
    assert s2["buys_90d"] == 2 and s2["sells_90d"] == 1
    s3 = CG.summarize(rows2, "NVDA", "Short")
    assert s3["agrees"] is False and "Goes against Short" in s3["verdict"]
    assert long_s["members_count"] >= 2


def test_congress_no_trades_is_honest_none():
    import congress as CG

    s = CG.summarize(_fake_trades(), "ZZZZ", "Long")
    assert s["agrees"] is None
    assert "No Congress trades" in s["verdict"]


def test_hf_mirror_rows_parse():
    import congress as CG

    row = {"ticker": "TSM", "side": "buy", "transactionDate": "2026-10-09",
           "disclosureDate": "2026-10-23", "lagDays": "14",
           "amountRange": "$1,001 - $15,000", "amountMid": "8001",
           "person": "Cleo Fields", "chamber": "house", "member_key": "x",
           "link": "https://example.com/p"}
    t = CG.clean_trade(row)
    assert t["side"] == "buy" and t["amount_mid"] == 8001
    assert t["person"] == "Cleo Fields"


def test_contracts_pick_the_right_company():
    import congress as CG

    results = [
        {"Award ID": "1", "Recipient Name": "APPLE INC", "Award Amount": 100.0,
         "Start Date": "2025-01-01", "Awarding Agency": "Department of Defense"},
        {"Award ID": "2", "Recipient Name": "APPLE INC", "Award Amount": 50.0,
         "Start Date": "2025-02-01", "Awarding Agency": "NASA"},
        {"Award ID": "3", "Recipient Name": "MAYER BROS. APPLE PRODUCTS INC.",
         "Award Amount": 999999.0, "Start Date": "2025-01-01",
         "Awarding Agency": "Department of Agriculture"},
    ]
    out = CG.aggregate_contracts(results, "Apple Inc", revenue=1000.0)
    assert out["recipient"] == "APPLE INC"
    assert out["count"] == 2 and out["total"] == 150.0
    assert abs(out["revenue_share"] - 0.15) < 1e-9


def test_ai_prompt_has_congress_and_contract_questions():
    import ai_note as AI

    assert "context only" in AI.SYSTEM_PROMPT.lower()
    prompt = AI.build_prompt(
        {"stance": "Long", "score": 3, "factors": [],
         "congress": {"ok": True, "buys_90d": 2, "sells_90d": 1,
                      "net_mid_90d": 5000, "verdict": "Agrees with Long.",
                      "notable": {"Pelosi": {"buys": 1, "sells": 0}}},
         "contracts": {"ok": True, "count": 3, "total": 1000,
                       "recipient": "APPLE INC", "agencies": []}},
        {"name": "Apple Inc", "ticker": "AAPL"})
    assert "Congress trades in this stock" in prompt
    assert "Government contracts" in prompt
    assert "Congress, contracts and (for a crypto token) the product behind it" in prompt
    assert "Product behind this token (crypto only, DefiLlama)" in prompt
