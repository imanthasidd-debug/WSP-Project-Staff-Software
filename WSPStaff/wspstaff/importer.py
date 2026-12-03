"""Excel import of the staff list (EmployeeDetails.xlsx layout, or any sheet with similar headings).

Two steps so the user can see what will happen before anything is written:
  plan = analyse(db, read_workbook(path))   → new / updated / unchanged rows, fixes and warnings
  summary = apply(db, plan)                 → writes in one transaction
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import date

from . import logic

# canonical field -> accepted header spellings (compared without spaces, dots, slashes, underscores)
ALIASES = {
    "emp_no": ["empnumber", "empno", "employeeno", "employeenumber", "epfno", "empnum"],
    "name": ["empname", "name", "employeename", "namewithinitials"],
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
}
LABELS = {
    "emp_no": "Employee No.", "name": "Name", "full_name": "Full name", "designation": "Designation",
    "nic": "NIC", "dob": "Date of birth", "gender": "Gender", "cost_centre": "Cost centre code",
    "cost_centre_name": "Cost centre / project name", "personal_file_no": "Personal file No.",
    "work_place": "Current work place", "pmu_om": "PMU / O&M", "appointment_basis": "Appointment basis",
    "salary": "Salary at recruitment", "salary_scale": "Salary scale", "appointment_date": "Appointment date",
    "duty_report_date": "Duty report date", "contract_end": "Contract valid until (expected project closing)",
    "mobile": "Mobile", "email": "E-mail",
}
EMP_KEYS = ["emp_no", "name", "full_name", "designation", "nic", "dob", "gender", "work_place", "pmu_om",
            "personal_file_no", "appointment_basis", "salary", "salary_scale", "appointment_date",
            "duty_report_date", "contract_end", "mobile", "email"]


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
    rec = {}
    rec["emp_no"] = logic.clean_emp_no(raw.get("emp_no"))
    rec["name"] = logic.clean_name(raw.get("name"))
    rec["full_name"] = logic.clean_text(raw.get("full_name"))
    rec["designation"] = logic.clean_designation(raw.get("designation"))
    nic = logic.clean_text(raw.get("nic"))
    dob = logic.to_date(raw.get("dob"))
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
        elif ni["valid"]:
            nic = ni["normalized"]
            if ni["dob"] and not dob:
                dob = ni["dob"]
                fixes.append("date of birth taken from the NIC")
            if ni["gender"]:
                rec["gender"] = ni["gender"]
        elif ni["normalized"]:
            nic = ni["normalized"]
            if ni["gender"]:
                rec["gender"] = ni["gender"]
    rec["nic"] = nic
    rec["dob"] = dob.isoformat() if dob else None
    g = logic.clean_text(raw.get("gender"))
    if g:
        rec["gender"] = "Female" if g.lower().startswith("f") else "Male" if g.lower().startswith("m") else g
    rec["work_place"] = logic.clean_text(raw.get("work_place"))
    pm = (logic.clean_text(raw.get("pmu_om")) or "").upper().replace(" ", "")
    rec["pmu_om"] = "PMU" if pm.startswith("PMU") else "O&M" if pm in ("O&M", "OM", "O/M", "OANDM") else None
    rec["personal_file_no"] = logic.clean_text(raw.get("personal_file_no"))
    rec["appointment_basis"] = logic.clean_text(raw.get("appointment_basis"))
    rec["salary"] = logic.to_num(raw.get("salary"))
    rec["salary_scale"] = logic.clean_text(raw.get("salary_scale"))
    for k in ("appointment_date", "duty_report_date", "contract_end"):
        rec[k] = logic.iso(raw.get(k))
    rec["mobile"] = logic.clean_text(raw.get("mobile"))
    rec["email"] = logic.clean_text(raw.get("email"))
    cc = raw.get("cost_centre")
    rec["_cc"] = logic.clean_emp_no(cc)
    rec["_cc_name"] = logic.clean_text(raw.get("cost_centre_name"))
    rec["_row"] = raw.get("_row")
    return {k: v for k, v in rec.items() if v not in (None, "") or k.startswith("_")}, fixes


def analyse(db, wb: dict, today: date | None = None) -> dict:
    """Works out what the import would do. Nothing is written."""
    today = today or date.today()
    items, new_projects = [], {}
    cleaned = [clean_row(r, today) for r in wb["rows"]]
    # projects (cost centres) the sheet refers to
    by_cc: dict = {}
    for rec, _f in cleaned:
        key = rec.get("_cc") or rec.get("_cc_name")
        if key:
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
        match = db.find_employee(rec.get("emp_no"), rec.get("nic"), rec.get("name"), rec.get("designation"))
        changes = []
        if match:
            for k in EMP_KEYS:
                v = rec.get(k)
                if v in (None, ""):
                    continue                      # an empty cell never wipes existing data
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
        items.append({"rec": rec, "fixes": fixes, "match": match, "changes": changes, "kind": kind,
                      "issues": logic.data_issues({**rec, "project_id": 1, "status": "Active"}, today)})
    return {"wb": wb, "items": items, "projects": new_projects,
            "counts": Counter(i["kind"] for i in items),
            "fixes": sum(len(i["fixes"]) for i in items),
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
