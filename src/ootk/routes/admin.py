"""The owner's /admin pages: sign-in, saved readings and contact messages. How the sign-in
cookie works is described in ootk.web, which holds the cookie, its lifetime, the sign-in limiter
and the sign-out time (the tests replace them)."""
import os
import secrets
import time

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from ootk import stats, web

router = APIRouter()

SESSIONS_PER_PAGE = 100
MESSAGES_PER_PAGE = 50
MESSAGE_ACTIONS = {"read", "unread", "delete"}
STATS_WEEKS = 8                  # weeks in the digest
CHANCE_DAYS = 90                 # days of readings in the against-chance table
# Visits are counted by Umami, which has its own dashboard; this page links to it.
UMAMI_DASHBOARD = "https://cloud.umami.is/"


def admin_password() -> str:
    password = os.getenv("ADMIN_PASSWORD", "")
    if not password:
        raise HTTPException(status_code=404, detail="There is no page at this address.")
    return password


def is_admin(request: Request) -> bool:
    password = admin_password()          # no ADMIN_PASSWORD: every /admin page is a 404
    issued, _, signature = request.cookies.get(web.ADMIN_COOKIE, "").partition(".")
    if not issued.isdigit() or len(issued) > 12:
        return False                     # missing, malformed, or the old never-expiring kind
    issued = int(issued)
    if not secrets.compare_digest(signature.encode(), web.admin_signature(password, issued).encode()):
        return False
    now = time.time()
    return web.admin_signed_out_at < issued <= now + 60 and now - issued < web.ADMIN_MAX_AGE


def admin_page(request: Request, status: int = 200, **context):
    response = web.guide_page(request, "admin.html", **context)
    response.status_code = status
    return response


@router.get("/admin", response_class=HTMLResponse)
def admin_home(request: Request):
    """Sign-in form, or once signed in on to the messages when any are unread, else the saved
    readings."""
    if not is_admin(request):
        return admin_page(request, signed_in=False)
    with web.get_db_connection() as conn:
        unread = web.unread_contact_messages(conn)
    return RedirectResponse("/admin/messages" if unread else "/admin/sessions", status_code=303)


@router.get("/admin/sessions", response_class=HTMLResponse)
def admin_sessions(request: Request, page: int = 1):
    """Every saved reading, newest first: date, question, spread and report link. Questions are
    querent data, so this stays behind the admin password with the rest of /admin."""
    if not is_admin(request):
        return admin_page(request, signed_in=False)
    page = max(page, 1)
    with web.get_db_connection() as conn:
        rows, total = web.list_sessions(conn, SESSIONS_PER_PAGE, (page - 1) * SESSIONS_PER_PAGE)
    pages = max(1, -(-total // SESSIONS_PER_PAGE))
    return admin_page(request, signed_in=True, view="sessions", sessions=rows, total=total,
                      page=page, pages=pages)


@router.get("/admin/messages", response_class=HTMLResponse)
def admin_messages(request: Request, page: int = 1):
    """Messages from the contact form, newest first, with read, unread and delete buttons."""
    if not is_admin(request):
        return admin_page(request, signed_in=False)
    page = max(page, 1)
    with web.get_db_connection() as conn:
        rows, total = web.list_contact_messages(conn, MESSAGES_PER_PAGE, (page - 1) * MESSAGES_PER_PAGE)
        unread = web.unread_contact_messages(conn)
    pages = max(1, -(-total // MESSAGES_PER_PAGE))
    return admin_page(request, signed_in=True, view="messages", messages=rows, total=total,
                      unread=unread, page=page, pages=pages)


@router.get("/admin/stats", response_class=HTMLResponse)
def admin_stats(request: Request):
    """Counts only: the weekly digest, whether the cards drawn come up as often as a fair shuffle
    says they should, and the site's health since its last restart."""
    if not is_admin(request):
        return admin_page(request, signed_in=False)
    with web.get_db_connection() as conn:
        weeks = web.weekly_usage(conn, STATS_WEEKS)
        recent = web.recent_spreads(conn, 7)
        readings = web.drawn_readings(conn, CHANCE_DAYS, web.BOOK_T_KEY)
    deck = web.reference_deck()
    chance = stats.against_chance(readings, [c["title"] for c in deck])
    problems = sorted(web.health["problems"].items(), key=lambda kv: (-kv[1], kv[0]))
    return admin_page(request, signed_in=True, view="stats", weeks=weeks, recent=recent,
                      chance=chance, chance_days=CHANCE_DAYS, unusual_p=stats.UNUSUAL_P,
                      problems=problems, up_since=time.strftime("%-d %b %Y, %H:%M UTC",
                                                                time.gmtime(web.health["since"])),
                      deck_problems=stats.deck_problems(deck, web.reference_rows()),
                      umami=UMAMI_DASHBOARD if web.visit_counter_id() else None)


@router.post("/admin/messages/{message_id}")
def admin_message(request: Request, message_id: int, action: str = Form(""), page: int = Form(1)):
    if not is_admin(request):
        raise HTTPException(status_code=403, detail="Sign in at /admin first.")
    if action not in MESSAGE_ACTIONS:
        raise HTTPException(status_code=400, detail="Unknown action.")
    with web.get_db_connection() as conn:
        if action == "delete":
            web.delete_contact_message(conn, message_id)
        else:
            web.set_contact_message_read(conn, message_id, action == "read")
    back = "/admin/messages" + (f"?page={page}" if page > 1 else "")
    return RedirectResponse(back, status_code=303)


@router.post("/admin/login")
def admin_login(request: Request, password: str = Form("")):
    expected = admin_password()
    visitor = web.visitor_address(request)
    wait = web.admin_logins.retry_after(visitor)
    if wait:
        return web.locked_out(wait)
    if not secrets.compare_digest(password.encode(), expected.encode()):
        wait = web.admin_logins.failed(visitor)
        if wait:
            web.log.warning("admin lockout started for one visitor")
            return web.locked_out(wait)
        return admin_page(request, status=401, signed_in=False, error="That password isn't right.")
    web.admin_logins.succeeded(visitor)
    response = RedirectResponse("/admin", status_code=303)
    issued = max(int(time.time()), web.admin_signed_out_at + 1)   # never land on a signed-out second
    response.set_cookie(web.ADMIN_COOKIE, web.admin_token(expected, issued), max_age=web.ADMIN_MAX_AGE,
                        httponly=True, samesite="strict", secure=request.url.scheme == "https",
                        path="/admin")
    return response


@router.post("/admin/logout")
def admin_logout(request: Request):
    admin_password()
    if is_admin(request):                # only a signed-in browser can sign everyone out
        web.admin_signed_out_at = int(time.time())
    response = RedirectResponse("/admin", status_code=303)
    response.delete_cookie(web.ADMIN_COOKIE, path="/admin")
    return response
