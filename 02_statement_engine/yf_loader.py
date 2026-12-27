"""Convert yfinance statements into the engine's input layout.

Line items as rows, fiscal years as columns, oldest -> newest. Missing rows
come through as NaN and are named in the returned frame's ``attrs["missing"]``
(with a printed warning) so the engine's validation can stop on them.

The optional SG&A row is included when Yahoo returns a selling, general and
administrative line, so the Beneish M-score uses all 8 variables for those
tickers.
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

from engine import OPTIONAL, REQUIRED

# engine line item -> (statement, candidate yfinance row labels, in order)
MAP = {
    "Revenue": ("inc", ["Total Revenue", "Operating Revenue"]),
    "COGS": ("inc", ["Cost Of Revenue"]),
    "Operating Income": ("inc", ["Operating Income", "EBIT"]),
    "Interest Expense": ("inc", ["Interest Expense", "Interest Expense Non Operating"]),
    "Net Income": ("inc", ["Net Income", "Net Income Common Stockholders"]),
    "Depreciation": ("cf", ["Depreciation And Amortization", "Depreciation Amortization Depletion"]),
    "Cash": ("bs", ["Cash And Cash Equivalents"]),
    "Receivables": ("bs", ["Accounts Receivable", "Receivables"]),
    "Inventory": ("bs", ["Inventory"]),
    "Current Assets": ("bs", ["Current Assets"]),
    "PP&E": ("bs", ["Net PPE"]),
    "Total Assets": ("bs", ["Total Assets"]),
    "Current Liabilities": ("bs", ["Current Liabilities"]),
    "Total Debt": ("bs", ["Total Debt"]),
    "Total Liabilities": ("bs", ["Total Liabilities Net Minority Interest"]),
    # Total equity including minority interest pairs with Total Liabilities
    # Net Minority Interest, so Total Assets = Total Liabilities + Equity.
    # (Guide used Stockholders Equity; that leaves a minority-interest gap.)
    "Equity": ("bs", ["Total Equity Gross Minority Interest",
                      "Stockholders Equity", "Common Stock Equity"]),
    "Retained Earnings": ("bs", ["Retained Earnings"]),
    "Shares": ("bs", ["Ordinary Shares Number", "Share Issued"]),
    "Operating Cash Flow": ("cf", ["Operating Cash Flow",
                                  "Cash Flow From Continuing Operating Activities"]),
    "Capex": ("cf", ["Capital Expenditure"]),
}

OPTIONAL_MAP = {
    "SG&A": ("inc", ["Selling General and Administration",
                     "Selling General And Administration",
                     "Selling General And Administrative",
                     "Selling General Administrative", "SG&A"]),
}


def _year_label(c) -> str:
    if hasattr(c, "year"):
        return f"FY{c.year}"
    s = str(c).strip()
    if s.isdigit():
        return f"FY{s}"
    return s


def _row(df: pd.DataFrame, hit: str, years: list) -> pd.Series:
    """One row by label, even if Yahoo repeats the label."""
    val = df.loc[hit]
    if isinstance(val, pd.DataFrame):
        val = val.iloc[0]
    return val.reindex(years).astype(float)


def from_statements(inc: pd.DataFrame, bs: pd.DataFrame, cf: pd.DataFrame) -> pd.DataFrame:
    """Build the 20 required rows (plus SG&A when available) from yfinance."""
    src = {"inc": inc, "bs": bs, "cf": cf}
    years = sorted(set(inc.columns) & set(bs.columns) & set(cf.columns))
    if not years:
        raise ValueError(
            "No common fiscal year columns across the income statement, "
            "balance sheet and cash flow statement."
        )
    rows: dict[str, pd.Series] = {}
    missing: list[str] = []
    for item, (which, names) in MAP.items():
        df = src[which]
        hit = next((n for n in names if n in df.index), None)
        if hit is None:
            missing.append(item)
            rows[item] = pd.Series(np.nan, index=years, dtype=float)
        else:
            rows[item] = _row(df, hit, years)
    optional: dict[str, pd.Series] = {}
    for item, (which, names) in OPTIONAL_MAP.items():
        df = src[which]
        hit = next((n for n in names if n in df.index), None)
        if hit is not None:
            val = _row(df, hit, years)
            if val.notna().any():
                optional[item] = val
    order = REQUIRED + [k for k in OPTIONAL if k in optional]
    out = pd.DataFrame({**rows, **optional}).T.reindex(order)
    # Drop fiscal-year columns that are entirely empty (Yahoo sometimes lists a
    # year in one statement and leaves it blank in another).
    out = out.dropna(axis=1, how="all")
    out.attrs = {}
    if out.shape[1] == 0:
        raise ValueError("Yahoo Finance returned no usable fiscal years for this ticker.")
    out.loc["Capex"] = out.loc["Capex"].abs()          # Yahoo gives a negative number
    out.loc["Interest Expense"] = out.loc["Interest Expense"].abs()
    out.columns = [_year_label(c) for c in out.columns]
    out.attrs["missing"] = missing
    if missing:
        print("WARNING, rows not found (fill them by hand):", missing)
    return out


def from_yfinance(ticker: str) -> pd.DataFrame:
    """Fetch one ticker from Yahoo Finance and convert it to the input layout."""
    import yfinance as yf  # already used by the rest of the repo

    sym = str(ticker or "").strip().upper()
    if not sym or not re.fullmatch(r"[A-Z0-9.\-^=]{1,15}", sym):
        raise ValueError(
            "That is not a valid ticker symbol. Use letters and numbers, for example KO."
        )
    try:
        t = yf.Ticker(sym)
        inc, bs, cf = t.income_stmt, t.balance_sheet, t.cashflow
    except Exception as exc:
        raise ValueError(
            f"Could not fetch {sym} from Yahoo Finance. Check your network and try again."
        ) from exc
    if inc is None or bs is None or cf is None or inc.empty or bs.empty or cf.empty:
        raise ValueError(
            f"Yahoo Finance returned no statements for {sym}. Check the ticker "
            "symbol; it may be wrong, delisted or not covered."
        )
    return from_statements(inc, bs, cf)
