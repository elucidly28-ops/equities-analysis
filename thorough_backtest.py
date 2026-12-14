"""Thorough random backtest: many random dates, random stocks, rules only (AI off).

For each trial: pick a random call date (2004-2024, month-end-ish trading day),
a random check (3 months to 5 years later, or today), and 10 random names via
BT.pick_tickers(seed) (7-8 stocks + 2-3 ETFs from the 309 pool). Score each name
point-in-time with BT.decide / BT.decide_etf (no data after the call date),
including the market check and breadth votes from the 250-row cutoff panel.
Write one CSV row per scored call. Resumable: rows already in the CSV are skipped.

Usage: .venv/bin/python thorough_backtest.py [n_trials] [seed_base]
"""
from __future__ import annotations

import csv
import random
import statistics as st
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "01_research_terminal"))
import backtest as BT  # noqa: E402

OUT_DIR = ROOT / "docs" / "big_backtest"
CSV_PATH = OUT_DIR / "thorough_calls.csv"
ETF_SET = set(BT.ETF_UNIVERSE)

FIELDS = ["trial", "seed", "call_date", "check_on", "ticker", "kind", "score",
          "call", "market_regime", "base_regime", "breadth_good", "breadth_bad",
          "price_then", "price_check", "stock_ret_pct", "pnl_pct", "win",
          "sp_ret_pct"]


def rf_at(call_date: str) -> float:
    import yfinance as yf
    call_d = date.fromisoformat(call_date)
    try:
        hist = yf.Ticker("^TNX").history(
            start=(call_d - timedelta(days=10)).isoformat(),
            end=(call_d + timedelta(days=7)).isoformat(), auto_adjust=True)["Close"]
        hist = hist[hist.index.strftime("%Y-%m-%d") <= call_date]
        return float(hist.iloc[-1]) / 100 if len(hist) else 0.029
    except Exception:
        return 0.029


def done_keys() -> set:
    if not CSV_PATH.exists() or CSV_PATH.stat().st_size == 0:
        return set()
    keys = set()
    with open(CSV_PATH, newline="") as fh:
        for row in csv.DictReader(fh):
            keys.add((row["trial"], row["ticker"]))
    return keys


def load_breadth_panel():
    import yfinance as yf
    tickers = list(BT.BREADTH_TICKERS) + ["^TNX", "^IRX"]
    raw = yf.download(tickers, start="1999-01-01", auto_adjust=True, progress=False)
    return raw["Close"].dropna(how="all")


def breadth_at(bpanel, call_date: str) -> dict:
    signs = BT.breadth_map(bpanel, call_date) or {}
    try:
        sub = bpanel.loc[:call_date]
        if "^TNX" in sub.columns and "^IRX" in sub.columns:
            ten = sub["^TNX"].dropna()
            two = sub["^IRX"].dropna()
            if len(ten) and len(two):
                signs["yield_curve"] = float(ten.iloc[-1] - two.iloc[-1])
    except Exception:
        pass
    return signs


def make_trials(n_trials: int, seed_base: int):
    rng = random.Random(20261214)
    specs = []
    for t in range(1, n_trials + 1):
        year = rng.randint(2004, 2024)
        month = rng.randint(1, 12)
        day = rng.randint(1, 28)
        call_date = date(year, month, day).isoformat()
        horizon_days = rng.choice([95, 180, 270, 365, 550, 730, 1095, 1460, 1825, 0])
        if horizon_days == 0:
            check_on = "today"
        else:
            check_on = (date(year, month, day) + timedelta(days=horizon_days)).isoformat()
        seed = seed_base + t * 7919
        specs.append({"trial": t, "seed": seed, "call_date": call_date,
                      "check_on": check_on})
    return specs


def score_trial(spec, fh, writer, done, bpanel):
    call_date, check_on = BT.clamp_dates(spec["call_date"], spec["check_on"])
    signs = breadth_at(bpanel, call_date)
    vote = BT.R.regime_from_breadth(signs) if hasattr(BT, "R") else None
    stocks, etfs = BT.pick_tickers(spec["seed"], 10)
    tickers = sorted(stocks + etfs)
    etf_set = set(etfs)
    print(f"\n=== Trial {spec['trial']}: {call_date} -> {check_on} seed={spec['seed']} ===", flush=True)
    print(f"  names: {tickers}", flush=True)
    print(f"  breadth signs: {signs}", flush=True)
    try:
        panel = BT.price_panel(tickers)
    except Exception as exc:
        print(f"  panel failed: {type(exc).__name__}: {exc}", flush=True)
        return 0, len(tickers)
    if check_on != "today":
        panel = panel.loc[:check_on]
    bench = panel["^GSPC"].dropna()
    bench_cut = bench.loc[:call_date]
    rf = rf_at(call_date)
    cut = panel.loc[:call_date]
    scored = skipped = 0
    for tk in tickers:
        if (str(spec["trial"]), tk) in done:
            continue
        kind = "etf" if tk in etf_set else "stock"
        if tk not in cut.columns:
            print(f"  {tk}: SKIPPED no price", flush=True); skipped += 1; continue
        series = cut[tk].dropna()
        if len(series) < 120 or series.iloc[0] <= 0:
            print(f"  {tk}: SKIPPED short history ({len(series)})", flush=True); skipped += 1; continue
        try:
            if kind == "etf":
                det = BT.decide_etf(tk, series, bench_cut, breadth=signs)
            else:
                try:
                    fund = BT.fundamentals(tk, call_date)
                except Exception:
                    fund = {}
                det = BT.decide(tk, series, bench_cut, fund, rf, breadth=signs)
        except Exception as exc:
            print(f"  {tk}: SKIPPED {type(exc).__name__}: {exc}", flush=True); skipped += 1; continue
        now = panel[tk].dropna()
        if not len(now):
            print(f"  {tk}: SKIPPED no later price", flush=True); skipped += 1; continue
        entry = float(det["price_2018"])
        exit_px = float(now.iloc[-1])
        ret = exit_px / entry - 1
        pnl = ret if det["call"] == "Long" else -ret
        sp_ret = float(bench.iloc[-1] / bench_cut.iloc[-1] - 1) if len(bench_cut) else 0.0
        mkt = det.get("market") or {}
        writer.writerow({
            "trial": spec["trial"], "seed": spec["seed"], "call_date": call_date,
            "check_on": check_on, "ticker": tk, "kind": kind,
            "score": det.get("score"), "call": det["call"],
            "market_regime": det.get("market_regime", "?"),
            "base_regime": mkt.get("regime", "?") if isinstance(mkt, dict) else "?",
            "breadth_good": (vote or {}).get("votes_good", ""),
            "breadth_bad": (vote or {}).get("votes_bad", ""),
            "price_then": round(entry, 4), "price_check": round(exit_px, 4),
            "stock_ret_pct": round(ret * 100, 2), "pnl_pct": round(pnl * 100, 2),
            "win": "yes" if pnl > 0 else "no",
            "sp_ret_pct": round(sp_ret * 100, 2),
        })
        fh.flush()
        scored += 1
        print(f"  {tk:8s} {kind:5s} {det['call']:5s} ({int(det.get('score', 0)):+d}) "
              f"mkt={det.get('market_regime','?'):7s} stock {ret*100:+.1f}% pnl {pnl*100:+.1f}%", flush=True)
    print(f"  trial {spec['trial']} done: scored={scored} skipped={skipped}", flush=True)
    return scored, skipped


def summarize(rows):
    def stats(sub, label):
        if not sub:
            print(f"{label}: n=0"); return
        pnl = [float(r["pnl_pct"]) / 100 for r in sub]
        wins = sum(1 for x in pnl if x > 0)
        gp = sum(x for x in pnl if x > 0)
        gl = abs(sum(x for x in pnl if x < 0))
        pf_txt = f"{gp/gl:.2f}" if gl > 0 else "n/a"
        print(f"{label}: n={len(sub)} wins={wins} win%={100*wins/len(sub):.1f} "
              f"avg={100*sum(pnl)/len(pnl):+.1f}% median={100*st.median(pnl):+.1f}% "
              f"best={100*max(pnl):+.1f}% worst={100*min(pnl):+.1f}% profit_factor={pf_txt}")

    print(f"\n===== SUMMARY n={len(rows)} =====")
    stats(rows, "ALL")
    for c in ("Long", "Short"):
        stats([r for r in rows if r["call"] == c], c)
    stats([r for r in rows if r["call"] == "Long" and r["kind"] == "stock"], "Long stocks")
    stats([r for r in rows if r["call"] == "Long" and r["kind"] == "etf"], "Long ETFs")
    print("Regimes:", dict(Counter(r["market_regime"] for r in rows)))
    print("Kinds:", dict(Counter(r["kind"] for r in rows)))
    settled = [r for r in rows if r["base_regime"] != r["market_regime"]]
    print(f"Calls where breadth settled the market (base != final): {len(settled)}")
    # score bands
    def band(s):
        try: s = int(float(s))
        except Exception: return "?"
        if s <= -5: return "<=-5"
        if s <= -2: return "-4..-2"
        if s <= 1: return "-1..+1"
        if s <= 3: return "+2..+3"
        return ">=+4"
    for b in ["<=-5", "-4..-2", "-1..+1", "+2..+3", ">=+4"]:
        stats([r for r in rows if band(r["score"]) == b], f"Score {b}")
    # by decade-ish trial block
    trials = sorted({int(r["trial"]) for r in rows})
    print(f"Trials: {len(trials)}  dates: {min(r['call_date'] for r in rows)} .. {max(r['call_date'] for r in rows)}")
    # risk stats + random luck test on the whole set (skill formulas)
    rets = [float(r["pnl_pct"]) / 100 for r in rows]
    stock_rets = [float(r["stock_ret_pct"]) / 100 for r in rows]
    calls = [r["call"] for r in rows]
    rs = BT.risk_stats(rets)
    print(f"Risk (ALL, per-call): Sharpe={rs['sharpe']} Sortino={rs['sortino']} "
          f"max_drawdown={rs['max_drawdown']} (risk-free 0%, trade returns, not daily)")
    for c in ("Long", "Short"):
        sub = [float(r["pnl_pct"]) / 100 for r in rows if r["call"] == c]
        if len(sub) >= 3:
            s2 = BT.risk_stats(sub)
            print(f"Risk ({c}): Sharpe={s2['sharpe']} Sortino={s2['sortino']} max_drawdown={s2['max_drawdown']}")
    rt = BT.random_calls_test(rets, stock_rets, calls, n_runs=1000, seed=0)
    print(f"Random test: real_mean={rt['real_mean']} median={rt['median']} "
          f"p5={rt['p5']} p95={rt['p95']} p_value={rt['p_value']} "
          f"share_beating={rt['share_beating']} verdict={rt['verdict']}")
    # worst losing shorts and best calls
    def top(sub, key, rev, label, n=8):
        print(f"\n{label}:")
        for r in sorted(sub, key=key, reverse=rev)[:n]:
            print(f"  trial {r['trial']} {r['call_date']} {r['ticker']:8s} {r['call']:5s} "
                  f"score {r['score']} stock {float(r['stock_ret_pct']):+.1f}% pnl {float(r['pnl_pct']):+.1f}%")
    top(rows, lambda r: float(r["pnl_pct"]), True, "Best calls by profit")
    top(rows, lambda r: float(r["pnl_pct"]), False, "Worst calls by loss")
    sp = [float(r["sp_ret_pct"]) for r in rows]
    if sp:
        print(f"\nS&P 500 over same windows: avg {sum(sp)/len(sp):+.1f}% (each call window)")


def main():
    n_trials = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    seed_base = int(sys.argv[2]) if len(sys.argv) > 2 else 900000
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    done = done_keys()
    bpanel = load_breadth_panel()
    specs = make_trials(n_trials, seed_base)
    new_file = not CSV_PATH.exists() or CSV_PATH.stat().st_size == 0
    with open(CSV_PATH, "a", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        if new_file:
            writer.writeheader(); fh.flush()
        for spec in specs:
            score_trial(spec, fh, writer, done, bpanel)
    with open(CSV_PATH, newline="") as fh:
        rows = list(csv.DictReader(fh))
    summarize(rows)


if __name__ == "__main__":
    main()
