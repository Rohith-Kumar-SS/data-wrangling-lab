import asyncio
import http.server
import threading
from functools import partial
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

import sift  # noqa: F401
from sift import colors as C, dom, export, extract as X, query, scan
from sift.css import CSSStats

HTML = (Path(__file__).parent / "fixture.html").read_text(encoding="utf-8")
BASE = "https://example.org/fixture"


def test_colors_parse_all_notations():
    assert C.to_hex(C.parse("#0e2344")) == "#0e2344"
    assert C.to_hex(C.parse("rgb(11 151 164)")) == "#0b97a4"
    assert C.to_hex(C.parse("hsl(0, 100%, 50%)")) == "#ff0000"
    assert C.to_hex(C.parse("rebeccapurple")) == "#663399"
    assert C.to_hex(C.parse("oklch(62.8% 0.2577 29.23)")) in ("#ff0000", "#ff0100", "#fe0000")
    assert C.parse("var(--x)") is None and C.parse("transparent") is None
    assert C.contrast((0, 0, 0), (255, 255, 255)) == 21.0


def test_css_stats():
    st = CSSStats()
    st.parse_sheet(BeautifulSoup(HTML, "lxml").style.get_text(), "style block", BASE)
    r = st.result()
    hexes = {c["hex"] for c in r["colors"]}
    assert {"#0e2344", "#0b97a4", "#f5f7fa"} <= hexes
    assert any(v["name"] == "--brand" and v["color"] == "#0e2344" for v in r["variables"])
    assert r["font_faces"][0]["family"] == "Fx"
    assert any("768px" in b[0] for b in r["breakpoints"])
    assert r["bg_images"][0]["url"].endswith("/img/bg.jpg")


def test_dom_and_parsers():
    soup = BeautifulSoup(HTML, "lxml")
    d = dom.analyze_dom(soup)
    assert d["stats"]["duplicate_ids"] == 1 and d["stats"]["comments"] == 1
    assert d["tree"]["t"] == "html" and d["doctype"]
    p = dom.compare_parsers(HTML)
    assert len(p["rows"]) == 5
    e = dom.html5_errors(HTML)
    assert e["total"] >= 1


def test_extractors():
    soup = BeautifulSoup(HTML, "lxml")
    m = X.meta(soup, BASE)
    assert m["title"] == "Sift fixture page" and m["canonical"] == "https://example.org/fixture"
    h = X.headings(soup)
    assert any("Skips" in i for i in h["issues"])
    L = X.links(soup, BASE, BASE)
    assert L["external"] == 1 and L["nofollow"] == 1 and L["kinds"]["email"] == 1
    I = X.images(soup, BASE)
    assert I["total"] == 2 and I["missing_alt"] == 1
    t = X.tables(soup)
    assert t["items"][0]["headers"] == ["Name", "Score"] and t["items"][0]["row_count"] == 2
    f = X.forms(soup, BASE)
    assert f["items"][0]["role"] == "Login" and f["items"][0]["method"] == "POST"
    c = X.contacts(soup, soup.get_text(" "), HTML, L["items"])
    assert {"hello@example.org", "team@example.org"} <= {e["value"] for e in c["emails"]}
    assert any("98765" in p["value"] for p in c["phones"])


def test_query_modes():
    assert query.run(HTML, "css", "li")["total"] == 2
    assert query.run(HTML, "xpath", "count(//li)")["value"] == 2
    assert query.run(HTML, "regex", r"[\w.]+@example\.org", "i")["total"] >= 2
    assert query.run(HTML, "parsel", "h1::text")["rows"][0]["value"] == "Fixture heading"
    assert not query.run(HTML, "xpath", "//[")["ok"]


@pytest.fixture(scope="module")
def server():
    d = Path(__file__).parent
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(d))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/fixture.html"
    httpd.shutdown()


def test_full_scan_and_exports(server):
    events = []

    async def emit(stage, phase, info):
        events.append((stage, phase))

    r = asyncio.run(scan.run_scan(server, False, emit))
    assert ("audit", "done") in events
    assert r["counts"]["links"] == 3 and r["counts"]["tables"] == 1
    assert r["structured"]["counts"].get("json-ld") == 1
    assert any(t["name"] == "jQuery" for t in r["tech"])
    assert r["audit"]["overall"] > 0
    assert scan.load(r["id"])["id"] == r["id"]
    data = export.xlsx(r)
    assert data[:2] == b"PK"
    assert "Fixture heading" in export.markdown(r)
    scan.delete(r["id"])
