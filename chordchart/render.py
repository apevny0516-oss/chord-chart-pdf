"""Draw a Chart as a letter-size PDF in the Satin Slate style."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Callable

from reportlab.lib.colors import white
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen.canvas import Canvas

from .diagrams import draw_diagram, shapes_for
from .model import Bar, BarLine, Chart, Roadmap, ScaleDiagram, Section, Tab
from .neck import draw_scale, scale_height
from .notation import HEAD, REST_DOT_W, REST_W, draw_fermata, draw_rest, draw_rhythm, length, rhythm_events, rhythm_width
from .parser import ChartError
from .tab import column_width, draw_tab, tab_height
from .text import ARROW, BOLD, REGULAR, draw_text, pretty, width
from .theme import CARD_LINE, CARD_RADIUS, INK, INK_SOFT, MUTED, SLATE, TAG_BG

PAGE_W, PAGE_H = letter
OUTER = 42.0                 # page edge to card edge
CARD_PAD = 12.0
MARGIN = OUTER + CARD_PAD    # page edge to what's inside a card
CONTENT_W = PAGE_W - 2 * MARGIN
CARD_PAD_V = 6.0             # above and below a card's contents, never shrinks
CARD_PAD_FLEX = 6.0          # ... plus this, which does
CARD_GAP = 3.0               # between cards, never shrinks
CARD_GAP_FLEX = 9.0
LOGO = os.path.join(os.path.dirname(__file__), "assets", "ap-logo.png")

CHORD_SIZE = 20
MIN_CHORD_SIZE = 7
BAR_H = 28          # height of a barline
ROW_TAIL = 6.0      # space under a row
FERMATA_LIFT = 9
EXTRAS_H = 13       # room above a row for "x4" and ending brackets
DIAGRAM_W = 56
DIAGRAM_GAP = 6
MIN_SCALE = 0.05


def display_label(label: str) -> str:
    """How a section label reads in its pill: 'PRE-CHORUS 2' -> 'Pre-Chorus 2', 'A1' stays."""
    if len(re.sub(r"[^A-Za-z]", "", label)) < 3 or not label.isupper():
        return label
    return re.sub(r"[A-Z][A-Z']*", lambda m: m.group(0).capitalize(), label)


def fitted_font_size(chords: list[str], slot_width: float, base: float = CHORD_SIZE) -> float:
    """Largest size up to `base` at which every chord fits in `slot_width`."""
    size = base
    while size > MIN_CHORD_SIZE and max(width(pretty(c), BOLD, size) for c in chords) > slot_width:
        size -= 0.5
    return size


@dataclass
class Block:
    fixed: float                      # height that never shrinks
    flex: float                       # spacing that shrinks to fit a page
    draw: Callable[[Canvas, float, float], None]   # (canvas, y_top, scale)
    keep_with_next: bool = False
    tail: float = 0.0                 # how much of `fixed`, and again of `flex`, is space below;
                                      # dropped at the end of a card, which has its own padding
    card: int = 0                     # blocks with the same number share a card

    def height(self, scale: float) -> float:
        return self.fixed + self.flex * scale


# ---------- section header ----------

def _draw_pill(c: Canvas, label: str, x: float, y_bottom: float, h: float, size: float) -> float:
    w = _pill_w(label, size)
    c.setFillColor(TAG_BG)
    c.roundRect(x, y_bottom, w, h, h / 2, stroke=0, fill=1)
    c.setFillColor(SLATE)
    draw_text(c, display_label(label), x + w / 2, y_bottom + (h - size * 0.7) / 2, BOLD, size, "center")
    return w


STRUM_SCALE = 0.85


HEADER_ROW_H = 20.0
PILL_SIZE = 10.0
NAME_SIZE = 12.0
NOTE_SIZE = 9.5


def _part_width(section: Section, part: str) -> float:
    if part == "label":
        return _pill_w(section.label, PILL_SIZE) + 8
    if part == "name":
        return min(width(section.name, BOLD, NAME_SIZE), CONTENT_W) + 8
    if part == "strum":
        return 8 + rhythm_width(section.strum, STRUM_SCALE) + 4
    return min(width(section.strum_note, REGULAR, NOTE_SIZE), CONTENT_W)


def header_row_width(section: Section, row: list[str]) -> float:
    total = sum(_part_width(section, p) for p in row)
    return total - (8 if row[-1] in ("label", "name") else 0)     # no trailing gap


def header_rows(section: Section) -> list[list[str]]:
    """Split label / name / strum / note into rows that fit the page width."""
    parts = [p for p, present in (("label", section.label), ("name", section.name),
                                  ("strum", section.strum), ("note", section.strum_note)) if present]
    rows: list[list[str]] = []
    for part in parts:
        if rows and header_row_width(section, rows[-1] + [part]) <= CONTENT_W:
            rows[-1].append(part)
        else:
            rows.append([part])
    return rows


def _section_header(section: Section) -> Block | None:
    rows = header_rows(section)
    if not rows:
        return None
    if section.strum and _part_width(section, "strum") > CONTENT_W:
        raise ChartError(f"the strum pattern in section '{section.label or section.name or 'at the top'}' "
                         "is too long for the page; shorten it to one bar")
    accents = bool(section.strum) and any(">" in t or t.rstrip("~")[-1] in "du" for t in section.strum)
    heights = [HEADER_ROW_H + (5 if accents and "strum" in row else 0) for row in rows]

    def draw(c: Canvas, y: float, s: float) -> None:
        row_top = y
        for row, h in zip(rows, heights):
            bottom = row_top - 18
            x = MARGIN
            for part in row:
                if part == "label":
                    _draw_pill(c, section.label, x, bottom, 18, PILL_SIZE)
                elif part == "name":
                    c.setFillColor(INK)
                    draw_text(c, section.name, x, bottom + 5, BOLD, _shrink(section.name, BOLD, NAME_SIZE, CONTENT_W))
                elif part == "strum":
                    draw_rhythm(c, section.strum, x + 8, bottom + 2, STRUM_SCALE)
                else:
                    c.setFillColor(INK_SOFT)
                    draw_text(c, section.strum_note, x, bottom + 5, REGULAR,
                              _shrink(section.strum_note, REGULAR, NOTE_SIZE, CONTENT_W))
                x += _part_width(section, part)
            row_top -= h

    return Block(sum(heights), 4, draw, keep_with_next=True)


# ---------- bar rows ----------

READABLE_SIZE = 12
SIMILE_W = 20


def _pads(bar: Bar) -> tuple[float, float]:
    return (20 if bar.repeat_start else 9), (15 if bar.repeat_end else 10 if bar.final else 4)


FERMATA = "(fermata)"
_REST_ITEM = re.compile(r"^r(16|8|4|2|1)(\.)?$")


def item_kind(item: str) -> str:
    if item == "%":
        return "simile"
    if _REST_ITEM.match(item):
        return "rest"
    if item.startswith("("):
        return "rhythm"
    return "chord"


def chord_name(item: str) -> str:
    return item[:-len(FERMATA)] if item.endswith(FERMATA) else item


def item_width(item: str, size: float) -> float:
    kind = item_kind(item)
    if kind == "simile":
        return SIMILE_W
    if kind == "rest":
        return REST_W + (REST_DOT_W if item.endswith(".") else 0)
    if kind == "rhythm":
        return rhythm_width(item[1:-1].split())
    return width(pretty(chord_name(item)), BOLD, size)


ITEM_GAP = 8.0


def _chords_only(bar: Bar) -> bool:
    return all(item_kind(i) == "chord" for i in bar.chords)


def bar_need(bar: Bar, size: float) -> float:
    """Narrowest width at which this bar's contents clear its barlines."""
    left, right = _pads(bar)
    widths = [item_width(item, size) for item in bar.chords]
    if _chords_only(bar):        # equal slots, so two chords read as half a bar each
        gap = 6 if len(widths) > 1 else 2
        return left + right + len(widths) * (max(widths) + gap)
    return left + right + sum(widths) + ITEM_GAP * (len(widths) - 1) + 2


def item_font_size(bar: Bar, item: str, left: float, right: float, row_size: float) -> float:
    """Font size for a chord. Only all-chord bars use equal slots, so only they need fitting."""
    if not _chords_only(bar):
        return row_size
    return fitted_font_size([chord_name(item)], (right - left) / len(bar.chords) - 1, row_size)


def item_positions(bar: Bar, left: float, right: float, size: float) -> list[float]:
    """Left x of each item between the bar's inner edges."""
    k = len(bar.chords)
    if _chords_only(bar):
        return [left + i * (right - left) / k for i in range(k)]
    widths = [item_width(item, size) for item in bar.chords]
    gap = min(28.0, (right - left - sum(widths)) / k)
    xs, x = [], left
    for w in widths:
        xs.append(x)
        x += w + gap
    return xs


@dataclass
class Row:
    bars: list[Bar]
    widths: list[float]
    size: float


def _fit_row(bars: list[Bar], per_line: int, min_size: float) -> Row | None:
    natural = CONTENT_W * len(bars) / max(per_line, len(bars))
    equal = natural / len(bars)
    size = float(CHORD_SIZE)
    while size >= min_size:
        needs = [bar_need(b, size) for b in bars]
        if max(needs) <= equal:
            return Row(bars, [equal] * len(bars), size)
        if sum(needs) <= CONTENT_W:
            spare = (CONTENT_W - sum(needs)) / len(bars)
            return Row(bars, [n + spare for n in needs], size)
        size -= 0.5
    return None


def _plan_chunk(bars: list[Bar], per_line: int) -> list[Row]:
    row = _fit_row(bars, per_line, READABLE_SIZE)
    if row:
        return [row]
    if len(bars) > 1:
        half = (len(bars) + 1) // 2
        return _plan_chunk(bars[:half], per_line) + _plan_chunk(bars[half:], per_line)
    row = _fit_row(bars, per_line, 1)
    if row is None:
        raise ChartError(f"bar '{' '.join(bars[0].chords)}' is too long to fit on the page")
    return [row]


def section_bars_per_line(section: Section, per_line: int) -> int:
    """A section that is one short line of bars spreads across its card."""
    lines = [item for item in section.items if isinstance(item, BarLine)]
    if len(lines) == 1 and 2 <= len(lines[0].bars) < per_line:
        return len(lines[0].bars)
    return per_line


def plan_rows(line: BarLine, per_line: int) -> list[Row]:
    bars = line.bars
    chunks = [bars] if len(bars) <= per_line + 2 else [
        bars[i:i + per_line] for i in range(0, len(bars), per_line)]
    return [row for chunk in chunks for row in _plan_chunk(chunk, per_line)]


def _thin(c: Canvas, x: float, y0: float, y1: float) -> None:
    c.setLineWidth(0.9)
    c.line(x, y0, x, y1)


def _thick(c: Canvas, x: float, y0: float, y1: float) -> None:
    c.setLineWidth(2.6)
    c.line(x, y0, x, y1)


def _dots(c: Canvas, x: float, y0: float, y1: float) -> None:
    mid = (y0 + y1) / 2
    for dy in (-4.5, 4.5):
        c.circle(x, mid + dy, 1.7, stroke=0, fill=1)


def _draw_simile(c: Canvas, cx: float, baseline: float) -> None:
    c.setLineWidth(2.8)
    c.line(cx - 7, baseline + 0.5, cx + 7, baseline + 14)
    c.circle(cx - 6, baseline + 11.5, 1.9, stroke=0, fill=1)
    c.circle(cx + 6, baseline + 3, 1.9, stroke=0, fill=1)


RHYTHM_K = 1.3
RHYTHM_H = 27.0


def _draw_bar_rhythm(c: Canvas, tokens: list[str], left: float, right: float, y: float) -> None:
    """A rhythm spread over its bar in time, shrunk if the notes would touch."""
    events = rhythm_events(tokens)
    unit = (right - left) / sum(map(length, events))
    k = min(RHYTHM_K, unit * min(map(length, events)) / (HEAD * 1.2))
    draw_rhythm(c, tokens, left, y, k, xs=[left + e.pos * unit for e in events])


def _bar_row(row: Row) -> Block:
    bars = row.bars
    has_fermata = any(i.endswith(FERMATA) for b in bars for i in b.chords)
    has_marks = any(b.ending or b.repeat_count for b in bars)
    lift = FERMATA_LIFT if has_fermata and has_marks else 0    # marks move up, clear of the fermata
    rhythms = [t for b in bars for t in b.rhythm or []]
    rhythm_y = (FERMATA_LIFT + 3 if has_fermata else 0) + (12 if any(re.search("[>du]", t) for t in rhythms) else 5)
    if rhythms:
        lift = rhythm_y + RHYTHM_H - 5
    extras = (EXTRAS_H if has_marks or (has_fermata and not rhythms) else 0) + lift
    edges = [MARGIN]
    for w in row.widths:
        edges.append(edges[-1] + w)

    def draw(c: Canvas, y: float, s: float) -> None:
        top = y - extras - 6 * s
        bottom = top - BAR_H
        baseline = bottom + 7
        c.setStrokeColor(INK)
        c.setFillColor(INK)
        for i, bar in enumerate(bars):
            x0, x1 = edges[i], edges[i + 1]
            # left edge
            if bar.repeat_start:
                _thick(c, x0 + 1.5, bottom, top)
                _thin(c, x0 + 6, bottom, top)
                _dots(c, x0 + 10.5, bottom, top)
            elif i == 0:
                _thin(c, x0, bottom, top)
            # right edge
            if bar.repeat_end:
                _thick(c, x1 - 1.5, bottom, top)
                _thin(c, x1 - 6, bottom, top)
                _dots(c, x1 - 10.5, bottom, top)
            elif bar.final:
                _thick(c, x1 - 1.5, bottom, top)
                _thin(c, x1 - 6, bottom, top)
            elif not (i + 1 < len(bars) and bars[i + 1].repeat_start):
                _thin(c, x1, bottom, top)
            # chords
            pad_l, pad_r = _pads(bar)
            left, right = x0 + pad_l, x1 - pad_r
            if bar.rhythm:
                _draw_bar_rhythm(c, bar.rhythm, x0 + 9, x1 - 4, top + rhythm_y)
            xs = item_positions(bar, left, right, row.size)
            for k, item in enumerate(bar.chords):
                sx = xs[k]
                kind = item_kind(item)
                if kind == "simile":
                    _draw_simile(c, sx + SIMILE_W / 2 if len(bar.chords) > 1 else (left + right) / 2, baseline)
                elif kind == "rest":
                    m = _REST_ITEM.match(item)
                    draw_rest(c, int(m.group(1)), sx, baseline, dotted=bool(m.group(2)))
                elif kind == "rhythm":
                    draw_rhythm(c, item[1:-1].split(), sx, baseline + 1)
                else:
                    name = pretty(chord_name(item))
                    size = item_font_size(bar, item, left, right, row.size)
                    draw_text(c, name, sx, baseline, BOLD, size)
                    if item.endswith(FERMATA):
                        draw_fermata(c, sx + width(name, BOLD, size) / 2, baseline + size * 0.93)
            # repeat count
            count_w = 0.0
            if bar.repeat_count:
                label = f"x{bar.repeat_count}"
                c.setFont(BOLD, 10)
                count_w = width(label, BOLD, 10) + 6
                c.drawRightString(x1 - 1, top + 3.5 + lift, label)
            # ending bracket: one per run of bars sharing an ending
            if bar.ending and (i == 0 or bars[i - 1].ending != bar.ending):
                j = i
                while j + 1 < len(bars) and bars[j + 1].ending == bar.ending:
                    j += 1
                last = bars[j]
                bx0 = x0 + 3
                bx1 = edges[j + 1] - 3
                if last.repeat_count:
                    bx1 -= width(f"x{last.repeat_count}", BOLD, 10) + 6
                by = top + 10.5 + lift
                c.setLineWidth(1.1)
                c.line(bx0, by - 8, bx0, by)
                c.line(bx0, by, bx1, by)
                if last.final:
                    c.line(bx1, by, bx1, by - 8)
                c.setFont(BOLD, 8.5)
                c.drawString(bx0 + 4, by - 8.5, ", ".join(str(n) for n in bar.ending) + ".")

    return Block(BAR_H + ROW_TAIL + extras, 12, draw, tail=ROW_TAIL)


# ---------- roadmap ----------

Run = tuple[str, str]          # ("arrow", "") | ("label", "A1") | ("text", "words")
ROADMAP_INDENT = 2
ROADMAP_LINE_H = 16


def _pill_w(label: str, size: float) -> float:
    return max(size * 2.2, width(display_label(label), BOLD, size) + size * 1.7)


def _run_width(run: Run) -> float:
    kind, value = run
    if kind == "arrow":
        return width(ARROW, BOLD, 13) + 7
    if kind == "label":
        return _pill_w(value, 9.5) + 7
    return width(value, REGULAR, 11) + 7


def runs_width(line: list[Run]) -> float:
    return ROADMAP_INDENT + sum(_run_width(r) for r in line)


def roadmap_lines(item: Roadmap, labels: set[str]) -> list[list[Run]]:
    """Split a roadmap note into lines that fit the page width."""
    atoms: list[Run] = [("arrow", "")]
    toks = item.text.split()
    i = 0
    while i < len(toks):
        if toks[i] == "->":
            atoms.append(("arrow", ""))
            i += 1
            continue
        for j in range(len(toks), i, -1):          # longest label first: "CHORUS 2" before "CHORUS"
            if " ".join(toks[i:j]) in labels:
                atoms.append(("label", " ".join(toks[i:j])))
                i = j
                break
        else:
            atoms.append(("text", toks[i]))
            i += 1
    lines: list[list[Run]] = [[]]
    for atom in atoms:
        line = lines[-1]
        merged = line[:-1] + [("text", line[-1][1] + " " + atom[1])] \
            if atom[0] == "text" and line and line[-1][0] == "text" else line + [atom]
        if line and runs_width(merged) > CONTENT_W:
            lines.append([atom])
        else:
            lines[-1] = merged
    return lines


def _roadmap(item: Roadmap, labels: set[str]) -> Block:
    lines = roadmap_lines(item, labels)

    def draw(c: Canvas, y: float, s: float) -> None:
        for n, runs in enumerate(lines):
            bottom = y - 3 * s - 16 - n * ROADMAP_LINE_H * 1.15
            x = MARGIN + ROADMAP_INDENT
            for kind, value in runs:
                if kind == "arrow":
                    c.setFillColor(SLATE)
                    draw_text(c, ARROW, x, bottom + 3.5, BOLD, 13)
                elif kind == "label":
                    _draw_pill(c, value, x, bottom, 16, 9.5)
                else:
                    c.setFillColor(INK_SOFT)
                    draw_text(c, value, x, bottom + 4, REGULAR, 11)
                x += _run_width((kind, value))

    return Block(18 + (len(lines) - 1) * ROADMAP_LINE_H * 1.15, 8, draw)


# ---------- header ----------

TITLE_SIZE = 24.0
TITLE_TRACK = -0.015
ARTIST_SIZE = 9.0
ARTIST_TRACK = 0.06          # small capitals line, spaced like the site's labels
CAPO_SIZE = 11.0
MIN_HEADER_TITLE = 18.0   # below this, diagrams leave the header band


@dataclass
class HeaderPlan:
    diagrams_in_header: bool
    right: float          # right edge available to capo/title/artist
    title_size: float
    title_width: float
    artist_size: float


def _shrink(text: str | None, font: str, size: float, avail: float, floor: float = 1.0, track: float = 0.0) -> float:
    while text and size > floor and width(text, font, size, track) > avail:
        size -= 0.5
    return size


def subtitle(chart: Chart) -> str | None:
    """Artist, key, tempo and tuning, e.g. 'TAYLOR SWIFT · KEY: F♯m · TEMPO: 94 BPM'."""
    parts = [chart.artist.upper()] if chart.artist else []
    if chart.key:
        parts.append(f"KEY: {pretty(chart.key)}")      # not upper case: F#m is not F#M
    if chart.tempo:
        parts.append(f"TEMPO: {chart.tempo} BPM")
    if chart.tuning:
        parts.append(chart.tuning.upper())
    return " \u00b7 ".join(parts) if parts else None


def header_plan(chart: Chart, shapes) -> HeaderPlan:
    capo_w = _pill_w(f"Capo {chart.capo}", CAPO_SIZE) + 16 if chart.capo is not None else 0.0
    full_right = PAGE_W - OUTER

    def plan(in_header: bool, right: float) -> HeaderPlan:
        title_w = right - capo_w - OUTER
        return HeaderPlan(in_header, right,
                          _shrink(chart.title, BOLD, TITLE_SIZE, title_w), title_w,
                          _shrink(subtitle(chart), REGULAR, ARTIST_SIZE, right - OUTER, track=ARTIST_TRACK))

    strip = len(shapes) * (DIAGRAM_W + DIAGRAM_GAP) - DIAGRAM_GAP
    if shapes and strip + DIAGRAM_GAP <= CONTENT_W * 0.5:
        p = plan(True, full_right - strip - 18)
        if p.title_size >= MIN_HEADER_TITLE and p.artist_size >= ARTIST_SIZE:
            return p
    return plan(False, full_right)


def _draw_header(c: Canvas, chart: Chart, shapes) -> float:
    """Draw title block and chord diagrams. Returns the y where content starts."""
    top = PAGE_H - OUTER
    if not (chart.title or subtitle(chart) or chart.capo is not None or shapes):
        return top
    hp = header_plan(chart, shapes)
    diagram_h = 0.0
    if hp.diagrams_in_header:
        x = hp.right + 18
        for i, shape in enumerate(shapes):
            diagram_h = draw_diagram(c, shape, x + i * (DIAGRAM_W + DIAGRAM_GAP), top, DIAGRAM_W)
    if chart.capo is not None:
        text = f"Capo {chart.capo}"
        _draw_pill(c, text, hp.right - _pill_w(text, CAPO_SIZE), top - 23, 20, CAPO_SIZE)
    text_h = 0.0
    if chart.title:
        c.setFillColor(INK)
        draw_text(c, chart.title, OUTER, top - 20, BOLD, hp.title_size, track=TITLE_TRACK)
        text_h = 28
    if subtitle(chart):
        c.setFillColor(MUTED)
        draw_text(c, subtitle(chart), OUTER, top - text_h - 10, REGULAR, hp.artist_size, track=ARTIST_TRACK)
        text_h += 14
    if chart.capo is not None:
        text_h = max(text_h, 26)
    y = top - max(text_h, diagram_h) - 12
    if shapes and not hp.diagrams_in_header:
        per_row = int((PAGE_W - 2 * OUTER + DIAGRAM_GAP) // (DIAGRAM_W + DIAGRAM_GAP))
        for start in range(0, len(shapes), per_row):
            h = 0.0
            for i, shape in enumerate(shapes[start:start + per_row]):
                h = draw_diagram(c, shape, OUTER + i * (DIAGRAM_W + DIAGRAM_GAP), y, DIAGRAM_W)
            y -= h + 8
    return y


SMALL_LOGO, BIG_LOGO = 20.0, 36.0
BOTTOM = 33.0                 # lowest a card may reach beside the small logo
ROOMY_BOTTOM = 84.0           # ... and above the big one


def _draw_footer(c: Canvas, chart: Chart, roomy: bool) -> None:
    size, y = (BIG_LOGO, 36.0) if roomy else (SMALL_LOGO, 11.0)
    c.drawImage(LOGO, PAGE_W - OUTER - size, y, size, size, mask="auto")
    if chart.footer:
        c.setFillColor(MUTED)
        draw_text(c, chart.footer, PAGE_W / 2, 18, REGULAR, 9, "center")


# ---------- top level ----------

def _scale_block(item: ScaleDiagram) -> Block:
    return Block(scale_height() + 4, 8, lambda c, y, s: draw_scale(c, item, MARGIN, y - 4 * s, CONTENT_W))


def _tab_block(item: Tab) -> Block:
    if column_width(item, CONTENT_W) is None:
        raise ChartError("tab is too wide for the page; split it into two 'tab:' blocks")
    return Block(tab_height(item) + 2, 8, lambda c, y, s: draw_tab(c, item, MARGIN, y - 4 * s, CONTENT_W))


def _blocks(chart: Chart) -> list[Block]:
    """Everything below the header, in order. Each section's blocks share a card."""
    labels = {section.label for section in chart.sections if section.label}
    blocks: list[Block] = []
    for n, section in enumerate(chart.sections):
        start = len(blocks)
        per_line = section_bars_per_line(section, chart.bars_per_line)
        header = _section_header(section)
        if header:
            blocks.append(header)
        for item in section.items:
            if isinstance(item, Roadmap):
                blocks.append(_roadmap(item, labels))
            elif isinstance(item, ScaleDiagram):
                blocks.append(_scale_block(item))
            elif isinstance(item, Tab):
                blocks.append(_tab_block(item))
            else:
                blocks.extend(_bar_row(row) for row in plan_rows(item, per_line))
        for block in blocks[start:]:
            block.card = n
        if len(blocks) > start and blocks[-1].tail:
            blocks[-1].fixed -= blocks[-1].tail
            blocks[-1].flex -= blocks[-1].tail
    return blocks


def _draw_card(c: Canvas, top: float, bottom: float) -> None:
    c.setStrokeColor(CARD_LINE)
    c.setFillColor(white)
    c.setLineWidth(0.75)
    c.roundRect(OUTER, bottom, PAGE_W - 2 * OUTER, top - bottom, CARD_RADIUS, stroke=1, fill=0)


def _fit(blocks: list[Block], room: float) -> float | None:
    """How far to tighten the spacing (1 = not at all) so the chart fits `room`, or None."""
    cards = len({b.card for b in blocks})
    fixed = sum(b.fixed for b in blocks) + cards * 2 * CARD_PAD_V + (cards - 1) * CARD_GAP
    flex = sum(b.flex for b in blocks) + cards * 2 * CARD_PAD_FLEX + (cards - 1) * CARD_GAP_FLEX
    if fixed + flex <= room:
        return 1.0
    scale = (room - fixed) / flex if flex > 0 else 0.0
    return scale if scale >= MIN_SCALE else None


def render(chart: Chart, out_path: str) -> None:
    shapes = shapes_for(chart)
    blocks = _blocks(chart)
    c = Canvas(out_path, pagesize=letter)
    c.setTitle(chart.title or "Chord chart")
    if chart.artist:
        c.setAuthor(chart.artist)
    y = _draw_header(c, chart, shapes)
    roomy = _fit(blocks, y - ROOMY_BOTTOM) == 1.0
    bottom = ROOMY_BOTTOM if roomy else BOTTOM
    scale = _fit(blocks, y - bottom) or 1.0
    pad = CARD_PAD_V + CARD_PAD_FLEX * scale
    _draw_footer(c, chart, roomy)

    card_top: float | None = None          # top of the open card, None between cards
    for i, block in enumerate(blocks):
        opens = i == 0 or blocks[i - 1].card != block.card
        if opens and card_top is not None:
            _draw_card(c, card_top, y - pad)
            y -= pad + CARD_GAP + CARD_GAP_FLEX * scale
            card_top = None
        need = block.height(scale) + pad + (pad if opens else 0)
        if block.keep_with_next and i + 1 < len(blocks) and blocks[i + 1].card == block.card:
            need += blocks[i + 1].height(scale)
        if y - need < bottom - 0.01:
            if card_top is not None:       # the section carries on in a new card overleaf
                _draw_card(c, card_top, y - pad)
                card_top = None
            c.showPage()
            _draw_footer(c, chart, roomy)
            y = PAGE_H - OUTER
        if card_top is None:
            card_top = y
            y -= pad
        block.draw(c, y, scale)
        y -= block.height(scale)
    if card_top is not None:
        _draw_card(c, card_top, y - pad)
    c.save()
