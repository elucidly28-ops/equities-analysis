"""US company database and the app's company search/list view."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

import companies as CO

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "data" / "companies_us.csv"
SKIP = ROOT / "data" / "companies_us_skipped.csv"
NOTE = ROOT / "data" / "companies_us_sources.md"


def test_database_has_all_three_sources_and_is_deduped():
    df = CO.load()
    assert len(df) >= 4400, f"only {len(df)} companies"
    assert list(df.columns) == ["ticker", "company_name", "sources", "exchange"]
    assert df["ticker"].is_unique
    assert not (df["ticker"] == "").any()
    assert df["company_name"].str.len().gt(0).all()
    assert df["exchange"].str.len().gt(0).all()
    joined = " | ".join(df["sources"])
    assert "S&P 500" in joined and "Russell 2000" in joined and "NASDAQ" in joined
    assert df["sources"].str.contains("S&P 500").sum() == 503
    assert df["sources"].str.contains("Russell 2000").sum() >= 1900
    assert df["sources"].str.contains("NASDAQ").sum() >= 3300
    # Cross-listed names are one row with every list recorded.
    assert df["sources"].str.contains(";").sum() > 250


def test_yahoo_ticker_forms_and_no_bad_symbols():
    df = CO.load()
    bad = [t for t in df["ticker"] if not re.fullmatch(r"[A-Z][A-Z0-9-]{0,6}", t)]
    assert bad == []
    assert not df["ticker"].str.contains(r"[.$^]").any()
    # BRK.B and BF.B are BRK-B and BF-B for Yahoo.
    assert "BRK-B" in set(df["ticker"]) and "BF-B" in set(df["ticker"])
    assert "BRK.B" not in set(df["ticker"]) and "BF.B" not in set(df["ticker"])
    assert {"KO", "F", "JPM", "MCD", "MSFT", "AAPL", "PFBC"} <= set(df["ticker"])


def test_skip_list_has_reasons_and_drops_units_warrants_etfs_tests():
    sk = pd.read_csv(SKIP, dtype=str).fillna("")
    assert len(sk) > 0
    assert {"ticker", "source", "name", "reason"} <= set(sk.columns)
    assert (sk["reason"].str.len() > 0).all()
    reasons = " | ".join(sk["reason"].unique()).lower()
    for word in ("test issue", "warrant", "unit", "right", "preferred", "etf"):
        assert word in reasons, word
    # The Nasdaq file-creation line is dropped and has its own skip reason.
    creation = sk[sk["reason"].str.lower() == "file creation time line"]
    assert len(creation) == 1
    assert "File Creation Time" in creation.iloc[0]["name"]
    assert not any("File Creation Time" in str(n) for n in CO.load()["company_name"])


def test_source_note_records_urls_dates_and_counts():
    text = NOTE.read_text(encoding="utf-8")
    assert "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies" in text
    assert "https://portfolio-terminal.com/etf/iwm/holdings.csv" in text
    assert "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt" in text
    assert "2026-12-27" in text
    assert "4490" in text or str(len(CO.load())) in text


def test_search_finds_by_ticker_or_name_and_puts_exact_first():
    df = CO.load()
    hit = CO.search(df, "BRK.B")
    assert hit.iloc[0]["ticker"] == "BRK-B"
    hit = CO.search(df, "coca-cola")
    assert "KO" in set(hit["ticker"])
    hit = CO.search(df, "Palo Alto")
    assert len(hit) >= 1 and hit["company_name"].str.contains("Palo", case=False).any()
    assert CO.search(df, "").empty
    assert CO.search(df, "zzzzzz-not-a-company").empty
    assert len(CO.search(df, "a", limit=5)) == 5


def test_load_bad_path_is_empty_not_an_error(tmp_path):
    df = CO.load(tmp_path / "missing.csv")
    assert df.empty
    assert list(df.columns) == ["ticker", "company_name", "sources", "exchange"]


def test_display_table_columns():
    df = CO.load()
    shown = CO.display(CO.search(df, "KO", limit=1))
    assert list(shown.columns) == ["Ticker", "Company", "Exchange", "Lists"]
    assert shown.iloc[0]["Ticker"] == "KO"


def test_as_match_shape_matches_yahoo_result():
    m = CO.as_match({"ticker": "KO", "company_name": "Coca-Cola", "exchange": "NYSE"})
    assert m == {
        "symbol": "KO", "name": "Coca-Cola", "exchange": "NYSE",
        "kind": "stock", "sector": "", "industry": "",
    }


def test_app_has_company_search_box_and_list_view():
    src = (ROOT / "01_research_terminal" / "app.py").read_text(encoding="utf-8")
    assert "import companies as CO" in src
    assert "US company list" in src
    assert "Find by ticker or company name" in src
    assert "Open this company" in src
    # The search widget is bound to query-params; setting the query parameter
    # in the button callback raised StreamlitAPIException.
    assert 'st.query_params["stock"] = tkr' not in src
    assert 'st.session_state["stock"] = tkr' in src
    assert "CO.search(_db, query" in src  # header search fallback to saved list
    # The list is an HTML table so it goes dark with the rest of the page.
    assert "class='db-table'" in src
    assert ".db-table td { color: #e6edf3 !important;" in src
    assert "[data-testid=\"stExpander\"] summary { background-color: transparent !important; }" in src
    # Missing macro/sector keys must show nothing, not raise.
    assert 'news_macro.get("macro") or []' in src
    assert 'news_macro.get("sector") or []' in src
