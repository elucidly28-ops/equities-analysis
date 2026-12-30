"""Tests for the Lightweight Charts HTML helper."""

from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "01_research_terminal"))

import lw_charts as LWC  # noqa: E402


def test_empty_data_returns_valid_html():
    html = LWC.chart_html([], dark=True, height=300, title="Empty")
    assert html.startswith("<!doctype html>")
    assert html.endswith("</html>")
    assert LWC.NO_DATA_MSG in html
    assert 'data-empty="1"' in html


def test_one_point_returns_valid_html():
    html = LWC.chart_html(
        [{"type": "line", "name": "Price", "data": [{"time": "2024-01-01", "value": 1.0}]}],
        dark=False,
        height=320,
    )
    assert html.startswith("<!doctype html>")
    assert html.endswith("</html>")
    assert LWC.CDN_PRIMARY in html
    assert '"value":1.0' in html
    assert LWC.NO_DATA_MSG not in html


def test_thousand_points_returns_valid_html():
    import datetime as dt

    pts = []
    d0 = dt.date(2020, 1, 1)
    for i in range(1000):
        pts.append({"time": (d0 + dt.timedelta(days=i)).isoformat(), "value": float(i)})
    html = LWC.chart_html(
        [{"type": "line", "name": "Price", "data": pts}],
        dark=True,
        height=420,
    )
    assert html.startswith("<!doctype html>")
    assert html.endswith("</html>")
    assert html.count('"value"') == 1000


def test_bad_and_missing_values_are_dropped():
    html = LWC.chart_html(
        [{"type": "line", "name": "Price", "data": [
            {"time": "2024-01-01", "value": float("nan")},
            {"time": "not-a-date", "value": 5.0},
            {"time": "2024-01-02", "value": "x"},
            {"time": "2024-01-03", "value": 7.0},
        ]}],
        dark=False,
    )
    assert "2024-01-03" in html
    assert "2024-01-01" not in html
    assert html.count('"value"') == 1


def test_all_bad_values_show_clear_message():
    html = LWC.chart_html(
        [{"type": "line", "name": "Price", "data": [
            {"time": "2024-01-01", "value": float("nan")},
            {"time": "bad", "value": 1.0},
        ]}],
        dark=True,
    )
    assert LWC.NO_DATA_MSG in html
    assert 'data-empty="1"' in html


def test_failed_cdn_load_has_clear_message_and_fallback():
    html = LWC.chart_html(
        [{"type": "line", "name": "Price", "data": [{"time": "2024-01-01", "value": 1.0}]}],
        dark=True,
    )
    assert LWC.LOAD_ERROR_MSG in html
    assert LWC.CDN_FALLBACK in html
    assert "onerror" in html
    assert "fallback()" in html


def test_empty_series_list_returns_clear_message():
    html = LWC.chart_html(None, dark=False)
    assert LWC.NO_DATA_MSG in html


def test_embed_calls_components_html(monkeypatch):
    import streamlit.components.v1 as components

    seen = {}

    def fake_html(html_text, height=0, scrolling=False):
        seen["html"] = html_text
        seen["height"] = height
        seen["scrolling"] = scrolling

    monkeypatch.setattr(components, "html", fake_html)
    LWC.embed("<html></html>", 123)
    assert seen["height"] == 123
    assert seen["scrolling"] is False
    assert seen["html"] == "<html></html>"


def test_price_chart_html_handles_missing_company():
    html = LWC.price_chart_html({}, dark=True)
    # No price data -> clear message, not a crash.
    assert LWC.NO_DATA_MSG in html or "No price data" in html


def test_candlestick_data_normalizes_ohlc():
    html = LWC.chart_html(
        [{"type": "candlestick", "name": "C", "data": [
            {"time": "2024-01-01", "open": 10, "high": 5, "low": 20, "close": 12},
        ]}],
        dark=False,
    )
    # high/low are normalized so high >= low.
    assert '"high":20' in html or '"high": 20' in html
    assert '"low":5' in html or '"low": 5' in html


def test_dark_palette_matches_app_surface():
    p = LWC.palette(True)
    # Chart surface follows the app's dark surface, not a grey box.
    assert p["bg"] == "#0e1117"
    assert p["grid"] == "rgba(230,237,243,0.08)"
    assert "93, 95, 99" not in p["fill_up"]
    assert p["fill_up"].startswith("rgba(63,185,111")


def test_price_chart_uses_one_legend_and_turns_library_legend_off():
    import numpy as np
    import pandas as pd

    idx = pd.bdate_range("2024-01-01", periods=60)
    c = {"hist": pd.Series(np.linspace(100, 160, 60), index=idx),
         "price": 160.0, "currency": "USD", "name": "Test Co", "ticker": "TST"}
    html = LWC.price_chart_html(c, dark=True)
    # The axis unit is no longer drawn into the custom legend.
    assert "Price (USD)" not in html
    # The library's own legend/logo is turned off.
    assert "attributionLogo: false" in html


def test_reset_chip_does_not_cover_price_axis():
    src = open("01_research_terminal/lw_charts.py", encoding="utf-8").read()
    # Reset chip sits in the top-left corner, clear of the right-hand price axis.
    assert "top:8px;left:8px" in src
    assert "left:70px" in src
    assert "scaleMargins: { top: 0.30, bottom: 0.12 }" in src


def test_price_axis_labels_have_room_at_top_and_bottom():
    src = open("01_research_terminal/lw_charts.py", encoding="utf-8").read()
    assert "scaleMargins: { top: 0.30, bottom: 0.12 }" in src


def test_time_axis_shows_full_range_and_month_labels():
    src = open("01_research_terminal/lw_charts.py", encoding="utf-8").read()
    assert "function fit(){ chart.timeScale().fitContent(); placeLabels(); }" in src
    assert "setVisibleLogicalRange" not in src
    assert "fixLeftEdge: true" in src
    assert "rightOffset: cfg.right_offset !== undefined ? cfg.right_offset : 2" in src
    assert "tickMarkFormatter = function(time, tickMarkType)" in src
    assert "month: 'short'" in src


def test_min_bar_spacing_allows_full_zoom_out():
    src = open("01_research_terminal/lw_charts.py", encoding="utf-8").read()
    # A 0.5 px floor stopped the wheel from zooming out far enough to fit
    # a long history (thousands of bars) on screen. Lower it so Max can
    # show every bar.
    assert "minBarSpacing: 0.01" in src
