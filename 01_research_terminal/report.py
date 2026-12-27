"""Build a PDF report for one company, using matplotlib only (no new packages).

The PDF has: company facts, Yahoo summary, Wikipedia cross-check, key metrics,
ratios, the DCF table, the sensitivity grid, peer tables, catalysts, headlines,
the assumptions and a price chart.
"""

from __future__ import annotations

import io
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402

import terminal as T  # noqa: E402

PAGE_W, PAGE_H = 8.27, 11.69  # A4 portrait, inches
LEFT, RIGHT = 0.07, 0.93
WIDTH_CHARS = 98
STEP = 0.0165


def _money(v, currency="USD"):
    return T.fmt_money(v, currency)


def _compact(v):
    """Short money for wide tables: 4.92T, 717B, 12.3B."""
    if v is None or not np.isfinite(v):
        return "n/a"
    for cut, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if abs(v) >= cut:
            return f"{v / cut:,.2f}{suffix}"
    return f"{v:,.0f}"


def _mult(v):
    return "n/a" if v is None or (isinstance(v, float) and not np.isfinite(v)) else f"{v:.1f}x"


def _pct(v):
    return "n/a" if v is None or (isinstance(v, float) and not np.isfinite(v)) else f"{v:.1%}"


class Doc:
    """A very small text writer that starts a new page when space runs out."""

    def __init__(self):
        self.buf = io.BytesIO()
        self.pdf = PdfPages(self.buf)
        self.fig = None
        self.y = 0.0
        self.new_page()

    def new_page(self):
        if self.fig is not None:
            self.pdf.savefig(self.fig)
            plt.close(self.fig)
        self.fig = plt.figure(figsize=(PAGE_W, PAGE_H))
        self.fig.patch.set_facecolor("white")
        self.y = 0.965

    def space(self, need=0.05):
        if self.y - need < 0.05:
            self.new_page()

    def text(self, body="", size=9, bold=False, color="#111111", indent=0.0, gap=1.0,
             family="DejaVu Sans"):
        # Matplotlib reads a pair of $ signs as mathtext. A headline such as
        # "Retire on $500,000? ... $2,708" then throws a ParseException.
        # Escape dollar signs so every headline and table cell stays literal text.
        body = str(body).replace("$", r"\$")
        for raw in body.split("\n"):
            for line in textwrap.wrap(raw, WIDTH_CHARS) or [""]:
                self.space(STEP * 2)
                self.fig.text(
                    LEFT + indent, self.y, line,
                    fontsize=size, color=color,
                    fontweight="bold" if bold else "normal",
                    family=family, va="top",
                )
                self.y -= STEP * gap
            if not raw:
                self.y -= STEP * 0.4

    def title(self, body):
        self.space(0.09)
        self.text(body, size=17, bold=True, gap=2.2)

    def heading(self, body):
        self.space(0.07)
        self.y -= STEP * 0.6
        self.text(body, size=11.5, bold=True, color="#1a4f8a", gap=1.6)

    def rule(self):
        self.space(0.02)
        self.fig.add_artist(
            plt.Line2D([LEFT, RIGHT], [self.y, self.y], color="#c9d1d9", linewidth=0.8)
        )
        self.y -= STEP * 0.8

    def table(self, headers, rows, widths):
        def fmt(cells):
            out = ""
            for cell, w in zip(cells, widths):
                text = str(cell)
                out += text[:w].ljust(w) + " "
            return out.rstrip()

        header = fmt(headers)
        self.text(header, size=9, bold=True, color="#1a4f8a", gap=1.2)
        self.rule()
        for row in rows:
            self.text(fmt(row), size=7.5, gap=1.05, family="DejaVu Sans Mono")

    def finish(self):
        if self.fig is not None:
            self.pdf.savefig(self.fig)
            plt.close(self.fig)
            self.fig = None
        self.pdf.close()
        return self.buf.getvalue()


def _price_page(doc, c):
    doc.new_page()
    doc.title(f"{c['name']} ({c['ticker']}): price history")
    hist = c["hist"].tail(1260)
    ax = doc.fig.add_axes([0.08, 0.55, 0.84, 0.35])
    ax.plot(hist.index, hist.values, linewidth=1.1, color="#2a9df4", label="Price")
    ax.plot(hist.index, hist.rolling(50).mean(), linewidth=1.1, color="#ffa726", label="SMA 50")
    ax.plot(hist.index, hist.rolling(200).mean(), linewidth=1.2, color="#ef5350", label="SMA 200")
    ax.set_title("Five years of prices", fontsize=10)
    ax.set_ylabel(f"Price ({c['currency']})", fontsize=8)
    ax.tick_params(labelsize=7)
    ax.grid(color="#e5e7eb", linewidth=0.6)
    ax.legend(fontsize=7, loc="upper left", frameon=False)
    doc.y = 0.50
    doc.text(
        "The chart shows daily closes with the 50-day and 200-day moving averages.",
        size=8.5, color="#555555",
    )


def build_report_pdf(c: dict, a: dict, assumptions: dict) -> bytes:
    """Return the report as PDF bytes. assumptions needs rf, erp, g_term, tax, cost_debt."""
    doc = Doc()
    d = a.get("dcf")
    rf = assumptions["rf"]
    erp = assumptions["erp"]
    g_term = assumptions["g_term"]
    tax = assumptions["tax"]
    cost_debt = assumptions["cost_debt"]

    doc.title(f"{c['name']} ({c['ticker']})")
    subtitle = " · ".join(
        x for x in (c.get("exchange"), c.get("sector"), c.get("industry")) if x
    )
    doc.text(subtitle, size=9.5, color="#555555")
    doc.text(
        f"Price {c['price']:,.2f} {c['currency']}   |   Generated "
        f"{pd.Timestamp.today():%Y-%m-%d %H:%M}   |   Data: {c['source']}",
        size=9, color="#555555",
    )
    doc.rule()

    doc.heading("Company facts")
    doc.table(
        ["Item", "Detail"],
        [
            ["Sector", c.get("sector") or "n/a"],
            ["Industry", c.get("industry") or "n/a"],
            ["Employees", f"{c['employees']:,}" if c.get("employees") else "n/a"],
            ["Headquarters", c.get("hq") or "n/a"],
            ["Website", c.get("website") or "n/a"],
        ],
        [18, 74],
    )

    doc.heading("What the company does (Yahoo Finance)")
    doc.text(c.get("summary") or "No description available.", size=9)

    if c.get("wiki"):
        doc.heading("Cross-check (Wikipedia)")
        doc.text(c["wiki"], size=9)
        terms = T.shared_terms(c.get("summary", ""), c["wiki"])
        if terms:
            doc.text("Words in both: " + ", ".join(terms), size=8, color="#555555")

    doc.heading("Key numbers")
    rows = [["Price", f"{c['price']:,.2f} {c['currency']}"]]
    if d is not None:
        rows += [
            ["DCF value per share", f"{d['value_per_share']:,.2f} {c['currency']}"],
            ["DCF upside", f"{d['value_per_share'] / c['price'] - 1:+.1%}"],
            ["WACC", f"{a['wacc']:.2%}"],
            ["Cost of equity", f"{a['ke']:.2%}"],
            ["Terminal value share of EV", f"{d['tv_share_of_ev']:.0%}"],
        ]
    else:
        rows.append(["DCF", f"Not possible: {a.get('note', '')}"])
    doc.table(["Measure", "Value"], rows, [30, 62])

    doc.heading("Key ratios")
    ratios = a.get("ratios") or {}
    ratio_rows = []
    for key, value in ratios.items():
        if key in ("Market cap", "Enterprise value"):
            shown = _money(value, c["currency"])
        elif value is None or (isinstance(value, float) and not np.isfinite(value)):
            shown = "n/a"
        elif key in ("EBITDA margin", "Net margin", "ROE"):
            shown = _pct(value)
        else:
            shown = f"{value:,.1f}"
        ratio_rows.append([key, shown])
    doc.table(["Ratio", "Value"], ratio_rows, [30, 62])

    if d is not None:
        doc.heading("Projected free cash flow")
        rows = []
        for i, (g, fcf, pv) in enumerate(zip(a["growth_path"], d.get("fcf") if d.get("fcf") is not None else [], d.get("pv_fcf") if d.get("pv_fcf") is not None else []), start=1):
            rows.append([f"Year {i}", f"{g:.0%}", _money(fcf, c["currency"]), _money(pv, c["currency"])])
        doc.table(["Year", "Growth", "Free cash flow", "Present value"], rows, [10, 10, 28, 28])

        doc.heading("Sensitivity: value per share")
        sens = a.get("sens")
        if sens is not None:
            headers = ["WACC \\ growth"] + list(sens.columns)
            rows = [[idx] + [f"{v:,.2f}" if np.isfinite(v) else "n/a" for v in sens.loc[idx]]
                    for idx in sens.index]
            doc.table(headers, rows, [16, 12, 12, 12])

    comps = a.get("comps")
    if comps is not None and len(comps):
        doc.heading("Peer multiples")
        rows = []
        for tk, r in comps.iterrows():
            rows.append([
                str(tk),
                _compact(r["mkt_cap"]),
                _compact(r["ev"]),
                _mult(r["EV/EBITDA"]),
                _mult(r["P/E"]),
                _mult(r["EV/Sales"]),
            ])
        doc.table(
            ["Ticker", "Market cap", "Enterprise value", "EV/EBITDA", "P/E", "EV/Sales"],
            rows, [8, 11, 16, 11, 8, 9],
        )
        doc.text("Values in T = trillion, B = billion, M = million.", size=8, color="#555555")

    comp = a.get("peer_table")
    if comp is not None and len(comp):
        doc.heading("Company vs peers")
        rows = []
        for tk, r in comp.iterrows():
            rows.append([
                str(tk),
                _compact(r["mkt_cap"]),
                _compact(r["revenue"]),
                _compact(r["ebitda"]),
                _pct(r["margin"]),
                _mult(r["pe"]),
                _mult(r["ev_ebitda"]),
            ])
        doc.table(
            ["Ticker", "Market cap", "Revenue", "EBITDA", "Margin", "P/E", "EV/EBITDA"],
            rows, [8, 11, 10, 10, 9, 8, 10],
        )

    doc.heading("Possible catalysts")
    earn = c.get("earnings") or {}
    an = c.get("analyst") or {}
    if earn.get("date"):
        extra = []
        if earn.get("eps_avg"):
            extra.append(f"consensus EPS {earn['eps_avg']:.2f}")
        if earn.get("revenue_avg"):
            extra.append(f"consensus revenue {_money(earn['revenue_avg'], c['currency'])}")
        doc.text(f"- Next earnings: {earn['date']}" + (" · " + " · ".join(extra) if extra else ""))
    if an.get("target_mean"):
        doc.text(
            f"- Analyst mean target {an['target_mean']:,.2f} {c['currency']} "
            f"({an['target_mean'] / c['price'] - 1:+.0%} vs price)"
            + (f", {an['count']} analysts" if an.get("count") else "")
            + (f", rating {an['rating']}" if an.get("rating") else "")
        )
    if an.get("revenue_growth") is not None:
        doc.text(f"- Revenue growth {an['revenue_growth']:+.1%} against last year")
    if an.get("earnings_growth") is not None:
        doc.text(f"- Earnings growth {an['earnings_growth']:+.1%} against last year")
    doc.text(
        "A catalyst is a reason the company could do better, not a promise. "
        "Headlines are not checked by this tool.",
        size=8, color="#555555",
    )

    news = c.get("news") or []
    if news:
        doc.heading("Recent headlines")
        for item in news[:6]:
            meta = " · ".join(x for x in (item.get("publisher"), item.get("date")) if x)
            doc.text(f"- {item['title']}" + (f" ({meta})" if meta else ""), size=8.5)

    doc.heading("Assumptions")
    doc.text(
        f"Risk-free rate {rf:.2%}, equity risk premium {erp:.2%}, terminal growth "
        f"{g_term:.2%}, tax {tax:.0%}, pre-tax cost of debt {cost_debt:.2%}. "
        f"Growth path: {', '.join(f'{g:.0%}' for g in a['growth_path'])}.",
        size=8.5,
    )
    doc.text("Market inputs and statements come from Yahoo Finance. "
             "The second description comes from Wikipedia.", size=8, color="#555555")
    doc.text("Educational project, not investment advice.", size=8, bold=True)

    _price_page(doc, c)
    return doc.finish()
