import os

from pypdf import PdfReader

from chordchart import text as T
from chordchart.parser import parse
from chordchart.render import render


def test_fonts_are_bundled():
    here = os.path.dirname(T.__file__)
    for name in ("DMSans-Regular.ttf", "DMSans-Bold.ttf", "DMSans-LICENSE.txt", "ChartSymbols.ttf",
                 "ChartSymbols-LICENSE.txt", "Inter-Regular.ttf", "Inter-Bold.ttf", "Inter-LICENSE.txt"):
        assert os.path.getsize(os.path.join(here, "fonts", name)) > 1000


def _fonts(tmp_path, src):
    out = tmp_path / "f.pdf"
    render(parse(src), str(out))
    fonts = {str(f.get_object()["/BaseFont"]) for f in PdfReader(out).pages[0]["/Resources"]["/Font"].values()}
    return fonts - {"/Helvetica"}                      # reportlab always lists its unused default font


def test_pdf_is_set_in_dm_sans(tmp_path):
    used = _fonts(tmp_path, "title: Hi\nartist: Me\n[VERSE]\nC | G |")
    assert used and all("DMSans" in f for f in used)


def test_letters_dm_sans_lacks_come_from_inter(tmp_path):
    assert any("Inter" in f for f in _fonts(tmp_path, "title: Erdő\n[A]\nC |"))


def test_accidentals_use_symbol_font_but_extract_as_sharp_and_flat(tmp_path):
    out = tmp_path / "a.pdf"
    render(parse("title: T\nkey: F#m\n[A]\nF#m | Bb7 | Ebmaj7 | C#m7b5 |"), str(out))
    page = PdfReader(out).pages[0]
    txt = page.extract_text()
    assert "F♯m" in txt and "B♭7" in txt and "E♭maj7" in txt and "C♯m7♭5" in txt
    assert "KEY: F♯m" in txt


def test_mixed_font_width_adds_up():
    f = T.BOLD
    assert abs(T.text_width("F♯m", f, 20) - (T.text_width("F", f, 20) + T.text_width("♯", f, 20) + T.text_width("m", f, 20))) < 1e-6
    assert T.text_width("F♯m", f, 20) > T.text_width("Fm", f, 20)
