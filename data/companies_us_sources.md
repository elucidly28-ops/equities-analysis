# US company database sources

Built on 2026-12-27 by `scripts/build_companies_us.py`.

| List | URL | Rows read | Rows kept before dedupe | Notes |
|---|---|---:|---:|---|
| S&P 500 | https://en.wikipedia.org/wiki/List_of_S%26P_500_companies | 503 | 503 | Wikipedia constituents table |
| Russell 2000 | https://portfolio-terminal.com/etf/iwm/holdings.csv | 1969 | 1963 | iShares IWM holdings CSV, dated 2026-12-24. Direct URL https://www.ishares.com/us/products/239710/ishares-russell-2000-etf/latest-holdings.csv returned HTTP 403 from this network (Akamai); this public mirror republishes the same iShares file. |
| NASDAQ | https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt | 5587 | 3382 | Nasdaq Trader symbol directory; 1 file-creation time line removed and listed in the skip file |
| Exchange lookup | https://www.sec.gov/files/company_tickers_exchange.json | 10314 | n/a | SEC company_tickers_exchange.json, used only for the exchange column |

## Result

- `data/companies_us.csv`: **4490** unique tickers.
- `data/companies_us_skipped.csv`: **2210** dropped rows with the reason.
- Source combinations: {"NASDAQ": 2024, "Russell 2000; NASDAQ": 1201, "Russell 2000": 762, "S&P 500": 345, "S&P 500; NASDAQ": 158}
- Tickers in both S&P 500 and Russell 2000, or in either and NASDAQ, are deduped and list every source in `sources`.
- Dots became dashes for Yahoo (BRK.B -> BRK-B, BF.B -> BF-B).
- Dropped: test issues, the Nasdaq file-creation line, warrants, rights, units, preferred/depositary shares, notes/bonds, when-issued lines, contingent-value/restricted lines, ETFs/funds, shell/blank-check names, and symbols with `$` or `^` or characters Yahoo cannot load.
- Blank/unnamed and duplicate CVR lines in the IWM file are skipped.
