"""A kézi teszt oldala a `/`-en (docs/decisions/0015): csomagadat, CSP, biztonsági szabályok.

A JavaScript viselkedését automata teszt nem ellenőrzi (böngészős eszköz nincs); kézi próba:
docs/evidence/web-felulet.md. Ezek a tesztek adatbázis nélkül futnak.
"""

import re
from importlib import resources

from fastapi.testclient import TestClient

from koltes.api import INDEX_CSP, app

EXPECTED_CSP = (
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)


def page_source() -> str:
    return resources.files("koltes").joinpath("static/index.html").read_text(encoding="utf-8")


def test_index_serves_packaged_html_file():
    response = TestClient(app).get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.text == page_source()


def test_index_has_content_security_policy():
    response = TestClient(app).get("/")
    assert response.headers["content-security-policy"] == EXPECTED_CSP
    assert INDEX_CSP == EXPECTED_CSP


def test_index_works_without_javascript():
    # a form JavaScript nélkül is elküldhető (progresszív bővítés)
    html = page_source()
    assert 'action="/api/uploads"' in html
    assert 'method="post"' in html
    assert 'enctype="multipart/form-data"' in html
    assert 'name="file"' in html


def test_page_never_renders_text_as_html():
    # a felhasználótól és az API-ból jövő szöveg csak textContent-tel kerülhet az oldalra
    html = page_source()
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert sink not in html, sink
    assert "textContent" in html


def test_page_has_no_external_resources():
    html = page_source()
    assert "http://" not in html
    assert "https://" not in html
    # protokoll-relatív címek (//cdn...) src- vagy href-attribútumban
    assert not re.search(r"""(?:src|href)\s*=\s*["']//""", html)
    assert "<link" not in html
    assert not re.search(r"<script[^>]+src", html)
