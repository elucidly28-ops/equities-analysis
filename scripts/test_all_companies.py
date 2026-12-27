"""Drive every ticker in data/companies_us.csv through the Streamlit pages.

Uses Streamlit AppTest on the real app (all 10 tabs), with the real Yahoo
snapshot for each ticker loaded from /tmp/company_snaps. Network-only side
services (Wikipedia, IR pages, Google News, USAspending) are stubbed with
their normal empty values, so the pages take their clear-message paths; those
real readers and the full real-network app were checked separately.

Run:  python scripts/test_all_companies.py START END [OUT.jsonl]
Writes one JSON line per ticker: ticker, list, result, reason.
"""
from __future__ import annotations

import json
import os
import pickle
import sys
import time
import traceback
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "01_research_terminal"))
sys.path.insert(0, str(ROOT / "02_statement_engine"))

import yfinance as yf  # noqa: E402
import terminal as T  # noqa: E402
import thesis as TH  # noqa: E402
import congress as CG  # noqa: E402
import yf_loader as YF  # noqa: E402
import companies as CO  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402
import streamlit as st  # noqa: E402

SNAP_DIR = Path("/tmp/company_snaps")
SNAP: dict = {}
MATCH: list = []

# One real market-context fetch for the whole run (uses real prices/yields).
try:
    REAL_CTX = TH.market_context()
except Exception:
    REAL_CTX = {}
try:
    REAL_CONGRESS = CG.fetch_congress_rows()
except Exception:
    REAL_CONGRESS = []

_ORIG_TICKER = yf.Ticker


class _FakeTNX:
    def history(self, *a, **k):
        return pd.DataFrame({"Close": [4.3]})


def _fake_ticker(sym, *a, **k):
    if str(sym).upper() == "^TNX":
        return _FakeTNX()
    return _ORIG_TICKER(sym, *a, **k)


yf.Ticker = _fake_ticker


def _fetch_live(ticker):
    if SNAP.get("live") is None:
        raise ValueError(SNAP.get("live_error") or "No Yahoo data")
    return SNAP["live"]


def _search(q):
    return list(MATCH)


T.fetch_live = _fetch_live
T.search_companies = _search
T.related_tickers = lambda *a, **k: []
T.live_peers = lambda *a, **k: pd.DataFrame()
T.wiki_summary = lambda *a, **k: ""
T.investor_page = lambda *a, **k: {}
T.investor_materials = lambda *a, **k: {}
TH.google_news = lambda *a, **k: []
TH.macro_news = lambda *a, **k: {"macro": [], "sector": []}
TH.market_context = lambda *a, **k: REAL_CTX
CG.fetch_congress_rows = lambda *a, **k: REAL_CONGRESS
CG.contracts_for_company = lambda *a, **k: {
    "ok": False, "error": "USAspending was not queried in this bulk render pass",
}


def _from_yf(ticker):
    if SNAP.get("statements") is None:
        raise ValueError(SNAP.get("statements_error") or "Yahoo Finance returned no statements")
    return SNAP["statements"].copy()


YF.from_yfinance = _from_yf


_RUNS = 0


def _excs(at) -> list[str]:
    out = []
    for e in at.exception:
        val = getattr(e, "value", "")
        out.append(str(val).replace("\n", " ")[:500])
    return out


def run_one(ticker: str, lists: str) -> dict:
    global SNAP, MATCH
    rec = {"ticker": ticker, "list": lists, "result": "ok", "reason": ""}
    try:
        with open(SNAP_DIR / f"{ticker}.pkl", "rb") as f:
            SNAP = pickle.load(f)
    except Exception as exc:
        rec["result"] = "unexpected error"
        rec["reason"] = f"snapshot missing: {type(exc).__name__}: {exc}"
        return rec
    MATCH = [{
        "symbol": ticker, "name": (SNAP.get("live") or {}).get("name") or ticker,
        "exchange": "US", "kind": "stock", "sector": "", "industry": "",
    }]
    notes = []
    try:
        at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=30)
        # One run renders all 10 tabs and drives both ticker inputs:
        # the Statement engine source/ticker/button and the Tier list search.
        at.session_state["stock"] = ticker
        at.session_state["se_source"] = "Yahoo Finance ticker"
        at.session_state["se_ticker_in"] = ticker
        at.session_state["se_ticker_btn"] = True
        at.session_state["tier_q"] = ticker
        at.run()
        ex = _excs(at)
        if ex:
            rec["result"] = "unexpected error"
            rec["reason"] = "page render: " + ex[0]
            return rec
        errs = [e.value for e in at.error]
        load_errs = [e for e in errs if e.startswith("Could not load")]
        if load_errs:
            # The app caught a load/data failure and stopped with a message.
            rec["result"] = "clear message"
            rec["reason"] = load_errs[0].replace("\n", " ")[:300]
            return rec
        tabs = [t.label for t in at.tabs]
        if len(tabs) != 10:
            rec["result"] = "unexpected error"
            rec["reason"] = f"only {len(tabs)} of 10 tabs rendered"
            return rec

        if errs:
            notes.append("Statement engine: " + errs[0].replace("\n", " ")[:240])
        tier_info = [i.value for i in at.info if "No stock matches these filters" in i.value]
        if tier_info:
            notes.append("Tier list: ticker is not in the saved ranked list")
        if notes:
            rec["result"] = "clear message"
            rec["reason"] = " | ".join(notes)
        else:
            rec["reason"] = "all 10 tabs rendered; Statement engine loaded; Tier list search ok"
        return rec
    except Exception as exc:
        rec["result"] = "unexpected error"
        rec["reason"] = f"{type(exc).__name__}: {exc} | {traceback.format_exc(limit=2).replace(chr(10), ' ')[:300]}"
        return rec
    finally:
        # Keep the big saved tier/backtest tables cached; clear growth once
        # in a while so price snapshots for thousands of tickers do not build up.
        global _RUNS
        _RUNS += 1
        if _RUNS % 40 == 0:
            try:
                st.cache_data.clear()
            except Exception:
                pass


def main() -> None:
    d = pd.read_csv(ROOT / "data" / "companies_us.csv", dtype=str)
    start = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    end = int(sys.argv[2]) if len(sys.argv) > 2 else len(d)
    out_path = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(f"/tmp/render_results_{start}_{end}.jsonl")
    out_path.parent.mkdir(exist_ok=True)
    # Resume support: keep already written tickers.
    done = set()
    if out_path.exists():
        for line in out_path.read_text().splitlines():
            try:
                done.add(json.loads(line)["ticker"])
            except Exception:
                pass
    t0 = time.time()
    n = 0
    with open(out_path, "a", encoding="utf-8") as f:
        for _, row in d.iloc[start:end].iterrows():
            tk = row["ticker"]
            if tk in done:
                continue
            rec = run_one(tk, row["sources"])
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            n += 1
            if n % 25 == 0:
                print(f"{start}: {n} done, {n/max(time.time()-t0,0.1):.2f}/s last={tk} {rec['result']}", flush=True)
    print(f"DONE {start}-{end}: {n} in {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
