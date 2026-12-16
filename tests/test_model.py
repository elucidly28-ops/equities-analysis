"""Tests for the Excel model export (model.py)."""

from io import BytesIO

from openpyxl import load_workbook

import model as M
import terminal as T


def _book():
    c = T.synthetic_company()
    peers = T.synthetic_peers()
    a = T.analyse(c, peers)
    a["peer_table"] = T.peer_comparison(c, peers)
    assumptions = {
        "rf": T.RF,
        "erp": T.ERP,
        "g_term": T.G_TERM,
        "tax": T.TAX,
        "cost_debt": T.COST_DEBT,
    }
    data = M.build_model_xlsx(c, a, assumptions)
    return load_workbook(BytesIO(data)), c, a


def test_dcf_columns_are_wide_enough_for_large_numbers():
    wb, _, _ = _book()
    wd = wb["DCF"]
    for col in "ABCDEFG":
        assert wd.column_dimensions[col].width >= 20
    wa = wb["Assumptions"]
    assert wa.column_dimensions["B"].width >= 20
    wh = wb["Historicals"]
    for col in "BCDE":
        assert wh.column_dimensions[col].width >= 20


def test_dcf_is_linked_formulas_to_assumptions():
    wb, _, _ = _book()
    wd = wb["DCF"]
    assert wd["B6"].value == '=IF(Assumptions!B17>0,Assumptions!B17,"n/a")'
    assert wd["C6"].value == '=IFERROR(B6*(1+C5),"n/a")'
    assert wd["C7"].value == '=IFERROR(1/(1+Assumptions!$B$23)^1,"n/a")'
    assert wd["G7"].value == '=IFERROR(1/(1+Assumptions!$B$23)^5,"n/a")'
    assert wd["B11"].value == '=IFERROR(SUM(C8:G8),"n/a")'
    assert "Assumptions!B16" in wd["B12"].value and "Assumptions!B23" in wd["B12"].value
    assert wd["B13"].value == '=IFERROR(B12*G7,"n/a")'
    assert wd["B14"].value == '=IFERROR(B11+B13,"n/a")'
    assert wd["B15"].value == '=IFERROR(Assumptions!B21,"n/a")'
    assert wd["B18"].value == '=IFERROR(B16/B17,"n/a")'
    assert wd["B20"].value == '=IFERROR(B18/B19-1,"n/a")'
    wa = wb["Assumptions"]
    assert wa["B23"].value.startswith("=IF((B20+B7)<=0")


def test_sensitivity_grid_is_live_formulas():
    wb, _, _ = _book()
    ws = wb["Sensitivity"]
    assert isinstance(ws["A5"].value, float)
    assert isinstance(ws["B4"].value, float)
    formula = ws["B5"].value
    assert formula.startswith("=IF($A5<=B$4")
    assert "NPV($A5,DCF!$C$6:$G$6)" in formula
    assert "DCF!$B$15" in formula and "DCF!$B$17" in formula
    assert ws["D7"].value.startswith("=IF($A7<=D$4")


def test_ratios_and_target_peer_row_are_linked_to_assumptions():
    wb, c, _ = _book()
    wr = wb["Ratios"]
    rows = {wr.cell(row=r, column=1).value: wr.cell(row=r, column=2).value for r in range(5, 14)}
    assert rows["Market cap"] == "=Assumptions!B20"
    assert rows["P/E"] == '=IFERROR(Assumptions!B20/Assumptions!B32,"n/a")'
    assert rows["ROE"] == '=IFERROR(Assumptions!B32/Assumptions!B33,"n/a")'
    wp = wb["Peers"]
    assert wp["A5"].value == c["ticker"]
    assert wp["B5"].value == "=Assumptions!B20"
    assert wp["C5"].value == "=Assumptions!B30"
    assert wp["D5"].value == "=Assumptions!B31"
    assert wp["E5"].value == '=IFERROR(D5/C5,"n/a")'
    assert not str(wp["B6"].value).startswith("=")


def test_model_still_builds_without_a_dcf():
    c = T.synthetic_company()
    c["fcf0"] = -1.0
    a = T.analyse(c, None)
    data = M.build_model_xlsx(
        c, a,
        {"rf": T.RF, "erp": T.ERP, "g_term": T.G_TERM, "tax": T.TAX, "cost_debt": T.COST_DEBT},
    )
    wb = load_workbook(BytesIO(data))
    assert wb["Sensitivity"]["A4"].value.startswith("No DCF grid")
    assert wb["DCF"]["B6"].value.startswith("=IF(Assumptions!B17>0")
    assert wb["Ratios"]["B5"].value == "=Assumptions!B20"
