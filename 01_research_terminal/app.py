"""Equity Research Terminal: local Streamlit website for Project 1.

Run: streamlit run 01_research_terminal/app.py

You can type a company name ("Apple") or a ticker ("AAPL").
"""

from __future__ import annotations

import html
import os
import sys
import time
import uuid

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_ENGINE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "02_statement_engine")
if _ENGINE_DIR not in sys.path:
    sys.path.insert(0, _ENGINE_DIR)

# Streamlit Cloud can keep a stale __pycache__ for engine.py, so drop it before
# importing to force a fresh compile from the source file.
import shutil as _shutil
_pycache = os.path.join(_ENGINE_DIR, "__pycache__")
if os.path.isdir(_pycache):
    _shutil.rmtree(_pycache, ignore_errors=True)

import engine as SE  # noqa: E402
import importlib as _importlib
SE = _importlib.reload(SE)  # drop any stale cached module
import yf_loader as YF  # noqa: E402
import ai_limits as LIM  # noqa: E402
import congress as CG  # noqa: E402
import crypto_product as CP  # noqa: E402
import kraken_price as KP  # noqa: E402
import ai_note as AI  # noqa: E402
import model as MOD  # noqa: E402
import report as R  # noqa: E402
import terminal as T  # noqa: E402
import lw_charts as LWC  # noqa: E402
import backtest as BT  # noqa: E402
import companies as CO  # noqa: E402
import rankings as RK  # noqa: E402
import thesis as TH  # noqa: E402

AI.load_dotenv()

try:
    st.set_page_config(page_title="Equity Research Terminal", layout="wide", page_icon="📈")
except Exception:
    pass

PLOT_CONFIG = {"displayModeBar": False, "displaylogo": False}


# ---------- theme ----------------------------------------------------------


# Cards follow whatever theme Streamlit itself is using. The dark toggle below
# only overrides the page colours, so it works with the built-in theme too.
BASE_CSS = r"""<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<style>
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
  background-color: #FFFFFF !important; color: #253247 !important;
  font-family: Inter, -apple-system, "Segoe UI", "Helvetica Neue", Arial, sans-serif;
  font-variant-numeric: tabular-nums;
}
[data-testid="stMainBlockContainer"] { max-width: 1200px; margin-left: auto; margin-right: auto; padding-top: 1.4rem !important; }
[data-testid="stMetric"] { padding: 12px 14px !important; min-height: 99px; }
@media (max-width: 1150px) { [data-testid="stColumn"]:has(.st-key-brand),
    [data-testid="stMetricDelta"] ~ * { display: none !important; } }
[data-testid="stHeader"] { background-color: transparent !important; }
[data-testid="stSidebar"] { background-color: #F5EDE4 !important; border-right: 1px solid #E7DED2 !important; }
[data-testid="stSidebar"] > div { background-color: #F5EDE4 !important; }
[data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 {
  font-family: Inter, -apple-system, "Segoe UI", "Helvetica Neue", Arial, sans-serif;
  font-size: 18px; font-weight: 600; color: #253247 !important; letter-spacing: normal; margin-top: 10px;
}
h1, h2, h3, h4, [data-testid="stAppViewContainer"] h1, [data-testid="stAppViewContainer"] h2, [data-testid="stAppViewContainer"] h3, [data-testid="stAppViewContainer"] h4 { font-family: Inter, -apple-system, "Segoe UI", "Helvetica Neue", Arial, sans-serif !important; color: #253247 !important; letter-spacing: normal; }
h1 { font-size: 36px !important; font-weight: 600 !important; }
h2 { font-size: 23px !important; font-weight: 600 !important; }
h3 { font-size: 18px !important; font-weight: 600 !important; }
p, li { color: #253247; font-size: 14.5px; line-height: 1.6; }
/* Streamlit sets its own font on many widgets. One font for the whole site:
   every element inherits Inter, lengths of 1rem or more track the 14.5px
   body size, and transform/opacity motion stays paint-only. */
*, *::before, *::after { font-family: Inter, -apple-system, "Segoe UI", "Helvetica Neue", Arial, sans-serif !important; }
/* Icon fonts must keep their own font. Streamlit draws icons as text in a
   special icon font. The Inter rule above broke them, so they showed words
   like "double_arrow_right". Restore the icon fonts here. */
[data-testid="stIconMaterial"], .material-symbols-rounded, .material-symbols-outlined, .material-symbols-sharp, [data-testid="stSidebarCollapsedControl"] *, [data-testid="collapsedControl"] * { font-family: "Material Symbols Rounded", "Material Symbols Outlined", "Material Symbols Sharp" !important; font-weight: normal !important; font-style: normal !important; }
html { font-size: 14.5px !important; }
.stTabs [data-testid="stTab"] { padding: 0 10px !important; height: 38px !important; }
.stTabs [data-testid="stTab"] p { font-size: 14px !important; white-space: nowrap !important; }
[data-testid="stTabs"] [role="tablist"] { flex-wrap: nowrap !important; overflow-x: auto !important; }
stTextInput, .stTextInput, textarea, input, select, button { font-family: Inter, -apple-system, "Segoe UI", "Helvetica Neue", Arial, sans-serif !important; }
[data-testid="stExpander"] summary { font-size: 14.5px !important; font-weight: 500 !important; }
[data-testid="stCaptionContainer"], .stCaption, small { color: #5E6877 !important; font-size: 12px; }
a { color: #1F63AD; text-decoration: none; }
a { transition: color 180ms ease-out, opacity 180ms ease-out; }
a:hover, a:focus { text-decoration: underline; }
.brandbar { display: flex; align-items: center; justify-content: space-between; min-height: 48px; padding: 0 4px; margin-bottom: 14px; border-bottom: 1px solid #E3E6EA; font-family: Inter, -apple-system, "Segoe UI", "Helvetica Neue", Arial, sans-serif; }
.brand-left { display: flex; align-items: center; gap: 9px; white-space: nowrap; }
.brand-mark i { display: inline-block; width: 14px; height: 14px; border-radius: 50%; border: 2px solid #12463A; vertical-align: middle; }
.brand-mark i + i { margin-left: -6px; }
/* The same mark sits at the top of the sidebar, left of the collapse arrow.
   The mark is an inline SVG so it stays sharp and takes the theme colour. */
[data-testid="stSidebarHeader"]::before { content: ""; flex: 0 0 auto; width: 30px; height: 18px; margin-right: 8px; background: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='30' height='18' viewBox='0 0 30 18'%3E%3Ccircle cx='9' cy='9' r='8' fill='none' stroke='%2312463A' stroke-width='2'/%3E%3Ccircle cx='21' cy='9' r='8' fill='none' stroke='%2312463A' stroke-width='2'/%3E%3C/svg%3E") no-repeat center / contain; }
.brand-word { font-family: Inter, -apple-system, "Segoe UI", "Helvetica Neue", Arial, sans-serif; font-size: 16px; font-weight: 600; color: #253247; letter-spacing: normal; }
[data-testid="stTextInput"] label p, [data-testid="stSelectbox"] label p, [data-testid="stWidgetLabel"] p, [data-testid="stSlider"] label p { font-size: 12.5px; font-weight: 500; color: #5E6877 !important; text-transform: none; letter-spacing: 0; }
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input, [data-testid="stDateInput"] input, [data-testid="stDateInput"] [data-baseweb="input"] input { background-color: #FFFFFF !important; color: #253247 !important; -webkit-text-fill-color: #253247 !important; border: 1px solid #C9D0D9 !important; border-radius: 4px !important; height: 38px; font-size: 13px; transition: border-color 180ms ease-out, background-color 180ms ease-out, color 180ms ease-out, opacity 180ms ease-out; }
[data-testid="stTextInput"] input:hover, [data-testid="stNumberInput"] input:hover, [data-testid="stDateInput"] input:hover { border-color: #8A93A0 !important; }
[data-testid="stDateInput"] [data-baseweb="input-bar"] { background-color: #FFFFFF !important; }
[data-testid="stDateInput"] svg, [data-testid="stDateInput"] [data-testid="stIconMaterial"] { color: #253247 !important; fill: #253247 !important; }
[data-testid="stDateInputCalendarButton"] { color: #253247 !important; fill: #253247 !important; }
[data-testid="stDateInputCalendarButton"] svg, [data-testid="stDateInputCalendarButton"] * { color: #253247 !important; fill: #253247 !important; }
[data-testid="stDateInput"] label p { font-size: 12.5px; font-weight: 500; color: #5E6877 !important; }
[data-baseweb="input"]:focus-within, [data-baseweb="select"]:focus-within { border-color: #1F63AD !important; }
[data-testid="stSelectbox"] [data-baseweb="select"] > div { background-color: #FFFFFF !important; border: 1px solid #C9D0D9 !important; border-radius: 4px !important; min-height: 38px; transition: border-color 180ms ease-out, background-color 180ms ease-out, color 180ms ease-out, opacity 180ms ease-out; }
[data-testid="stSelectbox"] [data-baseweb="select"] > div:hover { border-color: #8A93A0 !important; }
[data-testid="stSelectbox"] [data-baseweb="select"] span, [data-testid="stSelectbox"] [data-baseweb="select"] div { color: #253247 !important; font-size: 13px; }
.stButton button, [data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-primary"] { border-radius: 4px !important; font-size: 12.5px !important; font-weight: 500 !important; height: 38px; transition: border-color 180ms ease-out, background-color 180ms ease-out, color 180ms ease-out, opacity 180ms ease-out; }
.stButton button, [data-testid="stBaseButton-secondary"], [data-testid^="stBaseButton-secondary"], [data-testid="stFormSubmitButton"] button, [data-testid="stDownloadButton"] button { background-color: #FFFFFF !important; border: 1px solid #C9D0D9 !important; color: #424B59 !important; }
.stButton button:hover, [data-testid="stBaseButton-secondary"]:hover, [data-testid^="stBaseButton-secondary"]:hover, [data-testid="stFormSubmitButton"] button:hover, [data-testid="stDownloadButton"] button:hover { border-color: #8A93A0 !important; }
[data-testid="stBaseButton-primary"] { background-color: #1F63AD !important; border: 1px solid #1F63AD !important; color: #FFFFFF !important; }
input[type="checkbox"], input[type="radio"] { accent-color: #253247; }
/* Blue-box fix: Streamlit paints tick boxes, switches, round pick buttons,
   slider knobs and the tab line blue (#1F63AD). The blue stays only on the
   main buttons and links. These rules paint them in ink grey instead.
   React Aria marks the chosen item with data-selected="true". */
[data-testid="stCheckbox"] label > div:first-of-type { background-color: #FFFFFF !important; border: 1px solid #C9D0D9 !important; }
[data-testid="stCheckbox"] label[data-selected="true"] > div:first-of-type { background-color: #253247 !important; border-color: #253247 !important; }
[data-testid="stCheckbox"] label[data-selected="true"] > div:first-of-type svg { color: #FFFFFF !important; }
[data-testid="stCheckbox"] label > div:first-of-type > div { background-color: #FFFFFF !important; }
[data-testid="stCheckbox"] label[data-selected="true"] > div:first-of-type > div { background-color: #FFFFFF !important; }
[data-testid="stRadio"] [data-testid="stRadioOption"][data-selected="true"] > div > div:first-of-type { background-color: #FFFFFF !important; border: 1px solid #253247 !important; }
[data-testid="stRadio"] [data-testid="stRadioOption"][data-selected="true"] > div > div:first-of-type > div { background-color: #253247 !important; }
[data-testid="stRadio"] [data-testid="stRadioOption"] > div > div:first-of-type { background-color: #FFFFFF !important; border: 1px solid #C9D0D9 !important; }
[data-testid="stSlider"] div[style*="left"] { background-color: #FFFFFF !important; border: 1px solid #8A93A0 !important; }
[data-testid="stSlider"] [role="group"] > div > div { background-image: none !important; background-color: #E3E6EA !important; }
.react-aria-SelectionIndicator { background-color: transparent !important; }
[data-testid="stTooltipIcon"] svg { color: #5E6877 !important; fill: none !important; background-color: transparent !important; }
[data-testid="stTooltipIcon"] { color: #5E6877 !important; background-color: transparent !important; }
[data-testid="stExpander"] summary svg { color: #253247 !important; fill: currentColor !important; background-color: transparent !important; }
[data-testid="stExpander"] summary [data-testid="stIconMaterial"] { color: #253247 !important; background-color: transparent !important; }
[data-testid="stDateInputField"] { background-color: #FFFFFF !important; color: #253247 !important; }
[data-testid="stDateInputField"] span { background-color: transparent !important; color: #253247 !important; -webkit-text-fill-color: #253247 !important; }
[data-testid="stDateInput"] [data-baseweb="input-bar"] { background-color: #FFFFFF !important; border-color: #C9D0D9 !important; }
[data-testid="stDateInput"] [data-disabled="true"] [data-testid="stDateInputField"], [data-testid="stDateInput"][data-disabled="true"] [data-testid="stDateInputField"] { background-color: #FFFFFF !important; opacity: 0.55 !important; }
/* Calendar popover (light): explicit white box, ink selected day, no blue. */
[data-testid="stDateInputCalendar"] { background-color: #FFFFFF !important; border: 1px solid #E3E6EA !important; color: #253247 !important; }
[data-testid="stDateInputCalendar"] * { color: #253247 !important; }
[data-testid="stDateInputCalendar"] *:hover { background-color: #F5EDE4 !important; }
[data-testid="stDateInputCalendar"] [aria-selected="true"], [data-testid="stDateInputCalendar"] [data-selected="true"] { background-color: #253247 !important; color: #FFFFFF !important; }
[data-testid="stDateInputCalendar"] [aria-selected="true"] *, [data-testid="stDateInputCalendar"] [data-selected="true"] * { background-color: #253247 !important; color: #FFFFFF !important; }
[data-testid="stDateInputCalendar"] [aria-selected="true"] div, [data-testid="stDateInputCalendar"] [data-selected="true"] div { background-color: #253247 !important; }
[data-testid="stDateInputCalendar"] svg { color: #253247 !important; fill: #253247 !important; background-color: transparent !important; }
[data-testid="stDateInputCalendar"] [aria-selected="true"] svg, [data-testid="stDateInputCalendar"] [data-selected="true"] svg { color: #FFFFFF !important; fill: #FFFFFF !important; }
[data-testid="stDateInputCalendar"] [aria-disabled="true"] { opacity: 0.45 !important; }
[data-testid="stDateInputCalendarButton"] { background-color: transparent !important; box-shadow: none !important; }
[data-testid="stExpandSidebarButton"] { background-color: transparent !important; color: #253247 !important; }
[data-testid="stExpandSidebarButton"] svg, [data-testid="stExpandSidebarButton"] * { color: #253247 !important; fill: #253247 !important; background-color: transparent !important; }
[data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"] { background-color: transparent !important; color: #253247 !important; }
[data-baseweb="popover"], [data-baseweb="menu"], [data-baseweb="listbox"], [role="listbox"], [data-testid="stSelectbox"] [data-baseweb="popover"] > div { background-color: #FFFFFF !important; }
[data-baseweb="menu"] li, [data-baseweb="listbox"] *, [role="listbox"] *, [role="option"] { color: #253247 !important; }
[data-baseweb="popover"] li:hover, [data-baseweb="menu"] li:hover, [role="option"]:hover { background-color: #F5EDE4 !important; }
[data-testid="stSlider"] [role="slider"] { background-color: #FFFFFF !important; border: 1px solid #C9D0D9 !important; width: 14px !important; height: 14px !important; box-shadow: none !important; }
.stTabs [data-baseweb="tab-list"] { border-bottom: 1px solid #E3E6EA; gap: 2px; }
[data-testid="stTabs"] [role="tablist"] { flex-wrap: nowrap !important; overflow-x: auto !important; overflow-y: hidden !important; scrollbar-width: none !important; -ms-overflow-style: none !important; max-width: 100% !important; }
[data-testid="stTabs"] [role="tablist"]::-webkit-scrollbar { display: none !important; width: 0 !important; height: 0 !important; }
.stTabs [data-testid="stTab"] { border-bottom: none !important; box-shadow: none !important; background-color: transparent !important; flex-shrink: 0 !important; }
.stTabs [data-testid="stTab"][aria-selected="true"] { border-bottom: none !important; box-shadow: inset 0 -2px 0 #253247 !important; }
[data-testid="stMetric"] { background: #FFFFFF; border: 1px solid #E3E6EA; border-radius: 6px; padding: 18px 20px; box-shadow: none; }
[data-testid="stMetricLabel"] p { font-size: 12.5px; font-weight: 500; color: #5E6877 !important; text-transform: none; letter-spacing: 0; opacity: 1; }
[data-testid="stMetricValue"] { font-family: Inter, -apple-system, "Segoe UI", "Helvetica Neue", Arial, sans-serif; font-size: 23px; font-weight: 600; color: #253247 !important; letter-spacing: normal; font-variant-numeric: tabular-nums; }
[data-testid="stMetricDelta"] { font-size: 12.5px; }
[data-testid="stDataFrame"], [data-testid="stExpander"] { border: 1px solid #E3E6EA; border-radius: 6px; box-shadow: none; }
[data-testid="stAlert"] { border: 1px solid #E3E6EA; border-radius: 6px; box-shadow: none; }
[data-testid="stTable"] { border: 1px solid #E3E6EA; border-radius: 6px; }
[data-testid="stTable"] th { background-color: #F5EDE4 !important; color: #5E6877 !important; border-color: #E3E6EA !important; }
[data-testid="stTable"] td { border-color: #E3E6EA !important; color: #253247 !important; }
/* Company list table (plain HTML so it follows the dark switch; canvas
   dataframes ignore the CSS theme and stay white). */
.db-wrap { overflow-x: auto; border: 1px solid #E3E6EA; border-radius: 6px; }
.db-table { width: 100%; border-collapse: collapse; font-size: 13.5px; table-layout: fixed; }
.db-table th { background-color: #F5EDE4; color: #5E6877; text-align: left; padding: 8px 12px; border-bottom: 1px solid #E3E6EA; font-weight: 500; }
.db-table td { color: #253247; padding: 7px 12px; border-bottom: 1px solid #EEF0F3; }
.db-table tr:last-child td { border-bottom: none; }
.db-t { font-variant-numeric: tabular-nums; white-space: nowrap; }
.db-e { white-space: nowrap; }
hr, [data-testid="stDivider"] { border-color: #E3E6EA !important; }
/* Motion: smooth fade and slide. Only opacity and transform move, so the
   page stays smooth and nothing jumps. Everything sits under
   body.ert-motion. Turn the switch off and all of it goes away at once.
   Charts keep their own smooth draw and never get a CSS transition. */
[data-testid="stPlotlyChart"], [data-testid="stVegaLiteChart"], [data-testid="stArrowVegaLiteChart"] { transition: none !important; }
@keyframes ert-fade-up {
  from { opacity: 0; transform: translateY(8px); will-change: opacity, transform; }
  to { opacity: 1; transform: translateY(0); will-change: auto; }
}
@keyframes ert-fade {
  from { opacity: 0; will-change: opacity; }
  to { opacity: 1; will-change: auto; }
}
[data-testid="stTabPanel"] { animation: ert-fade-up 320ms cubic-bezier(.22,.61,.36,1) both; }
[data-testid="stMetric"], [data-testid="stAlert"], [data-testid="stExpander"], [data-testid="stChatMessage"] { animation: ert-fade 280ms ease-out both; }
.stButton button, [data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-primary"], input, select, textarea { transition: border-color 200ms ease-out, background-color 200ms ease-out, color 200ms ease-out, opacity 200ms ease-out, transform 200ms ease-out; }
.stButton button:active, [data-testid^="stBaseButton"]:active { transform: translateY(1px); }
a { transition: color 200ms ease-out, opacity 200ms ease-out; }
/* Sidebar/input fix (light): every text box white with dark text, full
   width; widget labels clear; radios on one row; help dot a soft circle. */
[data-testid="stWidgetLabel"] { background-color: transparent !important; border: none !important; padding: 0 !important; }
[data-testid="stCheckbox"] label > [data-testid="stWidgetLabel"] { background-color: transparent !important; border: none !important; padding: 0 !important; margin-left: 8px !important; }
[data-testid="stCheckbox"] label > [data-testid="stWidgetLabel"] > div, [data-testid="stCheckbox"] label > [data-testid="stWidgetLabel"] span, [data-testid="stCheckbox"] label > [data-testid="stWidgetLabel"] p { background-color: transparent !important; border: none !important; padding: 0 !important; }
[data-testid="stCheckbox"] [data-testid="stWidgetLabel"] > div { background-color: transparent !important; }
[data-testid="stRadioOption"] [data-testid="stMarkdownContainer"] { background-color: transparent !important; border: none !important; padding: 0 !important; margin-left: 8px !important; }
[data-testid="stRadioOption"] [data-testid="stMarkdownContainer"] p { background-color: transparent !important; border: none !important; padding: 0 !important; white-space: nowrap !important; }
[data-testid="stTextInput"] { width: 100% !important; }
[data-testid="stTextInput"] [data-testid="stTextInputRootElement"], [data-testid="stTextInput"] .react-aria-TextField, [data-testid="stTextInput"] [data-baseweb="input"], [data-testid="stTextInput"] [data-baseweb="input-container"] { background-color: #FFFFFF !important; color: #253247 !important; border: 1px solid #C9D0D9 !important; border-radius: 4px !important; width: 100% !important; }
[data-testid="stTextInput"] input { padding: 0 10px !important; width: 100% !important; }
[data-testid="stCheckbox"] label { color: #253247 !important; }
[data-testid="stCheckbox"] label > div:first-of-type > div { background-color: transparent !important; }
[data-testid="stCheckbox"] label[data-selected="true"] > div:first-of-type > div { background-color: transparent !important; }
[data-testid="stRadio"] [data-testid="stRadioGroup"] { display: flex !important; flex-direction: row !important; flex-wrap: nowrap !important; gap: 18px !important; }
[data-testid="stRadioOption"] { background-color: transparent !important; }
[data-testid="stRadioOption"] p { white-space: nowrap !important; }
[data-testid="stSidebar"]:not([data-collapsed="true"]) { min-width: 280px !important; max-width: 280px !important; }
[data-testid="stSidebar"] [data-testid="stTextInput"] input { font-size: 11.5px !important; }
[data-testid="stRadio"] [data-testid="stRadioOption"] > div > div:first-of-type { background-color: transparent !important; border: 1px solid #C9D0D9 !important; }
[data-testid="stRadio"] [data-testid="stRadioOption"][data-selected="true"] > div > div:first-of-type { background-color: transparent !important; border: 1px solid #253247 !important; }
[data-testid="stTooltipIcon"] { background-color: #E3E6EA !important; border-radius: 50% !important; width: 16px !important; height: 16px !important; display: inline-flex !important; align-items: center !important; justify-content: center !important; color: #5E6877 !important; }
[data-testid="stTooltipIcon"] svg { width: 12px !important; height: 12px !important; color: #5E6877 !important; fill: none !important; }
[data-testid="stTooltipIcon"] svg * { color: #5E6877 !important; fill: none !important; stroke: #5E6877 !important; }
[data-testid="stSlider"] input[type="range"] { background-color: transparent !important; }
[data-testid="stSliderThumbValue"] { background-color: #FFFFFF !important; color: #253247 !important; border: 1px solid #E3E6EA !important; }
/* Narrow-width hardening (both modes; BASE_CSS loads in dark mode too).
   Every control keeps a sane fixed size, the sidebar never narrows below
   its widest control, long labels cut off with "..." on one line, and an
   empty label draws no box at all. The date-field calendar button gets a
   fixed 28x36 home so its dark picture never reads as a solid block. */
[data-testid="stSidebar"] { overflow-x: auto !important; }
[data-testid="stSidebarContent"] { min-width: 280px !important; }
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { min-width: 240px !important; }
/* Closed sidebar: take no width, so the main column centres in the full page. */
[data-testid="stSidebar"][data-collapsed="true"] { width: 0 !important; min-width: 0 !important; max-width: none !important; }
[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarContent"],
[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stVerticalBlock"] { min-width: 0 !important; }
[data-testid="stTextInput"], [data-testid="stSelectbox"], [data-testid="stNumberInput"] { min-width: 160px !important; }
[data-testid="stDateInput"] { min-width: 150px !important; }
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input { min-width: 120px !important; }
[data-testid="stDateInput"] input { min-width: 90px !important; flex: 1 1 auto !important; }
[data-testid="stDateInputCalendarButton"] { width: 28px !important; height: 36px !important; flex: 0 0 28px !important; }
[data-testid="stDateInputCalendarButton"] svg { width: 20px !important; height: 20px !important; flex: 0 0 auto !important; }
[data-testid="stDateInputCalendarButton"] svg path { stroke: #253247 !important; fill: none !important; }
[data-testid="stDateInputCalendarButton"] svg rect, [data-testid="stDateInputCalendarButton"] svg circle { stroke: #253247 !important; }
[data-testid="stSelectbox"] [data-baseweb="select"] { min-width: 140px !important; }
[data-testid="stSelectbox"] .react-aria-ComboBox > div[role="group"] { -moz-column-gap: 6px !important; column-gap: 6px !important; }
[data-testid="stSelectbox"] .react-aria-ComboBox input[role="combobox"] { flex: 1 1 auto !important; min-width: 0 !important; overflow: hidden !important; text-overflow: ellipsis !important; white-space: nowrap !important; padding-right: 6px !important; }
[data-testid="stSelectbox"] .react-aria-ComboBox button[aria-label="Open"] { flex: 0 0 auto !important; }
[data-testid="stSlider"] { min-width: 140px !important; }
[data-testid="stWidgetLabel"] { max-width: 100% !important; min-width: 0 !important; overflow: hidden !important; }
[data-testid="stWidgetLabel"] p, [data-testid="stCheckbox"] label p,
[data-testid="stRadioOption"] p, [data-testid="stTextInput"] label p,
[data-testid="stSelectbox"] label p, [data-testid="stSlider"] label p,
[data-testid="stDateInput"] label p { max-width: 100% !important; overflow: hidden !important; text-overflow: ellipsis !important; white-space: nowrap !important; }
[data-testid="stCheckbox"] label { max-width: 100% !important; }
[data-testid="stCheckbox"] label > [data-testid="stWidgetLabel"] { min-width: 0 !important; overflow: hidden !important; }
[data-testid="stWidgetLabel"]:empty, [data-testid="stWidgetLabel"] p:empty,
[data-testid="stTextInput"] label:empty, [data-testid="stDateInput"] label:empty { display: none !important; }
[data-testid="stCheckbox"] label > div:first-of-type { flex: 0 0 auto !important; }
[data-testid="stRadio"] [data-testid="stRadioOption"] > div > div:first-of-type { flex: 0 0 auto !important; }
[data-testid="stTooltipIcon"] { flex: 0 0 auto !important; }
@media (max-width: 700px) {
  .db-table { font-size: 12.5px; }
  .db-table th, .db-table td { padding: 6px 7px; }
  .db-e { white-space: normal; }
  [data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; }
  [data-testid="stColumn"] { min-width: 150px !important; flex: 1 1 150px !important; }
  [data-testid="stRadio"] [data-testid="stRadioGroup"], [data-testid="stRadio"] [role="radiogroup"] { flex-wrap: wrap !important; row-gap: 6px !important; }
  [data-testid="stRadio"] [data-testid="stRadioGroup"] > *, [data-testid="stRadioOption"] { flex: 0 0 auto !important; max-width: 100% !important; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation-duration: 0.01ms !important; }
}
@media (max-width: 640px) {
  [data-testid="stHeader"] { background-color: #FFFFFF !important; }
  [data-testid="stMain"] { padding-top: 56px !important; }
  /* Pin the search box and company dropdown onto the header bar, to the
     right of the collapsed-sidebar icon. */
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(input[aria-label="Search a stock"]) {
    position: fixed !important;
    top: 8px !important;
    left: 48px !important;
    right: 8px !important;
    width: auto !important;
    height: 38px !important;
    min-height: 0 !important;
    padding: 0 !important;
    margin: 0 !important;
    gap: 6px !important;
    align-items: center !important;
    flex-wrap: nowrap !important;
    z-index: 1000000 !important;
  }
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(input[aria-label="Search a stock"]) > [data-testid="stColumn"] {
    min-width: 0 !important;
    flex: 1 1 0 !important;
    width: auto !important;
  }
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(input[aria-label="Search a stock"]) > [data-testid="stColumn"]:has(.brand-left) { display: none !important; }
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(input[aria-label="Search a stock"]) [data-testid="stTextInput"],
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(input[aria-label="Search a stock"]) [data-testid="stSelectbox"] { min-width: 0 !important; }
  [data-testid="stTabs"] [role="tablist"] { flex-wrap: wrap !important; overflow-x: visible !important; }
  .stTabs [data-testid="stTab"] { flex-shrink: 0 !important; }
}
@media (max-width: 420px) {
  .db-wrap { overflow-x: hidden; }
  .db-table { table-layout: fixed; }
  .db-table th:nth-child(4), .db-table td:nth-child(4) { display: none; }
  .db-table th, .db-table td { overflow-wrap: anywhere; }
}

/* Segmented control (chart range): light buttons, clear selected state. */
button[data-variant="segmented_control"] { background-color: #FFFFFF !important; border: 1px solid #C9D0D9 !important; color: #424B59 !important; border-radius: 4px !important; }
button[data-variant="segmented_control"][aria-checked="true"] { background-color: #1F63AD !important; border-color: #1F63AD !important; color: #FFFFFF !important; }
button[data-variant="segmented_control"]:hover { border-color: #8A93A0 !important; }
[aria-label="Chart range"] { display: flex !important; flex-wrap: wrap !important; gap: 4px !important; }
button[data-variant="segmented_control"] { flex: 1 1 calc(25% - 4px) !important; min-width: 0 !important; }
</style>"""

# The top-right Streamlit menu can also switch the theme, and that left half the page
# unreadable. Hide it, so the sidebar switch is the only theme control.
HIDE_MENU_CSS = """
<style>
[data-testid="stMainMenu"], [data-testid="stAppDeployButton"] { display: none !important; }
</style>
"""

# One rule set while dark is on: every surface gets a dark background and every
# piece of text gets a light colour, so nothing stays black on black.
DARK_CSS = r"""<style>
:root { --background-color: #0e1117; --secondary-background-color: #161b22; --text-color: #e6edf3; --primary-color: #5aa2e6; }
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] { background-color: #0e1117 !important; }
[data-testid="stSidebar"] { background-color: #161b22 !important; border-right: 1px solid #30363d !important; }
[data-testid="stSidebar"] > div, [data-testid="stSidebarContent"], [data-testid="stSidebar"] section, [data-testid="stSidebar"] [data-testid="stVerticalBlock"] { background-color: #161b22 !important; }
[data-testid="stSidebar"] p, [data-testid="stSidebar"] li, [data-testid="stSidebar"] span, [data-testid="stSidebar"] label { color: #e6edf3 !important; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p, [data-testid="stSidebar"] .stCaption, [data-testid="stSidebar"] small { color: #9aa7b4 !important; }
[data-testid="stSidebar"] [data-testid="stTextInput"] label p, [data-testid="stSidebar"] [data-testid="stSelectbox"] label p, [data-testid="stSidebar"] [data-testid="stWidgetLabel"] p, [data-testid="stSidebar"] [data-testid="stSlider"] label p { color: #9aa7b4 !important; }
[data-testid="stSidebar"] h1, [data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 { color: #e6edf3 !important; }
[data-testid="stHeader"] { background-color: transparent !important; color: #ffffff !important; }
[data-testid="stCheckbox"] svg { stroke: #0e1117 !important; }
[data-testid="stSlider"] [role="group"] > div > div[style*="left"] { background-color: #e6edf3 !important; }
[data-testid="stHeader"] button, [data-testid="stHeader"] a, [data-testid="stHeader"] svg, [data-testid="stHeader"] svg *,
[data-testid="collapsedControl"], [data-testid="collapsedControl"] svg, [data-testid="collapsedControl"] svg *,
[data-testid="stSidebarCollapsedControl"], [data-testid="stSidebarCollapsedControl"] svg, [data-testid="stSidebarCollapsedControl"] svg *,
[data-testid="stExpandSidebarButton"], [data-testid="stExpandSidebarButton"] svg, [data-testid="stExpandSidebarButton"] svg *,
[data-testid="stToolbar"] button, [data-testid="stToolbar"] svg, [data-testid="stToolbar"] svg *, [data-testid="stToolbar"] a,
[data-testid="stStatusWidget"], [data-testid="stStatusWidget"] svg, [data-testid="stStatusWidget"] svg *, [data-testid="stStatusWidget"] * { color: #ffffff !important; fill: #ffffff !important; }
[data-testid="stExpandSidebarButton"] span, [data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"],
[data-testid="collapsedControl"] span, [data-testid="stSidebarCollapsedControl"] span,
[data-testid="stHeader"] span, [data-testid="stToolbar"] span { color: #ffffff !important; }
.brandbar { background-color: #161b22 !important; border-bottom: 1px solid #30363d !important; }
.brand-word { color: #e6edf3 !important; }
.brand-mark i { border-color: #3aa37e !important; }
[data-testid="stSidebarHeader"]::before { background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='30' height='18' viewBox='0 0 30 18'%3E%3Ccircle cx='9' cy='9' r='8' fill='none' stroke='%233aa37e' stroke-width='2'/%3E%3Ccircle cx='21' cy='9' r='8' fill='none' stroke='%233aa37e' stroke-width='2'/%3E%3C/svg%3E"); }
.stTabs [data-baseweb="tab-list"] { border-bottom: 1px solid #30363d !important; }
[data-testid="stTabs"] [role="tablist"] { flex-wrap: nowrap !important; overflow-x: auto !important; overflow-y: hidden !important; scrollbar-width: none !important; -ms-overflow-style: none !important; max-width: 100% !important; }
@media (max-width: 640px) {
  [data-testid="stHeader"] { background-color: #0e1117 !important; }
  [data-testid="stMain"] { padding-top: 56px !important; }
  [data-testid="stTabs"] [role="tablist"] { flex-wrap: wrap !important; overflow-x: visible !important; }
}
[data-testid="stTabs"] [role="tablist"]::-webkit-scrollbar { display: none !important; width: 0 !important; height: 0 !important; }
.stTabs [data-testid="stTab"] { border-bottom: none !important; box-shadow: none !important; background-color: transparent !important; }
.stTabs [data-testid="stTab"][aria-selected="true"] { border-bottom: none !important; box-shadow: inset 0 -2px 0 #e6edf3 !important; }
.stTabs [data-testid="stTab"][aria-selected="true"] p { color: #e6edf3 !important; }
[data-testid="stTextInput"] label p, [data-testid="stSelectbox"] label p, [data-testid="stWidgetLabel"] p, [data-testid="stSlider"] label p { color: #9aa7b4 !important; }
[data-testid="stSelectbox"] > div > div, [data-testid="stSelectbox"] [data-baseweb="select"] > div, [data-testid="stSelectbox"] [data-baseweb="select"] { background-color: #0e1117 !important; }
[data-testid="stSelectbox"] [data-baseweb="select"] span, [data-testid="stSelectbox"] [data-baseweb="select"] div { color: #ffffff !important; }
[data-testid="stSelectbox"] [data-baseweb="select"] * { color: #ffffff !important; opacity: 1 !important; }
[data-testid="stSelectbox"] input { color: #ffffff !important; -webkit-text-fill-color: #ffffff !important; }
[data-testid="stSelectbox"] div[data-baseweb="select"] > div { background-color: #0e1117 !important; border-color: #30363d !important; }
[data-testid="stSelectbox"] [data-baseweb="select"] input, [data-testid="stSelectbox"] [data-baseweb="select"] [role="combobox"] { color: #ffffff !important; -webkit-text-fill-color: #ffffff !important; caret-color: #ffffff !important; }
[data-testid="stAppViewContainer"] h1, [data-testid="stAppViewContainer"] h2, [data-testid="stAppViewContainer"] h3, [data-testid="stAppViewContainer"] h4, [data-testid="stAppViewContainer"] h5, [data-testid="stAppViewContainer"] p, [data-testid="stAppViewContainer"] li, [data-testid="stAppViewContainer"] label, [data-testid="stAppViewContainer"] [data-testid="stMarkdownContainer"], [data-testid="stAppViewContainer"] [data-testid="stMetricValue"], [data-testid="stAppViewContainer"] [data-testid="stMetricLabel"] p, [data-testid="stAppViewContainer"] [data-testid="stWidgetLabel"] p, [data-testid="stAppViewContainer"] .stTabs [data-baseweb="tab"] p { color: #e6edf3 !important; }
[data-testid="stCaptionContainer"], .stCaption, small { color: #9aa7b4 !important; }
a { color: #5aa2e6; }
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input, [data-testid="stDateInput"] input, [data-testid="stDateInput"] [data-baseweb="input"] input { background-color: #0e1117 !important; color: #e6edf3 !important; -webkit-text-fill-color: #e6edf3 !important; border-color: #30363d !important; }
[data-testid="stTextInput"] input:hover, [data-testid="stNumberInput"] input:hover, [data-testid="stDateInput"] input:hover { border-color: #8b949e !important; }
[data-testid="stDateInput"] [data-baseweb="input-bar"] { background-color: #0e1117 !important; }
[data-testid="stDateInput"] svg, [data-testid="stDateInput"] [data-testid="stIconMaterial"] { color: #ffffff !important; fill: #ffffff !important; }
[data-testid="stDateInput"] label p { color: #9aa7b4 !important; }
[data-testid="stDateInputField"] { background-color: #0e1117 !important; color: #e6edf3 !important; }
[data-testid="stDateInputFieldsScroller"], [data-testid="stDateInput"] .react-aria-DateField, [data-testid="stDateInput"] [data-slot="segment"], [data-testid="stDateInputField"] span { background-color: transparent !important; color: #e6edf3 !important; -webkit-text-fill-color: #e6edf3 !important; }
[data-testid="stDateInputField"] span[data-placeholder="true"], [data-testid="stDateInputField"] span[aria-hidden="true"] { color: #9aa7b4 !important; -webkit-text-fill-color: #9aa7b4 !important; }
[data-testid="stDateInput"] input::placeholder { color: #9aa7b4 !important; -webkit-text-fill-color: #9aa7b4 !important; }
[data-testid="stTabs"] [data-testid="stTabsScrollLeft"], [data-testid="stTabs"] [data-testid="stTabsScrollRight"] { display: none !important; background-color: transparent !important; box-shadow: none !important; }
[data-testid="stTabs"] [data-testid="stTabsScrollLeft"] *, [data-testid="stTabs"] [data-testid="stTabsScrollRight"] * { display: none !important; }
[data-testid="stDateInputCalendarButton"] { color: #ffffff !important; fill: #ffffff !important; }
[data-testid="stDateInputCalendarButton"] svg, [data-testid="stDateInputCalendarButton"] * { color: #ffffff !important; fill: #ffffff !important; }
[data-testid="stDateInputCalendarButton"] svg path { stroke: #ffffff !important; fill: none !important; }
[data-testid="stDateInputCalendarButton"] svg rect, [data-testid="stDateInputCalendarButton"] svg circle { stroke: #ffffff !important; }
[data-testid="stTextInput"] > div, [data-baseweb="select"] > div, [data-baseweb="input"] { background-color: #0e1117 !important; }
[data-baseweb="select"] div, [data-baseweb="select"] span, [data-baseweb="input"] input { color: #e6edf3 !important; }
[data-testid="stSelectbox"] div[data-baseweb="select"] > div, [data-testid="stSidebar"] div[data-baseweb="select"] > div { background-color: #0e1117 !important; border-color: #30363d !important; }
[data-baseweb="input"]:focus-within, [data-baseweb="select"]:focus-within { border-color: #5aa2e6 !important; }
.stButton button, [data-testid="stBaseButton-secondary"] { background-color: #0e1117 !important; border-color: #30363d !important; color: #c9d1d9 !important; }
[data-testid="stBaseButton-primary"] { background-color: #1F63AD !important; border-color: #1F63AD !important; color: #ffffff !important; }
[data-testid="stSlider"] [role="slider"] { background-color: #161b22 !important; border-color: #30363d !important; }
input[type="checkbox"], input[type="radio"] { accent-color: #e6edf3; }
/* Blue-box fix (dark): same boxes in dark colours. No blue here either.
   Only the main buttons and links stay blue. */
[data-testid="stCheckbox"] label > div:first-of-type { background-color: #0e1117 !important; border: 1px solid #30363d !important; }
[data-testid="stCheckbox"] label[data-selected="true"] > div:first-of-type { background-color: #e6edf3 !important; border-color: #e6edf3 !important; }
[data-testid="stCheckbox"] label[data-selected="true"] > div:first-of-type svg { color: #0e1117 !important; }
[data-testid="stCheckbox"] label > div:first-of-type > div { background-color: #e6edf3 !important; }
[data-testid="stCheckbox"] label[data-selected="true"] > div:first-of-type > div { background-color: #0e1117 !important; }
[data-testid="stRadio"] [data-testid="stRadioOption"][data-selected="true"] > div > div:first-of-type { background-color: #0e1117 !important; border: 1px solid #e6edf3 !important; }
[data-testid="stRadio"] [data-testid="stRadioOption"][data-selected="true"] > div > div:first-of-type > div { background-color: #e6edf3 !important; }
[data-testid="stRadio"] [data-testid="stRadioOption"] > div > div:first-of-type { background-color: #0e1117 !important; border: 1px solid #30363d !important; }
[data-testid="stSlider"] div[style*="left"] { background-color: #e6edf3 !important; border: 1px solid #30363d !important; }
[data-testid="stSlider"] [role="group"] > div > div { background-image: none !important; background-color: #30363d !important; }
.react-aria-SelectionIndicator { background-color: transparent !important; }
[data-testid="stTooltipIcon"] svg { color: #9aa7b4 !important; fill: none !important; background-color: transparent !important; }
[data-testid="stTooltipIcon"] { color: #9aa7b4 !important; background-color: transparent !important; }
[data-testid="stExpander"] summary svg { color: #e6edf3 !important; fill: currentColor !important; background-color: transparent !important; }
[data-testid="stExpander"] summary [data-testid="stIconMaterial"] { color: #e6edf3 !important; background-color: transparent !important; }
[data-testid="stDateInputField"] { background-color: #0e1117 !important; }
[data-testid="stDateInput"] [data-baseweb="input-bar"] { background-color: #0e1117 !important; border-color: #30363d !important; }
[data-testid="stDateInput"] [data-disabled="true"] [data-testid="stDateInputField"], [data-testid="stDateInput"][data-disabled="true"] [data-testid="stDateInputField"] { background-color: #0e1117 !important; opacity: 0.55 !important; }
[data-testid="stExpandSidebarButton"] { background-color: transparent !important; color: #ffffff !important; }
[data-testid="stExpandSidebarButton"] svg, [data-testid="stExpandSidebarButton"] * { color: #ffffff !important; fill: #ffffff !important; background-color: transparent !important; }
[data-baseweb="popover"] > div { background-color: #161b22 !important; }
[data-baseweb="popover"], [data-baseweb="menu"], [data-baseweb="listbox"], [role="listbox"], [data-testid="stSelectbox"] [data-baseweb="popover"] > div { background-color: #161b22 !important; }
[data-baseweb="menu"] li, [data-baseweb="listbox"] *, [role="listbox"] *, [role="option"] { color: #e6edf3 !important; }
.stSelectbox [data-baseweb="select"] svg, .stSelectbox [data-baseweb="select"] [data-testid="stIconMaterial"], [data-testid="stSelectbox"] svg { color: #ffffff !important; fill: #ffffff !important; }
[data-baseweb="popover"] li, [data-baseweb="popover"] span { color: #e6edf3 !important; }
[data-baseweb="popover"] li:hover { background-color: #30363d !important; }
[data-testid="stMetric"] { background-color: #161b22 !important; border-color: #30363d !important; }
[data-testid="stMetricLabel"] p { color: #9aa7b4 !important; }
[data-testid="stMetricValue"] { color: #e6edf3 !important; }
[data-testid="stDataFrame"], [data-testid="stExpander"] { border-color: #30363d !important; }
[data-testid="stTable"] table { background-color: #161b22 !important; color: #e6edf3 !important; }
[data-testid="stTable"] th { background-color: #161b22 !important; color: #9aa7b4 !important; border-color: #30363d !important; }
[data-testid="stTable"] td { color: #e6edf3 !important; border-color: #30363d !important; }
[data-testid="stAlert"] { background-color: #161b22 !important; color: #e6edf3 !important; }
[data-testid="stAlert"] * { color: #e6edf3 !important; }
[data-testid="stExpander"] summary, [data-testid="stExpander"] p { color: #e6edf3 !important; }
[data-testid="stMetricDelta"] { background-color: rgba(255,255,255,.10) !important; border-radius: 4px; }
[data-testid="stTable"] th { background-color: #0e1117 !important; color: #9aa7b4 !important; }
[data-testid="stTable"] td { color: #e6edf3 !important; }
[data-testid="stDataFrame"] { background-color: #161b22 !important; }
[data-testid="stExpander"] summary *, [data-testid="stExpander"] summary { color: #e6edf3 !important; }
[data-testid="stFormSubmitButton"] button, [data-testid^="stBaseButton-secondary"], [data-testid="stDownloadButton"] button { color: #e6edf3 !important; }
[data-testid="stMetric"] [data-testid="stMetricValue"] { color: #e6edf3 !important; }
[data-testid="stMetricDelta"] * { color: #e6edf3 !important; }
hr, [data-testid="stDivider"] { border-color: #30363d !important; }
/* Dark fixes: tinted alert boxes, form buttons, expanders and icons.
   Streamlit paints light tints inside alerts; clear them so the light
   text sits on the dark box. The Ask button is a form button, so cover it. */
[data-testid="stAlert"] { background-color: #161b22 !important; border: 1px solid #30363d !important; color: #e6edf3 !important; }
[data-testid="stAlert"] div, [data-testid="stAlert"] p, [data-testid="stAlert"] span { background-color: transparent !important; }
[data-testid="stAlert"] *, [data-testid="stAlert"] p, [data-testid="stAlert"] span, [data-testid="stAlert"] strong, [data-testid="stAlert"] li { color: #e6edf3 !important; }
[data-testid="stFormSubmitButton"] button, [data-testid^="stBaseButton-secondary"], [data-testid="stDownloadButton"] button { background-color: #161b22 !important; border: 1px solid #30363d !important; color: #e6edf3 !important; }
[data-testid="stFormSubmitButton"] button:hover, [data-testid^="stBaseButton-secondary"]:hover, [data-testid="stDownloadButton"] button:hover { border-color: #8b949e !important; color: #ffffff !important; }
[data-testid^="stBaseButton-primary"] { background-color: #1F63AD !important; border-color: #1F63AD !important; color: #ffffff !important; }
[data-testid="stExpander"] { background-color: #161b22 !important; border-color: #30363d !important; color: #e6edf3 !important; }
[data-testid="stExpander"] summary { background-color: transparent !important; }
.db-wrap { border-color: #30363d !important; background-color: #161b22 !important; }
.db-table th { background-color: #0e1117 !important; color: #9aa7b4 !important; border-color: #30363d !important; }
.db-table td { color: #e6edf3 !important; border-color: #30363d !important; }
[data-testid="stExpander"] div { background-color: transparent !important; }
[data-testid="stExpander"] *, [data-testid="stExpander"] p, [data-testid="stExpander"] summary, [data-testid="stExpander"] li, [data-testid="stExpander"] span { color: #e6edf3 !important; }
[data-testid="stChatMessage"] { background-color: #161b22 !important; }
[data-testid="stChatMessage"] * { color: #e6edf3 !important; }
[data-testid="stIconMaterial"], .material-symbols-rounded, .material-symbols-outlined { color: #ffffff !important; }
a, .stMarkdown a, [data-testid="stMarkdownContainer"] a, [data-testid="stAlert"] a { color: #79b8ff !important; }
[data-baseweb="calendar"] { background-color: #161b22 !important; }
[data-baseweb="calendar"] * { color: #e6edf3 !important; }
/* Calendar popover (dark): the dialog sits in a portal at body level and
   paints white. This paints it dark, with a light selected day. */
[data-testid="stDateInputCalendar"] { background-color: #161b22 !important; border: 1px solid #30363d !important; color: #e6edf3 !important; }
[data-testid="stCheckbox"] label [data-testid="stWidgetLabel"] > div, [data-testid="stCheckbox"] label [data-testid="stWidgetLabel"] span, [data-testid="stCheckbox"] label [data-testid="stWidgetLabel"] p, [data-testid="stRadioOption"] [data-testid="stMarkdownContainer"], [data-testid="stRadioOption"] p { background-color: transparent !important; border: none !important; }
[data-testid="stDateInput"] [data-testid="stDateInputField"] *, [data-testid="stSelectbox"] [data-baseweb="input-bar"] * { background-color: transparent !important; }
[data-testid="stDateInputCalendar"] * { color: #e6edf3 !important; }
[data-testid="stDateInputCalendar"] *:hover { background-color: #30363d !important; }
[data-testid="stDateInputCalendar"] [aria-selected="true"], [data-testid="stDateInputCalendar"] [data-selected="true"] { background-color: #e6edf3 !important; color: #0e1117 !important; }
[data-testid="stDateInputCalendar"] [aria-selected="true"] *, [data-testid="stDateInputCalendar"] [data-selected="true"] * { background-color: #e6edf3 !important; color: #0e1117 !important; }
[data-testid="stDateInputCalendar"] [aria-selected="true"] div, [data-testid="stDateInputCalendar"] [data-selected="true"] div { background-color: #e6edf3 !important; }
[data-testid="stDateInputCalendar"] svg { color: #ffffff !important; fill: #ffffff !important; background-color: transparent !important; }
[data-testid="stDateInputCalendar"] [aria-selected="true"] svg, [data-testid="stDateInputCalendar"] [data-selected="true"] svg { color: #0e1117 !important; fill: #0e1117 !important; }
[data-testid="stDateInputCalendar"] [aria-disabled="true"] { opacity: 0.45 !important; }
[data-testid="stDateInputCalendarButton"] { background-color: transparent !important; box-shadow: none !important; }
/* Sidebar/input fix (dark): no cream or white boxes left. Tick boxes and
   switch tracks are dark when off (light border) and light when on, so
   on/off stays clear. Radios sit on one row with no box behind labels. */
[data-testid="stWidgetLabel"] { background-color: transparent !important; border: none !important; padding: 0 !important; }
[data-testid="stCheckbox"] label > [data-testid="stWidgetLabel"] { background-color: transparent !important; border: none !important; padding: 0 !important; margin-left: 8px !important; }
[data-testid="stCheckbox"] label > [data-testid="stWidgetLabel"] > div, [data-testid="stCheckbox"] label > [data-testid="stWidgetLabel"] span, [data-testid="stCheckbox"] label > [data-testid="stWidgetLabel"] p { background-color: transparent !important; border: none !important; padding: 0 !important; }
[data-testid="stCheckbox"] [data-testid="stWidgetLabel"] > div { background-color: transparent !important; }
[data-testid="stRadioOption"] [data-testid="stMarkdownContainer"] { background-color: transparent !important; border: none !important; padding: 0 !important; margin-left: 8px !important; }
[data-testid="stRadioOption"] [data-testid="stMarkdownContainer"] p { background-color: transparent !important; border: none !important; padding: 0 !important; white-space: nowrap !important; }
[data-testid="stTextInput"] { width: 100% !important; }
[data-testid="stTextInput"] [data-testid="stTextInputRootElement"], [data-testid="stTextInput"] .react-aria-TextField, [data-testid="stTextInput"] [data-baseweb="input"], [data-testid="stTextInput"] [data-baseweb="input-container"] { background-color: #0e1117 !important; color: #e6edf3 !important; border: 1px solid #30363d !important; border-radius: 4px !important; width: 100% !important; }
[data-testid="stTextInput"] input { padding: 0 10px !important; width: 100% !important; background-color: #0e1117 !important; color: #e6edf3 !important; }
[data-testid="stSidebar"] [data-baseweb="input"] { background-color: #0e1117 !important; }
[data-testid="stCheckbox"] label { color: #e6edf3 !important; }
[data-testid="stCheckbox"] label > div:first-of-type { background-color: #161b22 !important; border: 1px solid #8b949e !important; }
[data-testid="stCheckbox"] label > div:first-of-type > div { background-color: transparent !important; }
[data-testid="stCheckbox"] label[data-selected="true"] > div:first-of-type { background-color: #e6edf3 !important; border-color: #e6edf3 !important; }
[data-testid="stCheckbox"] label[data-selected="true"] > div:first-of-type > div { background-color: #0e1117 !important; }
[data-testid="stRadio"] [data-testid="stRadioGroup"] { display: flex !important; flex-direction: row !important; flex-wrap: nowrap !important; gap: 18px !important; }
@media (max-width: 700px) {
  [data-testid="stRadio"] [data-testid="stRadioGroup"], [data-testid="stRadio"] [role="radiogroup"] { flex-wrap: wrap !important; row-gap: 6px !important; }
  [data-testid="stRadio"] [data-testid="stRadioGroup"] > *, [data-testid="stRadioOption"] { flex: 0 0 auto !important; max-width: 100% !important; }
}
[data-testid="stRadioOption"] { background-color: transparent !important; }
[data-testid="stRadioOption"] p { white-space: nowrap !important; }
[data-testid="stSidebar"]:not([data-collapsed="true"]) { min-width: 280px !important; max-width: 280px !important; }
[data-testid="stSidebar"] [data-testid="stTextInput"] input { font-size: 11.5px !important; }
[data-testid="stRadio"] [data-testid="stRadioOption"] > div > div:first-of-type { background-color: transparent !important; border: 1px solid #8b949e !important; }
[data-testid="stRadio"] [data-testid="stRadioOption"][data-selected="true"] > div > div:first-of-type { background-color: transparent !important; border: 1px solid #e6edf3 !important; }
[data-testid="stTooltipIcon"] { background-color: #30363d !important; border-radius: 50% !important; width: 16px !important; height: 16px !important; display: inline-flex !important; align-items: center !important; justify-content: center !important; color: #9aa7b4 !important; }
[data-testid="stTooltipIcon"] svg { width: 12px !important; height: 12px !important; color: #9aa7b4 !important; fill: none !important; }
[data-testid="stTooltipIcon"] svg * { color: #9aa7b4 !important; fill: none !important; stroke: #9aa7b4 !important; }
[data-testid="stSlider"] input[type="range"] { background-color: transparent !important; }
[data-testid="stSliderThumbValue"] { background-color: #30363d !important; color: #e6edf3 !important; border: 1px solid #30363d !important; }

/* Segmented control (chart range): dark buttons, clear selected state. */
button[data-variant="segmented_control"] { background-color: #161b22 !important; border: 1px solid #30363d !important; color: #e6edf3 !important; }
button[data-variant="segmented_control"][aria-checked="true"] { background-color: #1F63AD !important; border-color: #1F63AD !important; color: #ffffff !important; }
button[data-variant="segmented_control"]:hover { border-color: #8b949e !important; color: #ffffff !important; }
</style>"""


MOTION_OFF_CSS = """
<style>
*, *::before, *::after { animation: none !important; transition-duration: 0.01ms !important; }
</style>
"""

# Hover light: cards, buttons, tabs, rows and links light up and lift a little
# under the pointer. Only colour, glow and a 1-2px lift move, so the layout
# never shifts. This block loads only when Smooth animations is on, so the
# switch off also turns every hover light off.
HOVER_CSS = r"""<style>
[data-testid="stMetric"], [data-testid="stExpander"], [data-testid="stAlert"],
[data-testid="stDataFrame"], [data-testid="stTable"], [data-testid="stChatMessage"] {
  transition: transform 200ms cubic-bezier(.22,.61,.36,1), box-shadow 200ms ease-out,
              border-color 200ms ease-out, background-color 200ms ease-out !important;
}
[data-testid="stMetric"]:hover, [data-testid="stExpander"]:hover,
[data-testid="stAlert"]:hover, [data-testid="stDataFrame"]:hover,
[data-testid="stTable"]:hover, [data-testid="stChatMessage"]:hover {
  border-color: #1F63AD !important;
  box-shadow: 0 0 0 3px rgba(31,99,173,0.12), 0 8px 22px rgba(31,99,173,0.16) !important;
  transform: translateY(-2px);
}
.stButton button, [data-testid^="stBaseButton"], [data-testid="stDownloadButton"] button,
[data-testid="stFormSubmitButton"] button {
  transition: transform 180ms cubic-bezier(.22,.61,.36,1), box-shadow 180ms ease-out,
              border-color 180ms ease-out, background-color 180ms ease-out, color 180ms ease-out !important;
}
.stButton button:hover, [data-testid^="stBaseButton"]:hover,
[data-testid="stDownloadButton"] button:hover, [data-testid="stFormSubmitButton"] button:hover {
  transform: translateY(-1px);
  border-color: #1F63AD !important;
  background-color: #F7FAFF !important;
  color: #123F6E !important;
  box-shadow: 0 0 0 3px rgba(31,99,173,0.12), 0 6px 14px rgba(31,99,173,0.18) !important;
}
[data-testid="stBaseButton-primary"]:hover { background-color: #17548F !important; border-color: #17548F !important; color: #FFFFFF !important; box-shadow: 0 0 0 3px rgba(31,99,173,0.20), 0 8px 20px rgba(31,99,173,0.30) !important; }
.stButton button:active, [data-testid^="stBaseButton"]:active { transform: translateY(1px) !important; box-shadow: none !important; }
.stTabs [data-testid="stTab"] { border-radius: 4px !important; transition: color 180ms ease-out, background-color 180ms ease-out, box-shadow 180ms ease-out !important; }
.stTabs [data-testid="stTab"]:hover { background-color: #F7F3ED !important; box-shadow: inset 0 -2px 0 rgba(37,50,71,0.35) !important; }
.stTabs [data-testid="stTab"]:hover p { color: #253247 !important; }
.stTabs [data-testid="stTab"][aria-selected="true"]:hover { background-color: #F7F3ED !important; box-shadow: inset 0 -2px 0 #253247 !important; }
[data-testid="stTable"] tbody tr { transition: background-color 160ms ease-out !important; }
[data-testid="stTable"] tbody tr:hover, [data-testid="stTable"] tbody tr:hover td { background-color: #F7F3ED !important; }
a, .stMarkdown a, [data-testid="stMarkdownContainer"] a { background-image: linear-gradient(currentColor, currentColor); background-repeat: no-repeat; background-size: 0% 1px; background-position: 0 100%; transition: background-size 220ms ease-out, color 180ms ease-out !important; }
a:hover, a:focus, .stMarkdown a:hover, [data-testid="stMarkdownContainer"] a:hover { text-decoration: none !important; background-size: 100% 1px; }
[data-testid="stSelectbox"] [data-baseweb="select"] > div:hover { border-color: #1F63AD !important; box-shadow: 0 0 0 3px rgba(31,99,173,0.10) !important; }
[data-testid="stTextInput"] input:hover, [data-testid="stNumberInput"] input:hover, [data-testid="stDateInput"] input:hover { box-shadow: 0 0 0 3px rgba(31,99,173,0.10) !important; }
[data-testid="stCheckbox"] label:hover > div:first-of-type, [data-testid="stRadio"] [data-testid="stRadioOption"]:hover > div > div:first-of-type { border-color: #1F63AD !important; box-shadow: 0 0 0 3px rgba(31,99,173,0.14) !important; }
</style>"""

DARK_HOVER_CSS = r"""<style>
[data-testid="stMetric"]:hover, [data-testid="stExpander"]:hover,
[data-testid="stAlert"]:hover, [data-testid="stDataFrame"]:hover,
[data-testid="stTable"]:hover, [data-testid="stChatMessage"]:hover {
  border-color: #5aa2e6 !important;
  background-color: #1b2230 !important;
  box-shadow: 0 0 0 3px rgba(90,162,230,0.18), 0 8px 24px rgba(0,0,0,0.45) !important;
}
.stButton button:hover, [data-testid^="stBaseButton"]:hover,
[data-testid="stDownloadButton"] button:hover, [data-testid="stFormSubmitButton"] button:hover {
  background-color: #1b2230 !important;
  border-color: #5aa2e6 !important;
  color: #FFFFFF !important;
  box-shadow: 0 0 0 3px rgba(90,162,230,0.20), 0 6px 18px rgba(0,0,0,0.45) !important;
}
[data-testid="stBaseButton-primary"]:hover { background-color: #2a76c2 !important; border-color: #5aa2e6 !important; color: #FFFFFF !important; box-shadow: 0 0 0 3px rgba(90,162,230,0.28), 0 8px 22px rgba(0,0,0,0.50) !important; }
.stTabs [data-testid="stTab"]:hover { background-color: #1b2230 !important; box-shadow: inset 0 -2px 0 rgba(230,237,243,0.40) !important; }
.stTabs [data-testid="stTab"]:hover p { color: #FFFFFF !important; }
.stTabs [data-testid="stTab"][aria-selected="true"]:hover { background-color: #1b2230 !important; box-shadow: inset 0 -2px 0 #e6edf3 !important; }
[data-testid="stTable"] tbody tr:hover, [data-testid="stTable"] tbody tr:hover td { background-color: #1b2230 !important; }
[data-testid="stSelectbox"] [data-baseweb="select"] > div:hover { border-color: #5aa2e6 !important; box-shadow: 0 0 0 3px rgba(90,162,230,0.20) !important; }
[data-testid="stTextInput"] input:hover, [data-testid="stNumberInput"] input:hover, [data-testid="stDateInput"] input:hover { border-color: #8b949e !important; box-shadow: 0 0 0 3px rgba(90,162,230,0.20) !important; }
[data-testid="stCheckbox"] label:hover > div:first-of-type, [data-testid="stRadio"] [data-testid="stRadioOption"]:hover > div > div:first-of-type { border-color: #5aa2e6 !important; box-shadow: 0 0 0 3px rgba(90,162,230,0.22) !important; }
</style>"""


def theme_css(dark: bool, motion: bool = True) -> str:
    css = BASE_CSS + HIDE_MENU_CSS + (DARK_CSS if dark else "")
    narrow = ('<style>@media (max-width: 640px) { '
             '[data-testid="stTabs"] [role="tablist"] { flex-wrap: wrap !important; '
             'overflow-x: visible !important; } '
             '.stTabs [data-testid="stTab"] { flex-shrink: 0 !important; } }</style>')
    if not motion:
        return css + MOTION_OFF_CSS + narrow
    return css + HOVER_CSS + (DARK_HOVER_CSS if dark else "") + narrow

# Chart text colors. Light mode: dark text. Dark mode: light text.
# Every chart must use these. A chart with no font colors falls back to
# Plotly defaults, which are dark on the dark page.
def chart_colors(dark: bool) -> dict:
    if dark:
        return {"main": "#ffffff", "axis": "#ffffff", "hover_bg": "#161b22",
                "hover_bd": "#8b949e", "grid": "rgba(230,237,243,0.22)",
                "spike": "#ffffff"}
    return {"main": "#253247", "axis": "#5E6877", "hover_bg": "#ffffff",
            "hover_bd": "#E3E6EA", "grid": "#E6EAF0", "spike": "#253247"}


def apply_chart_theme(fig, dark: bool):
    """Force light text on every part of a chart in dark mode.

    Covers axis numbers, axis titles, legend, hover box, bar labels and
    annotations. Safe to call on any figure. Returns the figure.
    """
    col = chart_colors(dark)
    fig.update_layout(
        template="plotly_dark" if dark else "plotly_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=col["main"], size=11, family='Inter, sans-serif'),
        hoverlabel=dict(bgcolor=col["hover_bg"], bordercolor=col["hover_bd"],
                        font=dict(color=col["main"], size=12)),
        legend=dict(font=dict(color=col["main"], size=12)),
        xaxis=dict(tickfont=dict(color=col["axis"], size=10.5),
                   title_font=dict(color=col["axis"], size=12),
                   gridcolor=col["grid"],
                   showspikes=True, spikemode="across+toaxis",
                   spikecolor=col["spike"], spikethickness=1, spikedash="dot"),
        yaxis=dict(tickfont=dict(color=col["axis"], size=10.5),
                   title_font=dict(color=col["axis"], size=12),
                   gridcolor=col["grid"],
                   showspikes=True, spikemode="across+toaxis",
                   spikecolor=col["spike"], spikethickness=1, spikedash="dot"),
    )
    # Bar text (for example "+12%") and annotation text (price labels)
    # do not follow the layout font. Set them on each trace / shape.
    for trace in fig.data:
        if hasattr(trace, "textfont"):
            try:
                trace.textfont = dict(color=col["main"], size=12)
            except Exception:
                pass
    for shape in (fig.layout.shapes or []):
        if getattr(shape, "font", None) is not None:
            try:
                shape.font = dict(color=col["main"], size=12)
            except Exception:
                pass
    for ann in (fig.layout.annotations or []):
        try:
            ann.font = dict(color=col["main"], size=12)
        except Exception:
            pass
    return fig


def slice_history(hist, range_key: str, period_key: str):
    """Cut the price history to a range. Returns price, SMA 50 and SMA 200.

    The averages are built on daily closes first, then sampled with the price.
    That way both lines still show when each point is a week or a month.
    """
    full = hist.dropna()
    if full.empty:
        return full, full, full
    # Averages use all the history, so a short range still gets a full line.
    sma50 = full.rolling(50).mean()
    sma200 = full.rolling(200).mean()

    h = full
    last = h.index[-1]
    if range_key == "YTD":
        start = pd.Timestamp(year=last.year, month=1, day=1, tz=h.index.tz)
    elif range_key == "1Y":
        start = last - pd.Timedelta(days=365)
    elif range_key == "5Y":
        start = last - pd.Timedelta(days=365 * 5)
    else:
        start = None
    if start is not None:
        h = h[h.index >= start]
        sma50 = sma50[sma50.index >= start]
        sma200 = sma200[sma200.index >= start]

    if len(h) > 2 and period_key == "Weekly":
        rule = "W-FRI"
    elif len(h) > 2 and period_key == "Monthly":
        rule = "ME"
    else:
        rule = ""
    if rule:
        h = h.resample(rule).last().dropna()
        sma50 = sma50.resample(rule).last()
        sma200 = sma200.resample(rule).last()
    return h, sma50, sma200


# Like the SPY chart on stockanalysis.com: the price line takes the colour
# of the move over the range you are looking at. Up over the range is green,
# down is red, flat keeps the blue. The averages keep their own colours.
TREND_UP = "#00694A"
TREND_DOWN = "#B3261E"
TREND_FLAT = "#1F63AD"


def range_change(series):
    """Percent change from the first to the last point of a price series.

    Returns (kind, percent): kind is "up", "down" or "flat"; percent is
    the signed change, or None when there are fewer than two points.
    """
    try:
        clean = series.dropna() if series is not None else None
    except Exception:
        return "flat", None
    if clean is None or len(clean) < 2:
        return "flat", None
    start = float(clean.iloc[0])
    end = float(clean.iloc[-1])
    if start <= 0:
        return "flat", None
    pct = (end / start - 1) * 100
    if pct > 0:
        return "up", pct
    if pct < 0:
        return "down", pct
    return "flat", pct


def trend_line_color(kind: str) -> str:
    """Line colour for a range kind: green up, red down, blue flat."""
    return {"up": TREND_UP, "down": TREND_DOWN}.get(kind, TREND_FLAT)


def price_figure(c, dark=False, show_sma50=True, show_sma200=True, hist=None, sma50=None, sma200=None, intraday=False):
    h = c["hist"] if hist is None else hist
    if sma50 is None or sma200 is None:
        sliced, sma50, sma200 = slice_history(h, "Max", "Daily")
        h = sliced if hist is None else h

    # On intraday charts, equal spacing hides the closed-market gaps. Otherwise
    # the line draws a straight run from one day's close to the next open.
    def xs(series):
        return series.index.strftime("%b %d %H:%M") if intraday else series.index

    tickvals = ticktext = None
    if intraday:
        labels = h.index.strftime("%b %d %H:%M")
        days = h.index.strftime("%b %d")
        starts = [(labels[i], days[i]) for i in range(len(days)) if i == 0 or days[i] != days[i - 1]]
        max_labels = 6  # about what fits across a narrow chart without overlap
        if len(starts) > 1:
            if len(starts) > max_labels:
                step = -(-len(starts) // max_labels)  # round up
                starts = starts[::step]
            tickvals = [s[0] for s in starts]
            ticktext = [s[1] for s in starts]
        else:
            step = max(-(-len(labels) // max_labels), 1)
            tickvals = list(labels[::step])
            ticktext = list(h.index.strftime("%H:%M")[::step])

    _kind, _pct = range_change(h)
    _line = trend_line_color(_kind)
    _fill = {"#00694A": "rgba(0,105,74,0.10)",
             "#B3261E": "rgba(179,38,30,0.10)"}.get(_line, "rgba(31,99,173,0.10)")
    shown = [h] + [s for s, on in ((sma50, show_sma50), (sma200, show_sma200)) if on and s.notna().any()]
    lo, hi = min(float(s.min()) for s in shown), max(float(s.max()) for s in shown)
    pad = (hi - lo) * 0.06 or 1.0
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(x=xs(h), y=h, name="Price",
                   line=dict(width=2, color=({"#00694A": "#3FB96F", "#B3261E": "#F0705F", "#1F63AD": "#79B8FF"}.get(_line, _line) if dark else _line), shape="spline", smoothing=0.6),
                   fill="tozeroy", fillcolor=_fill)
    )
    if show_sma50 and sma50.notna().any():
        fig.add_trace(
            go.Scatter(x=xs(sma50), y=sma50, name="SMA 50",
                       line=dict(width=1.4, color="#1F63AD", shape="spline", smoothing=0.6))
        )
    if show_sma200 and sma200.notna().any():
        fig.add_trace(
            go.Scatter(x=xs(sma200), y=sma200, name="SMA 200",
                       line=dict(width=1.4, color="#5E6877", dash="dash", shape="spline", smoothing=0.6))
        )
    fig.update_layout(height=430, margin=dict(l=10, r=10, t=10, b=10), hovermode="x unified")
    apply_chart_theme(fig, dark)
    # Keep the price axis title and prefix after the theme step.
    fig.update_layout(
        xaxis=dict(showgrid=False, **(
            dict(type="category", tickmode="array", tickvals=tickvals,
                 ticktext=ticktext, tickangle=0) if intraday else {})),
        yaxis=dict(title=f"Price ({c['currency']})", range=[lo - pad, hi + pad],
                   tickprefix="$" if c["currency"] == "USD" else ""),
    )
    fig.update_layout(legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0))
    return fig


def football_figure(c, a, dark=False):
    names, lo, hi = [], [], []
    if a["sens"] is not None:
        names.append("DCF (WACC ±1%)")
        lo.append(float(a["sens"].values.min()))
        hi.append(float(a["sens"].values.max()))
    if a["implied"] is not None and a["implied"].notna().any():
        names.append("Peer multiples")
        lo.append(float(a["implied"].min()))
        hi.append(float(a["implied"].max()))
    if not names:
        return None

    fig = go.Figure(
        go.Bar(
            x=[h - l for l, h in zip(lo, hi)],
            y=names,
            base=lo,
            orientation="h",
            marker_color="#1F63AD",
            hovertemplate="%{y}: %{base:,.2f} to %{x:,.2f}<extra></extra>",
        )
    )
    _col = chart_colors(dark)
    fig.add_vline(
        x=c["price"], line_dash="dash",
        line_color="#ffffff" if dark else "black",
        annotation_text=f"Price {c['price']:,.2f}", annotation_position="top",
        annotation_font=dict(color=_col["main"], size=12),
    )
    fig.update_layout(height=300, margin=dict(l=10, r=10, t=40, b=10), showlegend=False)
    apply_chart_theme(fig, dark)
    fig.update_layout(xaxis=dict(
        title="Value per share",
        tickprefix="$" if c["currency"] == "USD" else ""))
    fig.update_layout(yaxis=dict(showgrid=False))
    return fig


# ---------- cached network work --------------------------------------------


@st.cache_data(show_spinner=False, ttl=86400)
def search_companies(query: str):
    return T.search_companies(query)


@st.cache_data(show_spinner=False, ttl=3600)
def related_tickers(symbol: str):
    return T.related_tickers(symbol)


@st.cache_data(show_spinner=False, ttl=86400)
def load_company_db():
    """Saved US company list: S&P 500, Russell 2000 and NASDAQ."""
    return CO.load()


INTRADAY_RANGES = {
    "1D": ("1d", "5m", "5 minutes"),
    "5D": ("5d", "30m", "30 minutes"),
    "1M": ("1mo", "1h", "hour"),
}


@st.cache_data(show_spinner=False, ttl=300)
def build_pdf(key: str, _c: dict, _a: dict, _assumptions: dict) -> bytes:
    """PDF bytes. The key makes the cache refresh when the page changes."""
    return R.build_report_pdf(_c, _a, _assumptions)


@st.cache_data(show_spinner=False, ttl=300)
def build_excel(key: str, _c: dict, _a: dict, _assumptions: dict) -> bytes:
    return MOD.build_model_xlsx(_c, _a, _assumptions)


@st.cache_data(show_spinner=False, ttl=1800)
def load_external_news(name: str):
    return TH.google_news(f"{name} stock", 8)


@st.cache_data(show_spinner=False, ttl=3600)
def load_congress_rows():
    """Congress STOCK Act trades (public CSV feed), refreshed hourly."""
    return CG.fetch_congress_rows()


@st.cache_data(show_spinner=False, ttl=60)
def load_kraken(ticker: str):
    """Kraken live price for a token, read once a minute. None if n/a.

    This is the same public price feed the kraken-cli tool uses
    (api.kraken.com/0/public/Ticker). No account, no key. Context only.
    """
    return KP.kraken_for(ticker)


@st.cache_data(show_spinner=False, ttl=3600)
def load_product(ticker: str, name: str):
    """The product behind a crypto token, read once an hour. None if n/a."""
    return CP.product_for(ticker, name)


@st.cache_data(show_spinner=False, ttl=86400)
def load_contracts(company_name: str, revenue):
    """Federal contract awards for one company (USAspending), daily."""
    return CG.contracts_for_company(company_name, revenue=revenue)


@st.cache_data(show_spinner=False, ttl=1800)
def load_macro_news(sector: str):
    return TH.macro_news(sector, 4)


@st.cache_data(show_spinner=False, ttl=3600)
def load_market_context():
    return TH.market_context()


@st.cache_data(show_spinner=False, ttl=60)
def load_intraday(ticker: str, period: str, interval: str):
    return T.fetch_intraday(ticker, period, interval)


@st.cache_data(show_spinner=False, ttl=86400)
def load_wiki(name: str) -> str:
    return T.wiki_summary(name)


@st.cache_data(show_spinner=False, ttl=86400)
def load_investor(website: str) -> dict:
    """The company's own investor relations page, read once a day."""
    return T.investor_page(website)


@st.cache_data(show_spinner=False, ttl=86400)
def load_materials(website: str) -> dict:
    """Investor decks, slides and shareholder material, read once a day."""
    return T.investor_materials(website)


def groq_key() -> str:
    """The Groq key. It lives on the server only: environment, .env or secrets.

    Nothing here is sent to the browser. The page sends a question and the
    server adds the key when it calls Groq.
    """
    key = os.environ.get("GROQ_API_KEY", "")
    if not key:
        try:
            key = st.secrets.get("GROQ_API_KEY", "")
        except Exception:
            key = ""
    return (key or "").strip()


def visitor_id() -> str:
    """A stable id for this visitor, used for the daily AI message limit."""
    if "visitor_id" not in st.session_state:
        vid = st.query_params.get("visitor") or uuid.uuid4().hex[:16]
        if not isinstance(vid, str):
            vid = uuid.uuid4().hex[:16]
        st.session_state.visitor_id = vid
        try:
            st.query_params["visitor"] = vid
        except Exception:
            pass
    return st.session_state.visitor_id


@st.cache_data(show_spinner=False, ttl=3600)
def load_ai_note(prompt: str, _key: str) -> dict:
    """One AI note per prompt and hour. The key is not cached."""
    return AI.ask(prompt, key=_key)


# ---------- backtest job ----------------------------------------------------
# The test reads ten 10-K filings and years of prices, so it can take a minute.
# The job runs in backtest.py (an imported module, so it survives page reruns)
# and the page polls it. The button shows progress instead of freezing.


def start_backtest(n: int, seed: int, as_of: str = "2018-06-29", check_on: str = "today") -> None:
    st.session_state.bt_job = BT.start_job(n, seed, as_of=as_of, check_on=check_on)


@st.cache_data(show_spinner=False, ttl=60)  # refresh quotes every minute
def load_company(ticker: str, offline: bool):
    return T.synthetic_company() if offline else T.fetch_live(ticker)


@st.cache_data(show_spinner=False, ttl=3600)
def load_tier_data():
    """Saved long-term tier list for every stock in the backtest pool."""
    return RK.load_saved()


@st.cache_data(show_spinner=False, ttl=86400)
def load_statement_ticker(ticker: str) -> dict:
    """Project 2: pull one ticker's statements into the 20-row input layout."""
    df = YF.from_yfinance(ticker)
    return {"df": df, "missing": list(df.attrs.get("missing", []))}


@st.cache_data(show_spinner=False, ttl=86400)
def refresh_tier_data(_nonce: int, force: bool = False):
    """Fetch live Yahoo data for the ranked stocks and rebuild the tiers.

    Returns a dict with keys: data, refreshed_at, updated, failed, used_fallback.
    On any failure it falls back to the saved snapshot and sets used_fallback.
    """
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        import build_rankings as BR
    except Exception as exc:
        _fallback = RK.load_saved()
        return {"data": _fallback, "refreshed_at": None, "updated": 0,
                "failed": [], "used_fallback": True, "error": f"import failed: {exc}"}
    try:
        tickers = sorted(set(BT.UNIVERSE))
        rows, skipped = BR.fetch_all(tickers)
        if len(rows) < 300:
            _fallback = RK.load_saved()
            return {"data": _fallback, "refreshed_at": None,
                    "updated": len(rows), "failed": list(skipped),
                    "used_fallback": True,
                    "error": f"only {len(rows)} usable rows (need 300)"}
        ranked = RK.rank_stocks(rows)
        if hasattr(ranked, "to_dict"):
            ranked = ranked.to_dict("records")
        ranked = [BR._jsonable(r) for r in ranked]
        from datetime import datetime, timezone
        payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source": "Yahoo Finance (yfinance) - live refresh",
            "pool": "backtest.UNIVERSE",
            "count": len(ranked),
            "skipped": skipped,
            "unranked": [{"ticker": t, "reason": "No longer listed, or Yahoo has no current data"} for t in skipped],
            "rows": ranked,
        }
        return {"data": payload,
                "refreshed_at": payload["generated_at"],
                "updated": len(rows), "failed": list(skipped),
                "used_fallback": False, "error": None}
    except Exception as exc:
        _fallback = RK.load_saved()
        return {"data": _fallback, "refreshed_at": None, "updated": 0,
                "failed": [], "used_fallback": True,
                "error": f"{type(exc).__name__}: {exc}"}


@st.cache_data(show_spinner=False, ttl=300)
def load_peers(peer_csv: str, offline: bool):
    if offline:
        return T.synthetic_peers()
    return T.live_peers(peer_csv.split(","))


# ---------- sidebar --------------------------------------------------------

with st.sidebar:
    st.header("Company")
    _dark_default = st.query_params.get("theme") == "dark"
    dark = st.toggle("Dark mode", value=_dark_default, key="dark_mode")
    if dark and st.query_params.get("theme") != "dark":
        st.query_params["theme"] = "dark"
    elif not dark and st.query_params.get("theme"):
        del st.query_params["theme"]
    motion = st.toggle("Smooth animations", value=True, help="Fade and slide when pages and boxes open. Turn off for instant changes.")
    offline = st.checkbox("Offline demo (invented data)", value=False, key="offline")

    auto_peers = st.checkbox("Find related peers automatically", value=True, disabled=offline)
    manual_peers = st.text_input(
        "Peer tickers", T.DEFAULT_PEERS, disabled=auto_peers or offline
    )


    st.header("Chart")
    range_choice = st.segmented_control("Chart range", ["1D", "5D", "1M", "YTD", "1Y", "5Y", "Max"],
                                    default="1Y", required=True, label_visibility="collapsed")
    short_range = range_choice in INTRADAY_RANGES
    period_choice = st.radio(
        "Each point", ["Daily", "Weekly", "Monthly"], index=0, horizontal=True,
        disabled=short_range,
        format_func={"Daily": "Day", "Weekly": "Week", "Monthly": "Month"}.get,
        help="Used for 5Y, 1Y, YTD and Max. The short ranges pick their own spacing.",
    )
    show_sma50 = st.checkbox("Show 50-day average", value=True)
    show_sma200 = st.checkbox("Show 200-day average", value=True)

    @st.cache_data(show_spinner=False, ttl=3600)
    def ten_year():
        import yfinance as yf
        return float(yf.Ticker("^TNX").history(period="5d")["Close"].dropna().iloc[-1]) / 100

    try:
        rf_now = round(ten_year(), 3)
    except Exception:
        rf_now = T.RF

    st.header("Assumptions")
    rf = st.slider("Risk-free rate (10y Treasury)", 0.0, 10.0, rf_now * 100, 0.1, format="%.1f%%") / 100
    erp = st.slider("Equity risk premium", 3.0, 8.0, T.ERP * 100, 0.25, format="%.1f%%") / 100
    g_term = st.slider("Terminal growth", 0.0, 4.0, T.G_TERM * 100, 0.25, format="%.2f%%") / 100
    cost_debt = st.slider("Cost of debt (pre-tax)", 0.0, 12.0, T.COST_DEBT * 100, 0.25, format="%.2f%%") / 100
    tax = st.slider("Tax rate", 0.0, 40.0, T.TAX * 100, 1.0, format="%.0f%%") / 100

st.markdown(theme_css(dark, motion), unsafe_allow_html=True)
# ---------- header row: logo, search and matches on one line (item 21) -----
logo, search, pick = st.columns([1.7, 2, 2], vertical_alignment="center")
logo.container(key="brand").markdown(
    '<span class="brand-left"><span class="brand-mark"><i></i><i></i></span>'
    '<span class="brand-word">Equity Research Terminal</span></span>', unsafe_allow_html=True)

matches: list = []
query = search.text_input(
    "Search a stock", "", key="stock", bind="query-params", disabled=offline,
    placeholder="Search a company or ticker", label_visibility="collapsed",
) or "Apple Inc."
if not offline:
    _db = load_company_db()
    _db_hits = CO.search(_db, query, limit=8)
    with st.spinner("Searching..."):
        try:
            matches = search_companies(query)
        except Exception:
            matches = []
    if not matches and not _db_hits.empty:
        # Yahoo search can miss small or newly listed names. Fall back to the
        # saved US company list so every database ticker can be found.
        matches = [CO.as_match(r) for r in _db_hits.to_dict("records")]
    elif not matches:
        st.warning("Yahoo did not answer. Press Enter to try again.")
        st.stop()
    if query and not matches:
        st.warning(f'No company matched "{query}". Try the full name.')
    elif len(matches) > 1:
        labels = [f"{m['symbol']} — {m['name']} · {m['exchange']}" for m in matches]
        chosen = pick.selectbox("Matches", labels, index=0, label_visibility="collapsed")
        matches = [matches[labels.index(chosen)]]

    # Company list view: search any US ticker or name, then open it.
    with st.expander(f"US company list — {len(_db):,} companies (S&P 500, Russell 2000, NASDAQ)"):
        _db_q = st.text_input(
            "Find by ticker or company name", "", key="db_q",
            placeholder="e.g. BRK-B, Coca-Cola",
        ).strip()
        _db_shown = CO.search(_db, _db_q, limit=250) if _db_q else _db
        if _db_q and _db_shown.empty:
            st.info(f'No company in the list matched "{_db_q}".')
        elif _db_q:
            _db_labels = [
                f"{r['ticker']} — {r['company_name']} · {r['exchange']}"
                for _, r in _db_shown.iterrows()
            ]
            _db_pick = st.selectbox("Pick a company", _db_labels, key="db_pick")
            _db_tkr = _db_shown.iloc[_db_labels.index(_db_pick)]["ticker"]

            def _open_db_company(tkr: str) -> None:
                # The header search widget is bound to query-params, so set the
                # widget value only. Streamlit updates the URL itself.
                st.session_state["stock"] = tkr

            st.button("Open this company", key="db_open", on_click=_open_db_company, args=(_db_tkr,))
        st.caption(
            f"Showing {len(_db_shown):,} of {len(_db):,} companies. "
            "Type a ticker or name and press Enter, pick a company, then open it. "
            "Lists: S&P 500, Russell 2000 (IWM) and NASDAQ."
        )
        _db_rows = "".join(
            "<tr>"
            f"<td class='db-t'>{html.escape(str(r['Ticker']))}</td>"
            f"<td>{html.escape(str(r['Company']))}</td>"
            f"<td class='db-e'>{html.escape(str(r['Exchange']))}</td>"
            f"<td class='db-e'>{html.escape(str(r['Lists']))}</td>"
            "</tr>"
            for _, r in CO.display(_db_shown).iterrows()
        )
        st.markdown(
            "<div class='db-wrap'><table class='db-table'>"
            "<thead><tr><th>Ticker</th><th>Company</th><th>Exchange</th><th>Lists</th></tr></thead>"
            f"<tbody>{_db_rows}</tbody></table></div>",
            unsafe_allow_html=True,
        )



# ---------- load -----------------------------------------------------------

if offline:
    c = load_company("DEMO", True)
    symbol = "DEMO"
    matched = None
elif not matches:
    st.title("Equity Research Terminal")
    st.info("Use the US company list above or the search box at the top to pick a company.")
    st.stop()
else:
    matched = matches[0]
    symbol = matched["symbol"]

# Clear stale company state before a new ticker loads, so tiles and the ticker
# box can never show two different companies at once.
_previous_symbol = st.session_state.get("_loaded_symbol")
if _previous_symbol is not None and _previous_symbol != symbol:
    for _key in list(st.session_state.keys()):
        if _key.startswith("g0") or _key.startswith("fade") or _key in ("chat_for",):
            del st.session_state[_key]
    st.session_state["_loading_symbol"] = symbol

try:
    with st.spinner("Loading statements..."):
        if not offline:
            c = load_company(symbol, False)
            c = {**c, "wiki": load_wiki(c["name"])}
            c = {**c, "investor": load_investor(c.get("website", ""))}
            c = {**c, "materials": load_materials(c.get("website", ""))}
except Exception as exc:
    st.title("Equity Research Terminal")
    st.error(f"Could not load {symbol}: {exc}")
    st.stop()

# The loaded company is the only source of truth for the tiles and the ticker box.
st.session_state["_loaded_symbol"] = c.get("ticker", symbol)
try:
    if st.session_state.get("stock") != c.get("ticker", symbol):
        st.session_state["stock"] = c.get("ticker", symbol)
except Exception:
    pass
try:
    if st.query_params.get("stock") != c.get("ticker", symbol):
        st.query_params["stock"] = c.get("ticker", symbol)
except Exception:
    pass

if offline:
    peers = load_peers("", True)
    peer_names = list(T.synthetic_peers().index)
elif auto_peers:
    peer_names = [] if symbol.endswith("-USD") else related_tickers(symbol) or T.DEFAULT_PEERS.split(",")
    peers = load_peers(",".join(peer_names), False)
else:
    peer_names = [p.strip().upper() for p in manual_peers.split(",") if p.strip()]
    peers = load_peers(",".join(peer_names), False)

# Runtime assumptions override the module constants.
own = round(T.own_growth(c) * 100)
with st.sidebar:
    g0 = st.slider("Year-1 FCF growth", 0, 25, own, format="%d%%", key="g0" + c["ticker"]) / 100
    fade = st.slider("Growth fade per year", 0.0, 6.0, max(own - 3, 0) / 4, 0.25,
                     format="%.2f%%", key="fade" + c["ticker"]) / 100
growth_path = [max(g0 - fade * i, 0.0) for i in range(5)]
c = {**c, "fcf0": T.usual_cash(c)}

a = T.analyse(c, peers if len(peers) else None, growth_path=growth_path,
              rf=rf, erp=erp, g_term=g_term, tax=tax, cost_debt=cost_debt)
d = a["dcf"]

external_news = [] if offline else load_external_news(c["name"])
macro = load_market_context()
case = TH.build_thesis(c, a, external_news, ctx=macro)

# Congress trades + government contracts. Context only: these do not change
# the score or the Long/Short call. They show if Congress agrees with it.
def _fmt_usd(x) -> str:
    try:
        x = float(x or 0)
    except (TypeError, ValueError):
        return "n/a"
    sign = "-" if x < 0 else ""
    ax = abs(x)
    if ax >= 1e9:
        return f"{sign}{ax / 1e9:,.2f} billion USD"
    if ax >= 1e6:
        return f"{sign}{ax / 1e6:,.1f} million USD"
    if ax >= 1e3:
        return f"{sign}{ax / 1e3:,.0f} thousand USD"
    return f"{sign}{ax:,.0f} USD"

if offline:
    pol = {"ok": False, "error": "off in the offline demo"}
    contracts = {"ok": False, "error": "off in the offline demo"}
else:
    try:
        _rows = load_congress_rows()
        pol = CG.summarize(_rows, c.get("ticker", ""), case.get("stance", "Long"))
        pol["ok"] = bool(_rows)
        if not _rows:
            pol["error"] = "the trades feed could not be reached"
    except Exception as exc:
        pol = {"ok": False, "error": f"trades check failed ({type(exc).__name__})"}
    try:
        contracts = load_contracts(c.get("name", ""), c.get("revenue"))
    except Exception as exc:
        contracts = {"ok": False, "error": f"contracts check failed ({type(exc).__name__})"}
case["congress"] = pol
case["contracts"] = contracts

# Crypto token: research the product behind it (for example PURR sits on
# Hyperliquid). Context only: it never changes the score or the call.
product = None
if not offline:
    try:
        product = load_product(c.get("ticker", ""), c.get("name", ""))
    except Exception as exc:
        product = {"ok": False, "error": f"product check failed ({type(exc).__name__})"}
case["product"] = product

# Kraken (like kraken-cli): a second live price check for crypto tokens.
# Context only: it never changes the score or the call.
kraken_line = None
try:
    kraken_line = load_kraken(c.get("ticker", ""))
except Exception:
    kraken_line = None
case["kraken"] = kraken_line

label = "Strong" if case["score"] >= 4 else "Weak" if case["score"] <= -2 else "Neutral"

# ---------- header ---------------------------------------------------------

place = " · ".join(x for x in (c["ticker"], c.get("exchange"), c.get("sector")) if x)
st.markdown(f"## {c['name']} <small>{place}</small>", unsafe_allow_html=True)
price, year, pe, comps = c["price"], c["hist"].tail(252), a["ratios"]["P/E"], a.get("comps")
value = d["value_per_share"] if d else None
plain = dict(delta_color="off", delta_arrow="off")
cards = st.columns(5)
_today_kind, _today_pct = range_change(year)
_today_delta = f"{_today_pct / 100:+.2%}" if _today_pct is not None else None
cards[0].metric("Price", f"{price:,.2f} {c['currency']}", _today_delta,
                delta_description="today" if _today_delta else None)
cards[1].metric("Our view", label, f"score {case['score']:+d}", **plain)
cards[2].metric("DCF value", f"{value:,.0f}" if d else "n/a",
                f"{value / price - 1:+.0%}" if d else None,
                delta_description="vs price" if d else None)
cards[3].metric("P/E", f"{pe:,.1f}" if (isinstance(pe,(int,float)) and pe > 0) else "n/a",
                f"peers {comps['P/E'].median():,.1f}" if comps is not None else None, **plain)
cards[4].metric("52-week range", f"{year.min():,.0f} to {year.max():,.0f}",
                f"{price / year.max() - 1:+.0%}", delta_description="from the high", **plain)

_kr = case.get("kraken") or {}
if _kr and _kr.get("ok"):
    st.caption(
        f"Second live price check, Kraken ({_kr.get('pair', '')}): "
        f"{_kr.get('price_fmt', '')}, 24h "
        f"{_kr.get('change_24h') if isinstance(_kr.get('change_24h'), (int, float)) else 'n/a'}%. "
        f"Same live feed the kraken-cli tool uses. The call on this page uses Yahoo data. "
        f"Context only: it does not change the score or the Long/Avoid call."
    )
elif _kr and _kr.get("ok") is False:
    st.caption(f"Kraken live price check: not available ({_kr.get('error', 'no data')}).")

if d is not None and d["tv_share_of_ev"] > 0.75:
    st.warning(
        "Terminal value is more than 75% of enterprise value. The answer rests mostly "
        "on long-run assumptions, not the next five years."
    )
if d is None:
    st.info(f"{a['note']} Showing prices, ratios and peer multiples instead.")
if not offline:
    as_of = c["hist"].index[-1]
    st.caption(f"Yahoo Finance, {as_of:%d %b %Y}, up to 15 minutes old · "
               f"Peers: {', '.join(peers.index) if len(peers) else 'none loaded'}")

PAGE = os.environ.get("ERT_PAGE", "overview").strip().lower()
if PAGE == "overview":
    _tab_list = st.tabs(["Overview", "Company"])
    tab1, tab3 = _tab_list[0], _tab_list[1]
    tab2 = tab4 = tab5 = tab6 = tab7 = tab8 = tab9 = tab10 = None
elif PAGE == "research":
    _tab_list = st.tabs(["Investment case", "DCF", "Sensitivity", "Comps", "Tear sheet"])
    tab2, tab4, tab5, tab6, tab7 = _tab_list
    tab1 = tab3 = tab8 = tab9 = tab10 = None
else:
    _tab_list = st.tabs(["Backtest", "Tier list", "Statement engine"])
    tab8, tab9, tab10 = _tab_list[0], _tab_list[1], _tab_list[2]
    tab1 = tab2 = tab3 = tab4 = tab5 = tab6 = tab7 = None

if tab1 is not None:
    with tab1:
        intraday_note = ""
        if short_range and not offline:
            period, interval, spacing = INTRADAY_RANGES[range_choice]
            try:
                chart_hist = load_intraday(c["ticker"], period, interval)
            except Exception as exc:
                st.warning(f"No intraday data for {c['ticker']}: {exc} Showing daily prices instead.")
                chart_hist = c["hist"].tail(1)
                spacing = "day"
            chart_sma50 = chart_hist.rolling(50).mean()
            chart_sma200 = chart_hist.rolling(200).mean()
            unit = spacing
            intraday_note = (
                f" Intraday prices can be delayed. Average lines use 50 and 200 points of "
                f"this chart, so each is about 50 or 200 {spacing} of trading. A line does "
                "not appear when the chart has fewer points than that."
            )
        else:
            chart_hist, chart_sma50, chart_sma200 = slice_history(
                c["hist"], "5Y" if short_range else range_choice, period_choice
            )
            unit = {"Daily": "day", "Weekly": "week", "Monthly": "month"}[period_choice]

        _rkind, _rpct = range_change(chart_hist)
        if _rpct is not None:
            _arrow = "▲" if _rkind == "up" else "▼" if _rkind == "down" else "■"
            if dark:
                _rcolor = {"up": "#3fb96f", "down": "#f0705f"}.get(_rkind, "#79b8ff")
            else:
                _rcolor = {"up": "#00694A", "down": "#B3261E"}.get(_rkind, "#1F63AD")
            st.markdown(
                f'<span style="color:{_rcolor};font-weight:700;font-size:1.05rem">'
                f"{_arrow} {_rkind.capitalize()} {_rpct:+.2f}% over this {range_choice} range"
                f"</span> <span style='opacity:.75'>(first price to last price shown)</span>",
                unsafe_allow_html=True,
            )
        lines_on = [n for n, on in (("50-day", show_sma50), ("200-day", show_sma200)) if on]
        st.caption(
            (
                f"Price with " + " and ".join(lines_on) + f" moving averages, one point per {unit}."
                if lines_on
                else f"Price only, one point per {unit}. Moving averages are off."
            )
        )
        if intraday_note:
            st.caption(intraday_note)
        _price_html = LWC.price_chart_html(
            c, dark=dark, show_sma50=show_sma50, show_sma200=show_sma200,
            hist=chart_hist, sma50=chart_sma50, sma200=chart_sma200,
            intraday=short_range and not offline,
        )
        LWC.embed(_price_html, LWC.PRICE_HEIGHT)
        st.subheader("Key ratios")
        money_keys = {"Market cap", "Enterprise value"}
        pct_keys = {"EBITDA margin", "Net margin", "ROE"}
        ratio_rows = []
        for name, value in a["ratios"].items():
            if name in money_keys:
                shown = T.fmt_money(value, c["currency"])
            elif value is None or pd.isna(value):
                shown = "n/a"
            elif name in pct_keys:
                shown = f"{value:.0%}"
            else:
                shown = f"{value:,.1f}"
            ratio_rows.append({"Ratio": name, "Value": shown})
        st.table(pd.DataFrame(ratio_rows), hide_index=True)

if tab2 is not None:
    with tab2:
        st.subheader("Investment case")
        st.caption(case["note"])

        m1, m2, m3 = st.columns(3)
        m1.metric("View from the data", label, f"score {case['score']:+d}", delta_color="off", delta_arrow="off")
        m2.metric("Confidence", case["confidence"], "fewer checks or no DCF" if case["confidence"] == "low" else None)
        m3.metric("News tone", f"{case['tone']:+.2f}", "positive minus negative words",
                  delta_color="off", delta_arrow="off")

        st.caption(case["balance"] + " " + case["tiebreak"])
        _mkt = case.get("market") or {}
        if _mkt:
            _mreg = _mkt.get("regime", "unknown")
            if _mreg == "good":
                st.success(f"**{_mkt.get('label', 'Market check')}**: {_mkt.get('detail', '')} Longs come first here.")
            elif _mreg == "bad":
                st.error(f"**{_mkt.get('label', 'Market check')}**: {_mkt.get('detail', '')} Weak longs can become avoid calls here.")
            else:
                st.info(f"**{_mkt.get('label', 'Market check')}**: {_mkt.get('detail', '')}")
        if case.get("macro_note"):
            st.caption(case["macro_note"])
        _hor = case.get("horizon") or {}
        if _hor:
            st.info(
                f"**Long term (10 years): {_hor.get('horizon', '')}.** "
                f"{_hor.get('hold', '')} {_hor.get('reason', '')}"
            )
        if case["gate"]:
            st.warning(case["gate"])
        # Why Long or Why Avoid: score first, then the top reasons in plain words.
        _why = case.get("why") or {}
        if _why:
            _headline = _why.get("headline", f"{case['stance']} ({case['score']:+d})")
            st.subheader(f"Why {_headline}?")
            st.caption(_why.get("score_line", f"Score {case['score']:+d}."))
            if _why.get("summary"):
                st.write(_why["summary"])
            _c1, _c2 = st.columns(2)
            with _c1:
                st.markdown(f"**For {case['stance'].lower()}**")
                for _r in (_why.get("for_call") or []):
                    st.markdown(f"- {_r}")
                if not _why.get("for_call"):
                    st.markdown("- No single check is strong.")
            with _c2:
                st.markdown("**Against it**")
                for _r in (_why.get("against_call") or []):
                    st.markdown(f"- {_r}")
                if not _why.get("against_call"):
                    st.markdown("- Nothing strong points the other way.")
        if case["stance"] == "Long":
            st.success(
                "The data points to a long call. This is a rules-based view from the "
                "numbers on this page, not a promise."
            )
        else:
            st.error(
                "The data points to an avoid call. This is a rules-based view from "
                "the numbers on this page, not a promise."
            )
            st.info(
                "**Long-term view:** An avoid call means this stock is not one of the "
                "best long-term longs today. The business is weak, fading or too "
                "expensive for now. Most companies can recover over time, so check "
                "again later. This tool is long-only: it looks for undervalued "
                "stocks that can rise over 5 to 10 years."
            )

        st.subheader("Congress trades and government contracts")
        st.caption(
            "Context only. This does not change the score or the call. Congress "
            "reports trades in ranges (for example $1,001 to $15,000) and can "
            "report up to 45 days late. Money below uses the middle of each "
            "range. A report proves a trade was reported. It does not prove why."
        )
        _pol = case.get("congress") or {}
        _con = case.get("contracts") or {}
        _cc1, _cc2 = st.columns(2)
        with _cc1:
            st.markdown("**Do Congress members agree with our call?**")
            if _pol.get("ok") is False:
                st.caption(f"Congress trades: {_pol.get('error', 'not available')}.")
            else:
                st.write(_pol.get("verdict", "No data."))
                if _pol.get("side_line"):
                    st.markdown(f"**{_pol['side_line']}**")
                st.caption(
                    f"Last 90 days: {_pol.get('buys_90d', 0)} buys for "
                    f"{_fmt_usd(_pol.get('buy_mid_90d', 0))}, {_pol.get('sells_90d', 0)} sells for "
                    f"{_fmt_usd(_pol.get('sell_mid_90d', 0))}, "
                    f"net {_fmt_usd(_pol.get('net_mid_90d', 0))} (range middles). "
                    f"{_pol.get('members_count', 0)} members traded. "
                    f"Options trades in 90 days: {_pol.get('options_90d', 0)} (counted apart). "
                    f"All trades in the feed: {_pol.get('all_buys', 0)} buys for "
                    f"{_fmt_usd(_pol.get('all_buy_mid', 0))}, {_pol.get('all_sells', 0)} sells for "
                    f"{_fmt_usd(_pol.get('all_sell_mid', 0))}."
                )
                for _nm, _nt in (_pol.get("notable") or {}).items():
                    _lead = (_nt.get("side_line") or "").split(".")[0]
                    st.markdown(
                        f"- **{_nm}:** {_nt.get('buys', 0)} buys for "
                        f"{_fmt_usd(_nt.get('buy_mid', 0))}, {_nt.get('sells', 0)} sells for "
                        f"{_fmt_usd(_nt.get('sell_mid', 0))} in the last 90 days, "
                        f"net {_fmt_usd(_nt.get('net_mid', 0))}."
                        + (f" {_lead}." if _lead else "")
                    )
                if _pol.get("members_90d"):
                    st.caption("Members who traded (90 days): " + ", ".join(_pol["members_90d"][:12]))
                _recent = (_pol.get("trades") or [])[:10]
                if _recent:
                    st.markdown("**Recent trades (shares)**")
                    for _tr in _recent:
                        _when = _tr.get("trade_date")
                        st.markdown(
                            f"- {_tr.get('person', '')} ({_tr.get('chamber', '')}): "
                            f"{'bought' if _tr.get('side') == 'buy' else 'sold'} "
                            f"{_tr.get('amount_range', '') or 'range n/a'} on "
                            f"{_when.isoformat() if _when else 'date n/a'}"
                            + (f" ([filing]({_tr['url']}))" if _tr.get("url") else "")
                        )
        with _cc2:
            st.markdown("**Government contracts (last 3 years)**")
            if not _con.get("ok"):
                st.caption(f"Contracts: {_con.get('error', 'not available')}.")
            elif _con.get("count", 0) == 0:
                st.write("No federal contract awards found for this company in the last 3 years.")
            else:
                st.write(
                    f"{_con.get('count', 0)} largest awards found for {_con.get('recipient', '')}, "
                    f"total {_fmt_usd(_con.get('total', 0))} promised."
                )
                if _con.get("revenue_share") is not None:
                    st.caption(
                        f"That total is {_con['revenue_share']:.1%} of one year of revenue. "
                        "Award money is promised money. It is not all paid yet."
                    )
                if _con.get("agencies"):
                    st.caption("Top agencies: " + ", ".join(f"{n} ({k})" for n, k in _con["agencies"]))
                for _aw in (_con.get("awards") or [])[:8]:
                    st.markdown(
                        f"- {_fmt_usd(_aw.get('amount', 0))} · {_aw.get('agency', '')} · "
                        f"{_aw.get('start_date', '')} · {_aw.get('award_id', '')}"
                    )
                st.caption("Source: USAspending.gov (official US government spending site).")

        # Crypto token: the product behind the token, with its own money numbers.
        _prod = case.get("product")
        if _prod:
            st.subheader(_prod.get("title", "Product behind this token"))
            if _prod.get("ok") is False:
                st.caption(f"Product research: {_prod.get('error', 'not available')}.")
            else:
                st.caption(_prod.get("intro", ""))
                _pc1, _pc2, _pc3 = st.columns(3)
                _pc1.metric("Value locked (TVL)", _fmt_usd(_prod.get("tvl")))
                _pc2.metric("Fees, last 30 days", _fmt_usd(_prod.get("fees_30d")))
                _pc3.metric("Protocol revenue, 30d", _fmt_usd(_prod.get("revenue_30d")))
                st.caption(
                    f"Fees last 24 hours {_fmt_usd(_prod.get('fees_24h'))} · "
                    f"last 7 days {_fmt_usd(_prod.get('fees_7d'))} · "
                    f"all time {_fmt_usd(_prod.get('fees_all_time'))} · "
                    f"daily revenue {_fmt_usd(_prod.get('revenue_24h'))} (last 24h)."
                )
                _tvl_trend = _prod.get("tvl_trend")
                if _tvl_trend:
                    st.write(
                        f"**Value locked trend:** {_tvl_trend.get('label', '')} "
                        f"({_tvl_trend.get('from', '')} → {_tvl_trend.get('to', '')}, "
                        f"{_tvl_trend.get('change_pct', 0):+.1f}%)."
                    )
                st.write(
                    "**Revenue trend:** "
                    + (f"fees grew {_prod['fees_change_pct']:+.1f}% over 30 days."
                       if _prod.get("fees_change_pct") is not None else "not enough data.")
                )
                _fv = _prod.get("fee_value_ratio")
                if _fv is not None:
                    st.caption(
                        f"Fees (30 days) are {_fv:.1%} of the value locked in the product. "
                        "Fees are what users pay the product. Revenue is the part the "
                        "product keeps."
                    )
                st.caption(
                    f"{_prod.get('link_note', '')} Source: DefiLlama (free, no key). "
                    f"Money in USD. Read once an hour."
                )
                if _prod.get("url"):
                    st.caption(f"[Open the product ({_prod.get('name','')}) on DefiLlama]({_prod['url']})")

        st.subheader("AI research note")
        ai_key = groq_key()
        if offline:
            st.info("The AI note is off in the offline demo. It needs live data.")
        elif not AI.available(ai_key):
            st.info(
                "The AI note is off because GROQ_API_KEY is not set on the server. "
                f"Make a key at {AI.KEY_PAGE} and add it to the server environment or "
                "to .env. The long or avoid call above still works without it. The "
                "note reads only the data on this page; it does not browse the web."
            )
        else:
            with st.spinner("The AI helper is reading the numbers, the headlines and the investor page..."):
                note = load_ai_note(AI.build_prompt(case, c, a), ai_key)
            if note.get("ok"):
                st.markdown(note["text"])
                st.caption(
                    f"Written by the AI helper ({note.get('model', AI.model())}) from the "
                    "data on this page. It looks for undervalued stocks that can rise "
                    "over the next 5 to 10 years, and it is long-only. It does not "
                    "browse the web, so it can miss news. It can be wrong. Not "
                    "financial advice."
                )
            else:
                st.warning(note.get("error", "The AI note failed. The rules call above still works."))

        st.subheader("Ask the research assistant")
        st.caption(
            "Ask about the numbers, the score card, the company's own plan or its "
            "long-term upside. The assistant looks for undervalued long-term longs "
            "and is long-only. It reads only the data on this page. It is a research "
            "helper, not a financial adviser, and its answer is not financial advice."
        )
        if offline:
            st.info("The AI assistant is off in the offline demo.")
        elif not AI.available(ai_key):
            st.info(
                "The AI assistant is off because GROQ_API_KEY is not set on the "
                f"server. Make a key at {AI.KEY_PAGE} and add it to the server "
                "environment or to .env."
            )
        else:
            if st.session_state.get("chat_for") != c["ticker"]:
                st.session_state.chat_for = c["ticker"]
                st.session_state.ai_chat = []
            history = st.session_state.ai_chat
            for turn in history:
                with st.chat_message(turn["role"]):
                    st.markdown(turn["content"])

            visitor = visitor_id()
            left = LIM.status(visitor)
            st.caption(f"AI messages left today: {left['remaining']} of {left['limit']}.")
            if not left["allowed"]:
                st.warning(LIM.limit_message(left))

            with st.form("ask_ai", clear_on_submit=True):
                question = st.text_input(
                    "Your question", placeholder="e.g. Is the revenue trend getting worse?"
                )
                asked = st.form_submit_button("Ask")

            if asked and question.strip():
                gate = LIM.take(visitor)
                if not gate["allowed"]:
                    st.warning(LIM.limit_message(gate))
                else:
                    history.append({"role": "user", "content": question.strip()})
                    with st.chat_message("user"):
                        st.markdown(question.strip())
                    with st.spinner("The AI helper is reading the page data..."):
                        reply = AI.chat(
                            question, case, c, a, history=history[:-1], key=ai_key
                        )
                    if reply.get("ok"):
                        history.append({"role": "assistant", "content": reply["text"]})
                        with st.chat_message("assistant"):
                            st.markdown(reply["text"])
                        st.caption("AI view from the data on this page. Not financial advice.")
                    else:
                        history.pop()  # no answer, so do not keep the question
                        st.warning(reply.get("error", "The AI answer failed. Try again."))
                    st.caption(
                        f"AI messages left today: {gate['remaining']} of {gate['limit']}."
                    )

        st.subheader("Score card")
        st.caption(
            "Each row adds points. A total above -2 is a long call. A total of -2 or "
            "less is an avoid call: not one of the best long-term longs. A stable, "
            "large company becomes an avoid call only when revenue and the share price "
            "are both falling hard. Size adds no points: big is not the same as safe. "
            "Every row here is scored. Macro and sector headlines are not in this "
            "table; they are shown lower down and are not scored."
        )
        st.table(pd.DataFrame(case["factors"]))

        st.subheader("Company outlook and plans (scored)")
        mat = case.get("materials") or {}
        if mat.get("outlook"):
            st.caption(
                "These are the company's own words, from its investor slides, prepared "
                "remarks or shareholder letter. The tone is one row on the score card "
                "(\"Company outlook (investor decks)\"), so it counts in the call. They "
                "are a plan, not a fact."
            )
            for point in mat["outlook"][:5]:
                st.markdown(f"- {point}")
            if mat.get("documents"):
                st.markdown(
                    "**Sources:** " + " · ".join(
                        f"[{d['kind']}: {d['title']}]({d['url']})" for d in mat["documents"]
                    )
                )
        else:
            st.info(
                "No investor presentation or shareholder material could be read for "
                "this company. Some sites block automatic readers, and not every company "
                "posts slides. The call still uses the numbers, headlines and the "
                "investor page."
            )

        st.subheader("Sector, size and what it sells")
        b = case["business"]
        s1, s2, s3 = st.columns(3)
        s1.metric("Sector", b["sector"] or "n/a", b["industry"] or None)
        s2.metric("Demand in a downturn", b["demand"])
        s3.metric(
            "Market cap",
            f"{case['sector']['market_cap'] / 1e9:,.0f}bn" if case["sector"]["market_cap"] else "n/a",
            case["sector"]["size"],
        )
        st.markdown(f"- **Why this sector:** {b['reason']}.")
        if b["growth"] is not None:
            st.markdown(f"- **Revenue growth now:** {b['growth']:+.1%} against last year.")
        if b["implied_growth"] is not None:
            st.markdown(
                f"- **Profit growth analysts expect:** {b['implied_growth']:+.0%} over the next year."
            )

        h = case.get("health") or {}
        if h:
            st.subheader("Is the business still winning?")
            h1, h2, h3 = st.columns(3)
            h1.metric("Business trend", h.get("business", "n/a"))
            h2.metric("Stock trend", h.get("stock", "n/a"))
            h3.metric("Decline score", f"{h.get('decline', 0):+d}", "0 means no decline")
            st.caption(h.get("note", ""))
            st.caption(
                "A steady brand such as Coca-Cola sells more each year and the stock "
                "keeps up. A former champion such as Nike can be one of the largest "
                "companies in the world and still lose most of its value. This tool "
                "scores that difference. It cannot measure the good or harm a company "
                "does in the world, so read that part yourself."
            )

        if b["summary"]:
            with st.expander("What the company sells"):
                st.write(b["summary"][:1200])

        st.subheader("Macro and sector news")
        st.info(
            "**These headlines are shown only. They are not scored.** They do not add "
            "or take points, and they do not change the long or avoid call. They are "
            "here so you can read the background yourself. The call comes from the "
            "score card above, where the only headline check is the company news tone."
        )
        news_macro = load_macro_news(b["sector"])
        mc1, mc2 = st.columns(2)
        with mc1:
            st.markdown("**Macro**")
            for item in (news_macro.get("macro") or [])[:3]:
                st.markdown(f"- [{item['title']}]({item['url']}) · *{item['publisher']}*")
        with mc2:
            st.markdown(f"**{b['sector'] or 'Sector'}**")
            for item in (news_macro.get("sector") or [])[:3]:
                st.markdown(f"- [{item['title']}]({item['url']}) · *{item['publisher']}*")
        st.caption(
            "Google News. Shown for context, not scored. Read them; the tool does not "
            "count them."
        )

        st.subheader("Value: forward and trailing P/E")
        v = case["value"]
        v1, v2, v3, v4 = st.columns(4)
        v1.metric("Trailing P/E", f"{v['trailing']:.1f}x" if v["trailing"] is not None else "n/a")
        v2.metric("Forward P/E", f"{v['forward']:.1f}x" if v["forward"] is not None else "n/a")
        v3.metric(
            "Profit expected",
            f"{v['implied_growth']:+.0%}" if v["implied_growth"] is not None else "n/a",
            help="From the gap between the trailing and forward P/E.",
        )
        v4.metric("Peer median P/E", f"{v['peer']:.1f}x" if v["peer"] is not None else "n/a")
        for note in v["notes"]:
            st.markdown(f"- {note}")
        st.info(v["verdict"])
        st.caption(
            "A low multiple can mean cheap. It can also mean the market expects profit to "
            "fall. Read the trailing and forward numbers together."
        )

        left, right = st.columns(2)
        with left:
            st.markdown("**Upside: what supports a higher price**")
            if case["upside"]:
                for item in case["upside"]:
                    st.markdown(f"- {item}")
            else:
                st.markdown("- No strong upside point in the data.")
            st.markdown("**Why it could succeed**")
            if case["succeed"]:
                for item in case["succeed"]:
                    st.markdown(f"- {item}")
            else:
                st.markdown("- No clear success driver in the data.")

        with right:
            st.markdown("**Downside: what argues for a lower price**")
            if case["downside"]:
                for item in case["downside"]:
                    st.markdown(f"- {item}")
            else:
                st.markdown("- No strong downside point in the data.")
            st.markdown("**Why it could fail**")
            if case["fail"]:
                for item in case["fail"]:
                    st.markdown(f"- {item}")
            else:
                st.markdown("- No specific failure case in the data.")

        st.subheader("Risks")
        for item in case["risks"]:
            st.markdown(f"- {item}")

        st.subheader("Market background")
        if case["macro"]:
            for item in case["macro"]:
                st.markdown(f"- {item}")
        _br = case.get("market_breadth") or {}
        if _br.get("label_detail"):
            st.caption(f"Breadth check (6 market signs): {_br['label_detail']} "
                       f"Good votes: {_br.get('votes_good')}, bad votes: {_br.get('votes_bad')}. "
                       "Breadth can settle a mixed market. It cannot flip a clear good or bad market.")
        else:
            st.markdown("- Market data is not available right now.")
        st.caption(
            "Rates matter for every model here: a higher 10-year yield raises the discount "
            "rate and lowers the DCF value."
        )

        if case["news"]:
            st.subheader("Headlines used")
            for item in case["news"][:6]:
                line = f"- [{item['title']}]({item['url']})" if item.get("url") else f"- {item['title']}"
                meta = " · ".join(x for x in (item.get("publisher"), item.get("date")) if x)
                st.markdown(line + (f" · *{meta}*" if meta else ""))
            st.caption("Yahoo Finance and Google News. Headlines are not checked by this tool.")

if tab3 is not None:
    with tab3:
        st.subheader("What the company does")
        summary = c.get("summary") or ""
        if summary:
            st.write(summary[:700].rsplit(" ", 1)[0] + ("..." if len(summary) > 700 else ""))
            if len(summary) > 700:
                with st.expander("Read the full description"):
                    st.write(summary)
        else:
            st.info("Yahoo did not return a description for this company.")

        facts = pd.DataFrame(
            {
                "Item": ["Sector", "Industry", "Employees", "Headquarters", "Website"],
                "Detail": [
                    c.get("sector") or "n/a",
                    c.get("industry") or "n/a",
                    f"{c['employees']:,}" if c.get("employees") else "n/a",
                    c.get("hq") or "n/a",
                    c.get("website") or "n/a",
                ],
            }
        )
        st.table(facts, hide_index=True)

        st.subheader("What the company tells investors")
        inv = case.get("investor") or {}
        if inv.get("text"):
            st.markdown(f"Source: the company's own investor page, [{inv['url']}]({inv['url']})")
            for para in (inv.get("paragraphs") or [inv["text"]])[:3]:
                st.write(para)
            st.caption(
                "This text is read from the company's investor relations page. Its tone "
                "is one row on the score card (\"Company investor page\"). Companies "
                "choose their own words here, so read it as a claim, not a fact."
            )
        else:
            st.info(
                "No investor relations page could be read for this company. Some sites "
                "block automatic readers. The Yahoo description and Wikipedia are used "
                "instead."
            )
            if c.get("website"):
                st.caption(f"Company website: {c['website']}")

        st.subheader("Investor presentations and shareholder material")
        mat = case.get("materials") or {}
        docs = mat.get("documents") or []
        links = mat.get("links") or []
        if docs:
            for doc in docs:
                st.markdown(f"- [{doc['kind']}: {doc['title']}]({doc['url']})")
            if mat.get("outlook"):
                st.caption(
                    "The page read the newest documents and pulled out the outlook "
                    "sentences. They are shown on the Investment case tab and they are "
                    "scored there."
                )
        elif links:
            for doc in links[:5]:
                st.markdown(f"- [{doc['kind']}: {doc['title']}]({doc['url']})")
            st.caption("The page found these documents but could not read their text.")
        else:
            st.caption(
                "No investor deck or shareholder material could be read for this "
                "company. Some sites block automatic readers."
            )

        st.subheader("Cross-check with a second source")
        if c.get("wiki"):
            st.write(c["wiki"])
            terms = T.shared_terms(c.get("summary", ""), c["wiki"])
            st.caption(
                "Source 2: Wikipedia. Compare the two descriptions above. If they agree on "
                "the main business, the summary is more likely to be right."
            )
            if terms:
                st.caption("Words that appear in both descriptions: " + ", ".join(terms))
        else:
            st.info(
                "No Wikipedia page found for this company. Yahoo's description is the only "
                "source here."
            )

        st.subheader("Possible catalysts")
        st.caption(
            "Facts from Yahoo Finance. Each item is a reason the company could do better, "
            "not a promise. Headlines are not checked."
        )
        rows = []
        earn = c.get("earnings") or {}
        if earn.get("date"):
            detail = f"Expected {earn['date']}"
            if earn.get("eps_avg"):
                detail += f" · consensus EPS {earn['eps_avg']:.2f}"
            if earn.get("revenue_avg"):
                detail += f" · consensus revenue {T.fmt_money(earn['revenue_avg'], c['currency'])}"
            rows.append({"Catalyst": "Next earnings report", "Detail": detail})

        an = c.get("analyst") or {}
        target = an.get("target_mean")
        if target:
            gap = target / c["price"] - 1
            detail = f"Mean target {target:,.2f} {c['currency']} ({gap:+.0%} vs price)"
            if an.get("target_low") and an.get("target_high"):
                detail += f", range {an['target_low']:,.2f} to {an['target_high']:,.2f}"
            if an.get("count"):
                detail += f" from {an['count']} analysts"
            if an.get("rating"):
                detail += f". Rating: {an['rating']}"
            rows.append({"Catalyst": "Analyst price target", "Detail": detail})

        if an.get("revenue_growth") is not None:
            rows.append(
                {"Catalyst": "Revenue growth", "Detail": f"{an['revenue_growth']:+.1%} against last year"}
            )
        if an.get("earnings_growth") is not None:
            rows.append(
                {"Catalyst": "Earnings growth", "Detail": f"{an['earnings_growth']:+.1%} against last year"}
            )

        # Full analyst consensus (yfinance-data + equity-research skills).
        # Context only: it does not change the score or the call.
        cons = c.get("consensus") or {}
        _tg = cons.get("targets") or {}
        _rc = cons.get("recs") or {}
        _et = cons.get("eps_trend") or {}
        _ge = cons.get("growth_est") or {}
        _le = cons.get("last_earnings") or {}
        if _tg.get("mean") and c.get("price"):
            _gap = _tg["mean"] / c["price"] - 1
            _parts = [f"Mean target {_tg['mean']:,.2f} {c['currency']} ({_gap:+.0%} vs price)"]
            if _tg.get("median"):
                _parts.append(f"median {_tg['median']:,.2f}")
            if _tg.get("low") and _tg.get("high"):
                _parts.append(f"range {_tg['low']:,.2f} to {_tg['high']:,.2f}")
            rows.append({"Catalyst": "Analyst consensus target", "Detail": ", ".join(_parts)})
        if _rc.get("total"):
            rows.append({
                "Catalyst": "Analyst ratings",
                "Detail": (
                    f"{_rc.get('strong_buy') or 0} strong buy, {_rc.get('buy') or 0} buy, "
                    f"{_rc.get('hold') or 0} hold, {_rc.get('sell') or 0} sell, "
                    f"{_rc.get('strong_sell') or 0} strong sell "
                    f"({_rc.get('total')} analysts, {_rc.get('period') or 'latest'})"
                ),
            })
        if _et.get("growth") is not None:
            rows.append({
                "Catalyst": "EPS trend",
                "Detail": f"Analysts expect profit per share to change by {_et['growth']:+.1%}"
                          + (f" ({_et.get('analysts')} analysts)" if _et.get("analysts") else ""),
            })
        _ge_bits = []
        if _ge.get("stock_trend") is not None:
            _ge_bits.append(f"stock trend {_ge['stock_trend']:+.1%}")
        if _ge.get("earnings") is not None:
            _ge_bits.append(f"earnings {_ge['earnings']:+.1%}")
        if _ge.get("revenue") is not None:
            _ge_bits.append(f"revenue {_ge['revenue']:+.1%}")
        if _ge_bits:
            rows.append({"Catalyst": "Growth analysts expect", "Detail": " · ".join(_ge_bits)})
        if _le.get("actual") is not None and _le.get("estimate") is not None:
            _surp = _le.get("surprise_pct")
            rows.append({
                "Catalyst": "Last earnings",
                "Detail": f"Actual {_le['actual']:.2f} vs estimate {_le['estimate']:.2f}"
                          + (f" ({_surp:+.1%} surprise)" if _surp is not None else ""),
            })
        if cons.get("recent_upgrades") or cons.get("recent_downgrades"):
            rows.append({
                "Catalyst": "Recent rating changes",
                "Detail": f"{cons.get('recent_upgrades') or 0} upgrades, "
                          f"{cons.get('recent_downgrades') or 0} downgrades in the last 5 changes",
            })
        if d is not None:
            rows.append(
                {
                    "Catalyst": "Cash generation",
                    "Detail": f"Free cash flow {T.fmt_money(c.get('fcf0'), c['currency'])} in the last year",
                }
            )
        if rows:
            st.table(pd.DataFrame(rows), hide_index=True)
        else:
            st.info("Yahoo did not give enough data for a catalyst list.")

        if c.get("news"):
            st.markdown("**Recent news, possible catalysts**")
            for item in c["news"]:
                line = f"- [{item['title']}]({item['url']})" if item.get("url") else f"- {item['title']}"
                meta = " · ".join(x for x in (item.get("publisher"), item.get("date")) if x)
                st.markdown(line + (f" · *{meta}*" if meta else ""))
            st.caption("Headlines come from Yahoo Finance and are not checked by this tool.")

if tab4 is not None:
    with tab4:
        if d is None:
            st.info(f"No DCF for {c['ticker']}: {a['note']}")
        else:
            st.subheader("Projected free cash flow")
            proj = pd.DataFrame(
                {
                    "Year": [f"Y{i}" for i in range(1, 6)],
                    "Growth": [f"{g:.0%}" for g in a["growth_path"]],
                    "FCF": [T.fmt_money(v, c["currency"]) for v in (d.get("fcf") if d.get("fcf") is not None else [])],
                    "PV of FCF": [T.fmt_money(v, c["currency"]) for v in (d.get("pv_fcf") if d.get("pv_fcf") is not None else [])],
                }
            )
            st.table(proj, hide_index=True)
            c1, c2, c3 = st.columns(3)
            c1.metric("Enterprise value", T.fmt_money(d["enterprise_value"], c["currency"]))
            c2.metric("Equity value", T.fmt_money(d["equity_value"], c["currency"]))
            c3.metric("Value per share", f"{d['value_per_share']:,.2f} {c['currency']}")

if tab5 is not None:
    with tab5:
        if a["sens"] is None:
            st.info(f"No sensitivity table for {c['ticker']}: {a['note']}")
        else:
            st.subheader("Value per share: WACC (rows) x terminal growth (columns)")
            sens = a["sens"].round(2).copy()
            sens.index.name = "WACC"
            sens.columns.name = "Terminal growth"
            st.table(sens)
            st.caption(
                f"WACC {a['wacc']:.2%} ± 1 point, terminal growth {T.G_TERM:.2%} ± 0.5 point."
            )

if tab6 is not None:
    with tab6:
        if a["comps"] is None or len(a["comps"]) == 0:
            st.info("No peers loaded. Add peer tickers in the sidebar.")
        else:
            st.subheader("Company vs peers: size and price")
            cmp = T.peer_comparison(c, peers)

            def compact(v):
                """Short money for a wide table: 4.92T, 717B, 12.3B."""
                if v is None or not np.isfinite(v):
                    return "n/a"
                for cut, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
                    if abs(v) >= cut:
                        return f"{v / cut:,.2f}{suffix}"
                return f"{v:,.0f}"

            def mult(v):
                return "n/a" if pd.isna(v) else f"{v:.1f}x"

            def pct(v):
                return "n/a" if pd.isna(v) else f"{v:.0%}"

            disp = pd.DataFrame(
                {
                    "Market cap": cmp["mkt_cap"].map(compact),
                    "Revenue": cmp["revenue"].map(compact),
                    "EBITDA": cmp["ebitda"].map(compact),
                    "Margin": cmp["margin"].map(pct),
                    "P/E": cmp["pe"].map(mult),
                    "EV/EBITDA": cmp["ev_ebitda"].map(mult),
                },
                index=cmp.index,
            )
            st.table(disp)
            st.caption("T = trillion, B = billion, M = million. Margin is EBITDA margin.")

            def top(col, high=True):
                s = cmp[col].dropna()
                if s.empty:
                    return None, np.nan
                key = s.idxmax() if high else s.idxmin()
                return key, s[key]

            lines = []
            for col, label in (("pe", "P/E"), ("ev_ebitda", "EV/EBITDA"), ("ev_sales", "EV/Sales")):
                hi, hi_v = top(col, True)
                lo, lo_v = top(col, False)
                if hi is not None:
                    lines.append(
                        f"**{label}**: priciest is {hi} at {hi_v:.1f}x, cheapest is {lo} at {lo_v:.1f}x."
                    )
            for col, label in (("revenue", "Revenue"), ("mkt_cap", "Market cap"), ("ebitda", "EBITDA")):
                hi, hi_v = top(col, True)
                if hi is not None:
                    lines.append(f"**{label}**: largest is {hi} at {T.fmt_money(hi_v, c['currency'])}.")
            margin_hi, margin_v = top("margin", True)
            if margin_hi is not None:
                lines.append(f"**Best EBITDA margin**: {margin_hi} at {margin_v:.0%}.")
            if lines:
                st.markdown("\n\n".join("- " + x for x in lines))

            st.caption(
                "Higher P/E or EV/EBITDA means the market pays more for each dollar of "
                "profit or cash flow, so the company is more expensive than its peers."
            )

            med = cmp.loc[cmp.index != c["ticker"], ["pe", "ev_ebitda", "ev_sales"]].median()
            target = cmp.loc[c["ticker"]] if c["ticker"] in cmp.index else None
            if target is not None and pd.notna(med.get("pe")) and pd.notna(target["pe"]):
                gap = target["pe"] / med["pe"] - 1 if med["pe"] else np.nan
                if np.isfinite(gap):
                    word = "above" if gap > 0 else "below"
                    st.caption(
                        f"{c['ticker']} P/E is {abs(gap):.0%} {word} the peer median "
                        f"({target['pe']:.1f}x vs {med['pe']:.1f}x)."
                    )

            st.caption("Higher bars mean a more expensive stock.")
            LWC.embed(LWC.multiples_bar_html(cmp, dark=dark), LWC.COMPARE_HEIGHT)

            st.subheader("Peer multiples (median drives the implied price)")
            shown = a["comps"].copy()
            shown["mkt_cap"] = shown["mkt_cap"].map(compact)
            shown["ev"] = shown["ev"].map(compact)
            shown = shown.rename(
                columns={
                    "mkt_cap": "Market cap",
                    "ev": "Enterprise value",
                    "EV/EBITDA": "EV/EBITDA",
                }
            )
            shown["EV/EBITDA"] = shown["EV/EBITDA"].map(mult)
            shown["P/E"] = shown["P/E"].map(mult)
            shown["EV/Sales"] = shown["EV/Sales"].map(mult)
            shown.index.name = "Ticker"
            st.table(shown)
            st.caption("Values in T = trillion, B = billion, M = million.")
            if a["implied"] is not None:
                st.subheader("Implied price from peer medians")
                implied = pd.DataFrame(
                    {
                        f"Implied price ({c['currency']})": a["implied"].map(
                            lambda v: "n/a" if pd.isna(v) else f"{v:,.2f}"
                        )
                    }
                )
                implied.index.name = "Multiple"
                st.table(implied)

if tab7 is not None:
    with tab7:
        _football_html = LWC.football_chart_html(c, a, dark=dark)
        if _football_html is not None:
            st.subheader("Football field")
            st.caption("DCF range from WACC ±1 point, peer-multiple range, and the current price.")
            LWC.embed(_football_html, LWC.FOOTBALL_HEIGHT)

        lines = [f"# {c['name']}: research summary", ""]
        if d is not None:
            lines.append(
                f"- Price {c['price']:.2f}; DCF value {d['value_per_share']:.2f} "
                f"({d['value_per_share'] / c['price'] - 1:+.0%}); WACC {a['wacc']:.2%}, "
                f"terminal growth {g_term:.1%}."
            )
            lines.append(f"- Terminal value is {d['tv_share_of_ev']:.0%} of enterprise value.")
        else:
            lines.append(f"- Price {c['price']:.2f}; no DCF: {a['note']}")
        if a["implied"] is not None and a["implied"].notna().any():
            lines.append(
                f"- Peer-multiple range: {a['implied'].min():.2f} to "
                f"{a['implied'].max():.2f} per share."
            )
        lines.append(
            f"- Assumptions: risk-free {rf:.2%}, ERP {erp:.2%}, cost of debt "
            f"{cost_debt:.2%}, tax {tax:.0%}. Data: {c['source']}."
        )
        lines.append("\n*Educational, not investment advice.*")
        text = "\n".join(lines)
        st.subheader("Tear sheet")
        st.markdown(text)
        st.download_button("Download tear sheet (.md)", text, file_name=f"{c['ticker']}_tear_sheet.md")

        st.subheader("Full report (PDF)")
        st.caption(
            "Every number on this page, the summary, both cross-check descriptions, the "
            "DCF tables, peers, catalysts, headlines and a price chart."
        )
        report_data = {**a, "peer_table": T.peer_comparison(c, peers) if len(peers) else None}
        key = (
            f"{c['ticker']}|{c['price']:.2f}|{a['wacc']:.4f}|"
            f"{round(d['value_per_share'], 2) if d else 0}|{rf}|{erp}|{g_term}|{tax}|{cost_debt}"
        )
        pdf = build_pdf(
            key, c, report_data,
            {"rf": rf, "erp": erp, "g_term": g_term, "tax": tax, "cost_debt": cost_debt},
        )
        st.download_button(
            "Download full report (PDF)",
            pdf,
            file_name=f"{c['ticker']}_report.pdf",
            mime="application/pdf",
        )

        st.subheader("Financial model (Excel)")
        st.caption(
            "Tabs: Read me, Assumptions, Historicals, DCF, Sensitivity, Peers and Ratios. "
            "The DCF, Sensitivity, Ratios and the target row on Peers use live formulas, "
            "so changing an input on the Assumptions tab recalculates the value. "
            "Opens in Excel, LibreOffice or Google Sheets (File > Import)."
        )
        xlsx = build_excel(
            key, c, report_data,
            {"rf": rf, "erp": erp, "g_term": g_term, "tax": tax, "cost_debt": cost_debt},
        )
        st.download_button(
            "Download Excel model (.xlsx)",
            xlsx,
            file_name=f"{c['ticker']}_model.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        st.caption(
            "If a download does not start, open this page in its own browser tab and "
            "try again. Small preview panels can block downloads."
        )

if tab8 is not None:
    with tab8:
        st.subheader("Backtest: would the call have worked?")
        st.markdown(
            f"This test picks 10 names at random from a pool of {len(BT.UNIVERSE)} stocks plus {len(BT.ETF_UNIVERSE)} ETFs. "
            "Every run uses different names. Pick the **call date** below. For a stock, "
            "the test makes a long or avoid call using **only data up to that date**: "
            "prices to that day, the last 10-K filed before it, and the 10-year yield "
            "of that day. It then checks the call at the **check date** (today, or a "
            "date you pick). No later data goes into the call. For an ETF there is no "
            "10-K, so the call uses only its price trend against the S&P 500."
        )
        st.caption(
            "Old dates have limits. The call date can be from 2000 to 2025. The test "
            "needs about six months of price history before the call date, and the "
            "check date must be after the call date. Some tickers did not exist in "
            "early years (for example QQQ started in 1999, many sector ETFs started "
            "from 1998 to 2015). Names with too little history are listed as missing, "
            "not scored. SEC 10-K data before 2012 is thinner, so early scores use "
            "fewer checks."
        )
        st.markdown(
            "This is a long-only test. A **Long** call means the rules pick the stock "
            "as a long-term investment. An **Avoid** call means the stock is weak, "
            "fading or too expensive today, so the test stays out of it. Avoid calls "
            "look for a lot of debt, low or falling revenue, and a mature business "
            "with little left to grow into. An avoid call needs at least two checks "
            "pointing down, and a stable, large company is avoided only when its "
            "business and stock are falling hard. The long-only return is the stock "
            "return for a Long call and 0% for an Avoid call."
        )
        st.markdown(
            "**Long term (5 to 10 years):** every ETF here gets a Long call, broad or "
            "narrow. SPY, QQQ, DIA, IWM and EEM are core long-term longs, even when "
            "the score today is weak. A company that is too big to fail, like "
            "Citigroup, can fall hard and still recover. The Horizon column shows this "
            "for each name. The best long-term longs are the broad ETFs and strong, "
            "diversified companies that still sell more each year and make cash."
        )
        st.caption(
            "Not used for the call: news after the call date, peer tables, analyst "
            "targets and forward P/E. There is no free archive of old analyst "
            "estimates, so the backtest uses the trailing P/E only. A free old news "
            "archive does not exist, and Yahoo does not keep old peer or analyst data. "
            "Stocks that left the market cannot be checked with today's Yahoo prices, "
            "so they are left out. That leaves some bias: failed names are missing."
        )

        if "bt_seed" not in st.session_state:
            st.session_state.bt_seed = int(np.random.default_rng().integers(1, 1_000_000))

        # Dates for the test. Pick a preset, or set the two dates by hand.
        from datetime import date as _date

        if "bt_preset" not in st.session_state:
            st.session_state.bt_preset = "29 Jun 2018 \u2192 today"
        if "bt_call" not in st.session_state:
            st.session_state.bt_call = _date(2018, 6, 29)
        if "bt_check_today" not in st.session_state:
            st.session_state.bt_check_today = True
        if "bt_check" not in st.session_state:
            st.session_state.bt_check = _date.today()

        _preset_options = list(BT.PRESETS) + ["Custom dates"]
        # If the dates no longer match the chosen preset (the visitor edited them
        # by hand), show "Custom dates". This runs before the selectbox is drawn,
        # so the label can change here. Edits are never overwritten: a preset only
        # fills the dates on the run where the visitor picks it.
        _cur_preset = st.session_state.get("bt_preset")
        if _cur_preset in BT.PRESETS and _cur_preset == st.session_state.get("_bt_last_preset"):
            _pc0, _pck0 = BT.PRESETS[_cur_preset]
            _matches = (
                _pc0 == st.session_state.bt_call.isoformat()
                and ((_pck0 == "today") == bool(st.session_state.bt_check_today))
                and (_pck0 == "today" or _pck0 == st.session_state.bt_check.isoformat())
            )
            if not _matches:
                st.session_state.bt_preset = "Custom dates"
        _preset = st.selectbox(
            "Date preset", _preset_options, key="bt_preset",
            help="Quick choices, like the 2008 crisis. Picking one fills the dates. "
            "You can then change the dates by hand; the preset changes to Custom dates.",
        )
        if _preset != "Custom dates" and st.session_state.get("_bt_last_preset") != _preset:
            _pcall, _pcheck = BT.PRESETS[_preset]
            st.session_state.bt_call = _date.fromisoformat(_pcall)
            st.session_state.bt_check_today = _pcheck == "today"
            if _pcheck != "today":
                st.session_state.bt_check = _date.fromisoformat(_pcheck)
        st.session_state._bt_last_preset = _preset
        _dc1, _dc2, _dc3 = st.columns(3)
        _call = _dc1.date_input(
            "Call date (test starts here)", key="bt_call",
            min_value=_date(2000, 1, 3), max_value=_date(2025, 12, 31),
            help="The test uses only data up to this day.",
        )
        _check_today = _dc2.checkbox("Check today", key="bt_check_today")
        _check = _dc3.date_input(
            "Check date (result checked here)", key="bt_check",
            min_value=_date(2000, 7, 3), max_value=_date.today(),
            disabled=_check_today,
            help="Must be after the call date. Untick Check today to use an old date.",
        )
        _as_of = _call.isoformat()
        _check_on = "today" if _check_today else _check.isoformat()
        if _check_today:
            st.caption("The call is checked against today's price.")
        elif _check.isoformat() <= _as_of:
            st.warning("The check date must be after the call date. The test will check today instead.")
        else:
            st.caption(f"Call on {_as_of}. Result checked on {_check.isoformat()}.")

        if "bt_job" not in st.session_state:
            st.session_state.bt_job = None

        job_id = st.session_state.get("bt_job")
        running = BT.job(job_id).get("status") == "running"

        b1, b2 = st.columns(2)
        if b1.button("Run the backtest", type="primary", disabled=running):
            start_backtest(10, st.session_state.bt_seed, as_of=_as_of, check_on=_check_on)
            st.rerun()
        if b2.button("Random stocks", disabled=running):
            st.session_state.bt_seed += 1
            start_backtest(10, st.session_state.bt_seed, as_of=_as_of, check_on=_check_on)
            st.rerun()

        # Poll the background job. The page stays usable and shows the current step.
        job_id = st.session_state.get("bt_job")
        if job_id:
            job = BT.job(job_id)
            status = job.get("status")
            if status == "running":
                waited = time.time() - job.get("started", time.time())
                st.progress(
                    min(0.05 + waited / 120, 0.95),
                    text=f"{job.get('step', 'Working')} · {waited:,.0f} seconds",
                )
                st.caption(
                    "The test runs in the background. This page updates by itself. "
                    "A run usually takes 30 to 60 seconds, because it reads the "
                    "10-K filings of the stocks from the SEC and years of prices from Yahoo."
                )
                if waited > 240:
                    BT.drop_job(job_id)
                    st.session_state.bt_job = None
                    st.error(
                        "The test took more than four minutes, so it was stopped. The "
                        "SEC or Yahoo may be slow. Press the button again."
                    )
                else:
                    time.sleep(1.0)
                    st.rerun()
            elif status == "done":
                st.session_state.bt = job["result"]
                st.session_state.bt_job = None
                BT.drop_job(job_id)
                st.success(f"The test finished in {time.time() - job.get('started', time.time()):,.0f} seconds.")
            elif status == "error":
                st.session_state.bt_job = None
                BT.drop_job(job_id)
                st.error(f"The test failed: {job.get('error', 'unknown error')}. Try again.")

        res = st.session_state.get("bt")
        # ---- Sharpe table, equity curve and random-calls luck check ----
        # These sit in try/except blocks below. A bad or old summary shape
        # must never break the results that are already on the page.

        def equity_curve_figure(summary, dark):
            """Equity curve figure from summary['equity'], or None.

            Two lines only: the strategy (sum of 1,000-dollar sleeves, one per
            call, each held to the end) and the matched S&P 500 (SPY) line
            (the same 1,000 dollars per call in SPY on the same dates). The
            left axis is a normal dollar axis. Accepts point lists
            [(date, value), ...] and Series. Never raises.
            """
            try:
                eq = summary.get("equity") if isinstance(summary, dict) else None
                if not isinstance(eq, dict):
                    return None

                def _xy(points):
                    xs, ys = [], []
                    if points is None:
                        return xs, ys
                    if hasattr(points, "items"):
                        items = list(points.items())
                    else:
                        try:
                            items = list(points)
                        except Exception:
                            return xs, ys
                    for item in items:
                        try:
                            if isinstance(item, (list, tuple)) and len(item) >= 2:
                                xv, yv = item[0], item[1]
                            else:
                                continue
                            yf = float(yv)
                            if yf != yf or abs(yf) == float("inf"):
                                continue
                            xs.append(xv)
                            ys.append(yf)
                        except Exception:
                            continue
                    return xs, ys

                try:
                    _main_col = chart_colors(dark)["main"]
                except Exception:
                    _main_col = "#ffffff" if dark else "#253247"
                _strat_col = "#00694A"

                fig = go.Figure()
                drawn = 0
                xs, ys = _xy(eq.get("strategy"))
                if xs:
                    fig.add_trace(go.Scatter(
                        x=xs, y=ys, name="Strategy", mode="lines",
                        line=dict(color=_strat_col, width=3.5),
                        hovertemplate="%{fullData.name}: $%{y:,.0f}<extra></extra>",
                    ))
                    drawn += 1
                xs, ys = _xy(eq.get("spy"))
                if xs:
                    fig.add_trace(go.Scatter(
                        x=xs, y=ys, name="S&P 500 (SPY)", mode="lines",
                        line=dict(color=_main_col, width=2, dash="dash"),
                        hovertemplate="%{fullData.name}: $%{y:,.0f}<extra></extra>",
                    ))
                    drawn += 1
                if drawn == 0:
                    return None
                fig.update_layout(height=500, margin=dict(l=10, r=10, t=30, b=40),
                                  hovermode="x unified",
                                  dragmode="zoom")
                apply_chart_theme(fig, dark)
                fig.update_layout(
                    xaxis=dict(type="date", title="Date"),
                    yaxis=dict(title="Dollars ($)", tickprefix="$", tickformat=",d", type="linear"),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
                )
                return fig
            except Exception:
                return None


        def random_bands_figure(rt, dark):
            """Random-calls band figure, or None.

            One horizontal bar at the real average return whose error bar
            spans the 5 percent to 95 percent random band, plus a marker
            for the random middle (median). Never raises.
            """
            try:
                if not isinstance(rt, dict):
                    return None
                vals = {}
                for key in ("real_mean", "median", "p5", "p95"):
                    v = rt.get(key)
                    if v is None:
                        return None
                    fv = float(v)
                    if fv != fv or abs(fv) == float("inf"):
                        return None
                    vals[key] = fv
                real_pct = vals["real_mean"] * 100
                minus = max(0.0, (vals["real_mean"] - vals["p5"]) * 100)
                plus = max(0.0, (vals["p95"] - vals["real_mean"]) * 100)
                fig = go.Figure()
                fig.add_trace(go.Bar(
                    x=[(vals["p95"] - vals["p5"]) * 100], y=["Real strategy"], orientation="h",
                    base=[vals["p5"] * 100], marker_color="rgba(46,158,99,0.25)",
                    name="Random band (5% to 95%)",
                    hovertemplate="Random band: %{base:+.1f}% to %{x:+.1f}%<extra></extra>",
                ))
                fig.add_trace(go.Bar(
                    x=[real_pct], y=["Real strategy"], orientation="h",
                    marker_color="#2e9e63", name="Real strategy",
                    hovertemplate="Real: %{x:+.1f}%<extra></extra>",
                ))
                fig.add_trace(go.Scatter(
                    x=[vals["median"] * 100], y=["Real strategy"], mode="markers",
                    name="Random middle (median)",
                    marker=dict(symbol="diamond", size=13, color="#1F63AD",
                                line=dict(width=1, color="#ffffff")),
                    hovertemplate="Random middle: %{x:+.1f}%<extra></extra>",
                ))
                fig.update_layout(height=380, margin=dict(l=10, r=10, t=50, b=10),
                                  title="Random calls: where the real result sits",
                                  showlegend=True)
                apply_chart_theme(fig, dark)
                fig.update_layout(
                    xaxis=dict(title="Average call return (%)", ticksuffix="%"),
                    yaxis=dict(title="", showticklabels=False),
                    legend=dict(orientation="h", yanchor="top", y=-0.18, x=0),
                )
                return fig
            except Exception:
                return None


        if res is None:
            st.info("Press a button to run the test.")
        else:
            s = res["summary"]
            st.caption(
                f"Call date: {s['as_of']} · Check date: {s.get('check_on', 'today')} · "
                f"10-year yield then: {s['rf']:.2%} · random seed {s['seed']} · "
                f"{s['n']} names measured "
                f"({s.get('n_stocks', s['n'])} stocks, {s.get('n_etfs', 0)} ETFs "
                f"picked at random from a pool of {s.get('pool_size', '?')})"
                + (f" · no price data: {', '.join(s['missing'])}" if s.get("missing") else "")
            )

            judged = s["longs"] + s["shorts"]
            right = s["longs_right"] + s["shorts_right"]
            _rets = [float(v) for v in (s.get("long_ret"), s.get("short_ret")) if isinstance(v, (int, float)) and float(v) == float(v) and abs(float(v)) != float("inf")]
            _avg_calls = f"{s['stats']['all']['avg_return']:+.0%}" if _rets else "n/a"
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Calls that were right", f"{right} of {judged}")
            m2.metric("Long calls right", f"{s['longs_right']}/{s['longs']}")
            m3.metric("Avoid calls right", f"{s['shorts_right']}/{s['shorts']}")
            m4.metric(
                "Average return of our calls",
                _avg_calls,
                help="A long call earns the stock return. An avoid call is not held, so it earns 0%.",
            )

            table = res["table"].copy()
            if "Call" in table.columns:
                table["Call"] = table["Call"].replace({"Short": "Avoid"})
            table["Our return"] = table["Our return"] * 100
            table["Stock return"] = table["Stock return"] * 100
            table["vs S&P 500"] = table["vs S&P 500"] * 100
            table["S&P 500"] = table["S&P 500"] * 100
            _price_then = "Price then" if "Price then" in table.columns else "Price 2018"
            _price_at = "Price at check" if "Price at check" in table.columns else "Price now"
            table[_price_then] = table[_price_then].round(2)
            table[_price_at] = table[_price_at].round(2)
            _cols = ["Ticker"] + (["Type"] if "Type" in table.columns else []) + [
                "Call"] + (["Horizon"] if "Horizon" in table.columns else []) + [
                "Score", "Sector", "Stock return", "Our return",
                "Result", "vs S&P 500", _price_then, _price_at, "S&P 500", "Company"]
            table = table[_cols].rename(columns={_price_then: "Price at call", _price_at: "Price at check"})
            st.dataframe(
                table,
                width="stretch",
                hide_index=True,
                column_config={
                    "Stock return": st.column_config.NumberColumn("Stock return", format="%+.0f%%"),
                    "Our return": st.column_config.NumberColumn("Our return", format="%+.0f%%"),
                    "vs S&P 500": st.column_config.NumberColumn("Above or below S&P 500", format="%+.0f%%"),
                    "S&P 500": st.column_config.NumberColumn("S&P 500 return", format="%+.0f%%"),
                },
            )
            _st = s.get("stats") or {}
            _sa = _st.get("all") or {}
            if _sa.get("n"):
                def _pct(x):
                    return f"{x:+.0%}" if isinstance(x, (int, float)) else "n/a"
                st.caption(
                    f"Risk numbers (all {_sa.get('n')} calls): average {_pct(_sa.get('avg_return'))}, "
                    f"median {_pct(_sa.get('median_return'))}, best {_pct(_sa.get('best'))}, "
                    f"worst {_pct(_sa.get('worst'))}. "
                    f"Profit factor (wins money divided by loss money): "
                    f"{_sa.get('profit_factor'):.2f}" if isinstance(_sa.get('profit_factor'), (int, float)) else
                    f"Risk numbers (all {_sa.get('n')} calls): average {_pct(_sa.get('avg_return'))}, "
                    f"median {_pct(_sa.get('median_return'))}, best {_pct(_sa.get('best'))}, "
                    f"worst {_pct(_sa.get('worst'))}. "
                    f"Profit factor is not available (no losing calls). "
                    f"Sharpe-like (average divided by spread of calls): "
                    f"{_sa.get('sharpe_like'):.2f}." if isinstance(_sa.get('sharpe_like'), (int, float)) else
                    f"Risk numbers (all {_sa.get('n')} calls): average {_pct(_sa.get('avg_return'))}, "
                    f"median {_pct(_sa.get('median_return'))}, best {_pct(_sa.get('best'))}, "
                    f"worst {_pct(_sa.get('worst'))}."
                )
                st.caption(
                    "These numbers use the return of each call at one date. They are not a "
                    "year-by-year Sharpe ratio. A profit factor above 1 means win money is "
                    "bigger than loss money in this test."
                )

            st.caption(
                "Stock return is what the share did, dividends included. Our return is "
                "the long-only result: the stock return for a Long call, and 0% for an "
                "Avoid call because it is not held. A Long call is right when the stock "
                "goes up. An Avoid call is right when the stock falls."
            )

            st.subheader("Our return on each call")
            LWC.embed(LWC.returns_bar_html(res.get("table"), dark=dark), LWC.RETURNS_HEIGHT)
            st.caption(
                "Bars show the return of the call in percent. Green means the call made "
                "money. Red means it lost money."
            )

            # Sharpe table (per call). Trade returns, not daily returns.
            try:
                _sharpe_rows = s.get("sharpe") if isinstance(s, dict) else None
                if _sharpe_rows:
                    def _pct_text(_v):
                        return f"{float(_v) * 100:+.1f}%" if isinstance(_v, (int, float)) else "n/a"

                    def _num_text(_v):
                        return f"{float(_v):.2f}" if isinstance(_v, (int, float)) else "n/a"

                    _display_rows = []
                    for _row in _sharpe_rows:
                        if not isinstance(_row, dict):
                            continue
                        _n = _row.get("n")
                        _display_rows.append({
                            "Group": str(_row.get("group", "n/a")).replace("Short calls", "Avoided names"),
                            "Calls": int(_n) if isinstance(_n, (int, float)) else "n/a",
                            "Average return": _pct_text(_row.get("mean_return")),
                            "Sharpe": _num_text(_row.get("sharpe")),
                            "Sortino": _num_text(_row.get("sortino")),
                            "Max drawdown": _pct_text(_row.get("max_drawdown")),
                        })
                    if _display_rows:
                        st.subheader("Sharpe ratio (per call)")
                        st.table(pd.DataFrame(_display_rows))
                        st.caption(
                            "Risk-free rate: 0%. These are trade returns (one return per call), "
                            "not daily returns, so this Sharpe is not the same as a fund Sharpe "
                            "ratio. It compares the average call return with the spread of "
                            "call returns."
                        )
            except Exception:
                pass

            # Equity curve: 1,000 dollars per call, summed sleeves vs matched SPY.
            try:
                _eq_html = LWC.equity_curve_html(s, dark=dark)
                if _eq_html is not None:
                    st.subheader("Equity curve (1,000 dollars per call)")
                    LWC.embed(_eq_html, LWC.EQUITY_HEIGHT)
                    _n_calls = None
                    try:
                        _n_calls = len(res["table"])
                    except Exception:
                        _n_calls = None
                    _count_note = ""
                    if _n_calls:
                        _count_note = (
                            f"{_n_calls} calls in this test. The lines start at "
                            f"{1000 * _n_calls:,} dollars and add 1,000 dollars for each new call. "
                        )
                    st.markdown(
                        "- The bold green line is the strategy. Each call puts 1,000 dollars in one stock. "
                        "The stock is held to the end of the chart. The line is the sum of all calls.\n"
                        "- The dashed line is the S&P 500 (SPY). It gets the same 1,000 dollars on the same call dates. "
                        "Both lines start at the same value.\n"
                        + (f"- {_count_note}\n" if _count_note else "")
                        + "- Drag on the graph to zoom in. Drag the zoomed view to move it.\n"
                        "- Double-click to go back to the full view. Click a name in the key at the top to show or hide a line.\n"
                    )
            except Exception:
                pass

            # Random-calls luck check.
            try:
                _rt = s.get("random_test") if isinstance(s, dict) else None
                if _rt:
                    _rt_html = LWC.random_bands_html(_rt, dark=dark)
                    if _rt_html is not None:
                        def _rt_pct(_v):
                            return f"{float(_v) * 100:+.1f}%" if isinstance(_v, (int, float)) else "n/a"

                        st.subheader("Random-calls test (the luck check)")
                        LWC.embed(_rt_html, LWC.BANDS_HEIGHT)
                        st.markdown(
                            f"- Middle random result (median): {_rt_pct(_rt.get('median'))}. "
                            f"Random band: 5 percent at {_rt_pct(_rt.get('p5'))} to "
                            f"95 percent at {_rt_pct(_rt.get('p95'))}."
                        )
                        st.markdown(
                            f"- Real average call return: {_rt_pct(_rt.get('real_mean'))}."
                        )
                        _share = _rt.get("share_beating")
                        _share_text = (
                            f"{float(_share) * 100:.1f}% of random runs beat the real result."
                            if isinstance(_share, (int, float)) else "n/a"
                        )
                        st.markdown(f"- {_share_text}")
                        _verdict = str(_rt.get("verdict", "unclear")).lower()
                        if _verdict == "skill":
                            st.markdown(
                                "This looks like skill. The real result sits above almost "
                                "all random runs, so luck alone is a poor explanation."
                            )
                        elif _verdict == "luck":
                            st.markdown(
                                "This looks like luck. Random calls often did as well or "
                                "better, so the real result could easily come from chance."
                            )
                        else:
                            st.markdown(
                                "This result is not clear. It sits inside the random "
                                "range, so we cannot tell skill from luck."
                            )
                        st.caption(
                            "1000 random runs. Same calls, same dates, same tickers. "
                            "Only Long or Avoid was picked at random each time."
                        )
            except Exception:
                pass

            st.subheader("What the test says")
            st.markdown(
                f"- {s['longs']} long calls and {s['shorts']} avoid calls were made. "
                f"{s['longs_right'] + s['shorts_right']} were right."
            )
            def _avg_pct(x):
                try:
                    fx = float(x)
                except Exception:
                    return "n/a"
                return f"{fx:+.0%}" if fx == fx and abs(fx) != float('inf') else "n/a"

            st.markdown(
                f"- The long calls returned {_avg_pct(s['long_ret'])} on average. The "
                f"avoided names returned {_avg_pct(s['short_ret'])} on average."
            )
            st.markdown(
                f"- The average stock or ETF in this sample returned {_avg_pct(s['universe_return'])}. "
                f"The S&P 500 returned {_avg_pct(s['sp_return'])} from the call date to the check date."
            )
            st.markdown(
                "- A long call can be right and still trail the S&P 500. The column "
                "\"Above or below S&P 500\" shows that difference."
            )
            if s.get("blocked"):
                st.markdown(
                    f"- The stable, large company rule stopped {s['blocked']} weak short "
                    "call" + ("s" if s["blocked"] != 1 else "") + ". Those stocks stayed "
                    "long, the same rule the main page uses."
                )

            with st.expander(f"How each stock was scored on data up to {s['as_of']}"):
                for item in res["details"]:
                    _iw = item.get("why") or {}
                    st.markdown(
                        f"**{item['ticker']} · {('Avoid' if item['call'] == 'Short' else item['call'])} · score {item['score']:+d}**"
                    )
                    if _iw.get("summary"):
                        _icall = 'Avoid' if item['call'] == 'Short' else item['call']
                        st.markdown(f"**Why {_icall}?** {_iw['summary']}")
                    st.table(
                        pd.DataFrame(
                            [{"Factor": f[0], "Points": f[1], "Detail at call date": f[2]}
                             for f in item["factors"]]
                        )
                    )
                    if item.get("long_term_note"):
                        st.info(item["long_term_note"])
                    if item.get("gate"):
                        st.warning(item["gate"])


        # ---- Big random test (wide pool, many dates) ----
        # About 30 trials. Each trial picks 10 names at random and uses a random
        # call date over the last 20 years. The run is slow, so it runs in a
        # background job like the normal test above. The finished result is
        # saved to a file by the job thread. Later page loads show that saved
        # result at once. This page stays fast while it is not running.
        st.subheader("Big random test (wide pool, many dates)")
        st.markdown(
            f"The big test runs about 30 trials. Each trial picks 10 names at random "
            f"from a pool of {len(BT.UNIVERSE)} stocks plus {len(BT.ETF_UNIVERSE)} ETFs "
            f"({BT.POOL_SIZE} names in all). Each trial uses a random call date from "
            f"the last 20 years. The check date is 3 months to 5 years after the call "
            f"date, or today. The test reads filings from the SEC and prices from "
            f"Yahoo, so it is slow. The result is saved to a file. Later page loads "
            f"show the saved result at once. Press the button only to run it again."
        )

        if "bt_big_job" not in st.session_state:
            st.session_state.bt_big_job = None
        if "bt_big" not in st.session_state:
            try:
                _cached_big = BT.load_big_cache()
                st.session_state.bt_big = BT.unpack_big_cache(_cached_big) if _cached_big else None
            except Exception:
                st.session_state.bt_big = None

        def _pct_safe(_v):
            try:
                _fv = float(_v)
            except Exception:
                return "n/a"
            if _fv != _fv or abs(_fv) == float("inf"):
                return "n/a"
            # Cap absurd magnitudes (1000%+) so one huge number cannot wreck
            # the table layout; leave ordinary percents, incl. -115%, exact.
            if abs(_fv) >= 10:
                return "over +1000%" if _fv > 0 else "below -1000%"
            return f"{_fv * 100:+.1f}%"

        def _num_safe(_v):
            try:
                _fv = float(_v)
            except Exception:
                return "n/a"
            return f"{_fv:.2f}" if _fv == _fv and abs(_fv) != float("inf") else "n/a"

        _big_job_id = st.session_state.get("bt_big_job")
        _big_running = False
        try:
            _big_running = bool(_big_job_id) and BT.big_job(_big_job_id).get("status") == "running"
        except Exception:
            _big_running = False

        if st.button("Run the big random test", type="primary", disabled=_big_running):
            st.session_state.bt_big_job = BT.start_big_job()
            st.rerun()

        # Poll the background job. The page updates by itself.
        _big_job_id = st.session_state.get("bt_big_job")
        if _big_job_id:
            try:
                _big_job = BT.big_job(_big_job_id)
            except Exception:
                _big_job = {}
            _big_status = _big_job.get("status")
            if _big_status == "running":
                _big_waited = time.time() - _big_job.get("started", time.time())
                st.progress(
                    min(0.05 + _big_waited / 600, 0.95),
                    text=f"{_big_job.get('step', 'Working')} · {_big_waited:,.0f} seconds",
                )
                st.caption(
                    "This can take 10 to 30 minutes. This page updates by itself."
                )
                if _big_waited > 2400:
                    BT.drop_job(_big_job_id)
                    st.session_state.bt_big_job = None
                    st.error(
                        "The big test took more than 40 minutes, so it was stopped. "
                        "The SEC or Yahoo may be slow. Press the button again."
                    )
                else:
                    time.sleep(2.0)
                    st.rerun()
            elif _big_status == "done":
                st.session_state.bt_big = _big_job.get("result")
                st.session_state.bt_big_job = None
                BT.drop_job(_big_job_id)
                st.success(
                    f"The big test finished in {time.time() - _big_job.get('started', time.time()):,.0f} seconds."
                )
            elif _big_status == "error":
                st.session_state.bt_big_job = None
                BT.drop_job(_big_job_id)
                st.error(f"The big test failed: {_big_job.get('error', 'unknown error')}. Try again.")

        _big = st.session_state.get("bt_big")
        if _big is None:
            st.info("No saved big test yet. Press the button above to run it.")
        else:
            _bs = _big.get("summary") if isinstance(_big, dict) else None
            _btab = _big.get("table") if isinstance(_big, dict) else None
            if not isinstance(_bs, dict):
                _bs = {}
            try:
                st.caption(
                    f"{_bs.get('n_trials', '?')} trials · {_bs.get('names_picked', '?')} names picked · "
                    f"{_bs.get('names_scored', '?')} calls scored · "
                    f"{_bs.get('skipped_short', 0)} skipped (too little history) · "
                    f"{_bs.get('skipped_error', 0)} skipped (no data) · "
                    f"pool {_bs.get('pool_size', BT.POOL_SIZE)} names "
                    f"({_bs.get('pool_stocks', len(BT.UNIVERSE))} stocks, "
                    f"{_bs.get('pool_etfs', len(BT.ETF_UNIVERSE))} ETFs)"
                )
            except Exception:
                pass

            # Headline numbers.
            try:
                _b_judged = int(_bs.get("longs", 0) or 0) + int(_bs.get("shorts", 0) or 0)
                _b_right = int(_bs.get("longs_right", 0) or 0) + int(_bs.get("shorts_right", 0) or 0)
                _b_avg = "n/a"
                try:
                    if _btab is not None and len(_btab) and "Our return" in _btab.columns:
                        _b_avg = _pct_safe(float(_btab["Our return"].mean()))
                except Exception:
                    _b_avg = "n/a"
                _bm1, _bm2, _bm3, _bm4 = st.columns(4)
                _bm1.metric("Calls that were right", f"{_b_right} of {_b_judged}")
                _bm2.metric("Long calls right", f"{int(_bs.get('longs_right', 0) or 0)}/{int(_bs.get('longs', 0) or 0)}")
                _bm3.metric("Avoid calls right", f"{int(_bs.get('shorts_right', 0) or 0)}/{int(_bs.get('shorts', 0) or 0)}")
                _bm4.metric("Average return (all calls)", _b_avg)
            except Exception:
                pass

            # Summary table from the stats groups.
            try:
                _bstats = _bs.get("stats") or {}
                _brows = []
                for _glabel, _gkey in (("All calls", "all"), ("Long calls", "Long"), ("Avoided names", "Short")):
                    _g = _bstats.get(_gkey) if isinstance(_bstats, dict) else None
                    if not isinstance(_g, dict):
                        continue
                    _gn = _g.get("n")
                    _gwins = None
                    try:
                        if isinstance(_gn, (int, float)) and _gn and isinstance(_g.get("win_rate"), (int, float)):
                            _gwins = int(round(float(_g["win_rate"]) * float(_gn)))
                    except Exception:
                        _gwins = None
                    _brows.append({
                        "Group": _glabel,
                        "Calls": int(_gn) if isinstance(_gn, (int, float)) else "n/a",
                        "Wins": _gwins if _gwins is not None else "n/a",
                        "Win rate": _pct_safe(_g.get("win_rate")),
                        "Average return": _pct_safe(_g.get("avg_return")),
                        "Middle return": _pct_safe(_g.get("median_return")),
                        "Best": _pct_safe(_g.get("best")),
                        "Worst": _pct_safe(_g.get("worst")),
                        "Profit factor": _num_safe(_g.get("profit_factor")),
                    })
                if _brows:
                    st.subheader("Summary numbers")
                    st.table(pd.DataFrame(_brows))
                    st.caption(
                        "Middle return is the median. Half the calls did better than it. "
                        "Half did worse. Profit factor is win money divided by loss money. "
                        "Above 1 means win money is bigger than loss money."
                    )
            except Exception:
                pass

            # Sharpe table, same style as the normal test.
            try:
                _bsharpe = _bs.get("sharpe")
                if _bsharpe:
                    _bsh_rows = []
                    for _row in _bsharpe:
                        if not isinstance(_row, dict):
                            continue
                        _n = _row.get("n")
                        _bsh_rows.append({
                            "Group": str(_row.get("group", "n/a")).replace("Short calls", "Avoided names"),
                            "Calls": int(_n) if isinstance(_n, (int, float)) else "n/a",
                            "Average return": _pct_safe(_row.get("mean_return")),
                            "Sharpe": _num_safe(_row.get("sharpe")),
                            "Sortino": _num_safe(_row.get("sortino")),
                            "Max drawdown": _pct_safe(_row.get("max_drawdown")),
                        })
                    if _bsh_rows:
                        st.subheader("Sharpe ratio (per call) — big test")
                        st.table(pd.DataFrame(_bsh_rows))
                        st.caption(
                            "Risk-free rate: 0%. These are trade returns (one return per call), "
                            "not daily returns, so this Sharpe is not the same as a fund Sharpe ratio."
                        )
            except Exception:
                pass

            # Equity curve, same chart and same words as the normal test.
            try:
                _beq_html = LWC.equity_curve_html(_bs, dark=dark)
                if _beq_html is not None:
                    st.subheader("Equity curve (1,000 dollars per call) — big test")
                    LWC.embed(_beq_html, LWC.EQUITY_HEIGHT)
                    _bn_counts = None
                    try:
                        _bn_counts = len(_btab)
                    except Exception:
                        _bn_counts = None
                    _bcount_note = ""
                    try:
                        if _bn_counts and "Call date" in _btab.columns and len(_btab):
                            _bts = pd.to_datetime(_btab["Call date"], errors="coerce")
                            _bfirst = _bts.min()
                            _n_first = int((_bts == _bfirst).sum())
                            if _n_first > 0:
                                _bcount_note = (
                                    f"{_bn_counts} calls in this test. The lines start at "
                                    f"{1000 * _n_first:,} dollars and add 1,000 dollars for each new call. "
                                )
                    except Exception:
                        _bcount_note = ""
                    st.markdown(
                        "- The bold green line is the strategy. Each call puts 1,000 dollars in one stock. "
                        "The stock is held to the end of the chart. The line is the sum of all calls.\n"
                        "- The dashed line is the S&P 500 (SPY). It gets the same 1,000 dollars on the same call dates. "
                        "Both lines start at the same value.\n"
                        + (f"- {_bcount_note}\n" if _bcount_note else "")
                        + "- Drag on the graph to zoom in. Drag the zoomed view to move it.\n"
                        "- Double-click to go back to the full view. Click a name in the key at the top to show or hide a line.\n"
                    )
            except Exception as _beq_e:
                st.error(f"Chart error: {type(_beq_e).__name__}: {_beq_e}")
            # Random-calls luck check, same pattern as the normal test.
            try:
                _brt = _bs.get("random_test") if isinstance(_bs, dict) else None
                if _brt:
                    _brt_html = LWC.random_bands_html(_brt, dark=dark)
                    if _brt_html is not None:
                        def _brt_pct(_v):
                            return f"{float(_v) * 100:+.1f}%" if isinstance(_v, (int, float)) else "n/a"

                        st.subheader("Random-calls test (the luck check) — big test")
                        LWC.embed(_brt_html, LWC.BANDS_HEIGHT)
                        st.markdown(
                            f"- Middle random result (median): {_brt_pct(_brt.get('median'))}. "
                            f"Random band: 5 percent at {_brt_pct(_brt.get('p5'))} to "
                            f"95 percent at {_brt_pct(_brt.get('p95'))}."
                        )
                        st.markdown(
                            f"- Real average call return: {_brt_pct(_brt.get('real_mean'))}."
                        )
                        _bshare = _brt.get("share_beating")
                        _bshare_text = (
                            f"{float(_bshare) * 100:.1f}% of random runs beat the real result."
                            if isinstance(_bshare, (int, float)) else "n/a"
                        )
                        st.markdown(f"- {_bshare_text}")
                        _bverdict = str(_brt.get("verdict", "unclear")).lower()
                        if _bverdict == "skill":
                            st.markdown(
                                "This looks like skill. The real result sits above almost "
                                "all random runs, so luck alone is a poor explanation."
                            )
                        elif _bverdict == "luck":
                            st.markdown(
                                "This looks like luck. Random calls often did as well or "
                                "better, so the real result could easily come from chance."
                            )
                        else:
                            st.markdown(
                                "This result is not clear. It sits inside the random "
                                "range, so we cannot tell skill from luck."
                            )
                        st.caption(
                            "1000 random runs. Same calls, same dates, same tickers. "
                            "Only Long or Avoid was picked at random each time."
                        )
            except Exception as _brt_e:
                st.error(f"Chart error: {type(_brt_e).__name__}: {_brt_e}")
            # Big gains lift the average. Show both views of the numbers.
            try:
                _bclean = _bs.get("cleaned") if isinstance(_bs, dict) else None
                _bstats2 = _bs.get("stats") or {}
                _ball = _bstats2.get("all") if isinstance(_bstats2, dict) else None
                if isinstance(_bclean, dict) and isinstance(_ball, dict):
                    st.subheader("With and without outliers")
                    st.table(pd.DataFrame([
                        {
                            "View": "All calls",
                            "Calls": int(_ball.get("n")) if isinstance(_ball.get("n"), (int, float)) else "n/a",
                            "Win rate": _pct_safe(_ball.get("win_rate")),
                            "Average return": _pct_safe(_ball.get("avg_return")),
                            "Middle return": _pct_safe(_ball.get("median_return")),
                        },
                        {
                            "View": "Without outliers of 1000% or more",
                            "Calls": int(_bclean.get("n")) if isinstance(_bclean.get("n"), (int, float)) else "n/a",
                            "Win rate": _pct_safe(_bclean.get("win_rate")),
                            "Average return": _pct_safe(_bclean.get("mean_return")),
                            "Middle return": _pct_safe(_bclean.get("median_return")),
                        },
                    ]))
                    st.caption(
                        f"Removed {_bclean.get('n_outliers_removed', 0)} calls with a gain or loss "
                        f"of 1000% or more. One stock can rise many thousand percent over decades. "
                        f"Such calls lift the average a lot. The middle return does not move much, "
                        f"because it ignores the size of the extremes."
                    )
            except Exception:
                pass

            # Split by the market at the call date.
            try:
                _breg = _bs.get("by_regime") if isinstance(_bs, dict) else None
                if isinstance(_breg, dict) and _breg:
                    _breg_rows = []
                    for _rkey, _rlabel in (("good", "Good market"), ("bad", "Bad market"),
                                            ("mixed", "Mixed market"), ("unknown", "No market data")):
                        _rg = _breg.get(_rkey)
                        if not isinstance(_rg, dict):
                            continue
                        _breg_rows.append({
                            "Market at call date": _rlabel,
                            "Calls": int(_rg.get("n")) if isinstance(_rg.get("n"), (int, float)) else "n/a",
                            "Win rate": _pct_safe(_rg.get("win_rate")),
                            "Average return": _pct_safe(_rg.get("mean_return")),
                        })
                    if _breg_rows:
                        st.subheader("Split by the market at the call date")
                        st.table(pd.DataFrame(_breg_rows))
            except Exception:
                pass

            # What this test cannot prove.
            try:
                st.markdown(
                    "**Honest limits**\n"
                    "- Most calls are Long in good markets. Longs win when markets rise. "
                    "This test does not prove the score adds value over buy and hold.\n"
                    "- Big outliers lift the average. One stock can rise many thousand "
                    "percent over decades. See the with and without outliers table above.\n"
                    "- Fees and taxes are not counted. Real trading costs money.\n"
                    "- A long call can lose at most 100 percent. An avoid call is not "
                    "held, so it earns 0 percent.\n"
                    "- Avoid calls are few. Judge them with care."
                )
            except Exception:
                pass

            # Every call in the big test.
            try:
                if _btab is not None and len(_btab):
                    _bshow = _btab.copy()
                    if "Call" in _bshow.columns:
                        _bshow["Call"] = _bshow["Call"].replace({"Short": "Avoid"})
                    for _pc in ("Stock return", "Our return", "vs S&P 500", "S&P 500"):
                        if _pc in _bshow.columns:
                            _bshow[_pc] = (_bshow[_pc] * 100).round(1)
                    for _prc in ("Price then", "Price at check"):
                        if _prc in _bshow.columns:
                            _bshow[_prc] = _bshow[_prc].round(2)
                    st.subheader("Every call in the big test")
                    st.dataframe(_bshow, width="stretch", hide_index=True, height=400)
            except Exception:
                pass

if tab9 is not None:
    with tab9:
        st.subheader("Tier list: all stocks, ranked for the long term")

        # Refresh controls: fetch live Yahoo data and rebuild the tiers.
        _rc1, _rc2, _rc3 = st.columns([1.6, 1.2, 2.2])
        with _rc1:
            _do_refresh = st.button("Refresh data from Yahoo Finance", key="tier_refresh_btn")
        with _rc2:
            _force_refresh = st.checkbox("Force (ignore cache)", key="tier_force_cb")
        if _do_refresh:
            st.session_state.tier_refresh_nonce = st.session_state.get("tier_refresh_nonce", 0) + 1
            st.session_state.tier_refresh_force = bool(_force_refresh)

        _nonce = st.session_state.get("tier_refresh_nonce", 0)
        if _nonce == 0:
            _tier_data = load_tier_data()
            _refreshed_at = _tier_data.get("generated_at") if isinstance(_tier_data, dict) else None
            _updated = None
            _failed = []
            _used_fallback = False
            _refresh_error = None
        else:
            with st.spinner("Refreshing tier data from Yahoo Finance..."):
                _res = refresh_tier_data(_nonce, force=bool(_force_refresh))
            _tier_data = _res["data"]
            _refreshed_at = _res.get("refreshed_at") or (_tier_data.get("generated_at") if isinstance(_tier_data, dict) else None)
            _updated = _res.get("updated")
            _failed = _res.get("failed") or []
            _used_fallback = _res.get("used_fallback", False)
            _refresh_error = _res.get("error")
            if _used_fallback:
                st.warning(
                    "Yahoo Finance did not answer or returned too little data. "
                    "Showing the saved snapshot instead."
                    + (f" ({_refresh_error})" if _refresh_error else "")
                )
            else:
                try:
                    _ts = pd.Timestamp(_refreshed_at).strftime("%d %b %Y %H:%M")
                except Exception:
                    _ts = str(_refreshed_at)
                st.success(f"Data as of {_ts}. Updated {_updated} stocks; {len(_failed)} failed.")
                if _failed:
                    st.caption("Failed: " + ", ".join(_failed[:60]) + ("..." if len(_failed) > 60 else ""))

        if not _tier_data or not _tier_data.get("rows"):
            st.info(
                "The tier list has not been built yet. Run build_rankings.py to fetch "
                "Yahoo Finance data and rank the stock pool."
            )
        else:
            _ranked = _tier_data["rows"]
            _saved = str(_tier_data.get("generated_at", ""))[:10]
            _n = len(_ranked)
            _unranked = _tier_data.get("unranked") or []

            _unranked = _tier_data.get("unranked") or []
            st.caption(
                "A long-only ranking of every stock in the backtest pool. The score "
                "looks at value, profit, cash flow, margins and EBITDA, growth, debt "
                "and the 10 to 30 year outlook. A low tier means a weaker long "
                "candidate today, not a sell signal. Not financial advice."
                + (f" Data as of {_refreshed_at}." if _refreshed_at else (f" Data saved on {_saved}." if _saved else ""))
            )

            # Tier cards: one glance, from the best tier to the weakest.
            _tiers = RK.tier_summary(_ranked)
            _tier_colors = {"S": "#8A6D1D", "A": "#1F7A4D", "B": "#1F63AD",
                            "C": "#B26A00", "D": "#8B3A3A"}
            _card_bg = "#161b22" if dark else "#FFFFFF"
            _card_bd = "#30363d" if dark else "#E3E6EA"
            _card_tx = "#e6edf3" if dark else "#253247"
            _card_mu = "#9aa7b4" if dark else "#5E6877"
            _cards_html = []
            for _t in _tiers:
                _tl = str(_t.get("tier", ""))
                _names = []
                for _tn in (_t.get("top_names") or [])[:3]:
                    _names.append(str(_tn).split(" — ")[0].strip())
                _top_text = ", ".join(_names)
                _cards_html.append(
                    f'<div style="background:{_card_bg};border:1px solid {_card_bd};'
                    f'border-radius:8px;padding:14px 16px;min-width:0;flex:1 1 170px;">'
                    f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px;">'
                    f'<span style="background:{_tier_colors.get(_tl, "#5E6877")};color:#FFFFFF;'
                    f'font-weight:700;font-size:15px;width:28px;height:28px;border-radius:6px;'
                    f'display:inline-flex;align-items:center;justify-content:center;">{_tl}</span>'
                    f'<span style="color:{_card_tx};font-weight:600;font-size:18px;">{int(_t.get("count", 0))} stocks</span>'
                    f'</div>'
                    f'<div style="color:{_card_mu};font-size:12px;line-height:1.45;">'
                    f'Avg score {_t.get("avg_score", 0):.1f} / 100<br>'
                    f'Top: {_top_text or "n/a"}</div>'
                    f'</div>'
                )
            st.markdown(
                '<div style="display:flex;flex-wrap:wrap;gap:10px;margin:6px 0 14px 0;">'
                + "".join(_cards_html) + "</div>",
                unsafe_allow_html=True,
            )
            st.caption(
                "S: 75+ · A: 65–74.9 · B: 55–64.9 · C: 45–54.9 · D: below 45. "
                "The tier cards show the count, the average score and the top three tickers."
            )

            # Filters. They work on ticker, company name, sector and tier.
            _fc1, _fc2, _fc3 = st.columns([2, 1.4, 1])
            with _fc1:
                _q = st.text_input(
                    "Find a stock", "", key="tier_q",
                    placeholder="Ticker or company, for example NVDA or Coca-Cola",
                )
            _sectors = sorted({str(r.get("sector") or "") for r in _ranked if r.get("sector")})
            with _fc2:
                _sector_pick = st.selectbox("Sector", ["All sectors"] + _sectors, key="tier_sector")
            with _fc3:
                _tier_pick = st.selectbox("Tier", ["All tiers", "S", "A", "B", "C", "D"], key="tier_tier")

            _q_low = _q.strip().lower()
            _shown = []
            for _r in _ranked:
                if _sector_pick != "All sectors" and str(_r.get("sector") or "") != _sector_pick:
                    continue
                if _tier_pick != "All tiers" and str(_r.get("tier") or "") != _tier_pick:
                    continue
                if _q_low and _q_low not in str(_r.get("ticker", "")).lower() \
                        and _q_low not in str(_r.get("name", "")).lower():
                    continue
                _shown.append(_r)
            if not _shown:
                st.info("No stock matches these filters. Clear the search or pick another tier.")
            else:
                st.caption(f"Showing {len(_shown)} of {_n} ranked stocks. Scroll the table sideways for more columns.")
                _tbl = RK.to_table(_shown)
                def open_company():
                    rows = st.session_state.tier_pick.selection.rows
                    if rows:
                        st.session_state.stock = _tbl.iloc[rows[0]]["Ticker"]
                        st.toast("Company opened. You can see it in the other tabs.")
                st.dataframe(
                    _tbl,
                    on_select=open_company, selection_mode="single-row", key="tier_pick",
                    hide_index=True,
                    width="stretch",
                    height=640,
                    column_config={
                        "Score": st.column_config.ProgressColumn(
                            "Score (0-100)", min_value=0, max_value=100, format="%.1f"
                        ),
                        "What the company does": st.column_config.TextColumn("What the company does", width="large"),
                        "Why it ranks here": st.column_config.TextColumn("Why it ranks here", width="large"),
                        "10-30 year outlook": st.column_config.TextColumn("10-30 year outlook", width="large"),
                        "Sector": st.column_config.TextColumn("Sector", width="medium"),
                        "Industry": st.column_config.TextColumn("Industry", width="medium"),
                    },
                )

            with st.expander("How the score works and what each tier means"):
                st.markdown(
                    "**Score out of 100**\n"
                    "- Valuation (25 points): DCF upside, P/E against the sector middle, "
                    "EV/EBITDA against the sector middle, and analyst target upside.\n"
                    "- Profitability (15 points): net margin, operating margin, return on "
                    "equity and return on assets.\n"
                    "- Cash flow (15 points): free cash flow margin, free cash flow yield, "
                    "cash versus profit, and free cash flow against debt.\n"
                    "- Margins and EBITDA (10 points): EBITDA margin, gross margin and "
                    "operating margin.\n"
                    "- Growth (10 points): revenue growth and profit growth.\n"
                    "- Balance sheet (5 points): debt against equity, current ratio and "
                    "cash against debt.\n"
                    "- Long-term outlook (20 points): the 10 to 30 year view for the "
                    "industry and sector, plus size, returns, debt and growth.\n\n"
                    "**DCF used for every stock:** five years of fading growth, starting "
                    "at revenue growth capped at 12%, then 2.5% growth for ever; discount "
                    "rate 9%. A negative or missing free cash flow gives no DCF value, so "
                    "that part stays neutral.\n\n"
                    "**Tiers:** S is 75 or more, A is 65 to 74.9, B is 55 to 64.9, C is "
                    "45 to 54.9, D is below 45.\n\n"
                    "**Long-only:** this list looks for the best long-term longs. It never "
                    "looks for ways to bet against a stock. A low tier means the stock is "
                    "expensive, low profit, weak on cash or faces a harder long-term path "
                    "today.\n\n"
                    "The score is a rules-based screen from saved Yahoo Finance data. It "
                    "can be wrong and it is not a promise. Not financial advice."
                )
                if _unranked:
                    _ulist = ", ".join(str(u.get("ticker", "")) for u in _unranked)
                    st.caption(
                        f"Not ranked ({len(_unranked)} names from the pool have no current "
                        f"Yahoo data, usually because they were acquired, taken private or "
                        f"delisted): {_ulist}. Ticker changes are shown under the new symbol "
                        "(FLT is now CPAY, GPS is now GAP, WYN is now TNL)."
                    )

if tab10 is not None:
    with tab10:
        st.subheader("Statement engine: read the statements, find the flags")
        st.caption(
            "Educational, not investment advice. " + SE.NOT_VALID_INDUSTRIES
        )

        _se_src = st.radio(
            "Data source",
            ["Built-in sample", "Upload file", "Yahoo Finance ticker"],
            horizontal=True, key="se_source",
        )
        st.caption(
            "Units: keep every line in the same unit (for example all in millions, "
            "or all in thousands). The engine does not guess units. Ratios do not "
            "depend on the unit; Free cash flow stays in the unit you entered. If "
            "the balance check fails, look for mixed units first."
        )
        _se_df = None
        _se_label = ""
        _se_base = "statements"
        _se_error = None

        def _se_show(v, kind="f2") -> str:
            """Format a value for the screen; never show raw NaN or inf."""
            try:
                x = float(v)
            except (TypeError, ValueError):
                return "n/a"
            if not np.isfinite(x):
                return "n/a"
            if kind == "pct":
                return f"{x:.1%}"
            if kind == "pct2":
                return f"{x:.2f}%"
            if kind == "days":
                return f"{x:.1f}"
            if kind == "x":
                return f"{x:.2f}x"
            if kind == "int":
                return f"{x:,.0f}"
            return f"{x:,.2f}"

        def _se_flag_value(rule, value) -> str:
            try:
                x = float(value)
            except (TypeError, ValueError):
                return "n/a"
            if not np.isfinite(x):
                return "n/a"
            if rule in (SE.FLAG_RULES[0], SE.FLAG_RULES[1], SE.FLAG_RULES[7]):
                return f"{x:+.0%}"
            if rule in (SE.FLAG_RULES[2], SE.FLAG_RULES[4]):
                return f"{x:.2f}x"
            if rule in (SE.FLAG_RULES[3], SE.FLAG_RULES[8]):
                return f"{x:.2f}"
            if rule == SE.FLAG_RULES[5]:
                return f"{x * 100:+.1f} pts"
            if rule == SE.FLAG_RULES[6]:
                return f"{x:,.0f}"
            return f"{x:g}"

        if _se_src == "Built-in sample":
            _se_pick = st.selectbox(
                "Sample company",
                ["None", "Healthy sample (synthetic, for testing only)",
                 "Troubled sample (synthetic, for testing only)"],
                key="se_sample",
            )
            if _se_pick.startswith("Healthy"):
                _se_df = SE.sample_statements(False)
                _se_base = "healthy_synthetic"
                _se_label = (
                    "Synthetic, for testing only: invented numbers for a made-up "
                    "company. Not a real company."
                )
            elif _se_pick.startswith("Troubled"):
                _se_df = SE.sample_statements(True)
                _se_base = "troubled_synthetic"
                _se_label = (
                    "Synthetic, for testing only: invented numbers for a made-up "
                    "company. Not a real company."
                )
            else:
                st.caption(
                    "Pick a sample, upload a CSV or XLSX sheet, or load a ticker from "
                    "Yahoo Finance. The sheet needs line items as rows and fiscal "
                    "years as columns, oldest to newest. Capex and Interest Expense "
                    "must be positive numbers, and all lines must use the same units."
                )

        elif _se_src == "Upload file":
            _se_up = st.file_uploader(
                "Upload statements (CSV or XLSX)", type=["csv", "xlsx"], key="se_upload"
            )
            if _se_up is not None:
                _se_base = str(getattr(_se_up, "name", "statements")).rsplit(".", 1)[0]
                try:
                    _se_df = SE.load_statements(_se_up)
                    _se_label = f"Uploaded file: {_se_up.name}."
                except Exception as _se_exc:
                    _se_error = str(_se_exc)
            else:
                st.caption(
                    "The sheet needs 20 line items as rows and fiscal years as columns, "
                    "oldest to newest. The engine stops with a clear message if a row "
                    "is missing, a cell is blank or not a number, or the balance sheet "
                    "does not balance within 1%."
                )

        else:
            _se_c1, _se_c2 = st.columns([1.2, 1])
            with _se_c1:
                _se_tkr = st.text_input("Ticker", placeholder="KO", key="se_ticker_in")
            with _se_c2:
                st.write("")
                _se_go = st.button("Load from Yahoo Finance", key="se_ticker_btn")
            _se_loaded = st.session_state.get("se_ticker_loaded")
            _se_t = _se_tkr.strip().upper()
            if _se_go and _se_t:
                with st.spinner(f"Loading statements for {_se_t}..."):
                    try:
                        _se_pull = load_statement_ticker(_se_t)
                        _se_loaded = {"ticker": _se_t, "df": _se_pull["df"],
                                      "missing": _se_pull.get("missing") or []}
                        st.session_state.se_ticker_loaded = _se_loaded
                    except Exception as _se_exc:
                        _se_msg = str(_se_exc)
                        _se_error = (
                            _se_msg if _se_msg.startswith(("Yahoo Finance", "That is not a valid"))
                            else f"Yahoo Finance fetch failed for {_se_t}: {_se_msg}"
                        )
            elif _se_loaded and _se_loaded.get("ticker") == _se_t:
                pass
            else:
                _se_loaded = None
            if _se_loaded and not _se_error:
                _se_missing = _se_loaded.get("missing") or []
                if _se_missing:
                    _se_error = (
                        "Yahoo Finance did not return these line items: "
                        + ", ".join(_se_missing)
                        + ". Fill them by hand in a sheet and upload it."
                    )
                else:
                    _se_df = _se_loaded["df"]
                    _se_base = _se_loaded["ticker"]
                    _se_label = (
                        f"Yahoo Finance: {_se_loaded['ticker']}. Fiscal years: "
                        f"{', '.join(str(c) for c in _se_df.columns)}. "
                        "The loader drops an all-empty year and uses total equity "
                        "including minority interest so the balance sheet ties."
                    )
            elif not _se_error:
                st.caption("Type a ticker and press Load from Yahoo Finance.")

        if _se_error:
            st.error(_se_error)
            st.caption("No ratios were computed on this input.")
        elif _se_df is not None:
            try:
                _se_res = SE.analyse(_se_df)
            except Exception as _se_exc:
                _se_error = str(_se_exc)
                st.error(_se_error)
                st.caption("No ratios were computed on this input.")
            else:
                st.caption(_se_label)

                _se_cols = list(_se_res["df"].columns)
                _se_last = _se_cols[-1]
                _se_cagr = _se_res["cagr"]
                _se_flags = _se_res["flags"]
                _se_z_last = _se_res["altman_z"].get(_se_last, np.nan)
                _se_pi_last = _se_res["piotroski"].get(_se_last, None) if _se_last in _se_res["piotroski"].index else None
                _se_m = st.columns(5)
                _se_m[0].metric("Revenue CAGR", _se_show(_se_cagr.get("Revenue"), "pct"))
                _se_m[1].metric("Net income CAGR", _se_show(_se_cagr.get("Net Income"), "pct"))
                _se_m[2].metric("Altman Z (latest)", _se_show(_se_z_last),
                                SE.altman_zone(_se_z_last), delta_color="off", delta_arrow="off")
                _se_m[3].metric("Piotroski F (latest)",
                                "n/a" if _se_pi_last is None else f"{int(_se_pi_last)} / 9")
                _se_m[4].metric("Red flags", str(len(_se_flags)))

                st.subheader("Red flags: the 9 rules")
                st.caption(
                    "Each rule is checked for every year in the sheet (year-over-year "
                    "rules need a prior year). The year shown is the year the rule fired. "
                    "The value that fired it is shown next to the rule. Thresholds are "
                    "conventions, not laws; a human judges."
                )
                st.caption(
                    "Rows each rule uses: DSO = Receivables and Revenue; DIO = "
                    "Inventory and COGS; cash conversion = Operating Cash Flow and Net "
                    "Income; current ratio = Current Assets and Current Liabilities; "
                    "interest coverage = Operating Income and Interest Expense; gross "
                    "margin = Revenue and COGS; free cash flow = Operating Cash Flow and "
                    "Capex; receivables growth = Receivables and Revenue; Altman Z = "
                    "Current Assets, Current Liabilities, Retained Earnings, Operating "
                    "Income, Total Assets, Equity, Total Liabilities and Revenue."
                )
                if _se_flags:
                    for _f in _se_flags:
                        st.markdown(
                            f"**{_f['Rule']}** · fired in **{_f.get('Year', '')}** · value that fired it: "
                            f"**{_se_flag_value(_f['Rule'], _f['Value'])}** "
                            f"(threshold: {_f['Threshold']}).  \n{_f['Message']}"
                        )
                else:
                    st.success("No red flags fired. All 9 rules were checked for every year.")
                with st.expander("All 9 rules and their thresholds"):
                    st.markdown(
                        "- Receivables days (DSO) up more than 15% vs last year.\n"
                        "- Inventory days (DIO) up more than 20% vs last year.\n"
                        "- Cash conversion (CFO / net income) below 0.8x in a profit year.\n"
                        "- Current ratio below 1.0.\n"
                        "- Interest coverage below 3.0x.\n"
                        "- Gross margin down more than 3 points vs last year.\n"
                        "- Free cash flow turned negative (prior year zero or positive).\n"
                        "- Receivables growing more than 1.25 times as fast as revenue.\n"
                        "- Altman Z below 1.8 (distress zone)."
                    )

                st.subheader("13 ratios for every year")
                _se_rd = SE.display_ratios(_se_res["df"]).T
                _se_rd.index.name = None
                _se_rd.columns.name = None
                st.dataframe(_se_rd, width="stretch")
                st.caption(
                    "Average balances are used where a flow is divided by a stock (ROE, "
                    "ROA, asset turnover); the first year uses its ending balance. DSO "
                    "and DIO always use 365 days, including for 52/53-week fiscal years, "
                    "so days stay comparable; a company's own report on a 364-day year "
                    "differs by about 1 day. A ratio that cannot be computed shows n/a "
                    "with a short reason. The Excel report has the full unrounded numbers."
                )

                st.subheader("Scores: Altman Z, Piotroski F, Beneish M")
                _se_scd = SE.display_scores(_se_res)
                _se_scd.index.name = "Score"
                _se_scd.columns.name = None
                st.dataframe(_se_scd, width="stretch")
                st.caption(
                    "Altman Z uses book equity, not market value: safe above 3.0, grey "
                    "from 1.8 to 3.0, distress below 1.8. Piotroski F runs from year 2 "
                    "onward and is always 0 to 9. DuPont: ROE = net margin x asset "
                    "turnover x equity multiplier (average total assets / average "
                    "equity)."
                )
                with st.expander("How the scores work and the 9 Piotroski tests", expanded=True):
                    st.markdown(
                        "**Altman Z (book equity):** 1.2 x working capital / total assets "
                        "+ 1.4 x retained earnings / total assets + 3.3 x operating "
                        "income / total assets + 0.6 x book equity / total liabilities "
                        "+ 1.0 x revenue / total assets. Safe above 3.0, grey from 1.8 "
                        "to 3.0, distress below 1.8.\n\n"
                        "**Piotroski F tests (one point each, year 2 onward):**\n"
                        + "\n".join(SE.PIOTROSKI_TESTS)
                        +                     "\n\n**Beneish M-score:** "
                        + _se_res.get("beneish_note", SE.BENEISH_NOTE)
                        + " M above -1.78 is the usual warning line for possible earnings "
                        "manipulation. Treat it as a prompt to investigate, not proof."
                    )

                with st.expander("Year-on-year growth for every line"):
                    _se_yoy = _se_res["yoy"].copy()
                    _se_yd = pd.DataFrame(index=_se_yoy.index, columns=_se_yoy.columns)
                    for _c in _se_yoy.columns:
                        _se_yd[_c] = [_se_show(v, "pct") for v in _se_yoy[_c]]
                    st.dataframe(_se_yd, width="stretch")
                    st.caption(
                        "Growth is shown only when last year's value is positive and "
                        "the year follows the prior column. A gap year breaks YoY growth "
                        "(shown as n/a). CAGR uses the elapsed fiscal years between the "
                        "first and last column, so a 4-year gap still counts as 4 years."
                    )

                st.download_button(
                    "Download Excel report (.xlsx)",
                    data=SE.report_bytes(_se_res),
                    file_name=f"{_se_base}_statement_report.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="se_download",
                )
                st.caption(
                    "Excel sheets: Statements, Ratios, YoY growth, Scores, Red flags. "
                    "Numbers match the engine values on this screen."
                )

    st.divider()
    st.caption(
        "Method: CAPM cost of equity, WACC, two-stage DCF (5 years + Gordon terminal "
        "value), peer-median multiples, sensitivity grid. Assumptions are yours to change."
    )
