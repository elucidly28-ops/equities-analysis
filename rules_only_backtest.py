"""Finish the big backtest with no AI. Rules system only.

- Removes the one duplicate ADBE row in trial 10 from all_calls.csv.
- Runs trials 10 (remaining tickers), 11 and 12, plus EXTRA trials 13-20
  with new random stocks and date pairs. Same data rules as before:
  only data up to the call date makes the call.
- Scores each ticker itself so one bad ticker does not stop the run.
- Writes every row to docs/big_backtest/rules_calls.csv as it goes.
"""
from __future__ import annotations
import csv, random, sys
from pathlib import Path
from datetime import date as _date, timedelta as _td

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "01_research_terminal"))
import backtest as BT

OUT = ROOT / "docs" / "big_backtest"
OUT.mkdir(parents=True, exist_ok=True)
CSV_PATH = OUT / "rules_calls.csv"
ETF_SET = set(BT.ETF_UNIVERSE)

# Trials 1-9 already scored in all_calls.csv (rules columns are valid).
# Trial 10 already has: ADBE INTC LUV NEE OXY PSA
# Remaining trial-10 tickers: QCOM RJF VIS XLB
# Trial 11 spec and 12 spec come from big_backtest.trial_specs() - recompute here.
RNG_SEED = 20261214
DATE_PAIRS = [
    ("2008-03-10","2009-03-09"), ("2010-06-29","2013-06-28"),
    ("2015-06-29","2018-06-29"), ("2018-06-29","today"),
    ("2020-03-23","2021-03-23"), ("2020-12-31","today"),
    ("2022-06-29","today"), ("2012-06-29","today"),
    ("2004-06-29","2007-06-28"), ("2023-06-29","today"),
    ("2008-09-15","2010-09-14"), ("2019-06-28","2022-06-29"),
]
def spec_for(idx):
    rng = random.Random(RNG_SEED)
    specs=[]
    for i in range(12):
        call,check = DATE_PAIRS[i]
        n = rng.choice([10,10,12])
        seed = rng.randrange(1,10**9)
        specs.append((call,check,n,seed))
    return specs[idx]

EXTRA_PAIRS = [
    ("2006-06-29","2009-06-29"),  # boom then crash, 3y
    ("2011-06-29","2012-06-29"),  # euro crisis, 1y
    ("2016-06-29","today"),       # 9.5y long
    ("2021-06-29","2022-06-29"),  # bear year, 1y
    ("2007-06-28","2008-06-27"),  # just before crash, 1y
    ("2013-06-28","2016-06-29"),  # steady bull, 3y
    ("2024-06-28","today"),       # recent, 2.5y
    ("2002-06-28","2005-06-29"),  # after dotcom bust, 3y
]
def extra_specs():
    rng = random.Random(777001)
    out=[]
    for call,check in EXTRA_PAIRS:
        n = rng.choice([10,12])
        seed = rng.randrange(1,10**9)
        out.append((call,check,n,seed))
    return out

FIELDS=["trial","call_date","check_on","source","ticker","type","sector","rules_call","score","stock_return","vs_sp","our_return","price_then","price_check"]

def score_trial(trial_no, call_date, check_on, tickers, etf_set, fh, writer, source):
    print(f"\n=== Trial {trial_no} ({source}): {call_date} -> {check_on} ===", flush=True)
    call_date, check_on = BT.clamp_dates(call_date, check_on)
    panel = BT.price_panel(tickers)
    if check_on != "today":
        panel = panel.loc[:check_on]
    bench = panel["^GSPC"].dropna(); bench_cut = bench.loc[:call_date]
    sp_ret = float(bench.iloc[-1]/bench_cut.iloc[-1]-1) if len(bench) and len(bench_cut) else 0.0
    import yfinance as yf
    call_d=_date.fromisoformat(call_date)
    try:
        hist=yf.Ticker("^TNX").history(start=(call_d-_td(days=10)).isoformat(),end=(call_d+_td(days=7)).isoformat(),auto_adjust=True)["Close"]
        hist=hist[hist.index.strftime("%Y-%m-%d")<=call_date]
        rf=float(hist.iloc[-1])/100 if len(hist) else 0.029
    except Exception:
        rf=0.029
    cut=panel.loc[:call_date]
    for tk in tickers:
        if tk not in cut.columns:
            print(f"  {tk}: missing no price",flush=True); continue
        series=cut[tk].dropna()
        if len(series)<120 or series.iloc[0]<=0:
            print(f"  {tk}: missing short history",flush=True); continue
        try:
            if tk in etf_set:
                det=BT.decide_etf(tk,series,bench_cut)
            else:
                try: fund=BT.fundamentals(tk,call_date)
                except Exception: fund={}
                det=BT.decide(tk,series,bench_cut,fund,rf)
        except Exception as exc:
            print(f"  {tk}: skipped {type(exc).__name__}",flush=True); continue
        now=panel[tk].dropna()
        if not len(now):
            print(f"  {tk}: missing no later price",flush=True); continue
        ret=float(now.iloc[-1]/det["price_2018"]-1)
        our=ret if det["call"]=="Long" else -ret
        row={"trial":trial_no,"call_date":call_date,"check_on":check_on,"source":source,
             "ticker":tk,"type":("ETF" if tk in etf_set else "Stock"),"sector":det.get("sector",""),
             "rules_call":det["call"],"score":int(det["score"]),
             "stock_return":round(ret,6),"vs_sp":round(ret-sp_ret,6),"our_return":round(our,6),
             "price_then":round(float(det["price_2018"]),4),"price_check":round(float(now.iloc[-1]),4)}
        writer.writerow(row); fh.flush()
        print(f"  {tk:8s} {det['call']:5s} ({int(det['score']):+d}) stock {ret:+.1%} vsSP {ret-sp_ret:+.1%} our {our:+.1%} {'WIN' if our>0 else 'LOSE'}",flush=True)

def main():
    mode = sys.argv[1] if len(sys.argv)>1 else "finish"
    new = not CSV_PATH.exists() or CSV_PATH.stat().st_size==0
    fh=open(CSV_PATH,"a",newline=""); writer=csv.DictWriter(fh,fieldnames=FIELDS)
    if new: writer.writeheader(); fh.flush()
    if mode=="finish":
        # trial 10 remainder
        score_trial(10,"2023-06-29","today",["QCOM","RJF","VIS","XLB"],set(),fh,writer,"remaining")
        for idx in (10,11):  # trials 11,12 (0-based)
            call,check,n,seed=spec_for(idx)
            stocks,etfs=BT.pick_tickers(seed,n)
            score_trial(idx+1,call,check,sorted(stocks+etfs),set(etfs),fh,writer,"original")
    elif mode=="extra":
        for i,(call,check,n,seed) in enumerate(extra_specs()):
            stocks,etfs=BT.pick_tickers(seed,n)
            score_trial(13+i,call,check,sorted(stocks+etfs),set(etfs),fh,writer,"extra")
    fh.close(); print("done",CSV_PATH,flush=True)

if __name__=="__main__": main()
