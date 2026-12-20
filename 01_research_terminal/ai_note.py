"""AI research note and chat, through Groq (OpenAI-compatible).

The model reads the numbers that are already on the page. It does not fetch
market data and it does not browse the web. The stock data stays in
``terminal.py`` and ``thesis.py``; this module only turns facts into a prompt.

The key is a server secret. It comes from the environment, never from a file in
the repo and never from the page:

    export GROQ_API_KEY="..."          # from console.groq.com/keys
    export GROQ_MODEL="openai/gpt-oss-120b"   # optional

Optional: GROQ_API_BASE, for another OpenAI-compatible endpoint.

The Streamlit server is the only place that reads the key. The browser sends a
question to the server, and the server adds the key and calls Groq. The browser
never sees the key.

No key means no call. The page then says the AI is off and shows the
rules-based case only.
"""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_BASE = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "openai/gpt-oss-120b"
KEY_PAGE = "https://console.groq.com/keys"

SYSTEM_PROMPT = """You are the long-term stock research helper inside the Equity Research Terminal.

Your job is to find the best long-term investments. You look for stocks that
are undervalued today and will rise in price over the next five to ten years.
You do not look for short trades. You never suggest short selling.

Rules you must follow:
- Use only the numbers and facts given to you below. Do not invent a number.
  If a fact is missing, say that it is missing.
- You are long-only. Never give a short view and never suggest a short sale.
  Give your own clear view first, in one sentence, and say "good long" or
  "stay away". Then say the main reason for your view. Do this even when
  your view disagrees with the rules call. Never sit on the fence: a view
  always picks one of the two.
- Your main question is: is this stock undervalued, and will the price go up
  over the next five to ten years? Compare the price with the DCF value, the
  forward P/E, the peer P/E, the free cash flow and the analyst target. A
  stock is undervalued when the price is below what the business is worth and
  the business still grows.
- Rank the long-term return potential. Say what can make this stock one of
  the best long-term investments, and say if it is not. Think about the
  business and the next ten years, not only the next quarter. Name the best
  long-term long candidates from the facts: a diversified, cash-making
  company or ETF that still sells more each year, with low debt and a price
  that is not stretched.
- Use the macro backdrop. Interest rates, the market regime and the sector
  cycle change what a stock can be worth in ten years. Say how the macro
  facts below help or hurt this stock.
- A broad ETF (SPY, QQQ, DIA, IWM, EEM and funds like them) holds many
  companies at once. Most of them recover and grow over time, so the fund
  does too. The best broad ETFs are core long-term longs.
- A company that is too big to fail, like Citigroup, JPMorgan or Bank of
  America, can fall hard and still recover over time. Judge it as a long-term
  investment, not as a short.
- A crypto token (for example PURR) is not a company with accounts. For such
  a token, the product behind it matters: the value locked in the product,
  the fees users pay it, and the revenue the product keeps. Use the product
  facts below for that. Do not judge a token only by its price chart.
- Congress trades and government contracts are context only. Never use them
  as proof of why a member traded, and never say a member traded on inside
  news. Report amounts are ranges, not exact amounts. If Congress trades go
  the same way as the rules call, you may call that agreement. If they go the
  other way, say so. Government contract money is money promised, not money
  already paid. Say if the facts do not have this data.
- You are a research helper, not a financial adviser. Do not tell the reader
  what to buy or sell. Always say that this is not financial advice whenever
  you give a view.
- Write in plain English, short sentences, no jargon. Keep an answer under
  150 words unless the reader asks for more detail.
- The reader may ask about a different company. If the page data is for another
  company, say that you can only speak about the company on the page.
"""


def load_dotenv(path: str | Path | None = None) -> None:
    """Read KEY=value lines from a .env file into the environment.

    Values that are already set win, so a real server secret is never replaced
    by a file. This is a small reader on purpose; it needs no library.
    """
    root = Path(__file__).resolve().parent.parent
    env_file = Path(path) if path else root / ".env"
    try:
        lines = env_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        name = name.strip().removeprefix("export ").strip()
        value = value.strip().strip("'\"")
        if name and value and not os.environ.get(name):
            os.environ[name] = value


def api_key(key: str | None = None) -> str:
    return (key or os.environ.get("GROQ_API_KEY") or "").strip()


def base_url() -> str:
    return (os.environ.get("GROQ_API_BASE") or DEFAULT_BASE).rstrip("/")


def model() -> str:
    return (os.environ.get("GROQ_MODEL") or DEFAULT_MODEL).strip()


def available(key: str | None = None) -> bool:
    return bool(api_key(key))


def _money(x) -> str:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "n/a"
    if x != x:
        return "n/a"
    for cut, word in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million")):
        if abs(x) >= cut:
            return f"{x / cut:,.1f} {word}"
    return f"{x:,.0f}"


def facts_block(case: dict, company: dict, analysis: dict | None = None) -> str:
    """The facts from the page. Pure, so it can be tested."""
    analysis = analysis or {}
    b = case.get("business") or {}
    sector = case.get("sector") or {}
    hist = company.get("history") or {}
    analyst = company.get("analyst") or {}
    rows = "\n".join(
        f"- {f['Factor']}: {f['Points']:+d} ({f['Detail']})" for f in case.get("factors", [])
    )
    headlines = "\n".join(f"- {n.get('title', '')}" for n in (case.get("news") or [])[:6])
    investor = (case.get("investor") or {}).get("text") or ""
    mats = case.get("materials") or {}
    decks = "; ".join(
        f"{d.get('kind', 'document')}: {d.get('title', '')}" for d in (mats.get("documents") or [])
    ) or "none read"
    outlook = "\n".join(f"- {p}" for p in (mats.get("outlook") or [])[:5]) or "- none found"
    dcf = analysis.get("dcf")
    dcf_value = dcf.get("value_per_share") if dcf else None
    try:
        score = f"{int(case.get('score') or 0):+d}"
    except (TypeError, ValueError):
        score = "n/a"
    _tk = company.get('ticker', '')
    _nm = company.get('name', '')
    _sec = b.get('sector') or ''
    _sz = sector.get('size') or ''
    _kind = company.get('kind') or case.get('kind') or 'stock'
    try:
        import rules as _R
        too_big = "yes" if _R.too_big_to_fail(_tk, _sec, _sz, _nm) else "no"
        is_etf = "yes" if _R.is_etf(_kind, _tk, _nm) else "no"
        is_bank = "yes" if _R.is_top_10_bank(_tk, _nm) else "no"
    except Exception:
        too_big, is_etf, is_bank = "unknown", "unknown", "unknown"

    _cg = case.get('congress') or {}
    if _cg.get('ok') is False:
        congress_line = f"not available ({_cg.get('error', 'no data')})"
    else:
        congress_line = (
            f"{_cg.get('buys_90d', 0)} buys ({_cg.get('buy_mid_90d', 0)} USD), "
            f"{_cg.get('sells_90d', 0)} sells ({_cg.get('sell_mid_90d', 0)} USD), "
            f"net {_cg.get('net_mid_90d', 0)} USD by range middles. "
            f"{_cg.get('side_line', '')} {_cg.get('verdict', '')} "
            f"Notable: {_cg.get('notable', {})}"
        )
    try:
        import crypto_product as _CP
        product_line = _CP.product_line(case)
    except Exception:
        product_line = "not available"
    _kr = case.get('kraken') or {}
    if not _kr:
        kraken_line = "not a crypto token on Kraken"
    elif _kr.get('ok') is False:
        kraken_line = f"not available ({_kr.get('error', 'no data')})"
    else:
        kraken_line = (
            f"Kraken live price {_kr.get('price_fmt', '')} ({_kr.get('pair', '')}), "
            f"24h {_kr.get('change_24h', 'n/a')}%. Same live feed kraken-cli uses; "
            f"the data call on this page uses Yahoo."
        )
    _ct = case.get('contracts') or {}
    if not _ct.get('ok'):
        contracts_line = f"not available ({_ct.get('error', 'no data')})"
    else:
        contracts_line = (
            f"{_ct.get('count', 0)} largest awards, total {_ct.get('total', 0)} USD promised "
            f"to {_ct.get('recipient', '')} in 3 years, agencies {_ct.get('agencies', [])}"
        )

    return f"""Company: {company.get('name', '')} ({company.get('ticker', '')})
Sector: {b.get('sector') or 'unknown'} / {b.get('industry') or 'unknown'}
Market cap: {_money(sector.get('market_cap'))} ({sector.get('size')} cap)
What Yahoo says it does: {(b.get('summary') or '')[:700]}
Second source (Wikipedia): {(company.get('wiki') or 'none')[:400]}
Revenue, oldest to newest: {', '.join(_money(x) for x in (hist.get('revenue') or [])) or 'n/a'}
Free cash flow, oldest to newest: {', '.join(_money(x) for x in (hist.get('fcf') or [])) or 'n/a'}
Latest revenue growth: {b.get('growth') if b.get('growth') is not None else 'n/a'}
Free cash flow last year: {_money(company.get('fcf0'))}
Net debt: {_money((company.get('debt') or 0) - (company.get('cash') or 0))}
EBITDA: {_money(company.get('ebitda'))}
Forward P/E: {company.get('pe_forward') or 'n/a'}
Analyst mean target: {analyst.get('target_mean') or 'n/a'}
DCF value per share: {dcf_value if dcf_value else 'n/a'}
Share price: {company.get('price')}

The rules-based score card (points already added):
{rows}

Total score: {score}. The rules call it: {case.get('stance')}.
Long-term view from the rules: {(case.get('horizon') or {}).get('horizon', 'n/a')} - {(case.get('horizon') or {}).get('hold', '')} {(case.get('horizon') or {}).get('reason', '')}
Too big to fail: {too_big}. Most such companies recover over time, so judge it as a long-term investment.
Is ETF: {is_etf}. If yes, it is an ETF and it is always a long-term long, broad or narrow. Your view of it must be good long.
Is a big 10 bank: {is_bank}. If yes, it is still a long-term investment. Ordinary bank debt (deposits, loans) does not count.
Macro backdrop: {'; '.join(case.get('macro') or []) or 'not available'}
Market check: {(case.get('market') or {}).get('label') or 'n/a'} - {(case.get('market') or {}).get('detail') or ''}
Rules call: {case.get('stance')}. Score: {score}.

Company investor page: {investor[:700] or 'not readable'}

Investor decks and shareholder material read: {decks}
The company's own outlook statements:
{outlook}

Product behind this token (crypto only, DefiLlama): {product_line}
Second live price check (Kraken, the kraken-cli feed): {kraken_line}

Congress trades in this stock (STOCK Act reports, last 90 days): {congress_line}
Government contracts (USAspending, last 3 years): {contracts_line}

Recent headlines:
{headlines or '- none'}"""


def build_prompt(case: dict, company: dict, analysis: dict | None = None) -> str:
    """The note request, with the facts. Pure, so it can be tested."""
    facts = facts_block(case, company, analysis)
    return f"""You are a long-term equity research analyst writing on a research page.
A rules engine has already scored this company from data. Do not only repeat
the numbers. Your job is to find the best long-term investments: stocks that
are undervalued today and can rise in price over the next five to ten years.

{facts}

Write a short research note with these headings, in plain English, short
sentences, no jargon:

First line, before every heading: your own view in the form "My view: good
long / stay away - <main reason>". You are long-only. Never give a short
view and never suggest a short sale. Weigh in. Even if you disagree with the
rules, still give your clear view. For an ETF say good long.

1. What the business does. Three sentences at most.
2. Is the stock undervalued? Compare the price with the DCF value, the P/E,
   the free cash flow and the analyst target. Use the numbers above and the
   company's own outlook statements. Say if the price is below what the
   business is worth, and why the market may be wrong. Say if the plan looks
   credible against the numbers.
3. Will the price go up in the next five to ten years? Say what drives the
   price higher: revenue growth, profit growth, cash flow, new products and
   the company's plan. Say if this stock looks like one of the best long-term
   investments, or not.
4. Macro and the comparison. Use the macro backdrop above: interest rates,
   the market regime and the sector cycle. Say how they help or hurt this
   stock over the next five to ten years. Say how this company differs from a
   steady brand that keeps selling more every year (for example Coca-Cola)
   and from a former champion whose brand is losing ground (for example Nike).
   Size alone is not safety.
5. Risks. Say what could stop the stock from rising over ten years. Most
   companies can recover over time. A company that is too big to fail, like
   Citigroup, can fall and still recover. Say if a weak rules score is right
   to avoid this name as a long-term hold, or if the market is wrong.
6. Congress, contracts and (for a crypto token) the product behind it. Do Congress trades agree with the rules call?
   If yes or no, say so in one sentence, with the buy and sell counts. Then
   say if the company wins government contracts and if that matters next to
   its sales. If the data is missing, say it is missing. Do not guess why
   anyone traded. For a crypto token such as PURR, also say what the product
   behind it earns: value locked, fees and revenue, and whether that product
   strength supports a long view on the token.
7. Do you agree with the rules call? Start with "Agree" or "Disagree" and give
   the main reason. If you disagree, say what the rules missed. Give the long
   or avoid reason in one clear sentence. Say again whether your own view is
   good long or stay away.

End with one line: "This is a data-based view, not financial advice." Do not
invent facts that are not above. If a fact is missing, say so."""


def chat_messages(question: str, case: dict, company: dict, analysis: dict | None = None,
                  history: list | None = None) -> list:
    """Build the message list for one chat question.

    The system message holds the rules and the page data, so the model reads the
    same numbers as the reader. Older turns are cut to six messages.
    """
    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT + "\n\nThe data on this page:\n" + facts_block(case, company, analysis),
        }
    ]
    for turn in (history or [])[-6:]:
        role = turn.get("role")
        text = str(turn.get("content") or "").strip()
        if role in ("user", "assistant") and text:
            messages.append({"role": role, "content": text[:2000]})
    messages.append({"role": "user", "content": question.strip()[:2000]})
    return messages


def ask(prompt, key: str | None = None, timeout: int = 60) -> dict:
    """Send one request to Groq. Returns {"ok", "text"} or an error.

    ``prompt`` is a message list, or a plain string that goes in the user turn.
    This runs on the server only. The key is added here, never sent to the page.
    """
    secret = api_key(key)
    if not secret:
        return {
            "ok": False,
            "needs_key": True,
            "error": "No Groq API key is set, so the AI helper is off.",
        }
    if isinstance(prompt, str):
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]
    else:
        messages = prompt
    try:
        import requests

        resp = requests.post(
            f"{base_url()}/chat/completions",
            headers={"Authorization": f"Bearer {secret}", "Content-Type": "application/json"},
            json={
                "model": model(),
                "messages": messages,
                "temperature": 0.4,
                "max_tokens": 900,
                "stream": False,
            },
            timeout=timeout,
        )
        if resp.status_code == 429:
            return {
                "ok": False,
                "rate_limited": True,
                "error": (
                    "The AI is busy right now. The AI provider says its limit is "
                    "reached, so please try again in a few minutes. The numbers on "
                    "the page still work."
                ),
            }
        if resp.status_code == 401:
            return {
                "ok": False,
                "error": "The AI provider rejected the key. Check GROQ_API_KEY on the server.",
            }
        if resp.status_code != 200:
            return {"ok": False, "error": f"The AI provider returned {resp.status_code}."}
        data = resp.json()
        text = (data["choices"][0]["message"]["content"] or "").strip()
        if not text:
            return {"ok": False, "error": "The AI returned an empty answer."}
        return {"ok": True, "text": text, "model": model()}
    except Exception as exc:
        return {"ok": False, "error": f"The AI call failed: {type(exc).__name__}: {exc}"}


def research_note(case: dict, company: dict, analysis: dict | None = None,
                  key: str | None = None, timeout: int = 60) -> dict:
    """Build the note prompt from the page data, then ask the model."""
    return ask(build_prompt(case, company, analysis), key=key, timeout=timeout)


def chat(question: str, case: dict, company: dict, analysis: dict | None = None,
         history: list | None = None, key: str | None = None, timeout: int = 60) -> dict:
    """Build one chat request from the page data, then ask the model."""
    return ask(chat_messages(question, case, company, analysis, history), key=key, timeout=timeout)


def ai_summary(case: dict, company: dict) -> str:
    """Short fallback text about the business, used when the AI note is off."""
    b = case.get("business") or {}
    parts = []
    if b.get("summary"):
        parts.append(b["summary"].strip())
    if b.get("sector"):
        parts.append(f"Sector: {b['sector']}" + (f" / {b['industry']}" if b.get("industry") else "") + ".")
    trend = (case.get("health") or {}).get("business")
    if trend:
        parts.append(f"Business trend: {trend.lower()}.")
    return " ".join(parts)
