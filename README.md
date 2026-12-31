# chord-chart-pdf

Turns a plain-text chord chart into a clean one-page PDF for students. The text is
transcribed from handwritten charts (paper or GoodNotes) and corrected as needed.

```
pip install reportlab
python -m chordchart examples/actor.chart "Actor - Conan Gray.pdf"
```

Header lines: title, artist, key, tempo (e.g. `tempo: 94`, shown as "TEMPO: 94 BPM"), tuning, capo, footer.

See `examples/*.chart` for the format (repeats, endings, `%` bars, rests and rhythm figures,
strumming lines, fermatas, tab, scale necks, chord diagrams with barres). Errors start with
`line N:`. Tests: `pip install pytest pypdf && pytest`.

Design notes and the build plan are in `docs/superpowers/`.

A `rhythm:` line writes a rhythm above the bars directly under it, one per bar. `%` repeats the
last one and an empty bar has none:

```
rhythm: 8 8 8 8 8 8 8 8 | % | % | 8 8 8 8 4 r4
G#5 | B5 | G#5 | B5 ||
```

In a tab, a line of chord names above the strings is set as chords, and frets on a chord's root
turn maple. `PM- - |` below the strings draws a palm-mute bracket.

## Look

Charts follow Satin Slate, the design system of Andrew's site (`chordchart/theme.py`): one card per
section, the section name in a slate tag, and maple only for root notes. Noteheads are the engraved
ones from his scores (`chordchart/glyphs.py`); eighths beam in fours. A long chart tightens its
spacing to stay on one page.

Fonts are bundled in `chordchart/fonts/` under the SIL Open Font License: DM Sans for text,
ChartSymbols (a modified subset of Bravura) for sharps, flats and rests, and Inter for the few
characters DM Sans lacks. `tools/make_fonts.py` rebuilds the first two.
