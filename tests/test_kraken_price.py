"""Tests for the Kraken live-price check (kraken_price.py) and for the
daily-history date fix (_keep_local_day in terminal.py).

No network: Kraken answers are sample payloads, in the real Kraken
Ticker shape. The day fix uses sample date indexes.
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "01_research_terminal"))

import kraken_price as KP
import terminal as T


BTC_PAYLOAD = {
    "error": [],
    "result": {
        "XXBTZUSD": {
            "a": ["47225.50000", "4", "4.000"],
            "b": ["47225.40000", "1", "1.000"],
            "c": ["47234.10000", "0.00006000"],
            "v": ["346.46738033", "2599.37045513"],
            "p": ["47497.99687", "47965.48211"],
            "t": [12745, 109592],
            "l": ["47100.00000", "47050.00000"],
            "h": ["47800.00000", "47900.00000"],
            "o": "47600.00000",
        }
    },
}


def test_pair_mapping():
    assert KP.pair_for_token("BTC") == "XXBTZUSD"
    assert KP.pair_for_token("eth") == "XETHZUSD"
    assert KP.pair_for_token("PURR") is None  # trades on Hyperliquid, not Kraken spot
    assert KP.pair_for_token("AAPL") is None  # a stock, not a mapped token
    assert KP.pair_for_token("") is None


def test_summarize_ticker_reads_price_and_change():
    block = KP.summarize_ticker(BTC_PAYLOAD, "XXBTZUSD", "BTC")
    assert block["ok"] is True
    assert block["token"] == "BTC"
    assert block["price"] == 47234.1
    assert block["price_fmt"] == "47,234.10 USD"
    # (47234.1 / 47600 - 1) = -0.8%
    assert block["change_24h"] == -0.8
    assert block["ask"] == 47225.5
    assert block["bid"] == 47225.4
    assert block["volume_24h"] == 2599.37045513


def test_summarize_ticker_empty_answer_is_an_error_block():
    block = KP.summarize_ticker({"error": [], "result": {}}, "XXBTZUSD", "BTC")
    assert block["ok"] is False
    assert "no price" in block["error"]


def test_kraken_line_for_ai_note():
    case = {"kraken": KP.summarize_ticker(BTC_PAYLOAD, "XXBTZUSD", "BTC")}
    line = KP.kraken_line(case)
    assert "BTC" in line
    assert "47,234.10 USD" in line
    assert "-0.8%" in line
    assert KP.kraken_line({}) == "not a crypto token on Kraken"
    assert KP.kraken_line({"kraken": {"ok": False, "error": "boom"}}).startswith("not available")


def test_keep_local_day_utc_midnight_stays_on_printed_day():
    idx = pd.date_range("2026-01-05", periods=3, freq="D", tz="UTC")
    s = pd.Series([1.0, 2.0, 3.0], index=idx)
    out = T._keep_local_day(s)
    assert [str(x.date()) for x in out.index] == ["2026-01-05", "2026-01-06", "2026-01-07"]
    assert out.tolist() == [1.0, 2.0, 3.0]


def test_keep_local_day_us_zone_does_not_shift_back_a_day():
    idx = pd.date_range("2026-01-05", periods=3, freq="D", tz="UTC").tz_convert(
        "America/New_York"
    )
    s = pd.Series([1.0, 2.0, 3.0], index=idx)
    out = T._keep_local_day(s)
    assert [str(x.date()) for x in out.index] == ["2026-01-05", "2026-01-06", "2026-01-07"]


def test_keep_local_day_leaves_intraday_and_naive_alone():
    intra = pd.date_range("2026-01-05 09:30", periods=3, freq="5min", tz="America/New_York")
    s = pd.Series([1.0, 2.0, 3.0], index=intra)
    assert T._keep_local_day(s).index.equals(intra)
    naive = pd.date_range("2026-01-05", periods=3, freq="D")
    s2 = pd.Series([1.0, 2.0, 3.0], index=naive)
    assert T._keep_local_day(s2).index.equals(naive)


def test_pair_for_yahoo_crypto_ticker():
    assert KP.pair_for_token("BTC-USD") == "XXBTZUSD"
    assert KP.pair_for_token("eth-usd") == "XETHZUSD"
    assert KP.pair_for_token("PURR-USD") is None


def test_search_includes_crypto_tickers():
    import terminal as T

    data = {"quotes": [
        {"symbol": "BTC-USD", "quoteType": "CRYPTOCURRENCY",
         "exchDisp": "CCC", "shortname": "Bitcoin USD"},
        {"symbol": "0840EB.KL", "quoteType": "EQUITY",
         "exchDisp": "Kuala Lumpur Stock Exchange", "shortname": "BTCETF-USD"},
        {"symbol": "BTC=F", "quoteType": "FUTURE",
         "exchDisp": "CME", "shortname": "Bitcoin Futures,Dec-2026"},
    ]}
    old_get = T._get_json
    T._get_json = lambda url, params=None, headers=None: data
    try:
        hits = T.search_companies("BTC-USD")
    finally:
        T._get_json = old_get
    symbols = [h["symbol"] for h in hits]
    assert "BTC-USD" in symbols
    assert "BTC=F" not in symbols
    kinds = {h["symbol"]: h["kind"] for h in hits}
    assert kinds["BTC-USD"] == "crypto"
