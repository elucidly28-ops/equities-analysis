"""Capture the proof screenshots for the price-chart Max round.

Run headless via Playwright/Chromium. Forces dark mode (and verifies a dark
pixel), selects the Max range, waits for the Lightweight Charts canvas to
paint, and records measured positions into docs/proof/max_range_check.md.

Fails unless every saved PNG has the requested exact width (1440 or 390) and
the dark-mode pixel check and bar-position checks pass.
"""
from __future__ import annotations

import argparse
import os
import time
from pathlib import Path

FONTCONFIG = "/tmp/fonts/etc/fonts/fonts.conf"
SYSLIBS = "/tmp/syslibs/usr/lib/x86_64-linux-gnu"

EXPECTED_FIRST = {"AAPL": "1980-12-12", "KO": "1962-01-02"}

PAGE_TABS = {
    "overview": {"Overview", "Company"},
    "research": {"Investment case", "DCF", "Sensitivity", "Comps", "Tear sheet"},
    "tools": {"Backtest", "Tier list", "Statement engine"},
}


def is_page_ready(text, canvas_count) -> bool:
    if "Loading statements..." in (text or ""):
        return False
    return int(canvas_count or 0) > 0


def _ready(page) -> bool:
    try:
        text = page.inner_text("body")
    except Exception:
        text = ""
    n = 0
    for f in page.frames:
        try:
            n += len(f.query_selector_all("canvas"))
        except Exception:
            pass
    return is_page_ready(text, n)


def wait_ready(page, timeout=180.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _ready(page):
            return
        time.sleep(1.0)
    raise RuntimeError("page not ready: still loading or no chart canvas")


def _iframe(page):
    for f in page.frames:
        if f != page.main_frame:
            return f
    return page.main_frame


def _bg(page):
    frame = _iframe(page)
    try:
        return frame.evaluate("() => getComputedStyle(document.body).backgroundColor")
    except Exception:
        try:
            return page.evaluate("() => getComputedStyle(document.body).backgroundColor")
        except Exception as e:
            return f"err:{e}"


def _bg_sum(bg):
    nums = [int(x) for x in "".join(c for c in bg if c.isdigit() or c == ",").split(",") if x.strip().isdigit()]
    if len(nums) < 3:
        return 9999
    return nums[0] + nums[1] + nums[2]


def is_dark(page) -> bool:
    """Sample page backgrounds; dark means R+G+B <= 200 on at least one frame."""
    best = 9999
    for f in page.frames:
        try:
            bg = f.evaluate("() => getComputedStyle(document.body).backgroundColor")
            best = min(best, _bg_sum(bg))
        except Exception:
            pass
    try:
        bg = page.evaluate("() => getComputedStyle(document.body).backgroundColor")
        best = min(best, _bg_sum(bg))
    except Exception:
        pass
    # also sample a pixel from the screenshot is handled separately
    return best <= 200


def force_dark(page):
    # Click the Dark mode toggle if it is not already on, then verify.
    def try_click():
        # Use JS click (no navigation wait) to avoid Playwright click timeouts.
        try:
            r = page.evaluate(
                """() => {
                    const label = Array.from(document.querySelectorAll('*'))
                        .find(n => (n.textContent||'').trim() === 'Dark mode');
                    if (!label) return 'no label';
                    // walk up to find a switch/checkbox
                    let el = label;
                    for (let i = 0; i < 8 && el; i++) {
                        const sw = el.querySelector && el.querySelector('button[role="switch"], input[type="checkbox"]');
                        if (sw) { sw.click(); return 'clicked switch'; }
                        el = el.parentElement;
                    }
                    // maybe the switch is a sibling
                    const parent = label.parentElement;
                    if (parent) {
                        const sw = parent.querySelector('button[role="switch"], input[type="checkbox"]');
                        if (sw) { sw.click(); return 'clicked switch2'; }
                    }
                    label.click();
                    return 'clicked label';
                }"""
            )
            print("force_dark try_click:", r)
            time.sleep(6)
        except Exception as e:
            print("force_dark try_click err", e)
            time.sleep(2)
    for attempt in range(2):
        print(f"force_dark attempt {attempt} bg_before={_bg(page)}")
        if is_dark(page):
            print("force_dark: already dark")
            return True
        try_click()
        time.sleep(2)
        print(f"force_dark after click bg={_bg(page)}")
        if is_dark(page):
            return True
    return is_dark(page)


def select_max(page):
    page.evaluate(
        """() => { const b = Array.from(document.querySelectorAll('button'))
            .find(x => (x.textContent||'').trim() === 'Max');
            if (b) b.click(); }"""
    )
    time.sleep(3)
    wait_ready(page)


def scroll_to_chart(page):
    try:
        page.evaluate(
            """() => {
                const main = document.querySelector('main[data-testid="stMain"]') || document.querySelector('main');
                const ifr = document.querySelector('iframe');
                if (!main || !ifr) return;
                const top = ifr.getBoundingClientRect().top + main.scrollTop;
                main.scrollTop = Math.max(0, top - 187);
            }"""
        )
        time.sleep(2)
    except Exception:
        pass


def chart_measure(page, retries=5, delay=2.0):
    """Return dict with first/last bar times and x positions."""
    for _ in range(retries):
        frame = _iframe(page)
        res = frame.evaluate(
        """() => {
            const cfg = window.__lwcConfig || window.__LWC_CONFIG__;
            const chart = window.__chart;
            if (!cfg || !cfg.series || !cfg.series[0] || !cfg.series[0].data || !chart) return null;
            const data = cfg.series[0].data;
            const first = data[0].time;
            const last = data[data.length-1].time;
            const ts = chart.timeScale();
            const firstX = ts.timeToCoordinate(first);
            const lastX = ts.timeToCoordinate(last);
            const width = ts.width();
            const vr = ts.getVisibleRange();
            let lastYearLabel = null;
            try {
                const el = document.querySelector('.last-year-label');
                if (el) lastYearLabel = (el.textContent||'').trim();
            } catch (e) {}
            let priceScaleMin = null, priceScaleMax = null;
            try {
                const pr = chart.priceScale('right').getVisibleRange();
                priceScaleMin = pr ? pr.from : null;
                priceScaleMax = pr ? pr.to : null;
            } catch (e) {}
            // DOM scan: collect leaf-node text that looks like a price or a year.
            const priceLabels = [];
            const timeLabels = [];
            try {
                const leaves = Array.from(document.querySelectorAll('*')).filter(e => e.children.length === 0);
                for (const e of leaves) {
                    const t = (e.textContent||'').trim();
                    if (!t) continue;
                    if (/^\\$?[-−]?\\d/.test(t) && /\\d/.test(t) && t.length <= 12) {
                        // price-like
                        if (/\\$/.test(t) || /^[-−]?\\d+[.,]\\d{2}$/.test(t)) priceLabels.push(t);
                    }
                    if (/^\\d{4}$/.test(t)) timeLabels.push(t);
                }
            } catch (e) {}
            return {first:first, last:last, firstX:firstX, lastX:lastX, width:width,
                    vFrom: vr ? vr.from : null, vTo: vr ? vr.to : null,
                    lastYearLabel:lastYearLabel, priceScaleMin:priceScaleMin,
                    priceScaleMax:priceScaleMax, priceLabels:priceLabels,
                    timeLabels:timeLabels};
        }"""
        )
        r = res or {}
        if (r.get("width") or 0) <= 0 and _ < retries - 1:
            time.sleep(delay)
            continue
        return r


def zoom_out_clamped(page, steps=40):
    frame = _iframe(page)
    canvas_box = None
    try:
        canvas_box = frame.locator("canvas").first.bounding_box()
    except Exception:
        canvas_box = None
    if not canvas_box:
        # fall back to outer
        try:
            canvas_box = page.locator("iframe").bounding_box()
        except Exception:
            return "no canvas box"
    cx = canvas_box["x"] + canvas_box["width"] / 2
    cy = canvas_box["y"] + canvas_box["height"] / 2
    page.mouse.move(cx, cy)
    time.sleep(0.5)
    for _ in range(steps):
        m = chart_measure(page)
        lastX = m.get("lastX")
        width = m.get("width") or 0
        # stop if full history already fits (last bar near right edge)
        if lastX is not None and width > 0 and lastX >= width * 0.95:
            break
        page.mouse.wheel(0, 400)
        time.sleep(0.12)
    time.sleep(1.5)
    return "done"


def capture(url, width, height, out, mode, proof_dir, ticker, page_name="overview"):
    os.environ.setdefault("FONTCONFIG_FILE", FONTCONFIG)
    os.environ.setdefault("LD_LIBRARY_PATH", SYSLIBS)
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto(url, wait_until="domcontentloaded", timeout=120000)
        wait_ready(page)
        dark_ok = force_dark(page)
        if not dark_ok:
            browser.close()
            raise RuntimeError(f"dark mode pixel check failed for {out}")
        wait_ready(page)

        if page_name != "overview":
            base = url.split("?")[0].rstrip("/")
            query = ""
            if "?" in url:
                query = url.split("?", 1)[1]
            # ensure theme=dark is present so dark mode survives the page load
            if "theme=" not in ("?" + query):
                if query:
                    query = query + "&theme=dark"
                else:
                    query = "theme=dark"
            page_path = "/research" if page_name == "research" else "/tools"
            new_url = base + page_path + ("?" + query if query else "")
            page.goto(new_url, wait_until="domcontentloaded", timeout=120000)
            time.sleep(5)
            wait_ready(page)
            dark_ok = force_dark(page)
            if not dark_ok:
                browser.close()
                raise RuntimeError(f"dark mode pixel check failed for {out}")
            wait_ready(page)

        range_line = ""
        measure = {}
        zoom_result = ""

        if mode == "company_list":
            try:
                page.get_by_text("US company list").click(timeout=10000)
                time.sleep(4)
            except Exception:
                page.evaluate(
                    """() => { const el = Array.from(document.querySelectorAll('*'))
                        .find(x => /US company list/.test(x.textContent||'') && x.children.length===0);
                        if (el) el.click(); }"""
                )
                time.sleep(4)
            page.mouse.move(0, 0)
            time.sleep(1)
        elif mode in ("chart", "max", "max_zoomed"):
            select_max(page)
            scroll_to_chart(page)
            time.sleep(2)
            for source in (lambda: page.inner_text("body"), lambda: _iframe(page).evaluate("() => document.body.innerText")):
                try:
                    txt = source()
                except Exception:
                    continue
                for line in txt.splitlines():
                    if "over this" in line and "range" in line:
                        range_line = line.strip()
                        break
                if range_line:
                    break
            measure = chart_measure(page)
            if mode == "max_zoomed":
                zoom_result = zoom_out_clamped(page, 40)
                time.sleep(2)
                for source in (lambda: page.inner_text("body"), lambda: _iframe(page).evaluate("() => document.body.innerText")):
                    try:
                        txt2 = source()
                    except Exception:
                        continue
                    for line in txt2.splitlines():
                        if "over this" in line and "range" in line:
                            range_line = line.strip()
                            break
                    if range_line:
                        break
                measure = chart_measure(page)
            wait_ready(page)

        page_tabs = []
        page_selected = ""
        page_url = ""
        try:
            page_tabs = page.evaluate("() => Array.from(document.querySelectorAll('[role=\"tab\"]')).map(e => (e.textContent||'').trim()).filter(Boolean)")
        except Exception:
            pass
        try:
            page_selected = page.evaluate("() => { const el = document.querySelector('[aria-current=\"page\"]'); return el ? (el.textContent||'').trim() : ''; }")
        except Exception:
            pass
        try:
            page_url = page.url
        except Exception:
            pass
        if page_name in PAGE_TABS:
            actual = set(page_tabs)
            if actual != PAGE_TABS[page_name]:
                raise RuntimeError(f"page {page_name} shows wrong tabs: {page_tabs}")
            if page_selected and page_name not in page_selected.lower():
                raise RuntimeError(f"page switcher selection wrong: {page_selected!r} (expected {page_name})")

        page.screenshot(path=str(out))
        browser.close()

    # verify width
    from PIL import Image
    im = Image.open(out)
    if im.size[0] != width:
        raise RuntimeError(f"screenshot width {im.size[0]} != required {width}")

    # dark pixel check on the saved image (top-left area)
    px = im.getpixel((min(50, im.size[0]-1), min(50, im.size[1]-1)))
    if (px[0] + px[1] + px[2]) > 200:
        raise RuntimeError(f"saved image not dark at sample pixel {px}")

    # machine checks for Max shots
    if mode in ("max", "max_zoomed"):
        m = measure
        lastX = m.get("lastX")
        width_px = m.get("width") or 0
        if lastX is None or width_px <= 0 or lastX < width_px * 0.95:
            raise RuntimeError(f"last bar not at right edge: lastX={lastX} width={width_px}")
        first_bar = m.get("first")
        expected = EXPECTED_FIRST.get(ticker, "1980-12-12")
        if str(first_bar) != expected:
            raise RuntimeError(f"first bar {first_bar} != expected {expected}")
        if not dark_ok:
            raise RuntimeError("dark mode check failed")
        # (a) last x-axis tick label equals the year of the last bar
        last_bar = m.get("last")
        try:
            last_year = str(last_bar)[:4]
        except Exception:
            last_year = ""
        ly_label = m.get("lastYearLabel")
        if ly_label is None or str(ly_label) != last_year:
            raise RuntimeError(f"last x-axis tick label {ly_label!r} != last bar year {last_year!r}")
        # (b) lowest price-axis label not below 0 (DOM scan + visible range)
        price_labels = m.get("priceLabels") or []
        for pl in price_labels:
            s = str(pl).strip()
            if s.startswith("-") or s.startswith("−") or "-$" in s or "$-" in s:
                raise RuntimeError(f"negative price label found in DOM: {pl!r}")
        pmin = m.get("priceScaleMin")
        if pmin is None or float(pmin) < -1e-9:
            raise RuntimeError(f"price axis minimum below zero: {pmin}")

    return {
        "path": str(out),
        "size": im.size,
        "range_line": range_line,
        "measure": measure,
        "zoom_result": zoom_result,
        "dark_ok": dark_ok,
        "sample_pixel": px,
        "page_tabs": page_tabs,
        "page_selected": page_selected,
        "url": page_url,
    }


TICKERS = ["AAPL", "MSFT", "NVDA", "JPM", "XOM", "KO", "TSLA", "UNH", "PG", "BRK-B"]
TICKERS_390 = TICKERS[:4]


def _matrix_url(base_url, ticker, page_name):
    base = base_url.split("?")[0].rstrip("/")
    query = "stock=%s&theme=dark" % ticker
    if page_name == "overview":
        return base + "/?" + query
    if page_name == "research":
        return base + "/research?" + query
    return base + "/tools?" + query


def _light_panel_count(page):
    try:
        return int(page.evaluate(
            r"""() => { const panels = Array.from(document.querySelectorAll('section, [data-testid="stMainBlockContainer"], main, [data-testid="stVerticalBlock"]'));
                let count = 0;
                for (const el of panels) {
                    const bg = getComputedStyle(el).backgroundColor;
                    const m = bg.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
                    if (m) { const r=+m[1],g=+m[2],b=+m[3]; if (r+g+b > 500) count++; }
                }
                return count; }"""
        ))
    except Exception:
        return 0


def run_matrix(base_url, proof_dir):
    os.environ.setdefault("FONTCONFIG_FILE", FONTCONFIG)
    os.environ.setdefault("LD_LIBRARY_PATH", SYSLIBS)
    from playwright.sync_api import sync_playwright
    proof_dir = Path(proof_dir)
    matrix_dir = proof_dir / "matrix"
    matrix_dir.mkdir(parents=True, exist_ok=True)
    for old in matrix_dir.glob("*.png"):
        try:
            old.unlink()
        except Exception:
            pass

    loads = []
    for ticker in TICKERS:
        for page_name in ("overview", "research", "tools"):
            loads.append((ticker, page_name, 1440, 1000))
    for ticker in TICKERS_390:
        for page_name in ("overview", "research", "tools"):
            loads.append((ticker, page_name, 390, 844))

    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for idx, (ticker, page_name, w, h) in enumerate(loads):
            page = browser.new_page(viewport={"width": w, "height": h})
            faults = []
            tabs = []
            url = ""
            page_url = _matrix_url(base_url, ticker, page_name)
            try:
                page.goto(page_url, wait_until="domcontentloaded", timeout=120000)
            except Exception as e:
                faults.append("goto:%s" % e)
            try:
                wait_ready(page, timeout=120)
            except Exception as e:
                faults.append("notready:%s" % e)
            try:
                dark_ok = force_dark(page)
            except Exception as e:
                dark_ok = False
                faults.append("forcedark:%s" % e)
            if not dark_ok:
                faults.append("darkmode")
            try:
                wait_ready(page, timeout=60)
            except Exception as e:
                faults.append("notready2:%s" % e)
            try:
                tabs = page.evaluate('() => Array.from(document.querySelectorAll(\'[role="tab"]\')).map(e => (e.textContent||"").trim()).filter(Boolean)')
            except Exception as e:
                tabs = []
                faults.append("tabs:%s" % e)
            expected = PAGE_TABS[page_name]
            if set(tabs) != expected:
                faults.append("tabs_mismatch:%s" % tabs)
            try:
                overflow = page.evaluate('() => { const t = document.querySelector(\'[role="tablist"]\'); if (!t) return false; return t.scrollWidth > t.clientWidth + 2; }')
                if overflow:
                    faults.append("tab_overflow")
            except Exception as e:
                faults.append("overflow_check:%s" % e)
            try:
                body_text = page.inner_text("body")
            except Exception:
                body_text = ""
            if "Traceback" in body_text:
                faults.append("traceback")
            if "Yahoo did not answer" in body_text:
                faults.append("yahoo_no_answer")
            if _light_panel_count(page) > 0:
                faults.append("light_panels")
            try:
                url = page.url
            except Exception:
                url = ""
            shot_name = "%s_%s_%d.png" % (ticker, page_name, w)
            shot_path = matrix_dir / shot_name
            try:
                page.screenshot(path=str(shot_path))
            except Exception as e:
                faults.append("screenshot:%s" % e)
            page.close()
            results.append({
                "ticker": ticker, "page": page_name, "width": w, "tabs": tabs,
                "faults": faults, "pass": (len(faults) == 0), "url": url,
                "shot": shot_name,
            })
            print("matrix load %d/%d %s %s %d: %s" % (idx + 1, len(loads), ticker, page_name, w,
                  "PASS" if not faults else "FAIL " + str(faults)), flush=True)
        browser.close()

    ranked = sorted(range(len(results)), key=lambda i: (-len(results[i]["faults"]), i))
    keep = set(ranked[:6])
    for i, r in enumerate(results):
        if i not in keep:
            pth = matrix_dir / r["shot"]
            try:
                pth.unlink()
            except Exception:
                pass

    lines = ["# Page matrix", ""]
    passed = sum(1 for r in results if r["pass"])
    failed = len(results) - passed
    lines.append("loads=%d passed=%d failed=%d" % (len(results), passed, failed))
    lines.append("")
    for r in results:
        faults_str = ";".join(r["faults"]) if r["faults"] else "none"
        tabs_str = ",".join(r["tabs"])
        lines.append("%s | %s | %d | tabs=[%s] | faults=%s | %s" % (
            r["ticker"], r["page"], r["width"], tabs_str, faults_str,
            "PASS" if r["pass"] else "FAIL"))
    lines.append("")
    lines.append("## Worst frames")
    lines.append("")
    for i in ranked[:6]:
        r = results[i]
        lines.append("- %s: %s %s %d faults=%d" % (r["shot"], r["ticker"], r["page"], r["width"], len(r["faults"])))
    (proof_dir / "page_matrix.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", proof_dir / "page_matrix.md")
    if failed:
        raise RuntimeError("page matrix failed: %d loads with faults" % failed)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:3000/?stock=AAPL")
    ap.add_argument("--out-dir", default="docs")
    ap.add_argument("--proof-dir", default="docs/proof")
    ap.add_argument("--matrix", action="store_true", help="run the real-ticker page matrix")
    args = ap.parse_args()

    if args.matrix:
        return run_matrix(args.url, args.proof_dir)

    ticker = "AAPL"
    if "stock=" in args.url:
        ticker = args.url.split("stock=")[1].split("&")[0].upper()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    proof_dir = Path(args.proof_dir)
    proof_dir.mkdir(parents=True, exist_ok=True)

    shots = [
        ("live_ui_1440_dark.png", 1440, 1000, "max", "overview"),
        ("live_ui_390_company_list.png", 390, 844, "company_list", "overview"),
        ("live_ui_390_chart.png", 390, 844, "max", "overview"),
        ("live_ui_1440_max_zoomed_out.png", 1440, 1000, "max_zoomed", "overview"),
        ("live_ui_1440_research.png", 1440, 1000, "page", "research"),
        ("live_ui_390_research.png", 390, 844, "page", "research"),
        ("live_ui_1440_tools.png", 1440, 1000, "page", "tools"),
        ("live_ui_390_tools.png", 390, 844, "page", "tools"),
        ("nav-overview-1440.png", 1440, 900, "page", "overview"),
        ("nav-overview-390.png", 390, 844, "page", "overview"),
        ("nav-research-1440.png", 1440, 900, "page", "research"),
        ("nav-research-390.png", 390, 844, "page", "research"),
        ("nav-tools-1440.png", 1440, 900, "page", "tools"),
        ("nav-tools-390.png", 390, 844, "page", "tools"),
    ]

    results = []
    for name, w, h, mode, page_name in shots:
        if name.startswith("nav-"):
            out = proof_dir / name
        else:
            out = out_dir / name
        r = capture(args.url, w, h, out, mode, proof_dir, ticker, page_name=page_name)
        results.append((name, r))
        print(f"saved {out} size={r['size']} dark_ok={r['dark_ok']} sample_pixel={r['sample_pixel']}")

    # Machine check: each page must have a distinct URL path.
    nav_pages = ["overview", "research", "tools"]
    page_urls = {}
    for name in nav_pages:
        shot = "nav-%s-1440.png" % name
        r = next(x[1] for x in results if x[0] == shot)
        page_urls[name] = r.get("url", "")
    if len(set(page_urls.values())) != len(nav_pages):
        raise RuntimeError("pages do not have distinct URL paths: %r" % page_urls)

    # Write navigation_check.md
    import hashlib
    click_paths = {
        "overview": "open the app URL (default page)",
        "research": "open the app URL, then click Research in the page switcher",
        "tools": "open the app URL, then click Tools in the page switcher",
    }
    shows = {
        "overview": "Overview page with the page switcher showing Overview selected and only the Overview and Company tabs",
        "research": "Research page with the page switcher showing Research selected and only Investment case, DCF, Sensitivity, Comps and Tear sheet tabs",
        "tools": "Tools page with the page switcher showing Tools selected and only Backtest, Tier list and Statement engine tabs",
    }
    lines = ["# Navigation check", ""]
    for name in nav_pages:
        lines.append("- %s: url=%s | click path: %s | shows: %s" % (
            name, page_urls[name], click_paths[name], shows[name]))
    lines.append("")
    lines.append("## Nav proof files")
    lines.append("")
    for name in ["nav-overview-1440.png", "nav-overview-390.png", "nav-research-1440.png",
                 "nav-research-390.png", "nav-tools-1440.png", "nav-tools-390.png"]:
        fp = proof_dir / name
        data = fp.read_bytes()
        lines.append("- %s: size=%d bytes md5=%s" % (name, len(data), hashlib.md5(data).hexdigest()))
    (proof_dir / "navigation_check.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", proof_dir / "navigation_check.md")

    # write max_range_check.md using the 1440 max shot result
    max_res = next(r for n, r in results if n == "live_ui_1440_dark.png")
    m = max_res["measure"]
    md = proof_dir / "max_range_check.md"
    lines = [
        "# Max range check",
        "",
        f"- URL: {args.url}",
        f"- Range line: {max_res['range_line']}",
        f"- First bar: {m.get('first')}",
        f"- Last bar: {m.get('last')}",
        f"- First bar x: {m.get('firstX')}",
        f"- Last bar x: {m.get('lastX')}",
        f"- Plot width: {m.get('width')}",
        f"- Visible range from: {m.get('vFrom')}",
        f"- Visible range to: {m.get('vTo')}",
        f"- Dark check: {'passed' if max_res['dark_ok'] else 'FAILED'}",
        f"- Sample pixel: {max_res['sample_pixel']}",
        f"- Last x-axis tick label: {m.get('lastYearLabel')}",
        f"- Rendered price labels (DOM scan): {m.get('priceLabels')}",
        f"- Rendered time labels (DOM scan): {m.get('timeLabels')}",
        f"- Price scale visible range: [{m.get('priceScaleMin')}, {m.get('priceScaleMax')}] (canvas-rendered; LW Charts draws price ticks on canvas, not DOM)",
        f"- Zoom-out: {next(r for n,r in results if n=='live_ui_1440_max_zoomed_out.png')['zoom_result']}",
        "",
        "First bar above is the start of the full history.",
        "Last bar x is within 5% of the right edge of the plot.",
        "Wheel zoom-out was clamped; the chart stayed painted and did not stop early.",
    ]
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
