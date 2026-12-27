# Equity Research Terminal (Projects 1 and 2)

**Live app:** <https://stock-research-analysis.streamlit.app/>

What is this company worth? This tool pulls live market data, runs a two-stage
DCF, checks the answer against peer multiples, and shows which assumption moves
the value most.

Built from "3 Finance Projects for Your Resume: Complete Build Guide", Projects 1
and 2. Project 1 is the valuation terminal. Project 2 is the "Statement engine"
tab: it validates statements, computes 13 ratios, growth trends, Altman Z,
Piotroski F, Beneish M, a DuPont breakdown and 9 plain-English red flags, and
exports an Excel report.

**Educational project, not investment advice.** The tool prints a valuation
range. It does not give buy or sell calls.

## What it does

- Live data from Yahoo Finance (`yfinance`): 5 years of prices, latest income
  statement, balance sheet and cash-flow statement, beta, shares outstanding.
- Search by company name ("Nvidia", "Palo Alto") or by ticker ("NVDA"). If
  several companies match, pick one from the list.
- Related peers load by themselves from Yahoo's related-symbol list, or you can
  type your own peer tickers.
- Dark mode switch in the sidebar, and separate switches to show or hide the
  50-day and 200-day moving averages.
- Chart controls: range (5Y, 1Y, YTD, Max) and one point per day, week or month.
  Price history now loads from the first trading day, so Max is real.
- Company tab: a plain summary of the business from Yahoo, the company's own
  investor relations page (read from the address the company gives investors,
  with a link back to it), a second description from Wikipedia to cross-check
  it, and a list of possible catalysts (next earnings date, analyst price
  target, growth rates, recent headlines).
- Investment case tab: a rules-based long or short call with the score
  card behind it, plus upside, downside, risks, why it could fail, why it could
  succeed, market background (10-year yield, S&P 500 return, stock return)   and the headlines used, from Yahoo Finance and Google News. A value block shows
  trailing and forward P/E, the profit growth the gap implies, the peer median
  and a plain verdict on whether the price is worth it. It is not advice.
- Clear labels on what is scored: the score card has every check that moves the
  call. Macro and sector headlines are shown for context and are **not scored**,
  and the page says so next to them.
- Long and short rules live in one module, `rules.py`. Every stock gets a call.
  A total of -2 or less is a short. Size adds no points: big is not the same as
  safe. Two rows score the business itself: whether revenue grows each year, and
  whether the stock beats the S&P 500 over two years. That is how Coca-Cola (a
  steady brand that sells more) and Nike (a mega-cap that sells less) get
different calls.
- A stable, large company (food, drink, healthcare, utilities) can be shorted
  only when revenue and the share price are both clearly falling. A weak case
  cannot short Coca-Cola just because a valuation check looks poor. Tests cover
  this rule.
- AI research note and chat, through Groq (`openai/gpt-oss-120b`): the note
  reads the numbers, the score card, the headlines, the investor page and the
  investor decks, then writes what the business does, why the market may be
  wrong, how it differs from a steady brand such as Coca-Cola and a fading
  brand such as Nike, and whether it agrees with the rules call. Below the note
  you can ask your own questions about the same data. The assistant is told it
  is a research helper, not a financial adviser, and it says so in its answers.
  Each visitor gets 10 messages a day, and a friendly message shows when the
  provider returns 429. The key stays on the server and the browser never sees
  it. The model does not browse the web. Without a key the page says the AI is
  off, and the rules call still works.
- CAPM cost of equity, then WACC with market-cap and debt weights.
- Two-stage DCF: 5 explicit years of fading growth plus a Gordon-growth terminal
  value. The terminal value share is always shown.
- Sensitivity table: WACC ±1 point against terminal growth ±0.5 point.
- Peer comps: EV/EBITDA, P/E and EV/Sales multiples, median applied to the
  target. Median, not mean, so one odd peer cannot skew the answer.
- Peer comparison: market cap, revenue, EBITDA, margin and the multiples side by
  side, plus one line that names the priciest and the cheapest company, the
  largest by revenue, market cap and EBITDA, and the target's premium or
  discount to the peer median. A bar chart shows P/E and EV/EBITDA per company.
- Price chart with 50-day and 200-day moving averages.
- Football-field chart: DCF range, peer range and the current price.
- One-page tear sheet you can download as Markdown.
- Backtest tab: picks 10 names at random from a pool of 219 stocks plus
  39 ETFs (most names change on every run). You pick the call date (2000 to
  2025, or a preset like the 2008 crisis) and the check date (today, or an old
  date). It makes a long or short call using only data up to the call date
  (Yahoo prices to that day, the last 10-K filed before it, that day's 10-year
  yield), then compares the call with the price at the check date and the
  S&P 500 over the same span. ETFs have no 10-K, so their score uses only the
  price trend against the S&P 500 -- but an ETF is never shorted, ever. Broad
  or narrow, every ETF call here is Long. The run goes in a background thread with a
  progress bar, so the page never freezes while the filings download. A button
  rerolls the random names. Short calls look for a lot of debt, low or falling
  revenue, and a mature business with little room to grow.
- Full PDF report: summary, Wikipedia cross-check, key numbers, ratios, DCF and
  sensitivity tables, peers, catalysts, headlines, assumptions and a 5-year price
  chart. All 4 pages come from the page you are looking at.
- Excel financial model: Read me, Assumptions, Historicals, DCF, Sensitivity,
  Peers and Ratios tabs. The DCF uses live formulas, so typing a new assumption
  recalculates value per share. The same file imports into Google Sheets.
- Offline demo on invented "SynthCo" data, so you can test without the internet.

## Project 2: Statement engine (tab)

Open the **Statement engine** tab (the 10th tab). It takes one sheet with line
items as rows and fiscal years as columns, oldest to newest. 20 rows are
required: Revenue, COGS, Operating Income, Interest Expense, Net Income,
Depreciation, Cash, Receivables, Inventory, Current Assets, PP&E, Total Assets,
Current Liabilities, Total Debt, Total Liabilities, Equity, Retained Earnings,
Shares, Operating Cash Flow, Capex. Capex and Interest Expense are positive
numbers. All lines must use the same units.

Three inputs work on the tab:

- **Built-in sample**: Healthy and Troubled synthetic companies, labelled
  **"Synthetic, for testing only"** on screen. Their numbers are invented test
data, never a real company.
- **Upload file**: CSV or XLSX.
- **Yahoo Finance ticker**: pulls the income statement, balance sheet and cash
  flow with `yfinance` and converts them with the guide's `yf_loader` mapping
  (`02_statement_engine/yf_loader.py`). Capex and Interest Expense are made
  positive. A fiscal year that is blank in all three statements is dropped. The
  loader uses **Total Equity Gross Minority Interest** first, because that row
  pairs with Total Liabilities Net Minority Interest so the balance sheet ties;
  Stockholders Equity is the fallback. Missing rows are named in a clear error.

**Validation runs first.** All 20 rows must exist (the error names the missing
rows). Every cell must be a number: a blank or text cell stops the run and
names the row and year, because a blank silently disables rules. Total Assets
must equal Total Liabilities + Equity within 1% for every year. Total Assets
must be positive, and Capex and Interest Expense cannot be negative. On any
failure the tab stops with a message and computes no ratios. Units that are
uniformly wrong (for example all lines in thousands) cannot be detected from
the sheet; the screen shows the units you entered.

**Ratios (13, every year):** gross margin, operating margin, net margin, ROE,
ROA, current ratio, debt/equity, interest coverage, DSO days, DIO days, asset
turnover, cash conversion (CFO/NI), free cash flow. ROE, ROA and asset turnover
use average balances (current + prior year) / 2; year 1 uses its ending balance.

**Trends:** year-on-year growth for every line item, plus CAGR of Revenue and
Net Income. CAGR uses the number of years in the sheet minus one (a 4-year sheet
gives a 3-year CAGR). Growth and CAGR show "n/a" when the starting or prior
value is zero or negative, because a percentage on a negative base misleads.

**Scores (every year):**

- **Altman Z uses book equity, not market value.** Z = 1.2 WC/TA + 1.4 RE/TA +
  3.3 EBIT/TA + 0.6 Equity/TL + 1.0 Sales/TA. Safe above 3.0, grey from 1.8 to
  3.0, distress below 1.8. This is stated on screen and here.
- **Piotroski F** from year 2 onward, always 0 to 9. Nine tests: ROA positive;
  operating cash flow positive; ROA up; operating cash flow above net income;
  debt/assets down; current ratio up; share count not increased; gross margin
  up; asset turnover up.
- **Beneish M** (extension): 8-variable model using 7 variables because SG&A is
  not in the 20-row layout; **SGAI is held at 1.0 (neutral)**, stated on screen
  and here. M above -1.78 is the usual warning line for possible manipulation;
  treat it as a prompt to investigate, not proof.
- **DuPont ROE** (extension): net margin x asset turnover x equity multiplier
  (average total assets / average equity).

**Red flags: the 9 rules, with the threshold in each message:**

| Rule | Threshold |
|---|---|
| DSO up | receivables days more than 15% above last year |
| DIO up | inventory days more than 20% above last year |
| Cash conversion | CFO/NI below 0.8x in a profit year (a loss year is skipped so a negative ratio cannot mislead) |
| Current ratio | below 1.0 |
| Interest coverage | below 3.0x |
| Gross margin down | fall of more than 3 points vs last year |
| Free cash flow turned negative | below zero after being zero or positive last year |
| Receivables outgrowing revenue | receivables growth more than 1.25x revenue growth |
| Altman Z | below 1.8 (distress zone) |

Each fired flag shows the value that fired it and the plain-English message with
its threshold.

**Excel report download:** `Statements`, `Ratios`, `YoY growth`, `Scores`,
`Red flags` sheets. Numbers match the engine values on screen (full precision,
NaN stored as blank, never the text "nan").

**Not valid for these industries:** banks, insurers and utilities with high debt
by design. Banks and insurers have no COGS or inventory, so margins, DSO, DIO
and Altman Z do not mean what they mean for a manufacturer or retailer.
Utilities carry high debt by design because their cash flows are regulated and
steady, so debt/equity and interest coverage look weak even when the utility is
healthy. The tab shows this warning above the inputs.

**Maths stays pure.** All ratios, scores, flags and Excel writing live in
`02_statement_engine/engine.py` with no network calls, so tests run offline.

### Real company runs (Yahoo Finance, 27 Dec 2026)

Both runs used the live ticker loader. Statements and Excel reports are saved
under `docs/proof/` (`ko_statements.csv`, `ko_statement_report.xlsx`,
`f_statements.csv`, `f_statement_report.xlsx`). Yahoo gives four fiscal years
(FY2022 to FY2025) for both.

**Coca-Cola (KO)**

- Revenue CAGR 3.7%, Net income CAGR 11.2%. Altman Z 2.40 (Grey) in FY2025.
  Piotroski F 7/9. Beneish M -2.36 (no strong signal).
- Flags fired: 1 of 9. **Cash conversion 0.57x (below 0.8x)**.
- Fair: the flag is real. Operating cash flow was $7.41B against net income of
  $13.11B in FY2025, so profit was not fully backed by cash that year (and cash
  conversion was also below 1.0 in FY2024). This is a fair prompt to read the
  cash-flow notes for one-offs or working-capital swings, not proof of a
  problem.
- False alarms: none of the 9 rules fired falsely. Altman Z stays Grey because
  it uses book equity (KO has large goodwill and buybacks that shrink book
  equity); Grey is not a flag, and the distress rule (below 1.8) did not fire.
  The DSO rule did not fire even though DSO is only 23 days, which is fair.

**Ford (F)** — the weaker company

- Revenue CAGR 5.8%. Net income CAGR is n/a because FY2022 was a loss year.
  Altman Z 0.77 (Distress) in FY2025. Piotroski F 2/9. Beneish M 1.36
  ("Possible manipulation" signal; see below).
- Flags fired: 3 of 9. **Interest coverage -6.9x** (below 3.0x); **gross margin
  down 7.5 points** (8.4% to 0.9%, more than 3 points); **Altman Z 0.77**
  (below 1.8, distress zone).
- Fair: interest coverage is fair because FY2025 operating income was negative
  (Ford lost money at the operating line, mainly from cost and EV/tariff
  pressure). The gross-margin drop is a true change in the reported numbers,
  though part of the low margin comes from how Yahoo groups cost of revenue for
  an automaker; still worth reading the filing.
- False alarms: Altman Z 0.77 is partly a false alarm. Ford runs a large captive
  finance arm (Ford Credit); its debt sits in Total Debt and Total Liabilities,
  so leverage looks extreme for a company that still generates positive cash.
  Altman Z was built for manufacturers and uses book equity, so it overstates
  distress for a finance-heavy automaker. Beneish M 1.36 is also likely a false
  alarm: a loss year distorts total accruals and the other inputs, and
  "Possible manipulation" is only a prompt to investigate, not one of the 9
  red flags. Cash conversion was correctly skipped because FY2025 was a loss
  year; before the guard, a negative CFO/NI of -2.60x would have fired a
  meaningless "weak earnings quality" flag. No DSO flag fired even though DSO
  is 126 days, because it did not rise more than 15% from the prior year.

## Run the website (local)

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

`streamlit_app.py` at the repo root runs the app in
`01_research_terminal/app.py`. You can also run the app folder file by hand:
`streamlit run 01_research_terminal/app.py`.

Your browser opens at `http://localhost:8501`. Type a ticker, add peers, move the
sliders. Each change re-runs the valuation.

### One-click start

- Windows: double-click `run_windows.bat`.
- macOS or Linux: run `bash run_mac_linux.sh`.

These make the virtual environment, install the requirements, and open the
browser. The first run takes a few minutes. Later runs start at once.

## Run on Streamlit Community Cloud

Live app: <https://stock-research-analysis.streamlit.app/>

This repo runs on Streamlit Community Cloud, a service that hosts a Python app
on a free public address. To deploy your own copy, do these steps by hand.

1. Push the repo to GitHub. Keep `streamlit_app.py` at the repo root. The repo
   can be private if your GitHub account allows private repos on Streamlit
   Community Cloud.
2. Make sure `requirements.txt` is at the repo root and `.streamlit/secrets.toml`
   is not in the repo (`.gitignore` already blocks it).
3. Go to <https://share.streamlit.io> and sign in with GitHub.
4. Click **New app**.
5. Pick the repository, the branch (usually `main`), and the main file path:
   `streamlit_app.py`.
6. Open **Advanced settings > Secrets** and paste the key in TOML form:

   ```toml
   GROQ_API_KEY = "your-key-from-console.groq.com"
   ```

   The AI note and chat stay off if you skip this. The rest of the page still
   works, because all the market data sources are free and need no key.
7. Click **Deploy**. The first build takes a few minutes.

After that, each push to the branch rebuilds the app on its own. The saved
files below are rebuilt at run time, so they do not need to be in the repo.

## AI note and chat (Groq, optional)

The AI uses Groq, which is OpenAI-compatible. It calls
`https://api.groq.com/openai/v1` with the model `openai/gpt-oss-120b`. Make a
key at <https://console.groq.com/keys>.

The key is a server secret. It never goes in the browser, the repo or a static
file. The page sends a question to the Streamlit server; the server adds the key
and calls Groq. Streamlit runs all its code on the server, so the key stays in
that process.

```bash
cp .env.example .env          # then put the key after GROQ_API_KEY=
streamlit run streamlit_app.py
```

You can also set it in the environment:

```bash
export GROQ_API_KEY="..."
export GROQ_MODEL="openai/gpt-oss-120b"    # optional
```

On Streamlit Cloud, put `GROQ_API_KEY` in the app secrets instead. A value that
is already in the environment wins over `.env`. `.env` is not in git.

- Each visitor can send 10 AI chat messages a day. A small counter in
  `01_research_terminal/outputs/ai_usage.json` on the server holds the count, so
  a page reload does not reset it. The cap keeps one person from using up the
  shared daily limit.
- When Groq returns 429, the page says the AI is busy and to try again later.
- The note is cached for one hour per company. A chat answer is not cached.
- Every request sends only the data already on the page. The model has no
  market data feed of its own and does not search the web, so it can miss fresh
  news.
- The system prompt says the assistant is a research helper. It can explain the
  numbers and give a view, and it must say that this is not financial advice.

Without a key, the Investment case tab says the AI is off. The long or short
call, the score card and the backtest do not need a key.

## Run from the command line

```bash
cd 01_research_terminal
python terminal.py AAPL --peers MSFT,GOOGL,AMZN
python terminal.py --offline            # invented data, no internet
```

The command writes `outputs/price.png`, `outputs/football_field.png` and
`outputs/tear_sheet.md`, then prints the tear sheet and the sensitivity table.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

229 checks in ten files:

- `test_valuation.py`: DCF against a hand calculation, WACC weights,
  discounting direction, net debt, the WACC > terminal growth guard, comps
  median against an outlier, implied prices and zero denominators.
- `test_rules.py`: the long and short rules. A weak case cannot short a stable
  mega-cap (the Coca-Cola case), a fading mega-cap can be shorted, growing and
  shrinking brands score apart, size adds no points, the raw score still gives a
  call, sector and size classes, the backtest uses the same thresholds, macro
  headlines are not in the score card, the Groq AI note needs a key, the chat
  sends the rules and the page data, a 429 gets a plain message, and the daily
  per-visitor limit stops after the allowance and resets the next day.
- `test_sources.py`: the investor relations page reader, investor decks and
  the outlook sentences.
- `test_statement_engine.py` (Project 2): healthy sample has no flags;
  troubled sample has 6 flags; unbalanced sheet caught; missing row named;
  duplicate rows, text cells, blank cells, zero columns and negative Capex /
  Interest caught; hand-calculated ratio, Altman Z and CAGR checks; Piotroski
  always 0 to 9; every flag tested on both sides of its threshold; zero and
  negative denominators do not crash or leak `inf`; one-year and two-year
  sheets; Excel sheets open and match the engine; yfinance loader reproduces
  the sample from mock statements and names missing rows.

## Market inputs (update these, with a date)

Set in `01_research_terminal/terminal.py`. The website sliders override them for
one session.

| Input | Value | Source |
|---|---|---|
| Risk-free rate | 4.3% | FRED DGS10 (10-year Treasury), set 2026-12-13 |
| Equity risk premium | 5.0% | Assumption; check Damodaran's data page |
| Terminal growth | 2.5% | Assumption; keep at or below long-run GDP growth |
| Tax rate | 21% | US federal statutory |
| Cost of debt | 5.5% | Assumption |
| Growth path | 8%, 7%, 6%, 5%, 4% | Assumption; year 1 and fade are sliders |

## Files

```
streamlit_app.py   # root entry file: runs the app in 01_research_terminal
requirements.txt   # runtime packages, pinned
requirements-dev.txt  # adds pytest for local tests
.streamlit/
  config.toml      # theme colours and server settings for the cloud build
  secrets.toml.example  # the key names, empty; copy to secrets.toml to run local
01_research_terminal/
  valuation.py   # DCF, WACC, comps, ratios: pure functions, no network
  terminal.py    # data fetch, analysis, charts, tear sheet, CLI
  app.py         # Streamlit website
  report.py      # builds the PDF report with matplotlib
  model.py       # builds the Excel model with openpyxl
  thesis.py      # long/short case, news feed, market background
  rules.py       # sector classes, size classes, brand and stock trend rules
  ai_note.py     # Groq prompt, note and chat call (needs a server key)
  ai_limits.py   # per-visitor daily AI message limit
  backtest.py    # point-in-time backtest of the long/short rules
  source_benchmark.py  # times free data sources on real tickers
  data/
    big_backtest_cache.json  # saved big random backtest, shown on first load
  outputs/       # charts and tear sheet from the CLI
02_statement_engine/
  engine.py      # validation, 13 ratios, trends, Altman Z, Piotroski F,
                 # Beneish M, DuPont, 9 red flags, Excel writer: pure functions
  yf_loader.py   # converts yfinance statements to the 20-row input layout
tests/
  test_valuation.py
  test_rules.py
  test_sources.py
  test_statement_engine.py
```

## Live-data notes

- yfinance row labels change between versions. Every field tries a list of
  names, and EBITDA and free cash flow have fallbacks built from other rows.
- Missing values (no debt, no EBITDA) raise a clear message instead of a silent
  zero, except debt and cash, which default to zero.
- A negative or zero free cash flow stops the run. A DCF needs positive cash
  flow, so loss-making companies need another method.
- Not every company fits a DCF. Banks, insurers, holding companies, loss-making
  firms and companies with missing cash flow still load: the page shows prices,
  ratios and peer multiples, plus a note that says why the DCF is skipped.
  Example: PURR (Hyperliquid Strategies) has negative free cash flow.
- Beta from Yahoo is a raw regression figure and is noisy.
- The website caches the company for one minute and the peers for five minutes,
  so a reload shows a fresh quote. The page shows the time of the last price and
  states that Yahoo quotes can be up to 15 minutes old.

## Files built at run time (not in the repo)

The app writes only inside its own folder, `01_research_terminal/outputs/`. The
folder is in `.gitignore` and is made again on first use. A cloud rebuild starts
with an empty folder, so these are not saved between builds:

- `outputs/ai_usage.json`: the daily AI message count per visitor.
- `outputs/big_backtest_cache.json`: the last big random backtest the page ran.
  The page reads it first, so the result shows at once. When the file is
  missing, the page reads the saved copy in the repo
  (`01_research_terminal/data/big_backtest_cache.json`), so the last big test
  shows on the first load after a rebuild. Without either file the page still
  works; press the button to run the test.
- `outputs/price.png`, `outputs/football_field.png`, `outputs/tear_sheet.md`:
  made by the command line tool only, not by the website.

## Data sources, tested on real stocks

I ran every free source below on AAPL, MSFT, NVDA, JPM and XOM on 2026-12-13
and timed each call. Full results: [`docs/data_source_benchmark.md`](docs/data_source_benchmark.md).
Repeat the test with `.venv/bin/python 01_research_terminal/source_benchmark.py`.

| Source | Median time | Worked | Data |
|---|---|---|---|
| Yahoo Finance (`yfinance`) | 0.68 s | 5/5 | price, 5y history, all 3 statements, beta, shares, sector |
| Yahoo chart API | 0.07 s | 5/5 | price, volume, 1y history |
| CNBC quote | 0.12 s | 5/5 | price, change, market cap, P/E, EPS, dividend, 52w range |
| SEC EDGAR facts | 0.23 s | 5/5 | reported revenue, net income, debt, assets, cash flow |
| Nasdaq quote | 0.14 s | 5/5 | price, change, volume, market cap, EPS |
| Stooq | n/a | 0/5 | blocked by a JavaScript browser check |

Prices matched exactly across Yahoo, Yahoo chart, CNBC and Nasdaq, so the data
agrees. Yahoo is not the fastest call, but it is the only free source that gives
the price, all three statements, beta and shares in one place. A DCF needs all of
these, so Yahoo stays the main source. SEC EDGAR is a good cross-check for
reported numbers and needs no key.

## Data sources and the future

Main source: Yahoo Finance through `yfinance`. It is free and needs no key. It
is not an official API, so it can break when Yahoo changes its pages. The
versions in `requirements.txt` are pinned to the set tested on 2026-12-13, and
the code has fallbacks for changed row labels.

Paid or keyed providers are optional. Alpha Vantage and Polygon.io both work,
but their free keys are rate-limited (Alpha Vantage: 25 requests a day), and a
peers table needs one call per company. Add a key as a secret when you need a
backup source.

## What is not done yet

Project 3 (FP&A engine) from the guide is not built. Project 2 is built as the
Statement engine tab. Proof screenshots for Project 2 are in `docs/proof/`:
`statement-engine-*.png`.

## Ideas from your GitHub repos

Your forked repos that fit the next steps:

- `plotly.py`, `streamlit` — used here for the website.
- `yfinance` — used here for data.
- `fredapi` — pull the 10-year Treasury yield live instead of typing 4.3%. It
  needs a free FRED API key.
- `edgartools` — read SEC filings directly, so inputs come from the source.
- `OpenBB` — many data providers in one interface.
- `quantstats`, `Riskfolio-Lib`, `qlib`, `vectorbt` — for portfolio and
  backtest work later. They do not help this single-stock valuation.

Repos that would help this project but are not in your list yet:
`pandas-datareader` (alternate price sources), `scipy` (reverse DCF and Monte
Carlo), and `cachetools` or a simple disk cache if Yahoo rate-limits you.
- Congress trades + government contracts: the Investment case tab shows who bought or sold the stock in official STOCK Act reports (Pelosi and Khanna get their own line), whether Congress agrees with our Long/Short call, and the company's federal contract awards from USAspending.gov. Context only; it never changes the score.
