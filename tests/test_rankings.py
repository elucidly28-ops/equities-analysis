"""Tests for the long-term stock tier list."""

from __future__ import annotations

import re

import pytest

import rankings as RK


def test_weights_sum_to_100():
    assert sum(RK.WEIGHTS.values()) == 100
    assert set(RK.WEIGHTS) == {
        "Valuation", "Profitability", "Cash flow", "Margins & EBITDA",
        "Growth", "Balance sheet", "Long-term outlook",
    }


def test_tier_thresholds():
    assert RK.tier_for(80) == "S"
    assert RK.tier_for(75) == "S"
    assert RK.tier_for(74.9) == "A"
    assert RK.tier_for(65) == "A"
    assert RK.tier_for(64.9) == "B"
    assert RK.tier_for(55) == "B"
    assert RK.tier_for(54.9) == "C"
    assert RK.tier_for(45) == "C"
    assert RK.tier_for(44.9) == "D"
    assert RK.tier_for(-5) == "D"


def test_clean_description_is_short_plain_text():
    text = "Alpha Corp makes pumps. It sells them in 40 countries. Extra words."
    out = RK.clean_description(text, limit=45)
    assert out.startswith("Alpha Corp makes pumps.")
    assert len(out) <= 46
    assert out.endswith(("…", "."))
    assert RK.clean_description("") == ""


def test_rank_stocks_scores_orders_and_notes():
    rows = [
        {
            "ticker": "GOOD", "name": "Good Co", "sector": "Technology",
            "industry": "Software - Infrastructure", "price": 50, "market_cap": 5e9,
            "revenue": 2e9, "net_income": 4e8, "fcf": 5e8, "ebitda": 6e8,
            "total_debt": 1e8, "total_cash": 8e8, "pe_trailing": 12.5,
            "ev_ebitda": 8.3, "net_margin": 0.20, "ebitda_margin": 0.30,
            "operating_margin": 0.25, "gross_margin": 0.65, "roe": 0.28,
            "roa": 0.14, "revenue_growth": 0.15, "earnings_growth": 0.20,
            "debt_to_equity": 0.1, "current_ratio": 2.2, "dividend_yield": 0.01,
            "business_summary": "Good Co sells software. It earns high margins.",
        },
        {
            "ticker": "WEAK", "name": "Weak Co", "sector": "Consumer Cyclical",
            "industry": "Department Stores", "price": 10, "market_cap": 1e9,
            "revenue": 5e9, "net_income": 1e7, "fcf": 1e7, "ebitda": 2e8,
            "total_debt": 4e9, "total_cash": 1e8, "pe_trailing": 100,
            "ev_ebitda": 40, "net_margin": 0.002, "ebitda_margin": 0.04,
            "operating_margin": 0.01, "gross_margin": 0.2, "roe": 0.01,
            "roa": 0.002, "revenue_growth": -0.08, "earnings_growth": -0.3,
            "debt_to_equity": 3.0, "current_ratio": 0.7,
            "business_summary": "Weak Co runs stores.",
        },
        {"ticker": "MISSING", "name": "Missing Co", "sector": "", "industry": ""},
    ]
    ranked = RK.rank_stocks(rows)
    assert [r["ticker"] for r in ranked] == ["GOOD", "MISSING", "WEAK"]
    assert [r["rank"] for r in ranked] == [1, 2, 3]
    assert ranked[0]["score"] > ranked[2]["score"]
    assert ranked[0]["tier"] in RK.TIER_ORDER
    for item in ranked:
        assert 0 <= item["score"] <= 100
        assert sum(item["components"].values()) == pytest.approx(item["score"], abs=0.11)
        assert item["description"]
        assert item["why"]
        assert item["long_term"]
        assert "short" not in (item["why"] + " " + item["long_term"]).lower()
    # Missing data must not crash and stays in the middle, not at zero.
    assert 30 <= ranked[1]["score"] <= 70

    tiers = RK.tier_summary(ranked)
    assert [t["tier"] for t in tiers] == RK.TIER_ORDER
    assert sum(t["count"] for t in tiers) == 3

    table = RK.to_table(ranked)
    assert len(table) == 3
    assert list(table.columns)[:5] == ["Rank", "Tier", "Ticker", "Company", "Score"]
    assert "What the company does" in table.columns
    assert "Why it ranks here" in table.columns
    assert "10-30 year outlook" in table.columns
    assert not table.isna().any().any()


def test_saved_tier_list_is_complete_and_long_only():
    data = RK.load_saved()
    if not data:
        pytest.skip("stock_rankings.json has not been built")
    rows = data["rows"]
    assert data["count"] == len(rows)
    assert len(rows) >= 400
    prev = None
    for row in rows:
        assert row.get("ticker")
        assert row.get("name")
        assert row.get("sector")
        assert row.get("industry")
        assert row.get("description")
        assert row.get("why")
        assert row.get("long_term")
        assert row["tier"] in RK.TIER_ORDER
        assert 0 <= float(row["score"]) <= 100
        if prev is not None:
            assert float(row["score"]) <= prev + 1e-9
        prev = float(row["score"])
        text = (row["why"] + " " + row["long_term"]).lower()
        assert not re.search(r"\bshort\b", text)
    # Acquired or delisted names are listed apart, not ranked with fake zeros.
    assert "unranked" in data
    assert all(u.get("ticker") for u in data["unranked"])
