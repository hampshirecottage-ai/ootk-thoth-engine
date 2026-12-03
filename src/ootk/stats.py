"""The sums behind the owner's /admin/stats page: whether the cards drawn on the site come up
as often as a fair shuffle says they should, and whether the card tables in memory look whole.

Counts only: nothing here sees a question, a seed or who drew what.
"""
import math
import re

SUITS = ("Trumps", "Wands", "Cups", "Swords", "Disks")
DECK_SIZE = 78
# Only below this is a difference called unusual. The page is looked at every week, so the bar is
# stricter than the usual 0.05: at 0.05 a fair shuffle would be flagged about once in 20 looks.
UNUSUAL_P = 0.01
# A chi-square test needs about five expected draws in each box before its answer means much.
MIN_EXPECTED = 5
SHOWN = 5                         # most- and least-drawn cards listed

_SUIT = re.compile(r"\bof (Wands|Cups|Swords|Disks)\b")


def suit_of(title: str) -> str:
    """'Trumps' for a Major, else the suit named in the title ('2 of Wands - Dominion')."""
    m = _SUIT.search(title)
    return m[1] if m else "Trumps"


def chi_square_p(x: float, df: int) -> float:
    """The chance of a chi-square of `x` or more with `df` degrees of freedom when nothing is
    wrong. Exact for even `df`; the Wilson-Hilferty normal approximation (good to about two
    decimal places at these sizes) for odd `df`. Standard library only."""
    if x <= 0:
        return 1.0
    if df % 2 == 0:
        term = total = 1.0
        for i in range(1, df // 2):
            term *= (x / 2) / i
            total += term
        return min(1.0, math.exp(-x / 2) * total)
    k = 2 / (9 * df)
    z = ((x / df) ** (1 / 3) - (1 - k)) / math.sqrt(k)
    return 0.5 * math.erfc(z / math.sqrt(2))


def _test(observed, expected):
    """(chi-square, df, p), or None when some box expects fewer than MIN_EXPECTED draws."""
    if not expected or min(expected) < MIN_EXPECTED:
        return None
    x = sum((o - e) ** 2 / e for o, e in zip(observed, expected))
    df = len(expected) - 1
    return {"chi2": x, "df": df, "p": chi_square_p(x, df), "unusual": chi_square_p(x, df) < UNUSUAL_P}


def against_chance(readings, deck_titles):
    """How often each card and suit came up in `readings` against what a fair shuffle gives.

    `readings` are dicts with `titles` (the cards drawn, in order) and `significator` (the
    reading's significator label). A pinned significator is placed, not drawn, and the other
    cards come from the remaining 77, so it is left out of that reading's draws and its
    expected share goes to the other 77. Draws within one reading are without replacement,
    which makes the counts a little steadier than the test assumes: if anything, it is slow
    to call something unusual."""
    deck = list(deck_titles)
    observed = dict.fromkeys(deck, 0)
    expected = dict.fromkeys(deck, 0.0)
    draws = 0
    for r in readings:
        sig = r.get("significator") if r.get("significator") in observed else None
        drawn = [t for t in r.get("titles") or () if t in observed and t != sig]
        if not drawn:
            continue
        share = len(drawn) / (len(deck) - (1 if sig else 0))
        for t in deck:
            if t != sig:
                expected[t] += share
        for t in drawn:
            observed[t] += 1
        draws += len(drawn)

    suits = []
    for suit in SUITS:
        titles = [t for t in deck if suit_of(t) == suit]
        o, e = sum(observed[t] for t in titles), sum(expected[t] for t in titles)
        suits.append({"suit": suit, "drawn": o, "expected": e,
                      "difference": (o - e) / e if e else 0.0})

    def row(t):
        e = expected[t]
        return {"title": t, "drawn": observed[t], "expected": e, "ratio": observed[t] / e if e else 0.0}

    ranked = sorted((row(t) for t in deck), key=lambda c: (-c["ratio"], c["title"]))
    return {
        "readings": sum(1 for r in readings if r.get("titles")),
        "draws": draws,
        "suits": suits,
        "suit_test": _test([s["drawn"] for s in suits], [s["expected"] for s in suits]),
        "card_test": _test([observed[t] for t in deck], [expected[t] for t in deck]),
        "most": ranked[:SHOWN],
        "least": list(reversed(ranked[-SHOWN:])) if draws else [],
    }


# What every card in the tables needs for a reading to be right.
NEEDED = ("attribution", "key_scale", "hebrew_letter", "king_scale_color")


def deck_problems(deck, rows):
    """Plain sentences about anything missing from the card tables in memory, or []."""
    problems = []
    if len(deck) != DECK_SIZE:
        problems.append(f"The deck has {len(deck)} cards, not {DECK_SIZE}.")
    missing = [c["title"] for c in deck if c["title"] not in rows]
    if missing:
        problems.append(f"{len(missing)} card(s) have no correspondences: {', '.join(missing[:5])}.")
    for field in NEEDED:
        empty = [t for t, r in rows.items() if r.get(field) in (None, "", "...")]
        if empty:
            problems.append(f"{len(empty)} card(s) have no {field.replace('_', ' ')}: {', '.join(empty[:5])}.")
    return problems
