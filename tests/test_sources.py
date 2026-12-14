"""Tests for the extra sources: the investor relations page reader."""

from terminal import (
    deck_links,
    html_text,
    investor_page,
    ir_links,
    outlook_points,
    pdf_text,
    useful_paragraphs,
)


def test_ir_links_needs_a_real_web_address():
    assert ir_links("") == []
    assert ir_links("coca-cola.com") == []


def test_ir_links_builds_paths_on_the_company_domain():
    links = ir_links("https://www.coca-colacompany.com/")
    assert links
    assert "https://investor.coca-colacompany.com" in links
    assert "https://ir.coca-colacompany.com" in links
    assert "https://www.coca-colacompany.com/investors" in links


def test_html_text_drops_tags_and_scripts():
    page = "<html><head><title>T</title><script>bad()</script></head><body><p>Hello &amp; welcome</p></body></html>"
    text = html_text(page)
    assert "Hello & welcome" in text
    assert "bad()" not in text
    assert "<p>" not in text


def test_useful_paragraphs_drop_legal_boilerplate():
    paras = [
        "This website may contain statements that constitute forward-looking statements.",
        "Computershare Trust Company, N.A. P.O. Box 43078 Providence, RI.",
        "Our strategy is to grow revenue in every market and return cash to shareholders.",
    ]
    out = useful_paragraphs(paras)
    assert len(out) == 1
    assert "strategy" in out[0]


def test_investor_page_returns_empty_when_there_is_no_site():
    assert investor_page("") == {}


def test_investor_materials_without_a_site_is_empty():
    from terminal import investor_materials

    out = investor_materials("")
    assert out["read"] is False
    assert out["documents"] == []


# ---------- investor decks and outlook --------------------------------------


def test_deck_links_keep_slides_and_drop_filings():
    page = '''
    <a href="/docs/q3-2026-10-q.pdf">10-Q</a>
    <a href="/docs/q3-2026-investor-presentation.pdf">Slides</a>
    <a href="https://investors.example.com/files/shareholder-letter-q3.pdf">Letter</a>
    <a href="/docs/proxy-statement.pdf">Proxy</a>
    <a href="/docs/annual-report-2025.pdf">Annual report</a>
    '''
    out = deck_links(page, "https://example.com/investors")
    urls = [x["url"] for x in out]
    assert "https://example.com/docs/q3-2026-investor-presentation.pdf" in urls
    assert "https://investors.example.com/files/shareholder-letter-q3.pdf" in urls
    assert all("10-q" not in u and "proxy" not in u for u in urls)
    assert out[0]["kind"] in ("Presentation", "Shareholder letter", "Investor day slides")


def test_outlook_points_keep_guidance_and_drop_boilerplate():
    text = (
        "This presentation may contain forward-looking statements and actual "
        "results could differ. We expect organic revenue growth of 5% to 6% in "
        "2027 and plan to invest $1 billion in the brand. Our strategy is to "
        "expand in every market and target a 30% margin by 2028."
    )
    out = outlook_points(text)
    assert any("5% to 6%" in s for s in out)
    assert any("30% margin" in s for s in out)
    assert not any("forward-looking" in s.lower() for s in out)


def test_outlook_points_without_text_is_empty():
    assert outlook_points("") == []


def test_pdf_text_reads_a_real_pdf():
    from io import BytesIO

    import matplotlib

    matplotlib.use("Agg")
    from matplotlib.backends.backend_pdf import PdfPages
    import matplotlib.pyplot as plt

    buf = BytesIO()
    with PdfPages(buf) as pdf:
        fig = plt.figure()
        fig.text(0.1, 0.5, "We expect revenue growth of 6% in 2027.")
        pdf.savefig(fig)
        plt.close(fig)
    text = pdf_text(buf.getvalue())
    assert "revenue growth" in text
    assert "2027" in text


def test_pdf_text_on_broken_data_is_empty():
    assert pdf_text(b"not a pdf") == ""
