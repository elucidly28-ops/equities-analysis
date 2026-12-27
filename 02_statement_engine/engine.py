"""Project 2: Automated Financial Statement Analysis Engine.

Input: one CSV/XLSX or DataFrame with line items as rows and fiscal years as
columns (oldest -> newest). All maths is pure: no network, no Streamlit, so the
tests run offline.

Extensions over the guide: Beneish M-score (7 of 8 variables; SG&A is not in
the 20-row layout, so SGAI is held at 1.0 and this is stated on screen and in
the README) and a DuPont breakdown of ROE.
"""

from __future__ import annotations

import io
import warnings
from typing import Any

import numpy as np
import pandas as pd

REQUIRED = [
    "Revenue", "COGS", "Operating Income", "Interest Expense", "Net Income",
    "Depreciation", "Cash", "Receivables", "Inventory", "Current Assets",
    "PP&E", "Total Assets", "Current Liabilities", "Total Debt",
    "Total Liabilities", "Equity", "Retained Earnings", "Shares",
    "Operating Cash Flow", "Capex",
]

RATIO_NAMES = [
    "Gross margin", "Operating margin", "Net margin", "ROE", "ROA",
    "Current ratio", "Debt/Equity", "Interest coverage", "DSO (days)",
    "DIO (days)", "Asset turnover", "Cash conversion (CFO/NI)",
    "Free cash flow",
]

PIOTROSKI_TESTS = [
    "1. Return on assets is positive",
    "2. Operating cash flow is positive",
    "3. Return on assets is higher than last year",
    "4. Operating cash flow is higher than net income",
    "5. Total debt / total assets is lower than last year",
    "6. Current ratio is higher than last year",
    "7. Share count did not increase",
    "8. Gross margin is higher than last year",
    "9. Asset turnover is higher than last year",
]

FLAG_RULES = [
    "DSO up >15%",
    "DIO up >20%",
    "Cash conversion <0.8x",
    "Current ratio <1.0",
    "Interest coverage <3.0x",
    "Gross margin down >3 pts",
    "Free cash flow turned negative",
    "Receivables outgrowing revenue",
    "Altman Z in distress zone",
]

BENEISH_NOTE = (
    "Beneish M-score uses 7 of 8 variables: SG&A is not in the 20-row layout, "
    "so SGAI is held at 1.0 (neutral)."
)

NOT_VALID_INDUSTRIES = (
    "Not valid for banks, insurers, or utilities with high debt by design. "
    "Banks and insurers have no COGS or inventory, so margins, DSO, DIO and "
    "Altman Z do not mean what they mean for a manufacturer or retailer. "
    "Utilities carry high debt by design because their cash flows are "
    "regulated and steady, so debt/equity and interest coverage look weak "
    "even when the utility is healthy."
)

BALANCE_TOL = 0.01


class StatementError(ValueError):
    """Raised when the input sheet cannot be trusted."""


# ---------- 1. Load + validate ---------------------------------------------


def _read_any(source: Any) -> pd.DataFrame:
    """Read a DataFrame, path, file-like object or bytes into a frame."""
    if isinstance(source, pd.DataFrame):
        return source.copy()
    if isinstance(source, (bytes, bytearray)):
        source = io.BytesIO(source)
    name = str(getattr(source, "name", source)).lower()
    if name.endswith((".xlsx", ".xls", ".xlsm")):
        return pd.read_excel(source, index_col=0)
    if name.endswith(".csv"):
        return pd.read_csv(source, index_col=0)
    # Unknown extension: try Excel, then CSV.
    try:
        return pd.read_excel(source, index_col=0)
    except Exception:
        if hasattr(source, "seek"):
            source.seek(0)
        return pd.read_csv(source, index_col=0)


def _prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Clean, check rows/duplicates/cells, and return the 20 rows in order.

    Extra unknown rows are ignored. Wrong row order is fixed by reindexing.
    Duplicate line items, missing line items, blank cells, text in numeric
    cells and zero columns are hard errors.
    """
    if not isinstance(df, pd.DataFrame):
        raise StatementError("Input is not a table (DataFrame).")
    if df.shape[1] == 0:
        raise StatementError("No fiscal year columns found in the sheet.")
    if df.index.has_duplicates:
        dups = sorted({str(x).strip() for x in df.index[df.index.duplicated()]})
        raise StatementError(f"Duplicate line items: {', '.join(dups)}")
    if df.columns.has_duplicates:
        dups = sorted({str(x) for x in df.columns[df.columns.duplicated()]})
        raise StatementError(f"Duplicate fiscal year columns: {', '.join(dups)}")

    out = df.copy()
    out.index = [str(i).strip() for i in out.index]
    out.columns = [str(c).strip() for c in out.columns]
    if out.index.has_duplicates:
        dups = sorted({str(x) for x in out.index[out.index.duplicated()]})
        raise StatementError(f"Duplicate line items: {', '.join(dups)}")

    missing = [r for r in REQUIRED if r not in out.index]
    if missing:
        raise StatementError(f"Missing line items: {missing}")

    out = out.loc[REQUIRED].copy()

    # Convert every cell to a number. Remember which cells were text/blank.
    bad_cells: list[str] = []
    for item in REQUIRED:
        for col in out.columns:
            raw = out.at[item, col]
            if raw is None or (isinstance(raw, float) and np.isnan(raw)):
                bad_cells.append(f"{item}/{col} is blank")
                continue
            if isinstance(raw, str) and raw.strip() == "":
                bad_cells.append(f"{item}/{col} is blank")
                continue
            try:
                val = float(raw)
            except (TypeError, ValueError):
                bad_cells.append(f"{item}/{col} is not a number ({raw!r})")
                continue
            if not np.isfinite(val):
                bad_cells.append(f"{item}/{col} is not a finite number")
    if bad_cells:
        shown = "; ".join(bad_cells[:12])
        more = f" and {len(bad_cells) - 12} more" if len(bad_cells) > 12 else ""
        raise StatementError(
            f"Bad input in {len(bad_cells)} cell(s): {shown}{more}. "
            "Every one of the 20 line items needs a number in every year."
        )

    return out.astype(float)


def load_statements(source: Any) -> pd.DataFrame:
    """Load a CSV/XLSX file (or DataFrame) and validate its structure."""
    df = _read_any(source)
    return _prepare(df)


def check_balance(df: pd.DataFrame, tol: float = BALANCE_TOL) -> list[str]:
    """Assets must equal liabilities + equity within tol (1% by default)."""
    d = _prepare(df)
    gap = (d.loc["Total Assets"] - d.loc["Total Liabilities"] - d.loc["Equity"]).abs()
    limit = tol * d.loc["Total Assets"].abs()
    bad = gap[gap > limit]
    errors = []
    for year, value in bad.items():
        errors.append(
            f"Balance sheet does not balance in {year}: gap {value:,.2f} "
            f"is more than {tol:.0%} of total assets "
            f"({float(d.loc['Total Assets', year]):,.2f})"
        )
    return errors


def validate_statements(df: pd.DataFrame, tol: float = BALANCE_TOL) -> list[str]:
    """Return every validation error. Empty list means the sheet is usable."""
    try:
        d = _prepare(df)
    except StatementError as exc:
        return [str(exc)]
    errors = check_balance(d, tol=tol)
    ta = d.loc["Total Assets"]
    neg = [f"Total Assets in {y} must be positive (got {ta[y]:,.2f})"
           for y in d.columns if ta[y] <= 0]
    errors.extend(neg)
    errors.extend(
        f"Capex in {y} must be positive (got {d.loc['Capex', y]:,.2f})"
        for y in d.columns if d.loc["Capex", y] < 0
    )
    errors.extend(
        f"Interest Expense in {y} must be positive or zero "
        f"(got {d.loc['Interest Expense', y]:,.2f})"
        for y in d.columns if d.loc["Interest Expense", y] < 0
    )
    return errors


def validate_or_raise(df: pd.DataFrame, tol: float = BALANCE_TOL) -> pd.DataFrame:
    errors = validate_statements(df, tol=tol)
    if errors:
        raise StatementError("Invalid statements:\n- " + "\n- ".join(errors))
    return _prepare(df)


# ---------- 2. Safe maths helpers ------------------------------------------


def _div(a: Any, b: Any) -> float:
    """Divide, but return NaN when the denominator is zero or either is bad."""
    try:
        x = float(a)
        y = float(b)
    except (TypeError, ValueError):
        return np.nan
    if not np.isfinite(x) or not np.isfinite(y) or y == 0:
        return np.nan
    return x / y


def _avg(s: pd.Series, i: int) -> float:
    """Average balance: (current + prior)/2. First year uses the ending balance."""
    cur = float(s.iloc[i])
    if i == 0:
        return cur
    prev = float(s.iloc[i - 1])
    if not (np.isfinite(cur) and np.isfinite(prev)):
        return np.nan
    return (cur + prev) / 2


def _finite(x: Any) -> bool:
    try:
        return bool(np.isfinite(float(x)))
    except (TypeError, ValueError):
        return False


def _growth(cur: float, prev: float) -> float:
    """Year-on-year growth. Only defined when the prior value is positive."""
    if not (_finite(cur) and _finite(prev)) or prev <= 0:
        return np.nan
    return cur / prev - 1


def _no_nan_inf(df: pd.DataFrame) -> bool:
    values = df.to_numpy(dtype=float, na_value=np.nan)
    return not np.isinf(values).any()


# ---------- 3. Ratios ------------------------------------------------------


def ratios(df: pd.DataFrame) -> pd.DataFrame:
    """The 13 ratios for every year (ratio rows x fiscal-year columns)."""
    d = _prepare(df)
    cols = list(d.columns)
    r = pd.DataFrame(index=RATIO_NAMES, columns=cols, dtype=float)
    for i, y in enumerate(cols):
        rev = float(d.loc["Revenue", y])
        cogs = float(d.loc["COGS", y])
        oi = float(d.loc["Operating Income", y])
        ie = float(d.loc["Interest Expense", y])
        ni = float(d.loc["Net Income", y])
        ca = float(d.loc["Current Assets", y])
        cl = float(d.loc["Current Liabilities", y])
        debt = float(d.loc["Total Debt", y])
        eq = float(d.loc["Equity", y])
        ta = float(d.loc["Total Assets", y])
        rec = float(d.loc["Receivables", y])
        inv = float(d.loc["Inventory", y])
        cfo = float(d.loc["Operating Cash Flow", y])
        capex = float(d.loc["Capex", y])

        r.loc["Gross margin", y] = 1 - _div(cogs, rev) if _div(cogs, rev) == _div(cogs, rev) else np.nan
        r.loc["Operating margin", y] = _div(oi, rev)
        r.loc["Net margin", y] = _div(ni, rev)
        r.loc["ROE", y] = _div(ni, _avg(d.loc["Equity"], i))
        r.loc["ROA", y] = _div(ni, _avg(d.loc["Total Assets"], i))
        r.loc["Current ratio", y] = _div(ca, cl)
        r.loc["Debt/Equity", y] = _div(debt, eq)
        r.loc["Interest coverage", y] = _div(oi, ie)
        r.loc["DSO (days)", y] = _div(rec, rev) * 365 if _div(rec, rev) == _div(rec, rev) else np.nan
        r.loc["DIO (days)", y] = _div(inv, cogs) * 365 if _div(inv, cogs) == _div(inv, cogs) else np.nan
        r.loc["Asset turnover", y] = _div(rev, _avg(d.loc["Total Assets"], i))
        r.loc["Cash conversion (CFO/NI)", y] = _div(cfo, ni)
        r.loc["Free cash flow", y] = cfo - capex
    return r


def trends(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, float]]:
    """YoY growth for every line item, and CAGR for Revenue and Net Income.

    CAGR uses the number of years in the sheet minus one (the number of
    growth intervals). It is NaN when the first or last value is not positive,
    or when there is only one year.
    """
    d = _prepare(df)
    cols = list(d.columns)
    yoy = pd.DataFrame(index=d.index, columns=cols, dtype=float)
    for item in d.index:
        for i, y in enumerate(cols):
            if i == 0:
                yoy.loc[item, y] = np.nan
            else:
                yoy.loc[item, y] = _growth(
                    float(d.loc[item, y]), float(d.loc[item, cols[i - 1]])
                )
    n = len(cols) - 1
    cagr: dict[str, float] = {}
    for item in ("Revenue", "Net Income"):
        first = float(d.loc[item, cols[0]])
        last = float(d.loc[item, cols[-1]])
        if n >= 1 and first > 0 and last > 0 and _finite(first) and _finite(last):
            cagr[item] = (last / first) ** (1 / n) - 1
        else:
            cagr[item] = np.nan
    return yoy, cagr


# ---------- 4. Scores: Altman Z, Piotroski F, Beneish M, DuPont ------------


def altman_z(df: pd.DataFrame) -> pd.Series:
    """Altman Z using BOOK equity (not market value), per year.

    Z = 1.2 WC/TA + 1.4 RE/TA + 3.3 EBIT/TA + 0.6 Equity/TL + 1.0 Sales/TA
    """
    d = _prepare(df)
    out = pd.Series(index=d.columns, dtype=float)
    for y in d.columns:
        ta = float(d.loc["Total Assets", y])
        wc = float(d.loc["Current Assets", y]) - float(d.loc["Current Liabilities", y])
        terms = [
            1.2 * _div(wc, ta),
            1.4 * _div(float(d.loc["Retained Earnings", y]), ta),
            3.3 * _div(float(d.loc["Operating Income", y]), ta),
            0.6 * _div(float(d.loc["Equity", y]), float(d.loc["Total Liabilities", y])),
            1.0 * _div(float(d.loc["Revenue", y]), ta),
        ]
        out[y] = float(sum(terms)) if all(_finite(t) for t in terms) else np.nan
    return out


def altman_zone(z: Any) -> str:
    """Safe above 3.0, distress below 1.8, grey in between."""
    if not _finite(z):
        return "n/a"
    z = float(z)
    if z > 3.0:
        return "Safe"
    if z < 1.8:
        return "Distress"
    return "Grey"


def altman_zones(df: pd.DataFrame) -> pd.Series:
    z = altman_z(df)
    return pd.Series([altman_zone(v) for v in z], index=z.index)


def _roa(d: pd.DataFrame, year: str) -> float:
    return _div(float(d.loc["Net Income", year]), float(d.loc["Total Assets", year]))


def piotroski(df: pd.DataFrame) -> pd.Series:
    """Piotroski F-score 0..9 for year 2 onward. Undefined tests count as fail."""
    d = _prepare(df)
    cols = list(d.columns)
    out: dict[str, int] = {}
    for i in range(1, len(cols)):
        y, p = cols[i], cols[i - 1]
        ta_y, ta_p = float(d.loc["Total Assets", y]), float(d.loc["Total Assets", p])
        roa_y, roa_p = _roa(d, y), _roa(d, p)
        cfo_y = float(d.loc["Operating Cash Flow", y])
        ni_y = float(d.loc["Net Income", y])
        debt_assets_y = _div(float(d.loc["Total Debt", y]), ta_y)
        debt_assets_p = _div(float(d.loc["Total Debt", p]), ta_p)
        cr_y = _div(float(d.loc["Current Assets", y]), float(d.loc["Current Liabilities", y]))
        cr_p = _div(float(d.loc["Current Assets", p]), float(d.loc["Current Liabilities", p]))
        gm_y = 1 - _div(float(d.loc["COGS", y]), float(d.loc["Revenue", y]))
        gm_p = 1 - _div(float(d.loc["COGS", p]), float(d.loc["Revenue", p]))
        at_y = _div(float(d.loc["Revenue", y]), ta_y)
        at_p = _div(float(d.loc["Revenue", p]), ta_p)
        shares_y = float(d.loc["Shares", y])
        shares_p = float(d.loc["Shares", p])

        def gt(a: float, b: float) -> bool:
            return _finite(a) and _finite(b) and a > b

        def lt(a: float, b: float) -> bool:
            return _finite(a) and _finite(b) and a < b

        tests = [
            _finite(roa_y) and roa_y > 0,
            _finite(cfo_y) and cfo_y > 0,
            gt(roa_y, roa_p),
            _finite(cfo_y) and _finite(ni_y) and cfo_y > ni_y,
            lt(debt_assets_y, debt_assets_p),
            gt(cr_y, cr_p),
            _finite(shares_y) and _finite(shares_p) and shares_y <= shares_p,
            gt(gm_y, gm_p),
            gt(at_y, at_p),
        ]
        out[y] = int(sum(1 for t in tests if t))
    return pd.Series(out, dtype=int)


def beneish_m(df: pd.DataFrame) -> pd.Series:
    """Beneish M-score for year 2 onward (8-variable model, SGAI held at 1.0).

    M > -1.78 is the usual warning line for possible earnings manipulation.
    """
    d = _prepare(df)
    cols = list(d.columns)
    out = pd.Series(index=cols, dtype=float)
    for i in range(1, len(cols)):
        y, p = cols[i], cols[i - 1]
        rec_y, rec_p = float(d.loc["Receivables", y]), float(d.loc["Receivables", p])
        rev_y, rev_p = float(d.loc["Revenue", y]), float(d.loc["Revenue", p])
        cogs_y, cogs_p = float(d.loc["COGS", y]), float(d.loc["COGS", p])
        ca_y, ca_p = float(d.loc["Current Assets", y]), float(d.loc["Current Assets", p])
        ppe_y, ppe_p = float(d.loc["PP&E", y]), float(d.loc["PP&E", p])
        ta_y, ta_p = float(d.loc["Total Assets", y]), float(d.loc["Total Assets", p])
        dep_y, dep_p = float(d.loc["Depreciation", y]), float(d.loc["Depreciation", p])
        cfo_y = float(d.loc["Operating Cash Flow", y])
        ni_y = float(d.loc["Net Income", y])
        cl_y, cl_p = float(d.loc["Current Liabilities", y]), float(d.loc["Current Liabilities", p])
        debt_y, debt_p = float(d.loc["Total Debt", y]), float(d.loc["Total Debt", p])

        dsri = _div(_div(rec_y, rev_y), _div(rec_p, rev_p))
        gmi = _div(1 - _div(cogs_p, rev_p), 1 - _div(cogs_y, rev_y))
        other_y = 1 - _div(ca_y + ppe_y, ta_y)
        other_p = 1 - _div(ca_p + ppe_p, ta_p)
        if _finite(other_y) and _finite(other_p) and other_y == 0 and other_p == 0:
            aqi = 1.0  # no assets outside current assets and PP&E: neutral ratio
        else:
            aqi = _div(other_y, other_p)
        sgi = _div(rev_y, rev_p)
        depi = _div(
            _div(dep_p, dep_p + ppe_p),
            _div(dep_y, dep_y + ppe_y),
        )
        sgai = 1.0
        tata = _div(ni_y - cfo_y, ta_y)
        lvgi = _div(
            _div(cl_y + debt_y, ta_y),
            _div(cl_p + debt_p, ta_p),
        )
        parts = [dsri, gmi, aqi, sgi, depi, tata, lvgi]
        if not all(_finite(x) for x in parts):
            out[y] = np.nan
            continue
        out[y] = (
            -4.84
            + 0.92 * dsri
            + 0.528 * gmi
            + 0.404 * aqi
            + 0.892 * sgi
            + 0.115 * depi
            - 0.172 * sgai
            + 4.679 * tata
            - 0.327 * lvgi
        )
    return out


def beneish_signal(m: Any) -> str:
    if not _finite(m):
        return "n/a"
    return "Possible manipulation" if float(m) > -1.78 else "No strong signal"


def beneish_signals(df: pd.DataFrame) -> pd.Series:
    m = beneish_m(df)
    return pd.Series([beneish_signal(v) for v in m], index=m.index)


def dupont(df: pd.DataFrame) -> pd.DataFrame:
    """DuPont breakdown of ROE: net margin x asset turnover x equity multiplier."""
    d = _prepare(df)
    r = ratios(d)
    cols = list(d.columns)
    out = pd.DataFrame(
        index=["Net margin", "Asset turnover", "Equity multiplier", "ROE (DuPont)"],
        columns=cols,
        dtype=float,
    )
    for i, y in enumerate(cols):
        nm = r.loc["Net margin", y]
        at = r.loc["Asset turnover", y]
        em = _div(_avg(d.loc["Total Assets"], i), _avg(d.loc["Equity"], i))
        out.loc["Net margin", y] = nm
        out.loc["Asset turnover", y] = at
        out.loc["Equity multiplier", y] = em
        out.loc["ROE (DuPont)", y] = nm * at * em if all(_finite(v) for v in (nm, at, em)) else np.nan
    return out


# ---------- 5. Red-flag rules ----------------------------------------------


def _flag(rule: str, value: float, threshold: str, message: str) -> dict[str, Any]:
    return {
        "Rule": rule,
        "Value": float(value) if _finite(value) else np.nan,
        "Threshold": threshold,
        "Message": message,
    }


def red_flags(df: pd.DataFrame) -> list[dict[str, Any]]:
    """The 9 red-flag rules. Each message states its threshold in plain words.

    Year-over-year rules need a prior year and are skipped on a one-year
    sheet. Fixed-threshold rules still run.
    """
    d = _prepare(df)
    r = ratios(d)
    cols = list(d.columns)
    y = cols[-1]
    p = cols[-2] if len(cols) >= 2 else None
    z = altman_z(d)
    flags: list[dict[str, Any]] = []

    # 1. DSO up more than 15%.
    if p is not None:
        dso_y, dso_p = r.loc["DSO (days)", y], r.loc["DSO (days)", p]
        if _finite(dso_y) and _finite(dso_p) and dso_p > 0 and dso_y > 1.15 * dso_p:
            change = dso_y / dso_p - 1
            flags.append(_flag(
                FLAG_RULES[0], change, "> +15% vs last year",
                f"Receivables days up {change:.0%} ({dso_y:.1f} vs {dso_p:.1f}): "
                "the threshold is more than 15% higher than last year. Revenue may "
                "be booked faster than cash arrives.",
            ))
        # 2. DIO up more than 20%.
        dio_y, dio_p = r.loc["DIO (days)", y], r.loc["DIO (days)", p]
        if _finite(dio_y) and _finite(dio_p) and dio_p > 0 and dio_y > 1.20 * dio_p:
            change = dio_y / dio_p - 1
            flags.append(_flag(
                FLAG_RULES[1], change, "> +20% vs last year",
                f"Inventory days up {change:.0%} ({dio_y:.1f} vs {dio_p:.1f}): "
                "the threshold is more than 20% higher than last year. Slow sales "
                "or obsolete stock may be building up.",
            ))

    # 3. Cash conversion below 0.8x. A loss year (net income <= 0) makes the
    # ratio negative or meaningless, so the earnings-quality test only runs
    # when net income is positive.
    cc = r.loc["Cash conversion (CFO/NI)", y]
    if _finite(cc) and cc < 0.8 and float(d.loc["Net Income", y]) > 0:
        flags.append(_flag(
            FLAG_RULES[2], cc, "< 0.8x",
            f"Operating cash flow is only {cc:.2f}x net income: the threshold is "
            "below 0.8x, so earnings quality is weak.",
        ))

    # 4. Current ratio below 1.0.
    cr = r.loc["Current ratio", y]
    if _finite(cr) and cr < 1.0:
        flags.append(_flag(
            FLAG_RULES[3], cr, "< 1.0",
            f"Current ratio is {cr:.2f}: the threshold is below 1.0, so short-term "
            "liquidity risk is real.",
        ))

    # 5. Interest coverage below 3.0x.
    ic = r.loc["Interest coverage", y]
    if _finite(ic) and ic < 3.0:
        flags.append(_flag(
            FLAG_RULES[4], ic, "< 3.0x",
            f"Interest coverage is {ic:.1f}x: the threshold is below 3.0x, so "
            "operating profit covers interest less comfortably.",
        ))

    # 6. Gross margin fell more than 3 points.
    if p is not None:
        gm_y, gm_p = r.loc["Gross margin", y], r.loc["Gross margin", p]
        if _finite(gm_y) and _finite(gm_p) and gm_y < gm_p - 0.03:
            change = gm_y - gm_p
            flags.append(_flag(
                FLAG_RULES[5], change, "fall > 3 points vs last year",
                f"Gross margin fell {abs(change) * 100:.1f} points "
                f"({gm_p:.1%} to {gm_y:.1%}): the threshold is a fall of more than "
                "3 points.",
            ))

        # 7. Free cash flow turned negative.
        fcf_y, fcf_p = r.loc["Free cash flow", y], r.loc["Free cash flow", p]
        if _finite(fcf_y) and _finite(fcf_p) and fcf_p >= 0 and fcf_y < 0:
            flags.append(_flag(
                FLAG_RULES[6], fcf_y, "< 0 (prior year >= 0)",
                f"Free cash flow turned negative: {fcf_y:,.0f} vs {fcf_p:,.0f} last "
                "year. The threshold is below zero after being zero or positive.",
            ))

        # 8. Receivables growing more than 1.25x revenue growth.
        rec_y, rec_p = float(d.loc["Receivables", y]), float(d.loc["Receivables", p])
        rev_y, rev_p = float(d.loc["Revenue", y]), float(d.loc["Revenue", p])
        rec_g = _growth(rec_y, rec_p)
        rev_g = _growth(rev_y, rev_p)
        if _finite(rec_g) and _finite(rev_g) and rec_g > 1.25 * rev_g:
            flags.append(_flag(
                FLAG_RULES[7], rec_g, "> 1.25 x revenue growth",
                f"Receivables grew {rec_g:.0%} while revenue grew {rev_g:.0%}: the "
                "threshold is receivables growing more than 1.25 times as fast as "
                "revenue.",
            ))

    # 9. Altman Z in the distress zone.
    zy = z[y]
    if _finite(zy) and zy < 1.8:
        flags.append(_flag(
            FLAG_RULES[8], zy, "< 1.8 (distress zone)",
            f"Altman Z is {zy:.2f}: the threshold is below 1.8, which is the "
            "distress zone.",
        ))

    return flags


# ---------- 6. Samples (synthetic, for testing only) -----------------------


def sample_statements(troubled: bool = False) -> pd.DataFrame:
    """SYNTHETIC test data (invented numbers). Never present as a real company.

    Healthy sample: no flags. Troubled sample: plants classic warning signs.
    """
    yrs = ["FY2022", "FY2023", "FY2024", "FY2025", "FY2026"]
    rev = np.array([800, 880, 960, 1040, 1130.0])
    cogs = rev * np.array([.60, .60, .59, .59, .66 if troubled else .59])
    ni = np.array([62, 70, 80, 88, 70.0 if troubled else 96.0])
    ocf = ni * (np.array([1.2, 1.2, 1.15, 1.15, .45]) if troubled else 1.18)
    rec = rev * (np.array([45, 45, 46, 46, 68.0]) if troubled else 45) / 365
    inv = cogs * (np.array([60, 60, 61, 60, 85.0]) if troubled else 60) / 365
    ca = rec + inv + np.array([90, 95, 100, 110, 40 if troubled else 120.0])
    cl = np.array([120, 125, 130, 135, 290 if troubled else 140.0])
    debt = np.array([200, 190, 180, 170, 330 if troubled else 160.0])
    ppe = np.array([420, 440, 470, 500, 520.0])
    ta = ca + ppe
    eq = np.array([380, 420, 470, 520, 560.0])
    tl = ta - eq
    rows = {
        "Revenue": rev, "COGS": cogs, "Operating Income": ni * 1.6,
        "Interest Expense": debt * .05, "Net Income": ni,
        "Depreciation": [40, 42, 44, 46, 48], "Cash": ca - rec - inv,
        "Receivables": rec, "Inventory": inv,
        "Current Assets": ca, "PP&E": ppe, "Total Assets": ta,
        "Current Liabilities": cl, "Total Debt": debt,
        "Total Liabilities": tl, "Equity": eq, "Retained Earnings": eq * .6,
        "Shares": [100, 100, 99, 98, 98],
        "Operating Cash Flow": ocf, "Capex": [50, 55, 50, 60, 95.0],
    }
    return pd.DataFrame(rows, index=yrs).T.loc[REQUIRED]


# ---------- 7. Excel report ------------------------------------------------


def _clean_for_excel(df: pd.DataFrame) -> pd.DataFrame:
    """Replace NaN with None so no 'nan' text or number leaks into Excel."""
    out = df.copy()
    for c in out.columns:
        out[c] = out[c].astype(object).where(pd.notna(out[c]), None)
    return out


def _clean_series(s: pd.Series) -> pd.Series:
    return s.astype(object).where(pd.notna(s), None)


def scores_table(res: dict[str, Any]) -> pd.DataFrame:
    """Per-year score table: Altman Z, Piotroski F, Beneish M and DuPont."""
    z = res["altman_z"]
    pi = res["piotroski"]
    m = res["beneish"]
    dp = res["dupont"]
    cols = list(z.index)
    rows = {
        "Altman Z (book equity)": [z.get(c, np.nan) for c in cols],
        "Altman zone": [altman_zone(z.get(c, np.nan)) for c in cols],
        "Piotroski F (0-9)": [pi.get(c, None) if c in pi.index else None for c in cols],
        "Beneish M (SGAI=1.0)": [m.get(c, np.nan) for c in cols],
        "Beneish signal": [beneish_signal(m.get(c, np.nan)) for c in cols],
        "DuPont net margin": [dp.loc["Net margin", c] for c in cols],
        "DuPont asset turnover": [dp.loc["Asset turnover", c] for c in cols],
        "DuPont equity multiplier": [dp.loc["Equity multiplier", c] for c in cols],
        "DuPont ROE": [dp.loc["ROE (DuPont)", c] for c in cols],
    }
    return pd.DataFrame(rows, index=cols).T


def _flag_table(flags: list[dict[str, Any]]) -> pd.DataFrame:
    if not flags:
        return pd.DataFrame([{
            "Rule": "None triggered", "Value": None, "Threshold": "",
            "Message": "No red flags fired.",
        }])
    return pd.DataFrame(flags)[["Rule", "Value", "Threshold", "Message"]]


def write_excel(res: dict[str, Any], path_or_buf: Any) -> None:
    """Write the 5-sheet Excel report: Statements, Ratios, YoY growth, Scores, Red flags."""
    with pd.ExcelWriter(path_or_buf, engine="openpyxl") as w:
        _clean_for_excel(res["df"]).to_excel(w, sheet_name="Statements")
        _clean_for_excel(res["ratios"]).to_excel(w, sheet_name="Ratios")
        _clean_for_excel(res["yoy"]).to_excel(w, sheet_name="YoY growth")
        scores = _clean_for_excel(scores_table(res))
        scores.index.name = "Score"
        scores.to_excel(w, sheet_name="Scores")
        _flag_table(res["flags"]).to_excel(w, sheet_name="Red flags", index=False)


def report_bytes(res: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    write_excel(res, buf)
    return buf.getvalue()


# ---------- 8. One-call report ---------------------------------------------


def analyse(source_or_df: Any, out_xlsx: Any = None) -> dict[str, Any]:
    """Validate first, then compute every ratio, trend, score, flag and Excel.

    Raises StatementError on a broken sheet. Never computes on bad input.
    """
    if isinstance(source_or_df, pd.DataFrame):
        d = validate_or_raise(source_or_df)
    else:
        d = validate_or_raise(load_statements(source_or_df))
    r = ratios(d)
    yoy, cagr = trends(d)
    z = altman_z(d)
    pi = piotroski(d)
    m = beneish_m(d)
    dp = dupont(d)
    flags = red_flags(d)
    res = {
        "df": d,
        "ratios": r,
        "yoy": yoy,
        "cagr": cagr,
        "altman_z": z,
        "altman_zone": altman_zones(d),
        "piotroski": pi,
        "beneish": m,
        "beneish_signal": beneish_signals(d),
        "dupont": dp,
        "flags": flags,
    }
    if out_xlsx:
        write_excel(res, out_xlsx)
    return res
