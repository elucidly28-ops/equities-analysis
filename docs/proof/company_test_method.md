# Whole-database page test — method

`docs/proof/company_test_results.csv` is the record of running every ticker in
`data/companies_us.csv` (4,490 companies) through the Streamlit app.

## What each ticker runs

1. **Real data snapshot.** `scripts/fetch_company_snapshots.py` calls
   `terminal.fetch_live(ticker, include_statements=True)` (Yahoo Finance price
   history, profile, analyst data, statements) and `yf_loader.from_statements`
   for every ticker, and saves one pickle under `/tmp/company_snaps/<ticker>.pkl`.
   A ticker with no price history (for example a delisted name) is saved as a
   load error, which is a valid result, not a test failure.
2. **Real page render.** `scripts/test_all_companies.py` starts the actual app
   with Streamlit `AppTest.from_file("streamlit_app.py")` and runs one full pass.
   Session state drives every ticker-taking tab:
   - header search: `stock=ticker`, `se_source="Yahoo Finance ticker"`,
     `se_ticker_in=ticker`, `se_ticker_btn=True` (Research terminal and its
     Overview / Investment case / Company / DCF / Sensitivity / Comps tabs);
   - Statement engine tab: `se_source="Yahoo Finance ticker"`, `se_ticker_in`;
   - Tier list tab: `tier_q=ticker`;
   - Equity graph, Backtest and Tear sheet render in the same app run;
   - the company list search box is also set to the ticker (`db_q`), so the new
     search/list view renders once per ticker.
3. **What is stubbed.** Only side network readers that are not part of the
   financial data path are replaced with their normal empty values (Wikipedia
   summary, investor page/materials, Google news, macro news, contracts,
   congress rows, the `^TNX` helper). `TH.market_context()` and
   `CG.fetch_congress_rows()` are fetched once per worker process. The snapshot
   above is returned by the patched `fetch_live`; everything else in the app
   runs unchanged.
4. **Result rules.**
   - `ok`: the app ran with no uncaught exception and showed a company.
   - `clear message`: a known, explained limitation was shown instead of a
     crash: no price history (delisted/wrong symbol), no statements for the
     Statement engine, or a ticker outside the saved 259-stock Tier list.
   - `unexpected error`: any Python exception in the app. The target is 0.
   - `reason` holds the short message or the exception text.

The test was run in chunks and combined with
`scripts/aggregate_company_results.py`. Fixed tickers were rerun into
`/tmp/rerun.jsonl`, which overrides their earlier rows.

## Bugs this test found and fixed

| Bug | Cause | Fix | Test |
| --- | --- | --- | --- |
| ABEO, ACET crashed in the Investment case tab | `rules.business_trend` divided by a zero prior-year revenue | Require `rev[-2] > 0` for the last-year change | `tests/test_rules.py` |
| ADBT crashed in the header | `year.iloc[-2]` when history had fewer than 2 years | Use `range_change(year)` | `tests/test_chart_dark.py` |
| CTRE crashed building the Tear sheet PDF | Matplotlib mathtext read `$...$` in a news headline | Escape `$` in `report.Doc.text` | `tests/test_report_thesis.py` |
| CTSO crashed in DCF/valuation | Yahoo returned `"Infinity"` strings for P/E | Sanitize numeric fields to `float`/`None` in `fetch_live`; `_finite` guards in `thesis` | `tests/test_report_thesis.py` |
| App crash when macro/sector news had no keys | Direct indexing of optional keys | `.get("macro") or []` / `.get("sector") or []` | `tests/test_report_thesis.py` |
| Company list “Open this company” button crashed | Callback wrote `st.query_params["stock"]`, which is bound to the header search widget | Set `st.session_state["stock"]` only; Streamlit updates the URL | observed on the live app; `tests/test_companies.py` checks the callback source |

## Live UI checks (after deploy)

Checked on `https://stock-research-analysis.streamlit.app/` in a browser:
search `Berkshire` → pick `BRK-B` → `Open this company` loads Berkshire Hathaway;
search `Coca-Cola` shows 3 matches (CCEP, COKE, KO) in a dark-mode-safe table;
the dark switch gives dark surfaces and light text with no white boxes; the
document scroll width equals the viewport at 1440 px and 390 px. Screenshots:
`company-db-1440-light.png`, `company-db-1440-dark.png`,
`company-db-390-dark.png`.

## Limits

Yahoo Finance can rate-limit the snapshot fetch. A ticker that failed with a
rate-limit message (“No price history”, 401, 429) was refetched later rather
than being counted as a valid “no price history” result.
