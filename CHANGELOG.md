# Changelog

## Unreleased

- **Garden experiment: Learn the Opening of the Key** (`/learn/opening-of-the-key`). One Book T
  reading worked through operation by operation, built from the engine's own run of it. Behind
  one switch (`GARDEN_LEARN_KEY`); kept or cut at its review on 15 January 2027.
- **Garden experiment: a gentler front page.** A first visit sees only the question box and
  Draw my cards (three cards, new cards); More choices opens the full steps. Behind one switch (`GARDEN_GENTLE_FRONT`); reviewed on 22 January 2027.

- **The question is one box.** The step-by-step question helper ("Help me find my question":
  life area, intent, whose question, time span, background) and the "How would you like to ask?"
  choice are gone, on `/` and `/pick`. Short tips under the box still flag yes/no, "when" and
  very short questions. The prompt and the draw are unchanged.
- **The show's cards stay under her hand.** The three cards are tossed lower, so none rises
  through the fortune teller's raised hand on its way to the table.
- **Every press of the glass is counted.** The anonymous `machine` count now goes up each time
  the fortune teller's glass is pressed, not once per visit. The other step counts are unchanged.
- **One theme.** The dark theme and the Theme button are gone; every page is the navy theme with
  its wood and brass boxes. A browser that had dark saved now shows navy.
- **Wood and brass throughout.** On the navy theme every box, banner and button on the site now
  wears the fortune-teller machine's dark wood, brass border and gold, as the front page's
  question box does. The page behind them stays navy, and the drawings and animations keep
  their navy ground, like pictures in a wooden frame. The journal how-to on `/start` was
  re-recorded to match. The dark theme is unchanged.
- **The save step matches the machine.** "Your cards are drawn", the step after Draw, now wears
  the front page question box's dark wood, brass border and gold buttons.
- **No second Wheel of Fortune.** The glass's show no longer deals Fortune, which already lies on
  her table in the painting.
- **Room for the slot's card.** The question box sits a little lower on the cabinet, and the
  card from the slot now comes nearly all the way out above it instead of being cut off.
- **The glass is only a show.** Pressing the fortune teller's glass now plays the three cards
  and stays on the page; it no longer starts a reading. Draw my cards starts the reading, as before. The
  card that slides from the slot at the end has a new back, the owner's gold sun and moons on
  midnight blue.
- **The cards deal themselves.** Pressing the glass now sends three cards off the deck on her
  table; they turn over in the air and land face up on the three in front of her, behind her
  fingers, before the ball flares and the card slides from the slot. The three faces are picked
  at random for show each time and are not the reading's cards, which are drawn afterwards.
- **The link preview shows the machine.** The image shown when the site is shared is now the
  front page's fortune-teller booth, with "What would you like to know?" across its foot, in
  place of the three fanned cards.
- **The fortune teller draws.** Pressing the machine's glass draws the cards: the crystal ball
  flares, a face-down card slides out of the Your Fortunes slot, then the reading starts.
  Without JavaScript, mid-wizard or with reduced motion it simply draws (or moves on a step).
- **Counting the form's steps.** Where the visit counter is on, the front page's form tells
  Umami which steps a visit reaches (More choices, each wizard step, a missing significator,
  Draw), so the owner can see where people stop. Only the spread number and whether a question
  was typed go with them, never the question, seed or cards. `/method` says so.
- **Three cards again for a first visit.** The default was the Full Opening of the Key for a
  day; it is back to a gentle three-card reading. More choices still opens every spread.
- **How a reading goes, under the question box.** The three steps (ask your question and draw,
  save the prompt, attach it in your AI) are back, at the foot of the box on the front page.
- **Save your reading first.** Straight after Draw, the report opens on one plain step:
  **Save your reading for your AI**, how to attach the file in an AI chat, then **See my report**
  (or **Skip for now**). The file is now named `my_tarot_reading_for_ai_<seed>.md`.
- **A shorter headline.** The start page asks "What would you like to know?" in place of "What
  is it that I would really like to know?", and the "Reframed question" window that opened on
  hover is gone.
  The link-preview image (`og-image.jpg`) asks the same shorter question.
- **Reading pace note.** `/start` asks visitors to let the cards set how many readings a week
  they do. Plain text; nothing counts readings.
- **The fortune-teller machine.** The front page is now a picture of a carnival tarot
  fortune-teller machine (made with Google Gemini), with the question box resting on the
  machine's lower cabinet: just the box, **Draw my cards** beside **More choices**, and "Or pick the cards
  by hand". The headline, intro text, the 1-2-3 steps, the reading-pace line, the "Start here"
  and sample links are gone from the front page (Start here is still in the footer), and the
  Tree of Life animation moves, small, to the very foot of the page.
- **A glowing crystal ball.** On the front page the fortune teller's crystal ball glows now and
  then. It stays still for visitors who ask their device for reduced motion.
- **Navy and gold.** The default theme is now navy with gold headings and links, matching the
  Thoth Hub, in place of the green. The animations, the link-preview image, the report's
  drawings and the error page follow it; the dark theme is unchanged.
  The journal how-to recording on `/start` was re-recorded in the navy theme too.

## 1.0 (December 2026)

The first settled version of [tarotthoth.com](https://tarotthoth.com). Version 1.0 is smaller than the
engine it came from on purpose: one method (Crowley's Thoth, read with Book T) explained well, a
front page a newcomer can finish in a minute, and a prompt that never needs trimming.

### What the site does

- **Draws a Thoth reading from a seed you can repeat.** The same seed and settings give the same
  cards on the web and in the `ootk` command line. The shuffle and the draw order are unchanged
  from before 1.0.
- **Does the table work.** Elemental dignities (Book T), aspects on each spread's own layout, and
  each card's Liber 777 correspondences: Hebrew letter, Tree of Life path or Sephira, the four
  colour scales, the Yetziratic title, Golden Dawn titles, and the decan angels and dates.
- **Spreads from one card to the whole Opening of the Key.** One card, the Triad and the other
  short spreads, the Celtic Cross, a Relationship spread, two rows of three, the four-operation
  Full Opening of the Key (spread 12), and Book T's own Opening of the Key with its counting and
  pairing (spread 13).
- **Writes one prompt for your AI.** Every prompt has the same ten parts, ends on a line that
  shows whether it arrived whole, and asks the AI to restate your question and answer it as a
  possibility, not a certainty.
- **Shows the reading.** A report with drawings of each operation, card details, share links that
  never carry your question, `/maps` (the Tree of Life, the Cube of Space, the decans, the
  Platonic solids), the 78 card pages, and an optional private, encrypted reading journal.
- **Teaches by example.** Start here, How it works and the README all walk through the same
  three-card reading on seed 12345, and tests hold each one to what the engine really draws.
  Every caveat sits in one Limits section on How it works.

### What was cut, and why

Old share links and saved readings that used anything below still open, rebuilt the 1.0 way
with the same cards, and say in one line that they were first drawn with a retired option.

- **The four macro frameworks and Auto** (Divine Light Flow, Soul Formation, Life Path,
  Post-Mortem Return). Nearly every reading left it on Auto, which picked the same lens almost
  every time, and a lens changed only one line of the prompt.
- **The Golden Dawn and French/Egyptian mappings.** Thoth matches the cards the site reads, and
  one mapping is one path to keep correct. The prompt still gives the Golden Dawn letter beside
  the Thoth one where the two differ. The French columns were dropped from the database.
- **The prompt-part switches, the seven extra prompt layers and auto-trim.** The switches and
  layers (geomantic figures, Platonic solids, the Cube of Space, every wheel aspect, statistics,
  gods, court hexagrams) were used almost only for research. Without them no prompt comes near
  the length where some AIs stop reading, so nothing needs trimming. The report and `/maps` keep
  the figures, gods, hexagrams, cube and solids, and `ootk --without` stays for research.
- **Spreads 5 and 8-11 off the menu.** Spreads 8-11 were single operations of the Opening of
  the Key, which spread 12 already runs together; spread 5 was rarely chosen. Their old
  readings still open.
- **Card of the day.** Its pages were visited mostly by crawlers. `/today` and `/day/<date>` go
  to the 78 card pages.
- **The Library page**, folded into Start here (its glossary and further reading). `/library`
  and `/history` redirect there.
- **Testimonials**, the terminal report viewer (`scripts/view_output.py`, with its `rich`
  dependency) and an unused background image. Nothing used them.
- **Two empty parts of the prompt**: a note left over from when there were several mappings,
  and an angles section that, for spreads whose pairs make no angles, only said so.

### Behind the scenes

- `web.py` split into route modules (`src/ootk/routes/`), with no change in behaviour.
- `/admin/stats` for the owner: counts only, week by week; whether shuffled draws come up as
  often as a fair shuffle gives; and error pages since the last restart.
- Visits to public pages counted with Umami, without cookies, and never on reading, report,
  journal, contact or admin pages.
- Backup and restore steps in SECURITY.md.
- A test pins the card tables to Liber 777 and Book T, and lists the few differences kept on
  purpose (two colour wordings, some Yetziratic title wordings, and how a card between two
  contrary cards is scored).
- The AI research scripts moved to `research/` with a README. The README is under 200 lines,
  with the full detail in `docs/reference.md`.
