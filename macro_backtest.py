"""Re-score the old 188-call backtest with the NEW macro-aware rules.

Reads docs/big_backtest/merged_rules_calls.csv for the exact
(trial, call_date, check_on, ticker) list and old calls, then re-scores
each ticker with the current backtest.decide / decide_etf (which now run
the market check first). AI is OFF. Crashers are skipped and counted.
Rows are appended/flushed to docs/big_backtest/macro_calls.csv as they go,
so re-running resumes (already-done trial+ticker pairs are skipped).

Usage: .venv/bin/python macro_backtest.py [trial ...]   # no args = all trials
"""
from __future__ import annotations

import csv
import sys
from datetime import date as _date, timedelta as _td
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "01_research_terminal"))
import backtest as BT  # noqa: E402

OUT_DIR = ROOT / "docs" / "big_backtest"
OLD_CSV = OUT_DIR / "merged_rules_calls.csv"
CSV_PATH = OUT_DIR / "macro_calls.csv"
ETF_SET = set(BT.ETF_UNIVERSE)

FIELDS = ["trial", "call_date", "check_on", "ticker", "kind", "score",
          "old_call", "new_call", "market_regime",
          "price_return_pct", "pnl_pct", "win"]


def rf_at(call_date: str) -> float:
    import yfinance as yf
    call_d = _date.fromisoformat(call_date)
    try:
        hist = yf.Ticker("^TNX").history(
            start=(call_d - _td(days=10)).isoformat(),
            end=(call_d + _td(days=7)).isoformat(), auto_adjust=True)["Close"]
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


def load_old():
    trials = {}
    with open(OLD_CSV, newline="") as fh:
        for row in csv.DictReader(fh):
            t = int(row["trial"])
            d = trials.setdefault(t, {"call_date": row["call_date"],
                                      "check_on": row["check_on"], "rows": []})
            kind = "etf" if (row.get("type", "").strip().lower() == "etf"
                             or row["ticker"] in ETF_SET) else "stock"
            d["rows"].append((row["ticker"], kind, row.get("call", "")))
    return trials


def score_trial(trial_no, spec, fh, writer, done):
    call_date, check_on = BT.clamp_dates(spec["call_date"], spec["check_on"])
    tickers = [r[0] for r in spec["rows"]]
    print(f"\n=== Trial {trial_no}: {call_date} -> {check_on} ({len(tickers)} tickers) ===", flush=True)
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
    for tk, kind, old_call in spec["rows"]:
        if (str(trial_no), tk) in done:
            continue
        if tk not in cut.columns:
            print(f"  {tk}: SKIPPED no price", flush=True); skipped += 1; continue
        series = cut[tk].dropna()
        if len(series) < 120 or series.iloc[0] <= 0:
            print(f"  {tk}: SKIPPED short history ({len(series)})", flush=True); skipped += 1; continue
        try:
            if kind == "etf":
                det = BT.decide_etf(tk, series, bench_cut)
            else:
                try:
                    fund = BT.fundamentals(tk, call_date)
                except Exception:
                    fund = {}
                det = BT.decide(tk, series, bench_cut, fund, rf)
        except Exception as exc:
            print(f"  {tk}: SKIPPED {type(exc).__name__}: {exc}", flush=True); skipped += 1; continue
        now = panel[tk].dropna()
        if not len(now):
            print(f"  {tk}: SKIPPED no later price", flush=True); skipped += 1; continue
        ret = float(now.iloc[-1] / det["price_2018"] - 1)
        pnl = ret if det["call"] == "Long" else -ret
        writer.writerow({
            "trial": trial_no, "call_date": call_date, "check_on": check_on,
            "ticker": tk, "kind": kind, "score": int(det["score"]),
            "old_call": old_call, "new_call": det["call"],
            "market_regime": det.get("market_regime", ""),
            "price_return_pct": round(ret * 100, 4),
            "pnl_pct": round(pnl * 100, 4),
            "win": "yes" if pnl > 0 else "no",
        })
        fh.flush()
        done.add((str(trial_no), tk))
        scored += 1
        flag = " CHANGED" if old_call and old_call != det["call"] else ""
        print(f"  {tk:8s} {kind:5s} old={old_call or '?':5s} new={det['call']:5s} "
              f"({int(det['score']):+d}) mkt={det.get('market_regime','?'):7s} "
              f"stock {ret*100:+.1f}% pnl {pnl*100:+.1f}%{flag}", flush=True)
    print(f"  trial {trial_no} done: scored={scored} skipped={skipped}", flush=True)
    return scored, skipped


def summarize():
    if not CSV_PATH.exists():
        print("\nNo output CSV yet."); return
    rows = list(csv.DictReader(open(CSV_PATH, newline="")))
    print(f"\n===== SUMMARY (new macro-aware calls, n={len(rows)}) =====")
    for call in ("Long", "Short"):
        sub = [r for r in rows if r["new_call"] == call]
        if sub:
            wins = sum(1 for r in sub if r["win"] == "yes")
            avg = sum(float(r["pnl_pct"]) for r in sub) / len(sub)
            print(f"NEW {call:5s}: n={len(sub):3d} wins={wins:3d} win%={100*wins/len(sub):5.1f} avg pnl={avg:+.1f}%")
        else:
            print(f"NEW {call:5s}: n=0")
    good_flip = sum(1 for r in rows if r["market_regime"] == "good"
                    and r["old_call"] == "Short" and r["new_call"] == "Long")
    bad_flip = sum(1 for r in rows if r["market_regime"] == "bad"
                   and r["old_call"] == "Long" and r["new_call"] == "Short")
    changed = [r for r in rows if r["old_call"] and r["old_call"] != r["new_call"]]
    print(f"Changed calls: {len(changed)} total; "
          f"old Short->Long in good market: {good_flip}; "
          f"old Long->Short in bad market: {bad_flip}")
    for r in changed:
        print(f"  CHANGED trial {r['trial']} {r['ticker']:8s} {r['old_call']}->{r['new_call']} "
              f"score {r['score']} mkt={r['market_regime']} pnl {float(r['pnl_pct']):+.1f}%")
    from collections import Counter
    print("Market regimes:", dict(Counter(r["market_regime"] for r in rows)))


def main():
    want = [int(x) for x in sys.argv[1:]] or None
    trials = load_old()
    done = done_keys()
    new_file = not CSV_PATH.exists() or CSV_PATH.stat().st_size == 0
    fh = open(CSV_PATH, "a", newline="")
    writer = csv.DictWriter(fh, fieldnames=FIELDS)
    if new_file:
        writer.writeheader(); fh.flush()
    tot_s = tot_k = 0
    for tno in sorted(trials):
        if want and tno not in want:
            continue
        s, k = score_trial(tno, trials[tno], fh, writer, done)
        tot_s += s; tot_k += k
    fh.close()
    print(f"\nThis run: scored={tot_s} skipped={tot_k}")
    summarize()


if __name__ == "__main__":
    main()
