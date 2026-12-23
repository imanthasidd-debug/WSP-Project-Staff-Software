"""Is this PC ready for Sinhala letters? What Data & Settings → This PC shows, and the check page.

Whether Sinhala prints correctly depends on the PC: the version of Word (older ones do not join the letters and vowel
signs correctly) and the Sinhala font. The check page prints phrases of the letters beside a picture of how they must
look, so that anybody can compare the two."""
from __future__ import annotations

import os
import platform
import sys

from . import pdf, theme

# phrases of the built-in letters with every kind of join: vowel signs before and around the letter, ්‍ය, ්‍ර, ක්‍ෂ
PHRASES = ["ජල සම්පාදන ව්‍යාපෘති අංශය", "ජාතික ජල සම්පාදන හා ජලාපවහන මණ්ඩලය", "කොන්ත්‍රාත් සේවා කාලය දීර්ඝ කිරීම",
           "ව්‍යාපෘති අධ්‍යක්ෂ", "ක්‍රියාත්මක වන පරිදි", "දිනැති ලිපියෙහි සෙසු කොන්දේසිවල වෙනසක් සිදු නොවේ."]


def windows_name() -> str:
    if sys.platform != "win32":
        return platform.system()
    build = sys.getwindowsversion().build
    return f"Windows {'11' if build >= 22000 else '10'} (build {build})"


def report() -> list[tuple[str, str, bool | None]]:
    """[(what, what was found, is it good? – None: neither good nor bad)]"""
    from . import docx_pdf
    out = [("Windows", windows_name(), None)]
    v, old = pdf.word_version(), pdf.old_word()
    if not pdf.word_installed():
        out.append(("Microsoft Word", "not found – the program makes the PDFs of the letters itself", None))
    elif old:
        out.append(("Microsoft Word", f"{old} – too old for Sinhala: letters opened or printed from Word may have broken "
                    "words. Print the PDF instead", False))
    else:
        out.append(("Microsoft Word", pdf.WORD_NAMES.get(v, f"version {v}" if v else "installed"), True))
    font = docx_pdf.sinhala_font()
    if font == docx_pdf.SI_FONTS[0]:
        out.append(("Sinhala font", font, True))
    elif font:
        out.append(("Sinhala font", f"{docx_pdf.SI_FONTS[0]} is not installed – {font} is used instead", None))
    else:
        out.append(("Sinhala font", "none found. In Windows open Settings → Apps → Optional features, and add “Sinhala "
                    "Supplemental Fonts”", False))
    if pdf.soffice_path():
        out.append(("LibreOffice", "installed", None))
    first = pdf.engines()[0]
    out.append(("PDFs are made by", pdf.ENGINE_NAMES[first][0].upper() + pdf.ENGINE_NAMES[first][1:],
                False if first == "word" and old else True if font or first == "word" else False))
    return out


def report_text() -> str:
    return "\n".join([f"{theme.APP_NAME} {theme.VERSION}"] + [
        f"{what}: {found}" + ("" if good is None else " [OK]" if good else " [CHECK]") for what, found, good in report()])


def _picture(text: str, path: str, height_pt: float = 10.5) -> float:
    """The phrase drawn by the program as a picture; returns its width in cm."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QFont, QFontMetricsF, QImage, QPainter

    from .docx_pdf import sinhala_font
    f = QFont(sinhala_font() or "Nirmala UI")
    scale = 400 / 72                            # 400 dots per inch
    f.setPixelSize(round(height_pt * scale))
    fm = QFontMetricsF(f)
    w, h = int(fm.horizontalAdvance(text)) + 24, int(fm.height()) + 8
    img = QImage(w, h, QImage.Format_RGB32)
    img.fill(Qt.white)
    p = QPainter(img)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    p.setFont(f)
    p.setPen(Qt.black)
    p.drawText(QPointF(8, 4 + fm.ascent()), text)
    p.end()
    img.save(path)
    return w / 400 * 2.54


def check_page(folder: str) -> str:
    """Writes the check page (a Word file) and returns its path."""
    from docx.shared import Cm

    from . import letter_formats as lf
    d = lf._Doc("Calibri", 11, top=1.5, line=1.15)
    d.p("Sinhala check page", size=15, bold=True, after=4)
    d.p("The words on the left are printed as text, those on the right are a picture of how they must look. When every "
        "pair looks the same, Sinhala letters come out correctly this way (PDF, Word or printer) on this PC. When the "
        "left side has vowel signs apart from their letters, dotted circles or empty boxes, they do not.", after=8)
    t = d.table([8.3, 8.3])
    for i, phrase in enumerate(PHRASES):
        cells = t.rows[0].cells if not i else d.add_row(t).cells
        d.p(phrase, cell=cells[0], size=10.5, before=5, after=5)
        png = os.path.join(folder, f"phrase{i}.png")
        w = _picture(phrase, png)
        cells[1].paragraphs[0].add_run().add_picture(png, width=Cm(min(w, 7.9)))
        os.remove(png)
    d.gap(10)
    for line in report_text().splitlines():
        d.p(line, size=9)
    path = os.path.join(folder, "Sinhala check page.docx")
    d.doc.save(path)
    return path
