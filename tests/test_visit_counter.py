"""The cookie-free visit counter: off unless UMAMI_WEBSITE_ID is set, and never on a page that
shows or holds anything private."""
import json
import re
import shutil
import subprocess

import pytest

from ootk import web as app_module
from test_app_and_engine import client  # noqa: F401  (fixture: the app with the database mocked)

SITE_ID = "00000000-0000-4000-8000-000000000000"


@pytest.fixture
def counting(monkeypatch):
    monkeypatch.setenv("UMAMI_WEBSITE_ID", SITE_ID)


def test_off_by_default(client, monkeypatch):
    monkeypatch.delenv("UMAMI_WEBSITE_ID", raising=False)
    for path in ("/", "/method"):
        page = client.get(path)
        assert "umami" not in page.text.lower()
        assert "umami" not in page.headers["content-security-policy"]


@pytest.mark.parametrize("path", ["/", "/pick", "/start", "/method", "/cards"])
def test_public_pages_are_counted(client, counting, path):
    page = client.get(path)
    assert f'data-website-id="{SITE_ID}"' in page.text
    assert 'data-exclude-search="true"' in page.text
    policy = page.headers["content-security-policy"]
    assert "script-src 'self' https://cloud.umami.is" in policy
    assert "connect-src 'self' https://gateway.umami.is" in policy


@pytest.mark.parametrize("path", ["/reading?seed=12345&spread=1", "/reading", "/report/nothing",
                                  "/journal", "/contact", "/admin", "/generate_report"])
def test_private_pages_are_never_counted(client, counting, path):
    page = client.get(path, follow_redirects=False)
    assert "data-website-id" not in page.text
    assert "umami.is" not in page.headers["content-security-policy"]


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node to run the page's script")
def test_what_is_sent_carries_no_query_or_private_referrer(client, counting):
    script = re.search(r"<script>\s*(function ootkVisit.*?)</script>", client.get("/").text, re.S)[1]
    origin = "https://example.test"
    cases = [(f"{origin}/start?q=secret", "/report/abc123"),
             (f"{origin}/start", "/cards"),
             (f"{origin}/start", "https://elsewhere.test/a/private/path"),
             (f"{origin}/journal/k/abc", "")]
    run = (f"const location = {{origin: {json.dumps(origin)}}};\n{script}\n"
           f"console.log(JSON.stringify({json.dumps(cases)}.map(([url, referrer]) => "
           "ootkVisit('event', {url, referrer}))));")
    out = subprocess.run(["node", "-e", run], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [
        {"url": "/start", "referrer": ""},
        {"url": "/start", "referrer": "/cards"},
        {"url": "/start", "referrer": "https://elsewhere.test/"},
        False,
    ]
