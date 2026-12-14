"""Long and short rules, in one place, with no network calls.

The page and the backtest both use these rules, so a test on this module
protects both of them. Two ideas decide a call:

1. Big is not the same as safe. A mega-cap can still fall when its brand loses
   ground (Nike) while another mega-cap grows (Coca-Cola). Size alone never
   adds points. The business trend and the stock trend do.
2. A weak case cannot short a stable, large company. That guard lifts only when
   revenue and the share price are both clearly falling.
3. The horizon is long term. An ETF is never shorted, ever. That is the rule
   for every ETF, broad (SPY, QQQ) or narrow (XLE, GLD, TLT): a fund holds
   many companies at once, and most of them recover over time. On this page
   every ETF gets a Long call, even when the score is weak. The same is true
   for a company that is too big to fail: a bank or giant that the market and
   the state cannot let fall can drop hard and still recover. Do not hold a
   short for many years on such a name. A short there is a short trade, not a
   ten-year hold. Long-term longs are the broad ETFs and the strongest large
   companies: diversified, cash-making, and still selling more each year.
   Shorts are for smaller, weaker, or clearly fading names, and they are
   trades to review often, not holds for a decade.
4. The big 10 banks are never shorted, unless their debt is in abnormal
   amounts, the way SoftBank carries debt. A bank's debt is deposits and
   loans in its day-to-day business, so ordinary bank debt does not count.
   Only debt far past what the bank earns lifts the guard. A big 10 bank
   with normal debt gets a Long call, whatever the score says today.
"""

from __future__ import annotations

# Sector class. A food company is steadier than an AI company.
SECTOR_CLASS = {
    "Consumer Defensive": ("Stable", "people buy food, drink and household goods in a recession"),
    "Utilities": ("Stable", "households pay for power and water before anything else"),
    "Healthcare": ("Stable", "people still need medicine and care in a downturn"),
    "Financial Services": ("Steady", "profit follows the economy and interest rates"),
    "Industrials": ("Steady", "orders follow the building and factory cycle"),
    "Communication Services": ("Steady", "subscriptions hold up, advertising does not"),
    "Technology": ("Cyclical", "demand depends on the next product cycle and on AI spending"),
    "Consumer Cyclical": ("Cyclical", "people cut back on extras when money is tight"),
    "Energy": ("Cyclical", "profit swings with the oil price"),
    "Basic Materials": ("Cyclical", "prices swing with the building cycle"),
}

STABLE_SECTORS = {s for s, (cls, _) in SECTOR_CLASS.items() if cls == "Stable"}
CYCLICAL_SECTORS = {s for s, (cls, _) in SECTOR_CLASS.items() if cls == "Cyclical"}

# A short needs a score of -2 or less. A stable, large company also needs a
# clear decline: revenue and the share price both falling. Big food, drink and
# healthcare names do not fail only because a valuation check looks weak.
SHORT_SCORE = -2
SEVERE_DECLINE = -2

# Market (macro) check. The whole market sets the weather for every call.
# In a strong market, longs win and shorts lose, so a Short becomes Long.
# In a weak market, a Long with a poor score (-1 or less) becomes Short.
# The market check only uses S&P 500 data up to the call date. No later
# data goes in. ETFs and the big 10 banks stay Long in all weather.
MARKET_GOOD_SP_PX_SMA = 0.0    # price at or above the 200-day average
MARKET_GOOD_1Y = 0.05          # S&P 500 up at least 5% in one year
MARKET_GOOD_2Y = 0.10          # S&P 500 up at least 10% in two years
MARKET_BAD_SP_PX_SMA = -0.02   # price more than 2% below the 200-day average
MARKET_BAD_1Y = -0.05          # S&P 500 down at least 5% in one year
MARKET_BAD_2Y = -0.05          # S&P 500 down at least 5% in two years
MARKET_BAD_LONG_SCORE = -1     # in a bad market, Longs at -1 or less can flip
# In a bad market a stable large company can be shorted only if the
# business and the stock are both falling hard (decline of -2 or less).
MARKET_BAD_STABLE_DECLINE = -2

# Breadth checks (macro-regime-detector skill, adapted). Six cross-asset
# signs vote good/bad/neutral beside the S&P 500 check. Ratio signs use a
# 0.2% band so tiny moves stay neutral. The yield curve votes on its sign.
BREADTH_RATIO_BAND = 0.002
BREADTH_UPGRADE_GOOD = 3   # one-sided good votes needed to settle a mixed market: good
BREADTH_UPGRADE_BAD = 2    # one-sided bad votes needed to settle a mixed market: bad

# Long term is the default horizon on this page. A short is a trade to review
# often. It is not a hold for ten years, above all not on a name that is too
# big to fail. Most large companies recover over time after a fall.
LONG_TERM_YEARS = 10
SHORT_REVIEW_YEARS = 2

# Broad ETFs that are core long-term longs. They hold many companies, so a
# long-term short on them fights the whole market. They are always Long here.
CORE_LONG_ETFS = {
    "SPY", "VOO", "QQQ", "DIA", "VTI", "IVV", "SCHX", "SCHG", "IWM", "MDY",
    "EFA", "EEM", "VEA", "VWO", "VT", "ACWI",
}
# Words in a fund name that mean "many companies at once".
BROAD_ETF_WORDS = (
    "s&p 500", "nasdaq", "nasdaq-100", "dow jones", "russell", "total stock",
    "total market", "wilshire", "msci eafe", "emerging markets", "all-world",
    "all world", "world stock", "developed markets", "mid cap", "midcap",
    "s&p midcap", "completion",
)


def is_broad_etf(ticker: str = "", name: str = "") -> bool:
    """True for a broad ETF, the core long-term longs."""
    tk = (ticker or "").strip().upper()
    if tk in CORE_LONG_ETFS:
        return True
    nm = (name or "").lower()
    return any(w in nm for w in BROAD_ETF_WORDS)


def is_etf(kind: str = "", ticker: str = "", name: str = "") -> bool:
    """True for any ETF, broad or narrow. No ETF may ever get a Short call.

    This is the user rule: never short an ETF. It is checked here, in one
    place, so the main page and the backtest can never disagree. A fund is
    detected three ways, so nothing slips through:
    - kind is "etf" (backtest passes it, and the main page now passes it too),
    - the name says ETF, fund or trust,
    - the ticker is a known broad ETF.
    """
    if (kind or "").strip().lower() == "etf":
        return True
    if is_broad_etf(ticker, name):
        return True
    nm = (name or "").lower()
    return any(w in nm for w in (" etf", "etf ", "exchange traded", "exchange-traded",
                                  " trust", "trust ", " fund", "fund ")) or nm.endswith("etf") or nm.endswith("fund") or nm.endswith("trust")


# The big 10 banks. These are never shorted here, unless the debt test below
# says the debt is in abnormal amounts. The list is by ticker, with name words
# as a backstop, so the main page and the backtest can never disagree.
TOP_10_BANKS = {
    "BOCHK": "Bank of China (Hong Kong)", "HSBC": "HSBC", "JPM": "JPMorgan Chase",
    "BAC": "Bank of America", "C": "Citigroup", "WFC": "Wells Fargo",
    "GS": "Goldman Sachs", "MS": "Morgan Stanley", "MUFG": "MUFG Financial",
    "SMFG": "Sumitomo Mitsui Financial",
}
TOP_10_BANK_WORDS = (
    "bank of china", "hsbc", "jpmorgan", "bank of america", "citigroup",
    "wells fargo", "goldman sachs", "morgan stanley", "mitsubishi ufj",
    "mufg", "sumitomo mitsui", "smfg",
)

# Abnormal debt for a big bank: net debt far past what the bank earns, the way
# SoftBank carries debt. Ordinary bank debt (deposits, loans) never counts,
# and a bank with no clear debt read counts as normal, so it stays protected.
ABNORMAL_DEBT_LEVERAGE = 5.0


def is_top_10_bank(ticker: str = "", name: str = "") -> bool:
    """True for one of the big 10 banks. Held in one place for both pages."""
    tk = (ticker or "").strip().upper()
    if tk in TOP_10_BANKS:
        return True
    nm = (name or "").lower()
    return any(w in nm for w in TOP_10_BANK_WORDS)


def abnormal_debt(leverage=None, net_debt=None, ebitda=None,
                  debt_to_revenue=None) -> bool:
    """True only when debt is in abnormal amounts, like SoftBank's.

    Uses the first clear read available: net debt against EBITDA over 5x, or
    net debt over 3x one year of revenue. No read means no abnormal debt, so
    a big bank stays protected instead of being shorted on missing data.
    """
    try:
        lev = float(leverage) if leverage is not None else None
    except (TypeError, ValueError):
        lev = None
    if lev is not None and lev == lev and abs(lev) != float("inf"):
        return lev > ABNORMAL_DEBT_LEVERAGE
    nd = net_debt
    eb = ebitda
    if nd is None or eb is None:
        try:
            nd = float(nd) if nd is not None else None
            eb = float(eb) if eb is not None else None
        except (TypeError, ValueError):
            nd = eb = None
    if nd is not None and eb is not None and eb > 0:
        return nd / eb > ABNORMAL_DEBT_LEVERAGE
    try:
        dtr = float(debt_to_revenue) if debt_to_revenue is not None else None
    except (TypeError, ValueError):
        dtr = None
    if dtr is not None and dtr == dtr and abs(dtr) != float("inf"):
        return dtr > 3.0
    return False


def too_big_to_fail(ticker: str = "", sector: str = "", size: str = "", name: str = "") -> bool:
    """True for a bank or giant the market cannot let fall for long.

    Citigroup, JPMorgan, Bank of America and Wells Fargo are the clear cases.
    A mega or large Financial Services name counts too. Size alone is not
    safety (Nike can still fall), but for a too-big-to-fail name a short is
    never a ten-year hold. Most such companies recover over time.
    """
    tk = (ticker or "").strip().upper()
    if tk in ("C", "JPM", "BAC", "WFC", "GS", "MS"):
        return True
    nm = (name or "").lower()
    if any(w in nm for w in ("citigroup", "jpmorgan", "bank of america", "wells fargo", "goldman sachs", "morgan stanley")):
        return True
    if (sector or "") == "Financial Services" and size in ("Mega", "Large"):
        return True
    return False


def horizon_view(stance: str, kind: str = "stock", ticker: str = "", name: str = "",
                 sector: str = "", size: str = "", leverage=None,
                 net_debt=None, ebitda=None, debt_to_revenue=None) -> dict:
    """The long-term meaning of a call. Returns {horizon, hold, reason}.

    - ETF, any kind: always Long, always long term. Never short an ETF.
    - Stock, too big to fail: a short is a trade to review in about two years,
      never a ten-year hold. Most such companies recover over time.
    - Stock, Long: a long-term hold candidate, if the score is strong.
    - Stock, Short (other): a trade to review often, not a ten-year hold.
    """
    if is_etf(kind, ticker, name):
        return {
            "horizon": "Long term",
            "hold": "Long-term hold. Never short an ETF.",
            "reason": (
                "An ETF holds many companies at once, broad or narrow. Over years, "
                "most of them recover and grow, so a short fights the whole fund. "
                "This page never shorts an ETF, whatever the score says today."
            ),
        }
    if stance == "Long":
        return {
            "horizon": "Long term",
            "hold": "Long-term hold candidate.",
            "reason": (
                "The score favours this name. For a long term hold, prefer a "
                "diversified, cash-making company that still sells more each year."
            ),
        }
    # Short (stocks only. ETFs get their long-term block below.)
    if is_top_10_bank(ticker, name):
        if abnormal_debt(leverage, net_debt, ebitda, debt_to_revenue):
            return {
                "horizon": "Short trade, not a 10-year hold",
                "hold": "Review in 1-2 years. Do not hold this short for 10 years.",
                "reason": (
                    "This big 10 bank carries debt in abnormal amounts, the "
                    "way SoftBank carries debt. That lifts the big-bank guard "
                    "for this trade only. Most such banks still recover over "
                    "time, so review this short often."
                ),
            }
        return {
            "horizon": "Long term",
            "hold": "Long-term hold. Never short a big 10 bank here.",
            "reason": (
                "This is one of the big 10 banks. A bank's debt is deposits "
                "and loans in its day-to-day business, so ordinary bank debt "
                "does not count. This page never shorts a big 10 bank unless "
                "the debt is in abnormal amounts, the way SoftBank carries "
                "debt. Most such banks recover over time."
            ),
        }
    if too_big_to_fail(ticker, sector, size, name):
        return {
            "horizon": "Short trade, not a 10-year hold",
            "hold": "Review in 1-2 years. Do not hold this short for 10 years.",
            "reason": (
                "This company is too big to fail, like Citigroup. Such companies "
                "can fall hard and still recover over time, with help from the "
                "market and the state if needed. A short here is a trade to close "
                "or review soon. It is not a ten-year short."
            ),
        }
    return {
        "horizon": "Short trade, review often",
        "hold": "Review in 1-2 years. Do not hold a short for 10 years.",
        "reason": (
            "Most companies recover over time, even after a bad fall. Keep a short "
            "only while the business keeps shrinking and the score stays weak. "
            "Review it often. Do not treat it as a ten-year hold."
        ),
    }

MEGA_CAP = 200e9
LARGE_CAP = 50e9
MID_CAP = 10e9


def sector_class(sector: str) -> str:
    """'Stable', 'Steady' or 'Cyclical'. Unknown sectors count as Steady."""
    return SECTOR_CLASS.get(sector or "", ("Steady", "no clear sector pattern"))[0]


def sector_reason(sector: str) -> str:
    return SECTOR_CLASS.get(sector or "", ("Steady", "no clear sector pattern"))[1]


def size_class(market_cap) -> str:
    """'Mega', 'Large', 'Mid' or 'Small'. Missing size counts as Small."""
    if market_cap is None:
        return "Small"
    try:
        mcap = float(market_cap)
    except (TypeError, ValueError):
        return "Small"
    if mcap != mcap:  # NaN
        return "Small"
    if mcap >= MEGA_CAP:
        return "Mega"
    if mcap >= LARGE_CAP:
        return "Large"
    if mcap >= MID_CAP:
        return "Mid"
    return "Small"


def _finite(values) -> list[float]:
    out = []
    for v in values or []:
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if f == f and abs(f) != float("inf"):  # not NaN, not infinite
            out.append(f)
    return out


def business_trend(revenue_history=None, growth: float | None = None) -> dict:
    """How the business itself is moving, from revenue history and growth.

    Returns {"label", "points", "detail"}. A company that sells more every year
    can stay a long call even when it is huge. A company that sells less every
    year can fall even when it is huge, so it can lose points here.

    revenue_history is oldest first, as terminal.py returns it. growth is the
    latest year-on-year revenue growth, when the data has it.
    """
    rev = _finite(revenue_history)
    last = None
    cagr = None
    if len(rev) >= 2 and rev[0] > 0:
        last = rev[-1] / rev[-2] - 1
        years = len(rev) - 1
        if rev[-1] > 0:
            cagr = (rev[-1] / rev[0]) ** (1 / years) - 1
    if growth is not None:
        try:
            growth = float(growth)
            if growth != growth:
                growth = None
        except (TypeError, ValueError):
            growth = None

    # The worst of the two measures decides, so a fast fall is not hidden by a
    # good three-year average (and the other way round).
    moves = [x for x in (last, cagr, growth) if x is not None]
    if not moves:
        return {"label": "No revenue history", "points": 0,
                "detail": "No revenue trend was available, so this row is neutral."}

    worst = min(moves)
    best = max(moves)
    if worst <= -0.10:
        label, pts = "Falling fast", -2
    elif worst <= -0.03:
        label, pts = "Falling", -1
    elif cagr is not None and cagr >= 0.06:
        label, pts = "Growing", 1
    elif growth is not None and growth >= 0.10:
        label, pts = "Growing", 1
    elif best <= 0.0:
        label, pts = "Flat", 0
    else:
        label, pts = "Slow but steady", 0

    parts = []
    if last is not None:
        parts.append(f"{last:+.1%} in the last year")
    if cagr is not None:
        parts.append(f"{cagr:+.1%} a year over {len(rev) - 1} years")
    if growth is not None and (last is None or abs(growth - last) > 0.005):
        parts.append(f"{growth:+.1%} reported growth")
    detail = ("Revenue " + ", ".join(parts) + f". Trend: {label.lower()}.") if parts else label
    return {"label": label, "points": pts, "detail": detail}


def stock_trend(relative_2y: float | None, relative_1y: float | None = None) -> dict:
    """The share price against the S&P 500. A falling stock is a real signal.

    Returns {"label", "points", "detail"}. The two-year gap carries the weight,
    because one bad year can be noise.
    """
    two = relative_2y
    one = relative_1y
    try:
        two = None if two is None or two != two else float(two)
    except (TypeError, ValueError):
        two = None
    try:
        one = None if one is None or one != one else float(one)
    except (TypeError, ValueError):
        one = None

    if two is None and one is None:
        return {"label": "No price history", "points": 0,
                "detail": "No return against the S&P 500 was available."}

    if two is not None:
        if two <= -0.40:
            label, pts = "Far behind the market", -2
        elif two <= -0.10:
            label, pts = "Behind the market", -1
        elif two >= 0.20:
            label, pts = "Ahead of the market", 1
        else:
            label, pts = "In line with the market", 0
        detail = f"{two:+.0%} against the S&P 500 over two years"
    else:
        if one <= -0.30:
            label, pts = "Far behind the market", -2
        elif one <= -0.10:
            label, pts = "Behind the market", -1
        elif one >= 0.15:
            label, pts = "Ahead of the market", 1
        else:
            label, pts = "In line with the market", 0
        detail = f"{one:+.0%} against the S&P 500 over one year"
    return {"label": label, "points": pts, "detail": detail}


def decline_score(business: dict | None, stock: dict | None) -> int:
    """How far the business and the stock are falling, as a number <= 0.

    Only the falling rows count. A growing business adds no decline, so it can
    never lift a stable company over the guard.
    """
    total = 0
    for row in (business, stock):
        if row and row.get("points", 0) < 0:
            total += row["points"]
    return total


def market_regime(bp_gap=None, sp_1y=None, sp_2y=None) -> dict:
    """One market check from numbers known at the call date. Pure, no network.

    bp_gap is the S&P 500 price against its 200-day average (fraction).
    sp_1y / sp_2y are the S&P 500 returns over one / two years (fractions).
    Any input may be None (missing data). Returns {regime, label, detail}:
    - "good": the market is strong. Longs are favoured, shorts are blocked.
    - "bad": the market is weak. Weak Longs may flip to Short.
    - "mixed": signs point both ways, so the stock score decides.
    - "unknown": no usable market data, so the stock score decides.
    """
    def _f(x):
        try:
            x = float(x)
        except (TypeError, ValueError):
            return None
        return x if x == x and abs(x) != float("inf") else None
    bp_gap, sp_1y, sp_2y = _f(bp_gap), _f(sp_1y), _f(sp_2y)
    good, bad, notes = 0, 0, []
    if bp_gap is not None:
        if bp_gap >= MARKET_GOOD_SP_PX_SMA:
            good += 1; notes.append(f"S&P 500 is {bp_gap:+.1%} against its 200-day average")
        elif bp_gap <= MARKET_BAD_SP_PX_SMA:
            bad += 1; notes.append(f"S&P 500 is {bp_gap:+.1%} against its 200-day average")
        else:
            notes.append(f"S&P 500 is {bp_gap:+.1%} against its 200-day average (flat)")
    if sp_1y is not None:
        if sp_1y >= MARKET_GOOD_1Y:
            good += 1; notes.append(f"S&P 500 up {sp_1y:+.1%} in one year")
        elif sp_1y <= MARKET_BAD_1Y:
            bad += 1; notes.append(f"S&P 500 down {sp_1y:+.1%} in one year")
        else:
            notes.append(f"S&P 500 {sp_1y:+.1%} in one year (flat)")
    if sp_2y is not None:
        if sp_2y >= MARKET_GOOD_2Y:
            good += 1; notes.append(f"S&P 500 up {sp_2y:+.1%} in two years")
        elif sp_2y <= MARKET_BAD_2Y:
            bad += 1; notes.append(f"S&P 500 down {sp_2y:+.1%} in two years")
        else:
            notes.append(f"S&P 500 {sp_2y:+.1%} in two years (flat)")
    if good == 0 and bad == 0:
        if not notes:
            return {"regime": "unknown", "label": "Market check: no data",
                    "detail": "No S&P 500 data was available, so the market check was skipped. The stock score decides."}
        return {"regime": "mixed", "label": "Market check: flat",
                "detail": "Market is flat: " + "; ".join(notes) + ". The stock score decides."}
    if good > bad:
        return {"regime": "good", "label": "Market check: good market",
                "detail": "Good market: " + "; ".join(notes) + ". In a good market longs win and shorts lose, so no new short is made here."}
    if bad > good:
        return {"regime": "bad", "label": "Market check: bad market",
                "detail": "Bad market: " + "; ".join(notes) + ". In a bad market weak longs can become short calls."}
    return {"regime": "mixed", "label": "Market check: mixed",
            "detail": "Market signs are mixed: " + "; ".join(notes) + ". The stock score decides."}


# Each row: key, plain name, kind. "ratio" uses BREADTH_RATIO_BAND, "curve" uses 0.
_BREADTH_KEYS = (
    ("rsp_spy", "equal-weight S&P 500 against the index (RSP/SPY)", "ratio"),
    ("iwm_spy", "small stocks against large stocks (IWM/SPY)", "ratio"),
    ("hyg_lqd", "junk bonds against safe bonds (HYG/LQD, credit calm)", "ratio"),
    ("yield_curve", "the 10-year minus 2-year yield gap", "curve"),
    ("spy_tlt", "stocks against long bonds (SPY/TLT)", "ratio"),
    ("xly_xlp", "spending stocks against staples (XLY/XLP)", "ratio"),
)


def regime_from_breadth(signs: dict | None = None) -> dict:
    """Vote good/bad/neutral from cross-asset breadth signs. Pure, no network.

    signs may hold any of rsp_spy, iwm_spy, hyg_lqd, spy_tlt, xly_xlp (each a
    3-month return of the ratio, fraction; above +0.2% votes good, below
    -0.2% votes bad) and yield_curve (10y-2y spread in percent points; above
    0 votes good, below 0 votes bad). Missing, None or unreadable values are
    skipped. Returns {votes_good, votes_bad, label_detail, names, votes},
    where names lists the signs that voted and votes maps key -> good/bad.
    """
    signs = signs or {}
    votes_good = votes_bad = 0
    names, votes, bits = [], {}, []
    for key, plain, kind in _BREADTH_KEYS:
        raw = signs.get(key) if isinstance(signs, dict) else None
        try:
            val = float(raw)
        except (TypeError, ValueError):
            continue
        if val != val or abs(val) == float("inf"):
            continue
        band = 0.0 if kind == "curve" else BREADTH_RATIO_BAND
        if val > band:
            side = "good"; votes_good += 1
        elif val < -band:
            side = "bad"; votes_bad += 1
        else:
            side = "neutral"
        votes[key] = side
        names.append(plain)
        shown = f"{val:+.2f} points" if kind == "curve" else f"{val:+.1%}"
        bits.append(f"{plain} {shown} ({side})")
    if votes_good == 0 and votes_bad == 0:
        detail = ("Breadth check: no clear vote. " + "; ".join(bits) + ".") if bits else \
            "Breadth check: no data, so it was skipped."
        return {"votes_good": 0, "votes_bad": 0, "label_detail": detail,
                "names": names, "votes": votes}
    detail = (f"Breadth check: {votes_good} good, {votes_bad} bad "
              f"({'; '.join(bits)}).")
    return {"votes_good": votes_good, "votes_bad": votes_bad,
            "label_detail": detail, "names": names, "votes": votes}


def market_regime2(bp_gap=None, sp_1y=None, sp_2y=None, breadth=None) -> dict:
    """S&P 500 market check, with breadth signs beside it. Pure, no network.

    Starts from market_regime(). A clear good or bad S&P 500 verdict always
    stands: breadth can never flip a good market bad, or a bad market good.
    Breadth only settles a mixed or unknown verdict, and only when its votes
    are one-sided: at least 3 good and 0 bad makes it good; at least 2 bad
    and 0 good makes it bad. Returns the market_regime shape plus "breadth"
    (the regime_from_breadth dict, or None) and "base_regime".
    """
    base = market_regime(bp_gap, sp_1y, sp_2y)
    out = dict(base)
    out["base_regime"] = base["regime"]
    out["breadth"] = regime_from_breadth(breadth) if breadth is not None else None
    if out["breadth"] is None:
        return out
    b = out["breadth"]
    detail = base["detail"] + " " + b["label_detail"]
    if base["regime"] == "good":
        out["detail"] = (detail + " The S&P 500 verdict stands: a good market "
                         "stays good on breadth alone.")
    elif base["regime"] == "bad":
        out["detail"] = (detail + " The S&P 500 verdict stands: a bad market "
                         "stays bad on breadth alone.")
    elif b["votes_good"] >= BREADTH_UPGRADE_GOOD and b["votes_bad"] == 0:
        out["regime"] = "good"
        out["label"] = "Market check: good market (breadth decided it)"
        out["detail"] = ("Good market: the S&P 500 signs were mixed and the breadth "
                         "check was one-sided good, so breadth decided it. "
                         + detail + " In a good market longs win and shorts lose, "
                         "so no new short is made here.")
    elif b["votes_bad"] >= BREADTH_UPGRADE_BAD and b["votes_good"] == 0:
        out["regime"] = "bad"
        out["label"] = "Market check: bad market (breadth decided it)"
        out["detail"] = ("Bad market: the S&P 500 signs were mixed and the breadth "
                         "check was one-sided bad, so breadth decided it. "
                         + detail + " In a bad market weak longs can become short calls.")
    else:
        out["detail"] = detail + " Breadth was not one-sided, so the stock score decides."
    return out


def market_cutoff(total: float, market: dict | None) -> int | float:
    """The score line for a Short under this market check.

    Good market: no short at all (cutoff above every score, so Short never
    triggers). Bad market: a Long at MARKET_BAD_LONG_SCORE or less can flip,
    so the cutoff is that score. Anything else: the normal SHORT_SCORE.
    """
    regime = (market or {}).get("regime", "unknown")
    if regime == "good":
        return float("inf")
    if regime == "bad":
        return MARKET_BAD_LONG_SCORE
    return SHORT_SCORE


def decide_stance(total: float, cls: str, size: str, decline: int = 0,
                  kind: str = "stock", ticker: str = "", name: str = "",
                  sector: str = "", leverage=None, net_debt=None, ebitda=None,
                  debt_to_revenue=None, market: dict | None = None,
                  bp_gap=None, sp_1y=None, sp_2y=None) -> dict:
    """Turn a score, a sector class, a size class and a decline into a call.

    Returns {"stance", "gate", "tiebreak", "blocked_short", "overruled"}. The
    stance is always "Long" or "Short".

    The market check runs first. market may be a dict from market_regime().
    If it is not given, bp_gap / sp_1y / sp_2y build one. In a good market
    no Short stands. In a bad market a Long at -1 or less can become Short.
    ETFs and big 10 banks stay Long in every market.

    "gate" explains a short that the stable-large guard blocked.
    "blocked_short" is True in that case. "overruled" is True when the guard
    lifted because the business and the stock are clearly falling.
    """
    gate = ""
    tiebreak = ""
    blocked = False
    overruled = False

    # Market (macro) check first. Build the regime from the caller data.
    if market is None:
        market = market_regime(bp_gap, sp_1y, sp_2y)
    market_regime_name = (market or {}).get("regime", "unknown")
    _is_protected = is_etf(kind, ticker, name) or (
        is_top_10_bank(ticker, name)
        and not abnormal_debt(leverage, net_debt, ebitda, debt_to_revenue))

    stance = "Short" if total <= market_cutoff(total, market) else "Long"

    # Good market: longs only. A Short here becomes Long. The old guards
    # below still run for protected names, so an ETF or big bank short
    # would be explained either way; this gate says the market reason.
    if stance == "Short" and market_regime_name == "good" and not _is_protected:
        stance = "Long"
        blocked = True
        gate = (
            "Good market. The market check is strong, so longs come first. "
            f"The score was {total:+d}, but in a good market shorts usually lose, "
            "so the call is long. " + (market.get("detail", "") if market else "")
        )
        return {
            "stance": stance, "gate": gate, "tiebreak": tiebreak,
            "blocked_short": blocked, "overruled": False,
            "market": market, "market_regime": market_regime_name,
            "horizon": horizon_view("Long", kind, ticker, name, sector, size,
                                    leverage, net_debt, ebitda, debt_to_revenue),
        }

    # Bad market: a weak Long (score -1 or less) becomes a Short trade.
    # The stable-large guard still applies below, with one change: in a bad
    # market it lifts only when revenue and the stock are both falling hard.
    if stance == "Long" and market_regime_name == "bad" and not _is_protected \
            and total <= MARKET_BAD_LONG_SCORE:
        stance = "Short"
        tiebreak = (
            "Bad market. The market check is weak and the score is poor, "
            "so this long becomes a short trade. Review it often. "
            + (market.get("detail", "") if market else "")
        )

    # Long-term rule: never short an ETF, ever. Not broad, not narrow. The
    # score may be weak today, but an ETF is many companies in one fund.
    # Over years they recover together. The call becomes Long, and the gate
    # text says why. This is checked first, before every other guard.
    if stance == "Short" and is_etf(kind, ticker, name):
        stance = "Long"
        blocked = True
        gate = (
            "Never short an ETF. "
            f"The score was {total:+d}, but this is an ETF. It holds many "
            "companies at once, and over years most of them recover and grow. "
            "That is true for every ETF here, broad or narrow, so the call is long."
        )
        return {
            "stance": stance, "gate": gate, "tiebreak": tiebreak,
            "blocked_short": blocked, "overruled": False,
            "market": market, "market_regime": market_regime_name,
            "horizon": horizon_view("Long", "etf", ticker, name, sector, size),
        }

    # Big 10 bank rule: never short one of the big 10 banks, unless the debt
    # is in abnormal amounts, the way SoftBank carries debt. Ordinary bank
    # debt (deposits, loans) does not count, and missing debt data counts as
    # normal. Checked with the ETF guard, before every other guard.
    if stance == "Short" and is_top_10_bank(ticker, name) \
            and not abnormal_debt(leverage, net_debt, ebitda, debt_to_revenue):
        stance = "Long"
        blocked = True
        gate = (
            "Never short a big 10 bank here. "
            f"The score was {total:+d}, but this is one of the big 10 banks. "
            "A bank's debt is deposits and loans in its day-to-day business, "
            "so ordinary bank debt does not count. Only debt in abnormal "
            "amounts, the way SoftBank carries it, would lift this guard. "
            "With normal debt the call is long."
        )
        return {
            "stance": stance, "gate": gate, "tiebreak": tiebreak,
            "blocked_short": blocked, "overruled": False,
            "market": market, "market_regime": market_regime_name,
            "horizon": horizon_view("Long", kind, ticker, name, sector, size,
                                    leverage, net_debt, ebitda, debt_to_revenue),
        }

    if stance == "Long" and total < 2:
        tiebreak = (
            "The score is near zero, so the call stays long. "
            "A short needs two checks pointing down."
        )

    if stance == "Short" and cls == "Stable" and size in ("Mega", "Large"):
        if market_regime_name == "bad":
            _decline_ok = decline <= MARKET_BAD_STABLE_DECLINE
        else:
            _decline_ok = decline <= SEVERE_DECLINE
        if not _decline_ok:
            stance = "Long"
            blocked = True
            gate = (
                f"The short case is weak for a stable, {size.lower()} company "
                f"(score {total:+d}), and the business is not clearly losing "
                "ground, so the call is long. A large food, drink or healthcare "
                "company can stay a long call unless revenue and the share price "
                "are both falling."
            )
        else:
            overruled = True
            tiebreak = (
                "The stable-company guard usually blocks a short here, but revenue "
                "and the share price are both falling hard, so it does not apply. "
                "A big brand can still lose value when its business shrinks."
            )

    # Too-big-to-fail note: the stance can stay Short as a trade, but the
    # horizon text stops anyone holding it for ten years. Most such banks
    # recover over time, so the short must be reviewed and closed in time.
    horizon = horizon_view(stance, kind, ticker, name, sector, size,
                           leverage, net_debt, ebitda, debt_to_revenue)
    if stance == "Short" and market_regime_name == "bad" and not _is_protected:
        tiebreak = ((tiebreak + " ") if tiebreak else "") + (
            "Short in a bad market. The market is weak, so a poor score can be a "
            "short trade. Review it often, and close it if the market turns good."
        )
    if stance == "Short" and too_big_to_fail(ticker, sector, size, name):
        tiebreak = (
            (tiebreak + " " if tiebreak else "")
            + "This company is too big to fail, like Citigroup. A short here is a "
            "trade to review in 1-2 years, not a hold for 10 years. Most such "
            "companies recover over time."
        )
        if is_top_10_bank(ticker, name):
            tiebreak += (
                " The short stands only because the debt is in abnormal "
                "amounts, the way SoftBank carries debt."
            )
    return {
        "stance": stance, "gate": gate, "tiebreak": tiebreak,
        "blocked_short": blocked, "overruled": overruled, "horizon": horizon,
        "market": market, "market_regime": market_regime_name,
    }

# ---------- why this call (shown on the page and in the test) ----------

def why_call(stance: str, total=0, gate: str = "", tiebreak: str = "",
             horizon: dict | None = None, factors: list | None = None,
             top: int = 3, market: dict | None = None) -> dict:
    """One short, clear reason for the call. Shared by the page and the test.

    factors are (name, points, detail) tuples (backtest) or dicts with
    Factor/Points/Detail keys (main page). Returns a dict with:
    - headline: "Long (+3)" or "Short (-4)"
    - summary: one or two short sentences a reader can understand at once
    - for_call: up to *top* strongest checks that support the call
    - against_call: up to *top* strongest checks that point the other way
    - score_line: the score in words, with the short line (-2 or less)
    """
    total = int(total or 0)
    horizon = horizon or {}
    rows = []
    for f in (factors or []):
        if isinstance(f, dict):
            name = f.get("Factor", "")
            pts = f.get("Points", 0)
            det = f.get("Detail", "")
        else:
            try:
                name, pts, det = f[0], f[1], f[2]
            except Exception:
                continue
        try:
            pts = int(pts)
        except Exception:
            pts = 0
        rows.append((str(name), pts, str(det)))
    if stance == "Long":
        supporting = sorted([r for r in rows if r[1] > 0], key=lambda r: -r[1])
        opposing = sorted([r for r in rows if r[1] < 0], key=lambda r: r[1])
        headline = f"Long ({total:+d})"
    else:
        supporting = sorted([r for r in rows if r[1] < 0], key=lambda r: r[1])
        opposing = sorted([r for r in rows if r[1] > 0], key=lambda r: -r[1])
        headline = f"Short ({total:+d})"
    for_call = supporting[:top]
    against_call = opposing[:top]

    def _bit(row):
        return f"{row[0]} ({row[1]:+d}): {row[2]}" if row[2] else f"{row[0]} ({row[1]:+d})"

    parts = []
    if gate:
        parts.append(gate.strip())
    if tiebreak:
        parts.append(tiebreak.strip())
    if stance == "Long":
        if for_call:
            parts.append("Main reasons to go long: " + "; ".join(_bit(r) for r in for_call) + ".")
        elif total > 0:
            parts.append("The score is positive, but no single check is strong.")
        else:
            parts.append("The score is near zero, so the call stays long. "
                         "A short needs a score of -2 or less.")
        if against_call:
            parts.append("Checks against long: " + "; ".join(_bit(r) for r in against_call) + ".")
    else:
        if for_call:
            parts.append("Main reasons to go short: " + "; ".join(_bit(r) for r in for_call) + ".")
        elif total <= SHORT_SCORE:
            parts.append("The score is weak enough for a short (-2 or less).")
        if against_call:
            parts.append("Checks against short: " + "; ".join(_bit(r) for r in against_call) + ".")
    if horizon.get("hold"):
        parts.append(horizon["hold"].strip())
    summary = " ".join(x for x in parts if x).strip()
    _regime = (market or {}).get("regime", "unknown")
    _mlabel = (market or {}).get("label", "")
    if _regime == "good":
        if stance == "Long":
            score_line = f"Score {total:+d}. {_mlabel}: good market, so longs only. This is not a short."
        else:
            score_line = f"Score {total:+d}. {_mlabel}: good market, so longs only."
    elif _regime == "bad":
        if stance == "Short":
            score_line = f"Score {total:+d}. {_mlabel}: bad market, and a poor score can be a short."
        else:
            score_line = f"Score {total:+d}. {_mlabel}: bad market, but this score is not poor enough for a short."
    elif stance == "Long":
        score_line = f"Score {total:+d}. A short needs {SHORT_SCORE} or less, so this is not a short."
    else:
        score_line = f"Score {total:+d}. A short needs {SHORT_SCORE} or less, and this meets it."
    if market and market.get("detail"):
        score_line += " " + market["detail"]
    return {
        "market_label": (market or {}).get("label", ""),
        "market_detail": (market or {}).get("detail", ""),
        "market_regime": (market or {}).get("regime", "unknown"),
        "headline": headline, "summary": summary,
        "for_call": [f"{r[0]} ({r[1]:+d}) - {r[2]}" if r[2] else f"{r[0]} ({r[1]:+d})" for r in for_call],
        "against_call": [f"{r[0]} ({r[1]:+d}) - {r[2]}" if r[2] else f"{r[0]} ({r[1]:+d})" for r in against_call],
        "score_line": score_line,
    }
