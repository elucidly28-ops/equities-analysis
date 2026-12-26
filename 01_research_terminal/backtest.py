"""Point-in-time backtest of the long/short rules.

The call for each stock uses only data that existed on the call date:
prices up to that day (Yahoo), the last 10-K filed before that day (SEC),
and the 10-year Treasury yield of that day. The result is then compared with
the price on the check date (today, unless the user picks another date).
No later data goes into the call. The default call date is 29 June 2018.
"""

from __future__ import annotations

import json
import os
import random
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from functools import lru_cache

import numpy as np
import pandas as pd
import requests
import yfinance as yf

import rules as R
from valuation import capm, dcf, wacc

AS_OF = "2018-06-29"
# The user can pick the call date and the check date. The call date must leave
# room for price history and at least half a year of result. The check date
# must be after the call date. Dates too close to today are moved back by the
# page, so the result is never just a few days.
MIN_CALL_DATE = "2000-01-03"
MAX_CALL_DATE = "2025-12-31"
MIN_CHECK_DATE = "2000-07-03"
PRESETS = {
    "29 Jun 2018 → today": ("2018-06-29", "today"),
    "2008 crisis": ("2008-03-10", "2009-03-09"),
    "2015 → 2018": ("2015-06-29", "2018-06-29"),
    "2018 → today": ("2018-06-29", "today"),
    "2020 COVID crash": ("2020-03-23", "2021-03-23"),
    "2022 → today": ("2022-06-29", "today"),
}


def _clean_date(value, fallback: str) -> str:
    """One safe ISO date string. Bad input falls back to *fallback*."""
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except Exception:
        return fallback


def clamp_dates(as_of: str = AS_OF, check_on: str = "today"):
    """Make the call date and the check date safe. Returns (call, check).

    check is "today" or an ISO date after the call date and not in the future.
    The call date is kept inside MIN_CALL_DATE..MAX_CALL_DATE.
    """
    call = _clean_date(as_of, AS_OF)
    if call < MIN_CALL_DATE:
        call = MIN_CALL_DATE
    if call > MAX_CALL_DATE:
        call = MAX_CALL_DATE
    today = date.today().isoformat()
    if str(check_on).lower() == "today":
        return call, "today"
    check = _clean_date(check_on, "today")
    if check == "today":
        return call, "today"
    try:
        if check <= call or check > today:
            check = "today"
        elif check < MIN_CHECK_DATE:
            check = today
    except Exception:
        check = "today"
    if check != "today" and check < MIN_CHECK_DATE:
        check = "today"
    return call, check
ERP = 0.050
G_TERM = 0.025
TAX = 0.21
COST_DEBT = 0.055

SEC_HEAD = {"User-Agent": "equity-research-terminal contact@example.com"}

# Large US names that traded on 29 June 2018. Random picks come from here.
# The list keeps weak names (GE, F, IBM, XRX, KHC, T) so the test is not all winners.
UNIVERSE = [
    "AAPL", "MSFT", "GOOGL", "AMZN", "META", "NFLX", "NVDA", "AMD", "MU", "TXN",
    "QCOM", "AVGO", "ORCL", "CRM", "ADBE", "CSCO", "INTC", "IBM", "HPQ", "HPE",
    "JPM", "BAC", "WFC", "C", "GS", "MS", "AXP", "USB", "PNC", "SCHW",
    "JNJ", "PFE", "MRK", "ABBV", "UNH", "CVS", "WBA", "MCD", "KO", "PEP",
    "PG", "WMT", "COST", "TGT", "HD", "LOW", "NKE", "DIS", "V", "MA",
    "XOM", "CVX", "COP", "SLB", "HAL", "OXY", "BA", "CAT", "DE", "MMM",
    "GE", "F", "GM", "T", "VZ", "TMUS", "KHC", "MO", "PM", "XOM",
    "NEM", "FCX", "AA", "X", "DOW", "DD", "LYB", "EMR", "ETN", "JCI",
    "KSS", "M", "JWN", "BBY", "GPS", "XRX", "BBBY", "FOSL", "GPRO", "TWTR",
    # A wider pool, so each run of 10 looks different. All listed before 2018.
    "NTAP", "WDC", "STX", "ANSS", "ADSK", "CDNS", "SNPS", "FFIV", "AKAM", "JNPR",
    "NOW", "TEAM", "EPAM", "PAYC", "PCTY", "RNG", "FIS", "FISV", "GPN", "FLT",
    "AMGN", "GILD", "BIIB", "REGN", "VRTX", "ILMN", "SYK", "BSX", "MDT", "ABT",
    "DHR", "TMO", "ISRG", "HOLX", "ZTS", "IDXX", "BRK-B", "MET", "PRU", "AFL",
    "ALL", "TRV", "CB", "PGR", "CME", "ICE", "NDAQ", "COF", "DFS", "SYF",
    "FITB", "KEY", "MTB", "ALLY", "CMCSA", "CHTR", "EA", "TTWO", "UAA", "RL",
    "PVH", "TAP", "STZ", "SAM", "MNST", "MKC", "GIS", "HRL", "TSN", "K",
    "SJM", "CL", "ECL", "HON", "UNP", "CSX", "NSC", "LUV", "DAL", "FDX",
    "UPS", "FAST", "GWW", "PAYX", "ADP", "CTAS", "PSX", "VLO", "MPC", "KMI",
    "WMB", "OKE", "EOG", "APD", "SHW", "PPG", "IFF", "ALB", "MOS", "FMC",
    "NEE", "DUK", "SO", "EXC", "AEP", "SRE", "PEG", "ETR", "D", "AMT",
    "CCI", "EQIX", "PLD", "SPG", "PSA", "AVB", "EQR", "WY", "DLR", "EXPE",
    "MAR", "HLT", "YUM", "CMG", "SBUX", "LULU", "DRI", "WYN", "BKNG", "UA",
    # Added from the live Yahoo Finance list (yfinance). Every name below was
    # checked in yfinance: it has price history and trades as a stock.
    "AON", "AJG", "RJF", "TROW", "BEN", "NTRS", "STT", "HIG", "L", "CNA",
    "AMP", "AZO", "ORLY", "ROST", "TJX", "DG", "DLTR", "KMX", "CPRT", "MTD",
    "WST", "MCK", "CAH", "HSIC", "COO", "ZBH", "BAX", "BDX", "FOX", "FOXA",
    "NWSA", "NWS", "OMC", "CTVA", "URI", "WCC", "ALLE", "J",
    # Wider pool near 500 names (verified in yfinance: history to 2012 or earlier).
    "A", "ACGL", "ADI", "AEE", "AIG", "AIT", "AIV", "AIZ", "ALGN", "ALK",
    "AMAT", "AME", "AOS", "APA", "APH", "APO", "APTV", "ARE", "ASML", "ATO",
    "AVY", "AWK", "AXON", "BALL", "BBWI", "BF-B", "BIO", "BKR", "BLK", "BMY",
    "BR", "BRO", "BWA", "BXP", "CAG", "CBOE", "CBRE", "CE", "CHD", "CHRW",
    "CI", "CLX", "CMI", "CMS", "CNC", "CNP", "CPB", "CPT", "CSGP", "CTSH",
    "CXW", "DECK", "DHI", "DOV", "DPZ", "DTE", "DVN", "DXCM", "EBAY", "ED",
    "EFX", "EIX", "EL", "ENPH", "EPD", "EPR", "EQT", "ES", "ESS", "ET",
    "EVRG", "EW", "EXPD", "EXR", "FANG", "FDS", "FE", "FRT", "FTNT", "GD",
    "GEN", "GL", "GLW", "GNRC", "GPC", "GRMN", "HAS", "HBAN", "HBM", "HCA",
    "HII", "HP", "HST", "HUM", "IEX", "INCY", "IRM", "IT", "JBHT", "KIM",
    "KKR", "KLAC", "KMB", "KR", "LEN", "LH", "LII", "LLY", "LMT", "LVS",
    "LYV", "MAC", "MAS", "MAT", "MCHP", "MGM", "MPWR", "MSCI", "MTN", "NDSN",
    "NI", "NOC", "NRG", "NUE", "NVR", "NXPI", "O", "ODFL", "PCAR", "PENN",
    "PH", "PII", "PKG", "PNW", "PODD", "POOL", "PPL", "PRGO", "PTC", "PWR",
    "RCL", "REG", "RF", "RHI", "RMD", "ROK", "RSG", "RTX", "SBAC", "SLG",
    "SNA", "STE", "SUI", "SWK", "TDG", "TEL", "TER", "TFC", "TPR", "TRMB",
    "TSCO", "TSLA", "TT", "TXT", "UAL", "UDR", "UHS", "ULTA", "UNM", "VFC",
    "VMC", "VNO", "VRSK", "VRSN", "VTR", "WAB", "WAT", "WEC", "WM", "WRB",
    "WWD", "XEL", "XRAY", "XYL", "ZBRA", "ZION",
]
UNIVERSE = sorted(set(UNIVERSE))

# ETFs are allowed in the backtest. They have no 10-K to score, so the call for
# an ETF uses only its price trend against the S&P 500 up to the call date.
ETF_UNIVERSE = [
    "SPY", "QQQ", "DIA", "IWM", "XLK", "XLF", "XLV", "XLE", "XLY", "XLP",
    "XLI", "XLB", "XLU", "XLRE", "GLD", "SLV", "USO", "UNG", "TLT",
    "IEF", "HYG", "LQD", "EEM", "EFA", "EWJ", "FXI", "INDA", "EWZ", "ILF",
    "SMH", "IBB", "XBI", "KRE", "KBE", "XHB", "ITB", "VIS", "XAR", "GDX",
    # Added from the live Yahoo Finance list (yfinance), checked the same way.
    "ACWI", "VT", "VGK", "VEA", "VWO", "EEMV", "IEMG", "SCHF", "SCHE",
    "SCHD", "DVY", "SDY", "XLC",
    # Added verified long-history ETFs (history to 2012 or earlier).
    "AGG", "BND", "IJH", "IJR", "IVV", "IYR", "JNK", "MDY",
    "PFF", "SCHG", "SCHV", "SCHX", "SCHZ", "SHY", "TIP", "VCIT", "VNQ",
    "VOO", "VXUS",
]
ETF_UNIVERSE = sorted(set(ETF_UNIVERSE))
ETF_INFO = {
    "SPY": "SPDR S&P 500 ETF", "QQQ": "Invesco QQQ (Nasdaq-100)",
    "DIA": "SPDR Dow Jones ETF", "IWM": "iShares Russell 2000 ETF",
    "XLK": "Technology Select Sector SPDR", "XLF": "Financial Select Sector SPDR",
    "XLV": "Health Care Select Sector SPDR", "XLE": "Energy Select Sector SPDR",
    "XLY": "Consumer Discretionary SPDR", "XLP": "Consumer Staples SPDR",
    "XLI": "Industrial Select Sector SPDR", "XLB": "Materials Select Sector SPDR",
    "XLU": "Utilities Select Sector SPDR", "XLRE": "Real Estate Select Sector SPDR",
"GLD": "SPDR Gold Trust",
    "SLV": "iShares Silver Trust", "USO": "United States Oil Fund",
    "UNG": "United States Natural Gas Fund", "TLT": "iShares 20+ Year Treasury ETF",
    "IEF": "iShares 7-10 Year Treasury ETF", "HYG": "iShares High Yield Corporate Bond ETF",
    "LQD": "iShares Investment Grade Corporate Bond ETF", "EEM": "iShares Emerging Markets ETF",
    "EFA": "iShares MSCI EAFE ETF", "EWJ": "iShares MSCI Japan ETF",
    "FXI": "iShares China Large-Cap ETF", "INDA": "iShares MSCI India ETF",
    "EWZ": "iShares MSCI Brazil ETF", "ILF": "iShares Latin America 40 ETF",
    "SMH": "VanEck Semiconductor ETF", "IBB": "iShares Biotechnology ETF",
    "XBI": "SPDR S&P Biotech ETF", "KRE": "SPDR S&P Regional Banking ETF",
    "KBE": "SPDR S&P Bank ETF", "XHB": "SPDR S&P Homebuilders ETF",
    "ITB": "iShares U.S. Home Construction ETF", "VIS": "Vanguard Industrials ETF",
    "XAR": "SPDR S&P Aerospace & Defense ETF", "GDX": "VanEck Gold Miners ETF",
    "ACWI": "iShares MSCI ACWI ETF", "VT": "Vanguard Total World Stock ETF",
    "VGK": "Vanguard FTSE Europe ETF", "VEA": "Vanguard FTSE Developed Markets ETF",
    "VWO": "Vanguard FTSE Emerging Markets ETF", "EEMV": "iShares MSCI Emerging Markets Min Vol ETF",
    "IEMG": "iShares Core MSCI Emerging Markets ETF", "SCHF": "Schwab International Equity ETF",
    "SCHE": "Schwab Emerging Markets Equity ETF", "SCHD": "Schwab U.S. Dividend Equity ETF",
    "DVY": "iShares Select Dividend ETF", "SDY": "SPDR S&P Dividend ETF",
    "XLC": "Communication Services Select Sector SPDR",
    "AGG": 'iShares Core U.S. Aggregate Bond ETF',
    "AMLP": 'Alerian MLP ETF',
    "BND": 'Vanguard Total Bond Market ETF',
    "DBC": 'Invesco DB Commodity Index Tracking Fund',
    "IJH": 'iShares Core S&P Mid-Cap ETF',
    "IJR": 'iShares Core S&P Small-Cap ETF',
    "IVV": 'iShares Core S&P 500 ETF',
    "IYR": 'iShares U.S. Real Estate ETF',
    "JNK": 'SPDR Bloomberg High Yield Bond ETF',
    "MDY": 'SPDR S&P MidCap 400 ETF',
    "PFF": 'iShares Preferred and Income Securities ETF',
    "SCHG": 'Schwab U.S. Large-Cap Growth ETF',
    "SCHP": 'Schwab U.S. TIPS ETF',
    "SCHV": 'Schwab U.S. Large-Cap Value ETF',
    "SCHX": 'Schwab U.S. Large-Cap ETF',
    "SCHZ": 'Schwab U.S. Aggregate Bond ETF',
    "SHY": 'iShares 1-3 Year Treasury Bond ETF',
    "TIP": 'iShares TIPS Bond ETF',
    "VCIT": 'Vanguard Intermediate-Term Corporate Bond ETF',
    "VNQ": 'Vanguard Real Estate ETF',
    "VOO": 'Vanguard S&P 500 ETF',
    "VXUS": 'Vanguard Total International Stock ETF',
}
POOL_SIZE = len(UNIVERSE) + len(ETF_UNIVERSE)


def pick_tickers(seed: int = 21, n: int = 10):
    """Pick *n* names from the big pool. Returns (stocks, etfs).

    Each run is a fresh random draw, so most names change every time. Two
    or three of the ten are ETFs. The seed only fixes the draw, so the same
    seed always gives the same ten names.
    """
    rng = random.Random(seed)
    n_etf = rng.choice([2, 2, 3]) if n >= 5 else rng.randint(0, n)
    stocks = sorted(rng.sample(UNIVERSE, n - n_etf))
    etfs = sorted(rng.sample(ETF_UNIVERSE, n_etf))
    return stocks, etfs

# Sector at the time. A food or healthcare company is steadier than a chip or
# AI company, so the two do not get the same short treatment. The classes and
# the thresholds come from rules.py, the same module the main page uses.
STABLE_SECTORS = R.STABLE_SECTORS
CYCLICAL_SECTORS = R.CYCLICAL_SECTORS
SECTOR_MAP = {
    **{t: "Technology" for t in (
        "AAPL", "MSFT", "NVDA", "AMD", "MU", "TXN", "QCOM", "AVGO", "ORCL", "CRM",
        "ADBE", "CSCO", "INTC", "IBM", "HPQ", "HPE", "NTAP", "WDC", "STX", "ANSS",
        "ADSK", "CDNS", "SNPS", "FFIV", "AKAM", "JNPR", "NOW", "TEAM", "EPAM", "XRX")},
    **{t: "Communication Services" for t in ("GOOGL", "META", "NFLX", "DIS", "T", "VZ", "TMUS", "TWTR", "CMCSA", "CHTR")},
    **{t: "Consumer Cyclical" for t in (
        "AMZN", "HD", "LOW", "NKE", "MCD", "TGT", "KSS", "M", "JWN", "BBY",
        "GPS", "F", "GM", "BBBY", "FOSL", "EA", "TTWO", "UAA", "UA", "RL",
        "PVH", "SBUX", "LULU", "MAR", "HLT", "YUM", "CMG", "DRI", "WYN", "EXPE", "BKNG")},
    **{t: "Consumer Defensive" for t in ("KO", "PEP", "PG", "WMT", "COST", "KHC", "MO", "PM", "WBA", "CVS", "TAP", "STZ", "SAM", "MNST", "MKC", "GIS", "HRL", "TSN", "K", "SJM", "CL")},
    **{t: "Financial Services" for t in (
        "JPM", "BAC", "WFC", "C", "GS", "MS", "AXP", "USB", "PNC", "SCHW", "V", "MA",
        "BRK-B", "MET", "PRU", "AFL", "ALL", "TRV", "CB", "PGR", "CME", "ICE", "NDAQ", "COF", "DFS", "SYF", "FITB", "KEY", "MTB", "ALLY")},
    **{t: "Healthcare" for t in ("JNJ", "PFE", "MRK", "ABBV", "UNH", "AMGN", "GILD", "BIIB", "REGN", "VRTX", "ILMN", "SYK", "BSX", "MDT", "ABT", "DHR", "TMO", "ISRG", "HOLX", "ZTS", "IDXX")},
    **{t: "Energy" for t in ("XOM", "CVX", "COP", "SLB", "HAL", "OXY", "PSX", "VLO", "MPC", "KMI", "WMB", "OKE", "EOG")},
    **{t: "Industrials" for t in ("BA", "CAT", "DE", "MMM", "GE", "EMR", "ETN", "JCI", "HON", "UNP", "CSX", "NSC", "LUV", "DAL", "FDX", "UPS", "FAST", "GWW", "CTAS")},
    **{t: "Basic Materials" for t in ("NEM", "FCX", "AA", "X", "DOW", "DD", "LYB", "APD", "SHW", "PPG", "IFF", "ALB", "MOS", "FMC")},
    **{t: "Technology" for t in ("FIS", "FISV", "GPN", "FLT", "PAYC", "PCTY", "RNG", "PAYX", "ADP")},
    **{t: "Utilities" for t in ("NEE", "DUK", "SO", "EXC", "AEP", "SRE", "PEG", "ETR", "D")},
    **{t: "Real Estate" for t in ("AMT", "CCI", "EQIX", "PLD", "SPG", "PSA", "AVB", "EQR", "WY", "DLR")},
    "GPRO": "Consumer Cyclical",
    "ECL": "Basic Materials",
    # Sectors for the wider Yahoo Finance pool added above.
    **{t: "Financial Services" for t in (
        "AON", "AJG", "RJF", "TROW", "BEN", "NTRS", "STT", "HIG", "L", "CNA", "AMP", "J")},
    **{t: "Consumer Cyclical" for t in (
        "AZO", "ORLY", "ROST", "TJX", "DG", "DLTR", "KMX", "CPRT", "MTD", "URI", "WCC", "ALLE")},
    **{t: "Healthcare" for t in ("WST", "MCK", "CAH", "HSIC", "COO", "ZBH", "BAX", "BDX")},
    **{t: "Communication Services" for t in ("FOX", "FOXA", "NWSA", "NWS", "OMC")},
    **{t: "Basic Materials" for t in ("CTVA",)},
    # Sectors for the near-500 pool (verified names above).
    **{t: "Basic Materials" for t in ("BALL", "CE", "NDSN", "VMC",)},
    **{t: "Consumer Cyclical" for t in ("BBWI", "BWA", "CXW", "DECK", "DHI", "DPZ", "EBAY", "GNRC", "HAS", "LEN", "LVS", "LYV", "MAS", "MAT", "MGM", "MTN", "PENN", "PII", "RCL", "TPR", "TSCO", "TSLA", "ULTA",)},
    **{t: "Consumer Defensive" for t in ("BF-B", "CAG", "CHD", "CLX", "CPB", "EL", "KMB", "KR",)},
    **{t: "Energy" for t in ("APA", "BKR", "DVN", "EPD", "EQT", "ET", "FANG", "HP",)},
    **{t: "Financial Services" for t in ("ACGL", "AIG", "AIZ", "APO", "BLK", "BR", "BRO", "CBOE", "FDS", "GL", "HBAN", "HBM", "KKR", "MSCI", "RF", "TFC", "UNM", "WRB", "ZION",)},
    **{t: "Healthcare" for t in ("A", "ALGN", "BIO", "BMY", "CI", "CNC", "DXCM", "EW", "HCA", "HUM", "INCY", "LH", "LLY", "PODD", "PRGO", "RMD", "STE", "UHS", "WAT", "XRAY",)},
    **{t: "Industrials" for t in ("AIT", "ALK", "AME", "AOS", "APTV", "AVY", "AWK", "AXON", "CHRW", "CMI", "DOV", "EFX", "EXPD", "GD", "GPC", "GRMN", "HII", "IEX", "IT", "JBHT", "LII", "LMT", "NOC", "NUE", "NVR", "ODFL", "PCAR", "PH", "PKG", "POOL", "PWR", "RHI", "ROK", "RSG", "RTX", "SNA", "SWK", "TDG", "TEL", "TRMB", "TT", "TXT", "UAL", "VFC", "WAB", "WM", "WWD", "XYL",)},
    **{t: "Real Estate" for t in ("AIV", "ARE", "BXP", "CBRE", "CPT", "CSGP", "EPR", "ESS", "FRT", "HST", "IRM", "KIM", "MAC", "O", "REG", "SBAC", "SLG", "SUI", "UDR", "VNO", "VTR",)},
    **{t: "Technology" for t in ("ADI", "AMAT", "APH", "ASML", "CTSH", "ENPH", "FTNT", "GEN", "GLW", "KLAC", "MCHP", "MPWR", "NXPI", "PTC", "TER", "VRSK", "VRSN", "ZBRA",)},
    **{t: "Utilities" for t in ("AEE", "ATO", "CMS", "CNP", "DTE", "ED", "EIX", "ES", "EVRG", "EXR", "FE", "NI", "NRG", "PNW", "PPL", "WEC", "XEL",)},
}


# ---------- 1. Point-in-time data ------------------------------------------

_SEC_FACTS: dict[str, dict] = {}
_SEC_MAP: dict[str, int] | None = None
_SEC_LOCK = threading.Lock()


def _sec_map() -> dict[str, int]:
    global _SEC_MAP
    if _SEC_MAP is None:
        r = requests.get(
            "https://www.sec.gov/files/company_tickers.json", headers=SEC_HEAD, timeout=20
        )
        r.raise_for_status()
        _SEC_MAP = {v["ticker"]: int(v["cik_str"]) for v in r.json().values()}
    return _SEC_MAP


def sec_facts(ticker: str) -> dict:
    """Every XBRL fact the company ever filed. Cached per ticker."""
    with _SEC_LOCK:
        if ticker in _SEC_FACTS:
            return _SEC_FACTS[ticker]
    cik = _sec_map().get(ticker)
    facts: dict = {}
    if cik is not None:
        r = requests.get(
            f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json",
            headers=SEC_HEAD, timeout=30,
        )
        r.raise_for_status()
        facts = r.json()
    with _SEC_LOCK:
        _SEC_FACTS[ticker] = facts
    return facts


def annual_row(facts: dict, tags: tuple[str, ...], as_of: str,
               unit: str = "USD", need_span: bool = True, max_age: int = 550):
    """Newest yearly row across ALL the tags, filed by as_of and not too old."""
    best = None
    for ns in ("us-gaap", "dei"):
        for tag in tags:
            units = facts.get("facts", {}).get(ns, {}).get(tag, {}).get("units", {})
            for x in units.get(unit) or units.get("USD") or []:
                end = x.get("end", "9999")
                if x.get("form") not in ("10-K", "10-K/A") or end > as_of or x.get("filed", end) > as_of:
                    continue
                if need_span:
                    if "start" not in x:
                        continue
                    days = (date.fromisoformat(end) - date.fromisoformat(x["start"])).days
                    if not 300 <= days <= 400:
                        continue
                if best is None or end > best["end"]:
                    best = x
    if best is None:
        return None
    age = (date.fromisoformat(as_of) - date.fromisoformat(best["end"])).days
    return best if age <= max_age else None


def annual(facts: dict, tags: tuple[str, ...], as_of: str = AS_OF,
           unit: str = "USD", need_span: bool = True) -> float:
    """Latest yearly value the company filed on or before the date."""
    row = annual_row(facts, tags, as_of, unit, need_span)
    return float(row["val"]) if row else np.nan


REVENUE_TAGS = ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
                "SalesRevenueGoodsNet", "RevenueFromContractWithCustomerIncludingAssessedTax",
                "RegulatedAndUnregulatedOperatingRevenue", "RevenuesNetOfInterestExpense",
                "RealEstateRevenueNet")
INCOME_TAGS = ("NetIncomeLoss",)
EBIT_TAGS = ("OperatingIncomeLoss",)
DA_TAGS = ("DepreciationDepletionAndAmortization", "DepreciationAndAmortization")
CFO_TAGS = ("NetCashProvidedByUsedInOperatingActivities",)
CAPEX_TAGS = ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets")
CASH_TAGS = ("CashAndCashEquivalentsAtCarryingValue",
             "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents")
EQUITY_TAGS = ("StockholdersEquity",)
DEBT_TAGS = ("LongTermDebtNoncurrent", "LongTermDebt", "LongTermDebtAndCapitalLeaseObligations")


def fundamentals(ticker: str, as_of: str = AS_OF) -> dict:
    """The 10-K numbers a reader could see on the as-of date."""
    f = sec_facts(ticker)
    if not f:
        return {}
    revenue = annual(f, REVENUE_TAGS, as_of)
    cfo = annual(f, CFO_TAGS, as_of)
    capex = annual(f, CAPEX_TAGS, as_of)
    debt = annual(f, DEBT_TAGS, as_of, need_span=False)
    current = annual(f, ("LongTermDebtCurrent",), as_of, need_span=False)
    shares = annual(f, ("EntityCommonStockSharesOutstanding",), as_of, unit="shares", need_span=False)
    return {
        "name": f.get("entityName", ticker),
        "revenue": revenue,
        "revenue_prev": _annual_prev(f, REVENUE_TAGS, as_of),
        "net_income": annual(f, INCOME_TAGS, as_of),
        "ebit": annual(f, EBIT_TAGS, as_of),
        "da": annual(f, DA_TAGS, as_of),
        "fcf": (cfo - capex) if np.isfinite(cfo) and np.isfinite(capex) else np.nan,
        "cash": annual(f, CASH_TAGS, as_of, need_span=False),
        "debt": (debt + (current if np.isfinite(current) else 0)) if np.isfinite(debt) else np.nan,
        "equity": annual(f, EQUITY_TAGS, as_of),
        "shares": shares,
    }


def _annual_prev(facts: dict, tags: tuple[str, ...], as_of: str) -> float:
    """The year before the latest one, for year-on-year growth."""
    latest = annual(facts, tags, as_of)
    if not np.isfinite(latest):
        return np.nan
    # take the year that ended 330 to 430 days before the newest one
    latest_row = annual_row(facts, tags, as_of)
    if latest_row is None:
        return np.nan
    end_prev = (date.fromisoformat(latest_row["end"]) - timedelta(days=365)).isoformat()
    row = annual_row(facts, tags, end_prev)
    return float(row["val"]) if row else np.nan


def price_panel(tickers: list[str], start: str = "1999-01-01") -> pd.DataFrame:
    """Adjusted closes for every ticker and the S&P 500, in one download."""
    return _price_panel(tuple(sorted(tickers)), start)


@lru_cache(maxsize=16)
def _price_panel(tickers: tuple[str, ...], start: str) -> pd.DataFrame:
    """Cached download, so a second run on the same stocks is fast."""
    raw = yf.download(list(tickers) + ["^GSPC", "^SP500TR"], start=start, auto_adjust=True, progress=False)
    close = raw["Close"]
    return close.dropna(how="all")


# ---------- 2. The call, on 2018 data only ---------------------------------


def market_inputs(bench: pd.Series) -> dict:
    """Market (macro) inputs from the S&P 500 series up to the call date.

    The caller passes only the series cut at the call date, so no later
    data can leak in. Returns bp_gap, sp_1y and sp_2y for rules.market_regime.
    """
    bench = bench.dropna()
    out = {"bp_gap": None, "sp_1y": None, "sp_2y": None}
    if len(bench) >= 200:
        sma200 = float(bench.tail(200).mean())
        if sma200 and np.isfinite(sma200):
            out["bp_gap"] = float(bench.iloc[-1] / sma200 - 1)
    if len(bench) > 252:
        out["sp_1y"] = float(bench.iloc[-1] / bench.iloc[-252] - 1)
    if len(bench) > 504:
        out["sp_2y"] = float(bench.iloc[-1] / bench.iloc[-504] - 1)
    return out


BREADTH_TICKERS = ("RSP", "IWM", "SPY", "HYG", "LQD", "XLY", "XLP", "TLT")


def breadth_map(panel, as_of: str):
    """Breadth signs at the call date, from a panel cut at that date.

    panel must already be cut to <= as_of by the caller. The panel index is
    tz-aware, so the cut uses a tz-aware timestamp. Needs the breadth ETF
    columns; returns {} when they are absent or data is short. Never raises.
    """
    try:
        idx = panel.index
        tz = getattr(idx, "tz", None)
        cut_at = pd.Timestamp(as_of, tz=tz) if tz is not None else pd.Timestamp(as_of)
        sub = panel.loc[:cut_at]
        need = {"RSP", "SPY", "IWM", "HYG", "LQD", "XLY", "XLP", "TLT"}
        if not need.issubset(set(sub.columns)):
            return {}
        look = 63
        def ratio_return(num, den):
            r = (sub[num] / sub[den]).dropna()
            if len(r) < 2:
                return None
            back = r.iloc[-(look + 1)] if len(r) > look else r.iloc[0]
            if back and back > 0 and np.isfinite(back) and np.isfinite(r.iloc[-1]):
                return float(r.iloc[-1] / back - 1)
            return None
        signs = {
            "rsp_spy": ratio_return("RSP", "SPY"),
            "iwm_spy": ratio_return("IWM", "SPY"),
            "hyg_lqd": ratio_return("HYG", "LQD"),
            "spy_tlt": ratio_return("SPY", "TLT"),
            "xly_xlp": ratio_return("XLY", "XLP"),
        }
        return signs
    except Exception:
        return {}

try:
    _sr_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "stock_rankings.json")
    with open(_sr_path, encoding="utf-8") as _fh:
        SECTOR_MAP.update({r["ticker"]: r["sector"] for r in json.load(_fh)["rows"] if r.get("sector")})
except (OSError, ValueError, KeyError):
    pass



@lru_cache(maxsize=1)
def ten_minus_two():
    import io

    r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=T10Y2Y", timeout=10)
    return pd.read_csv(io.StringIO(r.text), index_col=0, parse_dates=True, na_values=".").iloc[:, 0].dropna()


def decide_etf(ticker: str, price: pd.Series, bench: pd.Series, breadth=None) -> dict:
    """Score one ETF on price data only, up to the call date.

    An ETF has no 10-K revenue or debt to score. The call uses the price trend
    and the two-year gap against the S&P 500. It is always Long or Short.

    Long-term rule: never short an ETF, ever. Broad or narrow, SPY, QQQ, DIA,
    IWM, XLE, GLD and every other fund in the pool are always Long. A weak
    score today does not change that. Most companies in the fund recover over
    time, so the fund recovers too.
    """
    price = price.dropna()
    px = float(price.iloc[-1])
    sma200 = float(price.tail(200).mean()) if len(price) >= 200 else np.nan
    r12 = float(price.iloc[-1] / price.iloc[-252] - 1) if len(price) > 252 else np.nan
    b12 = float(bench.iloc[-1] / bench.iloc[-252] - 1) if len(bench) > 252 else np.nan
    r24 = float(price.iloc[-1] / price.iloc[-504] - 1) if len(price) > 504 else np.nan
    b24 = float(bench.iloc[-1] / bench.iloc[-504] - 1) if len(bench) > 504 else np.nan
    factors = []
    if np.isfinite(sma200):
        gap = px / sma200 - 1
        factors.append(("Price trend", 1 if gap > 0.02 else -1 if gap < -0.02 else 0,
                        f"{gap:+.1%} against the 200-day average"))
    if np.isfinite(r12) and np.isfinite(b12):
        gap = r12 - b12
        factors.append(("12-month momentum", 1 if gap > 0.05 else -1 if gap < -0.05 else 0,
                        f"{r12:+.1%} vs S&P 500 {b12:+.1%}"))
    stock_row = R.stock_trend(
        (r24 - b24) if np.isfinite(r24) and np.isfinite(b24) else None,
        (r12 - b12) if np.isfinite(r12) and np.isfinite(b12) else None,
    )
    factors.append(("Stock trend against the S&P 500", stock_row["points"], stock_row["detail"]))
    r6 = float(price.iloc[-1] / price.iloc[-126] - 1) if len(price) > 126 else np.nan
    b6 = float(bench.iloc[-1] / bench.iloc[-126] - 1) if len(bench) > 126 else np.nan
    if np.isfinite(r6) and np.isfinite(b6):
        gap = r6 - b6
        factors.append(("6-month momentum", 1 if gap > 0.03 else -1 if gap < -0.03 else 0,
                        f"{r6:+.1%} vs S&P 500 {b6:+.1%} in 6 months"))
    total = sum(f[1] for f in factors)
    decline = R.decline_score(None, stock_row)
    name = ETF_INFO.get(ticker, ticker)
    _mkt = market_inputs(bench)
    _market = R.market_regime2(_mkt["bp_gap"], _mkt["sp_1y"], _mkt["sp_2y"], breadth=breadth)
    call = R.decide_stance(total, "Neutral", "Large", decline,
                           kind="etf", ticker=ticker, name=name, market=_market)
    horizon = call.get("horizon") or R.horizon_view(call["stance"], "etf", ticker, name)
    why = R.why_call(call["stance"], total, gate=call.get("gate", ""),
                     tiebreak=call.get("tiebreak", ""), horizon=horizon, factors=factors,
                     market=_market)
    return {
        "ticker": ticker, "name": name,
        "call": call["stance"], "sector": "ETF", "sector_class": "Neutral",
        "size": "Large", "gate": call.get("gate", ""), "overruled": False, "decline": decline,
        "business_trend": "Not scored (ETF)", "stock_trend": stock_row["label"],
        "score": total, "price_2018": px, "beta": _beta(price, bench),
        "dcf_2018": None, "factors": factors, "kind": "ETF",
        "market": _market, "market_regime": _market["regime"],
        "horizon": horizon, "why": why, "why_summary": why["summary"],
        "long_term_note": horizon.get("hold", "") + " " + horizon.get("reason", ""),
    }


@lru_cache(maxsize=2048)
def real_price(ticker, as_of):
    """The price a buyer really paid that day."""
    t = yf.Ticker(ticker)
    start = (date.fromisoformat(as_of) - timedelta(days=10)).isoformat()
    end = (date.fromisoformat(as_of) + timedelta(days=1)).isoformat()
    close = t.history(start=start, end=end, auto_adjust=False)["Close"].dropna()
    later = t.splits[t.splits.index.strftime("%Y-%m-%d") > as_of]
    return float(close.iloc[-1] * later.prod()) if len(close) else np.nan


def decide(ticker: str, price: pd.Series, bench: pd.Series, fund: dict,
           rf: float, breadth=None) -> dict:
    """Score one stock with data up to the call date. No later data is used."""
    price = price.dropna()
    px = float(price.iloc[-1])
    sma200 = float(price.tail(200).mean()) if len(price) >= 200 else np.nan
    r12 = float(price.iloc[-1] / price.iloc[-252] - 1) if len(price) > 252 else np.nan
    b12 = float(bench.iloc[-1] / bench.iloc[-252] - 1) if len(bench) > 252 else np.nan
    r24 = float(price.iloc[-1] / price.iloc[-504] - 1) if len(price) > 504 else np.nan
    b24 = float(bench.iloc[-1] / bench.iloc[-504] - 1) if len(bench) > 504 else np.nan

    shares = fund.get("shares", np.nan)
    fin = fund.get("fcf", np.nan)
    ni = fund.get("net_income", np.nan)
    px_then = fund.get("price_then", px)
    mcap = px_then * shares if np.isfinite(shares) else np.nan
    factors, fv = [], None

    # Trend
    if np.isfinite(sma200):
        gap = px / sma200 - 1
        factors.append(("Price trend", 1 if gap > 0.02 else -1 if gap < -0.02 else 0,
                        f"{gap:+.1%} against the 200-day average"))
    # Momentum against the market, two years. A former champion that is losing
    # ground shows up here, even when it is still one of the largest companies.
    if np.isfinite(r12) and np.isfinite(b12):
        gap = r12 - b12
        factors.append(("12-month momentum", 1 if gap > 0.05 else -1 if gap < -0.05 else 0,
                        f"{r12:+.1%} vs S&P 500 {b12:+.1%}"))
    stock_row = R.stock_trend(
        (r24 - b24) if np.isfinite(r24) and np.isfinite(b24) else None,
        (r12 - b12) if np.isfinite(r12) and np.isfinite(b12) else None,
    )
    factors.append(("Stock trend against the S&P 500", stock_row["points"], stock_row["detail"]))
    # Earnings multiple
    if np.isfinite(mcap) and np.isfinite(ni) and ni != 0:
        pe = mcap / ni
        pts = 1 if 0 < pe < 15 else -1 if (pe > 35 or pe < 0) else 0
        factors.append(("P/E", pts, f"{pe:.1f}x on {mcap / 1e9:,.0f}bn market cap"))
    # Cash yield
    if np.isfinite(mcap) and mcap > 0 and np.isfinite(fin):
        y = fin / mcap
        factors.append(("Free cash flow yield", 1 if y > 0.05 else -1 if y <= 0 else 0,
                        f"{y:+.1%} of market cap"))
    # Growth. A business that cannot grow is a short idea.
    rev, prev = fund.get("revenue", np.nan), fund.get("revenue_prev", np.nan)
    g = np.nan
    if np.isfinite(rev) and np.isfinite(prev) and prev:
        g = rev / prev - 1
        # Only a big fall earns the full two points down. A small dip is one.
        pts = 1 if g > 0.10 else -2 if g <= -0.05 else -1 if g < 0 else 0
        factors.append(("Revenue growth", pts, f"{g:+.1%} against the year before"))

    # Lots of debt is a short idea. Net debt against EBITDA shows the load.
    ebit, da = fund.get("ebit", np.nan), fund.get("da", np.nan)
    debt, cash = fund.get("debt", np.nan), fund.get("cash", np.nan)
    if np.isfinite(ebit) and np.isfinite(da) and np.isfinite(debt):
        ebitda = ebit + da
        net_debt = debt - (cash if np.isfinite(cash) else 0)
        if ebitda > 0:
            lev = net_debt / ebitda
            pts = -1 if lev > 3 else 1 if lev < 0 else 0
            factors.append(("Debt against EBITDA", pts, f"{lev:.1f}x net debt"))

    # A mature business that has already done everything: slow growth but a
    # high cash margin, so there is little left to invest in new growth.
    if np.isfinite(g) and np.isfinite(rev) and rev > 0 and np.isfinite(fin):
        margin = fin / rev
        # Slow but positive growth. A falling top line is already scored above,
        # so it is not counted twice here.
        if 0 <= g < 0.03 and margin > 0.10:
            factors.append(("Mature business", -1,
                            f"growth {g:+.1%} with a {margin:.0%} cash margin"))

    # The business trend. Big is not the same as safe: a mega-cap can sell less
    # every year and fall, while a steady brand can keep growing (Coca-Cola vs
    # Nike). Size alone never adds a point in this test.
    biz_row = R.business_trend([prev, rev], g if np.isfinite(g) else None)
    factors.append(("Business trend (revenue)", biz_row["points"], biz_row["detail"]))
    # DCF with 2018 inputs
    beta = _beta(price, bench)
    if np.isfinite(fin) and fin > 0 and np.isfinite(shares) and np.isfinite(mcap):
        ke = capm(rf, beta, ERP)
        debt = fund.get("debt", np.nan)
        cash = fund.get("cash", np.nan)
        debt = 0.0 if not np.isfinite(debt) else debt
        cash = 0.0 if not np.isfinite(cash) else cash
        w = wacc(mcap, debt, ke, COST_DEBT, TAX)
        g1 = 0.08
        if np.isfinite(rev) and np.isfinite(prev) and prev > 0:
            g1 = float(np.clip((rev / prev - 1), -0.05, 0.20))
        path = [g1 + (0.04 - g1) * t / 5 for t in range(1, 6)]
        try:
            val = dcf(fin, path, w, G_TERM, debt - cash, shares)
            fv = val["value_per_share"]
            gap = fv / px_then - 1
            factors.append(("DCF value", 1 if gap > 0.20 else -1 if gap < -0.20 else 0,
                            f"{fv:,.2f} vs price {px:,.2f} ({gap:+.0%})"))
        except ValueError:
            pass

    # Sector stability. A food company is steadier than an AI company. Size is
    # shown but adds no points: being big is not a reason to go long.
    sector = SECTOR_MAP.get(ticker, "")
    cls = R.sector_class(sector)
    size = R.size_class(mcap if np.isfinite(mcap) else None)
    factors.append(("Sector stability", 1 if cls == "Stable" else -1 if cls == "Cyclical" else 0,
                    sector or "unknown sector"))
    if np.isfinite(mcap):
        factors.append(("Company size", 0,
                        f"{mcap / 1e9:,.0f}bn market cap: size alone adds no points"))

    total = sum(f[1] for f in factors)
    # Every stock gets a call. rules.py holds the thresholds, so this test and
    # the main page can never disagree. A weak case cannot short a stable, large
    # company (the Coca-Cola rule) unless the business is clearly declining.
    decline = R.decline_score(biz_row, stock_row)
    _bdebt = fund.get("debt", np.nan)
    _bcash = fund.get("cash", np.nan)
    _bnd = None
    _bdt = None
    if np.isfinite(_bdebt):
        _bnd = float(_bdebt) - (float(_bcash) if np.isfinite(_bcash) else 0.0)
    if _bnd is not None and np.isfinite(rev) and rev > 0:
        _bdt = _bnd / float(rev)
    _mkt = market_inputs(bench)
    _market = R.market_regime2(_mkt["bp_gap"], _mkt["sp_1y"], _mkt["sp_2y"], breadth=breadth)
    call = R.decide_stance(total, cls, size, decline,
                           kind="stock", ticker=ticker,
                           name=fund.get("name", ticker), sector=sector,
                           net_debt=_bnd, debt_to_revenue=_bdt, market=_market)
    horizon = call.get("horizon") or R.horizon_view(
        call["stance"], "stock", ticker, fund.get("name", ticker), sector, size)
    why = R.why_call(call["stance"], total, gate=call["gate"],
                     tiebreak=call.get("tiebreak", ""), horizon=horizon, factors=factors,
                     market=_market)
    return {
        "ticker": ticker, "name": fund.get("name", ticker), "call": call["stance"],
        "sector": sector, "sector_class": cls, "size": size,
        "gate": call["gate"], "overruled": call["overruled"], "decline": decline,
        "business_trend": biz_row["label"], "stock_trend": stock_row["label"],
        "score": total, "price_2018": px, "beta": beta, "rf": rf,
        "dcf_2018": fv, "factors": factors,
        "market": _market, "market_regime": _market["regime"],
        "horizon": horizon, "why": why, "why_summary": why["summary"],
        "long_term_note": horizon.get("hold", "") + " " + horizon.get("reason", ""),
    }


def _beta(price: pd.Series, bench: pd.Series) -> float:
    joined = pd.concat([price.pct_change(), bench.pct_change()], axis=1).dropna()
    joined = joined.tail(504)  # two years of daily returns
    if len(joined) < 100:
        return 1.0
    cov = np.cov(joined.iloc[:, 0], joined.iloc[:, 1])
    return float(np.clip(cov[0, 1] / cov[1, 1], 0.2, 2.5)) if cov[1, 1] else 1.0


# ---------- 3. Run and judge -----------------------------------------------


# ---------- background jobs -------------------------------------------------
# The page starts a job here, then polls it. This module is imported, so these
# globals stay alive between page reruns. (Globals in the page script itself
# are rebuilt on every rerun, so a job stored there would be lost.)

JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()


def start_job(n: int, seed: int, as_of: str = AS_OF, check_on: str = "today") -> str:
    """Start a backtest in a thread. Returns the job id."""
    as_of, check_on = clamp_dates(as_of, check_on)
    job_id = uuid.uuid4().hex
    with JOBS_LOCK:
        JOBS[job_id] = {
            "status": "running", "started": time.time(),
            "step": "Starting the test", "seed": seed,
            "as_of": as_of, "check_on": check_on,
        }

    def run() -> None:
        def progress(text: str) -> None:
            with JOBS_LOCK:
                if job_id in JOBS:
                    JOBS[job_id]["step"] = text

        try:
            result = run_backtest(n=n, seed=seed, as_of=as_of, check_on=check_on, progress=progress)
            with JOBS_LOCK:
                JOBS[job_id] = {
                    "status": "done", "result": result, "step": "Finished",
                    "started": JOBS[job_id].get("started", time.time()), "seed": seed,
                    "as_of": as_of, "check_on": check_on,
                }
        except Exception as exc:
            with JOBS_LOCK:
                JOBS[job_id] = {
                    "status": "error", "error": f"{type(exc).__name__}: {exc}",
                    "step": "Stopped with an error",
                    "started": JOBS[job_id].get("started", time.time()), "seed": seed,
                    "as_of": as_of, "check_on": check_on,
                }

    threading.Thread(target=run, daemon=True).start()
    return job_id


def job(job_id: str | None) -> dict:
    """A copy of one job, or {} when it is gone."""
    if not job_id:
        return {}
    with JOBS_LOCK:
        return dict(JOBS.get(job_id) or {})


def drop_job(job_id: str | None) -> None:
    if not job_id:
        return
    with JOBS_LOCK:
        JOBS.pop(job_id, None)


def _prefetch(ticker: str) -> str:
    """Download one company's filings. Errors are handled in the main loop."""
    try:
        sec_facts(ticker)
    except Exception:
        pass
    return ticker


# Per-call results at one date are a cross-section, not a time series. So the
# ratio names below say "like": sharpe_like is mean/std across calls, and
# sortino_like uses only the losing calls. Neither is an annual ratio.
STATS_NOTE = (
    "Per-call returns at one date; sharpe_like is mean/std across calls, "
    "not an annual Sharpe."
)

# Per-call risk numbers use a 0% risk-free rate per call by default. These
# are trade returns (one return per call), not daily returns, so the Sharpe
# here is not the same number as a fund's daily-return Sharpe.
RISK_FREE_PER_CALL = 0.0
RISK_STATS_NOTE = (
    "Per-call (trade) returns, risk-free rate 0% per call. These are not "
    "daily returns, so this Sharpe is not a fund's daily Sharpe."
)


def performance_stats(returns, sp_return=None) -> dict:
    """Risk and result numbers for a list of per-call decimal returns.

    Pure helper. Never raises on empty or bad input: bad values are dropped
    and every number is None when there is nothing to score. A win is a
    return above zero. profit_factor is None when there are no losing
    returns, because a ratio with no losses says nothing.
    """
    try:
        vals = [float(x) for x in list(returns)] if returns is not None else []
    except Exception:
        vals = []
    vals = [v for v in vals if v == v and abs(v) != float("inf")]
    n = len(vals)
    if n == 0:
        return {
            "n": 0, "win_rate": None, "avg_return": None, "median_return": None,
            "best": None, "worst": None, "sharpe_like": None, "note": STATS_NOTE,
            "profit_factor": None, "expectancy": None, "downside_dev": None,
            "sortino_like": None, "max_loss": None, "mean_excess_vs_sp": None,
        }
    arr = np.asarray(vals, dtype=float)
    mean = float(arr.mean())
    wins = arr[arr > 0]
    losses = arr[arr < 0]
    std = float(arr.std(ddof=1)) if n > 1 else None
    downside_dev = float(losses.std()) if len(losses) else None  # population std
    try:
        sp = float(sp_return) if sp_return is not None else None
        if sp is not None and (sp != sp or abs(sp) == float("inf")):
            sp = None
    except Exception:
        sp = None
    return {
        "n": n,
        "win_rate": float(len(wins) / n),
        "avg_return": mean,
        "median_return": float(np.median(arr)),
        "best": float(arr.max()),
        "worst": float(arr.min()),
        "sharpe_like": float(mean / std) if std else None,
        "note": STATS_NOTE,
        "profit_factor": (
            float(wins.sum() / abs(losses.sum())) if len(losses) and losses.sum() != 0 else None
        ),
        "expectancy": mean,
        "downside_dev": downside_dev,
        "sortino_like": float(mean / downside_dev) if downside_dev else None,
        "max_loss": float(arr.min()),
        "mean_excess_vs_sp": float(mean - sp) if sp is not None else None,
    }


def group_stats(df) -> dict:
    """performance_stats for all calls, Long calls, and Short calls.

    Uses the "Our return" column (already signed by the call). Missing or
    empty groups get the empty shape from performance_stats, never an error.
    """
    empty = performance_stats([])
    none3 = {"all": dict(empty), "Long": dict(empty), "Short": dict(empty)}
    if df is None:
        return none3
    try:
        has_ret = "Our return" in df.columns and len(df) > 0
    except Exception:
        return none3
    if not has_ret:
        return none3
    sp = None
    if "S&P 500" in df.columns:
        try:
            sp = float(df["S&P 500"].iloc[0])
        except Exception:
            sp = None

    def _for(sub, with_sp=None):
        if sub is None or len(sub) == 0:
            return dict(empty)
        return performance_stats(list(sub["Our return"]), sp_return=with_sp)

    longs = df[df["Call"] == "Long"] if "Call" in df.columns else df.iloc[0:0]
    shorts = df[df["Call"] == "Short"] if "Call" in df.columns else df.iloc[0:0]
    return {"all": _for(df, sp), "Long": _for(longs), "Short": _for(shorts)}



def _clean_returns(returns) -> list:
    """Finite floats from any input list. Never raises."""
    try:
        vals = [float(x) for x in list(returns)] if returns is not None else []
    except Exception:
        return []
    return [v for v in vals if v == v and abs(v) != float("inf")]


def max_drawdown_of_returns(returns):
    """Worst peak-to-trough fall of the sequential compounded equity curve.

    Equity starts at 1.0 and each return is applied in the given order.
    The fall is a negative decimal (0.0 when equity never falls). None when
    there is nothing to compound.

    Compounded in log space: these returns are heterogeneous trades (many
    dates and horizons), so plain compounding can explode to ~1e19 and a
    later loss then reads as an absurd fall (e.g. -1.3e17). Log compounding
    plus a clamp keeps the answer inside [-100%, 0%] always. A return of
    -100% or worse (a short loss past -100%) wipes equity to 0 for good.
    """
    vals = _clean_returns(returns)
    if not vals:
        return None
    log_equity = 0.0
    log_peak = 0.0
    worst = 0.0
    for r in vals:
        if r <= -1.0:
            log_equity = float("-inf")
        elif log_equity != float("-inf"):
            log_equity += float(np.log1p(r))
        if log_equity == float("-inf"):
            fall = -1.0
        else:
            if log_equity > log_peak:
                log_peak = log_equity
            fall = float(np.exp(log_equity - log_peak) - 1.0)
            fall = max(-1.0, min(0.0, fall))
        if fall < worst:
            worst = fall
    return float(worst)


def risk_stats(returns, risk_free: float = 0.0) -> dict:
    """Per-call (trade return) risk numbers. Never raises.

    sharpe = (mean - risk_free) / std_return, where risk_free is a per-call
    decimal (0.0 by default) and std_return uses ddof=1. downside_dev is
    the CFA-style downside deviation against 0 over ALL calls:
    sqrt(mean(min(r, 0)^2)). sortino = mean / downside_dev. max_drawdown
    is from max_drawdown_of_returns (sequential compounding).
    """
    vals = _clean_returns(returns)
    n = len(vals)
    empty = {"n": 0, "mean_return": None, "std_return": None, "sharpe": None,
             "sortino": None, "downside_dev": None, "max_drawdown": None}
    if n == 0:
        return empty
    arr = np.asarray(vals, dtype=float)
    mean = float(arr.mean())
    try:
        rf = float(risk_free)
        if rf != rf or abs(rf) == float("inf"):
            rf = 0.0
    except Exception:
        rf = 0.0
    std = float(arr.std(ddof=1)) if n > 1 else None
    if std == 0:
        std = None
    downside = float(np.sqrt(np.mean(np.minimum(arr, 0.0) ** 2)))
    return {
        "n": n,
        "mean_return": mean,
        "std_return": std,
        "sharpe": float((mean - rf) / std) if std else None,
        "sortino": float(mean / downside) if downside > 0 else None,
        "downside_dev": downside,
        "max_drawdown": max_drawdown_of_returns(vals),
    }


def sharpe_table(df, min_calls: int = 3, risk_free: float = 0.0) -> list:
    """Small Sharpe table rows: all calls, Long, Short, then per ticker.

    Each row is {group, n, mean_return, sharpe, sortino, max_drawdown}.
    Only tickers with at least min_calls calls get their own row. Missing
    columns still give the three group rows with empty shape. Never raises.
    """
    def _row(label, rets):
        s = risk_stats(rets, risk_free=risk_free)
        return {"group": label, "n": s["n"], "mean_return": s["mean_return"],
                "sharpe": s["sharpe"], "sortino": s["sortino"],
                "max_drawdown": s["max_drawdown"]}

    rows = [_row("All calls", []), _row("Long calls", []), _row("Short calls", [])]
    try:
        if df is None or "Our return" not in df.columns:
            return rows
        rows[0] = _row("All calls", list(df["Our return"]))
        if "Call" in df.columns:
            rows[1] = _row("Long calls", list(df.loc[df["Call"] == "Long", "Our return"]))
            rows[2] = _row("Short calls", list(df.loc[df["Call"] == "Short", "Our return"]))
        if "Ticker" in df.columns:
            for tk, sub in df.groupby("Ticker"):
                if len(sub) >= int(min_calls):
                    rows.append(_row(str(tk), list(sub["Our return"])))
    except Exception:
        pass
    return rows


def random_calls_test(our_returns, stock_returns, calls, n_runs: int = 1000, seed: int = 0) -> dict:
    """Random-calls luck check: flip each Long/Short sign at random.

    Same calls, same dates, same tickers, same absolute returns — only the
    direction is picked by a coin. Repeats n_runs times. The real statistic
    is the mean of our signed returns. verdict: 'skill' when p_value < 0.05,
    'luck' when p_value > 0.20, else 'unclear'. Never raises.
    """
    empty = {"n": 0, "runs": int(n_runs) if isinstance(n_runs, int) else 0,
             "real_mean": None, "median": None, "p5": None, "p95": None,
             "share_beating": None, "p_value": None, "verdict": "unclear"}
    try:
        our = [float(x) for x in list(our_returns)]
        stock = [float(x) for x in list(stock_returns)]
        dirs = [str(x) for x in list(calls)]
    except Exception:
        return empty
    if not (len(our) == len(stock) == len(dirs)) or len(our) == 0:
        return empty
    our = [v for v in our if v == v and abs(v) != float("inf")]
    stock = [v for v in stock if v == v and abs(v) != float("inf")]
    if len(our) != len(stock) or len(our) == 0:
        return empty
    try:
        runs = int(n_runs)
    except Exception:
        runs = 1000
    if runs <= 0:
        return empty
    r = np.asarray(stock, dtype=float)
    is_long = np.asarray(dirs) == "Long"
    real_mean = float(np.where(is_long, r, 0.0).mean())      # an avoided stock earns 0
    rng = np.random.default_rng(seed)
    means = np.array([np.where(rng.permutation(is_long), r, 0.0).mean() for _ in range(runs)])
    count = int((means >= real_mean).sum())
    return {
        "n": len(our),
        "runs": runs,
        "real_mean": real_mean,
        "median": float(np.percentile(means, 50)),
        "p5": float(np.percentile(means, 5)),
        "p95": float(np.percentile(means, 95)),
        "share_beating": count / runs,
        "p_value": (1 + count) / (runs + 1),
        "verdict": ("skill" if (1 + count) / (runs + 1) < 0.05
                    else "luck" if (1 + count) / (runs + 1) > 0.20 else "unclear"),
    }


def _series_points(series, max_points: int = 400) -> list:
    """[(date_str, value), ...] from a Series; weekly last if too long."""
    try:
        s = series.dropna()
        if len(s) == 0:
            return []
        if len(s) > max_points:
            weekly = s.resample("W-FRI").last().dropna()
            if len(weekly) > 0:
                s = weekly
        return [(d.strftime("%Y-%m-%d"), float(v)) for d, v in s.items()]
    except Exception:
        return []


def equity_curves(panel, df, call_date=None, start_capital: float = 1000.0) -> dict:
    """Equity curves for the chart. Never raises.

    panel: price DataFrame (tickers + benchmark, ascending DatetimeIndex).
    df: results table with Ticker and Call (one row per call). A row may
    carry its own 'Call date'; otherwise call_date is used for every row,
    and with call_date=None the start is the first panel date (legacy).

    One sleeve per call row. Each sleeve starts on its call date with
    start_capital dollars. The entry price is the first valid panel price
    on or after the sleeve start, so each sleeve is worth exactly
    start_capital at its first shown date. 'Price then' is not used here.
    A Long sleeve is worth start_capital * price/entry. An Avoid sleeve
    is not held, so it stays at start_capital in cash. Missing days use
    the last price. A sleeve is 0 before its start date and is held to
    the END of the panel (the last panel date); it never stops at any
    check date.

    Strategy is the sum of all sleeve values. Ten calls on one day start
    at 10 * start_capital. SPY is the same money in the benchmark: for
    each sleeve, start_capital goes into the benchmark on the same start
    date (SPY when present, else ^GSPC) and is held to the end. Both
    lines start at the same value and cover the same dates.

    Per ticker: kept for compatibility only (the chart no longer draws
    them). start_capital at the first valid price on/after start, rebased
    so the first shown value is exactly start_capital ('Price then' is
    used as the entry only when within 2% of that first panel price).
    """
    out = {"per_ticker": {}, "strategy": pd.Series(dtype=float),
           "spy": None, "start": None}
    try:
        if panel is None or len(panel) == 0 or df is None or len(df) == 0:
            return out
        idx = pd.DatetimeIndex(panel.index).normalize()
        start_capital = float(start_capital)
        if call_date is None:
            default_start = idx[0]
        else:
            cd = pd.Timestamp(call_date)
            if getattr(idx, "tz", None) is not None and cd.tz is None:
                cd = cd.tz_localize(idx.tz)
            cd = cd.normalize()
            on_or_before = idx[idx <= cd]
            default_start = on_or_before[-1] if len(on_or_before) else idx[0]
        panel_n = panel.copy()
        panel_n.index = idx

        def _sleeve_start(row):
            """This row's call date on the panel index, or None."""
            raw = row.get("Call date") if hasattr(row, "get") else None
            ts = None
            if raw is not None and str(raw) != "":
                try:
                    ts = pd.Timestamp(raw)
                    if ts != ts:
                        ts = None
                except Exception:
                    ts = None
            if ts is None:
                ts = default_start
            ts = pd.Timestamp(ts)
            if getattr(idx, "tz", None) is not None and ts.tz is None:
                ts = ts.tz_localize(idx.tz)
            elif getattr(idx, "tz", None) is None and ts.tz is not None:
                ts = ts.tz_localize(None)
            return ts.normalize()

        def _entry(tk, row):
            """(entry price, first valid price on/after start) or (None, None)."""
            s = panel_n[tk]
            valid = s[s.index >= default_start].dropna()
            if len(valid) == 0:
                return None, None
            first_price = float(valid.iloc[0])
            try:
                entry_col = float(row.get("Price then", 0) or 0)
            except Exception:
                entry_col = 0.0
            if entry_col > 0 and first_price > 0 and abs(entry_col / first_price - 1) <= 0.02:
                return entry_col, first_price
            return first_price, first_price

        # Per-ticker curves (first row per ticker), dates >= start only.
        seen = set()
        for _, row in df.iterrows():
            tk = str(row.get("Ticker", ""))
            if tk in seen or tk not in panel_n.columns:
                continue
            seen.add(tk)
            entry, first_price = _entry(tk, row)
            if entry is None or entry <= 0 or first_price <= 0:
                continue
            s = panel_n[tk][panel_n.index >= default_start]
            # Rebase so the first shown value is exactly start_capital.
            out["per_ticker"][tk] = s * (start_capital / entry) * (entry / first_price)


        # Summed sleeves. Strategy and SPY both add one sleeve per call row.
        bench_col = "SPY" if "SPY" in panel_n.columns else "^GSPC"
        bench = panel_n[bench_col] if bench_col in panel_n.columns else None
        strat_parts, spy_parts = [], []
        for _, row in df.iterrows():
            tk = str(row.get("Ticker", ""))
            if tk not in panel_n.columns:
                continue
            sstart = _sleeve_start(row)
            prices = panel_n[tk][panel_n.index >= sstart].dropna()
            if len(prices) == 0:
                continue
            entry = float(prices.iloc[0])
            if entry <= 0 or entry != entry:
                continue
            full = panel_n[tk].reindex(idx).ffill()
            ratio = full / entry
            if str(row.get("Call", "Long")).strip().lower() == "long":
                val = start_capital * ratio
            else:
                val = pd.Series(start_capital, index=idx)
            val = val.where(idx >= sstart, 0.0)
            strat_parts.append(val.fillna(0.0))
            if bench is not None:
                bsub = bench[bench.index >= sstart].dropna()
                if len(bsub):
                    bentry = float(bsub.iloc[0])
                    if bentry > 0 and bentry == bentry:
                        bfull = bench.reindex(idx).ffill()
                        bval = start_capital * (bfull / bentry)
                        bval = bval.where(idx >= sstart, 0.0)
                        spy_parts.append(bval.fillna(0.0))

        if strat_parts:
            strategy = pd.concat(strat_parts, axis=1).sum(axis=1)
            first_start = min(_sleeve_start(r) for _, r in df.iterrows())
            shown = strategy[strategy.index >= first_start]
            out["strategy"] = shown
            out["start"] = shown.index[0] if len(shown) else first_start
            work_dates = shown.index
        else:
            out["strategy"] = pd.Series(dtype=float)
            out["start"] = default_start
            work_dates = idx[idx >= default_start]

        if spy_parts:
            spy_sum = pd.concat(spy_parts, axis=1).sum(axis=1)
            out["spy"] = spy_sum[spy_sum.index >= out["start"]]
        elif "^GSPC" in panel_n.columns:
            spy_prices = panel_n["^GSPC"]
            spy_prices = spy_prices[spy_prices.index >= out["start"]].dropna()
            if len(spy_prices) > 0 and float(spy_prices.iloc[0]) > 0:
                out["spy"] = spy_prices * (start_capital / float(spy_prices.iloc[0]))
    except Exception:
        return {"per_ticker": {}, "strategy": pd.Series(dtype=float),
                "spy": None, "start": None}
    return out


def run_backtest(n: int = 10, seed: int = 21, as_of: str = AS_OF, check_on: str = "today", progress=None) -> dict:
    """Pick random stocks, call them on the call date, then check the price.

    progress is an optional function of one text argument. The page passes one
    so the reader can see which step is running.
    """

    def step(text):
        if progress is not None:
            try:
                progress(text)
            except Exception:
                pass

    as_of, check_on = clamp_dates(as_of, check_on)
    stocks, etfs = pick_tickers(seed, n)
    tickers = sorted(stocks + etfs)
    etf_set = set(etfs)
    step(f"Reading prices to {check_on} ({len(tickers)} names: {len(stocks)} stocks and {len(etfs)} ETFs)")
    panel = price_panel(tickers + [t for t in BREADTH_TICKERS if t not in tickers]
                       + ["^SP500TR"])
    if check_on != "today":
        panel = panel.loc[:check_on]
    bench = panel["^GSPC"].dropna()
    cut = panel.loc[:as_of]
    _run_market = R.market_regime2(**market_inputs(bench.loc[:as_of]),
                                   breadth=breadth_map(panel, as_of))
    _mkt_short = {"good": "Good market", "bad": "Bad market",
                  "mixed": "Mixed market", "unknown": "No market data"}.get(
        _run_market["regime"], "No market data")

    call_d = date.fromisoformat(as_of)
    win_start = (call_d - timedelta(days=10)).isoformat()
    win_end = (call_d + timedelta(days=7)).isoformat()
    hist = yf.Ticker("^TNX").history(start=win_start, end=win_end, auto_adjust=True)["Close"]
    hist = hist[hist.index.strftime("%Y-%m-%d") <= as_of]
    rf = float(hist.iloc[-1]) / 100 if len(hist) else 0.029

    step(f"Reading 10-K filings at {as_of} for {len(stocks)} companies")
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(_prefetch, stocks))

    rows, details, missing = [], [], []
    for done, tk in enumerate(tickers, 1):
        step(f"Scoring {tk} ({done} of {len(tickers)})")
        if tk not in cut.columns:
            missing.append(tk)
            continue
        series = cut[tk].dropna()
        bench_cut = bench.loc[:as_of]
        if len(series) < 120 or tk not in panel.columns or series.iloc[0] <= 0:
            missing.append(tk)
            continue
        is_etf = tk in etf_set
        if is_etf:
            call = decide_etf(tk, series, bench_cut)
        else:
            try:
                fund = fundamentals(tk, as_of)
            except Exception:
                fund = {}
            fund["price_then"] = real_price(tk, as_of)
            call = decide(tk, series, bench_cut, fund, rf)
        now = panel[tk].dropna()
        ret = float(now.iloc[-1] / call["price_2018"] - 1)
        tr = panel["^SP500TR"].dropna()
        sp = float(tr.iloc[-1] / tr.loc[:as_of].iloc[-1] - 1)
        # Long-only: a long earns the stock return. An avoid call is not
        # held, so it earns 0. It is right when the avoided stock falls.
        our = ret if call["call"] == "Long" else 0.0
        right = (ret > sp) if call["call"] == "Long" else (ret < sp)
        rows.append({
            "Ticker": tk, "Company": call["name"][:28], "Type": "ETF" if is_etf else "Stock",
            "Horizon": (call.get("horizon") or {}).get("horizon", ""),
            "Call": call["call"], "Market": _mkt_short,
            "Sector": call.get("sector", ""),
            "Score": call["score"], "Price then": call["price_2018"],
            "Price at check": float(now.iloc[-1]),
            "Stock return": ret, "Our return": our,
            "vs S&P 500": ret - sp, "S&P 500": sp,
            "Result": "Right" if right else "Wrong",
        })
        details.append(call)

    df = pd.DataFrame(rows)
    if df.empty:
        df = pd.DataFrame(columns=[
            "Ticker", "Company", "Type", "Call", "Market", "Sector", "Score", "Price then",
            "Price at check", "Stock return", "Our return", "vs S&P 500", "S&P 500", "Result"])
    judged = df
    longs, shorts = judged[judged["Call"] == "Long"], judged[judged["Call"] == "Short"]
    summary = {
        "as_of": as_of, "check_on": check_on, "seed": seed, "rf": rf, "n": len(df),
        "longs": len(longs), "longs_right": int((longs["Result"] == "Right").sum()),
        "shorts": len(shorts), "shorts_right": int((shorts["Result"] == "Right").sum()),
        "hit_rate": float((judged["Result"] == "Right").mean()) if len(judged) else np.nan,
        "long_ret": float(longs["Our return"].mean()) if len(longs) else np.nan,
        "short_ret": float(shorts["Stock return"].mean()) if len(shorts) else np.nan,
        "long_excess": float(longs["vs S&P 500"].mean()) if len(longs) else np.nan,
        "short_excess": float(shorts["vs S&P 500"].mean()) if len(shorts) else np.nan,
        "blocked": sum(1 for x in details if x.get("gate")),
        "overruled": sum(1 for x in details if x.get("overruled")),
        "universe_return": float(df["Stock return"].mean()) if len(df) else np.nan,
        "sp_return": float(df["S&P 500"].iloc[0]) if len(df) else np.nan,
        "missing": missing,
        "pool_size": POOL_SIZE, "pool_stocks": len(UNIVERSE), "pool_etfs": len(ETF_UNIVERSE),
        "n_stocks": len(stocks), "n_etfs": len(etfs),
        "stats": group_stats(df) if "Our return" in df.columns else group_stats(df.iloc[0:0]),
    }
    # New extras (Sharpe table, random-calls luck check, equity curves).
    # Existing keys above are unchanged. All wrapped safe: a failure here
    # must never break the results above.
    try:
        summary["sharpe"] = sharpe_table(df)
    except Exception:
        summary["sharpe"] = sharpe_table(df.iloc[0:0]) if "Our return" in df.columns else []
    try:
        if len(df) and "Our return" in df.columns and "Stock return" in df.columns and "Call" in df.columns:
            summary["random_test"] = random_calls_test(
                list(df["Our return"]), list(df["Stock return"]), list(df["Call"]),
                n_runs=1000, seed=0,
            )
        else:
            summary["random_test"] = random_calls_test([], [], [])
    except Exception:
        summary["random_test"] = random_calls_test([], [], [])
    try:
        _eq = equity_curves(panel, df, call_date=as_of)
        _start = _eq.get("start")
        summary["equity_start"] = _start.strftime("%Y-%m-%d") if _start is not None else as_of
        summary["equity_dates"] = summary["equity_start"]
        summary["equity"] = {
            "strategy": _series_points(_eq.get("strategy", pd.Series(dtype=float))),
            "spy": _series_points(_eq["spy"]) if _eq.get("spy") is not None else [],
            "per_ticker": {tk: _series_points(s) for tk, s in (_eq.get("per_ticker") or {}).items()},
        }
    except Exception:
        summary["equity_start"] = as_of
        summary["equity_dates"] = as_of
        summary["equity"] = {"strategy": [], "spy": [], "per_ticker": {}}
    return {"table": df, "details": details, "summary": summary}

# ---------- 4. Wide random run (big test) ------------------------------------
# Many random dates, random names each time. The pool values are read at
# runtime (UNIVERSE / ETF_UNIVERSE / POOL_SIZE), never hardcoded here.
# The result is cached as JSON so later page loads show it at once.

BIG_CACHE_VERSION = 2
_BIG_STD_COLS = ["Ticker", "Company", "Type", "Call", "Market", "Sector", "Score",
                 "Price then", "Price at check", "Stock return", "Our return",
                 "vs S&P 500", "S&P 500", "Result"]
_BIG_EXTRA_COLS = ["Trial", "Call date", "Check date"]
BIG_TABLE_COLS = _BIG_STD_COLS + ["Horizon"] + _BIG_EXTRA_COLS
_BIG_MKT_LABEL = {"good": "Good market", "bad": "Bad market",
                  "mixed": "Mixed market", "unknown": "No market data"}
_BIG_MKT_BY_LABEL = {v: k for k, v in _BIG_MKT_LABEL.items()}


def big_run_trials(n_trials: int = 30, seed_base: int = 910000,
                   rng_seed: int = 20261214) -> list:
    """Deterministic trial specs for the wide run.

    Each trial: one random call date in 2005-2025, one random check horizon
    (0 days means check today), and one pick seed. Same inputs always give
    the same specs. The names themselves come from pick_tickers(seed, 10).
    """
    rng = random.Random(rng_seed)
    specs = []
    for t in range(1, int(n_trials) + 1):
        year = rng.randint(2005, 2025)
        month = rng.randint(1, 12)
        day = rng.randint(1, 28)
        horizon = rng.choice([95, 180, 270, 365, 550, 730, 1095, 1460, 1825, 0])
        call_d = date(year, month, day)
        check_on = "today" if horizon == 0 else (call_d + timedelta(days=horizon)).isoformat()
        specs.append({"trial": t, "seed": seed_base + t * 7919,
                      "call_date": call_d.isoformat(), "check_on": check_on})
    return specs


def _rf_at(call_date: str) -> float:
    """10-year Treasury yield at the call date (decimal). 0.029 on failure."""
    try:
        call_d = date.fromisoformat(str(call_date)[:10])
        win_start = (call_d - timedelta(days=10)).isoformat()
        win_end = (call_d + timedelta(days=7)).isoformat()
        hist = yf.Ticker("^TNX").history(start=win_start, end=win_end,
                                         auto_adjust=True)["Close"]
        hist = hist[hist.index.strftime("%Y-%m-%d") <= str(call_date)[:10]]
        return float(hist.iloc[-1]) / 100 if len(hist) else 0.029
    except Exception:
        return 0.029


def _big_breadth_panel():
    """Breadth tickers plus the two yield columns, from 1999. Never raises."""
    try:
        tickers = list(BREADTH_TICKERS) + ["^TNX", "^IRX"]
        raw = yf.download(tickers, start="1999-01-01", auto_adjust=True,
                          progress=False)
        close = raw["Close"]
        return close.dropna(how="all")
    except Exception:
        return pd.DataFrame()


def _big_breadth_signs(bpanel, call_date: str) -> dict:
    """Breadth votes at the call date, plus the yield curve. Never raises."""
    signs = {}
    try:
        signs = dict(breadth_map(bpanel, call_date) or {})
    except Exception:
        signs = {}
    try:
        try:
            signs["yield_curve"] = float(ten_minus_two().loc[:call_date].iloc[-1])
        except Exception:
            pass
    except Exception:
        pass
    return signs


def _big_cleaned_stats(df) -> dict:
    """Win numbers after removing calls with a 1000% or bigger gain/loss."""
    out = {"n": 0, "wins": 0, "win_rate": None, "mean_return": None,
           "median_return": None, "profit_factor": None, "n_outliers_removed": 0}
    try:
        if df is None or len(df) == 0 or "Our return" not in df.columns:
            return out
        rets = _clean_returns(list(df["Our return"]))
        kept = [r for r in rets if abs(r) < 10.0]
        out["n_outliers_removed"] = len(rets) - len(kept)
        out["n"] = len(kept)
        if not kept:
            return out
        arr = np.asarray(kept, dtype=float)
        out["wins"] = int((arr > 0).sum())
        out["win_rate"] = float((arr > 0).mean())
        out["mean_return"] = float(arr.mean())
        out["median_return"] = float(np.median(arr))
        gains = float(arr[arr > 0].sum())
        losses = float(abs(arr[arr < 0].sum()))
        out["profit_factor"] = float(gains / losses) if losses > 0 else None
    except Exception:
        pass
    return out


def _big_by_regime(df) -> dict:
    """Call counts and returns split by market label. Never raises."""
    out = {}
    try:
        for reg in ("good", "bad", "mixed", "unknown"):
            sub = df[df["Market"] == _BIG_MKT_LABEL[reg]] if (
                df is not None and len(df) and "Market" in df.columns) else None
            n = int(len(sub)) if sub is not None else 0
            if n and "Our return" in sub.columns:
                rets = np.asarray(_clean_returns(list(sub["Our return"])), dtype=float)
                wins = int((rets > 0).sum()) if len(rets) else 0
                out[reg] = {"n": n, "wins": wins,
                            "win_rate": float(wins / len(rets)) if len(rets) else None,
                            "mean_return": float(rets.mean()) if len(rets) else None}
            else:
                out[reg] = {"n": n, "wins": 0, "win_rate": None, "mean_return": None}
    except Exception:
        pass
    return out


def _big_equity(df, start_capital: float = 1000.0) -> dict:
    """Equity point lists for the wide run. Never raises.

    One combined price panel for every scored ticker. One sleeve per call
    row. Each sleeve starts on its call date with start_capital dollars.
    The     entry price is the first valid panel price on or after the call
    date, so each sleeve is worth exactly start_capital at its first
    shown date. 'Price then' is not used here. A Long sleeve is worth
    start_capital * price/entry. An Avoid sleeve is not held, so it
    stays at start_capital in cash. Missing days use the last price.
    A sleeve is 0 before its call date and is held to the END of the
    panel (the last date in the price data); it never stops at its
    check date.

    Strategy is the sum of all sleeve values: it starts at start_capital
    on the first call date and steps up by start_capital for each new
    call. SPY is the same money in the benchmark: for each sleeve,
    start_capital goes into SPY (or ^GSPC when SPY is absent) on the same
    call date and is held to the end. Both lines start at the same value
    and cover the same dates.

    Per ticker: kept with the old behavior for the cache (the chart no
    longer draws them). 1,000 dollars from its first call date, held to
    the end of the panel.
    """
    empty = {"strategy": [], "spy": [], "per_ticker": {}}
    try:
        if df is None or len(df) == 0:
            return empty
        den = df.copy()
        den["Call date"] = pd.to_datetime(den["Call date"], errors="coerce")
        den["Check date"] = pd.to_datetime(den["Check date"], errors="coerce")
        den = den.dropna(subset=["Call date", "Check date"])
        if den.empty:
            return empty
        tickers = sorted({str(t) for t in den["Ticker"]})
        panel = price_panel(tickers)
        if panel is None or len(panel) == 0:
            return empty
        idx = pd.DatetimeIndex(panel.index).normalize()
        panel_n = panel.copy()
        panel_n.index = idx
        start = den["Call date"].min()
        out = {"strategy": [], "spy": [], "per_ticker": {}}

        # Per-ticker: earliest scored row per ticker.
        for tk, sub in den.groupby("Ticker"):
            tk = str(tk)
            if tk not in panel_n.columns:
                continue
            first = sub.sort_values("Call date").iloc[0]
            s = panel_n[tk]
            s = s[s.index >= pd.Timestamp(first["Call date"])]
            s = s.dropna()
            if len(s) == 0:
                continue
            entry = float(first.get("Price then", 0) or 0)
            if entry <= 0 or not np.isfinite(entry):
                entry = float(s.iloc[0])
            # Use the stated entry only when it matches the panel near the start.
            near = s.iloc[:5]
            if len(near) and abs(entry / float(near.iloc[0]) - 1) > 0.02:
                entry = float(s.iloc[0])
            if entry <= 0:
                continue
            out["per_ticker"][tk] = _series_points(s * (start_capital / entry))

        # Summed sleeves. Strategy and SPY both add one sleeve per call row.
        bench_col = "SPY" if "SPY" in panel_n.columns else "^GSPC"
        bench = panel_n[bench_col] if bench_col in panel_n.columns else None
        dates = panel_n.index[panel_n.index >= start]
        if len(dates):
            strat_parts, spy_parts = [], []
            for _, row in den.iterrows():
                tk = str(row.get("Ticker", ""))
                if tk not in panel_n.columns:
                    continue
                cdate = pd.Timestamp(row["Call date"])
                prices = panel_n[tk][panel_n.index >= cdate].dropna()
                if len(prices) == 0:
                    continue
                entry = float(prices.iloc[0])
                if entry <= 0 or entry != entry:
                    continue
                full = panel_n[tk].reindex(dates).ffill()
                ratio = full / entry
                if str(row.get("Call", "")) == "Long":
                    val = float(start_capital) * ratio
                else:
                    val = pd.Series(float(start_capital), index=dates)
                val = val.where(dates >= cdate, 0.0)
                strat_parts.append(val.fillna(0.0))
                if bench is not None:
                    bsub = bench[bench.index >= cdate].dropna()
                    if len(bsub):
                        bentry = float(bsub.iloc[0])
                        if bentry > 0 and bentry == bentry:
                            bfull = bench.reindex(dates).ffill()
                            bval = float(start_capital) * (bfull / bentry)
                            bval = bval.where(dates >= cdate, 0.0)
                            spy_parts.append(bval.fillna(0.0))
            if strat_parts:
                strat = pd.concat(strat_parts, axis=1).sum(axis=1)
                strat = strat.dropna()
                if len(strat):
                    out["strategy"] = _series_points(strat)
            if spy_parts:
                spy_sum = pd.concat(spy_parts, axis=1).sum(axis=1)
                spy_sum = spy_sum.dropna()
                if len(spy_sum):
                    out["spy"] = _series_points(spy_sum)
            elif "^GSPC" in panel_n.columns:
                spy_s = panel_n["^GSPC"]
                spy_s = spy_s[spy_s.index >= start].dropna()
                if len(spy_s) and float(spy_s.iloc[0]) > 0:
                    out["spy"] = _series_points(spy_s * (float(start_capital) / float(spy_s.iloc[0])))
        return out
    except Exception:
        return {"strategy": [], "spy": [], "per_ticker": {}}


def run_big_test(progress=None, n_trials: int = 30, seed_base: int = 910000,
                 breadth_panel=None) -> dict:
    """Wide random run over many dates. Returns {'table', 'summary'}.

    Table columns start with the same columns as run_backtest, then Horizon,
    then Trial / Call date / Check date. The summary keeps the run_backtest
    shape where sensible and adds big-run extras (kind, cleaned numbers,
    by-regime split, Sharpe table, luck test, equity curves). Never raises:
    bad names are counted and skipped, and a partial result still returns.
    """
    def step(text):
        if progress is not None:
            try:
                progress(text)
            except Exception:
                pass

    specs = big_run_trials(n_trials=n_trials, seed_base=seed_base)
    n_trials = len(specs)
    rows, details = [], []
    skipped_short = 0
    skipped_error = 0
    names_picked = 0

    try:
        bpanel = breadth_panel if breadth_panel is not None else _big_breadth_panel()
    except Exception:
        bpanel = pd.DataFrame()

    for spec in specs:
        t_no = spec["trial"]
        try:
            call_date, check_on = clamp_dates(spec["call_date"], spec["check_on"])
        except Exception:
            call_date, check_on = spec["call_date"], spec["check_on"]
        step(f"Trial {t_no} of {n_trials}: call {call_date}, check {check_on}")
        try:
            signs = _big_breadth_signs(bpanel, call_date)
        except Exception:
            signs = {}
        try:
            stocks, etfs = pick_tickers(spec["seed"], 10)
        except Exception:
            skipped_error += 10
            continue
        tickers = sorted(stocks + etfs)
        etf_set = set(etfs)
        names_picked += len(tickers)
        try:
            panel = price_panel(tickers + ["^SP500TR"])
        except Exception:
            skipped_error += len(tickers)
            continue
        try:
            if check_on != "today":
                panel = panel.loc[:check_on]
        except Exception:
            pass
        bench = None
        bench_cut = None
        try:
            bench = panel["^GSPC"].dropna()
            bench_cut = bench.loc[:call_date]
        except Exception:
            bench, bench_cut = None, None
        try:
            rf = float(_rf_at(call_date))
        except Exception:
            rf = 0.029
        _mkt_short = "No market data"
        try:
            _run_market = R.market_regime2(**market_inputs(bench_cut), breadth=signs)
            _mkt_short = _BIG_MKT_LABEL.get(_run_market.get("regime", "unknown"),
                                            "No market data")
        except Exception:
            pass
        cut = None
        try:
            cut = panel.loc[:call_date]
        except Exception:
            cut = panel

        for tk in tickers:
            is_etf = tk in etf_set
            try:
                if cut is None or tk not in cut.columns:
                    skipped_short += 1
                    continue
                series = cut[tk].dropna()
                if len(series) < 120 or float(series.iloc[0]) <= 0:
                    skipped_short += 1
                    continue
                if is_etf:
                    det = decide_etf(tk, series, bench_cut, breadth=signs)
                else:
                    try:
                        fund = fundamentals(tk, call_date)
                    except Exception:
                        fund = {}
                    fund["price_then"] = real_price(tk, call_date)
                    det = decide(tk, series, bench_cut, fund, rf, breadth=signs)
                now = panel[tk].dropna()
                if not len(now):
                    skipped_short += 1
                    continue
                entry = float(det["price_2018"])
                exit_px = float(now.iloc[-1])
                ret = exit_px / entry - 1
                our = ret if det["call"] == "Long" else 0.0
                try:
                    tr = panel["^SP500TR"].dropna()
                    sp = float(tr.iloc[-1] / tr.loc[:call_date].iloc[-1] - 1)
                except Exception:
                    sp = 0.0
                mkt_short = _BIG_MKT_LABEL.get(det.get("market_regime", "unknown"),
                                               _mkt_short)
                rows.append({
                    "Ticker": tk, "Company": str(det.get("name", ""))[:28],
                    "Type": "ETF" if is_etf else "Stock",
                    "Call": det["call"], "Market": mkt_short,
                    "Sector": det.get("sector", ""),
                    "Score": det.get("score"), "Price then": entry,
                    "Price at check": exit_px,
                    "Stock return": ret, "Our return": our,
                    "vs S&P 500": ret - sp, "S&P 500": sp,
                    "Result": "Right" if ((ret > sp) if det["call"] == "Long"
                                          else (ret < sp)) else "Wrong",
                    "Horizon": (det.get("horizon") or {}).get("horizon", ""),
                    "Trial": int(t_no), "Call date": call_date,
                    "Check date": check_on,
                })
                details.append(det)
            except Exception:
                skipped_error += 1
                continue
        step(f"Trial {t_no} of {n_trials} done ({len(rows)} calls so far)")

    df = pd.DataFrame(rows, columns=BIG_TABLE_COLS) if rows else pd.DataFrame(
        columns=BIG_TABLE_COLS)
    if df.empty:
        df = pd.DataFrame(columns=BIG_TABLE_COLS)
    judged = df
    longs = judged[judged["Call"] == "Long"] if len(judged) else judged
    shorts = judged[judged["Call"] == "Short"] if len(judged) else judged

    def _mean(sub, col):
        try:
            return float(sub[col].mean()) if len(sub) else np.nan
        except Exception:
            return np.nan

    # sp_return: run_backtest uses the first row, but each trial here has its
    # own window, so the mean of the S&P 500 column is the honest single number.
    summary = {
        "kind": "big_random", "n_trials": int(n_trials),
        "pool_size": POOL_SIZE, "pool_stocks": len(UNIVERSE),
        "pool_etfs": len(ETF_UNIVERSE),
        "skipped_short": int(skipped_short), "skipped_error": int(skipped_error),
        "names_picked": int(names_picked), "names_scored": int(len(df)),
        "seed_base": int(seed_base), "rng_seed": 20261214,
        "as_of": str(specs[0]["call_date"]) if specs else AS_OF,
        "check_on": "random", "rf": 0.0, "seed": int(seed_base),
        "n": int(len(df)),
        "longs": int(len(longs)),
        "longs_right": int((longs["Result"] == "Right").sum()) if len(longs) else 0,
        "shorts": int(len(shorts)),
        "shorts_right": int((shorts["Result"] == "Right").sum()) if len(shorts) else 0,
        "hit_rate": float((judged["Result"] == "Right").mean()) if len(judged) else np.nan,
        "long_ret": _mean(longs, "Our return"), "short_ret": _mean(shorts, "Stock return"),
        "long_excess": _mean(longs, "vs S&P 500"),
        "short_excess": _mean(shorts, "vs S&P 500"),
        "blocked": sum(1 for x in details if x.get("gate")),
        "overruled": sum(1 for x in details if x.get("overruled")),
        "universe_return": _mean(df, "Stock return"),
        "sp_return": _mean(df, "S&P 500"),
        "missing": [],
        "n_stocks": int((df["Type"] == "Stock").sum()) if len(df) else 0,
        "n_etfs": int((df["Type"] == "ETF").sum()) if len(df) else 0,
        "stats": group_stats(df) if "Our return" in df.columns else group_stats(df.iloc[0:0]),
        "cleaned": _big_cleaned_stats(df),
        "by_regime": _big_by_regime(df),
    }
    try:
        summary["sharpe"] = sharpe_table(df)
    except Exception:
        summary["sharpe"] = sharpe_table(df.iloc[0:0]) if "Our return" in df.columns else []
    try:
        if len(df) and "Our return" in df.columns and "Stock return" in df.columns \
                and "Call" in df.columns:
            summary["random_test"] = random_calls_test(
                list(df["Our return"]), list(df["Stock return"]), list(df["Call"]),
                n_runs=1000, seed=0)
        else:
            summary["random_test"] = random_calls_test([], [], [])
    except Exception:
        summary["random_test"] = random_calls_test([], [], [])
    try:
        _eq = _big_equity(df)
        summary["equity"] = _eq
        _pts = (_eq.get("strategy") or [])
        summary["equity_start"] = str(_pts[0][0]) if _pts else summary["as_of"]
        summary["equity_dates"] = summary["equity_start"]
    except Exception:
        summary["equity"] = {"strategy": [], "spy": [], "per_ticker": {}}
        summary["equity_start"] = summary["as_of"]
        summary["equity_dates"] = summary["as_of"]
    return {"table": df, "details": details, "summary": summary}


# ---------- wide-run cache ---------------------------------------------------

def big_cache_path():
    """JSON file that stores the last finished wide run."""
    from pathlib import Path
    return Path(__file__).resolve().parent / "outputs" / "big_backtest_cache.json"


def big_cache_seed_path():
    """The saved wide run kept in the repo, read when no newer run exists.

    The cloud rebuild starts with no outputs/ folder, so this copy shows the
    last big test at once on the first page load. The page still works when
    the file is absent.
    """
    from pathlib import Path
    return Path(__file__).resolve().parent / "data" / "big_backtest_cache.json"


def _big_jsonable(value):
    """One JSON-safe value. NaN and infinities become None."""
    try:
        if value is None:
            return None
        if isinstance(value, bool):
            return bool(value)
        if isinstance(value, (int, np.integer)):
            return int(value)
        if isinstance(value, (float, np.floating)):
            fv = float(value)
            return fv if np.isfinite(fv) else None
        if isinstance(value, str):
            return value
        if isinstance(value, (list, tuple)):
            return [_big_jsonable(v) for v in value]
        if isinstance(value, dict):
            return {str(k): _big_jsonable(v) for k, v in value.items()}
        return str(value)
    except Exception:
        return None


def _big_serialise(result) -> dict:
    """Result dict (with a DataFrame) to a JSON-safe dict. Never raises."""
    try:
        table = result.get("table") if isinstance(result, dict) else None
        rows = []
        if table is not None and hasattr(table, "to_dict"):
            for row in table.to_dict("records"):
                rows.append({str(k): _big_jsonable(v) for k, v in row.items()})
        summary = result.get("summary") if isinstance(result, dict) else {}
        return {"summary": _big_jsonable(summary or {}), "table": rows}
    except Exception:
        return {"summary": {}, "table": []}


def _big_deserialise(data) -> dict:
    """JSON-safe dict back to {'summary', 'table' DataFrame}. Never raises."""
    try:
        if not isinstance(data, dict):
            return {"summary": {}, "table": pd.DataFrame(columns=BIG_TABLE_COLS)}
        table = pd.DataFrame(data.get("table") or [], columns=BIG_TABLE_COLS)
        summary = data.get("summary") or {}
        return {"summary": summary, "table": table}
    except Exception:
        return {"summary": {}, "table": pd.DataFrame(columns=BIG_TABLE_COLS)}


unpack_big_cache = _big_deserialise


def save_big_cache(result: dict) -> None:
    """Write the wide-run result to its JSON cache file. Never raises."""
    try:
        from datetime import datetime, timezone
        path = big_cache_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"version": BIG_CACHE_VERSION,
                   "saved_at": datetime.now(timezone.utc).isoformat(),
                   "result": _big_serialise(result)}
        path.write_text(__import__("json").dumps(payload), encoding="utf-8")
    except Exception:
        pass


def _read_big_cache_file(path):
    """One cache file as a result dict. None when missing, bad, or old version."""
    try:
        if not path.exists():
            return None
        payload = __import__("json").loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or payload.get("version") != BIG_CACHE_VERSION:
            return None
        result = payload.get("result")
        if not isinstance(result, dict):
            return None
        return result
    except Exception:
        return None


def load_big_cache():
    """Read the wide-run cache. None when missing, bad, or the wrong version.

    Read the file the app wrote first. When that file is absent, read the
    saved copy in the repo, so a fresh cloud build shows the last big test at
    once. A bad file gives None; the page then shows the run button.
    """
    try:
        path = big_cache_path()
        if path.exists():
            return _read_big_cache_file(path)
    except Exception:
        pass
    return _read_big_cache_file(big_cache_seed_path())


# ---------- wide-run background job ------------------------------------------

def start_big_job(n_trials: int = 30, seed_base: int = 910000) -> str:
    """Start the wide run in a thread and cache its result. Returns the job id."""
    job_id = uuid.uuid4().hex
    with JOBS_LOCK:
        JOBS[job_id] = {"status": "running", "started": time.time(),
                        "step": "Starting the wide test", "kind": "big_random",
                        "n_trials": int(n_trials), "seed_base": int(seed_base)}

    def run() -> None:
        def progress(text: str) -> None:
            with JOBS_LOCK:
                if job_id in JOBS:
                    JOBS[job_id]["step"] = text

        try:
            result = run_big_test(progress=progress, n_trials=n_trials,
                                  seed_base=seed_base)
            try:
                save_big_cache(result)
            except Exception:
                pass
            with JOBS_LOCK:
                JOBS[job_id] = {
                    "status": "done", "result": result, "step": "Finished",
                    "started": JOBS[job_id].get("started", time.time()),
                    "kind": "big_random", "n_trials": int(n_trials),
                    "seed_base": int(seed_base),
                }
        except Exception as exc:
            with JOBS_LOCK:
                JOBS[job_id] = {
                    "status": "error", "error": f"{type(exc).__name__}: {exc}",
                    "step": "Stopped with an error",
                    "started": JOBS[job_id].get("started", time.time()),
                    "kind": "big_random", "n_trials": int(n_trials),
                    "seed_base": int(seed_base),
                }

    threading.Thread(target=run, daemon=True).start()
    return job_id


def big_job(job_id: str | None) -> dict:
    """A copy of one wide-run job, or {} when it is gone."""
    return job(job_id)
