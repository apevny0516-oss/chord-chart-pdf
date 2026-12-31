"""Satin Slate: the colours and shapes shared with Andrew's site.

Slate does the work; maple only marks root notes.
"""
from __future__ import annotations

import re

from reportlab.lib.colors import HexColor

INK = HexColor("#16191C")          # text, notes, barlines
INK_SOFT = HexColor("#3B464D")     # notes and directions
MUTED = HexColor("#66737B")        # captions, tab clef
CARD_LINE = HexColor("#D7DEE2")
STAFF = HexColor("#A9B5BC")        # tab strings
FRET = HexColor("#B9C3C9")         # fretboard lines
INLAY = HexColor("#DFE5E8")
TAG_BG = HexColor("#E3E9EC")
SLATE = HexColor("#3D5560")        # section names, capo
MAPLE = HexColor("#B97C56")        # root notes only

CARD_RADIUS = 7.5                  # 10px

_NATURAL = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
STANDARD = (4, 9, 2, 7, 11, 4)     # pitch class of each open string, low E first


def pitch_class(note: str) -> int:
    """'F#' -> 6."""
    return (_NATURAL[note[0].upper()] + {"#": 1, "b": -1}.get(note[1:2], 0)) % 12


def root_of(name: str) -> int | None:
    """Pitch class of the root in a chord or scale name ('F#m7', 'D min pent'), or None."""
    m = re.match(r"([A-G][#b]?)(?=$|[\s\d/(+\-]|m|M|dim|aug|sus|add)", name.replace("\u266f", "#").replace("\u266d", "b"))
    return pitch_class(m.group(1)) if m else None
