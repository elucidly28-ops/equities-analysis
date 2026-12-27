"""Regression tests for PDF dollar signs and Yahoo's 'Infinity' text."""
from __future__ import annotations

import terminal as T
import thesis as TH
from report import Doc


def test_pdf_report_keeps_dollar_signs_as_text():
    # CTRE's news headline had two dollar amounts; matplotlib read them as
    # mathtext and the Tear sheet PDF failed with ParseException.
    doc = Doc()
    doc.title("CareTrust REIT (CTRE)")
    doc.text("- Can You Retire on $500,000? At 6.5% It Pays $2,708 a Month.")
    doc.table(["Item", "Value"], [["Cost", "$1,234.56"], ["Note", "$50 to $100"]], [20, 40])
    data = doc.finish()
    assert data[:5] == b"%PDF-"
    assert len(data) > 1000


def test_finite_helper_turns_infinity_text_into_none():
    assert T._f("Infinity") is None
    assert T._f("-Infinity") is None
    assert T._f("nan") is None
    assert T._f("12.5") == 12.5
    assert TH._finite("Infinity") is None
    assert TH._finite("") is None


def test_thesis_handles_infinity_pe_strings_from_yahoo():
    # CTSO's Yahoo info returned the text "Infinity" for forward P/E.
    c = T.synthetic_company()
    c["pe_forward"] = "Infinity"
    c["pe_trailing"] = "Infinity"
    a = T.analyse(c, None)
    case = TH.build_thesis(c, a, [], ctx={})
    assert case["value"]["forward"] is None
    # Trailing falls back to the computed P/E ratio, not the text "Infinity".
    assert case["value"]["trailing"] is not None
    assert isinstance(case["value"]["trailing"], float)
    assert isinstance(case["score"], int)
    assert case["stance"] in ("Long", "Neutral", "Avoid", "Short")


def test_value_summary_handles_text_numbers():
    out = TH._value_summary(
        {"pe_forward": "Infinity", "pe_trailing": "Infinity"},
        {"ratios": {}},
        None,
    )
    assert out["forward"] is None
    assert out["trailing"] is None
