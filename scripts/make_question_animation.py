"""Builds static/site/question-to-ai.svg, the animation of a whole first reading on the Start here
page (templates/start.html, "Your first reading, step by step").

One example question is typed into the question box, where a tip suggests asking how or what
instead of yes or no; the question is reworded; three cards are drawn; the save step that opens after Draw
saves it with "Save your reading for your AI"; and the file is attached in an AI with its + button.

The words on screen are the site's own: check_against_site() checks the labels against the
settings form (templates/_settings_fields.html), the tip against static/js/ask.js, the spread
against ootk.spreads and the save button against templates/report.html, so the animation fails
to build rather than drift if those change. No AI is named; the chat window is a plain "Your AI".

Same look as scripts/make_own_place_animation.py and reuses the keyframes of
scripts/make_aspects_animation.py. Pure SVG + CSS: no script. Visitors who ask for reduced
motion see the last scene, still. Run `python scripts/make_question_animation.py` after changing
anything here.
"""
import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_aspects_animation import keyframes  # noqa: E402,I001

from ootk import PROJECT_ROOT  # noqa: E402

OUT = PROJECT_ROOT / "static" / "site" / "question-to-ai.svg"

W, H = 160, 294
CREAM, INK, LINE, WARN = "#F3D79A", "#141A3C", "#AEB6E6", "#c0562a"
PX, PY, PW, PH = 8, 28, 144, 180     # the panel each scene is drawn in
FADE = 0.5

# The example: a yes/no question, the tip it gets, and the open question it becomes.
RAW = "Should I take the new job?"
YES_NO = "A yes/no question boxes every card into one answer. Try asking how or what instead."
QUESTION = "What is drawing me toward the new job, and what is holding me back?"
SPREAD = "3"
# The default three-card spread's positions, by the first word the report names them with,
# and example cards.
POSITIONS = ["Past", "Present", "Future"]
CARDS = [("6 W", "Victory"), ("VIII", "Adjustment"), ("XVII", "The Star")]
# The save step that opens straight after Draw (templates/report.html, #saveStep).
SAVE = "Save your reading for your AI"
PANEL = "Your cards are drawn"
LEDE = "Save your reading as one file, then give it to your AI to read."
FILE = "my_tarot_reading_for_ai_2026-11-07.md"


def check_against_site():
    from ootk.spreads import SPREADS, spread_positions
    import ootk.web as web
    fields = html.unescape((PROJECT_ROOT / "templates" / "_settings_fields.html").read_text(encoding="utf-8"))
    assert 'Question <span class="optional">(optional)</span>' in fields
    assert 'id="askHints"' in fields
    ask = (PROJECT_ROOT / "static" / "js" / "ask.js").read_text(encoding="utf-8")
    assert YES_NO in ask
    assert SPREAD in SPREADS and SPREAD in web.OFFERED_SPREADS
    names = spread_positions(SPREAD)
    assert len(names) == len(POSITIONS) and all(n.startswith(p) for n, p in zip(names, POSITIONS)), names
    report = (PROJECT_ROOT / "templates" / "report.html").read_text(encoding="utf-8")
    for s in (SAVE, PANEL, LEDE):
        assert s in report, f"not on the report page: {s!r}"
    assert "my_tarot_reading_for_ai_" in (PROJECT_ROOT / "static" / "js" / "report.js").read_text(encoding="utf-8")


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("'", "’")


def wrap(s, n):
    lines, cur = [], ""
    for word in s.split():
        if cur and len(cur) + 1 + len(word) > n:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    return lines + [cur] if cur else lines


class Scene:
    """Markup for one scene, with its own timed pieces, shown from t0 to t1."""

    def __init__(self, anim, k, t0, t1):
        self.anim, self.k, self.t0, self.t1, self.n = anim, k, t0, t1, 0
        self.parts = []

    def timed(self, markup, on, off=None, still=True):
        """Markup that fades in at t0 + on and stays to `off` (default the scene's end).
        `still` pieces show in the reduced-motion picture of the last scene."""
        cls = f"s{self.k}e{self.n}"
        self.n += 1
        self.anim.timed.append((cls, self.t0 + on, self.t1 if off is None else self.t0 + off, False))
        self.parts.append(f'<g class="e{" w" if still else ""} {cls}">{markup}</g>')

    def add(self, markup):
        self.parts.append(markup)

    def typed(self, x, y, s, on, cls="v", per=0.12, off=None, still=True):
        """Words appearing one at a time, as if typed: tspans of one text, so the spacing is the
        font's own. Their fill-opacity is animated, since opacity does not apply to a tspan."""
        words = s.split()
        spans = []
        for i, word in enumerate(words):
            c = f"s{self.k}e{self.n}"
            self.n += 1
            self.anim.typing.append((c, self.t0 + on + i * per, self.t1 if off is None else self.t0 + off, False))
            spans.append(f'<tspan class="ty {c}">{esc(word)}{" " if i < len(words) - 1 else ""}</tspan>')
        g = f'<text class="{cls}" x="{x}" y="{y}" xml:space="preserve">{"".join(spans)}</text>'
        if off is not None:   # gone with the rest of the input once sent
            cg = f"s{self.k}e{self.n}"
            self.n += 1
            self.anim.timed.append((cg, self.t0, self.t0 + off, False))
            g = f'<g class="e {cg}">{g}</g>'
        self.parts.append(g)

    def press(self, x, y, w, h, at):
        """A brief flash over a button, as if it were pressed."""
        self.timed(f'<rect class="fl" x="{x}" y="{y}" width="{w}" height="{h}" rx="3"/>', at, at + 0.25)


class Anim:
    def __init__(self):
        self.timed, self.typing, self.scenes, self.caps = [], [], [], []
        self.t = 0.6

    def scene(self, dur, title, line, line2):
        k = len(self.scenes)
        s = Scene(self, k, self.t, self.t + dur)
        self.timed.append((f"s{k}", s.t0, s.t1, False))
        self.timed.append((f"c{k}", s.t0, s.t1, False))
        self.caps.append(f'<g class="cap c{k}"><text class="h" x="{W / 2}" y="224">{esc(title)}</text>'
                         f'<text class="n" x="{W / 2}" y="239">{esc(line)}</text>'
                         f'<text class="n" x="{W / 2}" y="251">{esc(line2)}</text></g>')
        self.scenes.append(s)
        self.t += dur + FADE + 0.1
        return s


def radio(s, x, y, label, chosen_at=None, default=False, unchosen_at=None, sub=None):
    s.add(f'<circle class="rb" cx="{x + 3}" cy="{y - 2}" r="2.4"/>'
          f'<text class="o" x="{x + 9}" y="{y}">{esc(label)}</text>')
    if sub:
        s.add(f'<text class="sub" x="{x + 9}" y="{y + 7}">{esc(sub)}</text>')
    dot = f'<circle class="rd" cx="{x + 3}" cy="{y - 2}" r="1.3"/>'
    if default:
        s.timed(dot, 0, unchosen_at)
    if chosen_at is not None:
        tall = 14 if sub else 9
        s.timed(dot + f'<rect class="sel" x="{x - 2}" y="{y - 7.5}" width="{PW - 12}" height="{tall}" rx="2"/>', chosen_at)


def legend(s, y, text):
    s.add(f'<text class="lg" x="{PX + 8}" y="{y}">{esc(text)}</text>')


def field(s, y, h=13):
    s.add(f'<rect class="fd" x="{PX + 8}" y="{y}" width="{PW - 16}" height="{h}" rx="2"/>')


def build():
    check_against_site()
    a = Anim()

    # 1. A rough question, and the tip it gets
    s = a.scene(4.6, "Ask your question", "in your own words; a tip", "flags a yes/no question")
    s.add(f'<rect class="pn" x="{PX}" y="{PY}" width="{PW}" height="{PH}" rx="6"/>'
          f'<text class="ld" x="{PX + 8}" y="{PY + 14}">Ask your question</text>')
    legend(s, PY + 30, "Question (optional)")
    field(s, PY + 34, 20)
    s.typed(PX + 11, PY + 43, RAW, 0.5)
    hint = wrap(YES_NO, 37)
    s.timed(f'<rect class="hn" x="{PX + 8}" y="{PY + 59}" width="{PW - 16}" height="{6 + 7 * len(hint)}" rx="2"/>'
            f'<rect x="{PX + 8}" y="{PY + 59}" width="2" height="{6 + 7 * len(hint)}" fill="{WARN}"/>'
            + "".join(f'<text class="sub" x="{PX + 13}" y="{PY + 66 + 7 * j}">{esc(t)}</text>'
                      for j, t in enumerate(hint)), 1.8)

    # 2. Reworded as an open question, then drawn
    s = a.scene(5.2, "Draw the cards", "the question rides along;", "it doesn’t change the cards")
    s.add(f'<rect class="pn" x="{PX}" y="{PY}" width="{PW}" height="{PH}" rx="6"/>'
          f'<text class="ld" x="{PX + 8}" y="{PY + 14}">Ask your question</text>')
    legend(s, PY + 30, "Question (optional)")
    field(s, PY + 34, 20)
    for j, t in enumerate(wrap(QUESTION, 34)[:2]):
        s.typed(PX + 11, PY + 43 + 8 * j, t, 0.3 + 0.8 * j, per=0.1)
    s.add(f'<rect class="pr" x="{PX + 8}" y="{PY + 60}" width="{PW - 16}" height="13" rx="3"/>'
          f'<text class="bp" x="{W / 2}" y="{PY + 69}">Draw my cards</text>')
    s.press(PX + 8, PY + 60, PW - 16, 13, 2.0)
    for j, (p, (lab, nm)) in enumerate(zip(POSITIONS, CARDS)):
        cx = W / 2 + (j - 1) * 44
        s.timed(f'<rect class="cd" x="{cx - 15}" y="{PY + 84}" width="30" height="46" rx="3"/>'
                f'<text class="cl" x="{cx}" y="{PY + 110}">{lab}</text>'
                f'<text class="o" x="{cx}" y="{PY + 141}" style="text-anchor:middle">{nm}</text>'
                f'<text class="sub" x="{cx}" y="{PY + 150}" style="text-anchor:middle">{p}</text>', 2.5 + 0.5 * j)

    # 8. Save the prompt for your AI
    s = a.scene(4.2, "Save your reading", "one file holds the cards,", "the sums and your question")
    s.add(f'<rect class="pn" x="{PX}" y="{PY}" width="{PW}" height="{PH}" rx="6"/>'
          f'<text class="ld" x="{PX + 8}" y="{PY + 15}">{PANEL}</text>'
          f'<text class="sub" x="{PX + 8}" y="{PY + 26}">Save your reading as one file,</text>'
          f'<text class="sub" x="{PX + 8}" y="{PY + 33}">then give it to your AI to read.</text>')
    s.add(f'<rect class="pr" x="{PX + 8}" y="{PY + 40}" width="{PW - 16}" height="14" rx="3"/>'
          f'<text class="bp" x="{W / 2}" y="{PY + 49.5}">{esc(SAVE)}</text>')
    s.press(PX + 8, PY + 40, PW - 16, 14, 0.8)
    fx, fy = W / 2 - 14, PY + 88
    s.timed(f'<path class="fi" d="M{fx} {fy}h20l8 8v30h-28z"/><path class="fo" d="M{fx + 20} {fy}v8h8"/>'
            f'<text class="cl" x="{fx + 14}" y="{fy + 24}">.md</text>'
            + "".join(f'<text class="sub" x="{W / 2}" y="{fy + 48 + 8 * j}" style="text-anchor:middle">{t}</text>'
                      for j, t in enumerate([FILE[:24], FILE[24:]]))
            + f'<text class="sub" x="{W / 2}" y="{fy + 70}" style="text-anchor:middle;fill:{LINE}">saved to Downloads</text>', 1.2)

    # 9. Attach it in your AI
    s = a.scene(6.4, "Attach it in your AI", "press + and add the file;", "your AI writes the reading")
    s.add(f'<rect class="pn" x="{PX}" y="{PY}" width="{PW}" height="{PH}" rx="6"/>'
          f'<circle cx="{PX + 12}" cy="{PY + 11}" r="2.5" fill="{LINE}"/>'
          f'<text class="ld" x="{PX + 18}" y="{PY + 14}">Your AI</text>'
          f'<line class="ln" x1="{PX}" x2="{PX + PW}" y1="{PY + 21}" y2="{PY + 21}"/>')
    iy = PY + PH - 22
    s.add(f'<rect class="fd" x="{PX + 6}" y="{iy}" width="{PW - 12}" height="16" rx="8"/>'
          f'<circle class="pl" cx="{PX + 15}" cy="{iy + 8}" r="5"/><text class="pk" x="{PX + 15}" y="{iy + 10.6}">+</text>')
    s.timed(f'<text class="sub" x="{PX + 24}" y="{iy + 10.5}">Ask anything</text>', 0, 1.6, still=False)
    s.press(PX + 10, iy + 3, 10, 10, 0.7)
    chip = f'<rect class="ch" x="{PX + 8}" y="{iy - 15}" width="80" height="12" rx="3"/>' \
           f'<text class="sub" x="{PX + 12}" y="{iy - 6.5}">▤ my_tarot_reading_for_ai…md</text>'
    s.timed(chip, 1.2, 3.4, still=False)
    s.typed(PX + 24, iy + 10.5, "Please read my cards.", 1.9, cls="v", off=3.4, still=False)
    s.timed(f'<circle class="pr" cx="{PX + PW - 15}" cy="{iy + 8}" r="5"/>'
            f'<text class="pk2" x="{PX + PW - 15}" y="{iy + 10.6}">↑</text>', 2.5, 3.4, still=False)
    s.press(PX + PW - 20, iy + 3, 10, 10, 3.2)
    # The message, sent: the file and the words in a bubble on the right.
    bx = PX + 40
    s.timed(f'<rect class="ub" x="{bx}" y="{PY + 28}" width="{PW - 46}" height="30" rx="5"/>'
            f'<rect class="ch" x="{bx + 4}" y="{PY + 32}" width="{PW - 54}" height="11" rx="2"/>'
            f'<text class="sub" x="{bx + 7}" y="{PY + 39.5}">▤ my_tarot_reading_for_ai…md</text>'
            f'<text class="v" x="{bx + 5}" y="{PY + 53}">Please read my cards.</text>', 3.5)
    # The reply, line by line.
    s.timed(f'<rect class="ab" x="{PX + 6}" y="{PY + 64}" width="{PW - 30}" height="60" rx="5"/>', 4.0)
    for j, w in enumerate([96, 104, 88, 100, 70]):
        s.timed(f'<rect class="bar" x="{PX + 12}" y="{PY + 71 + 10 * j}" width="{w}" height="4" rx="2"/>', 4.3 + 0.3 * j)

    end = a.t - FADE - 0.1
    cycle = end + FADE + 0.4
    last = len(a.scenes) - 1
    font = "Inter,system-ui,sans-serif"
    css = (
        f".bg{{fill:#161C44}}text{{fill:{CREAM}}}.t,.h,.n,.b,.bp,.cl,.pk,.pk2{{text-anchor:middle}}"
        f".pn{{fill:{INK};fill-opacity:.32;stroke:{LINE};stroke-opacity:.35}}"
        f".fd{{fill:{CREAM};fill-opacity:.1;stroke:{LINE};stroke-opacity:.45;stroke-width:.6}}"
        f".hn{{fill:{INK};fill-opacity:.35}}"
        f".bt{{fill:none;stroke:{CREAM};stroke-opacity:.6;stroke-width:.7}}.dim{{opacity:.5}}"
        f".pr{{fill:{CREAM}}}.bp{{font:700 6.5px {font};fill:{INK}}}"
        f".fl{{fill:#fff;opacity:.45}}"
        f".rb{{fill:none;stroke:{CREAM};stroke-width:.7}}.rd{{fill:{CREAM}}}"
        f".sel{{fill:#fff;fill-opacity:.14;stroke:#fff;stroke-width:.8}}"
        f".cb{{fill:{CREAM}}}.tk{{font:700 5px {font};fill:{INK};text-anchor:middle}}"
        f".ln{{stroke:{LINE};stroke-opacity:.35;stroke-width:.5}}"
        f".cd{{fill:{CREAM};stroke:{INK};stroke-width:.7}}.cl{{font:700 8px {font};fill:{INK}}}"
        f".fi{{fill:{CREAM}}}.fo{{fill:none;stroke:{INK};stroke-width:.7}}"
        f".pl{{fill:none;stroke:{CREAM};stroke-width:.8}}.pk{{font:700 9px {font}}}"
        f".pk2{{font:700 7px {font};fill:{INK}}}"
        f".ch{{fill:{CREAM};fill-opacity:.18}}.ub{{fill:{CREAM};fill-opacity:.16}}"
        f".ab{{fill:{INK};fill-opacity:.3}}.bar{{fill:{LINE};fill-opacity:.7}}"
        f".sm{{font:600 6px {font};fill:{LINE}}}.lg{{font:600 6.2px {font};fill:{LINE}}}"
        f".ld{{font:700 7.5px {font}}}.hd{{font:700 5.2px {font};fill:{LINE};letter-spacing:.04em}}"
        f".o{{font:500 6.2px {font}}}.bo{{font-weight:700}}.v{{font:500 6.2px {font}}}"
        f".q{{font:600 7px {font}}}.sub{{font:500 5.2px {font}}}.b{{font:600 6px {font}}}"
        f".t{{font:600 8px {font};fill:{LINE}}}"
        f".h{{font:700 10px {font}}}.n{{font:600 8px {font}}}"
        f".sc,.cap,.e{{opacity:0}}"
        + keyframes(a.timed, cycle)
        + ".ty{fill-opacity:0}" + keyframes(a.typing, cycle).replace("{opacity:", "{fill-opacity:")
        + "@media (prefers-reduced-motion:reduce){*{animation:none!important}"
        + f".s{last},.c{last},.s{last} .w{{opacity:1!important}}}}"
    )
    scenes = "".join(f'<g class="sc s{s.k}">{"".join(s.parts)}</g>' for s in a.scenes)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
            f'<style>{css}</style><rect class="bg" width="{W}" height="{H}" rx="10"/>'
            f'<text class="t" x="{W / 2}" y="18">From question to your AI</text>'
            + scenes + "".join(a.caps)
            + f'<text class="t" x="{W / 2}" y="278">Example: a question about a job</text></svg>\n')


if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")
