"""Build data/companies_us.csv from three public US listing sources.

Sources:
  (a) S&P 500: Wikipedia "List of S&P 500 companies" constituents table.
  (b) Russell 2000: iShares IWM holdings CSV. The direct iShares/BlackRock
      download answers 403 (Akamai) from this network, so the same iShares
      file (dated 2026-12-24) is read from the public Portfolio Terminal
      mirror. The source note records both URLs.
  (c) NASDAQ: Nasdaq Trader symbol directory nasdaqlisted.txt.

Run:
    python scripts/build_companies_us.py
It writes data/companies_us.csv, data/companies_us_skipped.csv and
data/companies_us_sources.md. Raw downloads go to /tmp/companies_us_raw/.
"""
from __future__ import annotations

import io
import json
import re
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = Path("/tmp/companies_us_raw")
RAW.mkdir(parents=True, exist_ok=True)
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)

TODAY = "2026-12-27"
URLS = {
    "sp500": "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
    "iwm_direct": "https://www.ishares.com/us/products/239710/ishares-russell-2000-etf/latest-holdings.csv",
    "iwm": "https://portfolio-terminal.com/etf/iwm/holdings.csv",
    "nasdaq": "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt",
    "sec": "https://www.sec.gov/files/company_tickers_exchange.json",
}
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def fetch(url: str, path: Path, ua: str = UA) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=60) as r:
        blob = r.read()
    path.write_bytes(blob)
    return blob


def clean_symbol(raw: str) -> str:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return ""
    return str(raw).strip().upper().replace(".", "-")


# Security types that are not a common company share Yahoo can load.
DROP_NAME = [
    (re.compile(r"\bWARRANTS?\b", re.I), "warrant"),
    (re.compile(r"\bRIGHTS?\b", re.I), "right"),
    (re.compile(r"(?<!AMERICAN )\bDEPOSITARY SHARES?\b", re.I), "preferred/depositary share"),
    (re.compile(r"\bPREFERRED (STOCK|SHARE|SHARES|SERIES)\b|\bCUMULATIVE\b", re.I), "preferred share"),
    (re.compile(r"\bUNITS?\b", re.I), "unit"),
    (re.compile(r"\bNOTES?\b", re.I), "note/bond"),
    (re.compile(r"\bSUBORDINATED\b", re.I), "note/bond"),
    (re.compile(r"\bWHEN[- ]ISSUED\b", re.I), "when-issued"),
    (re.compile(r"\bCONTINGENT VALUE\b|\bCVR\b\s*$|\bCONTRA\b|\bRESTRICTED\b", re.I), "contingent value/restricted"),
    (re.compile(r"\bETF\b|\bEXCHANGE[- ]TRADED\b|\bCLOSED[- ]END\b|\bMUTUAL FUND\b", re.I), "ETF/fund"),
    (re.compile(r"\bSHELL\b|\bBLANK CHECK\b", re.I), "shell/blank check"),
]


def drop_reason(symbol: str, name: str, *, test_issue: bool = False, is_etf: bool = False) -> str | None:
    if test_issue:
        return "test issue"
    if not symbol:
        return "blank/unnamed row"
    if symbol.startswith(("^", "$")) or "$" in symbol or "^" in symbol:
        return "invalid symbol characters"
    if not re.fullmatch(r"[A-Z][A-Z0-9-]{0,6}", symbol):
        return "symbol not valid for Yahoo"
    for rx, reason in DROP_NAME:
        if rx.search(name or ""):
            return reason
    if is_etf:
        return "ETF/fund"
    return None


def clean_name(name: str, source: str) -> str:
    s = " ".join(str(name or "").split())
    if source == "NASDAQ":
        # "Company - Common Stock" -> "Company"
        s = re.sub(
            r"\s*-\s*(Class [A-Z] .*)?(Common Stock|Ordinary Shares?|American Depositary Shares?|Depositary Shares?).*$",
            "", s, flags=re.I,
        )
        s = re.sub(r"\s+-\s+Class [A-Z]$", "", s, flags=re.I)
    return s.strip(" -")


def main() -> None:
    # (a) S&P 500
    sp_html = fetch(URLS["sp500"], RAW / "sp500.html")
    tables = pd.read_html(io.BytesIO(sp_html))
    sp = tables[0]
    sp_count = len(sp)
    sp_rows = []
    for _, r in sp.iterrows():
        sym = clean_symbol(r["Symbol"])
        sp_rows.append({"ticker": sym, "name": str(r["Security"]).strip(), "exchange": ""})

    # (b) IWM holdings (iShares file)
    iwm_blob = fetch(URLS["iwm"], RAW / "iwm_holdings.csv")
    iwm = pd.read_csv(io.BytesIO(iwm_blob), skiprows=2, dtype=str)
    iwm_count = len(iwm)
    iwm_rows = []
    for _, r in iwm.iterrows():
        sym = clean_symbol(r.get("ticker"))
        iwm_rows.append({"ticker": sym, "name": str(r.get("name") or "").strip(), "exchange": ""})

    # (c) NASDAQ listed
    nq_blob = fetch(URLS["nasdaq"], RAW / "nasdaqlisted.txt")
    nq = pd.read_csv(io.BytesIO(nq_blob), sep="|", dtype=str)
    nq_count = len(nq)
    file_time = nq[nq["Symbol"].astype(str).str.startswith("File Creation Time")]
    nq = nq[~nq["Symbol"].astype(str).str.startswith("File Creation Time")].copy()
    nq_rows = []
    for _, r in nq.iterrows():
        nq_rows.append({
            "ticker": clean_symbol(r["Symbol"]),
            "name": str(r["Security Name"]).strip(),
            "exchange": "NASDAQ",
            "test_issue": str(r.get("Test Issue", "N")).strip().upper() == "Y",
            "is_etf": str(r.get("ETF", "N")).strip().upper() == "Y",
        })

    # Exchange lookup from SEC company_tickers_exchange.json (not a list source).
    sec = json.loads(fetch(URLS["sec"], RAW / "sec.json", ua="equity-analysis research@example.com"))
    sec_map = {}
    for cik, name, ticker, exch in sec["data"]:
        if ticker:
            sec_map[clean_symbol(ticker)] = str(exch or "")
    exch_fix = {"Nasdaq": "NASDAQ", "NYSE": "NYSE", "Cboe": "Cboe", "OTC": "OTC"}

    rows: dict[str, dict] = {}
    skipped: list[dict] = []
    for _, r in file_time.iterrows():
        skipped.append({
            "ticker": "(file creation line)", "source": "NASDAQ",
            "name": str(r["Symbol"]), "reason": "file creation time line",
        })

    def add(row: dict, source: str):
        sym = row["ticker"]
        reason = drop_reason(sym, row["name"], test_issue=row.get("test_issue", False), is_etf=row.get("is_etf", False))
        if reason:
            skipped.append({"ticker": sym or "(blank)", "source": source, "name": row["name"], "reason": reason})
            return
        nm = clean_name(row["name"], source)
        exch = row.get("exchange") or exch_fix.get(sec_map.get(sym, ""), "")
        if sym in rows:
            if source not in rows[sym]["sources"]:
                rows[sym]["sources"].append(source)
            if not rows[sym]["exchange"] and exch:
                rows[sym]["exchange"] = exch
            # Prefer a cleaner, shorter display name when the current one is a
            # Nasdaq security name with class text.
            if len(nm) < len(rows[sym]["name"]) and nm:
                rows[sym]["name"] = nm
        else:
            rows[sym] = {"ticker": sym, "name": nm, "sources": [source], "exchange": exch}

    # Order: S&P 500, then Russell 2000, then NASDAQ. This gives S&P names
    # priority and then the full NASDAQ list.
    for r in sp_rows:
        add({**r, "exchange": ""}, "S&P 500")
    for r in iwm_rows:
        add(r, "Russell 2000")
    for r in nq_rows:
        add(r, "NASDAQ")

    out = pd.DataFrame([
        {
            "ticker": v["ticker"],
            "company_name": v["name"],
            "sources": "; ".join(v["sources"]),
            "exchange": v["exchange"] or sec_map.get(v["ticker"], "") or "US",
        }
        for v in rows.values()
    ]).sort_values("ticker").reset_index(drop=True)
    out.to_csv(DATA / "companies_us.csv", index=False)

    skip_df = pd.DataFrame(skipped, columns=["ticker", "source", "name", "reason"])
    skip_df.to_csv(DATA / "companies_us_skipped.csv", index=False)

    src_counts = out["sources"].value_counts().to_dict()
    note = f"""# US company database sources

Built on {TODAY} by `scripts/build_companies_us.py`.

| List | URL | Rows read | Rows kept before dedupe | Notes |
|---|---|---:|---:|---|
| S&P 500 | {URLS['sp500']} | {sp_count} | {sp_count - sum(1 for s in skipped if s['source'] == 'S&P 500')} | Wikipedia constituents table |
| Russell 2000 | {URLS['iwm']} | {iwm_count} | {iwm_count - sum(1 for s in skipped if s['source'] == 'Russell 2000')} | iShares IWM holdings CSV, dated 2026-12-24. Direct URL {URLS['iwm_direct']} returned HTTP 403 from this network (Akamai); this public mirror republishes the same iShares file. |
| NASDAQ | {URLS['nasdaq']} | {nq_count} | {len(nq_rows) - sum(1 for s in skipped if s['source'] == 'NASDAQ')} | Nasdaq Trader symbol directory; 1 file-creation time line removed and listed in the skip file |
| Exchange lookup | {URLS['sec']} | {len(sec['data'])} | n/a | SEC company_tickers_exchange.json, used only for the exchange column |

## Result

- `data/companies_us.csv`: **{len(out)}** unique tickers.
- `data/companies_us_skipped.csv`: **{len(skip_df)}** dropped rows with the reason.
- Source combinations: {json.dumps(src_counts, ensure_ascii=False)}
- Tickers in both S&P 500 and Russell 2000, or in either and NASDAQ, are deduped and list every source in `sources`.
- Dots became dashes for Yahoo (BRK.B -> BRK-B, BF.B -> BF-B).
- Dropped: test issues, the Nasdaq file-creation line, warrants, rights, units, preferred/depositary shares, notes/bonds, when-issued lines, contingent-value/restricted lines, ETFs/funds, shell/blank-check names, and symbols with `$` or `^` or characters Yahoo cannot load.
- Blank/unnamed and duplicate CVR lines in the IWM file are skipped.
"""
    (DATA / "companies_us_sources.md").write_text(note, encoding="utf-8")
    print(f"S&P 500 rows: {sp_count}")
    print(f"IWM rows: {iwm_count}")
    print(f"NASDAQ rows (incl file-creation line): {nq_count}")
    print(f"Unique tickers: {len(out)}")
    print(f"Skipped: {len(skip_df)}")
    print("Skip reasons:", skip_df["reason"].value_counts().to_dict())
    print("Sources:", src_counts)


if __name__ == "__main__":
    main()
