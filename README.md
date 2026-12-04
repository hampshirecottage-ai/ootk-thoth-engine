# OOTK Thoth Engine

**OOTK does the table work of a Thoth tarot reading, so you and your AI can get straight to the meaning.** It draws a spread from a seed you can repeat, works out its elemental dignities, aspects and Liber 777 correspondences (up to Book T's full Opening of the Key), and writes them up as one prompt. Your AI relates them to your question and says where the cards lean, as a possibility rather than a certainty.

**Try it online: [tarotthoth.com](https://tarotthoth.com)** (free hosting, so the first visit after a quiet spell takes about a minute to wake up).

![The start page: the headline "What is it that I would really like to know?" (hovering it shows the reframed question), the faded three cards from the link preview at the bottom right edge, the three steps (ask your question and draw, save the prompt, attach it in your AI), the Tree of Life animation lighting Path 15 (Heh, The Star) and the "Ask your question" wizard on its first step, "How would you like to ask?"](docs/images/front.png)

---

## A worked reading

Three cards (past, present, future) on seed 12345. A seed always draws the same cards with the same settings, so you get exactly this reading [on the site](https://tarotthoth.com/reading?seed=12345&spread=3) or in a terminal:

```bash
ootk --spread 3 --seed 12345 --topic "What should I focus on this month?"
```

**1. The draw.** The seeded shuffler (`src/ootk/shuffle.py`) deals:

| Position | Card | Attribution | Element |
|---|---|---|---|
| Past | Queen of Cups | Water of Water, 20° Gemini to 20° Cancer | Water |
| Present | V The Hierophant | Taurus, the path of Vav | Earth (through Taurus) |
| Future | 5 of Disks, *Worry* | Mercury in Taurus, on Geburah | Earth |

**2. The look-up.** Each card gets its Liber 777 row: Hebrew letter (the Queen of Cups takes Cheth through Cancer), colour scales and Yetziratic title, Book T title (*Queen of the Thrones of the Waters*, *The Magus of the Eternal*, *Material Trouble*), and for the small card its decan angels (Mebahiah and Poyel) and the dates the Sun is in its decan, Book T's own timing.

**3. The count.** Earth leads with 2 of 3 cards, Water has one, Fire and Air none. A reading weighted to Earth is about practical, material things.

**4. The scores.** Book T scores each pair of neighbours by element (`src/ootk/rules.py`):

```
Pos 1 (Queen of Cups) <-> Pos 2 (V - The Hierophant)       Score: +1  Friendly (Water + Earth)
Pos 2 (V - The Hierophant) <-> Pos 3 (5 of Disks - Worry)  Score: +2  Strong / Same Element (Earth + Earth)
```

No card's scores add up to less than zero, so none is ill-dignified: each speaks at full strength, *Worry* included. Compared with random shuffles of this spread, none of the four numbers checked (dignity total, most cards of one element, ill-dignified cards, Trumps) is unusual.

**5. The prompt.** All of it goes into one prompt of about 6,300 characters in four sections: the cards, the balance of elements, how neighbours get on, and how to write the reading. It ends on `END OF OOTK PROMPT (3 positions)`, so your AI can tell if it was cut off. You attach it in your AI's chat, and the AI writes the interpretation: here, feeling in the past giving way to settled forms now, heading for practical strain, with Taurus tying the last two cards together.

The same steps scale up: the full Opening of the Key (spread 12) runs four operations, each over a fresh shuffle of the whole deck, and makes a prompt of about 41,000 characters. [How it works](https://tarotthoth.com/method#howTitle) walks through every step, and this example is tested against the engine (`tests/test_app_and_engine.py`).

---

## Limits

- **Not advice.** Don't use it for decisions about health, money, law or safety. A reading, and whatever an AI makes of it, is something to think with, not a forecast.
- **The interpretation is your AI's.** AIs can be wrong, invent details or answer the same prompt differently each time. Nothing here checks what they say.
- **One tradition among several.** It follows Crowley's Thoth (the Emperor on Tzaddi, the Star on Heh) and gives the Golden Dawn letter beside it where the two differ. The dignity scores and aspect orbs are this project's reading of Book T and astrological practice, not the only one.
- **One place the scoring differs from Book T.** Book T says a card between two cards that are contrary to each other "is not much affected by either". OOTK adds up a card's pair scores instead, so an Air card between Fire and Water shows as well dignified (+1 and +1).
- **The AI tests show what an AI uses, not whether a reading comes true.** Only Claude models were tested (see `research/`).
- **The 15-card heap is a variant**, not the classic First Operation of the Opening of the Key, which splits the whole deck into four piles.
- **The pictures don't match the Thoth deck.** The Thoth paintings are still under copyright, so the cards shown are Pamela Colman Smith's public-domain 1909 Rider-Waite-Smith art under the Thoth names.
- **A seed is a repeatable shuffle, not chance.** Leave it blank for a fresh draw.

---

## What it does

- **Spreads 1-16**: from one card to the full 4-operation OOTK pipeline (spread 12), Book T's complete Opening of the Key (13), the Celtic Cross as Waite gave it (14), a Relationship spread (15) and two rows of three (16).
- **One pipeline**: `analyze_reading` in `src/ootk/report.py` serves the command line, the web app, the prompt and the report, so the same seed and settings give the same answer everywhere.
- **The web app**: a step-by-step form with a question helper and significator finder, a report with drawings of every operation, card details and the prompt to save, share links, `/maps` (the Tree of Life, the Cube of Space, the decans, the Platonic solids), and an optional private, encrypted reading journal.

[docs/reference.md](docs/reference.md) has the full detail: every spread and operation, the file layout, all settings, every page, the command-line flags, Docker and Render, and the database tables.

---

## Quick start

You need Python 3.11+ and PostgreSQL 16+.

```bash
git clone git@github.com:hampshirecottage-ai/ootk-thoth-engine.git
cd ootk-thoth-engine
python3 -m venv .venv
source .venv/bin/activate
pip install -c requirements-lock.txt -e ".[dev]"   # the package, its `ootk` command and test tools

cp .env.example .env                               # then set DB_NAME, DB_USER, DB_PASSWORD...
createdb my_tarot_db
psql -d my_tarot_db -f database/schema.sql         # tables plus the 78 cards and correspondences
python scripts/db_inspect.py audit                 # checks the card data
```

`requirements-lock.txt` pins the versions CI and the live site use. `schema.sql` only loads into an empty database, so it can't wipe saved readings. Unset database values fall back to `my_tarot_db`, `postgres`, `localhost` and `5432`; every other setting is optional ([reference: settings](docs/reference.md#2-configure-the-database)).

Then run it:

```bash
uvicorn ootk.web:app --reload --port 8000           # web app on http://localhost:8000
ootk --spread 3 --seed 12345                        # command line
python -m pytest -q                                 # tests (the default suite mocks the database)
```

The real-database tests run against a database built from `schema.sql`:

```bash
createdb ootk_test && psql -d ootk_test -f database/schema.sql
OOTK_TEST_DB=1 DB_NAME=ootk_test python -m pytest -q
```

CI runs the whole suite on every PR with a throwaway PostgreSQL 17. The card images in `static/cards/` are committed; the full-size scans are optional (`python scripts/download_images.py`).

---

## Where things live

| Path | What it holds |
|---|---|
| `src/ootk/report.py` | `analyze_reading`, the one pipeline, plus the prompt and HTML export |
| `src/ootk/shuffle.py` | The seeded shuffler, the single source of truth for draws |
| `src/ootk/rules.py` | The one source of scoring rules: dignities, aspects and orbs |
| `src/ootk/spreads.py` | Spread definitions and the layout coordinates aspects are measured on |
| `src/ootk/book_t.py` | Book T's Opening of the Key: piles, counting and pairing |
| `src/ootk/web.py`, `src/ootk/routes/` | The FastAPI app and its routes, one module per area |
| `templates/`, `static/js/` | The pages and their scripts |
| `database/schema.sql`, `database/migrations/` | The full schema with reference data, and changes waiting for the live database |
| `research/` | How AIs read the prompt: the evidence behind its shape |
| `tests/` | The pytest suite, prompt snapshots and opt-in real-database tests |

[AGENTS.md](AGENTS.md) has the rules for changing them, and [docs/reference.md](docs/reference.md#project-layout) the whole tree.

---

## Keeping readings private

The repository holds only the engine and reference data. Your own readings stay on your machine:

- **Readings are stored in your local database.** Each run saves its topic, seed and cards to `tarot_sessions` and related tables. Never commit a dump of your database; `database/schema.sql` contains reference data only, and `*.sqlite`, `*.dump` and `*backup*.sql` files are ignored.
- **Reports and logs are ignored.** `output/`, `outputs/`, `reports/`, `run*.txt` and `*.log` are in `.gitignore`. Check `git status` before committing anyway.
- **Credentials live in `.env`**, which is ignored. Commit changes to `.env.example` only, with empty values.
- **Use dummy seeds in anything you share.** A seed reproduces a reading exactly, so avoid seeds built from birthdates or other personal numbers in examples, tests and issues. `examples/` shows the expected format with seed `12345`.
- **Put anything else personal in `private/`**, which is ignored.
- **On the site, the journal is opt-in and private.** It needs no account: a secret link opens it, and only a hash of that link is stored. Answers, notes, outcomes and names are encrypted with `JOURNAL_KEY` before they reach the database. Journal pages are never cached or indexed, share links never carry them, and deleting an entry, a question or the whole journal removes the rows at once.

See also [SECURITY.md](SECURITY.md).

---

## License

MIT. See [LICENSE](LICENSE).
