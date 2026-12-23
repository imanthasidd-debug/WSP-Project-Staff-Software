"""Letters as PDF made by the program itself (docx_pdf.py), and which PDF maker a PC uses (pdf.py)."""
import os
import re

import pytest
from docx import Document
from docx.enum.text import WD_BREAK
from docx.shared import Cm, Pt


@pytest.fixture
def draw(app, tmp_path):
    """Lays out a Word document and returns (pages, the words with their places on the page)."""
    from wspstaff import docx_pdf

    def run(doc):
        src, dst = str(tmp_path / "in.docx"), str(tmp_path / "out.pdf")
        doc.save(src)
        n = docx_pdf.render(src, dst)
        with open(dst, "rb") as f:
            data = f.read()
        assert data.startswith(b"%PDF-") and len(re.findall(rb"/Type\s*/Page\b", data)) == n
        assert os.listdir(tmp_path) and not os.path.exists(dst + ".part")
        return n
    return run


def _layout(app, doc, tmp_path):
    from PySide6.QtGui import QPdfWriter

    from wspstaff import docx_pdf
    w = QPdfWriter(str(tmp_path / "x.pdf"))
    w.setResolution(docx_pdf.DPI)
    return docx_pdf._Layout(doc, w), w


def test_every_letter_is_laid_out_on_as_many_pages_as_in_the_office(app, tmp_path):
    import pdf_check
    pages = pdf_check.make(str(tmp_path / "pdf"))
    assert pages.pop("Sinhala check page") == 1
    assert pages == pdf_check.PAGES


def test_letters_and_numbers_keep_their_own_fonts():
    from wspstaff.docx_pdf import _ATOM, _by_script
    parts = _by_script("ව්‍යාපෘති (1958) අංක 8%ක")
    assert [p for _si, p in parts] == ["ව්‍යාපෘති", " (1958) ", "අංක", " 8%", "ක"]      # the joiner stays inside the word
    assert [si for si, _p in parts] == [True, False, True, False, True]
    assert _ATOM.findall("a-b  c\td\u2028") == ["a-", "b", "  ", "c", "\t", "d", "\u2028"]


def test_lines_fill_the_width_and_long_words_are_divided(app, tmp_path):
    doc = Document()
    lay, _w = _layout(app, doc, tmp_path)
    from wspstaff import docx_pdf
    p = doc.add_paragraph("word " * 60)
    width = 9000 * docx_pdf.TW
    b, = lay.paragraph(p._p, width, doc.part)
    assert len(b.pieces) > 2
    p = doc.add_paragraph("x" * 400)                     # one word longer than the line, e.g. a web address
    b, = lay.paragraph(p._p, width, doc.part)
    assert len(b.pieces) > 1
    p = doc.add_paragraph("one\ntwo\n")
    b, = lay.paragraph(p._p, width, doc.part)
    assert len(b.pieces) == 3


def test_tab_stops_count_from_the_margin(app, tmp_path):
    from wspstaff import docx_pdf
    doc = Document()
    lay, _w = _layout(app, doc, tmp_path)
    p = doc.add_paragraph("2.\ttext of the paragraph")
    p.paragraph_format.left_indent, p.paragraph_format.first_line_indent = Cm(1.2), Cm(-1.2)
    ps, base = lay.st.paragraph(p._p.pPr)
    left, first = ps["left"] * docx_pdf.TW, ps["first"] * docx_pdf.TW
    stops = lay._stops(ps, left, first, 9000 * docx_pdf.TW)
    assert lay._tab_to(stops, 50.0, [None]) == left                       # the text starts at the indent
    p = doc.add_paragraph("No.\t2026")
    p.paragraph_format.tab_stops.add_tab_stop(Cm(10), 2)                   # right
    atoms = lay._atoms([("\t", lay.st.paragraph(p._p.pPr)[1]), ("2026", lay.st.paragraph(p._p.pPr)[1])])
    stops = lay._stops(lay.st.paragraph(p._p.pPr)[0], 0.0, 0.0, 9000 * docx_pdf.TW)
    at = lay._tab_to(stops, 100.0, atoms[::-1])
    assert abs(at + atoms[1].w - Cm(10).twips * docx_pdf.TW) < 2


def test_bold_letters_of_a_font_in_one_file_with_the_regular_ones(app, tmp_path, monkeypatch):
    """Windows 11: the PDF writer mixes up the styles of Nirmala UI, so bold words are drawn as shapes."""
    from PySide6.QtGui import QImage, QPainter

    from wspstaff import docx_pdf
    doc = Document()
    lay, _w = _layout(app, doc, tmp_path)
    p = doc.add_paragraph("")
    r = p.add_run("ව්‍යාපෘති අධ්‍යක්ෂ - Project ")
    r.bold = r.font.cs_bold = True
    p.add_run("ව්‍යාපෘති")
    b, = lay.paragraph(p._p, 9000 * docx_pdf.TW, doc.part)
    here = docx_pdf.mixed_up(docx_pdf.sinhala_font(), True, False, True)       # what the program finds on this PC

    def ink(mixed):
        monkeypatch.setattr(docx_pdf, "mixed_up", lambda fam, bold, italic, si: mixed and (bold or italic))
        img = QImage(4000, 400, QImage.Format_Grayscale8)
        img.setDotsPerMeterX(round(docx_pdf.DPI / 0.0254))
        img.setDotsPerMeterY(round(docx_pdf.DPI / 0.0254))
        img.fill(255)
        painter = QPainter(img)
        b.pieces[0].draw(painter, 50.0, 50.0)
        painter.end()
        return {(x, y) for y in range(0, 400, 2) for x in range(0, 4000, 2) if img.pixelColor(x, y).lightness() < 128}

    text, shapes = ink(False), ink(True)
    assert len(text) > 1000 and len(text ^ shapes) < len(text) * 0.1, \
        (len(text), len(shapes), len(text ^ shapes), docx_pdf.sinhala_font())     # the same letters in the same place

    # in the PDF: fewer fonts, as the bold words are drawings
    doc.save(tmp_path / "in.docx")
    fonts = []
    for mixed in (False, True):
        ink(mixed)
        docx_pdf.render(str(tmp_path / "in.docx"), str(tmp_path / "o.pdf"))
        fonts.append((tmp_path / "o.pdf").read_bytes().count(b"/Type /FontDescriptor"))
    # bold Latin, bold and regular Sinhala: one font less where the PDF writer mixes the Sinhala ones up
    assert fonts == [2 if here else 3, 1]


def test_pages_breaks_and_lines_that_belong_together(draw):
    doc = Document()
    for i in range(70):
        doc.add_paragraph(f"Line {i}").paragraph_format.space_after = Pt(0)
    assert draw(doc) == 2
    doc.add_paragraph("a").add_run().add_break(WD_BREAK.PAGE)
    doc.add_paragraph("b")
    assert draw(doc) == 3
    doc = Document()
    doc.add_paragraph("one page")
    for _ in range(80):                                                    # empty lines alone make no page
        doc.add_paragraph("").paragraph_format.space_after = Pt(0)
    assert draw(doc) == 1


def test_tables_with_joined_cells_and_borders(draw):
    doc = Document()
    t = doc.add_table(rows=3, cols=3)
    t.style = "Table Grid"
    t.cell(0, 0).merge(t.cell(2, 0)).text = "ජල සම්පාදන " * 12
    t.cell(0, 1).merge(t.cell(0, 2)).text = "wide"
    t.cell(1, 1).text, t.cell(2, 2).text = "a", "b"
    assert draw(doc) == 1


@pytest.mark.parametrize("what", ["list", "section", "field", "band"])
def test_what_it_cannot_lay_out_is_refused_and_nothing_is_written(app, tmp_path, what):
    from docx.oxml import OxmlElement

    from wspstaff import docx_pdf
    doc = Document()
    if what == "list":
        doc.add_paragraph("item", style="List Bullet")
    elif what == "section":
        doc.add_section()
    elif what == "band":
        doc.add_table(rows=2, cols=2).style = "Light Shading Accent 1"
    else:
        doc.add_paragraph("Page ")._p.append(OxmlElement("w:fldSimple"))
    doc.save(tmp_path / "in.docx")
    with pytest.raises(docx_pdf.Unsupported):
        docx_pdf.render(str(tmp_path / "in.docx"), str(tmp_path / "out.pdf"))
    assert sorted(os.listdir(tmp_path)) == ["in.docx"]


@pytest.mark.parametrize("word,version,office,want", [
    (True, 16, True, ["word", "builtin", "libreoffice"]),
    (True, 14, False, ["builtin", "word"]),                  # Word 2010: only for what nothing else can make
    (True, 14, True, ["builtin", "libreoffice", "word"]),
    (True, None, False, ["word", "builtin"]),
    (False, None, False, ["builtin"])])
def test_which_pdf_maker_a_pc_uses(monkeypatch, word, version, office, want):
    from wspstaff import pdf
    monkeypatch.setattr(pdf, "word_installed", lambda: word)
    monkeypatch.setattr(pdf, "word_version", lambda: version)
    monkeypatch.setattr(pdf, "soffice_path", lambda: "soffice" if office else None)
    assert pdf.engines("auto") == want
    assert pdf.engines("builtin")[0] == "builtin" and sorted(pdf.engines("builtin")) == sorted(want)
    assert pdf.old_word() == ("Word 2010" if version == 14 else None)


def test_uploaded_format_goes_on_to_the_next_pdf_maker(app, tmp_path, monkeypatch):
    from wspstaff import pdf
    doc = Document()
    doc.add_paragraph("item", style="List Bullet")
    src, dst = str(tmp_path / "in.docx"), str(tmp_path / "out.pdf")
    doc.save(src)

    def lo(_src, to):
        with open(to, "wb") as f:
            f.write(b"%PDF-1.4")
    monkeypatch.setattr(pdf, "_libreoffice", lo)
    monkeypatch.setattr(pdf, "engines", lambda choice=None: ["builtin", "libreoffice"])
    assert pdf.to_pdf(src, dst) == dst and pdf.make_pdf(None, src, dst) == dst
    monkeypatch.setattr(pdf, "engines", lambda choice=None: ["builtin"])
    with pytest.raises(pdf.PdfError, match="numbered or bulleted list"):
        pdf.to_pdf(src, dst)


def test_old_word_is_not_opened_for_sinhala_without_saying_so(app, tmp_path, monkeypatch):
    from wspstaff import dialogs, pdf
    doc = Document()
    doc.add_paragraph("ජල සම්පාදන")
    si = str(tmp_path / "si.docx")
    doc.save(si)
    en = str(tmp_path / "en.docx")
    Document().save(en)
    done = []
    monkeypatch.setattr(pdf, "_told_old_word", False)
    monkeypatch.setattr(pdf, "old_word", lambda: "Word 2010")
    monkeypatch.setattr(dialogs, "open_file", lambda _p, path: done.append(("open", path)))
    monkeypatch.setattr(pdf, "view_or_save", lambda _p, path, *a, **k: done.append(("pdf", path)))
    monkeypatch.setattr(dialogs, "choice", lambda *a, **k: "pdf")
    pdf.open_word(None, en)
    pdf.open_word(None, si)
    pdf.show_issued(None, si)
    assert done == [("open", en), ("pdf", si), ("pdf", si)]


def test_this_pc_page_and_check_page(app, win, tmp_path, monkeypatch):
    from wspstaff import docx_pdf, pccheck, pdf
    chosen = []
    monkeypatch.setattr(pdf, "set_engine_choice", chosen.append)
    win.go("settings")
    p = win.pages["settings"]
    p.tabs.setCurrentIndex(p.pc_idx)
    assert "PDFs are made by" in p.pc_lbl.text()
    p.pc_engine.setCurrentIndex(p.pc_engine.findData("builtin"))
    p._pc_engine_chosen(0)
    assert chosen[0] == "builtin"
    path = pccheck.check_page(str(tmp_path))
    assert docx_pdf.render(path, str(tmp_path / "check.pdf")) == 1
    assert sorted(os.listdir(tmp_path)) == sorted(["Sinhala check page.docx", "check.pdf"] + [
        n for n in os.listdir(tmp_path) if n.startswith(("WSP Staff", "Backups", "backups"))])
