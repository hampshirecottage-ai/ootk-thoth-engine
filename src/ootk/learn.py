"""Learn the Opening of the Key: one fixed Book T reading, worked through operation by operation.

A Garden experiment (December 2026), on while web.GARDEN_LEARN_KEY is True. The page is built
from the engine's own run of the reading below (book_t.opening_of_the_key on the real deck), so
every pile, count and pair it shows is what the site draws for that link. Nothing here scores or
draws differently: it only arranges what book_t returns.
"""
from ootk import book_t
from ootk.shuffle import resolve_significator
from ootk.visual import short_card_name

# The worked reading: a work question, the form's own suggestion of where the Significator should
# fall for it (book_t.SUBJECTS "work"), and the Knight of Swords, the README's example significator.
QUESTION = "Will the new job work out?"
SEED = "12345"
SIGNIFICATOR = "Knight of Swords"
SUBJECT = "work"

# What each operation does, in the words How it works uses.
DOING = {
    1: "The deck is cut into four packs, Yod, Heh, Vav and Heh final: work, love, trouble and money.",
    2: "A fresh shuffle, dealt one card at a time into twelve stacks, one for each astrological house.",
    3: "Another fresh shuffle, dealt into twelve stacks again, this time one for each sign of the zodiac.",
    4: "Another fresh shuffle. The Significator and the 36 cards after it in the deck form a ring: one "
       "card for each decan of the zodiac.",
    5: "A last fresh shuffle, dealt into ten packs laid out as the Sephiroth of the Tree of Life.",
}
TITLES = {1: "The four packs", 2: "The twelve houses", 3: "The twelve signs", 4: "The ring of 36",
          5: "The ten Sephiroth"}


def expect_text():
    """The worked reading's expected places as `--expect` text, from the form's suggestion."""
    s = next(s for s in book_t.SUBJECTS if s["key"] == SUBJECT)
    return book_t.expect_from_parsed({"pack": s["pack"], "house": s["house"], "sign": s["sign"],
                                      "sephira": s["sephira"]})


def reading_link():
    """The share link that opens the full report of the worked reading (spread 13)."""
    from urllib.parse import urlencode
    return "/reading?" + urlencode({"seed": SEED, "spread": "13", "significator": SIGNIFICATOR,
                                    "expect": expect_text()})


def expected_places():
    """Where the Significator is looked for, in words, operation by operation."""
    e = book_t.parse_expect(expect_text())

    def either(op, pair):
        first, second = pair
        return book_t.place_name(op, first) + (f", or else {book_t.place_name(op, second)}"
                                               if second is not None else "")
    return [("Operation 1", book_t.place_name(1, e["pack"])),
            ("Operation 2", either(2, e["house"])),
            ("Operation 3", either(3, e["sign"])),
            ("Operation 5", book_t.SEPHIRA_NAMES[e["sephira"]])]


def walk_through(deck):
    """The five operations of the worked reading as the page shows them. Each step: what is done,
    where the Significator fell, the pile in reading order (the Significator first, then
    rightwards) with each card's count step, the count and the pairs in words."""
    sig = resolve_significator(deck, SIGNIFICATOR)
    ops = book_t.opening_of_the_key(deck, SEED, sig, book_t.parse_expect(expect_text()))
    book_t.positions(ops)                 # adds chain_at, stop_at and leftover_at to each operation
    steps = []
    for o in ops:
        pile, start, n = o["pile"], o["start"], len(o["pile"])
        ordered = [pile[(start + k) % n] for k in range(n)]
        order = {at: i + 1 for i, at in enumerate(o["chain_at"])}
        pairs = [((a - start) % n, (b - start) % n) for a, b in o["pairs"]]
        partner = {}
        for i, (a, b) in enumerate(pairs, 1):
            partner[a] = partner[b] = i
        cards = [{"title": c["title"], "name": short_card_name(c["title"]), "count": book_t.count_value(c),
                  "step": order.get(k), "pair": partner.get(k), "leftover": k == o["leftover_at"],
                  "significator": k == 0} for k, c in enumerate(ordered)]
        chain = [cards[k] for k in o["chain_at"]]
        steps.append({
            "op": o["op"], "title": TITLES[o["op"]], "doing": DOING[o["op"]],
            "place": book_t.place_name(o["op"], book_t._place_index(o)) if o["op"] != 4 else "the ring of 36",
            "status": book_t.status_line(o), "missed": o["status"] == "missed",
            "direction": o["direction"], "cards": cards, "chain": chain,
            "stop": None if o["stop_at"] is None else cards[o["stop_at"]],
            "pairs": [(cards[a], cards[b]) for a, b in pairs],
            "leftover": None if o["leftover_at"] is None else cards[o["leftover_at"]],
        })
    return steps
