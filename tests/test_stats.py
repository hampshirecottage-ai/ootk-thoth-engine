"""The sums behind /admin/stats (ootk.stats) and the page itself."""
import math

import pytest

from ootk import stats

DECK = ([f"{n} - Trump {n}" for n in range(22)]
        + [f"{r} of {s}" for s in ("Wands", "Cups", "Swords", "Disks")
           for r in ("Ace", "2", "3", "4", "5", "6", "7", "8", "9", "10", "Knight", "Queen", "Prince", "Princess")])


def test_suit_of_reads_the_title():
    assert stats.suit_of("2 of Wands - Dominion") == "Wands"
    assert stats.suit_of("Princess of Disks") == "Disks"
    assert stats.suit_of("XIII - Death") == "Trumps" and stats.suit_of("0 - The Fool") == "Trumps"
    assert sum(stats.suit_of(t) == "Trumps" for t in DECK) == 22 and len(DECK) == 78


@pytest.mark.parametrize("x,df,p", [
    (9.488, 4, 0.05), (13.277, 4, 0.01), (0.0, 4, 1.0), (2.0, 2, math.exp(-1)),
    (98.48, 77, 0.05), (110.9, 77, 0.0066),
])
def test_chi_square_p_matches_the_tables(x, df, p):
    assert stats.chi_square_p(x, df) == pytest.approx(p, abs=0.002)


def test_a_fair_spread_of_draws_is_not_unusual():
    readings = [{"titles": DECK[i:i + 3], "significator": ""} for i in range(0, 78, 3)] * 10
    result = stats.against_chance(readings, DECK)
    assert result["readings"] == 260 and result["draws"] == 780
    assert all(s["drawn"] == pytest.approx(s["expected"]) for s in result["suits"])
    assert result["card_test"]["p"] == pytest.approx(1.0) and not result["card_test"]["unusual"]
    assert not result["suit_test"]["unusual"]


def test_one_card_drawn_far_too_often_is_unusual():
    readings = [{"titles": [DECK[0]], "significator": ""}] * 400 + [{"titles": [t], "significator": ""} for t in DECK] * 6
    result = stats.against_chance(readings, DECK)
    assert result["card_test"]["unusual"] and result["suit_test"]["unusual"]
    assert result["most"][0]["title"] == DECK[0] and result["most"][0]["drawn"] == 406


def test_a_placed_significator_is_left_out_and_its_share_goes_to_the_rest():
    sig = "Queen of Cups"
    result = stats.against_chance([{"titles": [sig, DECK[0], DECK[1]], "significator": sig}], DECK)
    assert result["draws"] == 2
    expected = {c["title"]: c["expected"] for c in result["most"] + result["least"]}
    cups = next(s for s in result["suits"] if s["suit"] == "Cups")
    assert cups["drawn"] == 0 and cups["expected"] == pytest.approx(13 * 2 / 77)
    assert sum(s["expected"] for s in result["suits"]) == pytest.approx(2)
    assert expected.get(sig, 0) == 0


def test_too_few_draws_give_no_verdict():
    result = stats.against_chance([{"titles": DECK[:5], "significator": ""}], DECK)
    assert result["card_test"] is None and result["suit_test"] is None
    assert stats.against_chance([], DECK)["draws"] == 0


def test_deck_problems_names_what_is_missing():
    rows = {t: {"attribution": "x", "key_scale": 1, "hebrew_letter": "x", "king_scale_color": "x"} for t in DECK}
    deck = [{"title": t} for t in DECK]
    assert stats.deck_problems(deck, rows) == []
    rows[DECK[3]]["attribution"] = ""
    del rows[DECK[4]]
    found = stats.deck_problems(deck[:-1], rows)
    assert "77 cards, not 78" in found[0] and DECK[4] in found[1] and "no attribution" in found[2]

