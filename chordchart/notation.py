"""Rhythms, rests and fermatas, engraved like Andrew's Finale scores."""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import glyphs
from .parser import RHYTHM_TOKEN
from .text import SYMBOLS
from .theme import INK

ADVANCE = {16: 8.5, 8: 11.0, 4: 15.0, 2: 22.0, 1: 28.0}   # points per event at scale 1
REST_W = 9.0
UNIT = 0.8                    # points per glyph unit at scale 1; the proportions below are the score's
HEAD = 6.57 * UNIT            # notehead width
HEAD_MID = 2.65 * UNIT        # centre of a head sitting on the baseline
STEM_TOP = HEAD_MID + 17.9 * UNIT
STEM_W = 0.6 * UNIT
BEAM_W = 2.56 * UNIT
BEAM_STEP = 3.84 * UNIT
REST_SIZE = 17.8
REST_GLYPHS = {4: "\ue4e5", 8: "\ue4e6", 16: "\ue4e7"}


@dataclass
class Event:
    dur: int
    rest: bool
    dotted: bool
    accent: bool
    stroke: str | None = None   # 'd' down, 'u' up
    tie: bool = False           # tied to the next note
    beam: int | None = None     # index of the beam group, None when unbeamed
    pos: float = 0.0            # start, in sixteenths
    x: float = 0.0              # left edge at scale 1


def rhythm_events(tokens: list[str]) -> list[Event]:
    """Lay out a rhythm. Eighths beam in fours (two beats); anything with sixteenths beams by beat."""
    events: list[Event] = []
    pos = x = 0.0
    for tok in tokens:
        m = RHYTHM_TOKEN.match(tok)
        ev = Event(int(m.group(2)), bool(m.group(1)), bool(m.group(3)), bool(m.group(4)),
                   stroke=m.group(5), tie=bool(m.group(6)), x=x, pos=pos)
        events.append(ev)
        pos += length(ev)
        x += ADVANCE[ev.dur] * (1.3 if ev.dotted else 1)

    plain: dict[int, bool] = {}         # half-bar window -> holds nothing but undotted eighths
    for ev in events:
        w = int(ev.pos // 8)
        plain[w] = plain.get(w, True) and ev.dur == 8 and not ev.dotted and not ev.rest and ev.pos % 2 == 0

    def span(ev: Event) -> tuple[str, int]:
        w = int(ev.pos // 8)
        return ("half", w) if plain[w] else ("beat", int(ev.pos // 4))

    group = -1
    for prev, ev in zip(events, events[1:]):
        if all(not e.rest and e.dur >= 8 for e in (prev, ev)) and span(prev) == span(ev):
            if prev.beam is None:
                group += 1
                prev.beam = group
            ev.beam = prev.beam
    return events


def length(ev: Event) -> float:
    """Length in sixteenths."""
    return 16 / ev.dur * (1.5 if ev.dotted else 1)


def rhythm_width(tokens: list[str], k: float = 1.0) -> float:
    return sum(ADVANCE[e.dur] * (1.3 if e.dotted else 1) for e in rhythm_events(tokens)) * k


REST_DOT_W = 4.0


def draw_rest(c, dur: int, x: float, y: float, k: float = 1.0, dotted: bool = False) -> None:
    """Draw a rest with its left edge at x; y is the text baseline."""
    c.saveState()
    if dotted:
        dot_x = x + (11.5 if dur in (1, 2) else 8.5) * k
        c.circle(dot_x, y + (9 if dur in (1, 2) else 8.5) * k, 1.1 * k, stroke=0, fill=1)
    if dur in (1, 2):
        line_y = y + (11 if dur == 1 else 7) * k
        c.setLineWidth(0.9 * k)
        c.line(x - 2 * k, line_y, x + 11 * k, line_y)
        c.rect(x, line_y - (4 * k if dur == 1 else 0), 9 * k, 4 * k, stroke=0, fill=1)
    else:
        c.setFont(SYMBOLS, REST_SIZE * k)
        c.drawString(x, y + 7 * k, REST_GLYPHS[dur])
    c.restoreState()


def _draw_head(c, dur: int, x: float, y: float, k: float) -> None:
    """Notehead with its left edge at x, resting on y."""
    u, mid = UNIT * k, y + HEAD_MID * k
    p = c.beginPath()
    d = {1: glyphs.WHOLE, 2: glyphs.HALF}.get(dur, glyphs.BLACK)
    for op, args in re.findall(r"([MCZ])([^MCZ]*)", d):
        n = [float(v) for v in args.split()]
        pts = [v for i in range(0, len(n), 2) for v in (x + n[i] * u, mid - n[i + 1] * u)]
        {"M": p.moveTo, "C": p.curveTo, "Z": p.close}[op](*pts)
    c.drawPath(p, stroke=0, fill=1, fillMode=0)      # even-odd, so open heads stay open


def draw_rhythm(c, tokens: list[str], x: float, y: float, k: float = 1.0,
                xs: list[float] | None = None) -> float:
    """Draw a rhythm starting at x with noteheads sitting on y. Returns the width.

    `xs` places each event's left edge; otherwise they are spaced by length from x.
    """
    events = rhythm_events(tokens)
    xs = xs or [x + e.x * k for e in events]
    c.saveState()
    c.setFillColor(INK)
    c.setStrokeColor(INK)
    c.setLineCap(1)
    stems: dict[int, list[tuple[float, int]]] = {}
    for e, px in zip(events, xs):
        if e.rest:
            draw_rest(c, e.dur, px, y, k, e.dotted)
            continue
        _draw_head(c, e.dur, px, y, k)
        if e.dotted:
            c.circle(px + (HEAD + 2.5) * k, y + 1.5 * k, 0.9 * k, stroke=0, fill=1)
        sx = px + (6.49 if e.dur == 2 else 6.31) * UNIT * k
        if e.dur >= 2:
            c.setLineCap(0)
            c.setLineWidth(STEM_W * k)
            c.line(sx, y + (HEAD_MID + 0.4) * k, sx, y + STEM_TOP * k)
            c.setLineCap(1)
        if e.beam is not None:
            stems.setdefault(e.beam, []).append((sx, e.dur))
        elif e.dur >= 8:
            c.setLineWidth(1.3 * k)
            for n in range(2 if e.dur == 16 else 1):
                c.line(sx, y + (STEM_TOP - 0.6 - 3.5 * n) * k, sx + 4 * k, y + (STEM_TOP - 5.6 - 3.5 * n) * k)
        if e.accent:
            c.setLineWidth(0.95 * k)
            c.line(px - 0.3 * k, y - 2.3 * k, px + 5.6 * k, y - 4.3 * k)
            c.line(px + 5.6 * k, y - 4.3 * k, px - 0.3 * k, y - 6.3 * k)
        if e.stroke:
            _draw_stroke(c, e.stroke, px, y, k)
    for e, x1, x2 in zip(events, xs, xs[1:]):
        if e.tie and not e.rest:
            _draw_tie(c, x1 + HEAD * k, x2, y, k)
    c.setLineCap(0)
    c.setLineWidth(BEAM_W * k)
    edge = STEM_W / 2 * k
    first, second = (y + (STEM_TOP - BEAM_W / 2 - n * BEAM_STEP) * k for n in (0, 1))
    for group in stems.values():
        c.line(group[0][0] - edge, first, group[-1][0] + edge, first)
        run: list[float] = []
        for sx, dur in group + [(0.0, 0)]:
            if dur == 16:
                run.append(sx)
                continue
            if len(run) > 1:
                c.line(run[0] - edge, second, run[-1] + edge, second)
            elif run:                    # a lone sixteenth gets a stub inside its group
                side = 1 if run[0] == group[0][0] else -1
                c.line(run[0] - side * edge, second, run[0] + side * 4 * k, second)
            run = []
    c.restoreState()
    return rhythm_width(tokens, k)


def _draw_stroke(c, stroke: str, px: float, y: float, k: float) -> None:
    """Strum-direction mark under a note: a square bracket for down, a V for up."""
    c.setLineWidth(0.95 * k)
    top, bot = y - 2.3 * k, y - 6.3 * k
    p = c.beginPath()
    if stroke == "d":
        p.moveTo(px - 0.3 * k, bot)
        p.lineTo(px - 0.3 * k, top)
        p.lineTo(px + 5.3 * k, top)
        p.lineTo(px + 5.3 * k, bot)
    else:
        p.moveTo(px - 0.3 * k, top)
        p.lineTo(px + 2.5 * k, bot)
        p.lineTo(px + 5.3 * k, top)
    c.drawPath(p, stroke=1, fill=0)


def _draw_tie(c, x1: float, x2: float, y: float, k: float) -> None:
    """Shallow tie arc under the notes, from the right of one head to the left of the next."""
    c.setLineWidth(0.95 * k)
    p = c.beginPath()
    p.moveTo(x1 + 0.5 * k, y - 1.0 * k)
    p.curveTo(x1 + 1.5 * k, y - 4.0 * k, x2 - 1.5 * k, y - 4.0 * k, x2 - 0.5 * k, y - 1.0 * k)
    c.drawPath(p, stroke=1, fill=0)


def draw_fermata(c, cx: float, y: float) -> None:
    """Fermata centred on cx with its base at y."""
    c.saveState()
    c.setLineWidth(1.4)
    c.arc(cx - 6.5, y - 6.5, cx + 6.5, y + 6.5, 0, 180)
    c.circle(cx, y + 1.6, 1.4, stroke=0, fill=1)
    c.restoreState()
