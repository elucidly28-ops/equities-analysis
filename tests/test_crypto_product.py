"""Product-behind-the-token research (PURR -> Hyperliquid, from DefiLlama).

Context only: product numbers never change the score or the call. These tests
use saved sample answers, so they need no network.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "01_research_terminal"))

import crypto_product as CP  # noqa: E402


def _protocol():
    # Trimmed Hyperliquid page: PURR listed in its tokens, HYPE its symbol.
    return {
        "name": "Hyperliquid",
        "symbol": "HYPE",
        "slug": "hyperliquid",
        "description": "Layer 1 blockchain for perpetual futures and spot trading.",
        "currentChainTvls": {
            "Arbitrum": 79_681_915,
            "Hyperliquid L1": 6_983_516_068,
            "Hyperliquid L1-borrowed": 353_300_336,
            "borrowed": 353_300_336,
        },
        "tokens": [
            {"symbol": "PURR"},
            {"symbol": "HYPE"},
        ],
        "tvl": [
            {"date": 1_700_000_000, "totalLiquidityUSD": 5_000_000_000},
            {"date": 1_702_592_000, "totalLiquidityUSD": 7_063_197_984},
        ],
        "mcap": 14_598_597_581,
    }


def _fees():
    # Trimmed dailyFees answer (the shape DefiLlama returns).
    return {
        "total24h": 1_504_007,
        "total7d": 19_448_319,
        "total30d": 122_688_431,
        "totalAllTime": 1_845_159_301,
        "revenue24h": 900_000,
        "revenue30d": 82_590_000,
        "totalDataChart": [[1_700_000_000 + i * 86400, 1_000_000] for i in range(60)],
    }


def test_purr_maps_to_hyperliquid():
    assert CP.protocol_for_token("PURR") == "hyperliquid"
    assert CP.protocol_for_token("purr") == "hyperliquid"
    assert CP.protocol_for_token("HYPE") == "hyperliquid"
    assert CP.protocol_for_token("AAPL") is None


def test_token_link_is_confirmed_by_the_protocol_page():
    assert CP._token_linked(_protocol(), "PURR") is True
    assert CP._token_linked(_protocol(), "HYPE") is True
    assert CP._token_linked(_protocol(), "DOGE") is False


def test_product_block_sums_tvL_without_borrowed():
    block = CP.summarize_product(_protocol(), _fees(), "PURR")
    assert block["ok"] is True
    assert block["name"] == "Hyperliquid"
    assert block["token"] == "PURR"
    # 79.68m + 6.98b, borrowed helper keys excluded.
    assert block["tvl"] == 79_681_915 + 6_983_516_068
    assert block["fees_30d"] == 122_688_431
    assert block["revenue_30d"] == 82_590_000
    assert block["tvl_trend"]["label"] == "growing fast"
    assert block["fee_value_ratio"] == round(122_688_431 / (79_681_915 + 6_983_516_068), 4)


def test_product_line_is_plain_for_the_ai_note():
    block = CP.summarize_product(_protocol(), _fees(), "PURR")
    line = CP.product_line({"product": block})
    assert "Hyperliquid" in line
    assert "7.06 billion USD" in line
    assert "122.69 million USD" in line


def test_stock_has_no_product_block():
    assert CP.product_for("AAPL", "Apple Inc.") is None
    assert "not a crypto token" in CP.product_line({})
