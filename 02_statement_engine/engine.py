"""Project 2: Automated Financial Statement Analysis Engine.

Deployed on Streamlit Cloud from main.

Input: one CSV/XLSX or DataFrame with line items as rows and fiscal years as
columns (oldest -> newest). All maths is pure: no network, no Streamlit, so the
tests run offline.

Extensions over the guide: Beneish M-score and a DuPont breakdown of ROE.
The layout has 20 required rows plus one optional row, "SG&A". When SG&A is
present it is used for the full 8-variable Beneish M-score; when it is absent
SGAI is held at 1.0 and the screen and README say so.
"""

from __future__ import annotations

import io
import re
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
OPTIONAL = ["SG&A"]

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
    "so SGAI is held at 1.0 (neutral). Add the optional SG&A row to use all 8."
)
BENEISH_FULL_NOTE = (
    "Beneish M-score uses all 8 variables: the optional SG&A row is present, "
    "so SGAI is calculated from SG&A and revenue."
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
BALANCE_EPS = 1e-9  # float safety for a gap of exactly 1.00% of total assets

# Row names are matched without case or surrounding spaces. SG&A also accepts
# a few common spellings; the canonical name in the engine is "SG&A".
_CANON: dict[str, str] = {r.lower(): r for r in REQUIRED}
_CANON.update({
    "sg&a": "SG&A",
    "sg&a expense": "SG&A",
    "sga": "SG&A",
    "selling general and administrative": "SG&A",
    "selling, general and administrative": "SG&A",
})


class StatementError(ValueError):
    """Raised when the input sheet cannot be trusted."""


# ---------- 1. Load + validate ---------------------------------------------


def _reset_source(source: Any) -> None:
    if hasattr(source, "seek"):
        try:
            source.seek(0)
        except Exception:
            pass


def _read_csv(source: Any) -> pd.DataFrame:
    """Read CSV with or without a BOM, and with comma or semicolon separators."""
    last_exc: Exception | None = None
    for attempt in ("sniff", "comma", "semicolon"):
        _reset_source(source)
        kwargs: dict[str, Any] = {"index_col": 0, "encoding": "utf-8-sig"}
        if attempt == "sniff":
            kwargs.update(sep=None, engine="python")
        elif attempt == "comma":
            kwargs.update(sep=",")
        else:
            kwargs.update(sep=";")
        try:
            return pd.read_csv(source, **kwargs)
        except pd.errors.EmptyDataError as exc:
            raise StatementError("The CSV file is empty.") from exc
        except Exception as exc:  # try the next separator
            last_exc = exc
    raise StatementError(f"Could not read the CSV file: {last_exc}")


def _read_excel(source: Any) -> pd.DataFrame:
    """Read the workbook and pick the sheet that looks like statements.

    This makes sheet order irrelevant and ignores a second junk sheet. The
    sheet with the most recognised line-item names wins; a tie keeps the first.
    """
    try:
        book = pd.read_excel(source, sheet_name=None, index_col=0)
    except Exception as exc:
        raise StatementError(f"Could not read the Excel file: {exc}") from exc
    if not book:
        raise StatementError("The Excel file has no sheets.")
    best: pd.DataFrame | None = None
    best_score = -1
    for frame in book.values():
        names = {str(i).strip().lower() for i in frame.index}
        score = sum(1 for key in _CANON if key in names)
        if score > best_score:
            best = frame
            best_score = score
    return best if best is not None else next(iter(book.values()))


def _read_any(source: Any) -> pd.DataFrame:
    """Read a DataFrame, path, file-like object or bytes into a frame."""
    if isinstance(source, pd.DataFrame):
        return source.copy()
    if isinstance(source, (bytes, bytearray)):
        source = io.BytesIO(source)
    name = str(getattr(source, "name", source)).lower()
    if name.endswith((".xlsx", ".xls", ".xlsm")):
        return _read_excel(source)
    if name.endswith(".csv"):
        return _read_csv(source)
    # Unknown extension: try Excel, then CSV.
    try:
        return _read_excel(source)
    except StatementError:
        _reset_source(source)
        return _read_csv(source)


def _prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Clean, match row names without case, and return required rows in order.

    Extra unknown rows are ignored. Wrong row order is fixed. Duplicate line
    items, missing required rows, blank cells, text in numeric cells and
    non-finite numbers are hard errors. SG&A is kept when present.
    """
    if not isinstance(df, pd.DataFrame):
        raise StatementError("Input is not a table (DataFrame).")
    if df.shape[1] == 0:
        raise StatementError("No fiscal year columns found in the sheet.")

    raw = df.copy()
    raw.columns = [str(c).strip() for c in raw.columns]
    if raw.columns.has_duplicates:
        dups = sorted({str(x) for x in raw.columns[raw.columns.duplicated()]})
        raise StatementError(f"Duplicate fiscal year columns: {', '.join(dups)}")

    lookup: dict[str, pd.Series] = {}
    for i in range(len(raw)):
        key = str(raw.index[i]).strip().lower()
        canon = _CANON.get(key)
        if canon is None:
            continue  # unknown row, including a whitespace-only row
        if canon in lookup:
            raise StatementError(f"Duplicate line items: {canon}")
        lookup[canon] = raw.iloc[i]

    missing = [r for r in REQUIRED if r not in lookup]
    if missing:
        raise StatementError(f"Missing line items: {missing}")

    has_sga = "SG&A" in lookup
    items = REQUIRED + (OPTIONAL if has_sga else [])
    out = pd.DataFrame({item: lookup[item].to_numpy() for item in items},
                       index=raw.columns).T.loc[items]
    out.index.name = None
    out.columns.name = None

    # Convert every cell to a number. Remember which cells were text/blank.
    bad_cells: list[str] = []
    for item in items:
        for col in raw.columns:
            raw_val = out.at[item, col]
            if raw_val is None or (isinstance(raw_val, float) and np.isnan(raw_val)):
                bad_cells.append(f"{item}/{col} is blank")
                continue
            if isinstance(raw_val, str) and raw_val.strip() == "":
                bad_cells.append(f"{item}/{col} is blank")
                continue
            try:
                val = float(raw_val)
            except (TypeError, ValueError):
                bad_cells.append(f"{item}/{col} is not a number ({raw_val!r})")
                continue
            if not np.isfinite(val):
                bad_cells.append(f"{item}/{col} is not a finite number")
    if bad_cells:
        shown = "; ".join(bad_cells[:12])
        more = f" and {len(bad_cells) - 12} more" if len(bad_cells) > 12 else ""
        need = "Every one of the 20 required line items"
        if has_sga:
            need += " and the optional SG&A row"
        raise StatementError(
            f"Bad input in {len(bad_cells)} cell(s): {shown}{more}. "
            f"{need} needs a number in every year."
        )

    return out.astype(float)


def load_statements(source: Any) -> pd.DataFrame:
    """Load a CSV/XLSX file (or DataFrame) and validate its structure."""
    return _prepare(_read_any(source))


def check_balance(df: pd.DataFrame, tol: float = BALANCE_TOL) -> list[str]:
    """Assets must equal liabilities + equity within tol (1% by default).

    A gap of exactly 1.00% of total assets passes; 1.01% fails. A small float
    epsilon keeps "exactly 1%" from failing because of binary rounding.
    """
    d = _prepare(df)
    gap = (d.loc["Total Assets"] - d.loc["Total Liabilities"] - d.loc["Equity"]).abs()
    ta = d.loc["Total Assets"].abs().astype(float)
    allow = tol * ta + BALANCE_EPS * ta + 1e-9
    bad = gap[gap > allow]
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


def _fiscal_years(cols: list[Any]) -> list[int] | None:
    """Parse four-digit years from labels like FY2025; None if they are not
    strictly increasing calendar-like labels."""
    nums: list[int] = []
    for c in cols:
        m = re.search(r"(\d{4})", str(c))
        if not m:
            return None
        nums.append(int(m.group(1)))
    if any(nums[i] >= nums[i + 1] for i in range(len(nums) - 1)):
        return None
    return nums


def _is_consecutive(cols: list[Any], i: int) -> bool:
    """True when column i has an immediately prior fiscal year at i-1."""
    if i <= 0:
        return False
    years = _fiscal_years(cols)
    if years is None:
        return True  # labels we cannot parse: trust column order
    return years[i] - years[i - 1] == 1


# ---------- 3. Ratios ------------------------------------------------------


def ratios(df: pd.DataFrame) -> pd.DataFrame:
    """The 13 ratios for every year (ratio rows x fiscal-year columns).

    A ratio that cannot be computed from the sheet is NaN, never 0, inf or a
    guessed value. ratio_notes() gives the short reason for each NaN.
    """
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
        rec = float(d.loc["Receivables", y])
        inv = float(d.loc["Inventory", y])
        cfo = float(d.loc["Operating Cash Flow", y])
        capex = float(d.loc["Capex", y])
        use_prior = _is_consecutive(cols, i)
        avg_eq = _avg(d.loc["Equity"], i) if use_prior else float(d.loc["Equity", y])
        avg_ta = (_avg(d.loc["Total Assets"], i) if use_prior
                  else float(d.loc["Total Assets", y]))

        cogs_rev = _div(cogs, rev)
        r.loc["Gross margin", y] = 1 - cogs_rev if rev > 0 and _finite(cogs_rev) else np.nan
        r.loc["Operating margin", y] = _div(oi, rev) if rev > 0 else np.nan
        r.loc["Net margin", y] = _div(ni, rev) if rev > 0 else np.nan
        r.loc["ROE", y] = _div(ni, avg_eq) if avg_eq != 0 else np.nan
        r.loc["ROA", y] = _div(ni, avg_ta) if avg_ta > 0 else np.nan
        r.loc["Current ratio", y] = _div(ca, cl) if cl > 0 else np.nan
        r.loc["Debt/Equity", y] = _div(debt, eq) if eq != 0 else np.nan
        r.loc["Interest coverage", y] = _div(oi, ie) if ie > 0 else np.nan
        rec_rev = _div(rec, rev)
        r.loc["DSO (days)", y] = rec_rev * 365 if rev > 0 and _finite(rec_rev) else np.nan
        inv_cogs = _div(inv, cogs)
        r.loc["DIO (days)", y] = inv_cogs * 365 if cogs > 0 and _finite(inv_cogs) else np.nan
        r.loc["Asset turnover", y] = _div(rev, avg_ta) if rev > 0 and avg_ta > 0 else np.nan
        r.loc["Cash conversion (CFO/NI)", y] = _div(cfo, ni) if ni != 0 else np.nan
        r.loc["Free cash flow", y] = cfo - capex
    return r


def ratio_notes(df: pd.DataFrame) -> pd.DataFrame:
    """Short plain reason for every undefined ratio (empty string if defined)."""
    d = _prepare(df)
    r = ratios(d)
    cols = list(d.columns)
    notes = pd.DataFrame("", index=RATIO_NAMES, columns=cols, dtype=object)
    for i, y in enumerate(cols):
        rev = float(d.loc["Revenue", y])
        cogs = float(d.loc["COGS", y])
        ni = float(d.loc["Net Income", y])
        ie = float(d.loc["Interest Expense", y])
        cl = float(d.loc["Current Liabilities", y])
        eq = float(d.loc["Equity", y])
        use_prior = _is_consecutive(cols, i)
        avg_eq = _avg(d.loc["Equity"], i) if use_prior else eq
        avg_ta = (_avg(d.loc["Total Assets"], i) if use_prior
                  else float(d.loc["Total Assets", y]))
        reasons = {
            "Gross margin": "revenue is not positive",
            "Operating margin": "revenue is not positive",
            "Net margin": "revenue is not positive",
            "ROE": "average equity is zero",
            "ROA": "average total assets is not positive",
            "Current ratio": "current liabilities are not positive",
            "Debt/Equity": "equity is zero",
            "Interest coverage": "interest expense is zero",
            "DSO (days)": "revenue is not positive",
            "DIO (days)": "COGS is not positive",
            "Asset turnover": ("revenue is not positive" if rev <= 0
                               else "average total assets is not positive"),
            "Cash conversion (CFO/NI)": "net income is zero",
            "Free cash flow": "input is missing",
        }
        for name in RATIO_NAMES:
            if _finite(r.loc[name, y]):
                continue
            note = reasons.get(name, "not enough data")
            if name == "Current ratio" and cl == 0:
                note = "current liabilities are zero"
            if name == "Debt/Equity" and eq == 0:
                note = "equity is zero"
            if name == "DIO (days)" and cogs == 0:
                note = "COGS is zero"
            if name == "ROE" and avg_eq == 0:
                note = "average equity is zero"
            if name == "Interest coverage" and ie == 0:
                note = "interest expense is zero"
            if name == "Asset turnover" and rev > 0 and avg_ta <= 0:
                note = "average total assets is not positive"
            notes.loc[name, y] = note
    return notes


def display_ratios(df: pd.DataFrame) -> pd.DataFrame:
    """Screen-ready 13-ratio table: formatted strings, or 'n/a (reason)'."""
    r = ratios(df)
    notes = ratio_notes(df)
    pct = {"Gross margin", "Operating margin", "Net margin", "ROE", "ROA",
           "Cash conversion (CFO/NI)"}
    out = pd.DataFrame(index=RATIO_NAMES, columns=r.columns, dtype=object)
    for name in RATIO_NAMES:
        for y in r.columns:
            v = r.loc[name, y]
            if not _finite(v):
                reason = notes.loc[name, y]
                out.loc[name, y] = f"n/a ({reason})" if reason else "n/a"
            elif name in pct:
                out.loc[name, y] = f"{float(v):.1%}"
            elif name in ("DSO (days)", "DIO (days)") and float(v) == 0:
                out.loc[name, y] = "0 days"  # avoid a bare "0.0"
            elif name in ("DSO (days)", "DIO (days)"):
                out.loc[name, y] = f"{float(v):.1f}"
            elif name == "Free cash flow":
                out.loc[name, y] = f"{float(v):,.0f}"
            else:
                out.loc[name, y] = f"{float(v):.2f}x"
    return out


def trends(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, float]]:
    """YoY growth for every line item, and CAGR for Revenue and Net Income.

    YoY needs consecutive fiscal years; a gap year is NaN. CAGR uses the
    elapsed fiscal years between the first and last column (so FY2022 to
    FY2026 is 4 years even if one year is missing). It is NaN when the first
    or last value is not positive, or there is only one year.
    """
    d = _prepare(df)
    cols = list(d.columns)
    years = _fiscal_years(cols)
    yoy = pd.DataFrame(index=d.index, columns=cols, dtype=float)
    for item in d.index:
        for i, y in enumerate(cols):
            if i == 0:
                yoy.loc[item, y] = np.nan
                continue
            consecutive = True if years is None else (years[i] - years[i - 1] == 1)
            if not consecutive:
                yoy.loc[item, y] = np.nan
            else:
                yoy.loc[item, y] = _growth(
                    float(d.loc[item, y]), float(d.loc[item, cols[i - 1]])
                )
    if years is not None:
        n = years[-1] - years[0]
    else:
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
        rev = float(d.loc["Revenue", y])
        if ta <= 0 or rev <= 0:
            out[y] = np.nan
            continue
        wc = float(d.loc["Current Assets", y]) - float(d.loc["Current Liabilities", y])
        terms = [
            1.2 * _div(wc, ta),
            1.4 * _div(float(d.loc["Retained Earnings", y]), ta),
            3.3 * _div(float(d.loc["Operating Income", y]), ta),
            0.6 * _div(float(d.loc["Equity", y]), float(d.loc["Total Liabilities", y])),
            1.0 * _div(rev, ta),
        ]
        out[y] = float(sum(terms)) if all(_finite(t) for t in terms) else np.nan
    return out


def altman_notes(df: pd.DataFrame) -> pd.Series:
    """Short plain reason for each undefined Altman Z year."""
    d = _prepare(df)
    z = altman_z(d)
    notes = pd.Series("", index=d.columns, dtype=object)
    for y in d.columns:
        if _finite(z[y]):
            continue
        ta = float(d.loc["Total Assets", y])
        rev = float(d.loc["Revenue", y])
        if ta <= 0:
            notes[y] = "total assets is not positive"
        elif rev <= 0:
            notes[y] = "revenue is not positive"
        elif float(d.loc["Total Liabilities", y]) == 0:
            notes[y] = "total liabilities is zero"
        else:
            notes[y] = "an input is missing"
    return notes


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
    ta = float(d.loc["Total Assets", year])
    return _div(float(d.loc["Net Income", year]), ta) if ta > 0 else np.nan


def _piotroski_current_ratio(d: pd.DataFrame, year: str) -> float:
    cl = float(d.loc["Current Liabilities", year])
    return _div(float(d.loc["Current Assets", year]), cl) if cl > 0 else np.nan


def _piotroski_gross_margin(d: pd.DataFrame, year: str) -> float:
    rev = float(d.loc["Revenue", year])
    if rev <= 0:
        return np.nan
    part = _div(float(d.loc["COGS", year]), rev)
    return 1 - part if _finite(part) else np.nan


def _piotroski_asset_turnover(d: pd.DataFrame, year: str) -> float:
    ta = float(d.loc["Total Assets", year])
    rev = float(d.loc["Revenue", year])
    return _div(rev, ta) if ta > 0 and rev > 0 else np.nan


def piotroski(df: pd.DataFrame) -> pd.Series:
    """Piotroski F-score 0..9 for year 2 onward. Undefined tests count as fail."""
    d = _prepare(df)
    cols = list(d.columns)
    out: dict[str, int] = {}
    for i in range(1, len(cols)):
        if not _is_consecutive(cols, i):
            continue  # a gap year has no prior year to compare with
        y, p = cols[i], cols[i - 1]
        ta_y, ta_p = float(d.loc["Total Assets", y]), float(d.loc["Total Assets", p])
        roa_y, roa_p = _roa(d, y), _roa(d, p)
        cfo_y = float(d.loc["Operating Cash Flow", y])
        ni_y = float(d.loc["Net Income", y])
        debt_assets_y = _div(float(d.loc["Total Debt", y]), ta_y) if ta_y > 0 else np.nan
        debt_assets_p = _div(float(d.loc["Total Debt", p]), ta_p) if ta_p > 0 else np.nan
        cr_y = _piotroski_current_ratio(d, y)
        cr_p = _piotroski_current_ratio(d, p)
        gm_y = _piotroski_gross_margin(d, y)
        gm_p = _piotroski_gross_margin(d, p)
        at_y = _piotroski_asset_turnover(d, y)
        at_p = _piotroski_asset_turnover(d, p)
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
            # Missing share data (0 or blank) must not earn a free point.
            _finite(shares_y) and _finite(shares_p) and shares_y > 0
            and shares_p > 0 and shares_y <= shares_p,
            gt(gm_y, gm_p),
            gt(at_y, at_p),
        ]
        out[y] = int(sum(1 for t in tests if t))
    return pd.Series(out, dtype=int)


def beneish_m(df: pd.DataFrame) -> pd.Series:
    """Beneish M-score for year 2 onward.

    Uses all 8 variables when the optional SG&A row is present; otherwise
    SGAI is held at 1.0. M > -1.78 is the usual warning line.
    """
    d = _prepare(df)
    cols = list(d.columns)
    has_sga = "SG&A" in d.index
    out = pd.Series(index=cols, dtype=float)
    for i in range(1, len(cols)):
        y, p = cols[i], cols[i - 1]
        if not _is_consecutive(cols, i):
            out[y] = np.nan  # a gap year has no prior year to compare with
            continue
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
        if rev_y <= 0 or rev_p <= 0 or ta_y <= 0 or ta_p <= 0:
            out[y] = np.nan
            continue

        dsri = _div(_div(rec_y, rev_y), _div(rec_p, rev_p))
        gm_y = 1 - _div(cogs_y, rev_y)
        gm_p = 1 - _div(cogs_p, rev_p)
        gmi = _div(gm_p, gm_y) if _finite(gm_y) and _finite(gm_p) and gm_y != 0 else np.nan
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
        if has_sga:
            sga_y = float(d.loc["SG&A", y])
            sga_p = float(d.loc["SG&A", p])
            sgai = _div(_div(sga_y, rev_y), _div(sga_p, rev_p))
        else:
            sgai = 1.0
        tata = _div(ni_y - cfo_y, ta_y)
        lvgi = _div(
            _div(cl_y + debt_y, ta_y),
            _div(cl_p + debt_p, ta_p),
        )
        parts = [dsri, gmi, aqi, sgi, depi, tata, lvgi]
        if has_sga:
            parts.append(sgai)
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


def beneish_note(df: pd.DataFrame) -> str:
    """State plainly whether the M-score is full (8 variables) or 7 of 8."""
    d = _prepare(df)
    return BENEISH_FULL_NOTE if "SG&A" in d.index else BENEISH_NOTE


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
        use_prior = _is_consecutive(cols, i)
        avg_ta = (_avg(d.loc["Total Assets"], i) if use_prior
                  else float(d.loc["Total Assets", y]))
        avg_eq = _avg(d.loc["Equity"], i) if use_prior else float(d.loc["Equity", y])
        em = _div(avg_ta, avg_eq) if avg_eq != 0 and avg_ta > 0 else np.nan
        out.loc["Net margin", y] = nm
        out.loc["Asset turnover", y] = at
        out.loc["Equity multiplier", y] = em
        out.loc["ROE (DuPont)", y] = (
            nm * at * em if all(_finite(v) for v in (nm, at, em)) else np.nan
        )
    return out


# ---------- 5. Red-flag rules ----------------------------------------------


def _flag(rule: str, value: float, threshold: str, message: str,
          year: str = "") -> dict[str, Any]:
    return {
        "Rule": rule,
        "Year": year,
        "Value": float(value) if _finite(value) else np.nan,
        "Threshold": threshold,
        "Message": message,
    }


def red_flags(df: pd.DataFrame) -> list[dict[str, Any]]:
    """The 9 red-flag rules, checked for every year in the sheet.

    Year-over-year rules need a prior year and are skipped in year 1.
    Fixed-threshold rules run in every year. Each flag records the year in
    which it fired.
    """
    d = _prepare(df)
    r = ratios(d)
    cols = list(d.columns)
    z = altman_z(d)
    flags: list[dict[str, Any]] = []

    for i, y in enumerate(cols):
        p = cols[i - 1] if _is_consecutive(cols, i) else None

        # 1. DSO up more than 15%.
        if p is not None:
            dso_y, dso_p = r.loc["DSO (days)", y], r.loc["DSO (days)", p]
            if _finite(dso_y) and _finite(dso_p) and dso_p > 0 and dso_y > 1.15 * dso_p:
                change = dso_y / dso_p - 1
                flags.append(_flag(
                    FLAG_RULES[0], change, "> +15% vs last year",
                    f"Receivables days up {change:.0%} ({dso_y:.1f} vs {dso_p:.1f}): "
                    "the threshold is more than 15% higher than last year. Revenue may "
                    "be booked faster than cash arrives.", y,
                ))
            # 2. DIO up more than 20%.
            dio_y, dio_p = r.loc["DIO (days)", y], r.loc["DIO (days)", p]
            if _finite(dio_y) and _finite(dio_p) and dio_p > 0 and dio_y > 1.20 * dio_p:
                change = dio_y / dio_p - 1
                flags.append(_flag(
                    FLAG_RULES[1], change, "> +20% vs last year",
                    f"Inventory days up {change:.0%} ({dio_y:.1f} vs {dio_p:.1f}): "
                    "the threshold is more than 20% higher than last year. Slow sales "
                    "or obsolete stock may be building up.", y,
                ))

        # 3. Cash conversion below 0.8x. A loss year (net income <= 0) makes the
        # ratio negative or meaningless, so the earnings-quality test only runs
        # when net income is positive.
        cc = r.loc["Cash conversion (CFO/NI)", y]
        if _finite(cc) and cc < 0.8 and float(d.loc["Net Income", y]) > 0:
            flags.append(_flag(
                FLAG_RULES[2], cc, "< 0.8x",
                f"Operating cash flow is only {cc:.2f}x net income: the threshold is "
                "below 0.8x, so earnings quality is weak.", y,
            ))

        # 4. Current ratio below 1.0.
        cr = r.loc["Current ratio", y]
        if _finite(cr) and cr < 1.0:
            flags.append(_flag(
                FLAG_RULES[3], cr, "< 1.0",
                f"Current ratio is {cr:.2f}: the threshold is below 1.0, so short-term "
                "liquidity risk is real.", y,
            ))

        # 5. Interest coverage below 3.0x.
        ic = r.loc["Interest coverage", y]
        if _finite(ic) and ic < 3.0:
            flags.append(_flag(
                FLAG_RULES[4], ic, "< 3.0x",
                f"Interest coverage is {ic:.1f}x: the threshold is below 3.0x, so "
                "operating profit covers interest less comfortably.", y,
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
                    "3 points.", y,
                ))

            # 7. Free cash flow turned negative.
            fcf_y, fcf_p = r.loc["Free cash flow", y], r.loc["Free cash flow", p]
            if _finite(fcf_y) and _finite(fcf_p) and fcf_p >= 0 and fcf_y < 0:
                flags.append(_flag(
                    FLAG_RULES[6], fcf_y, "< 0 (prior year >= 0)",
                    f"Free cash flow turned negative: {fcf_y:,.0f} vs {fcf_p:,.0f} last "
                    "year. The threshold is below zero after being zero or positive.", y,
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
                    "revenue.", y,
                ))

        # 9. Altman Z in the distress zone.
        zy = z[y]
        if _finite(zy) and zy < 1.8:
            flags.append(_flag(
                FLAG_RULES[8], zy, "< 1.8 (distress zone)",
                f"Altman Z is {zy:.2f}: the threshold is below 1.8, which is the "
                "distress zone.", y,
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


# ---------- 7. Display + Excel report --------------------------------------


def scores_table(res: dict[str, Any]) -> pd.DataFrame:
    """Per-year score table: Altman Z, Piotroski F, Beneish M and DuPont."""
    z = res["altman_z"]
    pi = res["piotroski"]
    m = res["beneish"]
    dp = res["dupont"]
    cols = list(z.index)
    sga_used = "SG&A" in res["df"].index
    rows = {
        "Altman Z (book equity)": [z.get(c, np.nan) for c in cols],
        "Altman zone": [altman_zone(z.get(c, np.nan)) for c in cols],
        "Piotroski F (0-9)": [pi.get(c, None) if c in pi.index else None for c in cols],
        "Beneish M": [m.get(c, np.nan) for c in cols],
        "Beneish signal": [beneish_signal(m.get(c, np.nan)) for c in cols],
        "Beneish input": [
            "All 8 variables (SG&A used)" if sga_used else "7 of 8 (SGAI=1.0)"
        ] * len(cols),
        "DuPont net margin": [dp.loc["Net margin", c] for c in cols],
        "DuPont asset turnover": [dp.loc["Asset turnover", c] for c in cols],
        "DuPont equity multiplier": [dp.loc["Equity multiplier", c] for c in cols],
        "DuPont ROE": [dp.loc["ROE (DuPont)", c] for c in cols],
    }
    return pd.DataFrame(rows, index=cols).T


def display_scores(res: dict[str, Any]) -> pd.DataFrame:
    """Screen-ready score table; undefined values show 'n/a (reason)'."""
    sc = scores_table(res)
    d = res["df"]
    cols = list(d.columns)
    notes = res.get("ratio_notes")
    if notes is None:
        notes = ratio_notes(d)
    znotes = res.get("altman_notes")
    if znotes is None:
        znotes = altman_notes(d)
    sga_used = "SG&A" in d.index

    def why(zero: float, reason: str) -> str:
        return f"n/a ({reason})" if reason else "n/a"

    def nonfinite_text(v: Any, reason: str) -> str:
        if _finite(v):
            return f"{float(v):.2f}"
        return why(0.0, reason)

    for y in cols:
        first = (y == cols[0])
        for row in sc.index:
            v = sc.loc[row, y]
            if row == "Altman zone":
                if v == "n/a":
                    sc.loc[row, y] = why(0.0, str(znotes.get(y, "")))
                else:
                    sc.loc[row, y] = str(v)
            elif row == "Beneish signal":
                if v == "n/a":
                    sc.loc[row, y] = why(
                        0.0, "needs prior year" if first else "a denominator is zero")
                else:
                    sc.loc[row, y] = str(v)
            elif row == "Beneish input":
                sc.loc[row, y] = str(v)
            elif row == "Piotroski F (0-9)":
                if v is None or pd.isna(v):
                    sc.loc[row, y] = "n/a (needs prior year)"
                else:
                    sc.loc[row, y] = f"{int(v)}"
            elif row == "Altman Z (book equity)":
                sc.loc[row, y] = nonfinite_text(v, str(znotes.get(y, "")))
            elif row == "Beneish M":
                sc.loc[row, y] = nonfinite_text(
                    v, "needs prior year" if first else "a denominator is zero")
            elif row == "DuPont net margin":
                sc.loc[row, y] = why(0.0, str(notes.loc["Net margin", y])) if not _finite(v) else f"{float(v):.1%}"
            elif row == "DuPont asset turnover":
                sc.loc[row, y] = why(0.0, str(notes.loc["Asset turnover", y])) if not _finite(v) else f"{float(v):.2f}"
            elif row == "DuPont equity multiplier":
                reason = "average equity is zero"
                sc.loc[row, y] = why(0.0, reason) if not _finite(v) else f"{float(v):.2f}"
            elif row == "DuPont ROE":
                if _finite(v):
                    sc.loc[row, y] = f"{float(v):.1%}"
                else:
                    reasons = [str(notes.loc["Net margin", y]),
                               str(notes.loc["Asset turnover", y]),
                               "average equity is zero"]
                    reason = next((r for r in reasons if r), "an input is missing")
                    sc.loc[row, y] = why(0.0, reason)
            else:
                sc.loc[row, y] = str(v)
    return sc


def _clean_for_excel(df: pd.DataFrame) -> pd.DataFrame:
    """Replace NaN with None so no 'nan' text or number leaks into Excel."""
    out = df.copy()
    for c in out.columns:
        out[c] = out[c].astype(object).where(pd.notna(out[c]), None)
    return out


def _clean_series(s: pd.Series) -> pd.Series:
    return s.astype(object).where(pd.notna(s), None)


def _flag_table(flags: list[dict[str, Any]]) -> pd.DataFrame:
    cols = ["Rule", "Year", "Value", "Threshold", "Message"]
    if not flags:
        return pd.DataFrame([{
            "Rule": "None triggered", "Year": None, "Value": None,
            "Threshold": "", "Message": "No red flags fired.",
        }])[cols]
    return pd.DataFrame(flags).reindex(columns=cols)


def write_excel(res: dict[str, Any], path_or_buf: Any) -> None:
    """Write the 5-sheet Excel report: Statements, Ratios, YoY growth, Scores, Red flags."""
    stmt = _clean_for_excel(res["df"])
    stmt.index.name = "Line item"
    rat = _clean_for_excel(res["ratios"])
    rat.index.name = "Ratio"
    yoy = _clean_for_excel(res["yoy"])
    yoy.index.name = "Line item"
    scores = _clean_for_excel(scores_table(res))
    scores.index.name = "Score"
    flags = _flag_table(res["flags"])
    with pd.ExcelWriter(path_or_buf, engine="openpyxl") as w:
        stmt.to_excel(w, sheet_name="Statements")
        rat.to_excel(w, sheet_name="Ratios")
        yoy.to_excel(w, sheet_name="YoY growth")
        scores.to_excel(w, sheet_name="Scores")
        flags.to_excel(w, sheet_name="Red flags", index=False)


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
        "ratio_notes": ratio_notes(d),
        "cagr": cagr,
        "yoy": yoy,
        "altman_z": z,
        "altman_notes": altman_notes(d),
        "altman_zone": altman_zones(d),
        "piotroski": pi,
        "beneish": m,
        "beneish_signal": beneish_signals(d),
        "beneish_note": beneish_note(d),
        "dupont": dp,
        "flags": flags,
    }
    if out_xlsx:
        write_excel(res, out_xlsx)
    return res
