"""Fonts and chord-name typography shared by the renderer and diagrams.

Text is set in DM Sans, the Satin Slate typeface. Sharp and flat signs come from a small symbol
font, and any other character DM Sans lacks (arrows, some accented letters) comes from Inter.
All three are bundled under the SIL Open Font License, so charts look the same on every machine.
"""
from __future__ import annotations

import os
import re
from itertools import groupby

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT_DIR = os.path.join(os.path.dirname(__file__), "fonts")
REGULAR, BOLD, SYMBOLS = "DMSans", "DMSans-Bold", "ChartSymbols"
_FALLBACK = {REGULAR: "Inter", BOLD: "Inter-Bold"}
ARROW = "\u2192"
SYMBOL_CHARS = "\u266f\u266d"      # sharp, flat
SYMBOL_SCALE = 0.92

for _name, _file in ((REGULAR, "DMSans-Regular"), (BOLD, "DMSans-Bold"), (SYMBOLS, "ChartSymbols"),
                     ("Inter", "Inter-Regular"), ("Inter-Bold", "Inter-Bold")):
    pdfmetrics.registerFont(TTFont(_name, os.path.join(FONT_DIR, _file + ".ttf")))


def pretty(chord: str) -> str:
    """Chord name with real sharp and flat signs."""
    chord = chord.replace("#", "\u266f")
    chord = re.sub(r"(?<=[A-G])b", "\u266d", chord)
    return re.sub(r"b(?=\d)", "\u266d", chord)


def _font_for(ch: str, font: str) -> str:
    if ch in SYMBOL_CHARS:
        return SYMBOLS
    if ord(ch) in pdfmetrics.getFont(font).face.charToGlyph:
        return font
    return _FALLBACK.get(font, font)


def _runs(text: str, font: str, size: float) -> list[tuple[str, str, float]]:
    """Split text into (piece, font, size), each piece in a font that has its characters."""
    return [("".join(chars), f, size * SYMBOL_SCALE if f == SYMBOLS else size)
            for f, chars in groupby(text, key=lambda ch: _font_for(ch, font))]


def width(text: str, font: str, size: float, track: float = 0.0) -> float:
    """Width in points. `track` is extra letter spacing as a fraction of the size."""
    return sum(pdfmetrics.stringWidth(piece, f, s) for piece, f, s in _runs(text, font, size)) \
        + track * size * len(text)


text_width = width


def draw_text(c, text: str, x: float, y: float, font: str, size: float, align: str = "left",
              track: float = 0.0) -> None:
    """Draw text at (x, y) in the canvas's current fill colour. align: left, center or right."""
    total = width(text, font, size, track)
    x -= {"left": 0.0, "center": total / 2, "right": total}[align]
    t = c.beginText(x, y)              # one text object, so copy/paste keeps "F♯m" together
    if track:
        t.setCharSpace(track * size)
    for piece, f, s in _runs(text, font, size):
        t.setFont(f, s)
        t.textOut(piece)
    if track:
        t.setCharSpace(0)
    c.drawText(t)
