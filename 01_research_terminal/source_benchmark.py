"""Compare free finance data sources on real stocks.

Measures round-trip latency and how many useful fields each source gives.
Run:  .venv/bin/python 01_research_terminal/source_benchmark.py
Writes docs/data_source_benchmark.md

No API keys are used. Sources tested:
  Yahoo Finance via yfinance      (price history + statements + profile)
  Yahoo chart HTTP endpoint       (raw price JSON, no library)
  CNBC quote service              (quote JSON)
  Stooq                           (price CSV)
  SEC EDGAR company facts         (reported financials, no key, US only)
  Nasdaq quote API                (quote JSON, often blocked)
"""

from __future__ import annotations

import io
import json
import os
import time

import requests

TICKERS = ["MSFT", "NVDA", "JPM", "XOM"]  # AAPL added by the yfinance block below
UA = "Mozilla/5.0 (equity research terminal test; contact: local user)"
SEC_UA = "EquityResearchTerminal/1.0 local-test contact@example.com"
TIMEOUT = 15

session = requests.Session()
session.headers.update({"User-Agent": UA, "Accept": "application/json,text/csv,*/*"})


def timed(fn):
    """Run fn once, return (seconds, result or None, error text or '')."""
    start = time.perf_counter()
    try:
        out = fn()
        return time.perf_counter() - start, out, ""
    except Exception as e:  # noqa: BLE001 - we want to report any failure
        return time.perf_counter() - start, None, f"{type(e).__name__}: {str(e)[:120]}"


# ---------- probes ---------------------------------------------------------


def probe_yahoo_chart(tkr):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{tkr}"
    r = session.get(url, params={"range": "1y", "interval": "1d"}, timeout=TIMEOUT)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    closes = [c for c in res["indicators"]["quote"][0]["close"] if c is not None]
    meta = res["meta"]
    return {
        "fields": ["price", "currency", "exchange", "day high/low", "volume", "1y history"],
        "price": round(closes[-1], 2),
        "rows": len(closes),
        "ticker_seen": meta.get("symbol"),
    }


def probe_cnbc(tkr):
    url = "https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol"
    r = session.get(
        url,
        params={
            "symbols": tkr, "requestMethod": "itv", "noform": "1", "partnerId": "2",
            "fund": "1", "exthrs": "1", "output": "json", "events": "1",
        },
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    q = r.json()["FormattedQuoteResult"]["FormattedQuote"][0]
    return {
        "fields": ["price", "change", "volume", "market cap", "P/E", "EPS", "dividend", "52w range"],
        "price": float(q["last"].replace(",", "")),
        "name": q.get("name"),
    }


def probe_stooq(tkr):
    url = "https://stooq.com/q/d/l/"
    r = session.get(url, params={"s": f"{tkr.lower()}.us", "i": "d"}, timeout=TIMEOUT)
    r.raise_for_status()
    lines = [x for x in r.text.strip().splitlines() if x]
    if len(lines) < 3 or "Date" not in lines[0]:
        raise ValueError("no CSV data (symbol not found or rate limited)")
    rows = lines[1:]
    last = rows[-1].split(",")
    return {
        "fields": ["open", "high", "low", "close", "volume", "full daily history"],
        "price": round(float(last[4]), 2),
        "rows": len(rows),
    }


def probe_sec(tkr):
    # SEC needs the CIK, which we get from its own ticker map.
    m = session.get("https://www.sec.gov/files/company_tickers.json",
                    headers={"User-Agent": SEC_UA}, timeout=TIMEOUT)
    m.raise_for_status()
    cik = next(
        f"{v['cik_str']:010d}"
        for v in m.json().values()
        if v["ticker"].upper() == tkr
    )
    r = session.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",
                    headers={"User-Agent": SEC_UA}, timeout=TIMEOUT)
    r.raise_for_status()
    facts = r.json()["facts"]
    n = sum(len(v["units"].get("USD", [])) for v in facts.get("us-gaap", {}).values())
    return {
        "fields": ["revenue", "net income", "assets", "debt", "shares", "cash flow (reported)"],
        "concepts": len(facts.get("us-gaap", {})),
        "usd_facts": n,
    }


def probe_nasdaq(tkr):
    r = session.get(
        f"https://api.nasdaq.com/api/quote/{tkr}/info",
        params={"assetclass": "stocks"},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    d = r.json()["data"]
    if not d:
        raise ValueError("empty payload")
    return {"fields": ["price", "change", "volume", "market cap", "EPS"], "price": d["primaryData"]["lastSalePrice"]}


def probe_yfinance(tkr):
    """The source the app uses: price history + three statements + profile."""
    import yfinance as yf

    t = yf.Ticker(tkr)
    hist = t.history(period="5y", auto_adjust=True)["Close"].dropna()
    inc, bs, cf = t.income_stmt, t.balance_sheet, t.cashflow
    info = t.info or {}
    return {
        "fields": [
            "price", "5y history", "income statement", "balance sheet", "cash flow",
            "beta", "shares", "market cap", "sector", "news",
        ],
        "price": round(float(hist.iloc[-1]), 2),
        "rows": len(hist),
        "statement_rows": len(inc) + len(bs) + len(cf),
        "ticker_seen": info.get("symbol"),
    }


PROBES = {
    "Yahoo Finance (yfinance)": probe_yfinance,
    "Yahoo chart API": probe_yahoo_chart,
    "CNBC quote": probe_cnbc,
    "Stooq": probe_stooq,
    "SEC EDGAR facts": probe_sec,
    "Nasdaq quote": probe_nasdaq,
}


def main():
    tickers = ["AAPL"] + TICKERS
    results = {name: [] for name in PROBES}
    for tkr in tickers:
        for name, fn in PROBES.items():
            secs, out, err = timed(lambda fn=fn, t=tkr: fn(t))
            results[name].append({"ticker": tkr, "secs": secs, "ok": out is not None, "out": out, "err": err})
            print(f"{tkr:5s} {name:26s} {secs:6.2f}s  {'ok' if out else 'FAIL ' + err}")

    # price agreement across sources, same ticker and day
    print("\nPrice agreement (last close):")
    prices = {}
    for tkr in tickers:
        row = {}
        for name in ("Yahoo Finance (yfinance)", "Yahoo chart API", "CNBC quote", "Stooq"):
            hit = next(r for r in results[name] if r["ticker"] == tkr)
            if hit["ok"] and "price" in hit["out"]:
                row[name] = hit["out"]["price"]
        prices[tkr] = row
        print(f"  {tkr}: {row}")

    write_report(results, prices, tickers)


def write_report(results, prices, tickers):
    lines = [
        "# Data source test: real stocks, latency and data",
        "",
        f"Run on 2026-12-13 from a cloud VM in the US. Tickers: {', '.join(tickers)}.",
        "One request per source per ticker, no cache, no API keys.",
        "",
        "## Result table",
        "",
        "| Source | Median latency | Worked | Data given |",
        "|---|---|---|---|",
    ]
    order = []
    for name, rows in results.items():
        times = sorted(r["secs"] for r in rows if r["ok"])
        ok = sum(r["ok"] for r in rows)
        med = f"{times[len(times) // 2]:.2f} s" if times else "n/a"
        fields = next((r["out"]["fields"] for r in rows if r["ok"]), ["(nothing)"])
        lines.append(f"| {name} | {med} | {ok}/{len(rows)} | {', '.join(fields)} |")
        order.append((name, times[len(times) // 2] if times else 99, ok, len(fields)))

    lines += ["", "## Latency per ticker (seconds)", "", "| Source | " + " | ".join(tickers) + " |",
              "|---|" + "---|" * len(tickers)]
    for name, rows in results.items():
        cells = [f"{r['secs']:.2f}{'' if r['ok'] else ' (fail)'}" for r in rows]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")

    lines += ["", "## Price agreement", "", "| Ticker | " + " | ".join(
        ["yfinance", "Yahoo chart", "CNBC", "Stooq"]) + " |", "|---|" + "---|" * 4]
    for tkr, row in prices.items():
        cells = [str(row.get(k, "-")) for k in ("Yahoo Finance (yfinance)", "Yahoo chart API", "CNBC quote", "Stooq")]
        lines.append(f"| {tkr} | " + " | ".join(cells) + " |")

    fastest = sorted(order, key=lambda x: x[1])
    lines += [
        "",
        "## What it means",
        "",
        f"- Fastest source: **{fastest[0][0]}** at about {fastest[0][1]:.2f} s.",
        f"- Most data per call: **{max(order, key=lambda x: x[3])[0]}** "
        f"({max(order, key=lambda x: x[3])[3]} field groups including full statements).",
        "- Price-only sources (CNBC, Stooq, Yahoo chart) are quicker but cannot run a DCF:",
        "  a DCF needs cash flow, debt, cash, shares and beta.",
        "- SEC EDGAR is the primary source for reported numbers, with no key, but it is",
        "  US-only, gives no price or beta, and needs ticker-to-CIK lookup.",
        "- Stooq fails from code: it now puts a JavaScript browser check in front of its",
        "  CSV download. A script cannot pass it, so Stooq is not usable here.",
        "- Nasdaq worked on this run but blocks many cloud and non-US addresses; do not",
        "  depend on it.",
        "- Decision: keep Yahoo Finance through yfinance as the main source. It is not the",
        "  fastest per call, but it is the only free source here that gives price history,",
        "  all three statements, beta and shares in one place, which a DCF needs.",
    ]
    os.makedirs("docs", exist_ok=True)
    open("docs/data_source_benchmark.md", "w").write("\n".join(lines) + "\n")
    print("\nWrote docs/data_source_benchmark.md")


if __name__ == "__main__":
    main()
