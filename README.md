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

## US company database (whole market)

The app carries a saved US company list at `data/companies_us.csv` with
**4,490 unique tickers**. It merges three public lists, deduped by Yahoo
ticker:

- **S&P 500** (503 rows): Wikipedia, "List of S&P 500 companies" constituents
  table, downloaded 2026-12-27.
- **Russell 2000** (1,969 rows): iShares IWM holdings CSV dated 2026-12-24.
  The direct iShares URL returned HTTP 403 from the build network, so the same
  public file is read from the Portfolio Terminal mirror; both URLs are in
  `data/companies_us_sources.md`.
- **NASDAQ** (5,587 rows including one file-creation line): Nasdaq Trader
  symbol directory `nasdaqlisted.txt`, downloaded 2026-12-27.

Columns are `ticker`, `company_name`, `sources`, `exchange`. Dots became
dashes for Yahoo (`BRK.B` -> `BRK-B`, `BF.B` -> `BF-B`). The clean removes
test issues, the Nasdaq file-creation line, warrants, rights, units, preferred
and depositary shares, notes and bonds, when-issued lines, contingent-value and
restricted lines, ETFs/funds and shell/blank-check names, plus symbols with
`$` or `^`. `data/companies_us_skipped.csv` lists every dropped row with its
reason. `data/companies_us_sources.md` records each URL, download date and row
count. Rebuild with `python scripts/build_companies_us.py`.

In the app:

- The header search tries Yahoo first and falls back to the saved list, so a
  small or newly listed ticker can still be found.
- A **US company list** expander under the header has a ticker/name search box,
  a picker and an **Open this company** button, plus a company table with
  ticker, name, exchange and source lists. Type a ticker or name and press
  Enter. The existing search input still works as before.

### Every-company page test

The proof file is `docs/proof/company_test_results.csv` with columns `ticker`,
`list`, `result` and `reason` for every ticker in the database. The harness
runs the real Streamlit app with `streamlit.testing.v1.AppTest` for one full
render of all 10 tabs, while it also sets the header ticker, the Statement
engine ticker input and button, and the Tier list search box. Real Yahoo price,
statement, analyst and news data for each ticker come from a saved snapshot
fetched once per ticker; network-only side readers (Wikipedia, IR pages, Google
News, USAspending contracts) use their normal empty paths in the bulk pass and
were checked separately on real tickers. Each run records `ok`, `clear message`
(load stop, missing statement rows, or ticker not in the saved Tier list), or
`unexpected error` (an uncaught exception). The Backtest tab has no ticker
input; it is rendered on every run and its own full run is covered by the
existing backtest tests.

Final result over all **4,490 tickers**: **364 `ok`**, **4,126 clear message**
handled, **0 unexpected errors**. The full method and the bugs this test found
are in `docs/proof/company_test_method.md`. Live checks on the deployed app are
saved as `company-db-1440-light.png`, `company-db-1440-dark.png` and
`company-db-390-dark.png` in `docs/proof/`.

## Project 2: Statement engine (tab)

Open the **Statement engine** tab (the 10th tab). It takes one sheet with line
items as rows and fiscal years as columns, oldest to newest. 20 rows are
required: Revenue, COGS, Operating Income, Interest Expense, Net Income,
Depreciation, Cash, Receivables, Inventory, Current Assets, PP&E, Total Assets,
Current Liabilities, Total Debt, Total Liabilities, Equity, Retained Earnings,
Shares, Operating Cash Flow, Capex. Capex and Interest Expense are positive
numbers. All lines must use the same units. One optional 21st row, **SG&A**,
can be added to make the Beneish M-score full (all 8 variables). The 20 required
rows stay required.

Row names are matched without case or surrounding spaces. Unknown rows and a
whitespace-only row name are ignored. CSV files may have a BOM or semicolon
separators; an empty CSV stops with a plain message. For XLSX, the loader picks
the sheet with the most recognised line items, so sheet order does not matter
and a second junk sheet is ignored. Duplicate year columns and duplicate line
items are errors.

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

**Validation runs first.** All 20 required rows must exist (the error names the
missing rows). Every cell must be a number: a blank or text cell stops the run
and names the row and year, because a blank silently disables rules. Total
Assets must equal Total Liabilities + Equity within 1% for every year. The
boundary is explicit: a gap of 0.99% or exactly 1.00% of Total Assets passes;
1.01% fails. Total Assets must be positive (so an all-zero year column is
rejected), and Capex and Interest Expense cannot be negative. On any failure
the tab stops with a message and computes no ratios.

**Units are never guessed.** An always-visible note on the tab says that every
line must use the same unit (for example all in millions or all in thousands),
that ratios do not depend on the unit, and that Free cash flow stays in the
unit entered. If the balance check fails, check for mixed units first.

**Ratios (13, every year):** gross margin, operating margin, net margin, ROE,
ROA, current ratio, debt/equity, interest coverage, DSO days, DIO days, asset
turnover, cash conversion (CFO/NI), free cash flow. ROE, ROA and asset turnover
use average balances (current + prior year) / 2; year 1 uses its ending balance.
A ratio that cannot be computed shows **"n/a (reason)"** on screen, never NaN,
inf or a bare 0.0. For example: zero or negative revenue gives "revenue is not
positive" for margins, DSO and asset turnover; zero COGS gives "COGS is zero" for
DIO; zero current liabilities gives "current liabilities are zero"; zero equity
gives "equity is zero" for debt/equity; zero interest gives "interest expense is
zero" for coverage; zero inventory gives a true 0 days (shown as "0 days").

**DSO and DIO use 365 days every year, including 52/53-week fiscal years.** The
tab and this README state that convention. A company's own report on a 364-day
year differs by about 1 day (see the COST check below).

**Trends:** year-on-year growth for every line item, plus CAGR of Revenue and
Net Income. CAGR uses the elapsed fiscal years between the first and last
column, so a 4-year sheet and a 4-year span with a gap both count as 4 years.
A gap year breaks YoY growth (shown as n/a) and is skipped for YoY rules and
scores. Growth and CAGR show "n/a" when the starting or prior value is zero or
negative, because a percentage on a negative base misleads.

**Scores (every year):**

- **Altman Z uses book equity, not market value.** Z = 1.2 WC/TA + 1.4 RE/TA +
  3.3 EBIT/TA + 0.6 Equity/TL + 1.0 Sales/TA. Safe above 3.0, grey from 1.8 to
  3.0, distress below 1.8. This is stated on screen and here.
- **Piotroski F** from year 2 onward, always 0 to 9. Nine tests: ROA positive;
  operating cash flow positive; ROA up; operating cash flow above net income;
  debt/assets down; current ratio up; share count not increased; gross margin
  up; asset turnover up.
- **Beneish M** (extension): uses all 8 variables when the optional **SG&A** row
  is present (SGAI is calculated from SG&A and revenue). When SG&A is absent it
  falls back to **SGAI = 1.0 (neutral)**, and the screen and this README say so.
  The loader adds SG&A from Yahoo when Yahoo has a selling, general and
  administrative line, so real ticker pulls for KO, F, MSFT, COST and MCD use all
  8 variables. M above -1.78 is the usual warning line for possible manipulation;
  treat it as a prompt to investigate, not proof. A loss year does not crash the
  score, and missing Share data does not change it. Piotroski test 7 (share count
  did not increase) needs a positive share count in both years, so Shares = 0
  never scores a fake point.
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

All 9 rules are checked for **every year** in the sheet; year-over-year rules
need an immediately prior fiscal year. Each fired flag shows the year it fired
in, the value that fired it and the plain-English message with its threshold. A
short line on the tab lists the rows each rule uses: DSO = Receivables and
Revenue; DIO = Inventory and COGS; cash conversion = Operating Cash Flow and Net
Income; current ratio = Current Assets and Current Liabilities; interest
coverage = Operating Income and Interest Expense; gross margin = Revenue and
COGS; free cash flow = Operating Cash Flow and Capex; receivables growth =
Receivables and Revenue; Altman Z = Current Assets, Current Liabilities,
Retained Earnings, Operating Income, Total Assets, Equity, Total Liabilities
and Revenue.

**Excel report download:** `Statements`, `Ratios`, `YoY growth`, `Scores`,
`Red flags` sheets. Numbers match the engine values on screen (full precision;
undefined numeric cells are blank, never the text "nan"; the Red flags sheet
has a `Year` column; every sheet has a named header row). Numbers are stored as
numbers, not text. Screen-only "n/a (reason)" notes become blanks in numeric
cells, and the score labels carry the same values and signals as the screen.

**Not valid for these industries:** banks, insurers and utilities with high debt
by design. Banks and insurers have no COGS or inventory, so margins, DSO, DIO
and Altman Z do not mean what they mean for a manufacturer or retailer.
Utilities carry high debt by design because their cash flows are regulated and
steady, so debt/equity and interest coverage look weak even when the utility is
healthy. The tab shows this warning above the inputs.

**Maths stays pure.** All ratios, scores, flags and Excel writing live in
`02_statement_engine/engine.py` with no network calls, so tests run offline.

### Real company runs (Yahoo Finance, 27 Dec 2026)

Eight real tickers of different shapes (KO, F, JPM, MET, MCD, MSFT, AAPL and
COST) plus one invalid ticker were pulled with the live `yf_loader`. Each one either loaded with statements that pass every
check or stopped with a plain message. None showed a traceback, and none
produced a silent wrong number. Saved proof files are under `docs/proof/`:
`ko_statements.csv`, `ko_statement_report.xlsx`, `f_statements.csv`,
`f_statement_report.xlsx`, `cost_statements.csv`.

| Ticker | Shape | Result | What happened |
|---|---|---|---|
| KO | Normal industrial | Loaded | FY2022-FY2025, 21 rows including SG&A, balance ties. Full Beneish M -2.36; Altman Z 2.40 (Grey) FY2025; Piotroski 7/9. 3 flags across years (see below). |
| F | Loss-making | Loaded | FY2022-FY2025, 21 rows including SG&A, balance ties. Full Beneish M 1.36 (warning); Altman Z 0.77 (Distress) FY2025; Piotroski 2/9; Net income CAGR n/a (FY2022 loss). 7 flags across years (see below). |
| JPM | Bank | Stopped, plain message | Missing rows: COGS, Operating Income, Inventory, Current Assets, Current Liabilities, Capex. The tab names them and computes no ratios. Banks have no COGS or inventory, so this engine is not valid for them. |
| MET | Insurer | Stopped, plain message | Missing rows: COGS, Inventory, Current Assets, Current Liabilities, Capex. No ratios computed. Insurers are not valid for this engine. |
| MCD | Negative book equity | Loaded | FY2022-FY2025, 21 rows; Equity is -$6.00B, -$4.71B, -$3.80B, -$1.79B and the balance still ties each year. Full Beneish M -2.62 FY2025; Altman Z 2.76 (Grey) FY2025; 2 flags: receivables outgrowing revenue FY2023, current ratio below 1.0 FY2025. No crash, no silent wrong number. |
| MSFT | Different fiscal year end (30 June) | Loaded | FY2023-FY2026, 21 rows including SG&A, balance ties. Full Beneish M -2.62 FY2026; 2 flags: receivables outgrowing revenue FY2025, DIO up >20% FY2026. |
| AAPL | Different fiscal year end (extra check) | Stopped, plain message | Yahoo leaves Revenue, COGS and other lines blank in FY2022 and Interest Expense blank in FY2024-FY2026. The tab names the blank cells and computes no ratios rather than guessing. |
| COST | 52/53-week retailer | Loaded | FY2023-FY2026, 21 rows; used for the DSO/DIO convention check below. |
| ZZZZZZ | Invalid ticker | Stopped, plain message | "Yahoo Finance returned no statements for ZZZZZZ. Check the ticker symbol; it may be wrong, delisted or not covered." |

**Coca-Cola (KO)**

- Revenue CAGR 3.7%, Net income CAGR 11.2%. Altman Z 2.40 (Grey) in FY2025.
  Piotroski F 7/9. Beneish M -2.36 (no strong signal). The uploaded 20-row CSV
  uses SGAI = 1.0; the live ticker pull has the SG&A row and also gives -2.36
  when all 8 variables are used.
- Flags across all years: **3 flag-years**. FY2024: cash conversion 0.64x
  (below 0.8x) and receivables grew 5% while revenue grew 3% (more than 1.25
  times as fast); FY2025: **cash conversion 0.57x**. The latest-year count is 1.
- Fair: the cash-conversion flag is real. Operating cash flow was $7.41B
  against net income of $13.11B in FY2025, so profit was not fully backed by
  cash that year (and cash conversion was also below 1.0 in FY2024). This is a
  fair prompt to read the cash-flow notes for one-offs or working-capital
  swings, not proof of a problem. The FY2024 receivables flag is mild but true
  in the reported numbers: receivables grew a little faster than sales.
- False alarms: none of the 9 rules fired falsely. Altman Z stays Grey because
  it uses book equity (KO has large goodwill and buybacks that shrink book
  equity); Grey is not a flag, and the distress rule (below 1.8) did not fire.
  The DSO rule did not fire even though DSO is only 23 days, which is fair.

**Ford (F)** — the weaker company

- Revenue CAGR 5.8%. Net income CAGR is n/a because FY2022 was a loss year.
  Altman Z 0.77 (Distress) in FY2025. Piotroski F 2/9. Beneish M 1.36
  ("Possible manipulation" signal; see below). The uploaded 20-row CSV uses
  SGAI = 1.0; the live ticker pull uses all 8 variables and also gives 1.36.
- Flags across all years: **7 flag-years**. Altman Z in the distress zone in
  FY2022 (1.09), FY2023 (1.07), FY2024 (1.06) and FY2025 (0.77); receivables
  grew 7% while revenue grew 5% in FY2024; FY2025 **interest coverage -6.9x**
  and **gross margin down 7.5 points** (8.4% to 0.9%). The latest-year count is
  3.
- Fair: interest coverage is fair because FY2025 operating income was negative
  (Ford lost money at the operating line, mainly from cost and EV/tariff
  pressure). The gross-margin drop is a true change in the reported numbers,
  though part of the low margin comes from how Yahoo groups cost of revenue for
  an automaker; still worth reading the filing.
- False alarms: Altman Z is partly a false alarm. Ford runs a large captive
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

### KO hand check (FY2025, `docs/proof/ko_statements.csv`)

USD, 20 rows, no SG&A. Every ratio below was recomputed by hand from the CSV
with plain arithmetic and compared with the engine; the difference is 0.00e+00
for all 13. Average equity = (34,275 + 26,372) / 2 = 30,323.5; average total
assets = (104,816 + 100,549) / 2 = 102,682.5 (all in $ millions).

| Ratio | Hand arithmetic | Value |
|---|---|---|
| Gross margin | 1 - 18,397 / 47,941 | 0.616257 (61.6%) |
| Operating margin | 14,911 / 47,941 | 0.311028 (31.1%) |
| Net margin | 13,107 / 47,941 | 0.273399 (27.3%) |
| ROE | 13,107 / 30,323.5 | 0.432239 (43.2%) |
| ROA | 13,107 / 102,682.5 | 0.127646 (12.8%) |
| Current ratio | 31,044 / 21,281 | 1.458766x |
| Debt/Equity | 45,492 / 34,275 | 1.327265x |
| Interest coverage | 14,911 / 1,654 | 9.015115x |
| DSO (days) | 3,038 / 47,941 x 365 | 23.129889 |
| DIO (days) | 4,425 / 18,397 x 365 | 87.792847 |
| Asset turnover | 47,941 / 102,682.5 | 0.466886x |
| Cash conversion (CFO/NI) | 7,408 / 13,107 | 0.565194x |
| Free cash flow | 7,408 - 2,112 | 5,296 ($ millions) = 5,296,000,000 |

### DSO/DIO on a 52/53-week company (COST)

COST is a 52/53-week retailer; Yahoo labels its fiscal year end 31 August 2026
(the year ends on the Sunday nearest the end of August/start of September). Its
saved statements are in `docs/proof/cost_statements.csv`. The engine always
uses 365 days, and the tab and this README say so:

- FY2026: Revenue 303,154; Receivables 3,959; COGS 264,279; Inventory 19,324
  ($ millions). DSO = 3,959 / 303,154 x 365 = **4.7667 days**; with 364 days it
  would be 4.7536 (0.013 days lower). DIO = 19,324 / 264,279 x 365 = **26.6887
  days**; with 364 days it would be 26.6156 (0.073 days lower).
- FY2025: DSO = **4.2476 days** (364 days: 4.2360); DIO = **27.5645 days**
  (364 days: 27.4890).

The 365-day convention keeps years comparable across companies and changes
these day counts by less than 0.1 day for COST.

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

275 checks in 16 test files (254 `def test_` functions; some are
parametrized):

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
- `test_statement_engine_round2.py` (Project 2, round 2): empty/BOM/semicolon
  CSV, XLSX wrong sheet order and junk sheet, case-insensitive and whitespace
  row names, duplicate years, text columns, all-zero year, gap years, 60-year
  sheet; balance at 0.99%, exactly 1.00% and 1.01%; zero/negative revenue, zero
  COGS, gross profit, equity, interest, current liabilities and inventory;
  prior receivables zero; loss year; no NaN/inf/bare 0.0 on screen and a reason
  for every n/a; Shares = 0 gets no fake Piotroski point; Beneish partial and
  full SG&A paths; flags in earlier years; Excel parity sheet by sheet for KO,
  F and the troubled sample; loader SG&A mapping and invalid ticker messages.
- `test_companies.py`: the saved US company CSV has all three source lists,
  unique Yahoo-form tickers and no test/ETF/warrant rows; the skip list has
  reasons; ticker/name search puts exact matches first; the app has the search
  box, the Open button callback and the dark-mode company table.
- `test_report_thesis.py`: PDF dollar signs are escaped; Yahoo `"Infinity"`
  strings do not crash the thesis; missing macro/sector news keys show nothing.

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
data/companies_us.csv          # 4,490 US tickers from S&P 500, IWM and NASDAQ
data/companies_us_skipped.csv  # dropped rows with the reason
data/companies_us_sources.md   # URLs, download dates and row counts
scripts/build_companies_us.py  # rebuild the company CSV
scripts/fetch_company_snapshots.py  # real Yahoo snapshots for the page test
scripts/test_all_companies.py  # AppTest page render for every ticker
scripts/aggregate_company_results.py  # writes the proof CSV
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
  companies.py   # load, search and present the saved US company list
  data/
    big_backtest_cache.json  # saved big random backtest, shown on first load
  outputs/       # charts and tear sheet from the CLI
02_statement_engine/
  engine.py      # validation, 13 ratios, trends, Altman Z, Piotroski F,
                 # Beneish M, DuPont, 9 red flags, Excel writer: pure functions
  yf_loader.py   # converts yfinance statements to the 20 required rows plus
                 # optional SG&A when Yahoo has it
tests/
  test_valuation.py
  test_rules.py
  test_sources.py
  test_statement_engine.py
  test_statement_engine_round2.py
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
