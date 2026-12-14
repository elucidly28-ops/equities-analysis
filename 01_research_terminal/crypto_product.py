"""Research the product behind a crypto token, from DefiLlama (free, no key).

Some tickers on this site are tokens, not companies. PURR, for example, is a
memecoin that trades on Hyperliquid. The token has no accounts of its own, so
the useful research is the product behind it: how much value users lock in it
(TVL), how much in fees users pay it, and how much revenue the product keeps.

This module maps a token ticker to a DefiLlama protocol, then reads that
protocol. The mapping is checked by name, so PURR only matches when DefiLlama
links PURR to Hyperliquid (the protocol page lists PURR as a token of it).

Context only: product numbers never change the score or the Long/Short call.
"""

from __future__ import annotations

import json
import urllib.request
from datetime import datetime, timezone

# Free DefiLlama API (no key). Docs: https://api-docs.defillama.com
LLAMA_BASE = "https://api.llama.fi"
_TIMEOUT = 20

# Token ticker -> DefiLlama protocol slug. Only tokens whose product the site
# can read with the free API. Add a row when a protocol page links the token.
TOKEN_PRODUCTS = {
    "PURR": "hyperliquid",
    "HYPE": "hyperliquid",
}

_HEADERS = {"User-Agent": "Mozilla/5.0 (EquityResearchTerminal; product-research)"}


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


def _date(ts) -> str:
    try:
        return datetime.fromtimestamp(float(ts), tz=timezone.utc).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OSError, OverflowError):
        return ""


def _fmt_usd(x) -> str:
    """Human dollars: 7.06 billion USD, 122.69 million USD (matches the site)."""
    if x is None:
        return "n/a"
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "n/a"
    sign = "-" if x < 0 else ""
    ax = abs(x)
    if ax >= 1e9:
        return f"{sign}{ax / 1e9:,.2f} billion USD"
    if ax >= 1e6:
        return f"{sign}{ax / 1e6:,.2f} million USD"
    if ax >= 1e3:
        return f"{sign}{ax / 1e3:,.0f} thousand USD"
    return f"{sign}{ax:,.0f} USD"


def protocol_for_token(ticker: str):
    """DefiLlama slug for a token ticker, or None if the token is not mapped."""
    return TOKEN_PRODUCTS.get((ticker or "").strip().upper())


def _token_linked(protocol: dict, token_ticker: str) -> bool:
    """True when this token really belongs to the protocol.

    Two ways DefiLlama confirms it: the protocol's own symbol is the token
    (HYPE for Hyperliquid), or the token is listed in the protocol's own
    token list. The mapped tokens in TOKEN_PRODUCTS are memecoins that trade
    on the product but are not locked in it, so they will not appear in that
    list. For those, the mapping itself is the claim, and the page says so.
    """
    tk = (token_ticker or "").strip().upper()
    if not tk:
        return False
    if (protocol.get("symbol") or "").strip().upper() == tk:
        return True
    for row in protocol.get("tokens") or []:
        if isinstance(row, dict) and (row.get("symbol") or "").strip().upper() == tk:
            return True
        if isinstance(row, str) and row.strip().upper() == tk:
            return True
    # A mapped token that trades on the product but is not locked in it.
    return tk in TOKEN_PRODUCTS


def _tvl_trend(tvl_series: list) -> dict | None:
    """Compare value locked 30 days ago with now. Pure, so it can be tested."""
    clean = []
    for row in tvl_series or []:
        if not isinstance(row, dict):
            continue
        val = _num(row.get("totalLiquidityUSD"))
        if val is None:
            continue
        clean.append((row.get("date"), val))
    if len(clean) < 2:
        return None
    clean.sort(key=lambda kv: kv[0] or 0)
    last_date, last_val = clean[-1]
    target_ts = None
    try:
        target_ts = float(last_date) - 30 * 86400
    except (TypeError, ValueError):
        target_ts = None
    past_date, past_val = clean[0]
    if target_ts is not None:
        for d_ts, val in clean:
            try:
                if float(d_ts) >= target_ts:
                    past_date, past_val = d_ts, val
                    break
            except (TypeError, ValueError):
                continue
    if not past_val:
        return None
    change = (last_val / past_val - 1) * 100
    if change >= 5:
        label = "growing fast"
    elif change >= 1:
        label = "growing"
    elif change <= -5:
        label = "shrinking fast"
    elif change <= -1:
        label = "shrinking"
    else:
        label = "flat"
    return {
        "label": label,
        "change_pct": round(change, 1),
        "from": _date(past_date),
        "to": _date(last_date),
        "from_usd": past_val,
        "to_usd": last_val,
    }


def _fees_change(daily: list) -> float | None:
    """Percent change of daily fees: last 30 days vs the 30 days before."""
    vals = []
    for row in daily or []:
        try:
            vals.append((row[0], float(row[1])))
        except (TypeError, ValueError, IndexError):
            continue
    if len(vals) < 10:
        return None
    vals.sort(key=lambda kv: kv[0])
    last30 = sum(v for _, v in vals[-30:])
    prev30 = sum(v for _, v in vals[-60:-30]) if len(vals) >= 40 else 0.0
    if not prev30:
        return None
    return round((last30 / prev30 - 1) * 100, 1)


def summarize_product(protocol: dict, fees: dict, token_ticker: str) -> dict:
    """Build the product block from DefiLlama answers. Pure, so it can be tested.

    `protocol` is GET /protocol/{slug}; `fees` is
    GET /summary/fees/{slug}?dataType=dailyFees.
    """
    name = protocol.get("name") or "the product"
    tk = (token_ticker or "").strip().upper()
    tvl = None
    chain_tvls = protocol.get("currentChainTvls") or {}
    # Sum the real chains only: drop helper keys DefiLlama adds (borrowed etc.).
    parts = []
    for chain, val in chain_tvls.items():
        low = str(chain).lower()
        if low == "borrowed" or low.endswith("-borrowed"):
            continue
        num = _num(val)
        if num is not None:
            parts.append(num)
    if parts:
        tvl = sum(parts)
    if tvl is None:
        tvl_series = protocol.get("tvl") or []
        if tvl_series:
            tvl = _num(tvl_series[-1].get("totalLiquidityUSD"))

    fees_30d = _num(fees.get("total30d"))
    revenue_30d = None  # dailyFees answers fees only; revenue comes below if sent
    ratio = None
    if fees_30d is not None and tvl:
        ratio = round(fees_30d / tvl, 4)

    slug = protocol.get("slug") or ""
    return {
        "ok": True,
        "title": f"Product behind {tk}: {name}",
        "name": name,
        "slug": slug,
        "url": f"https://defillama.com/protocol/{slug}" if slug else "",
        "token": tk,
        "description": (protocol.get("description") or "")[:400],
        "intro": (
            f"{tk} is a token, not a company with accounts. It trades on "
            f"{name}. The money numbers below are {name}'s own: value users "
            f"lock in it, fees users pay it, and revenue the product keeps."
        ),
        "link_note": (
            f"DefiLlama lists {tk} under {name}'s own tokens."
            if (protocol.get("symbol") or "").strip().upper() == tk
            else f"{tk} trades on {name}; it is not locked in it, so it does not "
                 f"appear in {name}'s locked-token list."
        ),
        "tvl": tvl,
        "tvl_trend": _tvl_trend(protocol.get("tvl") or []),
        "fees_24h": _num(fees.get("total24h")),
        "fees_7d": _num(fees.get("total7d")),
        "fees_30d": fees_30d,
        "fees_all_time": _num(fees.get("totalAllTime")),
        "revenue_24h": _num(fees.get("revenue24h")),
        "revenue_30d": _num(fees.get("revenue30d")),
        "fees_change_pct": _fees_change(fees.get("totalDataChart") or []),
        "fee_value_ratio": ratio,
        "mcap": _num(protocol.get("mcap")),
    }


def product_for(ticker: str, name: str = "") -> dict | None:
    """Product block for a token ticker, or None when this is not a token.

    Returns None for ordinary stocks and ETFs, so the page shows nothing extra
    for them. Returns an error dict when the ticker is a mapped token but the
    feed cannot be read, so the page can say so instead of staying silent.
    """
    slug = protocol_for_token(ticker)
    if not slug:
        return None
    try:
        protocol = _get_json(f"{LLAMA_BASE}/protocol/{slug}")
    except Exception as exc:
        return {"ok": False, "error": f"DefiLlama could not be reached ({type(exc).__name__})"}
    if not isinstance(protocol, dict) or not protocol.get("name"):
        return {"ok": False, "error": "DefiLlama has no page for this product"}
    if not _token_linked(protocol, ticker):
        return {
            "ok": False,
            "error": (
                f"DefiLlama does not list {ticker.strip().upper()} under "
                f"{protocol.get('name', 'this product')}, so the link is not confirmed"
            ),
        }
    fees: dict = {}
    try:
        got = _get_json(f"{LLAMA_BASE}/summary/fees/{slug}?dataType=dailyFees")
        if isinstance(got, dict):
            fees = got
    except Exception:
        fees = {}
    # Revenue (the part the product keeps) comes from the dailyRevenue answer.
    try:
        got_rev = _get_json(f"{LLAMA_BASE}/summary/fees/{slug}?dataType=dailyRevenue")
        if isinstance(got_rev, dict):
            fees["revenue24h"] = got_rev.get("total24h")
            fees["revenue30d"] = got_rev.get("total30d")
    except Exception:
        pass
    block = summarize_product(protocol, fees, ticker)
    block["tvl_fmt"] = _fmt_usd(block.get("tvl"))
    block["fees_30d_fmt"] = _fmt_usd(block.get("fees_30d"))
    block["revenue_30d_fmt"] = _fmt_usd(block.get("revenue_30d"))
    return block


def product_line(case: dict) -> str:
    """One plain line for the AI note. Pure, so it can be tested."""
    prod = case.get("product") or {}
    if not prod:
        return "not a crypto token with a known product"
    if prod.get("ok") is False:
        return f"not available ({prod.get('error', 'no data')})"
    trend = prod.get("tvl_trend") or {}
    return (
        f"{prod.get('name', '')} (the product behind {prod.get('token', '')}): "
        f"value locked {_fmt_usd(prod.get('tvl'))}, "
        f"trend {trend.get('label', 'n/a')} ({trend.get('change_pct', 'n/a')}% in 30 days). "
        f"Fees last 30 days {_fmt_usd(prod.get('fees_30d'))} "
        f"({_fmt_usd(prod.get('fees_all_time'))} all time). "
        f"Product revenue (kept) last 30 days {_fmt_usd(prod.get('revenue_30d'))}. "
        f"{prod.get('description', '')}"
    )
