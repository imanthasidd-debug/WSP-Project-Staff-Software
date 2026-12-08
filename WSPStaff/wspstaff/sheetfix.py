"""Corrections for staff lists typed in Excel, made while importing them (and written to a corrected copy).

Each function returns the corrected value and, where something was changed that the officer should know about,
a short note in plain words. Nothing here touches the database.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date

from . import logic

# what people type in a cell that has no value
EMPTY_WORDS = {"n/a", "na", "n.a", "n.a.", "-", "--", "---", "nil", "none", "null", "not available", "?", "??",
               "not applicable", "tba", "tbd", "x", "xx", ".", "..", "0", "#n/a", "#value!", "#ref!", "nan", "0.0", "00"}
TITLES = {"mr": "Mr.", "mrs": "Mrs.", "miss": "Miss", "ms": "Ms.", "dr": "Dr.", "eng": "Eng.", "rev": "Rev.",
          "prof": "Prof."}
_TITLE_RX = re.compile(r"^(mr|mrs|miss|ms|dr|eng|rev|prof)\b\.?\s*", re.I)
# short forms seen in designations
_ABBREV = [(r"\bAsst\b\.?", "Assistant"), (r"\bAsist\b\.?", "Assistant"), (r"\bMgt\b\.?", "Management"),
           (r"\bMgmt\b\.?", "Management"), (r"\bEngr\b\.?", "Engineer"), (r"\bEng\b\.?(?=\s+Assistant)", "Engineering"),
           (r"\bTech\b\.?(?=\s+Officer)", "Technical"), (r"\bDev\b\.?(?=\s+Officer)", "Development"),
           (r"\bSupt\b\.?", "Superintendent"), (r"\bAcct\b\.?(?=\s+Assistant)", "Accounts"),
           (r"\bCivil\b(?!\))$", "(Civil)"), (r"\bMech\b\.?", "Mechanical"), (r"\bElec\b\.?", "Electrical")]


def is_blank(v) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and v != v:            # NaN
        return True
    s = str(v).replace("\xa0", " ").strip()
    return not s or s.lower() in EMPTY_WORDS


def name(v):
    """'Mr. H.M.K.Perera' → ('H.M.K. Perera', 'Mr.'); 'H M K PERERA' → 'H.M.K. PERERA'; 'Perera.' → 'Perera'."""
    s = logic.clean_name(v)
    if not s:
        return None, None
    title = None
    m = _TITLE_RX.match(s)
    if m and len(s) > m.end() + 2:
        title = TITLES[m.group(1).lower()]
        s = s[m.end():].strip()
    s = re.sub(r"\.{2,}", ".", s)
    s = re.sub(r"\s*,\s*", " ", s)
    tokens = [t for t in re.split(r"[.\s]+", s) if t]
    k = 0
    while k < len(tokens) and len(tokens[k]) == 1 and tokens[k].isalpha():
        k += 1
    if 0 < k < len(tokens):
        s = ".".join(tokens[:k]) + ". " + " ".join(tokens[k:])
    s = re.sub(r"\s*\.$", "", s) if not re.search(r"\b\w\.$", s) else s
    return s.strip(), title


def designation(v):
    s = logic.clean_designation(v)
    if not s:
        return None
    for rx, rep in _ABBREV:
        s = re.sub(rx, rep, s, flags=re.I)
    s = re.sub(r"\(\s*", "(", re.sub(r"\s*\)", ")", s))
    s = re.sub(r"(?<=\w)\(", " (", s)
    return re.sub(r"\s+", " ", s).strip()


def nic(v):
    """Returns (NIC, note). Numbers stored by Excel (1.99E+11, 853456789.0) are written back as text, letters O and
    I typed for 0 and 1 are put right and the missing V of an old NIC is added."""
    if is_blank(v):
        return None, None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    raw = str(v).strip()
    s = re.sub(r"[\s\-./]", "", raw).upper() if not logic.to_date(raw) or raw.isdigit() else raw
    if logic.nic_info(s)["error"] and re.fullmatch(r"[\dOIL]{9}[VX]?|[\dOIL]{12}", s):
        t = s[:-1].translate(str.maketrans("OIL", "011")) + s[-1:] if s[-1:] in "VX" else s.translate(
            str.maketrans("OIL", "011"))
        if logic.nic_info(t)["valid"]:
            return t, f"letters typed for numbers in the NIC ({raw} → {t})"
    if re.fullmatch(r"\d{9}", s) and logic.nic_info(s + "V")["dob"]:
        return s + "V", f"the letter V was missing at the end of the NIC ({raw} → {s}V)"
    note = None
    if s != raw.upper() and logic.nic_info(s)["valid"] and not re.fullmatch(r"\d+", raw):
        note = f"spaces or dashes removed from the NIC ({raw} → {s})"
    return s, note


def phone(v):
    """Mobile numbers as 0771234567 (several kept, separated by ' / ')."""
    if is_blank(v):
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    out = []
    for part in re.split(r"[/,;&]|\bor\b", str(v)):
        d = re.sub(r"\D", "", part)
        if not d:
            continue
        if d.startswith("0094"):
            d = d[2:]
        if d.startswith("94") and len(d) == 11:
            d = "0" + d[2:]
        if len(d) == 9 and d[0] != "0":            # the leading 0 dropped by Excel
            d = "0" + d
        out.append(d if len(d) == 10 else logic.clean_text(part))
    return " / ".join(x for x in out if x) or None


def email(v):
    if is_blank(v):
        return None
    s = re.sub(r"^mailto:", "", str(v).strip(), flags=re.I).replace(" ", "").strip(".,;").lower()
    return s or None


def basis(v):
    s = logic.clean_text(v)
    if not s:
        return None
    k = s.lower()
    for word, val in (("project", "Project Contract"), ("perm", "Permanent"), ("casual", "Casual"),
                      ("daily", "Casual"), ("second", "Secondment"), ("attach", "Secondment"),
                      ("contract", "Contract")):
        if word in k:
            return val
    for val in logic.APPOINTMENT_BASIS:
        if val.lower() == k:
            return val
    return s


def pmu_om(v):
    s = (logic.clean_text(v) or "").upper()
    k = re.sub(r"[\s.&/\-]|AND", "", s)
    if k.startswith("PMU") or "PROJECTMANAGEMENT" in k:
        return "PMU"
    if k in ("OM", "O", "OANDM") or "OPERATION" in k or "MAINTENANCE" in k:
        return "O&M"
    return None


def a_date(v, label: str):
    """Returns (ISO date or None, note)."""
    if is_blank(v):
        return None, None
    d = logic.to_date(v)
    if d and not (1930 <= d.year <= 2100):
        return None, f"{label}: {logic.fmt_date(d)} is not a possible date – left empty"
    if d:
        return d.isoformat(), None
    if isinstance(v, (int, float)) and 1800 <= v <= 2200:
        return None, f"{label}: only the year {int(v)} was given – left empty"
    return None, f"{label}: '{logic.clean_text(v)}' is not a date – left empty"


def _swap(d: date):
    try:
        return date(d.year, d.day, d.month) if d.day <= 12 and d.day != d.month else None
    except ValueError:
        return None


def check_dob(rec: dict, fixes: list):
    """Date of birth and gender against the NIC (the NIC wins: it is checked when the NIC is issued)."""
    ni = logic.nic_info(rec.get("nic")) if rec.get("nic") else None
    if not ni or not ni["dob"]:
        return
    dob = logic.to_date(rec.get("dob"))
    if not dob:
        rec["dob"] = ni["dob"].isoformat()
        fixes.append("date of birth taken from the NIC")
    elif dob != ni["dob"]:
        if _swap(dob) == ni["dob"]:
            fixes.append(f"date of birth had the day and month swapped ({logic.fmt_date(dob)} → "
                         f"{logic.fmt_date(ni['dob'])})")
        elif dob.year == ni["dob"].year + 100 or dob.year == ni["dob"].year - 100:
            fixes.append(f"date of birth had the wrong century ({logic.fmt_date(dob)} → {logic.fmt_date(ni['dob'])})")
        else:
            fixes.append(f"date of birth {logic.fmt_date(dob)} did not match the NIC – the NIC's date "
                         f"{logic.fmt_date(ni['dob'])} is used")
        rec["dob"] = ni["dob"].isoformat()
    if ni["gender"]:
        if rec.get("gender") and rec["gender"] != ni["gender"]:
            fixes.append(f"gender corrected to {ni['gender']} from the NIC (was {rec['gender']})")
        rec["gender"] = ni["gender"]


def check_dates(rec: dict, fixes: list):
    """Appointment and duty report dates: one is used for the other when missing; a duty report date before the
    appointment with the day and month swapped is put right."""
    a, d = logic.to_date(rec.get("appointment_date")), logic.to_date(rec.get("duty_report_date"))
    if a and d and d < a:
        s = _swap(d)
        if s and a <= s <= logic.add_months(a, 6):
            rec["duty_report_date"] = s.isoformat()
            fixes.append(f"duty report date had the day and month swapped ({logic.fmt_date(d)} → {logic.fmt_date(s)})")
        else:
            s = _swap(a)
            if s and s <= d <= logic.add_months(s, 6):
                rec["appointment_date"] = s.isoformat()
                fixes.append(f"appointment date had the day and month swapped ({logic.fmt_date(a)} → "
                             f"{logic.fmt_date(s)})")
    if d and not a:
        rec["appointment_date"] = rec["duty_report_date"]
        fixes.append("appointment date missing – the duty report date is used")
    elif a and not d:
        rec["duty_report_date"] = rec["appointment_date"]
        fixes.append("duty report date missing – the appointment date is used")


def _key(s) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def same_spelling(cleaned: list, field: str, label: str):
    """Writes a value the same way in every row: the spelling used most in the sheet wins
    ('Engineering assistant (civil)', 'ENGINEERING ASSISTANT(CIVIL)' → 'Engineering Assistant (Civil)')."""
    groups = defaultdict(Counter)
    for rec, _f in cleaned:
        v = rec.get(field)
        if v:
            groups[_key(v)][v] += 1
    best = {}
    for k, c in groups.items():
        # the most used spelling; on a tie, the one that is not all capitals
        best[k] = sorted(c.items(), key=lambda t: (-t[1], t[0].isupper(), t[0]))[0][0]
    for rec, fixes in cleaned:
        v = rec.get(field)
        if v and best.get(_key(v)) and best[_key(v)] != v:
            rec[field] = best[_key(v)]
            fixes.append(f"{label} written as in the other rows ({v} → {rec[field]})")


def fill_from_group(cleaned: list, field: str, label: str, why: str, only=None, share=0.5):
    """A missing value taken from the other staff of the same cost centre, when most of them have the same."""
    groups = defaultdict(Counter)
    for rec, _f in cleaned:
        g = rec.get("_cc") or rec.get("_cc_name")
        if g and rec.get(field) and (only is None or only(rec)):
            groups[g][rec[field]] += 1
    for rec, fixes in cleaned:
        g = rec.get("_cc") or rec.get("_cc_name")
        if rec.get(field) or not g or g not in groups or (only is not None and not only(rec)):
            continue
        val, n = groups[g].most_common(1)[0]
        if n >= 2 and n / sum(groups[g].values()) >= share:
            rec[field] = val
            shown = logic.fmt_date(val) if field in ("contract_end", "dob") or field.endswith("_date") else val
            fixes.append(f"{label} missing – {shown} taken from the other staff of the same cost centre ({why})")


def fill_cost_centre(cleaned: list):
    """Cost centre code missing but the name given (or the other way round): taken from the other rows."""
    code_for, name_for = {}, {}
    for rec, _f in cleaned:
        if rec.get("_cc") and rec.get("_cc_name"):
            code_for.setdefault(_key(rec["_cc_name"]), rec["_cc"])
            name_for.setdefault(rec["_cc"], rec["_cc_name"])
    for rec, fixes in cleaned:
        if not rec.get("_cc") and rec.get("_cc_name") and code_for.get(_key(rec["_cc_name"])):
            rec["_cc"] = code_for[_key(rec["_cc_name"])]
            fixes.append(f"cost centre code missing – {rec['_cc']} taken from the other rows of {rec['_cc_name']}")
        elif rec.get("_cc") and not rec.get("_cc_name") and name_for.get(rec["_cc"]):
            rec["_cc_name"] = name_for[rec["_cc"]]
            fixes.append(f"cost centre name missing – taken from the other rows of {rec['_cc']}")


def _surname(n) -> str:
    parts = re.split(r"[.\s]+", str(n or "").strip())
    return parts[-1].upper() if parts else ""


def merge_duplicates(cleaned: list) -> list:
    """The same staff member typed twice (same Emp. No. or NIC, same surname): the rows are merged into the first
    one. Returns [(duplicate rec, row merged into)]. Rows sharing a number but not the name are left (flagged)."""
    first = {}
    dups = []
    for rec, fixes in cleaned:
        keys = [("emp", rec["emp_no"])] if rec.get("emp_no") else []
        if rec.get("nic"):
            keys.append(("nic", rec["nic"]))
        host = None
        for k in keys:
            h = first.get(k)
            if h is not None:
                if _surname(h[0].get("name")) == _surname(rec.get("name")):
                    host = h
                    break
                what = "Emp. No." if k[0] == "emp" else "NIC"
                rec.setdefault("_clash", []).append(f"the same {what} {k[1]} is in row {h[0].get('_row')} "
                                                    f"({h[0].get('name')}) – check which is right")
                if k[0] == "emp":                  # numbers must be unique: this row is imported without it
                    rec.pop("emp_no", None)
                    fixes.append(f"Emp. No. {k[1]} is also given to {h[0].get('name')} (row {h[0].get('_row')}) "
                                 "– left empty here so that both can be imported")
        if host is None:
            for k in keys:
                first.setdefault(k, (rec, fixes))
            continue
        hrec, hfixes = host
        filled, differ = [], []
        for k, v in rec.items():
            if k.startswith("_") or v in (None, ""):
                continue
            if hrec.get(k) in (None, ""):
                hrec[k] = v
                filled.append(k)
            elif str(hrec[k]).lower() != str(v).lower():
                differ.append(k)
        note = f"row {rec.get('_row')} is the same staff member – merged into this row"
        if filled:
            note += " (" + ", ".join(filled) + " taken from it)"
        if differ:
            note += "; it had different " + ", ".join(differ) + " – this row's values are kept"
        hfixes.append(note)
        fixes.append(f"same staff member as row {hrec.get('_row')} – merged into it and not imported separately")
        rec["_dup_of"] = hrec.get("_row")
        dups.append(rec)
    return dups
