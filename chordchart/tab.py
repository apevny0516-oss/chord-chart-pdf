"""Draw an ASCII tab block as a real tab staff."""
from __future__ import annotations

import re
from dataclasses import dataclass

from reportlab.lib.colors import white

from .model import Tab
from .parser import is_chord
from .text import BOLD, REGULAR, draw_text, pretty, width
from .theme import INK, INK_SOFT, MAPLE, MUTED, STAFF, pitch_class, root_of

STRING_GAP = 11.0
NOTE_LINE_H = 10.0
CHORD_LINE_H = 16.0           # an 'above' line that is all chord names
CHORD_SIZE = 13.0
MAX_COL = 13.0
MIN_COL = 4.2
MIN_COL_TWO_DIGIT = 5.5       # two-digit frets need room or they run together
ABOVE_CLEAR = 7.0             # baseline of the nearest note line above the top string
BELOW_CLEAR = 16.0            # ... and below the bottom string
LABEL_W = 12.0
CLEF_W = 24.0                 # room for the T A B clef on a standard six-string staff
PAD = 3.0
_PALM_MUTE = re.compile(r"P\.?M\.?(?![A-Za-z])([\s-]*-)?(\s*\|)?")


@dataclass
class Layout:
    top: float                 # y of the top string
    bottom: float              # y of the bottom string
    above: list[float]         # baselines of the note lines above, first line first
    below: list[float]


def _is_chord_line(line: str) -> bool:
    words = line.split()
    return bool(words) and all(is_chord(w) for w in words)


def _line_h(line: str) -> float:
    return CHORD_LINE_H if _is_chord_line(line) else NOTE_LINE_H


def _above_h(tab: Tab) -> float:
    return sum(map(_line_h, tab.above)) + 5 if tab.above else 0.0


def _below_h(tab: Tab) -> float:
    return len(tab.below) * NOTE_LINE_H + 9 if tab.below else 0.0


def _labels(tab: Tab) -> list[str]:
    return [s[:s.index("|")].strip() for s in tab.strings]


def _has_clef(tab: Tab) -> bool:
    return [n.upper() for n in _labels(tab)] == list("EBGDAE")


def _lead(tab: Tab) -> float:
    """Room left of the first text column."""
    return CLEF_W if _has_clef(tab) else LABEL_W


def root_columns(tab: Tab) -> set[tuple[int, int]]:
    """(string index, column) of each fret number that is the root of the chord named above it."""
    chords = sorted((m.start(), root_of(m.group(0))) for line in tab.above if _is_chord_line(line)
                    for m in re.finditer(r"\S+", line))
    found = set()
    for r, (label, s) in enumerate(zip(_labels(tab), tab.strings)):
        if not label:
            continue
        for m in re.finditer(r"\d+", s):
            current = [root for col, root in chords if col < m.end()]
            if current and (pitch_class(label) + int(m.group(0))) % 12 == current[-1]:
                found.add((r, m.start()))
    return found


def tab_height(tab: Tab) -> float:
    return 2 * PAD + _above_h(tab) + (len(tab.strings) - 1) * STRING_GAP + _below_h(tab)


def tab_layout(tab: Tab, y: float) -> Layout:
    top = y - PAD - _above_h(tab)
    bottom = top - (len(tab.strings) - 1) * STRING_GAP
    above, base = [], top + ABOVE_CLEAR
    for line in reversed(tab.above):
        above.insert(0, base)
        base += _line_h(line)
    return Layout(top, bottom,
                  above,
                  [bottom - BELOW_CLEAR - i * NOTE_LINE_H for i in range(len(tab.below))])


def column_width(tab: Tab, avail: float) -> float | None:
    """Width of one tab column, or None when the tab can't fit legibly in `avail`."""
    cols = len(tab.strings[0]) - tab.strings[0].index("|")
    floor = MIN_COL_TWO_DIGIT if any(re.search(r"\d\d", s) for s in tab.strings) else MIN_COL
    col = min(MAX_COL, (avail - _lead(tab)) / cols)
    return col if col >= floor else None


def fret_center(bodies: list[str], start: int, text: str) -> float:
    """Centre column of a fret number; 10 over 8 lines up on the 8 when both start together."""
    if any(re.match(r"\d(?!\d)", b[start:]) and not b[start - 1:start].isdigit() for b in bodies):
        return start + 0.5
    return start + len(text) / 2


def draw_tab(c, tab: Tab, x: float, y: float, avail: float) -> float:
    """Draw with the top-left corner at (x, y). Returns the height used."""
    col = column_width(tab, avail)
    origin = tab.strings[0].index("|")            # raw column of the first barline
    bodies = [s[origin:] for s in tab.strings]
    cols = len(bodies[0])
    clef = _has_clef(tab)
    left = x + _lead(tab)
    staff_left = x if clef else left
    roots = root_columns(tab)

    def cx(raw_col: float) -> float:              # centre x of a raw text column
        return left + (raw_col - origin + 0.5) * col

    c.saveState()
    lay = tab_layout(tab, y)
    top, bottom = lay.top, lay.bottom

    def notes(lines: list[str], baselines: list[float]) -> None:
        for line, by in zip(lines, baselines):
            if _is_chord_line(line):
                c.setFillColor(INK)
                for m in re.finditer(r"\S+", line):
                    draw_text(c, pretty(m.group(0)), max(x, cx(m.start()) - 4), by, BOLD, CHORD_SIZE)
                continue
            c.setFillColor(INK_SOFT)
            c.setStrokeColor(INK_SOFT)
            for m in _PALM_MUTE.finditer(line):
                _palm_mute(m, by)
            rest = _PALM_MUTE.sub(lambda m: " " * len(m.group(0)), line)
            for m in re.finditer(r"[^\W_][^\s>|]*|\S", rest):
                word = m.group(0)
                if len(word) > 1 or word.isalnum():
                    draw_text(c, word, max(x, cx(m.start()) - col / 2), by, REGULAR, 8.5)
                elif word == ">":
                    ax = cx(m.start())
                    c.setLineWidth(0.9)
                    c.line(ax - 2.6, by + 5.5, ax + 2.6, by + 3.2)
                    c.line(ax + 2.6, by + 3.2, ax - 2.6, by + 0.9)
                else:
                    draw_text(c, word, cx(m.start()), by, REGULAR, 8.5, "center")

    def _palm_mute(m: re.Match, by: float) -> None:
        x0 = max(x, cx(m.start()) - 4)
        draw_text(c, "P.M.", x0, by, BOLD, 8)
        if m.group(1) or m.group(2):             # dashes run to the last column marked
            x0, x1 = x0 + width("P.M.", BOLD, 8) + 4, cx(m.end() - 1)
            c.setLineWidth(0.8)
            if x1 > x0:
                c.setDash(3, 2.2)
                c.line(x0, by + 2.8, x1, by + 2.8)
                c.setDash()
                c.line(x1, by + 5.6, x1, by)

    notes(tab.above, lay.above)
    notes(tab.below, lay.below)

    # string lines and labels
    c.setStrokeColor(STAFF)
    c.setLineWidth(0.75)
    for r, s in enumerate(tab.strings):
        ly = top - r * STRING_GAP
        c.line(staff_left, ly, left + cols * col, ly)
        label = s[:origin].strip()
        if label and not clef:
            c.setFillColor(MUTED)
            draw_text(c, pretty(label), left - 3, ly - 2.6, REGULAR, 7.5, "right")

    if clef:
        c.setFillColor(MUTED)
        for n, letter in enumerate("TAB"):
            draw_text(c, letter, x + 13, (top + bottom) / 2 + (1 - n) * 16.5 - 5, BOLD, 14, "center")

    # barlines and repeat dots, column by column
    c.setStrokeColor(INK)
    c.setFillColor(INK)
    ends_double = cols > 2 and all(b.endswith("||") for b in bodies)
    opens_repeat = cols > 1 and any(b[1] == ":" for b in bodies)
    for k in range(cols):
        chars = {b[k] for b in bodies}
        if chars == {"|"}:
            bx = left + (k + 0.5) * col
            if k == 0:
                bx = left if opens_repeat else staff_left    # a repeat opens after the clef
            elif k == cols - 1:
                bx = left + cols * col
            c.setLineWidth(0.9)
            if ends_double and k == cols - 2:
                bx = left + cols * col - 6
            elif ends_double and k == cols - 1:
                bx -= 1.5
                c.setLineWidth(2.6)
            c.line(bx, top, bx, bottom)
        if ":" in chars:
            span = top - bottom
            dx = left + 5 if k == 1 else left + cols * col - 5 if k == cols - 2 else left + (k + 0.5) * col
            for frac in (0.36, 0.64):
                c.circle(dx, bottom + span * frac if span else top, 1.3, stroke=0, fill=1)

    # fret numbers and technique marks
    for r, body in enumerate(bodies):
        ly = top - r * STRING_GAP
        for m in re.finditer(r"\d+|[^-|:\s\d]", body):
            text = m.group(0)
            font, size = (BOLD, 11) if text.isdigit() else (REGULAR, 8)
            mid = left + fret_center(bodies, m.start(), text) * col
            w = width(text, font, size)
            c.setFillColor(white)
            c.rect(mid - w / 2 - 1.5, ly - 4.5, w + 3, 9, stroke=0, fill=1)
            c.setFillColor(MAPLE if (r, origin + m.start()) in roots else INK)
            c.setFont(font, size)
            c.drawCentredString(mid, ly - size * 0.36, text)
    c.restoreState()
    return tab_height(tab)
