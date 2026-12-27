"""Round 2 tests for Project 2: edge cases, guards, six-ticker loader rules,
optional SG&A, per-year flags, Excel parity and screen reasons.
"""

from __future__ import annotations

import io
import re
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd
import pytest

import engine as E
import yf_loader as YF

ROOT = Path(__file__).resolve().parents[1]
PROOF = ROOT / "docs" / "proof"
SHEETS = ["Statements", "Ratios", "YoY growth", "Scores", "Red flags"]


def healthy() -> pd.DataFrame:
    return E.sample_statements(False)


def troubled() -> pd.DataFrame:
    return E.sample_statements(True)


def balanced(df: pd.DataFrame, item: str, value: float, year: str = "FY2026") -> pd.DataFrame:
    """Change one line item on the latest year and keep the balance sheet tied."""
    out = df.copy()
    ta = float(out.loc["Total Assets", year])
    out.loc[item, year] = value
    out.loc["Total Liabilities", year] = ta - float(out.loc["Equity", year])
    return out


def edge_sheets() -> dict[str, pd.DataFrame]:
    base = healthy()
    zero_rev = base.copy()
    zero_rev.loc["Revenue", "FY2026"] = 0.0
    neg_rev = base.copy()
    neg_rev.loc["Revenue", "FY2026"] = -1130.0
    zero_cogs = base.copy()
    zero_cogs.loc["COGS", "FY2026"] = 0.0
    zero_gp = base.copy()
    zero_gp.loc["COGS", "FY2026"] = float(base.loc["Revenue", "FY2026"])
    zero_eq = balanced(base, "Equity", 0.0)
    neg_eq = balanced(base, "Equity", -600.0)
    zero_interest = base.copy()
    zero_interest.loc["Interest Expense", "FY2026"] = 0.0
    zero_cl = base.copy()
    zero_cl.loc["Current Liabilities", "FY2026"] = 0.0
    zero_inv = base.copy()
    zero_inv.loc["Inventory", "FY2026"] = 0.0
    prior_rec_zero = base.copy()
    prior_rec_zero.loc["Receivables", "FY2025"] = 0.0
    rev_fell = base.copy()
    rev_fell.loc["Revenue", "FY2026"] = 1000.0
    loss = base.copy()
    loss.loc["Net Income", "FY2026"] = -50.0
    loss.loc["Operating Cash Flow", "FY2026"] = 20.0
    one_year = base.iloc[:, [4]].copy()
    gap = base[["FY2022", "FY2023", "FY2026"]].copy()
    two_year = base.iloc[:, [3, 4]].copy()
    return {
        "zero revenue": zero_rev,
        "negative revenue": neg_rev,
        "zero COGS": zero_cogs,
        "zero gross profit": zero_gp,
        "zero equity": zero_eq,
        "negative equity": neg_eq,
        "zero interest": zero_interest,
        "zero current liabilities": zero_cl,
        "zero inventory": zero_inv,
        "prior receivables zero": prior_rec_zero,
        "revenue fell": rev_fell,
        "loss year": loss,
        "one-year sheet": one_year,
        "two-year sheet": two_year,
        "three years with a gap": gap,
    }


# ---------- input attacks: CSV / XLSX / names / columns ---------------------


def test_empty_csv_has_plain_message():
    with pytest.raises(E.StatementError, match="CSV file is empty"):
        E.load_statements(io.BytesIO(b""))


def test_csv_with_bom_and_semicolons_load():
    base = healthy()
    bom = io.BytesIO(("\ufeff" + base.to_csv()).encode("utf-8"))
    pd.testing.assert_frame_equal(E.load_statements(bom), base)
    semi = io.BytesIO(base.to_csv(sep=";").encode("utf-8"))
    pd.testing.assert_frame_equal(E.load_statements(semi), base)


def test_xlsx_wrong_sheet_order_and_junk_sheet():
    base = healthy()
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        pd.DataFrame({"x": [1, 2], "note": ["junk", "junk"]}).to_excel(
            w, sheet_name="Junk", index=False)
        base.to_excel(w, sheet_name="Statements")
        pd.DataFrame({"a": ["hello"]}).to_excel(w, sheet_name="Notes", index=False)
    buf.seek(0)
    pd.testing.assert_frame_equal(E.load_statements(buf), base)

    only_junk = io.BytesIO()
    pd.DataFrame({"x": [1, 2]}).to_excel(only_junk, sheet_name="Junk", index=False)
    only_junk.seek(0)
    with pytest.raises(E.StatementError, match="No fiscal year columns|Missing line items"):
        E.load_statements(only_junk)


def test_item_names_are_case_insensitive():
    base = healthy()
    for names in ([str(i).lower() for i in base.index],
                  [str(i).upper() for i in base.index],
                  [str(i).swapcase() for i in base.index]):
        other = base.copy()
        other.index = names
        res = E.analyse(other)
        pd.testing.assert_frame_equal(res["df"], base)


def test_whitespace_only_item_name_is_ignored():
    base = healthy()
    extra = pd.DataFrame([[1.0] * base.shape[1]], index=["   "], columns=base.columns)
    res = E.analyse(pd.concat([base, extra]))
    pd.testing.assert_frame_equal(res["df"], base)


def test_duplicate_year_columns_error():
    base = healthy()
    bad = base.copy()
    bad.columns = ["FY2022", "FY2023", "FY2024", "FY2025", "FY2025"]
    with pytest.raises(E.StatementError, match="Duplicate fiscal year columns.*FY2025"):
        E.load_statements(bad)


def test_column_of_text_errors_plainly():
    bad = healthy().astype(object)
    bad["FY2024"] = "abc"
    with pytest.raises(E.StatementError, match="Revenue/FY2024 is not a number"):
        E.load_statements(bad)


def test_all_zero_year_column_is_rejected():
    bad = healthy().copy()
    bad["FY2024"] = 0.0
    errs = E.validate_statements(bad)
    assert any("Total Assets in FY2024 must be positive" in e for e in errs)
    with pytest.raises(E.StatementError, match="Total Assets in FY2024"):
        E.analyse(bad)


def test_three_year_sheet_with_gap_uses_elapsed_years():
    gap = healthy()[["FY2022", "FY2023", "FY2026"]].copy()
    yoy, cagr = E.trends(gap)
    # FY2022 -> FY2026 is 4 elapsed years, not 2 columns intervals.
    assert cagr["Revenue"] == pytest.approx((1130 / 800) ** (1 / 4) - 1)
    assert cagr["Net Income"] == pytest.approx((96 / 62) ** (1 / 4) - 1)
    # The gap breaks YoY for FY2026; FY2023 still has a consecutive prior year.
    assert np.isnan(yoy.loc["Revenue", "FY2026"])
    assert yoy.loc["Revenue", "FY2023"] == pytest.approx(880 / 800 - 1)
    res = E.analyse(gap)
    assert res["ratios"].shape == (13, 3)


def test_sixty_year_sheet_runs():
    base = healthy()
    cols = [f"FY{i}" for i in range(1967, 2027)]
    sixty = pd.concat([base["FY2026"]] * 60, axis=1)
    sixty.columns = cols
    res = E.analyse(sixty)
    assert res["ratios"].shape == (13, 60)
    assert res["cagr"]["Revenue"] == pytest.approx(0.0)
    assert not np.isinf(res["ratios"].to_numpy(dtype=float)).any()
    data = E.report_bytes(res)
    assert data[:2] == b"PK"


# ---------- balance tolerance: 0.99%, 1.00%, 1.01% ---------------------------


@pytest.mark.parametrize(
    "pct, should_fail",
    [(0.0099, False), (0.0100, False), (0.0101, True)],
    ids=["0.99pct-passes", "exactly-1.00pct-passes", "1.01pct-fails"],
)
def test_balance_tolerance_explicit(pct, should_fail):
    df = healthy().copy()
    ta = float(df.loc["Total Assets", "FY2026"])
    df.loc["Total Liabilities", "FY2026"] -= ta * pct
    errors = E.check_balance(df)
    if should_fail:
        assert errors and "does not balance in FY2026" in errors[0]
        with pytest.raises(E.StatementError, match="does not balance"):
            E.analyse(df)
    else:
        assert errors == []
        assert E.validate_statements(df) == []
        E.analyse(df)


# ---------- the maths guards and n/a reasons --------------------------------


def test_zero_and_negative_revenue_are_na_with_reasons():
    for value in (0.0, -1130.0):
        df = healthy().copy()
        df.loc["Revenue", "FY2026"] = value
        res = E.analyse(df)
        for name in ("Gross margin", "Operating margin", "Net margin",
                     "DSO (days)", "Asset turnover"):
            assert np.isnan(res["ratios"].loc[name, "FY2026"])
            assert res["ratio_notes"].loc[name, "FY2026"] == "revenue is not positive"
        assert np.isnan(res["altman_z"]["FY2026"])
        assert res["altman_notes"]["FY2026"] == "revenue is not positive"
        assert np.isnan(res["beneish"]["FY2026"])
        disp = E.display_ratios(df)
        for name in ("Gross margin", "Operating margin", "Net margin",
                     "DSO (days)", "Asset turnover"):
            assert disp.loc[name, "FY2026"] == "n/a (revenue is not positive)"
        scores = E.display_scores(res)
        assert scores.loc["Altman Z (book equity)", "FY2026"] == "n/a (revenue is not positive)"
        assert scores.loc["Beneish M", "FY2026"].startswith("n/a (")


def test_zero_cogs_gross_profit_zero_equity_interest_cl_inventory():
    base = healthy()
    zero_cogs = base.copy()
    zero_cogs.loc["COGS", "FY2026"] = 0.0
    r = E.ratios(zero_cogs)
    assert r.loc["Gross margin", "FY2026"] == pytest.approx(1.0)
    assert np.isnan(r.loc["DIO (days)", "FY2026"])
    assert E.ratio_notes(zero_cogs).loc["DIO (days)", "FY2026"] == "COGS is zero"

    zero_gp = base.copy()
    zero_gp.loc["COGS", "FY2026"] = float(base.loc["Revenue", "FY2026"])
    r = E.ratios(zero_gp)
    assert r.loc["Gross margin", "FY2026"] == pytest.approx(0.0)
    assert E.display_ratios(zero_gp).loc["Gross margin", "FY2026"] == "0.0%"

    zero_eq = base.copy()
    zero_eq.loc["Equity", "FY2026"] = 0.0
    zero_eq.loc["Total Liabilities", "FY2026"] = float(base.loc["Total Assets", "FY2026"])
    res = E.analyse(zero_eq)
    assert np.isnan(res["ratios"].loc["Debt/Equity", "FY2026"])
    assert res["ratio_notes"].loc["Debt/Equity", "FY2026"] == "equity is zero"

    zero_int = base.copy()
    zero_int.loc["Interest Expense", "FY2026"] = 0.0
    res = E.analyse(zero_int)
    assert np.isnan(res["ratios"].loc["Interest coverage", "FY2026"])
    assert res["ratio_notes"].loc["Interest coverage", "FY2026"] == "interest expense is zero"

    zero_cl = base.copy()
    zero_cl.loc["Current Liabilities", "FY2026"] = 0.0
    res = E.analyse(zero_cl)
    assert np.isnan(res["ratios"].loc["Current ratio", "FY2026"])
    assert res["ratio_notes"].loc["Current ratio", "FY2026"] == "current liabilities are zero"

    zero_inv = base.copy()
    zero_inv.loc["Inventory", "FY2026"] = 0.0
    res = E.analyse(zero_inv)
    assert res["ratios"].loc["DIO (days)", "FY2026"] == pytest.approx(0.0)
    assert E.display_ratios(zero_inv).loc["DIO (days)", "FY2026"] == "0 days"


def test_prior_receivables_zero_skips_dso_flag_and_beneish():
    df = healthy().copy()
    df.loc["Receivables", "FY2025"] = 0.0
    res = E.analyse(df)
    assert not np.isinf(res["ratios"].to_numpy(dtype=float)).any()
    # Prior receivables = 0 gives 0 days, not a crash or a division error.
    assert res["ratios"].loc["DSO (days)", "FY2025"] == pytest.approx(0.0)
    assert res["ratio_notes"].loc["DSO (days)", "FY2025"] == ""
    assert "DSO up >15%" not in {f["Rule"] for f in res["flags"]}
    assert np.isnan(res["beneish"]["FY2026"])
    assert "n/a (" in E.display_scores(res).loc["Beneish M", "FY2026"]


def test_revenue_fell_gives_negative_growth():
    df = healthy().copy()
    df.loc["Revenue", "FY2026"] = 1000.0
    yoy, cagr = E.trends(df)
    assert yoy.loc["Revenue", "FY2026"] < 0
    assert yoy.loc["Revenue", "FY2026"] == pytest.approx(1000 / 1040 - 1)
    assert cagr["Revenue"] > 0  # latest still above FY2022
    res = E.analyse(df)
    assert isinstance(res["flags"], list)


def test_loss_year_skips_cash_conversion_and_scores_stay_bounded():
    df = healthy().copy()
    df.loc["Net Income", "FY2026"] = -50.0
    df.loc["Operating Cash Flow", "FY2026"] = 20.0
    res = E.analyse(df)
    assert "Cash conversion <0.8x" not in {f["Rule"] for f in res["flags"]}
    # Loss year: ROA is negative so Piotroski test 1 fails; score is still 0..9.
    assert int(res["ratios"].loc["ROA", "FY2026"] < 0)
    assert 0 <= int(res["piotroski"]["FY2026"]) <= 9
    # Beneish is still computable in a loss year (no crash, no inf).
    assert np.isfinite(res["beneish"]["FY2026"])


def test_no_nan_inf_or_bare_zero_point_zero_reaches_screen():
    for name, df in edge_sheets().items():
        res = E.analyse(df)
        ratio_disp = E.display_ratios(df)
        score_disp = E.display_scores(res)
        for table in (ratio_disp, score_disp):
            for cell in table.to_numpy().ravel():
                text = str(cell)
                assert "nan" not in text.lower(), (name, text)
                assert "inf" not in text.lower(), (name, text)
                assert text != "0.0", (name, text)
                if text.startswith("n/a"):
                    assert re.fullmatch(r"n/a \([^)]+\)", text), (name, text)
        # Every NaN ratio has a non-empty short reason.
        r = E.ratios(df)
        notes = E.ratio_notes(df)
        for row in r.index:
            for col in r.columns:
                if np.isnan(r.loc[row, col]):
                    assert notes.loc[row, col], (name, row, col)
                else:
                    assert notes.loc[row, col] == "", (name, row, col)


def test_shares_zero_does_not_score_fake_piotroski_point():
    base = healthy()
    normal = int(E.piotroski(base).loc["FY2026"])
    missing = base.copy()
    missing.loc["Shares", ["FY2025", "FY2026"]] = 0.0
    scored = int(E.piotroski(missing).loc["FY2026"])
    assert scored == normal - 1  # test 7 fails when Shares is 0
    # Missing prior-year shares also fails the test, not passes it.
    one_side = base.copy()
    one_side.loc["Shares", "FY2025"] = 0.0
    assert int(E.piotroski(one_side).loc["FY2026"]) == normal - 1
    # A loss year with Shares = 0 still stays within 0..9.
    loss = missing.copy()
    loss.loc["Net Income", "FY2026"] = -10.0
    assert 0 <= int(E.piotroski(loss).loc["FY2026"]) <= 9


def test_beneish_both_paths_partial_and_full_sga():
    base = healthy()
    partial = E.analyse(base)
    assert E.BENEISH_NOTE.startswith("Beneish M-score uses 7 of 8")
    assert partial["beneish_note"] == E.BENEISH_NOTE
    assert "SG&A" not in partial["df"].index
    assert partial["df"].shape[0] == 20
    sc = E.scores_table(partial)
    assert sc.loc["Beneish input", "FY2026"] == "7 of 8 (SGAI=1.0)"

    full = base.copy()
    full.loc["SG&A"] = [80.0, 96.0, 120.0, 156.0, 250.0]  # rising share of revenue
    res_full = E.analyse(full)
    assert "SG&A" in res_full["df"].index
    assert res_full["beneish_note"] == E.BENEISH_FULL_NOTE
    assert res_full["beneish_note"].startswith("Beneish M-score uses all 8")
    # Hand check: only SGAI changes vs the 7-variable run, so the M difference
    # must be -0.172 * (SGAI - 1).
    sga_y, sga_p = 250.0, 156.0
    rev_y, rev_p = 1130.0, 1040.0
    sgai = (sga_y / rev_y) / (sga_p / rev_p)
    assert res_full["beneish"]["FY2026"] - partial["beneish"]["FY2026"] == pytest.approx(
        -0.172 * (sgai - 1.0))
    sc_full = E.scores_table(res_full)
    assert sc_full.loc["Beneish input", "FY2026"] == "All 8 variables (SG&A used)"
    assert len(E.REQUIRED) == 20  # the 20 required rows stay required
    with pytest.raises(E.StatementError, match="Missing line items.*Inventory"):
        E.analyse(full.drop(index="Inventory"))
    # Optional row can be a common spelling / different case.
    alias = base.copy()
    alias.loc["sg&a"] = [80.0, 96.0, 120.0, 156.0, 250.0]
    assert "SG&A" in E.analyse(alias)["df"].index


def test_beneish_missing_shares_has_no_effect_and_zero_revenue_is_na():
    base = healthy()
    with_share = base.copy()
    with_share.loc["Shares", ["FY2025", "FY2026"]] = 0.0
    a = E.analyse(base)["beneish"]
    b = E.analyse(with_share)["beneish"]
    pd.testing.assert_series_equal(a, b)
    for value in (0.0, -1130.0):
        df = base.copy()
        df.loc["Revenue", "FY2026"] = value
        m = E.beneish_m(df)
        assert np.isnan(m["FY2026"])
        assert not np.isinf(m.to_numpy(dtype=float)).any()


def test_optional_sga_row_reaches_excel():
    full = healthy()
    full.loc["SG&A"] = [80.0, 96.0, 120.0, 156.0, 250.0]
    res = E.analyse(full)
    data = E.report_bytes(res)
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    stmt = pd.read_excel(io.BytesIO(data), sheet_name="Statements", index_col=0)
    assert "SG&A" in stmt.index
    scores = pd.read_excel(io.BytesIO(data), sheet_name="Scores", index_col=0)
    assert (scores.loc["Beneish input"] == "All 8 variables (SG&A used)").all()
    assert wb.sheetnames == SHEETS


# ---------- flags for every year --------------------------------------------


def test_flags_report_the_year_they_fired():
    df = healthy()
    ca_2024 = float(df.loc["Current Assets", "FY2024"])
    df.loc["Current Liabilities", "FY2024"] = ca_2024 * 1.5  # current ratio 0.67
    res = E.analyse(df)
    hits = [f for f in res["flags"] if f["Rule"] == "Current ratio <1.0"]
    assert hits and hits[0]["Year"] == "FY2024"
    assert "FY2024" in [f["Year"] for f in res["flags"]]
    assert len({f["Year"] for f in res["flags"]}) >= 1
    flags_back = pd.read_excel(io.BytesIO(E.report_bytes(res)), sheet_name="Red flags")
    assert "Year" in flags_back.columns
    assert list(flags_back["Year"].dropna()) == [f["Year"] for f in res["flags"]]


def test_ko_and_f_real_flags_include_earlier_years():
    ko = E.analyse(PROOF / "ko_statements.csv")
    assert ("Cash conversion <0.8x", "FY2024") in {(f["Rule"], f["Year"]) for f in ko["flags"]}
    ford = E.analyse(PROOF / "f_statements.csv")
    assert ("Altman Z in distress zone", "FY2022") in {(f["Rule"], f["Year"]) for f in ford["flags"]}


# ---------- Excel equals the screen, sheet by sheet -------------------------


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


@pytest.mark.parametrize(
    "name, path",
    [("KO", PROOF / "ko_statements.csv"), ("F", PROOF / "f_statements.csv"),
     ("troubled", None)],
)
def test_excel_report_equals_screen_sheet_by_sheet(name, path):
    df = troubled() if path is None else E.load_statements(path)
    res = E.analyse(df)
    data = E.report_bytes(res)
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    assert wb.sheetnames == SHEETS

    # No blank header, no 'nan'/'inf' text, no non-finite number in any cell.
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            if row == tuple(ws.iter_rows(min_row=1, max_row=1, values_only=True).__next__()):
                for cell in row:
                    assert cell is not None and str(cell).strip() != "", (name, ws.title)
            for cell in row:
                if isinstance(cell, str):
                    assert "nan" not in cell.lower(), (name, ws.title, cell)
                    assert "inf" not in cell.lower(), (name, ws.title, cell)
                if isinstance(cell, float):
                    assert np.isfinite(cell), (name, ws.title, cell)

    # Statements sheet.
    ws = wb["Statements"]
    assert ws["A1"].value == "Line item"
    stmt = pd.read_excel(io.BytesIO(data), sheet_name="Statements", index_col=0)
    assert list(stmt.index) == list(res["df"].index)
    for item in res["df"].index:
        for y in res["df"].columns:
            assert stmt.loc[item, y] == pytest.approx(float(res["df"].loc[item, y]))
    for row in ws.iter_rows(min_row=2, min_col=2, values_only=True):
        assert all(_is_number(v) for v in row)

    # Ratios sheet: numbers equal engine; blanks match n/a screen cells.
    ws = wb["Ratios"]
    assert ws["A1"].value == "Ratio"
    rat = pd.read_excel(io.BytesIO(data), sheet_name="Ratios", index_col=0)
    disp_r = E.display_ratios(res["df"])
    assert list(rat.index) == E.RATIO_NAMES
    for rn in E.RATIO_NAMES:
        for y in res["df"].columns:
            a, b = rat.loc[rn, y], res["ratios"].loc[rn, y]
            assert (pd.isna(a) and pd.isna(b)) or a == pytest.approx(float(b))
            screen = str(disp_r.loc[rn, y])
            if pd.isna(a):
                assert screen.startswith("n/a (")
            else:
                assert "n/a" not in screen
    for row in ws.iter_rows(min_row=2, min_col=2, values_only=True):
        assert all(v is None or _is_number(v) for v in row)

    # YoY growth sheet.
    ws = wb["YoY growth"]
    assert ws["A1"].value == "Line item"
    yoy = pd.read_excel(io.BytesIO(data), sheet_name="YoY growth", index_col=0)
    for item in res["yoy"].index:
        for y in res["yoy"].columns:
            a, b = yoy.loc[item, y], res["yoy"].loc[item, y]
            assert (pd.isna(a) and pd.isna(b)) or a == pytest.approx(float(b))
    for row in ws.iter_rows(min_row=2, min_col=2, values_only=True):
        assert all(v is None or _is_number(v) for v in row)

    # Scores sheet: numeric rows equal engine; text rows equal screen table.
    ws = wb["Scores"]
    assert ws["A1"].value == "Score"
    scores = pd.read_excel(io.BytesIO(data), sheet_name="Scores", index_col=0)
    disp_s = E.display_scores(res)
    for y in res["df"].columns:
        for row in ("Altman Z (book equity)", "Beneish M", "DuPont net margin",
                    "DuPont asset turnover", "DuPont equity multiplier", "DuPont ROE"):
            a, b = scores.loc[row, y], scores.loc[row, y]
            assert _is_number(a) or pd.isna(a)
            if pd.isna(a):
                assert str(disp_s.loc[row, y]).startswith("n/a (")
        for row in ("Altman zone", "Beneish signal", "Beneish input"):
            ex = scores.loc[row, y]
            if pd.isna(ex) or str(ex).startswith("n/a"):
                # Undefined score: Excel holds n/a or blank, screen adds the reason.
                assert str(disp_s.loc[row, y]).startswith("n/a")
            else:
                assert ex == disp_s.loc[row, y]
    for y in res["piotroski"].index:
        assert int(scores.loc["Piotroski F (0-9)", y]) == int(res["piotroski"][y])

    # Red flags sheet: every screen flag, with the same year/value/threshold/message.
    flags = pd.read_excel(io.BytesIO(data), sheet_name="Red flags")
    if res["flags"]:
        assert list(flags["Rule"]) == [f["Rule"] for f in res["flags"]]
        assert list(flags["Year"]) == [f["Year"] for f in res["flags"]]
        assert list(flags["Threshold"]) == [f["Threshold"] for f in res["flags"]]
        assert list(flags["Message"]) == [f["Message"] for f in res["flags"]]
        for a, f in zip(flags["Value"], res["flags"]):
            assert float(a) == pytest.approx(float(f["Value"]))
    else:
        assert list(flags["Rule"]) == ["None triggered"]


# ---------- yfinance loader round 2 -----------------------------------------


def mock_statements(sample: pd.DataFrame):
    cols = [pd.Timestamp(f"{y}-12-31") for y in range(2026, 2021, -1)]
    inc = pd.DataFrame(index=[
        "Total Revenue", "Cost Of Revenue", "Operating Income", "Interest Expense",
        "Net Income"], columns=cols, dtype=float)
    bs = pd.DataFrame(index=[
        "Cash And Cash Equivalents", "Accounts Receivable", "Inventory", "Current Assets",
        "Net PPE", "Total Assets", "Current Liabilities", "Total Debt",
        "Total Liabilities Net Minority Interest", "Stockholders Equity",
        "Retained Earnings", "Ordinary Shares Number"], columns=cols, dtype=float)
    cf = pd.DataFrame(index=[
        "Depreciation And Amortization", "Operating Cash Flow", "Capital Expenditure"],
        columns=cols, dtype=float)
    for y, c in zip(["FY2022", "FY2023", "FY2024", "FY2025", "FY2026"], cols[::-1]):
        inc.loc["Total Revenue", c] = sample.loc["Revenue", y]
        inc.loc["Cost Of Revenue", c] = sample.loc["COGS", y]
        inc.loc["Operating Income", c] = sample.loc["Operating Income", y]
        inc.loc["Interest Expense", c] = -sample.loc["Interest Expense", y]
        inc.loc["Net Income", c] = sample.loc["Net Income", y]
        for src, dst in [
            ("Cash", "Cash And Cash Equivalents"), ("Receivables", "Accounts Receivable"),
            ("Inventory", "Inventory"), ("Current Assets", "Current Assets"),
            ("PP&E", "Net PPE"), ("Total Assets", "Total Assets"),
            ("Current Liabilities", "Current Liabilities"), ("Total Debt", "Total Debt"),
            ("Total Liabilities", "Total Liabilities Net Minority Interest"),
            ("Equity", "Stockholders Equity"), ("Retained Earnings", "Retained Earnings"),
            ("Shares", "Ordinary Shares Number")]:
            bs.loc[dst, c] = sample.loc[src, y]
        cf.loc["Depreciation And Amortization", c] = sample.loc["Depreciation", y]
        cf.loc["Operating Cash Flow", c] = sample.loc["Operating Cash Flow", y]
        cf.loc["Capital Expenditure", c] = -sample.loc["Capex", y]
    return inc, bs, cf


def test_yf_loader_maps_optional_sga_when_yahoo_has_it():
    sample = healthy()
    inc, bs, cf = mock_statements(sample)
    no_sga = YF.from_statements(inc, bs, cf)
    assert list(no_sga.index) == E.REQUIRED
    assert E.beneish_note(no_sga) == E.BENEISH_NOTE
    inc.loc["Selling General And Administration"] = [
        250.0, 156.0, 120.0, 96.0, 80.0]  # columns newest -> oldest
    out = YF.from_statements(inc, bs, cf)
    assert list(out.index) == E.REQUIRED + ["SG&A"]
    assert E.beneish_note(out) == E.BENEISH_FULL_NOTE
    assert out.loc["SG&A", "FY2026"] == pytest.approx(250.0)
    assert out.loc["SG&A", "FY2022"] == pytest.approx(80.0)
    res = E.analyse(out)
    assert res["beneish_note"] == E.BENEISH_FULL_NOTE
    # Missing required rows still stop the run; the optional row is not required.
    with pytest.raises(E.StatementError, match="Inventory"):
        E.analyse(out.drop(index="Inventory"))


def test_yf_loader_invalid_ticker_messages(monkeypatch):
    with pytest.raises(ValueError, match="not a valid ticker symbol"):
        YF.from_yfinance("")
    with pytest.raises(ValueError, match="not a valid ticker symbol"):
        YF.from_yfinance("bad ticker!")

    import yfinance as yf

    class EmptyTicker:
        income_stmt = pd.DataFrame()
        balance_sheet = pd.DataFrame()
        cashflow = pd.DataFrame()

    monkeypatch.setattr(yf, "Ticker", lambda sym: EmptyTicker())
    with pytest.raises(ValueError, match="returned no statements for ZZZZZZ"):
        YF.from_yfinance("ZZZZZZ")


# ---------- UI text that must stay visible ----------------------------------


def test_app_has_required_notes_and_screen_displays():
    src = (ROOT / "01_research_terminal" / "app.py").read_text(encoding="utf-8")
    for needle in [
        "The engine does not guess units",
        "Rows each rule uses:",
        "always use 365 days",
        "fired in **",
        "display_ratios",
        "display_scores",
    ]:
        assert needle in src
