"""A second live price check for crypto tokens, from Kraken (free, no key).

This is the same public price feed the kraken-cli tool uses
(api.kraken.com/0/public/Ticker). The kraken-cli fork
(elucidly28-ops/kraken-cli, a plain copy of krakenfx/kraken-cli) has no
added code of its own, so the useful part to bring over is the idea:
read live prices from Kraken too, not only from Yahoo Finance.

Only mapped tokens are checked. The page already knows these tokens from
the product-behind-it research (crypto_product.TOKEN_PRODUCTS). For a
token that Kraken lists, this module returns its live price, its 24-hour
change, and the spread between the buy and sell price. The numbers are
context only: they never change the score or the Long/Short call.

No account, no API key, no order. This module only reads public prices.
"""

from __future__ import annotations

import json
import urllib.request

KRAKEN_BASE = "https://api.kraken.com/0/public"
_TIMEOUT = 15
_HEADERS = {"User-Agent": "Mozilla/5.0 (EquityResearchTerminal; kraken-price-check)"}

# Token ticker -> Kraken pair. Kraken uses longer names for some pairs
# (XXBTZUSD for BTC/USD, XETHZUSD for ETH/USD). Add a row only when the
# pair is confirmed on Kraken. PURR and HYPE trade on Hyperliquid, not
# on Kraken spot, so they are deliberately not listed here.
TOKEN_PAIRS = {
    "BTC": "XXBTZUSD",
    "ETH": "XETHZUSD",
    "SOL": "SOLUSD",
    "XLM": "XXLMZUSD",
    "HBAR": "HBARUSD",
}


def _get_json(url: str):
    req = urllib.request.Request(url, headers=_HEADERS)
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _num(value):
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _fmt_price(x) -> str:
    """Human price: 47,225.50 USD, 0.1224 USD (matches the site)."""
    if x is None:
        return "n/a"
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "n/a"
    if x >= 1000:
        return f"{x:,.2f} USD"
    if x >= 1:
        return f"{x:,.2f} USD"
    return f"{x:,.4f} USD"


def pair_for_token(ticker: str):
    """Kraken pair for a token ticker, or None if Kraken has no mapped pair.

    Accepts both the bare token (BTC) and the Yahoo crypto form (BTC-USD).
    """
    tk = (ticker or "").strip().upper()
    if tk.endswith("-USD"):
        tk = tk[:-4]
    return TOKEN_PAIRS.get(tk)


def summarize_ticker(payload: dict, pair: str, token_ticker: str) -> dict:
    """Build the Kraken block from a Ticker answer. Pure, so it can be tested.

    `payload` is the Kraken Ticker JSON for one pair. Kraken fields:
    a = [ask price, whole lot volume, lot volume], b = [bid ...],
    c = [last trade price, lot volume], p = [today VWAP, 24h VWAP],
    l = [today low, 24h low], h = [today high, 24h high],
    v = [today volume, 24h volume], o = [open today].
    """
    result = (payload or {}).get("result") or {}
    row = result.get(pair) or {}
    if not isinstance(row, dict) or not row:
        # Kraken sometimes answers under a different key name. Use the
        # only row present, so a renamed pair does not break the check.
        if len(result) == 1:
            row = next(iter(result.values())) or {}
    if not isinstance(row, dict) or not row:
        return {"ok": False, "error": "Kraken returned no price for this pair"}

    def first(key):
        vals = row.get(key) or []
        if isinstance(vals, (list, tuple)) and vals:
            return _num(vals[0])
        return None

    price = first("c")
    if price is None:
        price = first("a")
    ask = first("a")
    bid = first("b")
    open_today = _num(row.get("o"))
    change = None
    if open_today and price is not None and open_today > 0:
        change = round((price / open_today - 1) * 100, 1)
    spread_pct = None
    if ask is not None and bid is not None and ask > 0 and bid > 0:
        mid = (ask + bid) / 2
        if mid > 0:
            spread_pct = round((ask - bid) / mid * 100, 3)

    tk = (token_ticker or "").strip().upper()
    if tk.endswith("-USD"):
        tk = tk[:-4]
    return {
        "ok": True,
        "token": tk,
        "pair": pair,
        "price": price,
        "price_fmt": _fmt_price(price),
        "ask": ask,
        "bid": bid,
        "change_24h": change,
        "spread_pct": spread_pct,
        "volume_24h": _num((row.get("v") or [None, None])[1])
        if isinstance(row.get("v"), (list, tuple)) and len(row.get("v") or []) > 1
        else None,
        "high_24h": _num((row.get("h") or [None, None])[1])
        if isinstance(row.get("h"), (list, tuple)) and len(row.get("h") or []) > 1
        else None,
        "low_24h": _num((row.get("l") or [None, None])[1])
        if isinstance(row.get("l"), (list, tuple)) and len(row.get("l") or []) > 1
        else None,
        "source": "Kraken public Ticker (the same live feed kraken-cli uses; no account needed)",
    }


def kraken_for(ticker: str) -> dict | None:
    """Live Kraken price for a mapped token, or None when Kraken has none.

    Returns None for ordinary stocks, ETFs and unmapped tokens, so the
    page shows nothing extra for them. Returns an error dict when the
    token is mapped but Kraken cannot be read.
    """
    pair = pair_for_token(ticker)
    if not pair:
        return None
    try:
        payload = _get_json(f"{KRAKEN_BASE}/Ticker?pair={pair}")
    except Exception as exc:
        return {"ok": False, "error": f"Kraken could not be reached ({type(exc).__name__})"}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Kraken returned an unreadable answer"}
    errors = payload.get("error") or []
    if errors:
        return {"ok": False, "error": f"Kraken said: {errors[0]}"}
    block = summarize_ticker(payload, pair, ticker)
    return block


def kraken_line(case: dict) -> str:
    """One plain line for the AI note. Pure, so it can be tested."""
    kr = case.get("kraken") or {}
    if not kr:
        return "not a crypto token on Kraken"
    if kr.get("ok") is False:
        return f"not available ({kr.get('error', 'no data')})"
    change = kr.get("change_24h")
    change_txt = f"{change:+.1f}%" if isinstance(change, (int, float)) else "n/a"
    return (
        f"{kr.get('token', '')} on Kraken ({kr.get('pair', '')}): "
        f"live price {kr.get('price_fmt', 'n/a')}, 24h {change_txt}. "
        f"Same live feed kraken-cli uses; the data call on this page uses Yahoo."
    )
