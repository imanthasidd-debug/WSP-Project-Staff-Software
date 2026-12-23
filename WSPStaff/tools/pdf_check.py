"""Makes every built-in letter (fictitious staff) and the Sinhala check page as PDFs with the program's own PDF
maker, to look at them. Used on the Windows build machine, which has the fonts of a normal Windows PC:

    python tools/pdf_check.py <folder>
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

VALUES = {
    "letter_no": "WSP/HRO/APP/2026/0001", "letter_date": "2026-09-01", "name": "A B C SAMPLE", "title": "Mr.",
    "name_si": "ඒ.බී.සී. සාම්පල්", "title_si": "මහතා", "salutation_si": "මහත්මයාණෙනි", "designation": "Driver",
    "designation_si": "රියදුරු", "project": "Sample Valley Water Supply Project", "emp_no": "9900001",
    "project_si": "සාම්පල් නිම්න ජල සම්පාදන ව්‍යාපෘතිය", "project_short_si": "සාම්පල් නිම්න ව්‍යාපෘතිය",
    "address": "No. 1, Sample Road,\nSample Town.", "salary": "60,000.00", "period_si": "වසරක",
    "office_si": "කළමනාකාර (සාම්පල්)", "region_si": "ප්‍රාදේශීය සහය මධ්‍යස්ථානය (බස්නාහිර)",
    "signatory_name": "S. Officer", "signatory_designation": "Additional General Manager",
    "signatory_name_si": "එස්. සාම්පල්", "signatory_designation_si": "අතිරේක සාමාන්‍යාධිකාරී (ජල සම්පාදන ව්‍යාපෘති)",
    "gm_name_si": "ජී. සාම්පල්", "gm_designation_si": "සාමාන්‍යාධිකාරී", "from_date": "2026-10-01",
    "to_date": "2027-09-30", "current_end": "2026-09-30", "appointment_date": "2019-10-01",
    "duty_report_date": "2019-10-01", "service_from": "2019-10-01", "service_end": "2026-08-31", "last_day": "2026-08-31",
    "interview_date": "2026-08-05", "appointment_letter_date": "2019-09-20", "appointment_letter_no": "WSP/1/2019",
    "reason_si": "ඉල්ලා අස්වීම", "his_her": "his",
}


def _heights(family: str) -> str:
    """The line height of the font by Qt, and by Word's rule (used for the letters), for a letter size of 100."""
    from PySide6.QtGui import QFont, QFontMetricsF

    from wspstaff import docx_pdf
    f = QFont(family)
    f.setPixelSize(1000)
    m = QFontMetricsF(f)
    up, down = docx_pdf.line_heights(family, False, False) or (0, 0)
    return (f"Qt {m.ascent() / 10:.1f} + {m.leading() / 10:.1f} above, {m.descent() / 10:.1f} below; "
            f"Word {up * 100:.1f} above, {down * 100:.1f} below")


PAGES = {"Appointment letter": 2, "Contract extension letter": 1, "Service certificate": 1,
         "End of service letter": 1, "Release letter": 1, "Gratuity particulars": 2}         # as in the office


def make(folder: str) -> dict:
    """Makes the PDFs in the folder; returns {letter: number of pages}."""
    from wspstaff import docx_pdf, letters, pccheck
    os.makedirs(folder, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="wspstaff_pdfcheck_") as tmp:
        jobs = [(t, letters.fill(letters.builtin_template(t, tmp), os.path.join(tmp, f"out {t}.docx"), VALUES))
                for t in letters.LETTER_TYPES]
        jobs.append(("Sinhala check page", pccheck.check_page(tmp)))
        return {name: docx_pdf.render(path, os.path.join(folder, name + ".pdf")) for name, path in jobs}


def main(folder: str) -> int:
    from PySide6.QtGui import QFont, QFontInfo
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from wspstaff import docx_pdf, pccheck
    lines = [pccheck.report_text(), ""]
    for fam in ("Nirmala UI", "Calibri", "Times New Roman", "Arial Black"):
        lines.append(f"{fam} → {QFontInfo(QFont(fam)).family()}")
        lines.append("    " + _heights(fam))
        if docx_pdf.mixed_up(fam, True, False, fam == "Nirmala UI"):
            lines.append("    bold words are drawn as shapes (one file for all styles)")
    pages = make(folder)
    wrong = [t for t, n in PAGES.items() if pages.get(t) != n]
    lines += [f"{t}: {n} page(s)" + (f" – must be {PAGES[t]}" if t in wrong else "") for t, n in pages.items()]
    with open(os.path.join(folder, "report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    del app
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "letters-pdf"))
