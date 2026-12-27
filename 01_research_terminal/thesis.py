"""Build a short investment case from the numbers the app already has.

This is a rules-based summary, not advice. Every point is tied to a number or a
headline, so the reader can see why the tool says long or short.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

import rules as R
import terminal as T
try:
    import backtest as BT
except Exception:
    BT = None

POSITIVE = {
    "beat", "beats", "record", "growth", "grow", "upgrade", "upgrades", "raise",
    "raised", "raises", "strong", "surge", "jump", "rally", "buy", "outperform",
    "profit", "expansion", "partnership", "win", "wins", "higher", "boost",
}
NEGATIVE = {
    "miss", "misses", "cut", "cuts", "downgrade", "downgrades", "weak", "fall",
    "falls", "drop", "drops", "plunge", "slump", "lawsuit", "probe", "antitrust",
    "recall", "loss", "losses", "warns", "warning", "risk", "sell", "underperform",
    "decline", "lower", "layoffs", "fine",
}


def _finite(value):
    """Finite float or None. Yahoo sometimes sends the text "Infinity"."""
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if np.isfinite(x) else None


def google_news(query: str, limit: int = 8) -> list[dict]:
    """Headlines from Google News (free RSS). Second source next to Yahoo."""
    try:
        import requests

        resp = requests.get(
            "https://news.google.com/rss/search",
            params={"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=10,
        )
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
    except Exception:
        return []
    out = []
    for item in root.findall(".//item")[:limit]:
        title = (item.findtext("title") or "").strip()
        if not title:
            continue
        out.append(
            {
                "title": title,
                "publisher": (item.findtext("source") or "").strip(),
                "date": (item.findtext("pubDate") or "")[:16],
                "url": (item.findtext("link") or "").strip(),
            }
        )
    return out


def macro_news(sector: str = "", limit: int = 4) -> dict:
    """Macro headlines and sector headlines, from Google News."""
    macro = google_news("Federal Reserve interest rates inflation outlook", limit)
    query = f"{sector} stocks outlook" if sector else "stock market outlook"
    return {"macro": macro, "sector": google_news(query, limit)}


def tone(headlines: list[str]) -> tuple[float, int, int]:
    """Simple word count score in [-1, 1]. Returns (score, positive, negative)."""
    pos = neg = 0
    for text in headlines:
        for word in re.findall(r"[a-z]+", text.lower()):
            if word in POSITIVE:
                pos += 1
            elif word in NEGATIVE:
                neg += 1
    total = pos + neg
    if not total:
        return 0.0, 0, 0
    return (pos - neg) / total, pos, neg


def market_context() -> dict:
    """S&P 500 returns and gap, 10-year yield, and breadth signs for rules.

    Breadth (macro-regime-detector skill, adapted): 3-month returns of
    RSP/SPY, IWM/SPY, HYG/LQD, XLY/XLP and SPY/TLT, plus the 10y-2y yield
    gap in percent points. Ready for rules.regime_from_breadth(). Any miss
    leaves that sign out; a full miss leaves "breadth" as {}.
    """
    out = {"sp500_1y": np.nan, "sp500_2y": np.nan, "ten_year": np.nan,
           "sp_bp_gap": np.nan, "breadth": {}}
    try:
        import yfinance as yf

        spy = yf.Ticker("^GSPC").history(period="5y", auto_adjust=True)["Close"].dropna()
        if len(spy) > 2:
            out["sp500_1y"] = spy.iloc[-1] / spy.iloc[-min(252, len(spy) - 1)] - 1
        if len(spy) > 300:
            out["sp500_2y"] = spy.iloc[-1] / spy.iloc[-504] - 1 if len(spy) > 504 else spy.iloc[-1] / spy.iloc[0] - 1
        if len(spy) >= 200:
            out["sp_bp_gap"] = spy.iloc[-1] / spy.tail(200).mean() - 1
        tnx = yf.Ticker("^TNX").history(period="5d", auto_adjust=True)["Close"].dropna()
        if len(tnx):
            out["ten_year"] = float(tnx.iloc[-1]) / 100  # ^TNX is the yield times 100
    except Exception:
        pass
    try:
        import yfinance as yf
        import pandas as _pd

        panel = yf.download(["RSP", "IWM", "SPY", "HYG", "LQD", "XLY", "XLP", "TLT"],
                            period="6mo", auto_adjust=True, progress=False)
        closes = panel["Close"] if "Close" in getattr(panel, "columns", []) else panel
        pairs = (("rsp_spy", "RSP", "SPY"), ("iwm_spy", "IWM", "SPY"),
                 ("hyg_lqd", "HYG", "LQD"), ("xly_xlp", "XLY", "XLP"),
                 ("spy_tlt", "SPY", "TLT"))
        breadth = {}
        for key, num_tk, den_tk in pairs:
            try:
                if num_tk not in closes or den_tk not in closes:
                    continue
                num = pd.Series(closes[num_tk]).dropna()
                den = pd.Series(closes[den_tk]).dropna()
                both = pd.concat([num, den], axis=1, join="inner").dropna()
                if len(both) < 10:
                    continue
                ratio = both.iloc[:, 0] / both.iloc[:, 1]
                back = min(63, len(ratio) - 1)  # about 3 months, less if short
                start = ratio.iloc[-1 - back]
                if np.isfinite(start) and start > 0 and np.isfinite(ratio.iloc[-1]):
                    breadth[key] = float(ratio.iloc[-1] / start - 1)
            except Exception:
                continue
        try:
            if BT is not None:
                breadth["yield_curve"] = float(BT.ten_minus_two().iloc[-1])
            else:
                tnx = yf.Ticker("^TNX").history(period="5d", auto_adjust=True)["Close"].dropna()
                irx = yf.Ticker("^IRX").history(period="5d", auto_adjust=True)["Close"].dropna()
                if len(tnx) and len(irx):
                    breadth["yield_curve"] = float(tnx.iloc[-1] - irx.iloc[-1])
        except Exception:
            pass
        out["breadth"] = breadth
    except Exception:
        out["breadth"] = {}
    return out


def _peer_median(a: dict):
    """Median multiples of the peers, or None when no peers were loaded."""
    comp = a.get("comps")
    if comp is None or len(comp) == 0:
        return None
    return comp[["EV/EBITDA", "P/E", "EV/Sales"]].median()


# Sector classes live in rules.py, so the page and the backtest share them.
SECTOR_CLASS = R.SECTOR_CLASS


def sector_view(c: dict) -> dict:
    """Sector stability and size. A food company is steadier than an AI company."""
    sector = c.get("sector") or ""
    cls = R.sector_class(sector)
    reason = R.sector_reason(sector)
    mcap = None
    if c.get("price") and c.get("shares"):
        mcap = c["price"] * c["shares"]
    return {
        "sector": sector, "class": cls, "reason": reason,
        "market_cap": mcap, "size": R.size_class(mcap),
    }


def _value_summary(c: dict, a: dict, med) -> dict:
    """Forward and trailing P/E in plain words, with a worth-it verdict."""
    ratios = a.get("ratios") or {}
    pe_t = _finite(c.get("pe_trailing")) or _finite(ratios.get("P/E"))
    pe_f = _finite(c.get("pe_forward"))
    peer = _finite(med.get("P/E")) if med is not None else None
    notes = [
        "Trailing P/E is the price divided by the last 12 months of profit.",
        "Forward P/E is the price divided by the profit analysts expect over the next year.",
    ]
    implied = None
    if pe_f and pe_t and np.isfinite(pe_f) and np.isfinite(pe_t) and pe_t > 0:
        implied = pe_t / pe_f - 1
        if implied > 0.02:
            notes.append(
                f"The forward multiple is lower than the trailing one, so analysts "
                f"expect profit to rise about {implied:.0%}."
            )
        elif implied < -0.02:
            notes.append(
                f"The forward multiple is higher than the trailing one, so analysts "
                f"expect profit to fall about {abs(implied):.0%}."
            )
        else:
            notes.append("The two multiples are close, so profit is expected to be about flat.")
    if peer and np.isfinite(peer) and pe_t and np.isfinite(pe_t):
        gap = pe_t / peer - 1
        notes.append(
            f"The trailing P/E is {abs(gap):.0%} "
            + ("above" if gap > 0 else "below")
            + f" the peer median of {peer:.1f}x."
        )

    if pe_f and np.isfinite(pe_f):
        if pe_f < 15 and (implied or 0) > 0.10:
            verdict = (
                "Cheap for the growth: you pay little for next year's profit and "
                "profit is expected to rise."
            )
        elif pe_f > 30:
            verdict = (
                "Expensive: you pay a lot for each dollar of next year's profit, so "
                "the price needs strong growth to be worth it."
            )
        elif pe_f < 20:
            verdict = "The price looks reasonable against next year's profit."
        else:
            verdict = "The price is in the middle of the range against next year's profit."
    else:
        verdict = "No forward P/E from Yahoo, so only the trailing multiple is shown."

    return {
        "trailing": float(pe_t) if pe_t and np.isfinite(pe_t) else None,
        "forward": float(pe_f) if pe_f and np.isfinite(pe_f) else None,
        "implied_growth": implied,
        "peer": float(peer) if peer and np.isfinite(peer) else None,
        "notes": notes,
        "verdict": verdict,
    }


def build_thesis(c: dict, a: dict, external_news: list[dict] | None = None, ctx: dict | None = None) -> dict:
    """Return a dict with the stance, the score and the reasons behind it."""
    d = a.get("dcf")
    ratios = a.get("ratios") or {}
    price = c["price"]
    cur = c["currency"]
    factors = []

    def add(name, points, detail):
        factors.append({"Factor": name, "Points": points, "Detail": detail})

    # 1. DCF against price
    if d is not None and (d["value_per_share"] <= 0 or d["value_per_share"] > 3 * price
                          or d["tv_share_of_ev"] > 0.85):
        add("DCF value against price", 0, "The DCF is not reliable for this company, so it scores nothing")
    elif d is not None:
        gap = d["value_per_share"] / price - 1
        pts = 2 if gap > 0.20 else 1 if gap > 0.05 else -2 if gap < -0.20 else -1 if gap < -0.05 else 0
        add(
            "DCF value against price", pts,
            f"DCF {d['value_per_share']:,.2f} {cur} vs price {price:,.2f} ({gap:+.0%})",
        )
    else:
        add("DCF value against price", 0, f"No DCF: {a.get('note', '')[:90]}")

    # 2. P/E against peers
    med = _peer_median(a)
    pe = ratios.get("P/E")
    if med is not None and pe and np.isfinite(pe) and np.isfinite(med.get("P/E", np.nan)) and med["P/E"]:
        gap = pe / med["P/E"] - 1
        if pe <= 0:
            add("P/E against peer median", -1, "The company lost money, so it has no P/E")
        elif med["P/E"] > 0:
            pts = 1 if gap < -0.15 else -1 if gap > 0.35 else 0
            add("P/E against peer median", pts, f"{pe:.1f}x vs peers {med['P/E']:.1f}x ({gap:+.0%})")

    # 2a. Forward P/E: what you pay for next year's profit.
    pe_f = _finite(c.get("pe_forward"))
    pe_t = _finite(c.get("pe_trailing")) or pe
    if pe_f and np.isfinite(pe_f) and pe_f > 0:
        pts = 1 if pe_f < 15 else -1 if pe_f > 35 else 0
        add("Forward P/E", pts, f"{pe_f:.1f}x next year's profit")
    if pe_f and pe_t and np.isfinite(pe_f) and np.isfinite(pe_t) and pe_t > 0:
        ratio = pe_f / pe_t
        implied = pe_t / pe_f - 1
        pts = 1 if ratio < 0.85 else -1 if ratio > 1.15 else 0
        add(
            "Expected earnings change", pts,
            f"forward {pe_f:.1f}x vs trailing {pe_t:.1f}x ({implied:+.0%} profit)",
        )

    # 2b. EV/EBITDA against peers
    ev_mult = ratios.get("EV/EBITDA")
    if med is not None and ev_mult and np.isfinite(ev_mult) and np.isfinite(med.get("EV/EBITDA", np.nan)):
        peer_ev = med["EV/EBITDA"]
        if (c.get("ebitda") or 0) <= 0:
            add("EV/EBITDA against peers", -1, "EBITDA is negative, so there is no multiple")
        elif peer_ev > 0:
            gap = ev_mult / peer_ev - 1
            pts = 1 if gap < -0.20 else -1 if gap > 0.40 else 0
            add("EV/EBITDA against peers", pts, f"{ev_mult:.1f}x vs peers {peer_ev:.1f}x ({gap:+.0%})")

    # 2c. Free cash flow margin trend
    hist_d = c.get("history") or {}
    fcf_hist, rev_hist = hist_d.get("fcf"), hist_d.get("revenue")
    margin_change = None
    if fcf_hist is not None and rev_hist is not None and len(fcf_hist) >= 2 and len(rev_hist) >= 2:
        try:
            m0, m1 = fcf_hist[0] / rev_hist[0], fcf_hist[-1] / rev_hist[-1]
            if np.isfinite(m0) and np.isfinite(m1):
                margin_change = m1 - m0
                pts = 1 if margin_change > 0.02 else -1 if margin_change < -0.02 else 0
                add("Free cash flow margin", pts, f"{m0:.1%} to {m1:.1%} over the years shown")
        except (TypeError, ZeroDivisionError, IndexError):
            margin_change = None

    # 3. Analyst target
    an = c.get("analyst") or {}
    target = an.get("target_mean")
    if target:
        gap = target / price - 1
        pts = 1 if gap > 0.15 else -1 if gap < -0.10 else 0
        add(
            "Analyst mean target", pts,
            f"{target:,.2f} {cur} ({gap:+.0%}) from {an.get('count') or '?'} analysts, "
            f"rating {an.get('rating') or 'n/a'}",
        )

    # 4. Growth
    growth = an.get("revenue_growth")
    if growth is not None:
        pts = 1 if growth > 0.10 else -1 if growth < 0 else 0
        add("Revenue growth", pts, f"{growth:+.1%} against last year")

    # 4b. Debt load. Lots of debt is a short idea.
    ebitda = c.get("ebitda")
    debt, cash = c.get("debt"), c.get("cash")
    leverage = None
    if ebitda and np.isfinite(ebitda) and ebitda > 0 and debt is not None and np.isfinite(debt):
        net_debt = debt - (cash if cash is not None and np.isfinite(cash) else 0)
        leverage = net_debt / ebitda
        pts = -1 if leverage > 3 else 1 if leverage < 0 else 0
        add("Debt against EBITDA", pts, f"{leverage:.1f}x net debt")

    # 4c. A mature business that has already done everything: slow growth but
    # a high cash margin, so there is little left to invest in new growth.
    fcf0, revenue = c.get("fcf0"), c.get("revenue")
    mature = False
    if (growth is not None and fcf0 is not None and revenue
            and np.isfinite(fcf0) and np.isfinite(revenue) and revenue > 0):
        cash_margin = fcf0 / revenue
        # Slow but positive growth. A falling top line is already scored by the
        # revenue growth check, so it is not counted twice here.
        if 0 <= growth < 0.03 and cash_margin > 0.10:
            mature = True
            add("Mature business", -1,
                f"growth {growth:+.1%} with a {cash_margin:.0%} cash margin")

    # 4d. Sector stability. A food company is steadier than an AI company.
    sv = sector_view(c)
    add(
        "Sector stability",
        1 if sv["class"] == "Stable" else -1 if sv["class"] == "Cyclical" else 0,
        f"{sv['sector'] or 'Unknown sector'}: {sv['reason']}",
    )

    # 4e. The business trend. A steady brand sells more every year. A fading
    # brand sells less, and being huge does not save it. Nike and Coca-Cola are
    # both mega-caps; only one of them still grows its top line.
    rev_hist = (c.get("history") or {}).get("revenue") or []
    biz = R.business_trend(rev_hist, growth)
    add("Business trend (revenue)", biz["points"], biz["detail"])

    # Size is shown, but it adds no points. Big is not the same as safe.
    if sv.get("market_cap") and np.isfinite(sv.get("market_cap")):
        add(
            "Company size",
            0,
            f"{sv['market_cap'] / 1e9:,.0f}bn market cap: big, but size alone is not a reason to go long",
        )

    # 5. Trend
    hist = c.get("hist")
    if hist is not None and len(hist) > 200:
        sma200 = hist.rolling(200).mean().iloc[-1]
        gap = price / sma200 - 1
        pts = 1 if gap > 0.02 else -1 if gap < -0.02 else 0
        add("Price trend", pts, f"Price is {gap:+.1%} against the 200-day average")

    # 5b. One-year return against the S&P 500
    ctx = ctx if ctx is not None else {}
    rel_1y = None
    if hist is not None and len(hist) > 252 and np.isfinite(ctx.get("sp500_1y", np.nan)):
        stock_1y = hist.iloc[-1] / hist.iloc[-252] - 1
        rel_1y = float(stock_1y - ctx["sp500_1y"])
        pts = 1 if rel_1y > 0.10 else -1 if rel_1y < -0.10 else 0
        add(
            "Return against the S&P 500", pts,
            f"{stock_1y:+.1%} vs S&P 500 {ctx['sp500_1y']:+.1%} over 12 months",
        )

    # 5c. The two-year trend against the market. This is where a former
    # champion that is losing ground shows up before the yearly numbers do.
    rel_2y = None
    if hist is not None and len(hist) > 504 and np.isfinite(ctx.get("sp500_2y", np.nan)):
        stock_2y = hist.iloc[-1] / hist.iloc[-504] - 1
        rel_2y = float(stock_2y - ctx["sp500_2y"])
    price_trend = R.stock_trend(rel_2y, rel_1y)
    add("Stock trend against the S&P 500", price_trend["points"], price_trend["detail"])

    # 6. News tone from both sources
    titles = [n["title"] for n in (c.get("news") or [])] + [n["title"] for n in (external_news or [])]
    score_tone, pos, neg = tone(titles)
    pts = 1 if score_tone > 0.2 else -1 if score_tone < -0.2 else 0
    if pos + neg < 5:
        pts = 0
    add("News tone", pts, f"{pos} positive and {neg} negative words in {len(titles)} headlines")

    # 6b. What the company tells investors on its own investor website.
    inv = c.get("investor") or {}
    inv_tone = None
    if inv.get("text"):
        inv_tone = tone([inv["text"]])[0]
        pts = 1 if inv_tone > 0.25 else -1 if inv_tone < -0.25 else 0
        add(
            "Company investor page", pts,
            f"tone {inv_tone:+.2f} on {inv.get('url', 'the investor page')}",
        )

    # 6c. The investor decks, slides and shareholder material. These hold the
    # company's own plan and targets, so this row is scored. It is a claim by
    # the company, not a fact, and the page says so.
    mats = c.get("materials") or {}
    outlook = mats.get("outlook") or []
    outlook_tone = None
    if outlook:
        outlook_tone = tone(outlook)[0]
        pts = 1 if outlook_tone > 0.15 else -1 if outlook_tone < -0.15 else 0
        kinds = ", ".join(sorted({(d.get("kind") or "deck") for d in mats.get("documents") or []}))
        add(
            "Company outlook (investor decks)", pts,
            f"{len(outlook)} outlook statements in the {kinds or 'investor material'}, "
            f"tone {outlook_tone:+.2f}",
        )
    else:
        add(
            "Company outlook (investor decks)", 0,
            "No investor presentation or shareholder material could be read",
        )

    total = sum(f["Points"] for f in factors)
    up = sum(1 for f in factors if f["Points"] > 0)
    down = sum(1 for f in factors if f["Points"] < 0)

    # A stable, large company is protected from a weak short case. Revenue and
    # the share price must both fall before that guard lifts. Nike shows why:
    # a mega-cap can lose most of its value when the brand loses ground.
    decline = R.decline_score(biz, price_trend)
    health = {
        "business": biz["label"],
        "stock": price_trend["label"],
        "decline": decline,
        "note": "",
    }
    if decline <= R.SEVERE_DECLINE:
        health["note"] = (
            "Revenue and the share price are both falling hard. Big does not mean "
            "safe: Nike is one of the largest companies in the world and the stock "
            "still fell."
        )
        if sv["class"] == "Stable" and sv["size"] in ("Mega", "Large"):
            health["note"] += " The stable-company guard does not apply here."
    elif biz["points"] >= 0 and price_trend["points"] >= 0:
        health["note"] = (
            "The business keeps selling more and the stock keeps up with the market. "
            "That is the Coca-Cola pattern: a steady brand can earn a long call even "
            "when it is huge."
        )
    else:
        health["note"] = (
            "Size alone is not a reason to go long. The score card checks whether the "
            "company sells more each year and whether the stock beats the market. A "
            "big brand that loses ground can still fall."
        )

    # Every stock gets a call. rules.py holds the thresholds, so the backtest
    # and this page can never disagree. A short needs -2 or less. A stable,
    # large company needs -4 or less, unless the business is clearly declining.
    _name = (c.get("name") or "")
    _sector_name = sv.get("sector") or c.get("sector") or ""
    _kind = (c.get("kind") or "stock").strip().lower() or "stock"
    _lev = leverage
    _nd = None
    _dt = None
    try:
        if debt is not None and np.isfinite(debt):
            _nd = float(debt) - (float(cash) if cash is not None and np.isfinite(cash) else 0.0)
        if _nd is not None and revenue and np.isfinite(revenue) and revenue > 0:
            _dt = _nd / float(revenue)
    except (TypeError, ValueError):
        _nd = _dt = None
    # Market (macro) check. The overall market sets the weather: in a good
    # market no new short is made; in a bad market a weak long can flip to a
    # short trade. It uses only the S&P 500 numbers in ctx (now).
    _ctx = ctx if ctx is not None else {}
    _market = R.market_regime2(_ctx.get("sp_bp_gap"), _ctx.get("sp500_1y"), _ctx.get("sp500_2y"),
                               breadth=_ctx.get("breadth"))
    call = R.decide_stance(total, sv["class"], sv["size"], decline,
                           kind=_kind, ticker=c.get("ticker", ""),
                           name=_name, sector=_sector_name,
                           leverage=_lev, net_debt=_nd, ebitda=ebitda,
                           debt_to_revenue=_dt, market=_market)
    # Long-only view: a weak rules call is shown as "Avoid", never a short.
    stance = "Avoid" if call["stance"] == "Short" else call["stance"]
    horizon = R.horizon_view(
        stance, _kind, c.get("ticker", ""), _name, _sector_name, sv["size"],
        leverage=_lev, net_debt=_nd, ebitda=ebitda, debt_to_revenue=_dt)
    gate, tiebreak = call["gate"], call["tiebreak"]
    why = R.why_call(stance, total, gate=gate, tiebreak=tiebreak,
                     horizon=horizon, factors=factors, market=_market)

    balance_text = (
        f"{up} checks point up, {down} point down, {len(factors) - up - down} are neutral."
    )
    # Without a DCF the biggest check is missing, so the call is weaker.
    strength = abs(total)
    confidence = "low" if (strength <= 1 or d is None) else "high" if strength >= 4 else "medium"

    upside, downside, risks, fail, succeed = [], [], [], [], []

    if d is not None:
        gap = d["value_per_share"] / price - 1
        (upside if gap > 0 else downside).append(
            f"DCF value {d['value_per_share']:,.2f} {cur} ({gap:+.0%} against the price)"
        )
    if target:
        gap = target / price - 1
        (upside if gap > 0 else downside).append(
            f"Analyst mean target {target:,.2f} {cur} ({gap:+.0%})"
        )
    if med is not None and pe and np.isfinite(pe):
        peer_pe = med.get("P/E", np.nan)
        if np.isfinite(peer_pe):
            if pe > peer_pe * 1.15:
                downside.append(f"P/E {pe:.1f}x is above the peer median {peer_pe:.1f}x")
            elif pe < peer_pe * 0.9:
                upside.append(f"P/E {pe:.1f}x is below the peer median {peer_pe:.1f}x")
    if growth is not None:
        (upside if growth > 0 else downside).append(f"Revenue growth {growth:+.1%} against last year")
    if leverage is not None and leverage > 3:
        downside.append(f"Net debt is {leverage:.1f} times EBITDA")
    if mature:
        downside.append("The business grows slowly and already turns most revenue into cash")
    if hist is not None and len(hist) > 200:
        sma50 = hist.rolling(50).mean().iloc[-1]
        sma200 = hist.rolling(200).mean().iloc[-1]
        if price > sma200 and sma50 > sma200:
            upside.append("Price is above the 200-day average and the 50-day is above the 200-day")
        elif price < sma200:
            downside.append("Price is below the 200-day average")
    if rel_1y is not None:
        (upside if rel_1y > 0 else downside).append(
            f"One-year return is {rel_1y:+.0%} against the S&P 500"
        )
    if margin_change is not None:
        (upside if margin_change > 0 else downside).append(
            f"Free cash flow margin moved {margin_change * 100:+.1f} points over the years shown"
        )

    beta = c.get("beta")
    if beta:
        if beta > 1.3:
            risks.append(f"Beta {beta:.2f}: the stock moves more than the market")
        else:
            risks.append(f"Beta {beta:.2f}: price swings are near the market")
    if d is not None:
        risks.append(f"Terminal value is {d['tv_share_of_ev']:.0%} of enterprise value")
    if d is None:
        risks.append(f"No DCF: {a.get('note', '')[:110]}")
    if c.get("earnings", {}).get("date"):
        succeed.append(f"The next earnings report is due {c['earnings']['date']}")
    neg_flags = [w for w in ("lawsuit", "probe", "antitrust", "recall", "downgrade") if
                 any(w in n.lower() for n in titles)]
    if neg_flags:
        risks.append("Headlines mention: " + ", ".join(sorted(set(neg_flags))))
    if not c.get("wiki"):
        risks.append("No second source found for the company description (thin data)")

    # Market and rate sensitivity
    macro = []
    ctx = ctx if ctx else market_context()
    macro.append(_market["detail"])
    _b = _market.get("breadth") or {}
    if _b.get("label_detail"):
        macro.append(_b["label_detail"])
    if np.isfinite(ctx.get("ten_year", np.nan)):
        macro.append(f"10-year Treasury yield now {ctx['ten_year']:.2%}")
    if np.isfinite(ctx.get("sp500_1y", np.nan)):
        macro.append(f"S&P 500 returned {ctx['sp500_1y']:+.1%} over 12 months")
        if hist is not None and len(hist) > 2:
            stock_1y = hist.iloc[-1] / hist.iloc[max(len(hist) - 252, 0)] - 1
            macro.append(f"{c['ticker']} returned {stock_1y:+.1%} over the same window")

    sens = a.get("sens")
    if sens is not None and len(sens.index) >= 3:
        base = d["value_per_share"] if d is not None else np.nan
        value_up = sens.iloc[len(sens) // 2 + 1, len(sens.columns) // 2]
        value_down = sens.iloc[len(sens) // 2 - 1, len(sens.columns) // 2]
        if np.isfinite(base) and np.isfinite(value_up) and np.isfinite(value_down):
            fail.append(
                f"If rates rise 1 point, the model value falls to {value_up:,.2f} "
                f"({value_up / base - 1:+.0%})"
            )
            succeed.append(
                f"If rates fall 1 point, the model value rises to {value_down:,.2f} "
                f"({value_down / base - 1:+.0%})"
            )

    implied = a.get("implied")
    if implied is not None and implied.notna().any():
        fail.append(
            f"If peers re-rate to their own median, the implied price is "
            f"{implied.min():,.2f} to {implied.max():,.2f} {cur}"
        )
    if growth is not None and growth > 0:
        fail.append(
            f"If revenue growth slows from {growth:+.1%} to 0%, the forecast cash flow "
            "and the model value fall"
        )
    elif growth is not None:
        fail.append("Revenue is already falling, so the growth path needs a turnaround")
    if an.get("rating") in ("buy", "strong_buy"):
        succeed.append(f"Analysts rate the stock {an['rating']}")
    if total >= 2:
        succeed.append("Most checked factors point up (see the score table)")
    elif total <= -2:
        fail.append("Most checked factors point down (see the score table)")

    all_news = (c.get("news") or []) + [
        {"title": n["title"], "publisher": n.get("publisher", "Google News"),
         "date": n.get("date", "")[:10], "url": n.get("url", "")}
        for n in (external_news or [])
    ]

    value = _value_summary(c, a, med)
    investor = {
        "url": inv.get("url", ""),
        "title": inv.get("title", ""),
        "text": inv.get("text", ""),
        "paragraphs": inv.get("paragraphs", []),
        "scored": bool(inv.get("text")),
    }
    materials = {
        "read": bool(mats.get("read")),
        "outlook": outlook[:5],
        "tone": outlook_tone,
        "documents": [
            {"title": d.get("title", ""), "url": d.get("url", ""), "kind": d.get("kind", "")}
            for d in (mats.get("documents") or [])
        ],
        "links": mats.get("links") or [],
        "scored": bool(outlook),
    }
    business = {
        "sector": sv["sector"],
        "industry": c.get("industry", ""),
        "demand": sv["class"],
        "reason": sv["reason"],
        "summary": (c.get("summary") or "").strip(),
        "growth": growth,
        "implied_growth": value["implied_growth"],
        "trend": biz["label"],
        "stock_trend": price_trend["label"],
        "revenue_history": [float(x) for x in rev_hist if x is not None and np.isfinite(x)],
    }

    return {
        "value": value,
        "kind": _kind,
        "is_etf": R.is_etf(_kind, c.get("ticker", ""), _name),
        "sector": sv,
        "business": business,
        "health": health,
        "investor": investor,
        "materials": materials,
        "gate": gate,
        "overruled": call["overruled"],
        "horizon": horizon,
        "why": why,
        "why_summary": why["summary"],
        "long_term_note": (horizon.get("hold", "") + " " + horizon.get("reason", "")).strip(),
        "stance": stance,
        "score": total,
        "confidence": confidence,
        "balance": balance_text,
        "tiebreak": tiebreak,
        "factors": factors,
        "upside": upside,
        "downside": downside,
        "risks": risks,
        "fail": fail,
        "succeed": succeed,
        "macro": macro,
        "market": _market, "market_regime": _market["regime"],
        "market_breadth": _market.get("breadth"),
        # The overall market is now part of the decision, on purpose. The
        # score card sets the base call; the market check can turn a short
        # into a long in a good market, or a weak long into a short trade in
        # a bad market. Macro and sector headlines stay context only.
        "macro_scored": True,
        "macro_note": (
            "The overall market is checked first, every time. In a good market "
            "(S&P 500 above its 200-day average and up over one and two years) "
            "longs come first. In a bad market a weak long with a score of -1 or "
            "less can become an avoid call. ETFs and the big 10 banks stay long "
            "in every market. Macro and sector headlines above are still context "
            "only."
        ),
        "news": all_news[:8],
        "tone": score_tone,
        "note": (
            "A rules-based summary of the numbers and headlines on this page. "
            "The call does not treat size as safety: it checks whether the "
            "business and the stock are growing or fading. It is not advice and "
            "it cannot see private or future information."
        ),
    }
