"""Business rules: dates, Sri Lankan NIC numbers, contract states, authority levels and the
checks run before a contract extension is submitted or approved. No Qt imports here, so the
rules can be unit-tested on their own."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

# ---------------------------------------------------------------------------
# defaults (overridable in Data & Settings → Rules; stored in the database meta table)
# ---------------------------------------------------------------------------
DEFAULT_RULES = {
    "age_limit": 60,              # contract staff are not extended beyond this age without special approval
    "warn_days": 90,              # "expiring soon" window
    "urgent_days": 30,            # "expires within a month"
    "default_months": 12,         # default length of a new extension
    "cap_to_project": 1,          # proposed end defaults to no later than the project closing date
    "block_age_limit": 0,         # 1 = an extension past the age limit cannot be submitted at all
    "require_recommendation": 1,  # 1 = Submitted → Recommended → Approved; 0 = approver may act on Submitted
    "separation_of_duties": 1,    # 1 = nobody approves a request they prepared or recommended
    "pd_request_recommends": 1,   # 1 = a request a Project Director submits counts as their recommendation
}

EMP_STATUSES = ["Active", "Resigned", "Contract ended", "Vacated post", "Transferred out", "Retired",
                "Terminated", "Deceased"]
PMU_OM = ["PMU", "O&M"]
APPOINTMENT_BASIS = ["Project Contract", "Contract", "Permanent", "Casual", "Secondment", "Other"]
PERFORMANCE = ["Not evaluated", "Excellent", "Good", "Satisfactory", "Unsatisfactory"]
DOC_TYPES = ["Appointment letter", "Extension request letter", "Extension letter", "Performance evaluation",
             "NIC copy", "Educational certificates", "Medical report", "Cabinet decision", "MSD / DMS approval",
             "Circular", "Correspondence", "Other"]
ISSUERS = ["Department of Management Services (MSD/DMS)", "Ministry of Public Administration",
           "Ministry of Finance / Treasury", "Ministry of Water Supply", "Cabinet Office",
           "NWSDB – General Manager", "NWSDB – Addl. GM (WSP)", "Other"]
CIRCULAR_CATEGORIES = ["Contract extension", "Cadre approval", "Salary / allowances", "Recruitment",
                       "Retirement / age limit", "Leave / attendance", "General"]
CIRCULAR_STATUS = ["In force", "Superseded", "Withdrawn"]
FUNDING = ["GOSL", "ADB", "AFD", "World Bank", "JICA", "AIIB", "China Exim Bank", "Saudi Fund",
           "OFID", "Kuwait Fund", "Hungary", "Austria", "Netherlands", "Other"]

# ---------------------------------------------------------------------------
# authority levels
# ---------------------------------------------------------------------------
ROLES = {
    1: "Viewer",
    2: "Data Entry Officer",
    3: "Recommending Officer",
    4: "Approving Officer",
    5: "System Administrator",
}
ROLE_HELP = {
    1: "Can look at staff, projects, approvals and circulars. NIC and date of birth are partly hidden.",
    2: "HR subject officer: adds and updates staff, projects, cabinet decisions and circulars, imports "
       "Excel, prepares and submits extension requests and issues letters after approval.",
    3: "Project Director / HR Manager: everything a Data Entry Officer can do, plus recommends, "
       "does not recommend, or returns submitted extension requests.",
    4: "Addl. GM / DGM (HR) or other authorised officer: everything above, plus approves, rejects or "
       "returns recommended extension requests, manages the letter formats and sees the audit log.",
    5: "Everything, plus users and authority levels, rules, database, backups and deleting records.",
}
# minimum authority level for each action
PERMS = {
    "view_personal": 2, "edit_staff": 2, "import": 2, "documents": 2, "edit_projects": 2,
    "edit_library": 2, "ext_create": 2, "ext_submit": 2, "ext_letter": 2,
    "ext_recommend": 3, "ext_approve": 4, "audit": 4, "letter_formats": 4, "letter_delete": 4,
    "delete": 5, "users": 5, "settings": 5,
}


def can(level: int, action: str) -> bool:
    return int(level or 0) >= PERMS.get(action, 99)


# ---------------------------------------------------------------------------
# extension workflow
# ---------------------------------------------------------------------------
EXT_STATUSES = ["Draft", "Submitted", "Recommended", "Approved", "Letter issued", "Returned",
                "Not recommended", "Rejected", "Cancelled"]
EXT_OPEN = ("Draft", "Submitted", "Recommended", "Returned")       # still in progress
EXT_DONE = ("Approved", "Letter issued")
STATUS_COLORS = {
    "Draft": "#64748B", "Submitted": "#2563EB", "Recommended": "#7C3AED", "Approved": "#16A34A",
    "Letter issued": "#0D9488", "Returned": "#D97706", "Not recommended": "#DC2626",
    "Rejected": "#DC2626", "Cancelled": "#94A3B8",
    # contract states
    "Expired": "#DC2626", "Expires ≤ 30 days": "#EA580C", "Expiring soon": "#D97706", "Valid": "#16A34A",
    "No end date": "#64748B", "Not active": "#94A3B8",
    # employee statuses
    "Active": "#16A34A", "Resigned": "#94A3B8", "Contract ended": "#94A3B8", "Vacated post": "#94A3B8",
    "Transferred out": "#94A3B8", "Retired": "#94A3B8", "Terminated": "#94A3B8", "Deceased": "#94A3B8",
    "In force": "#16A34A", "Superseded": "#D97706", "Withdrawn": "#94A3B8",
    "In use": "#16A34A", "Not used": "#94A3B8",
    "New record": "#0D9488", "Will update": "#2563EB", "No change": "#94A3B8",
}

# action key -> (label, from statuses, to status, permission, needs remarks)
ACTIONS = {
    "submit": ("Submit for recommendation", ("Draft", "Returned"), "Submitted", "ext_submit", False),
    "recommend": ("Recommend", ("Submitted",), "Recommended", "ext_recommend", False),
    "not_recommend": ("Not recommend", ("Submitted",), "Not recommended", "ext_recommend", True),
    "return_rec": ("Return for correction", ("Submitted",), "Returned", "ext_recommend", True),
    "approve": ("Approve", ("Recommended",), "Approved", "ext_approve", False),
    "reject": ("Reject", ("Recommended",), "Rejected", "ext_approve", True),
    "return_app": ("Return for correction", ("Recommended",), "Returned", "ext_approve", True),
    "letter": ("Record letter issued", ("Approved",), "Letter issued", "ext_letter", False),
    "cancel": ("Cancel request", ("Draft", "Returned", "Submitted", "Recommended"), "Cancelled", "ext_create",
               True),
}
ACTION_PAST = {"submit": "Submitted", "recommend": "Recommended", "not_recommend": "Not recommended",
               "return_rec": "Returned for correction", "approve": "Approved", "reject": "Rejected",
               "return_app": "Returned for correction", "letter": "Letter issued", "cancel": "Cancelled"}


def allowed_actions(ext: dict, level: int, username: str, rules: dict | None = None) -> list[str]:
    """Workflow actions this user may take on this request now."""
    rules = rules or DEFAULT_RULES
    status = ext.get("status") or "Draft"
    out = []
    for key, (_lbl, frm, _to, perm, _rem) in ACTIONS.items():
        froms = frm
        if key in ("approve", "reject", "return_app") and not int(rules.get("require_recommendation", 1)):
            froms = frm + ("Submitted",)
        if status not in froms or not can(level, perm):
            continue
        if key == "cancel" and status == "Submitted" and not can(level, "ext_approve") \
                and (ext.get("created_by") or "").lower() != (username or "").lower():
            continue          # only the preparer (or an approving officer) withdraws a submitted request
        if key == "cancel" and status == "Recommended":
            u = (username or "").lower()
            own = (ext.get("submitted_by") or "").lower() == (ext.get("recommended_by") or "").lower()
            if not own or not (can(level, "ext_approve") or u in ((ext.get("submitted_by") or "").lower(),
                                                                (ext.get("created_by") or "").lower())):
                continue      # a Project Director's own request: they, its preparer or an approving officer withdraw it
        out.append(key)
    if "return_app" in out:           # no recommendation step: the approving officer decides, with one 'Return' button
        out = [k for k in out if k not in ("return_rec", "recommend", "not_recommend")]
    return out


def submit_recommends(level: int, rules: dict | None = None) -> bool:
    """A request submitted by a Project Director (an officer who recommends but does not approve) goes on as
    recommended by them: their own request is their recommendation. Another officer must still approve it. An AGM or
    the administrator who enters a request still sends it for the Project Director's recommendation."""
    rules = rules or DEFAULT_RULES
    return bool(int(rules.get("require_recommendation", 1)) and int(rules.get("pd_request_recommends", 1))) \
        and can(level, "ext_recommend") and not can(level, "ext_approve")


def sod_conflict(ext: dict, action: str, username: str, rules: dict | None = None) -> str | None:
    """Separation of duties: the officer who prepared or recommended a request cannot approve it."""
    rules = rules or DEFAULT_RULES
    if not int(rules.get("separation_of_duties", 1)) or action not in ("approve", "reject", "recommend",
                                                                        "not_recommend"):
        return None
    u = (username or "").lower()
    own = {(ext.get("submitted_by") or ext.get("created_by") or "").lower()}
    if action in ("approve", "reject"):           # also when someone else submitted what this officer prepared
        own.add((ext.get("created_by") or "").lower())
    if u and u in own:
        return "You prepared/submitted this request, so another officer must take this decision."
    if action in ("approve", "reject") and u and u == (ext.get("recommended_by") or "").lower():
        return "You recommended this request, so another officer must approve or reject it."
    return None


# ---------------------------------------------------------------------------
# dates
# ---------------------------------------------------------------------------
_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%Y.%m.%d", "%d %b %Y", "%d %B %Y",
                 "%d-%b-%Y", "%d-%b-%y", "%b %d %Y", "%B %d %Y", "%d %b %y", "%d %B %y", "%Y %b %d", "%Y %B %d")
_SHORT_YEAR = re.compile(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2})")


def to_date(v) -> date | None:
    """Accepts date/datetime, ISO text, dd/mm/yyyy (and mm/dd/yyyy when unambiguous), Excel serials."""
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if 1800 <= v <= 2200 and float(v).is_integer():
            return None                            # a year on its own is not a date
        if 1000 < v < 80000:                       # Excel serial day number
            return date(1899, 12, 30) + timedelta(days=int(v))
        return None
    s = str(v).strip()
    if not s:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}[T ].*", s):
        s = s[:10]
    if re.fullmatch(r"\d{5}(\.0+)?", s):            # an Excel serial number stored as text
        return to_date(float(s))
    # '5th Jan 2023', 'Jan 5, 2023', '05 - 01 - 2023'
    s = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", s, flags=re.I)
    s = re.sub(r"\s*([/.\-])\s*", r"\1", s.replace(",", " "))
    s = re.sub(r"\s+", " ", s).strip(" .")
    m = _SHORT_YEAR.fullmatch(s)
    if m:                                          # 05/01/23 – a two-digit year
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        y += 2000 if y <= (date.today().year % 100) + 10 else 1900
        for d_, m_ in ((a, b), (b, a)):
            try:
                return date(y, m_, d_)
            except ValueError:
                pass
        return None
    for f in _DATE_FORMATS:
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:                                          # mm/dd/yyyy (US style from some Excel exports)
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return date(y, a, b)
        except ValueError:
            return None
    return None


def iso(v) -> str | None:
    d = to_date(v)
    return d.isoformat() if d else None


def fmt_date(v) -> str:
    d = to_date(v)
    return d.strftime("%d %b %Y") if d else ""


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    y += d.year
    m += 1
    import calendar
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:                              # 29 Feb
        return d.replace(year=d.year + years, day=28)


def age_on(dob, on: date) -> int | None:
    dob = to_date(dob)
    if not dob:
        return None
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def years_between(a, b) -> float | None:
    a, b = to_date(a), to_date(b)
    if not a or not b:
        return None
    return round((b - a).days / 365.25, 1)


def fmt_period(a, b) -> str:
    """'2 years 3 months' between two dates."""
    a, b = to_date(a), to_date(b)
    if not a or not b or b < a:
        return ""
    months = (b.year - a.year) * 12 + b.month - a.month - (1 if b.day < a.day else 0)
    y, m = divmod(months, 12)
    parts = []
    if y:
        parts.append(f"{y} year{'s' if y != 1 else ''}")
    if m:
        parts.append(f"{m} month{'s' if m != 1 else ''}")
    return " ".join(parts) or "less than a month"


# ---------------------------------------------------------------------------
# Sri Lankan NIC
# ---------------------------------------------------------------------------
_MONTH_DAYS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]   # NIC day numbers always count 29 Feb


def nic_info(nic) -> dict:
    """Decodes an old (9 digits + V/X) or new (12 digits) NIC.
    Returns {valid, normalized, dob, gender, kind, error}."""
    out = {"valid": False, "normalized": None, "dob": None, "gender": None, "kind": None, "error": None}
    if nic is None:
        out["error"] = "missing"
        return out
    s = re.sub(r"[\s\-]", "", str(nic)).upper()
    if not s:
        out["error"] = "missing"
        return out
    if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", s) or to_date(s) and not s.isdigit():
        out["error"] = "a date was entered instead of the NIC number"
        return out
    if re.fullmatch(r"\d{9}[VX]", s):
        year, days, kind = 1900 + int(s[:2]), int(s[2:5]), "old"
    elif re.fullmatch(r"\d{12}", s):
        year, days, kind = int(s[:4]), int(s[4:7]), "new"
    elif re.fullmatch(r"\d{9}", s):
        out["error"] = "the letter V or X is missing at the end"
        out["normalized"] = s
        year, days, kind = 1900 + int(s[:2]), int(s[2:5]), "old"
    else:
        out["error"] = "not a valid NIC number (9 digits + V/X, or 12 digits)"
        return out
    if not 1900 <= year <= date.today().year:
        out["error"] = "the birth year in the NIC is not possible"
        return out
    gender = "Male"
    if days > 500:
        gender, days = "Female", days - 500
    if not 1 <= days <= 366:
        out["error"] = "the birth-day digits in the NIC are not valid"
        return out
    m = 0
    while days > _MONTH_DAYS[m]:
        days -= _MONTH_DAYS[m]
        m += 1
    try:
        dob = date(year, m + 1, days)
        out["normalized"] = s if out["error"] is None else out["normalized"]
    except ValueError:                              # 29 Feb in a non-leap year
        dob = None
        out["normalized"] = s
        out["error"] = out["error"] or f"it gives 29 February {year}, a day that did not exist"
    out.update(dob=dob, gender=gender, kind=kind, valid=out["error"] is None)
    return out


def nic_key(nic) -> str | None:
    """The same key for the old and the new number of one person (851234567V and 198512304567), to find a staff
    member or a duplicate whichever of the two was typed. None when it is not a NIC number."""
    n = nic_info(nic)["normalized"]
    if not n:
        return None
    return n if len(n) == 12 else f"19{n[:5]}0{n[5:9]}"


def mask_nic(nic) -> str:
    s = str(nic or "")
    if len(s) < 6:
        return "•" * len(s)
    return s[:2] + "•" * (len(s) - 4) + s[-2:]


# ---------------------------------------------------------------------------
# text clean-up used by the importer and forms
# ---------------------------------------------------------------------------
def clean_text(v) -> str | None:
    if v is None:
        return None
    s = re.sub(r"\s+", " ", str(v).replace("\xa0", " ")).strip()
    return s or None


def clean_designation(v) -> str | None:
    """'Engineering Assistant (Civil).' → 'Engineering Assistant (Civil)'; 'QUANTITY SURVEYOR.' → 'Quantity Surveyor'."""
    s = clean_text(v)
    if not s:
        return None
    s = re.sub(r"\s*\.+$", "", s).strip()
    if s.isupper() and len(s) > 4:
        s = s.title()
    return s


def clean_name(v) -> str | None:
    s = clean_text(v)
    return s.upper() if s and s.islower() else s


def clean_emp_no(v) -> str | None:
    if v is None or v == "":
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).strip()
    if re.fullmatch(r"\d+\.0", s):
        s = s[:-2]
    return s or None


def fmt_money(v) -> str:
    try:
        return f"{float(v):,.2f}"
    except (TypeError, ValueError):
        return ""


def to_num(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"(?i)\b(rs|lkr|rupees)\b\.?|/=|/-|=|\s|,", "", str(v)).strip().rstrip("-.")
    try:
        return float(s)
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# employee facts
# ---------------------------------------------------------------------------
def limit_date(dob, rules: dict) -> date | None:
    """The day before the employee reaches the age limit (last day they may serve)."""
    d = to_date(dob)
    if not d:
        return None
    return add_years(d, int(rules.get("age_limit", 60))) - timedelta(days=1)


def contract_state(emp: dict, today: date, rules: dict) -> str:
    if (emp.get("status") or "Active") != "Active":
        return "Not active"
    end = to_date(emp.get("contract_end"))
    if not end:
        return "No end date"
    left = (end - today).days
    if left < 0:
        return "Expired"
    if left <= int(rules.get("urgent_days", 30)):
        return "Expires ≤ 30 days"
    if left <= int(rules.get("warn_days", 90)):
        return "Expiring soon"
    return "Valid"


def data_issues(emp: dict, today: date, dup_nic: set | None = None, dup_no: set | None = None) -> list[str]:
    """Things HR should correct in the record (shown as warnings, never block work)."""
    out = []
    if not emp.get("emp_no"):
        out.append("Employee number is missing")
    elif dup_no and emp.get("emp_no") in dup_no:
        out.append("Employee number is used by another employee")
    nic = emp.get("nic")
    dob = to_date(emp.get("dob"))
    if not nic:
        out.append("NIC number is missing")
    else:
        ni = nic_info(nic)
        if ni["error"]:
            out.append(f"NIC: {ni['error']}")
        if ni["dob"] and dob and ni["dob"] != dob:
            out.append(f"Date of birth ({fmt_date(dob)}) does not match the NIC ({fmt_date(ni['dob'])})")
        if ni["gender"] and emp.get("gender") and emp["gender"] != ni["gender"]:
            out.append(f"Gender does not match the NIC ({ni['gender']})")
        if dup_nic and nic_key(nic) in dup_nic:
            out.append("The same NIC is recorded for another employee")
    if not dob:
        out.append("Date of birth is missing")
    elif dob > today or (today - dob).days < 18 * 365:
        out.append(f"Date of birth looks wrong ({fmt_date(dob)})")
    if not emp.get("duty_report_date"):
        out.append("Duty report (assumption) date is missing")
    if (emp.get("status") or "Active") == "Active" and not emp.get("contract_end"):
        out.append("Contract end date is missing")
    if not emp.get("pmu_om"):
        out.append("PMU / O&M is not set")
    if not emp.get("appointment_basis"):
        out.append("Appointment basis is not set")
    if not emp.get("project_id"):
        out.append("Cost centre / project is not set")
    return out


def service_until(emp: dict, today: date) -> date | None:
    """The day the length of service is counted to: today, or for a staff member who has left the day they left
    (None when that day is not recorded)."""
    return today if (emp.get("status") or "Active") == "Active" else to_date(emp.get("status_date"))


def enrich(emp: dict, today: date, rules: dict, projects: dict, dup_nic=None, dup_no=None) -> dict:
    """Adds computed '_' fields used by tables, filters and My work."""
    e = dict(emp)
    p = projects.get(e.get("project_id")) or {}
    dob = to_date(e.get("dob"))
    end = to_date(e.get("contract_end"))
    e["_project"] = p.get("name") or ""
    e["_project_short"] = p.get("short_name") or p.get("name") or ""
    e["_cc"] = p.get("cost_centre") or ""
    e["_project_close"] = p.get("closing_date")
    e["_age"] = age_on(dob, today)
    e["_limit"] = limit_date(dob, rules)
    e["_limit_iso"] = e["_limit"].isoformat() if e["_limit"] else None
    e["_days_left"] = (end - today).days if end else None
    e["_state"] = contract_state(e, today, rules)
    last = service_until(e, today)
    e["_service"] = years_between(e.get("duty_report_date"), last)
    e["_service_txt"] = fmt_period(e.get("duty_report_date"), last)
    e["_issues"] = data_issues(e, today, dup_nic, dup_no)
    close = to_date(p.get("closing_date"))
    e["_beyond_project"] = bool(end and close and end > close)
    e["_age_soon"] = bool(e["_limit"] and (e["_limit"] - today).days <= 365 and e["_state"] != "Not active")
    e["_past_limit"] = bool(e["_limit"] and end and end > e["_limit"])
    e["_search"] = " ".join(str(x) for x in (
        e.get("emp_no"), e.get("name"), e.get("full_name"), e.get("designation"), e.get("nic"),
        e.get("personal_file_no"), e.get("work_place"), e["_project"], e["_cc"], e.get("pmu_om"),
        e.get("status"), e.get("mobile")) if x).lower()
    return e


def duplicates(emps: list[dict]) -> tuple[set, set]:
    """(duplicate NICs as nic_key, duplicate employee numbers) among active records."""
    from collections import Counter
    nics = Counter(nic_key(e.get("nic")) for e in emps if e.get("nic"))
    nos = Counter(e.get("emp_no") for e in emps if e.get("emp_no"))
    return ({k for k, v in nics.items() if k and v > 1}, {k for k, v in nos.items() if v > 1})


# ---------------------------------------------------------------------------
# extension checks
# ---------------------------------------------------------------------------
def suggest_period(emp: dict, project: dict | None, rules: dict, today: date | None = None) -> tuple[date, date, str]:
    """Default (start, end, why) for a new extension: starts the day after the current contract,
    runs for the default number of months, but not past the project closing date or the age limit."""
    today = today or date.today()
    cur = to_date(emp.get("contract_end"))
    start = cur + timedelta(days=1) if cur else today
    end = add_months(start, int(rules.get("default_months", 12))) - timedelta(days=1)
    why = f"{int(rules.get('default_months', 12))} months"
    close = to_date((project or {}).get("closing_date"))
    if close and int(rules.get("cap_to_project", 1)) and close >= start and close < end:
        end, why = close, "until the project closing date"
    elif close and int(rules.get("cap_to_project", 1)) and close >= start and (close - end).days < 62:
        end, why = close, "until the project closing date"
    lim = limit_date(emp.get("dob"), rules)
    if lim and lim >= start and lim < end:
        end, why = lim, f"until the day before age {rules.get('age_limit', 60)}"
    return start, end, why


def check_extension(emp: dict, project: dict | None, start, end, rules: dict, *, cabinet: dict | None = None,
                    cadre: dict | None = None, performance: str | None = None,
                    other_open: bool = False, issues: list | None = None) -> list[tuple[str, str]]:
    """Returns [(level, message)] with level 'error' (cannot submit), 'warn' (must be acknowledged)
    or 'ok' (passed check, shown in green)."""
    out = []
    s, e = to_date(start), to_date(end)
    if not s or not e:
        out.append(("error", "Enter both the start and end dates of the extension."))
        return out
    if e <= s:
        out.append(("error", "The end date must be after the start date."))
    if (emp.get("status") or "Active") != "Active":
        out.append(("error", f"The employee's status is '{emp.get('status')}', not Active."))
    if other_open:
        out.append(("error", "Another extension request for this employee is still in progress."))
    cur = to_date(emp.get("contract_end"))
    if cur:
        gap = (s - cur).days
        if gap > 1:
            out.append(("warn", f"There is a gap of {gap - 1} day(s) after the present contract ends "
                                f"({fmt_date(cur)})."))
        elif gap < 1:
            out.append(("warn", f"The new period overlaps the present contract, which runs until {fmt_date(cur)}."))
        else:
            out.append(("ok", f"Continues straight on from the present contract ({fmt_date(cur)})."))
    lim = limit_date(emp.get("dob"), rules)
    if lim and e > lim:
        lvl = "error" if int(rules.get("block_age_limit", 0)) else "warn"
        out.append((lvl, f"Goes past the age limit of {rules.get('age_limit', 60)} years "
                         f"(reached on {fmt_date(lim + timedelta(days=1))}); special approval is needed."))
    elif lim:
        out.append(("ok", f"Within the age limit (age {age_on(emp.get('dob'), e)} at the end of the period)."))
    else:
        out.append(("warn", "Date of birth unknown – the age limit could not be checked."))
    close = to_date((project or {}).get("closing_date"))
    is_pmu = (emp.get("pmu_om") or "PMU") == "PMU"
    if close and e > close:
        out.append(("warn", f"Goes past the project closing date ({fmt_date(close)}). A Cabinet decision "
                            "extending the project period is needed."))
    elif close:
        out.append(("ok", f"Within the project period (closing {fmt_date(close)})."))
    elif is_pmu:
        out.append(("warn", "The project closing date is not recorded (Projects & Cadre)."))
    if cabinet:
        until = to_date(cabinet.get("approved_until"))
        if until and e > until:
            out.append(("warn", f"Cabinet decision {cabinet.get('ref_no') or ''} covers the project only "
                                f"until {fmt_date(until)}."))
        else:
            out.append(("ok", f"Cabinet decision {cabinet.get('ref_no') or ''} "
                              f"({fmt_date(cabinet.get('decision_date'))}) is linked."))
    elif is_pmu:
        out.append(("warn", "No Cabinet decision is linked to this request."))
    if cadre:
        appr, filled = int(cadre.get("approved") or 0), int(cadre.get("_filled") or 0)
        if appr and filled > appr:
            out.append(("warn", f"{filled} officers hold '{cadre.get('designation')}' posts but the approved "
                                f"cadre is {appr}."))
        else:
            out.append(("ok", f"Approved cadre: {appr} '{cadre.get('designation')}' post(s), {filled} filled "
                              f"(ref. {cadre.get('approval_ref') or 'not recorded'})."))
    elif is_pmu:
        out.append(("warn", f"No approved cadre (MSD/DMS) is recorded for '{emp.get('designation')}' in this project."))
    if performance in (None, "", "Not evaluated"):
        out.append(("warn", "Performance has not been evaluated."))
    elif performance == "Unsatisfactory":
        out.append(("warn", "Performance is recorded as Unsatisfactory."))
    else:
        out.append(("ok", f"Performance: {performance}."))
    if issues:
        out.append(("warn", f"The employee record has {len(issues)} data issue(s): " + "; ".join(issues[:3])
                    + ("…" if len(issues) > 3 else "")))
    return out


def next_ref(prefix: str, existing: list[str], year: int) -> str:
    """EXT/2026/0007 style numbers – one sequence per year."""
    n = 0
    pat = re.compile(rf"^{re.escape(prefix)}/{year}/(\d+)$")
    for r in existing:
        m = pat.match(r or "")
        if m:
            n = max(n, int(m.group(1)))
    return f"{prefix}/{year}/{n + 1:04d}"
