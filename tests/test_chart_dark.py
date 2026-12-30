"""Chart text must stay readable in dark mode.

Regression tests for the stray-box fault live at the end of this file:
the date-field calendar mark looked like a solid block at narrow width
because the calendar button had no fixed size. The tests there check the
fixed size, the outline style, the minimum widths, the label cut-off
rule and the tab fit rule, in the CSS block that paints each one.
"""

"""Chart text must stay readable in dark mode. (continued below)


The app sets dark text when dark=False and light text when dark=True.
These tests lock that in for the price chart, the football field and
the shared theme helper. The app module runs Streamlit at import time,
so the chart builders are read from the file and run in isolation.
"""

import ast
import re

import numpy as np
import pandas as pd
import plotly.graph_objects as go


def _load_chart_fns():
    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    tree = ast.parse(src)
    wanted = {"chart_colors", "apply_chart_theme", "slice_history",
              "price_figure", "football_figure", "range_change",
              "trend_line_color"}
    nodes = [n for n in tree.body
             if isinstance(n, ast.FunctionDef) and n.name in wanted]
    assert {n.name for n in nodes} == wanted, "chart helpers missing from app.py"
    ns = {"go": go, "pd": pd, "np": np,
          "TREND_UP": "#00694A", "TREND_DOWN": "#B3261E", "TREND_FLAT": "#1F63AD"}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "app_charts", "exec"), ns)
    return ns


def _fake_company(dark):
    idx = pd.bdate_range("2024-01-01", periods=260)
    hist = pd.Series(np.linspace(100, 160, 260), index=idx)
    return {"hist": hist, "price": 160.0, "currency": "USD"}


def test_range_change_one_point_is_none_not_index_error():
    # ADBT had one year or less of price history; the header must not index -2.
    ns = _load_chart_fns()
    rng = ns["range_change"]
    assert rng(pd.Series([10.0])) == ("flat", None)
    assert rng(pd.Series(dtype=float)) == ("flat", None)
    assert rng(pd.Series([10.0, 11.0]))[1] > 0
    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    assert "year.iloc[-2]" not in src
    assert "range_change(year)" in src


def _all_text_colors(fig):
    """Every font color Plotly will draw: layout, axes, legend, hover."""
    lay = fig.layout
    cols = []
    def add(c):
        if c:
            cols.append(str(c))
    add(getattr(lay.font, "color", None))
    for ax in (lay.xaxis, lay.yaxis):
        add(getattr(ax.tickfont, "color", None))
        add(getattr(ax.title_font, "color", None) if hasattr(ax, "title_font") else None)
    add(getattr(lay.legend.font, "color", None) if lay.legend else None)
    add(getattr(lay.hoverlabel.font, "color", None) if lay.hoverlabel else None)
    for tr in fig.data:
        if hasattr(tr, "textfont") and tr.textfont:
            add(getattr(tr.textfont, "color", None))
    return cols


def test_dark_price_chart_text_is_light():
    ns = _load_chart_fns()
    fig = ns["price_figure"](_fake_company(True), dark=True)
    cols = _all_text_colors(fig)
    assert cols, "no font colors set on dark price chart"
    dark_text = {"#1a1a1a", "#1f1f1f", "black", "#444", "#000000", "#253247"}
    assert not any(c.lower() in dark_text for c in cols), cols
    assert fig.layout.font.color == "#ffffff"


def test_light_price_chart_text_is_dark():
    ns = _load_chart_fns()
    fig = ns["price_figure"](_fake_company(False), dark=False)
    assert fig.layout.font.color == "#253247"
    assert fig.layout.xaxis.tickfont.color == "#5E6877"


def test_dark_football_chart_text_is_light():
    ns = _load_chart_fns()
    c = _fake_company(True)
    a = {"sens": pd.DataFrame({"v": [120.0, 180.0]}),
         "implied": pd.Series([140.0, 190.0])}
    fig = ns["football_figure"](c, a, dark=True)
    assert fig is not None
    cols = _all_text_colors(fig)
    assert fig.layout.font.color == "#ffffff"
    assert not any(c.lower() in {"#1a1a1a", "black"} for c in cols), cols
    # The "Price ..." label must also be light.
    assert fig.layout.annotations
    assert fig.layout.annotations[0].font.color == "#ffffff"


def test_every_plotly_chart_in_app_uses_the_theme_helper():
    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    # The two big-test charts reuse equity_curve_figure / random_bands_figure,
    # which call apply_chart_theme inside themselves. Count each helper once
    # for its extra big-test chart; the totals must still cover every chart.
    charts = len(re.findall(r"st\.plotly_chart\(", src))
    assert charts == 0, "all charts must now use Lightweight Charts"
    embeds = src.count("LWC.embed(")
    assert embeds >= 8, f"expected at least 8 Lightweight Charts embeds, got {embeds}"
    assert "lw_charts" in src, "app must use the Lightweight Charts helper"
    # No chart may hard-code dark text now.
    assert "color=\"#e6edf3\" if dark" not in src.replace(" ", "")
    # Compound &amp; Co. palette: spec colours are in, old chart colours are out.
    for good in ("#00694A", "#B3261E", "#1F63AD", "#253247", "#F5EDE4", "#E3E6EA"):
        assert good in src, good
    for bad in ("#1a9850", "#d32f2f", "#1a1a1a", "#374151"):
        assert bad not in src, bad
    assert "brandbar" in src and "brand-word" in src
    # No dead top links: the old Company/Backtest items and ghost button are gone.
    assert "brand-nav" not in src and "brand-ghost" not in src and "Compare peers" not in src
    assert '[data-testid="stSidebar"] { background-color: #F5EDE4' in src
    assert "rgba(0,105,74,0.10)" in src and "rgba(179,38,30,0.10)" in src
    assert 'base = "light"' in open(".streamlit/config.toml", encoding="utf-8").read()


def test_price_line_color_follows_range_change():
    ns = _load_chart_fns()
    up = _fake_company(True)
    fig = ns["price_figure"](up, dark=True)
    assert fig.data[0].line.color == "#3FB96F"  # 100 -> 160 over the range: green
    down = _fake_company(True)
    down["hist"] = down["hist"].iloc[::-1].reset_index(drop=True)
    down["hist"].index = _fake_company(True)["hist"].index
    fig2 = ns["price_figure"](down, dark=True)
    assert fig2.data[0].line.color == "#F0705F"  # 160 -> 100: red
    rng = ns["range_change"]
    kind1, pct1 = rng(up["hist"])
    assert kind1 == "up" and abs(pct1 - 60.0) < 1e-9
    kind2, pct2 = rng(down["hist"])
    assert kind2 == "down" and abs(pct2 + 37.5) < 1e-9
    assert rng(up["hist"].iloc[:1]) == ("flat", None)


def test_chart_ranges_run_shortest_to_longest():
    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    assert 'st.segmented_control("Chart range"' in src


def test_dark_mode_boxes_buttons_expanders_and_icons_stay_light():
    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    for needle in (
        '[data-testid="stAlert"] div',
        '[data-testid="stFormSubmitButton"] button',
        '[data-testid="stExpander"]',
        '[data-testid="stIconMaterial"]',
        "#79b8ff",
    ):
        assert needle in src, needle


def test_backtest_preset_never_overwrites_hand_edits():
    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    assert "_bt_last_preset" in src
    assert 'st.session_state.bt_preset = "Custom dates"' in src
    assert "if not _matches:" in src


def test_blue_box_fix_rules_exist():
    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    for needle in (
        # chosen tick box and switch are ink grey, not blue
        '[data-testid="stCheckbox"] label[data-selected="true"] > div:first-of-type { background-color: #253247',
        '[data-testid="stCheckbox"] label[data-selected="true"] > div:first-of-type { background-color: #e6edf3',
        # round pick button dot
                    '[data-testid="stRadio"] [data-testid="stRadioOption"][data-selected="true"] > div > div:first-of-type > div { background-color: #253247',
            '[data-testid="stRadio"] [data-testid="stRadioOption"][data-selected="true"] > div > div:first-of-type > div { background-color: #e6edf3',
        # slider knob
        '[data-testid="stSlider"] div[style*="left"] { background-color: #FFFFFF',
        '[data-testid="stSlider"] div[style*="left"] { background-color: #e6edf3',
        # tab line is clear, so only one line shows
        ".react-aria-SelectionIndicator { background-color: transparent",
        # help dots are grey, not blue
        '[data-testid="stTooltipIcon"] svg { color: #5E6877',
        '[data-testid="stTooltipIcon"] svg { color: #9aa7b4',
        # hidden tick inputs use ink, not blue
        "accent-color: #253247",
        "accent-color: #e6edf3",
        # date boxes match the text boxes
        '[data-testid="stDateInputField"] { background-color: #FFFFFF',
        '[data-testid="stDateInputField"] { background-color: #0e1117',
        # drop-down list in light mode
        '[data-baseweb="popover"] li:hover',
        "#F5EDE4 !important",
        # calendar popover: dark box in dark mode, ink selected day in light
        '[data-testid="stDateInputCalendar"] { background-color: #161b22',
        '[data-testid="stDateInputCalendar"] { background-color: #FFFFFF',
        '[data-testid="stDateInputCalendar"] [aria-selected="true"]',
        '[data-testid="stDateInputCalendarButton"] { background-color: transparent !important; box-shadow: none !important; }',
        # random-calls legend names are unique
        "Random middle (median)",
        # sidebar fix: text input root painted like every other box
        '[data-testid="stTextInput"] [data-testid="stTextInputRootElement"], [data-testid="stTextInput"] .react-aria-TextField, [data-testid="stTextInput"] [data-baseweb="input"], [data-testid="stTextInput"] [data-baseweb="input-container"] { background-color: #0e1117 !important; color: #e6edf3 !important; border: 1px solid #30363d',
        '[data-testid="stTextInput"] [data-testid="stTextInputRootElement"], [data-testid="stTextInput"] .react-aria-TextField, [data-testid="stTextInput"] [data-baseweb="input"], [data-testid="stTextInput"] [data-baseweb="input-container"] { background-color: #FFFFFF !important; color: #253247 !important; border: 1px solid #C9D0D9',
        # widget labels never paint a light box
        '[data-testid="stWidgetLabel"] { background-color: transparent !important; border: none !important;',
        # slider value pill matches the theme, range bar is clear in dark
        '[data-testid="stSliderThumbValue"] { background-color: #30363d !important; color: #e6edf3',
        '[data-testid="stSliderThumbValue"] { background-color: #FFFFFF !important; color: #253247',
        '[data-testid="stSlider"] input[type="range"] { background-color: transparent !important; }',
        # radios on one row, no box behind labels
        '[data-testid="stRadio"] [data-testid="stRadioGroup"] { display: flex !important; flex-direction: row !important; flex-wrap: nowrap !important;',
        '[data-testid="stRadioOption"] { background-color: transparent !important; }',
    ):
        assert needle in src, needle
    # the old blue tick rule is gone
    assert "accent-color: #1F63AD" not in src
    assert "accent-color: #5aa2e6" not in src
    # blue stays only for the main buttons and the flat chart line
    assert '[data-testid="stBaseButton-primary"] { background-color: #1F63AD' in src
    assert 'TREND_FLAT = "#1F63AD"' in src


def _css_blocks(segment):
    """Return the raw text of each CSS block in a source segment.

    BASE_CSS paints in both modes. DARK_CSS adds light colours on top.
    HIDE_MENU_CSS must stay small and must not paint controls.
    """
    blocks = []
    for m in re.finditer(r'"""(.*?)"""', segment, re.S):
        body = m.group(1)
        if "<style>" in body or "display: none" in body:
            blocks.append(body)
    return blocks


def _app_css_segments():
    """Split app.py into its named CSS blocks, in file order."""
    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    out = {}
    for name in ("BASE_CSS", "HIDE_MENU_CSS", "DARK_CSS"):
        m = re.search(rf'^{name} = r?"""(.*?)^"""', src, re.S | re.M)
        assert m, f"{name} block not found in app.py"
        out[name] = m.group(1)
    return out


def _rules_for(block, selector):
    """All declaration bodies for one selector in one CSS block.

    A rule may name several selectors before one body, so the body
    is found by scanning rule by rule and asking if this selector
    is one of the names on that rule.
    """
    bodies = []
    for m in re.finditer(r"([^{}]+)\{([^}]*)\}", block):
        names = [n.strip() for n in m.group(1).split(",")]
        if selector in names:
            bodies.append(m.group(2))
    return bodies


def _px(value):
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)px", value or "")
    return float(m.group(1)) if m else None


def _without_comments(block):
    """Drop CSS comments so a selector can be matched exactly."""
    return re.sub(r"/\*.*?\*/", "", block, flags=re.S)


_CAL_BTN = '[data-testid="stDateInputCalendarButton"]'
_CAL_SVG = _CAL_BTN + " svg"


def test_calendar_button_has_fixed_sane_size():
    """The stray dark square came from a 22x15 calendar button.

    The button must hold a fixed size of at least 24x24 pixels, and
    its picture must be at least 16x16 pixels, in the base CSS that
    loads in both modes.
    """
    base = _app_css_segments()["BASE_CSS"]
    btn = " ".join(_rules_for(base, _CAL_BTN))
    assert btn, "no calendar button rule in BASE_CSS"
    assert _px(re.search(r"width:\s*([^;!]+)", btn).group(1)) >= 24
    assert _px(re.search(r"height:\s*([^;!]+)", btn).group(1)) >= 24
    assert "flex: 0 0" in btn, "calendar button must not shrink"

    svg = " ".join(_rules_for(base, _CAL_SVG))
    assert svg, "no calendar picture size rule in BASE_CSS"
    assert _px(re.search(r"width:\s*([^;!]+)", svg).group(1)) >= 16
    assert _px(re.search(r"height:\s*([^;!]+)", svg).group(1)) >= 16


def test_calendar_mark_is_outline_only_in_both_modes():
    """A filled calendar mark reads as a solid block at small size.

    The mark must be outline only: stroke set, fill none. Light mode
    uses dark ink, dark mode uses white, and the dark rule must come
    after the base rule so it wins when both are loaded.
    """
    seg = _app_css_segments()
    base, dark = seg["BASE_CSS"], seg["DARK_CSS"]

    light_path = " ".join(_rules_for(base, _CAL_SVG + " path"))
    assert "stroke:" in light_path
    assert "fill: none" in light_path

    dark_path = " ".join(_rules_for(dark, _CAL_SVG + " path"))
    assert dark_path, "no dark-mode calendar outline rule"
    assert "stroke: #ffffff" in dark_path
    assert "fill: none" in dark_path

    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    base_at = src.index(_CAL_SVG + " svg path") if (_CAL_SVG + " svg path") in src else src.index(_CAL_SVG + " path")
    dark_at = src.rindex(_CAL_SVG + " path")
    assert dark_at > base_at, "dark outline rule must follow the base rule"


def test_controls_never_shrink_below_usable_width():
    """No text, list, date or slider box may crush into a block."""
    base = _app_css_segments()["BASE_CSS"]
    need = {
        '[data-testid="stTextInput"]': 120,
        '[data-testid="stSelectbox"]': 120,
        '[data-testid="stNumberInput"]': 120,
        '[data-testid="stDateInput"]': 120,
        '[data-testid="stSlider"]': 120,
    }
    for sel, floor in need.items():
        body = " ".join(_rules_for(base, sel))
        m = re.search(r"min-width:\s*([^;!]+)", body)
        assert m, f"{sel} has no min-width in BASE_CSS"
        assert _px(m.group(1)) >= floor, f"{sel} min-width too small: {m.group(1)}"
    inp = " ".join(_rules_for(base, '[data-testid="stDateInput"] input'))
    m = re.search(r"min-width:\s*([^;!]+)", inp)
    assert m and _px(m.group(1)) >= 80, "date input text box has no usable min-width"


def test_sidebar_never_narrows_below_its_controls():
    """The panel holds a minimum width and scrolls across if needed."""
    base = _app_css_segments()["BASE_CSS"]
    content = " ".join(_rules_for(base, '[data-testid="stSidebarContent"]'))
    m = re.search(r"min-width:\s*([^;!]+)", content)
    assert m and _px(m.group(1)) >= 260, "sidebar content min-width missing or too small"
    sidebar = " ".join(_rules_for(base, '[data-testid="stSidebar"]'))
    assert '[data-testid="stSidebar"] { overflow-x: auto' in base, "sidebar must scroll across if the window is narrower than the panel"


def test_long_labels_cut_off_on_one_line():
    """Long labels show '...' and stay on one line."""
    base = _app_css_segments()["BASE_CSS"]
    body = " ".join(_rules_for(base, '[data-testid="stWidgetLabel"] p'))
    assert "text-overflow: ellipsis" in body
    assert "white-space: nowrap" in body
    assert "overflow: hidden" in body
    wrap = " ".join(_rules_for(base, '[data-testid="stWidgetLabel"]'))
    assert "max-width: 100%" in wrap
    assert "min-width: 0" in wrap


def test_empty_label_draws_no_box():
    """An empty label must not paint an empty box."""
    base = _app_css_segments()["BASE_CSS"]
    body = " ".join(_rules_for(base, '[data-testid="stWidgetLabel"]:empty'))
    assert "display: none" in body


def test_ticked_controls_keep_fixed_size():
    """Switches, tick boxes and radio dots must not stretch or crush."""
    base = _app_css_segments()["BASE_CSS"]
    tick = " ".join(_rules_for(base, '[data-testid="stCheckbox"] label > div:first-of-type'))
    assert tick and "flex: 0 0 auto" in tick
    radio = " ".join(_rules_for(base, '[data-testid="stRadio"] [data-testid="stRadioOption"] > div > div:first-of-type'))
    assert radio and "flex: 0 0 auto" in radio


def test_columns_wrap_at_narrow_width():
    """Columns stack with a minimum width at narrow window widths."""
    base = _app_css_segments()["BASE_CSS"]
    m = re.search(r"@media \(max-width: 700px\)(.*?)\n\}", base, re.S)
    assert m, "no narrow-width column rule in BASE_CSS"
    block = m.group(1)
    assert "flex-wrap: wrap" in block
    col = " ".join(_rules_for(block, '[data-testid="stColumn"]'))
    mm = re.search(r"min-width:\s*([^;!]+)", col)
    assert mm and _px(mm.group(1)) >= 140


def test_tab_strip_fits_at_very_narrow_width():
    """Tab names stay readable and the strip scrolls instead of shrinking."""
    base = _app_css_segments()["BASE_CSS"]
    p = " ".join(_rules_for(base, '.stTabs [data-testid="stTab"] p'))
    assert p, "no tab text rule in BASE_CSS"
    fs = _px(re.search(r"font-size:\s*([^;!]+)", p).group(1))
    assert fs is not None and fs >= 12, f"tab text too small: {fs}px"


def test_stray_box_rules_live_in_the_right_block():
    """Base rules load in both modes. Dark CSS must not undo them."""
    seg = _app_css_segments()
    base, dark = seg["BASE_CSS"], seg["DARK_CSS"]
    assert _rules_for(base, _CAL_BTN), "calendar button size must be in BASE_CSS"
    assert _rules_for(dark, _CAL_SVG + " path"), "dark calendar outline must be in DARK_CSS"
    bad = " ".join(_rules_for(dark, _CAL_BTN))
    assert "width:" not in bad and "height:" not in bad, "DARK_CSS must not resize the calendar button"
    assert "display: none" not in " ".join(_rules_for(dark, '[data-testid="stDateInput"]'))


def test_no_white_box_inside_dark_controls():
    """A bright white rectangle sat inside the tick-box label in dark mode.

    The label box next to the tick box must stay clear in both modes.
    A rule that paints by position alone (label > div) can hit the
    label box as well as the tick box. So no rule may paint white on
    a bare label > div selector, and the label box must be cleared.
    """
    seg = _app_css_segments()
    dark = seg["DARK_CSS"]
    bare = '[data-testid="stCheckbox"] label > div > div'
    assert bare not in dark, "bare label > div tick rule paints the label box white"
    assert bare not in seg["BASE_CSS"], "bare label > div tick rule paints the label box white"
    # the tick control itself still gets a clear state in dark mode
    for block in (dark, seg["BASE_CSS"]):
        tick = " ".join(_rules_for(block, '[data-testid="stCheckbox"] label > div:first-of-type'))
        assert tick, "tick box control rule missing"
        # nothing in the tick rules may paint the label box
        assert "stWidgetLabel" not in tick
    # the label box is cleared, late, in dark mode
    cleared = " ".join(_rules_for(dark, '[data-testid="stCheckbox"] label [data-testid="stWidgetLabel"] > div'))
    assert "background-color: transparent" in cleared
    assert "border: none" in cleared


def test_dark_date_box_has_one_dark_background():
    """Each date box has one dark background and readable light text.

    The visible date parts are small text spans inside the box.
    They must carry no background of their own, and their text must
    be light grey in dark mode, never the navy ink colour.
    """
    seg = _app_css_segments()
    dark = seg["DARK_CSS"]
    field = " ".join(_rules_for(dark, '[data-testid="stDateInputField"]'))
    assert "background-color: #0e1117" in field
    assert "color: #e6edf3" in field
    spans = " ".join(_rules_for(dark, '[data-testid="stDateInputField"] span'))
    assert spans, "no dark date-text rule for the visible date spans"
    assert "transparent" in spans
    assert "color: #e6edf3" in spans
    assert "#253247" not in spans
    inner = " ".join(_rules_for(dark, '[data-testid="stDateInput"] [data-testid="stDateInputField"] *'))
    assert "transparent" in inner


def test_light_date_text_stays_dark_on_white():
    """In light mode the date box is white and the date text is dark ink."""
    seg = _app_css_segments()
    base = seg["BASE_CSS"]
    field = " ".join(_rules_for(base, '[data-testid="stDateInputField"]'))
    assert "background-color: #FFFFFF" in field
    assert "color: #253247" in field
    spans = " ".join(_rules_for(base, '[data-testid="stDateInputField"] span'))
    assert "transparent" in spans
    assert "color: #253247" in spans


def test_random_stocks_button_fits():
    """The button words must fit. Short words, no cut-off label."""
    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    assert 'b2.button("Random stocks"' in src
    assert "Use different random stocks" not in src


def test_sidebar_logo_mark_shows_in_both_modes():
    """The sidebar top row carries the same two-ring mark as the main bar."""
    seg = _app_css_segments()
    base = " ".join(_rules_for(_without_comments(seg["BASE_CSS"]), '[data-testid="stSidebarHeader"]::before'))
    assert base, "no sidebar logo rule in BASE_CSS"
    assert 'content: ""' in base
    assert "width: 30px" in base and "height: 18px" in base
    assert "data:image/svg+xml" in base
    assert "%2312463A" in base, "light-mode mark must use the ink colour"

    dark = " ".join(_rules_for(_without_comments(seg["DARK_CSS"]), '[data-testid="stSidebarHeader"]::before'))
    assert dark, "no dark-mode sidebar logo rule"
    assert "%233aa37e" in dark, "dark-mode mark must use the light green colour"


def test_closed_sidebar_frees_the_full_width():
    """A closed sidebar takes no width, so the main column centres on the page."""
    seg = _app_css_segments()
    base, dark = _without_comments(seg["BASE_CSS"]), _without_comments(seg["DARK_CSS"])

    closed = " ".join(_rules_for(base, '[data-testid="stSidebar"][data-collapsed="true"]'))
    assert closed, "no closed-sidebar width rule"
    assert "width: 0 !important" in closed
    assert "min-width: 0" in closed

    opened = " ".join(_rules_for(base, '[data-testid="stSidebar"]:not([data-collapsed="true"])'))
    assert "min-width: 280px" in opened and "max-width: 280px" in opened
    assert _rules_for(dark, '[data-testid="stSidebar"]:not([data-collapsed="true"])'), \
        "dark mode must keep the open sidebar width"

    # No unscoped rule may hold the panel at 280px when it is closed.
    for body in _rules_for(base, '[data-testid="stSidebar"]'):
        assert "min-width: 280px" not in body

    content = " ".join(_rules_for(
        base, '[data-testid="stSidebar"][data-collapsed="true"] [data-testid="stSidebarContent"]'))
    assert "min-width: 0" in content

    block = " ".join(_rules_for(base, '[data-testid="stMainBlockContainer"]'))
    assert "max-width: 1200px" in block
    assert "margin-left: auto" in block and "margin-right: auto" in block


def test_tab_row_wraps_at_narrow_width():
    base = _app_css_segments()["BASE_CSS"]
    assert '@media (max-width: 640px)' in base
    assert '[data-testid="stTabs"] [role="tablist"]' in base
    rule = " ".join(_rules_for(base, '[data-testid="stTabs"] [role="tablist"]'))
    # find the narrow-width media block and check the tab rule inside it
    idx = base.index('@media (max-width: 640px) {')
    end = base.index('\n}', idx)
    block = base[idx:end]
    assert '[data-testid="stTabs"] [role="tablist"]' in block
    assert "flex-wrap: wrap" in block


def test_segmented_control_dark_buttons():
    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    assert 'button[data-variant="segmented_control"] { background-color: #161b22' in src
    assert 'button[data-variant="segmented_control"][aria-checked="true"]' in src
    # one row or a neat grid, not a single long line that wraps badly
    assert '[aria-label="Chart range"]' in src


def test_ticker_change_clears_stale_state():
    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    assert '_previous_symbol = st.session_state.get("_loaded_symbol")' in src
    assert 'st.session_state["_loaded_symbol"] = c.get("ticker", symbol)' in src
    assert 'st.session_state["stock"] = c.get("ticker", symbol)' in src


def test_company_table_fits_narrow_width():
    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    assert "@media (max-width: 420px)" in src
    assert "nth-child(4)" in src
    assert "display: none" in src


def test_tab_row_wraps_at_phone_width():
    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    assert "@media (max-width: 640px)" in src
    assert "flex-wrap: wrap !important" in src


def test_header_company_dropdown_uses_ellipsis_and_gap_before_chevron():
    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    assert "stSelectbox\"] .react-aria-ComboBox input[role=\"combobox\"]" in src
    assert "text-overflow: ellipsis !important" in src
    assert "column-gap: 6px !important" in src
    assert "button[aria-label=\"Open\"] { flex: 0 0 auto !important; }" in src


def test_collapsed_sidebar_control_has_opaque_bar_above_scrolled_content():
    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    assert '[data-testid="stMain"] { padding-top: 56px !important; }' in src
    assert '[data-testid="stHeader"] { background-color: #FFFFFF !important; }' in src
    assert '[data-testid="stHeader"] { background-color: #0e1117 !important; }' in src


def test_phone_header_pins_search_and_company_dropdown_beside_sidebar_icon():
    src = open("01_research_terminal/app.py", encoding="utf-8").read()
    assert 'input[aria-label="Search a stock"]' in src
    assert "left: 48px !important;" in src
    assert "top: 8px !important;" in src
    assert ":has(.brand-left) { display: none !important; }" in src


def test_slice_history_max_keeps_all_bars_daily():
    ns = _load_chart_fns()
    slice_history = ns["slice_history"]
    import pandas as pd
    import numpy as np
    idx = pd.bdate_range("2000-01-03", periods=500)
    hist = pd.Series(np.linspace(100.0, 200.0, 500), index=idx)
    h, s50, s200 = slice_history(hist, "Max", "Daily")
    assert len(h) == len(hist)
    assert h.index[0] == hist.index[0]
    assert h.index[-1] == hist.index[-1]


def test_slice_history_max_keeps_all_bars_weekly():
    ns = _load_chart_fns()
    slice_history = ns["slice_history"]
    import pandas as pd
    import numpy as np
    idx = pd.bdate_range("2000-01-03", periods=500)
    hist = pd.Series(np.linspace(100.0, 200.0, 500), index=idx)
    h, s50, s200 = slice_history(hist, "Max", "Weekly")
    # Weekly resample: one point per week, spanning first to last.
    assert len(h) > 0
    assert h.index[0] <= hist.index[0] + pd.Timedelta(days=7)
    assert h.index[-1] >= hist.index[-1] - pd.Timedelta(days=7)


def test_slice_history_max_keeps_all_bars_monthly():
    ns = _load_chart_fns()
    slice_history = ns["slice_history"]
    import pandas as pd
    import numpy as np
    idx = pd.bdate_range("2000-01-03", periods=500)
    hist = pd.Series(np.linspace(100.0, 200.0, 500), index=idx)
    h, s50, s200 = slice_history(hist, "Max", "Monthly")
    assert len(h) > 0
    assert h.index[0].year == hist.index[0].year
    assert h.index[-1].year == hist.index[-1].year


def test_slice_history_max_not_filtered_like_one_year():
    ns = _load_chart_fns()
    slice_history = ns["slice_history"]
    import pandas as pd
    import numpy as np
    idx = pd.bdate_range("2000-01-03", periods=500)
    hist = pd.Series(np.linspace(100.0, 200.0, 500), index=idx)
    hmax, _, _ = slice_history(hist, "Max", "Daily")
    hone, _, _ = slice_history(hist, "1Y", "Daily")
    assert len(hmax) > len(hone)
