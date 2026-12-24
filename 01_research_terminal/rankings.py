"""Tier list scoring for the whole stock pool.

Pure functions only: no network calls, no Streamlit. The page loads raw
Yahoo Finance fundamentals, calls ``rank_stocks``, and shows the result.

The score runs from 0 to 100 and uses seven buckets whose weights sum to 100:

    Valuation            25
    Profitability        15
    Cash flow            15
    Margins & EBITDA     10
    Growth               10
    Balance sheet         5
    Long-term outlook    20

Every bucket is clamped to its weight. Missing data gives a neutral bucket
score (half of the weight), so a gap never crashes the list and never counts
as zero. The view is long-only: a low tier means "weaker long candidate",
not a short sale.

Tier thresholds (absolute score bands):
    S  score >= 75   best long-term candidates
    A  score >= 65
    B  score >= 55
    C  score >= 45
    D  score <  45   weakest long candidates
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

import sector_outlook as SO

# ---------- constants -------------------------------------------------------

WEIGHTS: dict[str, int] = {
    "Valuation": 25,
    "Profitability": 15,
    "Cash flow": 15,
    "Margins & EBITDA": 10,
    "Growth": 10,
    "Balance sheet": 5,
    "Long-term outlook": 20,
}

TIER_ORDER: list[str] = ["S", "A", "B", "C", "D"]

# S >= 75, A >= 65, B >= 55, C >= 45, D < 45.
TIER_MIN: dict[str, float] = {"S": 75.0, "A": 65.0, "B": 55.0, "C": 45.0, "D": -1.0}

TIER_DESCRIPTIONS: dict[str, str] = {
    "S": "Best long-term candidates: strong on value, profit, cash flow and outlook.",
    "A": "High-quality names with most checks in their favour.",
    "B": "Solid names with a mix of strengths and gaps.",
    "C": "Weaker names: several checks point down.",
    "D": "Weakest names: expensive, low profit, weak cash flow or a poor long-term outlook.",
}

# Simple two-stage DCF assumptions used for the list. These are shown on the
# page and keep every stock on the same footing.
DCF_WACC = 0.09
DCF_G = 0.025
DCF_YEARS = 5
DCF_FADE = 0.01
DCF_GROWTH_MIN = 0.02
DCF_GROWTH_MAX = 0.12

_NEUTRAL = 0.5


# ---------- small numeric helpers ------------------------------------------

def _num(value: Any) -> float | None:
    """Finite float or None. Bad strings, NaN and infinity become None."""
    if value is None or isinstance(value, bool):
        return None
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(x):
        return None
    return x


def _clip(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, float(value)))


def _ramp(value: float | None, points: list[tuple[float, float]],
          neutral: float = _NEUTRAL) -> float:
    """Piece-wise linear score in 0..1. *points* is sorted (x, score)."""
    if value is None:
        return neutral
    x = float(value)
    pts = sorted(points, key=lambda p: p[0])
    if x <= pts[0][0]:
        return _clip(pts[0][1])
    if x >= pts[-1][0]:
        return _clip(pts[-1][1])
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            if x1 == x0:
                return _clip(y1)
            return _clip(y0 + (y1 - y0) * (x - x0) / (x1 - x0))
    return neutral


def _avg(parts: list[tuple[float, float]]) -> float:
    """Weighted average of (weight, score 0..1) pairs; weights must sum > 0."""
    total_w = sum(w for w, _ in parts)
    if total_w <= 0:
        return _NEUTRAL
    return sum(w * s for w, s in parts) / total_w


def _de_ratio(value: Any) -> float | None:
    """Debt/equity as a ratio. Yahoo often reports it as a percent (85 = 0.85)."""
    x = _num(value)
    if x is None:
        return None
    if abs(x) > 10:  # percent form from Yahoo, for example 84.3
        x = x / 100.0
    return x


# ---------- medians ---------------------------------------------------------

def compute_medians(rows: list[dict]) -> dict:
    """Sector and overall medians for P/E and EV/EBITDA.

    Returns::

        {
          "overall": {"pe": float|None, "ev_ebitda": float|None},
          "sectors": {"Technology": {"pe": ..., "ev_ebitda": ...}, ...},
        }

    Only positive finite values are used. P/E above 150 and EV/EBITDA above
    60 are left out, so one odd quote cannot move a sector.
    """
    overall_pe: list[float] = []
    overall_ev: list[float] = []
    by_sector_pe: dict[str, list[float]] = {}
    by_sector_ev: dict[str, list[float]] = {}

    for row in rows or []:
        if not isinstance(row, dict):
            continue
        sector = str(row.get("sector") or "").strip() or "Unknown"
        pe = _num(row.get("pe_trailing"))
        if pe is None:
            pe = _num(row.get("pe_forward"))
        ev = _num(row.get("ev_ebitda"))
        if pe is not None and 0 < pe <= 150:
            overall_pe.append(pe)
            by_sector_pe.setdefault(sector, []).append(pe)
        if ev is not None and 0 < ev <= 60:
            overall_ev.append(ev)
            by_sector_ev.setdefault(sector, []).append(ev)

    def _med(values: list[float]) -> float | None:
        if not values:
            return None
        return float(np.median(values))

    sectors: dict[str, dict[str, float | None]] = {}
    for sector in sorted(set(by_sector_pe) | set(by_sector_ev)):
        sectors[sector] = {
            "pe": _med(by_sector_pe.get(sector, [])),
            "ev_ebitda": _med(by_sector_ev.get(sector, [])),
        }
    return {
        "overall": {"pe": _med(overall_pe), "ev_ebitda": _med(overall_ev)},
        "sectors": sectors,
    }


def _median_for(medians: dict | None, sector: str, key: str) -> float | None:
    """Read one median with a sector -> overall fallback."""
    if not isinstance(medians, dict):
        return None
    sector = str(sector or "").strip()
    overall = medians.get("overall")
    if isinstance(overall, dict):
        fallback = _num(overall.get(key))
    else:
        fallback = _num(medians.get(key))
    sec_map = medians.get("sectors")
    if not isinstance(sec_map, dict):
        # Also accept a plain {sector: {"pe": ..., "ev_ebitda": ...}} map.
        sec_map = {k: v for k, v in medians.items() if isinstance(v, dict) and k != "overall"}
    entry = sec_map.get(sector)
    if isinstance(entry, dict):
        got = _num(entry.get(key))
        if got is not None:
            return got
    return fallback


# ---------- description -----------------------------------------------------

def clean_description(text: str, limit: int = 240) -> str:
    """First one or two sentences of the business summary, plain text."""
    raw = str(text or "")
    raw = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", raw)  # markdown links -> words
    raw = re.sub(r"[*_`#>]+", "", raw)
    raw = re.sub(r"\s+", " ", raw).strip()
    if not raw:
        return ""
    try:
        limit = max(40, int(limit))
    except (TypeError, ValueError):
        limit = 240
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", raw) if s.strip()]
    out = ""
    for sentence in sentences[:2]:
        candidate = (out + " " + sentence).strip()
        if len(candidate) <= limit:
            out = candidate
        else:
            break
    if not out:
        out = raw
    if len(out) <= limit:
        return out if out.endswith((".", "!", "?")) else out + "."
    cut = out[: max(0, limit - 1)]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    cut = cut.rstrip(" ,;:-")
    return cut + "…"


# ---------- DCF -------------------------------------------------------------

def _simple_dcf(row: dict) -> tuple[float | None, float | None]:
    """Value per share and upside using one shared two-stage model.

    Growth starts at revenue growth (clamped to 2%-12%), falls by one point
    per year for five years (floor 2.5%), then grows at 2.5% for ever.
    Discount rate is 9%. Negative or missing FCF gives (None, None).
    """
    price = _num(row.get("price"))
    market_cap = _num(row.get("market_cap"))
    fcf0 = _num(row.get("fcf"))
    if price is None or price <= 0 or market_cap is None or market_cap <= 0:
        return None, None
    if fcf0 is None or fcf0 <= 0:
        return None, None
    shares = market_cap / price
    if shares <= 0:
        return None, None

    g0 = _num(row.get("revenue_growth"))
    if g0 is None:
        g0 = 0.05
    g0 = max(DCF_GROWTH_MIN, min(DCF_GROWTH_MAX, g0))
    path = [max(g0 - DCF_FADE * i, DCF_G) for i in range(DCF_YEARS)]

    debt = _num(row.get("total_debt")) or 0.0
    cash = _num(row.get("total_cash")) or 0.0
    net_debt = debt - cash

    fcf = fcf0
    pv_fcf = 0.0
    for i, g in enumerate(path, start=1):
        fcf = fcf * (1.0 + g)
        pv_fcf += fcf / ((1.0 + DCF_WACC) ** i)
    terminal = fcf * (1.0 + DCF_G) / (DCF_WACC - DCF_G)
    pv_terminal = terminal / ((1.0 + DCF_WACC) ** len(path))
    equity = pv_fcf + pv_terminal - net_debt
    value = equity / shares
    if not math.isfinite(value):
        return None, None
    upside = value / price - 1.0
    return value, upside


# ---------- sector outlook --------------------------------------------------

def _get_outlook(sector: str, industry: str) -> dict:
    """Call the shared sector outlook module and normalise its answer."""
    try:
        if industry:
            raw = SO.outlook_for(sector=sector, industry=industry)
        else:
            raw = SO.outlook_for(sector=sector)
    except TypeError:
        try:
            raw = SO.outlook_for(sector)
        except Exception:
            raw = {}
    except Exception:
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    score = _num(raw.get("score"))
    if score is None:
        score = 5.0
    score = max(1.0, min(10.0, score))
    return {
        "score": score,
        "label": str(raw.get("label") or "Neutral long-term outlook"),
        "note": str(raw.get("note") or "The long-term path depends on demand, competition and how well the company reinvests its cash."),
        "themes": list(raw.get("themes") or []),
        "risks": list(raw.get("risks") or []),
        "source": str(raw.get("source") or "default"),
    }


# ---------- scoring ---------------------------------------------------------

def _score_buckets(row: dict, medians: dict | None, outlook: dict) -> dict:
    """Sub-scores in 0..1 for each bucket, plus derived metrics."""
    price = _num(row.get("price"))
    market_cap = _num(row.get("market_cap"))
    revenue = _num(row.get("revenue"))
    net_income = _num(row.get("net_income"))
    fcf = _num(row.get("fcf"))
    total_debt = _num(row.get("total_debt"))
    total_cash = _num(row.get("total_cash"))
    sector = str(row.get("sector") or "").strip()

    # Derived measures.
    fcf_margin = _num(row.get("fcf_margin"))
    if fcf_margin is None and fcf is not None and revenue is not None and revenue > 0:
        fcf_margin = fcf / revenue
    fcf_yield = _num(row.get("fcf_yield"))
    if fcf_yield is None and fcf is not None and market_cap is not None and market_cap > 0:
        fcf_yield = fcf / market_cap

    dcf_value = _num(row.get("dcf_value"))
    dcf_upside = _num(row.get("dcf_upside"))
    if dcf_value is None or dcf_upside is None:
        calc_value, calc_upside = _simple_dcf(row)
        if dcf_value is None:
            dcf_value = calc_value
        if dcf_upside is None:
            dcf_upside = calc_upside
    if dcf_upside is None and dcf_value is not None and price is not None and price > 0:
        dcf_upside = dcf_value / price - 1.0

    pe_trailing = _num(row.get("pe_trailing"))
    pe_forward = _num(row.get("pe_forward"))
    pe_used = pe_forward if (pe_forward is not None and pe_forward > 0) else pe_trailing
    ev_ebitda = _num(row.get("ev_ebitda"))
    de = _de_ratio(row.get("debt_to_equity"))
    current_ratio = _num(row.get("current_ratio"))
    net_margin = _num(row.get("net_margin"))
    ebitda_margin = _num(row.get("ebitda_margin"))
    op_margin = _num(row.get("operating_margin"))
    gross_margin = _num(row.get("gross_margin"))
    roe = _num(row.get("roe"))
    roa = _num(row.get("roa"))
    revenue_growth = _num(row.get("revenue_growth"))
    earnings_growth = _num(row.get("earnings_growth"))
    if earnings_growth is None:
        earnings_growth = _num(row.get("earnings_q_growth"))
    target_upside = _num(row.get("target_upside"))

    # ---- Valuation (0..1) ----
    val_dcf = _ramp(dcf_upside, [(-0.50, 0.0), (0.0, 0.50), (0.30, 0.80), (0.60, 1.0)])
    pe_med = _median_for(medians, sector, "pe")
    if pe_used is not None and pe_used > 0 and pe_med is not None and pe_med > 0:
        ratio = pe_used / pe_med
        val_pe = _clip((1.50 - ratio) / 1.00)
    else:
        val_pe = _NEUTRAL
    ev_med = _median_for(medians, sector, "ev_ebitda")
    if ev_ebitda is not None and ev_ebitda > 0 and ev_med is not None and ev_med > 0:
        ratio = ev_ebitda / ev_med
        val_ev = _clip((1.40 - ratio) / 0.80)
    else:
        val_ev = _NEUTRAL
    val_target = _ramp(target_upside, [(-0.20, 0.0), (0.0, 0.40), (0.20, 0.75), (0.40, 1.0)])
    val_score = _avg([(0.40, val_dcf), (0.25, val_pe), (0.20, val_ev), (0.15, val_target)])

    # ---- Profitability (0..1) ----
    prof_net = _ramp(net_margin, [(0.0, 0.20), (0.05, 0.45), (0.10, 0.65), (0.20, 0.90), (0.30, 1.0)])
    prof_op = _ramp(op_margin, [(-0.10, 0.0), (0.05, 0.45), (0.15, 0.75), (0.25, 1.0)])
    prof_roe = _ramp(roe, [(0.0, 0.20), (0.10, 0.55), (0.18, 0.80), (0.30, 1.0)])
    prof_roa = _ramp(roa, [(0.0, 0.20), (0.04, 0.55), (0.08, 0.80), (0.15, 1.0)])
    prof_score = _avg([(0.35, prof_net), (0.30, prof_op), (0.25, prof_roe), (0.10, prof_roa)])

    # ---- Cash flow (0..1) ----
    cf_margin = _ramp(fcf_margin, [(-0.05, 0.0), (0.05, 0.45), (0.12, 0.75), (0.22, 1.0)])
    cf_yield = _ramp(fcf_yield, [(0.0, 0.15), (0.02, 0.50), (0.05, 0.85), (0.08, 1.0)])
    if fcf is not None and net_income is not None and net_income > 0:
        conversion = fcf / net_income
        cf_quality = _ramp(conversion, [(0.0, 0.0), (0.5, 0.50), (0.9, 1.0), (1.5, 1.0), (2.5, 0.60)])
    else:
        cf_quality = _NEUTRAL
    if total_debt is not None and total_debt <= 0:
        cf_debt = 1.0 if (fcf is not None and fcf > 0) else _NEUTRAL
    elif fcf is not None and total_debt is not None and total_debt > 0:
        cf_debt = _ramp(fcf / total_debt, [(0.0, 0.20), (0.10, 0.55), (0.30, 0.85), (0.50, 1.0)])
    else:
        cf_debt = _NEUTRAL
    cf_score = _avg([(0.35, cf_margin), (0.30, cf_yield), (0.20, cf_quality), (0.15, cf_debt)])

    # ---- Margins & EBITDA (0..1) ----
    m_ebitda = _ramp(ebitda_margin, [(0.0, 0.15), (0.10, 0.45), (0.20, 0.70), (0.35, 0.95), (0.50, 1.0)])
    m_gross = _ramp(gross_margin, [(0.10, 0.15), (0.25, 0.45), (0.40, 0.70), (0.60, 0.95), (0.80, 1.0)])
    margin_score = _avg([(0.45, m_ebitda), (0.30, m_gross), (0.25, prof_op)])

    # ---- Growth (0..1) ----
    g_rev = _ramp(revenue_growth, [(-0.10, 0.0), (0.0, 0.35), (0.05, 0.55), (0.10, 0.75), (0.20, 1.0)])
    g_earn = _ramp(earnings_growth, [(-0.20, 0.0), (0.0, 0.35), (0.08, 0.60), (0.20, 0.90), (0.35, 1.0)])
    growth_score = _avg([(0.55, g_rev), (0.45, g_earn)])

    # ---- Balance sheet (0..1) ----
    bs_de = _ramp(de, [(0.0, 0.90), (0.50, 0.70), (1.00, 0.50), (2.00, 0.25), (3.00, 0.05)])
    bs_current = _ramp(current_ratio, [(0.50, 0.10), (1.00, 0.50), (1.50, 0.80), (2.50, 1.0)])
    if total_debt is not None and total_debt <= 0:
        bs_cash = 1.0 if (total_cash is None or total_cash > 0) else _NEUTRAL
    elif total_cash is not None and total_debt is not None and total_debt > 0:
        bs_cash = _ramp(total_cash / total_debt, [(0.0, 0.20), (0.20, 0.55), (0.50, 0.80), (1.0, 1.0)])
    else:
        bs_cash = _NEUTRAL
    bs_score = _avg([(0.50, bs_de), (0.25, bs_current), (0.25, bs_cash)])

    # ---- Long-term outlook (0..1) ----
    lt_sector = _clip((float(outlook.get("score", 5.0)) - 1.0) / 9.0)
    if market_cap is not None and market_cap > 0:
        lt_size = _ramp(math.log10(market_cap), [(9.0, 0.25), (9.7, 0.40), (10.0, 0.55), (10.7, 0.80), (11.3, 1.0)])
    else:
        lt_size = _NEUTRAL
    lt_roe = _ramp(roe, [(0.0, 0.20), (0.10, 0.55), (0.20, 0.85), (0.30, 1.0)])
    lt_score = _avg([
        (0.55, lt_sector),
        (0.15, lt_size),
        (0.10, lt_roe),
        (0.10, bs_score),
        (0.10, growth_score),
    ])

    raw_scores = {
        "Valuation": val_score,
        "Profitability": prof_score,
        "Cash flow": cf_score,
        "Margins & EBITDA": margin_score,
        "Growth": growth_score,
        "Balance sheet": bs_score,
        "Long-term outlook": lt_score,
    }
    return {
        "scores": {k: _clip(v) for k, v in raw_scores.items()},
        "metrics": {
            "fcf_margin": fcf_margin,
            "fcf_yield": fcf_yield,
            "dcf_value": dcf_value,
            "dcf_upside": dcf_upside,
            "pe_used": pe_used,
            "pe_trailing": pe_trailing,
            "pe_forward": pe_forward,
            "ev_ebitda": ev_ebitda,
            "net_margin": net_margin,
            "ebitda_margin": ebitda_margin,
            "operating_margin": op_margin,
            "gross_margin": gross_margin,
            "revenue_growth": revenue_growth,
            "earnings_growth": earnings_growth,
            "roe": roe,
            "roa": roa,
            "debt_to_equity": de,
            "current_ratio": current_ratio,
            "dividend_yield": _num(row.get("dividend_yield")),
            "target_upside": target_upside,
            "market_cap": market_cap,
            "price": price,
            "fcf": fcf,
            "total_debt": total_debt,
            "total_cash": total_cash,
            "pe_median": pe_med,
            "ev_median": ev_med,
        },
    }


def tier_for(score: float) -> str:
    """Tier letter for a 0-100 score: S >= 75, A >= 65, B >= 55, C >= 45, else D."""
    try:
        s = float(score)
    except (TypeError, ValueError):
        s = 0.0
    for tier in ("S", "A", "B", "C"):
        if s >= TIER_MIN[tier]:
            return tier
    return "D"


# ---------- notes -----------------------------------------------------------

_DRIVER_TEXT = {
    "Valuation": ("trades at a discount to what its profit and cash flow support",
                  "looks expensive against profit and cash flow"),
    "Profitability": ("earns high profit margins and strong returns on equity",
                      "earns thin profit and weak returns on equity"),
    "Cash flow": ("turns a large share of sales into free cash",
                  "turns little of its sales into free cash"),
    "Margins & EBITDA": ("keeps high EBITDA and gross margins",
                         "runs on low EBITDA and gross margins"),
    "Growth": ("grows revenue and profit at a healthy pace",
               "shows weak revenue and profit growth"),
    "Balance sheet": ("carries little debt and a strong cash position",
                      "carries a heavy debt load"),
    "Long-term outlook": ("sits in a sector with a long growth runway",
                          "faces long-term sector headwinds"),
}


def _component_ratios(scored: dict) -> list[tuple[str, float]]:
    comps = scored.get("components") or {}
    out: list[tuple[str, float]] = []
    for name, weight in WEIGHTS.items():
        try:
            ratio = float(comps.get(name, 0.0)) / float(weight)
        except (TypeError, ValueError, ZeroDivisionError):
            ratio = _NEUTRAL
        out.append((name, _clip(ratio)))
    return out


def short_why(scored: dict) -> str:
    """One or two plain sentences on why the stock ranks where it does."""
    rank = scored.get("rank")
    tier = scored.get("tier") or tier_for(scored.get("score", 0))
    try:
        score = float(scored.get("score", 0.0))
    except (TypeError, ValueError):
        score = 0.0
    ratios = _component_ratios(scored)
    ordered = sorted(ratios, key=lambda kv: kv[1], reverse=True)
    strengths = [(n, r) for n, r in ordered if r >= 0.58][:2]
    weaknesses = [(n, r) for n, r in sorted(ratios, key=lambda kv: kv[1]) if r <= 0.45][:2]

    rank_part = f"Ranks #{rank} in tier {tier} ({score:.1f}/100)." if rank else f"Tier {tier} ({score:.1f}/100)."
    if tier in ("S", "A") and strengths:
        good = " and ".join(_DRIVER_TEXT[n][0] for n, _ in strengths)
        return f"{rank_part} It ranks high because it {good}."
    if tier in ("C", "D") and weaknesses:
        bad = " and ".join(_DRIVER_TEXT[n][1] for n, _ in weaknesses)
        return f"{rank_part} It ranks low because it {bad}."
    if strengths and weaknesses:
        good = _DRIVER_TEXT[strengths[0][0]][0]
        bad = _DRIVER_TEXT[weaknesses[0][0]][1]
        return f"{rank_part} The company {good}, but it {bad}."
    if strengths:
        good = " and ".join(_DRIVER_TEXT[n][0] for n, _ in strengths)
        return f"{rank_part} The company {good}."
    if weaknesses:
        bad = _DRIVER_TEXT[weaknesses[0][0]][1]
        return f"{rank_part} The main gap is that it {bad}."
    return f"{rank_part} It sits in the middle of the list: no single check stands out."


def long_term_note(scored: dict) -> str:
    """One or two plain sentences on the 10-30 year view and a risk."""
    outlook = scored.get("outlook") or {}
    if not isinstance(outlook, dict) or not outlook:
        sector = str(scored.get("sector") or "")
        industry = str(scored.get("industry") or "")
        outlook = _get_outlook(sector, industry)
    metrics = scored.get("metrics") or {}
    label = str(scored.get("outlook_label") or outlook.get("label") or "Neutral long-term outlook")
    note = str(scored.get("outlook_note") or outlook.get("note") or "").strip()
    if not note:
        note = "The long-term path depends on demand, competition and how well the company reinvests its cash."

    roe = _num(metrics.get("roe"))
    de = _num(metrics.get("debt_to_equity"))
    fcf = _num(metrics.get("fcf"))
    margin = _num(metrics.get("fcf_margin"))
    durable = (
        roe is not None and roe >= 0.15
        and (de is None or de <= 1.0)
        and fcf is not None and fcf > 0
    )
    fragile = (
        (de is not None and de >= 2.0)
        or (fcf is not None and fcf < 0)
        or (margin is not None and margin < 0)
    )
    if durable:
        strength = "High returns on equity, low debt and positive free cash flow support a long holding period."
    elif fragile:
        strength = "High debt or weak cash flow makes the long-term path less certain."
    else:
        strength = "The balance sheet and cash flow are mixed, so the long-term case depends on steady execution."

    risks = outlook.get("risks") or []
    risk = ""
    if isinstance(risks, list) and risks:
        risk = str(risks[0]).strip().rstrip(".")
        if risk:
            risk = risk + "."
    if not risk:
        risk = "Competition, regulation and technology change can hurt long-run profit."
    return f"{label}: {note.rstrip()} {strength} Main risk: {risk}"


# ---------- public scoring API ---------------------------------------------

def score_row(row: dict, medians: dict | None = None, outlook: dict | None = None) -> dict:
    """Score one raw stock row. Returns the row plus score, tier and notes."""
    if not isinstance(row, dict):
        row = {}
    sector = str(row.get("sector") or "").strip()
    industry = str(row.get("industry") or "").strip()
    if not isinstance(outlook, dict) or not outlook:
        outlook = _get_outlook(sector, industry)
    if not isinstance(medians, dict):
        medians = {}
    buckets = _score_buckets(row, medians, outlook)
    components = {
        name: round(buckets["scores"][name] * float(WEIGHTS[name]), 1)
        for name in WEIGHTS
    }
    # Clamp each bucket to its weight, then sum. One decimal place.
    score = 0.0
    for name, weight in WEIGHTS.items():
        points = max(0.0, min(float(weight), buckets["scores"][name] * float(weight)))
        components[name] = round(points, 1)
        score += points
    score = round(_clip(score, 0.0, 100.0), 1)
    tier = tier_for(score)

    scored = dict(row)
    scored.update(buckets["metrics"])
    scored.update({
        "score": score,
        "tier": tier,
        "rank": None,
        "components": components,
        "metrics": buckets["metrics"],
        "outlook": outlook,
        "outlook_label": outlook.get("label", ""),
        "outlook_note": outlook.get("note", ""),
        "outlook_themes": outlook.get("themes", []),
        "outlook_risks": outlook.get("risks", []),
        "description": clean_description(row.get("business_summary", "")) or "No company description is available.",
    })
    scored["why"] = short_why(scored)
    scored["long_term"] = long_term_note(scored)
    return scored


def rank_stocks(rows: list[dict]) -> list[dict]:
    """Score every row, sort by score, and assign rank 1..N and a tier."""
    clean_rows = [r for r in (rows or []) if isinstance(r, dict)]
    medians = compute_medians(clean_rows)
    scored = [score_row(row, medians=medians) for row in clean_rows]
    scored.sort(key=lambda r: (-float(r.get("score", 0.0)), str(r.get("ticker", "")).upper()))
    for i, item in enumerate(scored, start=1):
        item["rank"] = i
        item["tier"] = tier_for(item.get("score", 0.0))
        item["why"] = short_why(item)
        item["long_term"] = long_term_note(item)
    return scored


def tier_summary(ranked: list[dict]) -> list[dict]:
    """One summary row per tier in S, A, B, C, D order."""
    items = [r for r in (ranked or []) if isinstance(r, dict)]
    total = len(items)
    out: list[dict] = []
    for tier in TIER_ORDER:
        group = [r for r in items if str(r.get("tier")) == tier]
        scores = [_num(r.get("score")) for r in group]
        scores = [s for s in scores if s is not None]
        top = sorted(group, key=lambda r: (-(float(_num(r.get("score")) or 0.0)),
                                            str(r.get("ticker", "")).upper()))[:5]
        top_names = [
            f"{str(r.get('ticker', '')).upper()} — {r.get('name') or r.get('ticker', '')}"
            for r in top
        ]
        out.append({
            "tier": tier,
            "count": len(group),
            "share": round(len(group) / total, 4) if total else 0.0,
            "avg_score": round(sum(scores) / len(scores), 1) if scores else 0.0,
            "top_names": top_names,
            "description": TIER_DESCRIPTIONS[tier],
        })
    return out


# ---------- table view ------------------------------------------------------

def _fmt(value: Any, pattern: str, suffix: str = "") -> str:
    x = _num(value)
    if x is None:
        return "n/a"
    try:
        return format(x, pattern) + suffix
    except (TypeError, ValueError):
        return "n/a"


def to_table(ranked: list[dict]) -> pd.DataFrame:
    """Display DataFrame with the tier list columns, with no NaN values."""
    rows: list[dict] = []
    for item in ranked or []:
        if not isinstance(item, dict):
            continue
        m = item.get("metrics") or {}
        # The metrics dict is the source of truth; fall back to the flat row.
        def _m(key: str):
            value = m.get(key)
            if value is None:
                value = item.get(key)
            return value

        comps = item.get("components") or {}
        rows.append({
            "Rank": int(item.get("rank") or 0),
            "Tier": str(item.get("tier") or ""),
            "Ticker": str(item.get("ticker") or "").upper(),
            "Company": str(item.get("name") or item.get("ticker") or ""),
            "Score": round(float(_num(item.get("score")) or 0.0), 1),
            "What the company does": str(item.get("description") or "n/a"),
            "Why it ranks here": str(item.get("why") or ""),
            "10-30 year outlook": str(item.get("long_term") or ""),
            "Valuation (0-25)": round(float(_num(comps.get("Valuation")) or 0.0), 1),
            "Profitability (0-15)": round(float(_num(comps.get("Profitability")) or 0.0), 1),
            "Cash flow (0-15)": round(float(_num(comps.get("Cash flow")) or 0.0), 1),
            "Margins & EBITDA (0-10)": round(float(_num(comps.get("Margins & EBITDA")) or 0.0), 1),
            "Growth (0-10)": round(float(_num(comps.get("Growth")) or 0.0), 1),
            "Balance sheet (0-5)": round(float(_num(comps.get("Balance sheet")) or 0.0), 1),
            "Long-term outlook (0-20)": round(float(_num(comps.get("Long-term outlook")) or 0.0), 1),
            "Price": _fmt(_m("price"), ",.2f"),
            "DCF value": _fmt(_m("dcf_value"), ",.2f"),
            "DCF upside": _fmt(None if _num(_m("dcf_upside")) is None else _num(_m("dcf_upside")) * 100, "+.1f", "%"),
            "P/E": _fmt(_m("pe_used"), ".1f", "x"),
            "EV/EBITDA": _fmt(_m("ev_ebitda"), ".1f", "x"),
            "Net margin": _fmt(None if _num(_m("net_margin")) is None else _num(_m("net_margin")) * 100, ".1f", "%"),
            "EBITDA margin": _fmt(None if _num(_m("ebitda_margin")) is None else _num(_m("ebitda_margin")) * 100, ".1f", "%"),
            "FCF margin": _fmt(None if _num(_m("fcf_margin")) is None else _num(_m("fcf_margin")) * 100, ".1f", "%"),
            "FCF yield": _fmt(None if _num(_m("fcf_yield")) is None else _num(_m("fcf_yield")) * 100, ".1f", "%"),
            "Revenue growth": _fmt(None if _num(_m("revenue_growth")) is None else _num(_m("revenue_growth")) * 100, "+.1f", "%"),
            "ROE": _fmt(None if _num(_m("roe")) is None else _num(_m("roe")) * 100, ".1f", "%"),
            "Debt/equity": _fmt(_m("debt_to_equity"), ".2f"),
            "Dividend yield": _fmt(None if _num(_m("dividend_yield")) is None else _num(_m("dividend_yield")) * 100, ".1f", "%"),
            "Market cap (bn)": _fmt(None if _num(_m("market_cap")) is None else _num(_m("market_cap")) / 1e9, ",.1f"),
            "Sector": str(item.get("sector") or "n/a"),
            "Industry": str(item.get("industry") or "n/a"),
        })
    columns = [
        "Rank", "Tier", "Ticker", "Company", "Score",
        "What the company does", "Why it ranks here", "10-30 year outlook",
        "Valuation (0-25)", "Profitability (0-15)", "Cash flow (0-15)",
        "Margins & EBITDA (0-10)", "Growth (0-10)", "Balance sheet (0-5)",
        "Long-term outlook (0-20)",
        "Price", "DCF value", "DCF upside", "P/E", "EV/EBITDA",
        "Net margin", "EBITDA margin", "FCF margin", "FCF yield",
        "Revenue growth", "ROE", "Debt/equity", "Dividend yield",
        "Market cap (bn)", "Sector", "Industry",
    ]
    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame(rows, columns=columns).fillna("n/a").replace([np.inf, -np.inf], "n/a")


# ---------- saved data file -------------------------------------------------

DEFAULT_DATA_PATH = Path(__file__).resolve().parent / "data" / "stock_rankings.json"


def load_saved(path: str | Path | None = None) -> dict:
    """Read the saved tier list file written by build_rankings.py.

    Returns {"generated_at": ..., "count": N, "rows": [...]} or an empty
    dict when the file is missing or unreadable. Never raises.
    """
    data_path = Path(path) if path else DEFAULT_DATA_PATH
    try:
        data = json.loads(data_path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    rows = data.get("rows")
    if not isinstance(rows, list):
        return {}
    data["rows"] = [r for r in rows if isinstance(r, dict) and r.get("ticker")]
    return data
