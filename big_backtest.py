"""Big random backtest: rules system vs AI, across many dates and stocks.

For each trial: a fixed date pair (call -> check) and one random draw of
tickers from the backtest pool. The rules call uses only data up to the
call date (backtest.run_backtest, same seed, so the same names are scored).
Then the AI gets a SHORT, BLINDED fact sheet: no ticker, no company name,
no later price. It must still say best long / not a long: the AI looks for
undervalued stocks that can rise over the next five to ten years. It is
long-only and never gives a short view.
Keeping the prompt short also keeps it inside the AI provider limits.

Usage: .venv/bin/python big_backtest.py <first_trial> <count>
Rows are appended to docs/big_backtest/all_calls.csv as they finish, so a
timeout loses nothing. Trial specs are fixed by RNG_SEED, so slices agree.
"""
from __future__ import annotations

import csv
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "01_research_terminal"))

import backtest as BT          # noqa: E402
import ai_note                 # noqa: E402

OUT_DIR = ROOT / "docs" / "big_backtest"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CSV_PATH = OUT_DIR / "all_calls.csv"
ETF_SET = set(BT.ETF_UNIVERSE)
RNG_SEED = 20261214

DATE_PAIRS = [
    ("2008-03-10", "2009-03-09"),
    ("2010-06-29", "2013-06-28"),
    ("2015-06-29", "2018-06-29"),
    ("2018-06-29", "today"),
    ("2020-03-23", "2021-03-23"),
    ("2020-12-31", "today"),
    ("2022-06-29", "today"),
    ("2012-06-29", "today"),
    ("2004-06-29", "2007-06-28"),
    ("2023-06-29", "today"),
    ("2008-09-15", "2010-09-14"),
    ("2019-06-28", "2022-06-29"),
]
NTrials = len(DATE_PAIRS)


def trial_specs():
    """Fixed list: (call, check, n, pick_seed) for all 12 trials."""
    rng = random.Random(RNG_SEED)
    specs = []
    for i in range(NTrials):
        call, check = DATE_PAIRS[i]
        n = rng.choice([10, 10, 12])
        pick_seed = rng.randrange(1, 10**9)
        specs.append((call, check, n, pick_seed))
    return specs


def money(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "n/a"
    if x != x:
        return "n/a"
    for cut, word in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million")):
        if abs(x) >= cut:
            return f"{x / cut:,.1f} {word}"
    return f"{x:,.0f}"


def ai_facts(det, fund):
    """Short blinded fact sheet. No ticker, no name, no later data."""
    is_etf = det["ticker"] in ETF_SET
    lines = [
        f"Type: {'ETF (a fund holding many companies)' if is_etf else 'single company'}",
        f"Sector: {det.get('sector') or 'unknown'} ({det.get('sector_class') or 'unknown'} class)",
        f"Size: {det.get('size') or 'unknown'}",
        f"Price on the call date: {det.get('price_2018')}",
        f"Rules score: {int(det.get('score') or 0):+d}. Rules call: {det.get('call')}.",
        "Checks (points already added):",
    ]
    for f in det.get("factors", []):
        lines.append(f"- {f[0]}: {int(f[1]):+d} ({f[2]})")
    if fund and not is_etf:
        lines.append(
            f"Revenue: {money(fund.get('revenue_prev'))} then {money(fund.get('revenue'))}."
        )
        eb, da = fund.get("ebit"), fund.get("da")
        ebitda = None
        try:
            if eb is not None and da is not None and float(eb) == float(eb) and float(da) == float(da):
                ebitda = float(eb) + float(da)
        except (TypeError, ValueError):
            pass
        lines.append(f"Free cash flow: {money(fund.get('fcf'))}. Net income: {money(fund.get('net_income'))}.")
        lines.append(f"EBITDA: {money(ebitda)}.")
        debt, cash = fund.get("debt"), fund.get("cash")
        try:
            nd = float(debt) - (float(cash) if cash is not None and float(cash) == float(cash) else 0.0)
            lines.append(f"Net debt: {money(nd)}.")
        except (TypeError, ValueError):
            pass
    lines.append(f"Business trend: {det.get('business_trend', 'n/a')}. Stock trend: {det.get('stock_trend', 'n/a')}.")
    return "\n".join(str(x) for x in lines)


AI_PROMPT = """ facts about one investment as they were on a past date.
Judge from these facts only. You are NOT told the name. Do not try to guess
what happened later. Think about five to ten years.

{FACTS}

You are long-only. Find the best long-term investments: is this stock
undervalued, and will the price go up over the next five to ten years?
Never give a short view and never suggest a short sale.
First line exactly: "My view: best long / not a long - <main reason>".
For an ETF say best long. 100 words max."""


def ask_ai(prompt):
    """Ask with retries on the provider rate limit (429)."""
    wait = 20
    for attempt in range(5):
        try:
            ans = ai_note.ask(prompt, timeout=40)
        except Exception as exc:
            ans = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        if ans.get("ok"):
            return ans
        if ans.get("rate_limited") and attempt < 4:
            print(f"    AI rate limited, waiting {wait}s...", flush=True)
            time.sleep(wait)
            wait *= 2
            continue
        return ans
    return {"ok": False, "error": "rate limited after retries"}


def parse_ai_view(text):
    if not text:
        return "no answer", ""
    first = text.strip().splitlines()[0] if text.strip() else ""
    low = first.lower()
    whole = text.lower()
    if "best long" in low or "good long" in low:
        return "long", first
    if ("not a long" in low or "not a long" in whole
            or "stay away" in low or "stay away" in whole):
        return "away", first
    if "best long" in whole or "good long" in whole:
        return "long", first
    return "unclear", first


FIELDS = ["trial", "call_date", "check_on", "ticker", "type", "sector",
          "rules_call", "score", "stock_return", "vs_sp", "our_return",
          "ai_view", "ai_our", "ai_reason"]


def run_trial(idx, call_date, check_on, n, pick_seed, fh, writer):
    print(f"\n=== Trial {idx+1}: call {call_date} -> check {check_on} (n={n}, seed={pick_seed}) ===", flush=True)
    call_date, check_on = BT.clamp_dates(call_date, check_on)
    stocks, etfs = BT.pick_tickers(pick_seed, n)
    tickers = sorted(stocks + etfs)
    etf_set = set(etfs)
    panel = BT.price_panel(tickers)
    if check_on != "today":
        panel = panel.loc[:check_on]
    bench = panel["^GSPC"].dropna()
    bench_cut = bench.loc[:call_date]
    sp_ret = float(bench.iloc[-1] / bench_cut.iloc[-1] - 1) if len(bench) and len(bench_cut) else 0.0
    from datetime import date as _date, timedelta as _td
    import yfinance as yf
    call_d = _date.fromisoformat(call_date)
    win_start = (call_d - _td(days=10)).isoformat()
    win_end = (call_d + _td(days=7)).isoformat()
    try:
        hist = yf.Ticker("^TNX").history(start=win_start, end=win_end, auto_adjust=True)["Close"]
        hist = hist[hist.index.strftime("%Y-%m-%d") <= call_date]
        rf = float(hist.iloc[-1]) / 100 if len(hist) else 0.029
    except Exception:
        rf = 0.029
    cut = panel.loc[:call_date]
    judged = []
    for tk in tickers:
        if tk not in cut.columns:
            print(f"  {tk}: missing (no price)", flush=True); continue
        series = cut[tk].dropna()
        if len(series) < 120 or series.iloc[0] <= 0:
            print(f"  {tk}: missing (short history)", flush=True); continue
        try:
            if tk in etf_set:
                det = BT.decide_etf(tk, series, bench_cut)
            else:
                try:
                    fund0 = BT.fundamentals(tk, call_date)
                except Exception:
                    fund0 = {}
                det = BT.decide(tk, series, bench_cut, fund0, rf)
        except Exception as exc:
            print(f"  {tk}: skipped (scoring error: {type(exc).__name__})", flush=True); continue
        now = panel[tk].dropna()
        if not len(now):
            print(f"  {tk}: missing (no later price)", flush=True); continue
        ret = float(now.iloc[-1] / det["price_2018"] - 1)
        judged.append((tk, det, ret))
    print("Judged:", ", ".join(t for t, _, _ in judged), flush=True)
    fund_cache = {}

    def get_fund(tk):
        if tk in etf_set:
            return {}
        if tk not in fund_cache:
            try:
                fund_cache[tk] = BT.fundamentals(tk, call_date)
            except Exception:
                fund_cache[tk] = {}
        return fund_cache[tk]

    for tk, det, stock_ret in judged:
        fund = get_fund(tk)
        vs_sp = stock_ret - sp_ret
        rules_call = "Long" if det["call"] == "Long" else "Avoid"
        our_ret = stock_ret if rules_call == "Long" else 0.0
        prompt = "Here are" + AI_PROMPT.replace("{FACTS}", ai_facts(det, fund))
        ans = ask_ai(prompt)
        if ans.get("ok"):
            ai_view, ai_reason = parse_ai_view(ans.get("text", ""))
        else:
            ai_view, ai_reason = "failed", str(ans.get("error", ""))[:120]
        ai_our = stock_ret if ai_view == "long" else 0.0
        row = {
            "trial": idx + 1, "call_date": call_date, "check_on": check_on,
            "ticker": tk, "type": ("ETF" if tk in etf_set else "Stock"), "sector": det.get("sector", ""),
            "rules_call": rules_call, "score": int(det["score"]),
            "stock_return": round(stock_ret, 6), "vs_sp": round(vs_sp, 6),
            "our_return": round(our_ret, 6),
            "ai_view": ai_view, "ai_our": round(ai_our, 6),
            "ai_reason": ai_reason[:160],
        }
        writer.writerow(row)
        fh.flush()
        print(f"  {tk:8s} rules={rules_call:5s} ({int(det['score']):+d}) stock {stock_ret:+.1%} "
              f"| AI={ai_view:7s} | rules {our_ret:+.1%}, AI {ai_our:+.1%}", flush=True)
        time.sleep(1.5)
    n_long = sum(1 for _, d, _ in judged if d["call"] == "Long")
    n_avoid = len(judged) - n_long
    long_right = sum(1 for _, d, ret in judged if d["call"] == "Long" and ret > 0)
    avoid_right = sum(1 for _, d, ret in judged if d["call"] != "Long" and ret < 0)
    print(f"  trial summary: longs {n_long} ({long_right} right), avoids {n_avoid} ({avoid_right} right)", flush=True)


def main():
    start = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    specs = trial_specs()
    new_file = not CSV_PATH.exists() or CSV_PATH.stat().st_size == 0
    # If starting again from trial 0 explicitly, caller clears the CSV first.
    fh = open(CSV_PATH, "a", newline="")
    writer = csv.DictWriter(fh, fieldnames=FIELDS)
    if new_file:
        writer.writeheader()
        fh.flush()
    for idx in range(start, min(start + count, NTrials)):
        call, check, n, seed = specs[idx]
        run_trial(idx, call, check, n, seed, fh, writer)
    fh.close()
    print(f"\nDone trials {start+1}..{min(start+count, NTrials)}. Rows in {CSV_PATH}", flush=True)


if __name__ == "__main__":
    main()
