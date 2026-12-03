"""The contact form: a private message to the site owner, saved for /admin/messages, with a push
alert when one is set up. The send limit, the unread cap, the email check and the alert itself
are in ootk.web, which the tests replace."""
import os
import time

from fastapi import APIRouter, BackgroundTasks, Form, Request
from fastapi.responses import HTMLResponse

from ootk import web

router = APIRouter()

CONTACT_MAX = 2000
CONTACT_NAME_MAX = 60
CONTACT_REPLY_MAX = 200
# The form carries the time it was opened. Anything sent sooner than this, or without that time,
# came from a bot: nobody reads the form and writes a message that fast.
CONTACT_MIN_SECONDS = 3


def sent_too_fast(opened: str) -> bool:
    """Whether a form came back sooner than a person could fill it in, or without the time it
    was opened (a bot posting straight to the form's address)."""
    try:
        seconds = time.time() - int(opened)
    except ValueError:
        return True
    return not CONTACT_MIN_SECONDS <= seconds


def contact_alert_topic() -> str:
    """The ntfy topic for new-message alerts: CONTACT_ALERT_NTFY_TOPIC, else the busy-server
    alert's topic, so a phone already set up for that gets these too. Empty means no alerts."""
    return ((os.getenv("CONTACT_ALERT_NTFY_TOPIC") or "").strip()
            or (os.getenv("BUSY_ALERT_NTFY_TOPIC") or "").strip())


def contact_page(request: Request, status: int = 200, **context):
    response = web.guide_page(request, "contact.html", max_body=CONTACT_MAX, max_name=CONTACT_NAME_MAX,
                              max_reply=CONTACT_REPLY_MAX, opened=int(time.time()),
                              discussions_url=web.DISCUSSIONS_URL, **context)
    response.status_code = status
    return response


@router.get("/contact", response_class=HTMLResponse)
def contact_form(request: Request):
    return contact_page(request)


@router.post("/contact", response_class=HTMLResponse)
def send_contact(request: Request, background: BackgroundTasks, body: str = Form(""),
                 name: str = Form(""), reply_to: str = Form(""), website: str = Form(""),
                 opened: str = Form("")):
    """Saves a message for the site owner and, when an ntfy topic is set, pushes an alert after
    the page has been sent. `website` is a field people never see; bots that fill it in are
    ignored, and so are forms sent within seconds of opening (`opened`). Either way the bot is
    thanked, so it can't tell it was caught."""
    body, name, reply_to = body.strip(), " ".join(name.split()), reply_to.strip()
    if website or sent_too_fast(opened):
        return contact_page(request, sent=True)
    given = {"given_body": body, "given_name": name, "given_reply": reply_to}
    error = None
    if not body:
        error = "Please write a message before sending."
    elif "\x00" in body + name + reply_to:
        error = "The text contains a character that can't be saved. Please retype it."
    elif len(body) > CONTACT_MAX:
        error = f"Please keep the message to {CONTACT_MAX} characters (this one has {len(body)})."
    elif len(name) > CONTACT_NAME_MAX:
        error = f"Please keep the name to {CONTACT_NAME_MAX} characters."
    elif len(reply_to) > CONTACT_REPLY_MAX or (reply_to and not web.looks_like_email(reply_to)):
        error = "That reply address doesn't look like an email address. Check it, or leave it empty."
    if error:
        return contact_page(request, status=400, error=error, **given)
    visitor = web.visitor_address(request)
    if web.contact_senders.retry_after(visitor):
        return contact_page(request, status=429, error="Several messages have come from here "
                            "recently. Please try again in an hour.", **given)
    with web.get_db_connection() as conn:
        if web.unread_contact_messages(conn, web.CONTACT_UNREAD_DAYS) >= web.CONTACT_UNREAD_MAX:
            web.log.warning("contact message refused: %d unread from the last week", web.CONTACT_UNREAD_MAX)
            return contact_page(request, status=429, error="A lot of messages are waiting to be "
                                "read, so new ones are paused for now. Please try again in a few days.",
                                **given)
        web.save_contact_message(conn, name, reply_to, body)
    web.contact_senders.failed(visitor)
    web.log.info("contact message received")
    topic = contact_alert_topic()
    if web.busy.alerts_configured(topic):
        background.add_task(web.send_contact_alert, topic, f"{web.site_url(request)}/admin/messages")
    return contact_page(request, sent=True)
