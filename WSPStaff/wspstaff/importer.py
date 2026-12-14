"""Excel import of the staff list (EmployeeDetails.xlsx layout, or any sheet with similar headings).

Two steps so the user can see what will happen before anything is written:
  plan = analyse(db, read_workbook(path))   → new / updated / unchanged rows, fixes and warnings
  summary = apply(db, plan)                 → writes in one transaction
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import date

from . import logic, sheetfix

# canonical field -> accepted header spellings (compared without spaces, dots, slashes, underscores)
ALIASES = {
    "emp_no": ["empnumber", "empno", "employeeno", "employeenumber", "epfno", "empnum"],
    "name": ["empname", "name", "employeename", "namewithinitials"],
    "title": ["title", "salutation", "mrmrs"],
    "full_name": ["fullname", "namedenotedbyinitials"],
    "designation": ["designationname", "designation", "post", "postname"],
    "nic": ["nic", "nicno", "nicnumber", "nationalidentitycard"],
    "dob": ["dob", "dateofbirth", "birthdate", "birthday"],
    "gender": ["gender", "sex"],
    "cost_centre": ["costcentercode", "costcentrecode", "costcenter", "costcentre", "cccode", "cc"],
    "cost_centre_name": ["costcentername", "costcentrename", "projectname", "project"],
    "personal_file_no": ["personalfileno", "pfno", "personalfile", "personalfilenumber", "fileno"],
    "work_place": ["currentworkplase", "currentworkplace", "workplace", "workstation", "station"],
    "pmu_om": ["pmuoro&m", "pmuorom", "pmu&om", "pmuom", "pmu", "pmuo&m"],
    "appointment_basis": ["apointmentbasis", "appointmentbasis", "basis", "appointmenttype"],
    "salary": ["salaryatrecruitment", "salary", "basicsalary", "recruitmentsalary"],
    "salary_scale": ["salaryscale", "salarycode", "scale"],
    "appointment_date": ["appointmentdate", "apointmentdate", "dateofappointment"],
    "duty_report_date": ["dutyreportdate", "dateofassumption", "assumptiondate", "dutyassumeddate"],
    "contract_end": ["expecteprojectclosingdate", "expectedprojectclosingdate", "contractend",
                     "contractvaliduntil", "contractenddate", "contractexpirydate", "validuntil"],
    "mobile": ["mobile", "mobileno", "phone", "telephone", "contactno"],
    "email": ["email", "e-mail", "emailaddress"],
    # Sinhala as written in the letters (typed by the office: the program does not translate)
    "name_si": ["nameinsinhala", "sinhalaname", "namesinhala", "namesi", "sinhalanamewithinitials",
                "namewithinitialsinsinhala", "nameinsinhalawithinitials", "සිංහලනම", "නමසිංහලෙන්", "සිංහලෙන්නම"],
    "designation_si": ["designationinsinhala", "sinhaladesignation", "designationsinhala", "designationsi",
                       "තනතුරසිංහලෙන්", "සිංහලතනතුර", "සිංහලෙන්තනතුර"],
}
LABELS = {
    "emp_no": "Employee No.", "title": "Title", "name": "Name", "full_name": "Full name", "designation": "Designation",
    "nic": "NIC", "dob": "Date of birth", "gender": "Gender", "cost_centre": "Cost centre code",
    "cost_centre_name": "Cost centre / project name", "personal_file_no": "Personal file No.",
    "work_place": "Current work place", "pmu_om": "PMU / O&M", "appointment_basis": "Appointment basis",
    "salary": "Salary at recruitment", "salary_scale": "Salary scale", "appointment_date": "Appointment date",
    "duty_report_date": "Duty report date", "contract_end": "Contract valid until (expected project closing)",
    "mobile": "Mobile", "email": "E-mail", "name_si": "Name in Sinhala", "designation_si": "Designation in Sinhala",
}
EMP_KEYS = ["emp_no", "title", "name", "full_name", "designation", "nic", "dob", "gender", "work_place", "pmu_om",
            "personal_file_no", "appointment_basis", "salary", "salary_scale", "appointment_date",
            "duty_report_date", "contract_end", "mobile", "email", "name_si", "designation_si"]
# a Sinhala name or designation from a sheet fills an empty one only: one already in the program (perhaps corrected
# there) is kept
SI_KEYS = ("name_si", "designation_si")


def has_sinhala(v) -> bool:
    return any("\u0d80" <= ch <= "\u0dff" for ch in str(v or ""))


def sinhala_text(v, label, fixes) -> str | None:
    """The Sinhala in a cell, tidied; None (with a note) when the cell holds no Sinhala letters."""
    t = logic.clean_text(v)
    if not t:
        return None
    if not has_sinhala(t):
        fixes.append(f"{label}: '{t}' is not in Sinhala letters – left empty")
        return None
    return t


def _norm(h) -> str:
    return re.sub(r"[\s._/\-()]", "", str(h or "")).lower()


def read_workbook(path: str) -> dict:
    """Finds the sheet and header row, maps the columns and returns the raw rows."""
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    best = None
    try:
        for ws in wb.worksheets:
            rows = list(ws.iter_rows(values_only=True))
            for hi, row in enumerate(rows[:15]):
                mapping = {}
                for ci, h in enumerate(row or ()):
                    n = _norm(h)
                    for key, al in ALIASES.items():
                        if n in al and key not in mapping:
                            mapping[key] = ci
                            break
                score = len(mapping) + (5 if "name" in mapping else 0)
                if best is None or score > best[0]:
                    best = (score, ws.title, hi, mapping, rows, row)
    finally:
        wb.close()
    if not best or "name" not in best[3]:
        raise ValueError("No staff list found. The sheet needs at least a 'Name' (EmpName) column.")
    _score, sheet, hi, mapping, rows, header = best
    data = []
    for r_i, row in enumerate(rows[hi + 1:], start=hi + 2):
        if not row or all(v in (None, "") for v in row):
            continue
        rec = {k: (row[c] if c < len(row) else None) for k, c in mapping.items()}
        if not logic.clean_text(rec.get("name")):
            continue
        rec["_row"] = r_i
        data.append(rec)
    unmapped = [str(h) for i, h in enumerate(header or ()) if h not in (None, "") and i not in mapping.values()]
    return {"path": path, "sheet": sheet, "header_row": hi + 1, "mapping": mapping, "rows": data,
            "unmapped": unmapped, "headers": [str(h) if h is not None else "" for h in (header or ())]}


def clean_row(raw: dict, today: date) -> tuple[dict, list[str]]:
    """Cleans one sheet row. Returns (record, fixes made)."""
    fixes = []
    blanked = [LABELS.get(k, k) for k, v in raw.items()
               if not k.startswith("_") and v not in (None, "") and sheetfix.is_blank(v)]
    raw = {k: (None if not k.startswith("_") and sheetfix.is_blank(v) else v) for k, v in raw.items()}
    if blanked:
        fixes.append("'N/A', '-' and the like treated as empty: " + ", ".join(blanked))
    rec = {}
    rec["emp_no"] = logic.clean_emp_no(raw.get("emp_no"))
    if rec["emp_no"]:
        rec["emp_no"] = rec["emp_no"].strip("'\"` ")
    nm, title = sheetfix.name(raw.get("name"))
    rec["name"] = nm
    if title:
        rec["title"] = title
        fixes.append(f"title {title} moved out of the name")
    if nm:                                         # compared with the final name in sheetfix.tidy_names
        was = logic.clean_text(raw.get("name"))
        rec["_name_in"] = sheetfix._TITLE_RX.sub("", was, count=1) if title else was
    t = logic.clean_text(raw.get("title"))
    if t and not title:
        rec["title"] = sheetfix.TITLES.get(t.lower().rstrip("."), t)
    rec["full_name"] = logic.clean_text(raw.get("full_name"))
    rec["designation"] = sheetfix.designation(raw.get("designation"))
    plain = logic.clean_designation(raw.get("designation"))
    if rec["designation"] and plain and rec["designation"].lower() != plain.lower():
        fixes.append(f"designation tidied ({plain} → {rec['designation']})")
    nic_raw = raw.get("nic")
    dob_raw = raw.get("dob")
    # the NIC and the date of birth typed in each other's columns
    if nic_raw not in (None, "") and dob_raw not in (None, "") and logic.nic_info(dob_raw)["valid"] \
            and logic.nic_info(nic_raw)["error"] and logic.to_date(nic_raw):
        nic_raw, dob_raw = dob_raw, nic_raw
        fixes.append("the NIC and the date of birth were in each other's columns – swapped")
    dob, note = sheetfix.a_date(dob_raw, "Date of birth")
    if note:
        fixes.append(note)
    dob = logic.to_date(dob)
    if dob and dob > today and dob.year - 100 >= 1930:
        dob = dob.replace(year=dob.year - 100)
        fixes.append(f"date of birth was in the future – read as {logic.fmt_date(dob)}")
    if dob and dob > logic.add_months(today, -16 * 12):
        fixes.append(f"date of birth {logic.fmt_date(dob)} is not possible (under 16 years old) – left empty")
        dob = None
    nic, note = sheetfix.nic(nic_raw, dob)
    if note:
        fixes.append(note)
    if nic:
        ni = logic.nic_info(nic)
        if ni["error"] and "date" in ni["error"]:
            moved = logic.to_date(nic)
            if not dob and moved:
                dob = moved
                fixes.append(f"NIC column held a date ({nic}) – used as date of birth")
            else:
                fixes.append(f"NIC column held a date ({nic}) – left blank")
            nic = None
        elif ni["valid"] or ni["normalized"]:
            nic = ni["normalized"]
    rec["nic"] = nic
    rec["dob"] = dob.isoformat() if dob else None
    g = logic.clean_text(raw.get("gender"))
    if g:
        rec["gender"] = "Female" if g.lower().startswith("f") else "Male" if g.lower().startswith("m") else g
    sheetfix.check_dob(rec, fixes)
    rec["work_place"] = logic.clean_text(raw.get("work_place"))
    rec["pmu_om"] = sheetfix.pmu_om(raw.get("pmu_om"))
    rec["personal_file_no"] = logic.clean_text(raw.get("personal_file_no"))
    rec["appointment_basis"] = sheetfix.basis(raw.get("appointment_basis"))
    for k in ("salary",):
        v = raw.get(k)
        rec[k] = logic.to_num(v)
        if v not in (None, "") and rec[k] is None:
            fixes.append(f"{LABELS[k]}: '{logic.clean_text(v)}' is not an amount – left empty")
    rec["salary_scale"] = logic.clean_text(raw.get("salary_scale"))
    for k in ("appointment_date", "duty_report_date", "contract_end"):
        rec[k], note = sheetfix.a_date(raw.get(k), LABELS[k].split(" (")[0])
        if note:
            fixes.append(note)
    sheetfix.check_dates(rec, fixes)
    rec["mobile"] = sheetfix.phone(raw.get("mobile"))
    rec["email"] = sheetfix.email(raw.get("email"))
    rec["name_si"] = sinhala_text(raw.get("name_si"), LABELS["name_si"], fixes)
    rec["designation_si"] = sinhala_text(raw.get("designation_si"), LABELS["designation_si"], fixes)
    cc = raw.get("cost_centre")
    rec["_cc"] = logic.clean_emp_no(cc)
    rec["_cc_name"] = sheetfix.tidy_place(raw.get("cost_centre_name"))
    was = logic.clean_text(raw.get("cost_centre_name"))
    if rec["_cc_name"] and was and rec["_cc_name"] != was:
        fixes.append(f"cost centre name spelling corrected ({was} → {rec['_cc_name']})")
    rec["_row"] = raw.get("_row")
    return {k: v for k, v in rec.items() if v not in (None, "") or k.startswith("_")}, fixes


def fix_sheet(cleaned: list) -> list:
    """Corrections that need the whole sheet: the same staff member typed twice, one spelling for each
    designation / work place / cost centre, and values missing in a row that the other rows of the same cost
    centre give. Returns the duplicate rows (merged into the first)."""
    sheetfix.tidy_names(cleaned)
    sheetfix.fill_dates(cleaned)
    for field, label in (("designation", "designation"), ("_cc_name", "cost centre name"),
                         ("appointment_basis", "appointment basis")):
        sheetfix.same_spelling(cleaned, field, label)
    sheetfix.fill_cost_centre(cleaned)
    sheetfix.tidy_work_places(cleaned)
    sheetfix.same_spelling(cleaned, "work_place", "work place")
    dups = sheetfix.merge_duplicates(cleaned)
    live = [(r, f) for r, f in cleaned if not r.get("_dup_of")]
    sheetfix.fill_from_group(live, "pmu_om", "PMU / O&M", "most of them are the same")
    sheetfix.fill_from_group(live, "contract_end", "contract end", "the project closing date",
                             only=lambda r: (r.get("pmu_om") or "PMU") == "PMU")
    sheetfix.fill_from_group(live, "appointment_basis", "appointment basis", "most of them are the same")
    sheetfix.fill_from_sheet(live, "appointment_basis", "appointment basis")
    sheetfix.fill_from_group(live, "work_place", "work place", "most of them are the same", share=0.6)
    return dups


def analyse(db, wb: dict, today: date | None = None) -> dict:
    """Works out what the import would do. Nothing is written."""
    today = today or date.today()
    items, new_projects = [], {}
    cleaned = [clean_row(r, today) for r in wb["rows"]]
    dups = fix_sheet(cleaned)
    # projects (cost centres) the sheet refers to
    by_cc: dict = {}
    for rec, _f in cleaned:
        key = rec.get("_cc") or rec.get("_cc_name")
        if key and not rec.get("_dup_of"):
            by_cc.setdefault(key, []).append(rec)
    for key, recs in by_cc.items():
        cc = recs[0].get("_cc")
        name = Counter(r.get("_cc_name") for r in recs if r.get("_cc_name")).most_common(1)
        name = name[0][0] if name else f"Cost centre {cc}"
        existing = db.find_project(cc, name)
        if existing:
            new_projects[key] = {"id": existing["id"], "name": existing["name"], "existing": True}
            continue
        cat = Counter(r.get("pmu_om") for r in recs if r.get("pmu_om")).most_common(1)
        cat = cat[0][0] if cat else None
        short = Counter(r.get("work_place") for r in recs if r.get("work_place")).most_common(1)
        closing = None
        if cat == "PMU":
            c = Counter(r.get("contract_end") for r in recs if r.get("contract_end")).most_common(1)
            closing = c[0][0] if c else None
        new_projects[key] = {"id": None, "existing": False, "cost_centre": cc, "name": name,
                             "short_name": short[0][0] if short else None, "category": cat,
                             "closing_date": closing,
                             "closing_source": "Staff list import – please confirm with the Cabinet decision" if closing else None,
                             "staff": len(recs)}
    # employees
    for rec, fixes in cleaned:
        if rec.get("_dup_of"):
            items.append({"rec": rec, "fixes": fixes, "match": None, "changes": [], "kind": "duplicate",
                          "issues": []})
            continue
        match = db.find_employee(rec.get("emp_no"), rec.get("nic"), rec.get("name"), rec.get("designation"))
        changes = []
        if match:
            for k in EMP_KEYS:
                v = rec.get(k)
                if v in (None, ""):
                    continue                      # an empty cell never wipes existing data
                if k in SI_KEYS and match.get(k):
                    continue                      # the Sinhala already in the program is kept
                old = match.get(k)
                if isinstance(v, float) and isinstance(old, (int, float)) and abs(v - old) < 1e-9:
                    continue
                if str(old or "") != str(v):
                    changes.append(k)
            pkey = rec.get("_cc") or rec.get("_cc_name")
            proj = new_projects.get(pkey)
            if proj and proj.get("id") and proj["id"] != match.get("project_id"):
                changes.append("project_id")
            elif proj and not proj.get("id"):
                changes.append("project_id")
        kind = "new" if not match else ("update" if changes else "same")
        issues = logic.data_issues({**rec, "project_id": 1, "status": "Active"}, today)
        issues += [c[0].upper() + c[1:] for c in rec.get("_clash", [])]
        end, start = logic.to_date(rec.get("contract_end")), logic.to_date(rec.get("duty_report_date"))
        if end and start and end < start:
            issues.append("Contract end is before the duty report date")
        items.append({"rec": rec, "fixes": fixes, "match": match, "changes": changes, "kind": kind,
                      "issues": issues})
    return {"wb": wb, "items": items, "projects": new_projects,
            "counts": Counter(i["kind"] for i in items),
            "fixes": sum(len(i["fixes"]) for i in items), "duplicates": len(dups),
            "issues": sum(1 for i in items if i["issues"])}


def apply(db, plan: dict, progress=None) -> dict:
    """Writes the import in one transaction (all or nothing)."""
    db.require("import")
    made_projects = 0
    pid_for = {}
    n_new = n_upd = 0
    total = len(plan["items"])
    try:
        for key, p in plan["projects"].items():
            if p.get("id"):
                pid_for[key] = p["id"]
            else:
                pid_for[key] = db.save_project({k: p.get(k) for k in ("cost_centre", "name", "short_name", "category",
                                                                       "closing_date", "closing_source")}, commit=False)
                made_projects += 1
        for i, it in enumerate(plan["items"]):
            rec = it["rec"]
            pid = pid_for.get(rec.get("_cc") or rec.get("_cc_name"))
            data = {k: rec.get(k) for k in EMP_KEYS if rec.get(k) not in (None, "")}
            if pid:
                data["project_id"] = pid
            if it["kind"] == "new":
                data.setdefault("status", "Active")
                eid = db.save_employee(data, action="Imported from Excel", commit=False)
                if rec.get("contract_end"):
                    db.add_contract({"employee_id": eid, "kind": "Present contract (from staff list)",
                                     "start_date": rec.get("duty_report_date"), "end_date": rec.get("contract_end"),
                                     "salary": rec.get("salary"),
                                     "notes": f"Imported from {plan['wb']['sheet']} row {rec.get('_row')}"},
                                    update_employee=False, commit=False)
                n_new += 1
            elif it["kind"] == "update":
                upd = {k: data[k] for k in it["changes"] if k in data}
                upd["id"] = it["match"]["id"]
                db.save_employee(upd, action="Updated from Excel", commit=False)
                n_upd += 1
            if progress and i % 10 == 0:
                progress(i, total)
        db.audit("Excel import", "database", None,
                 f"{plan['wb']['path']}: {n_new} new, {n_upd} updated, {made_projects} projects created", commit=False)
        if n_new or n_upd:
            db.notify("staff", "Staff list imported from Excel",
                      f"{n_new} new, {n_upd} updated, {made_projects} projects created · by {db.user}", min_level=2,
                      commit=False)
        db.conn.commit()
    except Exception:
        db.conn.rollback()
        raise
    return {"new": n_new, "updated": n_upd, "same": plan["counts"].get("same", 0), "projects": made_projects}


# ---------------------------------------------------------------------------
# corrected copy of the sheet
# ---------------------------------------------------------------------------
_TEXT_KEYS = {"emp_no", "nic", "mobile", "cost_centre"}
_DATE_KEYS = {"dob", "appointment_date", "duty_report_date", "contract_end"}


def _final(rec: dict, key: str):
    if key == "cost_centre":
        return rec.get("_cc")
    if key == "cost_centre_name":
        return rec.get("_cc_name")
    return rec.get(key)


def _same(old, new, key) -> bool:
    if new in (None, "") and old in (None, ""):
        return True
    if new in (None, "") or old in (None, ""):
        return False
    if key in _DATE_KEYS:
        return logic.iso(old) == new and not isinstance(old, str)
    if key == "salary":
        return isinstance(old, (int, float)) and abs(float(old) - float(new)) < 1e-6
    if key in ("emp_no", "cost_centre") and isinstance(old, (int, float)):
        return logic.clean_emp_no(old) == str(new)          # a number is as good as the same text
    if key in _TEXT_KEYS:
        return isinstance(old, str) and old == str(new)
    return str(old) == str(new)


def sinhala_list(path: str) -> dict:
    """A list of Sinhala names (and designations) prepared for the staff, to fill the Sinhala details window.
    Needs a Name column, and an Emp. No. column to find each staff member, and a 'Name in Sinhala' (and/or
    'Designation in Sinhala') column. Returns {names: [{emp_no, name, name_si, row}], designations: {english: si},
    skipped: [notes]}."""
    wb = read_workbook(path)
    m = wb["mapping"]
    if "name_si" not in m and "designation_si" not in m:
        raise ValueError("No Sinhala column found. The list needs a column headed 'Name in Sinhala' (or "
                         "'Designation in Sinhala').")
    names, des, skipped = [], {}, []
    for raw in wb["rows"]:
        notes = []
        si = sinhala_text(raw.get("name_si"), f"row {raw['_row']}", notes)
        if si:
            names.append({"emp_no": logic.clean_emp_no(raw.get("emp_no")), "name": logic.clean_text(raw.get("name")),
                          "name_si": si, "row": raw["_row"]})
        d, dsi = logic.clean_designation(raw.get("designation")), sinhala_text(raw.get("designation_si"),
                                                                                f"row {raw['_row']}", notes)
        if d and dsi:
            des.setdefault(d.lower(), dsi)
        skipped += notes
    return {"path": path, "sheet": wb["sheet"], "names": names, "designations": des, "skipped": skipped}


def save_corrected(plan: dict, out_path: str) -> str:
    """A copy of the staff list with the corrections made: changed cells in yellow with what they held before as a
    note, two columns listing the corrections and what still needs checking, and the rows of staff typed twice
    moved to a sheet of their own. The original file is not changed."""
    import openpyxl
    from datetime import datetime
    from openpyxl.comments import Comment
    from openpyxl.styles import Alignment, Font, PatternFill
    wb_info = plan["wb"]
    wb = openpyxl.load_workbook(wb_info["path"])
    ws = wb[wb_info["sheet"]]
    hrow = wb_info["header_row"]
    cols = {k: c + 1 for k, c in wb_info["mapping"].items()}
    yellow = PatternFill("solid", fgColor="FFF2A8")
    orange = PatternFill("solid", fgColor="FFD8B0")
    last = ws.max_column
    c_fix, c_chk = last + 1, last + 2
    for c, title in ((c_fix, "Corrections (WSP Staff)"), (c_chk, "To check (WSP Staff)")):
        cell = ws.cell(hrow, c, title)
        cell.font = Font(bold=True)
        ws.column_dimensions[openpyxl.utils.get_column_letter(c)].width = 60
    dups = []
    for it in plan["items"]:
        rec, r = it["rec"], it["rec"].get("_row")
        if not r:
            continue
        if it["kind"] == "duplicate":
            dups.append((r, rec.get("_dup_of"), [ws.cell(r, c).value for c in range(1, last + 1)]))
            continue
        for key, c in cols.items():
            cell = ws.cell(r, c)
            if cell.data_type == "f":
                continue                                    # formulas are left alone
            old, new = cell.value, _final(rec, key)
            if _same(old, new, key):
                continue
            if key in _DATE_KEYS and new:
                cell.value = datetime.fromisoformat(new)
                if not cell.is_date or "y" not in (cell.number_format or "").lower():
                    cell.number_format = "dd/mm/yyyy"
            elif key == "salary" and new is not None:
                cell.value = float(new)
                cell.number_format = "#,##0.00"
            elif key in _TEXT_KEYS and new is not None:
                cell.value = str(new)
                cell.number_format = "@"
            else:
                cell.value = new
            cell.fill = yellow
            was = "(empty)" if old in (None, "") else (logic.fmt_date(old) if key in _DATE_KEYS and logic.to_date(old)
                                                       and not isinstance(old, str) else str(old))
            cell.comment = Comment(f"Was: {was}\nCorrected by WSP Staff", "WSP Staff")
        ws.cell(r, c_fix, "; ".join(it["fixes"]) or None).alignment = Alignment(wrap_text=True, vertical="top")
        chk = ws.cell(r, c_chk, "; ".join(it["issues"]) or None)
        chk.alignment = Alignment(wrap_text=True, vertical="top")
        if it["issues"]:
            chk.fill = orange
    if dups:
        ds = wb.create_sheet("Removed duplicates")
        ds.append(["Row in the original", "Merged into row"] + [ws.cell(hrow, c).value for c in range(1, last + 1)])
        for cell in ds[1]:
            cell.font = Font(bold=True)
        for r, into, vals in dups:
            ds.append([r, into] + vals)
        for r, _into, _v in sorted(dups, reverse=True):
            ws.delete_rows(r)
    ws.freeze_panes = ws.cell(hrow + 1, 1)
    wb.save(out_path)
    return out_path
