"""Readings and their reports: drawing one from the form (POST /generate_report), a share link
that redraws a seeded reading (/reading, and its JSON), and a saved reading's own report
(/report/<link>, and its JSON). What a reading is made of (the draw, the card tables, running
the analyses, opening a saved reading) is in ootk.web, shared with the journal and replaced by
the tests; this module turns it into pages, links and downloads."""
import json
import secrets

import psycopg
from fastapi import APIRouter, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from ootk import book_t, web

router = APIRouter()


@router.post("/generate_report", response_class=HTMLResponse)
def generate_report(
    request: Request,
    spread_key: str = Form(...),
    topic: str = Form(""),
    significator: str = Form(""),
    selected_cards: str = Form(""),
    draw_mode: str = Form("manual"),
    seed: str = Form(""),
    tz: str = Form(""),
    bt_pack: str = Form("1"),
    bt_house: str = Form("10"),
    bt_house2: str = Form(""),
    bt_sign: str = Form("10"),
    bt_sign2: str = Form(""),
    bt_sephira: str = Form("8"),
):
    """Builds the spread, executes geometric/vector analysis, and renders the synthesis report.

    draw_mode 'seed' draws the cards from `seed` exactly as `ootk --seed` does (a blank seed
    gets a fresh one); 'manual' uses the comma-separated `selected_cards`. The bt_* fields are
    where spread 13 (Book T) expects the significator, counted from 1 (book_t.EXPECT_HELP).
    Every part of the prompt is in it; the site no longer switches parts off (December 2026).
    """
    topic = topic.strip()
    significator = significator.strip()
    spread_key = spread_key.strip()
    draw_mode = draw_mode.strip()
    seed = seed.strip()

    # --- Domain Input Validation ---
    web.check_lengths(spread_key=spread_key, significator=significator,
                  draw_mode=draw_mode, bt_pack=bt_pack, bt_house=bt_house,
                  bt_house2=bt_house2, bt_sign=bt_sign, bt_sign2=bt_sign2, bt_sephira=bt_sephira)
    web.refuse_nul(topic=topic, seed=seed, significator=significator, selected_cards=selected_cards)
    if len(selected_cards) > web.SELECTED_CARDS_MAX:
        raise HTTPException(status_code=400, detail="The list of cards is longer than a whole deck.")
    if spread_key not in web.OFFERED_SPREADS:
        raise HTTPException(status_code=400, detail=f"Unknown spread key: {web.quoted(spread_key)}."
                            + (" That spread is no longer offered; the Full Opening of the Key (12) "
                               "deals all four operations." if web.is_spread(spread_key) else ""))
    if draw_mode not in web.VALID_DRAW_MODES:
        raise HTTPException(status_code=400, detail=f"Unknown draw mode: {web.quoted(draw_mode)}.")
    if len(seed) > web.SHARED_SEED_MAX:
        raise HTTPException(status_code=400, detail=f"A seed can be at most {web.SHARED_SEED_MAX} characters.")
    if len(topic) > web.TOPIC_MAX:
        raise HTTPException(status_code=400, detail=f"The question can be at most {web.TOPIC_MAX} characters; "
                                                    f"this one has {len(topic)}.")

    expect = ""
    if spread_key == web.BOOK_T_KEY:
        if draw_mode != "seed":
            raise HTTPException(status_code=400, detail=f"{web.BOOK_T_SPREAD['name']} works from the order of "
                                                        f"the whole deck, so its cards are drawn from a seed.")
        expect = web.book_t_expect(bt_pack, bt_house, bt_house2, bt_sign, bt_sign2, bt_sephira)
    selected_spread = {"name": web.spread_name(spread_key)}
    positions = [] if spread_key == web.BOOK_T_KEY else web.spread_positions(spread_key)
    significator_label = significator

    deck = None
    if draw_mode == "seed":
        seed = seed or web.new_seed()
        deck = web.reference_deck()
        card_titles, significator_label = web.seeded_draw(deck, seed, spread_key, significator, expect)
    else:
        seed = ""
        card_titles = [c.strip() for c in selected_cards.split(",") if c.strip()]
        significator_label = (card_titles[0] if card_titles and web.has_significator_position(positions)
                              else "None (spread has no significator position)")
        if not card_titles:
            raise HTTPException(status_code=400, detail="No card titles were provided.")

        if len(card_titles) != len(positions):
            raise HTTPException(
                status_code=400,
                detail=f"'{selected_spread['name']}' requires {len(positions)} cards; received {len(card_titles)}."
            )

        twice = web.duplicate_in_operation(positions, card_titles)
        if twice:
            raise HTTPException(status_code=400, detail=f"{web.quoted(twice)} is drawn twice in one operation. "
                                                        f"A card can fall only once per spread or operation.")

    settings = {
        "spread_key": spread_key, "topic": topic, "significator": significator,
        "draw_mode": draw_mode,
        "seed": seed, "expect": expect,
        "selected_cards": ",".join(card_titles) if draw_mode == "manual" else "",
        # When the cards were drawn, and the visitor's own zone (from the browser) to show it in.
        "drawn_at": web.time_stamp(web.drawn_now()), "tz": tz.strip() if web.time_zone(tz.strip()) else "",
    }
    reading = web.run_reading(settings, card_titles, significator_label, deck)

    source = f"PRNG Seed: {seed}" if seed else "GUI Selection"
    # The report's address: random, so readings can't be found by counting session numbers.
    link = secrets.token_urlsafe(16)
    try:
        with web.get_db_connection() as conn:
            session_id = web.save_spread_session(
                conn,
                selected_spread["name"],
                topic,
                source,
                significator_label,
                reading["spread_results"],
                reading["dignity_matrix"],
                report_settings=dict(settings, card_titles=card_titles, significator_label=significator_label,
                                     link=link,
                                     draw_version=web.DRAW_VERSION),
            )
    except psycopg.OperationalError as e:
        # The reading is already drawn from cached cards; losing it to an outage would throw away
        # hand-picked cards. Show it with the unsaved notice instead of the 503 page.
        web.log.warning("database unreachable when saving a reading: %s", e)
        session_id = None
    linked = bool(session_id)
    if not session_id:
        web.note_problem("Reading drawn but not saved")

    if linked:
        # Post/Redirect/Get: the report gets its own link, and reloading it saves nothing.
        return RedirectResponse(f"/report/{link}", status_code=303)
    if not session_id:
        # The database refused the write (db.py printed why) or couldn't be reached. Still show
        # the reading, but say so: without a link a hand-picked reading is gone once the page is left.
        web.log.error("reading was not saved; showing the report without a link")
    return render_report(request, session_id, settings, reading, unsaved=not session_id)


# An older share link's with= named extra layers and its without= parts switched off, both
# retired: they are read only for the note that says so, up to every name once.
WITH_MAX = 120
WITHOUT_MAX = len(",".join(web.COMPONENTS))


# The extra prompt layers retired in December 2026, by the names older readings stored them
# under. A saved reading or share link that switched one on opens with today's prompt and a
# note that says so (retired_notes).
RETIRED_LAYER_NAMES = {"geomancy": "Geomantic figures", "solids": "Platonic solids",
                       "cube": "Cube of Space", "cube_counts": "Cube of Space",
                       "all_aspects": "Every wheel aspect", "statistics": "Statistics",
                       "gods": "Gods (Liber 777)", "hexagrams": "Court card hexagrams"}


# The four lenses (macro frameworks) retired in December 2026. A saved reading or share link
# that picked one by hand opens without it and a note saying so; Auto needs no note.
RETIRED_FRAMEWORK_NAMES = {"light_descent": "Divine Light Flow", "soul_formation": "Soul Formation",
                           "life_path": "Life Path", "post_mortem": "Post-Mortem Return"}


def _named(text, names):
    """The names in `names` of the keys listed in `text` (a with= or without= value), once each."""
    found = []
    for key in str(text or "").lower().replace(" ", "").split(","):
        name = names.get(key)
        if name and name not in found:
            found.append(name)
    return found


def retired_notes(settings):
    """One line for each retired option a saved or shared reading was first drawn with."""
    notes = []
    layers = _named(settings.get("with"), RETIRED_LAYER_NAMES)
    if layers:
        notes.append(f"First drawn with extra prompt layers since retired ({', '.join(layers)}). "
                     "It opens with today's prompt; the cards are the same.")
    mapping = web.RETIRED_MAPPINGS.get(str(settings.get("retired_mapping") or ""))
    if mapping:
        swap = (", where the Emperor and the Star trade letters" if mapping == "Golden Dawn"
                else ", where a Trump's letter comes from its path on the Tree, not its number")
        notes.append(f"First drawn under the {mapping} mapping, since retired. It opens under "
                     f"Thoth{swap}; the cards are the same.")
    lens = RETIRED_FRAMEWORK_NAMES.get(str(settings.get("framework") or "").strip())
    if lens:
        notes.append(f"First drawn with the {lens} lens, which was retired with the other lenses. "
                     "It opens with today's prompt, which names no lens; the cards are the same.")
    parts = _named(settings.get("without"), web.COMPONENTS)
    if parts:
        notes.append(f"First drawn with parts of the prompt switched off ({', '.join(parts)}). "
                     "The site no longer switches parts off, so it opens with every part; the cards "
                     "are the same.")
    return notes


@router.get("/reading", response_class=HTMLResponse)
def shared_reading(request: Request, seed: str = "", spread: str = "",
                   system: str = "", framework: str = "auto", significator: str = "",
                   drawn: str = "", expect: str = "", without: str = "",
                   with_: str = Query("", alias="with")):
    """A seeded reading rebuilt from its link, e.g. /reading?seed=918851&spread=12.

    The same seed and settings always draw the same cards, so the link alone is the reading.
    Nothing is saved, and no saved reading can be reached this way: those keep their random
    /report/<link> addresses.
    """
    settings, reading = shared_reading_parts(seed, spread, system, framework, significator, drawn, expect,
                                             without, with_)
    return render_report(request, None, settings, reading, shared=True,
                         json_url="/reading/json?" + request.url.query)


@router.get("/reading/json")
def shared_reading_json(seed: str = "", spread: str = "", system: str = "",
                        framework: str = "auto", significator: str = "", drawn: str = "", expect: str = "",
                        without: str = "", with_: str = Query("", alias="with")):
    """The report's JSON download for a shared reading: the same link, drawn again."""
    settings, reading = shared_reading_parts(seed, spread, system, framework, significator, drawn, expect,
                                             without, with_)
    return reading_json_response(settings, reading)


def shared_reading_parts(seed, spread, system, framework, significator, drawn="", expect="", without="",
                         with_=""):
    """The settings and run_reading() result for a shared link's parameters."""
    seed, spread, framework, significator = seed.strip(), spread.strip(), framework.strip(), significator.strip()
    drawn, expect = drawn.strip(), expect.strip()
    system = system.strip().lower()
    retired_mapping = system if system in web.RETIRED_MAPPINGS else ""     # thoth or unknown: no note
    web.check_lengths(spread=spread, system=system, framework=framework, significator=significator,
                  drawn=drawn, expect=expect)
    if not seed:
        raise HTTPException(status_code=400, detail="This link has no seed, so there are no cards to draw.")
    if len(seed) > web.SHARED_SEED_MAX:
        raise HTTPException(status_code=400, detail=f"A seed can be at most {web.SHARED_SEED_MAX} characters.")
    if not web.is_spread(spread):
        raise HTTPException(status_code=400, detail=f"Unknown spread: {web.quoted(spread)}. Use a number from 1 to {web.BOOK_T_KEY}.")
    if spread == web.BOOK_T_KEY:
        if not expect:
            raise HTTPException(status_code=400, detail="This Book T link has no expect=, so it is not "
                                                        "known where the significator was expected.")
        try:
            expect = book_t.expect_from_parsed(book_t.parse_expect(expect))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
    else:
        expect = ""
    settings = {
        "spread_key": spread, "topic": "", "significator": significator,
        "draw_mode": "seed", "seed": seed, "selected_cards": "",
        "drawn_at": web.time_stamp(web.parse_drawn_at(drawn)) if drawn else "", "expect": expect,
    }
    if len(with_) > WITH_MAX:
        raise HTTPException(status_code=400, detail=f"The with field is too long (at most {WITH_MAX} characters).")
    if len(without) > WITHOUT_MAX:
        raise HTTPException(status_code=400, detail=f"The without field is too long (at most {WITHOUT_MAX} characters).")
    # Only for the retired-option note: the prompt has every part and no lens.
    settings.update({k: v for k, v in (("with", with_), ("without", without), ("framework", framework),
                                       ("retired_mapping", retired_mapping)) if v})
    deck = web.reference_deck()
    card_titles, significator_label = web.seeded_draw(deck, seed, spread, significator, expect)
    return settings, web.run_reading(settings, card_titles, significator_label, deck)


@router.get("/report/{link}", response_class=HTMLResponse)
def show_report(request: Request, link: str):
    """A saved reading's report, rebuilt from the cards and settings stored with the session."""
    if not web.REPORT_LINK.fullmatch(link):
        raise HTTPException(status_code=404, detail=web.NO_SUCH_REPORT)
    with web.get_db_connection() as conn:   # one connection for the reading and the journal panel
        found = web.load_saved_reading(conn, link)
        journal_box = web.report_journal_box(request, found[0], link, conn)
    session_id, stored, reading, seed_redraws = web.finish_saved_reading(*found)
    return render_report(request, session_id, stored, reading, json_url=f"/report/{link}/json",
                         seed_redraws=seed_redraws, journal_box=journal_box)


@router.get("/report/{link}/json")
def saved_reading_json(link: str):
    """The report's JSON download for a saved reading."""
    _, settings, reading, _ = web.saved_reading_parts(link)
    return reading_json_response(settings, reading)


def report_view(settings, r):
    return web.build_report_view(settings["spread_key"], r["spread_results"], r["element_counts"],
                             r["dignity_matrix"], r["spatial_matrix"],
                             r.get("sign_carriers"), r.get("own_place"),
                             r.get("significator_places"), r.get("book_t"))


def export_reading(settings, r, view):
    return web.reading_export(r["spread_name"], settings, r["significator_label"], r["element_counts"],
                          r["spread_results"], view, r["dignity_matrix"], r["spatial_matrix"],
                          r["withheld"])


def reading_json_response(settings, r):
    """The report's JSON download, built when asked for rather than embedded in every page."""
    data = export_reading(settings, r, report_view(settings, r))
    return Response(json.dumps(data, ensure_ascii=False, indent=2), media_type="application/json",
                    headers={"Content-Disposition":
                             'attachment; filename="ootk_reading.json"'})


def render_report(request, session_id, settings, r, shared=False, json_url=None, unsaved=False,
                  seed_redraws=True, journal_box=None):
    """The visual report for a reading from run_reading().

    A full Opening of the Key export is about 300 KB, so a report that has an address of its
    own (json_url) fetches it from there on demand instead of carrying it in the page.
    seed_redraws is False for a saved reading whose seed no longer draws its cards
    (DRAW_VERSION): it then gets no share link or command."""
    spread_key, seed = settings["spread_key"], settings["seed"]
    redraw = bool(seed) and seed_redraws
    view = report_view(settings, r)
    return web.templates.TemplateResponse(
        request=request,
        name="report.html",
        context={
            "session_id": session_id,
            "spread_name": web.spread_label(spread_key),
            "topic": settings["topic"],
            "prompt": r["analytical_prompt"],
            "retired_notes": retired_notes(settings),
            "spread_results": r["spread_results"],
            "dignity_matrix": r["dignity_matrix"],
            "element_counts": r["element_counts"],
            "mapping_label": web.MAPPING_LABEL,
            "significator": r["significator_label"],
            "seed": seed,
            "settings": settings,
            "shared": shared,
            "unsaved": unsaved,
            "share_path": web.share_path(settings) if redraw else "",
            "cli_command": web.cli_command(spread_key, seed,
                                       settings["significator"], settings["topic"],
                                       settings.get("expect", "")) if redraw else "",
            "seed_redraws": seed_redraws,
            "withheld": web.withheld_view(r["withheld"]),
            "view": view,
            "json_url": json_url,
            "journal_box": journal_box,
            "reading": None if json_url else export_reading(settings, r, view),
        }
    )
