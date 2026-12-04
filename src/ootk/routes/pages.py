"""The pages people browse: the reading form (the front page and Pick by hand), the guide pages
(Start here, Card maps, How it works and the spread landing pages), the 78 card pages, and the
redirects that keep retired pages' old links working. The card tables, the glossary, the page
template and the landing pages' list are in ootk.web, shared with other areas or replaced by
the tests."""
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from ootk import learn, web

router = APIRouter()


def settings_page(request: Request, name: str, mode: str):
    """The reading form, for the front page and Pick by hand. A plain function, so FastAPI
    runs it in its threadpool and the card tables' first read never blocks the event loop."""
    cards = web.reference_deck()
    return web.templates.TemplateResponse(
        request=request,
        name=name,
        context={
            "cards": cards,
            "mode": mode,
            "spreads": web.SPREADS,
            "positions": {key: web.BOOK_T_PREVIEW if key == web.BOOK_T_KEY else web.spread_positions(key)
                          for key in web.OFFERED_SPREADS},
            "book_t_subjects": web.book_t.SUBJECTS,
            "book_t_places": {"packs": [f"{p['letter']}: {p['subject']}" for p in web.book_t.IHVH_PACKS],
                              "houses": [f"{h} house" for h in web.book_t.HOUSE_NAMES],
                              "signs": list(web.book_t.SIGN_NAMES),
                              "sephiroth": [f"{i}. {n}" for i, n in enumerate(web.book_t.SEPHIRA_NAMES, 1)]},
            "sig_ranks": web.significator_methods.RANKS,
            "sig_suits": web.significator_methods.SUITS,
            "sig_temperaments": web.significator_methods.TEMPERAMENTS,
            "sig_topics": web.significator_methods.TOPICS,
            "sig_stages": web.significator_methods.LIFE_STAGES,
            "sig_previews": {title: dict(p, img=web.card_image_url(title, "small"), art=web.art_note(title))
                             for title, p in web.significator_methods.court_previews().items()},
            "birth_spans": web.significator_methods.BIRTH_SPANS,
        }
    )


@router.get("/", response_class=HTMLResponse)
def main_gui(request: Request):
    """Start page: the settings. '/?seed=...' opens that shared reading."""
    if request.query_params.get("seed"):
        return RedirectResponse(f"/reading?{request.url.query}", status_code=307)
    return settings_page(request, "index.html", "seed")


@router.get("/pick", response_class=HTMLResponse)
def pick_gui(request: Request):
    """Pick by hand: the same settings plus the spread board and card catalog."""
    return settings_page(request, "pick.html", "manual")


@router.get("/start", response_class=HTMLResponse)
def start_here(request: Request):
    """Start here: a path for newcomers, reading a report, the glossary, the spreads grouped
    into learning stages, and further reading. The 75-card sample Opening of the Key that sat
    here was removed in November 2026; the Library page folded in here in December 2026."""
    return web.guide_page(request, "start.html", glossary=web.load_glossary(),
                      sizes={key: web.spread_size_text(key) for key in list(web.SPREADS) + [web.BOOK_T_KEY]})


@router.get("/history")
def history_page():
    """The History page was retired in November 2026; its Further reading is on Start here.
    Old links and search results land there."""
    return RedirectResponse("/start#readingTitle", status_code=301)


@router.get("/examples")
def examples_page():
    """The Examples page was retired in November 2026. Old links and search results land on
    the three-card sample reading."""
    return RedirectResponse(web.SAMPLE_READING_LINK, status_code=301)


@router.get("/library")
def library_page():
    """The Library page folded into Start here in December 2026: its glossary and further
    reading live there now. Old links and search results land on the glossary."""
    return RedirectResponse("/start#glossaryTitle", status_code=301)


@router.get("/maps", response_class=HTMLResponse)
def maps_page(request: Request, card: str = ""):
    """Card maps: where each card sits on the Tree, the Cube of Space, the decans, the solids
    and the elemental grid. An older link's system= is ignored: Thoth is the only mapping."""
    card = card[:web.FIELD_MAX]
    deck = web.reference_deck()
    rows = web.reference_rows()
    deck_map = web.atlas.deck_atlas([rows[c["title"]] for c in deck if c["title"] in rows])
    names = [(c["title"], c["short"]) for c in deck_map["cards"]]
    selected = next((i for i, n in enumerate(names) if card in n), None)
    return web.guide_page(request, "maps.html", atlas=deck_map, mapping_label=web.MAPPING_LABEL,
                      selected=selected,
                      letters=web.atlas.letter_rows(deck_map), signs=web.atlas.sign_rows(deck_map),
                      dignity=web.element_dignity)


@router.get("/method", response_class=HTMLResponse)
def method_page(request: Request):
    """How a reading is made, its limits, what is stored and what it is for."""
    return web.guide_page(request, "method.html")


@router.get(web.LEARN_KEY_PATH, response_class=HTMLResponse)
def learn_opening_of_the_key(request: Request):
    """Learn the Opening of the Key: one Book T reading worked through, from the engine's own run
    of it. A Garden experiment: the page exists only while web.GARDEN_LEARN_KEY is True."""
    if not web.GARDEN_LEARN_KEY:
        raise HTTPException(status_code=404, detail="There is no page at this address.")
    return web.guide_page(request, "learn_key.html", steps=learn.walk_through(web.reference_deck()),
                          question=learn.QUESTION, seed=learn.SEED, significator=learn.SIGNIFICATOR,
                          expected=learn.expected_places(), reading_link=learn.reading_link())


@router.get("/tarot/{slug}", response_class=HTMLResponse)
def landing_page(request: Request, slug: str):
    """A landing page for one spread (web.LANDING_PAGES), ending in the Draw button."""
    if slug in web.RETIRED_LANDING_PAGES:
        return RedirectResponse(web.RETIRED_LANDING_PAGES[slug], status_code=301)
    page = web.LANDING_PAGES.get(slug)
    if page is None:
        raise HTTPException(status_code=404, detail="There is no page at this address.")
    return web.guide_page(request, "landing.html", page=page)


@router.get("/cards", response_class=HTMLResponse)
def cards_page(request: Request):
    """All 78 cards, each linking to its own page."""
    return web.guide_page(request, "cards.html", cards=web.card_pages())


@router.get("/card/{slug}", response_class=HTMLResponse)
def card_page(request: Request, slug: str):
    """One card's correspondences and where it sits in each system, as plain sentences."""
    cards = web.card_pages()
    i = next((i for i, c in enumerate(cards) if c["slug"] == slug), None)
    if i is None:
        raise HTTPException(status_code=404, detail="There is no card at this address.")
    return web.guide_page(request, "card.html", card=cards[i], prev=cards[i - 1],
                      next=cards[(i + 1) % len(cards)])


# Card of the day was retired in December 2026. Old links and search results land on the
# 78 card pages (a permanent redirect, so search engines drop the old addresses).
@router.get("/today")
@router.get("/day/{day}")
def card_of_the_day_retired(day: str = ""):
    return RedirectResponse("/cards", status_code=301)


@router.get("/testimonial")
def testimonial_page():
    """Testimonials were retired in November 2026. Old links land on the start page."""
    return RedirectResponse("/", status_code=301)
