# OOTK Thoth Engine: reference

The full detail behind the [README](../README.md): every spread, file, setting, page and table.
When behaviour visible on the site changes, update the matching section here (or in the README) in
the same PR.

## Features

- **Spreads 1-12**, from a single card up to the full 4-operation OOTK master pipeline (key 12):
  - Operation 1: a 15-card heap (core nature and climax). This is a variant, not the classic OOTK First Operation, which splits the whole deck into four IHVH piles
  - Operation 2: 12 astrological houses
  - Operation 3: 12 zodiacal signs
  - Operation 4: 36 decans counted from 0° Leo as in Book T, each labelled with its ruler, sign and pip (Decan 1: Saturn in Leo (5 of Wands))
  - Each operation reshuffles the whole deck (Operation 1 keeps the seed's own order), and a card may appear in more than one operation
  - **Where the significator falls**: for a seeded draw, each operation's whole shuffled deck is also laid out as Book T does (cut into four I H V H packs for Operation 1, then dealt round into 12, 12 and 36 packs), and the prompt and report say which pack holds the significator. The cards shown are the first dealt to each house, sign or decan, so this changes no draw
- **Spread 14, the Celtic Cross**, as A.E. Waite gave it (The Pictorial Key to the Tarot, 1911): what covers and what crosses the matter, its crown and foundation, what is behind and before, then the staff of four (the querent, their house, hopes and fears, what will come). Its cards are scored in Waite's pairs (1 with 2, 3 with 4, 5 with 6, the staff from 7 up to 10, and 1 with 10) and, like the Op 1 heap, take no astrological aspect. Spread 13 is the Book T Opening of the Key
- **Spread 15, the Relationship spread**, six cards for two people: you and them side by side, what joins you and what divides you, then the advice and where the relationship is heading. Its cards are scored in its three pairs (you with them, 3 with 4, 5 with 6) and, like the Celtic Cross, its places make no angles, so its pairs get no aspect.
- **Spread 16, two rows of three**, the common modern six-card spread: the situation along the top (past, present, near future) and what acts on it below (what stands in the way, advice), ending on the outcome. Each card is scored with the one beside it in its row and the one below it; its places make no angles, so its pairs get no aspect.
- **One mapping, Crowley's Thoth**, for tarot-to-Kabbalah attributions: the Emperor on Tzaddi and the Star on Heh, with the Queen of Wands and Prince of Swords following them. Crowley swapped letters, not signs, so the Liber 777 colour scales and Cube of Space edges stay with the sign (a card's Yetziratic title stays with the path it sits on): the Emperor and the Queen of Wands (Aries) are Scarlet on the North-East edge, and the Star and the Prince of Swords (Aquarius) Violet on the Upper-South edge. Where Thoth and the older Golden Dawn letters differ, the prompt gives both. Two other schemes, strict Golden Dawn (the swap undone) and French/Egyptian (Lévi, Papus, Wirth: each Trump the letter of its number), were retired in December 2026: older links and readings that used them open under Thoth with a "Retired option" line, and their `system=` (`gd`, `fe` too) is otherwise ignored.
- **Deterministic PRNG shuffler** (`src/ootk/shuffle.py`), shared by every entry point.
- **PostgreSQL persistence** of sessions, spreads and card pulls.
- **Three interfaces**: CLI (`ootk`), and FastAPI web GUI (`ootk.web`).

---

## Project layout

```
ootk-thoth-engine/
├── pyproject.toml          # Dependencies, dev extras and the `ootk` command
├── src/ootk/
│   ├── cli.py              # Command line: `ootk` / `python -m ootk`
│   ├── web.py              # FastAPI web GUI: `uvicorn ootk.web:app`
│   ├── routes/             # The web app's routes by area: site.py (robots, sitemap, favicon, health check), pages.py (form, guides, card pages), readings.py (drawing, share links, saved reports), contact.py, journal.py, admin.py
│   ├── spreads.py          # Spread definitions, layout coordinates, operation segments
│   ├── analysis.py         # Elements, dignities, geometry, topology, own-place check
│   ├── report.py           # analyze_reading (the one pipeline the CLI and web share), the prompt and HTML export
│   ├── db.py               # DB settings, card lookups, saving sessions
│   ├── book_t.py           # Book T's Opening of the Key: piles, counting and pairing
│   ├── shuffle.py          # Seeded shuffler (single source of truth)
│   ├── rules.py            # Book T dignities, aspects and orbs (the one source of scoring rules)
│   ├── decans.py           # Shem ha-Mephorash angels and Sun dates of the 36 decans, day ruler
│   ├── gods.py             # Liber 777 gods for the Trumps and I Ching hexagrams for the court cards
│   ├── titles.py           # Book T titles of the cards (Lord of ..., Trump and court titles)
│   ├── significator.py     # Book T significator: court card from description or birth date
│   ├── sky.py              # Sun and Moon decans and their cards, local maths (the prompt header)
│   ├── stats.py            # /admin/stats sums: draws against a fair shuffle, card-table checks
│   ├── visual.py           # Web report view: summary figures, drawable layouts, link notes
│   ├── assets.py           # Static files: versioned URLs, cache headers, compression
│   ├── learn.py            # Learn the Opening of the Key: the worked Book T reading's steps (a Garden experiment)
│   ├── atlas.py            # Card maps: Tree, Cube of Space, decans, solids and elements (/maps)
│   ├── journal.py          # Private reading journal: encryption (JOURNAL_KEY), threads, entries, dates found in an AI answer, the timeline layout
│   ├── lockout.py          # Locks out repeated wrong passwords (APP_PASSWORD, ADMIN_PASSWORD)
│   ├── busy.py             # Busy-server alert when CPU stays high (BUSY_ALERT_*); sends alerts by Telegram and/or ntfy, contact messages too
│   └── glossary.json       # Glossary and further reading (on /start)
├── scripts/
│   ├── check_run.py        # Sanity-checks a saved 4-operation run (run.txt)
│   ├── db_inspect.py       # DB audit / schema / join inspection (audit, schema, joins)
│   ├── download_images.py  # Fetch card images into static/images/
│   ├── optimize_images.py  # Build the WebP copies the web GUI serves
│   ├── make_site_images.py # Rebuild the favicon and link-preview image in static/site/
│   ├── make_front_animation.py  # Rebuild the Tree of Life, zodiac and aspects animation (static/site/front-animation.svg, small at the foot of the front page)
│   ├── make_book_t_animation.py  # Rebuild How it works' animation of Book T's five operations (static/site/book-t-operations.svg)
│   ├── make_counting_animation.py  # Rebuild How it works' animation of Book T's counting and pairing (static/site/book-t-counting.svg)
│   ├── make_aspects_animation.py  # Rebuild How it works' animation of the aspects on a wheel (static/site/wheel-aspects.svg)
│   ├── make_pairing_animation.py  # Rebuild How it works' animation of which cards are paired (static/site/neighbour-pairing.svg)
│   ├── make_own_place_animation.py  # Rebuild How it works' animation of cards in their own place (static/site/own-place.svg)
│   ├── make_birthday_animation.py  # Rebuild How it works' animation of the significator from a birthday (static/site/birthday-significator.svg)
├── research/               # How AIs read the prompt: the evidence behind its shape (see research/README.md)
├── database/
│   ├── schema.sql          # Full dump: schema, every past migration, and reference data
│   └── migrations/         # New schema or data changes waiting to be run on the live database
├── templates/              # Jinja2 templates for the web GUI and reports
├── static/images/          # Full-size card scans (not in git; see below)
├── static/cards/           # WebP card images served by the web GUI
├── static/js/              # Page scripts, loaded with defer
├── static/fonts/           # Self-hosted Cinzel, Inter and JetBrains Mono (SIL Open Font License)
├── static/site/            # Favicon, app icon, link-preview image, the front-page picture and the animations
├── Dockerfile, render.yaml # Container image and Render Blueprint (see Docker and Render)
├── deploy/start.sh         # Container entry point used by the Docker image
├── output/                 # Generated HTML reports (not in git)
├── examples/               # A sample reading made with a dummy seed
├── docs/reference.md       # This file: the full detail behind the README
├── docs/images/            # README screenshot
└── tests/                  # pytest suite (+ opt-in real-database tests)
```

---

## Prerequisites

- Python 3.11+
- PostgreSQL 16+

---

## Setup

### 1. Clone and install

```bash
git clone git@github.com:hampshirecottage-ai/ootk-thoth-engine.git
cd ootk-thoth-engine

python3 -m venv .venv
source .venv/bin/activate
pip install -c requirements-lock.txt -e ".[dev]"     # the package, its `ootk` command, and test tools
```

`requirements-lock.txt` holds the exact library versions the live site and CI use, so a new release of a dependency changes nothing until that file does.

### 2. Configure the database

```bash
cp .env.example .env
```

Edit `.env`:

```
DB_NAME=my_tarot_db
DB_USER=postgres
DB_PASSWORD=your_password_here
DB_HOST=localhost
DB_PORT=5432
```

Unset values fall back to `my_tarot_db`, `postgres`, `localhost` and `5432`. Keep usernames and passwords in `.env`, never in a tracked file.

Everything else is optional:

| Variable | What it does | Default |
|---|---|---|
| `APP_PASSWORD` | Every web page asks for this password | off |
| `JOURNAL_KEY` | Turns on the private reading journal (`/journal`) and is the key its answers, notes, outcomes, question names and dates' names are encrypted with. Make one with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and keep a second copy: without it those texts can't be read | off (no journal) |
| `UMAMI_WEBSITE_ID` | Counts visits with [Umami Cloud](https://umami.is) (no cookies) on public pages only: never on reading, report, journal, contact or admin pages, and never with a query string. The front page's form also sends one event per step reached, once per visit (`more-choices`, `wizard-spread`, `wizard-significator`, `wizard-options`, `wizard-review`, `wizard-needs-significator`, and `draw` with the spread number, `gentle` or `wizard`, and whether a question was typed, never the question), for Umami's funnel and journey reports (`static/js/wizard.js`). The `/method` page says so while it is on | off (no counting) |
| `ADMIN_PASSWORD` | Turns on `/admin` for reading contact messages and listing saved readings | off (no `/admin` page) |
| `SITE_URL` | Public address used in link previews, `robots.txt` and `sitemap.xml` | Render's address, then the request's |
| `DB_CONNECT_TIMEOUT` | Seconds to wait for the database before showing the "database down" page | `10` |
| `DB_QUERY_TIMEOUT` | Seconds one database query may take (including waiting on a migration's lock, or a connection that went silent) before it gives up; a reading that can't be saved in time is still shown, with a notice | `15` |
| `DB_DOWN_SECONDS` | After the database fails to answer within `DB_CONNECT_TIMEOUT`, how many seconds pages show the "database down" page at once instead of waiting again | `15` |
| `WEB_THREADS` | Most report pages built at once, which caps memory | `8` |
| `READINGS_PER_VISITOR` | Most reading pages (drawn, shared, saved, or their JSON) one visitor may open in 10 minutes; past it they wait out the 10 minutes. A drawn reading counts once (its first report page is part of the draw) | `60` |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Sends the busy-server and new-contact-message alerts as Telegram messages from your own bot. Make the bot with @BotFather (`/newbot` gives the token), press **Start** in a chat with it, and get your chat id from @userinfobot. Works alongside ntfy, or instead of it; Telegram is the reliable choice on a shared free host, where ntfy.sh's free limits can run out | off |
| `BUSY_ALERT_NTFY_TOPIC` | Turns on the busy-server alert: a push to this [ntfy](https://ntfy.sh) topic when CPU stays high, and another when it calms down. Anyone who knows the name can read the topic, so make it long and random | off |
| `CONTACT_ALERT_NTFY_TOPIC` | ntfy topic that gets a push for each new contact message (the alert, on ntfy or Telegram, says only that a message came, never what it says, and links to `/admin/messages`) | `BUSY_ALERT_NTFY_TOPIC`; with neither set, no pushes |
| `BUSY_ALERT_PERCENT` | CPU use, as a share of what the host allows (a tenth of a CPU on Render's free plan), that counts as busy | `70` |
| `BUSY_ALERT_MINUTES` | Minutes the average must stay at or above that before an alert | `5` |
| `BUSY_ALERT_COOLDOWN_MINUTES` | Least time between two busy alerts | `60` |
| `BUSY_ALERT_NTFY_SERVER` | ntfy server to post to | `https://ntfy.sh` |
| `NTFY_TOKEN` | Access token from a free ntfy.sh account (Account, Access tokens), sent with every push. Without one, ntfy.sh limits pushes by IP address, and on a shared host such as Render's free plan other apps can use that limit up, so pushes fail with HTTP 429. A 429 is tried once more after 5 seconds | none |
| `PGSSLMODE` | Standard PostgreSQL setting; set `require` for a hosted database such as Neon | libpq default |

`DB_PORT`, `DB_CONNECT_TIMEOUT`, `DB_QUERY_TIMEOUT`, `DB_DOWN_SECONDS`, `WEB_THREADS`, `READINGS_PER_VISITOR` and the `BUSY_ALERT_` numbers must be whole numbers of 1 or more; a blank or unusable value is ignored (with a warning in the log) and the default is used.

### 3. Create the database

```bash
createdb my_tarot_db
psql -d my_tarot_db -f database/schema.sql
python scripts/db_inspect.py audit
```

`schema.sql` is a full dump: it creates the tables and loads the 78 cards, correspondences and spread geometry, so there is no separate seed step. It already includes every past schema and data change, so a new database needs nothing else. It only loads into a new, empty database: if the ootk tables already exist it stops without changing anything, so it can't wipe saved readings.

These commands use your own Postgres role. If your install has a `postgres` superuser, add `-U postgres -h localhost` and set `DB_USER=postgres` in `.env`. On Homebrew installs the role is your macOS username instead, so set `DB_USER` to that.

### 4. Card images (optional)

The card art is Pamela Colman Smith's 1909 Rider-Waite-Smith deck, which is public domain, shown under the Thoth titles (see [static/cards/CREDITS.md](../static/cards/CREDITS.md)). The Thoth paintings by Lady Frieda Harris are still under copyright, so they are not in this repository.

The web-sized copies in `static/cards/` are committed, so the GUI shows cards out of the box. The full-size scans (about 50 MB) are not stored in git. Download them with:

```bash
python scripts/download_images.py
```

The web GUI never serves these full-size scans. It uses small WebP copies in `static/cards/` (about 7 MB for all three sizes), which `download_images.py` builds at the end. To rebuild them after changing a scan, run `pip install -e ".[images]"` once, then `python scripts/optimize_images.py`.

---

## Usage

### Command line

```bash
ootk \
  --spread 12 \
  --seed 12345 \
  --significator "Knight of Swords" \
  --topic "Is everything working correctly?" \
  --html
```

| Flag | Description | Default |
|---|---|---|
| `--spread` | Spread key, 1-12, 13 for the full Book T Opening of the Key (five operations from the whole deck, with counting and pairing), 14 for the Celtic Cross, 15 for the Relationship spread, or 16 for two rows of three | asks interactively |
| `--seed` | Seed for deterministic draws (any number or text). Omit it to enter cards by hand | manual entry |
| `--significator` | Significator card title, pinned to position 1 of OOTK Op 1 (spreads 8 and 12) | asks with the Book T questions when the spread needs one |
| `--expect` | Spread 13 only: where the significator is expected, `pack,house,sign,sephira` counted from 1 (pack 1-4 = Yod, Heh, Vav, Heh final; sign 1 = Aries; Sephira 1 = Kether). A house or sign can add a related one to try next after a slash, e.g. `1,10/6,10,6` | asks interactively |
| `--topic` | Question or intent text | asks interactively |
| `--html` | Write an HTML report to `output/` | off |
| `--without` | Leave main parts out of the AI prompt to test what each one adds, comma-separated: `elements`, `astrology`, `hebrew`, `tree`, `courts`, `numerology`, `geometry`, `titles`, `angels`, `timing`. The cards drawn stay the same and the prompt header names what was left out | all included |

### Web GUI

```bash
uvicorn ootk.web:app --reload --port 8000
```

Open http://localhost:8000 for the start page. The automatic API docs (`/docs`, `/redoc`, `/openapi.json`) are turned off.

**Pages**

| Address | What it is |
|---|---|
| `/` | Start page: the fortune-teller machine with the question box on its cabinet |
| `/pick` | The same form with a spread board and card catalog, to place the cards yourself |
| `/start` | Start here, in folded sections: a worked three-card reading (seed 12345, tested against the engine), your first reading step by step, the journal, words in a report (edit `src/ootk/glossary.json`), learning stages, and where the cards come from with further reading. The old `/library` and `/history` redirect here |
| `/method` | How it works: what it is for, how a reading is made (worked through on seed 12345, tested against the engine), how each correspondence is used, what the tests show, Book T, one Limits section, the card art and what is stored |
| `/learn/opening-of-the-key` | Learn the Opening of the Key, a Garden experiment (on while `GARDEN_LEARN_KEY` in `web.py` is True; review 15 January 2027): one Book T reading (seed 12345, Knight of Swords, a work question) worked through operation by operation, built from the engine's own run of it (`src/ootk/learn.py`), with a link to the full report |
| `/maps` | Card maps: where each card sits on the Tree of Life, the Cube of Space, the decans, the Platonic solids and their duals, and the elements |
| `/reading?seed=...&spread=...` | A shared seeded reading, rebuilt from the link and not saved |
| `/report/<link>` | A saved reading |
| `/contact` | Contact form: a private message to the site owner (message, optional name and reply address), saved to `contact_messages`; footer **Contact** links here |
| `/journal` | The private reading journal (only when `JOURNAL_KEY` is set): start one, its questions, readings not in a question, the journal link, Markdown download, forget on this device, delete |
| `/journal/k/<key>` | The secret journal link: opens that journal in this browser (a cookie remembers it for 400 days, the most browsers keep one, renewed on every journal visit) |
| `/journal/entry/<n>` | One reading in the journal: its cards, the AI's answer pasted in, the dates for the timeline (editable; the first Save of an answer adds its dates, **Find dates** reads the answer's Timeline list (one that says `- none` means none), or else any dates in it (a year written after a date is kept; otherwise the next such dates from the draw), and offers the Book T timing card's window (ticked; the same dates the prompt gave the AI) and the drawn small cards' decan dates; dates unticked and saved stay off), notes and what actually happened |
| `/journal/thread/<n>` | One question's readings, newest first; rename or delete it |
| `/journal/timeline` | Every question's dates and readings under the zodiac and the months, opened scrolled to today when it is wider than the screen (journal dates are the day where each reading was drawn, in its browser's time zone, as on its report); hover or tap a marker for its details, the report and the journal entry (a bar running past the page's five years is squared off at the edge and says so) |
| `/admin` | Admin sign-in (lasts 12 hours, checked by the server; `ADMIN_SESSION_HOURS` in `web.py` changes it), then on to `/admin/messages` when any are unread, else `/admin/sessions`; only exists when `ADMIN_PASSWORD` is set, and nothing links to it |
| `/admin/messages` | Contact messages, newest first, with Mark read, Mark unread and Delete; behind the same `ADMIN_PASSWORD` sign-in |
| `/admin/sessions` | Every saved reading, newest first: date (UTC), question, spread and report link, 100 a page; behind the same `ADMIN_PASSWORD` sign-in |
| `/admin/stats` | Counts only, behind the same sign-in: readings, new journals, journal entries and messages week by week; spreads used in the last 7 days; whether the suits and cards of shuffled readings in the last 90 days come up as often as a fair shuffle gives (hand-picked and Book T readings, and placed significators, left out); and error pages, unsaved readings and card-table gaps since the last restart. Visits are on the Umami dashboard |

`/?spread=N` opens the start page with that spread chosen.

- **The gentler first screen** (a Garden experiment, on while `GARDEN_GENTLE_FRONT` in `web.py` is True; review 22 January 2027). With JavaScript, the start page first shows only the question box and **Draw my cards**, for the default spread, three cards (Triad, spread 3), and new cards, with **More choices** (spread, significator, seed) under it, which opens the full steps below. Pressing the fortune teller's glass is another Draw button: a 3-second clip of her lifting a card plays in the booth's window (`static/site/front-fortune-teller-draws.mp4`, muted, loaded on click; if it can't play within 1.5 s the ball flares instead) and a face-down card slides from the slot before the reading starts (the card is only a back, never one from the draw); mid-wizard, without JavaScript or with reduced motion it acts like Draw at once. Under the box, three numbered steps say how a reading goes: ask your question and draw, save the prompt, attach it in your AI. A visitor whose remembered settings or link choose another spread, or a seed, starts on the full steps.
- **The banner.** A carnival tarot fortune-teller machine, made with Google Gemini, fills the banner's width in two pictures that meet at its ledge: the booth (`static/site/front-fortune-teller.webp`) and its lower cabinet (`front-fortune-teller-cabinet.webp`, a CSS background that grows onto the pavement colour when the box needs more room). The question box rests on the cabinet's doors, just under the ledge, in the machine's wood and brass: the box (its placeholder asks "What would you like to know?"), **Draw my cards** beside **More choices**, and "Or pick the cards by hand". The headline and the box's label are there for screen readers only. The crystal ball glows now and then (a CSS light over the picture on an 8-second cycle, off for reduced motion). A small Tree of Life, zodiac and aspects animation (`front-animation.svg`, or `-dark.svg` on the dark theme) sits at the very foot of the page, under the footer.
- **Reading pace.** `/start` says in its first steps: "Before you start, ask the cards how many readings a week serve you, and keep to that answer." It is plain text: nothing counts or limits readings.
- **The form.** On the start page the form is a step-by-step wizard: question, spread, significator (only for spreads that have one), options, then a review of every choice with Edit links and **Draw my cards**. The question step is one optional box. Each later step asks a plain question with the technical name in small print: "How deep do you want to go?", and for the options "Which cards should be drawn?" (seed). Enter moves to the next step. On `/pick`, and without JavaScript, every field shows at once, with the seed under **More options**. The page remembers your last settings in your browser, and they carry over to `/pick` ("Pick them by hand").
- **Question tips.** As you type in the question box (on `/` and `/pick`), short tips appear under it when the question reads as yes/no, asks when, centres someone else, or is very short (`static/js/ask.js`). They only advise and change nothing in the form. The step-by-step question helper ("Help me find my question") was removed in December 2026 so the question is one box.
- **Significator.** The Full Opening of the Key (spread 12) starts with a significator, and the box only appears for it and for Book T. Choose it one of three ways: **Describe** (a few questions: who the reading is about, whether the card stands for the person (Book T) or the matter asked about (a later custom), then temperament or topic for the suit and stage of life for the rank, with Book T's age, gender and colouring shown beside each answer; it gives one of the 16 court cards and shows its picture, element and zodiac span), **Birth date** (the Knight, Queen or Prince ruling that part of the zodiac; worked out in your browser, and only the card is sent), or **Any card**. There is no default card. On `/pick` the first card you place is the significator.
- **Seeds.** Leave the seed blank to get a new one. A seeded report shows the seed, a share link and the matching `ootk` command (under "Run it in the terminal"), and a seeded web reading draws the same cards as `ootk --seed` with the same settings. "Repeat this reading" re-runs it.
- **Report links.** Each saved reading opens at its own address, `/report/<link>`, so you can bookmark it, and reloading it does not save the reading again. The link is a random token, not the session number, so only someone with the exact address can open a reading. Share links (`/reading?seed=...`) carry only the seed and settings, never your question.
- **Time of reading.** The prompt header gives the date and time the cards were drawn, on your own clock (your browser's time zone) and in UTC, and where the Sun and Moon stood then (tropical zodiac, context only, not used in any score). A saved report keeps its original time; a share link carries the time (`drawn=20261029T2200Z`) but not your time zone. Older share links and the samples have no time line.
- **What the AI prompt holds.** Every reading's prompt has the same ten parts: elemental dignities, astrology, Hebrew letters (with the Golden Dawn letter beside the Thoth one where the two differ), Tree of Life with the Liber 777 colour scales and Yetziratic titles, court card detail, Book T counts, the wheel oppositions, Golden Dawn titles, and the angels and dates of the decans with the day ruler (Book T's own timing). Until December 2026 the site could switch parts off, and add seven extra layers (geomantic figures, Platonic solids, the Cube of Space, every wheel aspect, statistics, Liber 777 gods and court card hexagrams); both were used almost only for research and were removed. `ootk --without` still leaves parts out, for the rounds in `research/`. Geomantic figures, gods and hexagrams stay in the report's card panel, and the Cube of Space and solids in the maps. An older saved reading or share link that switched parts off or added layers opens with today's prompt, the same cards, and a "Retired option" line saying so. The four lenses (macro frameworks: Divine Light Flow, Soul Formation, Life Path and Post-Mortem Return, with Auto picking one from the cards' trend on the Tree) were retired the same month: in 90 days 94% of readings left it on Auto, which named the same default lens nearly every time, and a lens changed one line of the prompt and nothing else. A reading that picked one by hand says so the same way. Gematria sums, the French/Egyptian comparison column, birth and year cards and the note on neighbouring "dual" solids were removed earlier (older links naming them still work and ignore them). The full Opening of the Key prompt is about 42k characters, and the longest any spread can make, with a 2,000-character question, about 51k: well under the ~78,600 where some AIs (Gemini) stop reading, so nothing is ever trimmed to fit (`tests/test_prompt_snapshots.py` checks this). `/method#correspondences` explains which parts the engine calculates with and which it only hands to the AI, and `/method#ranking` ranks them by what they add to a reading (astrology first, angels and decan dates last), with how sure each rank is.
- **Save step.** Straight after your own Draw (on `/` or `/pick`), the report page first shows only **Your cards are drawn**: **Save your reading for your AI**, three plain steps for attaching the file, then **See my report** or **Skip for now**. The reading form sets a one-time flag in the browser tab (`sessionStorage`), so a reload, a saved report link or a share link opens the report directly.
- **What now.** The report opens with **Get your interpretation**: **Save the prompt for your AI** downloads `my_tarot_reading_for_ai_<seed>.md` (or today's date in place of the seed for cards picked by hand), which you attach in the AI chat with its **+** button. A file gets round the limits AI chats put on pasted text. **Save as PDF** and **Save as JSON** sit at the foot of the report. The prompt asks the AI to restate your question as an open one framed by the spread's positions, show that first so you can correct it, and answer it in the closing summary. The question never changes the draw. It names its own last line (`END OF OOTK PROMPT (N positions)`) at the top and asks the AI to say so, rather than interpret, if that line never arrives.
- **Summary first.** Then come a short summary, the elemental balance, dignity and aspect totals and the key cards. Each operation is a collapsed section that opens on click, with its drawing and its card, aspect and dignity tables.
- **Drawings.** Operation 1 is drawn as the 15-card heap inside a triangle (its cards are compared by element only: side-by-side cards in a heap take no astrological aspect), houses and signs as 12-segment wheels (the houses with each house's meaning), and decans as a 36-segment ring, with card images. Switch between **Aspect lines** and **Element pairs**. Layout positions come from `SPREAD_DEFAULT_COORDINATES` in `spreads.py`, the same coordinates the aspects are measured on.
- **How the cards are linked.** Each operation explains in plain words which cards are compared. Tap a card in a drawing to see its element pairs and aspects, each with its score and reason, in an inspector beside the drawing (below it on phones); tap a partner to jump to it.
- **Card details.** "All card details" or any card in a table opens a side panel with its image, attribution, path or Sephira, Hebrew letter, Platonic solid, its four Liber 777 colour scales (King, Queen, Prince, Princess) and Yetziratic title, a sign Trump's geomantic figure, a Trump's Liber 777 gods, a court card's I Ching hexagram, small maps of where it sits (as on `/maps`), and every aspect and dignity it takes part in. Escape closes it.
- **Save.** The **Save** menu prints or saves a PDF with every section expanded, downloads the prompt as Markdown, or the whole reading as JSON. Each drawing also downloads as an SVG (card images link back to the running server).

### Docker and Render

The `Dockerfile` runs PostgreSQL and the web GUI in one container on port 7860 (or `$PORT` when the host sets it), as a non-root user (uid 1000). On start it loads `database/schema.sql` into an empty database. It includes the public-domain card art in `static/cards/`, but not the full-size scans.

```bash
docker build -t ootk .
docker run --rm -p 7860:7860 ootk
```

The local database lives inside the container and starts empty on every run. To keep readings, pass `DB_HOST`, `DB_NAME`, `DB_USER` and `DB_PASSWORD` for an external PostgreSQL; the local one is then not started, and the card tables are loaded on first start if missing.

Set `APP_PASSWORD` to make every page ask for that password (any user name works). Ten wrong passwords from one visitor within 15 minutes lock that visitor out for 15 minutes (on Render the visitor is told apart by Cloudflare's `CF-Connecting-IP`, which can't be faked). Saved reports are sent with `Cache-Control: no-store`, and the server's access log shows `/report/<redacted>` instead of report links. Without it, anyone who finds the site can draw readings (which are saved to your database), but can only open a reading if they have its exact link. One visitor can open at most `READINGS_PER_VISITOR` reading pages (60 by default) in 10 minutes (a drawn reading and the report it opens count as one), so a script can't fill the database or keep every reading slot busy.

**Caching (Cloudflare).** Files under `/static/` (card art, scripts, fonts, site images) are linked as `/static/<file>?v=<content hash>` and sent with `Cache-Control: public, max-age=31536000, immutable`, so browsers and Cloudflare can keep them for a year; a changed file gets a new link at once, and an unchanged one keeps its link across deploys. The same files without `?v=` are kept for an hour. Everything the app builds (pages, forms, sitemap) is sent with `Cache-Control: private, no-cache`, so Cloudflare never keeps a copy, and saved reports, the journal, admin, `/generate_report` and `/contact` with `no-store`.

On Render's free plan, `render.yaml` is a Blueprint for the same image (the public instance at [tarotthoth.com](https://tarotthoth.com) runs this way, with Neon as the database): create a Blueprint from this repository and fill in the `DB_*` settings of an external PostgreSQL (e.g. Neon) and, if you want a password, `APP_PASSWORD` when asked.

Link previews (Open Graph and Twitter tags), `robots.txt` and `sitemap.xml` use the site's public address: `SITE_URL` if you set it, otherwise the address Render gives the service, otherwise the address the page was requested on. Search engines may list the start, pick and guide pages and the 78 card pages; saved readings (`/report/...`) are marked `noindex` and kept out of the sitemap, and `/reading` share links are disallowed in `robots.txt`. With `APP_PASSWORD` set, crawlers and link previews only see the password prompt. `scripts/make_site_images.py` rebuilds the favicon and the preview image.

### Update an existing database

`schema.sql` already contains every migration, so a new database needs none of this.

The old migration files (the 16 changes made between October and 13 November 2026) were removed in the December 2026 pruning, after checking that the live database had every one of them. They are still in the git history: `git show eb2b07e:database/migrations/<file>.sql` prints any of them, for example to update an old local copy of the database. Rebuilding an old local database from `schema.sql` is usually simpler.

A new change to the schema or the card data goes in `database/migrations/` as a file that is safe to re-run, and into `schema.sql` at the same time:

```bash
psql -d my_tarot_db -f database/migrations/<file>.sql
```

The web app reads the card and correspondence tables once per process, so restart it after running a migration. For the hosted site the same SQL can be pasted into the database provider's SQL editor (for Neon, the console's SQL Editor).

### Sanity-check a full run

```bash
ootk --spread 12 --seed 12345 --layout full \
  --significator "Knight of Swords" --topic "Is everything working correctly?" | tee run.txt
python scripts/check_run.py run.txt
```

`check_run.py` exits 0 when every check passes. WARN lines are known data gaps, not failures.

### Inspect the database

```bash
python scripts/db_inspect.py audit              # consistency checks; exit 1 on failure
python scripts/db_inspect.py schema             # thoth_cards columns, tables, sample row
python scripts/db_inspect.py joins --card-id 1  # one card with all joined correspondences
```

### Tests

```bash
python -m pytest -v
```

The default suite mocks the database. To also run the real SQL against a database built from `schema.sql`:

```bash
createdb ootk_test && psql -d ootk_test -f database/schema.sql
OOTK_TEST_DB=1 DB_NAME=ootk_test python -m pytest tests/test_db_integration.py -v
```

---
## Database model

| Table | Purpose |
|---|---|
| `thoth_cards` | The 78 cards (title, arcana, suit, rank, key scale, attribution) |
| `correspondences` | Hebrew letter, path/sephira, element/planet/sign, King Scale colour (the other 777 columns, including the Queen, Prince and Princess scales and the Yetziratic titles, are in `attributions`), and Cube of Space place |
| `tarot_sessions` | One row per reading (operation, significator, notes, and `report_settings` with the report link) |
| `spread_pulls` | Spreads within a session |
| `session_card_pulls` | Each drawn card, its position, and dignity flag |
| `reading_journals` | Private journals: only a SHA-256 hash of each secret journal link, and when it was made and last opened. A journal nobody opens for 24 months is deleted the next time someone starts one |
| `reading_journal_threads` | A journal's questions (name encrypted) |
| `reading_journal_entries` | A saved reading filed in a journal: the AI's answer, which AI, notes and what happened (texts encrypted with `JOURNAL_KEY`) |
| `reading_journal_windows` | Dates on the journal timeline: a name (encrypted) and the days it covers |

Relationships: `tarot_sessions` 1-* `spread_pulls` 1-* `session_card_pulls` *-1 `thoth_cards`. Platonic solids, duals and layout coordinates are not stored: the engine works them out from each card's element and from `spreads.py`.
