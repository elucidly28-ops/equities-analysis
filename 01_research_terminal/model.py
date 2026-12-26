"""Build an Excel financial model for one company (openpyxl, already installed).

Tabs follow the usual three-statement / DCF layout from CFI's model guide:
Read me, Assumptions, Historicals, DCF, Sensitivity, Peers, Ratios.

The DCF tab has live formulas, so a changed assumption recalculates the model.
The file also opens in Google Sheets (File > Import).
"""

from __future__ import annotations

import io

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

import terminal as T

BLUE = "1A4F8A"
LIGHT = "DCE6F1"
GREY = "F2F2F2"
MONEY = "#,##0;(#,##0)"
MONEY2 = "#,##0.00;(#,##0.00)"
PCT = "0.0%;(0.0%)"
MULT = '0.0"x"'

THIN = Side(style="thin", color="C9D1D9")
BOX = Border(bottom=THIN)


def _ok(v):
    if v is None or isinstance(v, str):
        return False
    try:
        return bool(np.isfinite(v))
    except (TypeError, ValueError):
        return False


def _title(ws, text, sub: str = ""):
    ws["A1"] = text
    ws["A1"].font = Font(bold=True, size=14, color=BLUE)
    if sub:
        ws["A2"] = sub
        ws["A2"].font = Font(size=9, italic=True, color="555555")


def _head(ws, row: int, values, widths=None):
    for i, v in enumerate(values, start=1):
        c = ws.cell(row=row, column=i, value=v)
        c.font = Font(bold=True, size=10, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=BLUE)
        c.alignment = Alignment(horizontal="center" if i > 1 else "left")
    if widths:
        for i, w in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = w


def _write(ws, row, label, values, fmt=MONEY, bold=False):
    c = ws.cell(row=row, column=1, value=label)
    c.font = Font(bold=bold, size=10)
    for i, v in enumerate(values, start=2):
        cell = ws.cell(row=row, column=i)
        if isinstance(v, str) and v.startswith("="):
            cell.value = v
        elif v == "":
            cell.value = None
        elif _ok(v):
            cell.value = float(v)
        else:
            cell.value = "n/a"
            cell.alignment = Alignment(horizontal="right")
        if not isinstance(cell.value, str):
            cell.number_format = fmt
        cell.font = Font(bold=bold, size=10)


def _panel(ws, row, label):
    c = ws.cell(row=row, column=1, value=label)
    c.font = Font(bold=True, size=11, color=BLUE)
    c.fill = PatternFill("solid", fgColor=LIGHT)
    ws.cell(row=row, column=2).fill = PatternFill("solid", fgColor=LIGHT)


def build_model_xlsx(c: dict, a: dict, assumptions: dict) -> bytes:
    """Return the workbook as bytes. assumptions: rf, erp, g_term, tax, cost_debt."""
    rf = assumptions["rf"]
    erp = assumptions["erp"]
    g_term = assumptions["g_term"]
    tax = assumptions["tax"]
    cost_debt = assumptions["cost_debt"]
    growth_path = a.get("growth_path") or [0.08, 0.07, 0.06, 0.05, 0.04]
    g1, fade = growth_path[0], (growth_path[0] - growth_path[1]) if len(growth_path) > 1 else 0.01
    d = a.get("dcf")
    hist = c.get("history") or {}
    years = hist.get("years") or []

    wb = Workbook()

    # ---------------- Read me ----------------
    ws = wb.active
    ws.title = "Read me"
    _title(ws, f"{c['name']} ({c['ticker']}): financial model")
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 100
    rows = [
        ("Company", c["name"]),
        ("Ticker", c["ticker"]),
        ("Exchange", c.get("exchange", "")),
        ("Sector", c.get("sector", "")),
        ("Industry", c.get("industry", "")),
        ("Price", f"{c['price']:,.2f} {c['currency']}"),
        ("Built", f"{pd.Timestamp.today():%Y-%m-%d %H:%M}"),
        ("Model type", "DCF valuation model with a short historical three-statement view"),
        ("Data source", c.get("source", "")),
        ("", ""),
        ("How to use", "Change the yellow cells on the Assumptions tab. DCF, Sensitivity, Ratios and the target row on Peers recalculate."),
        ("Historicals", "Up to four fiscal years from Yahoo Finance. Blank cells mean the data was missing."),
        ("Sensitivity", "Live grid with formulas. Change the WACC or growth cells, or the Assumptions tab."),
        ("Peers", "The first row is the target company and links to the Assumptions tab. Peer rows are values from the app."),
        ("Google Sheets", "Upload this file to Google Drive and open it with Google Sheets, or File > Import."),
        ("Disclaimer", "Educational project, not investment advice."),
    ]
    for i, (k, v) in enumerate(rows, start=4):
        ws.cell(row=i, column=1, value=k).font = Font(bold=True, size=10)
        ws.cell(row=i, column=2, value=v).alignment = Alignment(wrap_text=True, vertical="top")

    note = ws.cell(row=3, column=1, value="What this model is")
    note.font = Font(bold=True, size=11, color=BLUE)

    # ---------------- Assumptions ----------------
    wa = wb.create_sheet("Assumptions")
    _title(wa, "Assumptions and market inputs", "Yellow cells are inputs. Everything else is a formula.")
    wa.column_dimensions["A"].width = 34
    for col in "BCDEF":
        wa.column_dimensions[col].width = 20

    _head(wa, 4, ["Input", "Value"], [34, 22])
    inputs = [
        ("Share price", c["price"], MONEY2),
        ("Shares outstanding", c["shares"], MONEY),
        ("Total debt", c["debt"], MONEY),
        ("Cash and equivalents", c["cash"], MONEY),
        ("Beta", c["beta"], "0.00"),
        ("Risk-free rate", rf, PCT),
        ("Equity risk premium", erp, PCT),
        ("Pre-tax cost of debt", cost_debt, PCT),
        ("Tax rate", tax, PCT),
        ("Year-1 free cash flow growth", g1, PCT),
        ("Growth fade per year", fade, PCT),
        ("Terminal growth", g_term, PCT),
        ("Usual-year free cash flow", c.get("fcf0"), MONEY),
    ]
    for i, (label, value, fmt) in enumerate(inputs, start=5):
        wa.cell(row=i, column=1, value=label).font = Font(size=10)
        cell = wa.cell(row=i, column=2, value=float(value) if _ok(value) else 0.0)
        cell.number_format = fmt
        cell.fill = PatternFill("solid", fgColor="FFF2CC")
        cell.font = Font(size=10)

    # named rows: 5 price, 6 shares, 7 debt, 8 cash, 9 beta, 10 rf, 11 erp,
    # 12 cost of debt, 13 tax, 14 g1, 15 fade, 16 terminal growth, 17 base FCF
    _panel(wa, 19, "Calculated")
    calc = [
        ("Market cap", "=B5*B6", MONEY),
        ("Net debt", "=B7-B8", MONEY),
        ("Cost of equity (CAPM)", "=IFERROR(B10+B9*B11,\"n/a\")", PCT),
        ("WACC", "=IF((B20+B7)<=0,\"n/a\",(B20/(B20+B7))*B22+(B7/(B20+B7))*B12*(1-B13))", PCT),
    ]
    for i, (label, formula, fmt) in enumerate(calc, start=20):
        wa.cell(row=i, column=1, value=label).font = Font(size=10, bold=True)
        cell = wa.cell(row=i, column=2, value=formula)
        cell.number_format = fmt
        cell.font = Font(size=10, bold=True)

    _panel(wa, 25, "Growth path used by the DCF")
    for i in range(5):
        wa.cell(row=26, column=2 + i, value=f"Year {i + 1}").font = Font(bold=True, size=10)
        wa.cell(row=27, column=2 + i, value=f"=MAX($B$14-$B$15*{i},0)").number_format = PCT
    wa.cell(row=26, column=1, value="Growth").font = Font(size=10)

    _panel(wa, 29, "Latest reported figures (inputs for Ratios and Peers)")
    reported = [
        ("Revenue", c.get("revenue"), MONEY),
        ("EBITDA", c.get("ebitda"), MONEY),
        ("Net income", c.get("net_income"), MONEY),
        ("Shareholders' equity", c.get("equity"), MONEY),
    ]
    for i, (label, value, fmt) in enumerate(reported, start=30):
        wa.cell(row=i, column=1, value=label).font = Font(size=10)
        cell = wa.cell(row=i, column=2, value=float(value) if _ok(value) else 0.0)
        cell.number_format = fmt
        cell.fill = PatternFill("solid", fgColor="FFF2CC")
        cell.font = Font(size=10)

    wa.freeze_panes = "B5"

    # ---------------- Historicals ----------------
    wh = wb.create_sheet("Historicals")
    _title(wh, "Historical results (latest fiscal years)", f"All figures in {c['currency']}")
    labels = ["FY" + str(y) for y in years] if years else ["Latest"]
    _head(wh, 4, ["Metric"] + labels, [30] + [20] * max(len(labels), 1))

    def hist_row(row, label, key, fmt=MONEY):
        values = hist.get(key) or []
        values = values[-len(labels):] if len(values) >= len(labels) else values
        _write(wh, row, label, values, fmt)

    hist_row(5, "Revenue", "revenue")
    hist_row(6, "EBITDA", "ebitda")
    hist_row(7, "Net income", "net_income")
    hist_row(8, "Free cash flow", "fcf")
    hist_row(9, "Total debt", "debt")
    hist_row(10, "Cash and equivalents", "cash")
    hist_row(11, "Shareholders' equity", "equity")

    _panel(wh, 13, "Ratios")
    n = len(labels)
    if n >= 2:
        _write(
            wh, 14, "Revenue growth",
            [""] + [
                f"=IFERROR({get_column_letter(3 + i)}5/{get_column_letter(2 + i)}5-1,\"n/a\")"
                for i in range(n - 1)
            ],
            PCT,
        )
    for row, label, num in ((15, "EBITDA margin", 6), (16, "Net margin", 7), (17, "FCF margin", 8)):
        _write(wh, row, label,
               [f"=IFERROR({get_column_letter(2 + i)}{num}/{get_column_letter(2 + i)}5,\"n/a\")" for i in range(n)], PCT)

    # ---------------- DCF ----------------
    wd = wb.create_sheet("DCF")
    _title(wd, "Discounted cash flow", f"All figures in {c['currency']}. Formulas link to Assumptions.")
    wd.column_dimensions["A"].width = 34
    for col in "BCDEFG":
        wd.column_dimensions[col].width = 22
    _head(wd, 4, ["", "Year 0", "Year 1", "Year 2", "Year 3", "Year 4", "Year 5"], [34] + [22] * 6)

    wd.cell(row=5, column=1, value="Growth").font = Font(size=10)
    for i in range(5):
        cell = wd.cell(row=5, column=3 + i, value=f"=Assumptions!{get_column_letter(2 + i)}27")
        cell.number_format = PCT

    wd.cell(row=6, column=1, value="Free cash flow").font = Font(size=10, bold=True)
    base = wd.cell(row=6, column=2, value="=IF(Assumptions!B17>0,Assumptions!B17,\"n/a\")")
    base.number_format = MONEY
    for i in range(5):
        prev = get_column_letter(2 + i)
        cur = get_column_letter(3 + i)
        cell = wd.cell(row=6, column=3 + i, value=f"=IFERROR({prev}6*(1+{cur}5),\"n/a\")")
        cell.number_format = MONEY

    wd.cell(row=7, column=1, value="Discount factor").font = Font(size=10)
    wd.cell(row=7, column=2, value=1).number_format = "0.000"
    for i in range(5):
        cell = wd.cell(row=7, column=3 + i, value=f"=IFERROR(1/(1+Assumptions!$B$23)^{i + 1},\"n/a\")")
        cell.number_format = "0.000"

    wd.cell(row=8, column=1, value="Present value of FCF").font = Font(size=10)
    for i in range(5):
        col = get_column_letter(3 + i)
        cell = wd.cell(row=8, column=3 + i, value=f"=IFERROR({col}6*{col}7,\"n/a\")")
        cell.number_format = MONEY

    _panel(wd, 10, "Valuation")
    items = [
        ("Sum of present values", "=IFERROR(SUM(C8:G8),\"n/a\")", MONEY),
        (
            "Terminal value",
            "=IF(Assumptions!B23<=Assumptions!B16,\"n/a\",IFERROR(G6*(1+Assumptions!B16)/(Assumptions!B23-Assumptions!B16),\"n/a\"))",
            MONEY,
        ),
        ("Present value of terminal value", "=IFERROR(B12*G7,\"n/a\")", MONEY),
        ("Enterprise value", "=IFERROR(B11+B13,\"n/a\")", MONEY),
        ("Less: net debt", "=IFERROR(Assumptions!B21,\"n/a\")", MONEY),
        ("Equity value", "=IFERROR(B14-B15,\"n/a\")", MONEY),
        ("Shares outstanding", "=IFERROR(Assumptions!B6,\"n/a\")", MONEY),
        ("Value per share", "=IFERROR(B16/B17,\"n/a\")", MONEY2),
        ("Current share price", "=IFERROR(Assumptions!B5,\"n/a\")", MONEY2),
        ("Upside / (downside)", "=IFERROR(B18/B19-1,\"n/a\")", PCT),
        ("Terminal value share of EV", "=IFERROR(B13/B14,\"n/a\")", PCT),
    ]
    for i, (label, formula, fmt) in enumerate(items, start=11):
        wd.cell(row=i, column=1, value=label).font = Font(
            size=10, bold=label in ("Value per share", "Enterprise value")
        )
        cell = wd.cell(row=i, column=2, value=formula)
        cell.number_format = fmt
        cell.font = Font(size=10, bold=label in ("Value per share", "Enterprise value"))

    # ---------------- Sensitivity ----------------
    ws2 = wb.create_sheet("Sensitivity")
    _title(
        ws2,
        "Value per share: WACC against terminal growth",
        "Live formulas from the DCF tab. WACC values are in column A; growth values are in the header row.",
    )
    ws2.column_dimensions["A"].width = 20
    for col in "BCD":
        ws2.column_dimensions[col].width = 16
    sens = a.get("sens")
    if sens is not None and len(sens):
        waccs = [float(str(idx).rstrip("%")) / 100 for idx in sens.index]
        growths = [float(str(col).rstrip("%")) / 100 for col in sens.columns]
        ws2.cell(row=4, column=1, value="WACC \\ growth").font = Font(bold=True, size=10)
        for j, gv in enumerate(growths, start=2):
            cell = ws2.cell(row=4, column=j, value=gv)
            cell.number_format = PCT
            cell.font = Font(bold=True, size=10)
        for i, wv in enumerate(waccs, start=5):
            cell = ws2.cell(row=i, column=1, value=wv)
            cell.number_format = PCT
            cell.font = Font(bold=True, size=10)
            for j, _gv in enumerate(growths, start=2):
                col = get_column_letter(j)
                formula = (
                    f'=IF($A{i}<={col}$4,"n/a",IFERROR((NPV($A{i},DCF!$C$6:$G$6)'
                    f'+DCF!$G$6*(1+{col}$4)/($A{i}-{col}$4)/(1+$A{i})^5'
                    f'-DCF!$B$15)/DCF!$B$17,"n/a"))'
                )
                cell = ws2.cell(row=i, column=j, value=formula)
                cell.number_format = MONEY2
        ws2.cell(row=5 + len(waccs) + 1, column=1,
                 value="Formulas: NPV of DCF cash flows plus the terminal value, less net debt, divided by shares.").font = Font(size=9, italic=True, color="555555")
    else:
        ws2.cell(row=4, column=1,
                 value="No DCF grid for this company (free cash flow is missing or not positive).").font = Font(size=10, italic=True)

    # ---------------- Peers ----------------
    wp = wb.create_sheet("Peers")
    _title(wp, "Peer comparison", f"Market values in {c['currency']}")
    comp = a.get("peer_table")
    if comp is not None and len(comp):
        _head(wp, 4, ["Ticker", "Market cap", "Revenue", "EBITDA", "EBITDA margin", "P/E", "EV/EBITDA", "EV/Sales"],
              [12, 20, 18, 18, 14, 10, 12, 10])
        target = str(c.get("ticker", ""))
        for i, (tk, r) in enumerate(comp.iterrows(), start=5):
            is_target = str(tk) == target
            wp.cell(row=i, column=1, value=str(tk)).font = Font(bold=True, size=10)
            if is_target:
                formulas = (
                    "=Assumptions!B20",
                    "=Assumptions!B30",
                    "=Assumptions!B31",
                    f'=IFERROR(D{i}/C{i},"n/a")',
                    f'=IFERROR(B{i}/Assumptions!B32,"n/a")',
                    f'=IFERROR((B{i}+Assumptions!B7-Assumptions!B8)/D{i},"n/a")',
                    f'=IFERROR((B{i}+Assumptions!B7-Assumptions!B8)/C{i},"n/a")',
                )
            else:
                formulas = None
            for j, (key, fmt) in enumerate(
                (("mkt_cap", MONEY), ("revenue", MONEY), ("ebitda", MONEY), ("margin", PCT),
                 ("pe", MULT), ("ev_ebitda", MULT), ("ev_sales", MULT)),
                start=2,
            ):
                if formulas is not None:
                    value = formulas[j - 2]
                else:
                    value = float(r[key]) if _ok(r[key]) else "n/a"
                cell = wp.cell(row=i, column=j, value=value)
                cell.number_format = fmt
                cell.font = Font(size=10, bold=is_target)
        wp.freeze_panes = "B5"
        wp.cell(row=6 + len(comp), column=1,
                value=f"The first row ({target}) links to the Assumptions tab. Peer rows are values from the app, not live links.").font = Font(size=9, italic=True, color="555555")

    # ---------------- Ratios ----------------
    wr = wb.create_sheet("Ratios")
    _title(wr, "Key ratios at the current price", "Live formulas linked to the Assumptions tab.")
    _head(wr, 4, ["Ratio", "Value"], [28, 24])
    ratios = a.get("ratios") or {}
    ratio_formulas = {
        "Market cap": "=Assumptions!B20",
        "Enterprise value": "=IFERROR(Assumptions!B20+Assumptions!B7-Assumptions!B8,\"n/a\")",
        "P/E": "=IFERROR(Assumptions!B20/Assumptions!B32,\"n/a\")",
        "EV/EBITDA": "=IFERROR((Assumptions!B20+Assumptions!B7-Assumptions!B8)/Assumptions!B31,\"n/a\")",
        "EV/Sales": "=IFERROR((Assumptions!B20+Assumptions!B7-Assumptions!B8)/Assumptions!B30,\"n/a\")",
        "EBITDA margin": "=IFERROR(Assumptions!B31/Assumptions!B30,\"n/a\")",
        "Net margin": "=IFERROR(Assumptions!B32/Assumptions!B30,\"n/a\")",
        "ROE": "=IFERROR(Assumptions!B32/Assumptions!B33,\"n/a\")",
        "Net debt/EBITDA": "=IFERROR((Assumptions!B7-Assumptions!B8)/Assumptions!B31,\"n/a\")",
    }
    row = 5
    for key, value in ratios.items():
        wr.cell(row=row, column=1, value=key).font = Font(size=10)
        cell = wr.cell(row=row, column=2)
        if key in ratio_formulas:
            cell.value = ratio_formulas[key]
        else:
            cell.value = float(value) if _ok(value) else "n/a"
        if not isinstance(cell.value, str) or cell.value.startswith("="):
            cell.number_format = PCT if key in ("EBITDA margin", "Net margin", "ROE") else (
                MONEY2 if key in ("Market cap", "Enterprise value") else "0.0"
            )
        row += 1

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
