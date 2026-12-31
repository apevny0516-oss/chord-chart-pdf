"""Rebuild chordchart/fonts from DM Sans (variable) and Bravura. Not needed to render charts.

    pip install fonttools brotli
    python tools/make_fonts.py DMSans-variable.woff2 Bravura.otf
"""
import os
import sys

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

OUT = os.path.join(os.path.dirname(__file__), "..", "chordchart", "fonts")
dm_path, bravura_path = sys.argv[1:3]

for style, weight in (("Regular", 400), ("Bold", 700)):
    f = TTFont(dm_path)
    f = instantiateVariableFont(f, {a.axisTag: weight if a.axisTag == "wght" else a.defaultValue
                                    for a in f["fvar"].axes})
    for rec in f["name"].names:
        text = {1: "DM Sans", 2: style, 4: f"DM Sans {style}", 6: f"DMSans-{style}"}.get(rec.nameID)
        if text:
            rec.string = text
    f.flavor = None
    f.save(os.path.join(OUT, f"DMSans-{style}.ttf"))

# Sharp, flat and rests. Music fonts centre these on the baseline; the accidentals are raised
# here so they sit beside a chord letter, and widened to hold up next to bold type.
bravura = TTFont(bravura_path)
glyphs, cmap, upem = bravura.getGlyphSet(), bravura.getBestCmap(), bravura["head"].unitsPerEm
WANTED = {"sharp": (0xE262, 0x266F, .42, .035, 1.35, 1.12), "flat": (0xE260, 0x266D, .24, .035, 1.4, 1.25),
          "rest4": (0xE4E5, 0xE4E5, 0, 0, 1, 1), "rest8": (0xE4E6, 0xE4E6, 0, 0, 1, 1), "rest16": (0xE4E7, 0xE4E7, 0, 0, 1, 1)}
drawn, metrics, codes = {".notdef": TTGlyphPen(None).glyph()}, {".notdef": (500, 0)}, {}
for name, (src, code, rise, side, sx, sy) in WANTED.items():
    pen = TTGlyphPen(None)
    glyph = glyphs[cmap[src]]
    glyph.draw(TransformPen(Cu2QuPen(pen, 1.0, reverse_direction=True), (sx, 0, 0, sy, side * upem, rise * upem)))
    drawn[name], codes[code] = pen.glyph(), name
    metrics[name] = (round(glyph.width * sx + 2 * side * upem), 0)
fb = FontBuilder(upem, isTTF=True)
fb.setupGlyphOrder(list(drawn))
fb.setupCharacterMap(codes)
fb.setupGlyf(drawn)
fb.setupHorizontalMetrics({n: (w, drawn[n].xMin if drawn[n].numberOfContours else 0) for n, (w, _) in metrics.items()})
fb.setupHorizontalHeader(ascent=upem, descent=-upem // 4)
fb.setupNameTable({"familyName": "Chart Symbols", "styleName": "Regular", "psName": "ChartSymbols",
                   "copyright": "Copyright 2019 Steinberg Media Technologies GmbH. Modified subset of an OFL font.",
                   "licenseDescription": "SIL Open Font License, Version 1.1"})
fb.setupOS2(sTypoAscender=upem, usWinAscent=upem, usWinDescent=upem // 4)
fb.setupPost()
fb.save(os.path.join(OUT, "ChartSymbols.ttf"))
