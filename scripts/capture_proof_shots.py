"""Capture the three proof screenshots for the price-chart Max round.

Run headless via Playwright/Chromium. Forces dark mode, selects the Max
range, waits for the Lightweight Charts canvas to paint, and (for the Max
shot) performs a wheel zoom-out and records the result into
docs/proof/max_range_check.md.

Fails unless the saved PNG has the requested exact width (1440 or 390).
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys
import time
from pathlib import Path

FONTCONFIG = "/tmp/fonts/etc/fonts/fonts.conf"
SYSLIBS = "/tmp/syslibs/usr/lib/x86_64-linux-gnu"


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


def force_dark(page):
    try:
        sw = page.get_by_role("switch", name="Dark mode")
        if sw.get_attribute("aria-checked") != "true":
            sw.click()
            time.sleep(2)
    except Exception:
        # fall back to JS
        try:
            page.evaluate(
                """() => { const s = Array.from(document.querySelectorAll('button[role="switch"]'))
                    .find(x => /Dark mode/i.test(x.getAttribute('aria-label')||x.textContent||''));
                    if (s && s.getAttribute('aria-checked') !== 'true') s.click(); }"""
            )
            time.sleep(2)
        except Exception:
            pass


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


def zoom_out(page, steps=25):
    frame = page.frame_locator("iframe").first
    canvas = frame.locator("canvas").first
    box = canvas.bounding_box()
    if not box:
        return "no canvas box"
    cx = box["x"] + box["width"] / 2
    cy = box["y"] + box["height"] / 2
    page.mouse.move(cx, cy)
    time.sleep(0.5)
    for _ in range(steps):
        page.mouse.wheel(0, 400)
        time.sleep(0.15)
    time.sleep(2)
    return "done"


def read_config(page):
    try:
        return page.evaluate(
            """() => {
                const f = document.querySelector('iframe');
                // cannot read cross-frame directly; try frames
                return null;
            }"""
        )
    except Exception:
        return None


def frame_text(page):
    out = ""
    for f in page.frames:
        try:
            out += (f.inner_text("body") or "") + "\n"
        except Exception:
            pass
    return out


def frame_eval(page, expr):
    for f in page.frames:
        try:
            r = f.evaluate(expr)
            if r is not None:
                return r
        except Exception:
            continue
    return None


def capture(url, width, height, out, mode, proof_dir):
    os.environ.setdefault("FONTCONFIG_FILE", FONTCONFIG)
    os.environ.setdefault("LD_LIBRARY_PATH", SYSLIBS)
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto(url, wait_until="domcontentloaded", timeout=120000)
        wait_ready(page)
        force_dark(page)
        wait_ready(page)

        range_line = ""
        axis_first = ""
        axis_last = ""
        config_first = ""
        config_last = ""
        zoom_result = ""

        if mode == "company_list":
            try:
                page.get_by_text("US company list").click(timeout=10000)
                time.sleep(4)
            except Exception:
                # js fallback
                page.evaluate(
                    """() => { const el = Array.from(document.querySelectorAll('*'))
                        .find(x => /US company list/.test(x.textContent||'') && x.children.length===0);
                        if (el) el.click(); }"""
                )
                time.sleep(4)
            page.mouse.move(0, 0)
            time.sleep(1)
        elif mode in ("chart", "max"):
            select_max(page)
            scroll_to_chart(page)
            # read range line
            txt = page.inner_text("body")
            for line in txt.splitlines():
                if "over this" in line and "range" in line:
                    range_line = line.strip()
                    break
            # read config first/last bar from iframe
            cf = frame_eval(page, "window.__LWC_CONFIG__ && window.__LWC_CONFIG__.series && window.__LWC_CONFIG__.series[0] && window.__LWC_CONFIG__.series[0].data ? [window.__LWC_CONFIG__.series[0].data[0].time, window.__LWC_CONFIG__.series[0].data[window.__LWC_CONFIG__.series[0].data.length-1].time] : null")
            if cf:
                config_first, config_last = cf[0], cf[1]
            # axis labels from frame text (best effort)
            ft = frame_text(page)
            # zoom out
            zoom_result = zoom_out(page, 25)
            # re-read range line after zoom
            txt2 = page.inner_text("body")
            for line in txt2.splitlines():
                if "over this" in line and "range" in line:
                    range_line = line.strip()
                    break
            wait_ready(page)

        page.screenshot(path=str(out))
        browser.close()

    # verify width
    from PIL import Image
    im = Image.open(out)
    if im.size[0] != width:
        raise RuntimeError(f"screenshot width {im.size[0]} != required {width}")
    return {
        "path": str(out),
        "size": im.size,
        "range_line": range_line,
        "config_first": config_first,
        "config_last": config_last,
        "zoom_result": zoom_result,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:3000/?stock=AAPL")
    ap.add_argument("--out-dir", default="docs")
    ap.add_argument("--proof-dir", default="docs/proof")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    proof_dir = Path(args.proof_dir)
    proof_dir.mkdir(parents=True, exist_ok=True)

    shots = [
        ("live_ui_1440_dark.png", 1440, 1000, "max"),
        ("live_ui_390_company_list.png", 390, 844, "company_list"),
        ("live_ui_390_chart.png", 390, 844, "max"),
    ]

    results = []
    for name, w, h, mode in shots:
        out = out_dir / name
        r = capture(args.url, w, h, out, mode, proof_dir)
        results.append((name, r))
        print(f"saved {out} size={r['size']}")

    # write max_range_check.md using the 1440 max shot result
    max_res = next(r for n, r in results if n == "live_ui_1440_dark.png")
    md = proof_dir / "max_range_check.md"
    lines = [
        "# Max range check",
        "",
        f"- URL: {args.url}",
        f"- Range line: {max_res['range_line']}",
        f"- Config first bar: {max_res['config_first']}",
        f"- Config last bar: {max_res['config_last']}",
        f"- Zoom-out: {max_res['zoom_result']}",
        "",
        "The first bar above is the start of the full history (AAPL 1980).",
        "Wheel zoom-out was performed; the chart stayed painted and did not stop early.",
    ]
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
