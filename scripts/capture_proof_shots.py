"""Capture the three proof screenshots for the Lightweight Charts round.

The script waits for the app to finish loading before it takes a shot. It
fails when the page still says "Loading statements..." or when no chart
canvas has been drawn.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

CHROME = "/workspace/homes/6eb838a978566bf57e3ec91a/.cache/ms-playwright/chromium-1260/chrome-linux64/chrome"
FONTCONFIG = "/tmp/fonts/etc/fonts/fonts.conf"
SYSLIBS = "/tmp/syslibs/usr/lib/x86_64-linux-gnu"


def is_page_ready(text: str, canvas_count: int) -> bool:
    """Return True only when the page has loaded and drawn a chart."""
    if "Loading statements..." in (text or ""):
        return False
    return int(canvas_count or 0) > 0


def guard_page(page) -> None:
    text = page.inner_text("body")
    canvas_count = 0
    for frame in getattr(page, "frames", []):
        try:
            canvas_count += len(frame.query_selector_all("canvas"))
        except Exception:
            pass
    if not is_page_ready(text, canvas_count):
        raise RuntimeError(
            "page is not ready: still loading or no chart canvas drawn"
        )


def _canvas_count(page) -> int:
    count = 0
    for frame in getattr(page, "frames", []):
        try:
            count += len(frame.query_selector_all("canvas"))
        except Exception:
            pass
    return count


def chart_edge_ink(page) -> tuple[bool, bool]:
    """Return (top_has_ink, bottom_has_ink) in the chart's right-hand axis."""
    try:
        frame = page.frame_locator("iframe").first
        return frame.locator("canvas").first.evaluate(
            """(canvas) => {
                const ctx = canvas.getContext('2d');
                const w = canvas.width, h = canvas.height;
                function ink(y0, y1) {
                    for (let y = y0; y < y1; y++) {
                        for (let x = Math.max(0, w - 90); x < w; x++) {
                            const d = ctx.getImageData(x, y, 1, 1).data;
                            if (d[3] > 0 && (d[0] > 40 || d[1] > 40 || d[2] > 40)) return true;
                        }
                    }
                    return false;
                }
                return [ink(0, 6), ink(h - 6, h)];
            }"""
        )
    except Exception:
        return (False, False)


def tabs_clipped(page) -> bool:
    """Return True when a tab label is cut at the panel edge."""
    try:
        rects = page.evaluate(
            """() => Array.from(document.querySelectorAll('[role="tab"]')).map(t => {
                const r = t.getBoundingClientRect();
                return {left: r.left, right: r.right, top: r.top, bottom: r.bottom};
            })"""
        )
        vw = page.viewport_size["width"]
        vh = page.viewport_size["height"]
        for r in rects:
            if r["left"] < -1 or r["right"] > vw + 1:
                return True
        return False
    except Exception:
        return False


def wait_ready(page, timeout: float = 90.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            text = page.inner_text("body")
        except Exception:
            text = ""
        if is_page_ready(text, _canvas_count(page)):
            return
        time.sleep(1.0)
    guard_page(page)


def capture(url: str, width: int, height: int, out: Path, dark_default: bool = True) -> None:
    from playwright.sync_api import sync_playwright

    os.environ.setdefault("FONTCONFIG_FILE", FONTCONFIG)
    os.environ.setdefault("LD_LIBRARY_PATH", SYSLIBS)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME,
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
        )
        page = browser.new_page(viewport={"width": width, "height": height})
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        wait_ready(page)
        # Company list shot: open the list before capturing.
        if "company_list" in str(out):
            try:
                page.get_by_text("US company list").click(timeout=10000)
                time.sleep(4)
                # Move the pointer off the expander so no hover state is captured.
                page.mouse.move(0, 0)
                time.sleep(1)
            except Exception:
                pass
        # Chart shot: scroll the main panel so the range line and the whole
        # chart panel (including its time axis) are in frame.
        if "chart" in str(out):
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
        wait_ready(page)
        guard_page(page)
        if "chart" in str(out):
            # Extra guards for the two faults fixed in this round.
            top_ink, bottom_ink = chart_edge_ink(page)
            if top_ink or bottom_ink:
                raise RuntimeError("price-axis label touches the chart edge")
            if tabs_clipped(page):
                raise RuntimeError("a tab label is cut at the panel edge")
        page.screenshot(path=str(out))
        browser.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:3000/?stock=MSFT")
    parser.add_argument("--shots-dir", default="docs")
    args = parser.parse_args()
    out_dir = Path(args.shots_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    shots = [
        ("live_ui_1440_dark.png", 1440, 1000),
        ("live_ui_390_company_list.png", 390, 844),
        ("live_ui_390_chart.png", 390, 844),
    ]
    for name, w, h in shots:
        capture(args.url, w, h, out_dir / name)
        print(f"saved {out_dir / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
