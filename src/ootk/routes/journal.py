"""The private reading journal: opened by a secret link and kept in this browser by a cookie,
it holds a person's readings in threads, with their AI's answers, notes, outcomes and dates.
ootk.web holds the cookie (its name, how it is read, set and renewed), the journal a request
belongs to (current_journal) and the per-address limit on new journals; the tests replace them.
What a journal stores, and how, is ootk.journal."""
from datetime import date
from urllib.parse import urlsplit

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from ootk import journal, web

router = APIRouter()

# New journals across the whole site: at most this many an hour (one address: web.journal_starters).
JOURNALS_PER_HOUR = 100


def journal_off():
    if not journal.enabled():
        raise HTTPException(status_code=404, detail="There is no page at this address.")


def same_site_form(request: Request):
    origin = request.headers.get("origin")
    if origin and origin != "null" and urlsplit(origin).netloc != request.url.netloc:
        raise HTTPException(status_code=403, detail="This form can only be sent from this site.")


def journal_page(request: Request, name: str, status: int = 200, **context):
    response = web.guide_page(request, name, ai_names=journal.AI_NAMES, spread_label=web.spread_label,
                              card_image_url=web.card_image_url, short_card_name=web.short_card_name,
                              **context)
    response.status_code = status
    return response


def journal_text(value: str, limit: int, what: str) -> str:
    """A form field's text, trimmed; 400 when too long or holding a NUL."""
    value = (value or "").strip().replace("\r\n", "\n")
    if "\x00" in value:
        raise HTTPException(status_code=400, detail=f"The {what} contains a character that can't be saved.")
    if len(value) > limit:
        raise HTTPException(status_code=400, detail=f"Please keep the {what} to {limit:,} characters "
                                                    f"(this one has {len(value):,}).")
    return value


def journal_or_start(request: Request):
    return RedirectResponse("/journal", status_code=303)


def entry_thread(conn, journal_id, thread: str, new_thread: str):
    """The thread_id a form picked: "" for none, an existing thread's id, or "new" with a name."""
    if thread == "new":
        name = journal_text(new_thread, journal.NAME_MAX, "thread name")
        if not name:
            raise HTTPException(status_code=400, detail="Please give the new thread a name.")
        if journal.count_threads(conn, journal_id) >= journal.THREADS_MAX:
            raise HTTPException(status_code=400, detail=f"A journal can hold {journal.THREADS_MAX} threads.")
        return journal.create_thread(conn, journal_id, name)
    if not thread:
        return None
    if not thread.isdigit() or not journal.get_thread(conn, journal_id, int(thread)):
        raise HTTPException(status_code=404, detail="There is no such thread in this journal.")
    return int(thread)


def file_reading(conn, journal_id, link, thread="", new_thread=""):
    """Adds the saved reading at /report/<link> to the journal; returns the entry_id."""
    found = web.load_report_by_link(conn, link) if web.REPORT_LINK.fullmatch(link or "") else None
    if not found:
        raise HTTPException(status_code=404, detail=web.NO_SUCH_REPORT)
    session_id = found[0]
    if (not journal.entry_for_session(conn, journal_id, session_id)
            and journal.count_entries(conn, journal_id) >= journal.ENTRIES_MAX):
        raise HTTPException(status_code=400, detail=f"A journal can hold {journal.ENTRIES_MAX:,} readings.")
    return journal.add_entry(conn, journal_id, session_id, entry_thread(conn, journal_id, thread, new_thread))


@router.get("/journal", response_class=HTMLResponse)
def journal_home(request: Request):
    """The journal's threads and the readings in no thread; without a journal, how to start one."""
    journal_off()
    key = web.journal_cookie_key(request)
    with web.get_db_connection() as conn:
        journal_id = journal.open_journal(conn, key) if key else None
        if not journal_id:
            response = journal_page(request, "journal.html", intro=True,
                                    deleted="deleted" in request.query_params)
            if key:
                response.delete_cookie(web.JOURNAL_COOKIE, path="/")
            return response
        threads = journal.list_threads(conn, journal_id)
        unfiled = journal.list_entries(conn, journal_id, unfiled=True)
    return journal_page(request, "journal.html", threads=threads, unfiled=unfiled,
                        journal_link=f"{web.site_url(request)}/journal/k/{key}",
                        new="new" in request.query_params)


@router.post("/journal/start")
def journal_start(request: Request, link: str = Form("")):
    """Starts a journal, remembers it in this browser and, from a report, files that reading."""
    journal_off()
    same_site_form(request)
    visitor = web.visitor_address(request)
    if web.journal_starters.retry_after(visitor):
        raise HTTPException(status_code=429, detail="Several journals were started from here recently. "
                                                    "Please try again in an hour.")
    key = journal.new_key()
    with web.get_db_connection() as conn:
        if journal.journals_started_since(conn, 60) >= JOURNALS_PER_HOUR:
            web.log.warning("journal start refused: %d started in the last hour", JOURNALS_PER_HOUR)
            raise HTTPException(status_code=429, detail="A lot of journals were started in the last hour. "
                                                        "Please try again later.")
        journal_id = journal.create_journal(conn, key)
        target = "/journal?new=1"
        if link:
            entry_id = file_reading(conn, journal_id, link)
            target = f"/journal/entry/{entry_id}?new=1"
    web.journal_starters.failed(visitor)
    web.log.info("journal started")
    return web.set_journal_cookie(RedirectResponse(target, status_code=303), request, key)


@router.get("/journal/k/{key}")
def journal_open_link(request: Request, key: str):
    """The secret journal link: opens the journal in this browser."""
    journal_off()
    if not web.JOURNAL_KEY_RE.fullmatch(key):
        raise HTTPException(status_code=404, detail="There is no journal at this address.")
    with web.get_db_connection() as conn:
        if not journal.open_journal(conn, key):
            raise HTTPException(status_code=404, detail="There is no journal at this address. It may "
                                                        "have been deleted.")
    return web.set_journal_cookie(RedirectResponse("/journal", status_code=303), request, key)


@router.post("/journal/leave")
def journal_leave(request: Request):
    """Forgets the journal in this browser; the journal itself stays and its link still opens it."""
    journal_off()
    same_site_form(request)
    response = RedirectResponse("/journal", status_code=303)
    response.delete_cookie(web.JOURNAL_COOKIE, path="/")
    return response


@router.post("/journal/delete")
def journal_delete(request: Request):
    """Deletes the whole journal: its threads, entries, answers, notes and outcomes."""
    journal_off()
    same_site_form(request)
    with web.get_db_connection() as conn:
        journal_id = web.current_journal(conn, request)
        if journal_id:
            journal.delete_journal(conn, journal_id)
            web.log.info("journal deleted")
    response = RedirectResponse("/journal?deleted=1", status_code=303)
    response.delete_cookie(web.JOURNAL_COOKIE, path="/")
    return response


@router.post("/journal/add")
def journal_add(request: Request, link: str = Form(""), thread: str = Form(""), new_thread: str = Form("")):
    """Files a saved reading (from its report page) in the journal."""
    journal_off()
    same_site_form(request)
    with web.get_db_connection() as conn:
        journal_id = web.current_journal(conn, request)
        if not journal_id:
            return journal_or_start(request)
        if thread == "new":
            # The name comes prefilled from the reading's question: a long question is cut to
            # fit, and a reading with no question (or a cleared name) goes in no question yet.
            new_thread = (new_thread or "").strip()[:journal.NAME_MAX].strip()
            thread = "new" if new_thread else ""
        entry_id = file_reading(conn, journal_id, link, thread, new_thread)
    return RedirectResponse(f"/journal/entry/{entry_id}", status_code=303)


@router.post("/journal/thread")
def journal_new_thread(request: Request, name: str = Form("")):
    journal_off()
    same_site_form(request)
    with web.get_db_connection() as conn:
        journal_id = web.current_journal(conn, request)
        if not journal_id:
            return journal_or_start(request)
        thread_id = entry_thread(conn, journal_id, "new", name)
    return RedirectResponse(f"/journal/thread/{thread_id}", status_code=303)


@router.get("/journal/thread/{thread_id}", response_class=HTMLResponse)
def journal_thread(request: Request, thread_id: int):
    """One thread's timeline: its readings, newest first, with their answers and outcomes."""
    journal_off()
    with web.get_db_connection() as conn:
        journal_id = web.current_journal(conn, request)
        if not journal_id:
            return journal_or_start(request)
        thread = journal.get_thread(conn, journal_id, thread_id)
        if not thread:
            raise HTTPException(status_code=404, detail="There is no such thread in this journal.")
        entries = journal.list_entries(conn, journal_id, thread_id=thread_id)
    return journal_page(request, "journal_thread.html", thread=thread, entries=entries)


@router.post("/journal/thread/{thread_id}")
def journal_thread_change(request: Request, thread_id: int, name: str = Form(""), action: str = Form("rename")):
    """Renames a thread, or (action=delete) deletes it with its entries."""
    journal_off()
    same_site_form(request)
    with web.get_db_connection() as conn:
        journal_id = web.current_journal(conn, request)
        if not journal_id:
            return journal_or_start(request)
        if action == "delete":
            journal.delete_thread(conn, journal_id, thread_id)
            return RedirectResponse("/journal", status_code=303)
        name = journal_text(name, journal.NAME_MAX, "thread name")
        if not name or not journal.rename_thread(conn, journal_id, thread_id, name):
            raise HTTPException(status_code=400, detail="Please give the thread a name.")
    return RedirectResponse(f"/journal/thread/{thread_id}", status_code=303)


def form_windows(labels, starts, ends, keep, drawn):
    """The entry form's timing windows that are ticked and have a start date, as (label, starts,
    ends); a missing end is the start day, and dates given the wrong way round are swapped.
    400 for a date more than journal.WINDOW_YEARS from `drawn`, the day the cards were drawn."""
    windows = []
    kept = {k for k in keep if k.isdigit()}
    for i, (label, s, e) in enumerate(zip(labels, starts, ends)):
        if str(i) not in kept or not s:
            continue
        try:
            first = date.fromisoformat(s)
            last = date.fromisoformat(e) if e else first
        except ValueError:
            raise HTTPException(status_code=400, detail="A date on the timeline isn't a real date.") from None
        if not journal.window_near(first, last, drawn):
            raise HTTPException(status_code=400, detail=f"A date on the timeline is more than "
                                                        f"{journal.WINDOW_YEARS} years from the reading. "
                                                        f"Check the year.")
        label = journal_text(label, journal.WINDOW_LABEL_MAX, "date's name") or "Window"
        windows.append((label, min(first, last), max(first, last)))
    return windows[:journal.WINDOWS_MAX]


@router.get("/journal/timeline", response_class=HTMLResponse)
def journal_timeline(request: Request):
    """Every question's readings and dates on one timeline, under the zodiac and the months."""
    journal_off()
    with web.get_db_connection() as conn:
        journal_id = web.current_journal(conn, request)
        if not journal_id:
            return journal_or_start(request)
        threads = journal.list_threads(conn, journal_id)
        entries = journal.list_entries(conn, journal_id)
        windows = journal.list_windows(conn, journal_id)
    timeline = journal.build_timeline(threads, entries, windows, journal.local_today(entries), web.spread_label)
    return journal_page(request, "journal_timeline.html", timeline=timeline, empty=not entries)


def book_t_timing_row(entry):
    """[(label, starts, ends)] for a Book T entry: the window of the card Book T times the
    matter by, with the very dates its prompt's Timeline rule gave the AI (report.book_t_timing),
    for Find dates to offer first and ticked. [] for other spreads, or a reading that can't be
    redrawn any more."""
    if entry["spread_key"] != web.BOOK_T_KEY or not entry["link"]:
        return []
    try:
        timing = web.saved_reading_parts(entry["link"])[2].get("timing")
    except HTTPException:
        return []
    if not timing:
        return []
    label = f"Book T timing: {timing['title'].partition(' - ')[0]}"[:journal.WINDOW_LABEL_MAX]
    return [(label, date.fromisoformat(timing["start"]), date.fromisoformat(timing["end"]))]


@router.get("/journal/entry/{entry_id}", response_class=HTMLResponse)
def journal_entry(request: Request, entry_id: int):
    """One reading in the journal: its cards, the AI's answer, notes and what happened."""
    journal_off()
    with web.get_db_connection() as conn:
        journal_id = web.current_journal(conn, request)
        if not journal_id:
            return journal_or_start(request)
        entry = journal.get_entry(conn, journal_id, entry_id)
        if not entry:
            raise HTTPException(status_code=404, detail="There is no such entry in this journal.")
        threads = journal.list_threads(conn, journal_id)
        saved = journal.list_windows(conn, journal_id, entry_id)
    windows = [dict(w, keep=True) for w in saved]
    # An entry with a saved answer has had its dates offered already: the Save that first
    # brought the answer (windows_shown=0) put the answer's dates on the timeline, and Find
    # dates showed them for ticking. So no saved dates here means the visitor saved it with
    # none (unticked them all, or there were none), and it stays that way, through later
    # Saves too; Find dates offers them again on request.
    dates_offered = bool(windows) or bool(entry["answer"])
    found = None
    if "find" in request.query_params:
        # The "Find dates" button: dates in the answer (ticked), the Book T timing card's window
        # (ticked, when the answer doesn't already give those days) and the drawn small cards'
        # decan dates (unticked), added under the saved ones for checking before Save.
        have = {(w["starts"], w["ends"]) for w in windows}
        timing = book_t_timing_row(entry)
        found = {"answer": 0, "timing": 0, "cards": 0,
                 "book_t": timing and {"label": timing[0][0], "starts": timing[0][1], "ends": timing[0][2]}}
        for source, keep, rows in (
                ("answer", True, journal.find_windows(entry["answer"], entry["drawn_at"].date()) if entry["answer"] else []),
                ("timing", True, timing),
                ("cards", False, journal.card_windows(entry["card_titles"], entry["drawn_at"]))):
            for label, starts, ends in rows:
                if (starts, ends) not in have:
                    have.add((starts, ends))
                    windows.append({"label": label, "starts": starts, "ends": ends, "keep": keep, "found": True})
                    found[source] += 1
    shown = dates_offered or bool(windows)
    windows += [{"label": "", "starts": None, "ends": None, "keep": True}] * 2
    return journal_page(request, "journal_entry.html", entry=entry, threads=threads, windows=windows,
                        windows_shown=shown, found=found,
                        thread=next((t for t in threads if t["thread_id"] == entry["thread_id"]), None),
                        new="new" in request.query_params, saved="saved" in request.query_params,
                        journal_link=(f"{web.site_url(request)}/journal/k/{web.journal_cookie_key(request)}"
                                      if "new" in request.query_params else None),
                        limits={"answer": journal.ANSWER_MAX, "note": journal.NOTE_MAX, "name": journal.NAME_MAX})


@router.post("/journal/entry/{entry_id}")
def journal_entry_save(request: Request, entry_id: int, answer: str = Form(""), answer_ai: str = Form(""),
                       notes: str = Form(""), outcome: str = Form(""), thread: str = Form(""),
                       new_thread: str = Form(""), action: str = Form("save"),
                       w_label: list[str] = Form([]), w_starts: list[str] = Form([]), w_ends: list[str] = Form([]),
                       w_keep: list[str] = Form([]), windows_shown: str = Form("1")):
    """Saves an entry's answer, notes, outcome and thread, or (action=delete) removes the entry.
    Deleting an entry leaves the reading itself on the site, as before it was filed."""
    journal_off()
    same_site_form(request)
    with web.get_db_connection() as conn:
        journal_id = web.current_journal(conn, request)
        if not journal_id:
            return journal_or_start(request)
        if action == "delete":
            entry = journal.get_entry(conn, journal_id, entry_id)
            journal.delete_entry(conn, journal_id, entry_id)
            back = f"/journal/thread/{entry['thread_id']}" if entry and entry["thread_id"] else "/journal"
            return RedirectResponse(back, status_code=303)
        answer = journal_text(answer, journal.ANSWER_MAX, "answer")
        notes = journal_text(notes, journal.NOTE_MAX, "notes")
        outcome = journal_text(outcome, journal.NOTE_MAX, "outcome")
        answer_ai = answer_ai if answer_ai in journal.AI_NAMES else ""
        entry = journal.get_entry(conn, journal_id, entry_id)
        if not entry:
            raise HTTPException(status_code=404, detail="There is no such entry in this journal.")
        windows = form_windows(w_label, w_starts, w_ends, w_keep, entry["drawn_at"].date())
        thread_id = entry_thread(conn, journal_id, thread, new_thread)
        if not journal.update_entry(conn, journal_id, entry_id, answer, answer_ai, notes, outcome, thread_id):
            raise HTTPException(status_code=404, detail="There is no such entry in this journal.")
        if action == "find":
            # Save what was typed, then show the dates found for checking (nothing added yet).
            journal.replace_windows(conn, journal_id, entry_id, windows)
            # A query-only URL stays on this same entry page and carries nothing from the request.
            return RedirectResponse("?find=1#windowsTitle", status_code=303)
        if windows_shown == "0" and not windows and answer:
            # First answer pasted: the dates it names go on the timeline, shown for checking next.
            windows = journal.find_windows(answer, entry["drawn_at"].date())
        journal.replace_windows(conn, journal_id, entry_id, windows)
    return RedirectResponse(f"/journal/entry/{entry_id}?saved=1", status_code=303)


@router.get("/journal/export.md")
def journal_export(request: Request):
    """The whole journal as one Markdown file."""
    journal_off()
    with web.get_db_connection() as conn:
        journal_id = web.current_journal(conn, request)
        if not journal_id:
            return journal_or_start(request)
        text = journal.export_markdown(journal.list_threads(conn, journal_id),
                                       journal.list_entries(conn, journal_id), web.spread_label)
    return Response(text, media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="my_reading_journal.md"'})
