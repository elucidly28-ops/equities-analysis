"""Congress stock trades (STOCK Act reports) and government contracts.

Two public, free sources, no key needed:

- Congress trades: CapitolStockWatch open CSV (parsed from the official
  House Clerk and Senate eFD filings), with a Hugging Face mirror as a
  fallback. Each row is one reported buy or sell: who, which ticker,
  buy or sell, the dollar range the law asks for, the trade date and the
  filing date. Amounts are ranges on purpose (for example
  "$1,001 - $15,000"), never exact amounts, and a trade can be reported
  up to 45 days late. So this module uses the middle of each range only
  to compare buys with sells. It never claims to know an exact holding.

- Government contracts: the USAspending.gov API (the official US
  government spending site). It searches federal contract awards by the
  company name. Award amounts are the money promised on the contract,
  not cash already paid.

This is context only. It does not change the score or the Long/Short
call. It only answers: do members of Congress trade the same way as our
call (that is the agreement, or "confluence", the user asked for), and
does the company win government contracts?

Nothing here is a claim about why anyone traded. A filing only proves
that a trade was reported.
"""

from __future__ import annotations

import csv
import io
import re
import time
from collections import Counter, defaultdict
from datetime import date, timedelta

import requests

CAPITOL_URL = "https://capitolstockwatch.com/data/open-data/congress_trades_latest.csv"
HF_URL = "https://huggingface.co/datasets/eunhoon/us-congress-stock-trades/resolve/main/congress-trades-90d.csv"
USA_URL = "https://api.usaspending.gov/api/v2/search/spending_by_award/"

HEADERS = {"User-Agent": "Mozilla/5.0 EquityResearchTerminal/1.0 research"}

# Names the reader asked about by name. They get their own line when they
# traded the stock. Every other member is still counted in the totals.
NOTABLE_NAMES = ("pelosi", "khanna")

SUFFIX_WORDS = {"inc", "corp", "corporation", "llc", "ltd", "co", "company",
                "the", "plc", "holdings", "group"}


# ---------- small helpers ----------------------------------------------------


def _num(value) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(str(value).replace("$", "").replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _parse_day(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def match_ticker(row_ticker, ticker) -> bool:
    """True when a filing ticker is the stock we want (BRK/B = BRK-B)."""
    def norm(x):
        return re.sub(r"[^A-Z0-9]", "", str(x or "").upper())
    return bool(norm(ticker)) and norm(row_ticker) == norm(ticker)


def _range_mid(row) -> float | None:
    lo, hi = _num(row.get("amount_min_usd")), _num(row.get("amount_max_usd"))
    if lo is not None and hi is not None:
        return (lo + hi) / 2
    mid = _num(row.get("amountMid") or row.get("amount_mid"))
    if mid is not None:
        return mid
    text = str(row.get("amount_range") or row.get("amountRange") or "")
    nums = [n for n in (_num(p) for p in text.replace("$", "").split("-")) if n]
    if len(nums) >= 2:
        return (nums[0] + nums[1]) / 2
    return nums[0] if nums else None


def clean_trade(row: dict) -> dict | None:
    """Turn one CSV row (either source) into one clean trade, or None.

    Returns: person, chamber, side (buy/sell), ticker, amount_range,
    amount_mid, trade_date, filed_date, kind (stock/option/other), url.
    """
    ticker = str(row.get("ticker") or "").strip().upper()
    if not ticker:
        return None
    raw_type = str(row.get("transaction_type") or row.get("side") or "").strip().lower()
    if raw_type.startswith("purchase") or raw_type == "buy":
        side = "buy"
    elif raw_type.startswith("sale") or raw_type == "sell":
        side = "sell"
    else:
        # "Stock", "Exchange", "Other" and friends do not say buy or sell.
        return None
    kind_text = str(row.get("security_type") or "").lower()
    if "option" in kind_text or "call" in kind_text or "put" in kind_text:
        kind = "option"
    elif kind_text in ("stock", "common stock", "") or "stock" in kind_text:
        kind = "stock" if kind_text == "stock" or "common" in kind_text or not kind_text else "other"
    else:
        kind = "other"
    # The Hugging Face file has no security_type; its rows are shares and
    # options mixed by ticker, so call them stock unless marked otherwise.
    if "security_type" not in row and not kind_text:
        kind = "stock"
    return {
        "person": str(row.get("filer_name") or row.get("person") or "").strip(),
        "chamber": str(row.get("chamber") or "").strip().lower(),
        "side": side,
        "ticker": ticker,
        "amount_range": str(row.get("amount_range") or row.get("amountRange") or "").strip(),
        "amount_mid": _range_mid(row),
        "trade_date": _parse_day(row.get("transaction_date") or row.get("transactionDate")),
        "filed_date": _parse_day(row.get("filing_date") or row.get("disclosureDate")),
        "kind": kind,
        "url": str(row.get("filing_url") or row.get("link") or "").strip(),
    }


# ---------- Congress trades --------------------------------------------------


def trades_for_ticker(rows, ticker, as_of=None, days=None) -> list:
    """Clean trades for one ticker, newest first. ``days`` limits the age."""
    limit_date = None
    if as_of is not None and days:
        limit_date = as_of - timedelta(days=days)
    out = []
    for row in rows or []:
        t = clean_trade(row) if isinstance(row, dict) else row
        if not t or not match_ticker(t.get("ticker"), ticker):
            continue
        if as_of is not None and t.get("trade_date") and t["trade_date"] > as_of:
            continue
        if limit_date is not None and t.get("trade_date") and t["trade_date"] < limit_date:
            continue
        out.append(t)
    out.sort(key=lambda t: t.get("trade_date") or date.min, reverse=True)
    return out


def _net(trades) -> float:
    total = 0.0
    for t in trades:
        mid = t.get("amount_mid") or 0.0
        total += mid if t["side"] == "buy" else -mid
    return total


def _side_total(trades, side: str) -> float:
    """Money total (range middles) on one side: buys only, or sells only."""
    return sum((t.get("amount_mid") or 0.0) for t in trades if t.get("side") == side)


def _money_side_line(n_buys: int, n_sells: int, buy_mid: float, sell_mid: float) -> str:
    """One clear line: how many buys and sells, how much money, which side is more.

    Counts and money can point different ways (one big buy, many small sells),
    so the lead word follows the money when the money is not equal, and says
    so. When the money is equal, the lead follows the count.
    """
    if n_buys == 0 and n_sells == 0:
        return "No share buys or sells in the last 90 days."
    if buy_mid > sell_mid:
        lead = "More buys than sells, by money."
    elif sell_mid > buy_mid:
        lead = "More sells than buys, by money."
    elif n_buys > n_sells:
        lead = "More buys than sells, by count (money is about equal)."
    elif n_sells > n_buys:
        lead = "More sells than buys, by count (money is about equal)."
    else:
        lead = "About the same buys and sells."
    return (
        f"{lead} In the last 90 days: {n_buys} buys ({buy_mid:,.0f} USD) and "
        f"{n_sells} sells ({sell_mid:,.0f} USD), by range middles."
    )


def summarize(rows, ticker, stance, as_of=None, window_days: int = 90) -> dict:
    """Trades for one ticker plus the agreement with our Long/Short call.

    Net money uses range middles. Options are counted apart from shares,
    because an option trade is not the same size as a share trade.
    """
    as_of = as_of or date.today()
    all_trades = trades_for_ticker(rows, ticker, as_of=as_of)
    share_trades = [t for t in all_trades if t["kind"] == "stock"]
    option_trades = [t for t in all_trades if t["kind"] != "stock"]
    recent = trades_for_ticker(rows, ticker, as_of=as_of, days=window_days)
    recent_shares = [t for t in recent if t["kind"] == "stock"]

    buys = [t for t in recent_shares if t["side"] == "buy"]
    sells = [t for t in recent_shares if t["side"] == "sell"]
    buy_mid_90 = _side_total(recent_shares, "buy")
    sell_mid_90 = _side_total(recent_shares, "sell")
    net_90 = _net(recent_shares)
    side_line = _money_side_line(len(buys), len(sells), buy_mid_90, sell_mid_90)
    members = sorted({t["person"] for t in recent_shares if t.get("person")})
    notable = {}
    for name in NOTABLE_NAMES:
        mine = [t for t in recent_shares if name in (t.get("person") or "").lower()]
        if mine:
            _nb = sum(1 for t in mine if t["side"] == "buy")
            _ns = sum(1 for t in mine if t["side"] == "sell")
            notable[name.title()] = {
                "buys": _nb,
                "sells": _ns,
                "buy_mid": _side_total(mine, "buy"),
                "sell_mid": _side_total(mine, "sell"),
                "net_mid": _net(mine),
                "side_line": _money_side_line(_nb, _ns, _side_total(mine, "buy"), _side_total(mine, "sell")),
            }

    if not recent_shares:
        verdict, agrees = (
            "No Congress trades in this stock in the last 90 days. No signal either way.",
            None,
        )
    elif stance == "Long":
        if net_90 > 0 and len(buys) > len(sells):
            verdict = (
                f"Agrees with Long. Congress net bought this stock in the last 90 days "
                f"({len(buys)} buys, {len(sells)} sells)."
            )
            agrees = True
        elif net_90 < 0 and len(sells) > len(buys):
            verdict = (
                f"Goes against Long. Congress net sold this stock in the last 90 days "
                f"({len(buys)} buys, {len(sells)} sells)."
            )
            agrees = False
        else:
            verdict = "Mixed. Congress bought and sold about the same in the last 90 days."
            agrees = None
    else:  # Short
        if net_90 < 0 and len(sells) > len(buys):
            verdict = (
                f"Agrees with Short. Congress net sold this stock in the last 90 days "
                f"({len(sells)} sells, {len(buys)} buys)."
            )
            agrees = True
        elif net_90 > 0 and len(buys) > len(sells):
            verdict = (
                f"Goes against Short. Congress net bought this stock in the last 90 days "
                f"({len(buys)} buys, {len(sells)} sells). Be careful: they may know "
                f"nothing we do not, and big companies usually recover over time."
            )
            agrees = False
        else:
            verdict = "Mixed. Congress bought and sold about the same in the last 90 days."
            agrees = None

    verdict = verdict + " " + side_line
    return {
        "ticker": str(ticker or "").upper(),
        "stance": stance,
        "verdict": verdict,
        "agrees": agrees,
        "window_days": window_days,
        "buys_90d": len(buys),
        "sells_90d": len(sells),
        "buy_mid_90d": buy_mid_90,
        "sell_mid_90d": sell_mid_90,
        "net_mid_90d": net_90,
        "side_line": side_line,
        "members_90d": members,
        "members_count": len(members),
        "options_90d": len([t for t in recent if t["kind"] != "stock"]),
        "all_buys": len([t for t in share_trades if t["side"] == "buy"]),
        "all_sells": len([t for t in share_trades if t["side"] == "sell"]),
        "all_buy_mid": _side_total(share_trades, "buy"),
        "all_sell_mid": _side_total(share_trades, "sell"),
        "net_mid_all": _net(share_trades),
        "notable": notable,
        "last_trade_date": (all_trades[0]["trade_date"].isoformat()
                            if all_trades and all_trades[0].get("trade_date") else None),
        "trades": share_trades[:50],
        "option_trades": option_trades[:20],
        "source_url": CAPITOL_URL,
    }


def fetch_congress_rows(timeout: int = 30) -> list:
    """All recent Congress trades from the public CSV feed (mirrors the
    House Clerk and Senate filings). Falls back to the mirror file."""
    for url in (CAPITOL_URL, HF_URL):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=timeout)
            resp.raise_for_status()
            text = resp.text
            if "<html" in text[:200].lower():
                continue
            rows = list(csv.DictReader(io.StringIO(text)))
            if rows:
                return rows
        except Exception:
            continue
    return []


# ---------- government contracts ----------------------------------------------


def _core_tokens(name) -> list:
    words = re.findall(r"[a-z0-9]+", str(name or "").lower())
    return [w for w in words if w not in SUFFIX_WORDS]


def _name_score(company_name, recipient_name) -> float:
    a, b = set(_core_tokens(company_name)), set(_core_tokens(recipient_name))
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def aggregate_contracts(results, company_name, revenue=None, years: int = 3) -> dict:
    """Keep only the best-matching recipient, then add up its awards.

    The search is fuzzy ("Apple" also finds apple farms), so awards are
    grouped by recipient and only the group whose name matches the
    company best is kept. Ties go to the largest total.
    """
    groups: dict[str, list] = defaultdict(list)
    for r in results or []:
        key = str(r.get("Recipient Name") or "").strip()
        if key:
            groups[key].append(r)
    if not groups:
        return {"ok": False, "company": company_name, "awards": [],
                "total": 0.0, "count": 0, "recipient": "", "agencies": [],
                "revenue_share": None, "years": years}

    def rank(item):
        name, rows = item
        total = sum(_num(r.get("Award Amount")) or 0.0 for r in rows)
        return (_name_score(company_name, name) >= 0.5, _name_score(company_name, name), total)

    best_name, best_rows = max(groups.items(), key=rank)
    awards = []
    for r in best_rows:
        awards.append({
            "award_id": str(r.get("Award ID") or ""),
            "amount": _num(r.get("Award Amount")) or 0.0,
            "start_date": str(r.get("Start Date") or ""),
            "agency": str(r.get("Awarding Agency") or ""),
            "description": str(r.get("Description") or "")[:160],
        })
    awards.sort(key=lambda a: -a["amount"])
    total = sum(a["amount"] for a in awards)
    agencies = Counter(a["agency"] for a in awards if a["agency"]).most_common(5)
    share = (total / revenue) if revenue and revenue > 0 else None
    return {
        "ok": True,
        "company": company_name,
        "recipient": best_name,
        "match_score": round(_name_score(company_name, best_name), 2),
        "awards": awards,
        "total": total,
        "count": len(awards),
        "agencies": agencies,
        "revenue_share": share,
        "years": years,
    }


def contracts_for_company(company_name, revenue=None, years: int = 3, limit: int = 100) -> dict:
    """Largest federal contract awards for a company name (USAspending).

    Returns an ``ok: False`` dict when the site cannot be reached, so the
    page can say the contracts check is unavailable instead of failing.
    """
    name = str(company_name or "").strip()
    if not name:
        return {"ok": False, "company": name, "awards": [], "total": 0.0,
                "count": 0, "recipient": "", "agencies": [],
                "revenue_share": None, "years": years, "error": "no company name"}
    end = date.today()
    start = end - timedelta(days=365 * years - 1)
    body = {
        "filters": {
            "recipient_search_text": [name],
            "award_type_codes": ["A", "B", "C", "D"],
            "time_period": [{"start_date": start.isoformat(), "end_date": end.isoformat()}],
        },
        "fields": ["Award ID", "Recipient Name", "Award Amount", "Start Date",
                   "Awarding Agency", "Description"],
        "limit": limit, "page": 1, "sort": "Award Amount", "order": "desc",
    }
    try:
        resp = requests.post(USA_URL, json=body, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        results = (resp.json() or {}).get("results") or []
    except Exception as exc:  # network, timeout, bad answer: say so, do not crash
        return {"ok": False, "company": name, "awards": [], "total": 0.0,
                "count": 0, "recipient": "", "agencies": [],
                "revenue_share": None, "years": years,
                "error": f"contracts site not reached ({type(exc).__name__})"}
    out = aggregate_contracts(results, name, revenue=revenue, years=years)
    # The site answered (200). Zero awards is a real answer, not an error:
    # some listed companies win nothing above the search threshold, or win
    # through subsidiaries with other names. Keep ok=True so the page says
    # "no awards found" instead of "not available".
    out["ok"] = True
    out["fetched"] = len(results)
    return out
