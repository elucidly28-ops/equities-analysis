# Data source test: real stocks, latency and data

Run on 2026-12-13 from a cloud VM in the US. Tickers: AAPL, MSFT, NVDA, JPM, XOM.
One request per source per ticker, no cache, no API keys.

## Result table

| Source | Median latency | Worked | Data given |
|---|---|---|---|
| Yahoo Finance (yfinance) | 0.68 s | 5/5 | price, 5y history, income statement, balance sheet, cash flow, beta, shares, market cap, sector, news |
| Yahoo chart API | 0.07 s | 5/5 | price, currency, exchange, day high/low, volume, 1y history |
| CNBC quote | 0.12 s | 5/5 | price, change, volume, market cap, P/E, EPS, dividend, 52w range |
| Stooq | n/a | 0/5 | (nothing) |
| SEC EDGAR facts | 0.23 s | 5/5 | revenue, net income, assets, debt, shares, cash flow (reported) |
| Nasdaq quote | 0.14 s | 5/5 | price, change, volume, market cap, EPS |

## Latency per ticker (seconds)

| Source | AAPL | MSFT | NVDA | JPM | XOM |
|---|---|---|---|---|---|
| Yahoo Finance (yfinance) | 1.23 | 0.75 | 0.53 | 0.68 | 0.55 |
| Yahoo chart API | 0.11 | 0.06 | 0.05 | 0.07 | 0.08 |
| CNBC quote | 0.15 | 0.09 | 0.08 | 0.22 | 0.12 |
| Stooq | 0.84 (fail) | 0.16 (fail) | 0.16 (fail) | 0.16 (fail) | 0.16 (fail) |
| SEC EDGAR facts | 0.53 | 0.30 | 0.15 | 0.23 | 0.12 |
| Nasdaq quote | 0.18 | 0.14 | 0.09 | 0.14 | 0.11 |

## Price agreement

| Ticker | yfinance | Yahoo chart | CNBC | Stooq |
|---|---|---|---|---|
| AAPL | 338.65 | 338.65 | 338.65 | - |
| MSFT | 439.91 | 439.91 | 439.91 | - |
| NVDA | 127.53 | 127.53 | 127.53 | - |
| JPM | 302.9 | 302.9 | 302.9 | - |
| XOM | 152.54 | 152.54 | 152.54 | - |

## What it means

- Fastest source: **Yahoo chart API** at about 0.07 s.
- Most data per call: **Yahoo Finance (yfinance)** (10 field groups including full statements).
- Price-only sources (CNBC, Stooq, Yahoo chart) are quicker but cannot run a DCF:
  a DCF needs cash flow, debt, cash, shares and beta.
- SEC EDGAR is the primary source for reported numbers, with no key, but it is
  US-only, gives no price or beta, and needs ticker-to-CIK lookup.
- Stooq fails from code: it now puts a JavaScript browser check in front of its
  CSV download. A script cannot pass it, so Stooq is not usable here.
- Nasdaq worked on this run but blocks many cloud and non-US addresses; do not
  depend on it.
- Decision: keep Yahoo Finance through yfinance as the main source. It is not the
  fastest per call, but it is the only free source here that gives price history,
  all three statements, beta and shares in one place, which a DCF needs.
