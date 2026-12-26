# Proof table: 48 review items

| # | File | Change | Proof |
|---|------|--------|-------|
| 1 | app.py | doc loop variable renamed docs->doc | 9 stocks open without error |
| 2 | app.py, terminal.py | sliders passed into analyse, not globals | A rf=8% value 101.96, B rf=4% value 165.19 |
| 3 | terminal.py | fx_rate converts statements | TSMC/Toyota/Novo P/E match Yahoo |
| 4 | terminal.py, thesis.py | safe_beta + unreliable DCF scores 0 | Shell DCF 1026->230 |
| 5 | rules.py, app.py | SHORT_SCORE in good market; Strong/Neutral/Weak | verdicts vary |
| 6 | backtest.py | real_price for valuation | values match real column |
| 7 | backtest.py | ^SP500TR dividends | S&P 212% vs 173% |
| 8 | backtest.py, tests | random avoids earn 0 | verdict luck; test updated |
| 9 | app.py | avg calls from stats all | card shows real average |
| 10 | terminal.py | impliedSharesOutstanding | 5 companies real size |
| 11 | terminal.py | yahoo_info retries 3x | no half-empty answers |
| 12 | terminal.py, app.py | search lets errors through | second try finds company |
| 13 | app.py | tab CSS scroll | tabs 14px |
| 14 | thesis.py | loss makers score -1 | Rivian +3 -> -1 |
| 15 | backtest.py | annual_row newest year + debt tags | real sales, debt found |
| 16 | app.py | preset guard | presets set own dates |
| 17 | terminal.py | ThreadPoolExecutor + timeout | 101s -> 6s |
| 18 | rules.py | trust Yahoo type first | 7 companies are companies |
| 19 | backtest.py | BIG_CACHE_VERSION=2 + rerun | real run: 256 longs +72.3%, SP +91.7% |
| 20 | app.py, backtest.py | random seed + right vs S&P | 2 of 9 right |
| 21 | app.py | header on one row, 5 cards, CSS | app loads; chart lower |
| 22 | app.py | numbers wrap CSS | readable at 1024px |
| 23 | app.py | verdict card at top of case tab | card works (text below still long) |
| 24 | app.py | live 10y rate slider | starts 5.0% |
| 25 | terminal.py, app.py, model.py | usual_cash, own_growth | Humana 17 -> 494 |
| 26 | terminal.py, app.py | industry_peers; no peers for crypto | Coke gets PepsiCo |
| 27 | rankings.py | removed double debt division | rebuilt tiers S49 A110 B178 C77 D18 |
| 28 | backtest.py | sector map from rankings JSON | no sector differs |
| 29 | backtest.py, thesis.py | ten_minus_two FRED | 0.19 today |
| 30 | backtest.py | breadth tickers added | all 5 signs have values |
| 31 | thesis.py | news tone needs >=5 words | Apple score stable |
| 32 | app.py | AI note on button, cached by day | no calls on open |
| 33 | report.py, app.py | mono font table + peers key + verdict | columns line up |
| 34 | .devcontainer/devcontainer.json | python 3.13 | install works |
| 35 | app.py | chart y-axis range | fall/recovery visible |
| 36 | app.py | segmented range control + Day/Week/Month | buttons above chart |
| 37 | app.py | percent sliders | show 4.3% |
| 38 | app.py | delta_color off for WACC/view/news | no green arrow |
| 39 | app.py | loading message stays | until company ready |
| 40 | app.py | gray text #5E6877 + 12px labels | contrast 5.6:1 |
| 41 | app.py | peer chart cap + colors + labels | no giant bar |
| 42 | app.py | clickable tier rows | opens company |
| 43 | - | NOT DONE: multi-page nav needs splitting the app script and reworking tab state; report marks untested; risk to Tier tab/live site | not done |
| 44 | app.py | luck band width p95-p5 | result outside band |
| 45 | app.py | over +1000% wording | no gray quote |
| 46 | thesis.py, terminal.py, congress.py | bitcoin hidden, longName first, amount verdict | small fixes |
| 47 | app.py | dark CSS tick marks/knobs/line | visible in dark |
| 48 | app.py | st.info -> st.caption (4 spots) | gray lines |
