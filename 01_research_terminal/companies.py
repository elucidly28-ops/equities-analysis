"""US company database: load, search and present the saved list.

The CSV is data/companies_us.csv at the repo root. It is built by
scripts/build_companies_us.py from S&P 500, Russell 2000 (IWM) and NASDAQ
source lists. No network calls live here.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "data" / "companies_us.csv"
COLUMNS = ["ticker", "company_name", "sources", "exchange"]


def load(path: str | Path | None = None) -> pd.DataFrame:
    """Return the company list. Missing or broken files give an empty table."""
    p = Path(path) if path else CSV_PATH
    try:
        df = pd.read_csv(p, dtype=str).fillna("")
    except Exception:
        return pd.DataFrame(columns=COLUMNS)
    for col in COLUMNS:
        if col not in df.columns:
            df[col] = ""
    df = df[COLUMNS].copy()
    df["ticker"] = df["ticker"].str.strip().str.upper()
    df["company_name"] = df["company_name"].str.strip()
    df["sources"] = df["sources"].str.strip()
    df["exchange"] = df["exchange"].str.strip()
    return df[df["ticker"] != ""].reset_index(drop=True)


def search(df: pd.DataFrame, query: str, limit: int = 50) -> pd.DataFrame:
    """Find a company by ticker or name. Exact ticker comes first."""
    q = (query or "").strip().lower().replace(".", "-")
    if not q or df is None or df.empty:
        return df.iloc[0:0].copy() if df is not None else pd.DataFrame(columns=COLUMNS)
    tick = df["ticker"].str.lower()
    name = df["company_name"].str.lower()
    exact = tick == q
    start = tick.str.startswith(q)
    contains = tick.str.contains(q, regex=False) | name.str.contains(q, regex=False)
    out = df[exact | start | contains].copy()
    out["_rank"] = (~exact[out.index]).astype(int) * 2 + (~start[out.index]).astype(int)
    out = out.sort_values(["_rank", "ticker"]).drop(columns="_rank")
    return out.head(limit).reset_index(drop=True)


def as_match(row: dict) -> dict:
    """Shape one database row like a Yahoo search result."""
    return {
        "symbol": str(row.get("ticker", "")),
        "name": str(row.get("company_name", "")),
        "exchange": str(row.get("exchange", "")),
        "kind": "stock",
        "sector": "",
        "industry": "",
    }


def display(df: pd.DataFrame) -> pd.DataFrame:
    """Readable table for the company list view."""
    if df is None or df.empty:
        return pd.DataFrame(columns=["Ticker", "Company", "Exchange", "Lists"])
    out = pd.DataFrame({
        "Ticker": df["ticker"].values,
        "Company": df["company_name"].values,
        "Exchange": df["exchange"].values,
        "Lists": df["sources"].values,
    })
    return out
