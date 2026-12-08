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


def _nic_repair(s: str, dob) -> str | None:
    """An NIC with one extra character or two characters swapped, put right when exactly one way of doing so gives
    a valid NIC that agrees with the date of birth ('1851234567V' with born 2 May 1985 → '851234567V')."""
    if not dob:
        return None
    tries = {s[:i] + s[i + 1:] for i in range(len(s))}
    tries |= {s[:i] + s[i + 1] + s[i] + s[i + 2:] for i in range(len(s) - 1)}
    good = {t for t in tries if logic.nic_info(t)["valid"] and logic.nic_info(t)["dob"] == dob}
    return good.pop() if len(good) == 1 else None


def nic(v, dob=None):
    """Returns (NIC, note). Numbers stored by Excel (1.99E+11, 853456789.0) are written back as text, letters O and
    I typed for 0 and 1 are put right and the missing V of an old NIC is added. With the date of birth, an NIC with
    one digit too many or two digits swapped is put right when only one reading fits the date."""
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
    if logic.nic_info(s)["error"] and re.fullmatch(r"\d{8,13}[VX]?", s):
        t = _nic_repair(s, dob)
        if t:
            return t, f"NIC had a digit too many or two digits swapped – put right from the date of birth ({raw} → {t})"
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
        elif (dob.month, dob.day) == (ni["dob"].month, ni["dob"].day) and dob.year // 100 == ni["dob"].year // 100 \
                and f"{dob.year % 100:02d}"[::-1] == f"{ni['dob'].year % 100:02d}":
            fixes.append(f"date of birth had the year typed as {dob.year} instead of {ni['dob'].year}")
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
    """A duty report date before the appointment, with the day and month of one of them swapped, is put right."""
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


# ---------------------------------------------------------------------------
# names written one way through the sheet
# ---------------------------------------------------------------------------
_LEAD = re.compile(r"^([A-Z]{2,8})\s+(\S.*)$")


def _initials(tok: str) -> bool:
    """Capital letters that are initials, not a word ('HMRKGCP', 'HM', 'EA' – not 'SAMAN')."""
    if not 2 <= len(tok) <= 8:
        return False
    vowels = sum(ch in "AEIOU" for ch in tok)
    return len(tok) <= 4 or vowels / len(tok) < 0.4


def tidy_names(cleaned: list):
    """Names with initials written like the rest of the sheet, with dots after the initials (the form letters and
    the Sinhala names need): 'HS PERERA' → 'H.S. PERERA', and in capitals when nearly all are
    ('EA Kumari' → 'E.A. KUMARI'). Only done when most of the sheet is written that way."""
    names = [r["name"] for r, _f in cleaned if r.get("name")]

    def initials_first(n):
        m = _LEAD.match(n)
        if not m or not _initials(m.group(1)):
            return None
        rest = max((len(w) for w in re.findall(r"[A-Za-z]+", m.group(2))), default=0)
        vowels = any(ch in "AEIOU" for ch in m.group(1))
        return m if len(m.group(1)) < rest or not vowels else None
    style = caps = False
    if len(names) >= 5:
        dotted = sum(1 for n in names if re.match(r"^([A-Za-z]\.)+\s*\S", n))
        lead = sum(1 for n in names if initials_first(n) or re.match(r"^[A-Z]\s+\S", n))
        style = (dotted + lead) / len(names) >= 0.8
        caps = sum(1 for n in names if n == n.upper()) / len(names) >= 0.7
    for rec, fixes in cleaned:
        n = rec.get("name")
        if not n:
            continue
        m = initials_first(n) if style else None
        if m:
            n = ".".join(m.group(1)) + ". " + m.group(2)
        if caps and n != n.upper():
            n = n.upper()
        rec["name"] = n
        was = rec.get("_name_in")
        if was and logic.clean_name(was) != n:
            fixes.append(f"name written like the others ({was} → {n})")


# ---------------------------------------------------------------------------
# work places and cost centre names
# ---------------------------------------------------------------------------
# words found in project and office names, spelled right (a word one or two letters away is put right)
DOMAIN_WORDS = """Integrated Integrate Planning Monitoring Procurement Corporate Western Southern Northern Eastern Central
Office Production Regional Manager Supply Water Project Projects Scheme Sewerage Treatment Plant Energy Saving
Expansion District Package Management Waste Connection House General Assistant Additional Secretaries Chairman
Mapping Designs Design Development Operation Maintenance Laboratory Greater Rural Urban Phase Stage Division
Section Engineer Engineering Provincial Province Commercial Finance Administration Human Resources Unit North South
East West Area Construction Rehabilitation Augmentation Improvement Distribution Intake Reservoir Pumping Station
Transmission Network Services Service Programme Program Sanitation Drainage Groundwater Investigation Technical
Planning Strategic Deputy Assistant Chief Senior Officer Officers Engineers Centre Center Head Branch
Stores Workshop Circuit Island Islandwide Treatment Plants Schemes""".split()
_DOMAIN = {w.lower(): w for w in DOMAIN_WORDS}


def _lev(a: str, b: str, cap: int = 3) -> int:
    """Edit distance (insert, delete, change, swap of two letters), stopped at `cap`."""
    if abs(len(a) - len(b)) >= cap:
        return cap
    prev2, prev = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            if prev2 is not None and i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return min(prev[-1], cap)


def _close(word: str, choices) -> str | None:
    """The one choice a word is a slip of the keyboard away from (same first letter, 1 edit, 2 for long words)."""
    w = word.lower()
    if len(w) < 5:
        return None
    best = []
    for c in set(choices):
        cl = c.lower()
        if cl == w or cl[0] != w[0]:
            continue
        d = _lev(w, cl)
        if d <= (2 if len(w) >= 8 else 1):
            best.append((d, c))
    best.sort()
    if best and (len(best) == 1 or best[0][0] < best[1][0]):
        return best[0][1]
    return None


def _same_case(word: str, model: str) -> str:
    if word.isupper():
        return model.upper()
    if word.islower() and not word[:1].isupper():
        return model.lower() if not model[:1].isupper() else model
    return model


def _spacing(v) -> str | None:
    """Spaces around brackets and after commas as in print: 'RSC(North)II' → 'RSC (North) II'."""
    s = logic.clean_text(v)
    if not s:
        return s
    s = re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", s))
    s = re.sub(r"(?<=[A-Za-z0-9])\((?=[A-Za-z])", " (", s)
    s = re.sub(r"\)(?=[A-Za-z0-9])", ") ", s)
    return re.sub(r",(?=[A-Za-z])", ", ", s)


def tidy_place(v: str | None) -> str | None:
    """A project / office name: spaces around brackets and commas, and English words spelled right
    ('Intergrated' → 'Integrated', 'Planinig' → 'Planning', 'CE ( Mapping)' → 'CE (Mapping)')."""
    s = _spacing(v)
    if not s:
        return s

    def fix(m):
        w = m.group(0)
        if w.lower() in _DOMAIN:
            right = _DOMAIN[w.lower()]
            return right if w.islower() and len(w) > 3 else w
        c = _close(w, DOMAIN_WORDS)
        return _same_case(w, c) if c else w
    return re.sub(r"[A-Za-z]+", fix, s)


def _odd_caps(s: str) -> int:
    """How many words are capitalised oddly ('RSc', 'tHambu')."""
    return sum(1 for w in re.findall(r"[A-Za-z]+", s) if not (w.isupper() or w.islower() or w.istitle()))


_ROMAN = re.compile(r"^(i{1,3}|iv|v|vi{1,3}|ix|x)$", re.I)


def _marks(s: str) -> tuple:
    """The numbers in a name (digits and I, II, III …): names that differ in them are different places."""
    return tuple(t.lower() for t in re.findall(r"[A-Za-z]+|\d+", s) if t.isdigit() or _ROMAN.match(t))


def _short_form(short: str, full: str) -> bool:
    """'RSC(N)' is a short form of 'RSC(North)' and 'KG' of 'KGI': word by word, each a beginning of the other's."""
    a, b = re.findall(r"[A-Za-z]+|\d+", short.lower()), re.findall(r"[A-Za-z]+|\d+", full.lower())
    if len(a) != len(b) or _marks(short) != _marks(full) or a == b:
        return False
    return all(y.startswith(x) for x, y in zip(a, b))


def tidy_work_places(cleaned: list) -> None:
    """One spelling for each work place. Within each cost centre, a work place written differently by other staff
    of the same cost centre is written like them when it is a short form of it ('RSC(N)' → 'RSC(North)',
    'KG' → 'KGI'), one letter away ('KNPIWP' → 'KNPIWSP') or has a word typed wrongly ('RSC(Wesrern South)',
    'OIC(Kelaniya/Peliyagaoda)' against the cost centre 'OIC (Kelaniya / Paliyagoda)'). A work place that is the
    cost centre's own name is written as the cost centre writes it."""
    cc_name = {}
    for rec, _f in cleaned:
        g = rec.get("_cc") or rec.get("_cc_name")
        if g and rec.get("_cc_name"):
            cc_name.setdefault(g, rec["_cc_name"])
    official = {_key(n): n for n in cc_name.values()}
    # 1. words typed wrongly: against the words of the row's own cost centre name, then the usual words (those only
    #    for a word used once or twice – a word written the same way by many is how the office is called)
    used = Counter(w.lower() for r, _f in cleaned for w in re.findall(r"[A-Za-z]+", r.get("work_place") or ""))
    was, typo = {}, set()
    for rec, _f in cleaned:
        if rec.get("work_place"):
            was[id(rec)] = rec["work_place"]
    for rec, _fixes in cleaned:
        wp = rec.get("work_place")
        if not wp:
            continue
        own = re.findall(r"[A-Za-z]+", cc_name.get(rec.get("_cc") or rec.get("_cc_name"), ""))

        def fix(m, own=own):
            w = m.group(0)
            c = _close(w, own)
            if not c and w.lower() not in _DOMAIN and used[w.lower()] <= 2:
                c = _close(w, DOMAIN_WORDS)
            return _same_case(w, c) if c else w
        new = re.sub(r"[A-Za-z]+", fix, _spacing(wp))
        if _key(new) != _key(wp):
            typo.add(id(rec))
        if new != wp:
            rec["work_place"] = new
    # 2. short forms and near spellings within a cost centre
    groups = defaultdict(Counter)
    shown = {}
    for rec, _f in cleaned:
        g = rec.get("_cc") or rec.get("_cc_name")
        if g and rec.get("work_place"):
            groups[g][_key(rec["work_place"])] += 1
            shown.setdefault(_key(rec["work_place"]), rec["work_place"])
    target = {}
    for g, c in groups.items():
        keys = [k for k, _n in c.most_common()]
        for k in keys:
            for other in keys:
                if other == k or c[other] < c[k] or len(other) <= len(k):
                    continue
                if _short_form(shown[k], shown[other]) or (
                        len(k) >= 5 and _lev(k, other) <= 1 and _marks(shown[k]) == _marks(shown[other])):
                    target[(g, k)] = other
                    break
    # 3. the spelling used: the cost centre's own, else the one used most (not oddly capitalised)
    spell = defaultdict(Counter)
    for rec, _f in cleaned:
        if rec.get("work_place"):
            spell[_key(rec["work_place"])][rec["work_place"]] += 1
    for rec, fixes in cleaned:
        wp = rec.get("work_place")
        if not wp:
            continue
        g = rec.get("_cc") or rec.get("_cc_name")
        k = target.get((g, _key(wp)), _key(wp))
        if k in official:
            best = official[k]
        else:
            best = sorted(spell[k].items(), key=lambda t: (_odd_caps(t[0]), -t[1], t[0].isupper()))[0][0]
        rec["work_place"] = best
        old = was[id(rec)]
        if best != old:
            how = ("spelling corrected" if id(rec) in typo else "spacing and capitals tidied" if _key(old) == _key(best)
                   else "written as in the other rows")
            fixes.append(f"work place {how} ({old} → {best})")


def fill_from_sheet(cleaned: list, field: str, label: str, share=0.9):
    """A missing value that every other row of the sheet has the same: 'Project Contract' for all the staff."""
    c = Counter(r.get(field) for r, _f in cleaned if r.get(field))
    if not c:
        return
    val, n = c.most_common(1)[0]
    if n >= 5 and n / sum(c.values()) >= share:
        for rec, fixes in cleaned:
            if not rec.get(field):
                rec[field] = val
                fixes.append(f"{label} missing – {val}, as for the other staff in the list")


def fill_dates(cleaned: list):
    """A missing appointment or duty report date taken from the other one – only when the sheet gives that date
    for other staff (a column left empty for everyone is left empty)."""
    has = {k: any(r.get(k) for r, _f in cleaned) for k in ("appointment_date", "duty_report_date")}
    for rec, fixes in cleaned:
        a, d = rec.get("appointment_date"), rec.get("duty_report_date")
        if d and not a and has["appointment_date"]:
            rec["appointment_date"] = d
            fixes.append("appointment date missing – the duty report date is used")
        elif a and not d and has["duty_report_date"]:
            rec["duty_report_date"] = a
            fixes.append("duty report date missing – the appointment date is used")
