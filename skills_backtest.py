"""Re-run the same 188 calls with the NEW skills (breadth market check).

Reads docs/big_backtest/macro_calls.csv for the exact (trial, call_date,
check_on, ticker) list and the macro-era calls, re-scores each ticker with
breadth-aware decide/decide_etf, and writes docs/big_backtest/skills_calls.csv.
Breadth ETF prices are fetched once (2010+) and cut at each call date.
AI is OFF. Crashers are skipped and counted. Resumable: done pairs skipped.

Usage: .venv/bin/python skills_backtest.py [trial ...]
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
IN_CSV = OUT_DIR / "macro_calls.csv"
CSV_PATH = OUT_DIR / "skills_calls.csv"
ETF_SET = set(BT.ETF_UNIVERSE)

FIELDS = ["trial", "call_date", "check_on", "ticker", "kind", "score",
          "macro_call", "new_call", "market_regime", "base_regime",
          "breadth_good", "breadth_bad",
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
    with open(IN_CSV, newline="") as fh:
        for row in csv.DictReader(fh):
            t = int(row["trial"])
            d = trials.setdefault(t, {"call_date": row["call_date"],
                                      "check_on": row["check_on"], "rows": []})
            kind = row.get("kind", "")
            if kind not in ("stock", "etf"):
                kind = "etf" if row["ticker"] in ETF_SET else "stock"
            d["rows"].append((row["ticker"], kind, row.get("new_call", "")))
    return trials, sorted(trials)


def load_breadth_panel():
    import yfinance as yf
    tickers = list(BT.BREADTH_TICKERS) + ["^TNX", "^IRX"]
    raw = yf.download(tickers, start="1999-01-01", auto_adjust=True, progress=False)
    close = raw["Close"].dropna(how="all")
    return close


def breadth_at(bpanel, call_date: str) -> dict:
    signs = BT.breadth_map(bpanel, call_date) or {}
    # yield curve: 10y minus 2y, in percent points, at the call date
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


def score_trial(trial_no, spec, fh, writer, done, bpanel):
    call_date, check_on = BT.clamp_dates(spec["call_date"], spec["check_on"])
    signs = breadth_at(bpanel, call_date)
    vote = BT.R.regime_from_breadth(signs)
    print(f"\n=== Trial {trial_no}: {call_date} -> {check_on} ({len(spec['rows'])} tickers) ===", flush=True)
    print(f"  breadth: good={vote['votes_good']} bad={vote['votes_bad']} signs={signs}", flush=True)
    tickers = [r[0] for r in spec["rows"]]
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
    for tk, kind, macro_call in spec["rows"]:
        if (str(trial_no), tk) in done:
            continue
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
        ret = float(now.iloc[-1] / det["price_2018"] - 1)
        pnl = ret if det["call"] == "Long" else -ret
        mkt = det.get("market") or {}
        writer.writerow({
            "trial": trial_no, "call_date": call_date, "check_on": check_on,
            "ticker": tk, "kind": kind, "score": int(det["score"]),
            "macro_call": macro_call, "new_call": det["call"],
            "market_regime": det.get("market_regime", ""),
            "base_regime": mkt.get("base_regime", det.get("market_regime", "")),
            "breadth_good": vote["votes_good"], "breadth_bad": vote["votes_bad"],
            "price_return_pct": round(ret * 100, 4),
            "pnl_pct": round(pnl * 100, 4),
            "win": "yes" if pnl > 0 else "no",
        })
        fh.flush()
        done.add((str(trial_no), tk))
        scored += 1
        flag = " CHANGED" if macro_call and macro_call != det["call"] else ""
        print(f"  {tk:8s} {kind:5s} macro={macro_call or '?':5s} new={det['call']:5s} "
              f"({int(det['score']):+d}) mkt={det.get('market_regime','?'):7s} "
              f"stock {ret*100:+.1f}% pnl {pnl*100:+.1f}%{flag}", flush=True)
    print(f"  trial {trial_no} done: scored={scored} skipped={skipped}", flush=True)
    return scored, skipped


def summarize(rows):
    import statistics as st
    print(f"\n===== SUMMARY new skills calls n={len(rows)} =====")
    def stats(sub, label):
        if not sub:
            print(f"{label}: n=0"); return
        pnl = [float(r["pnl_pct"]) for r in sub]
        wins = sum(1 for x in pnl if x > 0)
        gp = sum(x for x in pnl if x > 0)
        gl = abs(sum(x for x in pnl if x < 0))
        pf = (gp / gl) if gl > 0 else None
        print(f"{label}: n={len(sub)} wins={wins} win%={100*wins/len(sub):.1f} "
              f"avg={sum(pnl)/len(pnl):+.1f}% median={st.median(pnl):+.1f}% "
              f"best={max(pnl):+.1f}% worst={min(pnl):+.1f}% "
              f"profit_factor={pf:.2f}" if pf is not None else
              f"{label}: n={len(sub)} wins={wins} win%={100*wins/len(sub):.1f} "
              f"avg={sum(pnl)/len(pnl):+.1f}% median={st.median(pnl):+.1f}% "
              f"best={max(pnl):+.1f}% worst={min(pnl):+.1f}% profit_factor=n/a")
    stats(rows, "ALL")
    for c in ("Long", "Short"):
        stats([r for r in rows if r["new_call"] == c], f"NEW {c}")
    old_long = [r for r in rows if r["new_call"] == "Long"]
    stats([r for r in rows if r["new_call"] == "Long" and r["kind"] == "stock"], "Long stocks")
    stats([r for r in rows if r["new_call"] == "Long" and r["kind"] == "etf"], "Long ETFs")
    changed = [r for r in rows if r["macro_call"] and r["macro_call"] != r["new_call"]]
    print(f"\nChanged vs macro-era calls: {len(changed)}")
    for r in changed:
        print(f"  trial {r['trial']} {r['ticker']:8s} {r['macro_call']}->{r['new_call']} "
              f"score {r['score']} base={r['base_regime']} mkt={r['market_regime']} "
              f"breadth {r['breadth_good']}g/{r['breadth_bad']}b pnl {float(r['pnl_pct']):+.1f}%")
    from collections import Counter
    print("Regimes (new):", dict(Counter(r["market_regime"] for r in rows)))
    print("Base regimes:", dict(Counter(r["base_regime"] for r in rows)))
    settled = [r for r in rows if r["base_regime"] != r["market_regime"]]
    print(f"Trials settled by breadth (base!=new regime): {len(settled)} calls")
    wins_new = sum(1 for r in rows if r["win"] == "yes")
    print(f"Overall win rate: {wins_new}/{len(rows)} = {100*wins_new/len(rows):.1f}%")
    # rising vs falling split by regime
    for reg, lab in (("good", "Good-market calls"), ("bad", "Bad-market calls"),
                     ("mixed", "Mixed-market calls"), ("unknown", "Unknown-market calls")):
        sub = [r for r in rows if r["market_regime"] == reg]
        if sub:
            stats(sub, lab)
        else:
            print(f"{lab}: n=0")
    # score bands
    print("\nScore bands:")
    bands = [(-99, -5, "<=-5"), (-4, -2, "-4..-2"), (-1, 1, "-1..+1"),
             (2, 3, "+2..+3"), (4, 99, ">=+4")]
    for lo, hi, lab in bands:
        sub = [r for r in rows if lo <= int(r["score"]) <= hi]
        if sub:
            wins = sum(1 for r in sub if r["win"] == "yes")
            avg = sum(float(r["pnl_pct"]) for r in sub) / len(sub)
            print(f"  {lab}: n={len(sub)} win%={100*wins/len(sub):.1f} avg={avg:+.1f}%")


def main():
    want = [int(x) for x in sys.argv[1:]] or None
    trials, order = load_old()
    done = done_keys()
    new_file = not CSV_PATH.exists() or CSV_PATH.stat().st_size == 0
    print("Loading breadth panel (one download)...", flush=True)
    bpanel = load_breadth_panel()
    print(f"Breadth panel: {len(bpanel)} rows, cols={list(bpanel.columns)}", flush=True)
    # sanity: print breadth votes per distinct call date
    seen = {}
    for tno in order:
        d = trials[tno]
        if d["call_date"] not in seen:
            v = BT.R.regime_from_breadth(breadth_at(bpanel, d["call_date"]))
            seen[d["call_date"]] = (v["votes_good"], v["votes_bad"])
    for cd in sorted(seen):
        print(f"  breadth at {cd}: {seen[cd][0]} good, {seen[cd][1]} bad", flush=True)
    fh = open(CSV_PATH, "a", newline="")
    writer = csv.DictWriter(fh, fieldnames=FIELDS)
    if new_file:
        writer.writeheader(); fh.flush()
    tot_s = tot_k = 0
    for tno in order:
        if want and tno not in want:
            continue
        s, k = score_trial(tno, trials[tno], fh, writer, done, bpanel)
        tot_s += s; tot_k += k
    fh.close()
    print(f"\nThis run: scored={tot_s} skipped={tot_k}")
    if CSV_PATH.exists():
        rows = list(csv.DictReader(open(CSV_PATH, newline="")))
        summarize(rows)


if __name__ == "__main__":
    main()
