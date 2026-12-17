"""The built-in letter formats, written as Word (.docx) files with {{fields}}.

Each one reproduces a letter or form the Water Supply Projects Division gave as its own format:

* Appointment letter (contract appointment) – Sinhala, on the letter head, with the acceptance slip
* Contract extension letter (O&M staff) – Sinhala
* Service certificate – English, on the division's letter head
* End of service letter (the "resigned letter") – Sinhala, on the letter head
* Release letter – Sinhala, on the letter head
* Gratuity particulars – the two-page form for a gratuity under the Payment of Gratuity Act No. 12 of 1983

Sinhala text is set in Nirmala UI, which comes with Windows 10 and 11, as Word's complex-script font: Word uses it
for Sinhala characters, while numbers and references in the same line keep the Latin font (Calibri or Times New
Roman), as in the office's letters.
"""
from __future__ import annotations

import os
import sys

from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

SI_FONT = "Nirmala UI"
TNR = "Times New Roman"
RULE_BLUE = "4472C4"
LEFT, CENTER, RIGHT, JUSTIFY = (WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.RIGHT,
                                WD_ALIGN_PARAGRAPH.JUSTIFY)

# Child order inside <w:pPr> and <w:tblPr> (Word refuses files with elements out of order)
_PPR_ORDER = ["pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl", "numPr",
              "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku", "wordWrap",
              "overflowPunct", "topLinePunct", "autoSpaceDE", "autoSpaceDN", "bidi", "adjustRightInd", "snapToGrid",
              "spacing", "ind", "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc", "textDirection",
              "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr", "pPrChange"]
_TBLPR_ORDER = ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize", "tblW",
                "jc", "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook",
                "tblCaption", "tblDescription", "tblPrChange"]
_RPR_TAIL = ["highlight", "u", "effect", "bdr", "shd", "fitText", "vertAlign", "rtl", "cs", "em", "lang",
             "eastAsianLayout", "specVanish", "oMath"]


def asset(name: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "assets", name)


def _insert_ordered(parent, child, order):
    """Put `child` into `parent` before the first existing element that must come after it."""
    tag = child.tag.split("}")[1]
    later = set(order[order.index(tag) + 1:])
    for el in parent:
        if el.tag.split("}")[-1] in later:
            el.addprevious(child)
            return child
    parent.append(child)
    return child


def _twips(cm: float) -> str:
    return str(int(round(cm / 2.54 * 1440)))


def _cs_size(rpr, size: float):
    """Size for complex-script (Sinhala) text: <w:szCs> right after <w:sz>."""
    szcs = rpr.find(qn("w:szCs"))
    if szcs is None:
        szcs = OxmlElement("w:szCs")
        sz = rpr.find(qn("w:sz"))
        if sz is not None:
            sz.addnext(szcs)
        else:
            _insert_ordered(rpr, szcs, ["szCs"] + _RPR_TAIL)
    szcs.set(qn("w:val"), str(int(round(size * 2))))


def _style_run(run, font=None, size=None, bold=False, underline=False, color=None):
    rpr = run._r.get_or_add_rPr()
    if font:
        run.font.name = font
        rpr.get_or_add_rFonts().set(qn("w:hAnsi"), font)
    if bold:
        run.bold = True
        rpr.get_or_add_bCs()
    if size:
        run.font.size = Pt(size)
        _cs_size(rpr, size)
    if underline:
        run.underline = True
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


class _Doc:
    """A4 document with Sinhala-aware defaults and a few layout helpers (sizes in cm and points)."""

    def __init__(self, latin: str, size: float, top=1.0, right=1.9, bottom=1.5, left=2.54, line=1.0):
        import docx
        self.doc = docx.Document()
        sec = self.doc.sections[0]
        sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
        sec.top_margin, sec.right_margin, sec.bottom_margin, sec.left_margin = Cm(top), Cm(right), Cm(bottom), Cm(left)
        sec.header_distance = sec.footer_distance = Cm(0.6)
        self.left, self.right = left, right
        self.width = 21.0 - left - right
        styles = self.doc.styles
        for rf in styles.element.iter(qn("w:rFonts")):          # explicit fonts, not the theme's
            for a in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
                rf.attrib.pop(qn("w:" + a), None)
        normal = styles["Normal"]
        normal.font.name = latin
        normal.font.size = Pt(size)
        rpr = normal.element.get_or_add_rPr()
        rf = rpr.get_or_add_rFonts()
        for a in ("ascii", "hAnsi", "eastAsia"):
            rf.set(qn("w:" + a), latin)
        rf.set(qn("w:cs"), SI_FONT)
        _cs_size(rpr, size)
        lang = rpr.find(qn("w:lang"))
        if lang is None:
            lang = _insert_ordered(rpr, OxmlElement("w:lang"), ["lang", "eastAsianLayout", "specVanish", "oMath"])
        lang.set(qn("w:val"), "en-GB")
        lang.set(qn("w:bidi"), "si-LK")
        pf = normal.paragraph_format
        pf.space_before, pf.space_after, pf.line_spacing = Pt(0), Pt(0), line
        pf.widow_control = True

    # ------------------------------------------------------------------ paragraphs
    def p(self, *parts, cell=None, align=None, size=None, bold=False, underline=False, font=None, before=0,
          after=0, left=None, right=None, first=None, tabs=(), keep_next=False):
        """A paragraph from text parts: a str, or (str, {font, size, bold, underline, color}).
        Text may hold "\\n" (line break) and "\\t" (tab). Indents and tab stops are in cm."""
        if cell is not None:
            par = cell.paragraphs[-1]
            if par.text or par.runs:
                par = cell.add_paragraph()
        else:
            par = self.doc.add_paragraph()
        pf = par.paragraph_format
        pf.space_before, pf.space_after = Pt(before), Pt(after)
        if align is not None:
            par.alignment = align
        if left is not None:
            pf.left_indent = Cm(left)
        if right is not None:
            pf.right_indent = Cm(right)
        if first is not None:
            pf.first_line_indent = Cm(first)
        if keep_next:
            pf.keep_with_next = True
        for t in tabs:
            pos, kind = t if isinstance(t, tuple) else (t, WD_TAB_ALIGNMENT.LEFT)
            pf.tab_stops.add_tab_stop(Cm(pos), kind)
        for part in parts:
            text, fmt = (part, {}) if isinstance(part, str) else part
            if not text:
                continue
            _style_run(par.add_run(text), font=fmt.get("font", font), size=fmt.get("size", size),
                       bold=fmt.get("bold", bold), underline=fmt.get("underline", underline), color=fmt.get("color"))
        return par

    def gap(self, points: float):
        """An empty line of a given height."""
        par = self.doc.add_paragraph()
        par.paragraph_format.space_after = Pt(0)
        par.paragraph_format.line_spacing = Pt(points)
        return par

    def picture(self, cell, name: str, width_cm: float, align=LEFT):
        path = asset(name)
        par = cell.paragraphs[0]
        par.alignment = align
        if os.path.exists(path):
            par.add_run().add_picture(path, width=Cm(width_cm))
        return par

    def table(self, widths, indent=0.0, tight=False):
        """A borderless one-row table with fixed column widths (cm); `indent` moves it left / right of the margin.
        `tight`: no space inside the cells, so the columns start exactly at the given positions."""
        t = self.doc.add_table(rows=1, cols=len(widths))
        t.autofit = False
        tblpr = t._tbl.tblPr
        tblw = tblpr.find(qn("w:tblW"))
        if tblw is None:
            tblw = _insert_ordered(tblpr, OxmlElement("w:tblW"), _TBLPR_ORDER)
        tblw.set(qn("w:w"), _twips(sum(widths)))
        tblw.set(qn("w:type"), "dxa")
        if indent:
            ind = _insert_ordered(tblpr, OxmlElement("w:tblInd"), _TBLPR_ORDER)
            ind.set(qn("w:w"), _twips(indent))
            ind.set(qn("w:type"), "dxa")
        if tight:
            mar = _insert_ordered(tblpr, OxmlElement("w:tblCellMar"), _TBLPR_ORDER)
            for side in ("left", "right"):
                m = OxmlElement(f"w:{side}")
                m.set(qn("w:w"), "0")
                m.set(qn("w:type"), "dxa")
                mar.append(m)
        for i, w in enumerate(widths):
            t.columns[i].width = Cm(w)
            t.rows[0].cells[i].width = Cm(w)
        return t

    def add_row(self, t):
        row = t.add_row()
        for i, c in enumerate(row.cells):
            c.width = t.columns[i].width
        return row

    def rule_below(self, par, space=3):
        """The letter head's blue thin-thick double line under a paragraph."""
        bdr = OxmlElement("w:pBdr")
        b = OxmlElement("w:bottom")
        for k, v in (("val", "thinThickSmallGap"), ("sz", "24"), ("space", str(space)), ("color", RULE_BLUE)):
            b.set(qn("w:" + k), v)
        bdr.append(b)
        _insert_ordered(par._p.get_or_add_pPr(), bdr, _PPR_ORDER)

    def save(self, path: str) -> str:
        from .letters import no_stretch_before_breaks
        no_stretch_before_breaks(self.doc)
        self.doc.save(path)
        return path


# ---------------------------------------------------------------------------
# shared parts
# ---------------------------------------------------------------------------
def letterhead(d: _Doc):
    """Water Supply Projects Division letter head: WSP logo, Sinhala / English names, NWSDB seal, contacts."""
    start = 0.9                                       # cm from the paper edge, as in the printed letter head
    t = d.table([5.4, 11.0, 3.6], indent=-(d.left - start))
    logo, mid, seal = t.rows[0].cells
    for c in (logo, mid, seal):
        c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    d.picture(logo, "letterhead_wsp.png", 5.0)
    d.p(("ජල සම්පාදන ව්‍යාපෘති අංශය", {"bold": True, "size": 18}), cell=mid, align=CENTER)
    d.p(("Water Supply Projects Division", {"font": "Arial Black", "size": 14}), cell=mid, align=CENTER, after=2)
    d.p(("ජාතික ජල සම්පාදන හා ජලාපවහන මණ්ඩලය", {"bold": True, "size": 13.5}), cell=mid, align=CENTER)
    d.p(("NATIONAL WATER SUPPLY & DRAINAGE BOARD", {"font": TNR, "bold": True, "size": 11}), cell=mid, align=CENTER,
        after=2)
    d.p(("ගාලු පාර, රත්මලාන. ", {"bold": True, "size": 12}), ("Galle Road, Ratmalana.", {"font": TNR, "bold": True,
                                                                                         "size": 10}),
        cell=mid, align=CENTER)
    d.picture(seal, "letterhead_nwsdb.png", 2.7, align=RIGHT)
    si = {"bold": True, "size": 11}
    en = {"font": TNR, "bold": True, "size": 10}
    par = d.p(("දු.ක.", si), ("(Phone):- 011 2626477      ", en), ("ෆැක්ස් ", si), ("(Fax):- 011 2625442     ", en),
              ("ඊමේල් ", si), ("(E-mail) :-  addlgmwsp@gmail.com", en),
              align=CENTER, before=6, left=-(d.left - 0.1), right=-(d.right - 0.1))
    d.rule_below(par)


def copies(d: _Doc, rows, indent: float, widths):
    """Copies list: number | recipient | "- purpose" (the purpose wraps under itself).
    `indent` and `widths` place the number, recipient and dash columns (cm from the left margin)."""
    t = d.table(widths, indent=indent, tight=True)
    for i, (no, who, why) in enumerate(rows):
        cells = t.rows[0].cells if i == 0 else d.add_row(t).cells
        after = 0 if i == len(rows) - 1 else 9
        d.p(no, cell=cells[0], after=after)
        d.p(who, cell=cells[1], after=after)
        d.p(f"-\t{why}", cell=cells[2], left=0.45, first=-0.45, tabs=[0.45], after=after)
    return t


def ref_line(d: _Doc, label=""):
    """Letter No. on the left, date on the right."""
    d.p(f"{label}{{{{letter_no}}}}\t{{{{letter_date:ymd}}}}", tabs=[(15.6, WD_TAB_ALIGNMENT.RIGHT)], before=22,
        after=12)


def addressee_si(d: _Doc):
    d.p("{{name_si}} {{title_si}}")
    d.p("{{address}}")


# ---------------------------------------------------------------------------
# the office's formats
# ---------------------------------------------------------------------------
def extension_letter(path: str) -> str:
    """කොන්ත්‍රාත් සේවා කාලය දීර්ඝ කිරීම – O&M staff (no letter head; the office address is at the top right)."""
    d = _Doc("Calibri", 11, top=2.3, line=1.15)
    x = 8.3                                 # the office address block, on the right half
    for i, line in enumerate(("මගේ අංකය : {{letter_no}}", "ජල සම්පාදන ව්‍යාපෘති අංශය,",
                              "ජාතික ජල සම්පාදන හා ජලාපවහන මණ්ඩලය", "රත්මලාන.")):
        d.p(line, left=x, after=11 if i == 3 else 0)
    d.p("{{letter_date:ymd}}", left=x, after=22)
    d.p("ව්‍යාපෘති අධ්‍යක්ෂ")
    d.p("{{project_short_si}} මඟින්,")
    d.p("{{name_si}} {{title_si}}", after=22)
    d.p("කොන්ත්‍රාත් සේවා කාලය දීර්ඝ කිරීම - {{name_si}} {{title_si}}\n"
        "{{designation_si}} (කොන්ත්‍රාත්) - සේ.අ: {{emp_no}}", bold=True, underline=True, align=CENTER, after=16)
    d.p("මගේ අංක {{appointment_letter_no}} හා {{appointment_letter_date:ymd}} දිනැති ලිපියෙන් ඔබ මණ්ඩලය යටතේ "
        "ක්‍රියාත්මක වන {{project_si}} හි {{designation_si}} තනතුරකට කොන්ත්‍රාත් පදනම මත පත් කර "
        "තිබුණි.", align=JUSTIFY, after=11)
    for no, text in (
            ("2.", "{{duty_report_date:ymd}} දින සිට ඔබ සේවයේ අවශ්‍යතාව මත {{region_si}} යටතේ {{office_si}} "
                   "කාර්යාලය වෙත අනුයුක්ත කර ඇති අතර එම ව්‍යාපෘති කොන්ත්‍රාත් සේවා කාලය {{current_end:ymd}} දිනෙන් "
                   "අවසන් වේ."),
            ("3.", "සේවයේ අවශ්‍යතාව හා කළමනාකාරිත්වයේ අනුමැතිය මත ඔබගේ කොන්ත්‍රාත් සේවා කාලය {{from_date:ymd}} "
                   "දින සිට {{to_date:ymd}} දින දක්වා දීර්ඝ කරන ලද බව මෙයින් දන්වමි."),
            ("4.", "{{from_date:ymd}} දින සිට ඉදිරියට ඔබට රු. {{salary}}ක මාසික මුළු දීමනාවක් ගෙවනු ලැබේ. (මීට "
                   "අමතරව ඔබට ජීවන වියදම් දීමනාවද ගෙවනු ලැබේ.)"),
            ("5.", "{{appointment_letter_date:ymd}} දිනැති ලිපියෙහි සෙසු කොන්දේසිවල වෙනසක් සිදු නොවේ.")):
        d.p(f"{no}\t{text}", align=JUSTIFY, left=1.27, first=-1.27, tabs=[1.27], after=11)
    d.gap(40)
    d.p("{{signatory_name_si}}\tඅ.කළේ / {{gm_name_si}}", tabs=[10.16], keep_next=True)
    d.p("{{signatory_designation_si}}\t{{gm_designation_si}}", tabs=[10.16], after=30)
    d.p("පිටපත් :", after=8, keep_next=True)
    copies(d, [("1.", "නියෝජ්‍ය සාමාන්‍යාධිකාරී (මුදල්)",
                "{{from_date:month_si}} මස සිට පරිගණක පද්ධතිය යාවත්කාලීන කිරීමට කටයුතු කර ඇත."),
               ("2.", "නියෝජ්‍ය සාමාන්‍යාධිකාරී (අ/වි)", "දැන ගැනීම සඳහා"),
               ("3.", "{{region_si}}", "දැන ගැනීම සඳහා"),
               ("4.", "ව්‍යාපෘති අධ්‍යක්ෂ ({{project_short_si}})", "අ.ක.ස.")],
           indent=0.64, widths=[0.63, 8.19, 7.1])
    return d.save(path)


def service_certificate(path: str) -> str:
    """TO WHOM IT MAY CONCERN – CERTIFICATE OF SERVICE (English)."""
    d = _Doc(TNR, 13, top=0.8)
    letterhead(d)
    ref_line(d)
    d.p("TO WHOM IT MAY CONCERN", bold=True, underline=True, size=14, before=12)
    d.p("CERTIFICATE OF SERVICE", bold=True, underline=True, size=14, after=16)
    rows = [("1.", "Name Of Officer", "{{title}} {{name}}"),
            ("2.", "Period Of Service", "{{service_from:dmy}}  to  {{service_end:dmy}}"),
            ("3.", "Position held", "{{designation}}"),
            ("4.", "Name of the Projects", "{{projects_served}}"),
            ("5.", "Nature Of Employment", "{{appointment_basis}}"),
            ("6.", "Cause Leaving the Project", "{{leaving_reason}}")]
    t = d.table([0.59, 5.4, 1.27, 8.94], indent=0.36, tight=True)
    for i, (no, what, value) in enumerate(rows):
        cells = t.rows[0].cells if i == 0 else d.add_row(t).cells
        after = 6 if i == len(rows) - 1 else 24
        for c, text in zip(cells, (no, what, ":", value)):
            d.p(text, cell=c, after=after)
    d.p("During the period of {{his_her}} service in the Project, {{his_her}} work, attendance and conduct have "
        "been good.", align=JUSTIFY, before=18)
    d.gap(60)
    d.p("{{signatory_name}}", bold=True, keep_next=True)
    d.p("{{signatory_designation}}", bold=True)
    return d.save(path)


def end_of_service_letter(path: str) -> str:
    """ව්‍යාපෘති කොන්ත්‍රාත් සේවය අවසන් කිරීම – the letter ending the contract service ("resigned letter")."""
    d = _Doc("Calibri", 11, top=0.8)
    letterhead(d)
    ref_line(d, "මගේ අංකය : ")
    addressee_si(d)
    d.p("ව්‍යාපෘති කොන්ත්‍රාත් සේවය අවසන් කිරීම\n"
        "{{name_si}} {{title_si}} / {{designation_si}} (ව්‍යාපෘති කොන්ත්‍රාත්) /\n"
        "සේ. අංක - {{emp_no}}", bold=True, underline=True, align=CENTER, before=4, after=14)
    d.p("{{reason_si}} හේතුවෙන් {{service_end:ymd}} දින සිට {{project_si}} යටතේ {{office_si}} කාර්යාලයට අදාළව ඔබගේ "
        "සේවය අවසන් කරන බව මෙම ලිපිය මඟින් දන්වමි.", align=JUSTIFY, first=1.27, after=11)
    d.p("02.\tඒ අනුව {{project_si}} යටතේ {{office_si}} කාර්යාලයේ ව්‍යාපෘති කොන්ත්‍රාත් පදනම මත ඔබ සේවය කළ "
        "අවසන් දිනය {{last_day:ymd}} වේ.", align=JUSTIFY, tabs=[1.27], after=11)
    d.gap(56)
    d.p("{{signatory_name_si}}", keep_next=True)
    d.p("{{signatory_designation_si}}", after=30)
    d.p("පිටපත් -", after=12, keep_next=True)
    copies(d, [("1.", "නියෝජ්‍ය සාමාන්‍යාධිකාරී (මුදල්)",
                "ව්‍යාපෘති කොන්ත්‍රාත් පදනමට අදාළව අවසන් මස වැටුප් විස්තරය හා අයවීම් වාර්තාවක් එවීම සඳහා. "
                "({{service_end:month_si}} මස සිට පරිගණක පද්ධතිය හරහා වැටුප් නතර කිරීමට කටයුතු කර ඇත)"),
               ("2.", "නියෝජ්‍ය සාමාන්‍යාධිකාරී (අ/වි)", "දැ.ගැ.ස."),
               ("3.", "ව්‍යාපෘති අධ්‍යක්ෂ ({{project_short_si}})", "දැ.ගැ.ස."),
               ("4.", "{{office_si}}", "මණ්ඩලීය බඩු බාහිරාදිය නිසි පරිදි භාර ගෙන ඒ පිළිබඳ වාර්තාවක් එවීමට හා "
                                       "නිවාඩු විස්තර එවීමට")],
           indent=1.27, widths=[0.63, 6.99, 7.67])
    return d.save(path)


def release_letter(path: str) -> str:
    """Release letter: confirms the end of service once the clearances are complete, and thanks the staff member."""
    d = _Doc("Calibri", 11, top=0.8)
    letterhead(d)
    ref_line(d)
    addressee_si(d)
    d.p("ව්‍යාපෘති කොන්ත්‍රාත් සේවය අවසන් කිරීම\n"
        "{{name_si}} {{title_si}} / {{designation_si}} / සේ.අංක - {{emp_no}}", bold=True, underline=True,
        align=CENTER, before=4, after=14)
    d.p("උක්ත මැයෙන් යුත් මාගේ සමාංක හා {{end_letter_date:ymd}} දිනැති ලිපිය හා බැඳේ.", after=11)
    d.p("ව්‍යාපෘති කොන්ත්‍රාත් සේවය අවසන් කිරීමට අදාළ කරුණු සම්පූර්ණ කර ඇති බැවින්, {{service_end:ymd}} දින සිට "
        "{{project_si}} යටතේ {{office_si}} කාර්යාලයට අදාළව ඔබගේ සේවය අවසන් කරන බව දන්වන අතර, ඔබගෙන් "
        "ව්‍යාපෘතියට ඉටු වූ සේවයට මණ්ඩලයේ කෘතඥතාවද පළ කර සිටිමු.", align=JUSTIFY, after=11)
    d.gap(56)
    d.p("{{signatory_name_si}}", keep_next=True)
    d.p("{{signatory_designation_si}}", after=24)
    d.p("පිටපත් -", after=12, keep_next=True)
    copies(d, [("01.", "නියෝජ්‍ය සාමාන්‍යාධිකාරී (මුදල්)",
                "ඔබගේ අංක {{finance_ref}} හා {{finance_date:ymd}} දිනැති ලිපියට අනුව අයවීමට මුදලක් නොමැති බැවින් "
                "{{last_day:ymd}} දින දක්වා ගෙවා නොමැති වැටුපක් ඇත්නම් නිදහස් කිරීමට."),
               ("02.", "නියෝජ්‍ය සාමාන්‍යාධිකාරී (අ/විගණන)", "දැන ගැනීම සඳහා"),
               ("03.", "නියෝජ්‍ය සාමාන්‍යාධිකාරී (කා.ස.)", "සේ.අ.අ. / සේ.භා.අ. නිදහස් කිරීමට"),
               ("04.", "ව්‍යාපෘති අධ්‍යක්ෂ ({{project_short_si}})", "දැන ගැනීම සඳහා"),
               ("05.", "{{office_si}}", "දැන ගැනීම සඳහා")],
           indent=1.26, widths=[0.66, 7.0, 7.64])
    return d.save(path)


def appointment_letter(path: str) -> str:
    """කොන්ත්‍රාත් පදනම මත පත් කිරීම – appointment of project staff on contract (Sinhala, on the letter head)."""
    d = _Doc("Calibri", 11, top=0.8, right=2.54)
    letterhead(d)
    ref_line(d)
    addressee_si(d)
    d.p("{{salutation_si}},", before=18, after=12)
    d.p("කොන්ත්‍රාත් පදනම මත {{designation_si}} තනතුරකට පත් කිරීම", bold=True, underline=True, align=CENTER,
        after=12)
    d.p("{{interview_date:month_si}} මස පැවති සම්මුඛ පරීක්ෂණයේ ප්‍රතිඵල මත වහාම ක්‍රියාත්මක වන පරිදි ඔබ "
        "{{project_si}} යටතේ {{designation_si}} තනතුරකට හුදෙක්ම කොන්ත්‍රාත් පදනම මත {{period_si}} කාලයක් සඳහා පත් "
        "කර ඇති බැව් සතුටින් දන්වමි. මෙම {{period_si}} සේවා කාලය ඔබ සේවයට වාර්තා කළ දින සිට ආරම්භ වේ.",
        align=JUSTIFY, after=11)
    for no, text in (
            ("02.", "ඔබගේ සේවා යෝජකයා වනුයේ ඉහත ව්‍යාපෘතියේ ව්‍යාපෘති අධ්‍යක්ෂවරයාය. පරිපාලනමය අවශ්‍යතාව මත "
                    "වැටුප් ගෙවීම් කටයුතු, සේවක අර්ථසාධක අරමුදල් කටයුතු හා සේවා නියුක්තිකයන්ගේ භාර අරමුදල් කටයුතු "
                    "ජාතික ජල සම්පාදන හා ජලාපවහන මණ්ඩලයේ පවතින පද්ධතීන් හරහා සිදු කරනු ඇත."),
            ("03.", "තාවකාලික කොන්ත්‍රාත් පත්වීම් කාල සීමාව තුළ ඔබට පවරනු ලබන රාජකාරි මොනවාද යන්න ඔබ අනුයුක්ත "
                    "කරන අංශයේ අංශ ප්‍රධානියා විසින් තීරණය කරනු ඇත. එම පත්වීම හේතුවෙන් ඔබ කිසි ලෙසකින්වත් ස්ථිර "
                    "තනතුරක් ලැබීමට හිමිකමක් නොලබන අතර, ස්ථිර සේවකයන් ලබන වෙනත් වරප්‍රසාද හා අයිතිවාසිකම් "
                    "භුක්ති විඳීමට ඔබ හිමිකමක් නොලබනු ඇත. තාවකාලිකව පවරනු ලබන රාජකාරි ඉටු කෙරෙන කාල සීමාව තුළ "
                    "ඔබගේ සේවයට පැමිණීම, වැඩ හා හැසිරීම පිළිබඳව මණ්ඩලය සෑහීමකට පත් නොවුවහොත් පෙර දැනුම්දීමක් ඇතිව හෝ "
                    "නැතිව කොන්ත්‍රාත් ගිවිසුම අවලංගු කරනු ලැබේ."),
            ("04.", "ඔබට සියලු දීමනා සහිතව රු. {{salary}}ක මාසික දීමනාවක් ගෙවනු ලැබේ. (මීට අමතරව ඔබට ජීවන "
                    "වියදම් දීමනාවද ගෙවනු ලැබේ.)"),
            ("05.", "රාජකාරි සඳහා ඔබ ව්‍යාපෘති අධ්‍යක්ෂ ({{project_short_si}}) වෙත අනුයුක්ත කරන අතර, රාජකාරි සඳහා "
                    "වාර්තා කිරීමට ප්‍රථම ඔබගේ සහතික පත්‍ර හා ඒවායේ සහතික කළ පිටපත් ව්‍යාපෘති "
                    "අධ්‍යක්ෂ ({{project_short_si}}) වෙත භාර දී අර්ථසාධක අරමුදල් කටයුතු සඳහා අවශ්‍ය ආකෘති පත්‍ර එදිනට අත්සන් "
                    "කර ආපසු භාර දිය යුතු වේ."),
            ("06.", "ඔබ සේවක අර්ථසාධක අරමුදලට දායක විය යුතු අතර, ඔබ සේවයේ යෙදී සිටින තෙක් 1958 අංක 15 දරන "
                    "සේවක අර්ථසාධක අරමුදල් පනත යටතේ එහි සාමාජිකත්වය දැරිය යුතු වේ. ඔබ විසින් මෙම අරමුදලට ඔබගේ මාසික "
                    "දීමනාවෙන් 8%ක් ගෙවිය යුතු අතර, ව්‍යාපෘතිය විසින් 12%ක මුදලක් ගෙවනු ලැබේ. මීට අමතරව 3%ක මුදලක් "
                    "ඔබ වෙනුවෙන් සේවා නියුක්තිකයන්ගේ භාර අරමුදලට ගෙවනු ලැබේ."),
            ("07.", "නියමිත රාජකාරි විශ්වාසවන්ත ලෙස හා අවංක ලෙස ඉටු කරන බවට ඇප වීම පිණිස කිසියම් මුදලක් තබන ලෙස "
                    "ඔබට නියම කරනු ලැබුවහොත්, ඇප මුදල ඔබ විසින් තැබිය යුතු වේ. ඔබ මෙම පත්වීම එහි සඳහන් "
                    "කොන්දේසිවලට යටත්ව භාර ගන්නේ නම් මේ සමඟ එවනු ලබන දෙවන පිටපත අත්සන් කර අංශ ප්‍රධානියා මඟින් ආපසු "
                    "එවිය යුතු වේ."),
            ("08.", "ඔබගේ සේවා නියුක්තිය පිළිබඳ කොන්ත්‍රාත්තුව කවර හෝ පාර්ශ්වයක් විසින් ලිත් මසක දැනුම්දීමකින් "
                    "හෝ එසේ දැනුම්දීම වෙනුවෙන් මසක වැටුප් ගෙවීමෙන් හෝ අවසන් කිරීමේ කොන්දේසියට යටත් වේ."),
            ("09.", "මෙම ලිපියේ සඳහන් දින සිට දෙසතියක් ඇතුළත ඔබ විසින් මෙම ලිපියේ සඳහන් කොන්දේසිවලට යටත්ව "
                    "නියම කර ඇති ස්ථානයේ ඉහත සඳහන් තනතුර භාර ගන්නා / නොගන්නා බවද දැන්විය යුතුය. එසේ "
                    "නොකළහොත් දෙසතියක් ඇතුළත මෙම පත්වීම අවලංගු වේ. සේවා ස්ථානය වෙනස් වීම සඳහා කරන ඉල්ලීම් "
                    "සලකා බලනු නොලැබේ. ඔබ සේවයට වාර්තා කළ යුතු ලිපිනය පහත දක්වා ඇත.")):
        d.p(f"{no}\t{text}", align=JUSTIFY, left=1.27, first=-1.27, tabs=[1.27], after=11)
    # where to report: the project office
    for line in ("ව්‍යාපෘති අධ්‍යක්ෂ", "{{project_si}}", "ජාතික ජල සම්පාදන හා ජලාපවහන මණ්ඩලය"):
        d.p(line, bold=True, left=2.5, keep_next=True)
    d.p("{{project_address_si}}", bold=True, left=2.5, after=22)
    d.p("මෙයට විශ්වාසී,", keep_next=True)
    d.gap(56)
    d.p("{{signatory_name_si}}", keep_next=True)
    d.p("{{signatory_designation_si}}", after=24)
    d.p("පිටපත්", after=10, keep_next=True)
    copies(d, [("1.", "නියෝජ්‍ය සාමාන්‍යාධිකාරී (මුදල්)", "දැන ගැනීම සඳහා"),
               ("2.", "නියෝජ්‍ය සාමාන්‍යාධිකාරී (අ/විගණන)", "දැන ගැනීම සඳහා"),
               ("3.", "ව්‍යාපෘති අධ්‍යක්ෂ ({{project_short_si}})",
                "රාජකාරියට වාර්තා කළ පසු මා වෙත නව ආකෘතියට අනුව දැන්වීමට")],
           indent=0.63, widths=[0.64, 7.43, 7.2])
    # the acceptance slip, cut off and returned by the staff member
    cut = d.p("", before=10, after=24, keep_next=True)
    _border(cut, "bottom", "dashSmallGap", sz=4, space=1)
    d.p("ඉහත කොන්දේසි පිළිගෙන ....................... දින ඉහත තනතුරේ රාජකාරියට වාර්තා කරමි / "
        "නොකරමි.", after=30, keep_next=True)
    for i, lbl in enumerate(("අත්සන", "නම", "දිනය")):
        d.p(f"{lbl}\t........................................................", tabs=[2.5], after=0 if i == 2 else 28,
            keep_next=i < 2)
    return d.save(path)


DOTS = "…………………"


def gratuity_form(path: str) -> str:
    """PARTICULARS FOR THE AWARD OF A GRATUITY UNDER ACT NO. 12 OF 1983 – two pages, English."""
    d = _Doc(TNR, 12, top=1.8, right=2.0, bottom=1.5, left=2.2)
    for line in ("PARTICULARS FOR THE AWARD OF A GRATUITY", "UNDER ACT NO. 12 OF 1983",
                 "(To be furnished by Subject Clerk in triplicate)"):
        d.p(line, bold=True, align=CENTER)
    d.gap(20)

    def rows(t, items, first=True, after=12):
        """Fill table `t`: one row per item (a tuple of cell texts; a cell may be a list of parts)."""
        out = []
        for i, item in enumerate(items):
            cells = t.rows[0].cells if first and i == 0 else d.add_row(t).cells
            for c, text in zip(cells, item):
                if text is None:
                    continue
                parts = text if isinstance(text, list) else [text]
                d.p(*parts, cell=c, after=after)
            out.append(cells)
        return out

    # 1 – 5: the staff member
    t = d.table([0.8, 9.2, 6.8], tight=True)
    r = rows(t, [("1", "P.F. No : {{personal_file_no}}", "Emp. No. {{emp_no}}"),
                 ("2", "Name of Employee : {{title}} {{name}}", None),
                 ("3", "Address : {{address}}", None),
                 ("4", "Post last held : {{designation}}", ""),
                 ("5", "Period of service under the\nBoard of not less than 5 yrs.",
                  "Date of Appointment : {{appointment_date:dmy}}\nDate of {{leaving_kind}} : {{service_end:dmy}}")])
    place = r[1][2].merge(r[2][2])
    d.p(("Work Place : {{work_place}}\n{{project}}", {"size": 11}), cell=place, after=12)
    d.p("(Delete inappropriate words)", cell=r[4][2], after=16)

    # 6: salary last drawn
    t = d.table([0.8, 1.1, 5.6, 4.3, 0.6, 4.4], tight=True)
    r = rows(t, [("6", None, None, None, None, None)], after=0)
    head = r[0][1].merge(r[0][2])
    d.p("Particulars of Salary /\n    wage last drawn", cell=head, after=0)
    d.p("Per Month /\n(Monthly Salaries)\n(Rs. Cts.)", cell=r[0][3], align=CENTER, after=4)
    d.p("Per Day\n(Daily Paid)\n(Rs. Cts.)", cell=r[0][5], align=CENTER, after=4)
    items = [("I)", "Basic Salary\n(Consolidated / Wage)", "{{salary}}"),
             ("II)", "Cost of Living Allowance", "{{cola}}"),
             ("", "Professional Allowance", "{{professional_allowance}}"),
             ("", [("Similar Allowances", {"bold": True, "underline": True})], ""),
             ("", "a)  Compensatory Allowance", "{{compensatory_allowance}}"),
             ("", "", DOTS)]
    for roman, what, month in items:
        cells = d.add_row(t).cells
        d.p(roman, cell=cells[1], after=2)
        d.p(*(what if isinstance(what, list) else [what]), cell=cells[2], after=2)
        d.p(month, cell=cells[3], align=CENTER, after=2)
        d.p(DOTS if month else "", cell=cells[5], align=CENTER, after=2)
    cells = d.add_row(t).cells
    d.p("Total", cell=cells[2], align=CENTER, before=4)
    d.p("{{total_salary}}", cell=cells[3], align=CENTER, before=4)
    for c in (cells[3], cells[5]):
        _cell_border(c, top="single", bottom="double")
    d.gap(16)

    # 7: breaks in service, then the clerks' initials and the notes
    t = d.table([0.8, 16.0], tight=True)
    rows(t, [("7", "Breaks in Service, if any :  {{service_breaks}}")])
    d.p("\tFrom\tTo\tReasons", bold=True, tabs=[2.0, 8.6, 13.6], before=6, after=14)
    d.p("Intls. & date of Subject Clerk :", after=48)
    hro = d.p("Intls. & date of HRO (after checking above particulars)")
    _border(hro, "bottom", "single", sz=6, space=1)
    t = d.table([1.7, 1.0, 14.1], tight=True)
    rows(t, [("Note :", "(a)", "Gratuity is payable within 30 days of termination of service"),
             ("", "(b)", "One copy to be retained in Personal File"),
             ("", "(c)", "Two copies to be given for calculation of gratuity")], after=0)

    # page 2: the calculation
    two = d.p("- 02 -", align=CENTER, after=14)
    two.paragraph_format.page_break_before = True
    t = d.table([0.8, 7.4, 1.4, 0.8, 6.4], tight=True)
    r = rows(t, [("1", None, None, None, None)], after=4)
    d.p("No. of completed years of service under the Board\n(12 months to be reckoned as one year)",
        cell=r[0][1].merge(r[0][4]), after=4)
    yrs = d.table([0.8, 4.6, 4.6, 6.8], tight=True)
    u = {"underline": True}
    rows(yrs, [("", [("From", u)], [("To", u)], [("No. of completed years", u)]),
               ("", "{{appointment_date:dmy}}", "{{service_end:dmy}}", "{{completed_years}}")], after=0)
    for row in yrs.rows:
        for c in row.cells[1:3]:
            c.paragraphs[0].alignment = CENTER
    d.gap(14)
    t = d.table([0.8, 7.4, 1.4, 0.8, 6.4], tight=True)
    r = rows(t, [("2", "Rate of Gratuity for each\nyear of completed service", "Rs.", "-", "{{gratuity_rate}}"),
                 ("3", "Gross amount of Gratuity due", "Rs.", "-", "{{gratuity_gross}}"),
                 ("4", ["Deduction, if any, in the case of an employee whose services have been terminated for "
                        "reasons of fraud, wilful damage to property or causing the loss of goods, articles or "
                        "property, ", ("to the extent of the damage or loss caused by him", u)], "Rs.", "",
                  "{{deduction}}"),
                 ("5", "Net amount of Gratuity payable :", "Rs.", "-", [("{{gratuity_net}}", {"bold": True})]),
                 ("6", ["Intls. and date of ", ("Gratuity Clerk", u)], "", "", ""),
                 ("7", ["Intls. and date of ", ("Staff Officer", u), "\nafter checking :\t", ("Correct", u)], "", "",
                  ""),
                 ("8", "Addl. GM's approval with Intls. and\ndate", "", "", "Approved."),
                 ("9", ["Names and addresses of Heirs, in the\nevent of death before ", ("receiving payment", u)],
                  "", "", ""),
                 ("10", "Date of payment", ":", "", ""),
                 ("11", "Bank Details : {{bank_details}}", None, None, None)], after=14)
    rate_cell = r[0][4]
    rate_cell.paragraphs[-1].paragraph_format.space_after = Pt(2)
    d.p("Half a month's salary last drawn in the case of a monthly ", ("rated", u), " employee ", ("or", u),
        " 14 days' salary in the case of any other employee. (Note : Total of item 6 overleaf is to be taken as ",
        ("monthly", u), " salary for this purpose.)", cell=rate_cell, size=11, after=14)
    r[6][1].paragraphs[0].paragraph_format.tab_stops.add_tab_stop(Cm(3.0))
    bank = r[9][1].merge(r[9][4])
    bank.paragraphs[0].paragraph_format.left_indent = Cm(3.0)
    bank.paragraphs[0].paragraph_format.first_line_indent = Cm(-3.0)
    # the register number, small at the foot of each page, to match the paper with the letters register
    fp = d.doc.sections[0].footer.paragraphs[0]
    fp.alignment = RIGHT
    _style_run(fp.add_run("{{letter_no}}"), size=8, color="7F7F7F")
    return d.save(path)


def _border(par, side="bottom", val="single", sz=6, space=1, color="000000"):
    """A line along one side of a paragraph (val: single, dashed, double…)."""
    ppr = par._p.get_or_add_pPr()
    bdr = ppr.find(qn("w:pBdr"))
    if bdr is None:
        bdr = _insert_ordered(ppr, OxmlElement("w:pBdr"), _PPR_ORDER)
    b = OxmlElement(f"w:{side}")
    for k, v in (("val", val), ("sz", str(sz)), ("space", str(space)), ("color", color)):
        b.set(qn("w:" + k), v)
    bdr.append(b)


_TCPR_ORDER = ["cnfStyle", "tcW", "gridSpan", "hMerge", "vMerge", "tcBorders", "shd", "noWrap", "tcMar",
               "textDirection", "tcFitText", "vAlign", "hideMark"]


def _cell_border(cell, **sides):
    """Lines on the sides of a table cell, e.g. top="single", bottom="double" (an accounts total)."""
    tcpr = cell._tc.get_or_add_tcPr()
    b = tcpr.find(qn("w:tcBorders"))
    if b is None:
        b = _insert_ordered(tcpr, OxmlElement("w:tcBorders"), _TCPR_ORDER)
    for side in ("top", "left", "bottom", "right"):
        if side in sides:
            e = OxmlElement(f"w:{side}")
            for k, v in (("val", sides[side]), ("sz", "6" if sides[side] == "single" else "4"), ("space", "0"),
                         ("color", "000000")):
                e.set(qn("w:" + k), v)
            b.append(e)


BUILDERS = {
    "Appointment letter": appointment_letter,
    "Contract extension letter": extension_letter,
    "Service certificate": service_certificate,
    "End of service letter": end_of_service_letter,
    "Release letter": release_letter,
    "Gratuity particulars": gratuity_form,
}
