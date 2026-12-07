"""The built-in letter formats, written as Word (.docx) files with {{fields}}.

Four of them reproduce the Water Supply Projects Division's own letters:

* Contract extension letter (O&M staff) – Sinhala
* Service certificate – English, on the division's letter head
* End of service letter (the "resigned letter") – Sinhala, on the letter head
* Release letter – Sinhala, on the letter head

The appointment, foreign travel and "other" letters use the same letter head with English text until the office
uploads its own formats.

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
    d.p(("ජලසම්පාදන ව්‍යාපෘති අංශය", {"bold": True, "size": 18}), cell=mid, align=CENTER)
    d.p(("Water Supply Projects Division", {"font": "Arial Black", "size": 14}), cell=mid, align=CENTER, after=2)
    d.p(("ජාතික ජලසම්පාදන හා ජලාපවහන මණ්ඩලය", {"bold": True, "size": 13.5}), cell=mid, align=CENTER)
    d.p(("NATIONAL WATER SUPPLY & DRAINAGE BOARD", {"font": TNR, "bold": True, "size": 11}), cell=mid, align=CENTER,
        after=2)
    d.p(("ගාලුපාර , රත්මලාන.", {"bold": True, "size": 12}), ("Galle Road, Ratmalana.", {"font": TNR, "bold": True,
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
    """කොන්ත්‍රාත් සේවාකාලය දීර්ඝ කිරීම – O&M staff (no letter head; the office address is at the top right)."""
    d = _Doc("Calibri", 11, top=2.3, line=1.15)
    x = 8.9
    for i, line in enumerate(("මගේ අංකය : {{letter_no}}", "ජලසම්පාදන ව්‍යාපෘති අංශය,",
                              "ජාතික ජලසම්පාදන හා ජලාපවහන මණ්ඩලය", "රත්මලාන.")):
        d.p(line, left=x, after=11 if i == 3 else 0)
    d.p("{{letter_date:ymd}}", left=x, after=22)
    d.p("ව්‍යාපෘති අධ්‍යක්ෂක")
    d.p("{{project_short_si}} මඟින්,")
    d.p("{{name_si}} {{title_si}}", after=22)
    d.p("කොන්ත්‍රාත් සේවාකාලය දීර්ඝ කිරීම - {{name_si}} {{title_si}}\n"
        "{{designation_si}} (කොන්ත්‍රාත්) - සේ.අ: {{emp_no}}", bold=True, underline=True, align=CENTER, after=16)
    d.p("මගේ අංක {{appointment_letter_no}} හා {{appointment_letter_date:ymd}} දිනැති ලිපියෙන් ඔබව මණ්ඩලය යටතේ "
        "ක්‍රියාත්මක වන ව්‍යාපෘති යටතේ {{project_si}} හි {{designation_si}} තනතුරකට කොන්ත්‍රාත් පදනම මත පත්කර "
        "තිබුණි.", align=JUSTIFY, after=11)
    for no, text in (
            ("2.", "{{duty_report_date:ymd}} දින සිට ඔබ සේවයේ අවශ්‍යතාවය මත {{region_si}} යටතේ {{office_si}} "
                   "කාර්යාලය වෙත අනුයුක්ත කර ඇති අතර එම ව්‍යාපෘති කොන්ත්‍රාත් සේවා කාලය {{current_end:ymd}} දිනෙන් "
                   "අවසන් වේ."),
            ("3.", "සේවයේ අවශ්‍යතාවය හා කළමණාකාරීත්වයේ අනුමැතිය මත ඔබගේ කොන්ත්‍රාත් සේවා කාලය {{from_date:ymd}} "
                   "දින සිට {{to_date:ymd}} දින දක්වා දීර්ඝ කරන ලද බව මෙයින් දන්වමි."),
            ("4.", "{{from_date:ymd}} දින සිට ඉදිරියට ඔබට රු {{salary}}ක මාසික මුළු දීමනාවක් ගෙවනු ලැබේ. (මීට "
                   "අමතරව ඔබට ජීවන වියදම් දීමනාවද ගෙවනු ලැබේ)"),
            ("5.", "{{appointment_letter_date:ymd}} දිනැති ලිපියෙහි සෙසු කොන්දේසි වල වෙනසක් සිදු නොවේ.")):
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
    d.p("02.\tඒ අනුව {{project_si}} යටතේ {{office_si}} කාර්යාලය යටතේ ව්‍යාපෘති කොන්ත්‍රාත් පදනම මත ඔබ සේවය කළ "
        "අවසන් දිනය {{last_day:ymd}} දිනය වේ.", align=JUSTIFY, tabs=[1.27], after=11)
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
        "ව්‍යාපෘතියට ඉටුවූ සේවයට මණ්ඩලයේ කෘතඥතාවයද පළ කර සිටිමු.", align=JUSTIFY, after=11)
    d.gap(56)
    d.p("{{signatory_name_si}}", keep_next=True)
    d.p("{{signatory_designation_si}}", after=24)
    d.p("පිටපත් -", after=12, keep_next=True)
    copies(d, [("01.", "නියෝජ්‍ය සාමාන්‍යාධිකාරී (මුදල්)",
                "ඔබගේ අංක {{finance_ref}} හා {{finance_date:ymd}} දිනැති ලිපියට අනුව අයවීමට මුදලක් නොමැති බැවින් "
                "{{last_day:ymd}} දින දක්වා ගෙවා නොමැති වැටුපක් ඇත්නම් නිදහස් කිරීමට."),
               ("02.", "නියෝජ්‍ය සාමාන්‍යාධිකාරී (අ/විගණන)", "දැන ගැනීම සඳහා"),
               ("03.", "නියෝජ්‍ය සාමාන්‍යාධිකාරී (කා.ස.)", "සේ.අ.අ. / සේ.භා.අ. නිදහස් කිරීමට"),
               ("04.", "ව්‍යාපෘති අධ්‍යක්ෂක ({{project_short_si}})", "දැන ගැනීම සඳහා"),
               ("05.", "{{office_si}}", "දැන ගැනීම සඳහා")],
           indent=1.26, widths=[0.66, 7.0, 7.64])
    return d.save(path)


# ---------------------------------------------------------------------------
# generic English formats (until the office uploads its own)
# ---------------------------------------------------------------------------
def generic_letter(path: str, letter_type: str, subject: str, paras: list[str], footer_note: str) -> str:
    d = _Doc("Calibri", 11.5, top=0.8)
    letterhead(d)
    ref_line(d, "My No: ")
    d.p("{{title}} {{name}}\n{{designation}}\n{{work_place}}", after=10)
    d.p("Dear {{salutation}},", after=6)
    d.p(subject, bold=True, underline=True, after=10)
    for i, text in enumerate(paras, start=1):
        d.p(f"{i:02d}.  {text}" if len(paras) > 1 else text, align=JUSTIFY, after=6)
    d.gap(36)
    d.p("………………………………………")
    d.p("{{signatory_name}}", bold=True)
    d.p("{{signatory_designation}}")
    d.p("{{signatory_for}}", after=14)
    d.p("Copies to:", bold=True, size=10)
    d.p("{{copies_to}}", size=10)
    fp = d.doc.sections[0].footer.paragraphs[0]
    _style_run(fp.add_run(footer_note), size=7, color="94A3B8")
    return d.save(path)


BUILDERS = {
    "Contract extension letter": extension_letter,
    "Service certificate": service_certificate,
    "End of service letter": end_of_service_letter,
    "Release letter": release_letter,
}
