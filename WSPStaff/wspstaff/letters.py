"""Letters from Word (.docx) formats with {{placeholders}}.

* Each letter type has a built-in default format so the program works from day one.
* HR can upload NWSDB's own formats (Data & Settings → Letter formats). Any {{name}} written in the
  Word file is filled in: known names come from the records (see PLACEHOLDERS); any other name, e.g.
  {{country}} or {{flight_no}}, becomes a box in the letter window for the officer to type.
* Replacement keeps the Word formatting of the surrounding text (fonts, bold, tables, headers, footers).
* A date field can carry a style: {{to_date:ymd}} → 2027.03.31, {{to_date:dmy}} → 31.03.2027,
  {{to_date:month_si}} → 2027 මාර්තු (see DATE_STYLES). Without a style it prints 31 Mar 2027.
* The built-in formats (letter_formats.py) reproduce the office's own letters and forms. Only the letter types the
  office gave a format for are offered.
"""
from __future__ import annotations

import os
import re
import tempfile
from datetime import date, timedelta

from . import logic

PH = re.compile(r"\{\{\s*([A-Za-z][A-Za-z0-9_ .\-/]*?)\s*(?::\s*([A-Za-z_]+)\s*)?\}\}")
BLANK = "……………………"
QUIET = {"office_address", "office_sub", "signatory_for", "copies_to", "prepared_by"}   # empty → nothing, not dots
DAY_BLANK = "_day_blank"        # in the values given to fill(): print the letter date without the day

# label, code used in letter numbers, fields typed in the letter window for the built-in format
LETTER_TYPES = {
    "Appointment letter": ("APP", ["interview_date", "period_si", "project_address_si"]),
    "Contract extension letter": ("EXT", ["region_si", "office_si"]),
    "Service certificate": ("SC", ["leaving_reason"]),
    "End of service letter": ("EOS", ["reason_si", "office_si"]),
    "Release letter": ("REL", ["office_si", "finance_ref", "finance_date"]),
    "Gratuity particulars": ("GRA", ["leaving_kind", "cola", "professional_allowance", "compensatory_allowance",
                                     "service_breaks", "deduction", "bank_details"]),
}
# built-in formats that reproduce the office's own letters (letter_formats.BUILDERS): every type offered
OFFICIAL = set(LETTER_TYPES)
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
    "salutation_si": "මහත්මයාණෙනි / මහත්මියනි / මෙනවියනි (from the title)",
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
    # more from the records
    "mobile": "Mobile No.", "email": "E-mail", "project_director": "Project Director (from the project)",
    "extension_ref": "Extension request No.", "cabinet_until": "Project period approved by the Cabinet until",
}
# other names a format may use for a field (written as canonical() makes them: small letters, "_" for spaces)
ALIASES = {
    **{k: "name" for k in ("employee_name", "emp_name", "staff_name", "officer_name", "name_with_initials",
                            "applicant_name", "name_of_officer", "name_of_employee")},
    **{k: "full_name" for k in ("fullname", "name_in_full", "full_name_of_officer")},
    **{k: "emp_no" for k in ("employee_no", "employee_number", "emp_number", "empno", "service_no", "service_number",
                              "staff_no", "staff_number")},
    **{k: "nic" for k in ("nic_no", "nic_number", "national_id", "id_no", "id_number")},
    **{k: "dob" for k in ("date_of_birth", "birth_date", "birthday")},
    **{k: "designation" for k in ("post", "position", "job_title", "designation_name", "post_name")},
    **{k: "project" for k in ("project_name", "name_of_project", "name_of_the_project", "cost_centre_name")},
    **{k: "project_short" for k in ("project_short_name", "short_project_name")},
    **{k: "cost_centre" for k in ("cost_center", "cost_centre_code", "cost_center_code", "cc", "cc_code")},
    **{k: "work_place" for k in ("workplace", "place_of_work", "working_place", "station", "duty_station")},
    **{k: "personal_file_no" for k in ("file_no", "pf_no", "personal_file", "personal_file_number")},
    **{k: "appointment_date" for k in ("date_of_appointment", "appointed_date", "appointed_on")},
    **{k: "duty_report_date" for k in ("date_of_duty_report", "reported_date", "reported_on", "assumed_duty",
                                        "date_assumed_duty", "assumption_date")},
    **{k: "contract_end" for k in ("contract_end_date", "contract_expiry", "contract_expiry_date", "expiry_date",
                                    "contract_valid_until")},
    **{k: "from_date" for k in ("start_date", "period_from", "extension_from", "contract_from", "effective_date",
                                 "effective_from", "date_from")},
    **{k: "to_date" for k in ("end_date", "period_to", "extension_to", "contract_to", "date_to", "valid_until")},
    **{k: "salary" for k in ("monthly_salary", "basic_salary", "consolidated_salary", "remuneration",
                              "monthly_allowance")},
    **{k: "salary_scale" for k in ("salary_code", "scale", "salary_grade")},
    **{k: "letter_no" for k in ("ref_no", "reference_no", "reference_number", "our_ref", "my_no", "my_ref",
                                 "reference", "ref", "letter_number")},
    **{k: "letter_date" for k in ("date", "letter_dated", "issue_date", "date_of_letter")},
    **{k: "signatory_name" for k in ("signatory", "signed_by", "signing_officer")},
    **{k: "address" for k in ("postal_address", "home_address", "employee_address", "private_address")},
    **{k: "mobile" for k in ("mobile_no", "phone", "phone_no", "telephone", "tel_no", "contact_no")},
    **{k: "email" for k in ("e_mail", "email_address")},
    **{k: "project_director" for k in ("pd", "director", "project_director_name")},
    **{k: "service_end" for k in ("leaving_date", "date_of_leaving", "resignation_date", "end_of_service_date",
                                   "service_end_date")},
    **{k: "service_from" for k in ("service_start", "service_start_date")},
    **{k: "title" for k in ("mr_mrs", "honorific")},
    **{k: "cabinet_ref" for k in ("cabinet_decision", "cabinet_decision_no", "cabinet_no")},
}
ALIASES = {k: v for k, v in ALIASES.items() if v}
EXTRA_LABELS = {
    "addressed_to": "Addressed to",
    "office_si": "Office attached to, in Sinhala",
    "region_si": "Regional DGM, in Sinhala",
    "reason_si": "Why the service ends (Sinhala)", "leaving_reason": "Cause of leaving the project",
    "finance_ref": "Finance division's letter No. (no recoveries)", "finance_date": "Finance division's letter date",
    # appointment letter
    "interview_date": "Month of the interview (any day in it)", "period_si": "Contract period, in Sinhala",
    "project_address_si": "Project office address, in Sinhala (where to report)",
    # gratuity particulars
    "leaving_kind": "Service ended by", "cola": "Cost of living allowance (Rs.)",
    "professional_allowance": "Professional allowance (Rs.)", "compensatory_allowance": "Compensatory allowance (Rs.)",
    "total_salary": "Total monthly salary (Rs.)", "service_breaks": "Breaks in service, if any",
    "completed_years": "Completed years of service", "gratuity_rate": "Gratuity for each year (half the total)",
    "gratuity_gross": "Gross gratuity due (Rs.)", "deduction": "Deduction, if any (Rs.)",
    "gratuity_net": "Net gratuity payable (Rs.)", "bank_details": "Bank details (bank, branch, account No.)",
}
# example shown in the empty box in the letter window
HINTS = {"office_si": "e.g. කළමනාකරු (අම්පාර)", "region_si": "e.g. නියෝජ්‍ය සාමාන්‍යාධිකාරී (නැගෙනහිර)",
         "finance_ref": "e.g. මු/වැ/2026/45", "project_address_si": "e.g. පහළ කොණ්ඩදෙණිය,\nකටුගස්තොට.",
         "bank_details": "e.g. Manager, Bank of Ceylon, Kandy Branch\nA/C : 0001234567",
         "cola": "e.g. 17,800.00", "professional_allowance": "leave empty if not paid",
         "compensatory_allowance": "leave empty if not paid"}
# typed in the letter window, but the program suggests a value
SUGGESTED = {"addressed_to", "reason_si", "leaving_reason", "cola", "deduction", "service_breaks"}
# offered in a drop-down list (any other text can be typed too)
# why the service ends, as the office's end of service letter writes it
REASON_PERMANENT_SI = "මණ්ඩලීය ස්ථිර පත්වීම් ලැබීම"
CHOICES = {
    "reason_si": [REASON_PERMANENT_SI],          # as in the office's letter; any other reason is typed (and kept)
    "leaving_reason": ["Permanency", "Resignation", "End of contract", "End of the project", "Retirement"],
    "title_si": ["මයා", "මිය", "මෙනවිය"],
    "salutation_si": ["මහත්මයාණෙනි", "මහත්මියනි", "මෙනවියනි"],
    "period_si": ["වසරක", "මාස හයක", "වසර දෙකක", "මාස තුනක"],
    "leaving_kind": ["Retirement", "Resignation", "Termination", "End of contract"],
    "service_breaks": ["None"],
    "deduction": ["Nil"],
}
# may be left empty: printed as dots on the form, and not asked about when the letter is issued
OPTIONAL = {"professional_allowance", "compensatory_allowance"}
MULTILINE = {"copies_to", "office_address", "addressed_to", "address", "projects_served", "project_address_si",
             "bank_details"}
# filled from the staff member's earlier letters when the records do not have them
REMEMBER = {"name_si", "designation_si", "address", "project_si", "project_short_si", "office_si", "region_si",
            "appointment_letter_no", "appointment_letter_date", "project_address_si", "bank_details"}
# Sinhala boxes that versions before 1.3.0 filled in by machine translation. Letters issued from 1.3.0 on carry
# TYPED_SI in their saved values; from other letters (older versions, also one still running on another PC) these
# boxes are not offered again
MACHINE_SI = {"name_si", "designation_si", "project_si", "project_short_si", "office_si", "region_si"}
TYPED_SI = "_typed_si"


def _letter_values(r: dict) -> dict:
    """The values saved with an issued letter, without Sinhala that may be machine translation."""
    import json
    try:
        v = json.loads(r.get("fields") or "{}") or {}
    except ValueError:
        return {}
    if not isinstance(v, dict):
        return {}
    if not v.get(TYPED_SI):
        v = {k: x for k, x in v.items() if k not in MACHINE_SI}
    return v
# taken from the letters of other staff at the same place when this staff member has none: the field and what
# must match (the same project, and for the office also the same work place)
SHARED = {"office_si": ("project_id", "work_place"), "region_si": ("project_id",), "project_address_si": ("project_id",)}
# worked out from other fields; the letter window recalculates them until the officer types over them
# (in this order: a value worked out from another worked-out value comes after it)
DERIVED_FROM = {"last_day": ("service_end",), "projects_served": ("project", "service_from", "service_end"),
                "current_end": ("from_date",), "salutation_si": ("title_si",), "period_si": ("from_date", "to_date"),
                "total_salary": ("salary", "cola", "professional_allowance", "compensatory_allowance"),
                "completed_years": ("appointment_date", "service_end"), "gratuity_rate": ("total_salary",),
                "gratuity_gross": ("gratuity_rate", "completed_years"), "gratuity_net": ("gratuity_gross", "deduction")}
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
    "letter_cola": "17,800.00",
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
    if name == "salutation_si":
        return SALUTATION_SI.get((values.get("title_si") or "").strip(), "")
    if name == "period_si":
        return period_si(values.get("from_date"), values.get("to_date"))
    if name == "total_salary":
        parts = [logic.to_num(values.get(k)) for k in ("salary", "cola", "professional_allowance",
                                                        "compensatory_allowance")]
        return logic.fmt_money(sum(x for x in parts if x)) if parts[0] else ""
    if name == "completed_years":
        n = completed_years(values.get("appointment_date"), values.get("service_end"))
        return years_words(n) if n is not None else ""
    if name == "gratuity_rate":                    # half a month's salary for each completed year
        total = logic.to_num(values.get("total_salary"))
        return logic.fmt_money(round(total / 2, 2)) if total else ""
    if name == "gratuity_gross":
        rate, n = logic.to_num(values.get("gratuity_rate")), years_in(values.get("completed_years"))
        return logic.fmt_money(rate * n) if rate and n is not None else ""
    if name == "gratuity_net":
        gross = logic.to_num(values.get("gratuity_gross"))
        return logic.fmt_money(gross - (logic.to_num(values.get("deduction")) or 0)) if gross is not None else ""
    if name == "projects_served":
        project = (values.get("project") or "").strip()
        a, b = format_date(values.get("service_from"), "dmy"), format_date(values.get("service_end"), "dmy")
        lines = [project.rstrip(".") + "." if project else ""]
        if a or b:
            lines.append(f"From {a or BLANK} to {b or BLANK}")
        return "\n".join(x for x in lines if x)
    return values.get(name) or ""


SALUTATION_SI = {"මයා": "මහත්මයාණෙනි", "මිය": "මහත්මියනි", "මෙනවිය": "මෙනවියනි"}
_SI_COUNT = {1: "එක", 2: "දෙක", 3: "තුන", 4: "හතර", 5: "පහ", 6: "හය", 7: "හත", 8: "අට", 9: "නවය", 10: "දහය",
             11: "එකොළහ"}


def period_si(a, b) -> str:
    """A contract period in Sinhala as the appointment letter writes it: වසරක, මාස හයක, වසර දෙකක …
    (`b` is the last day of the contract). Empty when it is not a number of whole months (a day more or less does
    not matter): the officer types it, so that a letter never states a rounded period."""
    a, b = logic.to_date(a), logic.to_date(b)
    if not a or not b or b < a:
        return ""
    after = b + timedelta(days=1)
    months = round((after - a).days / 30.4375)
    if months <= 0 or abs((logic.add_months(a, months) - after).days) > 1:
        return ""
    if months % 12 == 0:
        y = months // 12
        return "වසරක" if y == 1 else f"වසර {_SI_COUNT[y]}ක" if y in _SI_COUNT else f"වසර {y}ක"
    return "මාසයක" if months == 1 else f"මාස {_SI_COUNT[months]}ක" if months in _SI_COUNT else f"මාස {months}ක"


def completed_years(start, last_day) -> int | None:
    """Completed years of service from `start` to `last_day` (the last day worked); 12 months make a year."""
    a, b = logic.to_date(start), logic.to_date(last_day)
    if not a or not b or b < a:
        return None
    b += timedelta(days=1)
    months = (b.year - a.year) * 12 + b.month - a.month - (1 if b.day < a.day else 0)
    return max(months, 0) // 12


_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
         "seventeen eighteen nineteen").split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def number_words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + (f"-{_ONES[n % 10]}" if n % 10 else "")
    return str(n)


def years_words(n: int) -> str:
    """12 → "Twelve (12) Years", as the gratuity form writes it."""
    w = number_words(n)
    return f"{w[:1].upper()}{w[1:]} ({n:02d}) Year{'' if n == 1 else 's'}"


def years_in(text) -> int | None:
    """The number of years in "Twelve (12) Years" or "12"."""
    m = re.search(r"\((\d+)\)", str(text or "")) or re.search(r"\d+", str(text or ""))
    return int(m.group(1) if m.re.groups else m.group()) if m else None


def warnings(letter_type: str, values: dict) -> list[str]:
    """Points to check before the letter is issued (shown in the letter window)."""
    out = []
    if letter_type == "Gratuity particulars":
        n = years_in(values.get("completed_years"))
        if not logic.to_date(values.get("service_end")):
            out.append("Enter the date the service ended (<b>Service ends / ended on</b>): the completed years and "
                       "the gratuity are worked out from it.")
        elif n is not None and n < 5:
            out.append(f"Only <b>{n}</b> completed year{'' if n == 1 else 's'} of service: a gratuity is due only after "
                       "five completed years under the Payment of Gratuity Act No. 12 of 1983.")
    if letter_type == "Appointment letter" and not values.get("interview_date"):
        out.append("Enter the month of the interview: the letter begins with it.")
    return out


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
        "service_period": logic.fmt_period(emp.get("duty_report_date"), logic.service_until(emp, date.today())),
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
        "addressed_to": "To whom it may concern",
        # gratuity particulars
        "cola": st["letter_cola"], "deduction": "Nil", "service_breaks": "None",
        "leaving_kind": {"Retired": "Retirement", "Resigned": "Resignation", "Terminated": "Termination",
                         "Contract ended": "End of contract"}.get(status, ""),
        "mobile": emp.get("mobile"), "email": emp.get("email"), "project_director": project.get("director"),
        "extension_ref": (ext or {}).get("ref_no"), "cabinet_until": f((cab or {}).get("approved_until")),
        # Sinhala letters: only what the office typed (the staff and project records, the Sinhala designation typed
        # for other staff with the same designation); the program does not translate. The rest is typed in the
        # letter window and offered again next time (remembered()).
        "name_si": emp.get("name_si"), "title_si": title_si(emp),
        "designation_si": emp.get("designation_si") or db.sinhala_designation(emp.get("designation")),
        "address": emp.get("address"),
        "project_si": project.get("name_si"),
        "project_short_si": project.get("short_name_si") or project.get("name_si"),
        "region_si": None, "office_si": None,
        "signatory_name_si": st["letter_signatory_name_si"],
        "signatory_designation_si": st["letter_signatory_designation_si"],
        "gm_name_si": st["letter_gm_name_si"], "gm_designation_si": st["letter_gm_designation_si"],
        # contract and end of service
        "current_end": f(current_end), "appointment_letter_no": app_no, "appointment_letter_date": f(app_date),
        "service_from": f(emp.get("duty_report_date") or emp.get("appointment_date")
                          or (contracts[0].get("start_date") if contracts else None)),
        "service_end": f(service_end),
        "end_letter_date": f(end_letters[0].get("letter_date")) if end_letters else None,
        # the office's letter gives one reason; for a staff member who left for another reason it is typed
        "reason_si": None if status in ("Resigned", "Contract ended", "Retired", "Terminated", "Deceased",
                                        "Vacated post") else REASON_PERMANENT_SI,
        "leaving_reason": {"Resigned": "Resignation", "Contract ended": "End of contract", "Retired": "Retirement",
                           "Terminated": "Termination of contract", "Vacated post": "Vacation of post",
                           "Deceased": "Death"}.get(status, "Permanency"),
    }
    v = {k: ("" if x is None else str(x)) for k, x in v.items()}
    for k in DERIVED_FROM:
        v[k] = v.get(k) or derive(k, v)
    return v


def remembered(db, emp: dict) -> dict:
    """Values typed in earlier letters, for fields the records do not keep: this staff member's own letters
    first (newest first), then for SHARED fields the letters of other staff at the same project / work place."""
    fields = _letter_values
    mem = {}
    eid = emp.get("id")
    if not eid:
        return mem
    for r in db.list_letters(eid):
        for k, v in fields(r).items():
            if k in REMEMBER and k not in mem and v and v != BLANK:
                mem[k] = v
    want = [k for k in SHARED if k not in mem]
    if want:
        people = {}
        for r in db.list_letters():
            oid = r.get("employee_id")
            if not oid or oid == eid:
                continue
            if oid not in people:
                people[oid] = db.get_employee(oid) or {}
            other = people[oid]
            for k in list(want):
                keys = SHARED[k]
                if all(other.get(a) and str(other.get(a)).strip().lower() == str(emp.get(a) or "").strip().lower()
                       for a in keys):
                    v = fields(r).get(k)
                    if v and v != BLANK:
                        mem[k] = v
                        want.remove(k)
            if not want:
                break
    return mem


def past_values(db, keys, limit: int = 15) -> dict:
    """For each field, what was typed in earlier letters (any staff member), most used first – offered in the
    field's drop-down list so the same answer need not be typed again."""
    from collections import Counter
    keys = set(keys)
    seen = {k: Counter() for k in keys}
    for r in db.list_letters()[:600]:
        for k, v in _letter_values(r).items():
            if k in keys and isinstance(v, str) and v.strip() and v != BLANK and "\n" not in v and len(v) <= 160:
                seen[k][v.strip()] += 1
    return {k: [v for v, _n in c.most_common(limit)] for k, c in seen.items() if c}


def staff_choices(db, emp: dict, limit: int = 60) -> list[str]:
    """Other active staff of the same project, as 'Mr. A.B. Perera, Engineering Assistant' – for the officer who
    covers the duties and the like."""
    out = []
    pid = emp.get("project_id")
    for e in db.list_employees():
        if e.get("id") == emp.get("id") or (e.get("status") or "Active") != "Active":
            continue
        if pid and e.get("project_id") != pid:
            continue
        nm = " ".join(x for x in (e.get("title"), e.get("name")) if x)
        out.append(f"{nm}, {e['designation']}" if e.get("designation") else nm)
        if len(out) >= limit:
            break
    return sorted(out, key=lambda x: x.split(" ", 1)[-1].lower())


# fields whose drop-down lists the staff of the same project
STAFF_FIELDS = {"covering_officer", "acting_officer", "handing_over_to"}


def next_letter_no(db, letter_type: str) -> str:
    code = LETTER_TYPES.get(letter_type, ("GEN", []))[0]
    prefix = f"{letter_settings(db)['letter_prefix'].rstrip('/')}/{code}"
    return db.next_letter_no(prefix)


# ---------------------------------------------------------------------------
# docx engine
# ---------------------------------------------------------------------------
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_W = "{%s}" % W_NS
_XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
_SKIP = {_W + "p", _W + "del", _W + "moveFrom"}      # text of a nested paragraph (text box) or deleted text
_REL_PARTS = ("/header", "/footer", "/footnotes", "/endnotes")


def _roots(doc):
    """XML of the body, then of every header and footer (and foot / end notes Word keeps as parts)."""
    yield doc.element
    seen = set()
    for rel in doc.part.rels.values():
        if rel.is_external or not rel.reltype.endswith(_REL_PARTS):
            continue
        part = rel.target_part
        el = getattr(part, "element", None)
        if el is not None and id(part) not in seen:
            seen.add(id(part))
            yield el


def _paragraphs(doc):
    """Every paragraph: body, tables, text boxes, content controls, headers and footers."""
    for root in _roots(doc):
        yield from root.iter(_W + "p")


def _texts(p) -> list:
    """The w:t text nodes that belong to paragraph `p` itself, in order (also those inside hyperlinks, smart
    tags and content controls; not those of a text box anchored in it, nor deleted text)."""
    out = []
    for t in p.iter(_W + "t"):
        a = t.getparent()
        while a is not None and a is not p:
            if a.tag in _SKIP:
                break
            a = a.getparent()
        if a is p:
            out.append(t)
    return out


def canonical(name: str) -> str:
    """The program's name for a field written in a format: not case-sensitive, spaces allowed, and common other
    names accepted ({{Employee Name}} → name, {{NIC No}} → nic, {{Ref No}} → letter_no)."""
    k = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return ALIASES.get(k, k)


def field_tokens(text: str) -> list[str]:
    """The {{fields}} in a text, in order: "name", or "name:style" for a date written with a style."""
    out = []
    for m in PH.finditer(text or ""):
        tok = canonical(m.group(1)) + (f":{m.group(2).lower()}" if m.group(2) else "")
        if tok not in out:
            out.append(tok)
    return out


def check_wording(default: str, text: str, known=()) -> dict:
    """What to point out about the office's wording for a part of a built-in format:
    missing – fields of the built-in wording that are no longer in it;
    unknown – fields the program does not fill (they become boxes to fill in when a letter is issued);
    styles – date styles the program does not know; broken – braces that do not make a field."""
    have = {t.split(":")[0] for t in field_tokens(text)}
    known = set(known) | set(PLACEHOLDERS) | set(EXTRA_LABELS) | {t.split(":")[0] for t in field_tokens(default)}
    toks = field_tokens(text)
    rest = PH.sub("", text or "")
    return {"missing": [t for t in field_tokens(default) if t.split(":")[0] not in have],
            "unknown": [t for t in toks if t.split(":")[0] not in known],
            "styles": [t for t in toks if ":" in t and t.split(":")[1] not in DATE_STYLES],
            "broken": "{{" in rest or "}}" in rest}


def scan_placeholders(path: str) -> list[str]:
    """Field names in a .docx, in order of first appearance ({{to_date:ymd}} counts as to_date)."""
    import docx
    doc = docx.Document(path)
    seen = []
    for p in _paragraphs(doc):
        text = "".join(t.text or "" for t in _texts(p))
        if "{{" not in text:
            continue
        for m in PH.finditer(text):
            name = canonical(m.group(1))
            if name not in seen:
                seen.append(name)
    return seen


def _set_text(t, text: str):
    """Put `text` in the w:t node; line breaks and tabs become Word's own breaks and tabs."""
    parts = re.split(r"(\n|\t)", text)
    t.text = parts[0]
    t.set(_XML_SPACE, "preserve")
    anchor = t
    for seg in parts[1:]:
        if not seg:
            continue
        if seg in ("\n", "\t"):
            el = t.makeelement(_W + ("br" if seg == "\n" else "tab"), {})
        else:
            el = t.makeelement(_W + "t", {_XML_SPACE: "preserve"})
            el.text = seg
        anchor.addnext(el)
        anchor = el


def _value(name, style, values: dict) -> str:
    val = values.get(name)
    day_blank = name == "letter_date" and bool(values.get(DAY_BLANK))
    if val in (None, ""):
        return "" if name in QUIET else BLANK
    if style or day_blank:
        return format_date(val, style, day_blank)
    return str(val)


def _replace_in_paragraph(p, values: dict) -> bool:
    """Fill the placeholders of one paragraph; True if a value put a line break into it."""
    pos_from, breaks = 0, False
    for _guard in range(500):
        nodes = _texts(p)
        text = "".join(t.text or "" for t in nodes)
        m = PH.search(text, pos_from)
        if not m:
            return breaks
        start, end = m.span()
        style = (m.group(2) or "").lower() or None
        val = _value(canonical(m.group(1)), style, values)
        offset, done_first = 0, False
        for t in nodes:
            ts, tt = offset, t.text or ""
            te = ts + len(tt)
            offset = te
            if te <= start or ts >= end:
                continue
            ls, le = max(start - ts, 0), min(end - ts, len(tt))
            if not done_first:
                _set_text(t, tt[:ls] + val + tt[le:])
                done_first = True
            else:
                _set_text(t, tt[:ls] + tt[le:])
        breaks = breaks or "\n" in val
        pos_from = start + len(val.replace("\n", "").replace("\t", ""))
    return breaks


# CT_Compat elements that come before doNotExpandShiftReturn, and CT_Settings elements that come after w:compat
_COMPAT_BEFORE = ("useSingleBorderforContiguousCells", "wpJustification", "noTabHangInd", "noLeading", "spaceForUL",
                  "noColumnBalance", "balanceSingleByteDoubleByteWidth", "noExtraLineSpacing",
                  "doNotLeaveBackslashAlone", "ulTrailSpace")
_SETTINGS_AFTER_COMPAT = ("docVars", "rsids", "mathPr", "attachedSchema", "themeFontLang", "clrSchemeMapping",
                          "doNotIncludeSubdocsInStats", "doNotAutoCompressPictures", "forceUpgrade", "captions",
                          "readModeInkLockDown", "smartTagType", "schemaLibrary", "shapeDefaults",
                          "doNotEmbedSmartTags", "decimalSymbol", "listSeparator")


def no_stretch_before_breaks(doc):
    """Word's "Don't expand character spaces on a line ending with Shift+Return": in a justified paragraph the
    line before a line break is not stretched across the page (e.g. a list of conditions in one paragraph)."""
    from lxml import etree
    st = doc.settings.element
    compat = st.find(_W + "compat")
    if compat is None:
        compat = etree.Element(_W + "compat")
        nxt = next((el for el in st if etree.QName(el).localname in _SETTINGS_AFTER_COMPAT
                    or etree.QName(el).namespace not in (W_NS,)), None)
        if nxt is not None:
            nxt.addprevious(compat)
        else:
            st.append(compat)
    if compat.find(_W + "doNotExpandShiftReturn") is not None:
        return
    el = etree.Element(_W + "doNotExpandShiftReturn")
    before = [c for c in compat if etree.QName(c).localname in _COMPAT_BEFORE]
    if before:
        before[-1].addnext(el)
    else:
        compat.insert(0, el)


def fill(template_path: str, out_path: str, values: dict) -> str:
    import docx
    doc = docx.Document(template_path)
    breaks = False
    for p in list(_paragraphs(doc)):
        breaks = _replace_in_paragraph(p, values) or breaks
    if breaks:
        no_stretch_before_breaks(doc)
    tmp = out_path + ".part.docx"
    doc.save(tmp)
    os.replace(tmp, out_path)
    return out_path


# ---------------------------------------------------------------------------
# built-in formats
# ---------------------------------------------------------------------------
def builtin_name(letter_type: str) -> str:
    return "NWSDB format (built in)"


def builtin_template(letter_type: str, folder: str | None = None, wording: dict | None = None) -> str:
    """Writes the built-in format for `letter_type` to a .docx, in the office's own wording where it has changed it
    (`wording`: part → text, as db.letter_wording() gives it), and returns its path."""
    from . import letter_formats
    if letter_type not in letter_formats.BUILDERS:
        raise ValueError(f"There is no built-in format for “{letter_type}”.")
    folder = folder or os.path.join(tempfile.gettempdir(), "WSPStaff")
    os.makedirs(folder, exist_ok=True)
    return letter_formats.build(letter_type, os.path.join(folder, f"Built-in {letter_type}.docx"), wording)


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
    return builtin_template(letter_type, wording=db.letter_wording()), builtin_name(letter_type)


def safe_filename(s: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "-", s).strip()[:120]
