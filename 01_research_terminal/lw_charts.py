"""TradingView Lightweight Charts helper for the Equity Research Terminal.

Targets lightweight-charts 5.4.0. That is the version in Harshad's fork
(github.com/elucidly28-ops/lightweight-charts, package.json "version": "5.4.0",
master branch) and in the official docs (Version: 5.4).

Every chart in the app is built here and shown with
``streamlit.components.v1.html``. One look for every chart: dark background in
dark mode, readable light text, green up / red down, crosshair with a value
tooltip, wheel zoom, drag to pan, double-click or Reset to fit the data, and a
fixed height so the chart never collapses or jumps. The library is loaded from
a CDN with an exact version pin. If both CDNs fail, the chart box shows a
clear message instead of a blank box or a crash.
"""

from __future__ import annotations

import datetime as _dt
import html
import json
import math
import re

import pandas as pd

LWC_VERSION = "5.4.0"
CDN_PRIMARY = (
    f"https://unpkg.com/lightweight-charts@{LWC_VERSION}/dist/"
    "lightweight-charts.standalone.production.js"
)
CDN_FALLBACK = (
    f"https://cdn.jsdelivr.net/npm/lightweight-charts@{LWC_VERSION}/dist/"
    "lightweight-charts.standalone.production.js"
)
NO_DATA_MSG = "No chart data to show."
LOAD_ERROR_MSG = (
    "Chart library could not load from the internet. Check your connection, "
    "then refresh the page."
)
RENDER_ERROR_MSG = "The chart could not be drawn."

# Fixed heights. The app passes the same height to the component iframe.
PRICE_HEIGHT = 430
FOOTBALL_HEIGHT = 300
COMPARE_HEIGHT = 320
EQUITY_HEIGHT = 500
BANDS_HEIGHT = 380
RETURNS_HEIGHT = 420

FONT_CSS = "Inter,-apple-system,'Segoe UI','Helvetica Neue',Arial,sans-serif"
FONT_JS = "Inter, -apple-system, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif"

# Ordered category slots are mapped to UTC day timestamps (chart time scale).
CATEGORY_BASE = 1577836800  # 2020-01-01T00:00:00Z
CATEGORY_STEP = 86400

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_VALID_TYPES = {"line", "area", "histogram", "candlestick", "bar", "baseline"}


def palette(dark: bool) -> dict:
    """Chart colours that match the app in dark and light mode."""
    if dark:
        return {
            "bg": "#0e1117", "text": "#e6edf3", "muted": "#9aa7b4",
            "grid": "rgba(230,237,243,0.08)", "border": "#30363d",
            "crosshair": "rgba(230,237,243,0.55)", "label_bg": "#30363d",
            "up": "#3FB96F", "down": "#F0705F", "flat": "#79B8FF",
            "price_up": "#3FB96F", "price_down": "#F0705F",
            "fill_up": "rgba(63,185,111,0.16)", "fill_down": "rgba(240,112,95,0.16)",
            "fill_flat": "rgba(121,184,255,0.14)",
            "tooltip_bg": "#161b22", "tooltip_bd": "#30363d",
            "legend_bg": "rgba(14,17,23,0.86)", "btn_bg": "#161b22",
            "zero": "#8b949e", "sma50": "#79B8FF", "sma200": "#9aa7b4",
            "pe": "#79B8FF", "ev": "#F0A58A", "range": "#79B8FF",
            "strategy": "#3FB96F", "band": "rgba(46,158,99,0.28)",
        }
    return {
        "bg": "#FFFFFF", "text": "#253247", "muted": "#5E6877",
        "grid": "rgba(37,50,71,0.10)", "border": "#E3E6EA",
        "crosshair": "rgba(37,50,71,0.45)", "label_bg": "#253247",
        "up": "#00694A", "down": "#B3261E", "flat": "#1F63AD",
        "price_up": "#00694A", "price_down": "#B3261E",
        "fill_up": "rgba(0,105,74,0.10)", "fill_down": "rgba(179,38,30,0.10)",
        "fill_flat": "rgba(31,99,173,0.10)",
        "tooltip_bg": "#FFFFFF", "tooltip_bd": "#C9D0D9",
        "legend_bg": "rgba(255,255,255,0.90)", "btn_bg": "#FFFFFF",
        "zero": "#7a7a7a", "sma50": "#1F63AD", "sma200": "#5E6877",
        "pe": "#1F63AD", "ev": "#E58A6B", "range": "#1F63AD",
        "strategy": "#00694A", "band": "rgba(46,158,99,0.22)",
    }


def _finite(value):
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _clean_time(t, time_mode: str):
    if time_mode in ("category", "intraday"):
        f = _finite(t)
        if f is None:
            return None
        return int(round(f))
    if isinstance(t, pd.Timestamp):
        return None if pd.isna(t) else t.strftime("%Y-%m-%d")
    if isinstance(t, (_dt.datetime, _dt.date)):
        return t.strftime("%Y-%m-%d")
    if isinstance(t, str):
        s = t.strip()[:10]
        if _DATE_RE.match(s):
            try:
                _dt.datetime.strptime(s, "%Y-%m-%d")
                return s
            except ValueError:
                return None
    return None


def _clean_data(data, typ: str, time_mode: str):
    if data is None:
        return []
    pts = {}
    try:
        rows = list(data)
    except TypeError:
        return []
    for raw in rows:
        if not isinstance(raw, dict):
            continue
        t = _clean_time(raw.get("time"), time_mode)
        if t is None:
            continue
        if typ in ("candlestick", "bar"):
            o = _finite(raw.get("open"))
            h = _finite(raw.get("high"))
            lo = _finite(raw.get("low"))
            c = _finite(raw.get("close"))
            if None in (o, h, lo, c):
                continue
            pt = {"time": t, "open": o, "high": max(h, o, c, lo),
                  "low": min(lo, o, c, h), "close": c}
            for key in ("color", "borderColor", "wickColor"):
                if isinstance(raw.get(key), str):
                    pt[key] = raw[key]
        else:
            v = _finite(raw.get("value"))
            if v is None:
                continue
            pt = {"time": t, "value": v}
            if isinstance(raw.get("color"), str):
                pt["color"] = raw["color"]
        pts[t] = pt
    ordered = sorted(pts.keys())
    return [pts[k] for k in ordered]


def _clean_format(fmt):
    out = {}
    if not isinstance(fmt, dict):
        return out
    if isinstance(fmt.get("prefix"), str):
        out["prefix"] = fmt["prefix"]
    if isinstance(fmt.get("suffix"), str):
        out["suffix"] = fmt["suffix"]
    d = fmt.get("decimals")
    if isinstance(d, (int, float)) and 0 <= d <= 6:
        out["decimals"] = int(d)
    if fmt.get("signed"):
        out["signed"] = True
    return out


def _clean_options(opts):
    out = {}
    if not isinstance(opts, dict):
        return out
    for k, v in opts.items():
        if not isinstance(k, str):
            continue
        if isinstance(v, bool) or isinstance(v, (int, float)):
            if isinstance(v, float) and not math.isfinite(v):
                continue
            out[k] = v
        elif isinstance(v, str):
            out[k] = v
    return out


def _clean_series(series, time_mode: str):
    out = []
    for s in (series or []):
        if not isinstance(s, dict):
            continue
        typ = str(s.get("type", "line")).lower()
        if typ not in _VALID_TYPES:
            typ = "line"
        data = _clean_data(s.get("data"), typ, time_mode)
        if not data:
            continue
        item = {
            "type": typ,
            "name": str(s.get("name", "")),
            "color": str(s.get("color", "#1F63AD")),
            "data": data,
            "options": _clean_options(s.get("options")),
            "format": _clean_format(s.get("format")),
        }
        base = _finite(s.get("base"))
        if base is not None and typ == "histogram":
            item["base"] = base
        if s.get("tooltip_band"):
            item["tooltip_band"] = True
        if isinstance(s.get("legend_color"), str):
            item["legend_color"] = s["legend_color"]
        tips = s.get("tooltip_raw")
        if isinstance(tips, dict):
            clean_tips = {}
            for k, v in tips.items():
                f = _finite(v)
                if f is not None:
                    clean_tips[str(k)] = f
            if clean_tips:
                item["tooltip_raw"] = clean_tips
        out.append(item)
    return out


def _clean_lines(lines):
    out = []
    for pl in (lines or []):
        if not isinstance(pl, dict):
            continue
        price = _finite(pl.get("price"))
        if price is None:
            continue
        item = {"price": price,
                "color": str(pl.get("color", "#1F63AD")),
                "lineWidth": int(pl.get("lineWidth", 1)),
                "lineStyle": int(pl.get("lineStyle", 2)),
                "axisLabelVisible": bool(pl.get("axisLabelVisible", True))}
        if isinstance(pl.get("title"), str):
            item["title"] = pl["title"]
        out.append(item)
    return out


def _style(dark: bool, height: int) -> str:
    p = palette(dark)
    return f"""<style>
html,body{{margin:0;padding:0;background:{p['bg']};color:{p['text']};overflow:hidden;}}
*{{box-sizing:border-box;}}
#wrap{{position:relative;width:100%;height:{int(height)}px;background:{p['bg']};border:1px solid {p['border']};border-radius:8px;overflow:hidden;font-family:{FONT_CSS};}}
#chart{{position:absolute;inset:0;}}
#legend{{position:absolute;top:8px;left:70px;z-index:3;display:flex;flex-wrap:wrap;align-items:center;gap:3px 11px;max-width:calc(100% - 136px);padding:3px 8px;border-radius:6px;background:{p['legend_bg']};font-size:11px;font-weight:500;line-height:1.5;color:{p['text']};pointer-events:none;}}
.lg-item{{display:inline-flex;align-items:center;gap:5px;white-space:nowrap;}}
.lg-dot{{display:inline-block;width:9px;height:9px;border-radius:50%;flex:0 0 auto;}}
.lg-dot.dash{{width:14px;height:0;border-radius:0;border-top:2px dashed currentColor;background:none !important;}}
.lg-unit{{color:{p['muted']};font-weight:400;}}
#reset{{position:absolute;top:8px;left:8px;z-index:4;background:{p['btn_bg']};color:{p['text']};border:1px solid {p['border']};border-radius:6px;font-family:{FONT_CSS};font-size:11px;font-weight:500;line-height:1.2;padding:4px 8px;cursor:pointer;}}
#reset:hover{{border-color:{p['muted']};}}
#tooltip{{position:absolute;z-index:5;display:none;pointer-events:none;background:{p['tooltip_bg']};border:1px solid {p['tooltip_bd']};border-radius:8px;padding:6px 9px;font-size:11.5px;line-height:1.5;color:{p['text']};box-shadow:0 4px 14px rgba(0,0,0,0.22);max-width:78%;}}
.tt-time{{color:{p['muted']};margin-bottom:2px;font-weight:500;}}
.tt-row{{display:flex;align-items:center;gap:6px;}}
.tt-val{{margin-left:auto;padding-left:10px;font-weight:600;font-variant-numeric:tabular-nums;}}
#msg{{position:absolute;inset:0;display:none;align-items:center;justify-content:center;text-align:center;padding:18px;font-size:13px;color:{p['muted']};background:{p['bg']};z-index:6;}}
#msg.show{{display:flex;}}
#catlabels{{position:absolute;left:0;bottom:1px;height:18px;z-index:3;overflow:hidden;pointer-events:none;}}
.cat-label{{position:absolute;top:0;transform:translateX(-50%);font-size:10px;font-weight:500;line-height:18px;white-space:nowrap;color:{p['muted']};}}
</style>"""


def _legend_html(items, axis_title: str, dark: bool) -> str:
    parts = []
    for it in items:
        name = html.escape(str(it.get("name", "")))
        color = html.escape(str(it.get("color", palette(dark)["text"])), quote=True)
        if it.get("style") == "dash":
            parts.append(
                f'<span class="lg-item"><span class="lg-dot dash" '
                f'style="color:{color};"></span>{name}</span>'
            )
        else:
            parts.append(
                f'<span class="lg-item"><span class="lg-dot" '
                f'style="background:{color};"></span>{name}</span>'
            )
    # One legend only: the custom one. The axis unit is not drawn here, so it
    # cannot collide with the series entries.
    return "".join(parts)


_HEAD = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width, initial-scale=1">'
    "<title>{title}</title>"
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    '<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600'
    '&display=swap" rel="stylesheet">'
)


def _empty_html(dark: bool, height: int, title: str, message: str, kind: str) -> str:
    title_esc = html.escape(title or "Chart")
    return (
        _HEAD.format(title=title_esc)
        + _style(dark, height)
        + "</head><body>"
        + f'<div id="wrap" data-chart="{html.escape(kind)}" data-height="{int(height)}" '
        + f'data-version="{LWC_VERSION}" data-empty="1">'
        + f'<div id="chart" role="img" aria-label="{title_esc}"></div>'
        + '<div id="legend" style="display:none"></div>'
        + f'<div id="msg" class="show" role="status">{html.escape(message)}</div>'
        + "</div></body></html>"
    )


def chart_html(
    series,
    *,
    dark: bool = False,
    height: int = 420,
    time_mode: str = "date",
    title: str = "Financial chart",
    kind: str = "line",
    legend=None,
    axis_title: str = "",
    price_lines=None,
    price_format=None,
    axis_labels=None,
    hover_labels=None,
    cat_labels=None,
    y_min=None,
    y_max=None,
    zero_line: bool = False,
    time_visible: bool = False,
    time_zone: str = "",
    bar_spacing: float = 8,
    right_offset: float = 2,
    max_bar_spacing: float = 72,
    empty_message: str = NO_DATA_MSG,
) -> str:
    """Build the full HTML for one Lightweight Charts chart.

    ``series`` is a list of dicts: type (line, area, histogram, candlestick,
    bar, baseline), name, color, data (list of {time, value} or
    {time, open, high, low, close}), optional options, format, base,
    tooltip_raw. Bad, missing and non-finite values are dropped. Times are
    sorted and de-duplicated. Empty data returns a clear message, not a crash.
    """
    if time_mode not in ("date", "category", "intraday"):
        time_mode = "date"
    clean = _clean_series(series, time_mode)
    if not clean:
        return _empty_html(dark, height, title, empty_message, kind)
    p = palette(dark)
    if legend is None:
        legend = []
        for s in clean:
            dash = s["options"].get("lineStyle") == 2
            legend.append({
                "name": s["name"],
                "color": s.get("legend_color", s["color"]),
                "style": "dash" if dash else "dot",
            })
        for pl in _clean_lines(price_lines):
            legend.append({"name": pl.get("title") or "Reference", "color": pl["color"],
                           "style": "dash" if pl["lineStyle"] == 2 else "dot"})
    price_lines = _clean_lines(price_lines)
    fmt = _clean_format(price_format) or {"decimals": 2}
    labels = [str(x) if x is not None else "" for x in (axis_labels or [])]
    hovers = [str(x) if x is not None else "" for x in (hover_labels or [])]
    clean_cats = []
    for item in (cat_labels or []):
        if not isinstance(item, dict):
            continue
        ct = _clean_time(item.get("time"), "category")
        if ct is None or item.get("text") in (None, ""):
            continue
        entry = {"time": ct, "text": str(item["text"])}
        sh = _finite(item.get("shift"))
        if sh is not None and sh != 0:
            entry["shift"] = sh
        clean_cats.append(entry)
    cfg = {
        "version": LWC_VERSION,
        "cdn_primary": CDN_PRIMARY,
        "cdn_fallback": CDN_FALLBACK,
        "load_error": LOAD_ERROR_MSG,
        "render_error": RENDER_ERROR_MSG,
        "height": int(height),
        "font": FONT_JS,
        "kind": kind,
        "time_mode": time_mode,
        "time_visible": bool(time_visible),
        "time_zone": str(time_zone or ""),
        "series": clean,
        "price_lines": price_lines,
        "price_format": fmt,
        "axis_labels": labels if time_mode == "category" else [],
        "hover_labels": hovers if time_mode == "category" else [],
        "cat_labels": clean_cats if time_mode == "category" else [],
        "category_base": CATEGORY_BASE,
        "category_step": CATEGORY_STEP,
        "bar_spacing": float(bar_spacing),
        "right_offset": float(right_offset),
        "max_bar_spacing": float(max_bar_spacing),
        "zero_line": bool(zero_line),
        "theme": {k: p[k] for k in (
            "bg", "text", "muted", "grid", "border", "crosshair",
            "label_bg", "tooltip_bg", "tooltip_bd", "zero")},
    }
    ymin, ymax = _finite(y_min), _finite(y_max)
    if ymin is not None:
        cfg["y_min"] = ymin
    if ymax is not None:
        cfg["y_max"] = ymax
    if time_mode == "category":
        cfg["category_base"] = int(CATEGORY_BASE)
        cfg["category_step"] = int(CATEGORY_STEP)
    data_json = json.dumps(cfg, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    title_esc = html.escape(title or "Chart")
    legend_html = _legend_html(legend, axis_title, dark)
    return (
        _HEAD.format(title=title_esc)
        + _style(dark, height)
        + "</head><body>"
        + f'<div id="wrap" data-chart="{html.escape(kind)}" data-height="{int(height)}" '
        + f'data-version="{LWC_VERSION}">'
        + f'<div id="chart" role="img" aria-label="{title_esc}"></div>'
        + f'<div id="legend">{legend_html}</div>'
        + '<button id="reset" type="button" title="Fit all data">Reset</button>'
        + '<div id="tooltip" aria-hidden="true"></div>'
        + '<div id="catlabels" aria-hidden="true"></div>'
        + '<div id="msg" role="status"></div>'
        + "</div>"
        + "<script>window.__LWC_CONFIG__ = " + data_json + ";</script>"
        + "<script>" + _JS + "</script>"
        + f'<script src="{CDN_PRIMARY}" '
        + 'onload="window.__lwcChart && window.__lwcChart.boot()" '
        + 'onerror="window.__lwcChart && window.__lwcChart.fallback()"></script>'
        + "</body></html>"
    )


def _money_format(currency: str = "USD") -> dict:
    return {"prefix": "$" if (currency or "USD") == "USD" else "", "decimals": 2}


def _range_kind(series):
    try:
        clean = series.dropna() if series is not None else None
    except Exception:
        return "flat", None
    if clean is None or len(clean) < 2:
        return "flat", None
    start, end = float(clean.iloc[0]), float(clean.iloc[-1])
    if start <= 0:
        return "flat", None
    pct = (end / start - 1) * 100
    if pct > 0:
        return "up", pct
    if pct < 0:
        return "down", pct
    return "flat", pct


def price_chart_html(c, dark=False, show_sma50=True, show_sma200=True, hist=None,
                     sma50=None, sma200=None, intraday=False, height=PRICE_HEIGHT):
    """Price area chart with optional SMA 50 and SMA 200 lines."""
    try:
        h = c["hist"] if hist is None else hist
        h = h.dropna()
    except Exception:
        h = pd.Series(dtype=float)
    if sma50 is None or sma200 is None:
        try:
            full = c["hist"].dropna()
            sma50 = full.rolling(50).mean() if sma50 is None else sma50
            sma200 = full.rolling(200).mean() if sma200 is None else sma200
        except Exception:
            sma50, sma200 = pd.Series(dtype=float), pd.Series(dtype=float)
    p = palette(dark)
    kind, _pct = _range_kind(h)
    line = {"up": p["price_up"], "down": p["price_down"]}.get(kind, p["flat"])
    fill = {"up": p["fill_up"], "down": p["fill_down"]}.get(kind, p["fill_flat"])
    currency = (c or {}).get("currency", "USD") if isinstance(c, dict) else "USD"
    fmt = _money_format(currency)

    def pts(series):
        out = []
        if series is None:
            return out
        try:
            s = series.dropna()
        except Exception:
            return out
        for idx, val in s.items():
            try:
                ts = pd.Timestamp(idx)
                t = int(ts.timestamp()) if intraday else ts.strftime("%Y-%m-%d")
                fv = float(val)
            except Exception:
                continue
            if math.isfinite(fv):
                out.append({"time": t, "value": fv})
        return out

    series = [{
        "type": "area", "name": "Price", "color": line,
        "data": pts(h), "format": fmt,
        "options": {"lineWidth": 2, "lineType": 2,
                    "topColor": fill, "bottomColor": "rgba(0,0,0,0)",
                    "lastValueVisible": False, "priceLineVisible": False},
    }]
    if show_sma50 and sma50 is not None and len(pts(sma50)) > 0:
        series.append({
            "type": "line", "name": "SMA 50", "color": p["sma50"],
            "data": pts(sma50), "format": fmt,
            "options": {"lineWidth": 1, "lineType": 2},
        })
    if show_sma200 and sma200 is not None and len(pts(sma200)) > 0:
        series.append({
            "type": "line", "name": "SMA 200", "color": p["sma200"],
            "data": pts(sma200), "format": fmt,
            "options": {"lineWidth": 1, "lineType": 2, "lineStyle": 2},
        })
    return chart_html(
        series, dark=dark, height=height,
        time_mode="intraday" if intraday else "date",
        y_min=0,
        right_offset=6,
        title=f"{c.get('name', 'Company') if isinstance(c, dict) else 'Company'}: price chart",
        kind="price", axis_title=f"Price ({currency})", price_format=fmt,
        time_visible=bool(intraday), time_zone="America/New_York" if intraday else "",
        empty_message=f"No price data to chart for {(c or {}).get('ticker', 'this company') if isinstance(c, dict) else 'this company'}.",
    )


def football_chart_html(c, a, dark=False, height=FOOTBALL_HEIGHT):
    """Valuation range (football field) as range candles plus the price line.

    Each range is a candle body from low to high (no wick). The current price
    is a dashed horizontal price line. Returns None when there is no range, so
    the app keeps its old behaviour of hiding this block.
    """
    if not isinstance(a, dict) or not isinstance(c, dict):
        return None
    names, lo, hi = [], [], []
    try:
        sens = a.get("sens")
        if sens is not None:
            v = pd.Series(sens.values.ravel() if hasattr(sens, "values") else []).apply(pd.to_numeric, errors="coerce").dropna()
            if len(v):
                names.append("DCF (WACC ±1%)")
                lo.append(float(v.min()))
                hi.append(float(v.max()))
        implied = a.get("implied")
        if implied is not None:
            v = pd.Series(implied).apply(pd.to_numeric, errors="coerce").dropna()
            if len(v):
                names.append("Peer multiples")
                lo.append(float(v.min()))
                hi.append(float(v.max()))
    except Exception:
        return None
    if not names:
        return None
    p = palette(dark)
    price = _finite(c.get("price"))
    lo_arr = [min(x, y) for x, y in zip(lo, hi) if math.isfinite(x) and math.isfinite(y)]
    hi_arr = [max(x, y) for x, y in zip(lo, hi) if math.isfinite(x) and math.isfinite(y)]
    labels = names
    if not lo_arr:
        return None
    span = max(max(hi_arr) - min(lo_arr), abs(price or 0) * 0.05, 1.0)
    data = []
    slot_times = []
    for i, (name, l, h) in enumerate(zip(names, lo, hi)):
        l, h = min(l, h), max(l, h)
        if not (math.isfinite(l) and math.isfinite(h)):
            continue
        pad = 0
        if h - l < span * 0.004:
            pad = span * 0.004
        slot_times.append(CATEGORY_BASE + i * 2 * CATEGORY_STEP)
        data.append({
            "time": slot_times[-1],
            "open": l - pad, "close": h + pad, "high": h + pad, "low": l - pad,
        })
    padded = [""] * ((2 * (len(data) - 1)) + 1)
    for i, n in enumerate(names[:len(data)]):
        padded[2 * i] = n
    if not data:
        return None
    currency = c.get("currency", "USD")
    fmt = _money_format(currency)
    price_lines = []
    legend = [{"name": n, "color": p["range"], "style": "dot"} for n in names]
    if price is not None:
        label = f"Price {price:,.2f}"
        price_lines.append({
            "price": price, "color": p["text"], "lineWidth": 1, "lineStyle": 2,
            "axisLabelVisible": True, "title": label,
        })
        legend.append({"name": label, "color": p["text"], "style": "dash"})
    return chart_html(
        [{
            "type": "candlestick", "name": names[0], "color": p["range"],
            "data": data, "format": fmt,
            "options": {
                "upColor": p["range"], "downColor": p["range"],
                "borderUpColor": p["range"], "borderDownColor": p["range"],
                "borderVisible": False, "wickVisible": False,
            },
        }],
        dark=dark, height=height, time_mode="category", kind="football",
        title=f"{c.get('name', 'Company')}: valuation range",
        legend=legend, axis_title="Value per share", price_format=fmt,
        price_lines=price_lines, axis_labels=padded, hover_labels=padded,
        cat_labels=[{"time": t, "text": n}
                    for t, n in zip(slot_times, names[:len(slot_times)])],
        bar_spacing=28, max_bar_spacing=56, right_offset=0.6,
    )


def equity_curve_html(summary, dark=False, height=EQUITY_HEIGHT):
    """Backtest equity curve: strategy line and matched S&P 500 (SPY) line."""
    try:
        if not isinstance(summary, dict):
            return None
        eq = summary.get("equity")
        if not isinstance(eq, dict):
            return None

        def xy(points):
            out = []
            if points is None:
                return out
            items = points.items() if hasattr(points, "items") else points
            try:
                items = list(items)
            except Exception:
                return out
            for item in items:
                try:
                    if not isinstance(item, (list, tuple)) or len(item) < 2:
                        continue
                    xv, yv = item[0], _finite(item[1])
                    if yv is None:
                        continue
                    ts = pd.Timestamp(xv)
                    if pd.isna(ts):
                        continue
                    out.append({"time": ts.strftime("%Y-%m-%d"), "value": yv})
                except Exception:
                    continue
            return out

        p = palette(dark)
        fmt = {"prefix": "$", "decimals": 0}
        series = []
        strat = xy(eq.get("strategy"))
        if strat:
            series.append({"type": "line", "name": "Strategy", "color": p["strategy"],
                           "data": strat, "format": fmt,
                           "options": {"lineWidth": 3}})
        spy = xy(eq.get("spy"))
        if spy:
            series.append({"type": "line", "name": "S&P 500 (SPY)", "color": p["text"],
                           "data": spy, "format": fmt,
                           "options": {"lineWidth": 2, "lineStyle": 2}})
        if not series:
            return None
        return chart_html(
            series, dark=dark, height=height, kind="equity",
            title="Backtest equity curve", axis_title="Dollars ($)", price_format=fmt,
        )
    except Exception:
        return None


def _pct_format(decimals=1):
    return {"suffix": "%", "decimals": decimals, "signed": True}


def random_bands_html(rt, dark=False, height=BANDS_HEIGHT):
    """Random-calls band: random 5-95% band, real average, median line."""
    try:
        if not isinstance(rt, dict):
            return None
        vals = {}
        for key in ("real_mean", "median", "p5", "p95"):
            f = _finite(rt.get(key))
            if f is None:
                return None
            vals[key] = f
        p = palette(dark)
        fmt = _pct_format(1)
        band_name = "Random band (5% to 95%)"
        real_name = "Real strategy"
        t0 = CATEGORY_BASE
        t1 = CATEGORY_BASE + 3 * CATEGORY_STEP
        p5, p95 = sorted((vals["p5"] * 100, vals["p95"] * 100))
        real = vals["real_mean"] * 100
        median = vals["median"] * 100
        lo = min(0.0, p5, real, median)
        hi = max(0.0, p95, real, median)
        pad = max((hi - lo) * 0.12, 0.5)
        series = [
            {"type": "histogram", "name": band_name, "color": p["band"],
             "base": p5, "tooltip_band": True, "format": fmt,
             "data": [{"time": t0, "value": p95}]},
            {"type": "histogram", "name": real_name, "color": p["up"],
             "format": fmt, "data": [{"time": t1, "value": real}]},
        ]
        price_lines = [{
            "price": median, "color": p["flat"], "lineWidth": 1, "lineStyle": 2,
            "axisLabelVisible": True, "title": "Random middle (median)",
        }]
        legend = [
            {"name": band_name, "color": "#2e9e63", "style": "dot"},
            {"name": real_name, "color": p["up"], "style": "dot"},
            {"name": "Random middle (median)", "color": p["flat"], "style": "dash"},
        ]
        return chart_html(
            series, dark=dark, height=height, time_mode="category", kind="bands",
            title="Random calls: where the real result sits", legend=legend,
            axis_title="Average call return (%)", price_format=fmt,
            price_lines=price_lines,
            axis_labels=[band_name, "", "", real_name],
            hover_labels=[band_name, "", "", real_name],
            cat_labels=[{"time": t0, "text": band_name}, {"time": t1, "text": real_name}],
            y_min=lo - pad, y_max=hi + pad,
            bar_spacing=40, max_bar_spacing=64, right_offset=0.5,
        )
    except Exception:
        return None


def multiples_bar_html(cmp, dark=False, height=COMPARE_HEIGHT):
    """Peer multiples: grouped P/E and EV/EBITDA bars per ticker."""
    p = palette(dark)
    fmt = {"suffix": "x", "decimals": 1}
    title = "Peer multiples: P/E and EV/EBITDA"
    cols = [("pe", "P/E", p["pe"]), ("ev_ebitda", "EV/EBITDA", p["ev"])]
    try:
        tickers = [str(t) for t in cmp.index]
    except Exception:
        return chart_html([{"type": "histogram", "name": "P/E", "data": []}],
                          dark=dark, height=height, title=title, kind="multiples")
    n = len(tickers)
    try:
        med = cmp[["pe", "ev_ebitda"]].stack().median()
        cap = float(med) * 3 if _finite(med) is not None else None
    except Exception:
        cap = None
    if cap is None or not math.isfinite(cap) or cap <= 0:
        try:
            vals = pd.to_numeric(cmp[["pe", "ev_ebitda"]].stack(), errors="coerce").dropna()
            cap = float(vals.max()) * 1.1 if len(vals) else 1.0
        except Exception:
            cap = 1.0
    if cap <= 0:
        cap = 1.0
    labels = [""] * (2 * n)
    series = [{"type": "histogram", "name": name, "color": color, "data": [],
               "format": fmt, "tooltip_raw": {}} for _, name, color in cols]
    for i, tk in enumerate(tickers):
        labels[2 * i] = tk
        labels[2 * i + 1] = tk
        for j, (col, _name, _color) in enumerate(cols):
            try:
                raw = cmp.loc[cmp.index[i], col]
                rawf = _finite(raw)
            except Exception:
                rawf = None
            if rawf is None:
                continue
            t = CATEGORY_BASE + (2 * i + j) * CATEGORY_STEP
            series[j]["data"].append({"time": t, "value": min(max(rawf, 0.0), cap)})
            series[j]["tooltip_raw"][str(t)] = rawf
    if not any(s["data"] for s in series):
        return chart_html([{"type": "histogram", "name": "P/E", "data": []}],
                          dark=dark, height=height, title=title, kind="multiples",
                          empty_message="No peer multiple data to chart.")
    legend = [{"name": name, "color": color, "style": "dot"} for _, name, color in cols]
    return chart_html(
        series, dark=dark, height=height, time_mode="category", kind="multiples",
        title=title, legend=legend, price_format=fmt,
        axis_labels=labels, hover_labels=labels,
        cat_labels=[{"time": CATEGORY_BASE + 2 * i * CATEGORY_STEP, "text": tk,
                     "shift": 0.5} for i, tk in enumerate(tickers)],
        y_min=0.0, y_max=cap * 1.12, bar_spacing=12, max_bar_spacing=44,
        right_offset=1.0,
    )


def returns_bar_html(table, dark=False, height=RETURNS_HEIGHT):
    """Backtest bar chart: our return (in percent) on each call."""
    p = palette(dark)
    title = "Our return on each call"
    fmt = {"suffix": "%", "decimals": 0, "signed": True}
    empty = chart_html([{"type": "histogram", "name": "Our return", "data": []}],
                       dark=dark, height=height, title=title, kind="returns",
                       empty_message="No call results to chart.")
    try:
        if table is None or len(table) == 0:
            return empty
        tks = [str(x) for x in table["Ticker"].tolist()]
        rets = table["Our return"].tolist()
        results = table["Result"].tolist() if "Result" in table.columns else [""] * len(tks)
    except Exception:
        return empty
    data, labels = [], []
    for i, (tk, ret, res) in enumerate(zip(tks, rets, results)):
        rf = _finite(ret)
        if rf is None:
            continue
        t = CATEGORY_BASE + i * CATEGORY_STEP
        color = p["up"] if str(res) == "Right" else p["down"]
        data.append({"time": t, "value": rf * 100.0, "color": color})
        labels.append((t, tk))
    if not data:
        return empty
    idx = {t: tk for t, tk in labels}
    all_labels = [idx.get(CATEGORY_BASE + i * CATEGORY_STEP, "") for i in range(len(tks))]
    legend = [
        {"name": "Right call", "color": p["up"], "style": "dot"},
        {"name": "Wrong call", "color": p["down"], "style": "dot"},
    ]
    return chart_html(
        [{"type": "histogram", "name": "Our return", "color": p["up"],
          "data": data, "format": fmt}],
        dark=dark, height=height, time_mode="category", kind="returns",
        title=title, legend=legend, price_format=fmt, zero_line=True,
        axis_labels=all_labels, hover_labels=all_labels,
        cat_labels=[{"time": CATEGORY_BASE + i * CATEGORY_STEP, "text": tk}
                    for i, tk in enumerate(tks)
                    if _finite(rets[i]) is not None],
        bar_spacing=16, max_bar_spacing=56, right_offset=1.0,
    )


def embed(html_text: str, height: int) -> None:
    """Show one chart HTML string in Streamlit at a fixed height."""
    import streamlit.components.v1 as components

    components.html(html_text, height=int(height), scrolling=False)


_JS = r"""
(function(){
  var cfg = window.__LWC_CONFIG__;
  if (!cfg) return;
  var wrap = document.getElementById('wrap');
  var msg = document.getElementById('msg');
  var tooltip = document.getElementById('tooltip');
  var booted = false;
  function fail(text){ if (booted) return; msg.textContent = text; msg.classList.add('show'); }
  function boot(){
    if (booted) return;
    if (!window.LightweightCharts) { fail(cfg.load_error); return; }
    try {
      draw(); booted = true; msg.classList.remove('show');
      if (window.__lwcTimer) clearTimeout(window.__lwcTimer);
    } catch (e) { fail(cfg.render_error + ' ' + (e && e.message ? e.message : e)); }
  }
  function fallback(){
    if (window.LightweightCharts) { boot(); return; }
    if (window.__lwcFallbackTried) { fail(cfg.load_error); return; }
    window.__lwcFallbackTried = true;
    if (window.__lwcTimer) clearTimeout(window.__lwcTimer);
    var s = document.createElement('script');
    s.src = cfg.cdn_fallback;
    s.onload = boot;
    s.onerror = function(){ fail(cfg.load_error); };
    document.head.appendChild(s);
  }
  window.__lwcChart = { boot: boot, fallback: fallback };
  window.__lwcTimer = setTimeout(function(){
    if (!window.LightweightCharts && !booted) fallback();
  }, 8000);

  function mk(tag, cls, text){
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }
  function fmtNum(v, f){
    if (v === null || v === undefined || !isFinite(v)) return 'n/a';
    f = f || {};
    var d = (f.decimals !== undefined && f.decimals !== null) ? f.decimals : 2;
    var n = Number(v), a = Math.abs(n);
    var body = a.toLocaleString('en-US', {minimumFractionDigits: d, maximumFractionDigits: d});
    var sign = n < 0 ? '-' : (f.signed && n > 0 ? '+' : '');
    return sign + (f.prefix || '') + body + (f.suffix || '');
  }
  function fmtDate(t){
    function day(ts){
      try {
        return new Intl.DateTimeFormat('en-US',
          {timeZone:'UTC', day:'2-digit', month:'short', year:'numeric'}).format(ts);
      } catch (e) { return String(t); }
    }
    if (typeof t === 'string') {
      var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(t);
      return m ? day(new Date(Date.UTC(+m[1], +m[2]-1, +m[3]))) : t;
    }
    if (typeof t === 'number') {
      if (cfg.time_mode === 'intraday') {
        try {
          return new Intl.DateTimeFormat('en-US',
            {timeZone: cfg.time_zone || 'America/New_York', day:'2-digit', month:'short',
             hour:'2-digit', minute:'2-digit', hour12:false}).format(new Date(t * 1000));
        } catch (e) { return String(t); }
      }
      return day(new Date(t * 1000));
    }
    if (t && typeof t === 'object' && t.year) {
      return day(new Date(Date.UTC(t.year, t.month - 1, t.day)));
    }
    return String(t);
  }

  function draw(){
    var LC = window.LightweightCharts, T = cfg.theme;
    var el = document.getElementById('chart');
    var labels = cfg.axis_labels || [], hovers = cfg.hover_labels || [];
    function catIndex(time){ return Math.round((time - cfg.category_base) / cfg.category_step); }
    function timeLabel(time){
      if (cfg.time_mode === 'category') {
        var i = catIndex(time);
        return hovers[i] !== undefined ? hovers[i] : (labels[i] !== undefined ? labels[i] : '');
      }
      return fmtDate(time);
    }
    function pfmt(f){
      f = f || cfg.price_format || {};
      var d = (f.decimals !== undefined && f.decimals !== null) ? f.decimals : 2;
      return {
        type: 'custom',
        minMove: 1 / Math.pow(10, d),
        formatter: function(p){ if (!isFinite(p) || p < 0) return ''; return fmtNum(p, f); }
      };
    }
    var ts = {
      borderColor: T.border,
      rightOffset: cfg.right_offset !== undefined ? cfg.right_offset : 2,
      fixLeftEdge: true,
      barSpacing: cfg.bar_spacing || 8,
      maxBarSpacing: cfg.max_bar_spacing || 72,
      minBarSpacing: 0.01,
      ticksVisible: cfg.time_mode !== 'category',
      timeVisible: !!cfg.time_visible,
      secondsVisible: false
    };
    if (cfg.time_mode === 'category') {
      ts.tickMarkFormatter = function(){ return ''; };
    } else if (cfg.time_mode === 'date') {
      // Daily/weekly/monthly axes: show the year and short month names only,
      // never a bare day number such as "2" at the right edge.
      ts.tickMarkFormatter = function(time, tickMarkType){
        var d;
        if (typeof time === 'string') d = new Date(time + 'T00:00:00Z');
        else if (typeof time === 'number') d = new Date(time * 1000);
        else if (time && time.year) d = new Date(Date.UTC(time.year, time.month - 1, time.day));
        else return '';
        if (isNaN(d.getTime())) return '';
        if (tickMarkType === 0) return String(d.getUTCFullYear());
        if (tickMarkType === 1 || tickMarkType === 2) {
          return d.toLocaleString('en-US', { timeZone: 'UTC', month: 'short' });
        }
        return '';
      };
    }
    var chart = LC.createChart(el, {
      autoSize: true, width: 640, height: cfg.height,
      layout: {
        background: { type: 'solid', color: T.bg },
        textColor: T.text, fontFamily: cfg.font, fontSize: 11.5,
        attributionLogo: false
      },
      grid: { vertLines: { color: T.grid }, horzLines: { color: T.grid } },
      rightPriceScale: { borderColor: T.border, scaleMargins: { top: 0.10, bottom: 0.0 } },
      leftPriceScale: { visible: false },
      timeScale: ts,
      crosshair: {
        mode: LC.CrosshairMode.Normal,
        vertLine: { color: T.crosshair, width: 1, style: 3, labelBackgroundColor: T.label_bg },
        horzLine: { color: T.crosshair, width: 1, style: 3, labelBackgroundColor: T.label_bg }
      },
      localization: {
        priceFormatter: function(p){ return fmtNum(p, cfg.price_format); }
      },
      handleScroll: { mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
      handleScale: { axisPressedMouseMove: true, mouseWheel: true, pinch: true },
      kineticScroll: { touch: true, mouse: false }
    });
    var defs = {
      area: LC.AreaSeries, line: LC.LineSeries, histogram: LC.HistogramSeries,
      candlestick: LC.CandlestickSeries, bar: LC.BarSeries, baseline: LC.BaselineSeries
    };
    var apis = [], metas = [];
    cfg.series.forEach(function(s){
      var o = { priceLineVisible: false, lastValueVisible: false };
      if (s.options) Object.keys(s.options).forEach(function(k){ o[k] = s.options[k]; });
      if (s.type === 'area') { if (!o.lineColor && s.color) o.lineColor = s.color; }
      else if (s.type !== 'candlestick') { if (!o.color && s.color) o.color = s.color; }
      o.priceFormat = pfmt(s.format);
      if (s.base !== undefined && s.base !== null) o.base = s.base;
      if (cfg.y_min !== undefined || cfg.y_max !== undefined) {
        (function(ymin, ymax){
          o.autoscaleInfoProvider = function(original){
            var r = original();
            var range = (r && r.priceRange) ? r.priceRange : { minValue: 0, maxValue: 1 };
            var mn = (ymin !== undefined && ymin !== null) ? ymin : range.minValue;
            var mx = (ymax !== undefined && ymax !== null) ? ymax : range.maxValue;
            if (!isFinite(mn)) mn = 0;
            if (!isFinite(mx)) mx = 1;
            if (mx <= mn) mx = mn + 1;
            return { priceRange: { minValue: mn, maxValue: mx } };
          };
        })(cfg.y_min, cfg.y_max);
      }
      var api = chart.addSeries(defs[s.type] || LC.LineSeries, o);
      api.setData(s.data);
      apis.push(api); metas.push(s);
    });
    (cfg.price_lines || []).forEach(function(pl){
      if (apis.length) apis[0].createPriceLine(pl);
    });
    if (cfg.zero_line && apis.length) {
      apis[0].createPriceLine({
        price: 0, color: T.zero, lineWidth: 1, lineStyle: 0,
        axisLabelVisible: false, lineVisible: true
      });
    }
    var catBox = document.getElementById('catlabels');
    var cats = cfg.cat_labels || [];
    function placeLabels(){
      if (!catBox) return;
      catBox.textContent = '';
      if (!cats.length && cfg.time_mode === 'date') {
        try {
          var tsc = chart.timeScale();
          var psW = 0;
          try { psW = chart.priceScale('right').width() || 0; } catch (e) {}
          catBox.style.right = Math.round(psW) + 'px';
          var maxW = wrap.clientWidth - psW;
          var lastSeries = (cfg.series || []).length ? cfg.series[0] : null;
          var lastData = (lastSeries && lastSeries.data && lastSeries.data.length) ? lastSeries.data[lastSeries.data.length-1] : null;
          if (lastData) {
            var lt = lastData.time;
            var ld = (typeof lt === 'string') ? new Date(lt + 'T00:00:00Z') : new Date(lt * 1000);
            var yr = ld.getUTCFullYear();
            var x = tsc.timeToCoordinate(lt);
            if (x !== null && x !== undefined && isFinite(x)) {
              var sp = document.createElement('span');
              sp.className = 'cat-label last-year-label';
              sp.textContent = String(yr);
              catBox.appendChild(sp);
              var half = sp.offsetWidth / 2;
              var cx = Math.min(Math.max(x, half + 2), Math.max(half + 2, maxW - half - 2));
              sp.style.left = Math.round(cx) + 'px';
            }
          }
        } catch (e) {}
        return;
      }
      if (!cats.length) return;
      try {
        var tsc = chart.timeScale();
        var psW = 0;
        try { psW = chart.priceScale('right').width() || 0; } catch (e) {}
        catBox.style.right = Math.round(psW) + 'px';
        var maxW = wrap.clientWidth - psW;
        var placedRight = -1e9;
        cats.forEach(function(c){
          var x = tsc.timeToCoordinate(c.time);
          if (x === null || x === undefined || !isFinite(x)) return;
          if (c.shift) {
            var x2 = tsc.timeToCoordinate(c.time + cfg.category_step);
            if (x2 !== null && x2 !== undefined && isFinite(x2)) x += (x2 - x) * c.shift;
          }
          if (x < 2 || x > maxW - 2) return;
          var sp = document.createElement('span');
          sp.className = 'cat-label';
          sp.textContent = c.text;
          catBox.appendChild(sp);
          var half = sp.offsetWidth / 2;
          var cx = Math.min(Math.max(x, half + 2), Math.max(half + 2, maxW - half - 2));
          if (cx - half < placedRight + 6) { catBox.removeChild(sp); return; }
          sp.style.left = Math.round(cx) + 'px';
          placedRight = cx + half;
        });
      } catch (e) {}
    }
    function fit(){ chart.timeScale().fitContent(); placeLabels(); }
    // Clamp zoom-out so the full history always fills the plot (no empty space).
    try {
      chart.timeScale().subscribeVisibleLogicalRangeChange(function(range){
        try {
          var lastT = (cfg.series && cfg.series[0] && cfg.series[0].data && cfg.series[0].data.length)
            ? cfg.series[0].data[cfg.series[0].data.length - 1].time : null;
          if (lastT === null) return;
          var x = chart.timeScale().timeToCoordinate(lastT);
          var w = chart.timeScale().width();
          if (x !== null && isFinite(x) && w > 0 && x < w * 0.95) {
            chart.timeScale().fitContent();
            placeLabels();
          }
        } catch (e) {}
      });
    } catch (e) {}
    window.__chart = chart;
    window.__lwcConfig = cfg;
    fit();
    var reset = document.getElementById('reset');
    if (reset) reset.addEventListener('click', fit);
    if (chart.subscribeDblClick) chart.subscribeDblClick(function(){ fit(); });
    try { apis.forEach(function(api){ try { api.applyOptions({ lastValueVisible: false, priceLineVisible: false }); } catch (e) {} }); } catch (e) {}
    try { chart.timeScale().subscribeVisibleLogicalRangeChange(placeLabels); } catch (e) {}
    setTimeout(fit, 60);
    setTimeout(fit, 300);
    var lastW = wrap.clientWidth;
    if (window.ResizeObserver) {
      try {
        new ResizeObserver(function(){
          var w = wrap.clientWidth;
          if (w && Math.abs(w - lastW) > 1) { lastW = w; fit(); }
        }).observe(wrap);
      } catch (e) {}
    }

    function hideTip(){ tooltip.style.display = 'none'; }
    chart.subscribeCrosshairMove(function(param){
      if (!param || !param.point || param.point.x < 0 || param.point.y < 0 ||
          param.time === undefined) { hideTip(); return; }
      var rows = [];
      metas.forEach(function(s, i){
        var d = param.seriesData.get(apis[i]);
        if (!d) return;
        var f = s.format || cfg.price_format;
        var text, color = s.legend_color || s.color || T.text;
        if (s.type === 'candlestick' || s.type === 'bar') {
          text = fmtNum(d.low, f) + ' \u2013 ' + fmtNum(d.high, f);
        } else {
          var v = d.value, key = String(d.time);
          if (s.tooltip_raw && s.tooltip_raw[key] !== undefined) v = s.tooltip_raw[key];
          if (s.tooltip_band) {
            text = fmtNum(s.base !== undefined && s.base !== null ? s.base : 0, f) +
                   ' \u2013 ' + fmtNum(v, f);
          } else {
            text = fmtNum(v, f);
          }
        }
        rows.push({ name: s.name, color: color, text: text });
      });
      if (!rows.length) { hideTip(); return; }
      tooltip.textContent = '';
      tooltip.appendChild(mk('div', 'tt-time', timeLabel(param.time)));
      rows.forEach(function(r){
        var row = mk('div', 'tt-row');
        var dot = mk('span', 'lg-dot');
        dot.style.background = r.color;
        row.appendChild(dot);
        row.appendChild(mk('span', 'tt-name', r.name));
        row.appendChild(mk('span', 'tt-val', r.text));
        tooltip.appendChild(row);
      });
      tooltip.style.display = 'block';
      var w = wrap.clientWidth, h = wrap.clientHeight;
      var tw = tooltip.offsetWidth, th = tooltip.offsetHeight;
      var x = param.point.x + 14, y = param.point.y - th - 10;
      if (x + tw > w - 6) x = param.point.x - tw - 14;
      if (x < 6) x = 6;
      if (y < 6) y = param.point.y + 14;
      if (y + th > h - 6) y = h - th - 6;
      tooltip.style.left = Math.round(x) + 'px';
      tooltip.style.top = Math.round(Math.max(6, y)) + 'px';
    });
    el.addEventListener('mouseleave', hideTip);
  }
})();
"""
