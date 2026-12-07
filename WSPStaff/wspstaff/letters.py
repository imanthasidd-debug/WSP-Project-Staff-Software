"""Letters from Word (.docx) formats with {{placeholders}}.

* Each letter type has a built-in default format so the program works from day one.
* HR can upload NWSDB's own formats (Data & Settings → Letter formats). Any {{name}} written in the
  Word file is filled in: known names come from the records (see PLACEHOLDERS); any other name, e.g.
  {{country}} or {{flight_no}}, becomes a box in the letter window for the officer to type.
* Replacement keeps the Word formatting of the surrounding text (fonts, bold, tables, headers, footers).
* A date field can carry a style: {{to_date:ymd}} → 2027.03.31, {{to_date:dmy}} → 31.03.2027,
  {{to_date:month_si}} → 2027 මාර්තු (see DATE_STYLES). Without a style it prints 31 Mar 2027.
* The built-in formats (letter_formats.py) reproduce the office's own letters where it gave them.
"""
from __future__ import annotations

import os
import re
import tempfile
from datetime import date, timedelta

from . import logic, theme

PH = re.compile(r"\{\{\s*([A-Za-z][A-Za-z0-9_]*)\s*(?::\s*([A-Za-z_]+)\s*)?\}\}")
BLANK = "……………………"
QUIET = {"office_address", "office_sub", "signatory_for", "copies_to", "prepared_by"}   # empty → nothing, not dots
DAY_BLANK = "_day_blank"        # in the values given to fill(): print the letter date without the day

# label, code used in letter numbers, fields typed in the letter window for the built-in format
LETTER_TYPES = {
    "Appointment letter": ("APP", ["report_by"]),
    "Contract extension letter": ("EXT", ["region_si", "office_si"]),
    "Service certificate": ("SC", ["leaving_reason"]),
    "End of service letter": ("EOS", ["reason_si", "office_si"]),
    "Release letter": ("REL", ["office_si", "finance_ref", "finance_date"]),
    "Foreign travel approval": ("FT", ["request_date", "country", "purpose", "leave_from", "leave_to", "leave_days",
                                       "leave_type", "covering_officer", "report_back"]),
    "Other letter": ("GEN", ["subject", "body"]),
}
# built-in formats that reproduce the office's own letters (letter_formats.BUILDERS)
OFFICIAL = {"Contract extension letter", "Service certificate", "End of service letter", "Release letter"}
RENAMED_TYPES = {"Service letter": "Service certificate"}      # old name → new name (database migration)

SI_MONTHS = ["ජනවාරි", "පෙබරවාරි", "මාර්තු", "අප්‍රේල්", "මැයි", "ජූනි", "ජූලි", "අගෝස්තු", "සැප්තැම්බර්",
             "ඔක්තෝබර්", "නොවැම්බර්", "දෙසැම්බර්"]
DATE_STYLES = {"ymd": "2027.03.31", "dmy": "31.03.2027", "long": "31 March 2027", "month_si": "2027 මාර්තු"}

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
    # Sinhala letters
    "name_si": "Name with initials in Sinhala", "title_si": "මයා / මිය / මෙනවිය (from title / gender)",
    "designation_si": "Designation in Sinhala", "address": "Postal address",
    "project_si": "Project name in Sinhala", "project_short_si": "Project short name in Sinhala",
    "signatory_name_si": "Signing officer in Sinhala", "signatory_designation_si": "Signing officer's designation in Sinhala",
    "gm_name_si": "General Manager in Sinhala (approval)", "gm_designation_si": "General Manager's designation in Sinhala",
    # contract and end of service
    "current_end": "Present contract ends (before the extension)",
    "appointment_letter_no": "Appointment letter No.", "appointment_letter_date": "Appointment letter date",
    "service_from": "Service from", "service_end": "Service ends / ended on",
    "last_day": "Last day of service (working day before the service ends)",
    "projects_served": "Projects served, with periods", "end_letter_date": "Date of the end of service letter",
}
EXTRA_LABELS = {
    "report_by": "Report for duty on or before", "addressed_to": "Addressed to", "purpose": "Purpose",
    "request_date": "Date of the request", "country": "Country / countries", "leave_from": "Leave from",
    "leave_to": "Leave to", "leave_days": "Number of days", "leave_type": "Type of leave",
    "covering_officer": "Officer covering the duties", "report_back": "Report back for duty on",
    "subject": "Subject", "body": "Letter text",
    "office_si": "Office attached to, in Sinhala",
    "region_si": "Regional DGM, in Sinhala",
    "reason_si": "Why the service ends (Sinhala)", "leaving_reason": "Cause of leaving the project",
    "finance_ref": "Finance division's letter No. (no recoveries)", "finance_date": "Finance division's letter date",
}
# example shown in the empty box in the letter window
HINTS = {"office_si": "e.g. කළමණාකරු (අම්පාර)", "region_si": "e.g. නියෝජ්‍ය සාමාන්‍යාධිකාරී (නැගෙනහිර)",
         "finance_ref": "e.g. මු/වැ/2026/45"}
# typed in the letter window, but the program suggests a value
SUGGESTED = {"addressed_to", "leave_type", "reason_si", "leaving_reason"}
# offered in a drop-down list (any other text can be typed too)
CHOICES = {
    "reason_si": ["මණ්ඩලීය ස්ථිර පත්වීම් ලැබීම", "ඔබ සේවයෙන් ඉල්ලා අස්වීම", "ඔබගේ කොන්ත්‍රාත් කාලය අවසන් වීම"],
    "leaving_reason": ["Permanency", "Resignation", "End of contract", "End of the project", "Retirement"],
    "title_si": ["මයා", "මිය", "මෙනවිය"],
    "leave_type": ["Annual leave", "Casual leave", "No-pay leave", "Overseas leave"],
}
MULTILINE = {"body", "copies_to", "office_address", "addressed_to", "address", "projects_served"}
# filled from the staff member's earlier letters when the records do not have them
REMEMBER = {"name_si", "designation_si", "address", "project_si", "project_short_si", "office_si", "region_si",
            "appointment_letter_no", "appointment_letter_date"}
# worked out from other fields; the letter window recalculates them until the officer types over them
DERIVED_FROM = {"last_day": ("service_end",), "projects_served": ("project", "service_from", "service_end"),
                "current_end": ("from_date",)}
HEAD_KEYS = {"office_name", "office_sub", "office_address", "signatory_name", "signatory_designation",
             "signatory_for", "copies_to", "prepared_by", "signatory_name_si", "signatory_designation_si",
             "gm_name_si", "gm_designation_si"}
DEFAULT_SETTINGS = {
    "letter_office_name": "NATIONAL WATER SUPPLY & DRAINAGE BOARD",
    "letter_office_sub": "Office of the Additional General Manager (Water Supply Projects)",
    "letter_office_address": "",
    "letter_signatory_name": "Eng. H.K.P.K. Jinadasa",
    "letter_signatory_designation": "Additional General Manager (Water Supply Projects)",
    "letter_signatory_for": "for General Manager",
    "letter_signatory_name_si": "ඉංජි. එච්.කේ.පී.කේ. ජිනදාස",
    "letter_signatory_designation_si": "අතිරේක සාමාන්‍යාධිකාරී (ජල සම්පාදන ව්‍යාපෘති)",
    "letter_gm_name_si": "ඉංජි. ටී. බාරදිදාසන්",
    "letter_gm_designation_si": "සාමාන්‍යාධිකාරී",
    "letter_copies_to": "1. Project Director\n2. Accountant\n3. Personal file",
    "letter_prefix": "WSP/HRO",
}


def label(name: str) -> str:
    return EXTRA_LABELS.get(name) or PLACEHOLDERS.get(name) or name.replace("_", " ").capitalize()


def is_date_field(name: str) -> bool:
    return name.endswith(("_date", "_from", "_to", "_by", "_back", "dob")) or name in (
        "today", "contract_end", "project_closing", "leave_from", "leave_to", "current_end", "service_end", "last_day")


def format_date(value, style: str | None = None, day_blank: bool = False) -> str:
    """A date in one of DATE_STYLES. Text that is not a date is returned as typed.
    `day_blank` leaves the day out (2026.09.) for the signing officer to write in."""
    d = logic.to_date(value)
    if not d:
        return "" if value is None else str(value)
    if style == "ymd":
        return f"{d.year}.{d.month:02d}." if day_blank else f"{d.year}.{d.month:02d}.{d.day:02d}"
    if style == "dmy":
        return f"    .{d.month:02d}.{d.year}" if day_blank else f"{d.day:02d}.{d.month:02d}.{d.year}"
    if style == "long":
        return f"{d:%B %Y}" if day_blank else f"{d.day} {d:%B %Y}"
    if style == "month_si":
        return f"{d.year} {SI_MONTHS[d.month - 1]}"
    return f"    {d:%b %Y}" if day_blank else logic.fmt_date(d)


def title_si(emp: dict) -> str:
    t = (emp.get("title") or "").strip().rstrip(".").lower()
    if t == "miss":
        return "මෙනවිය"
    if t in ("mrs", "ms"):
        return "මිය"
    if t == "mr":
        return "මයා"
    return "මිය" if emp.get("gender") == "Female" else "මයා"


def previous_workday(d: date) -> date:
    """The last Monday–Friday before `d` (a service ending on a Monday was last worked on the Friday)."""
    d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def derive(name: str, values: dict) -> str:
    """Value of a DERIVED_FROM field, worked out from the other values."""
    if name == "last_day":
        d = logic.to_date(values.get("service_end"))
        return logic.fmt_date(previous_workday(d)) if d else ""
    if name == "current_end":                      # the present contract ends the day before the extension starts
        d = logic.to_date(values.get("from_date"))
        return logic.fmt_date(d - timedelta(days=1)) if d else ""
    if name == "projects_served":
        project = (values.get("project") or "").strip()
        a, b = format_date(values.get("service_from"), "dmy"), format_date(values.get("service_end"), "dmy")
        lines = [project.rstrip(".") + "." if project else ""]
        if a or b:
            lines.append(f"From {a or BLANK} to {b or BLANK}")
        return "\n".join(x for x in lines if x)
    return values.get(name) or ""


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
    contracts = db.list_contracts(emp["id"]) if emp.get("id") else []
    issued = db.list_letters(emp["id"]) if emp.get("id") else []          # newest first
    frm = (ext or {}).get("start_date")
    to = (ext or {}).get("approved_end") or (ext or {}).get("end_date")
    if not ext:
        last = contracts[-1] if contracts else {}
        recorded = (last.get("kind") or "").startswith(("Extension", "Re-appointment"))
        if letter_type == "Contract extension letter" and not recorded:
            # the extension is not recorded yet: it starts the day after the present contract ends
            end = logic.to_date(last.get("end_date") or emp.get("contract_end"))
            frm, to = (end + timedelta(days=1) if end else None), None
        elif contracts:
            frm, to = last.get("start_date"), last.get("end_date")
        else:
            frm, to = emp.get("appointment_date") or emp.get("duty_report_date"), emp.get("contract_end")
    # the present contract before the extension (approval has already moved the staff record to the new end);
    # without an extension request it is worked out from from_date below
    current_end = (ext or {}).get("current_end")
    # the appointment letter: first contract record, else the appointment letter issued from the program
    first = next((c for c in contracts if (c.get("kind") or "").lower().startswith("initial")), None) \
        or (contracts[0] if contracts else {})
    app_no, app_date = first.get("letter_no"), first.get("letter_date")
    if not app_no:
        app = [r for r in issued if r.get("letter_type") == "Appointment letter"]
        if app:
            app_no, app_date = app[-1].get("letter_no"), app[-1].get("letter_date")
    app_date = app_date or emp.get("appointment_date")
    # end of service: the status date of a staff member who has left
    left = (emp.get("status") or "Active") != "Active"
    service_end = emp.get("status_date") if left else None
    end_letters = [r for r in issued if r.get("letter_type") == "End of service letter"]
    sal = (ext or {}).get("salary") or emp.get("current_salary") or emp.get("salary")
    status = emp.get("status") or ""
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
        # Sinhala letters
        "name_si": emp.get("name_si"), "title_si": title_si(emp),
        "designation_si": emp.get("designation_si") or db.sinhala_designation(emp.get("designation")),
        "address": emp.get("address"),
        "project_si": project.get("name_si"), "project_short_si": project.get("short_name_si") or project.get("name_si"),
        "signatory_name_si": st["letter_signatory_name_si"],
        "signatory_designation_si": st["letter_signatory_designation_si"],
        "gm_name_si": st["letter_gm_name_si"], "gm_designation_si": st["letter_gm_designation_si"],
        # contract and end of service
        "current_end": f(current_end), "appointment_letter_no": app_no, "appointment_letter_date": f(app_date),
        "service_from": f(emp.get("duty_report_date") or emp.get("appointment_date")
                          or (contracts[0].get("start_date") if contracts else None)),
        "service_end": f(service_end),
        "end_letter_date": f(end_letters[0].get("letter_date")) if end_letters else None,
        "reason_si": CHOICES["reason_si"][{"Resigned": 1, "Contract ended": 2}.get(status, 0)],
        "leaving_reason": {"Resigned": "Resignation", "Contract ended": "End of contract", "Retired": "Retirement",
                           "Terminated": "Termination of contract"}.get(status, "Permanency"),
    }
    v = {k: ("" if x is None else str(x)) for k, x in v.items()}
    for k in DERIVED_FROM:
        v[k] = v.get(k) or derive(k, v)
    return v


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
    """Placeholder names in a .docx, in order of first appearance ({{to_date:ymd}} counts as to_date)."""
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
        name, style = m.group(1), m.group(2)
        val = values.get(name)
        day_blank = name == "letter_date" and bool(values.get(DAY_BLANK))
        if val in (None, ""):
            val = "" if name in QUIET else BLANK
        elif style or day_blank:
            val = format_date(val, style, day_blank)
        else:
            val = str(val)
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
# built-in formats
# ---------------------------------------------------------------------------
# English texts of the generic built-in formats (types the office has not given a format for)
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


def builtin_name(letter_type: str) -> str:
    return "NWSDB format (built in)" if letter_type in OFFICIAL else "Built-in default"


def builtin_template(letter_type: str, folder: str | None = None) -> str:
    """Writes the built-in format for `letter_type` to a .docx and returns its path."""
    from . import letter_formats
    folder = folder or os.path.join(tempfile.gettempdir(), "WSPStaff")
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, f"Built-in {letter_type}.docx")
    build = letter_formats.BUILDERS.get(letter_type)
    if build:
        return build(out)
    subject, paras = BODIES.get(letter_type, BODIES["Other letter"])
    note = (f"Built-in {letter_type.lower()} format – replace it with the approved NWSDB format in "
            f"{theme.APP_SHORT}: Letters → Letter formats.")
    return letter_formats.generic_letter(out, letter_type, subject, paras, note)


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
    return builtin_template(letter_type), builtin_name(letter_type)


def safe_filename(s: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "-", s).strip()[:120]
