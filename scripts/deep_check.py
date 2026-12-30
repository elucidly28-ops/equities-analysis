"""Deep real-data fault hunt for the three pages.

Writes docs/proof/deep_check.md and saves frames into docs/proof/matrix/.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

FONTCONFIG = "/tmp/fonts/etc/fonts/fonts.conf"
SYSLIBS = "/tmp/syslibs/usr/lib/x86_64-linux-gnu"
os.environ.setdefault("FONTCONFIG_FILE", FONTCONFIG)
os.environ.setdefault("LD_LIBRARY_PATH", SYSLIBS)

import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import capture_proof_shots as CPS

from playwright.sync_api import sync_playwright

PROOF = Path("docs/proof")
MATRIX = PROOF / "matrix"
MATRIX.mkdir(parents=True, exist_ok=True)

TICKERS = ["AAPL", "MSFT", "KO"]
RANGES = ["1D", "5D", "1M", "YTD", "1Y", "5Y", "Max"]
RESEARCH_TABS = ["Investment case", "DCF", "Sensitivity", "Comps", "Tear sheet"]
TOOLS_TABS = ["Backtest", "Tier list", "Statement engine"]

lines = ["# Deep check", "", "ticker | page | item | result | fault", ""]


def log(ticker, page, item, status, fault=None):
    lines.append("%s | %s | %s | %s | %s" % (ticker, page, item, status, fault or "none"))



import re as _re
def bad_value(body):
    if "Traceback" in body:
        return "traceback"
    if "Yahoo did not answer" in body:
        return "yahoo_no_answer"
    if _re.search(r"\bNone\b", body):
        return "none_text"
    if _re.search(r"\bnan\b", body, _re.IGNORECASE):
        return "nan_text"
    if _re.search(r"\bNaN\b", body):
        return "nan_text"
    return None

def dark_or_fault(page):
    try:
        if CPS.is_dark(page):
            return None
    except Exception:
        pass
    return "darkmode"


def wait(page, t=8):
    time.sleep(t)
    try:
        CPS.wait_ready(page, timeout=60)
    except Exception as e:
        return str(e)
    return None


def main():
    base = "http://127.0.0.1:3000"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        for ticker in TICKERS:
            # ---- Overview 1440 ----
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            url = "%s/?stock=%s&theme=dark" % (base, ticker)
            page.goto(url, wait_until="domcontentloaded", timeout=120000)
            werr = wait(page, 8)
            df = CPS.force_dark(page)
            if not df:
                log(ticker, "overview", "force_dark", "FAIL", "darkmode")
            else:
                log(ticker, "overview", "force_dark", "PASS")
            # tabs
            try:
                tabs = page.evaluate("() => Array.from(document.querySelectorAll('[role=\"tab\"]')).map(e => (e.textContent||'').trim()).filter(Boolean)")
            except Exception as e:
                tabs = []
            if set(tabs) != {"Overview", "Company"}:
                log(ticker, "overview", "tabs", "FAIL", "tabs_mismatch:%s" % tabs)
            else:
                log(ticker, "overview", "tabs", "PASS")

            for r in RANGES:
                try:
                    page.get_by_text(r, exact=True).click(timeout=5000, no_wait_after=True)
                except Exception as e:
                    log(ticker, "overview", "chart %s" % r, "FAIL", "click:%s" % e)
                    continue
                time.sleep(10)
                body = ""
                try:
                    body = page.inner_text("body")
                except Exception:
                    body = ""
                f = bad_value(body)
                m = None
                for _ in range(5):
                    try:
                        m = CPS.chart_measure(page)
                        if m and (m.get("width") or 0) > 0:
                            break
                    except Exception as e:
                        m = None
                    time.sleep(2)
                if f is None:
                    if not m or not (m.get("width") or 0):
                        f = "no_measure"
                    else:
                        lastX = m.get("lastX"); width = m.get("width") or 0
                        if lastX is None or (width > 0 and lastX < width * 0.85):
                            f = "last_bar_not_right"
                status = "PASS" if f is None else "FAIL"
                log(ticker, "overview", "chart %s" % r, status, f)
                if ticker == "AAPL" and r == "Max":
                    try:
                        page.screenshot(path=str(MATRIX / "AAPL_max_1440.png"))
                    except Exception:
                        pass

            # light panels
            try:
                lp = CPS._light_panel_count(page)
                if lp > 0:
                    log(ticker, "overview", "light_panels", "FAIL", "light_panels=%d" % lp)
                else:
                    log(ticker, "overview", "light_panels", "PASS")
            except Exception as e:
                log(ticker, "overview", "light_panels", "FAIL", "check:%s" % e)

            if ticker == "AAPL":
                try:
                    page.screenshot(path=str(MATRIX / "AAPL_overview_390.png")) if False else None
                except Exception:
                    pass
            page.close()

        # ---- 390 overview for AAPL ----
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.goto("http://127.0.0.1:3000/?stock=AAPL&theme=dark", wait_until="domcontentloaded", timeout=120000)
        wait(page, 8)
        CPS.force_dark(page)
        # chart Max
        try:
            page.get_by_text("Max", exact=True).click(timeout=5000, no_wait_after=True)
            time.sleep(3)
        except Exception:
            pass
        try:
            page.screenshot(path=str(MATRIX / "AAPL_overview_390.png"))
        except Exception:
            pass
        page.close()

        for ticker in TICKERS:
            # ---- Research 1440 ----
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            url = "http://127.0.0.1:3000/research?stock=%s&theme=dark" % ticker
            page.goto(url, wait_until="domcontentloaded", timeout=120000)
            wait(page, 10)
            CPS.force_dark(page)
            try:
                tabs = page.evaluate("() => Array.from(document.querySelectorAll('[role=\"tab\"]')).map(e => (e.textContent||'').trim()).filter(Boolean)")
            except Exception:
                tabs = []
            if set(tabs) != set(RESEARCH_TABS):
                log(ticker, "research", "tabs", "FAIL", "tabs_mismatch:%s" % tabs)
            else:
                log(ticker, "research", "tabs", "PASS")

            for tabname in RESEARCH_TABS:
                try:
                    page.get_by_role("tab", name=tabname).click(timeout=5000, no_wait_after=True)
                except Exception as e:
                    log(ticker, "research", tabname, "FAIL", "click:%s" % e)
                    continue
                time.sleep(4)
                try:
                    CPS.wait_ready(page, timeout=60)
                except Exception as e:
                    pass
                body = ""
                try:
                    body = page.inner_text("body")
                except Exception:
                    body = ""
                f = bad_value(body)
                # blank table check: look for empty dataframes? heuristic: "No data" 
                if f is None and "No data" in body:
                    f = "no_data"
                status = "PASS" if f is None else "FAIL"
                log(ticker, "research", tabname, status, f)
                if ticker == "AAPL" and tabname == "DCF":
                    try:
                        page.screenshot(path=str(MATRIX / "AAPL_dcf_1440.png"))
                    except Exception:
                        pass
                if ticker == "KO" and tabname == "Comps":
                    try:
                        page.screenshot(path=str(MATRIX / "KO_comps_1440.png"))
                    except Exception:
                        pass

            try:
                lp = CPS._light_panel_count(page)
                if lp > 0:
                    log(ticker, "research", "light_panels", "FAIL", "light_panels=%d" % lp)
                else:
                    log(ticker, "research", "light_panels", "PASS")
            except Exception as e:
                log(ticker, "research", "light_panels", "FAIL", "check:%s" % e)
            page.close()

        for ticker in TICKERS:
            # ---- Tools 1440 ----
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            url = "http://127.0.0.1:3000/tools?stock=%s&theme=dark" % ticker
            page.goto(url, wait_until="domcontentloaded", timeout=120000)
            wait(page, 12)
            CPS.force_dark(page)
            try:
                tabs = page.evaluate("() => Array.from(document.querySelectorAll('[role=\"tab\"]')).map(e => (e.textContent||'').trim()).filter(Boolean)")
            except Exception:
                tabs = []
            if set(tabs) != set(TOOLS_TABS):
                log(ticker, "tools", "tabs", "FAIL", "tabs_mismatch:%s" % tabs)
            else:
                log(ticker, "tools", "tabs", "PASS")

            # Backtest tab (default) - run default preset
            try:
                page.get_by_role("tab", name="Backtest").click(timeout=5000, no_wait_after=True)
                time.sleep(2)
            except Exception:
                pass
            # run backtest default
            try:
                page.evaluate("() => { const b = Array.from(document.querySelectorAll('button')).find(x => (x.textContent||'').includes('Run the backtest')); if (b) b.click(); }")
            except Exception as e:
                log(ticker, "tools", "backtest_run", "FAIL", "click:%s" % e)
            else:
                time.sleep(12)
                body = ""
                try:
                    body = page.inner_text("body")
                except Exception:
                    body = ""
                f = bad_value(body)
                status = "PASS" if f is None else "FAIL"
                log(ticker, "tools", "backtest_default", status, f)
                if ticker == "AAPL":
                    try:
                        page.screenshot(path=str(MATRIX / "AAPL_backtest_1440.png"))
                    except Exception:
                        pass
            # old call date run
            try:
                # set first date input to 2020-01-01
                di = page.locator('input[type="date"]').first
                di.fill("2020-01-01")
                time.sleep(1)
                page.evaluate("() => { const b = Array.from(document.querySelectorAll('button')).find(x => (x.textContent||'').includes('Run the backtest')); if (b) b.click(); }")
                time.sleep(12)
                body = page.inner_text("body")
                f = bad_value(body)
                log(ticker, "tools", "backtest_old_date", "PASS" if f is None else "FAIL", f)
            except Exception as e:
                log(ticker, "tools", "backtest_old_date", "FAIL", "err:%s" % e)

            # Tier list tab
            try:
                page.get_by_role("tab", name="Tier list").click(timeout=5000, no_wait_after=True)
                time.sleep(2)
                page.evaluate("() => { const b = Array.from(document.querySelectorAll('button')).find(x => (x.textContent||'').includes('Refresh data')); if (b) b.click(); }")
                time.sleep(20)
                body = page.inner_text("body")
                f = bad_value(body)
                log(ticker, "tools", "tier_refresh", "PASS" if f is None else "FAIL", f)
            except Exception as e:
                log(ticker, "tools", "tier_refresh", "FAIL", "err:%s" % e)

            # Statement engine tab
            try:
                page.get_by_role("tab", name="Statement engine").click(timeout=5000, no_wait_after=True)
                time.sleep(3)
                # KO ticker
                if ticker == "KO":
                    try:
                        si = page.get_by_placeholder("Find a stock").first if False else None
                    except Exception:
                        si = None
                    # find input with aria Find a stock
                    try:
                        inp = page.locator('input[aria-label="Find a stock"]').first
                        inp.fill("KO")
                        time.sleep(4)
                    except Exception as e:
                        pass
                # CSV upload
                try:
                    fi = page.locator('input[type="file"]').first
                    fi.set_input_files("docs/proof/ko_statements.csv")
                    time.sleep(6)
                except Exception as e:
                    pass
                body = page.inner_text("body")
                f = bad_value(body)
                status = "PASS" if f is None else "FAIL"
                log(ticker, "tools", "statement_engine", status, f)
                if ticker == "KO":
                    try:
                        page.screenshot(path=str(MATRIX / "KO_statement_1440.png"))
                    except Exception:
                        pass
            except Exception as e:
                log(ticker, "tools", "statement_engine", "FAIL", "err:%s" % e)

            try:
                lp = CPS._light_panel_count(page)
                if lp > 0:
                    log(ticker, "tools", "light_panels", "FAIL", "light_panels=%d" % lp)
                else:
                    log(ticker, "tools", "light_panels", "PASS")
            except Exception as e:
                log(ticker, "tools", "light_panels", "FAIL", "check:%s" % e)
            page.close()

        # ---- 390 tools for KO ----
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.goto("http://127.0.0.1:3000/tools?stock=KO&theme=dark", wait_until="domcontentloaded", timeout=120000)
        wait(page, 12)
        CPS.force_dark(page)
        try:
            page.screenshot(path=str(MATRIX / "KO_tools_390.png"))
        except Exception:
            pass
        page.close()

        browser.close()

    (PROOF / "deep_check.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", PROOF / "deep_check.md")


if __name__ == "__main__":
    main()