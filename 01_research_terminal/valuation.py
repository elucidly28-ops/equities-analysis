"""Project 1 core: DCF, WACC, comps, ratios. Pure functions, no network."""

from __future__ import annotations

import numpy as np
import pandas as pd


# ---------- 1. Cost of capital ---------------------------------------------


def capm(rf, beta, erp):
    """Cost of equity = risk-free rate + beta x equity risk premium."""
    return rf + beta * erp


def wacc(mkt_cap, debt, cost_equity, cost_debt, tax):
    """Weighted average cost of capital, with the after-tax cost of debt."""
    debt = max(float(debt), 0.0)
    mkt_cap = max(float(mkt_cap), 0.0)
    v = mkt_cap + debt
    if v <= 0:
        raise ValueError("Market cap plus debt must be positive")
    return mkt_cap / v * cost_equity + debt / v * cost_debt * (1 - tax)


# ---------- 2. DCF ---------------------------------------------------------


def project_fcf(fcf0, growth_path):
    """Grow the latest free cash flow by a list of yearly growth rates."""
    return fcf0 * np.cumprod(1 + np.asarray(growth_path, dtype=float))


def dcf(fcf0, growth_path, wacc_, g, net_debt, shares):
    """Two-stage DCF. Returns every step so the answer can be audited."""
    if wacc_ <= g:
        raise ValueError("WACC must exceed terminal growth, or terminal value explodes")
    if shares is None or not np.isfinite(shares) or shares <= 0:
        raise ValueError("Shares outstanding must be a positive number")
    if not np.isfinite(fcf0):
        raise ValueError("Free cash flow is missing (nan)")

    fcf = project_fcf(fcf0, growth_path)
    t = np.arange(1, len(fcf) + 1)
    disc = (1 + wacc_) ** t                      # end-of-year discounting
    pv_fcf = fcf / disc
    tv = fcf[-1] * (1 + g) / (wacc_ - g)         # Gordon growth terminal value
    pv_tv = tv / disc[-1]
    ev = pv_fcf.sum() + pv_tv
    equity = ev - net_debt
    return {
        "fcf": fcf,
        "pv_fcf": pv_fcf,
        "terminal_value": tv,
        "pv_terminal": pv_tv,
        "enterprise_value": ev,
        "equity_value": equity,
        "value_per_share": equity / shares,
        "tv_share_of_ev": pv_tv / ev,
    }


def sensitivity(fcf0, growth_path, net_debt, shares, waccs, gs):
    """Value per share across WACC (rows) and terminal growth (columns)."""
    out = pd.DataFrame(
        index=[f"{w:.2%}" for w in waccs],
        columns=[f"{x:.2%}" for x in gs],
        dtype=float,
    )
    for w in waccs:
        for x in gs:
            try:
                out.loc[f"{w:.2%}", f"{x:.2%}"] = dcf(
                    fcf0, growth_path, w, x, net_debt, shares
                )["value_per_share"]
            except ValueError:
                out.loc[f"{w:.2%}", f"{x:.2%}"] = np.nan
    return out


# ---------- 3. Comparable companies ----------------------------------------


def comps_table(peers: pd.DataFrame) -> pd.DataFrame:
    """peers needs: price, shares, debt, cash, ebitda, net_income, revenue.

    Index = ticker. Multiples with a zero or negative denominator become nan
    so the median staging ignores them.
    """
    p = peers.copy().astype(float)
    p["mkt_cap"] = p.price * p.shares
    p["ev"] = p.mkt_cap + p.debt - p.cash
    p["EV/EBITDA"] = p.ev / p.ebitda.where(p.ebitda > 0)
    p["P/E"] = p.mkt_cap / p.net_income.where(p.net_income > 0)
    p["EV/Sales"] = p.ev / p.revenue.where(p.revenue > 0)
    cols = ["mkt_cap", "ev", "EV/EBITDA", "P/E", "EV/Sales"]
    return p[cols].replace([np.inf, -np.inf], np.nan)


def implied_price_from_comps(target: dict, table: pd.DataFrame) -> pd.Series:
    """Apply the peer MEDIAN multiples to the target's own metrics."""
    med = table[["EV/EBITDA", "P/E", "EV/Sales"]].median()
    net_debt = target["debt"] - target["cash"]
    shares = target["shares"]
    return pd.Series(
        {
            "EV/EBITDA": (med["EV/EBITDA"] * target["ebitda"] - net_debt) / shares,
            "P/E": med["P/E"] * target["net_income"] / shares,
            "EV/Sales": (med["EV/Sales"] * target["revenue"] - net_debt) / shares,
        }
    ).replace([np.inf, -np.inf], np.nan)


# ---------- 4. Ratios for the tear sheet -----------------------------------


def key_ratios(price, shares, debt, cash, revenue, ebitda, net_income, equity):
    mc = price * shares
    ev = mc + debt - cash

    def div(a, b):
        return a / b if b not in (0, None) and np.isfinite(b) else np.nan

    return {
        "Market cap": mc,
        "Enterprise value": ev,
        "P/E": div(mc, net_income),
        "EV/EBITDA": div(ev, ebitda),
        "EV/Sales": div(ev, revenue),
        "EBITDA margin": div(ebitda, revenue),
        "Net margin": div(net_income, revenue),
        "ROE": div(net_income, equity),
        "Net debt/EBITDA": div(debt - cash, ebitda),
    }
