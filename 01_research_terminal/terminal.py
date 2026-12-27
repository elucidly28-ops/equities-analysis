"""Project 1: Equity Research Terminal.

Usage:
    python terminal.py AAPL --peers MSFT,GOOGL,AMZN
    python terminal.py --offline
"""

from __future__ import annotations

import argparse
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from valuation import (  # noqa: E402
    capm,
    comps_table,
    dcf,
    implied_price_from_comps,
    key_ratios,
    project_fcf,
    sensitivity,
    wacc,
)

# Market inputs. Update RF from FRED DGS10 and note the date in the README.
RF = 0.043           # 10-year Treasury yield, 4.3% (placeholder, set 2026-12-13)
ERP = 0.050          # equity risk premium, an assumption (Damodaran data page)
G_TERM = 0.025       # terminal growth, keep below long-run nominal GDP growth
TAX = 0.21           # US federal statutory tax rate
COST_DEBT = 0.055    # pre-tax cost of debt, an assumption

DEFAULT_PEERS = "MSFT,GOOGL,AMZN,ORCL"

YAHOO_SEARCH = "https://query1.finance.yahoo.com/v1/finance/search"
YAHOO_RECO = "https://query1.finance.yahoo.com/v6/finance/recommendationsbysymbol/{sym}"
EXCHANGE_NAMES = {
    "NMS": "NASDAQ", "NGM": "NASDAQ", "NCM": "NASDAQ", "NAS": "NASDAQ",
    "NYQ": "NYSE", "NYS": "NYSE", "PCX": "NYSE Arca", "ASE": "NYSE American",
    "BTS": "BATS", "PNK": "OTC", "OQX": "OTC", "OQB": "OTC",
}

US_EXCHANGES = {
    "NASDAQ", "NasdaqGS", "NasdaqCM", "NasdaqGM", "NYSE", "NYSEArca", "American", "NYSE MKT",
}


def _get_json(url, params=None, headers=None):
    """Small GET helper. Yahoo needs a browser-like User-Agent."""
    import requests

    h = {"User-Agent": "Mozilla/5.0"}
    h.update(headers or {})
    r = requests.get(url, params=params, headers=h, timeout=10)
    r.raise_for_status()
    return r.json()


WIKI_UA = {"User-Agent": "EquityResearchTerminal/1.0 (local educational app)"}
STOP_WORDS = {
    "this", "that", "with", "from", "have", "were", "they", "their", "which", "also",
    "company", "companies", "business", "through",     "including", "into",
    "over", "such", "more", "than", "other", "world", "global", "based", "inc",
}


def wiki_summary(company_name: str) -> str:
    """Second source for the description: the Wikipedia intro. Empty if not found."""
    base = company_name.strip()
    suffixes = (" Inc.", " Inc", " Corporation", " Corp.", " Corp", " Ltd.", " Ltd",
                " Holdings", " Holding", " Company", " Co.", " PLC", " plc")
    titles = [base, base.rstrip(".")]
    for s in suffixes:
        if base.endswith(s):
            titles.append(base[: -len(s)].strip())
    seen = set()
    for title in titles:
        if not title or title in seen:
            continue
        seen.add(title)
        try:
            data = _get_json(
                "https://en.wikipedia.org/api/rest_v1/page/summary/" + title.replace(" ", "_"),
                headers=WIKI_UA,
            )
            extract = (data.get("extract") or "").strip()
            if extract and data.get("type") == "standard":
                return extract
        except Exception:
            continue
    return ""


# ---------- investor relations page ---------------------------------------

IR_PATHS = (
    "/investor-relations",
    "/investors",
    "/investor",
    "/en/investors",
    "/about/investors",
    "/investor-relations/default.aspx",
)


def ir_links(website: str) -> list[str]:
    """Possible investor relations addresses for a company website.

    Many companies put the investor pages on their own subdomain
    (investor.apple.com, ir.example.com), so those come first.
    """
    from urllib.parse import urlparse

    site = (website or "").strip()
    if not site.startswith(("http://", "https://")):
        return []
    base = site.rstrip("/")
    host = urlparse(base).netloc
    bare = host[4:] if host.startswith("www.") else host
    scheme = "https://"
    out = []
    if bare:
        for sub in ("investor", "ir", "investors"):
            out.append(f"{scheme}{sub}.{bare}")
    for path in IR_PATHS:
        out.append(base + path)
    return list(dict.fromkeys(out))


def html_text(html: str, limit: int = 4000) -> str:
    """Readable text from a web page. Scripts, styles and tags are removed."""
    import html as html_mod
    import re

    text = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", html or "")
    text = re.sub(r"(?is)<br\s*/?>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html_mod.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


IR_BORING = (
    "forward-looking statements", "p.o. box", "privacy policy", "cookie",
    "terms and conditions", "all rights reserved", "stock transfer",
    "computershare", "transfer agent", "annual meeting", "proxy",
    '="', "aria-", "target=", "href=",  # broken tags: attribute text, not content
)
IR_WORDS = (
    "growth", "grow", "invest", "revenue", "profit", "shareholder", "dividend",
    "strategy", "strategic", "business", "brand", "market", "customer",
    "return", "expansion", "margin", "cash flow", "earnings",
)


def page_summary(html: str) -> str:
    """The page's own one-line description (og:description or meta description)."""
    import re

    for pattern in (
        r'<meta[^>]+property=["\']og:description["\'][^>]*content=["\']([^"\']+)',
        r'<meta[^>]+name=["\']description["\'][^>]*content=["\']([^"\']+)',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]*name=["\']description["\']',
    ):
        m = re.search(pattern, html or "", re.I)
        if m:
            text = html_text(m.group(1), 600)
            if len(text) >= 80 and _has_sentence(text):
                return text
    return ""


def _has_sentence(text: str) -> bool:
    """True when the text holds a real sentence, not a list of menu links."""
    import re

    return bool(re.search(r"[A-Za-z][^.!?]{25,}[.!?]", text or ""))


def useful_paragraphs(paragraphs: list[str], limit: int = 3) -> list[str]:
    """Drop legal boilerplate and menu links. Keep talk about the business."""
    keep = []
    for para in paragraphs:
        low = para.lower()
        if any(bad in low for bad in IR_BORING):
            continue
        if not _has_sentence(para):
            continue
        # A real paragraph talks about the business. Menu lists do not.
        if not any(word in low for word in IR_WORDS):
            continue
        keep.append(para)
    ranked = sorted(
        keep,
        key=lambda p: -sum(1 for w in IR_WORDS if w in p.lower()),
    )
    # Keep the best ones, but in the order the company wrote them.
    best = set(ranked[:limit])
    return [p for p in keep if p in best][:limit]


def investor_page(website: str, timeout: int = 8) -> dict:
    """Text from the company's own investor relations page.

    Returns {} when the page cannot be read. The page is used as one more
    source, next to Yahoo and Wikipedia.
    """
    import re

    import requests

    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; EquityResearchTerminal/1.0)",
        "Accept-Language": "en-US,en;q=0.9",
    }
    for url in ir_links(website):
        try:
            r = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
            if r.status_code != 200 or not r.text:
                continue
            page = r.text
            paragraphs = []
            for raw in re.findall(r"(?is)<p[^>]*>(.*?)</p>", page):
                clean = html_text(raw, limit=600)
                if 80 <= len(clean) <= 600 and clean not in paragraphs:
                    paragraphs.append(clean)
                if len(paragraphs) >= 4:
                    break
            paragraphs = useful_paragraphs(paragraphs)
            if not paragraphs:
                summary = page_summary(page)
                if summary:
                    paragraphs = [summary]
            text = " ".join(paragraphs)
            if len(text) < 80:
                continue
            title = ""
            m = re.search(r"(?is)<title[^>]*>(.*?)</title>", page)
            if m:
                title = html_text(m.group(1), 120)
            return {
                "url": r.url or url,
                "title": title,
                "text": text[:1600],
                "paragraphs": paragraphs[:3],
            }
        except Exception:
            continue
    return {}


# ---------- investor presentations and shareholder material ---------------
# Companies put their plans, targets and outlook on investor slides, prepared
# remarks and shareholder letters. The page reads the newest ones and pulls out
# the outlook sentences, so the call uses the company's own plans as well as the
# numbers.

MATERIALS_PATHS = (
    "/investors/events-and-presentations",
    "/investors/news-events/events-presentations",
    "/investor-relations/events-and-presentations",
    "/investors/financials/quarterly-results",
    "/investors/earnings",
    "/investors/reports",
    "/investors/financial-information",
    "/investors/shareholder-information",
    "/investors/investor-resources",
)

DECK_GOOD = {
    "presentation": 4, "slides": 3, "deck": 3, "investor day": 4,
    "shareholder letter": 4, "shareholder": 2, "overview": 2,
    "prepared remarks": 3, "remarks": 2, "management": 1, "prepared": 1,
    "annual report": 2, "earnings": 1, "strategy": 2, "outlook": 2,
}
DECK_BAD = ("10-k", "10-q", "form-4", "form_4", "form 4", "proxy", "transcript",
            "dividend", "tax", "w-9")

OUTLOOK_WORDS = (
    "expect", "outlook", "guidance", "forecast", "plan", "target", "aim",
    "strategy", "strategic", "will", "invest", "grow", "growth", "expand",
    "accelerate", "margin", "share", "launch", "2026", "2027", "2028",
)
OUTLOOK_BORING = (
    "forward-looking", "actual results could differ", "could cause",
    "risk factors", "all rights reserved", "prepared management remarks",
    "updated as of", "investor relations overview", "non-gaap",
    "outlook information provided", "not able to reconcile",
)


def _deck_kind(url: str) -> str:
    low = (url or "").lower()
    if "shareholder" in low and "letter" in low:
        return "Shareholder letter"
    if "annual" in low and "report" in low:
        return "Annual report"
    if "remark" in low:
        return "Management remarks"
    if "investor-day" in low or "investor day" in low:
        return "Investor day slides"
    if "presentation" in low or "slides" in low or "deck" in low:
        return "Presentation"
    if "earnings" in low:
        return "Earnings material"
    return "Investor document"


def _deck_score(url: str) -> int:
    low = (url or "").lower()
    if any(bad in low for bad in DECK_BAD):
        return -1
    score = 0
    for word, points in DECK_GOOD.items():
        if word in low:
            score += points
    # The newest quarter is the best guide to the current plan.
    if "q4" in low or "q3" in low:
        score += 1
    return score


def deck_links(html: str, base_url: str) -> list[dict]:
    """Presentation and shareholder links on one investor page, best first."""
    import re
    from urllib.parse import urljoin, urlparse

    out, seen = [], set()
    for href in re.findall(r'href=["\']([^"\']+)["\']', html or "", re.I):
        if ".pdf" not in href.lower():
            continue
        url = urljoin(base_url, href.strip())
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            continue
        url = url.split("#")[0]
        if url in seen:
            continue
        score = _deck_score(url)
        if score < 3:
            continue
        seen.add(url)
        name = parsed.path.rsplit("/", 1)[-1]
        out.append({"url": url, "title": name, "kind": _deck_kind(url), "score": score})
    out.sort(key=lambda x: -x["score"])
    return out


def pdf_text(data: bytes, max_pages: int = 40, limit: int = 40000) -> str:
    """Text from a PDF, page by page, with line breaks kept.

    Line breaks matter: a slide has one idea per line, so the outlook reader
    treats each line as a sentence. Empty when the file cannot be read.
    """
    try:
        from io import BytesIO

        from pypdf import PdfReader

        reader = PdfReader(BytesIO(data))
        lines = []
        for page in list(reader.pages)[:max_pages]:
            try:
                raw = page.extract_text() or ""
            except Exception:
                continue
            for line in raw.splitlines():
                clean = " ".join(line.split())
                if clean:
                    lines.append(clean)
        return "\n".join(lines)[:limit]
    except Exception:
        return ""


def outlook_points(text: str, limit: int = 6) -> list[str]:
    """The sentences where the company talks about its plans and outlook.

    A sentence with a number or a year ranks higher. Boilerplate is dropped.
    """
    import re

    # PDF text breaks a sentence across lines, so join lines until a full stop.
    lines = [" ".join(l.split()) for l in (text or "").splitlines() if l.strip()]
    blocks, buf = [], ""
    for line in lines:
        line = re.sub(r"^[\-\u2013\u2022*\u00b7]+\s*", "", line)
        buf = f"{buf} {line}".strip() if buf else line
        if re.search(r"[.!?]$", line) or len(buf) > 280:
            blocks.append(buf)
            buf = ""
    if buf:
        blocks.append(buf)

    # A block can still hold several sentences (a slide heading, then the text),
    # so split again. Filtering per sentence keeps the good ones.
    sentences = []
    for block in blocks:
        sentences.extend(
            part for part in re.split(r"(?<=[.!?])\s+(?=[A-Z(])", block) if part.strip()
        )

    ranked, seen = [], set()
    for order, sent in enumerate(sentences):
        s = re.sub(r"\s+", " ", sent).strip()
        low = s.lower()
        if not 35 <= len(s) <= 400 or s.isupper():
            continue
        if len([w for w in s.split() if len(w.strip(".,;:%$()")) > 2]) < 6:
            continue
        if any(bad in low for bad in OUTLOOK_BORING):
            continue
        hits = sum(1 for w in OUTLOOK_WORDS if w in low)
        if not hits:
            continue
        bonus = 2 if re.search(r"[0-9]+%|\$[0-9]|\b20[2-3][0-9]\b", s) else 0
        key = re.sub(r"[^a-z0-9]", "", low)[:120]
        if key in seen:
            continue
        seen.add(key)
        ranked.append((hits + bonus, -order, s))
    ranked.sort(key=lambda x: (-x[0], -x[1]))
    best = sorted(ranked[:limit], key=lambda x: -x[1])
    return [s for _, _, s in best]


def investor_materials(website: str, timeout: int = 10, max_docs: int = 2) -> dict:
    """Read the newest investor decks, slides and shareholder material.

    Returns {"links", "documents", "text", "outlook", "read"}. Empty lists when
    nothing can be read. Only pages on the company's own investor site are used.
    """
    import requests

    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; EquityResearchTerminal/1.0)",
        "Accept-Language": "en-US,en;q=0.9",
    }
    ir = ir_links(website)
    if not ir:
        return {"links": [], "documents": [], "text": "", "outlook": [], "read": False}

    bases = ir[:4]
    pages = list(bases)
    for base in bases[:2]:
        pages.extend(base.rstrip("/") + p for p in MATERIALS_PATHS)

    from concurrent.futures import ThreadPoolExecutor

    def get(url):
        try:
            return requests.get(url, headers=headers, timeout=(3, 5), allow_redirects=True)
        except requests.RequestException:
            return None

    urls = list(dict.fromkeys(pages))
    with ThreadPoolExecutor(max_workers=8) as pool:
        answers = list(pool.map(get, urls))

    found, seen = [], set()
    for url, r in zip(urls, answers):
        try:
            if r is None or r.status_code != 200 or not r.text:
                continue
            for link in deck_links(r.text, r.url or url):
                if link["url"] in seen:
                    continue
                seen.add(link["url"])
                found.append(link)
            if len(found) >= 8:
                break
        except Exception:
            continue
    found.sort(key=lambda x: -x["score"])

    documents = []
    for link in found:
        if len(documents) >= max_docs:
            break
        try:
            r = requests.get(link["url"], headers=headers, timeout=(3, 8))
            if r.status_code != 200 or "pdf" not in (r.headers.get("content-type") or "").lower():
                continue
            if len(r.content) > 15_000_000:
                continue
            text = pdf_text(r.content)
            if len(text) < 200:
                continue
            documents.append({
                "url": link["url"], "title": link["title"], "kind": link["kind"],
                "text": text,
            })
        except Exception:
            continue

    combined = "\n".join(d["text"] for d in documents)[:40000]
    return {
        "links": [{k: v for k, v in x.items() if k != "score"} for x in found[:6]],
        "documents": documents,
        "text": combined,
        "outlook": outlook_points(combined),
        "read": bool(combined),
    }


def shared_terms(a: str, b: str, limit: int = 6) -> list:
    """Words that appear in both descriptions, so the reader can see them agree."""
    def words(text):
        clean = "".join(ch.lower() if ch.isalnum() else " " for ch in (text or ""))
        return [w for w in clean.split() if len(w) >= 4 and w not in STOP_WORDS]

    wa, wb = words(a), words(b)
    set_b = set(wb)
    out = []
    for w in wa:
        if w in set_b and w not in out:
            out.append(w)
    return out[:limit]


def search_companies(query: str, limit: int = 6) -> list:
    """Search Yahoo by name or ticker. Returns companies, best match first."""
    q = (query or "").strip()
    if not q:
        return []
    data = _get_json(
        YAHOO_SEARCH,
        {"q": q, "quotesCount": limit * 2, "newsCount": 0, "listsCount": 0},
    )
    hits = []
    for item in data.get("quotes", []):
        qt = item.get("quoteType")
        if qt not in ("EQUITY", "ETF", "CRYPTOCURRENCY"):
            continue
        if qt == "ETF":
            kind = "etf"
        elif qt == "CRYPTOCURRENCY":
            kind = "crypto"
        else:
            kind = "stock"
        hits.append(
            {
                "symbol": item.get("symbol", ""),
                "name": item.get("shortname") or item.get("longname") or "",
                "exchange": item.get("exchDisp", ""),
                "kind": kind,
                "sector": item.get("sector", ""),
                "industry": item.get("industry", ""),
            }
        )
    # US listings first, then everything else. Stable, so score order is kept inside each group.
    hits.sort(key=lambda h: 0 if h["exchange"] in US_EXCHANGES else 1)
    return hits[:limit]


def resolve_ticker(query: str) -> dict:
    """Turn a name or a ticker into one company. Raises if nothing matches."""
    hits = search_companies(query)
    if hits:
        return hits[0]
    raise ValueError(f'No company or ticker matched "{query}". Try the full company name.')


def related_tickers(ticker: str, limit: int = 4) -> list:
    """Yahoo's related-symbol list, US listings first. Falls back to a bare list."""
    same = industry_peers(ticker, limit)
    if len(same) >= 2:
        return same
    t = ticker.upper()
    try:
        data = _get_json(YAHOO_RECO.format(sym=t))
        res = (data.get("finance") or {}).get("result") or []
        syms = [x.get("symbol", "") for x in (res[0].get("recommendedSymbols", []) if res else [])]
    except Exception:
        syms = []
    syms = [s for s in syms if s and s.upper() != t]
    syms.sort(key=lambda s: 0 if "." not in s else 1)  # skip foreign listings when possible
    return syms[:limit]


# ---------- 1. Data: live via yfinance, or synthetic for offline testing ---


def _first(df, *names):
    """First matching row label in a yfinance statement, or nan."""
    if df is None:
        return np.nan
    for n in names:
        try:
            if n in df.index:
                v = df.loc[n].iloc[0]
                if pd.notna(v):
                    return float(v)
        except Exception:
            continue
    return np.nan


def fmt_money(x, unit=""):
    """Short money label: 49,300,000,000 becomes '49.3 billion'."""
    if x is None or not np.isfinite(x):
        return "n/a"
    sign = "-" if x < 0 else ""
    x = abs(float(x))
    for cut, word in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million"), (1e3, "thousand")):
        if x >= cut:
            v = x / cut
            if v >= 100:
                text = f"{v:,.0f}"
            elif v >= 10:
                text = f"{v:,.1f}"
            else:
                text = f"{v:,.2f}"
            out = f"{sign}{text} {word}"
            return f"{out} {unit}".strip()
    return f"{sign}{x:,.0f} {unit}".strip()


def _history(df, *names, years=4):
    """Oldest-to-newest values for one row, up to `years` columns. NaN when missing."""
    if df is None or df.empty:
        return [np.nan] * years
    row = None
    for n in names:
        try:
            if n in df.index:
                row = df.loc[n]
                break
        except Exception:
            continue
    if row is None:
        return [np.nan] * years
    values = [float(v) if pd.notna(v) else np.nan for v in row.iloc[:years]]
    values = values[::-1]  # yfinance puts the newest column first
    return [np.nan] * (years - len(values)) + values


def _news(t):
    """Recent headlines with source, date and link. Used for the catalysts list."""
    out = []
    try:
        for item in (t.news or [])[:6]:
            content = item.get("content", item) if isinstance(item, dict) else {}
            if not isinstance(content, dict):
                continue
            title = content.get("title") or ""
            if not title:
                continue
            link = content.get("canonicalUrl") or {}
            provider = content.get("provider") or {}
            out.append(
                {
                    "title": title,
                    "publisher": provider.get("displayName", "") if isinstance(provider, dict) else "",
                    "url": link.get("url", "") if isinstance(link, dict) else "",
                    "date": (content.get("pubDate") or "")[:10],
                }
            )
    except Exception:
        pass
    return out


def _next_earnings(t):
    """Next earnings date and consensus estimates from Yahoo's calendar."""
    try:
        cal = t.calendar or {}
        dates = cal.get("Earnings Date") or []
        when = dates[0].isoformat() if dates else ""
        return {
            "date": when,
            "eps_avg": _f(cal.get("Earnings Average")),
            "revenue_avg": _f(cal.get("Revenue Average")),
        }
    except Exception:
        return {"date": "", "eps_avg": None, "revenue_avg": None}


def _f(x):
    """Float or None. NaN, inf, None and odd strings become None."""
    try:
        value = float(x)
    except (TypeError, ValueError):
        return None
    if value != value or value in (float("inf"), float("-inf")):
        return None
    return value


def _empty_consensus() -> dict:
    """The full analyst-consensus shape, every value empty."""
    return {
        "targets": {"current": None, "low": None, "high": None, "mean": None, "median": None},
        "recs": {"strong_buy": None, "buy": None, "hold": None, "sell": None,
                 "strong_sell": None, "total": None, "period": ""},
        "eps_trend": {"growth": None, "analysts": None, "end_date": ""},
        "growth_est": {"stock_trend": None, "earnings": None, "revenue": None, "growth": None},
        "last_earnings": {"estimate": None, "actual": None, "surprise_pct": None},
        "recent_upgrades": None,
        "recent_downgrades": None,
    }


def _row_value(df, row_label, column):
    """One cell by row label and column name. None when it cannot be read."""
    try:
        if row_label not in df.index or column not in df.columns:
            return None
        return df.loc[row_label, column]
    except Exception:
        return None


def analyst_consensus(t) -> dict:
    """Full analyst consensus from one yfinance Ticker-like object.

    Reads price targets, buy/hold/sell counts, the EPS trend, growth
    estimates, the last earnings surprise and the newest rating changes.
    Each read has its own guard, so bad or missing data in one part never
    breaks the rest, and this function never raises. Every key is always
    present; missing parts stay None (or "").
    """
    out = _empty_consensus()

    # Price targets: a dict from Yahoo (current / low / high / mean / median).
    try:
        targets = t.analyst_price_targets or {}
        if isinstance(targets, dict):
            for key in ("current", "low", "high", "mean", "median"):
                out["targets"][key] = _f(targets.get(key))
    except Exception:
        pass

    # Buy / hold / sell counts: first row is the newest period.
    try:
        recs = t.recommendations
        if recs is not None and len(recs):
            row = recs.iloc[0]
            counts = {
                "strong_buy": _f(row.get("strongBuy")),
                "buy": _f(row.get("buy")),
                "hold": _f(row.get("hold")),
                "sell": _f(row.get("sell")),
                "strong_sell": _f(row.get("strongSell")),
            }
            total = sum(v for v in counts.values() if v is not None)
            counts["total"] = int(total) if total == int(total) else total
            counts["period"] = str(recs.index[0])
            out["recs"] = counts
    except Exception:
        pass

    # EPS trend: the one-year row (0y) when Yahoo gives it, else the first row.
    try:
        trend = t.eps_trend
        if trend is not None and len(trend):
            label = "0y" if "0y" in trend.index else trend.index[0]
            row = trend.loc[label]
            analysts = _f(row.get("analystCount"))
            out["eps_trend"] = {
                "growth": _f(row.get("growth")),
                "analysts": int(analysts) if analysts is not None else None,
                "end_date": str(row.get("endDate") or ""),
            }
    except Exception:
        pass

    # Growth estimates by row label.
    try:
        growth = t.growth_estimates
        if growth is not None and len(growth):
            for key, label in (("stock_trend", "Stock Trend"), ("earnings", "Earnings"),
                               ("revenue", "Revenue"), ("growth", "Growth")):
                out["growth_est"][key] = _f(_row_value(growth, label, "growth"))
    except Exception:
        pass

    # Last earnings: the newest quarter by index when dates sort, else last row.
    try:
        history = t.earnings_history
        if history is not None and len(history):
            try:
                row = history.sort_index().iloc[-1]
            except Exception:
                row = history.iloc[-1]
            out["last_earnings"] = {
                "estimate": _f(row.get("epsEstimate")),
                "actual": _f(row.get("epsActual")),
                "surprise_pct": _f(row.get("surprisePercent")),
            }
    except Exception:
        pass

    # Newest rating changes: count up / down in the last five rows.
    try:
        changes = t.upgrades_downgrades
        if changes is not None and len(changes):
            recent = changes.tail(5)
            actions = [str(a).lower() for a in recent["Action"].tolist()] if "Action" in recent.columns else []
            if actions:
                out["recent_upgrades"] = sum(1 for a in actions if "up" in a)
                out["recent_downgrades"] = sum(1 for a in actions if "down" in a)
    except Exception:
        pass

    return out


def yahoo_info(t, tries=3):
    """Company facts from Yahoo. Stops instead of returning a half-empty answer."""
    import time

    for n in range(tries):
        try:
            info = t.info or {}
            if info.get("quoteType"):
                return info
        except Exception:
            pass
        time.sleep(1 + n)
    raise RuntimeError("Yahoo did not answer. Please try again in a minute.")


def safe_beta(raw):
    if raw is None or not np.isfinite(raw):
        return 1.0
    return float(np.clip(0.67 * raw + 0.33, 0.6, 2.0))


def fx_rate(from_ccy, to_ccy):
    """How many units of to_ccy one unit of from_ccy buys today."""
    import yfinance as yf

    if not from_ccy or not to_ccy or from_ccy == to_ccy:
        return 1.0
    pence = 1.0
    if to_ccy == "GBp":                     # London prices are in pence
        to_ccy, pence = "GBP", 100.0
        if from_ccy == "GBP":
            return pence
    h = yf.Ticker(f"{from_ccy}{to_ccy}=X").history(period="10d")["Close"].dropna()
    if h.empty:
        raise ValueError(f"No exchange rate for {from_ccy} to {to_ccy}")
    return float(h.iloc[-1]) * pence


def usual_cash(c):
    """Latest sales times the average cash margin of the last four years."""
    h = c["history"]
    rows = [(f, r) for f, r in zip(h["fcf"], h["revenue"]) if np.isfinite(f + r) and r > 0]
    return rows[-1][1] * np.mean([f / r for f, r in rows]) if rows else c["fcf0"]


def own_growth(c):
    """The company's own sales growth per year, between 0 and 20%."""
    rev = [x for x in c["history"]["revenue"] if np.isfinite(x) and x > 0]
    g = (rev[-1] / rev[0]) ** (1 / (len(rev) - 1)) - 1 if len(rev) > 1 else 0.05
    return float(np.clip(g, 0.0, 0.20))


def industry_peers(ticker, limit=4):
    """Bigger companies in the same industry, from Yahoo's industry page."""
    import yfinance as yf

    try:
        key = (yf.Ticker(ticker).info or {}).get("industryKey")
        top = yf.Industry(key).top_companies if key else None
        top = top[top["market weight"] > 0.01]          # skip tiny companies
        return [s for s in top.index if s != ticker][:limit]
    except Exception:
        return []


def fetch_live(ticker: str, include_statements: bool = False) -> dict:
    """Pull price history and the latest statements from Yahoo Finance.

    Row labels change between yfinance versions, so every field tries a list
    of names and falls back to a second source before giving up.
    """
    import yfinance as yf

    t = yf.Ticker(ticker)
    hist = t.history(period="max", auto_adjust=True)["Close"].dropna()
    hist = _keep_local_day(hist)
    if hist.empty:
        raise ValueError(f"No price history for {ticker}. Check the ticker.")

    info = yahoo_info(t)

    inc, bs, cf = t.income_stmt, t.balance_sheet, t.cashflow
    raw_statements = (inc, bs, cf)
    fx = fx_rate(info.get("financialCurrency"), info.get("currency"))
    if fx != 1.0:
        inc, bs, cf = inc * fx, bs * fx, cf * fx

    price = float(hist.iloc[-1])
    shares = _f(info.get("impliedSharesOutstanding")) or _f(info.get("sharesOutstanding"))
    if not shares:
        try:
            shares = _f(t.fast_info["shares"])
        except Exception:
            shares = None
    if not shares and _f(info.get("marketCap")):
        shares = _f(info["marketCap"]) / price
    if not shares:
        shares = np.nan

    fcf0 = _first(cf, "Free Cash Flow")
    if not np.isfinite(fcf0):
        ocf = _first(cf, "Operating Cash Flow", "Cash Flow From Continuing Operating Activities")
        capex = _first(cf, "Capital Expenditure", "Capital Expenditures")
        if np.isfinite(ocf) and np.isfinite(capex):
            fcf0 = ocf + capex  # capex is reported as a negative number

    ebitda = _first(inc, "EBITDA", "Normalized EBITDA")
    if not np.isfinite(ebitda):
        ebit = _first(inc, "Operating Income", "EBIT")
        dna = _first(cf, "Depreciation And Amortization", "Depreciation")
        if np.isfinite(ebit) and np.isfinite(dna):
            ebitda = ebit + dna

    out = {
        "ticker": info.get("symbol") or ticker.upper(),
        "name": info.get("longName") or info.get("shortName") or ticker.upper(),
        "kind": (
            "etf" if (info.get("quoteType") or "") == "ETF"
            else "crypto" if (info.get("quoteType") or "") == "CRYPTOCURRENCY"
            else "stock"
        ),
        "sector": info.get("sector", ""),
        "industry": info.get("industry", ""),
        "exchange": EXCHANGE_NAMES.get(info.get("exchange", ""), info.get("exchange", "")),
        "currency": info.get("currency", "USD"),
        "hist": hist,
        "price": price,
        "shares": shares,
        "beta": safe_beta(info.get("beta")),
        "debt": _first(bs, "Total Debt"),
        "cash": _first(
            bs,
            "Cash And Cash Equivalents",
            "Cash Cash Equivalents And Short Term Investments",
        ),
        "revenue": _first(inc, "Total Revenue", "Operating Revenue"),
        "ebitda": ebitda,
        "net_income": _first(inc, "Net Income", "Net Income Common Stockholders"),
        "equity": _first(
            bs, "Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"
        ),
        "fcf0": fcf0,
        "pe_trailing": _f(info.get("trailingPE")),
        "pe_forward": _f(info.get("forwardPE")),
        "eps_trailing": _f(info.get("trailingEps")),
        "eps_forward": _f(info.get("forwardEps")),
        "summary": (info.get("longBusinessSummary") or "").strip(),
        "wiki": "",  # filled by profile(), separate network call
        "investor": {},  # filled by investor_page(), separate network call
        "materials": {},  # filled by investor_materials(), separate network call
        "website": info.get("website", ""),
        "employees": int(_f(info.get("fullTimeEmployees")) or 0) or None,
        "hq": ", ".join(
            [x for x in (info.get("city"), info.get("state"), info.get("country")) if x]
        ),
        "analyst": {
            "target_mean": _f(info.get("targetMeanPrice")),
            "target_high": _f(info.get("targetHighPrice")),
            "target_low": _f(info.get("targetLowPrice")),
            "rating": info.get("recommendationKey", ""),
            "count": _f(info.get("numberOfAnalystOpinions")),
            "revenue_growth": _f(info.get("revenueGrowth")),
            "earnings_growth": _f(info.get("earningsGrowth")),
        },
        "earnings": _next_earnings(t),
        "consensus": analyst_consensus(t),
        "news": _news(t),
        "history": {
            "years": [d.year for d in list(inc.columns[:4])][::-1] if inc is not None else [],
            "revenue": _history(inc, "Total Revenue", "Operating Revenue"),
            "ebitda": _history(inc, "EBITDA", "Normalized EBITDA"),
            "net_income": _history(inc, "Net Income", "Net Income Common Stockholders"),
            "fcf": _history(cf, "Free Cash Flow"),
            "debt": _history(bs, "Total Debt"),
            "cash": _history(
                bs, "Cash And Cash Equivalents",
                "Cash Cash Equivalents And Short Term Investments",
            ),
            "equity": _history(
                bs, "Stockholders Equity", "Common Stock Equity",
                "Total Equity Gross Minority Interest",
            ),
        },
        "source": "Yahoo Finance (live)",
    }
    if include_statements:
        out["_raw_statements"] = raw_statements
    return out


def peer_comparison(c: dict, peers: pd.DataFrame) -> pd.DataFrame:
    """Target first, then peers, with size and valuation measures in one table."""
    def row(price, shares, debt, cash, revenue, ebitda, net_income):
        mc = price * shares
        ev = mc + debt - cash
        return {
            "mkt_cap": mc,
            "revenue": revenue,
            "ebitda": ebitda,
            "margin": ebitda / revenue if revenue and np.isfinite(revenue) and revenue > 0 else np.nan,
            "pe": mc / net_income if net_income and net_income > 0 else np.nan,
            "ev_ebitda": ev / ebitda if ebitda and ebitda > 0 else np.nan,
            "ev_sales": ev / revenue if revenue and revenue > 0 else np.nan,
            "net_margin": net_income / revenue if revenue and revenue > 0 else np.nan,
        }

    rows = {
        c["ticker"]: row(
            c["price"], c["shares"], c["debt"], c["cash"],
            c["revenue"], c["ebitda"], c["net_income"],
        )
    }
    for tk, r in peers.iterrows():
        rows[str(tk)] = row(
            r["price"], r["shares"], r["debt"], r["cash"],
            r["revenue"], r["ebitda"], r["net_income"],
        )
    out = pd.DataFrame(rows).T
    return out.replace([np.inf, -np.inf], np.nan)


def profile(c: dict) -> dict:
    """Add a second-source description (Wikipedia) to a company dict."""
    if c.get("wiki") or c.get("source") == "Invented demo data":
        return c
    return {**c, "wiki": wiki_summary(c.get("name", ""))}


def _keep_local_day(series: pd.Series) -> pd.Series:
    """Keep the printed trading day on a daily price index.

    (Idea picked up from the pandas fork's time-zone work: when pandas
    localises times, a UTC-midnight stamp can move to the day before in
    an exchange zone, which would shift weekly/monthly chart points by
    one day. yfinance stamps daily closes at midnight UTC.) So for a
    daily series, rebuild the index from the calendar dates Yahoo
    printed: take the UTC calendar date of each stamp, then put that
    date back as a plain date index. Times of day are dropped, which is
    right for one point per trading day. Intraday series (with real
    times of day) and naive indexes are left unchanged.
    """
    idx = getattr(series, "index", None)
    if idx is None or len(idx) == 0:
        return series
    try:
        if getattr(idx, "tz", None) is None:
            return series
        stamps = idx.tz_convert("UTC")
        midnight = (stamps.hour == 0) & (stamps.minute == 0) & (stamps.second == 0)
        if not bool(midnight.all()):
            return series
        out = series.copy()
        out.index = stamps.normalize().tz_localize(None)
        return out
    except Exception:
        return series


def fetch_intraday(ticker: str, period: str = "1d", interval: str = "5m") -> pd.Series:
    """Intraday closes for the short chart ranges. Raises if Yahoo has none."""
    import yfinance as yf

    h = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=True)
    closes = _keep_local_day(h["Close"].dropna())
    if closes.empty:
        raise ValueError(f"No intraday prices for {ticker} right now.")
    return closes


def live_peers(tickers) -> pd.DataFrame:
    """Build the comps input from real peers."""
    rows = {}
    for tkr in [x.strip().upper() for x in tickers if x and x.strip()]:
        try:
            d = fetch_live(tkr)
        except Exception:
            continue
        rows[tkr] = {k: d[k] for k in ("price", "shares", "debt", "cash", "ebitda", "net_income", "revenue")}
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).T.astype(float)


def synthetic_company(seed=7):
    """OFFLINE DEMO ONLY. Invented numbers. Never present them as real."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end="2026-12-04", periods=1260)
    hist = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0004, 0.014, len(idx)))), index=idx)
    return {
        "ticker": "DEMO",
        "name": "SynthCo (fictional)",
        "sector": "Technology",
        "currency": "USD",
        "hist": hist,
        "price": float(hist.iloc[-1]),
        "shares": 500e6,
        "beta": 1.1,
        "debt": 4e9,
        "cash": 3e9,
        "revenue": 20e9,
        "ebitda": 5e9,
        "net_income": 2.6e9,
        "equity": 14e9,
        "fcf0": 2.4e9,
        "pe_trailing": 18.5,
        "pe_forward": 16.2,
        "eps_trailing": 4.0,
        "eps_forward": 4.6,
        "summary": "(Demo) SynthCo makes invented products and is not a real company.",
        "wiki": "(Demo) No second source offline.",
        "investor": {},
        "materials": {},
        "website": "",
        "employees": 12000,
        "hq": "Nowhere, USA",
        "analyst": {
            "target_mean": 120.0, "target_high": 140.0, "target_low": 95.0,
            "rating": "buy", "count": 12, "revenue_growth": 0.09, "earnings_growth": 0.11,
        },
        "earnings": {"date": "2027-02-10", "eps_avg": 1.9, "revenue_avg": 5.4e9},
        "consensus": _empty_consensus(),
        "news": [{"title": "(synthetic) no real headlines offline", "publisher": "", "url": "", "date": ""}],
        "history": {
            "years": [2023, 2024, 2025, 2026],
            "revenue": [14e9, 16e9, 18e9, 20e9],
            "ebitda": [3.2e9, 3.8e9, 4.4e9, 5e9],
            "net_income": [1.7e9, 2e9, 2.3e9, 2.6e9],
            "fcf": [1.5e9, 1.8e9, 2.1e9, 2.4e9],
            "debt": [3.4e9, 3.6e9, 3.8e9, 4e9],
            "cash": [2.2e9, 2.5e9, 2.8e9, 3e9],
            "equity": [10e9, 11.5e9, 12.8e9, 14e9],
        },
        "source": "Invented demo data",
    }


def synthetic_peers():
    return pd.DataFrame(
        {
            "price": [80, 120, 60, 95],
            "shares": [400e6, 300e6, 700e6, 350e6],
            "debt": [3e9, 2e9, 6e9, 1e9],
            "cash": [2e9, 1e9, 2e9, 2e9],
            "ebitda": [4e9, 3.5e9, 7e9, 3e9],
            "net_income": [2.1e9, 1.9e9, 3.0e9, 1.7e9],
            "revenue": [16e9, 12e9, 30e9, 11e9],
        },
        index=["PEER1", "PEER2", "PEER3", "PEER4"],
    )


# ---------- 2. Analysis ----------------------------------------------------


def analyse(c, peers=None, growth_path=(0.08, 0.07, 0.06, 0.05, 0.04),
            rf=RF, erp=ERP, g_term=G_TERM, tax=TAX, cost_debt=COST_DEBT):
    """Run the full valuation. peers may be None for a DCF-only run."""
    if not np.isfinite(c.get("debt", np.nan)):
        c = {**c, "debt": 0.0}
    if not np.isfinite(c.get("cash", np.nan)):
        c = {**c, "cash": 0.0}
    mc = c["price"] * c["shares"]
    ke = capm(rf, c["beta"], erp)
    w = wacc(mc, c["debt"], ke, cost_debt, tax)
    net_debt = c["debt"] - c["cash"]
    # Not every company fits a DCF (banks, loss-makers, missing cash flow).
    # Keep the rest of the analysis so the page still works.
    d, note = None, ""
    if c.get("sector") in ("Financial Services", "Financial"):
        note = (
            "This is a bank, insurer or holding company. Free cash flow is not a "
            "useful number there, so a DCF cannot run. Use the multiples below."
        )
    elif not np.isfinite(c.get("fcf0", np.nan)):
        note = "Free cash flow is missing for this company, so a DCF cannot run."
    elif c.get("fcf0") <= 0:
        note = "Free cash flow is zero or negative, so a DCF cannot run. Use the multiples below."
    else:
        try:
            d = dcf(c["fcf0"], growth_path, w, g_term, net_debt, c["shares"])
            d = dict(d)
            if d.get("fcf") is None:
                d["fcf"] = project_fcf(c["fcf0"], list(growth_path))
            if d.get("pv_fcf") is None:
                d["pv_fcf"] = np.asarray(d["fcf"], dtype=float) / (1 + w) ** np.arange(1, len(d["fcf"]) + 1)
            d["fcf"] = list(np.asarray(d["fcf"], dtype=float))
            d["pv_fcf"] = list(np.asarray(d["pv_fcf"], dtype=float))
        except ValueError as exc:
            note = str(exc)

    comps = implied = None
    if peers is not None and len(peers) > 0:
        comps = comps_table(peers)
        implied = implied_price_from_comps(c, comps)

    ratios = key_ratios(
        c["price"], c["shares"], c["debt"], c["cash"], c["revenue"],
        c["ebitda"], c["net_income"], c["equity"],
    )
    sens = None
    if d is not None:
        sens = sensitivity(
            c.get("fcf0", np.nan), growth_path, net_debt, c["shares"],
            [w - 0.01, w, w + 0.01], [g_term - 0.005, g_term, g_term + 0.005],
        )
    return {
        "wacc": w,
        "ke": ke,
        "growth_path": list(growth_path),
        "dcf": d,
        "note": note,
        "comps": comps,
        "implied": implied,
        "ratios": ratios,
        "sens": sens,
    }


# ---------- 3. Charts and tear sheet ---------------------------------------


def price_chart(c, path="outputs/price.png"):
    h = c["hist"].tail(1260)  # about 5 years of trading days
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(h, lw=1, label="Price")
    ax.plot(h.rolling(50).mean(), label="SMA 50")
    ax.plot(h.rolling(200).mean(), label="SMA 200")
    ax.set(title=f"{c['name']}: five years of prices", ylabel=f"Price ({c['currency']})")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def football_field(c, a, path="outputs/football_field.png"):
    lo_hi = {}
    if a["sens"] is not None:
        lo_hi["DCF (WACC ±1%)"] = (a["sens"].values.min(), a["sens"].values.max())
    if a["implied"] is not None:
        lo_hi["Peer multiples"] = (a["implied"].min(), a["implied"].max())
    fig, ax = plt.subplots(figsize=(8, 3))
    for i, (lo, hi) in enumerate(lo_hi.values()):
        if np.isfinite(lo) and np.isfinite(hi):
            ax.barh(i, hi - lo, left=lo, height=0.5)
    ax.axvline(c["price"], c="k", ls="--", label=f"Price {c['price']:.0f}")
    ax.set_yticks(range(len(lo_hi)))
    ax.set_yticklabels(list(lo_hi))
    ax.legend()
    ax.set(title="Valuation range per share (football field)", xlabel="Value per share")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def tear_sheet(c, a, path="outputs/tear_sheet.md"):
    d, r = a["dcf"], a["ratios"]
    lines = [f"# {c['name']}: research summary", ""]
    if d is None:
        lines.append(f"- Price {c['price']:.2f}; no DCF: {a['note']}")
    else:
        up = d["value_per_share"] / c["price"] - 1
        lines += [
            f"- Price {c['price']:.2f}; DCF value {d['value_per_share']:.2f} ({up:+.0%}); "
            f"WACC {a['wacc']:.2%}, terminal growth {G_TERM:.1%}.",
            f"- Terminal value is {d['tv_share_of_ev']:.0%} of enterprise value, so the "
            "answer rests on long-run assumptions.",
        ]
    if a["implied"] is not None:
        lines.append(
            f"- Peer-multiple range: {a['implied'].min():.2f} to {a['implied'].max():.2f} per share."
        )
    lines += [
        f"- P/E {r['P/E']:.1f}, EV/EBITDA {r['EV/EBITDA']:.1f}, EBITDA margin "
        f"{r['EBITDA margin']:.1%}, ROE {r['ROE']:.1%}, net debt/EBITDA "
        f"{r['Net debt/EBITDA']:.1f}.",
        f"- Data: {c['source']}. Assumptions: RF {RF:.1%} (FRED DGS10), ERP {ERP:.1%}, "
        f"cost of debt {COST_DEBT:.1%}, tax {TAX:.0%}.",
        "",
        "## Headlines",
    ] + [f"- {n['title']}" for n in c["news"]]
    lines += ["", "*Educational, not investment advice.*"]
    text = "\n".join(lines)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    open(path, "w").write(text)
    return text


def main():
    ap = argparse.ArgumentParser(description="Equity research terminal (educational)")
    ap.add_argument("ticker", nargs="?", default="AAPL")
    ap.add_argument("--offline", action="store_true", help="run on invented demo data")
    ap.add_argument("--peers", default="", help="comma-separated peer tickers")
    args = ap.parse_args()

    os.makedirs("outputs", exist_ok=True)
    if args.offline:
        c, peers = synthetic_company(), synthetic_peers()
    else:
        c = fetch_live(args.ticker)
        peers = live_peers((args.peers or DEFAULT_PEERS).split(","))

    a = analyse(c, peers)
    price_chart(c)
    football_field(c, a)
    print(tear_sheet(c, a))
    if a["sens"] is not None:
        print()
        print("Value per share by WACC (rows) and terminal growth (columns):")
        print(a["sens"].round(1))


if __name__ == "__main__":
    main()
