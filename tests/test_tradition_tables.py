"""The card tables checked against the sources: Liber 777 (1909) and Book T.

Liber 777 columns XV-XVIII (the four colour scales), XIII (the Yetziratic titles of the 32 Paths),
CXXXIII-CXXXVI (the decans of the small cards) and LXXI-LXXIV (the courts' zodiac spans), and
Book T's friendly and contrary elements. The cards come from tests/fixtures/reference_cards.json,
which test_db_integration holds to database/schema.sql.

Where the tables part from the sources on purpose, the difference is written down in KEPT_* below,
as the owner decided in December 2026 ("leave them"). A new difference fails the test; fixing a
kept one means taking it out of KEPT_* in the same PR.
"""
import json
import re
from pathlib import Path

from ootk.analysis import card_is_dignified
from ootk.rules import element_dignity

ROWS = json.loads((Path(__file__).parent / "fixtures" / "reference_cards.json").read_text())["rows"]

# Liber 777 by key-scale row: (Yetziratic title, King, Queen, Prince/Emperor, Princess/Empress).
# From the archive.org transcription of 777 Revised, which reproduces the 1909 tables; two plain
# typos in it are put right ("pinksh", and "rose of cerise" for "rose or cerise").
LIBER_777 = {
    1: ("Admirable or Hidden Intelligence", "Brilliance", "White brilliance", "White brilliance", "White flecked gold"),
    2: ("Illuminating Intelligence", "Pure soft blue", "Grey", "Blue pearl grey, like mother-of-pearl",
        "White, flecked red, blue, and yellow"),
    3: ("Sanctifying Intelligence", "Crimson", "Black", "Dark brown", "Grey flecked pink"),
    4: ("Measuring Cohesive or Receptacular Intelligence", "Deep violet", "Blue", "Deep purple", "Deep azure flecked yellow"),
    5: ("Radical Intelligence", "Orange", "Scarlet red", "Bright scarlet", "Red flecked black"),
    6: ("Intelligence of the Mediating Influence", "Clear pink rose", "Yellow (gold)", "Rich salmon", "Gold amber"),
    7: ("Occult or Hidden Intelligence", "Amber", "Emerald", "Bright yellow green", "Olive flecked gold"),
    8: ("Absolute or Perfect Intelligence", "Violet purple", "Orange", "Red-russet", "Yellow-brown flecked white"),
    9: ("Pure or Clear Intelligence", "Indigo", "Violet", "Very dark purple", "Citrine flecked azure"),
    10: ("Resplendent Intelligence", "Yellow", "Citrine, olive, russet, and black", "As Queen scale, but flecked with gold",
         "Black rayed yellow"),
    11: ("Scintillating Intelligence", "Bright pale yellow", "Sky blue", "Blue emerald green", "Emerald flecked gold"),
    12: ("Intelligence of Transparency", "Yellow", "Purple", "Grey", "Indigo rayed violet"),
    13: ("Uniting Intelligence", "Blue", "Silver", "Cold pale blue", "Silver rayed sky-blue"),
    14: ("Illuminating Intelligence", "Emerald green", "Sky blue", "Early spring green",
         "Bright rose or cerise rayed pale yellow"),
    15: ("Constituting Intelligence", "Scarlet", "Red", "Brilliant flame", "Glowing red"),
    16: ("Triumphal or Eternal One", "Red orange", "Deep indigo", "Deep warm olive", "Rich brown"),
    17: ("Disposing One", "Orange", "Pale Mauve", "New yellow leather", "Reddish grey inclined to mauve"),
    18: ("Intelligence of the House of Influence", "Amber", "Maroon", "Rich bright russet", "Dark greenish brown"),
    19: ("Intelligence of all the Activities of the Spiritual Being", "Yellow, greenish", "Deep purple", "Grey",
         "Reddish amber"),
    20: ("Intelligence of Will", "Green, yellowish", "Slate grey", "Green grey", "Plum colour"),
    21: ("Intelligence of Conciliation", "Violet", "Blue", "Rich purple", "Bright blue rayed yellow"),
    22: ("Faithful Intelligence", "Emerald green", "Blue", "Deep blue-green", "Pale green"),
    23: ("Stable Intelligence", "Deep blue", "Sea-green", "Deep olive-green", "White flecked purple"),
    24: ("Imaginative Intelligence", "Green blue", "Dull brown", "Very dark brown", "Livid indigo brown (like a black beetle)"),
    25: ("Intelligence of Probation or Tentative One", "Blue", "Yellow", "Green", "Dark vivid blue"),
    26: ("Renovating Intelligence", "Indigo", "Black", "Blue black", "Cold dark grey near black"),
    27: ("Exciting Intelligence", "Scarlet", "Red", "Venetian red", "Bright red rayed azure or orange"),
    28: ("Natural Intelligence", "Violet", "Sky blue", "Blueish mauve", "White tinged purple"),
    29: ("Corporeal Intelligence", "Crimson (ultra violet)", "Buff, flecked silver-white", "Light translucent pinkish brown",
         "Stone colour"),
    30: ("Collecting Intelligence", "Orange", "Gold yellow", "Rich amber", "Amber rayed red"),
    31: ("Perpetual Intelligence", "Glowing orange scarlet", "Vermillion", "Scarlet, flecked gold",
         "Vermillion flecked crimson & emerald"),
    32: ("Administrative Intelligence", "Indigo", "Black", "Blue black", "Black rayed blue"),
}
SCALES = ("king_scale_color", "queen_scale_color", "prince_scale_color", "princess_scale_color")

# Kept on purpose: the two Princess-scale colours whose wording differs from 777, by row...
KEPT_COLOURS = {
    (14, "princess_scale_color"): "Bright rose or cerise, rayed pale green",       # 777: rayed pale yellow
    (27, "princess_scale_color"): "Bright red, rayed azure or emerald",            # 777: azure or orange
}
# ...and the Yetziratic titles worded differently from 777, with the same meaning (18 cards on 6 rows).
KEPT_TITLES = {
    7: "Hidden (Occult) Intelligence",
    8: "Absolute (Perfect) Intelligence",
    9: "Pure (Clear) Intelligence",
    16: "Triumphal or Eternal Intelligence",
    17: "Disposing Intelligence",
    25: "Intelligence of Probation (Tentative)",
}


def same_words(a, b):
    """Equal once case, punctuation and the spellings bluish/blueish and vermilion/vermillion
    are set aside: the wording-only differences that change nothing."""
    def norm(s):
        s = s.lower().replace("&", "and").replace("blueish", "bluish").replace("vermillion", "vermilion")
        return " ".join(re.sub(r"[^a-z0-9 ]", " ", s).split())
    return norm(a) == norm(b)


def test_colour_scales_follow_liber_777_except_the_two_kept():
    found = {}
    for title, row in ROWS.items():
        source = LIBER_777[row["colour_key_scale"]]
        for scale, theirs in zip(SCALES, source[1:]):
            if not same_words(row[scale], theirs):
                found[(row["colour_key_scale"], scale)] = row[scale]
    assert found == KEPT_COLOURS


def test_yetziratic_titles_follow_liber_777_except_the_kept_wordings():
    found = {}
    for title, row in ROWS.items():
        theirs = LIBER_777[row["title_key_scale"]][0]
        if not same_words(row["yetziratic_title"], theirs):
            found.setdefault(row["title_key_scale"], set()).add(row["yetziratic_title"])
    assert found == {key: {words} for key, words in KEPT_TITLES.items()}
    assert sum(ROWS[t]["title_key_scale"] in KEPT_TITLES for t in ROWS) == 18


def test_the_emperor_and_star_swap_letters_not_signs():
    """Liber 777's note on the swap: the colours stay with the sign, the title goes with the letter."""
    emperor, star = ROWS["IV - The Emperor"], ROWS["XVII - The Star"]
    assert (emperor["colour_key_scale"], emperor["title_key_scale"]) == (15, 28)   # Aries colours, Tzaddi's title
    assert (star["colour_key_scale"], star["title_key_scale"]) == (28, 15)         # Aquarius colours, Heh's title
    assert emperor["king_scale_color"] == "Scarlet" and emperor["yetziratic_title"] == "Natural Intelligence"
    assert star["king_scale_color"] == "Violet" and star["yetziratic_title"] == "Constituting Intelligence"


def test_small_cards_sit_in_the_decans_777_gives():
    """Columns CXXXIII-CXXXVI: the 2 to 10 of each suit, three to a sign, planets in Chaldean order."""
    suits = {
        "Wands": (["Aries"] * 3 + ["Leo"] * 3 + ["Sagittarius"] * 3,
                  ["Mars", "Sun", "Venus", "Saturn", "Jupiter", "Mars", "Mercury", "Moon", "Saturn"]),
        "Cups": (["Cancer"] * 3 + ["Scorpio"] * 3 + ["Pisces"] * 3,
                 ["Venus", "Mercury", "Moon", "Mars", "Sun", "Venus", "Saturn", "Jupiter", "Mars"]),
        "Swords": (["Libra"] * 3 + ["Aquarius"] * 3 + ["Gemini"] * 3,
                   ["Moon", "Saturn", "Jupiter", "Venus", "Mercury", "Moon", "Jupiter", "Mars", "Sun"]),
        "Disks": (["Capricorn"] * 3 + ["Taurus"] * 3 + ["Virgo"] * 3,
                  ["Jupiter", "Mars", "Sun", "Mercury", "Moon", "Saturn", "Sun", "Venus", "Mercury"]),
    }
    checked = 0
    for title, row in ROWS.items():
        m = re.match(r"(\d+) of (\w+)", title)
        if m:
            signs, planets = suits[m[2]]
            n = int(m[1])
            assert row["attribution"] == f"{planets[n - 2]} in {signs[n - 2]}", title
            checked += 1
    assert checked == 36


def test_court_cards_rule_the_spans_777_gives():
    """Columns LXXI-LXXIV, in Thoth names: 777's King or Lord is the Knight."""
    spans = {
        "Knight of Wands": "20° Scorpio to 20° Sagittarius", "Queen of Wands": "20° Pisces to 20° Aries",
        "Prince of Wands": "20° Cancer to 20° Leo",
        "Knight of Cups": "20° Aquarius to 20° Pisces", "Queen of Cups": "20° Gemini to 20° Cancer",
        "Prince of Cups": "20° Libra to 20° Scorpio",
        "Knight of Swords": "20° Taurus to 20° Gemini", "Queen of Swords": "20° Virgo to 20° Libra",
        "Prince of Swords": "20° Capricorn to 20° Aquarius",
        "Knight of Disks": "20° Leo to 20° Virgo", "Queen of Disks": "20° Sagittarius to 20° Capricorn",
        "Prince of Disks": "20° Aries to 20° Taurus",
    }
    for title, span in spans.items():
        assert ROWS[title]["attribution"].endswith(span), title


def test_elements_are_friendly_and_contrary_as_book_t_says():
    """Book T: "Swords are inimical to Pentacles; Wands to Cups. Swords are friendly with Cups and
    Wands; Wands are friendly with Swords and Pentacles." """
    score = lambda a, b: element_dignity(a, b)[0]
    assert score("Air", "Earth") == score("Fire", "Water") == -2
    assert score("Air", "Water") == score("Air", "Fire") == score("Fire", "Earth") == score("Water", "Earth") == 1
    for e in ("Fire", "Water", "Air", "Earth"):
        assert score(e, e) == 2


def test_kept_difference_a_card_between_two_contraries_adds_up_its_pairs():
    """Book T says a card between two that are contrary to each other "is not much affected by
    either". OOTK adds up the card's pair scores instead, as /method's Limits section says, so an
    Air card between Fire and Water is well dignified (+1 and +1). Changing this changes the prompt."""
    fire_air, air_water = element_dignity("Fire", "Air")[0], element_dignity("Air", "Water")[0]
    pairs = [{"from_index": 0, "to_index": 1, "score": fire_air},
             {"from_index": 1, "to_index": 2, "score": air_water}]
    assert (fire_air, air_water) == (1, 1) and card_is_dignified(1, pairs)
