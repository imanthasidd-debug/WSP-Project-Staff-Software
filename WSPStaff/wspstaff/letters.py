"""Letters from Word (.docx) formats with {{placeholders}}.

* Each letter type has a built-in default format so the program works from day one.
* HR can upload NWSDB's own formats (Data & Settings → Letter formats). Any {{name}} written in the
  Word file is filled in: known names come from the records (see PLACEHOLDERS); any other name, e.g.
  {{country}} or {{flight_no}}, becomes a box in the letter window for the officer to type.
* Replacement keeps the Word formatting of the surrounding text (fonts, bold, tables, headers, footers).
"""
from __future__ import annotations

import os
import re
import tempfile
from datetime import date

from . import logic, theme

PH = re.compile(r"\{\{\s*([A-Za-z][A-Za-z0-9_]*)\s*\}\}")
BLANK = "……………………"
QUIET = {"office_address", "office_sub", "signatory_for", "copies_to", "prepared_by"}   # empty → nothing, not dots

# label, code used in letter numbers, extra fields of the built-in format
LETTER_TYPES = {
    "Appointment letter": ("APP", ["report_by"]),
    "Contract extension letter": ("EXT", []),
    "Service letter": ("SL", ["addressed_to", "purpose"]),
    "Foreign travel approval": ("FT", ["request_date", "country", "purpose", "leave_from", "leave_to", "leave_days",
                                       "leave_type", "covering_officer", "report_back"]),
    "Other letter": ("GEN", ["subject", "body"]),
}

PLACEHOLDERS = {
    "letter_no": "Letter number", "letter_date": "Letter date", "today": "Today's date",
    "title": "Title (Mr / Mrs / Ms / Eng.)", "name": "Name with initials", "full_name": "Full name (or name with initials)",
    "emp_no": "Employee No.", "designation": "Designation", "nic": "NIC No.", "dob": "Date of birth", "age": "Age",
    "gender": "Gender", "he_she": "he / she", "his_her": "his / her", "him_her": "him / her", "salutation": "Sir / Madam",
    "project": "Project / cost centre name", "project_short": "Project short name", "cost_centre": "Cost centre code",
    "work_place": "Current work place", "pmu_om": "PMU or O&M", "personal_file_no": "Personal file No.",
    "appointment_basis": "Appointment basis", "appointment_date": "Appointment date",
    "duty_report_date": "Duty report date", "contract_end": "Present contract valid until",
    "service_period": "Length of service (e.g. 4 years 3 months)", "salary": "Salary (extension / at recruitment)",
    "current_salary": "Present salary", "salary_scale": "Salary scale / code",
    "from_date": "Period from (extension or contract)", "to_date": "Period to", "project_closing": "Project closing date",
    "cabinet_ref": "Cabinet decision No.", "cabinet_date": "Cabinet decision date", "circulars": "Circular numbers",
    "office_name": "Office name (letter head)", "office_sub": "Division / office", "office_address": "Office address",
    "signatory_name": "Signing officer", "signatory_designation": "Signing officer's designation",
    "signatory_for": "e.g. for General Manager", "copies_to": "Copies to", "prepared_by": "Prepared by (signed-in user)",
}
EXTRA_LABELS = {
    "report_by": "Report for duty on or before", "addressed_to": "Addressed to", "purpose": "Purpose",
    "request_date": "Date of the request", "country": "Country / countries", "leave_from": "Leave from",
    "leave_to": "Leave to", "leave_days": "Number of days", "leave_type": "Type of leave",
    "covering_officer": "Officer covering the duties", "report_back": "Report back for duty on",
    "subject": "Subject", "body": "Letter text",
}
DEFAULT_SETTINGS = {
    "letter_office_name": "NATIONAL WATER SUPPLY & DRAINAGE BOARD",
    "letter_office_sub": "Office of the Additional General Manager (Water Supply Projects)",
    "letter_office_address": "",
    "letter_signatory_name": "",
    "letter_signatory_designation": "Additional General Manager (Water Supply Projects)",
    "letter_signatory_for": "for General Manager",
    "letter_copies_to": "1. Project Director\n2. Accountant\n3. Personal file",
    "letter_prefix": "WSP/HRO",
}


def label(name: str) -> str:
    return EXTRA_LABELS.get(name) or PLACEHOLDERS.get(name) or name.replace("_", " ").capitalize()


def is_date_field(name: str) -> bool:
    return name.endswith(("_date", "_from", "_to", "_by", "_back", "dob")) or name in ("today", "contract_end",
                                                                                     "project_closing", "leave_from",
                                                                                     "leave_to")


def letter_settings(db) -> dict:
    return {k: (db.get_meta(k) if db.get_meta(k) is not None else v) for k, v in DEFAULT_SETTINGS.items()}


def context(db, emp: dict, project: dict | None = None, ext: dict | None = None, user: dict | None = None,
            letter_type: str | None = None) -> dict:
    """Values for every known placeholder (as text)."""
    project = project or {}
    st = letter_settings(db)
    female = (emp.get("gender") or "") == "Female"
    cab = db.get_cabinet((ext or {}).get("cabinet_id")) if ext else None
    if not cab and project.get("id"):
        cabs = db.list_cabinet(project["id"])
        cab = cabs[0] if cabs else None
    circ_ids = [int(x) for x in str((ext or {}).get("circular_ids") or "").split(",") if x.strip().isdigit()]
    circs = [db.get_circular(i) for i in circ_ids]
    f = logic.fmt_date
    frm = (ext or {}).get("start_date")
    to = (ext or {}).get("approved_end") or (ext or {}).get("end_date")
    if not ext:
        contracts = db.list_contracts(emp["id"]) if emp.get("id") else []
        if contracts:
            frm, to = contracts[-1].get("start_date"), contracts[-1].get("end_date")
        else:
            frm, to = emp.get("appointment_date") or emp.get("duty_report_date"), emp.get("contract_end")
    sal = (ext or {}).get("salary") or emp.get("current_salary") or emp.get("salary")
    v = {
        "today": f(date.today()), "letter_date": f(date.today()),
        "title": emp.get("title") or ("Ms." if female else "Mr."), "name": emp.get("name"),
        "full_name": emp.get("full_name") or emp.get("name"), "emp_no": emp.get("emp_no"),
        "designation": emp.get("designation"), "nic": emp.get("nic"), "dob": f(emp.get("dob")),
        "age": logic.age_on(emp.get("dob"), date.today()), "gender": emp.get("gender"),
        "he_she": "she" if female else "he", "his_her": "her" if female else "his", "him_her": "her" if female else "him",
        "salutation": "Madam" if female else "Sir",
        "project": project.get("name"), "project_short": project.get("short_name") or project.get("name"),
        "cost_centre": project.get("cost_centre"), "work_place": emp.get("work_place") or project.get("short_name"),
        "pmu_om": emp.get("pmu_om"), "personal_file_no": emp.get("personal_file_no"),
        "appointment_basis": emp.get("appointment_basis"), "appointment_date": f(emp.get("appointment_date")),
        "duty_report_date": f(emp.get("duty_report_date")), "contract_end": f(emp.get("contract_end")),
        "service_period": logic.fmt_period(emp.get("duty_report_date"), date.today()),
        "salary": logic.fmt_money(sal) if sal else None,
        "current_salary": logic.fmt_money(emp.get("current_salary")) if emp.get("current_salary") else None,
        "salary_scale": (ext or {}).get("salary_scale") or emp.get("salary_scale"),
        "from_date": f(frm), "to_date": f(to), "project_closing": f(project.get("closing_date")),
        "cabinet_ref": (cab or {}).get("ref_no"), "cabinet_date": f((cab or {}).get("decision_date")),
        "circulars": ", ".join(c["number"] for c in circs if c and c.get("number")),
        "office_name": st["letter_office_name"], "office_sub": st["letter_office_sub"],
        "office_address": st["letter_office_address"], "signatory_name": st["letter_signatory_name"],
        "signatory_designation": st["letter_signatory_designation"], "signatory_for": st["letter_signatory_for"],
        "copies_to": st["letter_copies_to"],
        "prepared_by": (user or {}).get("full_name") or (user or {}).get("username"),
        "addressed_to": "To whom it may concern", "leave_type": "Annual leave",
    }
    return {k: ("" if x is None else str(x)) for k, x in v.items()}


def next_letter_no(db, letter_type: str) -> str:
    code = LETTER_TYPES.get(letter_type, ("GEN", []))[0]
    prefix = f"{letter_settings(db)['letter_prefix'].rstrip('/')}/{code}"
    return db.next_letter_no(prefix)


# ---------------------------------------------------------------------------
# docx engine
# ---------------------------------------------------------------------------
def _paragraphs(doc):
    def from_tables(tables):
        for t in tables:
            for row in t.rows:
                for cell in row.cells:
                    yield from cell.paragraphs
                    yield from from_tables(cell.tables)
    yield from doc.paragraphs
    yield from from_tables(doc.tables)
    for s in doc.sections:
        for part in (s.header, s.footer, s.first_page_header, s.first_page_footer, s.even_page_header, s.even_page_footer):
            try:
                if part.is_linked_to_previous:     # no own content (or same as the previous section's)
                    continue
                yield from part.paragraphs
                yield from from_tables(part.tables)
            except Exception:
                continue


def scan_placeholders(path: str) -> list[str]:
    """Placeholder names in a .docx, in order of first appearance."""
    import docx
    doc = docx.Document(path)
    seen = []
    for p in _paragraphs(doc):
        for m in PH.finditer(p.text):
            if m.group(1) not in seen:
                seen.append(m.group(1))
    return seen


def _replace_in_paragraph(par, values: dict):
    pos_from = 0
    for _guard in range(500):
        runs = par.runs
        text = "".join(r.text for r in runs)
        m = PH.search(text, pos_from)
        if not m:
            return
        start, end = m.span()
        val = values.get(m.group(1))
        val = ("" if m.group(1) in QUIET else BLANK) if val in (None, "") else str(val)
        offset, done_first = 0, False
        for r in runs:
            rs, rt = offset, r.text
            re_ = rs + len(rt)
            offset = re_
            if re_ <= start or rs >= end:
                continue
            ls, le = max(start - rs, 0), min(end - rs, len(rt))
            if not done_first:
                r.text = rt[:ls] + val + rt[le:]
                done_first = True
            else:
                r.text = rt[:ls] + rt[le:]
        pos_from = start + len(val)


def fill(template_path: str, out_path: str, values: dict) -> str:
    import docx
    doc = docx.Document(template_path)
    for p in _paragraphs(doc):
        if "{{" in p.text:
            _replace_in_paragraph(p, values)
    tmp = out_path + ".part.docx"
    doc.save(tmp)
    os.replace(tmp, out_path)
    return out_path


# ---------------------------------------------------------------------------
# built-in default formats
# ---------------------------------------------------------------------------
BODIES = {
    "Appointment letter": (
        "Appointment to the post of {{designation}} on contract basis – {{project}}",
        ["With reference to your application and the interview held, I am pleased to inform you that you have been "
         "selected for the post of {{designation}} in the {{project}} on contract basis, for the period from "
         "{{from_date}} to {{to_date}} or until the completion of the project, whichever is earlier.",
         "Your monthly salary will be Rs. {{salary}} ({{salary_scale}}).",
         "You should report for duty to the Project Director, {{project}}, at {{work_place}} on or before {{report_by}}.",
         "This appointment is temporary and is subject to the following conditions:\n"
         "(a) either party may end the appointment by giving one month's notice or one month's salary in lieu of notice;\n"
         "(b) this appointment does not entitle you to a permanent post in the National Water Supply & Drainage Board;\n"
         "(c) you are bound by the Establishments Code and the rules and regulations of the Board;\n"
         "(d) the appointment ends on {{to_date}} or on completion of the project, whichever is earlier.",
         "Please confirm your acceptance by signing and returning the duplicate of this letter."]),
    "Contract extension letter": (
        "Extension of contract period – {{designation}}, {{project}}",
        ["Your contract appointment as {{designation}} in the {{project}} is hereby extended for the period from "
         "{{from_date}} to {{to_date}}, subject to the terms and conditions stated in your letter of appointment.",
         "This extension is granted in terms of Cabinet decision No. {{cabinet_ref}} dated {{cabinet_date}} on the "
         "project period and the cadre approved by the Department of Management Services.",
         "Your monthly salary for this period will be Rs. {{salary}}.",
         "The contract will end on {{to_date}} or on completion of the project, whichever is earlier, and may be ended "
         "by either party by giving one month's notice."]),
    "Service letter": (
        "Service letter – {{title}} {{full_name}}",
        ["This is to certify that {{title}} {{full_name}} (NIC No. {{nic}}) has been serving the National Water Supply "
         "& Drainage Board as {{designation}} on {{appointment_basis}} basis in the {{project}} since "
         "{{duty_report_date}} ({{service_period}}). The present contract is valid until {{contract_end}}.",
         "{{his_her}} present monthly salary is Rs. {{current_salary}}.",
         "This letter is issued at {{his_her}} request for the purpose of {{purpose}}, without any liability on the "
         "part of the National Water Supply & Drainage Board."]),
    "Foreign travel approval": (
        "Approval for foreign travel – {{title}} {{name}}, {{designation}}",
        ["With reference to your request dated {{request_date}}, approval is granted for you to travel to {{country}} "
         "from {{leave_from}} to {{leave_to}} for the purpose of {{purpose}}.",
         "The period of absence ({{leave_days}} days) will be treated as {{leave_type}}.",
         "This approval is subject to the following:\n"
         "(a) the travel is at your own expense with no cost to the Board or the project;\n"
         "(b) your duties are covered by {{covering_officer}} during your absence;\n"
         "(c) you report back for duty on {{report_back}}.",
         "Please inform the Project Director on your return."]),
    "Other letter": ("{{subject}}", ["{{body}}"]),
}


def builtin_template(letter_type: str, folder: str | None = None) -> str:
    """Writes the built-in format for `letter_type` to a .docx and returns its path."""
    import docx
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt, RGBColor
    subject, paras = BODIES.get(letter_type, BODIES["Other letter"])
    doc = docx.Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.3)
    sec.top_margin, sec.bottom_margin = Cm(1.8), Cm(1.8)
    st = doc.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(11.5)
    st.paragraph_format.space_after = Pt(6)

    def para(text="", bold=False, size=None, align=None, color=None, underline=False, space_after=None):
        p = doc.add_paragraph()
        r = p.add_run(text)
        r.bold, r.underline = bold, underline
        if size:
            r.font.size = Pt(size)
        if color:
            r.font.color.rgb = RGBColor.from_string(color)
        if align is not None:
            p.alignment = align
        if space_after is not None:
            p.paragraph_format.space_after = Pt(space_after)
        return p

    para("{{office_name}}", bold=True, size=14, align=WD_ALIGN_PARAGRAPH.CENTER, color="0B1F3A", space_after=0)
    para("{{office_sub}}", size=10.5, align=WD_ALIGN_PARAGRAPH.CENTER, color="0E7490", space_after=0)
    para("{{office_address}}", size=9.5, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)
    t = doc.add_table(rows=1, cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.cell(0, 0).paragraphs[0].add_run("My No: {{letter_no}}")
    c = t.cell(0, 1).paragraphs[0]
    c.add_run("Date: {{letter_date}}")
    c.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    para("", space_after=4)
    if letter_type == "Service letter":
        para("{{addressed_to}}", bold=True)
    else:
        para("{{title}} {{name}}\n{{designation}}\n{{work_place}}", space_after=10)
        para("Dear {{salutation}},")
    para(subject, bold=True, underline=True, space_after=10)
    for i, text in enumerate(paras, start=1):
        p = para(f"{i:02d}.  {text}" if len(paras) > 1 else text)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    para("", space_after=24)
    para("………………………………………", space_after=0)
    para("{{signatory_name}}", bold=True, space_after=0)
    para("{{signatory_designation}}", space_after=0)
    para("{{signatory_for}}", space_after=14)
    if letter_type != "Service letter":
        para("Copies to:", bold=True, size=10, space_after=0)
        para("{{copies_to}}", size=10)
    fp = sec.footer.paragraphs[0]
    r = fp.add_run(f"Built-in {letter_type.lower()} format – replace it with the approved NWSDB format in "
                   f"{theme.APP_SHORT}: Letters → Letter formats.")
    r.font.size = Pt(7)
    r.font.color.rgb = RGBColor.from_string("94A3B8")
    folder = folder or os.path.join(tempfile.gettempdir(), "WSPStaff")
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, f"Built-in {letter_type}.docx")
    doc.save(out)
    return out


def template_for(db, letter_type: str, template_id=None) -> tuple[str, str]:
    """(path, name) of the chosen format: an uploaded one, else the newest active upload for the type,
    else the built-in default."""
    rows = [t for t in db.list_templates() if t["active"] and t["letter_type"] == letter_type]
    if template_id == "builtin":
        rows = []
    elif template_id:
        rows = [t for t in db.list_templates() if t["id"] == template_id] or rows
    for t in sorted(rows, key=lambda t: t.get("updated_at") or "", reverse=True):
        if t.get("path") and os.path.exists(t["path"]):
            return t["path"], t["name"]
    return builtin_template(letter_type), "Built-in default"


def safe_filename(s: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "-", s).strip()[:120]
