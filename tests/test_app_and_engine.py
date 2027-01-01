"""Run from the project root:  python -m pytest -v
Needs: pip install -e ".[dev]"
"""
import html
import json
import re
import time
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path

import pytest

from ootk import PROJECT_ROOT, analysis, db, report, shuffle, spreads
from ootk import web as app_module
from ootk.lockout import FailedLogins
from fastapi.testclient import TestClient


# ---------- helpers ----------

def fake_card(title, suit="Wands", arcana="Minor", attribution="Fire"):
    return {
        "card_id": 1, "title": title, "arcana_type": arcana, "suit": suit,
        "number_or_rank": "2", "key_scale": 1,
        "path_or_sephira": "Chokmah", "hebrew_letter": "Yod",
        "gd_hebrew_letter": "Yod",
        "attribution": attribution, "element": attribution,
        "king_scale_color": "Red", "attributions": "",
        "spatial_type": "Simple_Edge", "spatial_dimension": "Edge",
        "platonic_solid": "Tetrahedron", "solid_faces": 4, "solid_vertices": 4,
        "dual_solid": "Tetrahedron", "topological_role": "Node",
    }

@pytest.fixture
def client(monkeypatch):
    """App client with the database fully mocked out."""
    saved = {}
    monkeypatch.setattr(app_module, "admin_signed_out_at", 0)          # a sign-out in one test stays there
    monkeypatch.setattr(app_module, "_sign_carriers_cache", {"thoth": {}})
    monkeypatch.setattr(app_module, "get_db_connection", lambda: nullcontext(object()))
    monkeypatch.setattr(app_module, "fetch_all_cards", lambda conn: [])
    lookups = []

    def fake_fetch(conn, titles):
        lookups.append(list(titles))
        return {t: fake_card(t) for t in titles}

    monkeypatch.setattr(app_module, "fetch_cards_correspondences", fake_fetch)
    monkeypatch.setattr(app_module, "_reference_cache", {})
    monkeypatch.setattr(app_module, "failed_logins", FailedLogins())
    monkeypatch.setattr(app_module, "admin_logins", FailedLogins())
    monkeypatch.setattr(app_module, "reading_visitors", FailedLogins(attempts=60, window=600))
    monkeypatch.setattr(app_module, "just_drawn", {})
    monkeypatch.setattr(app_module, "list_sessions", lambda conn, limit, offset=0: ([], 0))
    messages = []

    def fake_save_message(conn, name, reply_to, body):
        messages.append(dict(message_id=len(messages) + 1, name=name or None, reply_to=reply_to or None,
                             body=body, is_read=False, created_at=datetime(2026, 11, 7, 9, 30)))
        return len(messages)

    def fake_set_read(conn, mid, is_read):
        next(m for m in messages if m["message_id"] == mid)["is_read"] = is_read

    monkeypatch.setattr(app_module, "contact_senders", FailedLogins(attempts=3, window=3600))
    monkeypatch.setattr(app_module, "save_contact_message", fake_save_message)
    monkeypatch.setattr(app_module, "unread_contact_messages",
                        lambda conn, days=None: sum(not m["is_read"] for m in messages))
    monkeypatch.setattr(app_module, "list_contact_messages",
                        lambda conn, limit, offset=0: (messages[::-1][offset:offset + limit], len(messages)))
    monkeypatch.setattr(app_module, "set_contact_message_read", fake_set_read)
    monkeypatch.setattr(app_module, "delete_contact_message",
                        lambda conn, mid: messages.remove(next(m for m in messages if m["message_id"] == mid)))
    alerts = []
    monkeypatch.setattr(app_module, "send_contact_alert", lambda topic, url: alerts.append((topic, url)))
    monkeypatch.delenv("CONTACT_ALERT_NTFY_TOPIC", raising=False)
    monkeypatch.delenv("BUSY_ALERT_NTFY_TOPIC", raising=False)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    # Drawn cards bypass the reference cache, so each reading's lookup is recorded.
    monkeypatch.setattr(app_module, "card_rows", lambda titles: fake_fetch(None, titles))

    def fake_save(conn, spread_name, query_prompt, notes, significator, results, dignity_matrix=None,
                  report_settings=None):
        saved.update(spread=spread_name, topic=query_prompt, notes=notes,
                     significator=significator, n=len(results), dignity=dignity_matrix,
                     report_settings=json.loads(json.dumps(report_settings)))
        saved["count"] = saved.get("count", 0) + 1
        return 99

    monkeypatch.setattr(app_module, "save_spread_session", fake_save)
    monkeypatch.setattr(app_module, "load_report_by_link",
                        lambda conn, link: (99, dict(saved["report_settings"]))
                        if saved and saved["report_settings"].get("link") == link else None)
    monkeypatch.setattr(app_module, "withheld_cards",
                        lambda deck, titles: analysis.withheld_summary(
                            [fake_card(c["title"]) for c in deck], titles))
    c = TestClient(app_module.app)
    c.saved = saved
    c.lookups = lookups
    c.messages = messages
    c.alerts = alerts
    return c


def post(client, follow=True, **over):
    """Posts the form; by default follows the redirect to the report, as a browser does."""
    data = {"spread_key": "3", "selected_cards": "A,B,C", "topic": "t"}
    data.update(over)
    return client.post("/generate_report", data=data, follow_redirects=follow)


# ---------- app: validation ----------

@pytest.mark.parametrize("over", [
    {"spread_key": "99"},
    {"selected_cards": "A,B"},        # wrong count for spread 3
    {"selected_cards": "A,a,C"},      # duplicate (case-insensitive)
    {"selected_cards": " , "},        # nothing usable
])
def test_bad_input_returns_400(client, over):
    assert post(client, **over).status_code == 400


def test_unknown_card_returns_400(client, monkeypatch):
    monkeypatch.setattr(app_module, "card_rows", lambda titles: {"A": fake_card("A")})
    r = post(client)
    assert r.status_code == 400
    assert "'B'" in r.json()["detail"]                    # first missing title, in draw order


# ---------- app: happy paths ----------

def test_index_renders(client):
    assert client.get("/").status_code == 200


def test_front_page_shows_the_fortune_teller_picture_above_the_form(client):
    """The front page is the picture, then the question box (the owner's design, December 2026)."""
    page = client.get("/").text
    assert "site/front-fortune-teller.webp" in page
    assert page.index("site/front-fortune-teller.webp") < page.index('class="tree-anim"')   # the tree is at the foot
    assert page.index("site/front-fortune-teller.webp") < page.index('id="readingForm"')
    assert client.get("/static/site/front-fortune-teller.webp").status_code == 200
    # The cabinet below the booth is the question box's backdrop, and holds the form.
    assert "site/front-fortune-teller-cabinet.webp" in page
    assert page.index('class="front-cabinet"') < page.index('id="readingForm"')
    assert client.get("/static/site/front-fortune-teller-cabinet.webp").status_code == 200


def test_tree_and_zodiac_animation_files_still_build(client):
    """The animation left the front page but its files stay, so keep them correct."""
    svg = (PROJECT_ROOT / "static" / "site" / "front-animation.svg").read_text(encoding="utf-8")
    assert svg.count('class="l"') == 22                     # one lit stroke per path
    assert svg.count('<g class="s"') == 10                  # ten Sephiroth
    assert "prefers-reduced-motion" in svg and "<script" not in svg
    assert "15 · Heh · The Star" in svg and "28 · Tzaddi · The Emperor" in svg
    # the second scene: the 36 decans in Book T order from 0° Aries
    assert svg.count('<g class="zl"') == 36 and svg.count('<g class="zt"') == 36
    assert ">Mars in Aries · 0–10°<" in svg and ">2 of Wands<" in svg
    assert ">Jupiter in Leo · 10–20°<" in svg and ">6 of Wands<" in svg
    assert ">Mars in Pisces · 20–30°<" in svg and ">10 of Cups<" in svg
    assert 'fill="#FF2400"' in svg and 'fill="#4B0082"' in svg   # King Scale: Aries/Mars scarlet, Saturn indigo
    # the third scene: the aspects on the wheel, its classes prefixed so they cannot clash
    assert '<g class="sc3">' in svg and svg.count('class="wd ') == 42 and ">Every wheel aspect<" in svg
    # the captions in the navy page's gold, only the diagrams softened; the dark theme's file is gone
    assert not (PROJECT_ROOT / "static" / "site" / "front-animation-dark.svg").exists()
    assert "text-anchor:middle;fill:#F3D79A}" in svg and ".wh,.wn{fill:#F3D79A}" in svg
    assert svg.count('filter="url(#soft)"') == 3


def test_method_page_shows_the_book_t_operations_animation(client):
    page = client.get("/method").text
    assert 'class="ops-anim"' in page and "site/book-t-operations.svg" in page
    svg = (PROJECT_ROOT / "static" / "site" / "book-t-operations.svg").read_text(encoding="utf-8")
    assert svg.count('<g class="sc"') == 5                  # one scene per operation
    for title in ("1 · The four packs", "2 · The twelve houses", "3 · The twelve signs",
                  "4 · The ring of 36", "5 · The ten Sephiroth"):
        assert title in svg
    assert "prefers-reduced-motion" in svg and "<script" not in svg


def test_method_page_shows_the_counting_and_pairing_animation(client):
    page = client.get("/method").text
    assert "site/book-t-counting.svg" in page
    svg = (PROJECT_ROOT / "static" / "site" / "book-t-counting.svg").read_text(encoding="utf-8")
    # the engine's own count for the example pile: Knight 4, Fortune 9, 4 of Disks 4, Lust 12, Chariot 12
    for line in ("Knight of Wands counts 4", "Fortune counts 9", "4 of Disks counts 4", "Lust counts 12",
                 "The Chariot counts 12", "back to a counted card: stop", "8 of Cups is left over:"):
        assert line in svg
    assert svg.count('class="pair ') == 5 and svg.count('class="hop ') == 5
    assert "prefers-reduced-motion" in svg and "<script" not in svg


def test_method_page_shows_the_wheel_aspects_animation(client):
    page = client.get("/method").text
    assert "site/wheel-aspects.svg" in page
    svg = (PROJECT_ROOT / "static" / "site" / "wheel-aspects.svg").read_text(encoding="utf-8")
    # one drawn chord per aspected pair the engine finds on a twelve-position wheel
    assert svg.count('class="d ') == 42
    for kind, n, score in (("Opposition", 6, "−1"), ("Square", 12, "−2"), ("Trine", 12, "+2"), ("Sextile", 12, "+1")):
        assert f">{kind} · " in svg and f">scores {score}<" in svg and f">{n} pairs on a wheel of twelve<" in svg
    assert "prefers-reduced-motion" in svg and "<script" not in svg


def test_method_page_shows_the_neighbour_pairing_animation(client):
    page = client.get("/method").text
    assert "site/neighbour-pairing.svg" in page
    svg = (PROJECT_ROOT / "static" / "site" / "neighbour-pairing.svg").read_text(encoding="utf-8")
    # the engine's pairs: Triad 2, twelve houses 12 (closing the ring), the Tree's 22 paths, the Cross's 7
    assert svg.count('class="lk') == 2 + 12 + 22 + 7 and svg.count('class="lk cl ') == 1
    for title in ("1 · A row", "2 · A full wheel", "3 · The Tree of Life", "4 · The Celtic Cross"):
        assert title in svg
    assert "prefers-reduced-motion" in svg and "<script" not in svg


def test_method_page_shows_the_own_place_animation(client):
    page = client.get("/method").text
    assert "site/own-place.svg" in page
    svg = (PROJECT_ROOT / "static" / "site" / "own-place.svg").read_text(encoding="utf-8")
    # twelve cards; the engine finds the 9 of Disks on Virgo and Adjustment on Libra at home
    assert svg.count('class="k k') == 12 and svg.count('class="hit ') == 2
    assert ">2 of 12 at home<" in svg and ">chance alone gives 0.77;<" in svg and ">2 or more in 18% of deals<" in svg
    assert "prefers-reduced-motion" in svg and "<script" not in svg


def test_method_page_shows_the_birthday_significator_animation(client):
    page = client.get("/method").text
    assert "site/birthday-significator.svg" in page
    svg = (PROJECT_ROOT / "static" / "site" / "birthday-significator.svg").read_text(encoding="utf-8")
    # the twelve court spans, and the engine's card for each example birthday
    assert svg.count('class="sp s') == 12
    assert ">Born 14 July<" in svg and ">Prince of Wands<" in svg and ">21° Cancer to 20° Leo<" in svg
    assert ">Born 5 February<" in svg and ">Prince of Swords<" in svg and ">Never a Princess<" in svg
    from ootk.significator import card_for_birthday
    assert card_for_birthday(7, 14) == "Prince of Wands" and card_for_birthday(2, 5) == "Prince of Swords"
    assert "prefers-reduced-motion" in svg and "<script" not in svg


@pytest.mark.parametrize("script", ["make_full_spread_animation", "make_question_animation"])
def test_animations_still_match_the_site(script, monkeypatch):
    """These two animations walk the site's own form. Each script checks
    its words against the templates and tables; run that check here, so a change to the form
    can't leave a picture showing choices the site no longer has (rebuild it with the script)."""
    import importlib
    monkeypatch.syspath_prepend(str(PROJECT_ROOT / "scripts"))
    importlib.import_module(script).check_against_site()


def test_start_here_shows_the_full_opening_of_the_key_animation(client, monkeypatch):
    monkeypatch.setattr(app_module, "fetch_all_cards", lambda conn: sample_deck())
    page = client.get("/start").text
    assert 'id="full-spread"' in page and "site/full-spread.svg" in page
    assert page.index('id="stagesTitle"') < page.index("site/full-spread.svg")   # in Stage 4
    svg = (PROJECT_ROOT / "static" / "site" / "full-spread.svg").read_text(encoding="utf-8")
    # the Full Opening of the Key, the significator described, then drawn
    assert ">Full Opening of the Key<" in svg and ">75 cards<" in svg and ">Prince of Cups<" in svg
    assert ">Draw my cards<" in svg
    for gone in ("Platonic solids", "Gods (Liber 777)", "Left Out to Fit", "Extra layers",
                 "Parts of the AI prompt"):
        assert gone not in svg, gone
    assert "prefers-reduced-motion" in svg and "<script" not in svg


def test_start_page_is_settings_only_and_pick_page_has_the_catalog(client, monkeypatch):
    monkeypatch.setattr(app_module, "fetch_all_cards", lambda conn: [{"title": "X - Fortune"}])
    start = client.get("/").text
    assert 'name="draw_mode" value="seed"' in start and 'href="/pick"' in start
    assert 'id="cardGrid"' not in start and 'id="presetSelect"' not in start
    pick = client.get("/pick")
    assert pick.status_code == 200
    assert 'name="draw_mode" value="manual"' in pick.text and 'id="cardGrid"' in pick.text
    assert 'id="pickBar"' in pick.text and 'name="seed"' not in pick.text


def test_password_off_by_default(client, monkeypatch):
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    assert client.get("/").status_code == 200


def test_password_required_when_set(client, monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "s3cret")
    r = client.get("/")
    assert r.status_code == 401
    assert r.headers["www-authenticate"].startswith("Basic")
    assert client.get("/", auth=("anyone", "wrong")).status_code == 401
    assert client.get("/static/js/index.js").status_code == 401
    assert client.get("/", auth=("anyone", "s3cret")).status_code == 200


def test_wrong_passwords_lock_the_visitor_out(client, monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "s3cret")
    assert client.get("/").status_code == 401                 # the browser's first, empty try
    for _ in range(9):
        assert client.get("/", auth=("x", "guess")).status_code == 401
    r = client.get("/", auth=("x", "guess"))                    # the tenth wrong password
    assert r.status_code == 429 and int(r.headers["retry-after"]) == 900
    r = client.get("/", auth=("x", "s3cret"))                   # even the right one, while locked
    assert r.status_code == 429 and "Try again in 15 minutes" in r.text
    assert r.headers["x-frame-options"] == "DENY"


def test_right_password_resets_the_count(client, monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "s3cret")
    for _ in range(9):
        client.get("/", auth=("x", "guess"))
    assert client.get("/", auth=("x", "s3cret")).status_code == 200
    for _ in range(9):
        assert client.get("/", auth=("x", "guess")).status_code == 401


def test_lockout_ends_and_old_failures_expire():
    now = [0.0]
    f = FailedLogins(attempts=3, window=60, clock=lambda: now[0])
    assert f.failed("a") == 0 and f.failed("a") == 0
    now[0] = 61                                                 # both fall out of the window
    assert f.failed("a") == 0 and f.retry_after("a") == 0
    f.failed("a")
    assert f.failed("a") == 60 and f.retry_after("a") == 60
    assert f.retry_after("b") == 0                              # other visitors unaffected
    now[0] = 121.5
    assert f.retry_after("a") == 0 and f.failed("a") == 0


def test_lockout_table_stays_bounded():
    f = FailedLogins(max_tracked=5)
    for i in range(50):
        f.failed(str(i))
    assert len(f._failures) == 5 and "49" in f._failures


def test_lockout_uses_cloudflares_address_on_render_not_x_forwarded_for(monkeypatch):
    class Req:
        def __init__(self, headers):
            self.headers, self.client = headers, type("C", (), {"host": "10.0.0.1"})()

    spoof = {"x-forwarded-for": "1.2.3.4", "cf-connecting-ip": "203.0.113.9"}
    monkeypatch.delenv("RENDER", raising=False)
    assert app_module.visitor_address(Req(spoof)) == "10.0.0.1"
    monkeypatch.setenv("RENDER", "true")
    assert app_module.visitor_address(Req(spoof)) == "203.0.113.9"
    assert app_module.visitor_address(Req({"x-forwarded-for": "1.2.3.4"})) == "10.0.0.1"


def test_one_visitor_opens_a_limited_number_of_readings(client, monkeypatch):
    monkeypatch.setattr(app_module, "reading_visitors", FailedLogins(attempts=3, window=600))
    for _ in range(3):
        assert post(client, follow=False).status_code == 303
    r = client.post("/generate_report", data={"spread_key": "3", "selected_cards": "A,B,C"},
                    headers={"accept": "text/html"})
    assert r.status_code == 429 and "Too many readings" in r.text and r.headers["retry-after"] == "600"
    assert client.saved["count"] == 3                                   # the refused one wasn't saved
    assert client.get("/reading?seed=1&spread=3").status_code == 429     # share links count too
    assert client.get("/").status_code == 200                            # other pages don't


def test_a_drawn_reading_counts_once_against_the_limit(client, monkeypatch):
    """Drawing a reading is the POST and then the report page it redirects to: one reading, so
    one count. The limit of N readings lets N draws through, each with its report shown."""
    monkeypatch.setattr(app_module, "reading_visitors", FailedLogins(attempts=3, window=600))
    links = []
    for _ in range(3):
        r = post(client, follow=False)
        assert r.status_code == 303
        links.append(r.headers["location"])
        assert client.get(links[-1]).status_code == 200                 # its own report, not counted
    assert post(client, follow=False).status_code == 429                # the fourth draw
    assert client.get(links[0]).status_code == 429                      # a reload does count


def test_only_the_first_view_of_a_draw_is_free(client, monkeypatch):
    monkeypatch.setattr(app_module, "reading_visitors", FailedLogins(attempts=3, window=600))
    link = post(client, follow=False).headers["location"]               # 1
    assert client.get(link).status_code == 200                          # free
    assert client.get(link).status_code == 200                          # 2
    assert client.get("/report/someone-elses").status_code != 429       # 3 (locks after)
    assert client.get(link).status_code == 429


def test_security_headers(client, monkeypatch):
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    for path in ["/", "/static/js/index.js", "/robots.txt"]:
        r = client.get(path)
        assert r.headers["x-content-type-options"] == "nosniff"
        assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
        assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"
        assert "strict-transport-security" not in r.headers          # plain http here
    assert client.get("https://testserver/").headers["strict-transport-security"] == "max-age=31536000"
    monkeypatch.setenv("APP_PASSWORD", "s3cret")
    assert client.get("/").headers["x-frame-options"] == "DENY"     # the password prompt too


def test_head_answers_like_get(client, monkeypatch):
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    for path in ["/", "/start", "/robots.txt", "/static/js/index.js"]:
        got, head = client.get(path), client.head(path)
        assert head.status_code == got.status_code == 200, path
        assert head.content == b""
        assert head.headers["content-type"] == got.headers["content-type"]
        assert head.headers["x-content-type-options"] == "nosniff"
    assert client.head("/no-such-page").status_code == 404
    assert client.head("/today", follow_redirects=False).status_code == 301
    monkeypatch.setenv("APP_PASSWORD", "s3cret")
    assert client.head("/").status_code == 401                       # still behind the password


def test_api_docs_are_off(client):
    for path in ["/docs", "/redoc", "/openapi.json"]:
        assert client.get(path).status_code == 404


# ---------- app: web performance ----------

def test_pages_are_compressed(client):
    for headers, encoding in [({"Accept-Encoding": "br, gzip"}, "br"),
                              ({"Accept-Encoding": "gzip"}, "gzip"),
                              ({"Accept-Encoding": "identity"}, None)]:
        r = client.get("/", headers=headers)
        assert r.status_code == 200 and "<!DOCTYPE html>" in r.text      # httpx decodes br/gzip
        assert r.headers.get("content-encoding") == encoding
        assert "Accept-Encoding" in r.headers["vary"]


def test_catalog_uses_versioned_webp_thumbnails(client, monkeypatch):
    monkeypatch.setattr(app_module, "fetch_all_cards", lambda conn: [{"title": "X - Fortune"}])
    html = client.get("/pick").text
    assert '/static/cards/thumb/x---fortune.webp?v=' in html
    assert 'loading="lazy"' in html and "/static/images/" not in html    # no full-size JPG scans
    assert 'src="/static/js/index.js?v=' in html and "defer" in html


def test_reference_tables_are_read_once_per_process(client, monkeypatch):
    calls = {"deck": 0, "rows": 0, "connect": 0}

    def fake_deck(conn):
        calls["deck"] += 1
        return [{"card_id": 1, "title": "X - Fortune", "arcana_type": "Major", "key_scale": 1}]

    def fake_rows(conn, titles):
        calls["rows"] += 1
        return {t: fake_card(t) for t in titles}

    def connect():
        calls["connect"] += 1
        return nullcontext(object())

    monkeypatch.setattr(app_module, "fetch_all_cards", fake_deck)
    monkeypatch.setattr(app_module, "fetch_cards_correspondences", fake_rows)
    monkeypatch.setattr(app_module, "get_db_connection", connect)
    for _ in range(3):
        assert client.get("/maps").status_code == 200
    assert calls == {"deck": 1, "rows": 1, "connect": 2}     # first request only


def test_card_rows_are_copies(monkeypatch):
    monkeypatch.setattr(app_module, "_reference_cache",
                        {"deck": [{"title": "A"}], "rows": {"A": fake_card("A")}})
    row = app_module.card_rows(["A", "missing"])
    assert list(row) == ["A"]
    row["A"]["title"] = "changed"
    assert app_module.reference_rows()["A"]["title"] == "A"


def test_static_url_is_cached_briefly(monkeypatch):
    from ootk import assets
    monkeypatch.setattr(assets, "_url_cache", {})
    url = assets.static_url("js/index.js")
    assert url.startswith("/static/js/index.js?v=") and assets.static_url("js/index.js") == url
    assert assets.static_url("js/missing.js") is None
    assert set(assets._url_cache) == {"js/index.js", "js/missing.js"}


def test_static_cache_headers(client):
    url = app_module.static_url("js/index.js")
    r = client.get(url, headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200
    assert r.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert r.headers["content-encoding"] == "gzip"
    assert client.get("/static/js/index.js").headers["cache-control"] == "public, max-age=3600"
    image = client.get(app_module.card_image_url("X - Fortune"), headers={"Accept-Encoding": "gzip"})
    assert image.headers["content-type"] == "image/webp"
    assert "content-encoding" not in image.headers                         # already compressed


def test_static_version_follows_content_not_mtime(tmp_path, monkeypatch):
    """A deploy re-checks every file out with a new mtime; unchanged files keep their URL
    (so Cloudflare's copy stays good) and a changed file gets a new one."""
    import os
    from ootk import assets
    monkeypatch.setattr(assets, "STATIC_DIR", tmp_path)
    monkeypatch.setattr(assets, "_url_cache", {})
    monkeypatch.setattr(assets, "_hash_cache", {})
    f = tmp_path / "a.css"
    f.write_text("body{}")
    first = assets.static_url("a.css")
    os.utime(f, ns=(1, 1))
    assets._url_cache.clear()
    assert assets.static_url("a.css") == first
    f.write_text("body{color:red}")
    assets._url_cache.clear()
    assert assets.static_url("a.css") != first


def test_pages_are_never_kept_by_shared_caches(client):
    for path in ("/", "/method", "/start"):
        assert client.get(path).headers["cache-control"] == "private, no-cache", path
    assert client.get("/healthz").headers["cache-control"] == "no-store"
    assert client.get("/favicon.ico").headers["cache-control"] == "public, max-age=86400"


def test_report_happy_path_and_raw_storage(client):
    r = post(client, topic="Love & War <3", significator="O'Brien")
    assert r.status_code == 200
    # stored raw, not pre-escaped (no double escaping)
    assert client.saved["topic"] == "Love & War <3"
    # hand-picked triad: no significator position, so the typed significator is not claimed
    assert client.saved["significator"] == "None (spread has no significator position)"
    assert client.saved["n"] == 3
    assert client.saved["dignity"] is not None      # dignity matrix reaches the DB layer


def test_manual_significator_is_the_card_in_position_1(client):
    cards = ",".join(["O'Brien"] + [f"Card {i}" for i in range(74)])
    assert post(client, spread_key="12", selected_cards=cards, significator="Knight of Swords").status_code == 200
    assert client.saved["significator"] == "O'Brien"                  # stored raw, not escaped


def test_form_errors_render_a_page_with_a_way_back(client):
    r = post(client, selected_cards="A,B")
    assert r.status_code == 400 and r.json()["detail"].startswith("'Triad")   # API clients: JSON
    r = client.post("/generate_report", headers={"Accept": "text/html"},
                    data={"spread_key": "<b>", "selected_cards": "A,B,C"})
    assert r.status_code == 400 and "text/html" in r.headers["content-type"]   # browsers: a page
    assert "Go back" in r.text
    assert "&lt;b&gt;" in r.text and "<b>" not in r.text                        # escaped
    assert "issues/new?template=bug_report.yml" in r.text                      # and a way to report it


def test_pages_link_to_bug_report_and_contact(client):
    for page in (client.get("/").text, post(client).text):              # settings and report pages
        assert 'class="site-footer"' in page
        assert "/issues/new?template=bug_report.yml" in page and 'href="/contact"' in page


def test_pages_have_description_previews_and_icons(client, monkeypatch):
    monkeypatch.setenv("SITE_URL", "https://example.org/")
    for path in ("/", "/pick"):
        page = client.get(path).text
        assert '<meta name="description"' in page and 'name="robots"' not in page
        assert '<meta property="og:image" content="https://example.org/static/site/og-image.jpg">' in page
        assert f'<link rel="canonical" href="https://example.org{path}">' in page
        assert 'name="twitter:card" content="summary_large_image"' in page
        assert 'href="/favicon.ico"' in page and 'href="data:,"' not in page
    report = post(client).text
    assert '<meta name="robots" content="noindex">' in report    # readings stay unlisted
    assert 'rel="canonical"' not in report and 'property="og:image"' in report


def test_a_share_link_preview_names_the_share_link_itself(seeded_client, monkeypatch):
    """Link previews re-read og:url, so a shared reading must name its whole address: the bare
    /reading without the seed is an error page. Listed pages keep the clean address."""
    monkeypatch.setenv("SITE_URL", "https://example.org/")
    page = seeded_client.get("/reading?seed=12345&spread=3").text
    assert '<meta property="og:url" content="https://example.org/reading?seed=12345&amp;spread=3">' in page
    front = seeded_client.get("/?spread=1").text
    assert '<meta property="og:url" content="https://example.org/">' in front


def test_robots_sitemap_and_favicon(client, monkeypatch):
    monkeypatch.delenv("SITE_URL", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://ootk.example.com")
    robots = client.get("/robots.txt")
    assert robots.status_code == 200 and robots.headers["content-type"].startswith("text/plain")
    assert "Disallow: /report/" in robots.text and "Disallow: /reading" in robots.text
    assert "Sitemap: https://ootk.example.com/sitemap.xml" in robots.text
    sitemap = client.get("/sitemap.xml")
    assert sitemap.headers["content-type"].startswith("application/xml")
    assert "<loc>https://ootk.example.com/</loc>" in sitemap.text
    assert "<loc>https://ootk.example.com/pick</loc>" in sitemap.text and "/report" not in sitemap.text
    for path in ("/start", "/maps", "/method"):
        assert f"<loc>https://ootk.example.com{path}</loc>" in sitemap.text
    assert "<loc>https://ootk.example.com/cards</loc>" in sitemap.text and "/day/" not in sitemap.text
    icon = client.get("/favicon.ico")
    assert icon.status_code == 200 and icon.headers["content-type"] == "image/x-icon"
    for name in ("site/favicon.svg", "site/apple-touch-icon.png", "site/og-image.jpg"):
        assert client.get(f"/static/{name}").status_code == 200


def test_card_pages_list_every_card_and_are_in_the_sitemap(client, monkeypatch):
    monkeypatch.setenv("SITE_URL", "https://example.org")
    deck = [{"title": t} for t in ("0 - The Fool", "XIX - The Sun", "2 of Wands - Dominion", "Knight of Swords")]
    monkeypatch.setattr(app_module, "reference_deck", lambda: deck)
    rows = {"0 - The Fool": fake_card("0 - The Fool", suit=None, arcana="Major", attribution="Air"),
            "XIX - The Sun": fake_card("XIX - The Sun", suit=None, arcana="Major", attribution="Sun"),
            "2 of Wands - Dominion": fake_card("2 of Wands - Dominion"),
            "Knight of Swords": fake_card("Knight of Swords", suit="Swords", arcana="Court")}
    monkeypatch.setattr(app_module, "reference_rows", lambda: rows)
    assert [app_module.card_page_slug(c["title"]) for c in deck] == [
        "the-fool", "the-sun", "2-of-wands", "knight-of-swords"]
    index = client.get("/cards")
    assert index.status_code == 200
    sitemap = client.get("/sitemap.xml").text
    assert "<loc>https://example.org/cards</loc>" in sitemap
    for slug in ("the-fool", "the-sun", "2-of-wands", "knight-of-swords"):
        assert f'href="/card/{slug}"' in index.text
        assert f"<loc>https://example.org/card/{slug}</loc>" in sitemap
        page = client.get(f"/card/{slug}")
        assert page.status_code == 200 and "in the Thoth Tarot</h1>" in page.text
        assert f'<link rel="canonical" href="https://example.org/card/{slug}">' in page.text
    sun = client.get("/card/the-sun").text
    assert 'href="/card/the-fool">&larr; The Fool' in sun and 'href="/card/2-of-wands">2 of Wands &rarr;' in sun
    assert client.get("/card/the-moon", headers={"accept": "text/html"}).status_code == 404


def test_card_pages_call_a_small_cards_sephira_a_sephira(client, monkeypatch):
    """The letter column holds a Sephira for the small cards (Tiphareth for a 6), so their
    pages say Sephira; the Trumps and courts keep Hebrew letter."""
    reference = json.loads((Path(__file__).parent / "fixtures" / "reference_cards.json").read_text())
    monkeypatch.setattr(app_module, "reference_deck", lambda: reference["deck"])
    monkeypatch.setattr(app_module, "reference_rows", lambda: reference["rows"])
    six = client.get("/card/6-of-wands").text
    assert "<dt>Sephira</dt>" in six and "<dt>Hebrew letter</dt>" not in six
    assert "(Tiphareth)</dd>" in six
    assert "Hebrew letter" not in re.search(r'<meta name="description" content="([^"]*)"', six).group(1)
    ace = client.get("/card/ace-of-cups").text
    assert "<dt>Sephira</dt>" in ace and "(Kether)" in ace
    for slug in ("the-star", "knight-of-wands"):
        page = client.get(f"/card/{slug}").text
        assert "<dt>Hebrew letter</dt>" in page and "<dt>Sephira</dt>" not in page


def test_sitemap_survives_the_database_being_down(client, monkeypatch):
    def down():
        raise app_module.psycopg.OperationalError("asleep")
    monkeypatch.setattr(app_module, "reference_deck", down)
    sitemap = client.get("/sitemap.xml")
    assert sitemap.status_code == 200 and "/card/" not in sitemap.text and "/cards</loc>" in sitemap.text


def test_health_check_needs_no_database_password_or_redirect(client, monkeypatch):
    def no_db():
        raise AssertionError("the health check must not touch the database")
    monkeypatch.setattr(app_module, "get_db_connection", no_db)
    monkeypatch.setenv("APP_PASSWORD", "s3cret")
    monkeypatch.setenv("SITE_URL", "https://tarotthoth.com")
    for url in ["/healthz", "https://ootk.onrender.com/healthz"]:
        r = client.get(url, follow_redirects=False)
        assert r.status_code == 200 and r.text == "ok", url
        assert r.headers["cache-control"] == "no-store"
        assert client.head(url, follow_redirects=False).status_code == 200
    assert client.get("/").status_code == 401                        # everything else still asks


def test_start_page_describes_the_app_to_search_engines(client):
    page = client.get("/").text
    data = json.loads(page.split('<script type="application/ld+json">')[1].split("</script>")[0])
    assert data["@type"] == "WebApplication" and data["offers"]["price"] == "0"


def test_old_render_address_moves_to_the_own_domain(client, monkeypatch):
    old = "https://ootk.onrender.com"
    monkeypatch.delenv("SITE_URL", raising=False)
    assert client.get(f"{old}/robots.txt", follow_redirects=False).status_code == 200  # no SITE_URL yet
    monkeypatch.setenv("SITE_URL", "https://tarotthoth.com")
    r = client.get(f"{old}/tarot/ai-tarot-reading?x=1", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "https://tarotthoth.com/tarot/ai-tarot-reading?x=1"
    assert client.head(f"{old}/", follow_redirects=False).status_code == 301
    assert client.get("https://tarotthoth.com/robots.txt").status_code == 200   # the domain itself
    assert client.get("/robots.txt").status_code == 200                         # local and tests
    monkeypatch.setenv("SITE_URL", "https://ootk.onrender.com")                  # pointing at itself
    assert client.get(f"{old}/robots.txt", follow_redirects=False).status_code == 200


def test_google_site_verification_file(client):
    page = client.get("/google2b71e1d47428ebc8.html")
    assert page.status_code == 200
    assert page.text == "google-site-verification: google2b71e1d47428ebc8.html"


def test_guide_pages_render_and_link_each_other(client, monkeypatch):
    for path, heading in [("/start", "Your first reading, step by step"),
                          ("/maps", "Pick a card"), ("/method", ">Limits<")]:
        page = client.get(path)
        assert page.status_code == 200 and heading in page.text
        assert f'<a href="{path}" aria-current="page">' in page.text      # nav marks this page
        assert 'class="site-footer"' in page.text and 'rel="canonical"' in page.text
        assert 'href="/library">' not in page.text                        # no menu, footer or text link
    assert 'href="/start"' in client.get("/").text                       # start page links in
    assert 'href="/library">' not in client.get("/").text


def test_landing_pages_match_their_keywords_and_are_listed(client, monkeypatch):
    monkeypatch.setenv("SITE_URL", "https://example.org")
    sitemap = client.get("/sitemap.xml").text
    for slug, page in app_module.LANDING_PAGES.items():
        html = client.get(f"/tarot/{slug}")
        assert html.status_code == 200 and f"<h1>{page['title']}</h1>" in html.text
        assert f'href="/?spread={page["spread"]}#readingForm"' in html.text   # Draw opens its spread
        assert page["spread"] in app_module.SPREADS
        assert f'<link rel="canonical" href="https://example.org/tarot/{slug}">' in html.text
        assert f"<loc>https://example.org/tarot/{slug}</loc>" in sitemap
    assert client.get("/tarot/<script>").status_code == 404                # nothing is echoed back
    assert client.get("/tarot/free-tarot", headers={"accept": "text/html"}).status_code == 404


def test_retired_keyword_pages_forward_and_leave_the_sitemap(client):
    sitemap = client.get("/sitemap.xml").text
    for slug, target in app_module.RETIRED_LANDING_PAGES.items():
        assert slug not in app_module.LANDING_PAGES
        r = client.get(f"/tarot/{slug}?x=1", follow_redirects=False)
        assert r.status_code == 301 and r.headers["location"] == target
        assert client.get(target).status_code == 200                       # lands on a real page
        assert f"/tarot/{slug}<" not in sitemap


def test_history_page_is_retired_and_forwards_to_further_reading(client):
    r = client.get("/history", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/start#readingTitle"
    assert 'href="/history"' not in client.get("/start").text      # footer and nav drop it
    assert "/history" not in client.get("/sitemap.xml").text


def test_library_folds_into_start_here(client):
    r = client.get("/library", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/start#glossaryTitle"
    assert "/library" not in client.get("/sitemap.xml").text
    start = client.get("/start").text
    assert 'id="glossaryTitle">Words in a report' in start and 'id="readingTitle">Further reading' in start
    glossary = app_module.load_glossary()
    for t in glossary["terms"]:
        assert f'<dt id="{t["term"].lower().replace(" ", "-")}">{t["term"]}</dt>' in start
    for r in glossary["reading"]:
        assert r["url"] in start


def test_start_here_links_preselect_each_spread(client):
    page = client.get("/start").text
    for key in app_module.OFFERED_SPREADS:
        assert f'href="/?spread={key}#readingForm"' in page
    for key in ("5", "8", "9", "10", "11"):
        assert f'href="/?spread={key}#readingForm"' not in page


def test_spread_picker_groups_every_spread_by_stage_and_starts_on_three_cards(client):
    staged = [key for _, _, keys, _ in app_module.SPREAD_STAGES for key in keys]
    # Each offered spread once, the Book T Opening of the Key (not in SPREADS: its positions
    # depend on the draw) in the last stage. Spreads 8-11 are spread 12's operations, off the menu.
    assert staged == app_module.OFFERED_SPREADS and len(set(staged)) == len(staged)
    assert set(app_module.SPREADS) | {app_module.BOOK_T_KEY} == set(staged) | {"5", "8", "9", "10", "11"}
    page = client.get("/").text
    assert page.count("<optgroup") == len(app_module.SPREAD_STAGES)
    picker = page[page.index('id="spreadSelect"'):page.index("</select>", page.index('id="spreadSelect"'))]
    for key in ("5", "8", "9", "10", "11"):
        assert f'<option value="{key}"' not in picker
    assert f'<option value="{app_module.DEFAULT_SPREAD}" selected>' in page


def test_report_opens_on_the_next_step_not_the_settings(client):
    page = post(client).text
    assert page.index('id="nowStep"') < page.index('id="summary"') < page.index('id="readingDetails"')
    assert "<span>Your reading</span>" in page and '<h1 id="pageTitle">Triad</h1>' in page
    assert page.index('class="site-bar"') < page.index('id="nowStep"')   # same OOTK bar as the start page


def test_report_shows_cards_first_and_folds_the_workings(client):
    page = post(client).text
    cards, fold = page.index('id="yourCards"'), page.index('<details class="workings" id="workings">')
    end = page.index('id="nextStep"')
    assert page.index('id="nowStep"') < cards < fold < end
    # Every card of a one-operation spread is shown large, before the fold.
    assert page[cards:fold].count('class="simple-card"') == 3
    # The totals, the operations, the reading details and the full prompt sit inside the fold.
    for part in ('id="summary"', 'id="filters"', 'id="readingDetails"', 'id="promptSection"'):
        assert fold < page.index(part) < end
    # One main action in the banner (the save step before it, hidden until a draw, has its own).
    banner = page[page.index('id="nowStep"'):cards]
    assert banner.count("data-download-md") == 1 and "data-download-json" not in page[:cards]


def test_examples_page_is_retired_and_forwards_to_the_sample(client):
    r = client.get("/examples", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == app_module.SAMPLE_READING_LINK
    assert 'href="/examples"' not in client.get("/start").text           # nav, footer and button
    assert "/examples" not in client.get("/sitemap.xml").text
    slug = next(iter(app_module.LANDING_PAGES))
    link = app_module.SAMPLE_READING_LINK.replace("&", "&amp;")
    assert f'href="{link}"' in client.get(f"/tarot/{slug}").text


def test_glossary_terms_are_sorted_and_have_text():
    glossary = app_module.load_glossary()
    names = [t["term"].lower() for t in glossary["terms"]]
    assert names == sorted(names) and len(set(names)) == len(names)
    assert all(t["text"].strip() for t in glossary["terms"])
    assert all(r["url"].startswith("https://") for r in glossary["reading"])


def test_spread_12_needs_75_cards(client):
    cards = ",".join(f"Card {i}" for i in range(75))
    assert post(client, follow=False, spread_key="12", selected_cards=cards).status_code == 303
    assert len(client.lookups) == 1 and len(client.lookups[0]) == 75   # one batched lookup
    assert post(client, spread_key="12", selected_cards="A,B,C").status_code == 400


def test_report_names_no_lens(client):
    """The four lenses (macro frameworks) were retired in December 2026."""
    r = post(client, framework="soul_formation")         # an older form's field is ignored
    assert r.status_code == 200
    assert "Framework" not in client.saved["notes"] and "<span>Framework</span>" not in r.text
    assert "Macro Cabbalistic Framework" not in r.text and "Framework Basis" not in r.text
    assert "framework" not in client.saved["report_settings"]
    assert 'name="framework"' not in client.get("/").text


def test_gui_dignities_stay_inside_each_operation(client):
    cards = ",".join(f"Card {i}" for i in range(75))
    assert post(client, spread_key="12", selected_cards=cards).status_code == 200
    pairs = {(d["from_index"], d["to_index"]) for d in client.saved["dignity"]}
    # Op boundaries for spread 12: 15 | 12 | 12 | 36 cards
    for last_of_op in (14, 26, 38):
        assert (last_of_op, last_of_op + 1) not in pairs
    # Op 1 scores its 8 heap pairs; each wheel its consecutive pairs plus the closing pair.
    assert len(pairs) == 8 + 12 + 12 + 36


def test_every_spread_position_count_matches(client):
    for key in app_module.OFFERED_SPREADS:
        if key == spreads.BOOK_T_KEY:
            continue
        n = len(spreads.spread_positions(key))
        cards = ",".join(f"Card {i}" for i in range(n))
        assert post(client, spread_key=key, selected_cards=cards).status_code == 200, key


# ---------- engine: pure functions ----------

def results_for(*cards):
    return [{"position_number": i + 1, "position_name": f"P{i+1}", "card_data": c}
            for i, c in enumerate(cards)]


def test_dignity_scores():
    fire = fake_card("F", "Wands", attribution="Fire")
    air = fake_card("A", "Swords", attribution="Air")
    water = fake_card("W", "Cups", attribution="Water")
    earth = fake_card("E", "Disks", attribution="Earth")
    score = lambda a, b: analysis.calculate_elemental_dignities(results_for(a, b))[0]["score"]
    # Book T: same element strong, opposites contrary, every other pair friendly.
    assert score(fire, fire) == 2
    assert score(fire, water) == -2
    assert score(air, earth) == -2
    for a, b in [(fire, air), (fire, earth), (water, air), (water, earth)]:
        assert score(a, b) == score(b, a) == 1


@pytest.mark.parametrize("angle,aspect", [
    (0, "Conjunction"), (60, "Sextile"), (90, "Square"),
    (120, "Trine"), (180, "Opposition"), (150, "Quincunx"), (210.1, "Quincunx"),
    (30, "Minor"), (163.8, "Minor"),
])
def test_spatial_aspects(angle, aspect):
    assert aspect in analysis.calculate_spatial_aspect(angle)[0]


def test_shuffle_is_deterministic_and_a_permutation():
    from ootk.shuffle import shuffle_deck
    deck = [{"title": f"C{i}"} for i in range(78)]
    a = shuffle_deck(deck, "1568")
    b = shuffle_deck(deck, "1568")
    c = shuffle_deck(deck, "1569")
    assert a == b
    assert a != c
    assert sorted(x["title"] for x in a) == sorted(x["title"] for x in deck)
    assert deck[0]["title"] == "C0"  # input list is not mutated


def test_int_and_str_seed_give_same_deck():
    from ootk.shuffle import shuffle_deck
    deck = list(range(78))
    assert shuffle_deck(deck, 1568) == shuffle_deck(deck, "1568")


def test_seed_required():
    from ootk.shuffle import shuffle_deck
    with pytest.raises(ValueError):
        shuffle_deck([1, 2, 3], None)


def test_all_entry_points_use_the_single_shuffler():
    """The CLI and the web GUI must draw with ootk.shuffle.draw_spread, not their own."""
    from ootk import cli
    assert cli.draw_spread is shuffle.draw_spread
    assert app_module.draw_spread is shuffle.draw_spread


def test_draw_spread_pins_significator_and_keeps_seed_order():
    deck = [{"card_id": i, "title": f"C{i}"} for i in range(78)]
    sig = deck[10]
    positions = spreads.spread_positions("12")
    titles, pinned = shuffle.draw_spread(deck, "1568", positions, sig)
    assert pinned and titles[0] == "C10"
    assert len(titles) == 75
    rest = [c["title"] for c in shuffle.shuffle_deck(deck, "1568") if c["card_id"] != 10]
    assert titles[1:15] == rest[:14]                              # Op 1: same order as before
    # Each later operation reshuffles the whole deck: no card twice inside it, and the
    # significator can fall there too.
    for op, (start, end) in enumerate(((15, 27), (27, 39), (39, 75)), start=2):
        again = [c["title"] for c in shuffle.shuffle_deck(deck, f"1568|op{op}")]
        assert titles[start:end] == again[:end - start]
    assert shuffle.duplicate_in_operation(positions, titles) is None
    # No significator position: nothing is pinned and the shuffled deck is dealt from the top.
    titles, pinned = shuffle.draw_spread(deck, "1568", spreads.spread_positions("3"), sig)
    assert not pinned
    assert titles == [c["title"] for c in shuffle.shuffle_deck(deck, "1568")][:3]


def test_significator_places_follow_the_book_t_deal():
    deck = [{"card_id": i, "title": f"C{i}"} for i in range(78)]
    sig = deck[10]
    positions = spreads.spread_positions("12")
    places = shuffle.significator_places(deck, "1568", positions, sig)
    assert [p["op"] for p in places] == [1, 2, 3, 4]
    # Op 1: Book T's cut of the seed's own shuffle; the top quarter is Heh final.
    at = [c["card_id"] for c in shuffle.shuffle_deck(deck, "1568")].index(10)
    assert places[0]["place"].startswith("the " + shuffle.IHVH_PACKS[3 - at * 4 // 78][0] + " pack")
    assert shuffle.ihvh_pack_index(0, 78) == 3 and shuffle.ihvh_pack_index(77, 78) == 0
    # A seed given as the number 0 places the significator just as "0" does.
    assert shuffle.significator_places(deck, 0, positions, sig) == shuffle.significator_places(deck, "0", positions, sig)
    # Later operations deal the whole deck round, one card to each place in turn, so the
    # drawn cards are the first dealt to each and the significator's pack is its index mod n.
    titles, _ = shuffle.draw_spread(deck, "1568", positions, sig)
    for p, (start, n) in zip(places[1:], ((15, 12), (27, 12), (39, 36))):
        at = [c["card_id"] for c in shuffle.shuffle_deck(deck, f"1568|op{p['op']}")].index(10)
        assert p["shown"] == (at < n) == ("C10" in titles[start:start + n])
        assert positions[start + at % n].endswith(p["place"])
        assert p["position"] == start + at % n + 1
        assert not p["place"].startswith("[Op")
    # Over many seeds every operation places the significator somewhere.
    for seed in range(50):
        assert len(shuffle.significator_places(deck, str(seed), positions, sig)) == 4
    assert len(shuffle.significator_places(deck, "1", spreads.spread_positions("8"), sig)) == 1
    # Nothing to place without a seed, a significator, or a significator position.
    assert shuffle.significator_places(deck, None, positions, sig) == []
    assert shuffle.significator_places(deck, "1", positions, None) == []
    assert shuffle.significator_places(deck, "1", spreads.spread_positions("9"), sig) == []


# ---------- engine: fixed bugs (regression tests) ----------

def test_db_config_reads_env_and_falls_back_to_local_defaults(monkeypatch):
    monkeypatch.setenv("DB_NAME", "fromenv")
    for name in ("DB_HOST", "DB_PORT", "DB_USER"):
        monkeypatch.delenv(name, raising=False)
    out = db.load_db_config()
    assert out["dbname"] == "fromenv"
    assert (out["host"], out["port"], out["user"]) == ("localhost", 5432, "postgres")


@pytest.mark.parametrize("card,expected", [
    ({"title": "The Empress", "suit": None, "attribution": "Venus"}, "Earth"),
    ({"title": "The Magus", "suit": None, "attribution": "Mercury"}, "Air"),
    ({"title": "The Priestess", "suit": None, "attribution": "Moon"}, "Water"),
    ({"title": "The Tower", "suit": None, "attribution": "Mars"}, "Fire"),
    ({"title": "The Emperor", "suit": None, "attribution": "Aries"}, "Fire"),
    ({"title": "Ace of Cups", "suit": "Cups", "attribution": "Fire"}, "Water"),  # suit wins
    ({"title": "Chair Card", "suit": None, "attribution": "Chair"}, "Spirit"),   # no substring match
])
def test_derive_primary_element(card, expected):
    assert analysis.derive_primary_element(card) == expected


def test_spatial_empty_for_uncoordinated_spreads():
    cards = [fake_card(f"C{i}") for i in range(4)]
    for key in ("7", "9", "11", "12"):
        assert analysis.analyze_spatial_vectors(results_for(*cards), key) == []


def test_celtic_cross_pairs_are_its_named_pairs():
    # Waite's cross: 1 with 2, crown with beneath, behind with before, the staff 7 up to 10,
    # and the matter now with the outcome. Deal order would join 2-3, 4-5, 6-7.
    assert len(spreads.spread_positions("14")) == 10 == len(spreads.SPREAD_DEFAULT_COORDINATES["14"])
    assert analysis.segment_pairs("14", 10) == [(0, 1), (2, 3), (4, 5), (6, 7), (7, 8), (8, 9), (0, 9)]
    cards = [fake_card(f"C{i}") for i in range(10)]
    dignity = analysis.calculate_elemental_dignities(results_for(*cards), "14")
    assert [(d["from_index"], d["to_index"]) for d in dignity] == analysis.segment_pairs("14", 10)
    out = analysis.analyze_spatial_vectors(results_for(*cards), "14")
    assert [(o["from_index"], o["to_index"]) for o in out] == analysis.segment_pairs("14", 10)
    assert all(o["aspect"] == "Cross Pair" and o["aspect_name"] is None for o in out)
    assert all(o["score_modifier"] == 0 and o["delta_angle"] is None for o in out)


def test_celtic_cross_report_and_web(seeded_client):
    from ootk import visual
    results, dignity, spatial = _spread_parts("14", [fake_card(f"C{i}") for i in range(10)])
    view = visual.build_report_view("14", results, analysis.analyze_elemental_balance(results),
                                    dignity, spatial)
    assert view["segments"][0]["drawing"]["kind"] == "layout"
    assert not any(c["aspects"] for c in view["card_details"])   # named pairs, no aspect lines
    counts = analysis.analyze_elemental_balance(results)
    solids, _ = analysis.analyze_platonic_topology(results)
    prompt = report.build_analytical_prompt(spreads.SPREADS["14"]["name"], "", "", "1", results, counts,
                                            dignity, spatial)
    assert "The Celtic Cross is not a wheel" in prompt and "heap" not in prompt.lower()
    r = post(seeded_client, spread_key="14", draw_mode="seed", seed="1568", selected_cards="")
    assert r.status_code == 200 and "Celtic Cross" in r.text
    assert "Celtic Cross" in seeded_client.get("/tarot/celtic-cross-spread").text


def test_relationship_pairs_are_its_named_pairs():
    # You with them, what joins with what divides, advice with where it is heading.
    # Deal order would join 2-3 and 4-5.
    assert len(spreads.spread_positions("15")) == 6 == len(spreads.SPREAD_DEFAULT_COORDINATES["15"])
    assert analysis.segment_pairs("15", 6) == [(0, 1), (2, 3), (4, 5)]
    cards = [fake_card(f"C{i}") for i in range(6)]
    dignity = analysis.calculate_elemental_dignities(results_for(*cards), "15")
    assert [(d["from_index"], d["to_index"]) for d in dignity] == [(0, 1), (2, 3), (4, 5)]
    out = analysis.analyze_spatial_vectors(results_for(*cards), "15")
    assert [(o["from_index"], o["to_index"]) for o in out] == [(0, 1), (2, 3), (4, 5)]
    assert all(o["aspect"] == "Relationship Pair" and o["aspect_name"] is None for o in out)
    assert all(o["score_modifier"] == 0 and o["delta_angle"] is None for o in out)


def test_relationship_report_and_web(seeded_client):
    from ootk import visual
    results, dignity, spatial = _spread_parts("15", [fake_card(f"C{i}") for i in range(6)])
    view = visual.build_report_view("15", results, analysis.analyze_elemental_balance(results),
                                    dignity, spatial)
    assert view["segments"][0]["drawing"]["kind"] == "layout"
    assert not any(c["aspects"] for c in view["card_details"])   # named pairs, no aspect lines
    counts = analysis.analyze_elemental_balance(results)
    solids, _ = analysis.analyze_platonic_topology(results)
    prompt = report.build_analytical_prompt(spreads.SPREADS["15"]["name"], "", "", "1", results, counts,
                                            dignity, spatial)
    assert "The Relationship spread is not a wheel" in prompt and "heap" not in prompt.lower()
    r = post(seeded_client, spread_key="15", draw_mode="seed", seed="1568", selected_cards="")
    assert r.status_code == 200 and "Relationship" in r.text
    assert "Relationship" in seeded_client.get("/tarot/relationship-spread").text


def test_two_rows_pairs_are_its_row_and_column_neighbours():
    # Beside in each row, then down each column. Deal order would join 3 to 4.
    pairs = [(0, 1), (1, 2), (3, 4), (4, 5), (0, 3), (1, 4), (2, 5)]
    assert len(spreads.spread_positions("16")) == 6 == len(spreads.SPREAD_DEFAULT_COORDINATES["16"])
    assert analysis.segment_pairs("16", 6) == pairs
    cards = [fake_card(f"C{i}") for i in range(6)]
    dignity = analysis.calculate_elemental_dignities(results_for(*cards), "16")
    assert [(d["from_index"], d["to_index"]) for d in dignity] == pairs
    out = analysis.analyze_spatial_vectors(results_for(*cards), "16")
    assert [(o["from_index"], o["to_index"]) for o in out] == pairs
    assert all(o["aspect"] == "Row Pair" and o["aspect_name"] is None for o in out)


def test_two_rows_report_and_web(seeded_client):
    results, dignity, spatial = _spread_parts("16", [fake_card(f"C{i}") for i in range(6)])
    counts = analysis.analyze_elemental_balance(results)
    solids, _ = analysis.analyze_platonic_topology(results)
    prompt = report.build_analytical_prompt(spreads.SPREADS["16"]["name"], "", "", "1", results, counts,
                                            dignity, spatial)
    assert "Two rows of three is not a wheel" in prompt and "heap" not in prompt.lower()
    r = post(seeded_client, spread_key="16", draw_mode="seed", seed="1568", selected_cards="")
    assert r.status_code == 200 and "Two rows of three" in r.text
    assert "Six Card Tarot Spread" in seeded_client.get("/tarot/six-card-spread").text


def test_spatial_centre_node_has_no_fake_aspect():
    cards = [fake_card(f"C{i}") for i in range(3)]
    out = analysis.analyze_spatial_vectors(results_for(*cards), "3")
    assert [o["aspect"] for o in out] == ["Centre Node", "Centre Node"]
    assert all(o["score_modifier"] == 0 for o in out)


def test_op1_heap_pairs_take_no_aspect():
    # Pairs side by side in one heap (2-3, 4-5) used to read as a 0.8 deg Conjunction (+2).
    cards = [fake_card(f"C{i}") for i in range(15)]
    out = analysis.analyze_spatial_vectors(results_for(*cards), "8")
    assert len(out) == 8                      # the heap's named pairs, as the dignities score them
    assert all(o["aspect"] == "Heap Pair" and o["aspect_name"] is None for o in out)
    assert all(o["score_modifier"] == 0 and o["delta_angle"] is None for o in out)
    assert out[0]["distance"] == out[1]["distance"] == 0.5


def test_spatial_hexagram_uses_real_angles():
    cards = [fake_card(f"C{i}") for i in range(7)]
    out = analysis.analyze_spatial_vectors(results_for(*cards), "6")
    assert out[0]["aspect"].startswith("Sextile")          # apex -> right-top: 60 degrees
    assert out[-1]["aspect"] == "Centre Node"              # last pair touches the centre card


def test_hexagram_follows_the_golden_dawn_layout():
    # Planets as on the Tree of Life: Saturn top, Jupiter/Venus right, Mars/Mercury left,
    # Sun centre, Moon bottom.
    where = {"Saturn": (0.0, 1.0), "Jupiter": (0.866, 0.5), "Mars": (-0.866, 0.5),
             "Venus": (0.866, -0.5), "Mercury": (-0.866, -0.5), "Sun": (0.0, 0.0),
             "Moon": (0.0, -1.0)}
    labels = spreads.SPREADS["6"]["positions"]
    coords = spreads.SPREAD_DEFAULT_COORDINATES["6"]
    assert len(labels) == len(coords) == 7
    for label, xy in zip(labels, coords):
        assert xy == where[label.split()[1]], label


def test_card_is_dignified():
    matrix = [{"score": 2, "from_index": 0, "to_index": 1},
              {"score": -2, "from_index": 1, "to_index": 2},
              {"score": -2, "from_index": 2, "to_index": 3}]
    assert analysis.card_is_dignified(0, matrix) is True     # +2
    assert analysis.card_is_dignified(1, matrix) is True     # +2 + -2 = 0
    assert analysis.card_is_dignified(2, matrix) is False    # -4
    assert analysis.card_is_dignified(3, matrix) is False    # -2
    assert analysis.card_is_dignified(0, []) is True         # single card


# ---------- HTML export ----------

def build_report(tmp_path, monkeypatch, topic="Love & War <3", pos_prefix="[Op 1] "):
    monkeypatch.setattr(report, "BASE_DIR", tmp_path)
    cards = [fake_card("A", "Wands", attribution="Fire"),
             fake_card("B", "Swords", attribution="Air"),
             fake_card("C", "Cups", attribution="Water")]
    results = [{"position_number": i + 1, "position_name": f"{pos_prefix}Pos {i+1}", "card_data": c}
               for i, c in enumerate(cards)]
    counts = analysis.analyze_elemental_balance(results)
    dignity = analysis.calculate_elemental_dignities(results)
    spatial = analysis.analyze_spatial_vectors(results, "3")
    prompt = report.build_analytical_prompt("Triad <test>", topic, "Knight of Swords", "1568", results, counts,
                                        dignity, spatial, without=frozenset())
    report.generate_html_output(7, "Triad <test>", topic, prompt)
    return prompt, tmp_path / "output" / "ootk_output_7.html"


def test_html_export_escapes_user_text(tmp_path, monkeypatch):
    _, html_path = build_report(tmp_path, monkeypatch, topic="<script>alert(1)</script> & more")
    text = html_path.read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in text
    assert "&lt;script&gt;" in text


def test_html_export_declares_utf8(tmp_path, monkeypatch):
    """The prompt carries Hebrew letters and degree signs: without a charset a browser
    opening the file may guess another encoding and garble them."""
    _, html_path = build_report(tmp_path, monkeypatch)
    assert '<meta charset="utf-8">' in html_path.read_text(encoding="utf-8")


def test_unsaved_html_exports_dont_overwrite_each_other(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "BASE_DIR", tmp_path)
    times = iter(["20261007-050000", "20261007-050001"])

    class FakeNow:
        def __format__(self, spec):
            return next(times)

    monkeypatch.setattr(report, "datetime", type("dt", (), {"now": staticmethod(FakeNow)}))
    report.generate_html_output(None, "Triad", "", "one")
    report.generate_html_output(None, "Triad", "", "two")
    names = sorted(p.name for p in (tmp_path / "output").iterdir())
    assert names == ["ootk_output_unsaved_20261007-050000.html", "ootk_output_unsaved_20261007-050001.html"]


def test_html_export_keeps_the_whole_prompt(tmp_path, monkeypatch):
    """The exported file holds the prompt losslessly: unescaping its <pre> gives it back, & < > included."""
    prompt, html_path = build_report(tmp_path, monkeypatch)
    pre = re.search(r"<pre>(.*?)</pre>", html_path.read_text(encoding="utf-8"), re.DOTALL)
    assert html.unescape(pre.group(1)) == prompt


def test_prompt_states_repeated_facts_once():
    """The prompt keeps every value but says fixed facts once (shorter for the LLM)."""
    minor = dict(fake_card("5 of Disks - Worry", "Disks", attribution="Mercury in Taurus"),
                 path_or_sephira="Strength", hebrew_letter="גְּבוּרָה (Geburah)",
                 gd_hebrew_letter="גְּבוּרָה (Geburah)", spatial_type=None, spatial_dimension=None)
    major = fake_card("V - The Hierophant", None, arcana="Major", attribution="Taurus")
    results = [{"position_number": i + 1, "position_name": f"Pos {i+1}", "card_data": c}
               for i, c in enumerate([minor, major])]
    counts = analysis.analyze_elemental_balance(results)
    heap = [{"pair": "Pos 1 <-> Pos 2", "distance": 0.5, "delta_angle": None, "aspect": "Heap Pair",
             "description": "Neighbours in the deal", "score_modifier": 0}] * 2
    prompt = report.build_analytical_prompt("Test", "גְּבוּרָה?", "", "1", results, counts, [], heap,
                                            without=frozenset())
    assert "**Query/Intent Topic:** גְּבוּרָה?" in prompt          # the querent's text is untouched
    body = prompt.split("**Active Mapping System:**", 1)[1]
    assert "גבורה (Geburah)" in body and "גְּבוּרָה" not in body  # points dropped, name kept
    assert "Sephira (both systems)" not in prompt and "`Sephira_Point` (Nodal" not in prompt
    assert "Platonic" not in prompt and "Spatial Dimension" not in prompt    # report-only now
    assert prompt.count("A heap is not a wheel") == 1      # one sentence, not its drawing distances
    assert "Spatial Distance" not in prompt
    # Thoth and Golden Dawn agree on this card, so no comparison line; never a French column.
    assert "Comparative Hebrew Mapping" not in prompt and "French/Egyptian" not in prompt
    swapped = dict(major, title="XVII - The Star", attribution="Aquarius", hebrew_letter="ה (Heh)",
                   thoth_hebrew_letter="ה (Heh)", gd_hebrew_letter="צ (Tzaddi)")
    results[1]["card_data"] = swapped
    prompt = report.build_analytical_prompt("Test", "", "", "1", results, counts, [], heap,
                                            without=frozenset())
    assert "- **Comparative Hebrew Mapping**: Thoth: `ה (Heh)` | Golden Dawn: `צ (Tzaddi)`\n" in prompt


def test_prompt_names_its_last_line_so_a_cut_copy_is_noticed(tmp_path, monkeypatch):
    prompt, _ = build_report(tmp_path, monkeypatch)
    assert prompt.rstrip("\n").endswith("\nEND OF OOTK PROMPT (3 positions)")
    first_lines = prompt.split("**Operation/Spread:**", 1)[0]
    assert "very last line is `END OF OOTK PROMPT (3 positions)`" in first_lines
    assert "do not interpret the reading until you have all of it" in first_lines
    assert report.end_of_prompt_marker(1) == "END OF OOTK PROMPT (1 position)"


def test_spirit_bearing_cards():
    cards = [
        {"title": "0 - The Fool", "arcana_type": "Major", "hebrew_letter": "Shin (ש)", "attribution": "x"},
        {"title": "XX - The Aeon", "arcana_type": "Major", "hebrew_letter": "Resh (ר)", "attribution": "Fire / Spirit"},
        {"title": "Princess of Wands", "arcana_type": "Court", "hebrew_letter": "ש (Shin)", "attribution": "x"},
        {"title": "XIX - The Sun", "arcana_type": "Major", "hebrew_letter": "Qoph (ק)", "attribution": "Sun"},
    ]
    results = [{"position_number": i + 1, "card_data": c} for i, c in enumerate(cards)]
    assert analysis.spirit_bearing_cards(results) == [(1, "0 - The Fool"), (2, "XX - The Aeon")]


def _elements_section(cards):
    results = [{"position_number": i + 1, "position_name": f"Pos {i+1}", "card_data": c}
               for i, c in enumerate(cards)]
    counts = analysis.analyze_elemental_balance(results)
    prompt = report.build_analytical_prompt("Test", "", "", "1", results, counts, [], [])
    return counts, prompt.split("## 2. ELEMENTAL VECTOR DISTRIBUTION", 1)[1].split("---", 1)[0]


def test_empty_spirit_row_is_hidden_but_secondary_spirit_still_named():
    from ootk.visual import _element_rows
    fool = dict(fake_card("0 - The Fool", None, arcana="Major", attribution="Air"), hebrew_letter="Shin (ש)")
    sun = dict(fake_card("XIX - The Sun", None, arcana="Major", attribution="Sun"), hebrew_letter="Resh (ר)")
    counts, section = _elements_section([fool, sun])
    assert counts["Spirit"] == 0                       # every card counts under one of the four
    assert "(0.0%)" in section                         # empty four-element rows still show
    assert "Spirit**:" in section and "secondary quality only, on 1: Pos 1 (0 - The Fool)" in section
    assert "Spirit**: " not in section.replace("Spirit**: secondary", "")
    _counts, plain = _elements_section([sun])
    assert "Spirit" not in plain
    assert [r["element"] for r in _element_rows(counts)] == ["Fire", "Water", "Air", "Earth"]
    assert _element_rows({"Fire": 1, "Spirit": 1})[-1]["element"] == "Spirit"   # an unplaced card still shows


def test_minor_spatial_letter_is_labelled_as_sephira():
    card = {"title": "6 of Disks - Success", "arcana_type": "Minor", "suit": "Disks",
            "hebrew_letter": "תִּפְאֶרֶת (Tiphareth)", "path_or_sephira": "Beauty"}
    _dist, details = analysis.analyze_hebrew_spatial_distribution([{"position_number": 1, "card_data": card}])
    assert details[0]["letter"].startswith("none - Sephira")


# ---------- shared scoring rules ----------

def test_every_module_scores_aspects_the_same_way():
    """Layout and ring aspects both take their score and wording from ootk.rules."""
    from ootk import rules
    for aspect in rules.ASPECTS:
        label, nature, score = analysis.calculate_spatial_aspect(aspect.angle)
        assert (label, nature, score) == (rules.aspect_label(aspect), aspect.nature, aspect.score)
    for short, label, angle, nature, score in spreads.RING_ASPECTS:
        a = rules.ASPECTS_BY_NAME[short]
        assert (label, angle, nature, score) == (rules.aspect_label(a), a.angle, a.nature, a.score)


@pytest.mark.parametrize("angle,expected", [
    (15, "Conjunction"), (16, None), (50, "Sextile"), (100, "Square"),
    (145, "Quincunx"), (165, "Opposition"), (195, "Opposition"),
])
def test_layout_orbs_unchanged(angle, expected):
    from ootk import rules
    hit = rules.find_aspect(angle, "layout")
    assert (hit.name if hit else None) == expected


# ---------- web GUI: seeded draws, output formats, report view ----------

DECK = [{"card_id": i, "title": f"Card {i}", "arcana_type": "Minor", "key_scale": 1} for i in range(77)] + \
       [{"card_id": 77, "title": "Knight of Swords", "arcana_type": "Court", "key_scale": 1}]


@pytest.fixture
def seeded_client(client, monkeypatch):
    monkeypatch.setattr(app_module, "fetch_all_cards", lambda conn: DECK)
    return client


def test_seed_mode_draws_like_the_cli(seeded_client):
    positions = spreads.spread_positions("12")
    expected, _ = shuffle.draw_spread(DECK, "1568", positions, DECK[77])
    r = post(seeded_client, spread_key="12", draw_mode="seed", seed="1568", selected_cards="",
             significator="Knight of Swords")
    assert r.status_code == 200
    assert seeded_client.lookups[-1] == expected
    assert "1568" in r.text and "ootk --spread 12 --seed 1568" in r.text
    assert "PRNG Seed: 1568" in seeded_client.saved["notes"]
    assert seeded_client.saved["significator"] == "Knight of Swords"


def test_report_shows_where_the_significator_falls(seeded_client):
    r = post(seeded_client, spread_key="12", draw_mode="seed", seed="1568", selected_cards="",
             significator="Knight of Swords")
    places = shuffle.significator_places(DECK, "1568", spreads.spread_positions("12"), DECK[77])
    assert "Where the significator falls" in r.text and "**Where the Significator Falls:**" in r.text
    for p in places:
        assert f"Operation {p['op']}:</strong> {html.escape(p['place'])}" in r.text
    # Cards picked by hand have no seed, so no place is claimed for them.
    titles = shuffle.draw_spread(DECK, "1568", spreads.spread_positions("12"), DECK[77])[0]
    r = post(seeded_client, spread_key="12", seed="", selected_cards=",".join(titles),
             significator="Knight of Swords")
    assert r.status_code == 200 and "Where the significator falls" not in r.text


def test_single_operations_are_off_the_menu_but_their_readings_still_open(seeded_client, monkeypatch):
    """Spreads 8-11 left the menu in December 2026: a new reading can't pick them, but a share
    link still redraws one, and a report saved while they were offered still opens."""
    r = post(seeded_client, follow=False, spread_key="9", draw_mode="seed", seed="1")
    assert r.status_code == 400 and "no longer offered" in r.json()["detail"]
    assert "count" not in seeded_client.saved
    assert seeded_client.get("/reading?seed=1&spread=9").status_code == 200
    with monkeypatch.context() as m:
        m.setattr(app_module, "OFFERED_SPREADS", app_module.OFFERED_SPREADS + ["9"])
        r = post(seeded_client, follow=False, spread_key="9", draw_mode="seed", seed="1")
        assert r.status_code == 303
    assert "9" not in app_module.OFFERED_SPREADS
    report = seeded_client.get(r.headers["location"])
    assert report.status_code == 200 and "Second Operation" in report.text


def test_seed_mode_same_seed_same_cards(seeded_client):
    for seed in ("42", "42", "43"):
        post(seeded_client, follow=False, spread_key="12", draw_mode="seed", seed=seed,
             significator="Knight of Swords")
    a, b, c = seeded_client.lookups[-3:]
    assert a == b and a != c


def test_blank_seed_gets_a_new_seed_shown_on_the_report(seeded_client):
    r = post(seeded_client, spread_key="3", draw_mode="seed", seed="")
    assert r.status_code == 200
    seed = seeded_client.saved["notes"].split("PRNG Seed: ")[1].split(" |")[0]
    assert seed.isdigit() and f'id="seedValue">{seed}<' in r.text


def test_seed_mode_unknown_significator_is_400(seeded_client):
    assert post(seeded_client, draw_mode="seed", seed="1", significator="Nobody").status_code == 400


def test_waite_significator_name_gets_a_hint(seeded_client):
    """The card art prints Waite names, so 'King of Swords' (the Thoth Knight) is what
    people may type: the error names the card to use."""
    r = post(seeded_client, follow=False, draw_mode="seed", seed="1", significator="King of Swords")
    assert r.status_code == 400
    assert "in this deck it is the Knight of Swords" in r.json()["detail"]


def test_art_name_hint():
    from ootk.visual import art_name_hint
    titles = ["Princess of Swords", "Princess of Disks", "Knight of Wands", "XI - Lust", "Queen of Cups"]
    assert art_name_hint("page of swords", titles).endswith("in this deck it is the Princess of Swords.")
    assert "Princess of Disks" in art_name_hint("Page of Pentacles", titles)
    assert "Knight of Wands" in art_name_hint("King of Wands", titles)
    assert "XI - Lust" in art_name_hint("Strength", titles)
    assert art_name_hint("Queen of Cups", titles) == ""      # same name in both decks
    assert art_name_hint("Nobody", titles) == "" and art_name_hint("", titles) == ""


def test_seed_mode_needs_a_significator_only_where_the_spread_has_one(seeded_client):
    r = post(seeded_client, follow=False, spread_key="12", draw_mode="seed", seed="1")
    assert r.status_code == 400 and "needs a significator" in r.json()["detail"]
    assert post(seeded_client, spread_key="3", draw_mode="seed", seed="1").status_code == 200
    assert seeded_client.saved["significator"] == "None (spread has no significator position)"


# ---------- shareable links ----------

def test_report_share_link_redraws_the_same_cards_without_the_topic(seeded_client, monkeypatch):
    monkeypatch.setattr(app_module, "drawn_now", lambda: datetime(2026, 10, 29, 22, 0, tzinfo=timezone.utc))
    r = post(seeded_client, spread_key="12", draw_mode="seed", seed="918851", selected_cards="",
             significator="Knight of Swords", topic="private question")
    drawn = seeded_client.lookups[-1]
    path = "/reading?seed=918851&spread=12&significator=Knight+of+Swords&drawn=20261029T2200Z"
    assert f'data-path="{path.replace("&", "&amp;")}"' in r.text
    saves = seeded_client.saved["count"]
    shared = seeded_client.get(path)
    assert shared.status_code == 200
    assert seeded_client.lookups[-1] == drawn
    assert "private question" not in shared.text and "Shared reading" in shared.text
    assert seeded_client.saved["count"] == saves                 # opening a link saves nothing


# ---------- the time of a reading ----------

FIXED_DRAW = datetime(2026, 10, 29, 22, 0, tzinfo=timezone.utc)


def test_reading_time_lines_give_the_local_clock_utc_and_the_sky():
    from zoneinfo import ZoneInfo
    from ootk.report import reading_time_markdown
    assert reading_time_markdown(None) == ""
    utc_only = reading_time_markdown(FIXED_DRAW)
    assert utc_only.startswith("**Date and Time of Reading:** Thursday 29 October 2026, 22:00 UTC\n")
    assert ("**Sun and Moon at that Moment:** Sun 6° Scorpio, decan 1 (5 of Cups) | "
            "Moon 27° Gemini, decan 3 (10 of Swords) | Moon waning gibbous, 81% lit") in utc_only
    assert "not used in any score" in utc_only
    assert reading_time_markdown(FIXED_DRAW, ZoneInfo("UTC")) == utc_only
    assert ("Thursday 29 October 2026, 22:00 GMT (Europe/London) | 22:00 UTC\n"
            in reading_time_markdown(FIXED_DRAW, ZoneInfo("Europe/London")))
    # Past midnight on the querent's clock: the UTC date is given too.
    assert ("Friday 30 October 2026, 09:00 AEDT (Australia/Sydney) | 22:00 UTC on Thursday 29 October 2026\n"
            in reading_time_markdown(FIXED_DRAW, ZoneInfo("Australia/Sydney")))


def test_new_reading_gives_its_time_on_the_visitors_clock_and_keeps_it(seeded_client, monkeypatch):
    monkeypatch.setattr(app_module, "drawn_now", lambda: FIXED_DRAW)
    r = post(seeded_client, spread_key="3", draw_mode="seed", seed="7", tz="America/New_York")
    assert "Thursday 29 October 2026, 18:00 EDT (America/New_York) | 22:00 UTC" in r.text
    stored = seeded_client.saved["report_settings"]
    assert stored["drawn_at"] == "20261029T2200Z" and stored["tz"] == "America/New_York"
    # Reopened later, the saved report still gives the time it was drawn.
    monkeypatch.setattr(app_module, "drawn_now", lambda: datetime(2027, 1, 1, tzinfo=timezone.utc))
    again = seeded_client.get(f"/report/{stored['link']}")
    assert "Thursday 29 October 2026, 18:00 EDT" in again.text


@pytest.mark.parametrize("tz", ["", "Nowhere/Special", "Europe", "../../etc/passwd", "x" * 200])
def test_unknown_time_zone_gives_utc_only(seeded_client, monkeypatch, tz):
    monkeypatch.setattr(app_module, "drawn_now", lambda: FIXED_DRAW)
    r = post(seeded_client, spread_key="3", draw_mode="seed", seed="7", tz=tz)
    assert r.status_code == 200
    assert "Date and Time of Reading:** Thursday 29 October 2026, 22:00 UTC\n" in r.text
    assert seeded_client.saved["report_settings"]["tz"] == ""


def test_share_link_gives_the_draw_time_in_utc_and_old_links_none(seeded_client):
    r = seeded_client.get("/reading?seed=1&spread=3&drawn=20261029T2200Z")
    assert "Date and Time of Reading:** Thursday 29 October 2026, 22:00 UTC\n" in r.text
    assert "Date and Time of Reading" not in seeded_client.get("/reading?seed=1&spread=3").text
    bad = seeded_client.get("/reading?seed=1&spread=3&drawn=yesterday")
    assert bad.status_code == 400 and "not a date and time" in bad.json()["detail"]


def test_the_start_page_forwards_a_shared_seed(seeded_client):
    r = seeded_client.get("/?seed=1&spread=3", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "/reading?seed=1&spread=3"


@pytest.mark.parametrize("query", ["spread=3", "seed=1&spread=99",
                                   "seed=" + "9" * 65 + "&spread=3",
                                   "seed=1&spread=8"])
def test_bad_share_links_are_400(seeded_client, query):
    assert seeded_client.get(f"/reading?{query}").status_code == 400


def test_saved_ootk_reading_records_the_draw_version(seeded_client):
    r = post(seeded_client, spread_key="12", draw_mode="seed", seed="918851", selected_cards="",
             significator="Knight of Swords")
    assert seeded_client.saved["report_settings"]["draw_version"] == app_module.DRAW_VERSION
    assert "shareLink" in r.text and 'id="oldDraw"' not in r.text


def test_ootk_reading_saved_before_the_reshuffle_has_no_share_link(seeded_client):
    """Its seed now draws other cards for Ops 2-4, so the link would show a different reading."""
    post(seeded_client, spread_key="12", draw_mode="seed", seed="918851", selected_cards="",
         significator="Knight of Swords")
    drawn = seeded_client.lookups[-1]
    del seeded_client.saved["report_settings"]["draw_version"]
    link = seeded_client.saved["report_settings"]["link"]
    r = seeded_client.get(f"/report/{link}")
    assert r.status_code == 200 and seeded_client.lookups[-1] == drawn   # its saved cards still show
    assert "shareLink" not in r.text and "cliCommand" not in r.text and 'id="oldDraw"' in r.text
    assert seeded_client.get(f"/report/{link}/json").status_code == 200


def test_ootk_reading_saved_after_the_reshuffle_went_live_keeps_its_share_link(seeded_client, monkeypatch):
    """Saved between PR #61 and readings recording their draw version: it already reshuffled."""
    post(seeded_client, spread_key="12", draw_mode="seed", seed="918851", selected_cards="",
         significator="Knight of Swords")
    settings = seeded_client.saved["report_settings"]
    del settings["draw_version"]
    from datetime import timedelta
    found = (99, dict(settings, saved_at=app_module.RESHUFFLE_SINCE + timedelta(minutes=5)))
    monkeypatch.setattr(app_module, "load_report_by_link", lambda conn, link: (found[0], dict(found[1])))
    r = seeded_client.get(f"/report/{settings['link']}")
    assert "shareLink" in r.text and 'id="oldDraw"' not in r.text


def test_a_report_view_opens_one_database_connection(seeded_client, monkeypatch):
    """The saved reading and the journal panel share one connection: each new one costs a TLS
    and sign-in round trip to the database."""
    post(seeded_client, spread_key="3", draw_mode="seed", seed="7")
    link = seeded_client.saved["report_settings"]["link"]
    monkeypatch.setenv("JOURNAL_KEY", "k")
    seeded_client.cookies.set(app_module.JOURNAL_COOKIE, "a" * 32)
    conns, used = [], []

    class Conn:
        def transaction(self):
            return nullcontext()

    def connect():
        conns.append(Conn())
        return nullcontext(conns[-1])

    monkeypatch.setattr(app_module, "get_db_connection", connect)
    monkeypatch.setattr(app_module, "current_journal", lambda conn, request: used.append(conn) or 5)
    monkeypatch.setattr(app_module.journal, "entry_for_session", lambda conn, j, s: used.append(conn) and None)
    monkeypatch.setattr(app_module.journal, "list_threads",
                        lambda conn, j: used.append(conn) or [{"thread_id": 3, "name": "Work"}])
    r = seeded_client.get(f"/report/{link}")
    assert r.status_code == 200 and '<option value="3">Work</option>' in r.text   # the panel shows
    assert len(conns) == 1 and used == [conns[0]] * 3
    # Without a journal cookie the panel needs no queries, and it is still one connection.
    seeded_client.cookies.clear()
    seeded_client.get(f"/report/{link}")
    assert len(conns) == 2 and len(used) == 3


def test_older_single_operation_readings_keep_their_share_link(seeded_client):
    post(seeded_client, spread_key="3", draw_mode="seed", seed="7")
    del seeded_client.saved["report_settings"]["draw_version"]
    r = seeded_client.get(f"/report/{seeded_client.saved['report_settings']['link']}")
    assert "shareLink" in r.text and 'id="oldDraw"' not in r.text


@pytest.mark.parametrize("field", ["topic", "seed", "significator", "selected_cards"])
def test_nul_characters_are_refused_before_saving(client, field):
    over = {field: "A\x00"} if field != "selected_cards" else {field: "A\x00,B,C"}
    r = post(client, follow=False, **over)
    assert r.status_code == 400 and "can't be saved" in r.json()["detail"]
    assert "count" not in client.saved


def test_only_reading_pages_take_a_reading_slot(client, monkeypatch):
    """The thread pool isn't capped, so while every slot is taken (say, saves waiting on a slow
    database) the site's other pages and static files keep coming."""
    taken = []

    class Slots:
        async def __aenter__(self):
            taken.append(1)

        async def __aexit__(self, *exc):
            return False

    monkeypatch.setattr(app_module, "reading_slots", Slots())
    for path in ["/start", "/static/js/copy.js", "/", "/pick"]:
        assert client.get(path).status_code == 200, path
    assert taken == []
    assert post(client).status_code == 200 and len(taken) == 2       # the save, then its report
    for path in ["/reading", "/report/x"]:
        assert app_module.builds_a_reading(path)


def test_hand_picked_report_has_no_share_link(client):
    r = post(client, draw_mode="manual")
    assert r.status_code == 200 and "shareLink" not in r.text


def test_reports_are_not_indexed(seeded_client):
    assert '<meta name="robots" content="noindex">' in seeded_client.get("/reading?seed=1&spread=3").text


def test_pick_by_hand_has_the_guide_menu(client):
    pick = client.get("/pick").text
    assert '<nav class="guide-nav"' in pick and 'href="/start"' in pick and 'class="guide-draw"' in pick
    assert '" aria-current="page">' not in pick                 # no menu item is this page


def test_cli_command_leaves_out_a_blank_significator():
    assert "--significator" not in app_module.cli_command("3", "1", "", "")
    assert "--significator 'Queen of Cups'" in app_module.cli_command("8", "1",
                                                                      "Queen of Cups", "")


def test_start_page_has_the_picker_and_no_default_card(client):
    page = client.get("/").text
    assert 'name="sig_rank"' in page and 'id="birthSpans"' in page
    assert 'name="sig_about"' in page and 'name="sig_topic"' in page and 'id="sigPreviews"' in page
    assert 'value="Knight of Swords"' not in page               # no preset significator
    assert 'name="sig_birthday"' not in page and 'id="sigBirthday"' in page   # date is never sent
    pick = client.get("/pick").text
    assert 'name="significator"' not in pick and "first card you place is the significator" in pick


def sample_deck():
    """78 fake cards, one of them the sample's significator."""
    deck = [dict(fake_card(f"Card {i}"), card_id=i) for i in range(77)]
    return deck + [dict(fake_card("Queen of Cups", suit="Cups", arcana="Court"), card_id=77)]


def test_start_here_sections_fold_with_only_the_first_reading_open(client, monkeypatch):
    monkeypatch.setattr(app_module, "fetch_all_cards", lambda conn: sample_deck())
    page = client.get("/start").text
    assert "<section" not in page.split("<main", 1)[1].split("</main>", 1)[0]
    assert "strengthsTitle" not in page                         # "What OOTK does best" is gone
    assert page.index("site/question-to-ai.svg") < page.index('id="pathTitle"')   # the animation leads
    for sid in ("stagesTitle", "historyTitle"):
        assert f'<details class="panel fold">\n            <summary class="fold-toggle"><h2 id="{sid}">' in page
    assert '<details class="panel fold" open>\n            <summary class="fold-toggle"><h2 id="pathTitle">' in page
    assert "js/fold.js" in page                                 # opens a section named in the link


@pytest.mark.parametrize("path", ["/today", "/day/2026-10-03", "/day/not-a-date"])
def test_card_of_the_day_is_retired_to_the_card_pages(client, path):
    r = client.get(path, follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/cards"
    for page in ("/", "/start", "/method"):
        assert "/today" not in client.get(page).text and "Card of the day" not in client.get(page).text


# ---------- testimonials (retired) ----------

def test_testimonials_are_retired(client):
    r = client.get("/testimonial", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/"
    assert client.post("/testimonial", data={"body": "hi"}).status_code == 405
    for page in (client.get("/").text, post(client).text):
        assert "/testimonial" not in page and "Testimonial of the day" not in page


def test_question_box_comes_first_and_wraps(client):
    page = client.get("/").text
    assert page.index('id="topicInput"') < page.index('id="spreadSelect"')
    assert '<textarea name="topic" id="topicInput"' in page


def test_admin_page_does_not_exist_without_a_password(client, monkeypatch):
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    assert client.get("/admin").status_code == 404
    assert client.post("/admin/login", data={"password": ""}).status_code == 404


def test_admin_is_linked_from_nowhere(client, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "secret")
    for path in ["/", "/start", "/robots.txt", "/sitemap.xml"]:
        assert "/admin" not in client.get(path).text, path


def test_admin_signs_in_and_out(client, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "secret")
    page = client.get("/admin")
    assert 'name="password"' in page.text
    assert page.headers["cache-control"] == "no-store" and "noindex" in page.text
    r = client.post("/admin/login", data={"password": "wrong"})
    assert r.status_code == 401 and "isn&#39;t right" in r.text
    r = client.post("/admin/login", data={"password": "secret"}, follow_redirects=False)
    assert r.status_code == 303 and "samesite=strict" in r.headers["set-cookie"].lower()
    r = client.get("/admin", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/admin/sessions"
    assert "0 saved readings" in client.get("/admin").text
    client.post("/admin/logout")
    assert 'name="password"' in client.get("/admin").text


def test_admin_cookie_stops_working_when_the_password_changes(client, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "secret")
    client.post("/admin/login", data={"password": "secret"})
    monkeypatch.setenv("ADMIN_PASSWORD", "new-secret")
    assert 'name="password"' in client.get("/admin").text


def test_admin_sign_in_expires_on_the_server(client, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "secret")
    r = client.post("/admin/login", data={"password": "secret"}, follow_redirects=False)
    assert f"max-age={app_module.ADMIN_MAX_AGE}" in r.headers["set-cookie"].lower()
    assert client.get("/admin", follow_redirects=False).status_code == 303          # signed in
    now = time.time()
    monkeypatch.setattr(app_module.time, "time", lambda: now + app_module.ADMIN_MAX_AGE - 5)
    assert client.get("/admin", follow_redirects=False).status_code == 303          # still inside the window
    monkeypatch.setattr(app_module.time, "time", lambda: now + app_module.ADMIN_MAX_AGE + 5)
    assert 'name="password"' in client.get("/admin").text                          # the cookie alone no longer works


def test_admin_cookie_is_refused_when_forged_old_style_or_from_the_future(client, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "secret")
    import hashlib, hmac
    old_style = hmac.new(b"secret", b"ootk-admin-session", hashlib.sha256).hexdigest()
    now = int(time.time())
    for cookie in [old_style, f"{now}.{'0' * 64}", f"{now}.", "abc.def", "",
                   app_module.admin_token("secret", now + 3600),             # issued in the future
                   app_module.admin_token("other", now)]:                     # signed with another password
        client.cookies.set(app_module.ADMIN_COOKIE, cookie, path="/admin")
        assert 'name="password"' in client.get("/admin").text, cookie
    client.cookies.set(app_module.ADMIN_COOKIE, app_module.admin_token("secret", now), path="/admin")
    assert client.get("/admin", follow_redirects=False).status_code == 303


def test_admin_sign_out_also_refuses_a_copied_cookie(client, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "secret")
    client.post("/admin/login", data={"password": "secret"})
    copied = client.cookies.get(app_module.ADMIN_COOKIE)
    client.post("/admin/logout")
    other = TestClient(app_module.app)                                           # e.g. someone who copied it
    other.cookies.set(app_module.ADMIN_COOKIE, copied, path="/admin")
    assert 'name="password"' in other.get("/admin").text
    client.post("/admin/login", data={"password": "secret"})                     # signing in again works at once
    assert client.get("/admin", follow_redirects=False).status_code == 303


def test_signing_out_without_a_valid_cookie_signs_nobody_out(client, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "secret")
    client.post("/admin/login", data={"password": "secret"})
    before = app_module.admin_signed_out_at
    TestClient(app_module.app).post("/admin/logout")
    assert app_module.admin_signed_out_at == before
    assert client.get("/admin", follow_redirects=False).status_code == 303


def test_admin_sessions_lists_readings_only_when_signed_in(client, monkeypatch):
    from datetime import datetime
    monkeypatch.setenv("ADMIN_PASSWORD", "secret")
    seen = []

    def fake_sessions(conn, limit, offset=0):
        seen.append((limit, offset))
        return [{"session_id": 2, "created_at": datetime(2026, 10, 15, 9, 30), "question": "Will <it> work?",
                 "spread": "Triad (Timeline & Motion)", "link": "abc_DEF-123"},
                {"session_id": 1, "created_at": datetime(2026, 10, 14, 8, 0), "question": None,
                 "spread": "Single Card", "link": None}], 250

    monkeypatch.setattr(app_module, "list_sessions", fake_sessions)
    page = client.get("/admin/sessions")
    assert 'name="password"' in page.text and "Will" not in page.text and seen == []
    assert page.headers["cache-control"] == "no-store" and "noindex" in page.text
    client.post("/admin/login", data={"password": "secret"}, follow_redirects=False)
    page = client.get("/admin/sessions?page=2")
    assert page.status_code == 200 and seen == [(100, 100)]
    text = page.text
    assert "Will &lt;it&gt; work?" in text and "<it>" not in text                 # questions are escaped
    assert '/report/abc_DEF-123' in text and "15 Oct 2026, 09:30" in text and "No question" in text
    assert "250 saved readings" in text and "Page 2 of 3" in text
    assert "/admin/sessions?page=1" in text and "/admin/sessions?page=3" in text
    assert 'href="/admin/sessions"' in client.get("/admin").text                # signed in: /admin opens it
    client.get("/admin/sessions?page=0")
    assert seen[-1] == (100, 0)


def test_admin_stats_page(client, monkeypatch):
    from datetime import date
    from ootk.stats import NEEDED
    deck = [{"title": f"Card {n}"} for n in range(78)]
    monkeypatch.setattr(app_module, "reference_deck", lambda: deck)
    monkeypatch.setattr(app_module, "reference_rows", lambda: {c["title"]: dict.fromkeys(NEEDED, "x") for c in deck})
    monkeypatch.setenv("ADMIN_PASSWORD", "secret")
    calls = []
    monkeypatch.setattr(app_module, "weekly_usage", lambda conn, weeks: calls.append(weeks) or [
        {"week": date(2026, 11, 30), "readings": 12, "journals": 1, "filed": 3, "messages": 2},
        {"week": date(2026, 11, 23), "readings": 40, "journals": 0, "filed": 0, "messages": 0}])
    monkeypatch.setattr(app_module, "recent_spreads", lambda conn, days: [
        {"spread": "Triad (Timeline & Motion)", "readings": 9, "picked": 2}])
    monkeypatch.setattr(app_module, "drawn_readings", lambda conn, days, leave_out: calls.append(leave_out) or [
        {"titles": ["Card 0", "Card 1"], "significator": None}])
    monkeypatch.setitem(app_module.health, "problems", {})
    page = client.get("/admin/stats")
    assert 'name="password"' in page.text and calls == []                  # signed out: nothing read
    client.post("/admin/login", data={"password": "secret"}, follow_redirects=False)
    app_module.note_problem("Site error (500 page)")
    text = client.get("/admin/stats").text
    assert calls == [8, app_module.BOOK_T_KEY]
    assert "30 Nov 2026 (this week)" in text and ">12<" in text and ">40<" in text
    assert "Triad (Timeline &amp; Motion)" in text and "1 reading, 2 cards drawn" in text
    assert "Too few draws yet" in text and "Site error (500 page)" in text
    assert "all 78 cards loaded" in text and 'href="/admin/stats"' in text


def test_admin_sessions_does_not_exist_without_a_password(client, monkeypatch):
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    assert client.get("/admin/sessions").status_code == 404


def test_wrong_admin_passwords_lock_the_visitor_out(client, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "secret")
    codes = [client.post("/admin/login", data={"password": "x"}).status_code for _ in range(10)]
    assert codes[-1] == 429
    assert client.post("/admin/login", data={"password": "secret"}).status_code == 429


def test_start_page_first_screen_says_who_it_is_for_and_what_to_do(client):
    page = client.get("/").text
    # The picture and the question box speak for the page; its heading is for screen readers.
    assert '<h1 id="pageTitle" class="sr-only">What would you like to know?</h1>' in page
    assert 'placeholder="What would you like to know?"' in page
    assert "so the interpreting is left to your AI." not in page
    assert "Reframed question" not in page and "reframe-tip" not in page
    assert "site/front-backdrop.webp" in page                   # the preview's cards, faded behind the banner
    assert client.get("/static/site/front-backdrop.webp").status_code == 200
    assert "ChatGPT" not in page and "For tarot readers" not in page
    assert 'id="readingForm"' in page and 'class="btn-cta"' not in page
    assert "Draw my cards" in page and "<h2>Ask your question</h2>" not in page
    assert 'aria-label="Ask your question"' in page
    assert page.index('id="readingForm"') < page.index('href="/start"')  # the footer's link comes after
    assert f'href="{app_module.REPO_URL}"' in page


def test_report_leads_with_summary_and_collapses_operations(client):
    cards = ",".join(f"Card {i}" for i in range(75))
    r = post(client, spread_key="12", selected_cards=cards)
    text = r.text
    assert text.index('id="summary"') < text.index('id="op1"')
    for op in ("op1", "op2", "op3", "op4"):
        assert f'<details class="section" id="{op}" >' in text      # closed until clicked
    assert text.count('class="aspect-line') > 0
    assert 'id="filters"' in text


def test_index_lists_master_pipeline_positions(client):
    r = client.get("/")
    assert r.status_code == 200
    assert '"12": ["[Op 1] 1. Significator' in r.text                # 75 slots, not 1


def test_spatial_pairs_carry_card_indices_inside_their_operation():
    cards = [fake_card(f"C{i}") for i in range(75)]
    results = [{"position_number": i + 1, "position_name": p, "card_data": c}
               for i, (p, c) in enumerate(zip(spreads.spread_positions("12"), cards))]
    bounds = [(0, 15), (15, 27), (27, 39), (39, 75)]
    for s in analysis.analyze_spatial_vectors(results, "12"):
        assert any(lo <= s["from_index"] < s["to_index"] < hi for lo, hi in bounds)
        assert s["aspect_name"] in (None, "Conjunction", "Sextile", "Square", "Trine", "Quincunx", "Opposition")


def test_report_view_draws_every_operation():
    from ootk import visual
    cards = [fake_card(f"C{i}") for i in range(75)]
    results = [{"position_number": i + 1, "position_name": p, "card_data": c}
               for i, (p, c) in enumerate(zip(spreads.spread_positions("12"), cards))]
    dignity = analysis.calculate_elemental_dignities(results, "12")
    spatial = analysis.analyze_spatial_vectors(results, "12")
    view = visual.build_report_view("12", results, analysis.analyze_elemental_balance(results),
                                    dignity, spatial)
    segs = view["segments"]
    assert [s["drawing"]["kind"] for s in segs] == ["layout", "wheel", "wheel", "wheel"]
    assert [len(s["drawing"]["slots"]) for s in segs] == [15, 12, 12, 36]
    heap_pairs = 8      # Op 1's spatial entries are "Heap Pair" links, not aspects
    assert len(spatial) - heap_pairs == view["aspects"]["total"]
    # A heap has no aspects, so Op 1 draws its element pairs and no aspect lines.
    assert segs[0]["drawing"]["lines"] == [] and len(segs[0]["drawing"]["pair_links"]) == 8
    assert sum(len(s["drawing"]["lines"]) for s in segs[1:]) == len(spatial) - heap_pairs
    # Ring aspects: each of 36 decans has 1 opposition, 2 squares, 2 trines, 2 sextiles.
    assert len(segs[3]["aspects"]) == 36 * 7 // 2
    strong = {a["type"] for s in segs for a in s["aspects"] if a["strong"]}
    assert strong <= {"Conjunction", "Square", "Trine"}
    assert view["headline"]


def test_report_view_explains_and_lists_each_operations_links():
    from ootk import visual
    elements = ["Wands", "Cups", "Swords", "Pentacles"]
    cards = [fake_card(f"C{i}", suit=elements[i % 4], attribution=None) for i in range(75)]
    results = [{"position_number": i + 1, "position_name": p, "card_data": c}
               for i, (p, c) in enumerate(zip(spreads.spread_positions("12"), cards))]
    dignity = analysis.calculate_elemental_dignities(results, "12")
    spatial = analysis.analyze_spatial_vectors(results, "12")
    view = visual.build_report_view("12", results, analysis.analyze_elemental_balance(results),
                                    dignity, spatial)
    segs = view["segments"]
    assert "2 with 3" in segs[0]["how"][0]
    # The heap's links carry no aspect, so no count, list or card panel calls them aspects.
    assert segs[0]["aspects"] == [] and segs[0]["aspect_counts"]["total"] == 0
    assert view["aspects"]["total"] == sum(len(s["aspects"]) for s in segs[1:])
    assert not any("Heap Pair" in a for c in view["card_details"][:15] for a in c["aspects"])
    assert "4 houses apart is a trine (120\u00b0, +2)" in segs[1]["how"][2]
    assert "18 decans apart is an opposition (180\u00b0, -1)" in segs[3]["how"][2]
    for seg in segs:
        links = seg["links"]
        # Every element pair and aspect is listed once, and drawn once in element-pair mode.
        assert len(links["pairs"]) == len(seg["dignity_rows"]) == len(seg["drawing"]["pair_links"])
        assert len(links["aspects"]) == len(seg["aspects"])
        assert all(p["why"] for p in links["pairs"])
    # On a wheel each card has two neighbours and seven aspects; each aspect also gives the cards' score.
    decans = segs[3]["links"]
    for i in range(36):
        assert sum(i in (p["a"], p["b"]) for p in decans["pairs"]) == 2
        assert sum(i in (a["a"], a["b"]) for a in decans["aspects"]) == 7
    assert decans["aspects"][0]["apart"] == "18 decans apart (180\u00b0)"
    assert decans["aspects"][0]["cards"]
    assert segs[1]["links"]["cards"][2]["where"] == "3. Third House: Local Mind & Travel"
    assert segs[2]["links"]["cards"][0]["where"] == "1. Aries"
    houses = segs[1]["drawing"]["labels"]
    assert houses[0] == dict(houses[0], text="House 1", sub=["Ascendant /", "Physical Self"])
    assert houses[6]["sub"] == ["Partnerships"]


@pytest.mark.parametrize("e1,e2,text", [
    ("Fire", "Fire", "both Fire: same element"), ("Fire", "Water", "Fire and Water: contrary elements"),
    ("Air", "Fire", "Air and Fire: friendly elements"), ("Spirit", "Earth", "Spirit and Earth: Spirit scores 0 with any element"),
])
def test_element_reason(e1, e2, text):
    from ootk import visual
    assert visual.element_reason(e1, e2) == text


def test_report_view_without_layout_falls_back_to_a_row():
    from ootk import visual
    cards = [fake_card(f"C{i}") for i in range(10)]
    results = results_for(*cards)
    view = visual.build_report_view("7", results, analysis.analyze_elemental_balance(results),
                                    analysis.calculate_elemental_dignities(results, "7"), [])
    assert view["segments"][0]["drawing"]["kind"] == "row"


@pytest.mark.parametrize("title,short", [
    ("XIX - The Sun", "The Sun"), ("2 of Wands - Dominion", "2 of Wands"), ("Knight of Swords", "Knight of Swords"),
])
def test_short_card_name(title, short):
    from ootk import visual
    assert visual.short_card_name(title) == short


# ---------- web GUI extras: card details, exports, search ----------

def test_report_embeds_card_details_and_reading_json(client):
    r = post(client, topic="Love & War <3")
    assert r.status_code == 200
    import re as re_mod
    def embedded(id_):
        m = re_mod.search(rf'<script type="application/json" id="{id_}">(.*?)</script>', r.text, re_mod.S)
        return json.loads(m.group(1))
    cards = embedded("cardDetails")
    assert [c["title"] for c in cards] == ["A", "B", "C"]
    links = embedded("links-op1")
    assert [c["title"] for c in links["cards"]] == ["A", "B", "C"] and len(links["pairs"]) == 2
    assert "How the cards are linked" in r.text and 'id="inspect-op1"' in r.text
    assert ["Platonic solid", "Tetrahedron"] in cards[0]["fields"]
    assert cards[1]["dignities"]                                  # middle card touches two pairs
    # The JSON export is fetched from the report's own address, not carried in the page.
    link = client.saved["report_settings"]["link"]
    assert 'id="readingData"' not in r.text and f'data-json-url="/report/{link}/json"' in r.text
    download = client.get(f"/report/{link}/json")
    assert download.headers["content-disposition"] == 'attachment; filename="ootk_reading.json"'
    assert download.headers["cache-control"] == "no-store"         # carries the question, like the page
    reading = download.json()
    assert reading["settings"]["topic"] == "Love & War <3" and "session_id" not in reading
    assert len(reading["cards"]) == 3 and reading["cards"][0]["primary_element"] == "Fire"
    assert client.get("/report/nope/json").status_code == 404


def test_json_export_keeps_only_the_king_scale_colour_of_the_777_columns():
    card = dict(fake_card("A"), attributions={"king_scale_hex": "#FF0000", "perfumes": "Musk",
                                              "plants": "Oak"})
    row = app_module.export_card(card)
    assert "attributions" not in row and row["king_scale_hex"] == "#FF0000"
    assert row["title"] == "A" and "attributions" in card          # the shared row is untouched
    assert app_module.export_card(fake_card("B"))["king_scale_hex"] is None


def test_report_without_a_link_embeds_its_json(client, monkeypatch):
    # An unsaved reading has no address to fetch the JSON from.
    monkeypatch.setattr(app_module, "save_spread_session", lambda *a, **k: None)
    r = post(client, topic="Love & War <3")
    assert r.status_code == 200 and "data-json-url" not in r.text
    blob = r.text.split('<script type="application/json" id="readingData">')[1].split("</script>")[0]
    reading = json.loads(blob)
    assert reading["settings"]["topic"] == "Love & War <3"      # raw text survives the embed
    assert len(reading["cards"]) == 3 and reading["cards"][0]["primary_element"] == "Fire"
    assert "<3" not in blob                                      # escaped inside <script>


def test_shared_reading_json_redraws_the_same_cards(seeded_client):
    path = "/reading?seed=918851&spread=12&significator=Knight+of+Swords"
    page = seeded_client.get(path)
    drawn = seeded_client.lookups[-1]
    json_path = path.replace("/reading?", "/reading/json?")
    assert f'data-json-url="{json_path.replace("&", "&amp;")}"' in page.text
    assert 'id="readingData"' not in page.text
    reading = seeded_client.get(json_path).json()
    assert [c["title"] for c in reading["cards"]] == drawn
    assert "mapping_system" not in reading["settings"]
    assert seeded_client.get("/reading/json?spread=12").status_code == 400


def test_report_cards_are_clickable_and_searchable(client):
    cards = ",".join(f"Card {i}" for i in range(75))
    text = post(client, spread_key="12", selected_cards=cards).text
    assert text.count('class="card-slot"') == 75
    assert 'data-card="74"' in text and 'data-search="[op 4] decan 36: moon in cancer (4 of cups) card 74' in text
    assert 'id="reportSearch"' in text and 'data-svg-download="op4"' in text


# ---------- reading accuracy: solids, closed wheels, withheld cards, labels ----------

def major(title, attribution=""):
    return fake_card(title, suit=None, arcana="Major", attribution=attribution)


@pytest.mark.parametrize("card,solid", [
    (fake_card("2 of Wands - Dominion", suit="Wands"), "Tetrahedron"),
    (fake_card("9 of Cups - Happiness", suit="Cups"), "Icosahedron"),
    (fake_card("6 of Swords - Science", suit="Swords"), "Octahedron"),
    (fake_card("Ace of Disks", suit="Disks"), "Hexahedron (Cube)"),
    (major("IV - The Emperor"), "Tetrahedron"),      # on Tzaddi, but still Aries
    (major("XVII - The Star"), "Octahedron"),        # on Heh, but still Aquarius
    (major("I - The Magus"), "Dodecahedron"),        # planetary
    (major("XXI - The Universe"), "Dodecahedron"),   # Saturn, on the double letter Tav
])
def test_solid_follows_the_card(card, solid):
    row = analysis.apply_card_solid(dict(card))
    assert row["platonic_solid"] == solid
    assert row["dual_solid"] == analysis.PLATONIC_SOLIDS[solid]["dual_solid"]


def test_solid_agrees_with_the_element_count():
    cards = [major(t) for t in ("IV - The Emperor", "XVII - The Star", "XI - Lust")] + \
            [fake_card(f"{n} of {s}", suit=s) for s in ("Wands", "Cups", "Swords", "Disks") for n in (2, 5)]
    for card in cards:
        solid = analysis.apply_card_solid(dict(card))["platonic_solid"]
        assert analysis.ELEMENT_SOLIDS[analysis.derive_primary_element(card)] == solid


def blank_results(n, positions=None):
    return [{"position_number": i + 1, "position_name": (positions or [f"P{i}"] * n)[i],
             "card_data": fake_card(f"C{i}")} for i in range(n)]


def test_wheels_close_their_circle_in_the_master_pipeline():
    positions = spreads.spread_positions("12")
    pairs = {(d["from_index"], d["to_index"])
             for d in analysis.calculate_elemental_dignities(blank_results(75, positions), "12")}
    assert {(26, 15), (38, 27), (74, 39)} <= pairs        # 27<->16, 39<->28, 75<->40
    assert (14, 0) not in pairs                           # Op 1 is a heap, not a wheel
    assert len(pairs) == 8 + 12 + 12 + 36


@pytest.mark.parametrize("key,n", [("9", 12), ("10", 12), ("11", 36)])
def test_standalone_wheels_close_their_circle(key, n):
    pairs = [(d["from_index"], d["to_index"]) for d in analysis.calculate_elemental_dignities(blank_results(n), key)]
    assert pairs[-1] == (n - 1, 0) and len(pairs) == n


def test_closing_pair_counts_towards_dignity():
    results = blank_results(12)
    results[0]["card_data"] = fake_card("C0", suit="Cups")
    results[11]["card_data"] = fake_card("C11", suit="Wands")
    matrix = analysis.calculate_elemental_dignities(results, "9")
    assert any(d["from_index"] == 11 and d["to_index"] == 0 and d["score"] == -2 for d in matrix)


def test_decan_positions_name_the_decan():
    labels = spreads.SPREADS["11"]["positions"]
    assert labels[0] == "Decan 1: Saturn in Leo (5 of Wands)"        # Book T: from Regulus
    assert labels[3] == "Decan 4: Sun in Virgo (8 of Disks)"
    assert labels[24] == "Decan 25: Mars in Aries (2 of Wands)"
    assert labels[35] == "Decan 36: Moon in Cancer (4 of Cups)"
    assert len(set(labels)) == 36


def test_op1_is_not_called_the_classic_first_operation():
    assert "variant" in spreads.SPREADS["8"]["name"] and "IHVH" in spreads.SPREADS["8"]["name"]


def test_ring_aspects_carry_the_cards_dignity():
    results = blank_results(12)
    results[6]["card_data"] = fake_card("C6", suit="Cups")
    spatial = analysis.analyze_spatial_vectors(results, "9")
    opp = next(s for s in spatial if s["from_index"] == 0 and s["to_index"] == 6)
    assert opp["aspect_name"] == "Opposition"
    assert (opp["card_score"], opp["card_relationship"]) == (-2, "Contrary / Ill-Dignified (Fire + Water)")


def test_withheld_summary():
    deck = [fake_card("A", suit="Wands"), fake_card("B", suit="Disks"), fake_card("C", suit="Disks")]
    w = analysis.withheld_summary(deck, ["A"])
    assert [r["title"] for r in w["cards"]] == ["B", "C"]
    assert w["elements"]["Earth"] == 2 and w["deck_elements"]["Fire"] == 1
    assert analysis.withheld_summary(deck, ["A", "B", "C"]) is None
    big = [fake_card(f"X{i}") for i in range(40)]
    assert analysis.withheld_summary(big, ["X0"]) is None          # too many left out to list


def test_seeded_ootk_has_no_withheld_section(seeded_client):
    # Each operation reshuffles, so cards repeat across operations and the element counts are
    # no longer the deck's minus a few left out.
    r = post(seeded_client, spread_key="12", draw_mode="seed", seed="1568", selected_cards="",
             significator="Knight of Swords")
    assert "### Withheld" not in r.text


def test_report_lists_withheld_cards(seeded_client):
    picked = [c["title"] for c in DECK[:75]]
    r = post(seeded_client, spread_key="12", selected_cards=",".join(picked))
    drawn = set(seeded_client.lookups[-1])
    left = [c["title"] for c in DECK if c["title"] not in drawn]
    assert len(left) == 3
    assert "Withheld" in r.text and all(t in r.text for t in left)
    assert "### Withheld (3 cards not drawn)" in r.text            # in the Markdown prompt too


def test_one_shuffle_spread_still_says_cards_drawn():
    results = [{"position_number": i + 1, "position_name": "x", "card_data": fake_card(f"C{i}")} for i in range(3)]
    counts = analysis.analyze_elemental_balance(results)
    solids, _ = analysis.analyze_platonic_topology(results)
    text = report.build_analytical_prompt("Triad", "", "", "1", results, counts, [], [])
    assert "**In Plain Words:** 3 cards were drawn." in text
    assert "counts each card once" in text and "positions were dealt" not in text

def test_prompt_names_no_lens_and_old_links_say_it_was_retired(seeded_client):
    results = [{"position_number": i + 1, "position_name": "x", "card_data": fake_card(f"C{i}")} for i in range(3)]
    counts = analysis.analyze_elemental_balance(results)
    text = report.build_analytical_prompt("Triad", "", "", "1", results, counts, [], [])
    for gone in ("Framework", "lens", "Life Path"):
        assert gone not in text, gone
    plain = seeded_client.get("/reading?seed=7&spread=3")
    drawn = seeded_client.lookups[-1]
    old = seeded_client.get("/reading?seed=7&spread=3&framework=post_mortem")
    assert old.status_code == 200 and seeded_client.lookups[-1] == drawn
    assert "Retired option</span>First drawn with the Post-Mortem Return lens" in old.text
    assert "Retired option" not in plain.text
    assert "Retired option" not in seeded_client.get("/reading?seed=7&spread=3&framework=auto").text
    assert seeded_client.get("/reading?seed=7&spread=3&framework=nope").status_code == 200   # ignored


def test_court_letter_is_labelled_as_coming_through_its_sign():
    knight = fake_card("Knight of Swords", suit="Swords", arcana="Court",
                       attribution="Fire of Air - 20° Taurus to 20° Gemini")
    princess = fake_card("Princess of Disks", suit="Disks", arcana="Court",
                         attribution="Earth of Earth - Aries, Taurus, Gemini quadrant")
    assert report._path_label(knight) == "Letter via Sign (Gemini)"
    assert report._path_label(princess) == "Letter via Element (Earth)"
    assert report._path_label(fake_card("2 of Wands")) == "Path/Sephira"


def _wheel(spread_key, cards):
    positions = spreads.spread_positions(spread_key)
    return [{"position_number": i, "position_name": p, "card_data": c}
            for i, (p, c) in enumerate(zip(positions, cards), start=1)]


def test_card_home_reads_book_t_attributions():
    assert analysis.card_home(fake_card("2 of Wands - Dominion", attribution="Mars in Aries")) == (0, {0})
    assert analysis.card_home(fake_card("10 of Cups - Satiety", suit="Cups",
                                        attribution="Mars in Pisces")) == (11, {35})
    assert analysis.card_home(fake_card("XIII - Death", arcana="Major", attribution="Scorpio")) == (7, set())
    assert analysis.card_home(fake_card("X - Fortune", arcana="Major", attribution="Jupiter")) == (None, set())
    assert analysis.card_home(fake_card("Ace of Wands", attribution="Root of the Powers of Fire")) == (None, set())
    # Under French/Egyptian the shown attribution changes, but the card's own one is used.
    emperor = dict(fake_card("IV - The Emperor", arcana="Major", attribution="Jupiter"),
                   card_attribution="Aries")
    assert analysis.card_home(emperor) == (0, set())


def test_own_place_distribution_is_exact():
    for kind, n, expected in (("decan", 36, 36 / 78), ("sign", 12, 12 * 5 / 78), ("house", 12, 12 * 5 / 78)):
        dist = analysis.own_place_distribution(kind, n)
        assert sum(dist) == pytest.approx(1.0)
        assert sum(j * p for j, p in enumerate(dist)) == pytest.approx(expected)
    # Brute force on a small deck: 4 cards, 2 places, cards 0 and 1 at home on place 0 and 1.
    assert analysis._rook_numbers([frozenset({0}), frozenset({1}), frozenset({0, 1})]) == [1, 4, 3]


def test_own_decan_cards_are_flagged_with_their_chance():
    blank = [fake_card(f"Filler {i}", attribution="Fire") for i in range(36)]
    cards = list(blank)
    cards[0] = fake_card("5 of Wands - Strife", attribution="Saturn in Leo")         # Decan 1, own
    cards[12] = fake_card("8 of Wands - Swiftness", attribution="Mercury in Sagittarius")  # Decan 13
    cards[35] = fake_card("4 of Cups - Luxury", suit="Cups", attribution="Moon in Cancer")  # own
    cards[1] = fake_card("2 of Wands - Dominion", attribution="Mars in Aries")       # Decan 2, not own
    [check] = analysis.own_place_check(_wheel("11", cards), "11")
    assert [h["position"] for h in check["hits"]] == [1, 13, 36]
    assert check["count"] == 3 and check["expected"] == pytest.approx(36 / 78)
    assert check["chance"] == pytest.approx(sum(analysis.own_place_distribution("decan", 36)[3:]))
    assert check["unusual"] and check["z"] > 1.64
    text = analysis.own_place_sentence(check)
    assert "3 of 36 cards on their own decan" in text and "Pos 1 (5 of Wands - Strife)" in text
    assert "3 or more happens in 1.1% of random draws" in text


def test_own_sign_and_natural_house_checks():
    cards = [fake_card(f"Filler {i}", attribution="Fire") for i in range(12)]
    cards[7] = fake_card("XIII - Death", arcana="Major", attribution="Scorpio")
    cards[2] = fake_card("Knight of Swords", suit="Swords", arcana="Court",
                         attribution="Fire of Air - 20° Taurus to 20° Gemini")
    for key, noun in (("10", "own sign"), ("9", "natural house")):
        [check] = analysis.own_place_check(_wheel(key, cards), key)
        assert check["count"] == 2 and check["noun"].endswith(noun)
    assert analysis.own_place_check(_wheel("3", cards[:3]), "3") == []      # not a wheel


def test_ootk_prompt_and_report_show_the_own_place_check(seeded_client):
    r = post(seeded_client, spread_key="12", draw_mode="seed", seed="918851", selected_cards="",
             significator="Knight of Swords")
    for op in ("Op 2 (houses)", "Op 3 (signs)", "Op 4 (decans)"):
        assert op in r.text
    # The prompt names only the checks that found a card; their odds are an extra layer.
    prompt = r.text.split("HERMETIC ANALYTICAL REPORT", 1)[1]
    assert ("**Own-Place Check:**" in prompt) == ("of 12 cards" in prompt or "of 36 cards" in prompt)
    assert "z=" not in prompt


def test_headline_names_ties_and_absent_elements():
    from ootk.visual import _element_rows, _headline
    none = {"pairs": 0}, {"total": 0}
    one = _headline(_element_rows({"Fire": 1}), *none)
    assert one[0] == "Fire leads (100%); Water, Air and Earth are absent."
    tie = _headline(_element_rows({"Fire": 1, "Water": 1, "Air": 1}), *none)
    assert tie[0] == "Fire, Water and Air share the lead (33.3% each); Earth is absent."
    low = _headline(_element_rows({"Fire": 3, "Water": 1, "Air": 1, "Earth": 2}), *none)
    assert low[0] == "Fire leads (42.9%); Water and Air are weakest (14.3% each)."


def test_report_has_its_own_link_and_reloading_saves_nothing(client):
    r = post(client, follow=False)
    link = client.saved["report_settings"]["link"]
    assert r.status_code == 303 and r.headers["location"] == f"/report/{link}"
    assert client.saved["count"] == 1
    assert client.saved["report_settings"]["card_titles"] == ["A", "B", "C"]
    for _ in range(2):                                                   # reload twice
        page = client.get(f"/report/{link}")
        assert page.status_code == 200 and 'id="nextStep"' in page.text
    assert client.saved["count"] == 1
    missing = client.get("/report/5", headers={"Accept": "text/html"})
    assert missing.status_code == 404 and "Go back" in missing.text


def test_failed_save_says_so_on_the_report(client, monkeypatch):
    monkeypatch.setattr(app_module, "save_spread_session", lambda *a, **k: None)
    r = post(client, follow=False)
    assert r.status_code == 200 and 'id="saveFailed"' in r.text
    assert "Press Save the prompt for your AI now" in r.text and "saved as session" not in r.text


def test_unreachable_database_at_save_still_shows_the_reading(client, monkeypatch):
    """The cards are drawn and analysed before the save connects; an outage at that point
    keeps the reading on screen with the notice instead of the 503 page."""
    real_run = app_module.run_reading

    def run_then_lose_database(*a, **k):
        reading = real_run(*a, **k)
        monkeypatch.setattr(app_module, "get_db_connection", _db_down)
        return reading

    monkeypatch.setattr(app_module, "run_reading", run_then_lose_database)
    r = post(client, follow=False)
    assert r.status_code == 200 and 'id="saveFailed"' in r.text


def test_saved_report_has_no_save_failed_notice(client):
    assert 'id="saveFailed"' not in post(client).text


def test_report_links_are_random_not_session_numbers(client):
    post(client, follow=False)
    first = client.saved["report_settings"]["link"]
    post(client, follow=False)
    second = client.saved["report_settings"]["link"]
    assert first != second and len(first) >= 20 and not first.isdigit()
    assert client.get("/report/99").status_code == 404                  # the session number


# ---------- database/schema.sql ----------

def test_schema_sql_never_drops_an_existing_database():
    """schema.sql builds a new database; on one that already has ootk tables it must stop first."""
    sql = (Path(__file__).resolve().parents[1] / "database" / "schema.sql").read_text()
    assert "DROP TABLE" not in sql and "DROP SEQUENCE" not in sql
    lines = sql.splitlines()
    stop, restrict = lines.index("\\set ON_ERROR_STOP on"), next(
        i for i, line in enumerate(lines) if line.startswith("\\restrict "))
    assert stop < restrict                      # \restrict blocks backslash commands after it
    guard = sql.index("RAISE EXCEPTION")
    assert guard < sql.index("CREATE TABLE") and guard < sql.index("setval")


# ---------- significator methods ----------

def test_book_t_card():
    from ootk import significator
    assert significator.book_t_card("Queen", "Cups") == "Queen of Cups"
    with pytest.raises(ValueError):
        significator.book_t_card("King", "Cups")              # Thoth titles only


@pytest.mark.parametrize("month, day, card", [
    (1, 1, "Queen of Disks"), (1, 9, "Queen of Disks"), (1, 10, "Prince of Swords"),
    (3, 10, "Knight of Cups"), (3, 11, "Queen of Wands"), (5, 20, "Knight of Swords"),
    (7, 12, "Prince of Wands"), (8, 11, "Prince of Wands"), (11, 13, "Knight of Wands"),
    (12, 11, "Knight of Wands"), (12, 12, "Queen of Disks"), (12, 31, "Queen of Disks"),
    # the Sun passes 20 degrees of the sign on these days in most years
    (4, 9, "Queen of Wands"), (4, 10, "Prince of Disks"), (8, 12, "Prince of Wands"),
    (8, 13, "Knight of Disks"), (9, 12, "Knight of Disks"), (9, 13, "Queen of Swords"),
])
def test_card_for_birthday(month, day, card):
    from ootk import significator
    assert significator.card_for_birthday(month, day) == card


def test_birth_spans_cover_the_twelve_dated_courts_once():
    from ootk import significator
    cards = [c for _, c in significator.BIRTH_SPANS]
    assert len(set(cards)) == 12 and not any(c.startswith("Princess") for c in cards)
    assert [s for s, _ in significator.BIRTH_SPANS] == sorted(s for s, _ in significator.BIRTH_SPANS)


def test_guided_questions_cover_every_rank_and_suit():
    from ootk import significator
    assert set(significator.TEMPERAMENTS) == set(significator.TOPICS) == set(significator.SUITS)
    assert set(significator.LIFE_STAGES) == set(significator.RANKS)


def test_court_previews():
    from ootk import significator
    previews = significator.court_previews()
    assert len(previews) == 16
    assert previews["Queen of Wands"] == {
        "element": "Water of Fire",
        "place": "21° Pisces to 20° Aries, birthdays about 11 March to 9 April"}
    assert previews["Queen of Disks"]["place"].endswith("12 December to 9 January")   # wraps the year
    assert previews["Princess of Cups"]["place"].startswith("Rules the Libra, Scorpio and Sagittarius")
    # Each dated preview's first day gives that card by birthday.
    for (month, day), card in significator.BIRTH_SPANS:
        assert f"about {day} {significator.MONTHS[month - 1]} to" in previews[card]["place"]


def test_start_page_previews_carry_the_court_picture(client):
    page = client.get("/").text
    data = json.loads(page.split('id="sigPreviews">')[1].split("</script>")[0])
    assert "knight-of-wands.webp" in data["Knight of Wands"]["img"]
    assert data["Knight of Wands"]["art"] == "Pictured: Rider-Waite-Smith King of Wands"


# ---------- mapping: Thoth only, with the Tzaddi/Heh swap ----------

def test_the_mapping_is_thoth_and_says_so(client):
    r = post(client, mapping_system="french_egyptian")      # an older form's field is ignored
    assert r.status_code == 200 and "Emperor on Tzaddi, Star on Heh" in r.text
    stored = client.saved["report_settings"]
    assert "mapping_system" not in stored and "mapping_version" not in stored
    assert "--mapping" not in r.text and "system=" not in r.text
    for page in ("/", "/pick", "/maps"):
        html = client.get(page).text
        assert 'id="traditionFold"' not in html and 'id="systemPick"' not in html


@pytest.mark.parametrize("system,name", [("gd", "Golden Dawn"), ("golden_dawn", "Golden Dawn"),
                                         ("fe", "French / Egyptian"),
                                         ("french_egyptian", "French / Egyptian")])
def test_retired_mappings_open_under_thoth_and_say_so(seeded_client, system, name):
    """The strict Golden Dawn and French/Egyptian mappings were retired in December 2026:
    links that used them open under Thoth, with the same cards and a note."""
    plain = seeded_client.get("/reading?seed=1&spread=3")
    drawn = seeded_client.lookups[-1]
    r = seeded_client.get(f"/reading?seed=1&spread=3&system={system}")
    assert r.status_code == 200 and seeded_client.lookups[-1] == drawn
    assert "Emperor on Tzaddi, Star on Heh" in r.text
    assert f"Retired option</span>First drawn under the {name} mapping" in r.text
    assert "system=" not in re.search(r'data-path="(/reading\?[^"]+)"', r.text).group(1)
    assert "Retired option" not in plain.text
    assert "Retired option" not in seeded_client.get("/reading?seed=1&spread=3&system=thoth").text
    assert seeded_client.get(f"/maps?system={system}").status_code == 200


def test_saved_readings_under_a_retired_mapping_open_under_thoth(client):
    """Before 'thoth' existed, 'golden_dawn' readings were built with the swap applied: they open
    as they were, with no note. One saved later chose the strict Golden Dawn mapping, and any
    French/Egyptian reading chose that mapping: those open under Thoth and say so."""
    post(client)
    stored = client.saved["report_settings"]
    stored.update(mapping_system="golden_dawn")
    r = client.get(f"/report/{stored['link']}")
    assert "Emperor on Tzaddi, Star on Heh" in r.text and "Retired option" not in r.text
    stored["mapping_version"] = app_module.MAPPING_VERSION
    assert "First drawn under the Golden Dawn mapping" in client.get(f"/report/{stored['link']}").text
    stored["mapping_system"] = "french_egyptian"
    r = client.get(f"/report/{stored['link']}")
    assert "First drawn under the French / Egyptian mapping" in r.text
    assert "from its path on the Tree, not its number" in r.text


# ---------- error handling: failures give a page, never a crash ----------

HTML = {"Accept": "text/html"}


def _db_down(*_args, **_kw):
    raise app_module.psycopg.OperationalError("connection refused")


def test_database_down_gives_a_retry_page_and_keeps_static_pages(client, monkeypatch):
    monkeypatch.setattr(app_module, "get_db_connection", _db_down)
    for path in ("/", "/pick", "/maps", "/reading?seed=1&spread=3"):
        r = client.get(path, headers=HTML)
        assert r.status_code == 503, path
        assert "isn&rsquo;t answering" in r.text or "isn’t answering" in r.text
        assert "Try again" in r.text and r.headers["retry-after"] == "30"
        assert "connection refused" not in r.text                  # no internals shown
    r = client.post("/generate_report", headers=HTML, data={"spread_key": "3", "selected_cards": "A,B,C"})
    assert r.status_code == 503
    api = client.get("/maps")
    assert api.status_code == 503 and "card database" in api.json()["detail"]
    for path in ("/start", "/method"):
        assert client.get(path).status_code == 200, path


class FakeConn:
    autocommit = False

    def __init__(self):
        self.executed = []

    def execute(self, sql):
        self.executed.append((sql, self.autocommit))


def test_connection_is_retried_once_after_a_quick_refusal(monkeypatch):
    calls = []
    conn = FakeConn()

    def flaky(**kw):
        calls.append(kw)
        if len(calls) == 1:
            raise app_module.psycopg.OperationalError("waking up")
        return conn

    monkeypatch.setattr(app_module.psycopg, "connect", flaky)
    monkeypatch.setattr(app_module.time, "sleep", lambda s: None)
    assert app_module.get_db_connection() is conn and len(calls) == 2
    assert "connect_timeout" in calls[0]


def test_a_connect_timeout_fails_fast_for_a_while(monkeypatch):
    """After one attempt waits out the connect timeout, the next requests fail at once until
    DB_DOWN_SECONDS pass, so a stalled database can't fill every reading slot."""
    clock, calls = [1000.0], []

    def stalled():
        calls.append(clock[0])
        clock[0] += 10                                      # the connect timeout passes
        raise app_module.psycopg.OperationalError("timeout expired")

    monkeypatch.setattr(app_module, "_db_down_until", 0.0)
    monkeypatch.setattr(app_module.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(app_module, "connect", stalled)
    with pytest.raises(app_module.psycopg.OperationalError):
        app_module.get_db_connection()
    assert len(calls) == 1                                  # a timeout isn't retried
    with pytest.raises(app_module.psycopg.OperationalError, match="moments ago"):
        app_module.get_db_connection()
    assert len(calls) == 1                                  # failed without trying
    clock[0] += app_module.DB_DOWN_SECONDS
    conn = FakeConn()
    monkeypatch.setattr(app_module, "connect", lambda: conn)
    assert app_module.get_db_connection() is conn            # tries again once the window ends


def test_a_quick_refusal_does_not_hold_off_the_next_request(monkeypatch):
    """Neon refuses at once while it wakes; that must not stop the next visitor connecting."""
    def refused():
        raise app_module.psycopg.OperationalError("connection refused")

    monkeypatch.setattr(app_module, "_db_down_until", 0.0)
    monkeypatch.setattr(app_module.time, "sleep", lambda s: None)
    monkeypatch.setattr(app_module, "connect", refused)
    with pytest.raises(app_module.psycopg.OperationalError, match="refused"):
        app_module.get_db_connection()
    conn = FakeConn()
    monkeypatch.setattr(app_module, "connect", lambda: conn)
    assert app_module.get_db_connection() is conn


def test_every_connection_has_a_query_time_limit(monkeypatch):
    """A database that stalls after connecting must not hold a reading slot indefinitely: each
    session gets statement_timeout (set outside a transaction, so it lasts), and the TCP
    settings drop a connection that has gone silent."""
    conn = FakeConn()
    monkeypatch.setattr(db.psycopg, "connect", lambda **kw: conn)
    assert db.connect() is conn and conn.autocommit is False
    assert conn.executed == [(f"SET statement_timeout = {db.DB_QUERY_TIMEOUT * 1000}", True)]
    assert db.DB_CONFIG["tcp_user_timeout"] == db.DB_QUERY_TIMEOUT * 1000
    assert db.DB_CONFIG["keepalives"] == 1


def test_outdated_database_is_a_page_not_a_server_exit(client, monkeypatch):
    def outdated(conn, titles):
        raise db.DatabaseOutdated("column tc.attribution does not exist")

    monkeypatch.setattr(app_module, "fetch_cards_correspondences", outdated)
    monkeypatch.setattr(app_module, "fetch_all_cards", lambda conn: [{"title": "X - Fortune"}])
    r = client.get("/maps", headers=HTML)
    assert r.status_code == 503 and "needs an update" in r.text


def test_fetch_cards_raises_instead_of_exiting_on_a_missing_column():
    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, *a):
            raise db.psycopg.errors.UndefinedColumn()

    class Conn:
        def cursor(self): return Cursor()

    with pytest.raises(db.DatabaseOutdated):
        db.fetch_cards_correspondences(Conn(), ["The Fool"])


def test_unexpected_errors_get_an_apology_page(client, monkeypatch):
    def boom(*a, **kw):
        raise RuntimeError("secret internals")

    monkeypatch.setattr(app_module, "load_glossary", boom)
    c = TestClient(app_module.app, raise_server_exceptions=False)
    r = c.get("/start", headers=HTML)
    assert r.status_code == 500 and "Something went wrong" in r.text
    assert "secret internals" not in r.text and "Report a bug" in r.text


def test_error_pages_wear_the_sites_bar_theme_and_footer(client, monkeypatch):
    r = client.get("/no-such-page", headers=HTML)
    assert r.status_code == 404
    assert "<title>Page not found · OOTK Thoth Engine</title>" in r.text
    assert 'class="site-bar"' in r.text and '<html lang="en" data-theme="light">' in r.text   # bar and the one theme
    assert 'class="site-footer"' in r.text and 'class="guide-nav"' in r.text     # footer and menu
    assert '<meta name="robots" content="noindex">' in r.text and 'rel="canonical"' not in r.text
    assert "&larr; Go back" in r.text and "Back to settings" not in r.text
    assert "prefers-color-scheme" not in r.text      # follows the site's theme, not the device's

    def broken(*a, **k):
        raise RuntimeError("template trouble")
    monkeypatch.setattr(app_module.templates, "TemplateResponse", broken)
    bare = client.get("/no-such-page", headers=HTML)
    assert bare.status_code == 404 and "<title>Page not found · OOTK Thoth Engine</title>" in bare.text
    assert "Go back" in bare.text and 'class="site-bar"' not in bare.text


def test_router_errors_and_incomplete_forms_render_pages(client):
    r = client.get("/no-such-page", headers=HTML)
    assert r.status_code == 404 and "Page not found" in r.text
    assert client.get("/no-such-page").json() == {"detail": "Not Found"}     # API clients unchanged
    r = client.post("/generate_report", headers=HTML, data={"topic": "x"})
    assert r.status_code == 400 and "spread_key" in r.text and "Go back" in r.text
    assert client.post("/generate_report", data={"topic": "x"}).status_code == 422


def test_long_seed_and_topic_are_refused(seeded_client):
    r = post(seeded_client, draw_mode="seed", seed="9" * 65, selected_cards="")
    assert r.status_code == 400 and "at most 64" in r.json()["detail"]
    r = post(seeded_client, topic="q" * 2001)
    assert r.status_code == 400 and "at most 2000" in r.json()["detail"]
    assert "count" not in seeded_client.saved


# ---------- app: privacy and input limits ----------

def test_saved_reports_are_never_cached_or_indexed(client):
    r = post(client, follow=False)
    assert r.headers["cache-control"] == "no-store" and "noindex" in r.headers["x-robots-tag"]
    page = client.get(f"/report/{client.saved['report_settings']['link']}")
    assert page.headers["cache-control"] == "no-store" and "noindex" in page.headers["x-robots-tag"]
    assert "x-robots-tag" not in client.get("/").headers


def test_report_shows_no_session_number(client):
    post(client, follow=False)
    page = client.get(f"/report/{client.saved['report_settings']['link']}")
    assert "session #" not in page.text and '"session_id"' not in page.text


def test_malformed_report_links_never_reach_the_database(client, monkeypatch):
    def no_db():
        raise AssertionError("database opened for a link that can't exist")

    monkeypatch.setattr(app_module, "get_db_connection", no_db)
    for link in ["5", "x" * 65, "abc$def%20ghijklmnopq", "' OR 1=1 --aaaaaaaaaa"]:
        assert client.get(f"/report/{link}").status_code == 404


def test_access_log_hides_report_links():
    import logging
    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                               ("1.2.3.4:5", "GET", "/report/AbC_123-xyzAbC_123-xy?x=1", "1.1", 200), None)
    app_module.RedactReportLinks().filter(record)
    assert "AbC_123" not in record.getMessage() and "/report/<redacted>?x=1" in record.getMessage()


def test_oversized_posts_are_refused_unread(client):
    r = client.post("/generate_report", data={"spread_key": "3", "topic": "q" * 70_000})
    assert r.status_code == 413
    assert "count" not in client.saved


@pytest.mark.parametrize("over", [
    {"significator": "Q" * 65},
    {"spread_key": "3" * 65},
    {"selected_cards": "A," * 2001},
])
def test_overlong_fields_are_refused(client, over):
    r = post(client, **over)
    assert r.status_code == 400 and "count" not in client.saved
    assert "Q" * 41 not in r.text and "m" * 41 not in r.text


def test_error_messages_echo_at_most_40_characters(client):
    r = client.get("/reading", params={"seed": "1", "spread": "s" * 64})
    assert r.status_code == 400 and "s" * 41 not in r.text



def test_pair_score_at_random_comes_from_the_deck():
    # 21 Fire, 19 each of Water, Air and Earth: 1,446 same-element ordered pairs (+2), 1,520
    # contrary (-2) and 3,040 friendly (+1) out of 78 x 77.
    assert analysis.DECK_ELEMENTS == {"Fire": 21, "Water": 19, "Air": 19, "Earth": 19}
    assert analysis.PAIR_SCORE_MEAN == pytest.approx(2892 / 6006)
    assert analysis.PAIR_SCORE_SD == pytest.approx((14904 / 6006 - (2892 / 6006) ** 2) ** 0.5)


def test_dignity_headline_compares_with_chance():
    from ootk.visual import _dignity_counts, _element_rows, _headline
    def line(scores):
        dignity = _dignity_counts([{"score": s} for s in scores])
        return _headline(_element_rows({"Fire": 1}), dignity, {"total": 0})[1]
    usual = line([2] * 10 + [1] * 17 + [-2] * 9)          # +19 over 36 pairs; chance about +17
    assert usual == ("Elemental dignities: net +19 across 36 scored pairs (9 contrary), about what a "
                     "random shuffle gives (average +17).")
    assert "favourable" not in usual
    assert line([2] * 30 + [1] * 6).startswith("Elemental dignities are unusually favourable: net +66")
    assert line([-2] * 20 + [1] * 16).startswith("Elemental dignities are unusually unfavourable: net -24")
    assert "1 scored pair (" in line([1])


def test_dignity_tile_gives_the_random_range():
    from ootk.visual import _dignity_counts
    chance = _dignity_counts([{"score": 1}] * 36)["chance"]
    assert (chance["mean_text"], chance["low_text"], chance["high_text"]) == ("+17", "+2", "+32")


def test_one_contrary_pair_is_not_unusual_on_a_short_spread():
    # One contrary pair falls in about a quarter of random two-card draws: the exact sum of the
    # pair scores says so, where a normal curve over one pair would call it unusual.
    c = analysis.dignity_chance(1, -2)
    assert c["lean"] == "usual" and c["p_low"] == pytest.approx(0.253, abs=0.001)
    assert analysis.dignity_chance(9, -6)["lean"] == "below"
    assert sum(analysis.PAIR_SCORE_PROBS.values()) == pytest.approx(1)

# ---------- logic consistency (2026-10-05 audit) ----------

def _spread_parts(key, cards):
    results = [{"position_number": i + 1, "position_name": p, "card_data": c}
               for i, (p, c) in enumerate(zip(spreads.spread_positions(key), cards))]
    dignity = analysis.calculate_elemental_dignities(results, key)
    spatial = analysis.analyze_spatial_vectors(results, key)
    return results, dignity, spatial


@pytest.mark.parametrize("key,n", [("2", 2), ("4", 4), ("5", 4), ("6", 7), ("12", 75)])
def test_headline_says_aspects_are_set_by_the_layout(key, n):
    from ootk import visual
    results, dignity, spatial = _spread_parts(key, [fake_card(f"C{i}") for i in range(n)])
    head = visual.build_report_view(key, results, analysis.analyze_elemental_balance(results),
                                    dignity, spatial)["headline"]
    assert "same in every reading" in head[-1]
    assert not any("outnumber" in line for line in head)


def test_prompt_says_layout_aspects_are_fixed():
    results, dignity, spatial = _spread_parts("6", [fake_card(f"C{i}") for i in range(7)])
    counts = analysis.analyze_elemental_balance(results)
    prompt = report.build_analytical_prompt("Hexagram", "", "", "1", results, counts, dignity, spatial)
    assert "same in every reading of this spread" in prompt


def _prompt_for(key, n, topic="", without=frozenset()):
    """Every part on unless `without` says otherwise."""
    cards = [fake_card(f"C{i}", ("Wands", "Cups", "Swords", "Disks")[i % 4]) for i in range(n)]
    results = [{"position_number": i + 1, "position_name": p, "card_data": c}
               for i, (p, c) in enumerate(zip(spreads.spread_positions(key), cards))]
    return report.analyze_reading("Test", key, topic, "", "1", results, without=without)["analytical_prompt"]


def test_prompt_lists_the_cards_first_and_ends_with_the_instructions():
    prompt = _prompt_for("3", 3)
    usual = re.findall(r"^## (\d)\. (\S+)", prompt, re.M)
    # The triad's pairs all meet at its centre card, so it has no angles section.
    assert [h for _, h in usual] == ["CARD-BY-CARD", "ELEMENTAL", "PAIRWISE", "SYNTHESIS"]
    assert [int(n) for n, _ in usual] == list(range(1, 5))
    assert "4 how to write the reading" in prompt and "angles" not in prompt.split("## 1.")[0]
    assert "Card Spatial Vectors" not in prompt            # each card's letter is in section 1 only


def test_instructions_name_the_question_only_when_there_is_one():
    asked = _prompt_for("3", 3, topic="Which way?")
    assert "Relate the reading to the querent's question" in asked
    assert "No question was given" in _prompt_for("3", 3)
    assert "Use only this data" in asked and "-2 contrary" in asked


def test_a_question_is_reframed_in_the_spreads_terms_and_answered():
    asked = _prompt_for("3", 3, topic="Will I get the job?")
    assert "restate it in one or two sentences as an open question" in asked
    assert "Answer the reframed question directly." in asked
    unasked = _prompt_for("3", 3)
    assert "reframed" not in unasked


def test_centre_pairs_are_left_out_of_the_geometry():
    triad = _prompt_for("3", 3)
    assert "Centre Node" not in triad and "SPATIAL" not in triad          # no angles: no section
    assert "Minor (pip) cards sit on the same Sephira" not in triad       # one mapping now
    hexagram = _prompt_for("6", 7)
    assert "Centre Node" not in hexagram and "Geometric Aspect: **Trine" in hexagram


def test_numbers_key_leaves_the_aspect_weights_to_the_report():
    hexagram = _prompt_for("6", 7)
    key = hexagram.split("**How to read the numbers:**", 1)[1]
    assert "Modifier" not in hexagram and "Sextile +1" not in key   # aspect weights are report-only
    assert "Geometric Aspect: **Trine" in hexagram                  # the aspects themselves stay


def test_spreads_4_and_5_share_one_cross():
    assert spreads.SPREAD_DEFAULT_COORDINATES["4"] == spreads.SPREAD_DEFAULT_COORDINATES["5"]


def test_op1_scores_its_named_pairs_and_the_significator():
    results, dignity, spatial = _spread_parts("8", [fake_card(f"C{i}") for i in range(15)])
    pairs = [(d["from_index"], d["to_index"]) for d in dignity]
    assert pairs == [(1, 2), (3, 4), (5, 6), (7, 8), (9, 10), (11, 12), (0, 13), (0, 14)]
    assert (2, 3) not in pairs                          # Left Pair B is not scored with Right Pair A
    assert [(s["from_index"], s["to_index"]) for s in spatial] == pairs


def test_tree_of_life_pairs_follow_the_paths():
    results, dignity, _ = _spread_parts("7", [fake_card(f"C{i}") for i in range(10)])
    pairs = {(d["from_index"], d["to_index"]) for d in dignity}
    assert len(pairs) == 22
    assert (2, 3) not in pairs                          # Binah and Chesed share no path
    assert (0, 5) in pairs and (8, 9) in pairs          # Kether-Tiphareth, Yesod-Malkuth


def test_manual_ootk_may_repeat_a_card_in_another_operation(client):
    titles = [f"Card {i}" for i in range(15)] + [f"Card {i}" for i in range(60)]
    assert post(client, spread_key="12", selected_cards=",".join(titles)).status_code == 200
    twice_in_op = [f"Card {i}" for i in range(14)] + ["Card 0"] + [f"Card {i}" for i in range(60)]
    r = post(client, spread_key="12", selected_cards=",".join(twice_in_op))
    assert r.status_code == 400 and "twice in one operation" in r.text


def test_card_panel_shows_the_layers_kept_out_of_the_prompt():
    """Geomantic figures, gods and court hexagrams left the AI prompt for the report's card
    panel; neighbouring 'dual' solids are no longer claimed to mean anything."""
    from ootk import visual
    star = dict(fake_card("XVII - The Star", suit=None, arcana="Major", attribution="Aquarius"),
                colour_key_scale=28)
    knight = fake_card("Knight of Wands", arcana="Court", attribution="Fire of Fire - 20° Scorpio to 20° Sagittarius")
    pip = fake_card("2 of Wands - Dominion")
    results = [{"position_number": i + 1, "position_name": f"P{i}", "card_data": c}
               for i, c in enumerate((star, knight, pip))]
    dignity = analysis.calculate_elemental_dignities(results, "3")
    view = visual.build_report_view("3", results, analysis.analyze_elemental_balance(results), dignity,
                                    analysis.analyze_spatial_vectors(results, "3"))
    fields = [dict(d["fields"]) for d in view["card_details"]]
    assert fields[0]["Geomantic figure"] == "Tristitia"
    assert fields[0]["Gods (Liber 777)"].startswith("Egyptian: Ahepi, Aroueris")
    assert fields[1]["I Ching hexagram"].startswith("51, ")
    assert not {"Geomantic figure", "Gods (Liber 777)", "I Ching hexagram"} & set(fields[2])
    assert all("duals" not in d for d in view["card_details"])


def test_method_and_maps_show_the_cube_of_space_and_its_dual(client):
    method = client.get("/method").text
    assert 'id="space"' in method and "The Cube of Space.</strong>" in method
    assert "polyhedral dual inversions" not in method and "given no meaning" in method
    assert 'id="birth-cards"' not in method and "Hebrew letter values" not in method
    maps = client.get("/maps", headers={"Accept": "text/html"}).text
    assert 'id="mapDual"' in maps and "Solids and their duals" in maps


def test_missing_table_or_column_gives_the_update_page(client, monkeypatch):
    # One handler covers every query, so no query needs its own fallback for an old database.
    for error in (app_module.psycopg.errors.UndefinedTable, app_module.psycopg.errors.UndefinedColumn):
        def outdated(*a, error=error, **k):
            raise error("relation does not exist")
        monkeypatch.setattr(app_module, "reference_deck", outdated)
        r = client.get("/maps", headers=HTML)
        assert r.status_code == 503 and "needs an update" in r.text
        assert "relation does not exist" not in r.text


# ---------- numeric settings ----------

@pytest.mark.parametrize("raw, expected", [
    (None, 8), ("", 8), ("  ", 8), ("4", 4), (" 4 ", 4),
    ("0", 8), ("-2", 8), ("abc", 8), ("2.5", 8),
])
def test_env_int_falls_back_on_unusable_values(monkeypatch, capsys, raw, expected):
    """A blank or mistyped number setting must not stop the app starting, and WEB_THREADS=0
    or DB_CONNECT_TIMEOUT=0 must not make it wait forever."""
    if raw is None:
        monkeypatch.delenv("OOTK_TEST_SETTING", raising=False)
    else:
        monkeypatch.setenv("OOTK_TEST_SETTING", raw)
    assert db.env_int("OOTK_TEST_SETTING", 8) == expected
    warned = "[WARN] OOTK_TEST_SETTING" in capsys.readouterr().err
    assert warned == (raw is not None and raw.strip() not in ("", "4"))


def test_env_int_upper_bound(monkeypatch):
    monkeypatch.setenv("OOTK_TEST_PORT", "70000")
    assert db.env_int("OOTK_TEST_PORT", 5432, maximum=65535) == 5432
    monkeypatch.setenv("OOTK_TEST_PORT", "6543")
    assert db.env_int("OOTK_TEST_PORT", 5432, maximum=65535) == 6543


def test_shuffle_has_no_demo_entry_point():
    assert not hasattr(shuffle, "main")


def test_start_here_links_the_three_card_sample(client, monkeypatch):
    monkeypatch.setattr(app_module, "fetch_all_cards", lambda conn: sample_deck())
    link = app_module.SAMPLE_READING_LINK
    assert link == "/reading?seed=12345&spread=3"
    for page in ("/start",):
        assert f'href="{link.replace("&", "&amp;")}"' in client.get(page).text
    assert client.get(link).status_code == 200                       # a real three-card reading


def test_start_heres_worked_reading_is_the_one_seed_12345_draws(book_t_client):
    """The worked reading's cards, elements and scores are what the engine gives for its link."""
    client = book_t_client
    titles, _ = shuffle.draw_spread(REFERENCE["deck"], "12345", spreads.spread_positions("3"), None)
    assert titles == ["Queen of Cups", "V - The Hierophant", "5 of Disks - Worry"]
    data = client.get(app_module.SAMPLE_READING_LINK.replace("/reading?", "/reading/json?")).json()
    assert data["element_counts"] == {"Fire": 0, "Water": 1, "Air": 0, "Earth": 2, "Spirit": 0}
    assert [c["dignified"] for c in data["cards"]] == [True, True, True]
    assert [d["score"] for d in data["dignities"]] == [1, 2]
    deck = app_module.reference_deck()
    settings = {"spread_key": "3", "topic": "", "significator": "", "draw_mode": "seed", "seed": "12345",
                "expect": "", "drawn_at": "", "tz": ""}
    prompt = app_module.run_reading(settings, titles, "None (spread has no significator position)", deck)["analytical_prompt"]
    assert round(len(prompt), -2) == 6300 and "## 4. SYNTHESIS" in prompt and "## 5." not in prompt
    assert "none of the 4 numbers checked" in prompt and "Letter via Sign (Cancer)**: Fence" in prompt
    method = client.get("/method").text
    how = method[method.index('id="howTitle"'):method.index("</details>", method.index('id="howTitle"'))]
    for words in ("seed 12345", "Queen of Cups", "Cheth through Cancer", "path of Vav", "Mercury in Taurus, on Geburah",
                  "friendly, +1", "strong, +2", "about 6,300 characters in four sections"):
        assert words in how, words
    page = client.get("/start").text
    worked = page[page.index('id="worked"'):page.index("</details>", page.index('id="worked"'))]
    for words in ("Queen of Cups", "The Hierophant", "5 of Disks", "Mercury in Taurus", "Earth leads with 2 of 3",
                  "friendly, +1", "strong, +2", "none is ill-dignified"):
        assert words in worked, words


def test_readme_leads_with_the_same_worked_reading_and_stays_short():
    """The README opens on the seed-12345 reading the test above pins, keeps its caveats in one
    Limits section, and leaves the full detail to docs/reference.md."""
    root = Path(PROJECT_ROOT)
    readme = (root / "README.md").read_text()
    assert len(readme.splitlines()) < 200
    assert readme.index("## A worked reading") < readme.index("## Limits") < readme.index("## Quick start")
    worked = readme[readme.index("## A worked reading"):readme.index("## Limits")]
    for words in ("ootk --spread 3 --seed 12345", "/reading?seed=12345&spread=3", "Queen of Cups",
                  "V The Hierophant", "Mercury in Taurus", "Earth leads with 2 of 3", "Score: +1", "Score: +2",
                  "none is ill-dignified", "about 6,300 characters in four sections"):
        assert words in worked, words
    assert app_module.SAMPLE_READING_LINK in worked
    limits = readme[readme.index("## Limits"):readme.index("## What it does")]
    assert "health, money, law or safety" in limits and "not much affected by either" in limits
    reference = (root / "docs" / "reference.md").read_text()
    for heading in ("## Features", "## Project layout", "### 2. Configure the database", "**Pages**",
                    "## Database model"):
        assert heading in reference, heading


def test_sample_opening_is_gone_from_start_here(client):
    page = client.get("/start").text
    assert 'id="sample"' not in page and "sample-diagram.js" not in page and "In the sample" not in page
    assert 'id="worked"' in page and 'id="readYourself"' not in page   # a worked reading teaches it
    assert client.get("/sample/prompt").status_code == 404
    assert "/sample/" not in client.get("/robots.txt").text


def test_question_is_one_box_with_tips_on_both_pages(client, monkeypatch):
    """The question is a single optional box on the start page and /pick: no question helper
    and no "How would you like to ask?" choice. Tips under it (static/js/ask.js) only advise."""
    monkeypatch.setattr(app_module, "fetch_all_cards", lambda conn: [{"title": "X - Fortune"}])
    for path in ["/", "/pick"]:
        html = client.get(path).text
        assert html.count('name="topic"') == 1, path
        assert 'id="askHints"' in html and 'src="/static/js/ask.js?v=' in html, path
        for gone in ('id="askHelper"', 'id="askHow"', 'name="g_ask"', 'id="quickHelp"',
                     "Help me find my question", "Help me shape my question", "Which part of life"):
            assert gone not in html, (path, gone)
    assert not (Path(PROJECT_ROOT) / "templates" / "_question_helper.html").exists()
    js = (Path(PROJECT_ROOT) / "static" / "js" / "ask.js").read_text()
    # Advice only: the tips never write to the question box or the form.
    assert "box.value =" not in js and "spreadSelect" not in js
    assert "A yes/no question boxes every card into one answer." in js


def test_guided_options_post_nothing_and_cover_every_choice(client, monkeypatch):
    monkeypatch.setattr(app_module, "fetch_all_cards", lambda conn: [{"title": "X - Fortune"}])
    html = client.get("/").text
    # The guided answers only steer the real fields, so none of them is sent.
    for tag in re.findall(r'<input[^>]* name="g_[^>]*>', html):
        assert 'form="noPost"' in tag, tag
    guided = lambda name: set(re.findall(rf'name="{name}" value="([^"]+)"', html))
    assert guided("g_spread") == set(app_module.OFFERED_SPREADS)
    assert guided("g_depth") == {str(i) for i in range(len(app_module.SPREAD_STAGES))}
    # There is no tradition to choose: Thoth is the only mapping.
    assert guided("g_mapping") == set() and 'name="mapping_system"' not in html
    assert guided("g_framework") == set() and 'id="frameworkSelect"' not in html
    assert guided("g_seed") == {"new", "repeat", "own"}
    assert len(app_module.SPREAD_DEPTHS) == len(app_module.SPREAD_STAGES)
    # /pick has no wizard, so it keeps the plain selects only.
    assert 'name="g_' not in client.get("/pick").text



def test_start_page_form_is_a_step_by_step_wizard(client, monkeypatch):
    monkeypatch.setattr(app_module, "fetch_all_cards", lambda conn: [{"title": "X - Fortune"}])
    html = client.get("/").text
    assert 'src="/static/js/wizard.js?v=' in html
    steps = [s.split('"')[0] for s in html.split('class="wiz-step" data-step="')[1:]]
    assert steps == ["question", "spread", "significator", "options", "review"]
    # Without JavaScript the review step stays hidden and every field shows, as before.
    assert 'data-step="review" data-title="Draw" hidden>' in html
    # /pick shares the fields but keeps the one-page form.
    pick = client.get("/pick").text
    assert "wizard.js" not in pick and 'id="wizRail"' not in pick


def test_report_has_the_save_step_shown_only_after_a_draw(client):
    """Straight after Draw the report opens on a plain "save your reading" step. It starts hidden,
    so a reload or a shared link (and no JavaScript) goes straight to the report; only the
    reading form's one-time flag shows it."""
    page = post(client).text
    assert '<section class="panel save-step no-print" id="saveStep" aria-labelledby="saveStepTitle" hidden>' in page
    step = page[page.index('id="saveStep"'):page.index("</section>", page.index('id="saveStep"'))]
    assert "Save your reading for your AI" in step and 'id="saveStepNext"' in step and 'id="saveStepSkip"' in step
    for word in ("prompt", "Markdown", "seed", "JSON"):
        assert word not in step.split("#}")[-1], word          # plain words on this step
    js = lambda name: (Path(PROJECT_ROOT) / "static" / "js" / name).read_text()
    assert 'sessionStorage.setItem("ootk.saveFirst", "1")' in js("index.js")
    assert 'sessionStorage.removeItem("ootk.saveFirst")' in js("report.js")
    assert "my_tarot_reading_for_ai_" in js("report.js") and "attach_this_to_your_ai" not in js("report.js")


def test_the_site_has_one_theme(client):
    """The owner's choice (January 2027): the dark theme and its switch are gone. Every page is
    the navy theme, set on the page itself so it needs no script."""
    for path in ("/", "/start", "/method", "/cards", "/maps", "/pick"):
        page = client.get(path).text
        assert '<html lang="en" data-theme="light">' in page, path
        assert "themeToggle" not in page and "theme.js" not in page, path
    assert '<html lang="en" data-theme="light">' in (Path(PROJECT_ROOT) / "templates" / "report.html").read_text()
    assert not (Path(PROJECT_ROOT) / "static" / "js" / "theme.js").exists()


def test_navy_theme_dresses_every_box_in_wood_and_brass(client):
    """The owner's choice (January 2027): on the navy theme the boxes, banners and buttons are the
    machine's wood and brass on every page, while the page itself stays navy. The shared styles
    carry it, so the report, the guide pages and the front page all get it; the dark theme's
    colours are left alone."""
    dress = ':root[data-theme="light"] :is(.panel, .band) {'
    gold = ':root[data-theme="light"] :is(.btn, a.btn, button.btn, button.btn-submit) {'
    report = (Path(PROJECT_ROOT) / "templates" / "report.html").read_text()
    brand = (Path(PROJECT_ROOT) / "templates" / "_brand_styles.html").read_text()
    assert "--bg: #161c44; --panel: #33200f; --panel-2: #2a190b;" in report and '{% include "_brand_styles.html" %}' in report
    assert dress in brand and gold in brand
    for path in ("/", "/start", "/method", "/cards", "/maps", "/pick"):
        page = client.get(path).text
        assert "--bg: #161c44;" in page and "#33200f" in page and "#2a190b" in page, path   # navy page, wood boxes
        assert dress in page and gold in page and "border: 2px solid #c9a24a;" in page, path
    styles = (Path(PROJECT_ROOT) / "templates" / "_reading_styles.html").read_text()
    dark = styles[:styles.index(':root[data-theme="light"]')]
    assert "#33200f" not in dark


def test_save_step_wears_the_front_pages_wood_and_brass():
    """The owner's choice (January 2027): the step after Draw is dressed like the front page's
    question box, in the same wood, brass border and gold buttons."""
    report = (Path(PROJECT_ROOT) / "templates" / "report.html").read_text()
    front = (Path(PROJECT_ROOT) / "templates" / "index.html").read_text()
    for shared in ("border: 3px solid #c9a24a; border-radius: 10px;", "linear-gradient(180deg, #e2bd5f, #b38a2e)",
                   "--text: #f4e7c5; --muted: #d8c69c;"):
        assert shared in front and shared in report[report.index("        .save-step {\n"):]


def test_default_reading_is_a_gentle_three_cards(client):
    """A first visit starts on three cards (the owner's choice, January 2027), so the first screen
    is only the question box, with no significator step beside it."""
    assert app_module.DEFAULT_SPREAD == "3"
    page = client.get("/").text
    assert '<option value="3" selected>' in page and 'data-gentle="3"' in page
    assert "choose the card that stands for you" not in page


def test_question_box_ends_with_the_three_steps(client):
    """The foot of the question box says how a reading goes, in three numbered steps."""
    page = client.get("/").text
    box = page[page.index('aria-label="Ask your question"'):page.index("</form>")]
    steps = box[box.index('<ol class="steps" aria-label="How it works">'):]
    assert steps.index("Ask your question and draw") < steps.index("Save the prompt") < steps.index("Attach it in your AI")
    assert box.index('id="modeSwitch"') < box.index('class="steps"')


def test_reading_pace_note_is_on_start_here_only(client, monkeypatch):
    """The owner took the readings-a-week line off the front page (December 2026); /start keeps it."""
    monkeypatch.setattr(app_module, "fetch_all_cards", lambda conn: [{"title": "X - Fortune"}])
    note = "ask the cards how many readings a week serve you, and keep to that answer."
    assert note not in client.get("/").text and 'id="readPace"' not in client.get("/").text
    assert note in client.get("/start").text


def _card(title, arcana, suit=None, rank=None, attribution=None):
    return {"title": title, "arcana_type": arcana, "suit": suit, "number_or_rank": rank,
            "attribution": attribution}


def test_book_t_counts_name_ranks_drawn_three_or_four_times():
    cards = [_card("5 of Cups", "Minor", "Cups", "5"), _card("Queen of Disks", "Court", "Disks", "Queen"),
             _card("5 of Wands", "Minor", "Wands", "5"), _card("XI - Lust", "Major", attribution="Leo"),
             _card("Ace of Swords", "Minor", "Swords", "1"), _card("5 of Disks", "Minor", "Disks", "5")]
    results = [{"position_number": i + 1, "position_name": f"Pos {i+1}", "card_data": c}
               for i, c in enumerate(cards)]
    [seg] = analysis.book_t_counts(results, "7")
    assert (seg["total"], seg["majors"], seg["courts"], seg["aces"]) == (6, 1, 1, 1)
    assert seg["suits"] == {"Wands": 1, "Cups": 1, "Swords": 1, "Disks": 2}
    assert seg["kinds"] == [("Fives", 3, ["Wands", "Cups", "Disks"])]
    md = report.book_t_markdown([seg])
    assert "* 6 cards: 1 Trump, 1 court card, 1 Ace | Wands 1, Cups 1, Swords 1, Disks 2 | Three Fives (Wands, Cups, Disks)" in md
    assert analysis.book_t_counts(results[:2], "2") == []        # too few cards to count


def test_book_t_counts_stay_inside_each_operation():
    positions = spreads.spread_positions("12")
    cards = ([_card(f"Knight {i}", "Court", s, "Knight") for i, s in enumerate(["Wands", "Cups", "Swords"])]
             + [_card(f"2 of {i}", "Minor", "Wands", "2") for i in range(len(positions) - 3)])
    results = [{"position_number": i + 1, "position_name": p, "card_data": c}
               for i, (p, c) in enumerate(zip(positions, cards))]
    segs = analysis.book_t_counts(results, "12")
    assert len(segs) == 4 and ("Knights", 3, ["Wands", "Cups", "Swords"]) in segs[0]["kinds"]
    assert all(s["kinds"] == [("Twos", s["total"], ["Wands"] * s["total"])] for s in segs[1:])
    md = report.book_t_markdown(segs)
    assert "* Operation 1: 15 cards:" in md and "* Operation 4: 36 cards:" in md


def test_sign_trumps_carry_their_golden_dawn_geomantic_figure():
    from ootk.rules import GEOMANTIC_FIGURES
    assert len(GEOMANTIC_FIGURES) == 12 and set(GEOMANTIC_FIGURES) == set(spreads.ZODIAC_SIGNS)
    assert GEOMANTIC_FIGURES["Aries"] == "Puer" and GEOMANTIC_FIGURES["Aquarius"] == "Tristitia"


# ---------- Book T Opening of the Key (spread 13) ----------

REFERENCE = json.loads((Path(__file__).parent / "fixtures" / "reference_cards.json").read_text())
REFERENCE_DECK = REFERENCE["deck"]


@pytest.fixture
def book_t_client(client, monkeypatch):
    """Book T counts by each card's real rank, so it draws from the real 78 titles."""
    monkeypatch.setattr(app_module, "fetch_all_cards", lambda conn: REFERENCE_DECK)

    def rows(titles):
        client.lookups.append(list(titles))
        return {t: dict(REFERENCE["rows"][t]) for t in titles}

    monkeypatch.setattr(app_module, "card_rows", rows)
    monkeypatch.setattr(app_module, "withheld_cards", lambda deck, titles:
                        analysis.withheld_summary([REFERENCE["rows"][c["title"]] for c in deck], titles))
    return client


def book_t_post(client, follow=True, **over):
    data = dict(spread_key="13", draw_mode="seed", seed="1568", selected_cards="", significator="Knight of Wands",
                bt_pack="1", bt_house="10", bt_house2="6", bt_sign="10", bt_sign2="", bt_sephira="8")
    data.update(over)
    return post(client, follow=follow, **data)


def test_book_t_reading_saved_before_the_cut_changed_still_opens(book_t_client):
    """Saved before PR #221 changed Operation 1's cut (2026-11-10): its seed now draws other
    cards, so the report rebuilds it with the older cut instead of failing, and offers no
    share link, which would show a different reading."""
    from ootk import book_t
    book_t_post(book_t_client)
    stored = book_t_client.saved["report_settings"]
    sig = next(c for c in REFERENCE_DECK if c["title"] == "Knight of Wands")
    ops = book_t.opening_of_the_key(REFERENCE_DECK, "1568", sig, book_t.parse_expect(stored["expect"]),
                                    cut="quarters")
    older = [c["title"] for _, c in book_t.positions(ops)]
    assert older != stored["card_titles"]                  # the two cuts draw different cards
    stored["card_titles"] = older
    r = book_t_client.get(f"/report/{stored['link']}", headers={"Accept": "text/html"})
    assert r.status_code == 200 and book_t_client.lookups[-1] == older
    assert "shareLink" not in r.text and "cliCommand" not in r.text and 'id="oldDraw"' in r.text
    assert book_t_client.get(f"/report/{stored['link']}/json").status_code == 200


def test_book_t_reading_that_redraws_under_neither_cut_says_so(book_t_client, caplog):
    book_t_post(book_t_client)
    stored = book_t_client.saved["report_settings"]
    stored["card_titles"] = list(reversed(stored["card_titles"]))
    with caplog.at_level("WARNING", logger="ootk.web"):
        r = book_t_client.get(f"/report/{stored['link']}", headers={"Accept": "text/html"})
    assert r.status_code == 500 and "no longer redraws its cards" in r.text
    assert "no longer redraws its cards" in caplog.text           # and the server log says so


def test_book_t_draws_like_the_cli_and_shares_its_expected_places(book_t_client):
    from ootk import book_t
    sig = next(c for c in REFERENCE_DECK if c["title"] == "Knight of Wands")
    ops = book_t.opening_of_the_key(REFERENCE_DECK, "1568", sig, book_t.parse_expect("1,10/6,10,8"))
    expected = [c["title"] for _, c in book_t.positions(ops)]
    r = book_t_post(book_t_client)
    assert r.status_code == 200
    assert book_t_client.lookups[-1] == expected
    assert book_t_client.saved["report_settings"]["expect"] == "1,10/6,10,8"
    assert "ootk --spread 13 --seed 1568" in r.text and "--expect 1,10/6,10,8" in r.text
    # The share link carries the expected places and redraws the same cards.
    link = html.unescape(re.search(r"/reading\?[^\"<]+", r.text).group(0))
    assert "expect=1%2C10%2F6%2C10%2C8" in link
    assert book_t_client.get(link).status_code == 200 and book_t_client.lookups[-1] == expected
    # The report draws each pile as a ring with the count numbered.
    assert r.text.count('class="count-steps"') == len(ops)
    assert "The count goes towards the right" in r.text        # the Knight of Wands faces right


def test_book_t_refuses_bad_expected_places_and_hand_picked_cards(book_t_client):
    assert book_t_post(book_t_client, bt_pack="5").status_code == 400
    assert book_t_post(book_t_client, bt_house2="10").status_code == 400     # same as the house
    assert book_t_post(book_t_client, draw_mode="manual", selected_cards="A,B").status_code == 400
    assert book_t_post(book_t_client, significator="").status_code == 400
    assert book_t_client.get("/reading?seed=1&spread=13&significator=Knight+of+Wands").status_code == 400


def test_book_t_is_offered_from_a_seed_only(client):
    assert 'id="bookTBox"' in client.get("/").text and '<option value="13"' in client.get("/").text
    assert '<option value="13"' not in client.get("/pick").text
    assert 'id="book-t"' in client.get("/method").text


# ---------- Parts of the AI prompt: every part, always ----------

def test_the_form_has_no_part_switches_and_ignores_old_ones(seeded_client):
    """The site stopped switching prompt parts off in December 2026 (ootk --without still can,
    for the research rounds). An older form that still sends the switches gets every part."""
    for page in ("/", "/pick"):
        html = seeded_client.get(page).text
        assert 'id="promptParts"' not in html and 'name="include"' not in html
    r = post(seeded_client, spread_key="3", draw_mode="seed", seed="7", selected_cards="",
             parts_shown="1", include=["hebrew"])
    assert r.status_code == 200 and "Components Left Out" not in r.text
    stored = seeded_client.saved["report_settings"]
    assert "without" not in stored and "with" not in stored
    assert "without=" not in re.search(r'data-path="(/reading\?[^"]+)"', r.text).group(1)
    assert "--without" not in r.text


def test_readings_with_parts_switched_off_open_whole_and_say_so(seeded_client):
    full = seeded_client.get("/reading?seed=7&spread=3")
    drawn = seeded_client.lookups[-1]
    r = seeded_client.get("/reading?seed=7&spread=3&without=Hebrew, tree,runes")
    assert r.status_code == 200 and seeded_client.lookups[-1] == drawn
    assert "Components Left Out" not in r.text
    assert ("Retired option</span>First drawn with parts of the prompt switched off "
            "(Hebrew letters, Tree of Life)") in r.text
    assert "Retired option" not in full.text
    assert seeded_client.get("/reading/json?seed=7&spread=3&without=hebrew").status_code == 200
    every = ",".join(app_module.COMPONENTS)
    assert seeded_client.get(f"/reading?seed=7&spread=3&without={every}").status_code == 200
    assert seeded_client.get(f"/reading?seed=7&spread=3&without={every},x").status_code == 400
    r = post(seeded_client, spread_key="3", draw_mode="seed", seed="7", selected_cards="")
    seeded_client.saved["report_settings"]["without"] = "astrology,geometry"   # saved before the cut
    again = seeded_client.get(r.url.path)
    assert "Components Left Out" not in again.text
    assert "switched off (Astrology, Geometry (aspects on the wheels))" in again.text


# ---------- admin: the retired prediction journal ----------

def test_admin_journal_is_gone(seeded_client, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "pw")
    assert "/admin/journal" not in seeded_client.get("/admin").text
    assert seeded_client.get("/admin/journal").status_code == 404


# ---------- removed layers ----------

def test_old_links_naming_removed_or_renamed_parts_still_work(seeded_client):
    """Gematria and the French/Egyptian comparison were removed, and so were the extra layers
    (cube_counts became cube before them): older share links that name them still draw, and
    birth cards no longer exist."""
    r = seeded_client.get("/reading?seed=7&spread=12&significator=Knight+of+Swords"
                          "&with=gematria,hebrew_compare,cube_counts")
    assert r.status_code == 200
    assert "Letter Values" not in r.text and "French/Egyptian: `" not in r.text
    assert "- **Spatial Dimension**:" not in r.text
    r = post(seeded_client, spread_key="12", draw_mode="seed", seed="918851", selected_cards="",
             significator="Knight of Swords", birth_cards="19-7-2026")
    assert r.status_code == 200 and "**Birth Cards**" not in r.text
    assert "birth_cards" not in seeded_client.saved["report_settings"]
    assert 'id="birthCardsFold"' not in seeded_client.get("/").text


def test_method_keeps_its_caveats_in_one_limits_section(client):
    page = client.get("/method").text
    limits = page[page.index('id="limits"'):page.index("</section>", page.index('id="limits"'))]
    for words in ("decisions about health, money, law or safety", "not much affected by either",
                  "not whether a reading comes true", "24 answers per part"):
        assert words in limits and page.count(words) == 1, words
    assert "Parts of the AI prompt" not in page and "Worth knowing" not in page


def test_method_says_what_the_ai_tests_show(client):
    page = client.get("/method").text
    assert 'id="tested"' in page and "What the tests show" in page
    assert "Astrology does most of the work" in page and "scrambled" in page
    assert 'id="ranking"' in page and "Ranked by what they add" in page
    assert page.index("Astrology (signs") < page.index("Elemental dignities</td>") < page.index("Angels of the decans, decan dates")
    assert "Birth and year cards" not in page and "were let go" in page
    corr = page.index('id="correspondences"')
    assert page.index('id="howTitle"') < corr < page.index('id="tested"') < page.index('id="space"')
    assert "Calculated with" in page and "Looked up and handed to your AI" in page and "From your birth date" in page
    assert "A birth date is never sent or stored" in page


# ---------- contact form ----------

# A contact form opened a minute ago, as a person would send it.
OPENED = {"opened": str(int(time.time()) - 60)}


def test_front_page_footer_carries_the_purpose_line_only_there(client):
    """The site's one-line purpose sits quietly under the front page's footer links, nowhere else."""
    front = client.get("/").text
    assert 'class="site-purpose"' in front and "accurate enough to trust" in front
    assert "What would you like to know?</h1>" in front
    assert 'class="site-purpose"' not in client.get("/start").text
    assert "curious visitors" in front.split('class="site-purpose"')[1]       # the audience order


def test_every_footer_names_the_version_and_links_the_changelog(client):
    changelog = (Path(PROJECT_ROOT) / "CHANGELOG.md").read_text()
    assert f"## {app_module.SITE_VERSION} (" in changelog                        # the footer's version has an entry
    for path in ("/", "/pick", "/start", "/method"):
        footer = client.get(path).text.split('<footer class="site-footer">')[1]
        assert f"Version {app_module.SITE_VERSION}" in footer, path
        assert f'{app_module.REPO_URL}/blob/main/CHANGELOG.md' in footer, path


def test_footer_contact_opens_the_sites_own_form(client):
    page = client.get("/").text
    assert '<a href="/contact">Contact</a>' in page and "/discussions" not in page.split("site-footer")[-1]
    form = client.get("/contact")
    assert form.status_code == 200 and 'name="body"' in form.text and 'name="reply_to"' in form.text
    assert form.headers["cache-control"] == "no-store"
    assert "/discussions" in form.text                       # public questions can still go there


def test_contact_message_is_saved_and_alerts_without_its_text(client, monkeypatch):
    monkeypatch.setenv("BUSY_ALERT_NTFY_TOPIC", "busy-topic")
    monkeypatch.setenv("SITE_URL", "https://tarotthoth.com")
    r = client.post("/contact", data={**OPENED, "body": "  Love the maps.  ", "name": " Sam  R ",
                                      "reply_to": " sam@example.com "})
    assert r.status_code == 200 and "Thank you" in r.text
    [m] = client.messages
    assert (m["name"], m["reply_to"], m["body"], m["is_read"]) == ("Sam R", "sam@example.com", "Love the maps.", False)
    assert client.alerts == [("busy-topic", "https://tarotthoth.com/admin/messages")]
    monkeypatch.setenv("CONTACT_ALERT_NTFY_TOPIC", "contact-topic")   # its own topic wins
    client.post("/contact", data={**OPENED, "body": "Second"})
    assert client.alerts[-1][0] == "contact-topic" and client.messages[-1]["name"] is None


def test_no_alert_without_a_topic(client):
    assert "Thank you" in client.post("/contact", data={**OPENED, "body": "hi"}).text
    assert len(client.messages) == 1 and client.alerts == []


def test_contact_alert_carries_no_message_details(monkeypatch):
    sent = []
    monkeypatch.setattr(app_module.busy, "send_alert", lambda *a, **k: sent.append((a, k)))
    app_module.send_contact_alert("t", "https://x/admin/messages")
    [(args, kwargs)] = sent
    assert kwargs == {"click": "https://x/admin/messages", "ntfy_topic": "t"}
    assert args[0] == "New contact message" and "Tap to read it" in args[1]

    def broken(*a, **k):
        raise OSError("ntfy down")
    monkeypatch.setattr(app_module.busy, "send_alert", broken)
    app_module.send_contact_alert("t", "u")                   # logged, never raised


@pytest.mark.parametrize("data, message", [
    ({"body": "   "}, "write a message"),
    ({"body": "x" * 2001}, "2000 characters"),
    ({"body": "ok", "name": "n" * 61}, "60 characters"),
    ({"body": "ok", "reply_to": "not an address"}, "doesn&#39;t look like an email"),
    ({"body": "hi\x00there"}, "can&#39;t be saved"),
])
def test_bad_contact_messages_are_refused_and_kept_in_the_form(client, data, message):
    r = client.post("/contact", data={**OPENED, **data})
    assert r.status_code == 400 and message in r.text and client.messages == [] and client.alerts == []


def test_bots_are_thanked_and_dropped(client):
    r = client.post("/contact", data={**OPENED, "body": "buy now", "website": "http://spam"})
    assert r.status_code == 200 and "Thank you" in r.text and client.messages == []
    for opened in ["", "soon", str(int(time.time())), str(int(time.time()) + 3600)]:
        r = client.post("/contact", data={"body": "buy now", "opened": opened})
        assert "Thank you" in r.text and client.messages == []


def test_one_address_sends_at_most_three_messages_an_hour(client):
    for n in range(3):
        assert "Thank you" in client.post("/contact", data={**OPENED, "body": f"m{n}"}).text
    r = client.post("/contact", data={**OPENED, "body": "m3"})
    assert r.status_code == 429 and "try again in an hour" in r.text and "m3" in r.text
    assert len(client.messages) == 3


def test_form_pauses_while_too_many_are_unread(client, monkeypatch):
    monkeypatch.setattr(app_module, "CONTACT_UNREAD_MAX", 2)
    monkeypatch.setattr(app_module, "contact_senders", FailedLogins(attempts=10, window=3600))
    for n in range(2):
        client.post("/contact", data={**OPENED, "body": f"m{n}"})
    r = client.post("/contact", data={**OPENED, "body": "third"})
    assert r.status_code == 429 and "paused for now" in r.text and len(client.messages) == 2
    client.messages[0]["is_read"] = True                         # reading one frees a place
    assert "Thank you" in client.post("/contact", data={**OPENED, "body": "third"}).text


def test_admin_messages_read_unread_delete(client, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "secret")
    client.post("/contact", data={**OPENED, "body": "Hello <b>there</b>", "reply_to": "a@b.co"})
    page = client.get("/admin/messages")
    assert 'name="password"' in page.text and "Hello" not in page.text
    assert page.headers["cache-control"] == "no-store" and "noindex" in page.text
    assert client.post("/admin/messages/1", data={"action": "read"}).status_code == 403
    client.post("/admin/login", data={"password": "secret"}, follow_redirects=False)
    r = client.get("/admin", follow_redirects=False)
    assert r.headers["location"] == "/admin/messages"           # unread messages come first
    text = client.get("/admin/messages").text
    assert "Hello &lt;b&gt;there&lt;/b&gt;" in text and "<b>there</b>" not in text
    assert "1 message, 1 unread" in text and 'href="mailto:a@b.co"' in text and "7 Nov 2026, 09:30" in text
    r = client.post("/admin/messages/1", data={"action": "read"}, follow_redirects=False)
    assert r.status_code == 303 and client.messages[0]["is_read"] is True
    assert client.get("/admin", follow_redirects=False).headers["location"] == "/admin/sessions"
    client.post("/admin/messages/1", data={"action": "unread"})
    assert client.messages[0]["is_read"] is False
    assert client.post("/admin/messages/1", data={"action": "nonsense"}).status_code == 400
    client.post("/admin/messages/1", data={"action": "delete"})
    assert client.messages == [] and "No messages" in client.get("/admin/messages").text


def test_admin_messages_does_not_exist_without_a_password(client, monkeypatch):
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    assert client.get("/admin/messages").status_code == 404
    assert client.post("/admin/messages/1", data={"action": "read"}).status_code == 404


@pytest.mark.parametrize("text, ok", [
    ("a@b.co", True), ("first.last@mail.example.org", True), ("a@b", False), ("@b.co", False),
    ("a@.co", False), ("a@b.", False), ("a@b@c.co", False), ("a b@c.co", False), ("a@" + "!" * 5000, False),
])
def test_reply_address_check(text, ok):
    assert app_module.looks_like_email(text) is ok


def test_contact_alert_goes_out_with_telegram_alone(client, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "1:A")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    client.post("/contact", data={**OPENED, "body": "hi"})
    assert client.alerts == [("", "http://testserver/admin/messages")]


def test_book_t_report_leads_with_the_count_not_an_arbitrary_last_card(book_t_client):
    text = book_t_post(book_t_client).text
    simple = text.split('id="yourCards"', 1)[1].split('id="workings"', 1)[0]
    assert "<h2>The Count</h2>" in simple and "<h2>Key cards</h2>" not in simple
    assert simple.count('class="count-op"') == 5          # one row per operation read
    assert "Step 2" in simple


def test_count_rows_follow_each_operations_chain():
    from ootk import visual
    cards = [fake_card(f"C{i}") for i in range(6)]
    results = [{"position_number": i + 1, "position_name": f"[Op 1] P{i}", "card_data": c} for i, c in enumerate(cards)]
    view = visual.build_report_view("13", results, analysis.analyze_elemental_balance(results), [], [],
                                    book_t=[{"lines": [], "chain": [0, 3, 1], "stop": 3, "leftover": 5,
                                             "missed": True}])
    row, = view["count_rows"]
    assert [c["title"] for c in row["cards"]] == ["C3", "C1"]          # the Significator is shown once, above
    assert row["leftover"]["title"] == "C5" and row["missed"]
    assert [c["title"] for c in view["key_cards"]] == ["C0"]


@pytest.mark.parametrize("drawn", ["9999-12-31T23:59:59", "0001-01-01T00:00+05:00",
                                   "9999-12-31T23:59:59-05:00", "1066-10-14"])
def test_share_link_with_a_draw_time_out_of_range_is_refused(seeded_client, drawn):
    r = seeded_client.get("/reading", params={"seed": "7", "spread": "3", "drawn": drawn})
    assert r.status_code == 400
    assert seeded_client.get("/reading", params={"seed": "7", "spread": "3",
                                                 "drawn": "20261029T2200Z"}).status_code == 200


def test_decan_wheel_sign_band_names_the_sign_of_its_three_decans():
    """The Fourth Operation's wheel opens at Saturn in Leo (DECAN_START), so the outer band's
    first sign is Leo and each band covers the three decans of the sign it names."""
    from ootk import visual
    positions = spreads.SPREADS["11"]["positions"]
    cards = [{"color": "#fff", "position_name": p, "label": ""} for p in positions]
    d = visual.segment_drawing("11", cards, [])
    assert len(d["labels"]) == 12 and d["labels"][0]["text"].endswith(" Leo")
    for s, label in enumerate(d["labels"]):
        sign = label["text"].split(" ", 1)[1]
        assert all(f" in {sign} (" in positions[3 * s + k] for k in range(3)), (sign, positions[3 * s])


# ---------- Garden: Learn the Opening of the Key ----------

def test_learn_the_key_walks_through_the_reading_its_link_opens(book_t_client):
    """The walk-through is the engine's own run of its reading: its piles, in order, are the
    cards the share link's Book T report draws, and each operation's status and count are shown."""
    from ootk import learn
    page = book_t_client.get(app_module.LEARN_KEY_PATH)
    assert page.status_code == 200
    steps = learn.walk_through(REFERENCE_DECK)
    assert [s["op"] for s in steps] == [1, 2, 3, 4, 5]
    data = book_t_client.get(learn.reading_link().replace("/reading?", "/reading/json?")).json()
    assert [c["title"] for c in data["cards"]] == [c["title"] for s in steps for c in s["cards"]]
    text = html.unescape(page.text)
    for s in steps:
        assert s["status"] in text
        assert " → ".join(f"{c['name']} ({c['count']})" for c in s["chain"]) in text
    # The worked reading teaches both outcomes: a pack found, and houses and signs missed.
    assert [s["missed"] for s in steps] == [False, True, True, False, False]
    assert html.escape(learn.reading_link()) in page.text and "Draw your own" in page.text
    assert "the 10th house, or else the 6th house" in text and "Operation 5: Hod" in text


def test_learn_the_key_is_one_switch(book_t_client, monkeypatch):
    for path in ("/method", "/start"):
        assert app_module.LEARN_KEY_PATH in book_t_client.get(path).text, path
    assert app_module.LEARN_KEY_PATH in book_t_client.get("/sitemap.xml").text
    monkeypatch.setattr(app_module, "GARDEN_LEARN_KEY", False)
    assert book_t_client.get(app_module.LEARN_KEY_PATH).status_code == 404


# ---------- Garden: the gentler front page ----------

def test_gentle_front_page_starts_hidden_so_the_form_works_without_javascript(client, monkeypatch):
    """The gentler first screen is drawn by wizard.js from data-gentle (the default spread); its
    own parts start hidden, so without JavaScript every field still shows, as before."""
    page = client.get("/").text
    assert f'data-gentle="{app_module.DEFAULT_SPREAD}"' in page
    assert 'id="quickLead" hidden' in page and 'id="quickMore" hidden' in page
    assert 'id="quickFull"' in page and 'id="quickHelp"' not in page
    assert 'data-step="question"' in page and 'data-step="spread"' in page      # the full steps are all there
    wizard = (Path(PROJECT_ROOT) / "static" / "js" / "wizard.js").read_text()
    assert '"gentle" in form.dataset' in wizard and "if (quick) { draw(); return; }" in wizard
    monkeypatch.setitem(app_module.templates.env.globals, "gentle_front", False)
    page = client.get("/").text
    assert "data-gentle" not in page and 'id="quickMore"' not in page
    assert client.get("/pick").text.count("quickMore") == 0                   # /pick never has it


def test_link_preview_asks_the_front_page_question(client):
    """The shared-link image and its alt text ask the front page's question, not the old long one."""
    script = (Path(PROJECT_ROOT) / "scripts" / "make_site_images.py").read_text()
    assert 'QUESTION = "What would you like to know?"' in script
    page = client.get("/").text
    assert "with the question What would you like to know? beneath her" in page
    assert 'BOOTH = "front-fortune-teller.webp"' in script        # the front page's own picture
    assert "really like to know" not in page


def test_front_page_ends_with_a_small_tree_of_life_animation(client):
    """The Tree of Life animation sits at the very foot of the front page, after the footer,
    (the owner's choice, December 2026)."""
    page = client.get("/").text
    assert page.index('class="site-footer"') < page.index('class="tree-anim"') < page.index("</body>")
    assert "site/front-animation.svg" in page and "front-animation-dark" not in page


def test_crystal_ball_glows_now_and_then_unless_motion_is_reduced(client):
    """A soft light over the crystal ball fades in and out (the owner's request, December 2026),
    and stops for visitors who ask for reduced motion."""
    page = client.get("/").text
    assert ".front-picture::after" in page and "animation: ball-glow" in page and "@keyframes ball-glow" in page
    assert "@media (prefers-reduced-motion: reduce) { .front-picture::after { animation: none; } }" in page


def test_wizard_counts_its_steps_without_sending_the_question(client):
    """The front page's form sends Umami one fixed event per step (for funnels), only where the
    counter loaded, and never the question, seed, significator or cards; /method says so."""
    wizard = (Path(PROJECT_ROOT) / "static" / "js" / "wizard.js").read_text()
    assert '!window.umami || typeof window.umami.track !== "function"' in wizard
    for name in ("more-choices", '"wizard-" + step.dataset.step', "wizard-needs-significator", '"draw"'):
        assert name in wizard, name
    sent = [line for line in wizard.splitlines() if "countStep(" in line or line.strip().startswith("question:")]
    assert not any("seedInput" in line or "significatorInput" in line for line in sent)
    assert 'question: el("topicInput").value.trim() ? "yes" : "no"' in wizard
    assert "never the question itself" in (Path(PROJECT_ROOT) / "templates" / "method.html").read_text()


def test_the_fortune_tellers_glass_is_only_a_show(client):
    """The owner's choice (January 2027): pressing the glass plays the three cards and stays on
    the page. It is a plain button, not a Draw button, so it never starts a reading."""
    page = client.get("/").text
    picture = page[page.index('<figure class="front-picture">'):page.index("</figure>")]
    assert '<button type="button" class="machine-glass" id="machineGlass" aria-label="Watch the fortune teller deal three cards">' in picture
    assert 'type="submit"' not in picture and 'form="readingForm"' not in picture
    assert "summoning" not in page
    # the slot's card still slides out at the end of the show, with the owner's card back
    assert '<span class="machine-slot" aria-hidden="true"><span class="machine-card"></span></span>' in picture
    assert ".front-picture.dealt .machine-card { animation: card-out" in page
    # the card hangs below the picture, so the table alone is clipped to the picture and the
    # question box starts lower on the cabinet to leave the card clear
    assert "@keyframes card-out { to { transform: translateY(-12%); } }" in page
    assert '<div class="machine-clip">' in picture and ".front-picture { overflow: hidden" not in page
    assert "box-sizing: border-box; padding: 3.4% 0 3%;" in page and ".front-cabinet { padding: 3.4% 0 4%;" in page
    assert "front-fortune-teller-card-back.webp" in page
    assert (Path(PROJECT_ROOT) / "static" / "site" / "front-fortune-teller-card-back.webp").is_file()
    wizard = (Path(PROJECT_ROOT) / "static" / "js" / "wizard.js").read_text()
    start = wizard.index('if (glass && table) glass.addEventListener("click"')
    glass = wizard[start:wizard.index("    render();", start)]
    assert "playTable(picture)" in glass and 'countStep("machine", undefined, true)' in glass
    assert "requestSubmit" not in glass and "submit" not in glass
    # the toss is low, so a card in flight stays under her raised hand and never crosses it
    assert "c.vy = -300;" in wizard and "c.wTilt = -70;" in wizard and "1000 * (1 - pull)" in wizard
    assert 'picture.classList.add("dealt")' in glass and ".front-picture.dealt::after { animation: ball-flare" in page
    # reduced motion: the cards are laid in their places without the flight
    assert 'const still = matchMedia("(prefers-reduced-motion: reduce)").matches;' in wizard


def test_pressing_the_glass_deals_three_show_cards_onto_the_table(client, monkeypatch):
    """Pressing the glass, three cards leave the deck on her table and land face up (the owner's
    idea, January 2027). The faces are picked in the browser from the deck, fresh each time, and her
    two hands are laid back on top so the cards pass behind her fingers."""
    import json
    from html import unescape
    # titles that slug back to the 78 picture files, plus one card with no picture (left out)
    pictures = sorted((Path(PROJECT_ROOT) / "static" / "cards" / "small").glob("*.webp"))
    deck = [{"title": p.stem.replace("-", " ")} for p in pictures] + [{"title": "No Such Card"}]
    monkeypatch.setattr(app_module, "reference_deck", lambda: deck)
    page = client.get("/").text
    picture = page[page.index('<figure class="front-picture">'):page.index("</figure>")]
    table = picture[picture.index('<div class="machine-table" id="machineTable" aria-hidden="true"'):]
    faces = json.loads(unescape(table.split("data-faces='")[1].split("'")[0]))
    # every picture but Fortune, the Wheel of Fortune, which is already painted on her table
    assert len(faces) == len(set(faces)) == 77 and all("/cards/small/" in f for f in faces)
    assert not any("fortune" in f for f in faces) and any("xix---the-sun" in f for f in faces)
    for hand in ("front-fortune-teller-hand-raised.webp", "front-fortune-teller-hand-resting.webp"):
        assert hand in table and (Path(PROJECT_ROOT) / "static" / "site" / hand).is_file()
    wizard = (Path(PROJECT_ROOT) / "static" / "js" / "wizard.js").read_text()
    assert "Math.random() * faces.length" in wizard and "if (!picked.includes(face)) picked.push(face);" in wizard
    assert "if (faces.length < TABLE_PLACES.length) return false;" in wizard
