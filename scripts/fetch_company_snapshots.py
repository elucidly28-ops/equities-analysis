"""Fetch real Yahoo data for every ticker in data/companies_us.csv.

Saves one pickle per ticker under /tmp/company_snaps for the render test:
  {"ticker", "live": company dict or None, "live_error": str,
   "statements": DataFrame or None, "statements_error": str}
Resumable: an existing pickle is skipped. Run in the background.
"""
from __future__ import annotations

import concurrent.futures as cf
import pickle
import sys
import threading
import time
import traceback
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "01_research_terminal"))
sys.path.insert(0, str(ROOT / "02_statement_engine"))
import terminal as T  # noqa: E402
import yf_loader as YF  # noqa: E402

OUT = Path("/tmp/company_snaps")
OUT.mkdir(exist_ok=True)
_LOCK = threading.Lock()
_LAST = [0.0]
_PAUSE = [0.0]


def _pace() -> None:
    """Keep starts about 0.5s apart (2 tickers/s) and honour rate-limit pauses."""
    while True:
        with _LOCK:
            now = time.time()
            wait = max(_PAUSE[0] - now, _LAST[0] + 0.5 - now)
            if wait <= 0:
                _LAST[0] = now
                return
        time.sleep(min(wait, 2.0))


def _rate_limited(msg: str) -> bool:
    low = (msg or "").lower()
    return any(x in low for x in ("did not answer", "rate", "429", "invalid crumb", "401", "too many"))


def one(ticker: str) -> tuple[str, str]:
    path = OUT / f"{ticker}.pkl"
    if path.exists():
        return ticker, "cached"
    rec = {"ticker": ticker, "live": None, "live_error": "", "statements": None, "statements_error": ""}
    raw = None
    for attempt in range(4):
        _pace()
        try:
            rec["live"] = T.fetch_live(ticker, include_statements=True)
            raw = rec["live"].pop("_raw_statements", None)
            rec["live_error"] = ""
            break
        except Exception as exc:
            rec["live_error"] = f"{type(exc).__name__}: {exc}"
            if _rate_limited(rec["live_error"]) and attempt < 3:
                with _LOCK:
                    _PAUSE[0] = max(_PAUSE[0], time.time() + 65)
                continue
            break
    try:
        if raw is not None:
            inc, bs, cf = raw
            if inc is None or bs is None or cf is None or inc.empty or bs.empty or cf.empty:
                rec["statements_error"] = (
                    f"ValueError: Yahoo Finance returned no statements for {ticker}. "
                    "Check the ticker symbol; it may be wrong, delisted or not covered."
                )
            else:
                rec["statements"] = YF.from_statements(inc, bs, cf)
        else:
            rec["statements_error"] = rec["live_error"] or "No Yahoo statements"
    except Exception as exc:
        rec["statements_error"] = f"{type(exc).__name__}: {exc}"
    tmp = path.with_suffix(".tmp")
    with open(tmp, "wb") as f:
        pickle.dump(rec, f, protocol=pickle.HIGHEST_PROTOCOL)
    tmp.replace(path)
    return ticker, ("ok" if rec["live"] else f"live_err: {rec['live_error'][:80]}")


def main() -> None:
    d = pd.read_csv(ROOT / "data" / "companies_us.csv", dtype=str)
    tickers = d["ticker"].tolist()
    start = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    end = int(sys.argv[2]) if len(sys.argv) > 2 else len(tickers)
    tickers = tickers[start:end]
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 12
    done = 0
    errors = 0
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(one, tk): tk for tk in tickers}
        for fut in cf.as_completed(futs):
            done += 1
            try:
                tk, status = fut.result()
            except Exception:
                tk, status = futs[fut], "FUTURE_ERR"
                traceback.print_exc()
            if status != "ok" and status != "cached":
                errors += 1
            if done % 25 == 0 or done == len(tickers):
                rate = done / max(time.time() - t0, 0.1)
                print(f"{done}/{len(tickers)} rate={rate:.2f}/s errors={errors} last={tk} {status[:100]}", flush=True)
    print(f"DONE {done} errors={errors} seconds={time.time()-t0:.1f}", flush=True)


if __name__ == "__main__":
    main()
