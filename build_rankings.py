"""Build the saved stock tier list for the Tier list tab.

Run from the repo root:
    .venv/bin/python build_rankings.py

The script fetches Yahoo Finance data for every stock in backtest.UNIVERSE,
saves the raw rows, then ranks them with rankings.rank_stocks and writes
01_research_terminal/data/stock_rankings.json.

Use --from-raw PATH to skip the network and rank a saved raw JSON file:
    .venv/bin/python build_rankings.py --from-raw 01_research_terminal/data/stock_rankings_raw.json
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TERMINAL_DIR = ROOT / "01_research_terminal"
if str(TERMINAL_DIR) not in sys.path:
    sys.path.insert(0, str(TERMINAL_DIR))

import backtest as BT  # noqa: E402
import yfinance as yf  # noqa: E402

DATA_DIR = TERMINAL_DIR / "data"
RAW_PATH = DATA_DIR / "stock_rankings_raw.json"
OUT_PATH = DATA_DIR / "stock_rankings.json"

MAX_WORKERS = 10
SUMMARY_LIMIT = 600

# Tickers in the backtest pool that now trade under a new symbol.
TICKER_ALIASES = {
    "FLT": "CPAY",   # FleetCor -> Corpay
    "GPS": "GAP",    # Gap Inc changed its ticker
    "WYN": "TNL",    # Wyndham Worldwide -> Travel + Leisure
}


def _num(value):
    """Float or None. NaN, inf and odd strings become None."""
    if value is None or isinstance(value, bool):
        return None
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(x):
        return None
    return x


def _first(info: dict, *keys):
    """First key in *keys* that holds a usable value."""
    for key in keys:
        value = info.get(key)
        if value is not None and value != "":
            return value
    return None


def _dividend_yield(info: dict, price) -> float | None:
    """Dividend yield as a fraction.

    In yfinance 1.8 info['dividendYield'] is a percent (AAPL returns 0.33 for
    0.33%). Prefer dividendRate / price, then the trailing yield, which are
    already fractions. Fall back to the percent field.
    """
    rate = _num(info.get("dividendRate"))
    if rate is not None and price and price > 0:
        return rate / price
    trailing = _num(info.get("trailingAnnualDividendYield"))
    if trailing is not None:
        return trailing
    raw = _num(info.get("dividendYield"))
    if raw is None:
        return None
    return raw / 100.0 if raw > 0.1 else raw


def _text(value, limit: int | None = None):
    if value is None:
        return ""
    text = " ".join(str(value).split())
    if limit and len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def map_info(ticker: str, info: dict) -> dict:
    """Map one Yahoo info dict to the raw ranking row schema."""
    info = info or {}
    price = _num(_first(info, "currentPrice", "regularMarketPrice", "previousClose"))
    market_cap = _num(info.get("marketCap"))
    fcf = _num(info.get("freeCashflow"))
    fcf_yield = fcf / market_cap if fcf is not None and market_cap and market_cap > 0 else None

    target = _num(info.get("targetMeanPrice"))
    target_upside = target / price - 1.0 if target is not None and price and price > 0 else None

    employees = _num(info.get("fullTimeEmployees"))
    if employees is not None:
        employees = int(employees)

    # yfinance returns debtToEquity as a percent (for example 84.3). Keep the
    # raw percent too, so a reader can tell where the ratio came from.
    debt_raw = _num(info.get("debtToEquity"))
    debt_ratio = debt_raw / 100.0 if debt_raw is not None else None

    return {
        "ticker": ticker.upper(),
        "name": _text(_first(info, "longName", "shortName")) or ticker.upper(),
        "sector": _text(info.get("sector")),
        "industry": _text(info.get("industry")),
        "price": price,
        "market_cap": market_cap,
        "currency": _text(info.get("currency")) or "USD",
        "pe_trailing": _num(info.get("trailingPE")),
        "pe_forward": _num(info.get("forwardPE")),
        "peg": _num(_first(info, "trailingPegRatio", "pegRatio")),
        "ev_ebitda": _num(info.get("enterpriseToEbitda")),
        "price_to_book": _num(info.get("priceToBook")),
        "net_margin": _num(info.get("profitMargins")),
        "ebitda_margin": _num(info.get("ebitdaMargins")),
        "operating_margin": _num(info.get("operatingMargins")),
        "gross_margin": _num(info.get("grossMargins")),
        "roe": _num(info.get("returnOnEquity")),
        "roa": _num(info.get("returnOnAssets")),
        "revenue_growth": _num(info.get("revenueGrowth")),
        "earnings_growth": _num(info.get("earningsGrowth")),
        "earnings_q_growth": _num(info.get("earningsQuarterlyGrowth")),
        "fcf": fcf,
        "fcf_yield": fcf_yield,
        "revenue": _num(info.get("totalRevenue")),
        "ebitda": _num(info.get("ebitda")),
        "net_income": _num(_first(info, "netIncomeToCommon", "netIncome")),
        "total_debt": _num(info.get("totalDebt")),
        "total_cash": _num(info.get("totalCash")),
        "debt_to_equity": debt_ratio,
        "debt_to_equity_pct": debt_raw,
        "current_ratio": _num(info.get("currentRatio")),
        "beta": _num(info.get("beta")),
        "dividend_yield": _dividend_yield(info, price),
        "target_upside": target_upside,
        "recommendation": _text(info.get("recommendationKey")),
        "analyst_count": int(_num(info.get("numberOfAnalystOpinions")) or 0) or None,
        "business_summary": _text(info.get("longBusinessSummary"), SUMMARY_LIMIT),
        "employees": employees,
        "exchange": _text(info.get("exchange")),
    }


def fetch_one(ticker: str) -> tuple[str, dict | None]:
    """Fetch one ticker from Yahoo. One retry on an error or an empty result."""
    symbol = TICKER_ALIASES.get(ticker, ticker)
    last_error = ""
    for attempt in range(2):
        try:
            info = yf.Ticker(symbol).info or {}
            if info:
                row = map_info(symbol, info)
                if row.get("sector") and row.get("market_cap") and row.get("price"):
                    return symbol, row
                last_error = "missing sector or price (no longer listed, or data is gone)"
            else:
                last_error = "empty info"
        except Exception as exc:  # network or Yahoo shape change
            last_error = f"{type(exc).__name__}: {exc}"[:120]
        if attempt == 0:
            time.sleep(0.6)
    print(f"  skipped {ticker}: {last_error}", flush=True)
    return ticker, None


def fetch_all(tickers: list[str]) -> tuple[list[dict], list[str]]:
    rows: list[dict] = []
    skipped: list[str] = []
    done = 0
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {pool.submit(fetch_one, t): t for t in tickers}
        for fut in as_completed(futures):
            ticker = futures[fut]
            try:
                _, row = fut.result()
            except Exception as exc:
                print(f"  skipped {ticker}: {type(exc).__name__}: {exc}", flush=True)
                row = None
            if row is None:
                skipped.append(ticker)
            else:
                rows.append(row)
            done += 1
            if done % 50 == 0 or done == len(tickers):
                print(f"Fetched {done}/{len(tickers)} tickers ({len(rows)} ok, {len(skipped)} skipped)", flush=True)
    rows.sort(key=lambda r: r.get("ticker", ""))
    skipped.sort()
    return rows, skipped


def _jsonable(value):
    """Recursively turn numpy and pandas values into JSON-safe values."""
    if value is None:
        return None
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(v) for v in value]
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    # numpy scalars and other number-like values
    try:
        item = value.item()
    except Exception:
        item = None
    if item is not None and item is not value:
        return _jsonable(item)
    try:
        x = float(value)
    except (TypeError, ValueError):
        return str(value)
    return x if math.isfinite(x) else None


def read_raw(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("rows", data.get("raw", []))
    if not isinstance(data, list):
        raise ValueError(f"{path} does not hold a list of raw stock rows")
    return [r for r in data if isinstance(r, dict) and r.get("ticker")]


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1, ensure_ascii=False, allow_nan=False)
        fh.write("\n")
    os.replace(tmp, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the stock tier list data file.")
    parser.add_argument(
        "--from-raw",
        metavar="PATH",
        help="Rank saved raw rows from this JSON file instead of fetching Yahoo.",
    )
    args = parser.parse_args(argv)

    tickers = sorted(set(BT.UNIVERSE))
    if args.from_raw:
        raw_path = Path(args.from_raw)
        if not raw_path.is_absolute():
            raw_path = ROOT / raw_path
        rows = read_raw(raw_path)
        have = {str(r.get("ticker", "")).upper() for r in rows}
        skipped = [t for t in tickers if t not in have]
        print(f"Loaded {len(rows)} raw rows from {raw_path}", flush=True)
    else:
        print(f"Fetching Yahoo Finance info for {len(tickers)} stocks...", flush=True)
        rows, skipped = fetch_all(tickers)
        write_json(RAW_PATH, rows)
        print(f"Saved raw rows to {RAW_PATH}", flush=True)

    if len(rows) < 300:
        print(f"Only {len(rows)} rows are usable (need at least 300). Stop.", flush=True)
        return 1

    # Imported here so the raw fetch can still run while rankings.py is being edited.
    import rankings as RK  # noqa: E402

    ranked = RK.rank_stocks(rows)
    if hasattr(ranked, "to_dict"):
        ranked = ranked.to_dict("records")
    ranked = [_jsonable(r) for r in ranked]

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "Yahoo Finance (yfinance)",
        "pool": "backtest.UNIVERSE",
        "count": len(ranked),
        "skipped": skipped,
        "unranked": [
            {"ticker": t, "reason": "No longer listed, or Yahoo has no current data"}
            for t in skipped
        ],
        "ticker_aliases": TICKER_ALIASES,
        "rows": ranked,
    }
    write_json(OUT_PATH, payload)

    tiers = Counter(str(r.get("tier", "?")) for r in ranked)
    tier_text = ", ".join(f"{tier}: {tiers[tier]}" for tier in sorted(tiers))
    print(f"Ranked {len(ranked)} stocks; skipped {len(skipped)}", flush=True)
    print(f"Tier counts: {tier_text}", flush=True)
    print(f"Wrote {OUT_PATH}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
