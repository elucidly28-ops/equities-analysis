"""Tests for Project 2 (statement engine) and its yfinance loader."""

from __future__ import annotations

import io

import numpy as np
import openpyxl
import pandas as pd
import pytest

import engine as E
import yf_loader as YF

yrs = ["FY2022", "FY2023", "FY2024", "FY2025", "FY2026"]


def healthy() -> pd.DataFrame:
    return E.sample_statements(False)


def troubled() -> pd.DataFrame:
    return E.sample_statements(True)


def last(df: pd.DataFrame) -> pd.DataFrame:
    return df.copy()


def tweak(df: pd.DataFrame, item: str, value: float, year: str = "FY2026") -> pd.DataFrame:
    out = df.copy()
    out.loc[item, year] = value
    return out


def rules(df: pd.DataFrame) -> set[str]:
    return {f["Rule"] for f in E.red_flags(df)}


# ---------- samples, validation, loading -----------------------------------


def test_healthy_sample_has_no_flags():
    res = E.analyse(healthy())
    assert res["flags"] == []
    assert res["altman_zone"].iloc[-1] == "Safe"


def test_troubled_sample_has_many_flags():
    res = E.analyse(troubled())
    fired = {f["Rule"] for f in res["flags"]}
    assert len(fired) >= 4
    assert "DSO up >15%" in fired
    assert "DIO up >20%" in fired
    assert "Cash conversion <0.8x" in fired
    assert "Gross margin down >3 pts" in fired
    assert "Free cash flow turned negative" in fired
    assert "Receivables outgrowing revenue" in fired
    assert res["piotroski"].iloc[-1] <= 4


def test_all_messages_state_threshold():
    for fl in E.red_flags(troubled()):
        assert fl["Threshold"]
        assert float(fl["Value"]) == pytest.approx(float(fl["Value"]))  # finite
        assert any(ch.isdigit() for ch in fl["Message"])


def test_unbalanced_sheet_is_caught():
    bad = healthy().copy()
    bad.loc["Total Assets", "FY2026"] *= 1.05
    with pytest.raises(E.StatementError, match="does not balance.*FY2026"):
        E.analyse(bad)


def test_small_balance_gap_within_tolerance_passes():
    ok = healthy().copy()
    gap = 0.005 * ok.loc["Total Assets", "FY2026"]
    ok.loc["Equity", "FY2026"] -= gap  # 0.5% gap, inside 1%
    assert E.check_balance(ok) == []
    E.analyse(ok)


def test_missing_line_item_errors_and_names_row():
    bad = healthy().drop(index="Inventory")
    with pytest.raises(E.StatementError) as info:
        E.load_statements(bad)
    assert "Inventory" in str(info.value)
    assert "Missing line items" in str(info.value)


def test_duplicate_rows_error():
    dup = pd.concat([healthy(), healthy().loc[["Revenue"]]])
    with pytest.raises(E.StatementError, match="Duplicate line items.*Revenue"):
        E.load_statements(dup)


def test_wrong_row_order_is_fixed():
    shuffled = healthy().sample(frac=1, random_state=3)
    res = E.analyse(shuffled)
    pd.testing.assert_frame_equal(res["df"], healthy())


def test_extra_unknown_rows_are_ignored():
    extra = pd.concat([healthy(), pd.DataFrame({"FY2022": [1], "FY2023": [2], "FY2024": [3],
                                                 "FY2025": [4], "FY2026": [5]}, index=["Goodwill"])])
    E.analyse(extra)


def test_text_in_numeric_cell_errors():
    bad = healthy().astype(object)
    bad.loc["Revenue", "FY2024"] = "960m"
    with pytest.raises(E.StatementError, match="Revenue/FY2024 is not a number"):
        E.load_statements(bad)


def test_nan_cell_errors_and_names_cell():
    bad = healthy().copy()
    bad.loc["COGS", "FY2023"] = np.nan
    with pytest.raises(E.StatementError, match="COGS/FY2023 is blank"):
        E.load_statements(bad)
    assert any("COGS/FY2023" in e for e in E.validate_statements(bad))


def test_no_columns_errors():
    empty = pd.DataFrame(index=E.REQUIRED)
    with pytest.raises(E.StatementError, match="No fiscal year columns"):
        E.load_statements(empty)


def test_negative_capex_or_interest_errors():
    bad = tweak(healthy(), "Capex", -50)
    with pytest.raises(E.StatementError, match="Capex in FY2026 must be positive"):
        E.analyse(bad)
    bad2 = tweak(healthy(), "Interest Expense", -8)
    with pytest.raises(E.StatementError, match="Interest Expense in FY2026"):
        E.analyse(bad2)


def test_scaled_statement_caught_as_unit_mismatch():
    # A wrong unit (e.g. thousands vs millions) on the balance sheet breaks the tie.
    bad = healthy().copy()
    bad.loc["Total Assets"] *= 1000  # assets in thousands, liabilities in millions
    with pytest.raises(E.StatementError, match="does not balance"):
        E.analyse(bad)


def test_csv_and_xlsx_roundtrip(tmp_path):
    df = healthy()
    p_csv = tmp_path / "s.csv"
    p_xlsx = tmp_path / "s.xlsx"
    df.to_csv(p_csv)
    df.to_excel(p_xlsx)
    pd.testing.assert_frame_equal(E.load_statements(p_csv), df)
    pd.testing.assert_frame_equal(E.load_statements(p_xlsx), df)
    pd.testing.assert_frame_equal(E.load_statements(str(p_csv)), df)


# ---------- ratios, trends, hand checks ------------------------------------


def test_ratio_hand_check():
    df = healthy()
    r = E.ratios(df)
    # Gross margin: 1 - 666.7 / 1130.
    assert r.loc["Gross margin", "FY2026"] == pytest.approx(1 - (1130 * 0.59) / 1130)
    # DSO: Receivables / Revenue * 365 = 45 days by construction.
    assert r.loc["DSO (days)", "FY2026"] == pytest.approx(45.0)
    # ROE with average equity: 96 / ((560 + 520) / 2).
    assert r.loc["ROE", "FY2026"] == pytest.approx(96 / ((560 + 520) / 2))
    # Current ratio straight from the sheet.
    ca = float(df.loc["Current Assets", "FY2026"])
    cl = float(df.loc["Current Liabilities", "FY2026"])
    assert r.loc["Current ratio", "FY2026"] == pytest.approx(ca / cl)
    # Free cash flow = CFO - Capex.
    assert r.loc["Free cash flow", "FY2026"] == pytest.approx(
        float(df.loc["Operating Cash Flow", "FY2026"]) - float(df.loc["Capex", "FY2026"]))
    assert list(r.index) == E.RATIO_NAMES
    assert len(r.index) == 13


def test_cagr_hand_check():
    res = E.analyse(healthy())
    assert res["cagr"]["Revenue"] == pytest.approx((1130 / 800) ** (1 / 4) - 1)
    assert res["cagr"]["Net Income"] == pytest.approx((96 / 62) ** (1 / 4) - 1)
    yoy, cagr = E.trends(healthy())
    assert np.isnan(yoy.loc["Revenue", "FY2022"])
    assert yoy.loc["Revenue", "FY2026"] == pytest.approx(1130 / 1040 - 1)
    assert list(yoy.index) == E.REQUIRED


def test_altman_z_and_book_equity_hand_check():
    df = healthy()
    z = E.altman_z(df).loc["FY2026"]
    ta = 888.9  # CA 368.9 + PP&E 520
    wc = 368.9 - 140
    assert z == pytest.approx(
        1.2 * wc / ta + 1.4 * 336 / ta + 3.3 * (96 * 1.6) / ta
        + 0.6 * 560 / 328.9 + 1.0 * 1130 / ta, rel=1e-3)
    assert E.altman_zone(3.01) == "Safe"
    assert E.altman_zone(3.0) == "Grey"
    assert E.altman_zone(1.8) == "Grey"
    assert E.altman_zone(1.79) == "Distress"
    assert E.altman_zone(np.nan) == "n/a"


def test_piotroski_always_between_0_and_9():
    for df in (healthy(), troubled(), healthy().iloc[:, :2], healthy().iloc[:, :1]):
        s = E.piotroski(df)
        assert len(s) == max(0, df.shape[1] - 1)
        assert all(0 <= int(v) <= 9 for v in s)
        if len(df.columns) >= 2:
            assert df.columns[0] not in s.index  # starts in year 2
    assert len(E.PIOTROSKI_TESTS) == 9


def test_piotroski_zero_when_all_nine_fail():
    df = healthy()
    df = tweak(df, "Net Income", -10.0)
    df = tweak(df, "Operating Cash Flow", -15.0)  # CFO < NI, both negative
    df = tweak(df, "Total Debt", 400.0)           # debt/assets up
    df = tweak(df, "Current Assets", 50.0)        # current ratio down
    df = tweak(df, "Current Liabilities", 140.0)
    df = tweak(df, "Shares", 120.0)               # shares issued
    df = tweak(df, "COGS", 700.0)                 # gross margin down
    df = tweak(df, "Revenue", 500.0)              # asset turnover down
    assert int(E.piotroski(df).loc["FY2026"]) == 0


def test_dupont_matches_roe_and_beneish_runs():
    for df in (healthy(), troubled()):
        res = E.analyse(df)
        dp = res["dupont"]
        roe = res["ratios"].loc["ROE"]
        for y in df.columns:
            assert dp.loc["ROE (DuPont)", y] == pytest.approx(roe[y])
        m = res["beneish"]
        assert np.isnan(m.iloc[0])
        assert all(np.isfinite(v) for v in m.iloc[1:])
        assert set(res["beneish_signal"].iloc[1:]) <= {"Possible manipulation", "No strong signal"}
    assert E.BENEISH_NOTE.startswith("Beneish M-score uses 7 of 8")


# ---------- edge sheets and guarded division --------------------------------


def test_one_year_sheet_works():
    df = healthy().iloc[:, [4]].copy()
    res = E.analyse(df)
    assert res["ratios"].shape == (13, 1)
    assert res["piotroski"].empty
    assert np.isnan(res["cagr"]["Revenue"])
    assert np.isnan(res["cagr"]["Net Income"])
    # Prior-year rules are skipped, fixed-threshold rules still run.
    fired = {f["Rule"] for f in res["flags"]}
    assert "DSO up >15%" not in fired
    assert "Free cash flow turned negative" not in fired
    # The first year uses its ending balance for average balances.
    assert res["ratios"].loc["ROE", "FY2026"] == pytest.approx(96 / 560)


def test_two_year_sheet_works():
    df = healthy().iloc[:, [3, 4]].copy()
    res = E.analyse(df)
    assert list(res["piotroski"].index) == ["FY2026"]
    assert res["cagr"]["Revenue"] == pytest.approx(1130 / 1040 - 1)
    assert list(res["beneish"].dropna().index) == ["FY2026"]


def test_zero_and_negative_denominators_do_not_crash_or_leak_inf():
    df = healthy().copy()
    # Zero everything that can be a denominator in the last year.
    for item in ("Revenue", "COGS", "Interest Expense", "Equity", "Current Liabilities",
                 "Total Debt", "Total Liabilities", "Inventory", "Receivables"):
        df.loc[item, "FY2026"] = 0.0
    df.loc["Equity", "FY2025"] = -50.0  # prior year negative -> average could be zero-ish
    r = E.ratios(df)
    assert not np.isinf(r.to_numpy(dtype=float)).any()
    assert np.isnan(r.loc["Gross margin", "FY2026"])      # 0/0 guarded
    assert np.isnan(r.loc["Current ratio", "FY2026"])     # 0/0 guarded
    assert np.isnan(r.loc["Interest coverage", "FY2026"]) # zero interest guarded
    assert np.isnan(r.loc["DSO (days)", "FY2026"])
    assert np.isnan(r.loc["DIO (days)", "FY2026"])
    yoy, cagr = E.trends(df)
    assert not np.isinf(yoy.to_numpy(dtype=float)).any()
    assert not np.isinf(E.altman_z(df).to_numpy(dtype=float)).any()
    assert all(0 <= int(v) <= 9 for v in E.piotroski(df))
    assert not np.isinf(E.beneish_m(df).to_numpy(dtype=float)).any()
    assert not np.isinf(E.dupont(df).to_numpy(dtype=float)).any()
    flags = E.red_flags(df)  # no crash
    assert isinstance(flags, list)


def test_negative_equity_sheet_runs():
    df = healthy().copy()
    # Keep the balance sheet balanced while making equity negative.
    ta = float(df.loc["Total Assets", "FY2026"])
    df.loc["Equity", "FY2026"] = -600.0
    df.loc["Total Liabilities", "FY2026"] = ta + 600.0
    res = E.analyse(df)
    assert res["ratios"].loc["Debt/Equity", "FY2026"] < 0
    assert res["ratios"].loc["ROE", "FY2026"] < 0  # average equity is negative


# ---------- every flag threshold, both sides --------------------------------


def test_every_flag_threshold_both_sides():
    base = healthy()
    assert rules(base) == set()

    # 1. DSO: prior DSO is 46 days; threshold 1.15 * 46 = 52.9 days.
    rev = 1130.0
    dso_prior = float(E.ratios(base).loc["DSO (days)", "FY2025"])
    rec = lambda days: rev * days / 365  # noqa: E731
    no = tweak(base, "Receivables", rec(dso_prior * 1.14))
    assert "DSO up >15%" not in rules(no)
    yes = tweak(base, "Receivables", rec(dso_prior * 1.16))
    assert "DSO up >15%" in rules(yes)

    # 2. DIO: prior DIO is 60 days; threshold 1.20 * 60 = 72 days.
    dio_prior = float(E.ratios(base).loc["DIO (days)", "FY2025"])
    cogs = float(base.loc["COGS", "FY2026"])
    inv = lambda days: cogs * days / 365  # noqa: E731
    assert "DIO up >20%" not in rules(tweak(base, "Inventory", inv(dio_prior * 1.19)))
    assert "DIO up >20%" in rules(tweak(base, "Inventory", inv(dio_prior * 1.21)))

    # 3. Cash conversion at 0.8x (profit year).
    ni = float(base.loc["Net Income", "FY2026"])
    assert "Cash conversion <0.8x" not in rules(tweak(base, "Operating Cash Flow", ni * 0.81))
    assert "Cash conversion <0.8x" in rules(tweak(base, "Operating Cash Flow", ni * 0.79))
    # A loss year must not trip the rule through a negative ratio.
    loss = tweak(base, "Net Income", -10.0)
    loss = tweak(loss, "Operating Cash Flow", 20.0)
    assert "Cash conversion <0.8x" not in rules(loss)

    # 4. Current ratio around 1.0.
    ca = float(base.loc["Current Assets", "FY2026"])
    assert "Current ratio <1.0" not in rules(tweak(base, "Current Liabilities", ca / 1.01))
    assert "Current ratio <1.0" in rules(tweak(base, "Current Liabilities", ca / 0.99))

    # 5. Interest coverage around 3.0x.
    oi = float(base.loc["Operating Income", "FY2026"])
    assert "Interest coverage <3.0x" not in rules(tweak(base, "Interest Expense", oi / 3.05))
    assert "Interest coverage <3.0x" in rules(tweak(base, "Interest Expense", oi / 2.95))

    # 6. Gross margin fall around 3 points from the prior 41%.
    prior_gm = float(E.ratios(base).loc["Gross margin", "FY2025"])
    cogs_at = lambda gm: rev * (1 - gm)  # noqa: E731
    assert "Gross margin down >3 pts" not in rules(tweak(base, "COGS", cogs_at(prior_gm - 0.02)))
    assert "Gross margin down >3 pts" in rules(tweak(base, "COGS", cogs_at(prior_gm - 0.04)))

    # 7. Free cash flow turning negative.
    ocf = float(base.loc["Operating Cash Flow", "FY2026"])
    assert "Free cash flow turned negative" not in rules(tweak(base, "Capex", ocf))
    assert "Free cash flow turned negative" in rules(tweak(base, "Capex", ocf + 1))

    # 8. Receivables growth vs 1.25 x revenue growth (revenue grows 8.65%).
    rec_prior = float(base.loc["Receivables", "FY2025"])
    rev_g = 1130.0 / 1040.0 - 1
    assert "Receivables outgrowing revenue" not in rules(
        tweak(base, "Receivables", rec_prior * (1 + 1.20 * rev_g)))
    assert "Receivables outgrowing revenue" in rules(
        tweak(base, "Receivables", rec_prior * (1 + 1.30 * rev_g)))

    # 9. Altman Z around 1.8 (healthy latest Z is 3.70; RE moves it linearly).
    ta = float(base.loc["Total Assets", "FY2026"])
    z0 = float(E.altman_z(base).loc["FY2026"])
    re0 = float(base.loc["Retained Earnings", "FY2026"])
    re_for = lambda z: re0 + (z - z0) * ta / 1.4  # noqa: E731
    assert "Altman Z in distress zone" not in rules(
        tweak(base, "Retained Earnings", re_for(1.85)))
    assert "Altman Z in distress zone" in rules(
        tweak(base, "Retained Earnings", re_for(1.70)))


# ---------- Excel report ----------------------------------------------------


def test_excel_report_opens_and_matches_engine(tmp_path):
    res = E.analyse(troubled())
    data = E.report_bytes(res)
    path = tmp_path / "report.xlsx"
    path.write_bytes(data)

    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    assert wb.sheetnames == ["Statements", "Ratios", "YoY growth", "Scores", "Red flags"]
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            for cell in row:
                assert not (isinstance(cell, str) and cell.strip().lower() == "nan")
                assert not (isinstance(cell, float) and not np.isfinite(cell))

    r_back = pd.read_excel(io.BytesIO(data), sheet_name="Ratios", index_col=0)
    for name in E.RATIO_NAMES:
        for y in res["df"].columns:
            a, b = r_back.loc[name, y], res["ratios"].loc[name, y]
            assert (pd.isna(a) and pd.isna(b)) or a == pytest.approx(b)

    stmt = pd.read_excel(io.BytesIO(data), sheet_name="Statements", index_col=0)
    for item in E.REQUIRED:
        for y in res["df"].columns:
            assert float(stmt.loc[item, y]) == pytest.approx(float(res["df"].loc[item, y]))

    scores = pd.read_excel(io.BytesIO(data), sheet_name="Scores", index_col=0)
    for y in res["df"].columns:
        assert float(scores.loc["Altman Z (book equity)", y]) == pytest.approx(
            float(res["altman_z"][y]))
    for y in res["piotroski"].index:
        assert int(scores.loc["Piotroski F (0-9)", y]) == int(res["piotroski"][y])

    flags_back = pd.read_excel(io.BytesIO(data), sheet_name="Red flags")
    assert list(flags_back["Rule"]) == [f["Rule"] for f in res["flags"]]
    assert list(flags_back["Threshold"]) == [f["Threshold"] for f in res["flags"]]

    # analyse(out_xlsx=...) writes the same sheets and opens.
    out = tmp_path / "direct.xlsx"
    E.analyse(healthy(), out_xlsx=out)
    wb2 = openpyxl.load_workbook(out, data_only=True)
    assert wb2.sheetnames == wb.sheetnames


def test_excel_report_none_triggered():
    res = E.analyse(healthy())
    flags_back = pd.read_excel(io.BytesIO(E.report_bytes(res)), sheet_name="Red flags")
    assert list(flags_back["Rule"]) == ["None triggered"]


# ---------- yfinance loader (offline mock, no network) ----------------------


def mock_statements(sample: pd.DataFrame):
    cols = [pd.Timestamp(f"{y}-12-31") for y in range(2026, 2021, -1)]  # newest first
    inc = pd.DataFrame(index=[
        "Total Revenue", "Cost Of Revenue", "Operating Income", "Interest Expense", "Net Income",
    ], columns=cols, dtype=float)
    bs = pd.DataFrame(index=[
        "Cash And Cash Equivalents", "Accounts Receivable", "Inventory", "Current Assets",
        "Net PPE", "Total Assets", "Current Liabilities", "Total Debt",
        "Total Liabilities Net Minority Interest", "Stockholders Equity",
        "Retained Earnings", "Ordinary Shares Number",
    ], columns=cols, dtype=float)
    cf = pd.DataFrame(index=[
        "Depreciation And Amortization", "Operating Cash Flow", "Capital Expenditure",
    ], columns=cols, dtype=float)
    for y in yrs:
        c = pd.Timestamp(f"{y[-4:]}-12-31")
        inc.loc["Total Revenue", c] = sample.loc["Revenue", y]
        inc.loc["Cost Of Revenue", c] = sample.loc["COGS", y]
        inc.loc["Operating Income", c] = sample.loc["Operating Income", y]
        inc.loc["Interest Expense", c] = -sample.loc["Interest Expense", y]  # Yahoo sign
        inc.loc["Net Income", c] = sample.loc["Net Income", y]
        for src, dst in [
            ("Cash", "Cash And Cash Equivalents"), ("Receivables", "Accounts Receivable"),
            ("Inventory", "Inventory"), ("Current Assets", "Current Assets"),
            ("PP&E", "Net PPE"), ("Total Assets", "Total Assets"),
            ("Current Liabilities", "Current Liabilities"), ("Total Debt", "Total Debt"),
            ("Total Liabilities", "Total Liabilities Net Minority Interest"),
            ("Equity", "Stockholders Equity"), ("Retained Earnings", "Retained Earnings"),
            ("Shares", "Ordinary Shares Number"),
        ]:
            bs.loc[dst, c] = sample.loc[src, y]
        cf.loc["Depreciation And Amortization", c] = sample.loc["Depreciation", y]
        cf.loc["Operating Cash Flow", c] = sample.loc["Operating Cash Flow", y]
        cf.loc["Capital Expenditure", c] = -sample.loc["Capex", y]  # Yahoo sign
    return inc, bs, cf


def test_yf_loader_maps_mock_statements_to_sample():
    for tr in (False, True):
        sample = E.sample_statements(tr)
        out = YF.from_statements(*mock_statements(sample))
        assert out.attrs["missing"] == []
        assert list(out.columns) == yrs
        assert list(out.index) == E.REQUIRED
        pd.testing.assert_frame_equal(out, sample, check_dtype=False)
    # Capex and Interest Expense come out positive.
    out = YF.from_statements(*mock_statements(healthy()))
    assert (out.loc["Capex"] > 0).all()
    assert (out.loc["Interest Expense"] > 0).all()


def test_yf_loader_prefers_total_equity_with_minority_interest():
    sample = healthy()
    inc, bs, cf = mock_statements(sample)
    # Add minority interest: total equity now holds the balance.
    bs.loc["Total Equity Gross Minority Interest"] = bs.loc["Stockholders Equity"] + 2.0
    out = YF.from_statements(inc, bs, cf)
    assert (out.loc["Equity"] == sample.loc["Equity"] + 2.0).all()
    # Stockholders Equity alone would have broken the balance check.
    assert E.check_balance(out) == []


def test_yf_loader_missing_row_is_named():
    sample = healthy()
    inc, bs, cf = mock_statements(sample)
    bs = bs.drop(index="Inventory")
    out = YF.from_statements(inc, bs, cf)
    assert out.attrs["missing"] == ["Inventory"]
    with pytest.raises(E.StatementError, match="Inventory/FY2022 is blank"):
        E.analyse(out)


def test_yf_loader_drops_all_empty_years():
    sample = healthy()
    inc, bs, cf = mock_statements(sample)
    empty = pd.Timestamp("2021-12-31")
    for frame in (inc, bs, cf):
        frame[empty] = np.nan
    out = YF.from_statements(inc, bs, cf)
    assert "FY2021" not in out.columns
    assert list(out.columns) == yrs
