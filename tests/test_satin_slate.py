"""The Satin Slate look, and the rhythm line that goes with it."""
import re

import pytest
from pypdf import PdfReader

from chordchart import render as R, theme
from chordchart.diagrams import LIBRARY, root_strings
from chordchart.model import Shape, Tab
from chordchart.notation import rhythm_events
from chordchart.parser import ChartError, parse
from chordchart.tab import root_columns

GREEN_DAY = open("examples/when-i-come-around.chart").read()


def _fills(path):
    """Every fill colour used on the page, as hex."""
    data = PdfReader(path).pages[0].get_contents().get_data().decode("latin-1")
    return {"#" + "".join(f"{round(float(v) * 255):02X}" for v in m.groups())
            for m in re.finditer(r"(?<![\d.])([\d.]+) ([\d.]+) ([\d.]+) rg", data)}


def test_only_satin_slate_colors_are_used(tmp_path):
    allowed = {"#" + v.hexval()[2:].upper() for v in vars(theme).values() if hasattr(v, "hexval")} | {"#FFFFFF", "#000000"}
    for name in ("actor", "castle-in-hollywood", "layla", "when-i-come-around"):
        out = tmp_path / f"{name}.pdf"
        R.render(parse(open(f"examples/{name}.chart").read()), str(out))
        assert _fills(out) <= allowed, name


@pytest.mark.parametrize("label,shown", [("VERSE", "Verse"), ("PRE-CHORUS 2", "Pre-Chorus 2"), ("TAG", "Tag"),
                                         ("A1", "A1"), ("B", "B"), ("Capo 4", "Capo 4"), ("DON'T STOP", "Don't Stop")])
def test_labels_read_in_title_case(label, shown):
    assert R.display_label(label) == shown


def test_each_section_has_its_own_card():
    blocks = R._blocks(parse("[A]\nC |\nG |\n-> B\n[B]\nD |"))
    assert [b.card for b in blocks] == [0, 0, 0, 0, 1, 1]


# ----- roots -----

@pytest.mark.parametrize("name,root", [("F#m7", 6), ("Bb", 10), ("G/B", 7), ("Dmaj7", 2), ("D min pent", 2),
                                       ("Box 1", None), ("Dorian", None), ("N.C.", None)])
def test_root_of(name, root):
    assert theme.root_of(name) == root


def test_root_strings_of_a_chord_shape():
    assert root_strings(LIBRARY["C"]) == {1, 4}
    assert root_strings(LIBRARY["G/B"]) == {3, 5}
    assert root_strings(Shape("F#m", "244222")) == {0, 2, 5}


def test_tab_roots_follow_the_chord_above():
    t = Tab(["A|--4--9--|", "E|--2--7--|"], above=["    F# B"])
    assert root_columns(t) == {(1, 4), (1, 7)}
    assert root_columns(Tab(t.strings, above=["  simile"])) == set()


# ----- beaming -----

def test_eighths_beam_in_fours():
    assert [e.beam for e in rhythm_events(["8"] * 8)] == [0] * 4 + [1] * 4


def test_a_sixteenth_in_the_half_bar_beams_by_beat():
    assert [e.beam for e in rhythm_events(["8", "8", "8", "16", "16"])] == [0, 0, 1, 1, 1]


# ----- rhythm line -----

def test_rhythm_line_goes_on_the_bars_under_it():
    bars = parse("[A]\nrhythm: 8 8 4 r2 | % | | 1\nC | G | D | A ||").sections[0].items[0].bars
    assert [b.rhythm for b in bars] == [["8", "8", "4", "r2"], ["8", "8", "4", "r2"], None, ["1"]]


@pytest.mark.parametrize("src", [
    "[A]\nrhythm: 4 4 | 4\nC | G | D |",       # wrong number of bars
    "[A]\nrhythm: 4 banana\nC |",
    "[A]\nrhythm: % | 4\nC | G |",
    "[A]\nrhythm:\nC |",
    "[A]\nrhythm: 4 4",                        # nothing under it
    "[A]\nrhythm: 4 4\n[B]\nC |",
    "[A]\nrhythm: 4 4\n-> A\nC |",
])
def test_bad_rhythm_line_is_an_error(src):
    with pytest.raises(ChartError, match=r"^line 2:"):
        parse(src)


def test_rhythm_makes_room_above_the_row():
    def fixed(src):
        return R._bar_row(R.plan_rows(parse("[A]\n" + src).sections[0].items[0], 4)[0]).fixed
    plain, rhythm = "C | {1: G} |", "rhythm: 4 4 | %\nC | {1: G} |"
    assert fixed(rhythm) >= fixed(plain) + R.RHYTHM_H
    assert fixed("rhythm: 4> 4 | %\nC | G |") > fixed("rhythm: 4 4 | %\nC | G |")


def test_green_day_chart(tmp_path):
    out = tmp_path / "g.pdf"
    R.render(parse(GREEN_DAY), str(out))
    r = PdfReader(out)
    text = r.pages[0].extract_text()
    assert len(r.pages) == 1
    for s in ["When I Come Around", "GREEN DAY", "STANDARD TUNING", "Main Riff", "Pre-Chorus", "G♯5", "D♯m", "P.M."]:
        assert s in text, s


def test_a_short_section_spreads_across_its_card():
    def widths(src):
        c = parse(src)
        return R.section_bars_per_line(c.sections[0], c.bars_per_line)
    assert widths("[A]\nC | G ||") == 2
    assert widths("[A]\nC |") == 4 and widths("[A]\nC | G |\nD | A |") == 4


@pytest.mark.parametrize("name", ["actor", "castle-in-hollywood", "cigarette-smoke", "if-we-were-vampires",
                                  "iloveit", "jigsaw", "layla", "when-i-come-around"])
def test_every_example_stays_on_one_page(name, tmp_path):
    out = tmp_path / "x.pdf"
    R.render(parse(open(f"examples/{name}.chart").read()), str(out))
    assert len(PdfReader(out).pages) == 1


def test_a_two_digit_fret_lines_up_with_the_note_under_it():
    from chordchart.tab import fret_center
    stacked = ["|--10--12--|", "|--8-------|"]
    assert fret_center(stacked, 3, "10") == fret_center(stacked, 3, "8") == 3.5
    assert fret_center(stacked, 7, "12") == 8          # alone, it is centred on its own two columns
