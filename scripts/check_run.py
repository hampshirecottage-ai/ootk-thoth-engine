#!/usr/bin/env python3
"""Sanity-checks a saved OOTK 4-operation (spread 12) run against the fixes made so far.

Usage:
    ootk --spread 12 --seed 12345 --layout full \
        --significator "Knight of Swords" --topic "Is everything working correctly?" | tee run.txt
    python scripts/check_run.py run.txt

Exits 0 if every check passes, 1 otherwise. WARN lines are known data gaps, not failures.
"""
import re
import sys
from collections import Counter

# Operation ranges for spread 12: Key (15), Houses (12), Zodiac (12), Decans (36).
OPS = {1: (1, 15), 2: (16, 27), 3: (28, 39), 4: (40, 75)}
# The prompt lists only the oppositions on each wheel: the positions straight across from each other.
EXPECTED_ASPECT_PAIRS = {2: 6, 3: 6, 4: 18}
# Op 1 scores its named pairs (2-3, 4-5, ... 12-13) and the significator with 14 and 15.
OP1_PAIRS = [(2, 3), (4, 5), (6, 7), (8, 9), (10, 11), (12, 13), (1, 14), (1, 15)]
RING_ASPECTS = {"Opposition"}
SECTION_TITLES = {
    "cards": "CARD-BY-CARD", "elements": "ELEMENTAL VECTOR", "dignity": "PAIRWISE ELEMENTAL DIGNITY",
    "spatial": "SPATIAL & GEOMETRIC", "instructions": "SYNTHESIS & INTERPRETATION",
}

results = []  # (status, label, detail)


def check(ok, label, detail=""):
    results.append(("PASS" if ok else "FAIL", label, detail))
    return ok


def warn(label, detail=""):
    results.append(("WARN", label, detail))


def op_of(pos):
    for n, (a, b) in OPS.items():
        if a <= pos <= b:
            return n
    return None


def main(path):
    text = open(path, encoding="utf-8").read()
    lines = text.splitlines()

    # ---------- draw log ----------
    draws = []
    pinned = None
    for ln in lines:
        m = re.match(r"^--> (PRNG Auto-Drawn|Significator \(pinned\)): (.+)$", ln)
        if m:
            draws.append(m.group(2).strip())
            if m.group(1).startswith("Significator"):
                pinned = m.group(2).strip()
    check(len(draws) == 75, "75 cards drawn", f"found {len(draws)}")
    check(pinned is not None, "significator pinned at Position 1",
          f"pinned: {pinned}" if pinned else "no 'Significator (pinned)' line found")
    check(bool(draws) and pinned == draws[0], "pinned card is Position 1")
    # Each operation reshuffles the whole deck, so a card may repeat across operations but
    # never inside one.
    twice = [f"Op {n}: {c}" for n, (lo, hi) in OPS.items()
             for c, k in Counter(draws[lo - 1:hi]).items() if k > 1]
    check(not twice, "no card drawn twice within an operation", ", ".join(twice))
    if pinned:
        check(draws[:15].count(pinned) == 1, "significator appears once in Op 1",
              f"{draws[:15].count(pinned)}x")

    # ---------- header ----------
    m = re.search(r"\*\*Significator:\*\* (.+)", text)
    check(bool(m) and m.group(1).strip() == pinned, "header significator matches Position 1",
          f"header: {m.group(1).strip() if m else None}")

    # ---------- split sections ----------
    # Sections are found by their heading, so the checks don't depend on the prompt's order.
    parts = re.split(r"\n## \d\. ", text)
    sections = {}
    for body in parts[1:]:
        kind = next((k for k, title in SECTION_TITLES.items() if body.startswith(title)), None)
        if kind:
            sections[kind] = body
    for kind in SECTION_TITLES:
        check(kind in sections, f"{kind} section present")
    if not all(k in sections for k in SECTION_TITLES):
        return report()      # the checks below need every section; say which are missing

    # ---------- elements ----------
    elems = {}
    for e, c in re.findall(r"\* \*\*(\w+)\s*\*\*:[^\d\n]*(\d+) \(", sections["elements"]):
        elems[e] = int(c)
    check(sum(elems.values()) == 75, "element counts sum to 75", str(elems))
    check(elems.get("Spirit", 0) == 0, "Spirit bucket is empty (no unparsed Majors)",
          f"Spirit = {elems.get('Spirit')}")

    # ---------- dignity ----------
    s4 = sections["dignity"]
    check(len(re.findall(r"^\*\*Operation \d", s4, re.M)) == 4, "dignity section has 4 operation headings")
    pairs = [(int(a), int(b)) for a, b in
             re.findall(r"^\* \*\*Pos (\d+) \(.*\) <-> Pos (\d+) \(.*\)\*\*: `Score", s4, re.M)]
    # Op 1's heap pairs (8), then neighbours within each wheel (11 + 11 + 35) plus the pair that
    # closes each full ring (houses, signs, decans): 27<->16, 39<->28, 75<->40.
    ring_closures = {(hi, lo) for n, (lo, hi) in OPS.items() if n in EXPECTED_ASPECT_PAIRS}
    check(len(pairs) == 68, "68 dignity pairs (8 heap pairs + 57 neighbours + 3 ring closures)",
          f"found {len(pairs)}")
    check([p for p in pairs if op_of(p[0]) == 1] == OP1_PAIRS, "Op 1 scores its named pairs")
    wheel = [p for p in pairs if op_of(p[0]) != 1]
    check(all(b == a + 1 or (a, b) in ring_closures for a, b in wheel),
          "wheel dignity pairs are neighbours or ring closures",
          str([p for p in wheel if p[1] != p[0] + 1 and p not in ring_closures][:5]))
    crossing = [(a, b) for a, b in pairs if op_of(a) != op_of(b)]
    check(not crossing, "no dignity pair crosses an operation boundary", str(crossing[:5]))

    # ---------- spatial ----------
    s5 = sections["spatial"]
    check("No spatial layout" not in s5, "spatial section is populated")
    seg_text = {}
    segs = re.split(r"^\*\*Operation (\d):[^\n]*\*\*\n", s5, flags=re.M)
    for i in range(1, len(segs) - 1, 2):
        seg_text[int(segs[i])] = segs[i + 1]
    check(sorted(seg_text) == [1, 2, 3, 4], "spatial section has 4 operation headings", str(sorted(seg_text)))

    if 1 in seg_text:
        check("A heap is not a wheel" in seg_text[1] and "Spatial Distance" not in seg_text[1],
              "Op 1 says once that a heap has no angles")
    for n, expected in EXPECTED_ASPECT_PAIRS.items():
        t = seg_text.get(n, "")
        ring = [(int(a), int(b)) for a, b in
                re.findall(r"^\* Pos (\d+) \(.*\) <-> Pos (\d+) \(", t, re.M)]
        check(len(ring) == expected, f"Op {n} has {expected} aspect pairs", f"found {len(ring)}")
        lo, hi = OPS[n]
        check(all(lo <= a <= hi and lo <= b <= hi for a, b in ring), f"Op {n} aspect pairs stay inside the operation")
        groups = set(re.findall(r"^_(\w+) \(", t, re.M))
        check(groups == RING_ASPECTS, f"Op {n} lists its oppositions", str(sorted(groups)))

    # ---------- per-card blocks ----------
    blocks = re.split(r"^### Position (\d+): ", sections["cards"], flags=re.M)
    cards = {}
    for i in range(1, len(blocks) - 1, 2):
        cards[int(blocks[i])] = blocks[i + 1]
    check(len(cards) == 75, "75 card blocks in the cards section", f"found {len(cards)}")

    drawn_in_s6 = [re.search(r"- \*\*Card Drawn\*\*: (.+)", b).group(1).strip() for _, b in sorted(cards.items())
                   if re.search(r"- \*\*Card Drawn\*\*: (.+)", b)]
    check(drawn_in_s6 == draws, "cards section order matches the draw log")

    # ---------- known data gaps (not failures) ----------
    dots = len(re.findall(r"- \*\*Attribution\*\*: \.\.\.$", sections["cards"], re.M))
    check(dots == 0, "no card shows '...' as attribution", f"{dots} card(s)")

    return report()


def report():
    """Prints every check and returns the number that failed."""
    width = max(len(r[1]) for r in results)
    for status, label, detail in results:
        print(f"[{status}] {label.ljust(width)}  {detail}".rstrip())
    fails = sum(1 for r in results if r[0] == "FAIL")
    warns = sum(1 for r in results if r[0] == "WARN")
    print(f"\n{len(results) - fails - warns} passed, {fails} failed, {warns} warnings")
    return fails


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python check_run.py run.txt")
    sys.exit(1 if main(sys.argv[1]) else 0)
